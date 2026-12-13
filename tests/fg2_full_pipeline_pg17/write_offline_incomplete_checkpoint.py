"""Persist a diagnostic checkpoint without converting an incomplete window to PASS."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys


def fail(code: str) -> None:
    raise SystemExit(f"phase=fg2_offline_window_checkpoint|result=FAIL|code={code}")


def read_json(path: str) -> dict:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        fail("checkpoint_input_invalid")
    if not isinstance(value, dict):
        fail("checkpoint_input_shape_invalid")
    return value


def main() -> int:
    if len(sys.argv) < 7:
        fail("expected_manifest_selector_snapshot_strict_admin_diagnostic_admin_output")
    manifest_path, selector_path, snapshot_path, strict_log_path, diagnostic_log_path, output_path = sys.argv[1:7]
    options = sys.argv[7:]
    window = "first"
    previous_checkpoint_path = ""
    while options:
        if len(options) < 2:
            fail("checkpoint_option_value_missing")
        option, value, *options = options
        if option == "--window" and value in {"first", "second", "third"}:
            window = value
        elif option == "--previous-checkpoint" and value and not previous_checkpoint_path:
            previous_checkpoint_path = value
        else:
            fail("checkpoint_option_invalid")
    predecessor_by_window = {"second": "first", "third": "second"}
    if window == "first" and previous_checkpoint_path:
        fail("first_window_cannot_bind_previous_checkpoint")
    previous_checkpoint_sha256 = None
    predecessor = predecessor_by_window.get(window)
    if predecessor:
        if not previous_checkpoint_path:
            fail(f"{window}_window_previous_checkpoint_required")
        previous = read_json(previous_checkpoint_path)
        if (
            previous.get("window") != predecessor
            or previous.get("window_status") != "INCOMPLETE"
            or previous.get("continuation_eligible") is not True
            or previous.get("coverage_status") != "NOT_PROVEN"
        ):
            fail("previous_window_checkpoint_not_eligible")
        previous_checkpoint_sha256 = hashlib.sha256(Path(previous_checkpoint_path).read_bytes()).hexdigest()
    strict_lines = Path(strict_log_path).read_text(encoding="utf-8", errors="replace").splitlines()
    diagnostic_lines = Path(diagnostic_log_path).read_text(encoding="utf-8", errors="replace").splitlines()
    expected_failure = "phase=fg2_291_admin|result=FAIL|code=offline_manifest_coverage_source_did_not_complete"
    if expected_failure not in strict_lines:
        fail("strict_coverage_failure_not_exact")
    diagnostic_failure = next(
        (
            line for line in reversed(diagnostic_lines)
            if line.startswith("phase=fg2_291_admin|result=FAIL|code=")
        ),
        "",
    )
    diagnostic_failure_code = diagnostic_failure.rsplit("=", 1)[-1] if diagnostic_failure else None
    if diagnostic_failure_code not in (None, "lineage_cleansed_lineage_not_one_to_one"):
        fail("noncoverage_admin_failure_unclassified")
    diagnostic_summary = next(
        (line for line in reversed(diagnostic_lines) if line.startswith("phase=fg2_291_postflight|")),
        "",
    )
    if diagnostic_failure_code is None and (
        "|result=PASS|" not in diagnostic_summary
        or "|selected_source_manifest_coverage=NOT_PROVEN|" not in diagnostic_summary
        or "source_did_not_complete" not in diagnostic_summary
    ):
        fail("noncoverage_invariants_not_proven")

    manifest = read_json(manifest_path)
    selector = read_json(selector_path)
    source_rows = manifest.get("institutions")
    entries = manifest.get("entries")
    discoveries = manifest.get("discovery_rows")
    selected = selector.get("selected")
    if not all(isinstance(value, list) for value in (source_rows, entries, discoveries, selected)):
        fail("first_window_manifest_shape_invalid")

    entry_ids = {str(row.get("staging_id") or "").lower() for row in entries if isinstance(row, dict)}
    if "" in entry_ids or len(entry_ids) != len(entries):
        fail("first_window_entry_identity_invalid")
    selected_by_id = {
        str(row.get("institution_id") or "").lower(): row
        for row in selected
        if isinstance(row, dict)
    }
    if len(selected_by_id) != len(selected) or "" in selected_by_id:
        fail("first_window_selector_identity_invalid")
    source_by_id = {
        str(row.get("institution_id") or row.get("id") or "").lower(): row
        for row in source_rows
        if isinstance(row, dict)
    }
    if set(source_by_id) != set(selected_by_id) or len(source_by_id) != len(source_rows):
        fail("first_window_source_set_invalid")

    incomplete = [row for row in source_rows if row.get("result") not in {"complete", "no_op"}]
    if not incomplete or any(
        row.get("result") != "deferred"
        or (row.get("stop") or {}).get("reason_code") != "url_budget_exhausted"
        for row in incomplete
    ):
        fail("first_window_incomplete_reason_not_budget_only")
    deferred_ids = {str(row.get("institution_id") or row.get("id") or "").lower() for row in incomplete}
    if not deferred_ids.issubset(selected_by_id):
        fail("deferred_source_missing_from_selector")
    deferred_discoveries = [
        row for row in discoveries
        if isinstance(row, dict)
        and str(row.get("institution_id") or "").lower() in deferred_ids
    ]
    uncovered_rows = [
        row for row in deferred_discoveries
        if str(row.get("staging_id") or "").lower() not in entry_ids
    ]
    uncovered_ids = sorted({str(row.get("staging_id") or "").lower() for row in uncovered_rows})
    if not uncovered_ids or "" in uncovered_ids:
        fail("deferred_uncovered_identity_missing")
    pending_ids = sorted({
        str(row.get("staging_id") or "").lower()
        for row in uncovered_rows
        if row.get("initial_status") in {"discovered", "pending"}
    })
    uncovered_status_counts = {}
    for row in uncovered_rows:
        status = str(row.get("initial_status") or "unknown")
        uncovered_status_counts[status] = uncovered_status_counts.get(status, 0) + 1

    outcomes = []
    for institution_id in sorted(source_by_id):
        row = source_by_id[institution_id]
        stop = row.get("stop") if isinstance(row.get("stop"), dict) else {}
        outcomes.append({
            "institution_id": institution_id,
            "slug": selected_by_id[institution_id].get("slug"),
            "result": row.get("result"),
            "reason_code": stop.get("reason_code", row.get("result_reason")),
            "http_requests": row.get("http_requests"),
            "unique_urls": row.get("unique_urls"),
        })
    noncoverage_result = "FAIL" if diagnostic_failure_code else "PASS"
    checkpoint = {
        "schema_version": 1,
        "window": window,
        "window_status": "INCOMPLETE",
        "strict_admin_result": "FAIL",
        "strict_admin_code": "offline_manifest_coverage_source_did_not_complete",
        "noncoverage_admin_invariants": noncoverage_result,
        "noncoverage_admin_code": diagnostic_failure_code,
        "coverage_status": "NOT_PROVEN",
        "incomplete_reason_class": (
            "contractual_url_budget_defer"
            if diagnostic_failure_code is None
            else "contractual_url_budget_defer_plus_noncoverage_lineage_failure"
        ),
        "continuation_eligible": diagnostic_failure_code is None,
        "continuation_block_reason": diagnostic_failure_code,
        "deferred_uncovered_staging_ids": uncovered_ids,
        "deferred_uncovered_initial_status_counts": dict(sorted(uncovered_status_counts.items())),
        "selected_source_ids": sorted(selected_by_id),
        "deferred_source_ids": sorted(deferred_ids),
        "source_outcomes": outcomes,
        "completed_manifest_staging_ids": sorted(entry_ids),
        "pending_staging_ids": pending_ids,
        "same_disposable_pg17_postgrest_state": True,
        "snapshot_sha256": hashlib.sha256(Path(snapshot_path).read_bytes()).hexdigest(),
        "selector_sha256": hashlib.sha256(Path(selector_path).read_bytes()).hexdigest(),
        "manifest_sha256": hashlib.sha256(Path(manifest_path).read_bytes()).hexdigest(),
    }
    if previous_checkpoint_sha256:
        checkpoint["previous_checkpoint_sha256"] = previous_checkpoint_sha256
    destination = Path(output_path)
    try:
        with destination.open("x", encoding="utf-8") as handle:
            json.dump(checkpoint, handle, sort_keys=True, separators=(",", ":"))
            handle.write("\n")
    except FileExistsError:
        fail("checkpoint_output_already_exists")
    os.chmod(destination, 0o600)
    print(
        "phase=fg2_offline_window_checkpoint|result=CHECKPOINT_WRITTEN|window=" + window + "|window_status=INCOMPLETE"
        "|strict_admin=FAIL|noncoverage_admin=" + noncoverage_result
        + "|continuation=" + ("ELIGIBLE" if diagnostic_failure_code is None else "BLOCKED")
        + "|noncoverage_code=" + (diagnostic_failure_code or "none")
        + "|budget_deferred_sources=" + str(len(deferred_ids))
        + "|uncovered_staging_ids=" + str(len(uncovered_ids))
        + "|pending_staging_ids=" + str(len(pending_ids))
        + "|persisted=true|external_http=0|pro_writes=0"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
