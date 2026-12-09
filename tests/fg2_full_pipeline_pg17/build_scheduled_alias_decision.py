"""Build a fixture-only alias decision from the live synthetic PG17 rows."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.core.fg2_bounded_run import (
    course_identity_url,
    course_url_alias_filter,
    scheduled_alias_identity_binding,
    scheduled_alias_course_binding,
    stable_json_sha256,
)
from scripts.shared.db_client import get_db_client

INSTITUTION_ID = "25000000-0000-0000-0000-000000000001"
IDENTITY_URL = "https://synthetic-alias.example/programas/oferta"
SELECTED_ID = "45000000-0000-0000-0000-000000000001"
COURSE_ID = "75000000-0000-0000-0000-000000000001"
IGNORED_COURSE_IDS = {
    "75000000-0000-0000-0000-000000000002",
    "75000000-0000-0000-0000-000000000003",
}


def main() -> None:
    db = get_db_client()
    rows = db.select_pipeline_raise(
        "staging_raw",
        filters=f"institution_id=eq.{INSTITUTION_ID}&canonical_url=eq.{IDENTITY_URL}",
        columns="id,institution_id,url,status,content_hash,effective_url,canonical_url",
        order="id.asc",
        limit=4,
    )
    expected = {
        SELECTED_ID,
        "45000000-0000-0000-0000-000000000002",
        "45000000-0000-0000-0000-000000000003",
    }
    if (
        not isinstance(rows, list)
        or len(rows) != 3
        or {str(row.get("id", "")).lower() for row in rows} != expected
        or any(row.get("status") != "processed" for row in rows)
        or any(str(row.get("institution_id", "")).lower() != INSTITUTION_ID for row in rows)
    ):
        raise SystemExit("phase=scheduled_alias_decision|result=FAIL|code=synthetic_inventory_mismatch")
    courses = db.select_service_raise(
        "courses",
        filters=f"institution_id=eq.{INSTITUTION_ID}&{course_url_alias_filter([IDENTITY_URL])}",
        columns="id,institution_id,url,is_active,is_verified,last_404_at",
        order="id.asc",
        limit=4,
    )
    if (
        not isinstance(courses, list)
        or len(courses) != 3
        or {str(row.get("id", "")).lower() for row in courses} != {COURSE_ID, *IGNORED_COURSE_IDS}
        or any(str(row.get("institution_id", "")).lower() != INSTITUTION_ID for row in courses)
        or any(course_identity_url(row.get("url") or "") != course_identity_url(IDENTITY_URL) for row in courses)
    ):
        raise SystemExit("phase=scheduled_alias_decision|result=FAIL|code=synthetic_course_inventory_mismatch")
    inventory = sorted(
        [scheduled_alias_identity_binding(row) for row in rows],
        key=lambda item: item["staging_id"],
    )
    decision = {
        "decision_id": "fixture-one-offer-holder-v1",
        "institution_id": INSTITUTION_ID,
        "identity_url": IDENTITY_URL,
        "selected_staging_id": SELECTED_ID,
        "ignored_staging_ids": sorted(expected - {SELECTED_ID}),
        "inventory": inventory,
        "inventory_sha256": stable_json_sha256(inventory),
        "selected_lineage": {
            "course_id": COURSE_ID,
            "ignored_course_ids": sorted(IGNORED_COURSE_IDS),
            "course_inventory": sorted(
                [scheduled_alias_course_binding(row) for row in courses],
                key=lambda row: row["course_id"],
            ),
            "course_inventory_sha256": stable_json_sha256(sorted(
                [scheduled_alias_course_binding(row) for row in courses],
                key=lambda row: row["course_id"],
            )),
        },
        "approval_reference": "fixture-only:editorial-holder-hypothesis",
    }
    payload = {"schema_version": 3, "decisions": [decision]}
    target = Path("/run/fg2_scheduled_alias_decisions.json")
    target.write_bytes(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    )
    target.chmod(0o644)
    print(
        "phase=scheduled_alias_decision|result=PASS|rows=3|selected=synthetic_holder|"
        f"inventory_sha256={decision['inventory_sha256']}"
    )


if __name__ == "__main__":
    main()
