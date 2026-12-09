"""Run the real rotation-prefix selector against the isolated PG17/PostgREST snapshot."""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from scripts.core import master_orchestrator
from capture_current_rotation_state import selector_exclusions


def fail(code: str) -> None:
    raise SystemExit(f"phase=fg2_current_selector|result=FAIL|code={code}")


def main() -> None:
    if len(sys.argv) != 4:
        fail("expected_snapshot_output_and_as_of")
    snapshot_path, output_path = map(Path, sys.argv[1:3])
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    if snapshot.get("main_sha") != "c0bf60cb66cae83718c4e8463dae12e90d82cf56":
        fail("snapshot_main_mismatch")
    # A snapshot records database provenance, not the clock of a later run.
    # Use one explicit current observation for selection and its exclusions.
    as_of = datetime.fromisoformat(sys.argv[3].replace("Z", "+00:00"))
    if as_of.tzinfo is None:
        fail("as_of_requires_timezone")
    selected = master_orchestrator.get_institutions(
        limit=10, now=as_of, controlled=True, scheduled_cohort=True,
    )
    selected_ids = {str(row["id"]).lower() for row in selected}
    exclusions = selector_exclusions(snapshot["institutions"], selected_ids, as_of)
    counts = {}
    for item in exclusions:
        counts[item["reason"]] = counts.get(item["reason"], 0) + 1

    artifact = {
        "schema_version": 1,
        "main_sha": snapshot["main_sha"],
        "selector_profile_snapshot_at": snapshot["profile_selector_snapshot_captured_at"],
        "selector_as_of": as_of.isoformat(),
        "stage_snapshot_at": snapshot["stage_snapshot_captured_at"],
        "snapshot_sha256": hashlib.sha256(snapshot_path.read_bytes()).hexdigest(),
        "selected": [
            {
                "institution_id": row["id"],
                "slug": row["slug"],
                "profile_sha256": row["_controlled_profile_sha256"],
                "seed_sha256": row["_controlled_seed_sha256"],
                "seed_urls": row["_controlled_seed_urls"],
            }
            for row in selected
        ],
        "exclusions": sorted(exclusions, key=lambda item: item["slug"]),
        "profile_reason_counts": counts,
        "staging_rows_by_selected_source": {
            row["slug"]: row["staging_row_count"]
            for row in snapshot["institutions"] if str(row["id"]).lower() in selected_ids
        },
    }
    output_path.write_text(json.dumps(artifact, ensure_ascii=False, sort_keys=True, separators=(",", ":")), encoding="utf-8")
    output_path.chmod(0o600)
    print(
        "phase=fg2_current_selector|result=PASS|mode=real_rotation_prefix|"
        f"selected={len(selected)}|excluded={len(exclusions)}|"
        f"eligible_sources={len(selected)}|"
        f"snapshot_sha256={artifact['snapshot_sha256']}"
    )
    for row in selected:
        print(
            "phase=fg2_current_selector_source|result=PASS|slug=" + row["slug"]
            + "|seed_urls=" + str(len(row["_controlled_seed_urls"]))
            + "|seed_sha256=" + row["_controlled_seed_sha256"]
        )
    for row in artifact["exclusions"]:
        print("phase=fg2_current_selector_exclusion|result=PASS|slug=" + row["slug"] + "|reason=" + row["reason"])


if __name__ == "__main__":
    main()
