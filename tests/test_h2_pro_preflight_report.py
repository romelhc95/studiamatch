from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import requests

from scripts.maintenance import check_db_parity, db_migrate, h2_pro_preflight_report as preflight
from scripts.maintenance.pro_h3_migration_manifest import (
    H2_CURRENT_OBSERVATION_MIGRATION,
    H2_EXPAND_BASELINE_MIGRATIONS,
    H2_EXPAND_MIGRATIONS,
)


COURSE_ROWS = [
    {
        "id": "synthetic-course-001",
        "institution_id": "synthetic-institution-001",
        "slug": "synthetic-course",
        "is_active": True,
        "is_verified": True,
        "url": "https://synthetic.invalid/course",
    }
]
PROFILE_ROWS = [
    {
        "institution_id": "synthetic-institution-001",
        "production_enabled": True,
        "notes": "synthetic profile",
    }
]


def test_module_import_does_not_pollute_machine_readable_stdout() -> None:
    result = subprocess.run(
        [sys.executable, "-c", "import scripts.maintenance.h2_pro_preflight_report"],
        cwd=preflight.ROOT_DIR,
        capture_output=True,
        check=False,
        text=True,
        timeout=10,
    )

    assert result.returncode == 0
    assert result.stdout == ""


def install_read_fakes(
    monkeypatch: pytest.MonkeyPatch,
    *,
    migration_names: tuple[str, ...] = (),
    public_objects: dict[str, bool] | None = None,
    crawler_exclusions_present: bool = False,
    crawler_exclusions_empty: bool = True,
) -> None:
    presence = public_objects or {}

    def public_rows(_db, table: str, columns: str):
        expected_surface = preflight.H2_PUBLIC_VIEW if presence.get(preflight.H2_PUBLIC_VIEW) else "courses"
        assert (table, columns) == (expected_surface, "id")
        return [{"id": row["id"]} for row in COURSE_ROWS]

    def service_rows(_db, table: str, columns: str):
        if table == "courses":
            assert columns == "id,institution_id,slug,is_active,is_verified,url"
            return COURSE_ROWS
        if table == "institution_site_profiles":
            assert columns == "institution_id,production_enabled,notes"
            return PROFILE_ROWS
        if table == "supabase_migrations":
            assert columns == "name"
            return [{"name": name} for name in migration_names]
        raise AssertionError(f"unexpected service read: {table}.{columns}")

    monkeypatch.setattr(preflight, "select_public_all", public_rows)
    monkeypatch.setattr(preflight, "select_service_all", service_rows)
    monkeypatch.setattr(
        preflight,
        "table_exists",
        lambda _db, table: crawler_exclusions_present if table == "crawler_exclusions" else presence.get(table, False),
    )
    monkeypatch.setattr(
        preflight,
        "table_has_rows",
        lambda _db, table: not crawler_exclusions_empty if table == "crawler_exclusions" else False,
    )


