"""Per-entry schedule-cohort postflight using only the isolated local PostgREST API."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import time
from urllib.parse import parse_qsl, urlsplit

import requests

from scripts.core.fg2_bounded_run import (
    _SCHEDULED_ALIAS_CONTENT_FIELDS,
    course_identity_url,
    course_url_alias_filter,
)
from fg2_291_lineage import (
    validate_manifest_lineage,
    validate_real_source_coverage,
    validate_successful_source_progress,
    validate_staging_scope,
    source_coverage_evidence,
    staging_rows_for_discoveries,
    is_justified_empty_manifest,
    verified_replay_terminal_blockers,
)


SUPABASE_URL = os.environ["SUPABASE_URL"]
BASE_URL = SUPABASE_URL.rstrip("/")
JWT_SECRET = os.environ["FG2_FIXTURE_JWT_SECRET"].encode("utf-8")
PUBLISHABLE_KEY = os.environ["FG2_FIXTURE_PUBLISHABLE_API_KEY"]
SERVICE_KEY = os.environ["FG2_FIXTURE_SECRET_API_KEY"]
ADMIN_SUBJECT = "30000000-0000-0000-0000-000000000001"


def fail(code: str) -> None:
    raise SystemExit(f"phase=fg2_291_admin|result=FAIL|code={code}")


def is_local_postgrest_target(value: str) -> bool:
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except (TypeError, ValueError):
        return False
    return (
        parsed.scheme == "http"
        and parsed.hostname == "postgrest"
        and port == 3000
        and parsed.path in {"", "/"}
        and parsed.username is None
        and parsed.password is None
        and not parsed.query
        and not parsed.fragment
    )


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _jwt(role: str, subject: str | None = None) -> str:
    now = int(time.time())
    claims = {"role": role, "iat": now, "exp": now + 3600}
    if subject:
        claims.update({"sub": subject, "aal": "aal2"})
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _b64(json.dumps(claims, separators=(",", ":")).encode())
    unsigned = f"{header}.{payload}"
    signature = _b64(hmac.new(JWT_SECRET, unsigned.encode("ascii"), hashlib.sha256).digest())
    return f"{unsigned}.{signature}"


SERVICE_JWT = _jwt("service_role")
ADMIN_JWT = _jwt("authenticated", ADMIN_SUBJECT)


SERVICE_HEADERS = {
    "apikey": SERVICE_KEY,
    "Authorization": f"Bearer {SERVICE_JWT}",
}
ADMIN_HEADERS = {
    "apikey": PUBLISHABLE_KEY,
    "Authorization": f"Bearer {ADMIN_JWT}",
    "Content-Type": "application/json",
}


def get(path: str, params: dict) -> list:
    response = requests.get(
        f"{BASE_URL}/rest/v1/{path}", headers=SERVICE_HEADERS, params=params, timeout=20
    )
    if response.status_code != 200:
        fail(f"{path}_http_{response.status_code}")
    try:
        value = response.json()
    except ValueError:
        fail(f"{path}_shape")
    if not isinstance(value, list):
        fail(f"{path}_shape")
    return value


def rpc(name: str, payload: dict) -> list:
    response = requests.post(
        f"{BASE_URL}/rest/v1/rpc/{name}", json=payload,
        headers=ADMIN_HEADERS, timeout=20,
    )
    if response.status_code != 200:
        fail(f"{name}_http_{response.status_code}")
    try:
        value = response.json()
    except ValueError:
        fail(f"{name}_shape")
    if not isinstance(value, list) or len(value) != 1 or value[0].get("error") is not None:
        fail(f"{name}_error")
    return value[0].get("courses") or []


def _ids_filter(values: set[str] | list[str]) -> str:
    ids = sorted({str(value).lower() for value in values if value})
    if not ids:
        fail("empty_identity_filter")
    return "in.(" + ",".join(ids) + ")"


def _editorial_manual_equal(before: dict, after: dict) -> bool:
    fixed = (
        "editorial_status", "manual_overrides", "manual_updated_at", "manual_updated_by",
        "is_sponsored", "lead_cta_enabled", "published_at", "archived_at",
    )
    if any(before.get(key) != after.get(key) for key in fixed):
        return False
    manual_fields = set((before.get("manual_overrides") or {}).keys())
    manual_fields.update(
        field for field, source in (before.get("field_sources") or {}).items()
        if source == "manual_override"
    )
    for column in ("field_sources", "field_timestamps"):
        old, new = before.get(column) or {}, after.get(column) or {}
        if any(old.get(field) != new.get(field) for field in manual_fields):
            return False
    return True


def manifest_matches_snapshot(snapshot_sha, manifest_sha, environment):
    if snapshot_sha == manifest_sha:
        return True
    if environment.get("FG2_REAL_DB_TARGET") != "snapshot_seeded_pg17_postgrest":
        return False
    base = environment.get("FG2_REAL_EGRESS_BASE_SHA", "")
    tree = environment.get("FG2_REAL_CANDIDATE_TREE", "")
    diff = environment.get("FG2_REAL_DIFF_SHA256", "")
    if (snapshot_sha != base or len(base) != 40 or len(tree) != 40 or len(diff) != 64
            or any(c not in "0123456789abcdef" for c in base + tree + diff)):
        return False
    expected = hashlib.sha256(("local-simulated-schedule\0" + "\0".join((base, tree, diff))).encode()).hexdigest()[:40]
    return manifest_sha == expected and environment.get("GITHUB_SHA") == expected


def main() -> None:
    if not is_local_postgrest_target(SUPABASE_URL):
        fail("local_postgrest_target_required")
    provider_boundary = os.environ.get("FG2_291_PROVIDER_BOUNDARY", "unspecified")
    if provider_boundary not in {"unspecified", "synthetic_fixture", "synthetic_loopback", "real_external", "stored_response_replay"}:
        fail("provider_boundary_invalid")
    snapshot = json.loads(Path(os.environ["FG2_291_SNAPSHOT"]).read_text(encoding="utf-8"))
    manifest_path = Path(os.environ["FG2_291_MANIFEST"])
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    selector = json.loads(Path(os.environ["FG2_291_SELECTOR"]).read_text(encoding="utf-8"))
    if "institutions" not in snapshot or not isinstance(snapshot.get("staging"), list):
        fail("pro_snapshot_schema_required")
    if not manifest_matches_snapshot(snapshot.get("main_sha"), manifest.get("source_sha"), os.environ):
        fail("manifest_snapshot_main_mismatch")
    expected_profiles = selector.get("selected")
    if not isinstance(expected_profiles, list) or not expected_profiles:
        fail("selector_artifact_invalid")
    selected_ids = {str(row.get("institution_id", "")).lower() for row in expected_profiles}
    if "" in selected_ids or len(selected_ids) != len(expected_profiles):
        fail("selector_identity_duplicate_or_missing")

    results = manifest.get("institutions")
    if not isinstance(results, list):
        fail("manifest_institution_results_missing")
    result_ids = {
        str(row.get("institution_id") or row.get("id") or "").lower()
        for row in results if isinstance(row, dict)
    }
    if result_ids != selected_ids or len(results) != len(selected_ids):
        fail("manifest_selected_source_set_mismatch")
    successful_progress_errors = validate_successful_source_progress(results)
    if successful_progress_errors:
        fail("manifest_" + successful_progress_errors[0])
    real_source_coverage_errors = validate_real_source_coverage(
        results,
        selected_ids,
    )
    approved_effects_digest = os.environ.get("FG2_REAL_EGRESS_APPROVED_EFFECTS_SHA256", "")
    real_egress_enabled = (
        os.environ.get("FG2_REAL_EGRESS_MODE") == "1"
        and os.environ.get("FG2_REAL_EGRESS_APPROVED") == "1"
        and bool(os.environ.get("FG2_REAL_EGRESS_RESERVATION_PATH", "").strip())
        and bool(os.environ.get("FG2_REAL_EGRESS_LEDGER", "").strip())
        and len(approved_effects_digest) == 64
        and all(char in "0123456789abcdef" for char in approved_effects_digest)
    )
    manifest_coverage_status, real_source_coverage_status = source_coverage_evidence(
        provider_boundary,
        real_source_coverage_errors,
        real_egress_enabled=real_egress_enabled,
    )
    require_real_source_coverage = os.environ.get(
        "FG2_REQUIRE_REAL_SOURCE_COVERAGE", ""
    ).strip().lower() in {"1", "true", "yes"}
    require_complete_offline = os.environ.get("FG2_OFFLINE_REQUIRE_COMPLETE_COVERAGE") == "1"
    if require_complete_offline and manifest_coverage_status != "PASS":
        fail("offline_manifest_coverage_" + (real_source_coverage_errors or ["not_proven"])[0])
    if require_real_source_coverage and real_source_coverage_errors:
        fail("real_source_coverage_" + real_source_coverage_errors[0])
    if require_real_source_coverage and real_source_coverage_status != "PASS":
        fail("real_source_coverage_external_evidence_required")
    profile_by_id = {str(row["id"]).lower(): row for row in snapshot["institutions"]}
    if not selected_ids.issubset(profile_by_id):
        fail("selected_profile_missing_from_snapshot")
    slug_by_id = {key: value["slug"] for key, value in profile_by_id.items()}
    for row in results:
        outcome = row.get("result")
        if outcome not in {"complete", "partial", "blocked", "deferred", "resumed", "no_op"}:
            fail("manifest_source_outcome_invalid")
        if outcome == "no_op" and row.get("result_reason") not in {
            "successful_fetch_no_new_course_rows",
            "successful_refresh_content_unchanged",
        }:
            fail("no_op_source_lacks_success_evidence")

    entries = manifest.get("entries")
    discoveries = manifest.get("discovery_rows")
    if not isinstance(entries, list):
        fail("manifest_entries_invalid")
    allow_justified_noop = os.environ.get("FG2_ALLOW_JUSTIFIED_NOOP", "") == "1"
    verified_blocked_replay = (
        os.environ.get("FG2_ALLOW_VERIFIED_REPLAY_BLOCKERS") == "1"
        and provider_boundary == "synthetic_loopback"
        and not require_real_source_coverage
        and verified_replay_terminal_blockers(manifest, snapshot)
    )
    if not entries and not ((allow_justified_noop and is_justified_empty_manifest(manifest)) or verified_blocked_replay):
        fail("manifest_entries_empty")
    if verified_blocked_replay:
        print("phase=fg2_replay_acceptance|result=VERIFIED_TERMINAL_BLOCKERS_PRESERVED|functional_go=false|real_source_coverage=NOT_PROVEN")
    if not isinstance(discoveries, list):
        fail("manifest_discovery_rows_missing")
    entry_ids = {str(row.get("staging_id", "")).lower() for row in entries if isinstance(row, dict)}
    if len(entry_ids) != len(entries) or "" in entry_ids:
        fail("manifest_entry_identity_duplicate_or_missing")
    selected_stage_baseline = [
        row for row in snapshot["staging"]
        if str(row.get("institution_id", "")).lower() in selected_ids
    ]
    current_stage = get(
        "staging_raw",
        {
            "select": "id,institution_id,url,status,content_hash,effective_url,canonical_url,last_harvested_at,discard_reason,processing_error,metadata",
            "institution_id": _ids_filter(selected_ids),
            "limit": 1000,
        },
    )
    stage_scope_errors = validate_staging_scope(selected_stage_baseline, current_stage, manifest)
    if stage_scope_errors:
        fail("staging_scope_" + stage_scope_errors[0])
    lineage_staging_rows, lineage_staging_errors = staging_rows_for_discoveries(
        current_stage, manifest
    )
    if lineage_staging_errors:
        fail("lineage_staging_" + lineage_staging_errors[0])

    alias_redirect_rows = manifest.get("scheduled_alias_redirect_coverage", [])
    if not isinstance(alias_redirect_rows, list):
        fail("scheduled_alias_redirect_coverage_invalid")
    stage_ids = sorted(
        entry_ids
        | {x["target_staging_id"] for x in manifest.get("redirect_course_coverage", [])}
        | {
            str(value).lower()
            for row in alias_redirect_rows if isinstance(row, dict)
            for value in (row.get("source_staging_id"), row.get("target_staging_id"))
            if isinstance(value, str)
        }
    )
    cleansed_rows = get(
        "cleansed_programs",
        {"select": ",".join(_SCHEDULED_ALIAS_CONTENT_FIELDS["cleansed_programs"]), "staging_id": _ids_filter(stage_ids), "limit": 1000},
    ) if stage_ids else []
    clean_ids = {str(row.get("id", "")).lower() for row in cleansed_rows}
    if entries and not clean_ids:
        fail("manifest_cleansed_rows_missing")
    enriched_rows = get(
        "enriched_programs",
        {"select": ",".join(_SCHEDULED_ALIAS_CONTENT_FIELDS["enriched_programs"]), "cleansed_id": _ids_filter(clean_ids), "limit": 1000},
    ) if clean_ids else []
    if entries and not enriched_rows:
        fail("manifest_enriched_rows_missing")

    alias_courses_by_id = {}
    for enriched in enriched_rows:
        url = enriched.get("url")
        if not isinstance(url, str) or not url:
            fail("enriched_url_missing")
        query = dict(parse_qsl(course_url_alias_filter([url]), keep_blank_values=True))
        if len(query) != 1 or "url" not in query:
            fail("course_alias_filter_invalid")
        candidates = get(
            "courses",
            {"select": ",".join(_SCHEDULED_ALIAS_CONTENT_FIELDS["courses"]), **query, "limit": 100},
        )
        for course in candidates:
            alias_courses_by_id[str(course.get("id", "")).lower()] = course
    if entries and not alias_courses_by_id:
        fail("manifest_course_identity_missing")

    all_baseline_courses = snapshot.get("courses")
    all_baseline_editorial = snapshot.get("editorial")
    if not isinstance(all_baseline_courses, list) or not isinstance(all_baseline_editorial, list):
        fail("snapshot_course_editorial_baseline_missing")
    baseline_courses = [
        row for row in all_baseline_courses
        if str(row.get("institution_id", "")).lower() in selected_ids
    ]
    baseline_course_ids = {str(row.get("id", "")).lower() for row in baseline_courses}
    baseline_editorial = [
        row for row in all_baseline_editorial
        if str(row.get("course_id", "")).lower() in baseline_course_ids
    ]
    current_courses = get(
        "courses",
        {"select": "id,institution_id,url,is_active,is_verified,last_404_at", "institution_id": _ids_filter(selected_ids), "limit": 1000},
    )
    current_by_id = {str(row.get("id", "")).lower(): row for row in current_courses}
    if len(current_by_id) != len(current_courses) or not baseline_course_ids.issubset(current_by_id):
        fail("existing_course_identity_missing_or_duplicate")
    for before in baseline_courses:
        current = current_by_id.get(str(before.get("id", "")).lower())
        if not current or any(current.get(field) != before.get(field) for field in ("institution_id", "url", "is_active", "is_verified", "last_404_at")):
            fail("existing_course_identity_or_gate_changed")

    all_course_ids = set(current_by_id) | set(alias_courses_by_id)
    state_columns = ",".join(_SCHEDULED_ALIAS_CONTENT_FIELDS["course_editorial_state"])
    editorial_states = get(
        "course_editorial_state",
        {"select": state_columns, "course_id": _ids_filter(all_course_ids), "limit": 1000},
    ) if all_course_ids else []
    editorial_by_id = {str(row.get("course_id", "")).lower(): row for row in editorial_states}
    baseline_editorial_by_id = {str(row.get("course_id", "")).lower(): row for row in baseline_editorial}
    for course_id, before in baseline_editorial_by_id.items():
        after = editorial_by_id.get(course_id)
        if after is None or not _editorial_manual_equal(before, after):
            fail("existing_editorial_manual_state_changed")

    public_ids = {
        str(row.get("id", "")).lower()
        for row in get("courses_public_effective", {"select": "id", "id": _ids_filter(all_course_ids), "limit": 1000})
    } if all_course_ids else set()
    baseline_public_ids = {
        str(value).lower()
        for value in snapshot.get("public_course_ids", [])
        if str(value).lower() in baseline_course_ids
    }
    if public_ids != baseline_public_ids:
        fail("public_course_set_changed")

    lineage_errors = validate_manifest_lineage(
        manifest,
        staging_rows=lineage_staging_rows,
        cleansed_rows=cleansed_rows,
        enriched_rows=enriched_rows,
        courses=list(alias_courses_by_id.values()),
        editorial_states=editorial_states,
        baseline_courses=baseline_courses,
        baseline_editorial_states=baseline_editorial,
        public_course_ids=public_ids,
        require_real_provider=True,
        baseline_cleansed=snapshot.get("cleansed", []),
        baseline_enriched=snapshot.get("enriched", []),
    )
    if lineage_errors:
        fail("lineage_" + lineage_errors[0])

    new_course_ids = set(current_by_id) - baseline_course_ids
    clean_by_staging = {
        str(row.get("staging_id", "")).lower(): row for row in cleansed_rows
    }
    enriched_by_clean = {
        str(row.get("cleansed_id", "")).lower(): row for row in enriched_rows
    }
    manifested_new_course_ids = set()
    for entry in entries:
        if entry.get("course_id") is not None:
            continue
        clean = clean_by_staging.get(str(entry.get("staging_id", "")).lower())
        enriched = enriched_by_clean.get(str(clean.get("id", "")).lower()) if clean else None
        if not enriched or not enriched.get("url"):
            fail("new_entry_course_lineage_missing")
        try:
            identity = course_identity_url(enriched["url"])
            matching = [
                course for course in alias_courses_by_id.values()
                if course_identity_url(str(course.get("url") or "")) == identity
            ]
        except (TypeError, ValueError):
            fail("new_entry_course_identity_invalid")
        if len(matching) != 1 or str(matching[0].get("institution_id", "")).lower() != str(entry.get("institution_id", "")).lower():
            fail("new_entry_course_identity_missing_ambiguous_or_foreign")
        manifested_new_course_ids.add(str(matching[0].get("id", "")).lower())
    if new_course_ids != manifested_new_course_ids:
        fail("new_course_set_outside_manifest")

    role = requests.post(
        f"{BASE_URL}/rest/v1/rpc/admin_current_user_role", json={}, headers=ADMIN_HEADERS, timeout=20
    )
    aal2 = requests.post(
        f"{BASE_URL}/rest/v1/rpc/admin_has_aal2", json={}, headers=ADMIN_HEADERS, timeout=20
    )
    if role.status_code != 200 or role.json() != "admin" or aal2.status_code != 200 or aal2.json() is not True:
        fail("admin_gate")
    for course_id in sorted(new_course_ids):
        state = editorial_by_id.get(course_id)
        if not state or state.get("editorial_status") != "pending_review":
            fail("new_course_not_pending_review")
        course = current_by_id[course_id]
        institution_id = str(course.get("institution_id", "")).lower()
        slug = slug_by_id.get(institution_id)
        if not slug:
            fail("new_course_owner_not_in_snapshot")
        queue = rpc(
            "admin_get_course_queue_filtered",
            {"p_first": 100, "p_after_cursor": None, "p_editorial_status": "pending_review", "p_quality_status": None, "p_institution_slug": slug},
        )
        if course_id not in {str(row.get("course_id", "")).lower() for row in queue}:
            fail("new_course_missing_from_admin_queue")

    for row in results:
        institution_id = str(row.get("institution_id") or row.get("id") or "").lower()
        print(
            "phase=fg2_291_source_postflight|result=PASS|slug=" + slug_by_id[institution_id]
            + "|outcome=" + str(row.get("result"))
            + "|reason_code=" + str(row.get("result_reason") or "none")
            + "|http_requests=" + str(row.get("http_requests", 0))
            + "|unique_urls=" + str(row.get("unique_urls", 0))
        )
    for entry in entries:
        print(
            "phase=fg2_291_entry_postflight|result=PASS|institution_id="
            + str(entry.get("institution_id"))
            + "|staging_id=" + str(entry.get("staging_id"))
            + "|course_id=" + str(entry.get("course_id") or "new")
            + "|provider=" + str(next(
                (
                    str(row.get("provider_used") or "").split("|", 1)[0].strip().casefold()
                    if str(row.get("provider_used") or "").split("|", 1)[0].strip().casefold() in {"openai", "cloudflare"}
                    else "other"
                    for row in enriched_rows
                    if str(row.get("cleansed_id", "")).lower() in {
                        str(clean.get("id", "")).lower() for clean in cleansed_rows
                        if str(clean.get("staging_id", "")).lower() == str(entry.get("staging_id", "")).lower()
                    }
                ),
                "missing",
            ))
            + "|provider_boundary=" + provider_boundary
            + "|editorial=" + ("pending_review" if entry.get("course_id") is None else "preserved")
        )
    print(
        "phase=fg2_291_postflight|result=PASS|lineage=PASS|selected_sources=" + str(len(results))
        + "|entries=" + str(len(entries))
        + "|new_courses_pending_review=" + str(len(new_course_ids))
        + "|public_created=0|manual_editorial_preserved=true|provider_boundary=" + provider_boundary
        + "|selected_source_manifest_coverage=" + manifest_coverage_status
        + "|real_source_coverage=" + real_source_coverage_status
        + "|admin_noop=" + str(not entries).lower()
        + ("|coverage_errors=" + ",".join(real_source_coverage_errors) if real_source_coverage_errors else "")
    )


if __name__ == "__main__":
    main()
