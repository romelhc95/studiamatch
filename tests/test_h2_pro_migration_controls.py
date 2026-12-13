import hashlib
import os
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts.maintenance import check_db_parity, db_migrate, h2_pro_preflight_report
from scripts.maintenance.pro_h3_migration_manifest import (
    FG2_FILL_ONLY_RECOVERY_MANIFEST_NAME,
    FG2_FILL_ONLY_RECOVERY_MIGRATION,
    FG2_FILL_ONLY_RECOVERY_MIGRATION_SHA256,
    FG2_FILL_ONLY_RECOVERY_MIGRATIONS,
    FG2_MODALITY_PROVENANCE_MANIFEST_NAME,
    FG2_MODALITY_PROVENANCE_MIGRATION,
    FG2_MODALITY_PROVENANCE_MIGRATION_SHA256,
    FG2_MODALITY_PROVENANCE_MIGRATIONS,
    FG2_PROFILE_ONBOARDING_MANIFEST_NAME,
    FG2_PROFILE_ONBOARDING_MIGRATION,
    FG2_PROFILE_ONBOARDING_MIGRATION_SHA256,
    FG2_SITEMAP_CONTINUATION_MANIFEST_NAME,
    FG2_SITEMAP_CONTINUATION_MIGRATIONS,
    FG2_SITEMAP_CONTINUATION_MIGRATION_SHA256,
    FG2_PROFILE_ONBOARDING_MIGRATIONS,
    H2_EXPAND_BASELINE_MIGRATIONS,
    H2_EXPAND_MIGRATIONS,
    H2_CURRENT_OBSERVATION_MIGRATION,
    H2_CURRENT_OBSERVATION_MIGRATION_SHA256,
    H3_PRO_MIGRATIONS,
    validate_fg2_modality_provenance_manifest_tree,
    validate_fg2_fill_only_recovery_manifest_tree,
    validate_fg2_profile_onboarding_manifest_tree,
    validate_fg2_sitemap_continuation_manifest_tree,
    validate_h2_current_observation_manifest_tree,
    validate_h2_verification_result,
)


ROOT = Path(__file__).resolve().parents[1]
H2_CURRENT_OBSERVATION_JIT_AUTH_ID = "DDL-H2-CURRENT-OBSERVATION-PRO-20261211"
FG2_SITEMAP_CONTINUATION_JIT_AUTH_ID = "DDL-FG2-SITEMAP-CONTINUATION-PRO-20261211"


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_h2_followup_verifier_preserves_frozen_history_and_checks_live_visibility() -> None:
    migration_name = "20261206_h2_pro_verify_current_observation"
    migration_path = ROOT / "db/migrations" / f"{migration_name}.sql"
    assert migration_path.is_file(), "an additive follow-up must preserve the installed H2 migration bytes"
    assert migration_name in db_migrate.PRO_MIGRATION_MANIFESTS["h2-expand-compat"]

    sql = migration_path.read_text(encoding="utf-8")
    assert "snapshot_expected_count" in sql
    assert "snapshot_ids_sha256" in sql
    assert "current_eligible_digest" in sql
    assert "expected_effective_digest" in sql
    assert "missing_count" in sql and "unexpected_count" in sql
    assert "c.is_active IS TRUE" in sql
    assert "editorial_status = 'published'" in sql
    assert "is_legacy_public" in sql
    assert "security_invoker=true" in sql
    assert "course_editorial_state" in sql
    assert "course_editorial_audit" in sql
    assert not re.search(
        r"\b(?:INSERT\s+INTO|UPDATE|DELETE\s+FROM|TRUNCATE|DROP\s+(?:TABLE|VIEW|FUNCTION))\s+"
        r"(?:public\.)?(?:courses|course_editorial_state|course_editorial_audit|private\.h2_legacy_public_course_cohort)",
        sql,
        flags=re.IGNORECASE,
    )

    harness = read("tests/sql/h2_pro_pg17_harness.sql")
    assert f"\\ir ../../db/migrations/{migration_name}.sql" in harness
    assert "legacy verifier unexpectedly accepted 224/224/222" in harness
    assert "H2 count mismatch: expected 224, cohort 224, effective 222" in harness
    assert harness.index("legacy verifier unexpectedly accepted 224/224/222") < harness.index(
        f"\\ir ../../db/migrations/{migration_name}.sql"
    )
    assert "h2_current_observation_identity_case" in harness
    assert "new eligible pending-review courses remain excluded" in harness
    assert "inactive frozen legacy courses remain excluded" in harness


def test_db_migrate_requires_closed_manifest_for_pro() -> None:
    text = read("scripts/maintenance/db_migrate.py")

    assert "PRO_MIGRATION_MANIFESTS" in text
    assert db_migrate.PRO_MIGRATION_MANIFESTS["h2-expand-compat"] == (
        *H2_EXPAND_BASELINE_MIGRATIONS,
        H2_CURRENT_OBSERVATION_MIGRATION,
    )
    assert check_db_parity.H2_MANIFEST_MIGRATIONS["h2-expand-compat"] == set(H2_EXPAND_MIGRATIONS)
    assert validate_h2_current_observation_manifest_tree(ROOT / "db/migrations") == H2_CURRENT_OBSERVATION_MIGRATION_SHA256
    for name in ("h2-contract-public-reader", "h2-contract-legacy-cohort", "h2-rollback-public-reader-contract"):
        assert name in db_migrate.PRO_MIGRATION_MANIFESTS
    assert db_migrate.PRO_MIGRATION_MANIFESTS[FG2_PROFILE_ONBOARDING_MANIFEST_NAME] == (
        FG2_PROFILE_ONBOARDING_MIGRATION,
    )
    assert validate_fg2_profile_onboarding_manifest_tree(ROOT / "db/migrations") == FG2_PROFILE_ONBOARDING_MIGRATION_SHA256
    assert db_migrate.PRO_MIGRATION_MANIFESTS[FG2_MODALITY_PROVENANCE_MANIFEST_NAME] == (
        FG2_MODALITY_PROVENANCE_MIGRATION,
    )
    assert validate_fg2_modality_provenance_manifest_tree(ROOT / "db/migrations") == (
        FG2_MODALITY_PROVENANCE_MIGRATION_SHA256
    )
    assert db_migrate.PRO_MIGRATION_MANIFESTS[FG2_FILL_ONLY_RECOVERY_MANIFEST_NAME] == (
        FG2_FILL_ONLY_RECOVERY_MIGRATION,
    )
    if FG2_FILL_ONLY_RECOVERY_MIGRATION_SHA256 == "TO_BE_PINNED_AFTER_SQL_VALIDATION":
        with pytest.raises(ValueError, match="hash differs"):
            validate_fg2_fill_only_recovery_manifest_tree(ROOT / "db/migrations")
    else:
        assert validate_fg2_fill_only_recovery_manifest_tree(ROOT / "db/migrations") == (
            FG2_FILL_ONLY_RECOVERY_MIGRATION_SHA256
        )
    assert db_migrate.PRO_MIGRATION_MANIFESTS[FG2_SITEMAP_CONTINUATION_MANIFEST_NAME] == (
        FG2_SITEMAP_CONTINUATION_MIGRATIONS
    )
    assert validate_fg2_sitemap_continuation_manifest_tree(ROOT / "db/migrations") == (
        FG2_SITEMAP_CONTINUATION_MIGRATION_SHA256
    )
    assert 'parser.error("--manifest es obligatorio para Pro")' in text
    assert "--only no esta permitido con --env pro" in text
    assert "resolve_migration_files(requested_migrations)" in text
    assert "os.path.join(MIGRATIONS_DIR, f\"{name}.sql\")" in text
    assert "raise RuntimeError(f\"No se pudo leer supabase_migrations" in text
    assert "raise RuntimeError(f\"No se pudo registrar migration" in text
    assert "assert_h2_expand_preapply_guard" in text
    assert "build_atomic_migration_sql" in text
    assert "H2 Pro pre-apply public visibility drift" in text
    assert "Dry-run Pro en CI requiere ledger remoto accesible" in text
    assert "sha256:<64 hex chars>" in text
    assert "F10_8_ALLOWED_PRO_ONLY_MIGRATIONS" not in text


def test_h2_current_observation_keeps_history_separate_from_live_identity() -> None:
    historical_digest = "sha256:" + "a" * 64
    current_digest = "sha256:" + "b" * 64
    effective_digest = "sha256:" + "c" * 64
    result = {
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
        "inactive_frozen_legacy_count": 2,
        "public_column_count": 28,
        "private_column_count": 0,
        "security_invoker": True,
        "rls_tables_count": 3,
        "direct_courses_public": True,
    }

    assert validate_h2_verification_result(
        result, 224, historical_digest, expected_direct_courses_public=True
    ) == []

    result["missing_count"] = 1
    assert any(
        "missing or unexpected" in error
        for error in validate_h2_verification_result(
            result, 224, historical_digest, expected_direct_courses_public=True
        )
    )


def test_h2_expand_preapply_guard_is_retained_except_for_verifier_refresh() -> None:
    baseline = set(H2_EXPAND_BASELINE_MIGRATIONS)

    assert db_migrate.requires_h2_expand_baseline_guard(set(), baseline)
    assert not db_migrate.requires_h2_expand_baseline_guard(
        baseline, {H2_CURRENT_OBSERVATION_MIGRATION}
    )
    assert db_migrate.requires_h2_expand_baseline_guard(
        (*baseline, "20261206_h2_pro_unexpected_transition"),
        {H2_CURRENT_OBSERVATION_MIGRATION},
    )
    assert db_migrate.requires_h2_expand_baseline_guard(
        baseline, {"unexpected-migration"}
    )


def test_h2_additive_apply_guard_binds_distinct_current_and_historical_digests(monkeypatch) -> None:
    historical_digest = "sha256:" + "a" * 64
    current_digest = "sha256:" + "b" * 64
    monkeypatch.setenv("H2_EXPECTED_ELIGIBLE_COUNT", "224")
    monkeypatch.setenv("H2_EXPECTED_COHORT_DIGEST", historical_digest)
    monkeypatch.setenv("H2_EXPECTED_CURRENT_ELIGIBLE_COUNT", "224")
    monkeypatch.setenv("H2_EXPECTED_CURRENT_ELIGIBLE_DIGEST", current_digest)

    guard = db_migrate.build_h2_additive_apply_guard_sql()

    assert "LOCK TABLE public.supabase_migrations IN SHARE ROW EXCLUSIVE MODE" in guard
    assert "LOCK TABLE public.courses IN SHARE MODE" in guard
    assert "LOCK TABLE public.institution_site_profiles IN SHARE MODE" in guard
    assert "LOCK TABLE private.h2_legacy_public_course_cohort IN SHARE MODE" in guard
    assert "exactly five historical migrations" in guard
    assert all(name in guard for name in H2_EXPAND_BASELINE_MIGRATIONS)
    assert historical_digest in guard
    assert current_digest in guard
    assert "frozen snapshot changed after Report" in guard
    assert "current eligible cohort changed after Report" in guard