def install_additive_refresh_fakes(
    monkeypatch: pytest.MonkeyPatch,
    *,
    applied: tuple[str, ...] | None = None,
    public_count: int = 222,
    public_extra_id: str | None = None,
    duplicate_slug: bool = False,
    missing_object: str | None = None,
    crawler_exclusions_present: bool = False,
    expected_digest: str | None = None,
    expected_current_count: str = "224",
    course_count: int = 224,
    historical_digest: str = "sha256:" + "f" * 64,
) -> tuple[object, list[tuple[str, dict]], str]:
    courses = []
    for index in range(course_count):
        courses.append(
            {
                "id": f"synthetic-course-{index:03d}",
                "institution_id": "synthetic-institution-001",
                "slug": "synthetic-duplicate" if duplicate_slug and index < 2 else f"course-{index:03d}",
                "is_active": True,
                "is_verified": True,
                "url": f"https://synthetic.invalid/course-{index:03d}",
            }
        )
    digest = expected_digest or (
        "sha256:" + hashlib.sha256(",".join(row["id"] for row in courses).encode("utf-8")).hexdigest()
    )
    migration_names = applied if applied is not None else preflight.H2_EXPAND_BASELINE_MIGRATIONS
    h2_objects = {
        **{table: table != missing_object for table in preflight.H2_PUBLIC_TABLES},
        preflight.H2_PUBLIC_VIEW: preflight.H2_PUBLIC_VIEW != missing_object,
    }
    public_ids = [row["id"] for row in courses[:public_count]]
    if public_extra_id:
        public_ids.append(public_extra_id)

    def service_rows(_db, table: str, columns: str):
        if table == "courses":
            assert columns == "id,institution_id,slug,is_active,is_verified,url"
            return courses
        if table == "institution_site_profiles":
            assert columns == "institution_id,production_enabled,notes"
            return PROFILE_ROWS
        if table == "supabase_migrations":
            assert columns == "name"
            return [{"name": name} for name in migration_names]
        raise AssertionError(f"unexpected service read: {table}.{columns}")

    monkeypatch.setattr(
        preflight,
        "select_public_all",
        lambda _db, table, columns: (
            [{"id": course_id} for course_id in public_ids]
            if (table, columns) == (
                "courses" if missing_object == preflight.H2_PUBLIC_VIEW else preflight.H2_PUBLIC_VIEW,
                "id",
            )
            else pytest.fail("unexpected public read")
        ),
    )
    monkeypatch.setattr(preflight, "select_service_all", service_rows)
    monkeypatch.setattr(
        preflight,
        "table_exists",
        lambda _db, table: crawler_exclusions_present if table == "crawler_exclusions" else h2_objects.get(table, False),
    )
    monkeypatch.setattr(
        preflight,
        "table_has_rows",
        lambda _db, table: False if table == "crawler_exclusions" else False,
    )
    monkeypatch.setenv("H2_EXPECTED_ELIGIBLE_COUNT", "224")
    monkeypatch.setenv("H2_EXPECTED_COHORT_DIGEST", historical_digest)
    monkeypatch.setenv("H2_EXPECTED_CURRENT_ELIGIBLE_COUNT", expected_current_count)
    monkeypatch.setenv("H2_EXPECTED_CURRENT_ELIGIBLE_DIGEST", digest)

    calls: list[tuple[str, dict]] = []

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        raise AssertionError("the additive report lane must not issue a Pro RPC")

    monkeypatch.setattr(preflight.requests, "post", fake_post)

    class FakeDb:
        supabase_url = "https://xwhtiqmboljkshrtviyw.supabase.co"

        @staticmethod
        def _get_headers(*, use_service_role):
            assert use_service_role is True
            return {"X-Fixture-Auth-Mode": "service"}

    return FakeDb(), calls, digest


@pytest.mark.parametrize("getter", [preflight.public_get, preflight.service_get])
def test_supabase_reads_never_follow_redirects(monkeypatch, getter) -> None:
    calls = []

    def fake_get(url, **kwargs):
        calls.append((url, kwargs))
        return object()

    class FakeDb:
        supabase_url = "https://xwhtiqmboljkshrtviyw.supabase.co"

        @staticmethod
        def _get_headers(*, use_service_role):
            return {"X-Fixture-Auth-Mode": "service" if use_service_role else "public"}

    monkeypatch.setattr(preflight.requests, "get", fake_get)

    getter(FakeDb(), "courses?select=id")

    assert len(calls) == 1
    assert calls[0][1]["allow_redirects"] is False


def test_preflight_reports_pre_h2_baseline_without_granting_apply(monkeypatch) -> None:
    install_read_fakes(monkeypatch)

    report = preflight.build_report(object())

    assert report["h2_state"] == "BASELINE"
    assert report["apply_authorized"] is False
    assert report["application_decision"] == "NOT_AUTHORIZED"
    assert report["jit_fields_available"] is True
    assert report["eligible_count"] == 1
    assert "GO" not in json.dumps(report)


def test_additive_verifier_lane_requires_legacy_history_and_read_only_contract(monkeypatch) -> None:
    db, calls, digest = install_additive_refresh_fakes(monkeypatch)

    report = preflight.build_report(db)

    assert report["h2_state"] == "H2_VERIFIER_REFRESH_PENDING"
    assert report["report_status"] == "REVIEW_REQUIRED"
    assert report["h2_apply_lane"] == "additive_verifier_only"
    assert report["public_visibility_surface"] == preflight.H2_PUBLIC_VIEW
    assert report["data_blockers"] == [
        "public visibility differs from eligible cohort: missing=2, unexpected=0"
    ]
    assert report["verification_rpc_probe"] == "not_performed"
    assert report["additive_lane_preapply_integrity"] == (
        "transaction_rechecks_exact_h2_ledger_frozen_snapshot_and_current_eligible_digest"
    )
    assert report["additive_lane_postapply_check"] == "required_h2_current_observation_verify"
    assert report["apply_authorized"] is False
    assert report["application_decision"] == "NOT_AUTHORIZED"
    assert report["jit_fields_available"] is False
    assert report["ordered_eligible_ids_digest"] == digest
    assert report["ordered_eligible_ids_digest"] != "sha256:" + "f" * 64
    assert calls == []
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", digest)


