"""Per-entry FG2 schedule replay postflight; emits only stable failure codes."""
from __future__ import annotations

from collections import defaultdict
import json
from typing import Any

from scripts.core.fg2_bounded_run import (
    FG2_LIMITS,
    cleansed_url_sha256_for_record,
    course_identity_url,
    scheduled_alias_content_sha256,
    scheduled_alias_editorial_transition_hashes,
    validate_scheduled_alias_redirect_coverage_record,
    url_sha256,
    stable_json_sha256,
)


_PRESERVED_EDITORIAL_FIELDS = (
    "editorial_status",
    "manual_overrides",
    "manual_updated_at",
    "manual_updated_by",
    "is_sponsored",
    "lead_cta_enabled",
    "published_at",
    "archived_at",
)

_STAGING_IDENTITY_FIELDS = (
    "institution_id",
    "url",
    "status",
    "content_hash",
    "effective_url",
    "canonical_url",
    "last_harvested_at",
)

_POST_HARVEST_FIELDS = (
    "id", "institution_id", "url", "status", "content_hash",
    "canonical_url", "effective_url", "last_harvested_at",
)


def _terminal_reason(raw):
    metadata = raw.get("metadata") or {}
    if isinstance(metadata, str):
        try:
            metadata = json.loads(metadata)
        except ValueError:
            return None
    return raw.get("discard_reason") or (metadata.get("discard_reason") if isinstance(metadata, dict) else None)


def verified_replay_terminal_blockers(manifest, snapshot):
    """Local replay acceptance only; preserve BLOCKED, never change it to NOOP."""
    if manifest.get("entries"):
        return False
    before = {x.get("id"): x for x in snapshot.get("staging", [])}
    blocked_owners = set()
    blockers = manifest.get("blocked_staging_rows", [])
    if not blockers:
        return False
    for blocker in blockers:
        prior = before.get(blocker.get("staging_id"))
        if (not prior or prior.get("status") != "discarded" or not _terminal_reason(prior)
            or blocker.get("status") != "discarded"
            or blocker.get("reason") != "historical_staging_state_protected"
            or prior.get("institution_id") != blocker.get("institution_id")
            or prior.get("content_hash") != blocker.get("content_sha256")
            or _url_digest(prior.get("url")) != blocker.get("url_sha256")):
            return False
        blocked_owners.add(blocker["institution_id"])
    return all(
        (row.get("result") == "blocked" and row.get("institution_id") in blocked_owners)
        or (row.get("result") == "no_op" and row.get("result_reason") in {
            "successful_fetch_no_new_course_rows", "successful_refresh_content_unchanged"
        } and row.get("http_requests", 0) > 0 and row.get("unique_urls", 0) > 0)
        for row in manifest.get("institutions", [])
    )


