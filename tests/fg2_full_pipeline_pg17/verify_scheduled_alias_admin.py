"""Check that the selected synthetic alias remains in Admin and unpublished."""

from __future__ import annotations

import os
import requests

from sitecustomize import SERVICE_JWT, _jwt
from verify_admin_queue import ADMIN_ID, BASE_URL, call
from verify_fg2_291_admin import SUPABASE_URL, is_local_postgrest_target

INSTITUTION_ID = "25000000-0000-0000-0000-000000000001"
COURSE_ID = "75000000-0000-0000-0000-000000000001"
IDENTITY_URL = "https://synthetic-alias.example/programas/oferta"
EXPECTED_MANUAL_NAME = "Título manual sintético preservado"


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
    if (
        row.get("error") is not None
        or not isinstance(courses, list)
        or len(courses) != 1
        or str(courses[0].get("course_id", "")).lower() != COURSE_ID
        or str(courses[0].get("course_url", "")).rstrip("/") != IDENTITY_URL.rstrip("/")
        or courses[0].get("editorial_status") != "pending_review"
    ):
        raise SystemExit("phase=scheduled_alias_admin|result=FAIL|code=queue_identity_or_editorial_mismatch")

    editorial = requests.get(
        f"{BASE_URL}/rest/v1/course_editorial_state",
        params={"select": "course_id,editorial_status,manual_overrides", "course_id": f"eq.{COURSE_ID}"},
        headers={
            "apikey": os.environ["FG2_FIXTURE_SECRET_API_KEY"],
            "Authorization": f"Bearer {SERVICE_JWT}",
        },
        timeout=10,
    )
    if editorial.status_code != 200 or len(editorial.json()) != 1:
        raise SystemExit("phase=scheduled_alias_admin|result=FAIL|code=editorial_read")
    [state] = editorial.json()
    if (
        state.get("editorial_status") != "pending_review"
        or state.get("manual_overrides", {}).get("name") != EXPECTED_MANUAL_NAME
    ):
        raise SystemExit("phase=scheduled_alias_admin|result=FAIL|code=editorial_override_changed")
    print("phase=scheduled_alias_admin|result=PASS|rows=1|editorial=pending_review|manual_override=preserved|public=0")


if __name__ == "__main__":
    main()