def test_additive_report_apply_verify_flow_keeps_current_and_historical_digests_separate(monkeypatch) -> None:
    historical_digest = "sha256:" + "f" * 64
    db, calls, current_digest = install_additive_refresh_fakes(
        monkeypatch,
        historical_digest=historical_digest,
    )

    # Report observes current eligibility (224) and public visibility (222) without RPC.
    report = preflight.build_report(db)
    assert report["h2_apply_lane"] == "additive_verifier_only"
    assert report["public_visibility_surface"] == preflight.H2_PUBLIC_VIEW
    assert report["ordered_eligible_ids_digest"] == current_digest
    assert report["ordered_eligible_ids_digest"] != historical_digest
    assert report["apply_authorized"] is False
    assert calls == []

    # Mirror the workflow mapping into Apply: both frozen history and current Report
    # identity are required, and the generated SQL guard binds each independently.
    monkeypatch.setenv("H2_EXPECTED_ELIGIBLE_COUNT", "224")
    monkeypatch.setenv("H2_EXPECTED_COHORT_DIGEST", historical_digest)
    monkeypatch.setenv("H2_EXPECTED_CURRENT_ELIGIBLE_COUNT", report["expected_current_eligible_count"])
    monkeypatch.setenv("H2_EXPECTED_CURRENT_ELIGIBLE_DIGEST", report["expected_current_eligible_digest"])
    monkeypatch.setattr(db_migrate, "get_applied_migrations", lambda _db: set(H2_EXPAND_BASELINE_MIGRATIONS))
    monkeypatch.setattr(db_migrate, "validate_h2_current_observation_manifest_tree", lambda _path: "pinned")
    expected_courses = [
        {
            "id": f"synthetic-course-{index:03d}",
            "institution_id": "synthetic-institution-001",
            "is_active": True,
            "is_verified": True,
            "url": f"https://synthetic.invalid/course-{index:03d}",
        }
        for index in range(224)
    ]

    def current_eligible_rows(_db, table, columns):
        if table == "courses":
            assert columns == "id,institution_id,is_active,is_verified,url"
            return expected_courses
        if table == "institution_site_profiles":
            assert columns == "institution_id,production_enabled,notes"
            return PROFILE_ROWS
        raise AssertionError(f"unexpected pre-apply read: {table}.{columns}")

    monkeypatch.setattr(db_migrate, "_select_service_all", current_eligible_rows)
    db_migrate.assert_h2_additive_preapply_guard(db, {H2_CURRENT_OBSERVATION_MIGRATION})
    apply_guard = db_migrate.build_h2_additive_apply_guard_sql()
    assert historical_digest in apply_guard
    assert current_digest in apply_guard
    assert historical_digest != current_digest

    # Simulate the single Apply call (without executing SQL or contacting Pro).
    submitted_sql: list[str] = []
    monkeypatch.setattr(db_migrate, "_exec_sql_with_retry", lambda _db, sql: submitted_sql.append(sql) or True)
    migration_path = Path(db_migrate.MIGRATIONS_DIR) / f"{H2_CURRENT_OBSERVATION_MIGRATION}.sql"
    assert db_migrate.apply_migration(
        db,
        str(migration_path),
        h2_additive_guard=True,
    ) is True
    assert len(submitted_sql) == 1
    assert submitted_sql[0].startswith("DO $h2_additive_apply_guard$")
    assert historical_digest in submitted_sql[0] and current_digest in submitted_sql[0]

    # Verify receives only the frozen historical digest. Its mock result independently
    # reports current/effective identity, so 224 historical and 222 public remain valid.
    effective_ids = [f"synthetic-course-{index:03d}" for index in range(222)]
    effective_digest = check_db_parity.ordered_ids_digest(effective_ids)
    verify_result = {
        "historical_cohort_count": 224,
        "cohort_count": 224,
        "cohort_digest": historical_digest,
        "cohort_metadata_mismatch_count": 0,
        "current_eligible_count": 224,
        "eligible_count": 224,
        "current_eligible_digest": current_digest,
        "expected_effective_count": 222,
        "expected_effective_digest": effective_digest,
        "effective_count": 222,
        "effective_digest": effective_digest,
        "missing_count": 0,
        "unexpected_count": 0,
        "new_eligible_not_strict_public_count": 2,
        "inactive_frozen_legacy_count": 0,
        "public_column_count": 28,
        "private_column_count": 0,
        "security_invoker": True,
        "rls_tables_count": 3,
        "direct_courses_public": True,
    }
    verify_payloads: list[dict] = []

    class Response:
        def __init__(self, status_code=200):
            self.status_code = status_code
            self.content = b"{}"
            self.text = ""

        def json(self):
            return verify_result

    class VerifyDb:
        supabase_url = "https://xwhtiqmboljkshrtviyw.supabase.co"

        @staticmethod
        def _get_headers(*, use_service_role):
            return {"X-Fixture-Auth-Mode": "service" if use_service_role else "public"}

    monkeypatch.setenv("H2_EXPECTED_ELIGIBLE_COUNT", "224")
    monkeypatch.setenv("H2_EXPECTED_COHORT_DIGEST", historical_digest)
    monkeypatch.delenv("H2_EXPECTED_CURRENT_ELIGIBLE_DIGEST", raising=False)
    monkeypatch.delenv("H2_EXPECTED_CURRENT_ELIGIBLE_COUNT", raising=False)
    monkeypatch.setattr(
        check_db_parity,
        "service_select",
        lambda *_args, **_kwargs: [{"name": name} for name in H2_EXPAND_MIGRATIONS],
    )
    def public_response(_db, path, **_kwargs):
        if "select=" in path and any(
            f"select={field}&" in path
            for field in ("editorial_status", "quality_status", "manual_overrides", "missing_fields")
        ):
            return Response(403)
        if path.startswith("institution_site_profiles?"):
            return Response(403)
        return Response(200)

    monkeypatch.setattr(check_db_parity, "public_get", public_response)
    monkeypatch.setattr(check_db_parity, "service_get", lambda *_args, **_kwargs: Response())
    monkeypatch.setattr(check_db_parity, "rest_select_all", lambda *_args, **_kwargs: [{"id": value} for value in effective_ids])
    monkeypatch.setattr(check_db_parity.requests, "post", lambda *_args, **_kwargs: Response(403))

    def post_verify(_db, function_name, payload):
        assert function_name == "h2_verify_expand_compat"
        verify_payloads.append(payload)
        return Response()

    monkeypatch.setattr(check_db_parity, "service_post_rpc", post_verify)
    verify_status, verify_errors = check_db_parity.check_h2_manifest_contract(
        VerifyDb(), "h2-expand-compat"
    )
    assert (verify_status, verify_errors) == ("OK", [])
    assert verify_payloads == [{
        "p_expected_count": 224,
        "p_expected_cohort_digest": historical_digest,
    }]
    assert verify_payloads[0]["p_expected_cohort_digest"] != current_digest

    # A stale/incorrect historical digest must fail Verify even if current digest is right.
    monkeypatch.setenv("H2_EXPECTED_COHORT_DIGEST", current_digest)
    wrong_status, wrong_errors = check_db_parity.check_h2_manifest_contract(
        VerifyDb(), "h2-expand-compat"
    )
    assert wrong_status == "ERROR"
    assert any("frozen historical cohort digest differs" in error for error in wrong_errors)