def validate_redirect_coverage(manifest, staging_rows, *, baseline_rows=None,
                               cleansed_rows=None, enriched_rows=None, courses=None,
                               editorial_states=None):
    """Prove source preservation and actual canonical coverage, never a NOOP label."""
    records = manifest.get("redirect_course_coverage", [])
    if not isinstance(records, list):
        return ["redirect_coverage_invalid"]
    current, duplicate = _unique_staging_index(staging_rows)
    prior, prior_duplicate = _unique_staging_index(baseline_rows or staging_rows)
    if duplicate or prior_duplicate:
        return ["redirect_coverage_staging_ambiguous"]
    errors = []
    fields = ("id", "url", "status", "institution_id", "content_hash", "effective_url", "canonical_url")
    for record in records:
        source = current.get(record.get("source_staging_id"))
        target = current.get(record.get("target_staging_id"))
        original = prior.get(record.get("source_staging_id"))
        if (source is None or target is None or original is None
            or source.get("status") != "discovered"
            or any(source.get(k) != original.get(k) for k in _POST_HARVEST_FIELDS)
            or stable_json_sha256({k: source.get(k) for k in fields}) != record.get("source_state_sha256")
            or source.get("institution_id") != record.get("institution_id")
            or target.get("institution_id") != record.get("institution_id")
            or target.get("status") not in {"pending", "processed"}
            or _url_digest(source.get("url")) != record.get("source_url_sha256")
            or _url_digest(target.get("url")) != record.get("target_url_sha256")
            or target.get("content_hash") != record.get("content_sha256")):
            errors.append("redirect_source_or_target_binding_changed")
            continue
        if cleansed_rows is not None:
            clean = [x for x in cleansed_rows if x.get("staging_id") == target["id"]]
            enriched = [x for x in (enriched_rows or []) if x.get("cleansed_id") == record.get("cleansed_id")]
            course = [x for x in (courses or []) if x.get("id") == record.get("course_id")]
            if (len(clean) != 1 or len(enriched) != 1 or len(course) != 1
                or clean[0].get("id") != record.get("cleansed_id")
                or clean[0].get("status") != "enriched" or enriched[0].get("status") != "synced"
                or enriched[0].get("id") != record.get("enriched_id")
                or any(x.get("institution_id") != record.get("institution_id")
                       or _url_identity(x.get("url")) != _url_identity(target.get("canonical_url") or target.get("effective_url") or target.get("url"))
                       for x in (*clean, *enriched, *course))):
                errors.append("redirect_canonical_lineage_unproven")
    alias_records = manifest.get("scheduled_alias_redirect_coverage", [])
    if not isinstance(alias_records, list):
        return sorted(set(errors + ["scheduled_alias_redirect_coverage_invalid"]))
    resolutions = {
        item.get("decision_id"): item
        for item in manifest.get("resolved_staging_aliases", [])
        if isinstance(item, dict) and isinstance(item.get("decision_id"), str)
    }
    for record in alias_records:
        source_id = str(record.get("source_staging_id") or "").lower() if isinstance(record, dict) else ""
        target_id = str(record.get("target_staging_id") or "").lower() if isinstance(record, dict) else ""
        source = current.get(source_id)
        target = current.get(target_id)
        resolution = resolutions.get(record.get("decision_id")) if isinstance(record, dict) else None
        try:
            validate_scheduled_alias_redirect_coverage_record(
                record,
                resolutions=list(resolutions.values()),
                entries=manifest.get("entries", []),
                discovery_rows=manifest.get("discovery_rows", []),
            )
        except Exception:
            errors.append("scheduled_alias_redirect_record_invalid")
            continue
        source_evidence = next((
            row for row in (resolution or {}).get("observed_lineage", [])
            if isinstance(row, dict) and str(row.get("staging_id") or "").lower() == source_id
        ), None)
        target_evidence = next((
            row for row in (resolution or {}).get("observed_lineage", [])
            if isinstance(row, dict) and str(row.get("staging_id") or "").lower() == target_id
        ), None)
        if (
            source is None or target is None or source_evidence is None or target_evidence is None
            or source.get("status") != "processed"
            or target.get("status") not in {"pending", "processed"}
            or str(source.get("institution_id", "")).lower() != record.get("institution_id")
            or str(target.get("institution_id", "")).lower() != record.get("institution_id")
            or _url_digest(source.get("url")) != record.get("source_url_sha256")
            or _url_digest(target.get("url")) != record.get("target_url_sha256")
            or source.get("content_hash") != next((
                row.get("content_sha256") for row in (resolution or {}).get("ignored_discovery_bindings", [])
                if isinstance(row, dict) and str(row.get("staging_id") or "").lower() == source_id
            ), None)
            or target.get("content_hash") != record.get("content_sha256")
            or _url_digest(source.get("effective_url")) != source_evidence.get("staging_effective_url_sha256")
            or _url_digest(source.get("canonical_url")) != source_evidence.get("staging_canonical_url_sha256")
            or _url_digest(target.get("effective_url")) != target_evidence.get("staging_effective_url_sha256")
            or _url_digest(target.get("canonical_url")) != target_evidence.get("staging_canonical_url_sha256")
        ):
            errors.append("scheduled_alias_redirect_staging_binding_changed")
            continue
        if cleansed_rows is None or enriched_rows is None or courses is None:
            continue
        source_clean = [
            row for row in cleansed_rows
            if str(row.get("staging_id") or "").lower() == source_id
        ]
        source_clean_id = str(source_evidence.get("cleansed_id") or "").lower()
        if source_clean_id:
            if len(source_clean) != 1:
                errors.append("scheduled_alias_redirect_source_lineage_unproven")
                continue
            source_clean_row = source_clean[0]
            if (
                str(source_clean_row.get("id") or "").lower() != source_clean_id
                or source_clean_row.get("status") != source_evidence.get("cleansed_status")
                or str(source_clean_row.get("institution_id") or "").lower() != record.get("institution_id")
                or _url_digest(source_clean_row.get("url")) != source_evidence.get("cleansed_url_sha256")
                or _url_digest(source_clean_row.get("effective_url")) != source_evidence.get("cleansed_effective_url_sha256")
                or _url_digest(source_clean_row.get("canonical_url")) != source_evidence.get("cleansed_canonical_url_sha256")
                or scheduled_alias_content_sha256("cleansed_programs", source_clean_row)
                != source_evidence.get("cleansed_content_sha256")
            ):
                errors.append("scheduled_alias_redirect_source_lineage_unproven")
                continue
        elif source_clean:
            errors.append("scheduled_alias_redirect_source_lineage_unproven")
            continue

        source_enriched_id = str(source_evidence.get("enriched_id") or "").lower()
        source_enriched = [
            row for row in enriched_rows
            if source_clean_id and str(row.get("cleansed_id") or "").lower() == source_clean_id
        ]
        if source_enriched_id:
            if len(source_enriched) != 1:
                errors.append("scheduled_alias_redirect_source_lineage_unproven")
                continue
            source_enriched_row = source_enriched[0]
            if (
                str(source_enriched_row.get("id") or "").lower() != source_enriched_id
                or source_enriched_row.get("status") != source_evidence.get("enriched_status")
                or str(source_enriched_row.get("institution_id") or "").lower() != record.get("institution_id")
                or _url_digest(source_enriched_row.get("url")) != source_evidence.get("enriched_url_sha256")
                or scheduled_alias_content_sha256("enriched_programs", source_enriched_row)
                != source_evidence.get("enriched_content_sha256")
            ):
                errors.append("scheduled_alias_redirect_source_lineage_unproven")
                continue
        elif source_enriched:
            errors.append("scheduled_alias_redirect_source_lineage_unproven")
            continue

        source_course_id = str(source_evidence.get("course_id") or "").lower()
        source_course = [
            row for row in courses
            if source_course_id and str(row.get("id") or "").lower() == source_course_id
        ]
        if source_course_id:
            if (
                len(source_course) != 1
                or str(source_course[0].get("institution_id") or "").lower() != record.get("institution_id")
                or _url_digest(source_course[0].get("url")) != source_evidence.get("course_url_sha256")
                or scheduled_alias_content_sha256("courses", source_course[0])
                != source_evidence.get("course_content_sha256")
            ):
                errors.append("scheduled_alias_redirect_source_lineage_unproven")
                continue
        elif source_course:
            errors.append("scheduled_alias_redirect_source_lineage_unproven")
            continue

        if editorial_states is not None and source_course_id:
            source_editorial = [
                row for row in editorial_states
                if str(row.get("course_id") or "").lower() == source_course_id
            ]
            if len(source_editorial) > 1:
                errors.append("scheduled_alias_redirect_source_lineage_unproven")
                continue
            editorial_row = source_editorial[0] if source_editorial else None
            if (
                scheduled_alias_content_sha256(
                    "course_editorial_state", editorial_row,
                    absent_identity=source_course_id if editorial_row is None else None,
                ) != source_evidence.get("editorial_state_sha256")
                or scheduled_alias_editorial_transition_hashes(
                    editorial_row,
                    absent_identity=source_course_id if editorial_row is None else None,
                ).get("editorial_protected_state_sha256")
                != source_evidence.get("editorial_protected_state_sha256")
            ):
                errors.append("scheduled_alias_redirect_source_lineage_unproven")
                continue
        if target.get("status") != "processed":
            errors.append("scheduled_alias_redirect_holder_not_terminal")
            continue
        clean = [row for row in cleansed_rows if str(row.get("staging_id") or "").lower() == target_id]
        enriched = [row for row in enriched_rows if str(row.get("cleansed_id") or "").lower() == record.get("cleansed_id")]
        course = [row for row in courses if str(row.get("id") or "").lower() == record.get("course_id")]
        if (
            len(clean) != 1 or len(enriched) != 1 or len(course) != 1
            or str(clean[0].get("id") or "").lower() != record.get("cleansed_id")
            or str(enriched[0].get("id") or "").lower() != record.get("enriched_id")
            or clean[0].get("status") != "enriched"
            or enriched[0].get("status") != "synced"
            or str(clean[0].get("institution_id", "")).lower() != record.get("institution_id")
            or str(enriched[0].get("institution_id", "")).lower() != record.get("institution_id")
            or str(course[0].get("institution_id", "")).lower() != record.get("institution_id")
            or _url_digest(clean[0].get("url")) != target_evidence.get("cleansed_url_sha256")
            or not _cleansed_url_matches_observed_or_staging(
                clean[0],
                cleansed_field="effective_url",
                observed_cleansed_digest_field="cleansed_effective_url_sha256",
                observed_staging_digest_field="staging_effective_url_sha256",
                target_evidence=target_evidence,
            )
            or not _cleansed_url_matches_observed_or_staging(
                clean[0],
                cleansed_field="canonical_url",
                observed_cleansed_digest_field="cleansed_canonical_url_sha256",
                observed_staging_digest_field="staging_canonical_url_sha256",
                target_evidence=target_evidence,
            )
            or _url_digest(enriched[0].get("url")) != target_evidence.get("enriched_url_sha256")
            or _url_digest(course[0].get("url")) != target_evidence.get("course_url_sha256")
        ):
            errors.append("scheduled_alias_redirect_holder_lineage_unproven")
    return sorted(set(errors))