def test_h2_additive_apply_rechecks_ledger_and_manifest_pin_before_rpc(monkeypatch) -> None:
    baseline = set(H2_EXPAND_BASELINE_MIGRATIONS)
    monkeypatch.setattr(db_migrate, "get_applied_migrations", lambda _db: baseline | {"20261206_h2_pro_extra"})
    with pytest.raises(RuntimeError, match="ledger is no longer exactly five historical"):
        db_migrate.assert_h2_additive_preapply_guard(
            object(), {H2_CURRENT_OBSERVATION_MIGRATION}
        )
    monkeypatch.setattr(db_migrate, "get_applied_migrations", lambda _db: baseline)
    monkeypatch.setattr(
        db_migrate,
        "validate_h2_current_observation_manifest_tree",
        lambda _path: (_ for _ in ()).throw(ValueError("hash differs")),
    )
    monkeypatch.setenv("H2_EXPECTED_ELIGIBLE_COUNT", "224")
    monkeypatch.setenv("H2_EXPECTED_COHORT_DIGEST", "sha256:" + "a" * 64)
    monkeypatch.setenv("H2_EXPECTED_CURRENT_ELIGIBLE_COUNT", "224")
    monkeypatch.setenv("H2_EXPECTED_CURRENT_ELIGIBLE_DIGEST", "sha256:" + "b" * 64)
    with pytest.raises(RuntimeError, match="pinned migration changed"):
        db_migrate.assert_h2_additive_preapply_guard(
            object(), {H2_CURRENT_OBSERVATION_MIGRATION}
        )


@pytest.mark.parametrize("drift", [False, True])
def test_h2_additive_preapply_guard_rechecks_current_eligible_digest_read_only(monkeypatch, drift) -> None:
    current_ids = ["synthetic-course-001", "synthetic-course-002"]
    expected_ids = current_ids if not drift else ["synthetic-course-001", "synthetic-course-003"]
    expected_digest = "sha256:" + hashlib.sha256(",".join(expected_ids).encode("utf-8")).hexdigest()
    monkeypatch.setenv("H2_EXPECTED_ELIGIBLE_COUNT", "224")
    monkeypatch.setenv("H2_EXPECTED_COHORT_DIGEST", "sha256:" + "a" * 64)
    monkeypatch.setenv("H2_EXPECTED_CURRENT_ELIGIBLE_COUNT", str(len(expected_ids)))
    monkeypatch.setenv("H2_EXPECTED_CURRENT_ELIGIBLE_DIGEST", expected_digest)
    monkeypatch.setattr(db_migrate, "get_applied_migrations", lambda _db: set(H2_EXPAND_BASELINE_MIGRATIONS))
    monkeypatch.setattr(db_migrate, "validate_h2_current_observation_manifest_tree", lambda _path: "pinned")
    courses = [
        {
            "id": "synthetic-course-001",
            "institution_id": "synthetic-institution-001",
            "is_active": True,
            "is_verified": True,
            "url": "https://synthetic.invalid/one",
        },
        {
            "id": "synthetic-course-002",
            "institution_id": "synthetic-institution-001",
            "is_active": not drift,
            "is_verified": True,
            "url": "https://synthetic.invalid/two",
        },
    ]
    profiles = [{
        "institution_id": "synthetic-institution-001",
        "production_enabled": True,
        "notes": None,
    }]
    reads = []

    def select_service(_db, table, columns):
        reads.append((table, columns))
        if table == "courses":
            return courses
        if table == "institution_site_profiles":
            return profiles
        raise AssertionError(f"unexpected H2 pre-apply read: {table}")

    monkeypatch.setattr(db_migrate, "_select_service_all", select_service)
    if drift:
        with pytest.raises(RuntimeError, match="current eligible cohort changed after Report"):
            db_migrate.assert_h2_additive_preapply_guard(
                object(), {H2_CURRENT_OBSERVATION_MIGRATION}
            )
    else:
        db_migrate.assert_h2_additive_preapply_guard(
            object(), {H2_CURRENT_OBSERVATION_MIGRATION}
        )
    assert reads == [
        ("courses", "id,institution_id,is_active,is_verified,url"),
        ("institution_site_profiles", "institution_id,production_enabled,notes"),
    ]


def test_h2_additive_apply_wrapper_reaches_executor_only_with_transaction_guard(monkeypatch) -> None:
    historical_digest = "sha256:" + "a" * 64
    current_digest = "sha256:" + "b" * 64
    monkeypatch.setenv("H2_EXPECTED_ELIGIBLE_COUNT", "224")
    monkeypatch.setenv("H2_EXPECTED_COHORT_DIGEST", historical_digest)
    monkeypatch.setenv("H2_EXPECTED_CURRENT_ELIGIBLE_COUNT", "224")
    monkeypatch.setenv("H2_EXPECTED_CURRENT_ELIGIBLE_DIGEST", current_digest)
    captured = []
    monkeypatch.setattr(db_migrate, "_exec_sql_with_retry", lambda _db, sql: captured.append(sql) or True)

    migration_path = ROOT / "db/migrations" / f"{H2_CURRENT_OBSERVATION_MIGRATION}.sql"
    assert db_migrate.apply_migration(
        type("FakeDb", (), {"rpc": staticmethod(lambda *_args, **_kwargs: None)})(),
        str(migration_path),
        h2_additive_guard=True,
    ) is True

    assert len(captured) == 1
    assert captured[0].startswith("DO $h2_additive_apply_guard$")
    assert historical_digest in captured[0]
    assert current_digest in captured[0]
    assert "20261206_h2_pro_verify_current_observation" in captured[0]


def test_h2_preflight_recognizes_only_the_additive_verifier_refresh_as_pending() -> None:
    objects = {
        "editorial_field_definitions": True,
        "course_editorial_state": True,
        "course_editorial_audit": True,
        "courses_public_effective": True,
    }
    state, blockers = h2_pro_preflight_report.classify_h2_state(
        list(H2_EXPAND_BASELINE_MIGRATIONS),
        objects,
        crawler_exclusions_present=False,
    )
    assert state == "H2_VERIFIER_REFRESH_PENDING"
    assert blockers == []

    state, blockers = h2_pro_preflight_report.classify_h2_state(
        list(H2_EXPAND_BASELINE_MIGRATIONS[1:]),
        objects,
        crawler_exclusions_present=False,
    )
    assert state == "INCONSISTENT"
    assert any("migration" in blocker for blocker in blockers)


def test_fg2_onboarding_migration_is_atomic_runner_compatible_and_report_dry_run() -> None:
    migration_path = ROOT / "db/migrations/20261120120000_fg2_profile_onboarding_state.sql"
    migration = migration_path.read_text(encoding="utf-8")
    fixture_schema = (ROOT / "tests/fg2_full_pipeline_pg17/fixture_schema.sql").read_text(encoding="utf-8")
    top_level_commands = [line.strip().upper() for line in migration.splitlines()]

    assert "BEGIN;" not in top_level_commands
    assert "COMMIT;" not in top_level_commands
    assert "SECURITY INVOKER" in migration
    assert "SET search_path = pg_catalog" in migration
    assert migration.count("conrelid = 'public.institution_site_profiles'::regclass") == 2
    assert "REVOKE ALL ON FUNCTION public.fg2_profile_onboarding_schema_contract() FROM PUBLIC" in migration
    assert "GRANT EXECUTE ON FUNCTION public.fg2_profile_onboarding_schema_contract() TO service_role" in migration
    assert "ADD COLUMN IF NOT EXISTS profile_status" not in fixture_schema
    assert "ADD COLUMN IF NOT EXISTS diagnostic_status" not in fixture_schema
    assert db_migrate.apply_migration(object(), str(migration_path), dry_run=True) is True


def test_fg2_modality_migration_has_closed_manifest_and_read_only_service_verifier() -> None:
    migration_path = ROOT / "db/migrations" / f"{FG2_MODALITY_PROVENANCE_MIGRATION}.sql"
    migration = migration_path.read_text(encoding="utf-8")
    top_level_commands = [line.strip().upper() for line in migration.splitlines()]

    assert "BEGIN;" not in top_level_commands
    assert "COMMIT;" not in top_level_commands
    assert "SECURITY DEFINER" in migration
    assert "SET search_path = pg_catalog, public" in migration
    assert "metadata =" in migration
    assert "'field_provenance'" in migration
    assert "public.fg2_modality_provenance_schema_contract()" in migration
    assert "SECURITY INVOKER" in migration
    assert migration.count(
        "REVOKE ALL ON FUNCTION public.fg2_modality_provenance_schema_contract()"
    ) == 1
    assert migration.count(
        "GRANT EXECUTE ON FUNCTION public.fg2_modality_provenance_schema_contract()"
    ) == 1
    assert validate_fg2_modality_provenance_manifest_tree(ROOT / "db/migrations") == (
        FG2_MODALITY_PROVENANCE_MIGRATION_SHA256
    )
    assert db_migrate.apply_migration(object(), str(migration_path), dry_run=True) is True


def test_fg2_modality_target_verification_checks_definition_and_acl(monkeypatch) -> None:
    expected_source = check_db_parity._expected_fg2_modality_function_source()
    function_contract = {
        "identity_arguments": "p_enriched_data jsonb, p_cleansed_id uuid",
        "return_type": "SETOF enriched_programs",
        "returns_set": True,
        "language": "plpgsql",
        "volatility": "v",
        "security_definer": True,
        "search_path": ["search_path=pg_catalog, public"],
        "source": expected_source,
        "anon_can_execute": False,
        "authenticated_can_execute": False,
        "service_role_can_execute": True,
    }
    contract = {
        "schema_version": 1,
        "function_count": 1,
        "function": function_contract,
        "contract_anon_can_execute": False,
        "contract_authenticated_can_execute": False,
        "contract_service_role_can_execute": True,
    }

    class Response:
        def __init__(self, status_code: int, body: dict | None = None) -> None:
            self.status_code = status_code
            self.body = body

        def json(self):
            return self.body

    monkeypatch.setattr(
        check_db_parity,
        "service_select",
        lambda *_args, **_kwargs: [{"name": FG2_MODALITY_PROVENANCE_MIGRATION}],
    )
    monkeypatch.setattr(
        check_db_parity,
        "service_get",
        lambda *_args, **_kwargs: Response(200, contract),
    )
    monkeypatch.setattr(
        check_db_parity,
        "public_get",
        lambda *_args, **_kwargs: Response(403),
    )

    status, errors = check_db_parity.check_fg2_modality_provenance_manifest_contract(
        object(), FG2_MODALITY_PROVENANCE_MANIFEST_NAME
    )
    assert status == "OK", errors

    contract["function"]["source"] = "changed definition"
    status, errors = check_db_parity.check_fg2_modality_provenance_manifest_contract(
        object(), FG2_MODALITY_PROVENANCE_MANIFEST_NAME
    )
    assert status == "ERROR"
    assert any("cuerpo desplegado" in error for error in errors)