@pytest.mark.parametrize(
    "case",
    [
        "historical_ledger_missing",
        "additive_migration_already_applied",
        "other_h2_transition_applied",
        "eligible_count_drift",
        "one_missing_public_id",
        "unexpected_public_id",
        "duplicate_slug",
        "missing_h2_object",
        "legacy_exclusion_table",
        "invalid_expected_current_digest",
        "expected_current_digest_drift",
        "invalid_expected_current_count",
    ],
)
def test_additive_verifier_lane_fails_closed_on_any_other_state(monkeypatch, case) -> None:
    kwargs: dict = {}
    if case == "historical_ledger_missing":
        kwargs["applied"] = preflight.H2_EXPAND_BASELINE_MIGRATIONS[:-1]
    elif case == "additive_migration_already_applied":
        kwargs["applied"] = (*preflight.H2_EXPAND_BASELINE_MIGRATIONS, preflight.H2_CURRENT_OBSERVATION_MIGRATION)
    elif case == "other_h2_transition_applied":
        kwargs["applied"] = (*preflight.H2_EXPAND_BASELINE_MIGRATIONS, "20261211_h2_pro_unexpected_transition")
    elif case == "eligible_count_drift":
        kwargs["course_count"] = 223
    elif case == "one_missing_public_id":
        kwargs["public_count"] = 223
    elif case == "unexpected_public_id":
        kwargs["public_extra_id"] = "synthetic-unexpected-course"
    elif case == "duplicate_slug":
        kwargs["duplicate_slug"] = True
    elif case == "missing_h2_object":
        kwargs["missing_object"] = preflight.H2_PUBLIC_VIEW
    elif case == "legacy_exclusion_table":
        kwargs["crawler_exclusions_present"] = True
    elif case == "invalid_expected_current_digest":
        kwargs["expected_digest"] = "sha256:invalid"
    elif case == "expected_current_digest_drift":
        kwargs["expected_digest"] = "sha256:" + ("0" * 64)
    elif case == "invalid_expected_current_count":
        kwargs["expected_current_count"] = "223"

    db, calls, _digest = install_additive_refresh_fakes(monkeypatch, **kwargs)

    report = preflight.build_report(db)

    assert report["h2_apply_lane"] != "additive_verifier_only"
    assert report["apply_authorized"] is False
    assert report["application_decision"] == "NOT_AUTHORIZED"
    assert report["report_status"] == "INCOMPLETE"
    if case in {
        "historical_ledger_missing",
        "additive_migration_already_applied",
        "other_h2_transition_applied",
        "eligible_count_drift",
        "one_missing_public_id",
        "unexpected_public_id",
        "duplicate_slug",
        "missing_h2_object",
        "legacy_exclusion_table",
    }:
        assert calls == []
    else:
        assert calls == []
        if case == "invalid_expected_current_digest":
            assert report["verification_rpc_probe"] == "not_performed_invalid_expected_current_eligible_inputs"
        elif case == "expected_current_digest_drift":
            assert report["additive_lane_rejection_reason"] == "expected_current_eligible_digest_mismatch"
            assert report["ordered_eligible_ids_digest"] != kwargs["expected_digest"]
        elif case == "invalid_expected_current_count":
            assert report["additive_lane_rejection_reason"] == "expected_current_eligible_count_mismatch"
        else:
            assert report["verification_rpc_probe"] == "not_performed"