def _url_digest(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return url_sha256(value)
    except (TypeError, ValueError):
        return None


def _cleansed_url_matches_observed_or_staging(
    cleansed_row: dict[str, Any],
    *,
    cleansed_field: str,
    observed_cleansed_digest_field: str,
    observed_staging_digest_field: str,
    target_evidence: dict[str, Any],
) -> bool:
    """Allow only null-to-exact-staging completion of cleansing URL metadata."""
    current_value = cleansed_row.get(cleansed_field)
    current_digest = _url_digest(current_value)
    if current_digest is None and current_value not in (None, ""):
        return False

    observed_digest = target_evidence.get(observed_cleansed_digest_field)
    if current_digest == observed_digest:
        return True
    if observed_digest is not None or current_digest is None:
        return False

    staging_digest = target_evidence.get(observed_staging_digest_field)
    return (
        isinstance(staging_digest, str)
        and len(staging_digest) == 64
        and all(char in "0123456789abcdef" for char in staging_digest)
        and current_digest == staging_digest
    )


def _url_identity(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return course_identity_url(value)
    except (TypeError, ValueError):
        return None


def _alias_members(rows: list[dict[str, Any]]) -> tuple[dict[str, set[tuple[str, str]]], bool]:
    aliases: dict[str, set[tuple[str, str]]] = defaultdict(set)
    invalid = False
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            invalid = True
            continue
        staging_id = row["id"].lower()
        owner = str(row.get("institution_id") or "").lower()
        for field in ("url", "effective_url", "canonical_url"):
            value = row.get(field)
            if value is None or value == "":
                continue
            identity = _url_identity(value)
            if identity is None:
                invalid = True
                continue
            aliases[identity].add((owner, staging_id))
    return aliases, invalid


def _unique_staging_index(rows: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], bool]:
    indexed: dict[str, dict[str, Any]] = {}
    duplicate = False
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            duplicate = True
            continue
        staging_id = row["id"].lower()
        if staging_id in indexed:
            duplicate = True
        indexed[staging_id] = row
    return indexed, duplicate


def validate_protected_staging_bindings(
    protected_baseline: list[dict[str, Any]],
    current_rows: list[dict[str, Any]],
    *,
    expected_count: int | None = None,
) -> list[str]:
    """Compare the exact protected rows captured by the no-write preflight."""
    errors: list[str] = []
    protected, protected_ambiguous = _unique_staging_index(protected_baseline)
    current, current_ambiguous = _unique_staging_index(current_rows)
    if protected_ambiguous or current_ambiguous:
        errors.append("protected_staging_identity_ambiguous")
    if expected_count is not None and len(protected) != expected_count:
        errors.append("protected_staging_baseline_count_mismatch")
    for staging_id, before in protected.items():
        after = current.get(staging_id)
        if after is None:
            errors.append("protected_staging_row_missing")
            continue
        if any(before.get(field) != after.get(field) for field in _POST_HARVEST_FIELDS):
            errors.append("protected_staging_binding_changed")
    return sorted(set(errors))


def validate_harvest_transition(
    baseline_rows: list[dict[str, Any]],
    current_rows: list[dict[str, Any]],
    manifest: dict[str, Any],
    protected_baseline: list[dict[str, Any]],
) -> list[str]:
    """Validate one harvest-only transition against exact row and manifest lineage.

    This runs before Cleansing. A processed refresh may be pending only when
    the same manifest binds the prior owner, row ID, URL digest, old content
    digest, course identity and the newly staged content digest.
    """
    errors: list[str] = []
    discoveries = manifest.get("discovery_rows")
    entries = manifest.get("entries")
    institutions = manifest.get("institutions")
    if not all(isinstance(value, list) for value in (discoveries, entries, institutions)):
        return ["harvest_manifest_shape_invalid"]
    before, before_ambiguous = _unique_staging_index(baseline_rows)
    after, after_ambiguous = _unique_staging_index(current_rows)
    protected, protected_ambiguous = _unique_staging_index(protected_baseline)
    errors.extend(validate_redirect_coverage(manifest, current_rows, baseline_rows=baseline_rows))
    covered_source_ids = {x["source_staging_id"] for x in manifest.get("redirect_course_coverage", [])}
    if before_ambiguous or after_ambiguous or protected_ambiguous:
        errors.append("harvest_staging_identity_ambiguous")
    if "resolved_staging_aliases" in manifest:
        blocker_rows = manifest.get("blocked_staging_rows")
        resolutions = manifest.get("resolved_staging_aliases")
        expected_protected: set[str] = set()
        malformed_protected_lineage = not isinstance(blocker_rows, list) or not isinstance(resolutions, list)
        if not malformed_protected_lineage:
            for blocker in blocker_rows:
                staging_id = blocker.get("staging_id") if isinstance(blocker, dict) else None
                if not isinstance(staging_id, str) or not staging_id:
                    malformed_protected_lineage = True
                    continue
                expected_protected.add(staging_id.lower())
            for resolution in resolutions:
                ignored = resolution.get("ignored_staging_ids") if isinstance(resolution, dict) else None
                if not isinstance(ignored, list):
                    malformed_protected_lineage = True
                    continue
                for staging_id in ignored:
                    if not isinstance(staging_id, str) or not staging_id:
                        malformed_protected_lineage = True
                        continue
                    expected_protected.add(staging_id.lower())
        if malformed_protected_lineage:
            errors.append("protected_staging_manifest_lineage_invalid")
        elif not expected_protected.issubset(set(protected) | set(before)):
            # A later natural rotation may select fewer sources than the first
            # pass. The shared baseline can therefore include still-protected
            # rows from a prior pass; they remain exact no-write constraints,
            # but need not be repeated in a manifest for an unselected source.
            errors.append("protected_staging_manifest_binding_missing")
        for blocker in blocker_rows or []:
            prior = before.get(str(blocker.get("staging_id", "")).lower())
            if (prior is None or prior.get("status") != blocker.get("status")
                or prior.get("institution_id") != blocker.get("institution_id")
                or prior.get("content_hash") != blocker.get("content_sha256")
                or _url_digest(prior.get("url")) != blocker.get("url_sha256")):
                errors.append("protected_staging_blocker_baseline_mismatch")
    if not set(before).issubset(after):
        errors.append("harvest_staging_row_missing")

    before_aliases, _ = _alias_members(baseline_rows)
    after_aliases, _ = _alias_members(current_rows)
    protected_aliases: set[str] = set()
    for row in protected_baseline:
        if not isinstance(row, dict):
            errors.append("harvest_protected_row_invalid")
            continue
        for field in ("url", "effective_url", "canonical_url"):
            value = row.get(field)
            if value is None or value == "":
                continue
            identity = _url_identity(value)
            if identity is None:
                errors.append("harvest_protected_url_identity_invalid")
            else:
                protected_aliases.add(identity)
    if any(before_aliases.get(identity, set()) != after_aliases.get(identity, set()) for identity in protected_aliases):
        errors.append("protected_staging_alias_binding_changed")

    discovery_by_id: dict[str, dict[str, Any]] = {}
    for row in discoveries:
        if not isinstance(row, dict) or not isinstance(row.get("staging_id"), str):
            errors.append("harvest_discovery_invalid")
            continue
        staging_id = row["staging_id"].lower()
        if staging_id in discovery_by_id:
            errors.append("harvest_discovery_duplicate")
        discovery_by_id[staging_id] = row
    entry_by_id: dict[str, dict[str, Any]] = {}
    for row in entries:
        if not isinstance(row, dict) or not isinstance(row.get("staging_id"), str):
            errors.append("harvest_entry_invalid")
            continue
        staging_id = row["staging_id"].lower()
        if staging_id in entry_by_id:
            errors.append("harvest_entry_duplicate")
        entry_by_id[staging_id] = row
    outcome_by_institution = {
        str(row.get("institution_id", "")).lower(): row.get("result")
        for row in institutions if isinstance(row, dict)
    }
    if set(entry_by_id) - set(discovery_by_id):
        errors.append("harvest_entry_without_discovery")
    if set(protected) & (set(discovery_by_id) | set(entry_by_id)):
        errors.append("protected_staging_row_entered_manifest")
    if set(after) - set(before) - set(discovery_by_id):
        errors.append("harvest_new_row_outside_manifest")

    for staging_id, prior in before.items():
        current = after.get(staging_id)
        if current is None:
            continue
        discovery = discovery_by_id.get(staging_id)
        entry = entry_by_id.get(staging_id)
        if staging_id in protected:
            if discovery is not None or entry is not None:
                errors.append("protected_staging_row_entered_manifest")
            if any(prior.get(field) != current.get(field) for field in _POST_HARVEST_FIELDS):
                errors.append("protected_staging_binding_changed")
            continue
        if discovery is None:
            if any(prior.get(field) != current.get(field) for field in _POST_HARVEST_FIELDS):
                errors.append("staging_row_changed_outside_manifest")
            continue
        initial_status = prior.get("status")
        prior_url_digest = _url_digest(prior.get("url"))
        if (
            str(discovery.get("institution_id", "")).lower()
            != str(prior.get("institution_id", "")).lower()
            or discovery.get("initial_status") != initial_status
            or prior_url_digest is None
            or discovery.get("url_sha256") != prior_url_digest
        ):
            errors.append("harvest_discovery_prior_binding_mismatch")
        if initial_status == "processed":
            if (
                discovery.get("kind") != "refresh_existing"
                or discovery.get("content_sha256") != prior.get("content_hash")
                or not isinstance(discovery.get("course_id"), str)
            ):
                errors.append("processed_refresh_prior_binding_invalid")
        elif initial_status == "discovered":
            if discovery.get("kind") not in {"new_discovery", "refresh_existing"}:
                errors.append("discovered_row_kind_invalid")
        else:
            errors.append("protected_or_unknown_status_entered_discovery")
            continue

        if current.get("status") == "pending":
            if entry is None:
                errors.append("pending_staging_row_without_manifest_entry")
                continue
            current_url_digest = _url_digest(current.get("url"))
            if (
                str(entry.get("institution_id", "")).lower()
                != str(prior.get("institution_id", "")).lower()
                or prior_url_digest is None
                or entry.get("url_sha256") != prior_url_digest
                or current_url_digest != prior_url_digest
                or entry.get("kind") != discovery.get("kind")
                or entry.get("course_id") != discovery.get("course_id")
                or entry.get("content_sha256") != current.get("content_hash")
                or not isinstance(current.get("content_hash"), str)
                or len(current.get("content_hash", "")) != 64
            ):
                errors.append("pending_staging_manifest_entry_mismatch")
            if initial_status == "processed" and any(
                prior.get(field) != current.get(field)
                for field in ("id", "institution_id", "url", "canonical_url", "effective_url")
            ):
                errors.append("processed_refresh_identity_changed")
            if initial_status == "processed" and current.get("content_hash") == prior.get("content_hash"):
                errors.append("unchanged_processed_row_requeued")
        elif current.get("status") == "processed":
            if initial_status != "processed" or current.get("content_hash") != prior.get("content_hash") or entry is not None:
                errors.append("processed_row_changed_without_pending_lineage")
        elif current.get("status") == "discovered":
            if entry is not None or initial_status != "discovered":
                errors.append("unfinished_discovery_state_mismatch")
            elif staging_id not in covered_source_ids and outcome_by_institution.get(str(prior.get("institution_id", "")).lower()) not in {
                "partial", "blocked", "deferred"
            }:
                errors.append("unfinished_discovery_without_controlled_stop")
            elif any(
                prior.get(field) != current.get(field)
                for field in _POST_HARVEST_FIELDS if field != "status"
            ):
                errors.append("unfinished_discovery_identity_changed")
        else:
            errors.append("harvest_final_staging_status_invalid")

    # Rows inserted during this pass have no prior state and must be backed by
    # an exact discovery record, with a manifest entry if promoted to pending.
    for staging_id in set(after) - set(before):
        current = after[staging_id]
        discovery = discovery_by_id.get(staging_id)
        entry = entry_by_id.get(staging_id)
        if (
            discovery is None
            or discovery.get("initial_status") != "discovered"
            or discovery.get("kind") not in {"new_discovery", "refresh_existing"}
            or str(discovery.get("institution_id", "")).lower()
            != str(current.get("institution_id", "")).lower()
            or discovery.get("url_sha256") != _url_digest(current.get("url"))
        ):
            errors.append("new_staging_row_manifest_binding_invalid")
            continue
        if current.get("status") == "pending":
            if entry is None or entry.get("content_sha256") != current.get("content_hash"):
                errors.append("new_pending_staging_entry_missing_or_drifted")
        elif current.get("status") != "discovered" or entry is not None:
            errors.append("new_staging_state_invalid")

    return sorted(set(errors))


def validate_manifest_lineage(
    manifest: dict[str, Any],
    *,
    staging_rows: list[dict[str, Any]],
    cleansed_rows: list[dict[str, Any]],
    enriched_rows: list[dict[str, Any]],
    courses: list[dict[str, Any]],
    editorial_states: list[dict[str, Any]],
    baseline_courses: list[dict[str, Any]] | None = None,
    baseline_editorial_states: list[dict[str, Any]] | None = None,
    public_course_ids: set[str] | None = None,
    require_real_provider: bool = False,
    baseline_cleansed: list[dict[str, Any]] | None = None,
    baseline_enriched: list[dict[str, Any]] | None = None,
) -> list[str]:
    """Return fixed codes unless every persisted entry has exact lineage.

    `staging_rows` must contain the exact rows referenced by discovery_rows.
    `courses` must include every row returned by the identity-alias lookup for
    each enriched URL, including matches owned by a different institution.
    """
    errors: list[str] = []
    entries = manifest.get("entries")
    discoveries = manifest.get("discovery_rows")
    institutions = manifest.get("institutions")
    if not isinstance(entries, list) or not isinstance(discoveries, list) or not isinstance(institutions, list):
        return ["manifest_shape_invalid"]

    def index_rows(rows: list[dict[str, Any]], key: str) -> dict[str, list[dict[str, Any]]]:
        indexed: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in rows:
            if isinstance(row, dict) and row.get(key) is not None:
                indexed[str(row[key]).lower()].append(row)
        return indexed

    entry_by_id: dict[str, dict[str, Any]] = {}
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("staging_id"), str):
            return ["manifest_entry_invalid"]
        staging_id = entry["staging_id"].lower()
        if staging_id in entry_by_id:
            errors.append("manifest_entry_duplicate")
        entry_by_id[staging_id] = entry

    discovery_by_id: dict[str, dict[str, Any]] = {}
    for discovery in discoveries:
        if not isinstance(discovery, dict) or not isinstance(discovery.get("staging_id"), str):
            return ["manifest_discovery_invalid"]
        staging_id = discovery["staging_id"].lower()
        if staging_id in discovery_by_id:
            errors.append("manifest_discovery_duplicate")
        discovery_by_id[staging_id] = discovery

    raw_by_id = index_rows(staging_rows, "id")
    redirect_errors = validate_redirect_coverage(
        manifest,
        staging_rows,
        cleansed_rows=cleansed_rows,
        enriched_rows=enriched_rows,
        courses=courses,
        editorial_states=editorial_states,
    )
    errors.extend(redirect_errors)
    covered_source_ids = {x["source_staging_id"] for x in manifest.get("redirect_course_coverage", [])}
    covered_target_ids = {x["target_staging_id"] for x in manifest.get("redirect_course_coverage", [])}
    covered_alias_staging_ids = set()
    if not redirect_errors:
        for record in manifest.get("scheduled_alias_redirect_coverage", []):
            if isinstance(record, dict):
                covered_alias_staging_ids.update(
                    str(record.get(field) or "").lower()
                    for field in ("source_staging_id", "target_staging_id")
                    if record.get(field)
                )
    clean_by_staging = index_rows(cleansed_rows, "staging_id")
    enriched_by_clean = index_rows(enriched_rows, "cleansed_id")
    states_by_course = index_rows(editorial_states, "course_id")
    baseline_by_course = index_rows(baseline_editorial_states or [], "course_id")
    baseline_courses_by_id = index_rows(baseline_courses or [], "id")
    outcome_by_institution = {
        str(row.get("institution_id", "")).lower(): row.get("result")
        for row in institutions if isinstance(row, dict)
    }

    expected_entry_ids: set[str] = set()
    for staging_id, discovery in discovery_by_id.items():
        raw_matches = raw_by_id.get(staging_id, [])
        if len(raw_matches) != 1:
            errors.append("discovery_staging_missing_or_duplicate")
            continue
        raw = raw_matches[0]
        institution_id = str(discovery.get("institution_id", "")).lower()
        if str(raw.get("institution_id", "")).lower() != institution_id:
            errors.append("discovery_staging_owner_mismatch")
        try:
            if url_sha256(str(raw.get("url") or "")) != discovery.get("url_sha256"):
                errors.append("discovery_staging_url_mismatch")
        except (TypeError, ValueError):
            errors.append("discovery_staging_url_invalid")

        initial_status = discovery.get("initial_status")
        final_status = raw.get("status")
        current_entry = entry_by_id.get(staging_id)
        should_have_entry = False
        if initial_status == "processed":
            prior_hash = discovery.get("content_sha256")
            current_hash = raw.get("content_hash")
            if final_status == "discarded" and current_entry is not None and _terminal_reason(raw):
                should_have_entry = True
            elif current_hash == prior_hash:
                if final_status != "processed":
                    errors.append("unchanged_processed_state_changed")
            elif isinstance(current_hash, str) and final_status == "processed":
                should_have_entry = True
            else:
                errors.append("processed_refresh_outcome_unproven")
        elif initial_status == "discovered":
            if final_status == "processed":
                should_have_entry = True
            elif final_status in {"discarded", "skipped"}:
                should_have_entry = current_entry is not None
                if not (_terminal_reason(raw) or raw.get("processing_error")):
                    errors.append("terminal_rejection_reason_missing")
            elif final_status in {"pending", "discovered"}:
                outcome = outcome_by_institution.get(institution_id)
                if staging_id not in covered_source_ids and outcome not in {"partial", "blocked", "deferred"}:
                    errors.append("unfinished_discovery_without_controlled_stop")
            else:
                errors.append("discovery_final_state_unsupported")
        else:
            errors.append("discovery_initial_state_unsupported")

        if should_have_entry:
            expected_entry_ids.add(staging_id)
        if should_have_entry != (current_entry is not None):
            errors.append("manifest_entry_set_mismatch")
        if current_entry is not None and (
            str(current_entry.get("institution_id", "")).lower() != institution_id
            or current_entry.get("course_id") != discovery.get("course_id")
            or current_entry.get("kind") != discovery.get("kind")
            or current_entry.get("content_sha256") != raw.get("content_hash")
        ):
            errors.append("manifest_entry_discovery_binding_mismatch")

    if set(entry_by_id) != expected_entry_ids:
        errors.append("manifest_entry_set_mismatch")
    if set(raw_by_id) != set(discovery_by_id):
        errors.append("staging_scope_differs_from_discoveries")
    if set(clean_by_staging) - set(entry_by_id) - covered_target_ids - covered_alias_staging_ids:
        errors.append("cleansed_row_outside_manifest")
    if set(enriched_by_clean) - {
        str(row.get("id", "")).lower() for values in clean_by_staging.values() for row in values
    }:
        errors.append("enriched_row_outside_manifest")

    public_ids = {value.lower() for value in (public_course_ids or set())}
    for staging_id, entry in entry_by_id.items():
        raw_matches = raw_by_id.get(staging_id, [])
        clean_matches = clean_by_staging.get(staging_id, [])
        if len(raw_matches) == 1 and raw_matches[0].get("status") == "discarded":
            raw = raw_matches[0]
            if (not _terminal_reason(raw) or raw.get("content_hash") != entry.get("content_sha256")
                or raw.get("institution_id") != entry.get("institution_id")
                or _url_digest(raw.get("url")) != entry.get("url_sha256")):
                errors.append("terminal_rejection_binding_invalid")
            prior_clean = [x for x in (baseline_cleansed or []) if x.get("staging_id") == staging_id]
            prior_ids = {x["id"] for x in prior_clean}
            current_enriched = [x for x in enriched_rows if x.get("cleansed_id") in prior_ids]
            prior_enriched = [x for x in (baseline_enriched or []) if x.get("cleansed_id") in prior_ids]
            def identities(rows, fields):
                return sorted([{k:x.get(k) for k in fields} for x in rows], key=lambda x:x["id"])
            if identities(prior_clean, ("id","staging_id","institution_id","url","status")) != identities(clean_matches, ("id","staging_id","institution_id","url","status")):
                errors.append("terminal_rejection_old_cleansed_changed")
            if identities(prior_enriched, ("id","cleansed_id","institution_id","url","status")) != identities(current_enriched, ("id","cleansed_id","institution_id","url","status")):
                errors.append("terminal_rejection_old_enriched_changed")
            continue
        if len(raw_matches) != 1 or len(clean_matches) != 1:
            errors.append("cleansed_lineage_not_one_to_one")
            continue
        raw = raw_matches[0]
        clean = clean_matches[0]
        institution_id = str(entry.get("institution_id", "")).lower()
        if (
            str(raw.get("institution_id", "")).lower() != institution_id
            or raw.get("status") != "processed"
            or raw.get("content_hash") != entry.get("content_sha256")
            or url_sha256(str(raw.get("url") or "")) != entry.get("url_sha256")
        ):
            errors.append("entry_staging_binding_mismatch")
        if (
            str(clean.get("institution_id", "")).lower() != institution_id
            or clean.get("status") != "enriched"
        ):
            errors.append("entry_cleansed_owner_or_state_mismatch")
        try:
            clean_digest = cleansed_url_sha256_for_record(
                str(clean.get("url") or ""),
                effective_url=clean.get("effective_url"),
                canonical_url=clean.get("canonical_url"),
            )
        except (TypeError, ValueError):
            clean_digest = None
        if clean_digest != entry.get("cleansed_url_sha256"):
            errors.append("entry_cleansed_url_mismatch")

        clean_id = str(clean.get("id", "")).lower()
        matching_enriched = enriched_by_clean.get(clean_id, [])
        if len(matching_enriched) != 1:
            errors.append("enriched_lineage_not_one_to_one")
            continue
        enriched = matching_enriched[0]
        if (
            str(enriched.get("institution_id", "")).lower() != institution_id
            or enriched.get("status") != "synced"
        ):
            errors.append("entry_enriched_owner_or_state_mismatch")
        if require_real_provider:
            provider = enriched.get("provider_used")
            provider_name = str(provider or "").split("|", 1)[0].strip().casefold()
            if enriched.get("is_mock_data") is not False or provider_name not in {"openai", "cloudflare"}:
                errors.append("entry_provider_not_real")
        try:
            enriched_identity = course_identity_url(str(enriched.get("url") or ""))
        except (TypeError, ValueError):
            enriched_identity = None
        try:
            matching_courses = [
                course for course in courses
                if course_identity_url(str(course.get("url") or "")) == enriched_identity
            ] if enriched_identity is not None else []
        except (TypeError, ValueError):
            matching_courses = []
        if len(matching_courses) != 1:
            errors.append("course_identity_missing_or_ambiguous")
            continue
        course = matching_courses[0]
        course_id = str(course.get("id", "")).lower()
        if str(course.get("institution_id", "")).lower() != institution_id:
            errors.append("course_owner_mismatch")
        expected_course_id = entry.get("course_id")
        if expected_course_id is not None and course_id != str(expected_course_id).lower():
            errors.append("existing_course_id_changed")
        if expected_course_id is None and course_id in public_ids:
            errors.append("new_course_public_leak")

        state_matches = states_by_course.get(course_id, [])
        if len(state_matches) != 1:
            errors.append("course_editorial_state_missing_or_ambiguous")
            continue
        state = state_matches[0]
        if expected_course_id is None:
            if state.get("editorial_status") != "pending_review":
                errors.append("new_course_not_pending_review")
        else:
            baseline_course_matches = baseline_courses_by_id.get(course_id, [])
            if len(baseline_course_matches) != 1:
                errors.append("existing_course_baseline_missing_or_ambiguous")
            elif any(
                course.get(field) != baseline_course_matches[0].get(field)
                for field in ("institution_id", "url", "is_active", "is_verified", "last_404_at")
            ):
                errors.append("existing_course_identity_or_editorial_gate_changed")
            baseline_matches = baseline_by_course.get(course_id, [])
            if len(baseline_matches) != 1:
                errors.append("existing_editorial_baseline_missing_or_ambiguous")
                continue
            baseline = baseline_matches[0]
            if any(state.get(field) != baseline.get(field) for field in _PRESERVED_EDITORIAL_FIELDS):
                errors.append("existing_editorial_state_changed")
            manual_fields = set((baseline.get("manual_overrides") or {}).keys())
            manual_fields.update(
                field for field, source in (baseline.get("field_sources") or {}).items()
                if source == "manual_override"
            )
            for column in ("field_sources", "field_timestamps"):
                before = baseline.get(column) or {}
                after = state.get(column) or {}
                if any(after.get(field) != before.get(field) for field in manual_fields):
                    errors.append("existing_manual_field_lineage_changed")

    return sorted(set(errors))


