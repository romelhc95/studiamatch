"""Verify Admin queue and lineage after the natural continuation run."""

from __future__ import annotations

import os
import requests

from scripts.shared.db_client import get_db_client
from verify_admin_queue import ADMIN_ID, call
from verify_fg2_291_admin import BASE_URL, SUPABASE_URL, is_local_postgrest_target
from verify_scheduled_alias_admin import (
    ALIAS_COURSE_ID,
    EXPECTED_MANUAL_NAMES,
    HOLDER_COURSE_ID,
    INSTITUTION_ID,
)
from sitecustomize import SERVICE_JWT, _jwt

RESUMED_URLS = {
    f"https://synthetic-alias.example/programas/extra-{index:02d}"
    for index in (7, 8)
}


def main() -> None:
    if not is_local_postgrest_target(SUPABASE_URL):
        raise SystemExit("phase=scheduled_alias_window_2_admin|result=FAIL|code=nonlocal_target")
    user_token = _jwt(role="authenticated", sub=ADMIN_ID)
    role = call("admin_current_user_role", {}, user_token)
    aal2 = call("admin_has_aal2", {}, user_token)
    if role.status_code != 200 or role.json() != "admin" or aal2.status_code != 200 or aal2.json() is not True:
        raise SystemExit("phase=scheduled_alias_window_2_admin|result=FAIL|code=fixture_admin_gate")
    queue = call(
        "admin_get_course_queue_filtered",
        {
            "p_first": 20,
            "p_after_cursor": None,
            "p_editorial_status": "pending_review",
            "p_quality_status": None,
            "p_institution_slug": "fg2-scheduled-alias",
        },
        user_token,
    )
    if queue.status_code != 200:
        raise SystemExit(f"phase=scheduled_alias_window_2_admin|result=FAIL|code=rpc_http_{queue.status_code}")
    try:
        [row] = queue.json()
        queue_courses = row["courses"]
    except (ValueError, TypeError, KeyError):
        raise SystemExit("phase=scheduled_alias_window_2_admin|result=FAIL|code=rpc_shape") from None
    by_id = {
        str(course.get("course_id", "")).lower(): course
        for course in queue_courses if isinstance(course, dict)
    } if isinstance(queue_courses, list) else {}
    if (
        row.get("error") is not None
        or len(by_id) != 11
        or len(by_id) != len(queue_courses)
        or not {HOLDER_COURSE_ID, ALIAS_COURSE_ID}.issubset(by_id)
        or any(course.get("editorial_status") != "pending_review" for course in by_id.values())
    ):
        raise SystemExit("phase=scheduled_alias_window_2_admin|result=FAIL|code=queue_identity_or_editorial_mismatch")

    db = get_db_client()
    tables = {
        table: db.select_service_raise(
            table,
            filters=f"institution_id=eq.{INSTITUTION_ID}",
            columns={
                "staging_raw": "id,url,status,institution_id,content_hash,effective_url,canonical_url",
                "cleansed_programs": "id,staging_id,institution_id,status,url",
                "enriched_programs": "id,cleansed_id,institution_id,status,url",
                "courses": "id,institution_id,url,is_active,is_verified",
            }[table],
            order="id.asc",
            limit=20,
        )
        for table in ("staging_raw", "cleansed_programs", "enriched_programs", "courses")
    }
    expected_counts = {"staging_raw": 11, "cleansed_programs": 11, "enriched_programs": 11, "courses": 11}
    if any(not isinstance(tables[name], list) or len(tables[name]) != count for name, count in expected_counts.items()):
        raise SystemExit("phase=scheduled_alias_window_2_admin|result=FAIL|code=lineage_cardinality")
    new_staging = [row for row in tables["staging_raw"] if row.get("url") in RESUMED_URLS]
    if len(new_staging) != 2 or any(row.get("status") != "processed" for row in new_staging):
        raise SystemExit("phase=scheduled_alias_window_2_admin|result=FAIL|code=continued_staging_missing")
    for staging in new_staging:
        new_cleansed = [row for row in tables["cleansed_programs"] if row.get("staging_id") == staging.get("id")]
        if len(new_cleansed) != 1 or new_cleansed[0].get("status") != "enriched":
            raise SystemExit("phase=scheduled_alias_window_2_admin|result=FAIL|code=continued_cleansed_missing")
        new_enriched = [row for row in tables["enriched_programs"] if row.get("cleansed_id") == new_cleansed[0].get("id")]
        if len(new_enriched) != 1 or new_enriched[0].get("status") != "synced":
            raise SystemExit("phase=scheduled_alias_window_2_admin|result=FAIL|code=continued_enriched_missing")
    if len({row.get("staging_id") for row in tables["cleansed_programs"]}) != 11 \
       or len({row.get("cleansed_id") for row in tables["enriched_programs"]}) != 11 \
       or len({row.get("url") for row in tables["courses"]}) != 11:
        raise SystemExit("phase=scheduled_alias_window_2_admin|result=FAIL|code=duplicate_lineage")

    editorial = requests.get(
        f"{BASE_URL}/rest/v1/course_editorial_state",
        params={
            "select": "course_id,editorial_status,manual_overrides",
            "course_id": f"in.({HOLDER_COURSE_ID},{ALIAS_COURSE_ID})",
        },
        headers={
            "apikey": os.environ["FG2_FIXTURE_SECRET_API_KEY"],
            "Authorization": f"Bearer {SERVICE_JWT}",
        },
        timeout=10,
    )
    if editorial.status_code != 200 or len(editorial.json()) != 2:
        raise SystemExit("phase=scheduled_alias_window_2_admin|result=FAIL|code=editorial_read")
    states = {str(item.get("course_id", "")).lower(): item for item in editorial.json()}
    if any(
        states.get(course_id, {}).get("editorial_status") != "pending_review"
        or states.get(course_id, {}).get("manual_overrides", {}).get("name") != name
        for course_id, name in EXPECTED_MANUAL_NAMES.items()
    ):
        raise SystemExit("phase=scheduled_alias_window_2_admin|result=FAIL|code=manual_override_changed")

    public = db.select_service_raise(
        "courses_public_effective",
        filters=f"institution_id=eq.{INSTITUTION_ID}",
        columns="id",
        limit=5,
    )
    if public:
        raise SystemExit("phase=scheduled_alias_window_2_admin|result=FAIL|code=public_effective_rows")
    print(
        "phase=scheduled_alias_window_2_admin|result=PASS|rows=11|"
        "continuation=2_resumed|alias=preserved|editorial=pending_review|public=0"
    )


if __name__ == "__main__":
    main()