def test_preflight_does_not_count_a_single_course_as_a_duplicate_group(monkeypatch) -> None:
    install_read_fakes(monkeypatch)

    report = preflight.build_report(object())

    assert report["duplicate_institution_slug_groups"] == 0


def test_preflight_counts_repeated_institution_slug_once_as_duplicate_group(monkeypatch) -> None:
    duplicate_rows = [
        {**COURSE_ROWS[0], "id": "synthetic-course-001"},
        {**COURSE_ROWS[0], "id": "synthetic-course-002"},
    ]

    def public_rows(_db, table: str, columns: str):
        assert (table, columns) == ("courses", "id")
        return [{"id": row["id"]} for row in duplicate_rows]

    def service_rows(_db, table: str, columns: str):
        if table == "courses":
            assert columns == "id,institution_id,slug,is_active,is_verified,url"
            return duplicate_rows
        if table == "institution_site_profiles":
            return PROFILE_ROWS
        if table == "supabase_migrations":
            return []
        raise AssertionError(f"unexpected service read: {table}.{columns}")

    monkeypatch.setattr(preflight, "select_public_all", public_rows)
    monkeypatch.setattr(preflight, "select_service_all", service_rows)
    monkeypatch.setattr(preflight, "table_exists", lambda _db, _table: False)

    report = preflight.build_report(object())

    assert report["duplicate_institution_slug_groups"] == 1
    assert "duplicate institution_id+slug groups: 1" in report["data_blockers"]