def test_fg2_fill_only_migration_has_exact_fill_contract_and_service_role_ledger_read() -> None:
    migration = read("db/migrations/20261128000100_fg2_fill_only_recovery.sql")
    assert "course_preserved_snapshot" in migration
    assert "enriched_preserved_snapshot" in migration
    assert "editorial_preserved_snapshot" in migration
    assert "private.fg2_fill_only_preserved_course" in migration
    assert "private.fg2_fill_only_preserved_enriched" in migration
    assert "private.fg2_fill_only_preserved_editorial" in migration
    assert "public.fg2_read_fill_only_recovery(text,text)" in migration
    assert "'read_service_role_only'" in migration
    assert "'function_count'" in migration
    assert "TO service_role" in migration
    assert "REVOKE ALL ON TABLE public.fg2_fill_only_recovery_requests FROM PUBLIC, anon, authenticated, service_role" in migration
    assert "logical_write_rows',0,'ledger_write_rows',1" in migration
    assert "to_regprocedure('private.h2_required_missing_fields(public.courses,jsonb)') IS NULL" in migration
    assert "to_regprocedure('private.h2_update_course_quality_impl(uuid,text[],jsonb,jsonb,text,text)') IS NULL" in migration
    assert "SET search_path = pg_catalog" in migration
    assert "SET search_path = pg_catalog, public, private" not in migration
    assert "empty fill-only result cannot finalize while an authorized target is missing" in migration
    assert "p_request_id IS NULL OR p_request_id !~" in migration
    assert db_migrate.apply_migration(
        object(), "db/migrations/20261128000100_fg2_fill_only_recovery.sql", dry_run=True
    ) is True


def test_fg2_fill_only_target_verification_pins_all_rpc_sources_and_acl(monkeypatch) -> None:
    functions = {
        "fg2_claim_fill_only_recovery": "p_entry jsonb, p_manifest_sha256 text, p_candidate_sha text",
        "fg2_apply_fill_only_recovery": "p_request_id text, p_manifest_sha256 text, p_provider_used text, p_course_fields jsonb, p_enriched_fields jsonb, p_modality_provenance jsonb, p_result_sha256 text",
        "fg2_fail_fill_only_recovery": "p_request_id text, p_manifest_sha256 text, p_failure_code text",
        "fg2_read_fill_only_recovery": "p_request_id text, p_manifest_sha256 text",
    }
    contract_functions = {}
    for name, arguments in functions.items():
        contract_functions[name] = {
            "identity_arguments": arguments,
            "return_type": "jsonb",
            "language": "plpgsql",
            "volatility": "v",
            "security_definer": True,
            "search_path": ["search_path=pg_catalog"],
            "source": check_db_parity._expected_fg2_fill_only_function_source(name),
            "anon_can_execute": False,
            "authenticated_can_execute": False,
            "service_role_can_execute": True,
        }
    contract = {
        "schema_version": 1,
        "function_count": 4,
        "functions": contract_functions,
        "table_exists": True,
        "table_rls_enabled": True,
        "table_has_no_policies": True,
        "table_no_direct_role_access": True,
        "claim_service_role_only": True,
        "apply_service_role_only": True,
        "fail_service_role_only": True,
        "read_service_role_only": True,
        "schema_contract_service_role_only": True,
        "helper_service_role_denied": True,
        "quality_dependencies_present": True,
    }

    class Response:
        def __init__(self, status_code: int, body: dict | None = None) -> None:
            self.status_code = status_code
            self.body = body

        def json(self):
            return self.body

    monkeypatch.setattr(
        check_db_parity, "service_select",
        lambda *_args, **_kwargs: [{"name": FG2_FILL_ONLY_RECOVERY_MIGRATION}],
    )
    monkeypatch.setattr(
        check_db_parity, "service_get",
        lambda *_args, **_kwargs: Response(200, contract),
    )
    monkeypatch.setattr(
        check_db_parity, "public_get",
        lambda *_args, **_kwargs: Response(403),
    )

    status, errors = check_db_parity.check_fg2_fill_only_recovery_manifest_contract(
        object(), FG2_FILL_ONLY_RECOVERY_MANIFEST_NAME
    )
    assert status == "OK", errors
    contract["read_service_role_only"] = False
    status, errors = check_db_parity.check_fg2_fill_only_recovery_manifest_contract(
        object(), FG2_FILL_ONLY_RECOVERY_MANIFEST_NAME
    )
    assert status == "ERROR"
    assert any("read_service_role_only" in error for error in errors)
    contract["read_service_role_only"] = True
    contract["quality_dependencies_present"] = False
    status, errors = check_db_parity.check_fg2_fill_only_recovery_manifest_contract(
        object(), FG2_FILL_ONLY_RECOVERY_MANIFEST_NAME
    )
    assert status == "ERROR"
    assert any("quality_dependencies_present" in error for error in errors)


def test_fg2_fill_only_workflow_is_manual_exact_id_and_separately_gated() -> None:
    workflow = read(".github/workflows/fg2-fill-only-recovery.yml")
    assert "workflow_dispatch:" in workflow
    assert not __import__("re").search(r"(?m)^\s+schedule:", workflow)
    assert "group: studiamatch-fg2-${{ github.ref }}" in workflow
    assert "cancel-in-progress: false" in workflow
    assert "FG2-FILL-[A-Z0-9]" in workflow
    assert "git merge-base --is-ancestor \"$PAYLOAD_SHA\" \"$GITHUB_SHA\"" in workflow
    assert "Environment: Production" in workflow or "environment: Production" in workflow
    assert "APPLY_AUTHORIZED: ${{ inputs.apply_authorized }}" in workflow
    assert "BACKUP_PITR_VERIFIED: ${{ inputs.backup_pitr_verified }}" in workflow
    assert "Status: APPROVED_FOR_PRODUCTION_DML" in workflow
    assert "PRODUCTION_WRITERS_PAUSED" in workflow
    assert "automation disabled and writer pause restored" in workflow
    assert "provider_needed" in workflow
    assert "xwhtiqmboljkshrtviyw.supabase.co" in workflow
    assert "--preflight" in workflow and "--verify" in workflow and "--apply" in workflow
    assert workflow.count("python -m scripts.core.fg2_fill_only_recovery ") == 3
    assert "python scripts/core/fg2_fill_only_recovery.py" not in workflow
    assert "actions/runs?branch=main&status=in_progress" in workflow


