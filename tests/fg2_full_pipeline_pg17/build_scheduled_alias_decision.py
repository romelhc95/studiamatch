"""Build a fixture-only v4 decision from two complete live PG17 lineages."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.core.fg2_bounded_run import (
    FG2ScheduledAliasDecisionManifest,
    course_identity_url,
    scheduled_alias_content_sha256,
    scheduled_alias_course_binding,
    scheduled_alias_identity_binding,
    stable_json_sha256,
)
from scripts.shared.db_client import get_db_client

INSTITUTION_ID = "25000000-0000-0000-0000-000000000001"
IDENTITY_URL = "https://synthetic-alias.example/programas/oferta"
SELECTED_STAGING_ID = "45000000-0000-0000-0000-000000000001"
IGNORED_STAGING_ID = "45000000-0000-0000-0000-000000000002"
SELECTED_COURSE_ID = "75000000-0000-0000-0000-000000000001"
IGNORED_COURSE_ID = "75000000-0000-0000-0000-000000000002"


def _complete(stage: str, row: dict) -> dict:
    fields = scripts_fields(stage)
    completed = {field: None for field in fields}
    completed.update(row)
    return completed


def scripts_fields(stage: str) -> tuple[str, ...]:
    from scripts.core.fg2_bounded_run import _SCHEDULED_ALIAS_CONTENT_FIELDS

    return _SCHEDULED_ALIAS_CONTENT_FIELDS[stage]


def _select(db, table: str, *, service: bool, institution_filter: str) -> list[dict]:
    columns = ",".join(sorted(scripts_fields(table)))
    method = db.select_service_raise if service else db.select_pipeline_raise
    rows = method(
        table,
        filters=institution_filter,
        columns=columns,
        order="id.asc" if table != "course_editorial_state" else "course_id.asc",
        limit=10,
    )
    if not isinstance(rows, list):
        raise SystemExit(f"phase=scheduled_alias_decision|result=FAIL|code={table}_shape")
    return [dict(row) for row in rows]


def main() -> None:
    db = get_db_client()
    owner_filter = f"institution_id=eq.{INSTITUTION_ID}"
    staging = _select(db, "staging_raw", service=False, institution_filter=owner_filter)
    cleansed = _select(db, "cleansed_programs", service=False, institution_filter=owner_filter)
    enriched = _select(db, "enriched_programs", service=False, institution_filter=owner_filter)
    courses = _select(db, "courses", service=True, institution_filter=owner_filter)
    editorial = _select(
        db,
        "course_editorial_state",
        service=True,
        institution_filter=(
            "course_id=in.("
            f"{SELECTED_COURSE_ID},{IGNORED_COURSE_ID})"
        ),
    )

    expected_staging = {SELECTED_STAGING_ID, IGNORED_STAGING_ID}
    expected_courses = {SELECTED_COURSE_ID, IGNORED_COURSE_ID}
    if (
        {str(row.get("id", "")).lower() for row in staging} != expected_staging
        or {str(row.get("id", "")).lower() for row in courses} != expected_courses
        or len(cleansed) != 2
        or len(enriched) != 2
        or {str(row.get("course_id", "")).lower() for row in editorial} != expected_courses
        or any(row.get("status") != "processed" for row in staging)
        or any(row.get("status") != "enriched" for row in cleansed)
        or any(row.get("status") != "synced" for row in enriched)
        or any(str(row.get("institution_id", "")).lower() != INSTITUTION_ID for row in staging + cleansed + enriched + courses)
    ):
        raise SystemExit("phase=scheduled_alias_decision|result=FAIL|code=fixture_inventory_or_status_mismatch")

    staging_by_id = {row["id"].lower(): row for row in staging}
    cleansed_by_staging: dict[str, dict] = {}
    for row in cleansed:
        staging_id = str(row.get("staging_id", "")).lower()
        if staging_id in cleansed_by_staging:
            raise SystemExit("phase=scheduled_alias_decision|result=FAIL|code=duplicate_cleansed_lineage")
        cleansed_by_staging[staging_id] = row
    enriched_by_cleansed: dict[str, dict] = {}
    for row in enriched:
        cleansed_id = str(row.get("cleansed_id", "")).lower()
        if cleansed_id in enriched_by_cleansed:
            raise SystemExit("phase=scheduled_alias_decision|result=FAIL|code=duplicate_enriched_lineage")
        enriched_by_cleansed[cleansed_id] = row
    courses_by_staging: dict[str, dict] = {}
    for staging_id, row in staging_by_id.items():
        matching = [
            course for course in courses
            if course_identity_url(course.get("url") or "")
            == course_identity_url(row.get("url") or "")
        ]
        if len(matching) != 1:
            raise SystemExit("phase=scheduled_alias_decision|result=FAIL|code=course_lineage_not_unique")
        courses_by_staging[staging_id] = matching[0]
    editorial_by_course = {row["course_id"].lower(): row for row in editorial}

    reviewed_lineage = []
    for staging_id in sorted(expected_staging):
        raw = staging_by_id[staging_id]
        clean = cleansed_by_staging.get(staging_id)
        if clean is None:
            raise SystemExit("phase=scheduled_alias_decision|result=FAIL|code=cleansed_lineage_missing")
        enriched_row = enriched_by_cleansed.get(str(clean["id"]).lower())
        if enriched_row is None:
            raise SystemExit("phase=scheduled_alias_decision|result=FAIL|code=enriched_lineage_missing")
        course = courses_by_staging[staging_id]
        state = editorial_by_course.get(str(course["id"]).lower())
        if state is None:
            raise SystemExit("phase=scheduled_alias_decision|result=FAIL|code=editorial_state_missing")
        reviewed_lineage.append({
            "staging_id": staging_id,
            "staging_content_sha256": scheduled_alias_content_sha256("staging_raw", _complete("staging_raw", raw)),
            "cleansed_id": str(clean["id"]).lower(),
            "cleansed_content_sha256": scheduled_alias_content_sha256("cleansed_programs", _complete("cleansed_programs", clean)),
            "enriched_id": str(enriched_row["id"]).lower(),
            "enriched_content_sha256": scheduled_alias_content_sha256("enriched_programs", _complete("enriched_programs", enriched_row)),
            "course_id": str(course["id"]).lower(),
            "course_content_sha256": scheduled_alias_content_sha256("courses", _complete("courses", course)),
            "editorial_state_sha256": scheduled_alias_content_sha256("course_editorial_state", _complete("course_editorial_state", state)),
        })

    inventory = sorted(
        [scheduled_alias_identity_binding(row) for row in staging],
        key=lambda row: row["staging_id"],
    )
    course_inventory = sorted(
        [scheduled_alias_course_binding(row) for row in courses],
        key=lambda row: row["course_id"],
    )
    decision = {
        "decision_id": "fixture-two-complete-course-chains-v1",
        "institution_id": INSTITUTION_ID,
        "identity_url": IDENTITY_URL,
        "selected_staging_id": SELECTED_STAGING_ID,
        "ignored_staging_ids": [IGNORED_STAGING_ID],
        "inventory": inventory,
        "inventory_sha256": stable_json_sha256(inventory),
        "selected_lineage": {
            "course_id": SELECTED_COURSE_ID,
            "ignored_course_ids": [IGNORED_COURSE_ID],
            "course_inventory": course_inventory,
            "course_inventory_sha256": stable_json_sha256(course_inventory),
            "reviewed_lineage": reviewed_lineage,
            "reviewed_lineage_sha256": stable_json_sha256(reviewed_lineage),
        },
        "supersedes_decision_sha256": None,
        "approval_reference": "fixture-only:hypothetical-two-chain-holder",
    }
    payload = {"schema_version": 4, "decisions": [decision]}
    validated = FG2ScheduledAliasDecisionManifest.from_payload(payload)
    target = Path("/run/fg2_scheduled_alias_decisions.json")
    target.write_text(json.dumps(validated.payload, sort_keys=True, separators=(",", ":")), encoding="utf-8")
    target.chmod(0o644)
    print(
        "phase=scheduled_alias_decision|result=PASS|schema=4|rows=2|complete_lineages=2|"
        "decision=hypothetical_fixture_only|"
        f"inventory_sha256={decision['inventory_sha256']}"
    )


if __name__ == "__main__":
    main()
