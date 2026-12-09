"""Verify run-bound output from the real scheduled alias-decision entrypoint."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

SELECTED = "45000000-0000-0000-0000-000000000001"
IGNORED = {
    "45000000-0000-0000-0000-000000000002",
    "45000000-0000-0000-0000-000000000003",
}
COURSE_ID = "75000000-0000-0000-0000-000000000001"
INSTITUTION_ID = "25000000-0000-0000-0000-000000000001"


def main() -> None:
    if len(sys.argv) != 4 or sys.argv[3] not in {"initial", "refreshed"}:
        raise SystemExit("phase=scheduled_alias_manifest|result=FAIL|code=arguments")
    path = Path(sys.argv[1])
    expected_run_id = sys.argv[2]
    state = sys.argv[3]
    raw = path.read_bytes()
    payload = json.loads(raw)
    config_raw = Path("/workspace/config/fg2_scheduled_alias_decisions.json").read_bytes()
    config_sha = hashlib.sha256(config_raw).hexdigest()
    resolutions = payload.get("resolved_staging_aliases")
    if (
        payload.get("schema_version") != 1
        or payload.get("run_id") != expected_run_id
        or payload.get("source_sha") != "467406edcb1ea70ada36036c73d024110ed4a5a5"
        or payload.get("scheduled_alias_decisions_sha256") != config_sha
        or not isinstance(resolutions, list)
        or len(resolutions) != 1
    ):
        raise SystemExit("phase=scheduled_alias_manifest|result=FAIL|code=run_or_decision_binding")
    [receipt] = resolutions
    if (
        receipt.get("basis") != "versioned_owner_decision"
        or receipt.get("institution_id") != INSTITUTION_ID
        or receipt.get("selected_staging_id") != SELECTED
        or set(receipt.get("ignored_staging_ids", [])) != IGNORED
        or receipt.get("course_id") != COURSE_ID
        or receipt.get("decision_manifest_sha256") != config_sha
        or receipt.get("cleansed_status_before") != ("pending" if state == "initial" else "enriched")
        or receipt.get("enriched_status_before") != "synced"
    ):
        raise SystemExit("phase=scheduled_alias_manifest|result=FAIL|code=decision_receipt_binding")
    entries = payload.get("entries")
    institution_rows = payload.get("institutions")
    if not isinstance(entries, list) or not isinstance(institution_rows, list) or len(institution_rows) != 1:
        raise SystemExit("phase=scheduled_alias_manifest|result=FAIL|code=manifest_shape")
    if institution_rows[0].get("institution_id") != INSTITUTION_ID:
        raise SystemExit("phase=scheduled_alias_manifest|result=FAIL|code=wrong_institution")
    if state == "initial":
        if len(entries) != 1 or entries[0].get("staging_id") != SELECTED:
            raise SystemExit("phase=scheduled_alias_manifest|result=FAIL|code=selected_entry_missing")
    elif entries or institution_rows[0].get("result") != "no_op":
        raise SystemExit("phase=scheduled_alias_manifest|result=FAIL|code=unchanged_refresh_not_noop")
    print(
        "phase=scheduled_alias_manifest|result=PASS|"
        f"run_id={expected_run_id}|state={state}|entries={len(entries)}|receipt=bound"
    )


if __name__ == "__main__":
    main()