def test_fg2_fill_only_apply_gate_rejects_pending_and_accepts_exact_isolated_record(tmp_path: Path) -> None:
    import hashlib
    import json

    workflow = read(".github/workflows/fg2-fill-only-recovery.yml")
    step = workflow.split("      - name: Bind execution and manifest bytes\n", 1)[1].split(
        "      - name:", 1
    )[0]
    run_body = step.split("        run: |\n", 1)[1]
    script_lines = []
    for line in run_body.rstrip("\n").splitlines():
        if line and len(line) - len(line.lstrip(" ")) < 10:
            break
        script_lines.append(line[10:] if line.startswith("          ") else "")
    script = "\n".join(script_lines) + "\n"

    repo = tmp_path / "fixture-repo"
    repo.mkdir()
    subprocess.run(["git", "init", "--initial-branch=main"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "FG2 Fixture"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "fg2-fixture@example.invalid"], cwd=repo, check=True)
    (repo / "fixture-base.txt").write_text("base\n", encoding="utf-8")
    subprocess.run(["git", "add", "fixture-base.txt"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "fixture base"], cwd=repo, check=True, capture_output=True)
    payload_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()

    manifest_relative = ".context/operaciones/fg2_fill_only/manifests/FG2-FILL-MODE-DATA-ANALYTICS-20261129.json"
    auth_id = "FG2-FILL-DML-MODE-DATA-ANALYTICS-20261129"
    auth_relative = f".context/operaciones/dml_authorizations/{auth_id}.md"
    manifest_path = repo / manifest_relative
    auth_path = repo / auth_relative
    manifest_path.parent.mkdir(parents=True)
    auth_path.parent.mkdir(parents=True)
    manifest_bytes = json.dumps(
        {
            "schema_version": 1,
            "manifest_id": "FG2-FILL-MODE-DATA-ANALYTICS-20261129",
            "selection_mode": "exact_ids",
            "source_sha": payload_sha,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    manifest_path.write_bytes(manifest_bytes)
    manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()

    def authorization(status: str, backup_verified: bool) -> str:
        return "\n".join(
            (
                f"Status: {status}",
                "Operation: FG2 fill-only apply",
                "Manifest ID: FG2-FILL-MODE-DATA-ANALYTICS-20261129",
                f"Manifest SHA-256: {manifest_sha}",
                f"Payload SHA: {payload_sha}",
                f"Backup/PITR verified immediately before Apply: {str(backup_verified).lower()}",
                "AUTOMATION_ENABLED: false",
                "PRODUCTION_WRITERS_PAUSED before Apply: true",
                "",
            )
        )

    auth_path.write_text(authorization("PENDING_HUMAN_APPROVAL", False), encoding="utf-8")
    subprocess.run(["git", "add", manifest_relative, auth_relative], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "fixture pending fill-only package"], cwd=repo, check=True, capture_output=True)

    gh_output = tmp_path / "github-output.txt"
    gh_output.write_text("", encoding="utf-8")

    def run_gate(overrides: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        env = {
            **os.environ,
            "GITHUB_REF": "refs/heads/main",
            "GITHUB_SHA": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip(),
            "GITHUB_OUTPUT": str(gh_output),
            "MANIFEST_PATH": manifest_relative,
            "EXPECTED_MANIFEST_SHA256": manifest_sha,
            "PAYLOAD_SHA": payload_sha,
            "OPERATION": "apply",
            "APPLY_AUTHORIZED": "true",
            "BACKUP_PITR_VERIFIED": "true",
            "DML_AUTHORIZATION_ID": auth_id,
        }
        if overrides:
            env.update(overrides)
        return subprocess.run(["bash", "-euo", "pipefail", "-c", script], cwd=repo, env=env, text=True, capture_output=True)

    pending = run_gate()
    assert pending.returncode != 0

    # The versioned record cannot attest a future backup read. The Apply
    # dispatch must independently provide BACKUP_PITR_VERIFIED=true.
    auth_path.write_text(authorization("APPROVED_FOR_PRODUCTION_DML", False), encoding="utf-8")
    subprocess.run(["git", "add", auth_relative], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "fixture approved exact fill-only package"], cwd=repo, check=True, capture_output=True)
    exact = run_gate()
    assert exact.returncode == 0, exact.stderr

    no_jit_backup = run_gate({"BACKUP_PITR_VERIFIED": "false"})
    assert no_jit_backup.returncode != 0

    wrong_digest = subprocess.run(
        ["bash", "-euo", "pipefail", "-c", script],
        cwd=repo,
        env={
            **os.environ,
            "GITHUB_REF": "refs/heads/main",
            "GITHUB_SHA": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip(),
            "GITHUB_OUTPUT": str(gh_output),
            "MANIFEST_PATH": manifest_relative,
            "EXPECTED_MANIFEST_SHA256": "0" * 64,
            "PAYLOAD_SHA": payload_sha,
            "OPERATION": "apply",
            "APPLY_AUTHORIZED": "true",
            "BACKUP_PITR_VERIFIED": "true",
            "DML_AUTHORIZATION_ID": auth_id,
        },
        text=True,
        capture_output=True,
    )
    assert wrong_digest.returncode != 0

    wrong_id = run_gate({"DML_AUTHORIZATION_ID": auth_id + "-EXTRA"})
    assert wrong_id.returncode != 0


def test_fg2_fill_only_workflow_never_changes_production_controls() -> None:
    workflow = read(".github/workflows/fg2-fill-only-recovery.yml")
    for forbidden in (
        "gh variable set", "gh variable delete", "gh api --method PATCH",
        "gh api --method POST", "SUPABASE_ACCESS_TOKEN", "schedule:",
    ):
        assert forbidden not in workflow


def test_h3_pro_manifest_is_closed_pinned_and_has_h2_compat_preflight() -> None:
    manifest = read("scripts/maintenance/pro_h3_migration_manifest.py")
    migrator = read("scripts/maintenance/db_migrate.py")
    parity = read("scripts/maintenance/check_db_parity.py")

    assert 'H3_PRO_MANIFEST_NAME = "h3-editorial-expand"' in manifest
    assert "H3_PRO_MIGRATION_SHA256" in manifest
    assert "validate_h3_manifest_tree" in manifest
    assert "H3_PRO_MIGRATION_PRECEDENCE" in manifest
    assert "H3_PRO_EXTERNAL_PREREQUISITE" in manifest
    assert 'H3_PRO_MANIFEST_NAME: H3_PRO_MIGRATIONS' in manifest
    assert "PRO_MIGRATION_MANIFESTS," in migrator
    assert "assert_h3_expand_preapply_guard" in migrator
    assert "h2_verify_expand_compat" in migrator
    assert "--h3-manifest" in parity
    assert "check_h3_manifest_contract" in parity


def test_db_sync_workflow_uses_manifest_and_authorization_gate() -> None:
    security_audit = read(".github/workflows/security-audit.yml")
    assert "go-version: '1.24'" in security_audit
    assert "actionlint/cmd/actionlint@v1.7.10" in security_audit
    text = read(".github/workflows/db-sync-to-pro.yml")
    closed_manifest_preflight = text.split("Validate closed Pro manifest offline", 1)[1].split("  report:", 1)[0]
    manifest_allowlist = next(
        line for line in closed_manifest_preflight.splitlines() if "grep -Eq '^(" in line
    )

    assert "migration_manifest:" in text
    assert "h2-expand-compat" in text
    assert "h2-contract-public-reader" in text
    assert "h2-contract-legacy-cohort" in text
    assert "h2-rollback-public-reader-contract" in text
    assert "h3-editorial-expand" in text
    assert "fg2-profile-onboarding" in text
    assert "fg2-modality-provenance" in text
    assert "fg2-fill-only-recovery" in text
    assert "fg2-sitemap-continuation" in text
    assert "h3-editorial-expand" in manifest_allowlist
    assert 'test "${GITHUB_REF_NAME}" = "main"' in text
    assert 'case "$MIGRATION_MANIFEST" in' in text
    assert "validate_h3_manifest_tree" in text
    assert "validate_h2_current_observation_manifest_tree" in text
    assert "validate_fg2_profile_onboarding_manifest_tree" in text
    assert "validate_fg2_fill_only_recovery_manifest_tree" in text
    assert "validate_fg2_sitemap_continuation_manifest_tree" in text
    assert 'test "${GITHUB_REF_NAME}" = "main"' in text.split(
        "            fg2-sitemap-continuation)", 1
    )[1].split(";;", 1)[0]
    assert "--h3-manifest \"$MIGRATION_MANIFEST\"" in text
    assert "h2_expected_eligible_count:" in text
    assert "Frozen historical H2 cohort count" in text
    assert "h2_expected_cohort_digest:" in text
    assert "h2_advisors_reviewed:" in text
    immutable_preflight = text.split("Validate closed Pro manifest offline", 1)[1].split("  report:", 1)[0]
    immutable_preflight_run = immutable_preflight.split("        run: |", 1)[1]
    assert 'MIGRATION_MANIFEST: ${{ inputs.migration_manifest }}' in immutable_preflight
    assert '${{ inputs.migration_manifest }}' not in immutable_preflight_run
    assert 'db_migrate.py --env pro --dry-run --manifest "$MIGRATION_MANIFEST"' in text
    assert 'db_migrate.py --env pro --manifest "$MIGRATION_MANIFEST"' in text
    authorization_gate = text.split("      - name: Verify explicit DDL authorization", 1)[1].split("      - name:", 1)[0]
    authorization_gate_run = authorization_gate.split("        run: |", 1)[1]
    apply_job = text.split("  apply:\n", 1)[1].split("  verify:\n", 1)[0]
    assert apply_job.index("      - name: Verify explicit DDL authorization") < apply_job.index(
        "      - name: Apply migrations to Pro"
    )
    assert 'MIGRATION_MANIFEST: ${{ inputs.migration_manifest }}' in authorization_gate
    assert 'H2_EXPECTED_ELIGIBLE_COUNT: ${{ inputs.h2_expected_eligible_count }}' in authorization_gate
    assert 'H2_EXPECTED_COHORT_DIGEST: ${{ inputs.h2_expected_cohort_digest }}' in authorization_gate
    assert 'H2_EXPECTED_CURRENT_ELIGIBLE_COUNT: ${{ inputs.h2_expected_current_eligible_count }}' in authorization_gate
    assert 'H2_EXPECTED_CURRENT_ELIGIBLE_DIGEST: ${{ inputs.h2_expected_current_eligible_digest }}' in authorization_gate
    assert 'H2_APPLY_LANE: ${{ needs.report.outputs.h2_apply_lane }}' in authorization_gate
    assert 'grep -Fx "Authorized manifest: ${MIGRATION_MANIFEST}" "$auth_file"' in authorization_gate_run
    assert 'grep -Fx "H2 expected eligible count: ${H2_EXPECTED_ELIGIBLE_COUNT}" "$auth_file"' in authorization_gate_run
    assert 'grep -Fx "H2 expected cohort digest: ${H2_EXPECTED_COHORT_DIGEST}" "$auth_file"' in authorization_gate_run
    assert 'grep -Fx "H2 current eligible count: ${H2_EXPECTED_CURRENT_ELIGIBLE_COUNT}" "$auth_file"' in authorization_gate_run
    assert 'grep -Fx "H2 current eligible digest: ${H2_EXPECTED_CURRENT_ELIGIBLE_DIGEST}" "$auth_file"' in authorization_gate_run
    assert 'validate_h2_current_observation_manifest_tree(Path("db/migrations"))' in authorization_gate_run
    assert 'grep -Fx "Authorized H2 current observation migration: ${h2_current_observation_pin}" "$auth_file"' in authorization_gate_run
    assert 'if [ "$MIGRATION_MANIFEST" = "fg2-sitemap-continuation" ]; then' in authorization_gate_run
    assert 'test "$DDL_AUTHORIZATION_ID" = "DDL-H2-CURRENT-OBSERVATION-PRO-20261211"' in authorization_gate_run
    assert 'test "$DDL_AUTHORIZATION_ID" = "DDL-FG2-SITEMAP-CONTINUATION-PRO-20261211"' in authorization_gate_run
    assert 'validate_fg2_sitemap_continuation_manifest_tree("db/migrations")' in authorization_gate_run
    assert 'grep -Fx "Authorized FG2 sitemap continuation migration SHA256: ${pin}" "$auth_file"' in authorization_gate_run
    assert 'if [ "$MIGRATION_MANIFEST" = "h2-expand-compat" ] && [ "$H2_APPLY_LANE" = "additive_verifier_only" ]; then' in authorization_gate_run
    assert '${{ inputs.migration_manifest }}' not in authorization_gate_run
    assert '${{ inputs.h2_expected_eligible_count }}' not in authorization_gate_run
    assert '${{ inputs.h2_expected_cohort_digest }}' not in authorization_gate_run
    assert "payload_sha:" in text
    assert "Authorized payload SHA: ${PAYLOAD_SHA}" in text
    assert 'test "$changed_after_payload" = "$auth_file"' in text
    assert "Authorized non-auth digest SHA256" in text
    assert "non-auth-digest" in text
    evidence = text.split("      - name: Write H2 production expand verify evidence", 1)[1].split("  defer-fg2:", 1)[0]
    assert evidence.count("inputs.operation == 'verify'") == 2
    assert "build_h2_verify_v2_payload.py" in evidence
    assert "h2-production-expand-verify-v2-${{ needs.detect-db-changes.outputs.candidate_sha }}-${{ github.run_id }}" in evidence
    assert "path: h2-current-verification-evidence-v2.json" in evidence
    assert "retention-days: 90" in evidence
    assert "SUPABASE_ACCESS_TOKEN" in evidence
    assert 'for advisor in security performance;' in evidence
    assert '/advisors/${advisor}' in evidence
    assert 'private_dir="$(mktemp -d "$RUNNER_TEMP/h2-advisors.' in evidence
    assert '"$private_dir/$advisor.json"' in evidence
    assert "supabase-security-advisors.json" not in evidence
    assert "supabase-performance-advisors.json" not in evidence
    assert "BACKUP_PITR_RUNTIME_GATE_REQUIRED" in text
    assert "production_control_preflight.sh DB-SYNC --enforce" in text
    assert 'test "${GITHUB_REF_NAME}" = "main"' in text.split(
        "            fg2-profile-onboarding)", 1
    )[1].split(";;", 1)[0]
    assert 'test "${GITHUB_REF_NAME}" = "main"' in text.split(
        "            fg2-modality-provenance)", 1
    )[1].split(";;", 1)[0]
    assert 'check_db_parity.py --env pro --target-only --fg2-manifest "$MIGRATION_MANIFEST"' in text
    assert 'check_db_parity.py --env pro --target-only --fg2-modality-manifest "$MIGRATION_MANIFEST"' in text
    assert 'check_db_parity.py --env pro --target-only --fg2-fill-only-manifest "$MIGRATION_MANIFEST"' in text
    assert 'Authorized FG2 migration SHA256: ${fg2_migration_sha}' in authorization_gate_run
    assert 'Authorized FG2 modality migration SHA256: ${fg2_modality_migration_sha}' in authorization_gate_run
    assert 'Authorized FG2 fill-only migration SHA256: ${fg2_fill_only_migration_sha}' in authorization_gate_run

    detect = text.split("  detect-db-changes:\n", 1)[1].split("  report:\n", 1)[0]
    assert 'candidate="$PUSH_SHA"' in detect
    assert 'candidate="$DISPATCH_SHA"' in detect
    assert 'echo "candidate_sha=$candidate" >> "$GITHUB_OUTPUT"' in detect
    assert "candidate_sha: ${{ steps.resolve.outputs.candidate_sha }}" in detect
    for job_name, next_job in (("report", "apply"), ("apply", "verify"), ("verify", "defer-fg2")):
        job = text.split(f"  {job_name}:\n", 1)[1].split(f"  {next_job}:\n", 1)[0]
        assert "ref: ${{ needs.detect-db-changes.outputs.candidate_sha }}" in job, job_name
        assert "CANDIDATE_SHA: ${{ needs.detect-db-changes.outputs.candidate_sha }}" in job, job_name
        assert 'test "$(git rev-parse HEAD)" = "$CANDIDATE_SHA"' in job, job_name
        assert 'test "$(git rev-parse "origin/${GITHUB_REF_NAME}")" = "$CANDIDATE_SHA"' in job, job_name


def test_fg2_report_and_verify_are_read_only_and_apply_requires_jit() -> None:
    workflow = read(".github/workflows/db-sync-to-pro.yml")
    report = workflow.split("  report:\n", 1)[1].split("  apply:\n", 1)[0]
    apply = workflow.split("  apply:\n", 1)[1].split("  verify:\n", 1)[0]
    verify = workflow.split("  verify:\n", 1)[1].split("  defer-fg2:\n", 1)[0]
    apply_condition = apply.split("    runs-on:", 1)[0]

    assert 'db_migrate.py --env pro --dry-run --manifest "$MIGRATION_MANIFEST"' in report
    assert "inputs.operation == 'apply'" in apply_condition
    assert "inputs.apply_authorized" in apply_condition
    assert "inputs.backup_pitr_verified" in apply_condition
    assert "inputs.ddl_authorization_id != ''" in apply_condition
    assert "fromJSON(needs.report.outputs.pending_count) > 0" in apply_condition
    assert "needs.report.outputs.h2_apply_lane == 'legacy_preflight'" in apply_condition
    assert "needs.report.outputs.h2_apply_lane == 'additive_verifier_only'" in apply_condition
    assert "fromJSON(needs.report.outputs.pending_count) == 1" in apply_condition
    assert 'if: inputs.operation == \'apply\'' in apply
    assert "Authorized FG2 migration SHA256:" in apply
    assert "check_db_parity.py --env pro --target-only --fg2-manifest" in verify
    assert "check_db_parity.py --env pro --target-only --fg2-modality-manifest" in verify
    assert "check_db_parity.py --env pro --target-only --fg2-sitemap-manifest" in verify
    assert "db_migrate.py --env pro --manifest" not in verify

    auth_step = workflow.split("      - name: Verify explicit DDL authorization\n", 1)[1].split(
        "\n      - name:", 1
    )[0]
    auth_script = textwrap.dedent(auth_step.split("        run: |\n", 1)[1])
    rejected = subprocess.run(
        ["bash", "-eu", "-c", auth_script],
        cwd=ROOT,
        env={
            "PATH": os.environ["PATH"],
            "DDL_AUTHORIZATION_ID": "",
            "CANDIDATE_SHA": "a" * 40,
            "MIGRATION_MANIFEST": FG2_PROFILE_ONBOARDING_MANIFEST_NAME,
            "PAYLOAD_SHA": "b" * 40,
            "H2_EXPECTED_ELIGIBLE_COUNT": "224",
            "H2_EXPECTED_COHORT_DIGEST": "sha256:" + "c" * 64,
        },
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert rejected.returncode != 0


def run_h2_additive_ddl_authorization_gate(
    tmp_path: Path,
    *,
    authorized_current_count: str,
    authorized_current_digest: str,
    authorized_migration_pin: str,
    input_current_count: str,
    input_current_digest: str,
    apply_lane: str = "additive_verifier_only",
    include_current_jit: bool = True,
    authorization_id: str = H2_CURRENT_OBSERVATION_JIT_AUTH_ID,
) -> subprocess.CompletedProcess:
    """Run the actual workflow authorization shell step in an isolated Git fixture."""
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "--quiet"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Workflow Contract Test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "workflow-contract@example.invalid"], cwd=repo, check=True)

    manifest_module = Path("scripts/maintenance/pro_h3_migration_manifest.py")
    (repo / manifest_module.parent).mkdir(parents=True)
    shutil.copyfile(ROOT / manifest_module, repo / manifest_module)
    package_init = ROOT / "scripts/maintenance/__init__.py"
    if package_init.is_file():
        shutil.copyfile(package_init, repo / manifest_module.parent / "__init__.py")
    migration = Path("db/migrations") / f"{H2_CURRENT_OBSERVATION_MIGRATION}.sql"
    (repo / migration.parent).mkdir(parents=True)
    shutil.copyfile(ROOT / migration, repo / migration)

    subprocess.run(["git", "add", "scripts", "db"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "--quiet", "-m", "fixture base"], cwd=repo, check=True)
    base_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
    subprocess.run(["git", "commit", "--quiet", "--allow-empty", "-m", "payload"], cwd=repo, check=True)
    payload_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()

    auth_rel = Path(".context/operaciones/ddl_authorizations") / f"{authorization_id}.md"
    auth_path = repo / auth_rel
    auth_path.parent.mkdir(parents=True)
    non_auth_digest = "sha256:" + hashlib.sha256(b"[]").hexdigest()
    auth_lines = [
        "Status: APPROVED_FOR_PRODUCTION_DDL",
        "Authorized manifest: h2-expand-compat",
        f"Authorized payload SHA: {payload_sha}",
        "H2 expected eligible count: 224",
        "H2 expected cohort digest: sha256:" + "c" * 64,
    ]
    if include_current_jit:
        auth_lines.extend(
            [
                f"H2 current eligible count: {authorized_current_count}",
                f"H2 current eligible digest: {authorized_current_digest}",
                f"Authorized H2 current observation migration: {authorized_migration_pin}",
            ]
        )
    auth_lines.extend(
        [
            "Backup/PITR gate: BACKUP_PITR_RUNTIME_GATE_REQUIRED",
            "Pro apply gate: APPLY_REQUIRES_WORKFLOW_DISPATCH_PRODUCTION_ENVIRONMENT_APPROVAL_AND_RUNTIME_BACKUP_PITR",
            f"Authorized base SHA: {base_sha}",
            f"Authorized non-auth digest SHA256: {non_auth_digest}",
            "",
        ]
    )
    auth_path.write_text("\n".join(auth_lines), encoding="utf-8")
    subprocess.run(["git", "add", str(auth_rel)], cwd=repo, check=True)
    subprocess.run(["git", "commit", "--quiet", "-m", "fixture authorization record"], cwd=repo, check=True)
    candidate_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()

    workflow = read(".github/workflows/db-sync-to-pro.yml")
    step = workflow.split("      - name: Verify explicit DDL authorization\n", 1)[1].split(
        "\n      - name:", 1
    )[0]
    script = textwrap.dedent(step.split("        run: |\n", 1)[1])
    return subprocess.run(
        ["bash", "-eu", "-c", script],
        cwd=repo,
        env={
            "PATH": os.environ["PATH"],
            "PYTHONDONTWRITEBYTECODE": "1",
            "DDL_AUTHORIZATION_ID": authorization_id,
            "CANDIDATE_SHA": candidate_sha,
            "MIGRATION_MANIFEST": "h2-expand-compat",
            "PAYLOAD_SHA": payload_sha,
            "H2_EXPECTED_ELIGIBLE_COUNT": "224",
            "H2_EXPECTED_COHORT_DIGEST": "sha256:" + "c" * 64,
            "H2_EXPECTED_CURRENT_ELIGIBLE_COUNT": input_current_count,
            "H2_EXPECTED_CURRENT_ELIGIBLE_DIGEST": input_current_digest,
            "H2_APPLY_LANE": apply_lane,
        },
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )


