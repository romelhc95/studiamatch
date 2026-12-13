"""Audit two offline windows without converting synthetic evidence into C08 acceptance."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys

from scripts.core.fg2_bounded_run import (
    url_sha256,
    validate_scheduled_alias_redirect_coverage_record,
)


def fail(code: str, **details: object) -> None:
    suffix = "".join(f"|{key}={value}" for key, value in sorted(details.items()))
    raise SystemExit(f"phase=fg2_offline_continuation_audit|result=FAIL|code={code}{suffix}")


def read_json(path: str) -> dict:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        fail("input_json_invalid")
    if not isinstance(value, dict):
        fail("input_json_shape_invalid")
    return value


def admin_terminal(path: str, expected_result: str, expected_coverage: str) -> str:
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    if expected_result == "FAIL":
        exact = "phase=fg2_291_admin|result=FAIL|code=offline_manifest_coverage_source_did_not_complete"
        if exact not in lines:
            fail("first_strict_admin_result_changed")
        return exact
    summary = next((line for line in reversed(lines) if line.startswith("phase=fg2_291_postflight|")), "")
    if f"|result=PASS|" not in summary or f"|selected_source_manifest_coverage={expected_coverage}|" not in summary:
        fail("second_strict_admin_not_terminal_pass")
    return summary


def event_requests(path: str) -> list[dict[str, object]]:
    requests: list[dict[str, object]] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            fail("harvest_event_invalid")
        if not isinstance(row, dict) or row.get("boundary") != "harvester_budget":
            continue
        host = row.get("host")
        path_part = row.get("path")
        query = row.get("query")
        status = row.get("status")
        if not isinstance(host, str) or not isinstance(path_part, str) or not path_part.startswith("/"):
            fail("harvest_event_url_identity_missing")
        if query is not None and not isinstance(query, str):
            fail("harvest_event_query_invalid")
        if isinstance(status, bool) or not isinstance(status, int) or not 100 <= status <= 599:
            fail("harvest_event_status_invalid")
        url = "https://" + host + path_part + (("?" + query) if query else "")
        try:
            digest = url_sha256(url)
        except Exception:
            fail("harvest_event_url_invalid")
        requests.append({"url_sha256": digest, "status": status, "url": url})
    return requests


def _is_sha256(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(char in "0123456789abcdef" for char in value)
    )


def validate_runtime_selector_evidence(
    evidence_path: str,
    *,
    selector_path: str,
    selector: dict,
) -> dict[str, object]:
    """Validate the retained pre-egress attestation against the selector bytes."""
    path = Path(evidence_path)
    if path.is_symlink() or not path.is_file():
        fail("runtime_selector_evidence_missing_or_unsafe")
    evidence = read_json(str(path))
    schema_one_fields = {
        "schema_version", "result", "clock_mode", "external_requests", "as_of",
        "selected_source_ids", "selector_sha256", "selection_binding_sha256",
    }
    selector_file = Path(selector_path)
    try:
        selector_sha = hashlib.sha256(selector_file.read_bytes()).hexdigest()
    except OSError:
        fail("runtime_selector_plan_unreadable")
    fixture_clock = selector.get("fixture_clock")
    selected = selector.get("selected")
    if not isinstance(fixture_clock, dict) or not isinstance(selected, list):
        fail("runtime_selector_plan_invalid")
    selected_ids = [
        str(row.get("institution_id") or "").lower()
        for row in selected if isinstance(row, dict)
    ]
    if len(selected_ids) != len(selected) or not selected_ids or any(not value for value in selected_ids):
        fail("runtime_selector_plan_identity_invalid")
    if len(set(selected_ids)) != len(selected_ids):
        fail("runtime_selector_plan_identity_duplicated")
    schema_version = evidence.get("schema_version")
    if isinstance(schema_version, bool) or not isinstance(schema_version, int):
        fail("runtime_selector_evidence_binding_invalid")
    expected_fields = schema_one_fields
    binding_ok = _is_sha256(evidence.get("selection_binding_sha256"))
    if schema_version == 1:
        # Retained schema-v1 producer (run_entrypoint.py in the 884e514
        # capture) bound the complete ordered runtime tuple list.  Verify the
        # digest, rather than accepting any syntactically valid SHA-256 value.
        legacy_binding = []
        for row in selected:
            if not isinstance(row, dict):
                fail("runtime_selector_plan_identity_invalid")
            institution_id = str(row.get("institution_id") or "").lower()
            slug = row.get("slug")
            profile_sha = row.get("profile_sha256")
            seed_sha = row.get("seed_sha256")
            seed_urls = row.get("seed_urls")
            if (
                not institution_id
                or not isinstance(slug, str)
                or not slug
                or not _is_sha256(profile_sha)
                or not _is_sha256(seed_sha)
                or not isinstance(seed_urls, list)
                or not seed_urls
                or any(not isinstance(url, str) or not url.strip() for url in seed_urls)
            ):
                fail("runtime_selector_plan_identity_invalid")
            legacy_binding.append((institution_id, slug, profile_sha, seed_sha, seed_urls))
        legacy_binding_raw = json.dumps(
            legacy_binding, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        binding_ok = (
            binding_ok
            and evidence.get("selection_binding_sha256")
            == hashlib.sha256(legacy_binding_raw).hexdigest()
        )
    if schema_version == 2:
        expected_fields = schema_one_fields | {"selection_binding_algorithm"}
        binding_payload = {
            "as_of": evidence.get("as_of"),
            "schema_version": 2,
            "selected_source_ids": evidence.get("selected_source_ids"),
            "selector_sha256": evidence.get("selector_sha256"),
        }
        binding_raw = json.dumps(
            binding_payload, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        binding_ok = (
            evidence.get("selection_binding_algorithm") == "sha256-canonical-json-v1"
            and evidence.get("selection_binding_sha256") == hashlib.sha256(binding_raw).hexdigest()
        )
    if (
        schema_version not in {1, 2}
        or set(evidence) != expected_fields
        or evidence.get("result") != "PASS"
        or evidence.get("clock_mode") != "explicit_as_of"
        or isinstance(evidence.get("external_requests"), bool)
        or evidence.get("external_requests") != 0
        or evidence.get("as_of") != fixture_clock.get("as_of")
        or evidence.get("as_of") != selector.get("selector_profile_snapshot_at")
        or evidence.get("selected_source_ids") != selected_ids
        or evidence.get("selector_sha256") != selector_sha
        or not binding_ok
    ):
        fail("runtime_selector_evidence_binding_invalid")
    return {
        "evidence_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "selector_sha256": selector_sha,
        "as_of": str(evidence["as_of"]),
        "selected_source_ids": selected_ids,
        "selection_binding_sha256": str(evidence["selection_binding_sha256"]),
        "selection_binding_validation": (
            "retained_v1_runtime_tuple_list_sha256_verified"
            if schema_version == 1
            else "canonical_json_sha256_verified"
        ),
        "external_requests": 0,
    }


def validate_continued_source_detail_refetches(
    *,
    first: dict,
    second: dict,
    continued_source_ids: set[str],
    second_selected_source_ids: set[str],
    second_events_path: str,
) -> dict[str, int]:
    """Reject direct refetches for a continued source; allow only proven redirect targets."""
    first_entries = first.get("entries")
    second_entries = second.get("entries")
    second_discoveries = second.get("discovery_rows")
    alias_records = second.get("scheduled_alias_redirect_coverage")
    resolutions = second.get("resolved_staging_aliases")
    if not all(isinstance(value, list) for value in (
        first_entries, second_entries, second_discoveries, alias_records, resolutions,
    )):
        fail("continuation_refetch_manifest_shape_invalid")

    completed_by_url: dict[str, dict[str, dict]] = {}
    for row in first_entries:
        if not isinstance(row, dict):
            fail("completed_entry_shape_invalid")
        owner_id = str(row.get("institution_id") or "").lower()
        url_digest = str(row.get("url_sha256") or "").lower()
        staging_id = str(row.get("staging_id") or "").lower()
        if not owner_id or not staging_id or not _is_sha256(url_digest):
            fail("completed_entry_identity_invalid")
        owner_rows = completed_by_url.setdefault(url_digest, {})
        if owner_id in owner_rows:
            fail("completed_entry_identity_ambiguous", url_sha256=url_digest)
        owner_rows[owner_id] = row

    discovery_by_id: dict[str, dict] = {}
    discoveries_by_owner_url: dict[tuple[str, str], list[dict]] = {}
    for row in second_discoveries:
        if not isinstance(row, dict):
            fail("continuation_discovery_shape_invalid")
        staging_id = str(row.get("staging_id") or "").lower()
        owner_id = str(row.get("institution_id") or "").lower()
        url_digest = str(row.get("url_sha256") or "").lower()
        if not staging_id or not owner_id or not _is_sha256(url_digest) or staging_id in discovery_by_id:
            fail("continuation_discovery_identity_ambiguous")
        discovery_by_id[staging_id] = row
        discoveries_by_owner_url.setdefault((owner_id, url_digest), []).append(row)

    requests = event_requests(second_events_path)
    continued_repeats: list[tuple[int, str, dict]] = []
    other_completed_reselection_count = 0
    for index, request in enumerate(requests):
        url_digest = str(request["url_sha256"])
        prior_owners = completed_by_url.get(url_digest, {})
        if len(prior_owners) > 1:
            fail("completed_url_owner_ambiguous", url_sha256=url_digest)
        matching_continued_owners = set(prior_owners) & continued_source_ids
        if matching_continued_owners:
            owner_id = next(iter(matching_continued_owners))
            continued_repeats.append((index, owner_id, prior_owners[owner_id]))
        elif prior_owners:
            owner_id, completed_entry = next(iter(prior_owners.items()))
            matching_discoveries = [
                row
                for row in discoveries_by_owner_url.get((owner_id, url_digest), [])
                if str(row.get("staging_id") or "").lower()
                == str(completed_entry.get("staging_id") or "").lower()
            ]
            if owner_id not in second_selected_source_ids or len(matching_discoveries) != 1:
                fail("completed_source_natural_reselection_not_bound", url_sha256=url_digest)
            other_completed_reselection_count += 1

    validated_redirect_target_events: set[int] = set()
    used_redirect_records: set[int] = set()

    for event_index, owner_id, completed_entry in continued_repeats:
        candidates: list[tuple[int, dict]] = []
        for record_index, record in enumerate(alias_records):
            if not isinstance(record, dict):
                continue
            source_id = str(record.get("source_staging_id") or "").lower()
            target_id = str(record.get("target_staging_id") or "").lower()
            if (
                str(record.get("institution_id") or "").lower() != owner_id
                or target_id != str(completed_entry.get("staging_id") or "").lower()
                or str(record.get("target_url_sha256") or "").lower() != str(completed_entry.get("url_sha256") or "").lower()
            ):
                continue
            source = discovery_by_id.get(source_id)
            if (
                source is None
                or str(source.get("institution_id") or "").lower() != owner_id
                or str(source.get("url_sha256") or "").lower() != str(record.get("source_url_sha256") or "").lower()
            ):
                continue
            try:
                validate_scheduled_alias_redirect_coverage_record(
                    record,
                    resolutions=resolutions,
                    entries=second_entries,
                    discovery_rows=second_discoveries,
                )
            except Exception:
                continue
            observation = record.get("redirect_observation")
            hops = observation.get("hops") if isinstance(observation, dict) else None
            if (
                not isinstance(hops, list)
                or not hops
                or any(not isinstance(hop, dict) for hop in hops)
                or hops[-1].get("to_url_sha256") != str(completed_entry.get("url_sha256") or "").lower()
            ):
                continue
            start_index = event_index - len(hops)
            if start_index < 0:
                continue
            matched = True
            for offset, hop in enumerate(hops):
                status_code = hop.get("status_code")
                if isinstance(status_code, bool) or not isinstance(status_code, int) or not 300 <= status_code < 400:
                    matched = False
                    break
                source_event = requests[start_index + offset]
                target_event = requests[start_index + offset + 1]
                if (
                    source_event.get("url_sha256") != hop.get("from_url_sha256")
                    or source_event.get("status") != status_code
                    or target_event.get("url_sha256") != hop.get("to_url_sha256")
                ):
                    matched = False
                    break
            if matched and 200 <= int(requests[event_index].get("status") or 0) < 300:
                candidates.append((record_index, record))
        if len(candidates) != 1:
            fail("continued_completed_url_refetch_not_bound_to_unique_redirect", url_sha256=str(requests[event_index]["url_sha256"]))
        if event_index in validated_redirect_target_events:
            fail("continued_redirect_target_event_claimed_twice")
        record_index, _ = candidates[0]
        if record_index in used_redirect_records:
            fail("continued_redirect_receipt_reused")
        used_redirect_records.add(record_index)
        validated_redirect_target_events.add(event_index)

    unbound = [index for index, _, _ in continued_repeats if index not in validated_redirect_target_events]
    if unbound:
        fail("completed_detail_url_refetched_for_continued_source", count=len(unbound))
    return {
        "continued_source_direct_refetch_count": 0,
        "validated_redirect_target_reuse_count": len(validated_redirect_target_events),
        "completed_source_natural_reselection_count": other_completed_reselection_count,
    }


def deferred_terminal_coverage(
    checkpoint: dict,
    first: dict,
    second: dict,
    deferred_source_ids: set[str],
    next_window_pending_ids: set[str] | None = None,
) -> tuple[set[str], set[str], dict[str, str]]:
    """Account for every deferred identity by an exact entry or validated alias receipt."""
    uncovered_values = checkpoint.get("deferred_uncovered_staging_ids")
    pending_values = checkpoint.get("pending_staging_ids")
    if not isinstance(uncovered_values, list) or not uncovered_values:
        fail("deferred_uncovered_ids_missing")
    if not isinstance(pending_values, list):
        fail("pending_staging_ids_invalid")

    def normalized_ids(values: list, code: str) -> set[str]:
        result: set[str] = set()
        for value in values:
            item = str(value or "").lower()
            if not item or item in result:
                fail(code)
            result.add(item)
        return result

    uncovered_ids = normalized_ids(uncovered_values, "deferred_uncovered_identity_invalid")
    pending_ids = normalized_ids(pending_values, "pending_staging_identity_invalid")
    if not pending_ids.issubset(uncovered_ids):
        fail("pending_staging_not_in_deferred_uncovered_set")

    identity_by_id: dict[str, tuple[str, str, str]] = {}
    first_status_by_id: dict[str, str] = {}
    for window, manifest in (("first", first), ("second", second)):
        discovery_rows = manifest.get("discovery_rows")
        if not isinstance(discovery_rows, list):
            fail("manifest_discovery_rows_missing")
        seen_in_manifest: set[str] = set()
        for row in discovery_rows:
            if not isinstance(row, dict):
                continue
            staging_id = str(row.get("staging_id") or "").lower()
            if staging_id not in uncovered_ids:
                continue
            owner_id = str(row.get("institution_id") or "").lower()
            url_digest = str(row.get("url_sha256") or "").lower()
            kind = str(row.get("kind") or "")
            initial_status = str(row.get("initial_status") or "")
            if staging_id in seen_in_manifest:
                fail("deferred_discovery_identity_duplicated", staging_id=staging_id)
            seen_in_manifest.add(staging_id)
            if owner_id not in deferred_source_ids:
                fail("deferred_discovery_owner_changed", staging_id=staging_id)
            if len(url_digest) != 64 or any(ch not in "0123456789abcdef" for ch in url_digest):
                fail("deferred_discovery_url_digest_invalid", staging_id=staging_id)
            if not kind:
                fail("deferred_discovery_kind_missing", staging_id=staging_id)
            observed = (owner_id, url_digest, kind)
            previous = identity_by_id.get(staging_id)
            if previous is not None and previous != observed:
                fail("deferred_discovery_identity_drifted", staging_id=staging_id)
            identity_by_id[staging_id] = observed
            if initial_status not in {"discovered", "pending", "processed"}:
                fail("deferred_discovery_status_not_eligible", staging_id=staging_id)
            if window == "first":
                first_status_by_id[staging_id] = initial_status
    if set(identity_by_id) != uncovered_ids:
        fail(
            "deferred_discovery_identity_missing",
            missing=len(uncovered_ids - set(identity_by_id)),
        )
    if set(first_status_by_id) != uncovered_ids:
        fail("first_window_deferred_discovery_identity_missing")
    expected_pending = {
        staging_id
        for staging_id, status in first_status_by_id.items()
        if status in {"discovered", "pending"}
    }
    if expected_pending != pending_ids:
        fail("checkpoint_pending_status_binding_mismatch")

    claims: dict[str, list[str]] = {staging_id: [] for staging_id in uncovered_ids}
    second_entry_ids: set[str] = set()
    for window, manifest in (("first", first), ("second", second)):
        entries = manifest.get("entries")
        discoveries = manifest.get("discovery_rows")
        resolutions = manifest.get("resolved_staging_aliases", [])
        alias_records = manifest.get("scheduled_alias_redirect_coverage", [])
        if not isinstance(entries, list) or not isinstance(discoveries, list):
            fail("manifest_entries_or_discoveries_invalid")
        if not isinstance(resolutions, list) or not isinstance(alias_records, list):
            fail("scheduled_alias_coverage_shape_invalid")

        for entry in entries:
            if not isinstance(entry, dict):
                continue
            staging_id = str(entry.get("staging_id") or "").lower()
            if window == "second" and staging_id:
                second_entry_ids.add(staging_id)
            if staging_id not in uncovered_ids:
                continue
            expected_owner, expected_url_digest, _ = identity_by_id[staging_id]
            content_digest = str(entry.get("content_sha256") or "").lower()
            if (
                str(entry.get("institution_id") or "").lower() != expected_owner
                or str(entry.get("url_sha256") or "").lower() != expected_url_digest
                or len(content_digest) != 64
                or any(ch not in "0123456789abcdef" for ch in content_digest)
            ):
                fail("deferred_entry_identity_or_content_changed", staging_id=staging_id)
            claims[staging_id].append("manifest_entry")

        for record in alias_records:
            if not isinstance(record, dict):
                fail("scheduled_alias_coverage_record_invalid")
            source_id = str(record.get("source_staging_id") or "").lower()
            if source_id not in uncovered_ids:
                continue
            expected_owner, expected_url_digest, _ = identity_by_id[source_id]
            if (
                str(record.get("institution_id") or "").lower() != expected_owner
                or str(record.get("source_url_sha256") or "").lower() != expected_url_digest
            ):
                fail("deferred_alias_identity_or_owner_changed", staging_id=source_id)
            try:
                validate_scheduled_alias_redirect_coverage_record(
                    record,
                    resolutions=resolutions,
                    entries=entries,
                    discovery_rows=discoveries,
                )
            except Exception:
                fail("deferred_alias_lineage_or_decision_invalid", staging_id=source_id)
            claims[source_id].append("validated_alias_redirect")

    if pending_ids and not pending_ids.issubset(second_entry_ids):
        fail(
            "pending_staging_rows_not_resumed",
            expected=len(pending_ids),
            found=len(pending_ids & second_entry_ids),
        )
    next_window_pending_ids = next_window_pending_ids or set()
    for staging_id, evidence in claims.items():
        if len(evidence) > 1 or (evidence and staging_id in next_window_pending_ids):
            fail(
                "deferred_staging_terminal_coverage_missing_or_ambiguous",
                staging_id=staging_id,
                claims=len(evidence),
            )
        if not evidence and staging_id not in next_window_pending_ids:
            fail(
                "deferred_staging_terminal_coverage_missing_or_ambiguous",
                staging_id=staging_id,
                claims=0,
            )
    coverage_kind = {staging_id: evidence[0] for staging_id, evidence in claims.items() if evidence}
    return uncovered_ids, pending_ids, coverage_kind


def accumulated_terminal_coverage_for_deferred_ids(
    checkpoint_uncovered_ids: set[str],
    first: dict,
    second: dict,
    deferred_source_ids: set[str],
) -> tuple[dict[str, str], set[str]]:
    """Separate terminally evidenced IDs from the checkpoint's raw W3 candidate list."""
    if not checkpoint_uncovered_ids or not deferred_source_ids:
        fail("next_window_uncovered_identity_missing")

    identity_by_id: dict[str, tuple[str, str, str]] = {}
    discovery_count_by_window: dict[str, dict[str, int]] = {"first": {}, "second": {}}
    for window, manifest in (("first", first), ("second", second)):
        discoveries = manifest.get("discovery_rows")
        if not isinstance(discoveries, list):
            fail("manifest_discovery_rows_missing")
        for row in discoveries:
            if not isinstance(row, dict):
                continue
            staging_id = str(row.get("staging_id") or "").lower()
            if staging_id not in checkpoint_uncovered_ids:
                continue
            owner_id = str(row.get("institution_id") or "").lower()
            url_digest = str(row.get("url_sha256") or "").lower()
            kind = str(row.get("kind") or "")
            status = str(row.get("initial_status") or "")
            discovery_count_by_window[window][staging_id] = (
                discovery_count_by_window[window].get(staging_id, 0) + 1
            )
            if owner_id not in deferred_source_ids:
                fail("next_window_discovery_owner_changed", staging_id=staging_id)
            if not _is_sha256(url_digest) or not kind:
                fail("next_window_discovery_identity_invalid", staging_id=staging_id)
            if status not in {"discovered", "pending", "processed"}:
                fail("next_window_discovery_status_not_eligible", staging_id=staging_id)
            observed = (owner_id, url_digest, kind)
            previous = identity_by_id.get(staging_id)
            if previous is not None and previous != observed:
                fail("next_window_discovery_identity_drifted", staging_id=staging_id)
            identity_by_id[staging_id] = observed

    if set(identity_by_id) != checkpoint_uncovered_ids:
        fail(
            "next_window_discovery_identity_missing",
            missing=len(checkpoint_uncovered_ids - set(identity_by_id)),
        )
    if any(count != 1 for count in discovery_count_by_window["second"].values()) or set(
        discovery_count_by_window["second"]
    ) != checkpoint_uncovered_ids:
        fail("next_window_checkpoint_discovery_binding_invalid")
    for staging_id, count in discovery_count_by_window["first"].items():
        if count != 1:
            fail("next_window_prior_discovery_identity_ambiguous", staging_id=staging_id)

    claims: dict[str, list[str]] = {staging_id: [] for staging_id in checkpoint_uncovered_ids}
    for manifest in (first, second):
        entries = manifest.get("entries")
        discoveries = manifest.get("discovery_rows")
        resolutions = manifest.get("resolved_staging_aliases", [])
        alias_records = manifest.get("scheduled_alias_redirect_coverage", [])
        if not all(isinstance(value, list) for value in (entries, discoveries, resolutions, alias_records)):
            fail("next_window_manifest_coverage_shape_invalid")

        for row in entries:
            if not isinstance(row, dict):
                continue
            staging_id = str(row.get("staging_id") or "").lower()
            if staging_id not in checkpoint_uncovered_ids:
                continue
            owner_id, url_digest, _ = identity_by_id[staging_id]
            content_digest = str(row.get("content_sha256") or "").lower()
            if (
                str(row.get("institution_id") or "").lower() != owner_id
                or str(row.get("url_sha256") or "").lower() != url_digest
                or not _is_sha256(content_digest)
            ):
                fail("next_window_entry_identity_or_content_changed", staging_id=staging_id)
            claims[staging_id].append("manifest_entry")

        for record in alias_records:
            if not isinstance(record, dict):
                fail("scheduled_alias_coverage_record_invalid")
            staging_id = str(record.get("source_staging_id") or "").lower()
            if staging_id not in checkpoint_uncovered_ids:
                continue
            owner_id, url_digest, _ = identity_by_id[staging_id]
            if (
                str(record.get("institution_id") or "").lower() != owner_id
                or str(record.get("source_url_sha256") or "").lower() != url_digest
            ):
                fail("next_window_alias_identity_or_owner_changed", staging_id=staging_id)
            try:
                validate_scheduled_alias_redirect_coverage_record(
                    record,
                    resolutions=resolutions,
                    entries=entries,
                    discovery_rows=discoveries,
                )
            except Exception:
                fail("next_window_alias_lineage_or_decision_invalid", staging_id=staging_id)
            claims[staging_id].append("validated_alias_redirect")

    terminal: dict[str, str] = {}
    for staging_id, evidence in claims.items():
        if len(evidence) > 1:
            fail("next_window_terminal_coverage_ambiguous", staging_id=staging_id, claims=len(evidence))
        if evidence:
            terminal[staging_id] = evidence[0]
    unresolved = checkpoint_uncovered_ids - set(terminal)
    return terminal, unresolved