def validate_staging_scope(
    baseline_rows: list[dict[str, Any]],
    current_rows: list[dict[str, Any]],
    manifest: dict[str, Any],
) -> list[str]:
    """Fail if rows outside the selected manifest changed or disappeared."""
    errors: list[str] = []
    discovery_rows = manifest.get("discovery_rows")
    if not isinstance(discovery_rows, list):
        return ["manifest_discovery_invalid"]
    manifested = {
        str(row.get("staging_id", "")).lower(): row
        for row in discovery_rows
        if isinstance(row, dict) and isinstance(row.get("staging_id"), str)
    }
    before: dict[str, list[dict[str, Any]]] = defaultdict(list)
    after: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in baseline_rows:
        if isinstance(row, dict) and row.get("id") is not None:
            before[str(row["id"]).lower()].append(row)
    for row in current_rows:
        if isinstance(row, dict) and row.get("id") is not None:
            after[str(row["id"]).lower()].append(row)
    if any(len(rows) != 1 for rows in before.values()):
        errors.append("baseline_staging_identity_ambiguous")
    if any(len(rows) != 1 for rows in after.values()):
        errors.append("current_staging_identity_ambiguous")
    if not set(before).issubset(after):
        errors.append("baseline_staging_row_missing")
    if set(after) - set(before) - set(manifested):
        errors.append("staging_row_outside_manifest")

    protected = {"pending", "processing", "discarded", "skipped", "error"}
    for staging_id, prior_rows in before.items():
        current_rows_for_id = after.get(staging_id, [])
        if len(prior_rows) != 1 or len(current_rows_for_id) != 1:
            continue
        prior, current = prior_rows[0], current_rows_for_id[0]
        initial_status = prior.get("status")
        discovery = manifested.get(staging_id)
        if initial_status in protected or discovery is None:
            if any(prior.get(field) != current.get(field) for field in _STAGING_IDENTITY_FIELDS):
                errors.append("staging_outside_allowed_transition_changed")
            continue
        if str(discovery.get("institution_id", "")).lower() != str(prior.get("institution_id", "")).lower():
            errors.append("manifest_staging_owner_mismatch")
        if initial_status == "processed":
            if discovery.get("initial_status") != "processed" or discovery.get("kind") != "refresh_existing":
                errors.append("processed_refresh_manifest_binding_invalid")
            rejected = current.get("status") == "discarded" and bool(_terminal_reason(current))
            if (
                (current.get("status") != "processed" and not rejected)
                or str(current.get("institution_id", "")).lower() != str(prior.get("institution_id", "")).lower()
                or current.get("url") != prior.get("url")
            ):
                errors.append("processed_refresh_identity_or_state_changed")
        elif initial_status != "discovered" or discovery.get("initial_status") != "discovered":
            errors.append("discovered_transition_manifest_binding_invalid")

    return sorted(set(errors))