@pytest.mark.parametrize(
    ("authorized_current_count", "authorized_current_digest", "authorized_migration_pin",
     "input_current_count", "input_current_digest", "expected_returncode"),
    [
        (
            "224", "sha256:" + "a" * 64,
            f"{H2_CURRENT_OBSERVATION_MIGRATION}:sha256:{H2_CURRENT_OBSERVATION_MIGRATION_SHA256}",
            "224", "sha256:" + "a" * 64, 0,
        ),
        (
            "224", "sha256:" + "a" * 64,
            f"{H2_CURRENT_OBSERVATION_MIGRATION}:sha256:{H2_CURRENT_OBSERVATION_MIGRATION_SHA256}",
            "224", "sha256:" + "b" * 64, 1,
        ),
        (
            "224", "sha256:" + "a" * 64,
            f"{H2_CURRENT_OBSERVATION_MIGRATION}:sha256:{H2_CURRENT_OBSERVATION_MIGRATION_SHA256}",
            "223", "sha256:" + "a" * 64, 1,
        ),
        (
            "224", "sha256:" + "a" * 64,
            f"{H2_CURRENT_OBSERVATION_MIGRATION}:sha256:{'0' * 64}",
            "224", "sha256:" + "a" * 64, 1,
        ),
    ],
    ids=("authorized-pair", "current-digest-drift", "current-count-drift", "migration-pin-drift"),
)
def test_h2_additive_ddl_authorization_binds_current_observation_and_pin(
    tmp_path: Path,
    authorized_current_count: str,
    authorized_current_digest: str,
    authorized_migration_pin: str,
    input_current_count: str,
    input_current_digest: str,
    expected_returncode: int,
) -> None:
    result = run_h2_additive_ddl_authorization_gate(
        tmp_path,
        authorized_current_count=authorized_current_count,
        authorized_current_digest=authorized_current_digest,
        authorized_migration_pin=authorized_migration_pin,
        input_current_count=input_current_count,
        input_current_digest=input_current_digest,
    )
    assert result.returncode == expected_returncode, result.stdout + result.stderr
    if expected_returncode == 0:
        assert "Production DDL authorization governance boundary passed" in result.stdout
    else:
        assert "Production DDL authorization governance boundary passed" not in result.stdout


