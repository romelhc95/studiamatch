"""Exact-ID, fill-only FG2 recovery contracts and executor.

Planning is read-only. Apply is a separate workflow_dispatch path that first
claims a single exact entry, obtains one existing FG2 enrichment result, then
uses an atomic service-role RPC. The scheduler never imports or enables this
module.
"""

from __future__ import annotations

import argparse
from contextlib import redirect_stdout
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any, Mapping

try:
    from scripts.core.fg2_bounded_run import course_identity_url, url_sha256
    from scripts.core.fg2_payload_contract import staging_payload_invalid_reason
    from scripts.shared.editorial_contract import is_missing_value
    from scripts.shared.enrichment_values import curriculum_summary_to_text
    from scripts.shared.utils import normalize_course_modality
except ModuleNotFoundError as exc:
    if exc.name != "scripts":
        raise
    from core.fg2_bounded_run import course_identity_url, url_sha256
    from core.fg2_payload_contract import staging_payload_invalid_reason
    from shared.editorial_contract import is_missing_value
    from shared.enrichment_values import curriculum_summary_to_text
    from shared.utils import normalize_course_modality


FG2_FILL_ONLY_FIELDS = ("duration", "mode", "syllabus", "objectives")
FG2_FILL_ONLY_MAX_ENTRIES = 10
FG2_FILL_ONLY_MAX_URL_ALIASES = 4
_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SOURCE_SHA = re.compile(r"^[0-9a-f]{40}$")
_MANIFEST_FIELDS = {
    "schema_version", "selection_mode", "source_sha", "manifest_id", "limits", "entries"
}
_ENTRY_FIELDS = {
    "request_id", "course_id", "institution_id", "staging_id", "cleansed_id",
    "enriched_id", "identity_url", "identity_url_sha256", "source_content_sha256",
    "url_snapshots", "url_aliases", "allowed_fields", "course_target_snapshot",
    "enriched_target_snapshot", "manual_overrides_snapshot", "field_ownership",
    "modality_provenance_snapshot", "editorial_state_version",
    "course_preserved_snapshot", "enriched_preserved_snapshot",
    "editorial_preserved_snapshot",
}
_URL_SNAPSHOT_KEYS = {"staging", "cleansed", "enriched", "course"}
_STATUS_KEYS = ("staging", "cleansed", "enriched")


class FillOnlyRecoveryError(ValueError):
    """Fail-closed manifest, snapshot, or provider result rejection."""


def canonical_json_sha256(value: Any) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _require_uuid(value: Any, name: str) -> str:
    if not isinstance(value, str) or not _UUID.fullmatch(value):
        raise FillOnlyRecoveryError(f"{name} is invalid")
    return value.lower()