def staging_rows_for_discoveries(
    staging_rows: list[dict[str, Any]], manifest: dict[str, Any]
) -> tuple[list[dict[str, Any]], list[str]]:
    """Select the exact staging rows consumed by manifest-lineage validation.

    Callers must separately run ``validate_staging_scope`` over the complete
    selected-source inventory so unrelated and protected rows are still
    checked for drift. ``validate_manifest_lineage`` intentionally requires
    only the rows explicitly represented in ``discovery_rows``.
    """
    discoveries = manifest.get("discovery_rows")
    if not isinstance(discoveries, list):
        return [], ["manifest_discovery_invalid"]

    expected_ids: set[str] = set()
    errors: list[str] = []
    for discovery in discoveries:
        if not isinstance(discovery, dict) or not isinstance(discovery.get("staging_id"), str):
            errors.append("harvest_discovery_invalid")
            continue
        staging_id = discovery["staging_id"].lower()
        if staging_id in expected_ids:
            errors.append("harvest_discovery_duplicate")
        expected_ids.add(staging_id)

    rows_by_id: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in staging_rows:
        if isinstance(row, dict) and isinstance(row.get("id"), str):
            rows_by_id[row["id"].lower()].append(row)

    for staging_id in expected_ids:
        matches = rows_by_id.get(staging_id, [])
        if not matches:
            errors.append("discovery_staging_missing_or_duplicate")
        elif len(matches) != 1:
            errors.append("discovery_staging_missing_or_duplicate")
    if errors:
        return [], sorted(set(errors))

    return [rows_by_id[staging_id][0] for staging_id in sorted(expected_ids)], []