def test_h2_legacy_apply_lane_keeps_historic_authorization_contract(tmp_path: Path) -> None:
    result = run_h2_additive_ddl_authorization_gate(
        tmp_path,
        authorized_current_count="",
        authorized_current_digest="",
        authorized_migration_pin="",
        input_current_count="",
        input_current_digest="",
        apply_lane="legacy_preflight",
        include_current_jit=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Production DDL authorization governance boundary passed" in result.stdout


def test_h2_additive_authorization_rejects_neighbor_record_id(tmp_path: Path) -> None:
    result = run_h2_additive_ddl_authorization_gate(
        tmp_path,
        authorized_current_count="224",
        authorized_current_digest="sha256:" + "a" * 64,
        authorized_migration_pin=(
            f"{H2_CURRENT_OBSERVATION_MIGRATION}:sha256:{H2_CURRENT_OBSERVATION_MIGRATION_SHA256}"
        ),
        input_current_count="224",
        input_current_digest="sha256:" + "a" * 64,
        authorization_id=H2_CURRENT_OBSERVATION_JIT_AUTH_ID + "-EXTRA",
    )
    assert result.returncode != 0
    assert "Production DDL authorization governance boundary passed" not in result.stdout


def run_sitemap_ddl_authorization_gate(
    tmp_path: Path,
    *,
    tamper_pin: str | None = None,
    authorization_id: str = FG2_SITEMAP_CONTINUATION_JIT_AUTH_ID,
) -> subprocess.CompletedProcess:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "--quiet"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Workflow Contract Test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "workflow-contract@example.invalid"], cwd=repo, check=True)

    module = Path("scripts/maintenance/pro_h3_migration_manifest.py")
    (repo / module.parent).mkdir(parents=True)
    shutil.copyfile(ROOT / module, repo / module)
    package_init = ROOT / "scripts/maintenance/__init__.py"
    if package_init.is_file():
        shutil.copyfile(package_init, repo / module.parent / "__init__.py")
    migrations_dir = repo / "db/migrations"
    migrations_dir.mkdir(parents=True)
    for name in FG2_SITEMAP_CONTINUATION_MIGRATIONS:
        shutil.copyfile(ROOT / "db/migrations" / f"{name}.sql", migrations_dir / f"{name}.sql")

    subprocess.run(["git", "add", "scripts", "db"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "--quiet", "-m", "fixture base"], cwd=repo, check=True)
    base_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
    subprocess.run(["git", "commit", "--quiet", "--allow-empty", "-m", "payload"], cwd=repo, check=True)
    payload_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()

    auth_rel = Path(".context/operaciones/ddl_authorizations") / f"{authorization_id}.md"
    auth_path = repo / auth_rel
    auth_path.parent.mkdir(parents=True)
    non_auth_digest = "sha256:" + hashlib.sha256(b"[]").hexdigest()
    lines = [
        "Status: APPROVED_FOR_PRODUCTION_DDL",
        f"Authorized manifest: {FG2_SITEMAP_CONTINUATION_MANIFEST_NAME}",
        f"Authorized payload SHA: {payload_sha}",
    ]
    for name, digest in FG2_SITEMAP_CONTINUATION_MIGRATION_SHA256.items():
        if name == tamper_pin:
            digest = "0" * 64
        lines.append(f"Authorized FG2 sitemap continuation migration SHA256: {name}:sha256:{digest}")
    lines.extend(
        [
            "Backup/PITR gate: BACKUP_PITR_RUNTIME_GATE_REQUIRED",
            "Pro apply gate: APPLY_REQUIRES_WORKFLOW_DISPATCH_PRODUCTION_ENVIRONMENT_APPROVAL_AND_RUNTIME_BACKUP_PITR",
            f"Authorized base SHA: {base_sha}",
            f"Authorized non-auth digest SHA256: {non_auth_digest}",
            "",
        ]
    )
    auth_path.write_text("\n".join(lines), encoding="utf-8")
    subprocess.run(["git", "add", str(auth_rel)], cwd=repo, check=True)
    subprocess.run(["git", "commit", "--quiet", "-m", "fixture authorization record"], cwd=repo, check=True)
    candidate_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()

    workflow = read(".github/workflows/db-sync-to-pro.yml")
    step = workflow.split("      - name: Verify explicit DDL authorization\n", 1)[1].split(
        "\n      - name:", 1
    )[0]
    script = textwrap.dedent(step.split("        run: |\n", 1)[1])
    return subprocess.run(
        ["bash", "-eu", "-c", script],
        cwd=repo,
        env={
            "PATH": os.environ["PATH"],
            "PYTHONDONTWRITEBYTECODE": "1",
            "DDL_AUTHORIZATION_ID": authorization_id,
            "CANDIDATE_SHA": candidate_sha,
            "MIGRATION_MANIFEST": FG2_SITEMAP_CONTINUATION_MANIFEST_NAME,
            "PAYLOAD_SHA": payload_sha,
        },
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )


@pytest.mark.parametrize("tamper_pin", [None, *FG2_SITEMAP_CONTINUATION_MIGRATIONS])
def test_sitemap_apply_authorization_requires_every_exact_sql_pin(
    tmp_path: Path, tamper_pin: str | None
) -> None:
    result = run_sitemap_ddl_authorization_gate(tmp_path, tamper_pin=tamper_pin)
    if tamper_pin is None:
        assert result.returncode == 0, result.stdout + result.stderr
        assert "Production DDL authorization governance boundary passed" in result.stdout
    else:
        assert result.returncode != 0
        assert "Production DDL authorization governance boundary passed" not in result.stdout


def test_sitemap_authorization_rejects_neighbor_record_id(tmp_path: Path) -> None:
    result = run_sitemap_ddl_authorization_gate(
        tmp_path,
        authorization_id=FG2_SITEMAP_CONTINUATION_JIT_AUTH_ID + "-EXTRA",
    )
    assert result.returncode != 0
    assert "Production DDL authorization governance boundary passed" not in result.stdout


@pytest.mark.parametrize("runner", [
    "tests/fg2_full_pipeline_pg17/run.sh",
    "tests/fg2_full_pipeline_pg17/run_current_snapshot_selector.sh",
])
def test_pg17_sitemap_runners_bind_both_sql_files_to_manifest_pins(tmp_path: Path, runner: str) -> None:
    source = read(runner)
    for migration, digest in FG2_SITEMAP_CONTINUATION_MIGRATION_SHA256.items():
        call = f"assert_sitemap_migration_pin '{migration}' '{digest}'"
        assert call in source
        assert source.index(call) < source.index(f"-f /fixture/{migration}.sql")

    start = source.index("assert_sitemap_migration_pin() {")
    end = source.index("\n}", start) + 2
    function = source[start:end]
    fixture_root = tmp_path / runner.replace("/", "_")
    migrations_dir = fixture_root / "db/migrations"
    migrations_dir.mkdir(parents=True)
    for migration in FG2_SITEMAP_CONTINUATION_MIGRATIONS:
        shutil.copyfile(ROOT / "db/migrations" / f"{migration}.sql", migrations_dir / f"{migration}.sql")
    script = "\n".join((
        "set -euo pipefail",
        f"ROOT={str(fixture_root)!r}",
        "fail() { printf 'fail:%s:%s\\n' \"$1\" \"$2\" >&2; return 1; }",
        function,
        *(
            f"assert_sitemap_migration_pin '{migration}' '{digest}'"
            for migration, digest in FG2_SITEMAP_CONTINUATION_MIGRATION_SHA256.items()
        ),
    ))
    accepted = subprocess.run(["bash", "-c", script], text=True, capture_output=True, check=False)
    assert accepted.returncode == 0, accepted.stdout + accepted.stderr

    tampered = fixture_root / "db/migrations" / f"{FG2_SITEMAP_CONTINUATION_MIGRATIONS[-1]}.sql"
    tampered.write_text(tampered.read_text(encoding="utf-8") + "\n-- local pin drift\n", encoding="utf-8")
    rejected = subprocess.run(["bash", "-c", script], text=True, capture_output=True, check=False)
    assert rejected.returncode != 0


