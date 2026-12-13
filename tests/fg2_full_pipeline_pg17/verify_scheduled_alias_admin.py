"""Verify both reviewed alias chains remain visible to local Admin, unpublished."""

from __future__ import annotations

import os
import requests

from sitecustomize import SERVICE_JWT, _jwt
from verify_admin_queue import ADMIN_ID, BASE_URL, call
from verify_fg2_291_admin import SUPABASE_URL, is_local_postgrest_target

INSTITUTION_ID = "25000000-0000-0000-0000-000000000001"
HOLDER_COURSE_ID = "75000000-0000-0000-0000-000000000001"
ALIAS_COURSE_ID = "75000000-0000-0000-0000-000000000002"
IDENTITY_URL = "https://synthetic-alias.example/programas/oferta"
EXPECTED_MANUAL_NAMES = {
    HOLDER_COURSE_ID: "Título manual sintético preservado",
    ALIAS_COURSE_ID: "Título manual histórico del alias",
}


def main() -> None:
    if not is_local_postgrest_target(SUPABASE_URL):
        raise SystemExit("phase=scheduled_alias_admin|result=FAIL|code=local_postgrest_target_required")
    user_token = _jwt(role="authenticated", sub=ADMIN_ID)
    role = call("admin_current_user_role", {}, user_token)
    aal2 = call("admin_has_aal2", {}, user_token)
    if role.status_code != 200 or role.json() != "admin" or aal2.status_code != 200 or aal2.json() is not True:
        raise SystemExit("phase=scheduled_alias_admin|result=FAIL|code=fixture_admin_gate")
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
        raise SystemExit(f"phase=scheduled_alias_admin|result=FAIL|code=rpc_http_{queue.status_code}")
    try:
        [row] = queue.json()
        courses = row["courses"]
    except (ValueError, TypeError, KeyError):
        raise SystemExit("phase=scheduled_alias_admin|result=FAIL|code=rpc_shape") from None
    courses_by_id = {
        str(course.get("course_id", "")).lower(): course
        for course in courses
        if isinstance(course, dict)
    } if isinstance(courses, list) else {}
    if (
        row.get("error") is not None
        or len(courses_by_id) != 9
        or len(courses_by_id) != len(courses)
        or not {HOLDER_COURSE_ID, ALIAS_COURSE_ID}.issubset(courses_by_id)
        or any(course.get("editorial_status") != "pending_review" for course in courses_by_id.values())
        or str(courses_by_id[HOLDER_COURSE_ID].get("course_url") or "").rstrip("/") != IDENTITY_URL
    ):
        raise SystemExit("phase=scheduled_alias_admin|result=FAIL|code=queue_identity_or_editorial_mismatch")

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
        raise SystemExit("phase=scheduled_alias_admin|result=FAIL|code=editorial_read")
    states = {str(item.get("course_id", "")).lower(): item for item in editorial.json()}
    if set(states) != set(EXPECTED_MANUAL_NAMES) or any(
        states[course_id].get("editorial_status") != "pending_review"
        or states[course_id].get("manual_overrides", {}).get("name") != expected_name
        for course_id, expected_name in EXPECTED_MANUAL_NAMES.items()
    ):
        raise SystemExit("phase=scheduled_alias_admin|result=FAIL|code=editorial_override_changed")
    print(
        "phase=scheduled_alias_admin|result=PASS|rows=9|editorial=pending_review|"
        "manual_overrides=preserved|public=0"
    )


if __name__ == "__main__":
    main()