@pytest.mark.parametrize(
    "url",
    [
        "https://xwhtiqmboljkshrtviyw.supabase.co",
        "https://xwhtiqmboljkshrtviyw.supabase.co/",
        "https://xwhtiqmboljkshrtviyw.supabase.co:443",
    ],
)
def test_pro_target_pin_accepts_only_canonical_origin_forms(url) -> None:
    preflight.assert_pro_target(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://xwhtiqmboljkshrtviyw.supabase.co",
        "https://other.supabase.co",
        "https://user@xwhtiqmboljkshrtviyw.supabase.co",
        "https://user:pass@xwhtiqmboljkshrtviyw.supabase.co",
        "https://xwhtiqmboljkshrtviyw.supabase.co:444",
        "https://xwhtiqmboljkshrtviyw.supabase.co:bad",
        "https://xwhtiqmboljkshrtviyw.supabase.co/rest/v1",
        "https://xwhtiqmboljkshrtviyw.supabase.co?select=*",
        "https://xwhtiqmboljkshrtviyw.supabase.co#fragment",
    ],
)
def test_pro_target_pin_rejects_noncanonical_origins(url) -> None:
    with pytest.raises(RuntimeError, match="pinned"):
        preflight.assert_pro_target(url)


def test_preflight_reports_partial_h2_outside_ledger_and_keeps_aggregates(monkeypatch) -> None:
    install_read_fakes(
        monkeypatch,
        public_objects={"course_editorial_state": True, "courses_public_effective": True},
    )

    report = preflight.build_report(object())

    assert report["h2_state"] == "PARTIAL_UNLEDGERED"
    assert report["h2_ledger_migrations"] == []
    assert report["eligible_count"] == 1
    assert report["public_visible_count"] == 1
    expected_digest = hashlib.sha256(b"synthetic-course-001").hexdigest()
    assert report["ordered_eligible_ids_digest"] == f"sha256:{expected_digest}"
    assert report["jit_fields_available"] is False
    assert report["jit_lines"] == []
    assert report["apply_authorized"] is False
    assert "GO" not in json.dumps(report)
    rendered = json.dumps(report)
    assert "synthetic-course-001" not in rendered
    assert "synthetic-institution-001" not in rendered
    assert "https://synthetic.invalid/course" not in rendered


def test_preflight_reports_compatible_h2_observed_surface_as_diagnostic_only(monkeypatch) -> None:
    objects = {
        "editorial_field_definitions": True,
        "course_editorial_state": True,
        "course_editorial_audit": True,
        "courses_public_effective": True,
    }
    install_read_fakes(
        monkeypatch,
        migration_names=preflight.H2_EXPAND_MIGRATIONS,
        public_objects=objects,
    )

    report = preflight.build_report(object())

    assert report["h2_state"] == "H2_COMPATIBLE_OBSERVED_SURFACE"
    assert report["private_h2_schema_observed"] is None
    assert report["private_h2_schema_probe"] == "not_performed"
    assert report["verification_rpc_probe"] == "not_performed"
    assert report["apply_authorized"] is False
    assert report["application_decision"] == "NOT_AUTHORIZED"
    assert report["jit_fields_available"] is False
    assert "GO" not in json.dumps(report)


def test_preflight_marks_partial_ledger_and_missing_object_inconsistent(monkeypatch) -> None:
    install_read_fakes(
        monkeypatch,
        migration_names=preflight.H2_EXPAND_MIGRATIONS[:2],
        public_objects={"course_editorial_state": True},
    )

    report = preflight.build_report(object())

    assert report["h2_state"] == "INCONSISTENT"
    assert report["report_status"] == "INCOMPLETE"
    assert report["h2_blockers"]
    assert report["apply_authorized"] is False
    assert report["jit_fields_available"] is False
    assert "GO" not in json.dumps(report)


def test_preflight_marks_complete_ledger_with_missing_public_object_inconsistent(monkeypatch) -> None:
    install_read_fakes(
        monkeypatch,
        migration_names=preflight.H2_EXPAND_MIGRATIONS,
        public_objects={"course_editorial_state": True},
    )

    report = preflight.build_report(object())

    assert report["h2_state"] == "INCONSISTENT"
    assert report["report_status"] == "INCOMPLETE"
    assert any("public H2 objects are missing" in blocker for blocker in report["h2_blockers"])
    assert report["jit_fields_available"] is False
    assert report["apply_authorized"] is False
    assert "GO" not in json.dumps(report)