def run_workflow_manifest_preflight(root: Path, manifest: str) -> subprocess.CompletedProcess:
    """Execute the real offline YAML step, not a duplicate validator."""
    text = read(".github/workflows/db-sync-to-pro.yml")
    step = text.split("      - name: Validate closed Pro manifest offline\n", 1)[1].split("\n  report:", 1)[0]
    script = textwrap.dedent(step.split("        run: |\n", 1)[1])
    return subprocess.run(
        ["bash", "-eu", "-c", script],
        cwd=root,
        env={"PATH": os.environ["PATH"], "MIGRATION_MANIFEST": manifest, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )


@pytest.mark.parametrize("manifest", tuple(db_migrate.PRO_MIGRATION_MANIFESTS))
def test_actual_workflow_preflight_accepts_each_registered_manifest(manifest: str) -> None:
    result = run_workflow_manifest_preflight(ROOT, manifest)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("manifest", ["", "unknown", "../h2-expand-compat", "h2-expand-compat; exit 0"])
def test_actual_workflow_preflight_rejects_unknown_or_unsafe_selection(manifest: str) -> None:
    assert run_workflow_manifest_preflight(ROOT, manifest).returncode != 0


@pytest.fixture
def isolated_manifest_tree(tmp_path: Path) -> Path:
    module_path = Path("scripts/maintenance/pro_h3_migration_manifest.py")
    (tmp_path / module_path.parent).mkdir(parents=True)
    shutil.copyfile(ROOT / module_path, tmp_path / module_path)
    migrations = tmp_path / "db/migrations"
    migrations.mkdir(parents=True)
    for names in db_migrate.PRO_MIGRATION_MANIFESTS.values():
        for name in names:
            shutil.copyfile(ROOT / "db/migrations" / f"{name}.sql", migrations / f"{name}.sql")
    return tmp_path


def test_actual_workflow_preflight_rejects_registry_drift(isolated_manifest_tree: Path) -> None:
    path = isolated_manifest_tree / "scripts/maintenance/pro_h3_migration_manifest.py"
    path.write_text(path.read_text().replace('"h2-expand-compat":', '"h2-unregistered":', 1))
    assert run_workflow_manifest_preflight(isolated_manifest_tree, "h2-expand-compat").returncode != 0


def test_actual_workflow_preflight_rejects_missing_h2_sql(isolated_manifest_tree: Path) -> None:
    first = db_migrate.PRO_MIGRATION_MANIFESTS["h2-expand-compat"][0]
    (isolated_manifest_tree / "db/migrations" / f"{first}.sql").unlink()
    assert run_workflow_manifest_preflight(isolated_manifest_tree, "h2-expand-compat").returncode != 0


def test_actual_workflow_preflight_rejects_changed_h3_sql(isolated_manifest_tree: Path) -> None:
    path = isolated_manifest_tree / "db/migrations" / f"{H3_PRO_MIGRATIONS[0]}.sql"
    path.write_text(path.read_text() + "\n-- unexpected drift\n")
    assert run_workflow_manifest_preflight(isolated_manifest_tree, "h3-editorial-expand").returncode != 0


@pytest.mark.parametrize("migration_name", FG2_SITEMAP_CONTINUATION_MIGRATIONS)
def test_sitemap_continuation_manifest_rejects_sql_pin_drift(
    isolated_manifest_tree: Path,
    migration_name: str,
) -> None:
    path = isolated_manifest_tree / "db/migrations" / f"{migration_name}.sql"
    path.write_text(path.read_text(encoding="utf-8") + "\n-- unauthorized drift\n", encoding="utf-8")
    with pytest.raises(ValueError, match="hash differs from its pin"):
        validate_fg2_sitemap_continuation_manifest_tree(isolated_manifest_tree / "db/migrations")


def test_shared_manifest_registry_needs_only_standard_library() -> None:
    code = (
        "import sys; sys.path.insert(0, 'scripts'); "
        "from maintenance.pro_h3_migration_manifest import PRO_MIGRATION_MANIFESTS; "
            "assert len(PRO_MIGRATION_MANIFESTS) == 10; "
        "assert not {'requests', 'dotenv', 'shared.db_client'} & sys.modules.keys()"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-c", code], cwd=ROOT,
        capture_output=True, text=True, timeout=10, check=False,
    )
    assert result.returncode == 0, result.stderr


def test_check_db_parity_has_h2_manifest_specific_contracts() -> None:
    text = read("scripts/maintenance/check_db_parity.py")

    assert "H2_MANIFEST_MIGRATIONS" in text
    assert "check_h2_manifest_contract" in text
    assert "h2_verify_expand_compat" in text
    assert "H2_EXPECTED_COHORT_DIGEST es obligatorio" in text
    assert "p_expected_cohort_digest" in text
    assert "rest_select_all" in text
    assert "courses_public_effective digest mismatch" in text
    assert "courses_public_effective?select=id,slug,name,url" in text
    assert "for field in" in text
    assert "courses_public_effective expone campo editorial privado" in text
    assert "institution_site_profiles.exclusion_patterns esta expuesto publicamente" in text
    assert "RPC {function_name} no fue denegada con publishable key" in text
    assert "h2_update_course_quality" in text
    assert "h2_update_course_quality_batch" in text
    assert "debe preservar lectura publica legacy de courses" in text
    assert "h2 contract debe retirar lectura publica directa de courses" in text
    assert "legacy_public_required" in text


def test_sitemap_target_verify_checks_ledger_schema_acl_and_exact_rpc(monkeypatch) -> None:
    expected_source = check_db_parity._expected_fg2_sitemap_schema_contract_source()
    contract = {
        "schema_version": 1,
        "windows_table_exists": True,
        "windows_state_nullable_jsonb": True,
        "windows_id_primary_key": True,
        "windows_id_institution_fk_cascade": True,
        "windows_rls_enabled": True,
        "windows_service_policy_exact": True,
        "windows_service_role_select": True,
        "windows_service_role_insert": True,
        "windows_service_role_update": True,
        "windows_service_role_delete": False,
        "windows_anon_no_table_access": True,
        "windows_authenticated_no_table_access": True,
        "receipt_nullable_jsonb": True,
        "receipt_object_check_validated": True,
        "function": {
            "identity_arguments": "",
            "return_type": "jsonb",
            "language": "sql",
            "volatility": "s",
            "security_definer": True,
            "search_path": ["search_path=pg_catalog"],
            "anon_can_execute": False,
            "authenticated_can_execute": False,
            "service_role_can_execute": True,
            "source": expected_source,
        },
    }

    class Response:
        def __init__(self, status_code: int, body: dict | None = None) -> None:
            self.status_code = status_code
            self.body = body

        def json(self):
            return self.body

    monkeypatch.setattr(
        check_db_parity,
        "service_select",
        lambda *_args, **_kwargs: [{"name": name} for name in FG2_SITEMAP_CONTINUATION_MIGRATIONS],
    )
    monkeypatch.setattr(check_db_parity, "service_get", lambda *_args, **_kwargs: Response(200, contract))
    monkeypatch.setattr(check_db_parity, "public_get", lambda *_args, **_kwargs: Response(403))

    status, errors = check_db_parity.check_fg2_sitemap_continuation_manifest_contract(
        object(), FG2_SITEMAP_CONTINUATION_MANIFEST_NAME
    )
    assert status == "OK", errors

    for invalid in (None, [], [contract], True, 1, "OK"):
        with monkeypatch.context() as patch:
            patch.setattr(check_db_parity, "service_get", lambda *a, body=invalid, **kw: Response(200, body))
            status, errors = check_db_parity.check_fg2_sitemap_continuation_manifest_contract(
                object(), FG2_SITEMAP_CONTINUATION_MANIFEST_NAME
            )
            assert status == "ERROR"
            assert any("objeto JSON" in error for error in errors)

    contract["windows_service_role_delete"] = True
    status, errors = check_db_parity.check_fg2_sitemap_continuation_manifest_contract(
        object(), FG2_SITEMAP_CONTINUATION_MANIFEST_NAME
    )
    assert status == "ERROR"
    assert any("DELETE" in error for error in errors)
    contract["windows_service_role_delete"] = False
    contract["function"] = dict(contract["function"], source="drifted schema function")
    status, errors = check_db_parity.check_fg2_sitemap_continuation_manifest_contract(
        object(), FG2_SITEMAP_CONTINUATION_MANIFEST_NAME
    )
    assert status == "ERROR"
    assert any("cuerpo desplegado" in error for error in errors)

    monkeypatch.setattr(
        check_db_parity,
        "service_select",
        lambda *_args, **_kwargs: [{"name": FG2_SITEMAP_CONTINUATION_MIGRATIONS[0]}],
    )
    status, errors = check_db_parity.check_fg2_sitemap_continuation_manifest_contract(
        object(), FG2_SITEMAP_CONTINUATION_MANIFEST_NAME
    )
    assert status == "ERROR"
    assert any("faltantes" in error for error in errors)


def test_fg2_schema_verify_is_separate_read_only_contract(monkeypatch) -> None:
    contract = {
        "schema_version": 1,
        "table_exists": True,
        "effective_modes_nullable": True,
        "columns": {
            name: {
                "data_type": data_type,
                "is_nullable": nullable,
                "column_default": default,
            }
            for name, (data_type, nullable, default)
            in check_db_parity.FG2_PROFILE_ONBOARDING_COLUMNS.items()
        },
        "constraints": {
            name: {"definition": definition, "validated": True}
            for name, definition in check_db_parity.FG2_PROFILE_ONBOARDING_CONSTRAINTS.items()
        },
        "function": {
            "identity_arguments": "",
            "return_type": "jsonb",
            "volatility": "s",
            "security_definer": False,
            "search_path": ["search_path=pg_catalog"],
            "anon_can_execute": False,
            "authenticated_can_execute": False,
            "service_role_can_execute": True,
        },
    }

    class Response:
        def __init__(self, status_code, value=None):
            self.status_code = status_code
            self._value = value
            self.content = b"contract" if value is not None else b""

        def json(self):
            return self._value

    monkeypatch.setattr(
        check_db_parity,
        "service_select",
        lambda *_args, **_kwargs: [{"name": FG2_PROFILE_ONBOARDING_MIGRATION}],
    )
    monkeypatch.setattr(
        check_db_parity,
        "service_get",
        lambda *_args, **_kwargs: Response(200, contract),
    )
    monkeypatch.setattr(check_db_parity, "public_get", lambda *_args, **_kwargs: Response(403))
    monkeypatch.setattr(
        check_db_parity,
        "service_post_rpc",
        lambda *_args, **_kwargs: pytest.fail("FG2 verify must not invoke H2/H3 RPCs"),
    )

    status, details = check_db_parity.check_fg2_profile_onboarding_manifest_contract(
        object(), FG2_PROFILE_ONBOARDING_MANIFEST_NAME
    )
    assert status == "OK"
    assert details == []

    incomplete = dict(contract)
    incomplete["columns"] = dict(contract["columns"])
    incomplete["columns"].pop("diagnostic_provenance")
    monkeypatch.setattr(
        check_db_parity,
        "service_get",
        lambda *_args, **_kwargs: Response(200, incomplete),
    )
    status, details = check_db_parity.check_fg2_profile_onboarding_manifest_contract(
        object(), FG2_PROFILE_ONBOARDING_MANIFEST_NAME
    )
    assert status == "ERROR"
    assert any("diagnostic_provenance" in detail for detail in details)


def test_check_db_parity_pins_pro_service_requests_to_canonical_host() -> None:
    secret_fixture = "synthetic-test-key"
    secret_env_var = "NEXT_SUPABASE_" + "SECRET_KEY"
    canonical_url = "https://xwhtiqmboljkshrtviyw.supabase.co"
    with patch.dict(os.environ, {
        secret_env_var: secret_fixture,
        "SUPABASE_URL": canonical_url,
    }, clear=True), patch.object(check_db_parity, "get_secret_key", return_value=secret_fixture):
        check_db_parity.assert_environment("pro")

    for invalid_url in (
        "http://xwhtiqmboljkshrtviyw.supabase.co",
        "https://attacker.example",
        "https://user@xwhtiqmboljkshrtviyw.supabase.co",
        "https://xwhtiqmboljkshrtviyw.supabase.co:8443",
    ):
        with patch.dict(os.environ, {
            secret_env_var: secret_fixture,
            "SUPABASE_URL": invalid_url,
        }, clear=True), patch.object(check_db_parity, "get_secret_key", return_value=secret_fixture):
            with pytest.raises(RuntimeError, match="Pro target must be pinned"):
                check_db_parity.assert_environment("pro")


def test_h3_preapply_compatibility_rpc_does_not_follow_redirects(monkeypatch) -> None:
    class RedirectResponse:
        status_code = 302
        content = b""

    calls = []
    monkeypatch.setattr(db_migrate, "validate_h2_cohort_inputs", lambda count, digest: (5, "sha256:" + "a" * 64))
    monkeypatch.setattr(
        db_migrate.requests,
        "post",
        lambda *args, **kwargs: calls.append((args, kwargs)) or RedirectResponse(),
    )
    monkeypatch.setenv("H2_EXPECTED_ELIGIBLE_COUNT", "5")
    monkeypatch.setenv("H2_EXPECTED_COHORT_DIGEST", "sha256:" + "a" * 64)

    class FakeDb:
        supabase_url = "https://xwhtiqmboljkshrtviyw.supabase.co"

        @staticmethod
        def _get_headers(*, use_service_role):
            assert use_service_role is True
            return {"apikey": "synthetic-service-key"}

    with pytest.raises(RuntimeError, match="HTTP 302"):
        db_migrate.assert_h3_expand_preapply_guard(FakeDb())
    assert calls[0][1]["allow_redirects"] is False


def test_parity_service_rpc_does_not_follow_redirects(monkeypatch) -> None:
    calls = []
    sentinel = object()
    monkeypatch.setattr(
        check_db_parity.requests,
        "post",
        lambda *args, **kwargs: calls.append((args, kwargs)) or sentinel,
    )

    class FakeDb:
        supabase_url = "https://xwhtiqmboljkshrtviyw.supabase.co"

        @staticmethod
        def _get_headers(*, use_service_role):
            assert use_service_role is True
            return {"apikey": "synthetic-service-key"}

    assert check_db_parity.service_post_rpc(FakeDb(), "h2_verify_expand_compat", {}) is sentinel
    assert calls[0][1]["allow_redirects"] is False


def test_parity_data_api_reads_do_not_follow_redirects(monkeypatch) -> None:
    class RedirectResponse:
        status_code = 302
        content = b""
        text = "redirect response body must not be followed"

    calls = []
    monkeypatch.setattr(
        check_db_parity.requests,
        "get",
        lambda *args, **kwargs: calls.append((args, kwargs)) or RedirectResponse(),
    )

    class FakeDb:
        supabase_url = "https://xwhtiqmboljkshrtviyw.supabase.co"

        @staticmethod
        def _get_headers(*, use_service_role):
            return {"apikey": "synthetic-service-key" if use_service_role else "synthetic-public-key"}

    assert check_db_parity.public_get(FakeDb(), "courses?select=id").status_code == 302
    assert check_db_parity.service_get(FakeDb(), "supabase_migrations?select=name").status_code == 302
    with pytest.raises(RuntimeError, match="302"):
        check_db_parity.service_select(FakeDb(), "supabase_migrations", "name")
    with pytest.raises(RuntimeError, match="302"):
        check_db_parity.rest_select_all(FakeDb(), "courses", "id", use_service_role=True)

    assert len(calls) == 4
    assert all(kwargs["allow_redirects"] is False for _, kwargs in calls)


def test_schema_contract_api_requests_do_not_follow_redirects(monkeypatch) -> None:
    class Response:
        content = b"[]"
        text = ""

        def __init__(self, status_code):
            self.status_code = status_code

        @staticmethod
        def json():
            return []

    calls = []
    get_statuses = iter((200, 200, 403))

    def fake_get(*args, **kwargs):
        calls.append(("GET", kwargs))
        return Response(next(get_statuses))

    def fake_post(*args, **kwargs):
        calls.append(("POST", kwargs))
        return Response(403)

    monkeypatch.setattr(check_db_parity.requests, "get", fake_get)
    monkeypatch.setattr(check_db_parity.requests, "post", fake_post)
    monkeypatch.setattr(
        check_db_parity,
        "service_select",
        lambda *_args, **_kwargs: [{"name": migration} for migration in check_db_parity.REQUIRED_MIGRATIONS],
    )

    class FakeDb:
        supabase_url = "https://xwhtiqmboljkshrtviyw.supabase.co"

        @staticmethod
        def _get_headers(*, use_service_role):
            return {"apikey": "synthetic-service-key" if use_service_role else "synthetic-public-key"}

    status, errors = check_db_parity.check_schema_contracts(FakeDb(), check_public=True)

    assert status == "OK"
    assert errors == []
    assert len(calls) == 5
    assert all(kwargs["allow_redirects"] is False for _, kwargs in calls)


@pytest.mark.parametrize(
    ("private_field_statuses", "expected_status"),
    [((400, 400, 400), "OK"), ((400, 500, 400), "ERROR"), ((400, 302, 400), "ERROR")],
)
def test_h3_parity_private_field_probes_fail_closed(
    monkeypatch, private_field_statuses, expected_status
) -> None:
    digest = "sha256:" + "a" * 64
    monkeypatch.setenv("H2_EXPECTED_ELIGIBLE_COUNT", "5")
    monkeypatch.setenv("H2_EXPECTED_COHORT_DIGEST", digest)
    monkeypatch.setattr(
        check_db_parity,
        "service_select",
        lambda *_args, **_kwargs: [{"name": name} for name in H3_PRO_MIGRATIONS],
    )

    class Response:
        def __init__(self, status_code, payload=None):
            self.status_code = status_code
            self.content = b"result" if payload is not None else b""
            self._payload = payload

        def json(self):
            return self._payload

    public_ids = [f"course-{index}" for index in range(5)]
    effective_digest = check_db_parity.ordered_ids_digest(public_ids)
    expected_contract = {
        "historical_cohort_count": 5,
        "eligible_count": 5,
        "cohort_count": 5,
        "cohort_metadata_mismatch_count": 0,
        "current_eligible_count": 5,
        "current_eligible_digest": "sha256:" + "b" * 64,
        "expected_effective_count": 5,
        "expected_effective_digest": effective_digest,
        "effective_count": 5,
        "effective_digest": effective_digest,
        "missing_count": 0,
        "unexpected_count": 0,
        "cohort_digest": digest,
        "new_eligible_not_strict_public_count": 0,
        "inactive_frozen_legacy_count": 0,
        "public_column_count": 28,
        "private_column_count": 0,
        "security_invoker": True,
        "rls_tables_count": 3,
        "direct_courses_public": True,
    }
    monkeypatch.setattr(
        check_db_parity,
        "service_post_rpc",
        lambda *_args, **_kwargs: Response(200, expected_contract),
    )
    monkeypatch.setattr(
        check_db_parity,
        "rest_select_all",
        lambda *_args, **_kwargs: [{"id": course_id} for course_id in public_ids],
    )
    monkeypatch.setattr(
        check_db_parity,
        "service_get",
        lambda *_args, **_kwargs: Response(200),
    )
    probes = iter((Response(200), *(Response(code) for code in private_field_statuses)))
    monkeypatch.setattr(check_db_parity, "public_get", lambda *_args, **_kwargs: next(probes))

    status, details = check_db_parity.check_h3_manifest_contract(object(), "h3-editorial-expand")

    assert status == expected_status
    if expected_status == "ERROR":
        assert any("quedó inconclusa" in item for item in details)


def test_security_audit_runs_h2_pro_harness_and_allows_only_pro_remediation_paths() -> None:
    text = read(".github/workflows/security-audit.yml")
    guard = read("scripts/security/protected_path_scope_guard.sh")
    legacy_allowlist_match = re.search(r"(?m)^\s*legacy_allowlist='([^']*)'$", guard)
    assert legacy_allowlist_match, "the H2 protected-path allowlist must remain explicit"
    legacy_allowlist = legacy_allowlist_match.group(1)
    h2_v2_paths = {
        ".context/decisiones/README.md",
        ".context/decisiones/ADR-0029_h2_production_evidence_v2.md",
        "docs/operations/h2-production-evidence-v2-proposal.md",
        "scripts/security/build_h2_verify_v2_payload.py",
        "scripts/security/fetch_h2_v1_job_log_markers.py",
        "scripts/security/h2_pro_evidence_v2.py",
        "scripts/security/h2_v1_adapter.py",
        "scripts/security/package_h2_verify_v2_evidence.py",
        "scripts/security/validate_h2_main_evidence_v2.py",
        "tests/test_h2_evidence_v2.py",
        "tests/test_h2_v1_job_log_fetcher.py",
        "tests/test_h2_v1_legacy_bootstrap.py",
        "tests/test_h2_v1_workflow_wiring.py",
    }
    assert all(re.fullmatch(legacy_allowlist, path) for path in h2_v2_paths)
    assert not any(
        re.fullmatch(legacy_allowlist, path)
        for path in (
            ".context/decisiones/ADR-0030_h2_unrelated.md",
            "docs/operations/h2-production-evidence-v3-proposal.md",
            "scripts/security/fetch_h2_v2_secrets.py",
            "tests/test_h2_v1_unrelated.py",
        )
    )

    assert "20260827_h2_pro_(expand_schema_compat|seed_editorial_field_definitions|backfill_editorial_state|capture_legacy_cohort|enable_legacy_cohort_rls|contract_public_reader|contract_legacy_cohort|rollback_public_reader_contract)" in guard
    assert 'filter_remaining "$scoped_disallowed" "$legacy_allowlist"' in guard
    assert 'filter_remaining "$changed" "$legacy_allowlist"' not in guard
    assert "20261206_h2_pro_verify_current_observation" in guard
    assert "maintenance/(h2_(backfill_editorial_state|scan_unauthorized_writers)|h2_pro_preflight_report|pro_h3_migration_manifest|db_migrate|check_db_parity)" in guard
    assert "tests/sql/h2_pro_pg17_harness.sql" in text
    assert "tests/test_h2_pro_migration_controls.py" in text
    assert "psql -h localhost -U postgres -v ON_ERROR_STOP=1 -f tests/sql/h2_pro_pg17_harness.sql" in text
    assert "H2 Main Production Expand Gate" in text
    assert "h2_main_production_expand_evidence.json" in text
    assert "actions: read" in text
    assert "missing successful DB Sync jobs" in text
    assert "current H2 Verify artifact is expired or unavailable" in text
    assert "current H2 Verify artifact digest is missing or invalid" in text
    assert "PR_HEAD_SHA" in text
    assert "git merge-base --is-ancestor \"$evidence_candidate\" \"$PR_HEAD_SHA\"" in text
    assert "change after verified H2 candidate is not allowed" in text
    assert "governance documentation" in text
    assert "tests/test_(obsidian_context_state|requirement_client_source_validation|security_flow|h2_pro_migration_controls)" in text
    assert ".github/workflows/security-audit\\.yml" in text
    assert "h2 advisors must be reviewed before main" in text
    assert "current H2 Verify artifact bound to the attestation source" in text


def test_h2_pro_preflight_report_outputs_jit_digest_contract() -> None:
    text = read("scripts/maintenance/h2_pro_preflight_report.py")
    workflow = read(".github/workflows/db-sync-to-pro.yml")
    preflight_step = workflow.split("      - name: H2 Pro preflight digest report", 1)[1].split(
        "      - name: Report pending migrations dry-run", 1
    )[0]

    assert "h2-pro-preflight-report-v2" in text
    assert "ordered_eligible_ids_digest" in text
    assert "public_visible_count" in text
    assert "missing_from_public_count" in text
    assert "duplicate institution_id+slug groups" in text
    assert "PARTIAL_UNLEDGERED" in text
    assert "H2_COMPATIBLE_OBSERVED_SURFACE" in text
    assert "INCONSISTENT" in text
    assert '"apply_authorized": False' in text
    assert '"private_h2_schema_observed": None' in text
    assert '"private_h2_schema_probe": "not_performed"' in text
    assert "read failed:" in text
    assert "H2_ALLOW_CRAWLER_EXCLUSIONS_DRIFT" not in text
    assert "table_has_rows" in text
    assert "crawler_exclusions_empty" in text
    assert "duplicate_institution_slug_groups" in text
    assert "H2 expected eligible count: " in text
    assert "H2 expected cohort digest: " in text
    assert "db.rpc(" not in text
    assert '"verification_rpc_probe": "not_performed"' in text
    assert '"rpc/' not in text
    assert "assert_h2_expand_preapply_guard(db)" in read("scripts/maintenance/db_migrate.py")
    assert "h2_pro_preflight_report.py | tee h2-pro-preflight-report.json" in workflow
    assert "set -euo pipefail" in preflight_step
    assert "id: h2_preflight" in preflight_step
    assert "H2_EXPECTED_ELIGIBLE_COUNT" in preflight_step
    assert "H2_EXPECTED_CURRENT_ELIGIBLE_COUNT" in preflight_step
    assert "H2_EXPECTED_CURRENT_ELIGIBLE_DIGEST" in preflight_step
    assert "H2_EXPECTED_COHORT_DIGEST" not in preflight_step
    assert "h2_apply_lane={lane}" in preflight_step
    assert "h2_apply_lane: ${{ steps.h2_preflight.outputs.h2_apply_lane }}" in workflow
    assert "additive_verifier_only" in text
    assert "Upload H2 Pro preflight report" in workflow


def test_h2_workflow_keeps_report_current_digest_separate_from_apply_and_verify_history() -> None:
    workflow = read(".github/workflows/db-sync-to-pro.yml")
    report_step = workflow.split("      - name: H2 Pro preflight digest report", 1)[1].split(
        "      - name: Report pending migrations dry-run", 1
    )[0]
    apply_step = workflow.split("      - name: Apply migrations to Pro", 1)[1].split(
        "  verify:", 1
    )[0]
    verify_step = workflow.split("      - name: Run target schema check", 1)[1].split(
        "      - name: Report target schema result", 1
    )[0]

    assert "H2_EXPECTED_CURRENT_ELIGIBLE_DIGEST: ${{ inputs.h2_expected_current_eligible_digest }}" in report_step
    assert "H2_EXPECTED_COHORT_DIGEST" not in report_step
    assert "H2_EXPECTED_CURRENT_ELIGIBLE_DIGEST: ${{ inputs.h2_expected_current_eligible_digest }}" in apply_step
    assert "H2_EXPECTED_COHORT_DIGEST: ${{ inputs.h2_expected_cohort_digest }}" in apply_step
    assert "H2_EXPECTED_COHORT_DIGEST: ${{ inputs.h2_expected_cohort_digest }}" in verify_step
    assert "H2_EXPECTED_CURRENT_ELIGIBLE_DIGEST" not in verify_step
    assert "h2_expected_current_eligible_digest:" in workflow


def test_h2_pro_expand_reconciles_empty_legacy_crawler_exclusions_drift() -> None:
    migration = read("db/migrations/20260827_h2_pro_expand_schema_compat.sql")

    assert "DROP TABLE IF EXISTS public.crawler_exclusions;" in migration
    assert "canonical exclusions live in institution_site_profiles" in migration