def validate_successful_source_progress(source_results: list[dict[str, Any]]) -> list[str]:
    """Reject successful source outcomes without both real counters."""
    if not isinstance(source_results, list):
        return ["source_results_invalid"]

    errors: list[str] = []
    for row in source_results:
        if not isinstance(row, dict):
            errors.append("source_result_invalid")
            continue
        if row.get("result") not in {"complete", "no_op"}:
            continue
        requests = row.get("http_requests")
        unique_urls = row.get("unique_urls")
        if isinstance(requests, bool) or not isinstance(requests, int) or requests <= 0:
            errors.append("source_real_http_progress_missing")
        elif requests > FG2_LIMITS["max_http_requests_per_institution"]:
            errors.append("source_http_budget_exceeded")
        if isinstance(unique_urls, bool) or not isinstance(unique_urls, int) or unique_urls <= 0:
            errors.append("source_real_url_progress_missing")
        elif unique_urls > FG2_LIMITS["max_urls_per_institution"]:
            errors.append("source_url_budget_exceeded")
    return sorted(set(errors))


def is_justified_empty_manifest(manifest: dict[str, Any]) -> bool:
    """Accept only a real, evidenced no-op; never treat blocked work as success."""
    entries = manifest.get("entries")
    outcomes = manifest.get("institutions")
    if entries != [] or not isinstance(outcomes, list) or not outcomes:
        return False
    for outcome in outcomes:
        if not isinstance(outcome, dict):
            return False
        if outcome.get("result") != "no_op" or outcome.get("result_reason") not in {
            "successful_fetch_no_new_course_rows",
            "successful_refresh_content_unchanged",
        }:
            return False
        if (
            isinstance(outcome.get("http_requests"), bool)
            or not isinstance(outcome.get("http_requests"), int)
            or outcome["http_requests"] <= 0
            or isinstance(outcome.get("unique_urls"), bool)
            or not isinstance(outcome.get("unique_urls"), int)
            or outcome["unique_urls"] <= 0
        ):
            return False
    return True