def test_preflight_read_error_is_explicit_and_does_not_echo_response_data(monkeypatch) -> None:
    secret_like_body = "synthetic-secret-value-do-not-print"

    class FailedResponse:
        status_code = 500
        content = secret_like_body.encode("utf-8")
        text = secret_like_body

    def fail_read(_db, _path: str):
        return FailedResponse()

    monkeypatch.setattr(preflight, "public_get", fail_read)
    monkeypatch.setattr(preflight, "table_exists", lambda _db, _table: False)

    report = preflight.build_report(object())
    rendered = json.dumps(report)

    assert report["report_status"] == "READ_ERROR"
    assert report["eligible_count"] is None
    assert report["error"]["resource"] == "courses"
    assert report["error"]["category"] == "HTTP 500"
    assert report["h2_apply_lane"] == "none"
    assert report["additive_lane_rejection_reason"] == "read_error"
    assert secret_like_body not in rendered
    assert "synthetic-course-001" not in rendered
    assert "https://synthetic.invalid/course" not in rendered
    assert report["apply_authorized"] is False
    assert "GO" not in rendered


def test_preflight_public_visibility_mismatch_is_reported_as_incomplete(monkeypatch) -> None:
    install_read_fakes(monkeypatch)
    monkeypatch.setattr(
        preflight,
        "select_public_all",
        lambda _db, _table, _columns: [],
    )

    report = preflight.build_report(object())

    assert report["report_status"] == "INCOMPLETE"
    assert report["missing_from_public_count"] == 1
    assert report["data_blockers"]
    assert report["jit_fields_available"] is False
    assert report["apply_authorized"] is False
    assert report["ordered_eligible_ids_digest"] == (
        "sha256:" + hashlib.sha256(b"synthetic-course-001").hexdigest()
    )
    assert "GO" not in json.dumps(report)


def test_preflight_network_error_does_not_echo_exception_text(monkeypatch) -> None:
    exception_text = "synthetic-network-secret-never-print"

    def fail_read(_db, _path: str):
        raise requests.ConnectionError(exception_text)

    monkeypatch.setattr(preflight, "public_get", fail_read)
    monkeypatch.setattr(preflight, "table_exists", lambda _db, _table: False)

    report = preflight.build_report(object())
    rendered = json.dumps(report)

    assert report["report_status"] == "READ_ERROR"
    assert report["error"]["category"] == "network_error"
    assert exception_text not in rendered
    assert report["eligible_count"] is None


@pytest.mark.parametrize(
    ("response_json", "category"),
    [
        (ValueError("synthetic-invalid-json"), "invalid_json"),
        ({"unexpected": "object"}, "invalid_shape"),
    ],
)
def test_preflight_invalid_read_payloads_are_explicit_and_sanitized(
    monkeypatch, response_json, category
) -> None:
    class Response:
        status_code = 200
        content = b"nonempty"

        def json(self):
            if isinstance(response_json, Exception):
                raise response_json
            return response_json

    monkeypatch.setattr(preflight, "public_get", lambda _db, _path: Response())
    monkeypatch.setattr(preflight, "table_exists", lambda _db, _table: False)

    report = preflight.build_report(object())

    assert report["report_status"] == "READ_ERROR"
    assert report["error"] == {"resource": "courses", "category": category}
    assert report["eligible_count"] is None
    assert report["apply_authorized"] is False
    assert report["jit_fields_available"] is False
    assert "GO" not in json.dumps(report)
    assert "unexpected" not in json.dumps(report)


@pytest.mark.parametrize(
    ("rows", "expected"),
    [([], False), ([{"id": "synthetic-exclusion"}], True)],
)
def test_crawler_exclusion_probe_reads_only_presence_metadata(monkeypatch, rows, expected) -> None:
    seen_paths = []

    class Response:
        status_code = 200
        content = b"[]"

        def json(self):
            return rows

    def fake_get(_db, path: str):
        seen_paths.append(path)
        return Response()

    monkeypatch.setattr(preflight, "service_get", fake_get)

    assert preflight.table_has_rows(object(), "crawler_exclusions") is expected
    assert seen_paths == ["crawler_exclusions?select=id&limit=1"]