def budget_deferred_second_window(
    *,
    checkpoint_path: str,
    first_checkpoint_path: str,
    second_manifest_path: str,
    second_selector_path: str,
    second_snapshot_path: str,
    second_admin_path: str,
    second_diagnostic_admin_path: str,
    first_deferred_source_ids: set[str],
    first_selected_by_id: dict[str, dict],
    second_selected_by_id: dict[str, dict],
    second_manifest: dict,
) -> tuple[dict, set[str], str, str]:
    strict_summary = admin_terminal(second_admin_path, "FAIL", "NOT_PROVEN")
    diagnostic_lines = Path(second_diagnostic_admin_path).read_text(encoding="utf-8", errors="replace").splitlines()
    diagnostic_failure = next(
        (line for line in reversed(diagnostic_lines) if line.startswith("phase=fg2_291_admin|result=FAIL|code=")),
        "",
    )
    if diagnostic_failure:
        fail("second_window_noncoverage_invariants_failed", code=diagnostic_failure.rsplit("=", 1)[-1])
    diagnostic_summary = next(
        (line for line in reversed(diagnostic_lines) if line.startswith("phase=fg2_291_postflight|")),
        "",
    )
    if (
        "|result=PASS|" not in diagnostic_summary
        or "|selected_source_manifest_coverage=NOT_PROVEN|" not in diagnostic_summary
        or "source_did_not_complete" not in diagnostic_summary
    ):
        fail("second_window_noncoverage_invariants_not_proven")

    second_checkpoint = read_json(checkpoint_path)
    checkpoint_hash = hashlib.sha256(Path(checkpoint_path).read_bytes()).hexdigest()
    expected_bindings = {
        "manifest_sha256": hashlib.sha256(Path(second_manifest_path).read_bytes()).hexdigest(),
        "selector_sha256": hashlib.sha256(Path(second_selector_path).read_bytes()).hexdigest(),
        "snapshot_sha256": hashlib.sha256(Path(second_snapshot_path).read_bytes()).hexdigest(),
        "previous_checkpoint_sha256": hashlib.sha256(Path(first_checkpoint_path).read_bytes()).hexdigest(),
    }
    if (
        second_checkpoint.get("window") != "second"
        or second_checkpoint.get("window_status") != "INCOMPLETE"
        or second_checkpoint.get("strict_admin_result") != "FAIL"
        or second_checkpoint.get("strict_admin_code") != "offline_manifest_coverage_source_did_not_complete"
        or second_checkpoint.get("noncoverage_admin_invariants") != "PASS"
        or second_checkpoint.get("coverage_status") != "NOT_PROVEN"
        or second_checkpoint.get("continuation_eligible") is not True
        or second_checkpoint.get("incomplete_reason_class") != "contractual_url_budget_defer"
        or any(second_checkpoint.get(key) != value for key, value in expected_bindings.items())
    ):
        fail("second_window_checkpoint_binding_or_status_invalid")

    source_rows = second_manifest.get("institutions")
    if not isinstance(source_rows, list):
        fail("second_window_manifest_sources_invalid")
    deferred_rows = [
        row for row in source_rows
        if isinstance(row, dict) and row.get("result") == "deferred"
    ]
    if not deferred_rows:
        if any(
            isinstance(row, dict) and row.get("result") not in {"complete", "no_op"}
            for row in source_rows
        ):
            fail("second_window_defer_not_budget_only")
        fail("second_window_has_no_budget_defer")
    if any(
        row.get("result") not in {"complete", "no_op", "deferred"}
        or (row.get("result") == "deferred" and (row.get("stop") or {}).get("reason_code") != "url_budget_exhausted")
        for row in source_rows if isinstance(row, dict)
    ):
        fail("second_window_defer_not_budget_only")

    deferred_ids: set[str] = set()
    for row in deferred_rows:
        source_id = str(row.get("institution_id") or row.get("id") or "").lower()
        if (
            not source_id
            or source_id not in second_selected_by_id
            or int(row.get("unique_urls") or 0) < 1
            or int(row.get("unique_urls") or 0) > 10
            or int(row.get("http_requests") or 0) < 1
            or int(row.get("http_requests") or 0) > 20
        ):
            fail("second_window_budget_counters_invalid", institution_id=source_id or "missing")
        before = first_selected_by_id.get(source_id)
        after = second_selected_by_id.get(source_id)
        if source_id not in first_deferred_source_ids or not before or not after or any(
            before.get(field) != after.get(field)
            for field in ("profile_sha256", "seed_sha256", "seed_urls")
        ):
            fail("second_window_deferred_source_binding_changed", institution_id=source_id)
        deferred_ids.add(source_id)

    second_deferred_sources = {
        str(value or "").lower()
        for value in second_checkpoint.get("deferred_source_ids", [])
    }
    pending_values = second_checkpoint.get("deferred_uncovered_staging_ids")
    if (
        not deferred_ids.issubset(second_deferred_sources)
        or not isinstance(pending_values, list)
        or not pending_values
        or second_checkpoint.get("pending_staging_ids") is None
    ):
        fail("second_window_checkpoint_missing_continuation_work")
    uncovered_ids = {str(value or "").lower() for value in pending_values}
    if "" in uncovered_ids or len(uncovered_ids) != len(pending_values):
        fail("second_window_pending_identity_invalid")
    second_discoveries = second_manifest.get("discovery_rows")
    second_entries = second_manifest.get("entries")
    if not isinstance(second_discoveries, list) or not isinstance(second_entries, list):
        fail("second_window_pending_manifest_rows_invalid")
    second_discovery_by_id: dict[str, dict] = {}
    for row in second_discoveries:
        if not isinstance(row, dict):
            continue
        staging_id = str(row.get("staging_id") or "").lower()
        if staging_id in uncovered_ids:
            if staging_id in second_discovery_by_id:
                fail("second_window_pending_discovery_duplicated", staging_id=staging_id)
            second_discovery_by_id[staging_id] = row
    second_entry_ids = {
        str(row.get("staging_id") or "").lower()
        for row in second_entries if isinstance(row, dict)
    }
    if set(second_discovery_by_id) != uncovered_ids or uncovered_ids & second_entry_ids:
        fail("second_window_pending_discovery_or_entry_binding_invalid")
    second_pending_ids = {
        str(value or "").lower()
        for value in second_checkpoint.get("pending_staging_ids", [])
    }
    if not second_pending_ids.issubset(uncovered_ids):
        fail("second_window_pending_status_outside_uncovered_set")
    for staging_id, row in second_discovery_by_id.items():
        owner_id = str(row.get("institution_id") or "").lower()
        if owner_id not in deferred_ids or row.get("initial_status") not in {"discovered", "pending", "processed"}:
            fail("second_window_pending_discovery_owner_or_status_invalid", staging_id=staging_id)

    return second_checkpoint, uncovered_ids, strict_summary, diagnostic_summary