def _require_sha256(value: Any, name: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise FillOnlyRecoveryError(f"{name} is invalid")
    return value


def _json_object(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return {}
    return dict(value) if isinstance(value, Mapping) else {}


def _course_preserved_snapshot(course: Mapping[str, Any], allowed_fields: list[str] | tuple[str, ...]) -> dict[str, Any]:
    excluded = set(allowed_fields) | {"updated_at"}
    return {key: value for key, value in course.items() if key not in excluded}


def _enriched_preserved_snapshot(enriched: Mapping[str, Any], allowed_fields: list[str] | tuple[str, ...]) -> dict[str, Any]:
    source_fields = {
        "duration": "duration_text",
        "mode": "modality",
        "syllabus": "curriculum_summary",
    }
    excluded = {"updated_at"}
    excluded.update(source_fields[field] for field in allowed_fields if field in source_fields)
    metadata = _json_object(enriched.get("metadata"))
    if "objectives" in allowed_fields:
        metadata.pop("objectives", None)
    if "mode" in allowed_fields:
        provenance = metadata.get("field_provenance")
        if isinstance(provenance, dict):
            provenance = dict(provenance)
            provenance.pop("modality", None)
            if provenance:
                metadata["field_provenance"] = provenance
            else:
                metadata.pop("field_provenance", None)
    preserved = {key: value for key, value in enriched.items() if key not in excluded | {"metadata"}}
    preserved["metadata"] = metadata
    return preserved


def _editorial_preserved_snapshot(editorial: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "editorial_status": editorial.get("editorial_status"),
        "manual_overrides": _json_object(editorial.get("manual_overrides")),
    }


def validate_fill_only_manifest(payload: Any, *, expected_source_sha: str | None = None) -> dict[str, Any]:
    """Validate a bounded manifest with no implicit cohort expansion."""
    if not isinstance(payload, dict) or set(payload) != _MANIFEST_FIELDS:
        raise FillOnlyRecoveryError("fill-only manifest shape is invalid")
    if payload.get("schema_version") != 1 or payload.get("selection_mode") != "exact_ids":
        raise FillOnlyRecoveryError("fill-only manifest mode is unsupported")
    source_sha = payload.get("source_sha")
    if not isinstance(source_sha, str) or not _SOURCE_SHA.fullmatch(source_sha):
        raise FillOnlyRecoveryError("fill-only manifest source SHA is invalid")
    if expected_source_sha is not None and source_sha != expected_source_sha.lower():
        raise FillOnlyRecoveryError("fill-only manifest source SHA differs from the candidate")
    manifest_id = payload.get("manifest_id")
    if not isinstance(manifest_id, str) or not re.fullmatch(r"FG2-FILL-[A-Z0-9][A-Z0-9_-]{2,100}", manifest_id):
        raise FillOnlyRecoveryError("fill-only manifest ID is invalid")
    limits = payload.get("limits")
    if not isinstance(limits, dict) or set(limits) != {
        "max_entries", "max_enrichment_requests", "max_provider_attempts", "max_http_requests"
    }:
        raise FillOnlyRecoveryError("fill-only limits are invalid")
    max_entries = limits.get("max_entries")
    max_enrichment_requests = limits.get("max_enrichment_requests")
    max_provider_attempts = limits.get("max_provider_attempts")
    max_http_requests = limits.get("max_http_requests")
    if (
        isinstance(max_entries, bool) or not isinstance(max_entries, int)
        or not 1 <= max_entries <= FG2_FILL_ONLY_MAX_ENTRIES
        or isinstance(max_enrichment_requests, bool)
        or not isinstance(max_enrichment_requests, int)
        or not 0 <= max_enrichment_requests <= max_entries
        or isinstance(max_provider_attempts, bool)
        or not isinstance(max_provider_attempts, int)
        or not 0 <= max_provider_attempts <= 2 * max_enrichment_requests
        or isinstance(max_http_requests, bool)
        or not isinstance(max_http_requests, int)
        or max_http_requests != 0
    ):
        raise FillOnlyRecoveryError("fill-only limits exceed the bounded contract")
    entries = payload.get("entries")
    if not isinstance(entries, list) or not 1 <= len(entries) <= max_entries:
        raise FillOnlyRecoveryError("fill-only entry count is outside its manifest cap")
    if max_enrichment_requests > len(entries):
        raise FillOnlyRecoveryError("enrichment request cap exceeds the exact entry set")
    request_ids: set[str] = set()
    course_ids: set[str] = set()
    staging_ids: set[str] = set()
    for entry in entries:
        _validate_fill_only_entry(entry)
        for field, seen in (
            ("request_id", request_ids), ("course_id", course_ids), ("staging_id", staging_ids)
        ):
            value = str(entry[field]).lower()
            if value in seen:
                raise FillOnlyRecoveryError(f"fill-only manifest duplicates {field}")
            seen.add(value)
    return payload


def _validate_fill_only_entry(entry: Any) -> None:
    if not isinstance(entry, dict) or set(entry) != _ENTRY_FIELDS:
        raise FillOnlyRecoveryError("fill-only entry shape is invalid")
    for field in ("course_id", "institution_id", "staging_id", "cleansed_id", "enriched_id"):
        _require_uuid(entry.get(field), field)
    request_id = entry.get("request_id")
    if not isinstance(request_id, str) or not re.fullmatch(r"FG2-[A-Za-z0-9][A-Za-z0-9._:-]{5,150}", request_id):
        raise FillOnlyRecoveryError("fill-only request ID is invalid")
    identity_url = entry.get("identity_url")
    if not isinstance(identity_url, str) or not identity_url.startswith(("https://", "http://")):
        raise FillOnlyRecoveryError("fill-only identity URL is invalid")
    try:
        canonical_identity = course_identity_url(identity_url)
    except Exception as exc:
        raise FillOnlyRecoveryError("fill-only identity URL cannot be normalized") from exc
    if canonical_identity != identity_url:
        raise FillOnlyRecoveryError("fill-only identity URL is not in canonical cleansing form")
    if _require_sha256(entry.get("identity_url_sha256"), "identity_url_sha256") != url_sha256(identity_url):
        raise FillOnlyRecoveryError("fill-only identity URL digest mismatch")
    _require_sha256(entry.get("source_content_sha256"), "source_content_sha256")

    snapshots = entry.get("url_snapshots")
    if not isinstance(snapshots, dict) or set(snapshots) != _URL_SNAPSHOT_KEYS:
        raise FillOnlyRecoveryError("fill-only URL snapshot shape is invalid")
    if any(not isinstance(value, str) or not value for value in snapshots.values()):
        raise FillOnlyRecoveryError("fill-only URL snapshot is empty")
    if any(course_identity_url(value) != identity_url for value in snapshots.values()):
        raise FillOnlyRecoveryError("fill-only lineage URL identities disagree")
    aliases = entry.get("url_aliases")
    if (
        not isinstance(aliases, list) or not 1 <= len(aliases) <= FG2_FILL_ONLY_MAX_URL_ALIASES
        or any(not isinstance(value, str) or not value for value in aliases)
        or len(set(aliases)) != len(aliases)
        or set(aliases) != set(snapshots.values())
        or any(course_identity_url(value) != identity_url for value in aliases)
    ):
        raise FillOnlyRecoveryError("fill-only URL alias binding is invalid or ambiguous")

    allowed = entry.get("allowed_fields")
    if (
        not isinstance(allowed, list) or not allowed
        or any(not isinstance(field, str) for field in allowed)
        or len(set(allowed)) != len(allowed)
        or any(field not in FG2_FILL_ONLY_FIELDS for field in allowed)
        or allowed != [field for field in FG2_FILL_ONLY_FIELDS if field in allowed]
    ):
        raise FillOnlyRecoveryError("fill-only target field set is invalid")
    target_snapshot = entry.get("course_target_snapshot")
    if not isinstance(target_snapshot, dict) or set(target_snapshot) != set(allowed):
        raise FillOnlyRecoveryError("fill-only target snapshot differs from its allowed fields")
    if any(not is_missing_value(value) for value in target_snapshot.values()):
        raise FillOnlyRecoveryError("fill-only target snapshot contains a complete value")
    enriched_snapshot = entry.get("enriched_target_snapshot")
    if not isinstance(enriched_snapshot, dict) or set(enriched_snapshot) != set(allowed):
        raise FillOnlyRecoveryError("fill-only enrichment snapshot differs from its target fields")
    if "mode" in allowed and entry.get("modality_provenance_snapshot") is not None and not isinstance(
        entry.get("modality_provenance_snapshot"), dict
    ):
        raise FillOnlyRecoveryError("fill-only modality provenance snapshot is malformed")
    overrides_snapshot = entry.get("manual_overrides_snapshot")
    if not isinstance(overrides_snapshot, dict) or set(allowed).intersection(overrides_snapshot):
        raise FillOnlyRecoveryError("fill-only target has an editorial override")
    for snapshot_name in (
        "course_preserved_snapshot", "enriched_preserved_snapshot", "editorial_preserved_snapshot",
    ):
        if not isinstance(entry.get(snapshot_name), dict):
            raise FillOnlyRecoveryError(f"fill-only {snapshot_name} is malformed")
    ownership = entry.get("field_ownership")
    if not isinstance(ownership, dict) or set(ownership) != set(allowed) or any(
        value != "hybrid_manual_preferred" for value in ownership.values()
    ):
        raise FillOnlyRecoveryError("fill-only editorial ownership is not approved")
    version = entry.get("editorial_state_version")
    if isinstance(version, bool) or not isinstance(version, int) or version < 1:
        raise FillOnlyRecoveryError("fill-only editorial state version is invalid")


def build_fill_only_manifest_entry(
    rows: Mapping[str, Mapping[str, Any]],
    *,
    request_id: str,
    allowed_fields: list[str] | tuple[str, ...],
    field_ownership: Mapping[str, str],
) -> dict[str, Any]:
    """Create one exact-ID manifest entry from a fresh read-only row snapshot."""
    allowed_set = set(allowed_fields)
    ordered_fields = [field for field in FG2_FILL_ONLY_FIELDS if field in allowed_set]
    if len(ordered_fields) != len(allowed_set) or not ordered_fields:
        raise FillOnlyRecoveryError("fill-only field selection is empty or outside the allowlist")
    staging, cleansed, enriched, course, editorial = (
        rows[name] for name in ("staging", "cleansed", "enriched", "course", "editorial")
    )
    for name, row in (("staging", staging), ("cleansed", cleansed), ("enriched", enriched), ("course", course)):
        if not isinstance(row, Mapping) or not row.get("id") or not row.get("url"):
            raise FillOnlyRecoveryError(f"fresh {name} snapshot is incomplete")
    if not isinstance(editorial, Mapping):
        raise FillOnlyRecoveryError("fresh editorial snapshot is incomplete")
    identity = course_identity_url(staging["url"])
    url_snapshots = {
        name: str(rows[name]["url"])
        for name in ("staging", "cleansed", "enriched", "course")
    }
    if any(course_identity_url(url) != identity for url in url_snapshots.values()):
        raise FillOnlyRecoveryError("fresh lineage URL identities disagree")
    payload_reason = staging_payload_invalid_reason(
        staging, expected_url=url_snapshots["staging"],
        expected_institution_id=str(staging.get("institution_id") or ""),
        expected_status="processed",
    )
    if payload_reason:
        raise FillOnlyRecoveryError(f"source payload is invalid: {payload_reason}")
    institution_id = str(staging.get("institution_id") or "").lower()
    if not institution_id or any(str(rows[name].get("institution_id") or "").lower() != institution_id
                                 for name in ("cleansed", "enriched", "course")):
        raise FillOnlyRecoveryError("fresh lineage institution IDs disagree")
    if str(cleansed.get("staging_id") or "").lower() != str(staging["id"]).lower():
        raise FillOnlyRecoveryError("fresh cleansing lineage binding disagrees")
    if str(enriched.get("cleansed_id") or "").lower() != str(cleansed["id"]).lower():
        raise FillOnlyRecoveryError("fresh enrichment lineage binding disagrees")
    overrides = _json_object(editorial.get("manual_overrides"))
    targets = {field: course.get(field) for field in ordered_fields}
    if any(not is_missing_value(value) for value in targets.values()):
        raise FillOnlyRecoveryError("fresh course target is already complete")
    if set(ordered_fields).intersection(overrides):
        raise FillOnlyRecoveryError("fresh course target has a manual override")
    if set(field_ownership) != set(ordered_fields) or any(
        field_ownership[field] != "hybrid_manual_preferred" for field in ordered_fields
    ):
        raise FillOnlyRecoveryError("fresh editorial ownership differs from the fill-only contract")
    metadata = _json_object(enriched.get("metadata"))
    field_provenance = metadata.get("field_provenance")
    modality_provenance = field_provenance.get("modality") if isinstance(field_provenance, dict) else None
    entry = {
        "request_id": request_id,
        "course_id": str(course["id"]).lower(),
        "institution_id": institution_id,
        "staging_id": str(staging["id"]).lower(),
        "cleansed_id": str(cleansed["id"]).lower(),
        "enriched_id": str(enriched["id"]).lower(),
        "identity_url": identity,
        "identity_url_sha256": url_sha256(identity),
        "source_content_sha256": str(staging.get("content_hash") or ""),
        "url_snapshots": url_snapshots,
        "url_aliases": sorted(set(url_snapshots.values())),
        "allowed_fields": ordered_fields,
        "course_target_snapshot": targets,
        "enriched_target_snapshot": {
            field: _enrichment_snapshot_value({}, enriched, field) for field in ordered_fields
        },
        "manual_overrides_snapshot": overrides,
        "field_ownership": dict(field_ownership),
        "modality_provenance_snapshot": modality_provenance,
        "editorial_state_version": editorial.get("version"),
        "course_preserved_snapshot": _course_preserved_snapshot(course, ordered_fields),
        "enriched_preserved_snapshot": _enriched_preserved_snapshot(enriched, ordered_fields),
        "editorial_preserved_snapshot": _editorial_preserved_snapshot(editorial),
    }
    _validate_fill_only_entry(entry)
    if _validate_runtime_snapshot(entry, rows) != ordered_fields:
        raise FillOnlyRecoveryError("fresh exact-ID row no longer matches every selected missing target")
    return entry


def build_fill_only_manifest_from_db(
    db: Any,
    *,
    source_sha: str,
    manifest_id: str,
    request_specs: list[Mapping[str, Any]],
    limits: Mapping[str, Any],
) -> tuple[dict[str, Any], bytes, str]:
    """Build a reviewed exact-ID manifest from one current read-only DB snapshot."""
    if not isinstance(request_specs, list) or not 1 <= len(request_specs) <= FG2_FILL_ONLY_MAX_ENTRIES:
        raise FillOnlyRecoveryError("exact-ID request set is outside the bounded entry limit")
    entries = []
    for spec in request_specs:
        if not isinstance(spec, Mapping) or set(spec) != {
            "request_id", "course_id", "staging_id", "cleansed_id", "enriched_id", "allowed_fields"
        }:
            raise FillOnlyRecoveryError("exact-ID request specification has an unexpected shape")
        stub = {
            "course_id": spec["course_id"], "staging_id": spec["staging_id"],
            "cleansed_id": spec["cleansed_id"], "enriched_id": spec["enriched_id"],
        }
        rows = _load_exact_entry_snapshot(db, stub)
        fields = list(spec["allowed_fields"]) if isinstance(spec["allowed_fields"], (list, tuple)) else []
        ordered = [field for field in FG2_FILL_ONLY_FIELDS if field in set(fields)]
        if len(ordered) != len(set(fields)) or not ordered:
            raise FillOnlyRecoveryError("exact-ID field set is empty or outside the allowlist")
        from urllib.parse import quote

        encoded_fields = quote(",".join(ordered), safe=",")
        ownership_rows = db.select_service_raise(
            "editorial_field_definitions",
            filters=f"field_key=in.({encoded_fields})",
            columns="field_key,ownership",
            limit=len(ordered) + 1,
        )
        if (
            not isinstance(ownership_rows, list)
            or len(ownership_rows) != len(ordered)
            or any(not isinstance(row, dict) for row in ownership_rows)
        ):
            raise FillOnlyRecoveryError("field ownership snapshot is unavailable")
        ownership = {row.get("field_key"): row.get("ownership") for row in ownership_rows}
        if len(ownership) != len(ordered):
            raise FillOnlyRecoveryError("field ownership snapshot is ambiguous")
        entry = build_fill_only_manifest_entry(
            rows,
            request_id=spec["request_id"],
            allowed_fields=ordered,
            field_ownership=ownership,
        )
        entries.append(entry)
    payload = {
        "schema_version": 1,
        "selection_mode": "exact_ids",
        "source_sha": source_sha,
        "manifest_id": manifest_id,
        "limits": dict(limits),
        "entries": entries,
    }
    validate_fill_only_manifest(payload, expected_source_sha=source_sha)
    raw = canonical_fill_only_manifest_bytes(payload)
    return payload, raw, hashlib.sha256(raw).hexdigest()


def canonical_fill_only_manifest_bytes(payload: Mapping[str, Any]) -> bytes:
    validate_fill_only_manifest(dict(payload))
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _manifest_output_target(output_path: str, *, root: Path | None = None) -> Path:
    """Return a new, exact in-repository manifest destination; reject path aliases."""
    if not isinstance(output_path, str) or not re.fullmatch(
        r"\.context/operaciones/fg2_fill_only/manifests/FG2-FILL-[A-Z0-9][A-Z0-9_-]{2,100}\.json",
        output_path,
    ):
        raise FillOnlyRecoveryError("manifest output must use the exact fill-only manifest directory and name")
    repository_root = (root or Path(__file__).resolve().parents[2]).resolve()
    target = repository_root / output_path
    current = repository_root
    for component in Path(output_path).parts[:-1]:
        current = current / component
        if current.is_symlink():
            raise FillOnlyRecoveryError("manifest output path contains a symlink")
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.parent.resolve() != target.parent or target.is_symlink():
        raise FillOnlyRecoveryError("manifest output parent or target is not a canonical local path")
    if target.exists():
        raise FillOnlyRecoveryError("manifest output already exists; refusing to replace prior bytes")
    return target


def _text_candidate(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = value.strip()
    if not normalized or is_missing_value(normalized):
        return None
    if len(normalized) > 20000:
        return None
    return normalized


def build_fill_only_values(save_data: Mapping[str, Any], entry: Mapping[str, Any]) -> tuple[dict[str, str], dict[str, Any], dict[str, Any]]:
    """Map the existing enrichment contract to only the manifest's fields."""
    provider_used = save_data.get("provider_used")
    if (
        save_data.get("is_mock_data") is not False
        or not isinstance(provider_used, str)
        or not provider_used.strip()
        or provider_used.strip().casefold() in {"mock", "smart_mock", "fixture", "fixture-provider"}
    ):
        raise FillOnlyRecoveryError("provider result is missing or marked as mock")
    allowed = set(entry["allowed_fields"])
    course_fields: dict[str, str] = {}
    enriched_fields: dict[str, Any] = {}
    modality_provenance: dict[str, Any] = {}
    if "duration" in allowed:
        value = _text_candidate(save_data.get("duration_text"))
        if value:
            course_fields["duration"] = value
            enriched_fields["duration_text"] = value
    if "mode" in allowed:
        normalized = normalize_course_modality(save_data.get("modality"))
        if normalized in {"Presencial", "Remoto", "Híbrido"}:
            # Sync's current persisted spelling for the DB mode check is Hibrido.
            course_mode = "Hibrido" if normalized == "Híbrido" else normalized
            course_fields["mode"] = course_mode
            enriched_fields["modality"] = normalized
            metadata = save_data.get("metadata")
            provenance = metadata.get("field_provenance") if isinstance(metadata, dict) else None
            modality_provenance = provenance.get("modality") if isinstance(provenance, dict) else {}
            if not isinstance(modality_provenance, dict):
                raise FillOnlyRecoveryError("mode candidate lacks modality provenance")
            expected = {
                "cleansed_id": str(entry["cleansed_id"]),
                "staging_id": str(entry["staging_id"]),
                "institution_id": str(entry["institution_id"]),
            }
            if any(str(modality_provenance.get(key, "")).lower() != value.lower() for key, value in expected.items()):
                raise FillOnlyRecoveryError("mode candidate provenance identity mismatch")
            if modality_provenance.get("url_sha256") != url_sha256(entry["url_snapshots"]["cleansed"]):
                raise FillOnlyRecoveryError("mode candidate provenance URL binding mismatch")
            if modality_provenance.get("value") != normalized:
                raise FillOnlyRecoveryError("mode candidate provenance value mismatch")
    if "syllabus" in allowed:
        curriculum = save_data.get("curriculum_summary")
        value = _text_candidate(curriculum_summary_to_text(curriculum))
        if value:
            course_fields["syllabus"] = value
            try:
                enriched_fields["curriculum_summary"] = json.loads(curriculum) if isinstance(curriculum, str) else curriculum
            except json.JSONDecodeError as exc:
                raise FillOnlyRecoveryError("provider curriculum summary is invalid JSON") from exc
    if "objectives" in allowed:
        value = _text_candidate(save_data.get("objectives"))
        if value:
            course_fields["objectives"] = value
            enriched_fields["objectives"] = value
    return course_fields, enriched_fields, modality_provenance


def build_existing_fill_only_values(
    enriched: Mapping[str, Any], entry: Mapping[str, Any]
) -> tuple[dict[str, str], dict[str, Any], dict[str, Any]]:
    """Reuse already persisted real enrichment values without a provider call."""
    allowed = set(entry["allowed_fields"])
    fields: dict[str, str] = {}
    # Values found in the persisted enrichment row are reused as candidates,
    # but are not sent back for persistence. That keeps every non-empty source
    # field byte-for-byte untouched.
    updates: dict[str, Any] = {}
    provenance: dict[str, Any] = {}
    if "duration" in allowed:
        value = _text_candidate(enriched.get("duration_text"))
        if value:
            fields["duration"] = value
    if "mode" in allowed:
        normalized = normalize_course_modality(enriched.get("modality"))
        if normalized in {"Presencial", "Remoto", "Híbrido"}:
            fields["mode"] = "Hibrido" if normalized == "Híbrido" else normalized
            metadata = enriched.get("metadata")
            if isinstance(metadata, str):
                try:
                    metadata = json.loads(metadata)
                except json.JSONDecodeError:
                    metadata = {}
            field_provenance = metadata.get("field_provenance") if isinstance(metadata, dict) else None
            record = field_provenance.get("modality") if isinstance(field_provenance, dict) else None
            if not isinstance(record, dict):
                raise FillOnlyRecoveryError("existing modality lacks persisted provenance")
            expected = {
                "cleansed_id": entry["cleansed_id"],
                "staging_id": entry["staging_id"],
                "institution_id": entry["institution_id"],
            }
            if any(str(record.get(key, "")).lower() != str(value).lower() for key, value in expected.items()):
                raise FillOnlyRecoveryError("existing modality provenance identity mismatch")
            if record != entry.get("modality_provenance_snapshot"):
                raise FillOnlyRecoveryError("existing modality provenance snapshot drift")
            if record.get("url_sha256") != url_sha256(entry["url_snapshots"]["cleansed"]):
                raise FillOnlyRecoveryError("existing modality provenance URL binding mismatch")
            if record.get("value") != enriched.get("modality"):
                raise FillOnlyRecoveryError("existing modality provenance value mismatch")
            provenance = record
    if "syllabus" in allowed:
        curriculum = enriched.get("curriculum_summary")
        value = _text_candidate(curriculum_summary_to_text(curriculum))
        if value:
            fields["syllabus"] = value
    if "objectives" in allowed:
        metadata = enriched.get("metadata")
        if isinstance(metadata, str):
            try:
                metadata = json.loads(metadata)
            except json.JSONDecodeError:
                metadata = {}
        value = _text_candidate(metadata.get("objectives") if isinstance(metadata, dict) else None)
        if value:
            fields["objectives"] = value
    return fields, updates, provenance


def build_wp_rem_03_plan(
    staging_rows: list[dict[str, Any]],
    *,
    cleansed_rows: list[dict[str, Any]],
    enriched_rows: list[dict[str, Any]],
    course_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Classify processing rows without authorizing or planning a write."""
    cleansed_by_staging: dict[str, list[dict[str, Any]]] = {}
    for row in cleansed_rows:
        cleansed_by_staging.setdefault(str(row.get("staging_id", "")).lower(), []).append(row)
    enriched_by_cleansed: dict[str, list[dict[str, Any]]] = {}
    for row in enriched_rows:
        enriched_by_cleansed.setdefault(str(row.get("cleansed_id", "")).lower(), []).append(row)
    courses_by_identity: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in course_rows:
        try:
            key = (str(row.get("institution_id", "")).lower(), course_identity_url(row.get("url") or ""))
        except Exception:
            continue
        courses_by_identity.setdefault(key, []).append(row)

    def lineage_identity_matches(
        row: Mapping[str, Any], *, staging: Mapping[str, Any], parent_id: str | None = None
    ) -> bool:
        try:
            if str(row.get("institution_id", "")).lower() != str(staging.get("institution_id", "")).lower():
                return False
            if course_identity_url(row.get("url") or "") != course_identity_url(staging.get("url") or ""):
                return False
            if parent_id is not None:
                actual_parent = row.get("staging_id") if "staging_id" in row else row.get("cleansed_id")
                if str(actual_parent or "").lower() != parent_id.lower():
                    return False
            return True
        except Exception:
            return False

    def classify(
        staging: Mapping[str, Any], reason: str | None, cleansed: list[dict[str, Any]],
        enriched: list[dict[str, Any]], courses: list[dict[str, Any]],
    ) -> tuple[str, list[str]]:
        has_descendants = bool(cleansed or enriched or courses)
        if reason:
            if has_descendants:
                return "HOLD_MANUAL", ["invalid_payload_with_downstream_evidence", reason]
            return "discovered", ["payload_not_ingestable", reason]
        if len(courses) > 1 or len(cleansed) > 1 or len(enriched) > 1:
            return "HOLD_DEPENDENCY_CONFLICT", ["duplicate_or_ambiguous_descendants"]
        if not cleansed and not enriched and not courses:
            return "pending", ["payload_valid_no_downstream"]
        if not cleansed or not enriched or not courses:
            return "HOLD_DEPENDENCY_CONFLICT", ["partial_downstream_chain"]

        clean = cleansed[0]
        enrich = enriched[0]
        course = courses[0]
        clean_id = str(clean.get("id") or "").lower()
        if (
            not clean_id
            or str(clean.get("staging_id") or "").lower() != str(staging.get("id") or "").lower()
            or not lineage_identity_matches(clean, staging=staging)
            or clean.get("status") not in {"enriched", "synced"}
        ):
            return "HOLD_DEPENDENCY_CONFLICT", ["cleansed_lineage_or_state_mismatch"]
        if (
            str(enrich.get("cleansed_id") or "").lower() != clean_id
            or not lineage_identity_matches(enrich, staging=staging)
            or enrich.get("status") != "synced"
        ):
            return "HOLD_DEPENDENCY_CONFLICT", ["enriched_lineage_or_state_mismatch"]
        if (
            not lineage_identity_matches(course, staging=staging)
            or course.get("is_active") is not True
            or course.get("is_verified") is not True
        ):
            return "HOLD_DEPENDENCY_CONFLICT", ["course_identity_or_state_mismatch"]
        return "processed", ["complete_valid_downstream_chain"]

    plan_entries = []
    for row in sorted(staging_rows, key=lambda item: str(item.get("id", "")).lower()):
        if row.get("status") != "processing":
            continue
        staging_id = str(row.get("id", "")).lower()
        reason = staging_payload_invalid_reason(
            row,
            expected_url=row.get("url") or "",
            expected_institution_id=row.get("institution_id") or "",
            expected_status="processing",
        )
        cleansed = cleansed_by_staging.get(staging_id, [])
        enriched = [
            item
            for clean in cleansed
            for item in enriched_by_cleansed.get(str(clean.get("id", "")).lower(), [])
        ]
        try:
            course_identity = course_identity_url(row.get("url") or "")
            course_matches = courses_by_identity.get(
                (str(row.get("institution_id", "")).lower(), course_identity), []
            )
        except Exception:
            course_matches = []
        proposed_state, reason_codes = classify(row, reason, cleansed, enriched, course_matches)
        plan_entries.append({
            "staging_id": staging_id,
            "institution_id": str(row.get("institution_id", "")).lower(),
            "url_sha256": url_sha256(row.get("url") or ""),
            "payload_reason": reason,
            "proposed_state": proposed_state,
            "action": "read_only_classification",
            "reason_codes": reason_codes,
            "descendants": {
                "cleansed": len(cleansed), "enriched": len(enriched), "courses": len(course_matches),
            },
        })
    fingerprint = canonical_json_sha256(plan_entries)
    return {
        "schema_version": 1,
        "planner": "WP-REM-03",
        "read_only": True,
        "apply_authorized": False,
        "write_actions": [],
        "row_count": len(plan_entries),
        "entries": plan_entries,
        "fingerprint_sha256": fingerprint,
    }


def _load_exact_entry_snapshot(db, entry: Mapping[str, Any]) -> dict[str, Any]:
    from urllib.parse import quote

    course_id = entry["course_id"]
    staging_id = entry["staging_id"]
    cleansed_id = entry["cleansed_id"]
    enriched_id = entry["enriched_id"]
    selects = (
        ("staging", "staging_raw", staging_id, "id,institution_id,url,status,raw_name,raw_html,content_hash"),
        ("cleansed", "cleansed_programs", cleansed_id, "*"),
        ("enriched", "enriched_programs", enriched_id, "*"),
    )
    rows: dict[str, dict[str, Any]] = {}
    for name, table, row_id, columns in selects:
        result = db.select_pipeline_raise(
            table, filters=f"id=eq.{quote(row_id, safe='')}", columns=columns, limit=2
        )
        if not isinstance(result, list) or len(result) != 1:
            raise FillOnlyRecoveryError(f"exact {name} lineage row is missing or ambiguous")
        rows[name] = result[0]
    course_rows = db.select_service_raise(
        "courses", filters=f"id=eq.{quote(course_id, safe='')}",
        columns="*",
        limit=2,
    )
    state_rows = db.select_service_raise(
        "course_editorial_state", filters=f"course_id=eq.{quote(course_id, safe='')}",
        columns="*",
        limit=2,
    )
    if len(course_rows) != 1 or len(state_rows) != 1:
        raise FillOnlyRecoveryError("exact course/editorial state is missing or ambiguous")
    rows["course"] = course_rows[0]
    rows["editorial"] = state_rows[0]
    return rows


def _validate_runtime_snapshot(entry: Mapping[str, Any], rows: Mapping[str, Mapping[str, Any]]) -> list[str]:
    staging = rows["staging"]
    cleansed = rows["cleansed"]
    enriched = rows["enriched"]
    course = rows["course"]
    editorial = rows["editorial"]
    expected_ids = {
        "staging": (staging, entry["staging_id"]),
        "cleansed": (cleansed, entry["cleansed_id"]),
        "enriched": (enriched, entry["enriched_id"]),
        "course": (course, entry["course_id"]),
    }
    for name, (row, expected_id) in expected_ids.items():
        if str(row.get("id", "")).lower() != str(expected_id).lower():
            raise FillOnlyRecoveryError(f"{name} identity drift")
        if str(row.get("institution_id", "")).lower() != str(entry["institution_id"]).lower():
            raise FillOnlyRecoveryError(f"{name} institution drift")
        if row.get("url") != entry["url_snapshots"][name]:
            raise FillOnlyRecoveryError(f"{name} URL drift")
        if course_identity_url(row.get("url") or "") != entry["identity_url"]:
            raise FillOnlyRecoveryError(f"{name} normalized URL identity drift")
    if _course_preserved_snapshot(course, entry["allowed_fields"]) != entry["course_preserved_snapshot"]:
        raise FillOnlyRecoveryError("non-target course fields drifted from the manifest snapshot")
    if _enriched_preserved_snapshot(enriched, entry["allowed_fields"]) != entry["enriched_preserved_snapshot"]:
        raise FillOnlyRecoveryError("non-target enrichment fields drifted from the manifest snapshot")
    if _editorial_preserved_snapshot(editorial) != entry["editorial_preserved_snapshot"]:
        raise FillOnlyRecoveryError("editorial status or override snapshot drift")
    if str(cleansed.get("staging_id", "")).lower() != str(entry["staging_id"]).lower():
        raise FillOnlyRecoveryError("cleansed staging binding drift")
    if str(enriched.get("cleansed_id", "")).lower() != str(entry["cleansed_id"]).lower():
        raise FillOnlyRecoveryError("enriched cleansing binding drift")
    if staging.get("status") != "processed" or cleansed.get("status") != "enriched" or enriched.get("status") != "synced":
        raise FillOnlyRecoveryError("lineage state is not eligible for exact fill-only repair")
    payload_reason = staging_payload_invalid_reason(
        staging,
        expected_url=entry["url_snapshots"]["staging"],
        expected_institution_id=entry["institution_id"],
        expected_status="processed",
    )
    if payload_reason:
        raise FillOnlyRecoveryError(f"source payload is invalid: {payload_reason}")
    if staging.get("content_hash") != entry["source_content_sha256"]:
        raise FillOnlyRecoveryError("source content hash drift")
    if enriched.get("is_mock_data") is not False or not enriched.get("provider_used"):
        raise FillOnlyRecoveryError("mock or unverified enrichment cannot be used for fill-only repair")
    if str(enriched.get("provider_used", "")).strip().lower() in {"mock", "smart_mock", "fixture", "fixture-provider"}:
        raise FillOnlyRecoveryError("mock provider identity cannot be used for fill-only repair")
    if course.get("is_active") is not True or course.get("is_verified") is not True or course.get("last_404_at") is not None:
        raise FillOnlyRecoveryError("course is not an active verified target")
    if editorial.get("editorial_status") not in {"pending_review", "published"}:
        raise FillOnlyRecoveryError("editorial state is not eligible for fill-only repair")
    overrides = editorial.get("manual_overrides")
    if not isinstance(overrides, dict):
        overrides = _json_object(overrides)
    if overrides != entry["manual_overrides_snapshot"]:
        raise FillOnlyRecoveryError("editorial overrides changed after manifest creation")
    current_targets = {field: course.get(field) for field in entry["allowed_fields"]}
    current_enrichment_targets = {}
    metadata = enriched.get("metadata")
    if isinstance(metadata, str):
        try:
            metadata = json.loads(metadata)
        except json.JSONDecodeError:
            metadata = {}
    for field in entry["allowed_fields"]:
        if field == "duration":
            current_enrichment_targets[field] = enriched.get("duration_text")
        elif field == "mode":
            current_enrichment_targets[field] = enriched.get("modality")
        elif field == "syllabus":
            current_enrichment_targets[field] = enriched.get("curriculum_summary")
        elif field == "objectives":
            current_enrichment_targets[field] = metadata.get("objectives") if isinstance(metadata, dict) else None
    effective_targets = {
        field: overrides[field] if field in overrides and overrides[field] is not None else current_targets[field]
        for field in entry["allowed_fields"]
    }
    missing = [field for field in entry["allowed_fields"] if is_missing_value(effective_targets[field])]
    if not missing:
        # A later run after successful application or a human fill is a true
        # no-op even though the immutable plan's target snapshot is now stale.
        return []
    if editorial.get("quality_status") == "blocked":
        raise FillOnlyRecoveryError("blocked quality state requires editorial review")
    if editorial.get("version") != entry["editorial_state_version"]:
        raise FillOnlyRecoveryError("editorial state version drift")
    if any(field in overrides for field in entry["allowed_fields"]):
        raise FillOnlyRecoveryError("target field has a manual editorial override")
    for field in missing:
        if current_targets[field] != entry["course_target_snapshot"][field]:
            raise FillOnlyRecoveryError("target field snapshot drift")
        if current_enrichment_targets[field] != entry["enriched_target_snapshot"][field]:
            raise FillOnlyRecoveryError("enrichment target snapshot drift")
    if "mode" in missing:
        field_provenance = metadata.get("field_provenance") if isinstance(metadata, dict) else None
        current_modality_provenance = field_provenance.get("modality") if isinstance(field_provenance, dict) else None
        if current_modality_provenance != entry.get("modality_provenance_snapshot"):
            raise FillOnlyRecoveryError("modality provenance snapshot drift")
    return missing


def _preflight_entry(db: Any, entry: Mapping[str, Any]) -> dict[str, Any]:
    rows = _load_exact_entry_snapshot(db, entry)
    missing = _validate_runtime_snapshot(entry, rows)
    if not missing:
        return {"request_id": entry["request_id"], "result": "no_op_complete", "missing_fields": [], "enrichment_required": False}
    existing_fields, _, _ = build_existing_fill_only_values(rows["enriched"], entry)
    provider_fields = [
        field for field in missing
        if field not in existing_fields
        and is_missing_value(_enrichment_snapshot_value(entry, rows["enriched"], field))
    ]
    supplied_fields = sorted(set(missing).intersection(existing_fields))
    unresolved_fields = sorted(set(missing) - set(supplied_fields) - set(provider_fields))
    return {
        "request_id": entry["request_id"],
        "result": "ready" if supplied_fields or provider_fields else "no_op_unresolved",
        "missing_fields": sorted(missing),
        "reusable_fields": supplied_fields,
        "enrichment_required_fields": provider_fields,
        "unresolved_fields": unresolved_fields,
        "enrichment_required": bool(provider_fields),
    }


def preflight_fill_only_manifest(db: Any, payload: Mapping[str, Any], *, manifest_sha256: str) -> dict[str, Any]:
    """Read-only exact-ID preflight; it never claims a request or invokes a provider."""
    entries = [_preflight_entry(db, entry) for entry in payload["entries"]]
    needed = sum(bool(entry.get("enrichment_required")) for entry in entries)
    limits = payload["limits"]
    if needed > limits["max_enrichment_requests"]:
        raise FillOnlyRecoveryError("manifest enrichment request cap is below the exact preflight need")
    if needed and limits["max_provider_attempts"] < 1:
        raise FillOnlyRecoveryError("manifest provider attempt cap is zero for entries requiring enrichment")
    return {
        "schema_version": 1,
        "manifest_id": payload["manifest_id"],
        "manifest_sha256": manifest_sha256,
        "source_sha": payload["source_sha"],
        "read_only": True,
        "enrichment_requests_required": needed,
        "provider_attempts_max": limits["max_provider_attempts"],
        "http_requests_max": 0,
        "entries": entries,
    }


def apply_fill_only_manifest(
    db: Any,
    worker: Any,
    payload: dict[str, Any],
    *,
    manifest_sha256: str,
) -> list[dict[str, Any]]:
    """Execute exact entries only after the CLI's independent Production gates."""
    # Validate the whole manifest's current need and request cap before the
    # first claim; otherwise a late over-budget entry could follow earlier writes.
    preflight_fill_only_manifest(db, payload, manifest_sha256=manifest_sha256)
    outcomes = []
    enrichment_requests_used = 0
    provider_attempts_used = 0
    for entry in payload["entries"]:
        planned = _preflight_entry(db, entry)
        if planned["result"] == "no_op_complete":
            outcomes.append({**planned, "enrichment_requests": 0, "provider_attempts": 0, "writes": 0})
            continue
        if planned["result"] == "no_op_unresolved":
            outcomes.append({**planned, "enrichment_requests": 0, "provider_attempts": 0, "writes": 0})
            continue
        rows = _load_exact_entry_snapshot(db, entry)
        missing = planned["missing_fields"]
        provider_required_fields = set(planned["enrichment_required_fields"])
        request_cap = payload["limits"]["max_enrichment_requests"]
        provider_cap = payload["limits"]["max_provider_attempts"]
        if provider_required_fields and (
            enrichment_requests_used >= request_cap or provider_attempts_used >= provider_cap
        ):
            outcomes.append({
                **planned, "result": "provider_budget_exhausted",
                "enrichment_requests": 0, "provider_attempts": 0, "writes": 0,
            })
            continue
        existing = db.rpc_raise("fg2_read_fill_only_recovery", {
            "p_request_id": entry["request_id"],
            "p_manifest_sha256": manifest_sha256,
        })
        existing_result = existing[0] if isinstance(existing, list) and existing else existing
        if isinstance(existing_result, dict) and existing_result.get("status") != "missing":
            expected_ledger_binding = {
                "manifest_sha256": manifest_sha256,
                "candidate_sha": payload["source_sha"],
                "course_id": entry["course_id"],
                "institution_id": entry["institution_id"],
                "staging_id": entry["staging_id"],
                "cleansed_id": entry["cleansed_id"],
                "enriched_id": entry["enriched_id"],
            }
            if any(str(existing_result.get(key, "")).lower() != str(value).lower()
                   for key, value in expected_ledger_binding.items()):
                raise FillOnlyRecoveryError("fill-only request ID is already bound to another ledger payload")
            outcomes.append({"request_id": entry["request_id"], "result": "already_consumed", "enrichment_requests": 0, "provider_attempts": 0, "writes": 0})
            continue
        existing_course_fields, _, _ = build_existing_fill_only_values(rows["enriched"], entry)
        if not set(missing).intersection(existing_course_fields) and not provider_required_fields:
            outcomes.append({**planned, "result": "no_op_unresolved", "enrichment_requests": 0, "provider_attempts": 0, "writes": 0})
            continue
        claim = db.rpc_raise("fg2_claim_fill_only_recovery", {
            "p_entry": entry,
            "p_manifest_sha256": manifest_sha256,
            "p_candidate_sha": payload["source_sha"],
        })
        claim_result = claim[0] if isinstance(claim, list) and claim else claim
        if not isinstance(claim_result, dict) or claim_result.get("status") != "claimed":
            claim_status = claim_result.get("status", "claim_rejected") if isinstance(claim_result, dict) else "claim_rejected"
            outcomes.append({"request_id": entry["request_id"], "result": claim_status, "enrichment_requests": 0, "provider_attempts": 0, "writes": 0})
            continue
        try:
            # Claiming is a committed one-shot ledger write. Re-read immediately
            # before any model call so a concurrent human/pipeline fill can be
            # finalized as a no-op without spending a provider attempt.
            rows = _load_exact_entry_snapshot(db, entry)
            missing = _validate_runtime_snapshot(entry, rows)
            if not missing:
                provider_used = str(rows["enriched"].get("provider_used") or "").strip()
                if not provider_used:
                    raise FillOnlyRecoveryError("concurrent completion has no persisted provider identity")
                result = db.rpc_raise("fg2_apply_fill_only_recovery", {
                    "p_request_id": entry["request_id"],
                    "p_manifest_sha256": manifest_sha256,
                    "p_provider_used": provider_used,
                    "p_course_fields": {},
                    "p_enriched_fields": {},
                    "p_modality_provenance": {},
                    "p_result_sha256": canonical_json_sha256({}),
                })
                value = result[0] if isinstance(result, list) and result else result
                outcomes.append({
                    "request_id": entry["request_id"],
                    "result": value.get("status", "unknown") if isinstance(value, dict) else "unknown",
                    "enrichment_requests": 0,
                    "provider_attempts": 0,
                    "writes": int(value.get("logical_write_rows", 0)) if isinstance(value, dict) else 0,
                })
                continue

            existing_course_fields, _, modality_provenance = build_existing_fill_only_values(
                rows["enriched"], entry
            )
            course_fields = {
                field: value for field, value in existing_course_fields.items() if field in missing
            }
            enriched_fields: dict[str, Any] = {}
            provider_required_fields = {
                field for field in missing
                if field not in existing_course_fields
                and is_missing_value(_enrichment_snapshot_value(entry, rows["enriched"], field))
            }
            provider_attempts_this_request = 0
            enrichment_requests = 0
            if provider_required_fields:
                enrichment_requests_used += 1
                enrichment_requests = 1
                provider_attempt_budget = provider_cap - provider_attempts_used
                try:
                    save_data = worker.enrich_record(
                        rows["cleansed"], persist=False,
                        max_provider_attempts=provider_attempt_budget,
                    )
                finally:
                    provider_attempts_this_request = int(getattr(worker, "last_provider_attempts", 0) or 0)
                    provider_attempts_used += provider_attempts_this_request
                if provider_attempts_this_request > provider_attempt_budget:
                    raise FillOnlyRecoveryError("provider attempt budget was exceeded")
                new_course_fields, new_enriched_fields, new_modality_provenance = build_fill_only_values(save_data, entry)
                for field in provider_required_fields:
                    if field in new_course_fields:
                        course_fields[field] = new_course_fields[field]
                        enrichment_key = {
                            "duration": "duration_text", "mode": "modality",
                            "syllabus": "curriculum_summary", "objectives": "objectives",
                        }[field]
                        enriched_fields[enrichment_key] = new_enriched_fields[enrichment_key]
                if "mode" in provider_required_fields and "mode" in new_course_fields:
                    modality_provenance = new_modality_provenance
                provider_used = save_data["provider_used"]
            else:
                provider_used = rows["enriched"].get("provider_used")
            if not set(missing).intersection(course_fields):
                raise FillOnlyRecoveryError("no valid authorized values remain for missing targets")
            result = db.rpc_raise("fg2_apply_fill_only_recovery", {
                "p_request_id": entry["request_id"],
                "p_manifest_sha256": manifest_sha256,
                "p_provider_used": provider_used,
                "p_course_fields": course_fields,
                "p_enriched_fields": enriched_fields,
                "p_modality_provenance": modality_provenance,
                "p_result_sha256": canonical_json_sha256(course_fields),
            })
            value = result[0] if isinstance(result, list) and result else result
            outcomes.append({
                "request_id": entry["request_id"],
                "result": value.get("status", "unknown") if isinstance(value, dict) else "unknown",
                "enrichment_requests": enrichment_requests,
                "provider_attempts": provider_attempts_this_request,
                "writes": int(value.get("logical_write_rows", 0)) if isinstance(value, dict) else 0,
            })
        except Exception:
            try:
                db.rpc_raise("fg2_fail_fill_only_recovery", {
                    "p_request_id": entry["request_id"],
                    "p_manifest_sha256": manifest_sha256,
                    "p_failure_code": "provider_or_candidate_failure",
                })
            except Exception:
                # A still-claimed request is intentionally non-replayable; the
                # next operator must reconcile it with read-only evidence.
                pass
            raise
    return outcomes


def _current_enrichment_candidate(enriched: Mapping[str, Any], entry: Mapping[str, Any], field: str) -> str | None:
    metadata = _json_object(enriched.get("metadata"))
    if field == "duration":
        return _text_candidate(enriched.get("duration_text"))
    if field == "syllabus":
        return _text_candidate(curriculum_summary_to_text(enriched.get("curriculum_summary")))
    if field == "objectives":
        return _text_candidate(metadata.get("objectives"))
    if field == "mode":
        normalized = normalize_course_modality(enriched.get("modality"))
        if normalized not in {"Presencial", "Remoto", "Híbrido"}:
            return None
        provenance_map = metadata.get("field_provenance")
        provenance = provenance_map.get("modality") if isinstance(provenance_map, dict) else None
        expected = {
            "cleansed_id": entry["cleansed_id"],
            "staging_id": entry["staging_id"],
            "institution_id": entry["institution_id"],
        }
        if not isinstance(provenance, dict) or any(
            str(provenance.get(key, "")).lower() != str(value).lower()
            for key, value in expected.items()
        ):
            return None
        if provenance.get("url_sha256") != url_sha256(entry["url_snapshots"]["cleansed"]):
            return None
        if provenance.get("value") != enriched.get("modality"):
            return None
        return "Hibrido" if normalized == "Híbrido" else normalized
    raise FillOnlyRecoveryError("unknown fill-only verification field")


def verify_fill_only_manifest(db: Any, payload: Mapping[str, Any], *, manifest_sha256: str) -> dict[str, Any]:
    """Read-only postflight for exact requests; never writes or calls a provider."""
    from scripts.shared.editorial_contract import compute_editorial_state

    outcomes = []
    for entry in payload["entries"]:
        rows = _load_exact_entry_snapshot(db, entry)
        _validate_runtime_snapshot(entry, rows)
        ledger_result = db.rpc_raise("fg2_read_fill_only_recovery", {
            "p_request_id": entry["request_id"],
            "p_manifest_sha256": manifest_sha256,
        })
        ledger = ledger_result[0] if isinstance(ledger_result, list) and ledger_result else ledger_result
        if not isinstance(ledger, dict):
            raise FillOnlyRecoveryError("fill-only ledger verifier returned an invalid response")
        if ledger.get("status") == "missing":
            raise FillOnlyRecoveryError("fill-only request has no matching consumed ledger entry")
        binding = {
            "request_id": entry["request_id"],
            "manifest_sha256": manifest_sha256,
            "candidate_sha": payload["source_sha"],
            "course_id": entry["course_id"],
            "institution_id": entry["institution_id"],
            "staging_id": entry["staging_id"],
            "cleansed_id": entry["cleansed_id"],
            "enriched_id": entry["enriched_id"],
        }
        if any(str(ledger.get(key, "")).lower() != str(value).lower() for key, value in binding.items()):
            raise FillOnlyRecoveryError("fill-only ledger identity or digest binding drift")
        if ledger.get("status") == "claimed":
            raise FillOnlyRecoveryError("fill-only request is still claimed; postflight is not terminal")
        if ledger.get("status") == "failed":
            raise FillOnlyRecoveryError("fill-only request ended in a failed state")
        applied = ledger.get("applied_fields")
        if not isinstance(applied, list) or len(set(applied)) != len(applied) or not set(applied) <= set(entry["allowed_fields"]):
            raise FillOnlyRecoveryError("fill-only ledger applied-field set is invalid")
        course = rows["course"]
        enriched = rows["enriched"]
        editorial = rows["editorial"]
        quality = compute_editorial_state(course, rows["editorial"].get("manual_overrides") or {})
        actual_missing = editorial.get("missing_fields")
        if not isinstance(actual_missing, list) or actual_missing != quality.missing_fields:
            raise FillOnlyRecoveryError("H2 quality missing-field state differs from h2-quality-v2")
        if editorial.get("quality_status") != quality.quality_status:
            raise FillOnlyRecoveryError("H2 quality status differs from h2-quality-v2")
        field_sources = _json_object(editorial.get("field_sources"))
        field_timestamps = _json_object(editorial.get("field_timestamps"))
        for field in applied:
            candidate = _current_enrichment_candidate(enriched, entry, field)
            if candidate is None or _text_candidate(course.get(field)) != candidate:
                raise FillOnlyRecoveryError(f"fill-only postflight source/value mismatch for {field}")
            if field_sources.get(field) != "pipeline" or not field_timestamps.get(field):
                raise FillOnlyRecoveryError(f"fill-only trace is missing for {field}")
        remaining = [field for field in entry["allowed_fields"] if is_missing_value(course.get(field))]
        if ledger["status"] == "applied" and remaining:
            raise FillOnlyRecoveryError("ledger says applied but an authorized target remains missing")
        if ledger["status"] == "partial" and not remaining:
            raise FillOnlyRecoveryError("ledger says partial but all authorized targets are complete")
        if ledger["status"] == "no_op" and (applied or remaining):
            raise FillOnlyRecoveryError("ledger says no-op but its target state is inconsistent")
        outcomes.append({
            "request_id": entry["request_id"],
            "status": ledger["status"],
            "applied_fields": applied,
            "remaining_fields": remaining,
            "provider_used": ledger.get("provider_used"),
            "result_sha256": ledger.get("result_sha256"),
            "course_preserved_snapshot": "PASS",
            "enriched_preserved_snapshot": "PASS",
            "editorial_status_and_overrides": "PASS",
            "h2_quality_v2": "PASS",
        })
    return {
        "schema_version": 1,
        "manifest_id": payload["manifest_id"],
        "manifest_sha256": manifest_sha256,
        "source_sha": payload["source_sha"],
        "read_only": True,
        "outcomes": outcomes,
    }


def _enrichment_snapshot_value(entry: Mapping[str, Any], enriched: Mapping[str, Any], field: str) -> Any:
    metadata = enriched.get("metadata")
    if isinstance(metadata, str):
        try:
            metadata = json.loads(metadata)
        except json.JSONDecodeError:
            metadata = {}
    if field == "duration":
        return enriched.get("duration_text")
    if field == "mode":
        return enriched.get("modality")
    if field == "syllabus":
        return enriched.get("curriculum_summary")
    if field == "objectives":
        return metadata.get("objectives") if isinstance(metadata, dict) else None
    raise FillOnlyRecoveryError("unknown enrichment snapshot field")


def build_wp_rem_03_plan_from_db(db: Any) -> dict[str, Any]:
    staging = db.select_all_pipeline(
        "staging_raw", filters="status=eq.processing",
        columns="id,institution_id,url,status,raw_name,raw_html,content_hash", order="id.asc",
    )
    cleansed = db.select_all_pipeline(
        "cleansed_programs", columns="id,staging_id,institution_id,url,status", order="id.asc",
    )
    enriched = db.select_all_pipeline(
        "enriched_programs", columns="id,cleansed_id,institution_id,url,status", order="id.asc",
    )
    courses = db.select_all_service(
        "courses", columns="id,institution_id,url", order="id.asc",
    )
    return build_wp_rem_03_plan(
        staging, cleansed_rows=cleansed, enriched_rows=enriched, course_rows=courses
    )


def _authorized_apply_environment(
    payload: Mapping[str, Any], candidate_sha: str, manifest_sha256: str
) -> None:
    if os.getenv("GITHUB_EVENT_NAME") != "workflow_dispatch" or os.getenv("GITHUB_REF") != "refs/heads/main":
        raise FillOnlyRecoveryError("fill-only apply requires manual dispatch from main")
    execution_sha = os.getenv("GITHUB_SHA", "")
    if (
        not _SOURCE_SHA.fullmatch(execution_sha)
        or os.getenv("FG2_FILL_ONLY_EXECUTION_SHA") != execution_sha
        or payload.get("source_sha") != candidate_sha
    ):
        raise FillOnlyRecoveryError("fill-only payload or main execution SHA binding differs")
    if os.getenv("FG2_FILL_ONLY_APPLY_AUTHORIZED") != "true":
        raise FillOnlyRecoveryError("fill-only apply authorization gate is false")
    authorization_id = os.getenv("FG2_FILL_ONLY_AUTHORIZATION_ID", "")
    if not re.fullmatch(r"FG2-FILL-DML-[A-Z0-9][A-Z0-9_-]{2,100}", authorization_id):
        raise FillOnlyRecoveryError("fill-only DML authorization ID is missing or invalid")
    if os.getenv("FG2_FILL_ONLY_AUTHORIZED_MANIFEST_SHA256") != manifest_sha256:
        raise FillOnlyRecoveryError("fill-only DML authorization does not bind this manifest digest")
    if os.getenv("FG2_FILL_ONLY_AUTHORIZED_PAYLOAD_SHA") != candidate_sha:
        raise FillOnlyRecoveryError("fill-only DML authorization does not bind this payload SHA")
    if os.getenv("AUTOMATION_ENABLED", "").lower() != "false":
        raise FillOnlyRecoveryError("ordinary FG2 automation must remain disabled during the manual recovery")
    if os.getenv("PRODUCTION_WRITERS_PAUSED", "").lower() != "false":
        raise FillOnlyRecoveryError("Production writer pause is not explicitly open for this approved run")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest")
    parser.add_argument("--manifest-sha256")
    parser.add_argument("--candidate-sha")
    parser.add_argument("--build-from-requests")
    parser.add_argument("--manifest-id")
    parser.add_argument("--manifest-output")
    parser.add_argument("--plan-wp-rem-03", action="store_true")
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args(argv)
    modes = (args.plan_wp_rem_03, args.preflight, args.apply, args.verify, bool(args.build_from_requests))
    if sum(modes) != 1:
        parser.error("choose exactly one planner, builder, preflight, apply, or verify operation")
    try:
        # The workflow captures stdout as one JSON protocol document. Database
        # clients and workers can emit diagnostics while importing or running;
        # preserve them verbatim on stderr instead of corrupting that document.
        with redirect_stdout(sys.stderr):
            if args.plan_wp_rem_03:
                from scripts.shared.db_client import get_db_client

                output = build_wp_rem_03_plan_from_db(get_db_client())
            elif args.build_from_requests:
                if not args.candidate_sha or not args.manifest_id or not args.manifest_output:
                    parser.error("manifest builder requires candidate SHA, manifest ID, and output path")
                request_set = json.loads(Path(args.build_from_requests).read_text(encoding="utf-8"))
                if not isinstance(request_set, dict) or set(request_set) != {"requests", "limits"}:
                    raise FillOnlyRecoveryError("exact request-set file has an unexpected shape")
                from scripts.shared.db_client import get_db_client

                payload, raw, digest = build_fill_only_manifest_from_db(
                    get_db_client(),
                    source_sha=args.candidate_sha,
                    manifest_id=args.manifest_id,
                    request_specs=request_set["requests"],
                    limits=request_set["limits"],
                )
                target = _manifest_output_target(args.manifest_output)
                descriptor, temporary_name = tempfile.mkstemp(
                    prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent)
                )
                try:
                    with os.fdopen(descriptor, "wb") as temporary:
                        temporary.write(raw)
                        temporary.flush()
                        os.fsync(temporary.fileno())
                    os.link(temporary_name, target)
                    os.unlink(temporary_name)
                    directory_fd = os.open(target.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                    try:
                        os.fsync(directory_fd)
                    finally:
                        os.close(directory_fd)
                finally:
                    try:
                        os.unlink(temporary_name)
                    except FileNotFoundError:
                        pass
                output = {
                    "manifest_id": payload["manifest_id"],
                    "manifest_sha256": digest,
                    "entry_count": len(payload["entries"]),
                    "source_sha": payload["source_sha"],
                    "read_only": True,
                }
            else:
                if not args.manifest or not args.manifest_sha256 or not args.candidate_sha:
                    parser.error("manifest, manifest SHA-256, and candidate SHA are required for preflight/apply/verify")
                if not _SHA256.fullmatch(args.manifest_sha256):
                    parser.error("--manifest-sha256 must be lowercase SHA-256")
                raw = Path(args.manifest).read_bytes()
                digest = hashlib.sha256(raw).hexdigest()
                if digest != args.manifest_sha256:
                    raise FillOnlyRecoveryError("fill-only manifest digest mismatch")
                payload = validate_fill_only_manifest(json.loads(raw), expected_source_sha=args.candidate_sha)
                from scripts.shared.db_client import get_db_client

                db = get_db_client()
                if args.preflight:
                    output = preflight_fill_only_manifest(db, payload, manifest_sha256=digest)
                elif args.verify:
                    output = verify_fill_only_manifest(db, payload, manifest_sha256=digest)
                else:
                    _authorized_apply_environment(payload, args.candidate_sha, digest)
                    from scripts.core.enrichment_worker import EnrichmentWorker

                    worker = EnrichmentWorker()
                    outcomes = apply_fill_only_manifest(db, worker, payload, manifest_sha256=digest)
                    output = {"schema_version": 1, "manifest_id": payload["manifest_id"], "outcomes": outcomes}
        print(json.dumps(output, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(f"FG2_FILL_ONLY_RECOVERY_FAIL category={type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