def validate_real_source_coverage(
    source_results: list[dict[str, Any]],
    selected_institution_ids: set[str],
    *,
    expected_source_count: int | None = None,
) -> list[str]:
    """Require real progress from every source in the actual selector result.

    A justified no-op is successful work only when the harvester records a
    successful fetch/refresh reason and non-zero HTTP and URL counts. Blocked,
    deferred, partial, and unsubstantiated no-op outcomes remain incomplete.
    The selected set is authoritative; a fixed institution count would reject
    legitimate natural rotation/exclusions. A caller may provide an explicit
    count only for a separate, pinned historical fixture.
    """
    errors: list[str] = []
    if not isinstance(source_results, list):
        return ["source_results_invalid"]
    expected = {str(value).lower() for value in selected_institution_ids}
    if expected_source_count is not None and len(expected) != expected_source_count:
        errors.append("selected_source_count_mismatch")

    actual: set[str] = set()
    for row in source_results:
        if not isinstance(row, dict):
            errors.append("source_result_invalid")
            continue
        institution_id = str(row.get("institution_id") or row.get("id") or "").lower()
        if not institution_id:
            errors.append("source_result_identity_missing")
            continue
        if institution_id in actual:
            errors.append("source_result_identity_duplicate")
        actual.add(institution_id)

        result = row.get("result")
        reason = row.get("result_reason")
        if result not in {"complete", "no_op"}:
            errors.append("source_did_not_complete")
        elif result == "no_op" and reason not in {
            "successful_fetch_no_new_course_rows",
            "successful_refresh_content_unchanged",
        }:
            errors.append("source_noop_unjustified")
        requests = row.get("http_requests")
        unique_urls = row.get("unique_urls")
        if isinstance(requests, bool) or not isinstance(requests, int) or requests <= 0:
            errors.append("source_real_http_progress_missing")
        elif requests > FG2_LIMITS["max_http_requests_per_institution"]:
            errors.append("source_http_budget_exceeded")
        if isinstance(unique_urls, bool) or not isinstance(unique_urls, int) or unique_urls <= 0:
            errors.append("source_real_url_progress_missing")
        elif unique_urls > FG2_LIMITS["max_urls_per_institution"]:
            errors.append("source_url_budget_exceeded")

    if actual != expected:
        errors.append("source_result_set_mismatch")
    return sorted(set(errors))


def source_coverage_evidence(
    provider_boundary: str,
    coverage_errors: list[str],
    *,
    real_egress_enabled: bool,
) -> tuple[str, str]:
    """Separate a valid source manifest from evidence of real-site traffic.

    Fixture or stored-response replays can satisfy the same source/progress
    contract, but they cannot establish that public sites were reached. A real
    coverage claim therefore requires the guarded real-egress process context
    as well as a clean source-result check.
    """
    manifest_status = "PASS" if not coverage_errors else "NOT_PROVEN"
    real_status = (
        "PASS"
        if provider_boundary == "real_external" and real_egress_enabled and not coverage_errors
        else "NOT_PROVEN"
    )
    return manifest_status, real_status