def main() -> int:
    if len(sys.argv) != 17:
        fail("expected_checkpoint_manifests_selectors_snapshots_events_admin_logs_checkpoints_output")
    (
        checkpoint_path,
        first_manifest_path,
        second_manifest_path,
        first_selector_path,
        second_selector_path,
        first_snapshot_path,
        second_snapshot_path,
        first_events_path,
        second_events_path,
        first_strict_admin_path,
        first_diagnostic_admin_path,
        second_admin_path,
        second_diagnostic_admin_path,
        second_checkpoint_path,
        second_selection_evidence_path,
        output_path,
    ) = sys.argv[1:]
    checkpoint = read_json(checkpoint_path)
    first = read_json(first_manifest_path)
    second = read_json(second_manifest_path)
    first_selector = read_json(first_selector_path)
    second_selector = read_json(second_selector_path)
    second_snapshot = read_json(second_snapshot_path)
    if checkpoint.get("window_status") != "INCOMPLETE" or checkpoint.get("coverage_status") != "NOT_PROVEN":
        fail("first_window_checkpoint_was_not_incomplete")
    if checkpoint.get("same_disposable_pg17_postgrest_state") is not True:
        fail("window_database_continuity_not_proven")
    if checkpoint.get("manifest_sha256") != hashlib.sha256(Path(first_manifest_path).read_bytes()).hexdigest():
        fail("first_manifest_checkpoint_binding_mismatch")
    if checkpoint.get("snapshot_sha256") != hashlib.sha256(Path(first_snapshot_path).read_bytes()).hexdigest():
        fail("first_snapshot_checkpoint_binding_mismatch")
    strict_first = admin_terminal(first_strict_admin_path, "FAIL", "NOT_PROVEN")
    diagnostic_lines = Path(first_diagnostic_admin_path).read_text(encoding="utf-8", errors="replace").splitlines()
    diagnostic_summary = next((line for line in reversed(diagnostic_lines) if line.startswith("phase=fg2_291_postflight|")), "")
    if "|result=PASS|" not in diagnostic_summary or "|selected_source_manifest_coverage=NOT_PROVEN|" not in diagnostic_summary:
        fail("first_window_noncoverage_invariants_not_proven")

    first_run_id = str(first.get("run_id") or "")
    second_run_id = str(second.get("run_id") or "")
    if not first_run_id or not second_run_id or first_run_id == second_run_id:
        fail("window_run_identity_not_advanced")
    fixture_clock = second_selector.get("fixture_clock")
    if not isinstance(fixture_clock, dict) or fixture_clock.get("mode") != "fixture_three_day_window_after_previous_selected_harvest":
        fail("fixture_clock_provenance_missing")
    if fixture_clock.get("prior_window_checkpoint_sha256") != hashlib.sha256(Path(checkpoint_path).read_bytes()).hexdigest():
        fail("fixture_clock_checkpoint_binding_mismatch")
    as_of = fixture_clock.get("as_of")
    wall_clock_at = fixture_clock.get("wall_clock_at")
    anchor_time = fixture_clock.get("anchor_last_harvest_at")
    anchor_id = str(fixture_clock.get("anchor_institution_id") or "").lower()
    try:
        from datetime import datetime, timedelta
        parsed_as_of = datetime.fromisoformat(str(as_of).replace("Z", "+00:00"))
        parsed_wall = datetime.fromisoformat(str(wall_clock_at).replace("Z", "+00:00"))
        parsed_anchor = datetime.fromisoformat(str(anchor_time).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        fail("fixture_clock_timestamps_invalid")
    if any(value.tzinfo is None or value.utcoffset() is None for value in (parsed_as_of, parsed_wall, parsed_anchor)):
        fail("fixture_clock_timezone_missing")
    if parsed_as_of != max(parsed_wall, parsed_anchor) + timedelta(days=3):
        fail("fixture_clock_advance_is_not_exactly_three_days")
    if second_selector.get("selector_profile_snapshot_at") != as_of:
        fail("selector_snapshot_clock_mismatch")
    second_institutions = second_snapshot.get("institutions")
    anchor_rows = [
        row for row in second_institutions
        if isinstance(row, dict) and str(row.get("id") or "").lower() == anchor_id
    ] if isinstance(second_institutions, list) else []
    if len(anchor_rows) != 1 or anchor_rows[0].get("last_harvest_at") != anchor_time:
        fail("fixture_clock_anchor_last_harvest_not_bound")
    selector_evidence = validate_runtime_selector_evidence(
        second_selection_evidence_path,
        selector_path=second_selector_path,
        selector=second_selector,
    )

    deferred_ids = {str(value).lower() for value in checkpoint.get("deferred_source_ids", [])}
    second_selected_ids = {
        str(row.get("institution_id") or "").lower()
        for row in second_selector.get("selected", [])
        if isinstance(row, dict)
    }
    if not deferred_ids or not deferred_ids.issubset(second_selected_ids):
        fail("deferred_source_not_selected_naturally")
    first_selected_by_id = {
        str(row.get("institution_id") or "").lower(): row
        for row in first_selector.get("selected", []) if isinstance(row, dict)
    }
    second_selected_by_id = {
        str(row.get("institution_id") or "").lower(): row
        for row in second_selector.get("selected", []) if isinstance(row, dict)
    }
    for institution_id in deferred_ids:
        before = first_selected_by_id.get(institution_id)
        after = second_selected_by_id.get(institution_id)
        if not before or not after or any(
            before.get(field) != after.get(field)
            for field in ("profile_sha256", "seed_sha256", "seed_urls")
        ):
            fail("deferred_source_profile_or_seed_drifted", institution_id=institution_id)

    refetch_accounting = validate_continued_source_detail_refetches(
        first=first,
        second=second,
        continued_source_ids=deferred_ids,
        second_selected_source_ids=second_selected_ids,
        second_events_path=second_events_path,
    )

    source_result_by_id: dict[str, str] = {}
    for manifest in (first, second):
        for row in manifest.get("institutions", []):
            if isinstance(row, dict):
                institution_id = str(row.get("institution_id") or row.get("id") or "").lower()
                if institution_id:
                    source_result_by_id[institution_id] = str(row.get("result") or "")
    first_selected_ids = {
        str(row.get("institution_id") or "").lower()
        for row in first_selector.get("selected", [])
        if isinstance(row, dict)
    }
    accumulated_complete_ids = {
        str(row.get("institution_id") or row.get("id") or "").lower()
        for manifest in (first, second)
        for row in manifest.get("institutions", [])
        if isinstance(row, dict) and row.get("result") in {"complete", "no_op"}
    }
    strict_second_lines = Path(second_admin_path).read_text(encoding="utf-8", errors="replace").splitlines()
    second_budget_deferred = (
        "phase=fg2_291_admin|result=FAIL|code=offline_manifest_coverage_source_did_not_complete" in strict_second_lines
    )
    next_checkpoint = None
    next_checkpoint_uncovered_ids: set[str] = set()
    next_pending_ids: set[str] = set()
    next_terminal_coverage: dict[str, str] = {}
    if second_budget_deferred:
        if not second_checkpoint_path or not Path(second_checkpoint_path).is_file():
            fail("second_window_budget_checkpoint_missing")
        next_checkpoint, next_checkpoint_uncovered_ids, strict_second, second_diagnostic_summary = budget_deferred_second_window(
            checkpoint_path=second_checkpoint_path,
            first_checkpoint_path=checkpoint_path,
            second_manifest_path=second_manifest_path,
            second_selector_path=second_selector_path,
            second_snapshot_path=second_snapshot_path,
            second_admin_path=second_admin_path,
            second_diagnostic_admin_path=second_diagnostic_admin_path,
            first_deferred_source_ids=deferred_ids,
            first_selected_by_id=first_selected_by_id,
            second_selected_by_id=second_selected_by_id,
            second_manifest=second,
        )
        next_terminal_coverage, next_pending_ids = accumulated_terminal_coverage_for_deferred_ids(
            next_checkpoint_uncovered_ids,
            first,
            second,
            deferred_ids,
        )
    else:
        strict_second = admin_terminal(second_admin_path, "PASS", "PASS")

    uncovered_ids, pending_ids, terminal_coverage = deferred_terminal_coverage(
        checkpoint,
        first,
        second,
        deferred_ids,
        next_window_pending_ids=next_pending_ids,
    )

    if second_budget_deferred:
        if not next_checkpoint:
            fail("second_window_checkpoint_missing")
        still_deferred = {
            str(value or "").lower()
            for value in next_checkpoint.get("deferred_source_ids", [])
        }
        if not deferred_ids.issubset(still_deferred):
            fail("first_window_deferred_source_not_carried_forward")
        if not (first_selected_ids - deferred_ids).issubset(accumulated_complete_ids):
            missing = sorted((first_selected_ids - deferred_ids) - accumulated_complete_ids)
            fail("completed_first_window_source_lost", source_ids=",".join(missing))

        result = {
            "schema_version": 1,
            "result": "LOCAL_DIAGNOSTIC_NEXT_WINDOW_PENDING",
            "functional_go": False,
            "real_source_coverage": "NOT_PROVEN",
            "first_window": {
                "run_id": first_run_id,
                "status": "INCOMPLETE",
                "strict_admin": strict_first,
                "noncoverage_admin": "PASS",
                "deferred_source_ids": sorted(deferred_ids),
                "deferred_uncovered_staging_ids": sorted(uncovered_ids),
                "pending_staging_ids": sorted(pending_ids),
                "terminal_coverage": terminal_coverage,
            },
            "second_window": {
                "run_id": second_run_id,
                "selector_as_of": as_of,
                "selector_anchor_institution_id": anchor_id,
                "selector_anchor_last_harvest_at": anchor_time,
                "selector_mode": "natural_rotation_prefix",
                "selector_pre_egress_evidence": selector_evidence,
                "strict_admin": strict_second,
                "noncoverage_admin": "PASS",
                "status": "INCOMPLETE",
                "deferred_source_ids": sorted(still_deferred),
                "next_window_required": True,
                "completed_detail_request_accounting": refetch_accounting,
            },
            "next_window": {
                "required": True,
                "checkpoint_sha256": hashlib.sha256(Path(second_checkpoint_path).read_bytes()).hexdigest(),
                "pending_uncovered_staging_ids": sorted(next_pending_ids),
                "pending_uncovered_staging_id_count": len(next_pending_ids),
                "checkpoint_deferred_uncovered_staging_ids": sorted(next_checkpoint_uncovered_ids),
                "prior_window_terminal_coverage": next_terminal_coverage,
                "url_budget_max": 10,
                "http_request_budget_max": 20,
                "request_count_estimate": "undetermined_until_natural_pre_egress_and_receipt_validation",
                "estimate_basis": "checkpoint identities may be completed by exact entry or alias receipt; transport starts depend on the next natural selector and observed redirects",
                "coverage_status": "NOT_PROVEN",
            },
            "accumulated_first_window_source_coverage": "PENDING",
        }
        destination = Path(output_path)
        with destination.open("x", encoding="utf-8") as handle:
            json.dump(result, handle, sort_keys=True, separators=(",", ":"))
            handle.write("\n")
        os.chmod(destination, 0o600)
        print(
            "phase=fg2_offline_continuation_audit|result=LOCAL_DIAGNOSTIC_NEXT_WINDOW_PENDING"
            "|functional_go=false|real_source_coverage=NOT_PROVEN|window1=INCOMPLETE"
            "|window2=INCOMPLETE|strict_admin=FAIL|next_window_required=true"
            "|next_window_pending=" + str(len(next_pending_ids))
            + "|continued_source_direct_refetch=" + str(refetch_accounting["continued_source_direct_refetch_count"])
            + "|redirect_target_reuse=" + str(refetch_accounting["validated_redirect_target_reuse_count"])
            + "|completed_source_natural_reselection=" + str(refetch_accounting["completed_source_natural_reselection_count"])
            + "|external_http=0|pro_writes=0"
        )
        return 0

    if not first_selected_ids.issubset(accumulated_complete_ids):
        missing = sorted(first_selected_ids - accumulated_complete_ids)
        fail("accumulated_first_window_source_coverage_incomplete", source_ids=",".join(missing))
    result = {
        "schema_version": 1,
        "result": "LOCAL_DIAGNOSTIC_CONTINUATION_PASS",
        "functional_go": False,
        "real_source_coverage": "NOT_PROVEN",
        "first_window": {
            "run_id": first_run_id,
            "status": "INCOMPLETE",
            "strict_admin": strict_first,
            "noncoverage_admin": "PASS",
            "deferred_source_ids": sorted(deferred_ids),
            "deferred_uncovered_staging_ids": sorted(uncovered_ids),
            "pending_staging_ids": sorted(pending_ids),
            "terminal_coverage": terminal_coverage,
        },
        "second_window": {
            "run_id": second_run_id,
            "selector_as_of": as_of,
            "selector_anchor_institution_id": anchor_id,
            "selector_anchor_last_harvest_at": anchor_time,
            "selector_mode": "natural_rotation_prefix",
            "selector_pre_egress_evidence": selector_evidence,
            "strict_admin": "PASS",
            "strict_admin_summary": strict_second,
            "resumed_pending_staging_ids": sorted(pending_ids),
            "terminal_coverage_count": len(terminal_coverage),
            "completed_detail_request_accounting": refetch_accounting,
        },
        "accumulated_first_window_source_coverage": "PASS",
    }
    destination = Path(output_path)
    with destination.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, sort_keys=True, separators=(",", ":"))
        handle.write("\n")
    os.chmod(destination, 0o600)
    print(
        "phase=fg2_offline_continuation_audit|result=LOCAL_DIAGNOSTIC_CONTINUATION_PASS"
        "|functional_go=false|real_source_coverage=NOT_PROVEN|window1=INCOMPLETE"
        "|window2_admin=PASS|pending_resumed=" + str(len(pending_ids))
        + "|deferred_terminal_coverage=" + str(len(terminal_coverage))
        + "|continued_source_direct_refetch=" + str(refetch_accounting["continued_source_direct_refetch_count"])
        + "|redirect_target_reuse=" + str(refetch_accounting["validated_redirect_target_reuse_count"])
        + "|completed_source_natural_reselection=" + str(refetch_accounting["completed_source_natural_reselection_count"])
        + "|external_http=0|pro_writes=0"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
