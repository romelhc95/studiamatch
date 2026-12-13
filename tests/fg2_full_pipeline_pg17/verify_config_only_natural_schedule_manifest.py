"""Validate the real schedule selector's run-bound synthetic manifests."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path


INSTITUTION_ID = "26000000-0000-0000-0000-000000000001"
SOURCE_SHA = "467406edcb1ea70ada36036c73d024110ed4a5a5"
DETAIL_URL_SHA256 = "74d0b0708c600e63872ae29319fcbf502d1d1479d8b8ddbb3adace80ce4213b5"
CLEANSED_DETAIL_URL_SHA256 = "1634dab79a424c4b514d93cda7c5ceaf0a72d7a80740a7a0337be3c20ba969ed"


def fail(code: str) -> None:
    raise SystemExit(f"phase=config_only_schedule_manifest|result=FAIL|code={code}")


def main() -> None:
    if len(sys.argv) != 5 or sys.argv[3] not in {"initial", "repeat"}:
        fail("arguments")
    path = Path(sys.argv[1])
    expected_run_id = sys.argv[2]
    state = sys.argv[3]
    expected_decisions_sha = sys.argv[4]
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        fail("manifest_unreadable")
    institutions = payload.get("institutions")
    entries = payload.get("entries")
    if (
        payload.get("schema_version") != 1
        or payload.get("run_id") != expected_run_id
        or payload.get("run_attempt") != 1
        or payload.get("source_sha") != SOURCE_SHA
        or payload.get("approved_lot_selection") != "rotation_prefix"
        or payload.get("scheduled_alias_decisions_sha256") != expected_decisions_sha
        or not isinstance(institutions, list)
        or len(institutions) != 1
        or institutions[0].get("institution_id") != INSTITUTION_ID
        or not isinstance(entries, list)
    ):
        fail("run_natural_selection_or_config_binding")
    expected_result = "complete" if state == "initial" else "no_op"
    expected_count = 1 if state == "initial" else 0
    if institutions[0].get("result") != expected_result or len(entries) != expected_count:
        fail("outcome_or_entry_count")
    if state == "initial":
        item = entries[0]
        if (
            item.get("institution_id") != INSTITUTION_ID
            or not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", str(item.get("staging_id", "")))
            or item.get("url_sha256") != DETAIL_URL_SHA256
            or item.get("cleansed_url_sha256") != CLEANSED_DETAIL_URL_SHA256
            or item.get("kind") != "new_discovery"
        ):
            fail("initial_discovery_binding")
    elif payload.get("resolved_staging_aliases") not in (None, []):
        fail("unexpected_alias_decision")
    print(
        "phase=config_only_schedule_manifest|result=PASS|"
        f"run_id={expected_run_id}|state={state}|entries={len(entries)}|"
        "natural_selector=true|slug_filter=false|reviewed_exact=false|decisions=empty"
    )


if __name__ == "__main__":
    main()
