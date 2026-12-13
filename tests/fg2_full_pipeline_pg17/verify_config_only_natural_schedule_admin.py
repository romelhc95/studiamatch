"""Exercise Admin's real queue/count RPCs for the fresh config-only fixture."""

from __future__ import annotations

import sys

from verify_admin_queue import ADMIN_ID, BASE_URL, SERVICE_JWT, _jwt, call, fail
from verify_fg2_291_admin import SUPABASE_URL, is_local_postgrest_target
import requests


SLUG = "fresh-config-only"
EXPECTED_URL = "https://synthetic-alias.example/programas/analitica-operativa/"


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in {"initial", "repeat"}:
        fail("config_only_admin_arguments")
    if not is_local_postgrest_target(SUPABASE_URL):
        fail("config_only_admin_nonlocal_target")
    state = sys.argv[1]
    user_token = _jwt(role="authenticated", sub=ADMIN_ID)
    role = call("admin_current_user_role", {}, user_token)
    aal2 = call("admin_has_aal2", {}, user_token)
    if role.status_code != 200 or role.json() != "admin" or aal2.status_code != 200 or aal2.json() is not True:
        fail("config_only_admin_identity")
    queue = call(
        "admin_get_course_queue_filtered",
        {
            "p_first": 20,
            "p_after_cursor": None,
            "p_editorial_status": "pending_review",
            "p_quality_status": None,
            "p_institution_slug": SLUG,
        },
        user_token,
    )
    if queue.status_code != 200:
        fail(f"config_only_admin_queue_http_{queue.status_code}")
    try:
        row = queue.json()[0]
        courses = row["courses"]
    except (ValueError, IndexError, KeyError, TypeError):
        fail("config_only_admin_queue_shape")
    if row.get("error") is not None or not isinstance(courses, list) or len(courses) != 1:
        fail("config_only_admin_queue_count")
    course = courses[0]
    if (
        course.get("institution_slug") != SLUG
        or course.get("course_url") != EXPECTED_URL
        or course.get("editorial_status") != "pending_review"
        or not course.get("course_id")
    ):
        fail("config_only_admin_course_binding")
    count = call(
        "admin_count_course_queue_filtered",
        {"p_editorial_status": "pending_review", "p_quality_status": None, "p_institution_slug": SLUG},
        user_token,
    )
    if count.status_code != 200:
        fail(f"config_only_admin_count_http_{count.status_code}")
    try:
        total = count.json()[0].get("total")
    except (ValueError, IndexError, TypeError):
        fail("config_only_admin_count_shape")
    if total != 1:
        fail("config_only_admin_count_mismatch")
    public = requests.get(
        f"{BASE_URL}/rest/v1/courses_public_effective?select=id",
        headers={"apikey": __import__("os").environ["FG2_FIXTURE_SECRET_API_KEY"], "Authorization": f"Bearer {SERVICE_JWT}"},
        timeout=10,
    )
    if public.status_code != 200 or public.json() != []:
        fail("config_only_admin_publication")
    print(
        "phase=config_only_schedule_admin|result=PASS|"
        f"state={state}|pending=1|course_id_bound=true|public_effective=0"
    )


if __name__ == "__main__":
    main()
