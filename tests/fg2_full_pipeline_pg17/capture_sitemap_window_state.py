"""Capture the exact durable sitemap-window rows after a budget-deferred W2."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import sys

from scripts.shared.db_client import get_db_client
from verify_fg2_291_admin import SUPABASE_URL, is_local_postgrest_target


def fail(code: str) -> None:
    raise SystemExit(f"phase=fg2_sitemap_window_state_capture|result=FAIL|code={code}")


def read_json(path: str) -> dict:
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        fail("input_missing_or_symlink")
    try:
        value = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        fail("input_json_invalid")
    if not isinstance(value, dict):
        fail("input_shape_invalid")
    return value


def file_sha256(path: str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_private(path: str, payload: dict) -> str:
    target = Path(path)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    raw = (json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
    try:
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        fail("output_already_exists")
    with os.fdopen(fd, "wb") as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    return hashlib.sha256(raw).hexdigest()


def main() -> None:
    if len(sys.argv) != 5:
        fail("expected_manifest_selector_checkpoint_output")
    if not is_local_postgrest_target(SUPABASE_URL):
        fail("nonlocal_target")
    manifest_path, selector_path, checkpoint_path, output_path = sys.argv[1:]
    manifest = read_json(manifest_path)
    selector = read_json(selector_path)
    checkpoint = read_json(checkpoint_path)

    run_id = manifest.get("run_id")
    run_attempt = manifest.get("run_attempt")
    source_sha = manifest.get("source_sha")
    selected_rows = selector.get("selected")
    institution_results = manifest.get("institutions")
    if (
        checkpoint.get("window") != "second"
        or checkpoint.get("window_status") != "INCOMPLETE"
        or checkpoint.get("strict_admin_result") != "FAIL"
        or checkpoint.get("noncoverage_admin_invariants") != "PASS"
        or checkpoint.get("incomplete_reason_class") != "contractual_url_budget_defer"
        or checkpoint.get("continuation_eligible") is not True
        or not isinstance(run_id, str)
        or not run_id.isdigit()
        or isinstance(run_attempt, bool)
        or not isinstance(run_attempt, int)
        or run_attempt < 1
        or not isinstance(source_sha, str)
        or not re.fullmatch(r"[0-9a-f]{40,64}", source_sha)
        or not isinstance(selected_rows, list)
        or not isinstance(institution_results, list)
    ):
        fail("window_or_run_binding_invalid")

    selected_ids = sorted({
        str(row.get("institution_id") or "").lower()
        for row in selected_rows if isinstance(row, dict)
    })
    if not selected_ids or "" in selected_ids or len(selected_ids) != len(selected_rows):
        fail("selector_source_identity_invalid")
    result_by_id = {
        str(row.get("institution_id") or row.get("id") or "").lower(): row
        for row in institution_results if isinstance(row, dict)
    }
    if set(result_by_id) != set(selected_ids) or len(result_by_id) != len(institution_results):
        fail("manifest_source_identity_invalid")
    deferred_ids = sorted(
        source_id for source_id, row in result_by_id.items()
        if row.get("result") == "deferred"
        and isinstance(row.get("stop"), dict)
        and row["stop"].get("reason_code") == "url_budget_exhausted"
    )
    checkpoint_deferred = sorted(
        str(value).lower() for value in checkpoint.get("deferred_source_ids", [])
        if isinstance(value, str)
    )
    if not deferred_ids or deferred_ids != checkpoint_deferred:
        fail("budget_deferred_source_set_mismatch")
    for row in selector.get("selected", []):
        if not isinstance(row, dict) or not isinstance(row.get("institution_id"), str):
            fail("selector_source_identity_invalid")

    from scripts.core.fg2_bounded_run import uuid_in_filter

    db = get_db_client()
    rows = db.select_service_raise(
        "fg2_sitemap_windows",
        filters=uuid_in_filter("id", selected_ids),
        columns="id,state",
        order="id.asc",
        limit=len(selected_ids) + 1,
    )
    if not isinstance(rows, list) or len(rows) > len(selected_ids):
        fail("window_state_inventory_ambiguous")
    rows_by_id = {}
    for row in rows:
        if not isinstance(row, dict):
            fail("window_state_row_invalid")
        row_id = str(row.get("id") or "").lower()
        state = row.get("state")
        if row_id not in selected_ids or row_id in rows_by_id or not isinstance(state, dict):
            fail("window_state_row_invalid")
        if (
            state.get("version") != 1
            or not isinstance(state.get("binding"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", state["binding"])
            or not isinstance(state.get("completed"), dict)
            or state.get("claimed_until") is not None
        ):
            fail("window_state_schema_or_claim_invalid")
        rows_by_id[row_id] = {"id": row_id, "state": state}

    for source_id in deferred_ids:
        captured = rows_by_id.get(source_id)
        state = captured.get("state") if captured else None
        window_run = state.get("window_run") if isinstance(state, dict) else None
        if (
            not isinstance(window_run, dict)
            or window_run.get("run_id") != run_id
            or window_run.get("run_attempt") != run_attempt
            or window_run.get("source_sha") != source_sha
        ):
            fail("deferred_window_state_not_bound_to_w2")

    payload = {
        "schema_version": 1,
        "window": "second",
        "source_run_id": run_id,
        "source_run_attempt": run_attempt,
        "source_sha": source_sha,
        "manifest_sha256": file_sha256(manifest_path),
        "selector_sha256": file_sha256(selector_path),
        "checkpoint_sha256": file_sha256(checkpoint_path),
        "selected_source_ids": selected_ids,
        "deferred_source_ids": deferred_ids,
        "state_rows": [rows_by_id[key] for key in sorted(rows_by_id)],
    }
    digest = write_private(output_path, payload)
    transition_count = sum(
        len(row["state"].get("alias_transitions", {}))
        for row in payload["state_rows"]
        if isinstance(row["state"].get("alias_transitions", {}), dict)
    )
    print(
        "phase=fg2_sitemap_window_state_capture|result=PASS|window=second|"
        f"selected={len(selected_ids)}|state_rows={len(rows_by_id)}|"
        f"deferred={len(deferred_ids)}|alias_transitions={transition_count}|"
        f"manifest_sha256={payload['manifest_sha256']}|"
        f"selector_sha256={payload['selector_sha256']}|"
        f"checkpoint_sha256={payload['checkpoint_sha256']}|"
        f"state_sha256={digest}"
    )


if __name__ == "__main__":
    main()
