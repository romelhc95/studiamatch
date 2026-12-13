"""Validate the durable post-Sync alias receipt before a natural next run."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from scripts.core.fg2_bounded_run import (
    FG2ScheduledAliasDecisionManifest,
    stable_json_sha256,
    url_sha256,
    validate_scheduled_alias_transition_receipt,
)
from scripts.core.sync_vector_worker import SyncVectorWorker
from scripts.shared.db_client import get_db_client
from verify_fg2_291_admin import SUPABASE_URL, is_local_postgrest_target

INSTITUTION_ID = "25000000-0000-0000-0000-000000000001"
SELECTED_STAGING_ID = "45000000-0000-0000-0000-000000000001"
SELECTED_COURSE_ID = "75000000-0000-0000-0000-000000000001"
ALIAS_URL = "https://synthetic-alias.example/programas/oferta-legacy/"
DEFERRED_URLS = {
    f"https://synthetic-alias.example/programas/extra-{index:02d}/"
    for index in (7, 8)
}
FIRST_RUN_ID = "9000101"
NEXT_RUN_ID = "9000102"


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("phase=scheduled_alias_transition|result=FAIL|code=arguments")
    if not is_local_postgrest_target(SUPABASE_URL):
        raise SystemExit("phase=scheduled_alias_transition|result=FAIL|code=nonlocal_target")
    first_manifest = json.loads(Path(sys.argv[1]).read_bytes())
    state_record = json.loads(Path(sys.argv[2]).read_bytes())
    state = state_record.get("state")
    config = FG2ScheduledAliasDecisionManifest.load(
        Path("/workspace/config/fg2_scheduled_alias_decisions.json")
    )
    db = get_db_client()
    rows = db.select_service_raise(
        "fg2_sitemap_windows",
        filters=f"id=eq.{INSTITUTION_ID}",
        columns="id,state",
        limit=2,
    )
    if (
        state_record.get("id") != INSTITUTION_ID
        or not isinstance(state, dict)
        or len(rows) != 1
        or rows[0].get("id") != INSTITUTION_ID
        or rows[0].get("state") != state
        or first_manifest.get("run_id") != FIRST_RUN_ID
        or first_manifest.get("source_sha") != "467406edcb1ea70ada36036c73d024110ed4a5a5"
        or len(config.payload.get("decisions", [])) != 1
    ):
        raise SystemExit("phase=scheduled_alias_transition|result=FAIL|code=state_or_source_binding")

    decision = config.payload["decisions"][0]
    resolutions = sorted(
        [
            item for item in first_manifest.get("resolved_staging_aliases", [])
            if isinstance(item, dict)
            and item.get("institution_id") == INSTITUTION_ID
            and item.get("basis") == "versioned_owner_decision"
        ],
        key=lambda item: (item.get("url_sha256", ""), item.get("decision_id", "")),
    )
    expected_window_run = {
        "run_id": FIRST_RUN_ID,
        "run_attempt": first_manifest.get("run_attempt"),
        "source_sha": first_manifest.get("source_sha"),
        "alias_resolution_sha256": stable_json_sha256(resolutions),
    }
    completed = state.get("completed")
    alias_proof = completed.get(url_sha256(ALIAS_URL)) if isinstance(completed, dict) else None
    transitions = state.get("alias_transitions")
    decision_key = stable_json_sha256(decision)
    receipt = transitions.get(decision_key) if isinstance(transitions, dict) else None
    if (
        state.get("version") != 1
        or not isinstance(state.get("binding"), str)
        or len(state["binding"]) != 64
        or state.get("claimed_until") is not None
        or state.get("window_run") != expected_window_run
        or not isinstance(alias_proof, dict)
        or alias_proof.get("staging_id") != SELECTED_STAGING_ID
        or alias_proof.get("course_id") != SELECTED_COURSE_ID
        or any(url_sha256(url) in completed for url in DEFERRED_URLS)
        or len(completed) != 8
        or len(resolutions) != 1
        or not isinstance(receipt, dict)
    ):
        raise SystemExit("phase=scheduled_alias_transition|result=FAIL|code=checkpoint_or_receipt_missing")

    worker = object.__new__(SyncVectorWorker)
    worker.db = db
    current_lineage = worker._capture_scheduled_alias_post_lineage(resolutions[0])
    receipt_sha = validate_scheduled_alias_transition_receipt(
        receipt,
        decision=decision,
        decision_manifest_sha256=config.sha256,
        current_lineage=current_lineage,
        window_binding_sha256=state["binding"],
        current_run_id=NEXT_RUN_ID,
        institution_id=INSTITUTION_ID,
    )
    if (
        receipt_sha != receipt.get("receipt_sha256")
        or receipt.get("run_id") != FIRST_RUN_ID
        or receipt.get("selected_staging_id") != SELECTED_STAGING_ID
        or receipt.get("selected_course_id") != SELECTED_COURSE_ID
        or receipt.get("source_resolution_sha256") != stable_json_sha256(resolutions[0])
    ):
        raise SystemExit("phase=scheduled_alias_transition|result=FAIL|code=receipt_lineage_mismatch")

    print(
        "phase=scheduled_alias_transition|result=PASS|"
        f"source_run={FIRST_RUN_ID}|next_run={NEXT_RUN_ID}|"
        f"completed_holder={SELECTED_STAGING_ID}|deferred_detail=2|"
        f"receipt_sha256={receipt_sha}|lineage=current_post_sync"
    )


if __name__ == "__main__":
    main()
