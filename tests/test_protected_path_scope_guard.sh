#!/usr/bin/env bash
set -Eeuo pipefail

# shellcheck source=scripts/security/protected_path_scope_guard.sh
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
source "$ROOT/scripts/security/protected_path_scope_guard.sh"

test_root=$(mktemp -d "${TMPDIR:-/tmp}/studiamatch-path-scope-test.XXXXXXXX")
cleanup() {
  rm -f -- "$test_root/ordinary.nul" "$test_root/newline.nul" "$test_root/control.nul" \
    "$test_root/empty.nul" "$test_root/unterminated" "$test_root/result" "$test_root/error"
  rmdir -- "$test_root" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

fail() {
  printf 'protected path scope regression failed: %s\n' "$1" >&2
  exit 1
}

printf 'README.md\0.env.example\0scripts/security/scan_credentials.sh\0' \
  >"$test_root/ordinary.nul"
result=$(protected_path_scope_capture "$test_root/ordinary.nul") \
  || fail 'ordinary NUL-delimited paths were rejected'
[[ "$result" == $'README.md\n.env.example\nscripts/security/scan_credentials.sh' ]] \
  || fail 'ordinary paths changed while converting separators'

newline_path=$(printf 'README.md\n.env.example')
printf '%s\0' "$newline_path" >"$test_root/newline.nul"
if protected_path_scope_capture "$test_root/newline.nul" \
  >"$test_root/result" 2>"$test_root/error"; then
  fail 'newline path was split into two allowlist records'
fi
[[ ! -s "$test_root/result" ]] || fail 'rejected newline path leaked into the normalized list'
grep -Fq 'unsupported control character' "$test_root/error" \
  || fail 'newline path did not fail with a sanitized reason'

printf 'README.md\r\n.env.example\0' >"$test_root/control.nul"
if protected_path_scope_capture "$test_root/control.nul" \
  >"$test_root/result" 2>"$test_root/error"; then
  fail 'control-character path was accepted'
fi

printf '\0' >"$test_root/empty.nul"
if protected_path_scope_capture "$test_root/empty.nul" \
  >"$test_root/result" 2>"$test_root/error"; then
  fail 'empty path record was accepted'
fi

printf 'README.md' >"$test_root/unterminated"
if protected_path_scope_capture "$test_root/unterminated" \
  >"$test_root/result" 2>"$test_root/error"; then
  fail 'unterminated path record was accepted'
fi

if protected_path_scope_capture "$test_root/missing.nul" \
  >"$test_root/result" 2>"$test_root/error"; then
  fail 'missing path list was accepted'
fi

python3 - "$ROOT/scripts/security/protected_path_scope_guard.sh" \
  "$ROOT/.context/evidencia/h3req1_pr_scope_manifest_2026-10-19_r19_pwi_r3_reconciled.json" \
  "$ROOT" <<'PY'
import hashlib
import json
import posixpath
import re
import subprocess
import sys
from urllib.parse import unquote
from pathlib import Path

guard_path, manifest_path, root = map(Path, sys.argv[1:])
guard = guard_path.read_text(encoding="utf-8")

def workflow_regex(name):
    match = re.search(rf"(?m)^\s*{re.escape(name)}='([^']*)'\s*$", guard)
    if not match:
        raise SystemExit(f"protected path integration test: missing {name} matcher")
    return match.group(1)

local_match = re.search(
    r"<<'H3_LOCAL_PATHS'\s*\n(?P<body>.*?)\n\s*H3_LOCAL_PATHS",
    guard,
    re.DOTALL,
)
if not local_match:
    raise SystemExit("protected path integration test: missing exact local allowlist")

patterns = [
    workflow_regex("allowed_h3"),
    workflow_regex("allowed_h3_extra"),
    workflow_regex("allowed_h3_migration_manifest"),
]
legacy_allowlist = re.compile(workflow_regex("legacy_allowlist"))
expected_h2_remediation_plan = ".context/operaciones/h2_production_remediation_plan.md"
if not legacy_allowlist.fullmatch(expected_h2_remediation_plan):
    raise SystemExit("protected path integration test: exact H2 remediation plan is not admitted")
if legacy_allowlist.fullmatch(".context/operaciones/h2_production_remediation_plan_draft.md"):
    raise SystemExit("protected path integration test: H2 remediation allowlist admits a sibling")
local_path_records = [line.strip() for line in local_match.group("body").splitlines() if line.strip()]
local_paths = set(local_path_records)
fg2_ddl_auth_path = ".context/operaciones/ddl_authorizations/DDL-FG2-PROFILE-ONBOARDING-PRO-20261121.md"
if local_path_records.count(fg2_ddl_auth_path) != 1:
    raise SystemExit("protected path integration test: exact FG2 DDL authorization path is not admitted")
fg2_modality_ddl_auth_path = ".context/operaciones/ddl_authorizations/DDL-FG2-MODALITY-PRO-20261126.md"
if local_path_records.count(fg2_modality_ddl_auth_path) != 1:
    raise SystemExit("protected path integration test: exact FG2 modality DDL authorization path is not admitted")
fg2_fill_only_ddl_auth_path = ".context/operaciones/ddl_authorizations/DDL-FG2-FILL-ONLY-RECOVERY-PRO-20261128.md"
if local_path_records.count(fg2_fill_only_ddl_auth_path) != 1:
    raise SystemExit("protected path integration test: exact FG2 fill-only DDL authorization path is not admitted")
proposed_jit_authorization_paths = (
    ".context/operaciones/ddl_authorizations/DDL-H2-CURRENT-OBSERVATION-PRO-20261211.md",
    ".context/operaciones/ddl_authorizations/DDL-FG2-SITEMAP-CONTINUATION-PRO-20261211.md",
)
if any(local_path_records.count(path) != 1 for path in proposed_jit_authorization_paths):
    raise SystemExit("protected path integration test: proposed exact H2/sitemap JIT paths are not admitted once")
if ".context/operaciones/ddl_authorizations/DDL-H3-EDITORIAL-EXPAND-PRO-20261101.md" not in local_paths:
    raise SystemExit("protected path integration test: existing H3 DDL authorization path was removed")
h1_match = re.search(
    r"<<'H1_LOCAL_PATHS'\s*\n(?P<body>.*?)\n\s*H1_LOCAL_PATHS",
    guard,
    re.DOTALL,
)
if not h1_match:
    raise SystemExit("protected path integration test: missing exact H1 allowlist")
expected_h1_paths = {
    ".context/componentes/utilidades_compartidas.md",
    ".context/evidencia/h1req1_fg2_bounded_local_scope_2026-11-09.json",
    ".context/operaciones/plan_cierre_hito1_ca1_only.md",
    ".context/operaciones/plan_remediacion_f10_9_fg2_fg3.md",
    ".context/evidencia/h1req1_fg3_atomic_local_scope_2026-11-15.json",
    "db/migrations/20261115234509_h1_fg3_atomic_public_transition.sql",
    "tests/h1_fg3_atomic_public_transition_pg17.sh",
    "tests/sql/h1_fg3_atomic_public_transition_pg17_assert.sql",
    "tests/sql/h1_fg3_atomic_public_transition_pg17_expand.sql",
    "tests/test_fg3_atomic_transition_contract.py",
    "scripts/core/cleansing_worker.py",
    "scripts/core/enrichment_worker.py",
    "scripts/core/fg2_bounded_run.py",
    "scripts/core/master_orchestrator.py",
    "scripts/core/sync_vector_worker.py",
    "scripts/shared/db_client.py",
    "scripts/shared/site_profile_policy.py",
    "scripts/maintenance/seed_site_profiles.py",
    "tests/test_fg2_bounded_orchestration.py",
    "tests/test_fg2_bounded_run.py",
    "tests/test_fg2_bounded_workers.py",
    "tests/test_fg2_bounded_workflow.py",
    "tests/fg2_full_pipeline_pg17/apply_capture_overlay.py",
    "tests/fg2_full_pipeline_pg17/apply_marketing_capture_overlay.py",
    "tests/fg2_full_pipeline_pg17/capture_sitemap_window_state.py",
    "tests/test_fg2_marketing_capture_overlay.py",
}
h1_path_records = [line.strip() for line in h1_match.group("body").splitlines() if line.strip()]
h1_paths = set(h1_path_records)
if len(h1_path_records) != len(expected_h1_paths) or h1_paths != expected_h1_paths:
    raise SystemExit("protected path integration test: H1 allowlist differs from the exact rejected-path set")
if any(any(char in path for char in "*?[]") or path.startswith("/") or ".." in path.split("/") for path in h1_paths):
    raise SystemExit("protected path integration test: H1 allowlist contains a wildcard or unsafe path")

fg2_full_match = re.search(
    r"<<'FG2_FULL_LOCAL_PATHS'\s*\n(?P<body>.*?)\n\s*FG2_FULL_LOCAL_PATHS",
    guard,
    re.DOTALL,
)
if not fg2_full_match:
    raise SystemExit("protected path integration test: missing exact full-FG2 allowlist")
expected_fg2_full_paths = {
    ".context/arquitectura.md",
    ".context/backend.md",
    ".context/changelog.md",
    ".context/ci_cd.md",
    ".context/componentes/admin_portal.md",
    ".context/componentes/admin_runtime.md",
    ".context/componentes/database_migrations.md",
    ".context/componentes/datos_pipeline.md",
    ".context/componentes/infra_release.md",
    ".context/componentes/pipeline.md",
    ".context/componentes/pruebas_evidencia.md",
    ".context/componentes/seguridad_tooling.md",
    ".context/database.md",
    ".context/estado_del_proyecto.md",
    ".context/evidencia/fg2_field_use_review_2026-12-01.md",
    ".context/evidencia/fg2_fill_only_general_recovery_local_2026-11-28.md",
    ".context/frontend.md",
    ".context/operaciones/dml_authorizations/FG2-FILL-DML-MODE-DATA-ANALYTICS-20261129.md",
    ".context/operaciones/fg2_fill_only/manifests/FG2-FILL-MODE-DATA-ANALYTICS-20261129.json",
    ".context/operaciones/fg2_fill_only_general_recovery_pilot_2026-11-28.md",
    ".context/operacion.md",
    ".context/pruebas.md",
    ".context/evidencias_cliente/sprint_1/paquete_hito_001.md",
    ".context/trazabilidad/registro_fuentes_componentes.json",
    ".context/trazabilidad/registro_fuentes_componentes.md",
    "evidence-preflight/schedule-variable-matrix.json",
    "config/fg2_scheduled_alias_decisions.json",
    ".github/workflows/db-sync-to-pro.yml",
    ".github/workflows/fg2-fill-only-recovery.yml",
    ".github/workflows/production_pipeline.yml",
    ".github/workflows/security-audit.yml",
    "db/migrations/20261120120000_fg2_profile_onboarding_state.sql",
    "db/migrations/20261125152449_fg2_enrichment_modality_provenance.sql",
    "db/migrations/20261128000100_fg2_fill_only_recovery.sql",
    "db/migrations/20261208_fg2_sitemap_pending_receipt.sql",
    "db/migrations/20261208_fg2_sitemap_window.sql",
    "scripts/core/fg2_bounded_run.py",
    "scripts/core/master_orchestrator.py",
    "scripts/core/fg2_fill_only_recovery.py",
    "scripts/core/fg2_payload_contract.py",
    "scripts/core/profile_onboarding.py",
    "scripts/core/sync_vector_worker.py",
    "scripts/core/universal_harvester.py",
    "scripts/maintenance/check_db_parity.py",
    "scripts/maintenance/db_migrate.py",
    "scripts/maintenance/pro_h3_migration_manifest.py",
    "scripts/maintenance/seed_site_profiles.py",
    "scripts/security/protected_path_scope_guard.sh",
    "scripts/shared/editorial_contract.py",
    "scripts/shared/site_diagnostics.py",
    "scripts/shared/enrichment_values.py",
    "scripts/shared/site_profile_policy.py",
    "scripts/shared/utils.py",
    "tests/fg2_full_pipeline_pg17/assert_state.sql",
    "tests/fg2_full_pipeline_pg17/assert_post272_recovery.sql",
    "tests/fg2_full_pipeline_pg17/assert_fill_only_recovery.sql",
    "tests/fg2_full_pipeline_pg17/fixture_schema.sql",
    "tests/fg2_full_pipeline_pg17/inject_one_cleansing_failure.sql",
    "tests/sql/h3req1_pipeline_postgrest_pg17_setup_r1.sql",
    "tests/fg2_full_pipeline_pg17/prepare_approved_lot.py",
    "tests/fg2_full_pipeline_pg17/prepare_post272_recovery.py",
    "tests/fg2_full_pipeline_pg17/prepare_refresh.sql",
    "tests/fg2_full_pipeline_pg17/prepare_post272_recovery.sql",
    "tests/fg2_full_pipeline_pg17/prepare_utec_identity_lot.py",
    "tests/fg2_full_pipeline_pg17/responses_initial.json",
    "tests/fg2_full_pipeline_pg17/responses_refresh.json",
    "tests/fg2_full_pipeline_pg17/run.sh",
    "tests/fg2_full_pipeline_pg17/run_entrypoint.py",
    "tests/fg2_full_pipeline_pg17/seed_admin.sql",
    "tests/fg2_full_pipeline_pg17/seed_profiles.sql",
    "tests/fg2_full_pipeline_pg17/seed_utec_snapshot.py",
    "tests/fg2_full_pipeline_pg17/sitecustomize.py",
    "tests/fg2_full_pipeline_pg17/utec_real_identity_recovery.inc.sh",
    "tests/fg2_full_pipeline_pg17/verify_admin_queue.py",
    "tests/fg2_full_pipeline_pg17/build_fg2_291_responses.py",
    "tests/fg2_full_pipeline_pg17/fg2_291_lineage.py",
    "tests/fg2_full_pipeline_pg17/fg2_291_scheduled_replay.inc.sh",
    "tests/fg2_full_pipeline_pg17/real_schedule_readiness.py",
    "tests/fg2_full_pipeline_pg17/run_current_snapshot_readiness.sh",
    "tests/fg2_full_pipeline_pg17/run_current_snapshot_selector.sh",
    "tests/fg2_full_pipeline_pg17/seed_current_snapshot.py",
    "tests/fg2_full_pipeline_pg17/seed_fg2_291_snapshot.py",
    "tests/fg2_full_pipeline_pg17/verify_current_snapshot_schema.py",
    "tests/fg2_full_pipeline_pg17/verify_current_snapshot_selector.py",
    "tests/fg2_full_pipeline_pg17/verify_current_snapshot_staging_identity.py",
    "tests/fg2_full_pipeline_pg17/verify_current_snapshot_staging_postflight.py",
    "tests/fg2_full_pipeline_pg17/capture_current_rotation_state.py",
    "tests/fg2_full_pipeline_pg17/freeze_real_service_effects.py",
    "tests/fg2_full_pipeline_pg17/build_current_snapshot_responses.py",
    "tests/fg2_full_pipeline_pg17/offline_current_snapshot_rehearsal.inc.sh",
    "tests/fg2_full_pipeline_pg17/prepare_local_processing_repair.py",
    "tests/fg2_full_pipeline_pg17/real_service_rehearsal.inc.sh",
    "tests/fg2_full_pipeline_pg17/run_cloudflare_fallback_probe.py",
    "tests/fg2_full_pipeline_pg17/schedule_variable_rehearsal.inc.sh",
    "tests/fg2_full_pipeline_pg17/summarize_offline_cohort_completion.py",
    "tests/fg2_full_pipeline_pg17/summarize_real_manifest.py",
    "tests/fg2_full_pipeline_pg17/verify_fg2_291_admin.py",
    "tests/fg2_full_pipeline_pg17/verify_fg2_291_manifest.py",
    "tests/fg2_full_pipeline_pg17/verify_real_effect_ledger.py",
    "tests/fg2_full_pipeline_pg17/verify_real_schedule_readiness.py",
    "tests/fg2_full_pipeline_pg17/verify_schedule_effect_gate_offline.py",
    "tests/fg2_full_pipeline_pg17/verify_schedule_process_evidence.py",
    "tests/fg2_local_auth_adapter/fg2_real_external_policy.py",
    "scripts/shared/openai_capacity.py",
    "tests/fg2_full_pipeline_pg17/fg2_stored_response_replay.py",
    "tests/fg2_full_pipeline_pg17/verify_rehearsal_phase_budget.py",
    "tests/fg2_full_pipeline_pg17/sitemap_windows_fixture.py",
    "tests/fg2_full_pipeline_pg17/assert_scheduled_alias_continuation_postflight.sql",
    "tests/fg2_full_pipeline_pg17/assert_scheduled_alias_counts.sql",
    "tests/fg2_full_pipeline_pg17/assert_scheduled_alias_postflight.sql",
    "tests/fg2_full_pipeline_pg17/build_scheduled_alias_decision.py",
    "tests/fg2_full_pipeline_pg17/responses_scheduled_alias.json",
    "tests/fg2_full_pipeline_pg17/responses_scheduled_alias_no_decision.json",
    "tests/fg2_full_pipeline_pg17/audit_offline_budget_continuation.py",
    "tests/test_fg2_offline_budget_continuation_audit.py",
    "tests/fg2_full_pipeline_pg17/config_only_natural_schedule.inc.sh",
    "tests/fg2_full_pipeline_pg17/responses_config_only_natural_schedule.json",
    "tests/fg2_full_pipeline_pg17/validate_offline_captured_response_map.py",
    "tests/fg2_full_pipeline_pg17/verify_config_only_natural_schedule_admin.py",
    "tests/fg2_full_pipeline_pg17/verify_config_only_natural_schedule_manifest.py",
    "tests/fg2_full_pipeline_pg17/write_offline_incomplete_checkpoint.py",
    "tests/fg2_full_pipeline_pg17/seed_scheduled_alias_decision.sql",
    "tests/fg2_full_pipeline_pg17/verify_scheduled_alias_admin.py",
    "tests/fg2_full_pipeline_pg17/verify_scheduled_alias_manifest.py",
    "tests/fg2_full_pipeline_pg17/verify_scheduled_alias_second_window_admin.py",
    "tests/fg2_full_pipeline_pg17/verify_scheduled_alias_second_window_manifest.py",
    "tests/fg2_full_pipeline_pg17/verify_scheduled_alias_transition_state.py",
    "tests/fg2_local_auth_adapter/fg2_openai_capacity.py",
    "tests/test_fg2_offline_replay_runner_contract.py",
    "tests/test_fg2_openai_capacity.py",
    "tests/test_fg2_stored_response_replay.py",

    "tests/fg2_local_auth_adapter/sitecustomize.py",
    "tests/fg2_local_auth_adapter/verify_private_bindings.py",
    "tests/test_fg2_291_admin_verifier.py",
    "tests/test_fg2_current_snapshot_schema.py",
    "tests/test_fg2_current_snapshot_seed.py",
    "tests/test_fg2_real_external_policy.py",
    "tests/test_fg2_real_schedule_readiness.py",
    "tests/test_fg2_current_snapshot_responses.py",
    "tests/test_fg2_real_manifest_summary.py",
    "tests/test_fg2_second_pass_effect_cap.py",
    "tests/test_protected_path_scope_guard.sh",
    "tests/test_fg2_bounded_orchestration.py",
    "tests/test_fg2_fill_only_recovery.py",
    "tests/test_fg2_bounded_run.py",
    "tests/test_fg2_bounded_workflow.py",
    "tests/test_fg2_profile_onboarding.py",
    "tests/test_h2_pipeline_contract.py",
    "tests/test_h2_pro_migration_controls.py",
    "tests/test_h3_admin_queue_ux_contract.py",
    "tests/test_h3req1_local_pipeline_walk.py",
    "tests/test_site_diagnostics_security.py",
    "tests/test_supabase_credentials_contract.py",
    "web/src/components/AdminCourseQueue.tsx",
}
fg2_full_records = [line.strip() for line in fg2_full_match.group("body").splitlines() if line.strip()]
fg2_full_paths = set(fg2_full_records)
if len(fg2_full_records) != 154 or fg2_full_paths != expected_fg2_full_paths:
    raise SystemExit("protected path integration test: full-FG2 allowlist differs from exact candidate inventory")
if any(any(char in path for char in "*?[]") or path.startswith("/") or ".." in path.split("/") for path in fg2_full_paths):
    raise SystemExit("protected path integration test: full-FG2 allowlist contains a wildcard or unsafe path")
for neighbor in (
    "scripts/core/profile_onboarding_extra.py",
    "scripts/core/sync_vector_worker_extra.py",
    "scripts/core/fg2_fill_only_recovery_extra.py",
    "scripts/core/fg2_payload_contract_extra.py",
    "scripts/shared/utils_extra.py",
    "scripts/shared/enrichment_values_extra.py",
    "scripts/maintenance/pro_h3_migration_manifest_extra.py",
    "scripts/maintenance/seed_site_profiles_extra.py",
    "scripts/shared/site_profile_policy_extra.py",
    ".github/workflows/db-sync-to-pro-extra.yml",
    ".github/workflows/fg2-fill-only-recovery-extra.yml",
    "db/migrations/20261125152449_fg2_enrichment_modality_provenance_extra.sql",
    "db/migrations/20261128000100_fg2_fill_only_recovery_extra.sql",
    "db/migrations/20261120120000_fg2_profile_onboarding_state_extra.sql",
    "tests/fg2_full_pipeline_pg17/run-extra.sh",
    "tests/fg2_full_pipeline_pg17/prepare_approved_lot_extra.py",
    "tests/fg2_full_pipeline_pg17/assert_post272_recovery_extra.sql",
    "tests/fg2_full_pipeline_pg17/assert_fill_only_recovery_extra.sql",
    "tests/test_fg2_fill_only_recovery_extra.py",
    ".context/evidencia/fg2_fill_only_general_recovery_local_2026-11-28-extra.md",
    ".context/operaciones/dml_authorizations/FG2-FILL-DML-MODE-DATA-ANALYTICS-20261129-extra.md",
    ".context/operaciones/fg2_fill_only/manifests/FG2-FILL-MODE-DATA-ANALYTICS-20261129-extra.json",
    ".context/operaciones/fg2_fill_only_general_recovery_pilot_2026-11-28-extra.md",
    "tests/fg2_full_pipeline_pg17/prepare_post272_recovery_extra.py",
    "tests/fg2_full_pipeline_pg17/prepare_post272_recovery_extra.sql",
    "tests/fg2_full_pipeline_pg17/prepare_utec_identity_lot_extra.py",
    "tests/fg2_full_pipeline_pg17/seed_utec_snapshot_extra.py",
    "tests/fg2_full_pipeline_pg17/utec_real_identity_recovery_extra.inc.sh",
    "tests/fg2_full_pipeline_pg17/freeze_real_service_effects_extra.py",
    "tests/fg2_full_pipeline_pg17/prepare_local_processing_repair_extra.py",
    "tests/fg2_full_pipeline_pg17/real_service_rehearsal_extra.inc.sh",
    "tests/fg2_full_pipeline_pg17/run_cloudflare_fallback_probe_extra.py",
    "tests/fg2_full_pipeline_pg17/schedule_variable_rehearsal_extra.inc.sh",
    "tests/fg2_full_pipeline_pg17/summarize_offline_cohort_completion_extra.py",
    "tests/fg2_full_pipeline_pg17/summarize_real_manifest_extra.py",
    "tests/fg2_full_pipeline_pg17/verify_real_effect_ledger_extra.py",
    "tests/fg2_full_pipeline_pg17/verify_schedule_effect_gate_offline_extra.py",
    "tests/fg2_full_pipeline_pg17/verify_schedule_process_evidence_extra.py",
    "tests/fg2_local_auth_adapter/verify_private_bindings_extra.py",
    "tests/sql/h3req1_pipeline_postgrest_pg17_setup_r1_extra.sql",
    "tests/test_fg2_real_manifest_summary_extra.py",
    "tests/test_fg2_second_pass_effect_cap_extra.py",
    ".context/backend_extra.md",
    ".context/evidencia/fg2_field_use_review_2026-12-01-extra.md",
    ".context/componentes/pipeline_extra.md",
    ".context/componentes/seguridad_tooling_extra.md",
    "evidence-preflight/schedule-variable-matrix-extra.json",
    "evidence-preflight/other.json",
):
    if neighbor in fg2_full_paths or any(re.search(pattern, neighbor) for pattern in patterns):
        raise SystemExit(f"protected path integration test: neighboring full-FG2 path is admitted: {neighbor}")

writer_paths = {
    ".github/scripts/production_control_preflight.sh",
    "tests/test_fase09_10_pre_main_controls.py",
}
if not writer_paths.issubset(local_paths):
    raise SystemExit("protected path integration test: exact writer paths are not admitted")
writer_neighbors = {
    ".github/scripts/production_control_preflight_extra.sh",
    "tests/test_fase09_10_pre_main_controls_extra.py",
}
for neighbor in writer_neighbors:
    if neighbor in local_paths or neighbor in h1_paths or any(re.search(pattern, neighbor) for pattern in patterns):
        raise SystemExit(
            f"protected path integration test: neighboring writer path is admitted: {neighbor}"
        )
if ".context/operaciones/plan_cierre_hito1_ca1_only_extra.md" in h1_paths or any(
    re.search(pattern, ".context/operaciones/plan_cierre_hito1_ca1_only_extra.md") for pattern in patterns
):
    raise SystemExit("protected path integration test: neighboring CA1 plan is admitted")
if "scripts/core/fg2_bounded_run_extra.py" in h1_paths or any(
    re.search(pattern, "scripts/core/fg2_bounded_run_extra.py") for pattern in patterns
):
    raise SystemExit("protected path integration test: neighboring FG2 module is admitted")

h3_manifest_paths = {
    ".context/evidencia/h3req1_editorial_contract_candidate_scope_2026-10-28.json",
    "scripts/maintenance/pro_h3_migration_manifest.py",
    "tests/test_h3_pro_migration_manifest.py",
    "tests/test_fase10_main_boundary.py",
    ".context/hitos/hito_001.md",
    ".github/workflows/db-sync-to-pro.yml",
    "scripts/maintenance/check_db_parity.py",
    "scripts/maintenance/db_migrate.py",
    "scripts/maintenance/h2_pro_preflight_report.py",
    "tests/admin_audit_changes.test.mjs",
    "tests/test_h2_pro_preflight_report.py",
    "web/src/lib/admin-audit-changes.mjs",
    "db/migrations/20261105_h3_first_admin_auth_bootstrap.sql",
}
if any(not any(re.search(pattern, path) for pattern in patterns) for path in h3_manifest_paths):
    raise SystemExit("protected path integration test: exact H3 Pro manifest paths are not admitted")

current_h2_evidence = ".context/operaciones/h2_main_production_evidence_v2.json"
if current_h2_evidence not in local_paths:
    raise SystemExit("exact H2 Verify v2 evidence path missing")
for neighbor in (current_h2_evidence.replace(".json", "_extra.json"), current_h2_evidence.replace("_v2", "_v3")):
    if neighbor in local_paths or any(re.search(pattern, neighbor) for pattern in patterns):
        raise SystemExit("neighboring H2 evidence admitted")

main_expand_evidence = ".context/operaciones/h2_main_production_expand_evidence.json"
if main_expand_evidence not in local_paths:
    raise SystemExit("protected path integration test: exact main expand evidence path is not admitted")
if ".context/operaciones/h2_main_production_expand_evidence_extra.json" in local_paths:
    raise SystemExit("protected path integration test: neighboring main expand evidence path is admitted")
checkpoint_path = ".context/evidencia/h3req1_protected_path_scope_fix_2026-10-31.md"
if checkpoint_path not in local_paths:
    raise SystemExit("protected path integration test: exact local fix checkpoint is not admitted")
if ".context/evidencia/h3req1_protected_path_scope_fix_2026-10-31_extra.md" in local_paths:
    raise SystemExit("protected path integration test: neighboring fix checkpoint path is admitted")
ledger_snapshot = ".context/evidencia/h3req1_pro_ledger_snapshot_2026-11-03.json"
if ledger_snapshot not in local_paths:
    raise SystemExit("protected path integration test: exact dated Pro ledger snapshot is not admitted")
if ledger_snapshot.removesuffix(".json") + "_extra.json" in local_paths:
    raise SystemExit("protected path integration test: neighboring Pro ledger snapshot path is admitted")
bootstrap_paths = {
    ".context/evidencia/h3req1_first_admin_bootstrap_2026-11-05.md",
    "tests/h3_first_admin_bootstrap_pg17.sh",
    "tests/sql/h3_first_admin_bootstrap_harness.sql",
    "tests/sql/h3_first_admin_bootstrap_pg17_harness.sql",
    "tests/test_h3_first_admin_bootstrap_contract.py",
}
if not bootstrap_paths.issubset(local_paths):
    raise SystemExit("protected path integration test: an exact first-admin bootstrap path is not allowlisted")
for neighbor in (
    ".context/evidencia/h3req1_first_admin_bootstrap_2026-11-05_extra.md",
    "tests/h3_first_admin_bootstrap_pg17_extra.sh",
    "tests/sql/h3_first_admin_bootstrap_harness_extra.sql",
    "tests/sql/h3_first_admin_bootstrap_pg17_harness_extra.sql",
    "tests/test_h3_first_admin_bootstrap_contract_extra.py",
):
    if neighbor in local_paths or any(re.search(pattern, neighbor) for pattern in patterns):
        raise SystemExit(f"protected path integration test: neighboring bootstrap path is admitted: {neighbor}")
for neighbor in (
    "scripts/maintenance/pro_h3_migration_manifest_extra.py",
    "tests/test_h3_pro_migration_manifest_extra.py",
    "tests/test_fase10_main_boundary_extra.py",
    ".context/evidencia/h3req1_editorial_contract_candidate_scope_extra_2026-10-28.json",
    ".context/hitos/hito_001_extra.md",
    ".github/workflows/db-sync-to-pro-extra.yml",
    "scripts/maintenance/check_db_parity_extra.py",
    "scripts/maintenance/db_migrate_extra.py",
    "scripts/maintenance/h2_pro_preflight_report_extra.py",
    "tests/admin_audit_changes_extra.test.mjs",
    "tests/test_h2_pro_preflight_report_extra.py",
    "web/src/lib/admin-audit-changes-extra.mjs",
    "db/migrations/20261105_h3_first_admin_auth_bootstrap_extra.sql",
):
    if neighbor in local_paths or any(re.search(pattern, neighbor) for pattern in patterns):
        raise SystemExit(f"protected path integration test: neighboring H3 Pro manifest path is admitted: {neighbor}")
for neighbor in (
    ".context/operaciones/ddl_authorizations/DDL-FG2-PROFILE-ONBOARDING-PRO-20261122.md",
    ".context/operaciones/ddl_authorizations/DDL-FG2-PROFILE-ONBOARDING-PRO-20261121.md.bak",
    ".context/operaciones/ddl_authorizations/DDL-FG2-OTHER-PRO-20261121.md",
    ".context/operaciones/ddl_authorizations/other.md",
):
    if neighbor in local_paths or any(re.search(pattern, neighbor) for pattern in patterns):
        raise SystemExit(f"protected path integration test: neighboring FG2 DDL authorization path is admitted: {neighbor}")
for neighbor in (
    ".context/operaciones/ddl_authorizations/DDL-FG2-MODALITY-PRO-20261126-extra.md",
    ".context/operaciones/ddl_authorizations/DDL-FG2-MODALITY-PRO-20261127.md",
    ".context/operaciones/ddl_authorizations/DDL-FG2-MODALITY-PRO-20261126.md.bak",
    ".context/operaciones/ddl_authorizations/DDL-FG2-FILL-ONLY-RECOVERY-PRO-20261129.md",
    ".context/operaciones/ddl_authorizations/DDL-FG2-FILL-ONLY-RECOVERY-PRO-20261128.md.bak",
    ".context/operaciones/ddl_authorizations/DDL-FG2-FILL-ONLY-OTHER-PRO-20261128.md",
):
    if neighbor in local_paths or any(re.search(pattern, neighbor) for pattern in patterns):
        raise SystemExit(f"protected path integration test: neighboring FG2 modality DDL path is admitted: {neighbor}")

diff_scope = guard.split('git diff --name-only -z "$base" HEAD -- \\\n', 1)[1].split('>"$changed_path_file"', 1)[0]
pathspecs = diff_scope.replace("\\\n", " ").split()
preflight_path = ".github/scripts/production_control_preflight.sh"
if pathspecs.count(preflight_path) != 1:
    raise SystemExit("protected path integration test: exact preflight path is not enumerated")
if any(path.startswith(".github/scripts") and path != preflight_path for path in pathspecs):
    raise SystemExit("protected path integration test: preflight path scope was broadened to a directory")
pwi_worker_paths = {
    "scripts/security/pwi_worker/README.md",
    "scripts/security/pwi_worker/github.mjs",
    "scripts/security/pwi_worker/index.mjs",
    "scripts/security/pwi_worker/package.json",
    "scripts/security/pwi_worker/package-lock.json",
    "scripts/security/pwi_worker/policy.mjs",
    "scripts/security/pwi_worker/test/pwi_worker.test.mjs",
    "scripts/security/pwi_worker/runtime-test/pwi_worker.runtime.test.mjs",
    "scripts/security/pwi_worker/vitest.config.mjs",
    "scripts/security/pwi_worker/wrangler.jsonc",
}
for path in pwi_worker_paths:
    if not any(re.search(pattern, path) for pattern in patterns):
        raise SystemExit(f"protected path integration test: approved PWI path is not explicitly allowed: {path}")
for unreviewed_pwi in (
    "scripts/security/pwi_worker/unreviewed.mjs",
    "scripts/security/pwi_worker/runtime-test/unreviewed.mjs",
    "scripts/security/pwi_worker/extra/unreviewed.mjs",
):
    if unreviewed_pwi in local_paths or any(re.search(pattern, unreviewed_pwi) for pattern in patterns):
        raise SystemExit(
            "protected path integration test: unreviewed PWI path is accepted: "
            f"{unreviewed_pwi}"
        )
for unmanifested_h3 in (
    ".context/evidencia/h3req1-unreviewed-forbidden.md",
    ".context/evidencia/h3_unreviewed-forbidden.md",
):
    if unmanifested_h3 in local_paths or any(re.search(pattern, unmanifested_h3) for pattern in patterns):
        raise SystemExit(
            "protected path integration test: unmanifested H3 markdown is accepted: "
            f"{unmanifested_h3}"
        )

editorial_snapshot_paths = {
    ".context/evidencia/h3req1_editorial_contract_2026-10-28.md",
    ".context/evidencia/h3req1_editorial_contract_candidate_scope_2026-10-28.json",
    ".context/evidencias_cliente/sprint_1/atestado_correccion_contrato_editorial_CA4_2026-10-28.md",
    "db/migrations/20261028_h3_editorial_publication_snapshot.sql",
    "scripts/core/integrity_ping.py",
    "tests/test_integrity_ping_retirement_contract.py",
    "tests/test_supabase_credentials_contract.py",
    "web/src/components/admin/CourseLivePreview.tsx",
    "web/src/components/admin/editorial-ui.tsx",
}
if not editorial_snapshot_paths.issubset(local_paths):
    raise SystemExit("protected path integration test: an exact H3 editorial-contract path is not allowlisted")

price_projection_paths = {
    "db/migrations/20261028_h3_public_price_projection_empty_price_guard.sql",
    "tests/h3_public_price_projection_pg17.sh",
    "tests/sql/h3_public_price_projection_pg17_setup.sql",
    "tests/sql/h3_public_price_projection_pg17_assert.sql",
    "tests/test_h3_public_price_projection_migration.py",
}
if not price_projection_paths.issubset(local_paths):
    raise SystemExit("protected path integration test: an exact public-price projection path is not allowlisted")

legacy_withdrawal_paths = {
    "db/migrations/20261102_h3_legacy_public_withdrawal_guard.sql",
    "tests/h3_legacy_public_withdrawal_pg17.sh",
    "tests/sql/h3_legacy_public_withdrawal_pg17_setup.sql",
    "tests/sql/h3_legacy_public_withdrawal_pg17_reader_view.sql",
    "tests/sql/h3_legacy_public_withdrawal_pg17_assert.sql",
    "tests/test_h3_legacy_public_withdrawal_migration.py",
    "tests/h3req1_pr528_ui_regressions.test.mjs",
}
if not legacy_withdrawal_paths.issubset(local_paths):
    raise SystemExit("protected path integration test: an exact H3 legacy-withdrawal path is not allowlisted")

for unreviewed_editorial_neighbor in (
    ".context/evidencia/h3req1_editorial_contract_extra_2026-10-28.md",
    ".context/evidencia/h3req1_editorial_contract_candidate_scope_extra_2026-10-28.json",
    ".context/evidencias_cliente/sprint_1/atestado_correccion_contrato_editorial_CA4_extra_2026-10-28.md",
    "db/migrations/20261028_h3_editorial_publication_snapshot_extra.sql",
    "scripts/core/integrity_ping_extra.py",
    "tests/test_integrity_ping_retirement_contract_extra.py",
    "tests/test_supabase_credentials_contract_extra.py",
    "web/src/components/admin/CourseLivePreview_extra.tsx",
    "web/src/components/admin/editorial-ui_extra.tsx",
    "db/migrations/20261028_h3_public_price_projection_empty_price_guard_extra.sql",
    "tests/h3_public_price_projection_pg17_extra.sh",
    "tests/sql/h3_public_price_projection_pg17_setup_extra.sql",
    "tests/sql/h3_public_price_projection_pg17_assert_extra.sql",
    "tests/test_h3_public_price_projection_migration_extra.py",
    "db/migrations/20261102_h3_legacy_public_withdrawal_guard_extra.sql",
    "tests/h3_legacy_public_withdrawal_pg17_extra.sh",
    "tests/sql/h3_legacy_public_withdrawal_pg17_setup_extra.sql",
    "tests/sql/h3_legacy_public_withdrawal_pg17_reader_view_extra.sql",
    "tests/sql/h3_legacy_public_withdrawal_pg17_assert_extra.sql",
    "tests/test_h3_legacy_public_withdrawal_migration_extra.py",
    "tests/h3req1_pr528_ui_regressions_extra.test.mjs",
):
    if unreviewed_editorial_neighbor in local_paths or any(
        re.search(pattern, unreviewed_editorial_neighbor) for pattern in patterns
    ):
        raise SystemExit(
            "protected path integration test: an unreviewed editorial-contract sibling is accepted: "
            f"{unreviewed_editorial_neighbor}"
        )

# The duration/mobile successor PR adds only the exact local paths rejected
# by the current guard, plus the parser test and R20 selection manifest. R19
# remains the immutable historical manifest validated below.
candidate_scope_path = root / ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/candidate-pr-scope-2026-10-24.json"
candidate_scope = json.loads(candidate_scope_path.read_text(encoding="utf-8"))
remediation = candidate_scope.get("protectedPathRemediation", {})
exact_additions = remediation.get("exactAdditionalAllowedH3LocalPaths")
expected_exact_additions = {
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/candidate-acceptance-cycle-2026-10-24.md",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/candidate-pr-body-2026-10-24.md",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/candidate-pr-scope-2026-10-24.json",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/candidate-scope-manifest.json",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/canonical-runner.stdout",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/functional-catalog-seed-corrected.stdout",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/h3-expanded/H3-UAT-058-desktop.png",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/h3-expanded/H3-UAT-058-mobile.png",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/h3-expanded/H3-UAT-058-tablet.png",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/h3-expanded/H3-UAT-059-desktop.png",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/h3-expanded/H3-UAT-059-mobile.png",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/h3-expanded/H3-UAT-059-tablet.png",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/h3-expanded/h3-expanded-uat-artifact-hashes.json",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/h3-expanded/h3-expanded-uat-executions.json",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/h3-expanded/h3-expanded-uat-manifest.json",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/h3-expanded/h3-expanded-uat-matrix.json",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-duration-parser-green/output.jsonl",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-duration-parser-red/actual-result.jsonl",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-duration-parser-red/output.jsonl",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-filter-overflow-red/observed.json",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-final-docker-checks-2026-10-24/eslint.stdout",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-final-docker-checks-2026-10-24/static-build-artifact.sha256",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-final-docker-checks-2026-10-24/static-build.stdout",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-final-docker-checks-2026-10-24/typescript.stdout",
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-final-docker-checks-2026-10-24/uat-helper-unit-tests.stdout",
    "tests/h3_uat_http_diagnostics.mjs",
    "tests/h3_uat_sanitizer.mjs",
    "tests/h3_duration_parser.test.mjs",
    "web/src/components/Footer.tsx",
}
if (
    candidate_scope.get("target", {}).get("baseBranch") != "desarrollo"
    or remediation.get("currentPrChangedPathCount") != 37
    or remediation.get("currentlyRejectedByGuardCount") != 27
    or remediation.get("exactAdditionalAllowlistPathCount") != 29
    or not isinstance(exact_additions, list)
    or len(exact_additions) != 29
    or len(exact_additions) != len(set(exact_additions))
    or set(exact_additions) != expected_exact_additions
):
    raise SystemExit("protected path integration test: candidate remediation manifest differs from the reviewed exact scope")
included_candidate_paths = set(candidate_scope.get("includedPaths", []))
if not set(exact_additions).issubset(included_candidate_paths):
    raise SystemExit("protected path integration test: exact allowlist additions are not all selected in the candidate package")
if not set(exact_additions).issubset(local_paths):
    raise SystemExit("protected path integration test: a reviewed exact candidate path is not allowlisted")
if "web/src/components/Footer.tsx" not in exact_additions:
    raise SystemExit("protected path integration test: responsive footer correction is absent from the exact candidate scope")
if "tests/test_protected_path_scope_guard.sh" not in local_paths:
    raise SystemExit("protected path integration test: the guard regression itself is not allowlisted")
for unreviewed_candidate in (
    ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/unlisted-output.json",
    "tests/h3_duration_parser_extra.test.mjs",
    "web/src/components/FooterExtra.tsx",
):
    if unreviewed_candidate in local_paths or any(
        re.search(pattern, unreviewed_candidate) for pattern in patterns
    ):
        raise SystemExit(
            "protected path integration test: unreviewed candidate sibling is accepted: "
            f"{unreviewed_candidate}"
        )

# D04 is a separate candidate. R20/#503 remains unchanged and is checked above.
d04_scope_path = root / ".context/evidencia/h3req1_d04_candidate_pr_scope_2026-10-25.json"
d04_scope = json.loads(d04_scope_path.read_text(encoding="utf-8"))
d04_expected_paths = {
    ".context/componentes/admin_runtime.md",
    ".context/componentes/database_migrations.md",
    ".context/componentes/pruebas_evidencia.md",
    ".context/componentes/seguridad_tooling.md",
    ".context/evidencia/h3req1_d04_candidate_docs_scope_2026-10-25.json",
    ".context/evidencia/h3req1_d04_candidate_pr_scope_2026-10-25.json",
    ".context/evidencia/h3req1_d04_onboarding_forbidden_2026-10-25.md",
    ".context/indice.md",
    ".context/trazabilidad/registro_fuentes_componentes.json",
    ".context/trazabilidad/registro_fuentes_componentes.md",
    ".github/workflows/security-audit.yml",
    "db/migrations/20261025_h3_admin_members_onboarding_forbidden_status.sql",
    "scripts/security/protected_path_scope_guard.sh",
    "tests/h3_admin_bff_mock_uat.mjs",
    "tests/sql/h3_admin_quota_harness.sql",
    "tests/test_h3_admin_onboarding_denial_contract.py",
    "tests/test_protected_path_scope_guard.sh",
    "tests/test_security_flow.py",
    "web/functions/_lib/admin-bff.ts",
}
d04_included = d04_scope.get("includedPaths")
if not isinstance(d04_included, list) or len(d04_included) != len(set(d04_included)) or set(d04_included) != d04_expected_paths:
    raise SystemExit("protected path integration test: D04 exact candidate path manifest differs from reviewed scope")
d04_excluded = {entry.get("path") for entry in d04_scope.get("excludedPaths", []) if isinstance(entry, dict)}
if d04_excluded != {
    "tests/h3_admin_quota_postgrest.mjs",
    "tests/sql/h3_quota_postgrest_fixture.sql",
}:
    raise SystemExit("protected path integration test: D04 preserved WIP exclusions differ from reviewed scope")
if not d04_expected_paths.issubset(local_paths | {path for path in d04_expected_paths if any(re.search(pattern, path) for pattern in patterns)}):
    raise SystemExit("protected path integration test: D04 exact candidate contains a path outside the guarded allowlist")
for unreviewed_d04 in (
    ".context/evidencia/h3req1_d04_candidate_pr_scope_2026-10-25-extra.json",
    "db/migrations/20261025_h3_admin_members_onboarding_forbidden_status_extra.sql",
    "tests/test_h3_admin_onboarding_denial_contract_extra.py",
):
    if unreviewed_d04 in local_paths or any(re.search(pattern, unreviewed_d04) for pattern in patterns):
        raise SystemExit(
            "protected path integration test: unreviewed D04 sibling is accepted: "
            f"{unreviewed_d04}"
        )

manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
entries = manifest.get("scope", {}).get("entries")
if not isinstance(entries, list):
    raise SystemExit("protected path integration test: manifest has no scope entries")
scope_by_path = {entry["path"]: entry for entry in entries}
ignored_scope_paths = sorted(
    path for path, entry in scope_by_path.items() if entry.get("ignored_by_porcelain") is True
)
package_actions = manifest.get("package_actions", {})
force_add_paths = package_actions.get("force_add_ignored_paths")
if not isinstance(force_add_paths, list) or force_add_paths != ignored_scope_paths:
    raise SystemExit(
        "protected path integration test: ignored selected paths must be listed exactly for force-add"
    )
if not package_actions.get("force_add_reason"):
    raise SystemExit("protected path integration test: force-add selection has no documented reason")
for path in force_add_paths:
    entry = scope_by_path[path]
    if not any(
        selection in {"R8_preserved_selected_evidence", "R14_catalog_reference_closure"}
        for selection in entry.get("selections", [])
    ):
        raise SystemExit(
            "protected path integration test: ignored file lacks an R8 or catalog-closure selection"
        )

scope_changed = [
    entry["path"]
    for entry in entries
    if entry.get("status") in {"modified", "untracked", "deleted"}
]
if len(scope_changed) != len(set(scope_changed)):
    raise SystemExit("protected path integration test: scope contains duplicate paths")
changed = list(scope_changed)
package_artifacts = manifest.get("package_artifacts", {})
changed.extend(
    artifact["path"]
    for artifact in package_artifacts.values()
    if isinstance(artifact, dict) and artifact.get("included") and artifact.get("path")
)
changed = list(dict.fromkeys(changed))
if not changed:
    raise SystemExit("protected path integration test: scope paths are empty")

closure = manifest.get("catalog_reference_closure", {})
catalogs = closure.get("catalogs")
references = closure.get("entries")
if not isinstance(catalogs, list) or len(catalogs) != 13:
    raise SystemExit("protected path integration test: expected 13 historical catalogs")
expected_reference_count = closure.get("reference_count")
if expected_reference_count != 1173 or not isinstance(references, list) or len(references) != 1173:
    raise SystemExit("protected path integration test: expected 1173 direct catalog targets in the successor manifest")
reference_paths = [entry.get("path") for entry in references if isinstance(entry, dict)]
if len(reference_paths) != expected_reference_count or len(reference_paths) != len(set(reference_paths)):
    raise SystemExit("protected path integration test: catalog target paths are missing or duplicated")

# The selected R19 manifest is immutable evidence for PR #501. Validate its
# historical target set and candidate hashes against the integrated tree; the
# successor worktree is checked separately by --compare-candidate.
historical_candidate_commit = "8ac174d81cf6ce23658bff132236a78935ace1ad"
historical_paths = sorted(
    set(reference_paths)
    | {
        catalog["path"]
        for catalog in catalogs
        if isinstance(catalog, dict) and catalog.get("path")
    }
)
historical_result = subprocess.run(
    ["git", "cat-file", "--batch"],
    cwd=root,
    input="".join(f"{historical_candidate_commit}:{path}\n" for path in historical_paths).encode(),
    capture_output=True,
    check=False,
)
if historical_result.returncode != 0:
    raise SystemExit("protected path integration test: historical candidate tree is unavailable")
historical_data = historical_result.stdout
historical_blobs = {}
cursor = 0
for path in historical_paths:
    header_end = historical_data.find(b"\n", cursor)
    if header_end < 0:
        raise SystemExit("protected path integration test: historical candidate response is malformed")
    header = historical_data[cursor:header_end].decode("ascii", errors="replace")
    cursor = header_end + 1
    if header.endswith(" missing"):
        raise SystemExit(f"protected path integration test: historical target is unavailable: {path}")
    parts = header.split()
    if len(parts) != 3 or parts[1] != "blob":
        raise SystemExit(f"protected path integration test: historical target is not a blob: {path}")
    blob_size = int(parts[2])
    blob = historical_data[cursor : cursor + blob_size]
    if len(blob) != blob_size or historical_data[cursor + blob_size : cursor + blob_size + 1] != b"\n":
        raise SystemExit("protected path integration test: historical candidate response is truncated")
    historical_blobs[path] = blob
    cursor += blob_size + 1

for catalog in catalogs:
    catalog_path = catalog.get("path") if isinstance(catalog, dict) else None
    if not catalog_path or catalog_path not in historical_blobs:
        raise SystemExit(f"protected path integration test: catalog is unavailable: {catalog_path}")

actual_reference_paths = set()
for catalog in catalogs:
    catalog_path = catalog["path"]
    markdown = historical_blobs[catalog_path].decode("utf-8")
    links = [match.group(1) for match in re.finditer(r"!?\[[^\]]*\]\(([^)]*)\)", markdown)]
    links.extend(match.group(1).split("|", 1)[0].strip() for match in re.finditer(r"\[\[([^\]]+)\]\]", markdown))
    for raw in links:
        target = raw.strip()
        if target.startswith("<") and ">" in target:
            target = target[1 : target.index(">")]
        target = re.sub(r"\\([()])", r"\1", target)
        if not target or re.match(r"^(?:[a-z][a-z0-9+.-]*:|//)", target, re.IGNORECASE):
            continue
        target = unquote(target)
        file_part = target.split("#", 1)[0].split(None, 1)[0]
        relative = (
            posixpath.normpath(posixpath.join(posixpath.dirname(catalog_path), file_part.lstrip("/")))
            if file_part
            else catalog_path
        )
        if relative == ".." or relative.startswith("../"):
            raise SystemExit(f"protected path integration test: catalog target escapes checkout: {raw}")
        actual_reference_paths.add(relative)
if actual_reference_paths != set(reference_paths):
    missing_from_manifest = sorted(actual_reference_paths - set(reference_paths))
    stale_manifest_entries = sorted(set(reference_paths) - actual_reference_paths)
    raise SystemExit(
        "protected path integration test: catalog target set differs from manifest; "
        f"missing={missing_from_manifest[:8]} stale={stale_manifest_entries[:8]}"
    )

ignored_catalog_targets = {
    reference["path"]
    for reference in references
    if reference.get("availability") == "candidate_change"
    and reference["path"] in set(force_add_paths)
}
for reference in references:
    path = reference["path"]
    if path not in historical_blobs:
        raise SystemExit(f"protected path integration test: referenced target is unavailable: {path}")
    availability = reference.get("availability")
    if availability == "candidate_change":
        expected_hash = reference.get("sha256")
        if not expected_hash or hashlib.sha256(historical_blobs[path]).hexdigest() != expected_hash:
            raise SystemExit(f"protected path integration test: referenced target hash differs: {path}")
        scope_entry = scope_by_path.get(path)
        if path not in changed or not scope_entry or scope_entry.get("status") == "deleted":
            raise SystemExit(f"protected path integration test: candidate target is absent from scope: {path}")
        if scope_entry.get("sha256") != expected_hash:
            raise SystemExit(f"protected path integration test: candidate target pin differs: {path}")
        if scope_entry.get("ignored_by_porcelain") and path not in force_add_paths:
            raise SystemExit(
                f"protected path integration test: ignored catalog target is not force-added: {path}"
            )
    elif availability != "baseline":
        raise SystemExit(f"protected path integration test: invalid target availability: {path}")
    elif reference.get("baseline_tracked") is not True:
        raise SystemExit(f"protected path integration test: baseline target is not tracked: {path}")

if closure.get("reference_count") != len(references):
    raise SystemExit("protected path integration test: catalog reference count does not reconcile")

missing = [
    path
    for path in changed
    if path not in local_paths and not any(re.search(pattern, path) for pattern in patterns)
]
if missing:
    print(
        f"protected path integration failed: {len(missing)} manifest candidate paths are not accepted",
        file=sys.stderr,
    )
    for path in missing:
        print(path, file=sys.stderr)
    raise SystemExit(1)

print(
    "protected-path-manifest-integration=PASS"
    f"|candidate_paths={len(changed)}|catalogs={len(catalogs)}"
    f"|catalog_targets={len(references)}|force_add_ignored={len(force_add_paths)}"
    f"|ignored_catalog_targets={len(ignored_catalog_targets)}"
)
PY

python3 - "$ROOT/scripts/security/protected_path_scope_guard.sh" <<'PY'
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

guard_source = Path(sys.argv[1]).resolve()
# These fixtures exercise ordinary PRs even when CI itself is a promotion PR.
os.environ["GITHUB_BASE_REF"] = "desarrollo"
os.environ["GITHUB_HEAD_REF"] = "feature/regression"
os.environ["GITHUB_EVENT_NAME"] = "pull_request"
os.environ["GITHUB_REF"] = "refs/pull/regression/merge"
paths = (
    ".github/scripts/production_control_preflight.sh",
    "tests/test_fase09_10_pre_main_controls.py",
    ".context/evidencia/h3req1_pro_ledger_snapshot_2026-11-03.json",
    ".context/operaciones/ddl_authorizations/DDL-FG2-PROFILE-ONBOARDING-PRO-20261121.md",
)
h1_paths = (
    ".context/componentes/utilidades_compartidas.md",
    ".context/evidencia/h1req1_fg2_bounded_local_scope_2026-11-09.json",
    ".context/operaciones/plan_cierre_hito1_ca1_only.md",
    ".context/operaciones/plan_remediacion_f10_9_fg2_fg3.md",
    ".context/evidencia/h1req1_fg3_atomic_local_scope_2026-11-15.json",
    "db/migrations/20261115234509_h1_fg3_atomic_public_transition.sql",
    "tests/h1_fg3_atomic_public_transition_pg17.sh",
    "tests/sql/h1_fg3_atomic_public_transition_pg17_assert.sql",
    "tests/sql/h1_fg3_atomic_public_transition_pg17_expand.sql",
    "tests/test_fg3_atomic_transition_contract.py",
    "scripts/core/cleansing_worker.py",
    "scripts/core/enrichment_worker.py",
    "scripts/core/fg2_bounded_run.py",
    "scripts/core/master_orchestrator.py",
    "scripts/core/sync_vector_worker.py",
    "scripts/shared/site_profile_policy.py",
    "scripts/maintenance/seed_site_profiles.py",
    "scripts/shared/db_client.py",
    "tests/test_fg2_bounded_orchestration.py",
    "tests/test_fg2_bounded_run.py",
    "tests/test_fg2_bounded_workers.py",
    "tests/test_fg2_bounded_workflow.py",
    "tests/fg2_full_pipeline_pg17/apply_capture_overlay.py",
    "tests/fg2_full_pipeline_pg17/apply_marketing_capture_overlay.py",
    "tests/fg2_full_pipeline_pg17/capture_sitemap_window_state.py",
    "tests/test_fg2_marketing_capture_overlay.py",
)

def git(repo, *args):
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    ).stdout.strip()

def create_candidate(root, label, target, baseline_override=None):
    repo = root / label
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "user.name", "Protected path regression")
    git(repo, "config", "user.email", "protected-path@example.invalid")
    guard = repo / "scripts/security/protected_path_scope_guard.sh"
    guard.parent.mkdir(parents=True)
    shutil.copyfile(guard_source, guard)
    guard.chmod(0o755)
    changed_file = repo / target
    changed_file.parent.mkdir(parents=True, exist_ok=True)
    changed_file.write_text("baseline\n", encoding="utf-8")
    git(repo, "add", "scripts/security/protected_path_scope_guard.sh", target)
    git(repo, "commit", "-qm", "baseline")
    baseline = git(repo, "rev-parse", "HEAD")
    changed_file.write_text("candidate\n", encoding="utf-8")
    git(repo, "add", target)
    git(repo, "commit", "-qm", "candidate change")
    runner_temp = repo / "runner-temp"
    runner_temp.mkdir()
    env = os.environ.copy()
    env.update({"PROTECTED_BASELINE_SHA": baseline_override or baseline, "RUNNER_TEMP": str(runner_temp)})
    result = subprocess.run(
        ["bash", str(guard), "--compare-candidate"], cwd=repo, env=env,
        text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    return result

def create_combined_candidate(root, label="combined-five-path-candidate", extra_paths=None):
    repo = root / label
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "user.name", "Protected path regression")
    git(repo, "config", "user.email", "protected-path@example.invalid")
    combined_paths = {
        ".github/scripts/production_control_preflight.sh",
        "tests/test_fase09_10_pre_main_controls.py",
        ".context/componentes/infra_release.md",
        "scripts/security/protected_path_scope_guard.sh",
        "tests/test_protected_path_scope_guard.sh",
    }
    combined_paths.update(extra_paths or set())
    guard_relative = "scripts/security/protected_path_scope_guard.sh"
    guard = repo / guard_relative
    guard.parent.mkdir(parents=True)
    guard.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    for path in combined_paths - {guard_relative}:
        file_path = repo / path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text("baseline\n", encoding="utf-8")
    git(repo, "add", "--all")
    git(repo, "commit", "-qm", "synthetic five-path baseline")
    baseline = git(repo, "rev-parse", "HEAD")
    shutil.copyfile(guard_source, guard)
    guard.chmod(0o755)
    for path in combined_paths - {guard_relative}:
        (repo / path).write_text("candidate\n", encoding="utf-8")
    git(repo, "add", "--all")
    git(repo, "commit", "-qm", "synthetic five-path candidate")
    changed = set(git(repo, "diff", "--name-only", f"{baseline}..HEAD").splitlines())
    if changed != combined_paths:
        raise SystemExit("protected path candidate regression: synthetic package path set drifted")
    runner_temp = repo / "runner-temp"
    runner_temp.mkdir()
    env = os.environ.copy()
    env.update({"PROTECTED_BASELINE_SHA": baseline, "RUNNER_TEMP": str(runner_temp)})
    result = subprocess.run(
        ["bash", str(guard), "--compare-candidate"], cwd=repo, env=env,
        text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    return result

with tempfile.TemporaryDirectory(prefix="protected-path-candidate-") as temp:
    root = Path(temp)
    for index, path in enumerate(paths):
        result = create_candidate(root, f"allowed-{index}", path)
        if result.returncode != 0 or "protected H3 candidate paths are allowlisted" not in result.stdout:
            raise SystemExit(f"protected path candidate regression: exact path was not detected and admitted: {path}")

    for index, path in enumerate(h1_paths):
        result = create_candidate(root, f"allowed-h1-{index}", path)
        if result.returncode != 0 or "protected H3 candidate paths are allowlisted" not in result.stdout:
            raise SystemExit(f"protected path candidate regression: exact H1 path was not admitted: {path}")

    result = create_candidate(root, "unreviewed-capture-overlay", "tests/fg2_full_pipeline_pg17/apply_unreviewed_capture_overlay.py")
    if result.returncode == 0:
        raise SystemExit("protected path candidate regression: an unreviewed capture-overlay sibling was admitted")

    result = create_candidate(root, "fg2-shared-utils", "scripts/shared/utils.py")
    if result.returncode != 0 or "protected H3 candidate paths are allowlisted" not in result.stdout:
        raise SystemExit("protected path candidate regression: exact FG2 shared utility path was not admitted")

    result = create_candidate(root, "fg2-h2-pipeline-contract", "tests/test_h2_pipeline_contract.py")
    if result.returncode != 0 or "protected H3 candidate paths are allowlisted" not in result.stdout:
        raise SystemExit("protected path candidate regression: exact FG2 H2 contract test was not admitted")

    modality_ddl_auth_path = ".context/operaciones/ddl_authorizations/DDL-FG2-MODALITY-PRO-20261126.md"
    result = create_candidate(root, "fg2-modality-ddl-auth", modality_ddl_auth_path)
    if result.returncode != 0 or "protected H3 candidate paths are allowlisted" not in result.stdout:
        raise SystemExit("protected path candidate regression: exact FG2 modality DDL path was not admitted")

    proposed_jit_auth_paths = (
        ".context/operaciones/ddl_authorizations/DDL-H2-CURRENT-OBSERVATION-PRO-20261211.md",
        ".context/operaciones/ddl_authorizations/DDL-FG2-SITEMAP-CONTINUATION-PRO-20261211.md",
    )
    for index, path in enumerate(proposed_jit_auth_paths):
        result = create_candidate(root, f"proposed-jit-auth-{index}", path)
        if result.returncode != 0 or "protected H3 candidate paths are allowlisted" not in result.stdout:
            raise SystemExit(f"protected path candidate regression: exact proposed JIT path was not admitted: {path}")

    result = create_candidate(root, "fg2-h2-pipeline-contract-neighbor", "tests/test_h2_pipeline_contract_extra.py")
    if result.returncode == 0 or "candidate path omitted" not in result.stderr + result.stdout:
        raise SystemExit("protected path candidate regression: neighboring FG2 H2 contract test was admitted")

    result = create_candidate(root, "fg2-shared-utils-neighbor", "scripts/shared/utils_extra.py")
    if result.returncode == 0 or "candidate path omitted" not in result.stderr + result.stdout:
        raise SystemExit("protected path candidate regression: neighboring FG2 shared utility path was admitted")

    result = create_combined_candidate(root)
    if result.returncode != 0 or "protected H3 candidate paths are allowlisted" not in result.stdout:
        raise SystemExit("protected path candidate regression: exact five-path candidate was not admitted")

    fg2_added_paths = {
        ".context/operaciones/ddl_authorizations/DDL-H2-CURRENT-OBSERVATION-PRO-20261211.md",
        ".context/operaciones/ddl_authorizations/DDL-FG2-SITEMAP-CONTINUATION-PRO-20261211.md",
        ".context/componentes/pipeline.md",
        ".context/backend.md",
        ".context/changelog.md",
        ".context/componentes/admin_portal.md",
        ".context/componentes/admin_runtime.md",
        ".context/componentes/pruebas_evidencia.md",
        ".context/evidencia/fg2_field_use_review_2026-12-01.md",
        ".context/frontend.md",
        ".context/indice.md",
        ".context/operacion.md",
        "tests/fg2_full_pipeline_pg17/prepare_utec_identity_lot.py",
        "tests/fg2_full_pipeline_pg17/seed_utec_snapshot.py",
        "tests/fg2_full_pipeline_pg17/utec_real_identity_recovery.inc.sh",
        "tests/fg2_full_pipeline_pg17/build_fg2_291_responses.py",
        "tests/fg2_full_pipeline_pg17/fg2_291_lineage.py",
        "tests/fg2_full_pipeline_pg17/fg2_291_scheduled_replay.inc.sh",
        "tests/fg2_full_pipeline_pg17/real_schedule_readiness.py",
        "tests/fg2_full_pipeline_pg17/run_current_snapshot_readiness.sh",
        "tests/fg2_full_pipeline_pg17/run_current_snapshot_selector.sh",
        "tests/fg2_full_pipeline_pg17/seed_current_snapshot.py",
        "tests/fg2_full_pipeline_pg17/seed_fg2_291_snapshot.py",
        "tests/fg2_full_pipeline_pg17/verify_current_snapshot_schema.py",
        "tests/fg2_full_pipeline_pg17/verify_current_snapshot_selector.py",
        "tests/fg2_full_pipeline_pg17/verify_current_snapshot_staging_identity.py",
        "tests/fg2_full_pipeline_pg17/verify_current_snapshot_staging_postflight.py",
        "tests/fg2_full_pipeline_pg17/capture_current_rotation_state.py",
        "tests/fg2_full_pipeline_pg17/build_current_snapshot_responses.py",
        "tests/fg2_full_pipeline_pg17/offline_current_snapshot_rehearsal.inc.sh",
        "tests/fg2_full_pipeline_pg17/verify_fg2_291_admin.py",
        "tests/fg2_full_pipeline_pg17/verify_fg2_291_manifest.py",
        "tests/fg2_full_pipeline_pg17/verify_real_schedule_readiness.py",
        "tests/fg2_full_pipeline_pg17/freeze_real_service_effects.py",
        "tests/fg2_full_pipeline_pg17/prepare_local_processing_repair.py",
        "tests/fg2_full_pipeline_pg17/real_service_rehearsal.inc.sh",
        "tests/fg2_full_pipeline_pg17/run_cloudflare_fallback_probe.py",
        "tests/fg2_full_pipeline_pg17/schedule_variable_rehearsal.inc.sh",
        "tests/fg2_full_pipeline_pg17/summarize_offline_cohort_completion.py",
        "tests/fg2_full_pipeline_pg17/summarize_real_manifest.py",
        "tests/fg2_full_pipeline_pg17/verify_real_effect_ledger.py",
        "tests/fg2_full_pipeline_pg17/verify_schedule_effect_gate_offline.py",
        "tests/fg2_full_pipeline_pg17/verify_schedule_process_evidence.py",
        "tests/fg2_local_auth_adapter/verify_private_bindings.py",
        "tests/sql/h3req1_pipeline_postgrest_pg17_setup_r1.sql",
        "tests/test_fg2_real_manifest_summary.py",
        "tests/test_fg2_second_pass_effect_cap.py",
        "scripts/core/sync_vector_worker.py",
        "tests/fg2_local_auth_adapter/fg2_real_external_policy.py",
    "scripts/shared/openai_capacity.py",
    "tests/fg2_full_pipeline_pg17/fg2_stored_response_replay.py",
    "tests/fg2_full_pipeline_pg17/verify_rehearsal_phase_budget.py",
        "tests/fg2_full_pipeline_pg17/assert_scheduled_alias_postflight.sql",
        "tests/fg2_full_pipeline_pg17/assert_scheduled_alias_continuation_postflight.sql",
        "tests/fg2_full_pipeline_pg17/assert_scheduled_alias_counts.sql",
        "tests/fg2_full_pipeline_pg17/build_scheduled_alias_decision.py",
        "tests/fg2_full_pipeline_pg17/responses_scheduled_alias.json",
        "tests/fg2_full_pipeline_pg17/responses_scheduled_alias_no_decision.json",
        "tests/fg2_full_pipeline_pg17/seed_scheduled_alias_decision.sql",
        "tests/fg2_full_pipeline_pg17/verify_scheduled_alias_admin.py",
        "tests/fg2_full_pipeline_pg17/verify_scheduled_alias_manifest.py",
        "tests/fg2_full_pipeline_pg17/verify_scheduled_alias_second_window_admin.py",
        "tests/fg2_full_pipeline_pg17/verify_scheduled_alias_second_window_manifest.py",
        "tests/fg2_full_pipeline_pg17/verify_scheduled_alias_transition_state.py",
    "tests/fg2_local_auth_adapter/fg2_openai_capacity.py",
    "tests/test_fg2_offline_replay_runner_contract.py",
    "tests/test_fg2_openai_capacity.py",
    "tests/test_fg2_stored_response_replay.py",

        "tests/fg2_local_auth_adapter/sitecustomize.py",
        "tests/test_fg2_291_admin_verifier.py",
        "tests/test_fg2_current_snapshot_schema.py",
        "tests/test_fg2_current_snapshot_seed.py",
        "tests/test_fg2_real_external_policy.py",
        "tests/test_fg2_real_schedule_readiness.py",
        "tests/test_fg2_current_snapshot_responses.py",
        "tests/fg2_full_pipeline_pg17/audit_offline_budget_continuation.py",
        "tests/fg2_full_pipeline_pg17/config_only_natural_schedule.inc.sh",
        "tests/fg2_full_pipeline_pg17/responses_config_only_natural_schedule.json",
        "tests/fg2_full_pipeline_pg17/validate_offline_captured_response_map.py",
        "tests/fg2_full_pipeline_pg17/verify_config_only_natural_schedule_admin.py",
        "tests/fg2_full_pipeline_pg17/verify_config_only_natural_schedule_manifest.py",
        "tests/fg2_full_pipeline_pg17/write_offline_incomplete_checkpoint.py",
        "evidence-preflight/schedule-variable-matrix.json",
        "config/fg2_scheduled_alias_decisions.json",
    }
    result = create_combined_candidate(root, "fg2-expanded-local-candidate", fg2_added_paths)
    if result.returncode != 0 or "protected H3 candidate paths are allowlisted" not in result.stdout:
        raise SystemExit("protected path candidate regression: exact expanded FG2 package was not admitted")

    neighbor = "tests/test_fase09_10_pre_main_controls_extra.py"
    result = create_candidate(root, "neighbor", neighbor)
    if result.returncode == 0 or "candidate path omitted" not in result.stderr + result.stdout:
        raise SystemExit("protected path candidate regression: neighboring test path was not rejected")
    ledger_neighbor = ".context/evidencia/h3req1_pro_ledger_snapshot_2026-11-03_extra.json"
    result = create_candidate(root, "ledger-neighbor", ledger_neighbor)
    if result.returncode == 0 or "candidate path omitted" not in result.stderr + result.stdout:
        raise SystemExit("protected path candidate regression: neighboring ledger snapshot path was not rejected")
    ca1_plan_neighbor = ".context/operaciones/plan_cierre_hito1_ca1_only_extra.md"
    result = create_candidate(root, "ca1-plan-neighbor", ca1_plan_neighbor)
    if result.returncode == 0 or "candidate path omitted" not in result.stderr + result.stdout:
        raise SystemExit("protected path candidate regression: neighboring CA1 plan was not rejected")
    fg2_neighbor = "scripts/core/fg2_bounded_run_extra.py"
    result = create_candidate(root, "fg2-neighbor", fg2_neighbor)
    if result.returncode == 0 or "candidate path omitted" not in result.stderr + result.stdout:
        raise SystemExit("protected path candidate regression: neighboring FG2 path was not rejected")
    for index, neighbor in enumerate((
        "tests/fg2_local_auth_adapter/fg2_real_external_policy_extra.py",
        "tests/fg2_full_pipeline_pg17/run_current_snapshot_selector_extra.sh",
        "tests/fg2_full_pipeline_pg17/offline_current_snapshot_rehearsal_extra.inc.sh",
        "tests/fg2_full_pipeline_pg17/build_current_snapshot_responses_extra.py",
        "tests/fg2_full_pipeline_pg17/build_scheduled_alias_decision_extra.py",
        "tests/fg2_full_pipeline_pg17/verify_scheduled_alias_manifest_extra.py",
        "config/fg2_scheduled_alias_decisions_extra.json",
        "tests/test_fg2_real_external_policy_extra.py",
    )):
        result = create_candidate(root, f"fg2-schedule-neighbor-{index}", neighbor)
        if result.returncode == 0 or "candidate path omitted" not in result.stderr + result.stdout:
            raise SystemExit(f"protected path candidate regression: neighboring FG2 schedule path was admitted: {neighbor}")
    fg2_ddl_neighbors = (
        ".context/operaciones/ddl_authorizations/DDL-FG2-PROFILE-ONBOARDING-PRO-20261122.md",
        ".context/operaciones/ddl_authorizations/DDL-FG2-PROFILE-ONBOARDING-PRO-20261121.md.bak",
        ".context/operaciones/ddl_authorizations/DDL-FG2-OTHER-PRO-20261121.md",
        ".context/operaciones/ddl_authorizations/other.md",
    )
    for index, neighbor in enumerate(fg2_ddl_neighbors):
        result = create_candidate(root, f"fg2-ddl-neighbor-{index}", neighbor)
        if result.returncode == 0 or "candidate path omitted" not in result.stderr + result.stdout:
            raise SystemExit(
                f"protected path candidate regression: neighboring FG2 DDL path was not rejected: {neighbor}"
            )
    fg2_modality_ddl_neighbors = (
        ".context/operaciones/ddl_authorizations/DDL-FG2-MODALITY-PRO-20261126-extra.md",
        ".context/operaciones/ddl_authorizations/DDL-FG2-MODALITY-PRO-20261127.md",
        ".context/operaciones/ddl_authorizations/DDL-FG2-MODALITY-PRO-20261126.md.bak",
    )
    for index, neighbor in enumerate(fg2_modality_ddl_neighbors):
        result = create_candidate(root, f"fg2-modality-ddl-neighbor-{index}", neighbor)
        if result.returncode == 0 or "candidate path omitted" not in result.stderr + result.stdout:
            raise SystemExit(
                f"protected path candidate regression: neighboring FG2 modality DDL path was not rejected: {neighbor}"
            )
    proposed_jit_neighbors = (
        ".context/operaciones/ddl_authorizations/DDL-H2-CURRENT-OBSERVATION-PRO-20261211-extra.md",
        ".context/operaciones/ddl_authorizations/DDL-H2-CURRENT-OBSERVATION-PRO-20261212.md",
        ".context/operaciones/ddl_authorizations/DDL-FG2-SITEMAP-CONTINUATION-PRO-20261211-extra.md",
        ".context/operaciones/ddl_authorizations/DDL-FG2-SITEMAP-CONTINUATION-PRO-20261212.md",
    )
    for index, neighbor in enumerate(proposed_jit_neighbors):
        result = create_candidate(root, f"proposed-jit-neighbor-{index}", neighbor)
        if result.returncode == 0 or "candidate path omitted" not in result.stderr + result.stdout:
            raise SystemExit(f"protected path candidate regression: neighboring proposed JIT path was admitted: {neighbor}")
    fg1_exact_paths = ('.context/evidencia/fg1_integral_matrix_executed_2026-12-02.csv', '.context/evidencia/fg1_inventory_minimum_pro_snapshot_2026-12-02.json', 'scripts/core/discovery_institutions.py', 'tests/fg1_discovery_pg17/ambiguous_commit_source.json', 'tests/fg1_discovery_pg17/concurrent_source.json', 'tests/fg1_discovery_pg17/extra_sources.json', 'tests/fg1_discovery_pg17/fixture_schema.sql', 'tests/fg1_discovery_pg17/one_source.json', 'tests/fg1_discovery_pg17/partial_sources.json', 'tests/fg1_discovery_pg17/run.sh', 'tests/fg1_discovery_pg17/seed_pro_snapshot.sql', 'tests/fg1_discovery_pg17/seed_selector_cases.sql', 'tests/fg1_discovery_pg17/sitecustomize.py', 'tests/test_fg1_discovery_integrity.py')
    for index, path in enumerate(fg1_exact_paths):
        result = create_candidate(root, f"fg1-exact-{index}", path)
        if result.returncode != 0 or "protected H3 candidate paths are allowlisted" not in result.stdout:
            raise SystemExit(f"protected path candidate regression: exact FG1 path was not admitted: {path}")
        target = Path(path)
        for suffix in ("-extra", "-other"):
            neighbor = str(target.with_name(target.stem + suffix + target.suffix))
            result = create_candidate(root, f"fg1-neighbor-{index}-{suffix[1:]}", neighbor)
            if result.returncode == 0 or "candidate path omitted" not in result.stderr + result.stdout:
                raise SystemExit(f"protected path candidate regression: FG1 neighbor was not rejected: {neighbor}")
    fg1_package_paths = set(fg1_exact_paths) | {
        ".context/componentes/datos_pipeline.md", ".context/componentes/infra_release.md",
        ".context/componentes/pipeline.md", ".context/trazabilidad/registro_fuentes_componentes.json",
        ".context/trazabilidad/registro_fuentes_componentes.md", "scripts/shared/db_client.py",
        "tasks/todo-fg1.md", "tests/test_supabase_credentials_contract.py",
        "scripts/security/protected_path_scope_guard.sh", "tests/test_protected_path_scope_guard.sh",
    }
    result = create_combined_candidate(root, "fg1-full-package", fg1_package_paths)
    if result.returncode != 0 or "protected H3 candidate paths are allowlisted" not in result.stdout:
        raise SystemExit("protected path candidate regression: complete FG1 PR package was not admitted")

    result = create_candidate(root, "invalid-scope", h1_paths[0], baseline_override="not-a-git-sha")
    if result.returncode == 0:
        raise SystemExit("protected path candidate regression: invalid baseline scope did not fail closed")

print("protected-writer-path-candidate-regressions=PASS|preflight=detected_and_admitted|writer_test=detected_and_admitted|ledger_snapshot=detected_and_admitted|FG2_DDL_exact_path=admitted|FG2_DDL_neighbors=4_rejected|FG2_MODALITY_DDL_exact=admitted|FG2_MODALITY_DDL_neighbors=3_rejected|H2_current_observation_JIT_exact=admitted|FG2_sitemap_continuation_JIT_exact=admitted|proposed_JIT_neighbors=4_rejected|H1_exact_paths=26|FG2_full_exact_paths=154|FG2_H2_contract_exact=admitted|FG2_H2_contract_neighbor=rejected|FG2_neighbors=rejected|combined_five_path_candidate=admitted|expanded_FG2_package=admitted|schedule_path_neighbors=6_rejected|test_neighbor=rejected|ledger_neighbor=rejected|CA1_plan_neighbor=rejected|FG2_neighbor=rejected|invalid_scope=fail_closed|preflight_neighbor=exact_matcher_rejected|temporary_commits_only=1")
PY

printf '%s\n' 'protected-path-scope-regressions=PASS|ordinary=3|newline=1|controls=1|malformed=3|unmanifested_h3=2'

python3 - "$ROOT/.context/evidencia/h3req1_public_admin_corrections_2026-10-26/candidate-pr-scope-2026-10-26.json" \
  "$ROOT/.context/evidencia/h3req1_public_admin_corrections_2026-10-26/candidate-scope-manifest-2026-10-26.json" \
  "$ROOT/scripts/security/protected_path_scope_guard.sh" "$ROOT/.github/workflows/security-audit.yml" \
  "$ROOT/.context/evidencia/h1req1_fg2_bounded_local_scope_2026-11-09.json" "$ROOT" <<'PY'
import json
import os
import hashlib
import re
import subprocess
import sys
import tempfile
from pathlib import Path

scope_path, manifest_path, guard_path, workflow_path, h1_manifest_path, root = map(Path, sys.argv[1:])
scope = json.loads(scope_path.read_text(encoding="utf-8"))
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
guard = guard_path.read_text(encoding="utf-8")
workflow = workflow_path.read_text(encoding="utf-8")
h1_manifest = json.loads(h1_manifest_path.read_text(encoding="utf-8"))

h1_required_scope = {
    ".github/workflows/security-audit.yml",
    "scripts/core/fg2_bounded_run.py",
    "scripts/security/protected_path_scope_guard.sh",
    "tests/test_fg2_bounded_orchestration.py",
    "tests/test_fg2_bounded_run.py",
    "tests/test_fg2_bounded_workers.py",
    "tests/test_fg2_bounded_workflow.py",
    "tests/test_protected_path_scope_guard.sh",
    "tests/test_security_flow.py",
}
h1_scope_paths = {
    entry["path"] for entry in h1_manifest.get("scope", {}).get("entries", [])
    if isinstance(entry, dict) and entry.get("status") != "deleted" and isinstance(entry.get("path"), str)
}
if (
    h1_manifest.get("manifest_id") != "h1req1-fg2-bounded-local-scope-2026-11-09"
    or h1_manifest.get("schema_version") != 1
    or h1_manifest.get("manifest_role") != "local candidate-aware documentation integrity scope; not a PR exact-path manifest and not execution authority"
    or not h1_required_scope.issubset(h1_scope_paths)
):
    raise SystemExit("H1 selector regression: versioned H1 manifest contract or adjustment scope changed")
if (
    "H1_MANIFEST: .context/evidencia/h1req1_fg2_bounded_local_scope_2026-11-09.json" not in workflow
    or '"h1req1-fg2-bounded-local-scope-2026-11-09"' not in workflow
    or "const isH1Manifest = (value, path)" not in workflow
):
    raise SystemExit("H1 selector regression: workflow does not consume the exact versioned H1 manifest")

expected_paths = {
    ".github/workflows/security-audit.yml",
    "scripts/security/protected_path_scope_guard.sh",
    "tests/test_protected_path_scope_guard.sh",
    "scripts/maintenance/h3req1_documentation_integrity.mjs",
    "tests/h3_duration_parser.test.mjs",
    "tests/h3_local_uat.mjs",
    "web/src/app/HomeContent.tsx",
    "web/src/app/admin/page.tsx",
    "web/src/components/AdminCourseQueue.tsx",
    "web/src/lib/supabase.ts",
    "tests/admin_header_responsive.test.mjs",
    "tests/admin_queue_request_guard.test.mjs",
    "web/src/lib/admin-queue-request-guard.mjs",
    ".context/componentes/web_publico.md",
    ".context/componentes/admin_portal.md",
    ".context/componentes/pruebas_evidencia.md",
    ".context/indice.md",
    ".context/trazabilidad/registro_fuentes_componentes.json",
    ".context/trazabilidad/registro_fuentes_componentes.md",
    ".context/evidencia/h3req1_public_admin_corrections_2026-10-26/candidate-pr-scope-2026-10-26.json",
    ".context/evidencia/h3req1_public_admin_corrections_2026-10-26/candidate-scope-manifest-2026-10-26.json",
    ".context/evidencia/h3req1_public_admin_corrections_2026-10-26/candidate-pr-body-2026-10-26.md",
}
expected_additions = {
    "tests/admin_header_responsive.test.mjs",
    "tests/admin_queue_request_guard.test.mjs",
    "web/src/lib/admin-queue-request-guard.mjs",
    ".context/evidencia/h3req1_public_admin_corrections_2026-10-26/candidate-pr-scope-2026-10-26.json",
    ".context/evidencia/h3req1_public_admin_corrections_2026-10-26/candidate-scope-manifest-2026-10-26.json",
    ".context/evidencia/h3req1_public_admin_corrections_2026-10-26/candidate-pr-body-2026-10-26.md",
}
included = scope.get("includedPaths")
remediation = scope.get("protectedPathRemediation", {})
if (
    scope.get("target", {}).get("baseBranch") != "desarrollo"
    or not isinstance(included, list)
    or len(included) != 22
    or len(included) != len(set(included))
    or set(included) != expected_paths
    or remediation.get("currentPrChangedPathCount") != 22
    or remediation.get("currentlyRejectedByGuardCount") != 6
    or remediation.get("exactAdditionalAllowlistPathCount") != 6
    or set(remediation.get("exactAdditionalAllowedH3LocalPaths", [])) != expected_additions
):
    raise SystemExit("R21 scope regression: exact 22-path package or six-path guard delta changed")

local_match = re.search(r"<<'H3_LOCAL_PATHS'\s*\n(?P<body>.*?)\n\s*H3_LOCAL_PATHS", guard, re.DOTALL)
if not local_match:
    raise SystemExit("R21 scope regression: exact local allowlist missing")
local_paths = {line.strip() for line in local_match.group("body").splitlines() if line.strip()}
if not expected_additions.issubset(local_paths):
    raise SystemExit("R21 scope regression: an exact path is missing from the reviewed local allowlist")

manifest_paths = {
    entry["path"] for entry in manifest.get("scope", {}).get("entries", [])
    if isinstance(entry, dict) and entry.get("status") != "deleted" and isinstance(entry.get("path"), str)
}
manifest_paths.update(
    artifact["path"] for artifact in manifest.get("package_artifacts", {}).values()
    if isinstance(artifact, dict) and artifact.get("included") is True and isinstance(artifact.get("path"), str)
)
if manifest.get("manifest_id") != "R21-public-admin-corrections-2026-10-26":
    raise SystemExit("R21 scope regression: manifest identity changed")
if manifest.get("successor_of", {}).get("manifest") != ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/candidate-scope-manifest.json":
    raise SystemExit("R21 scope regression: R20 predecessor is not preserved")
historical_r20 = json.loads((root / ".context/evidencia/h3req1_public_projection_local_uat_2026-10-24/candidate-scope-manifest.json").read_text(encoding="utf-8"))
historical_r19_path = ".context/evidencia/h3req1_pr_scope_manifest_2026-10-19_r19_pwi_r3_reconciled.json"
if (
    historical_r20.get("successor_of", {}).get("manifest") != historical_r19_path
    or not (root / historical_r19_path).is_file()
):
    raise SystemExit("R21 scope regression: historical R19/R20 manifest chain is not preserved")
if not expected_paths.issubset(manifest_paths):
    raise SystemExit("R21 scope regression: PR paths are not selected by the candidate-aware manifest")
documentation_job = workflow.split("  documentation-integrity:", 1)[1].split("\n  python-check:", 1)[0]
if (
    "candidate-scope-manifest-2026-10-26.json" not in workflow
    or "h3req1_d04_candidate_docs_scope_2026-10-25.json" not in workflow
    or "fetch-depth: 0" not in documentation_job
    or "# h3req1-manifest-selector:start" not in documentation_job
    or "# h3req1-manifest-selector:end" not in documentation_job
):
    raise SystemExit("R21 scope regression: workflow must retain the trusted history and expose the tested manifest selector")
for test_path in ("admin_header_responsive.test.mjs", "admin_queue_request_guard.test.mjs"):
    if f"node ../tests/{test_path}" not in workflow:
        raise SystemExit(f"R21 scope regression: workflow omits {test_path}")

registry = json.loads((root / ".context/trazabilidad/registro_fuentes_componentes.json").read_text(encoding="utf-8"))
candidate_only = {path for group in registry["groups"] for path in group.get("candidate_only_paths", [])}
selected_candidate_only = manifest_paths & candidate_only & expected_paths
# The historical R21 scope still includes the two active docs below, but the
# current source registry no longer classifies them as candidate-only paths.
expected_candidate_only = {
    "scripts/security/protected_path_scope_guard.sh",
    "tests/admin_header_responsive.test.mjs",
    "tests/admin_queue_request_guard.test.mjs",
    "tests/h3_duration_parser.test.mjs",
    "tests/test_protected_path_scope_guard.sh",
    "web/src/lib/admin-queue-request-guard.mjs",
}
if selected_candidate_only != expected_candidate_only:
    missing = sorted(expected_candidate_only - selected_candidate_only)
    unexpected = sorted(selected_candidate_only - expected_candidate_only)
    raise SystemExit(
        "R21 scope regression: candidate-only paths differ from the exact current registry; "
        f"missing={missing} unexpected={unexpected}"
    )

excluded = set(scope.get("excludedPaths", []))
for forbidden in (
    "db/migrations/20261025_h3_admin_members_onboarding_forbidden_status.sql",
    "tests/sql/h3_quota_postgrest_fixture.sql",
    ".context/evidencia/h3req1_editorial_fixtures_2026-10-26/seed_d07_d11_free.sql",
    "web/functions/_lib/admin-bff.ts",
):
    if forbidden in included or forbidden not in excluded:
        raise SystemExit(f"R21 scope regression: unrelated fixture/Admin WIP inclusion or exclusion drift: {forbidden}")

print("protected-path-R21-manifest-integration=PASS|candidate_paths=22|exact_additions=6|selected_candidate_only_paths=6|R20_preserved=1")

selector_lines = documentation_job.splitlines()
selector_start = selector_lines.index("          # h3req1-manifest-selector:start")
selector_end = selector_lines.index("          # h3req1-manifest-selector:end")
selector_script = "\n".join(
    line[10:] if line.startswith("          ") else line
    for line in selector_lines[selector_start + 1:selector_end]
)
if not selector_script.strip():
    raise SystemExit("R21 scope regression: tested selector block is empty")

def git(repo, *args):
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    ).stdout.strip()

def write_manifest(repo, relative, manifest_id, manifest_role="candidate-aware documentation integrity selection",
                   schema_version=None, entries=None):
    path = repo / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    value = {
        "manifest_id": manifest_id,
        "manifest_role": manifest_role,
        "scope": {"entries": entries or []},
        "package_artifacts": {},
    }
    if schema_version is not None:
        value["schema_version"] = schema_version
    path.write_text(json.dumps(value), encoding="utf-8")

def write_h1_required_files(repo):
    for relative in h1_required_scope:
        path = repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"fixture for {relative}\n", encoding="utf-8")

def create_repo(root, name, include_r21=True):
    repo = root / name
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "user.name", "Manifest selector regression")
    git(repo, "config", "user.email", "selector-regression@example.invalid")
    if include_r21:
        write_manifest(repo, ".context/evidencia/r21.json", "R21")
        write_manifest(repo, ".context/evidencia/r20.json", "R20")
        write_manifest(repo, ".context/evidencia/r19.json", "R19")
    write_manifest(repo, ".context/evidencia/d04.json", "D04")
    (repo / "README.md").write_text("baseline\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "baseline")
    return repo, git(repo, "rev-parse", "HEAD")

def commit(repo, message):
    git(repo, "add", ".")
    git(repo, "commit", "-qm", message)

def run_selector(repo, base_sha, r21_path, d04_path, h1_manifest=".context/evidencia/h1req1_fg2_bounded_local_scope_2026-11-09.json",
                 promotion=False, postmerge=False, production=False, production_push=False):
    output = repo / "github-output.txt"
    output.unlink(missing_ok=True)
    env = os.environ.copy()
    env.update({
        "PROTECTED_BASELINE_SHA": base_sha,
        "R21_MANIFEST": r21_path,
        "D04_MANIFEST": d04_path,
        "H1_MANIFEST": h1_manifest,
        "GITHUB_OUTPUT": str(output),
        "GITHUB_BASE_REF": "main" if production else ("certificacion" if promotion else "desarrollo"),
        "GITHUB_HEAD_REF": "certificacion" if production else ("desarrollo" if promotion else "feature/test"),
        "GITHUB_EVENT_NAME": "push" if postmerge or production_push else "pull_request",
        "GITHUB_REF": "refs/heads/main" if production_push else ("refs/heads/certificacion" if postmerge else "refs/pull/test/merge"),
    })
    result = subprocess.run(
        ["bash", "-e", "-c", selector_script], cwd=repo, env=env,
        text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    selected = None
    if output.exists():
        for line in output.read_text(encoding="utf-8").splitlines():
            if line.startswith("path="):
                selected = line.removeprefix("path=")
    return result, selected

with tempfile.TemporaryDirectory(prefix="h3req1-manifest-selector-") as temp_dir:
    temp_root = Path(temp_dir)
    r21_path = ".context/evidencia/r21.json"
    d04_path = ".context/evidencia/d04.json"
    h1_path = ".context/evidencia/h1req1_fg2_bounded_local_scope_2026-11-09.json"
    h1_id = "h1req1-fg2-bounded-local-scope-2026-11-09"
    h1_role = "local candidate-aware documentation integrity scope; not a PR exact-path manifest and not execution authority"

    repo, base = create_repo(temp_root, "successor")
    write_manifest(repo, ".context/evidencia/candidate-scope-manifest-r22.json", "R22")
    commit(repo, "add successor manifest")
    result, selected = run_selector(repo, base, r21_path, d04_path)
    if result.returncode != 0 or selected != ".context/evidencia/candidate-scope-manifest-r22.json":
        raise SystemExit(
            "R21 selector regression: successor manifest was not preferred over persistent R21; "
            f"returncode={result.returncode} selected={selected!r} "
            f"stdout={result.stdout!r} stderr={result.stderr!r}"
        )

    repo, base = create_repo(temp_root, "d04")
    write_manifest(repo, d04_path, "D04-successor")
    commit(repo, "update D04 candidate manifest")
    result, selected = run_selector(repo, base, r21_path, d04_path)
    if result.returncode != 0 or selected != d04_path:
        raise SystemExit("R21 selector regression: changed D04 candidate manifest was not selected")

    repo, base = create_repo(temp_root, "h1-pull-request")
    write_h1_required_files(repo)
    write_manifest(repo, h1_path, h1_id, h1_role, schema_version=1,
                   entries=[{"path": path, "status": "included"} for path in sorted(h1_required_scope)])
    commit(repo, "add versioned H1 documentation scope")
    result, selected = run_selector(repo, base, r21_path, d04_path, h1_manifest=h1_path)
    if result.returncode != 0 or selected != h1_path:
        raise SystemExit(f"H1 selector regression: pull_request to desarrollo did not select H1 automatically: {result.stderr}")

    repo, base = create_repo(temp_root, "h1-invalid-contract")
    write_manifest(repo, h1_path, h1_id, h1_role, schema_version=2,
                   entries=[{"path": path, "status": "included"} for path in sorted(h1_required_scope)])
    commit(repo, "invalid H1 schema must fail closed")
    result, selected = run_selector(repo, base, r21_path, d04_path, h1_manifest=h1_path)
    if result.returncode == 0 or selected is not None:
        raise SystemExit("H1 selector regression: invalid schema did not fail closed")

    repo, base = create_repo(temp_root, "h1-empty-scope")
    write_manifest(repo, h1_path, h1_id, h1_role, schema_version=1, entries=[])
    commit(repo, "empty H1 scope must fail closed")
    result, selected = run_selector(repo, base, r21_path, d04_path, h1_manifest=h1_path)
    if result.returncode == 0 or selected is not None:
        raise SystemExit("H1 selector regression: empty scope fell back to a historical manifest")

    repo, base = create_repo(temp_root, "h1-incomplete-scope")
    write_manifest(repo, h1_path, h1_id, h1_role, schema_version=1,
                   entries=[{"path": "README.md", "status": "included"}])
    commit(repo, "incomplete H1 scope must fail closed")
    result, selected = run_selector(repo, base, r21_path, d04_path, h1_manifest=h1_path)
    if result.returncode == 0 or selected is not None:
        raise SystemExit("H1 selector regression: incomplete scope fell back to a historical manifest")

    repo, base = create_repo(temp_root, "h1-omitted-candidate-source")
    omitted_source = "scripts/core/fg2_bounded_run.py"
    write_manifest(repo, h1_path, h1_id, h1_role, schema_version=1,
                   entries=[
                       {"path": path, "status": "included"}
                       for path in sorted(h1_required_scope - {omitted_source})
                   ])
    commit(repo, "candidate-only FG2 source omission must fail closed")
    result, selected = run_selector(repo, base, r21_path, d04_path, h1_manifest=h1_path)
    if result.returncode == 0 or selected is not None:
        raise SystemExit("H1 selector regression: omitted candidate-only FG2 source was accepted")

    repo, base = create_repo(temp_root, "h1-invalid-json")
    (repo / h1_path).write_text("{invalid H1 JSON", encoding="utf-8")
    commit(repo, "invalid H1 JSON must fail closed")
    result, selected = run_selector(repo, base, r21_path, d04_path, h1_manifest=h1_path)
    if result.returncode == 0 or selected is not None:
        raise SystemExit("H1 selector regression: invalid H1 JSON fell back to a historical manifest")

    repo, base = create_repo(temp_root, "h1-promotion")
    write_h1_required_files(repo)
    write_manifest(repo, h1_path, h1_id, h1_role, schema_version=1,
                   entries=[{"path": path, "status": "included"} for path in sorted(h1_required_scope)])
    (repo / "README.md").write_text("H1 package promotion input\n", encoding="utf-8")
    commit(repo, "add H1 scope and promotion input")
    result, selected = run_selector(repo, base, r21_path, d04_path, h1_manifest=h1_path, promotion=True)
    if result.returncode != 0 or selected != ".git/h3req1-promotion-documentation.json":
        raise SystemExit(f"H1 selector regression: promotion route did not generate full union: {result.stderr}")
    h1_promotion = json.loads((repo / selected).read_text(encoding="utf-8"))
    h1_promotion_paths = {entry["path"] for entry in h1_promotion["scope"]["entries"]}
    if (
        h1_promotion["packages"] != [{"path": h1_path, "sha256": hashlib.sha256((repo / h1_path).read_bytes()).hexdigest()}]
        or not {h1_path, "README.md"}.issubset(h1_promotion_paths)
    ):
        raise SystemExit("H1 selector regression: promotion union omitted package or changed-diff input")

    repo, base = create_repo(temp_root, "h1-invalid-prscope-promotion")
    invalid_h1 = {
        "schema_version": 1,
        "manifest_id": h1_id,
        "manifest_role": h1_role,
        "scope": {"entries": []},
        "package_artifacts": {},
        "schemaVersion": 1,
        "baseSha": "a" * 40,
        "includedPaths": ["README.md"],
        "purpose": "must not bypass the H1 promotion contract",
    }
    invalid_h1_path = repo / h1_path
    invalid_h1_path.parent.mkdir(parents=True, exist_ok=True)
    invalid_h1_path.write_text(json.dumps(invalid_h1), encoding="utf-8")
    commit(repo, "invalid H1 must not be skipped as a PR-scope manifest during promotion")
    result, selected = run_selector(repo, base, r21_path, d04_path, h1_manifest=h1_path, promotion=True)
    if result.returncode == 0 or selected is not None:
        raise SystemExit("H1 selector regression: invalid H1 PR-scope-shaped manifest was skipped during promotion")

    repo, base = create_repo(temp_root, "fallback")
    (repo / "README.md").write_text("ordinary code change\n", encoding="utf-8")
    commit(repo, "ordinary change")
    result, selected = run_selector(repo, base, r21_path, d04_path)
    if result.returncode != 0 or selected != r21_path:
        raise SystemExit("R21 selector regression: R21 fallback changed when no candidate manifest changed")

    repo, base = create_repo(temp_root, "d04-fallback", include_r21=False)
    (repo / "README.md").write_text("ordinary change\n", encoding="utf-8")
    commit(repo, "ordinary change")
    result, selected = run_selector(repo, base, r21_path, d04_path)
    if result.returncode != 0 or selected != d04_path:
        raise SystemExit("R21 selector regression: D04 fallback was not preserved without R21")

    repo, base = create_repo(temp_root, "ambiguous")
    write_manifest(repo, ".context/evidencia/r22.json", "R22")
    write_manifest(repo, d04_path, "D04-successor")
    commit(repo, "change two candidate manifests")
    result, selected = run_selector(repo, base, r21_path, d04_path)
    if result.returncode == 0 or selected is not None:
        raise SystemExit("R21 selector regression: ambiguous candidate manifests did not fail closed")

    # The same packages have a deterministic full union only on the promotion route.
    (repo / "feature.txt").write_text("must be selected\n", encoding="utf-8")
    (repo / ".context/evidencia/candidate-pr-scope.json").write_text(json.dumps({
        "schemaVersion": 1, "baseSha": base, "purpose": "PR paths, not doc scope",
        "includedPaths": ["feature.txt"],
    }), encoding="utf-8")
    (repo / ".context/evidencia/historical.json").write_text("{invalid historical artifact", encoding="utf-8")
    commit(repo, "promotion includes independent PR scope and ordinary paths")
    result, selected = run_selector(repo, base, r21_path, d04_path, promotion=True)
    if result.returncode != 0 or selected != ".git/h3req1-promotion-documentation.json":
        raise SystemExit(f"promotion selector regression: full union failed: {result.stderr}")
    aggregate = json.loads((repo / selected).read_text(encoding="utf-8"))
    aggregate_paths = {entry["path"] for entry in aggregate["scope"]["entries"]}
    if (aggregate["baseline_sha"] != base or aggregate["head_sha"] != git(repo, "rev-parse", "HEAD")
        or {p["path"] for p in aggregate["packages"]} != {".context/evidencia/r22.json", d04_path}
        or not {"feature.txt", ".context/evidencia/candidate-pr-scope.json", d04_path}.issubset(aggregate_paths)):
        raise SystemExit("promotion selector regression: package union or full diff coverage was lost")
    for package in aggregate["packages"]:
        if package["sha256"] != hashlib.sha256((repo / package["path"]).read_bytes()).hexdigest():
            raise SystemExit("promotion selector regression: package digest mismatch")
    result, selected = run_selector(repo, base, r21_path, d04_path, postmerge=True)
    if result.returncode != 0 or selected != ".git/h3req1-promotion-documentation.json":
        raise SystemExit("promotion selector regression: post-merge Certification push lost the union")
    result, selected = run_selector(repo, base, r21_path, d04_path, production=True)
    if result.returncode != 0 or selected != ".git/h3req1-promotion-documentation.json":
        raise SystemExit(f"production selector regression: Certification-to-main PR lost the union: {result.stderr}")
    result, selected = run_selector(repo, base, r21_path, d04_path, production_push=True)
    if result.returncode != 0 or selected != ".git/h3req1-promotion-documentation.json":
        raise SystemExit(f"production selector regression: post-merge main push lost the union: {result.stderr}")

    repo, base = create_repo(temp_root, "promotion-missing-input")
    write_manifest(repo, ".context/evidencia/r22.json", "R22")
    candidate = repo / ".context/evidencia/r22.json"
    value = json.loads(candidate.read_text(encoding="utf-8"))
    value["scope"]["entries"] = [{"path": "absent-input.txt", "status": "included"}]
    candidate.write_text(json.dumps(value), encoding="utf-8")
    commit(repo, "promotion must not drop missing selected inputs")
    result, selected = run_selector(repo, base, r21_path, d04_path, promotion=True)
    if result.returncode == 0 or selected is not None:
        raise SystemExit("promotion selector regression: missing input did not fail closed")

    repo, base = create_repo(temp_root, "promotion-invalid-pr-scope")
    (repo / ".context/evidencia/candidate-pr-scope.json").write_text(json.dumps({
        "schemaVersion": 1, "purpose": "malformed", "includedPaths": [],
    }), encoding="utf-8")
    commit(repo, "malformed PR scope is not an exemption")
    result, selected = run_selector(repo, base, r21_path, d04_path, promotion=True)
    if result.returncode == 0 or selected is not None:
        raise SystemExit("promotion selector regression: invalid PR scope did not fail closed")

    repo, base = create_repo(temp_root, "promotion-corrupt-role-manifest")
    (repo / r21_path).write_text("{invalid", encoding="utf-8")
    commit(repo, "corruption cannot hide a baseline role manifest")
    result, selected = run_selector(repo, base, r21_path, d04_path, promotion=True)
    if result.returncode == 0 or selected is not None:
        raise SystemExit("promotion selector regression: corrupted baseline role manifest was ignored")

    repo, base = create_repo(temp_root, "deleted-successor")
    (repo / r21_path).unlink()
    commit(repo, "delete persistent R21 manifest")
    result, selected = run_selector(repo, base, r21_path, d04_path)
    if result.returncode == 0 or selected is not None:
        raise SystemExit("R21 selector regression: deleting a historical candidate manifest did not fail closed")

    repo, base = create_repo(temp_root, "renamed-successor")
    renamed = repo / ".context/archive/r21.json"
    renamed.parent.mkdir(parents=True, exist_ok=True)
    (repo / r21_path).rename(renamed)
    commit(repo, "move persistent candidate manifest out of evidence")
    result, selected = run_selector(repo, base, r21_path, d04_path)
    if result.returncode == 0 or selected is not None:
        raise SystemExit("R21 selector regression: moving a historical candidate manifest out of evidence did not fail closed")

    repo, base = create_repo(temp_root, "invalid")
    invalid = repo / ".context/evidencia/candidate-scope-manifest-r22.json"
    invalid.write_text("{invalid json", encoding="utf-8")
    commit(repo, "add invalid successor manifest")
    result, selected = run_selector(repo, base, r21_path, d04_path)
    if result.returncode == 0 or selected is not None:
        raise SystemExit("R21 selector regression: invalid candidate manifest did not fail closed")

    repo, base = create_repo(temp_root, "invalid-structure")
    invalid = repo / ".context/evidencia/candidate-scope-manifest-r22.json"
    invalid.write_text(json.dumps({
        "manifest_id": "R22",
        "manifest_role": "candidate-aware documentation integrity selection",
        "scope": {"entries": "not-an-array"},
        "package_artifacts": {},
    }), encoding="utf-8")
    commit(repo, "add malformed successor manifest")
    result, selected = run_selector(repo, base, r21_path, d04_path)
    if result.returncode == 0 or selected is not None:
        raise SystemExit("R21 selector regression: structurally invalid candidate did not fail closed")

    repo, base = create_repo(temp_root, "wrong-role")
    wrong_role = repo / ".context/evidencia/candidate-scope-manifest-r22.json"
    wrong_role.write_text(json.dumps({
        "manifest_id": "R22",
        "manifest_role": "unrelated documentation manifest",
        "scope": {"entries": []},
        "package_artifacts": {},
    }), encoding="utf-8")
    commit(repo, "add candidate manifest with unexpected role")
    result, selected = run_selector(repo, base, r21_path, d04_path)
    if result.returncode == 0 or selected is not None:
        raise SystemExit("R21 selector regression: candidate manifest with unexpected role fell back instead of failing closed")

    for label, control in (("lf", "\n"), ("cr", "\r"), ("tab", "\t")):
        repo, base = create_repo(temp_root, f"control-{label}")
        malformed_path = f".context/evidencia/candidate-scope-manifest{control}-r22.json"
        write_manifest(repo, malformed_path, f"R22-{label}")
        commit(repo, f"add candidate path containing {label}")
        result, selected = run_selector(repo, base, r21_path, d04_path)
        if result.returncode == 0 or selected is not None or (repo / "github-output.txt").exists():
            raise SystemExit(f"R21 selector regression: {label.upper()} in candidate path did not fail before writing output")

    repo, base = create_repo(temp_root, "no-baseline")
    env = os.environ.copy()
    output = repo / "github-output.txt"
    env.update({"PROTECTED_BASELINE_SHA": "", "R21_MANIFEST": r21_path,
                "D04_MANIFEST": d04_path, "GITHUB_OUTPUT": str(output)})
    result = subprocess.run(
        ["bash", "-e", "-c", selector_script], cwd=repo, env=env,
        text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    if result.returncode == 0 or output.exists():
        raise SystemExit("R21 selector regression: missing trusted baseline did not fail closed")

    # Exercise the real pin validator using disposable Git trees, without changing project refs.
    repo, base = create_repo(temp_root, "promotion-path-pins")
    (repo / "README.md").write_text("reviewed accumulated content\n", encoding="utf-8")
    (repo / "unlisted-neighbor.txt").write_text("must not be admitted\n", encoding="utf-8")
    commit(repo, "reviewed source fixture")
    source = git(repo, "rev-parse", "HEAD")
    pin_path = repo / "promotion-path-pins.json"
    pin_value = {
        "schema_version": 1, "baseline_sha": base, "source_sha": source,
        "entries": [{"path": "README.md", "baseline_blob": git(repo, "rev-parse", f"{base}:README.md"),
                     "source_blob": git(repo, "rev-parse", f"{source}:README.md")}],
    }
    def run_pins(actual_base=base, value=None):
        pin_path.write_text(json.dumps(value if value is not None else pin_value), encoding="utf-8")
        return subprocess.run(
            ["bash", "-c", 'source "$1"; shift; protected_path_promotion_scope "$@"',
             "pin-test", str(guard_path), str(pin_path), actual_base, base, source],
            cwd=repo, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
    result = run_pins()
    if result.returncode != 0 or result.stdout.strip() != "README.md":
        raise SystemExit(f"promotion pin regression: exact source not admitted or neighbor leaked: {result.stderr}")
    result = run_pins(actual_base=source)
    if result.returncode == 0 or result.stdout:
        raise SystemExit("promotion pin regression: wrong baseline did not fail without output")
    corrupt = json.loads(json.dumps(pin_value))
    corrupt["entries"][0]["source_blob"] = "0" * 40
    result = run_pins(value=corrupt)
    if result.returncode == 0 or result.stdout:
        raise SystemExit("promotion pin regression: forged blob did not fail without output")
    duplicate = json.loads(json.dumps(pin_value))
    duplicate["entries"].append(duplicate["entries"][0])
    result = run_pins(value=duplicate)
    if result.returncode == 0 or result.stdout:
        raise SystemExit("promotion pin regression: duplicate pin did not fail without output")
    (repo / "README.md").write_text("unreviewed successor drift\n", encoding="utf-8")
    commit(repo, "drift pinned source")
    result = run_pins()
    if result.returncode == 0 or result.stdout:
        raise SystemExit("promotion pin regression: changed pinned content did not fail without output")

    # Exercise both real promotion callers. Frozen pins are consumed only at their
    # approved baseline; a later baseline gets no historical extra paths.
    caller_specs = (
        ("certification", ".context/evidencia/h3req1_certification_promotion_path_scope_2026-10-28.json",
         '   if [[ "$base" == "03515dee69fc42b10808d1c67cc4e00ebacd0c40"'),
        ("main", ".context/evidencia/h3req1_main_promotion_path_scope_2026-10-31.json",
         '   if [[ "$base" == "70d0f4fee885be0f6780e5d14f466b2a6c897961"'),
    )

    def exercise_caller(label, pin_path_relative, marker, base_ref, head_ref, branch_ref,
                        expected_baseline, expected_source):
        caller_block = guard.split(marker, 1)[1].split("   filter_remaining()", 1)[0]
        caller_block = marker + caller_block
        repo, pinned_base = create_repo(temp_root, f"{label}-promotion-caller")
        (repo / "README.md").write_text("reviewed source fixture\n", encoding="utf-8")
        commit(repo, "pinned source fixture")
        pinned_source = git(repo, "rev-parse", "HEAD")
        manifest_path = repo / pin_path_relative
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        pin_value = {
            "schema_version": 1, "baseline_sha": pinned_base, "source_sha": pinned_source,
            "entries": [{"path": "README.md", "baseline_blob": git(repo, "rev-parse", f"{pinned_base}:README.md"),
                         "source_blob": git(repo, "rev-parse", f"{pinned_source}:README.md")}],
        }
        # The caller receives the same exact baseline/source constants as CI.
        caller_block = caller_block.replace(expected_baseline, pinned_base)
        caller_block = caller_block.replace(expected_source, pinned_source)
        manifest_path.write_text(json.dumps(pin_value), encoding="utf-8")
        commit(repo, "add exact promotion pins")

        def run_caller(actual_base=pinned_base, event="pull_request", head=head_ref,
                       ref=branch_ref, value=None):
            manifest_path.write_text(json.dumps(pin_value if value is None else value), encoding="utf-8")
            env = os.environ.copy()
            env.update({"GITHUB_BASE_REF": base_ref if event == "pull_request" else "",
                        "GITHUB_HEAD_REF": head if event == "pull_request" else "",
                        "GITHUB_EVENT_NAME": event, "GITHUB_REF": ref})
            script = 'set -eu; source "$1"; base="$2"; allowed_h3_local="";\n' + caller_block
            script += '\nprintf "%s" "$allowed_h3_local"'
            return subprocess.run(["bash", "-c", script, f"{label}-pin-test", str(guard_path), actual_base],
                                  cwd=repo, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        for event in ("pull_request", "push"):
            result = run_caller(event=event)
            if result.returncode != 0 or result.stdout.strip() != "README.md":
                raise SystemExit(f"{label} caller regression: exact {event} pins failed: {result.stderr}")
        later_baseline = git(repo, "rev-parse", "HEAD")
        result = run_caller(actual_base=later_baseline)
        if result.returncode != 0 or result.stdout:
            raise SystemExit(f"{label} caller regression: later baseline consumed frozen pins")
        forged = json.loads(json.dumps(pin_value))
        forged["source_sha"] = pinned_base
        result = run_caller(value=forged)
        if result.returncode == 0 or result.stdout:
            raise SystemExit(f"{label} caller regression: source drift was not rejected")
        (repo / "README.md").write_text("unreviewed pinned-content drift\n", encoding="utf-8")
        commit(repo, "drift pinned content")
        result = run_caller()
        if result.returncode == 0 or result.stdout:
            raise SystemExit(f"{label} caller regression: pinned content drift was not rejected")

    for label, pin_path, marker in caller_specs:
        if label == "certification":
            exercise_caller(label, pin_path, marker, "certificacion", "desarrollo", "refs/heads/certificacion",
                            "03515dee69fc42b10808d1c67cc4e00ebacd0c40", "2d3ed36b02ecb4056a2a7508be5c8f66c7cb3734")
        else:
            exercise_caller(label, pin_path, marker, "main", "certificacion", "refs/heads/main",
                            "70d0f4fee885be0f6780e5d14f466b2a6c897961", "6d73b51bc687d9156f65f5c437bedb0f4f2c617c")

print("promotion-callers=PASS|certification_PR_push=1|main_PR_push=1|later_baseline_skips_pins=2|source_drift=fail_closed|content_drift=fail_closed")
print("candidate-manifest-selector-regressions=PASS|successor=1|D04_changed=1|H1_pull_request_development=selected|H1_empty_scope=fail_closed|H1_incomplete_scope=fail_closed|H1_omitted_candidate_source=fail_closed|H1_invalid_prshape_promotion=fail_closed|H1_invalid_schema=fail_closed|H1_invalid_json=fail_closed|H1_promotion_union=complete|R21_fallback=1|D04_fallback=1|ambiguous=fail_closed|deleted_manifest=fail_closed|renamed_manifest=fail_closed|invalid_json=fail_closed|invalid_structure=fail_closed|wrong_role=fail_closed|LF_CR_TAB=fail_closed_before_output|baseline_missing=fail_closed")
print("promotion-manifest-selector=PASS|development_to_certification=1|certification_to_main=1|postmerge_certification=1|postmerge_main=1|full_diff_and_package_union=1|exact_digests=1|missing_input=fail_closed|invalid_pr_scope=fail_closed|ordinary_PR_ambiguity=fail_closed")
print("promotion-path-pins=PASS|exact_tree=1|neighbor_not_selected=1|wrong_baseline=fail_closed|forged_blob=fail_closed|duplicate=fail_closed|content_drift=fail_closed")
PY

python3 - "$ROOT/.github/workflows/db-sync-to-pro.yml" "$ROOT/scripts/maintenance/pro_h3_migration_manifest.py" \
  "$ROOT/scripts/security/protected_path_scope_guard.sh" <<'PY'
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

workflow_path, manifest_module_path, guard_source = map(Path, sys.argv[1:])
workflow_text = workflow_path.read_text(encoding="utf-8")
module_text = manifest_module_path.read_text(encoding="utf-8")
auth_path = ".context/operaciones/ddl_authorizations/DDL-FG2-PROFILE-ONBOARDING-PRO-20261121.md"
auth_id = "DDL-FG2-PROFILE-ONBOARDING-PRO-20261121"
migration_sha_match = re.search(
    r"FG2_PROFILE_ONBOARDING_MIGRATION_SHA256\s*=\s*\(\s*\"([0-9a-f]{64})\"",
    module_text,
)
if not migration_sha_match:
    raise SystemExit("FG2 DDL workflow regression: migration digest pin is unavailable")
migration_sha = migration_sha_match.group(1)

step_marker = "      - name: Verify explicit DDL authorization\n"
if workflow_text.count(step_marker) != 1:
    raise SystemExit("FG2 DDL workflow regression: expected exactly one authorization step")
step_start = workflow_text.index(step_marker)
run_marker = "        run: |\n"
run_start = workflow_text.find(run_marker, step_start)
if run_start < 0:
    raise SystemExit("FG2 DDL workflow regression: authorization step has no shell body")
step_header = workflow_text[step_start:run_start]
if (
    "if: inputs.operation == 'apply'" not in step_header
    or "DDL_AUTHORIZATION_ID: ${{ inputs.ddl_authorization_id }}" not in step_header
    or "CANDIDATE_SHA: ${{ needs.detect-db-changes.outputs.candidate_sha }}" not in step_header
    or "MIGRATION_MANIFEST: ${{ inputs.migration_manifest }}" not in step_header
    or "PAYLOAD_SHA: ${{ inputs.payload_sha }}" not in step_header
):
    raise SystemExit("FG2 DDL workflow regression: apply-only authorization inputs changed")
body_start = run_start + len(run_marker)
body_lines = []
for line in workflow_text[body_start:].splitlines():
    if line and not line.startswith("          "):
        break
    body_lines.append(line[10:] if line.startswith("          ") else "")
workflow_script = "\n".join(body_lines).rstrip() + "\n"
if "Production DDL authorization governance boundary passed" not in workflow_script:
    raise SystemExit("FG2 DDL workflow regression: extracted the wrong workflow body")

def git(repo, *args, check=True):
    result = subprocess.run(
        ["git", *args], cwd=repo, text=True, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, check=False,
    )
    if check and result.returncode:
        raise RuntimeError(f"synthetic git fixture failed: {args[0]}")
    return result

def commit(repo, message):
    git(repo, "add", "--all")
    git(repo, "commit", "-qm", message)
    return git(repo, "rev-parse", "HEAD").stdout.strip()

def digest_non_auth_delta(repo, base, payload):
    raw = subprocess.check_output(
        ["git", "diff", "--name-status", "-z", "--find-renames", "--find-copies", base, payload, "--"],
        cwd=repo,
    )
    fields = raw.split(b"\0")
    records = []
    i = 0
    while i < len(fields) and fields[i]:
        status = fields[i].decode("ascii")
        i += 1
        if status.startswith(("R", "C")):
            i += 1
        path = fields[i].decode("utf-8", "surrogateescape")
        i += 1
        meta = subprocess.check_output(["git", "ls-tree", payload, "--", path], cwd=repo, text=True).strip()
        mode, kind, blob = meta.split(None, 3)[:3]
        if kind != "blob":
            raise RuntimeError("synthetic fixture expected a blob")
        contents = subprocess.check_output(["git", "cat-file", "blob", blob], cwd=repo)
        records.append({"mode": mode, "path": path, "sha256": hashlib.sha256(contents).hexdigest(), "status": status})
    return "sha256:" + hashlib.sha256(
        json.dumps(records, separators=(",", ":"), sort_keys=True).encode("utf-8")
    ).hexdigest()

def authorization_text(base, payload, non_auth_digest, *, status="APPROVED_FOR_PRODUCTION_DDL",
                       bound_payload=None, bound_migration=None, bound_digest=None):
    return "\n".join((
        f"Status: {status}",
        "Authorized manifest: fg2-profile-onboarding",
        f"Authorized payload SHA: {bound_payload or payload}",
        f"Authorized FG2 migration SHA256: sha256:{bound_migration or migration_sha}",
        "Backup/PITR gate: BACKUP_PITR_RUNTIME_GATE_REQUIRED",
        "Pro apply gate: APPLY_REQUIRES_WORKFLOW_DISPATCH_PRODUCTION_ENVIRONMENT_APPROVAL_AND_RUNTIME_BACKUP_PITR",
        f"Authorized base SHA: {base}",
        f"Authorized non-auth digest SHA256: {bound_digest or non_auth_digest}",
        "Synthetic private-body sentinel: FIXTURE_SENTINEL_DO_NOT_ECHO_8ea9121f",
        "",
    ))

def make_fixture(root, name, *, squash=False, later_non_auth=False, auth_changes=None):
    repo = root / name
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "user.name", "Synthetic DDL authorization test")
    git(repo, "config", "user.email", "ddl-auth-fixture@example.invalid")
    (repo / "scripts/maintenance").mkdir(parents=True)
    shutil.copyfile(manifest_module_path, repo / "scripts/maintenance/pro_h3_migration_manifest.py")
    fixture = repo / "fixture.txt"
    fixture.write_text("baseline\n", encoding="utf-8")
    base = commit(repo, "synthetic authorization base")

    if squash:
        git(repo, "checkout", "--orphan", "synthetic-squash")
        git(repo, "rm", "-rf", "--ignore-unmatch", ".")
        (repo / "scripts/maintenance").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(manifest_module_path, repo / "scripts/maintenance/pro_h3_migration_manifest.py")
        fixture.write_text("squashed payload\n", encoding="utf-8")
        payload = commit(repo, "synthetic squash payload")
    else:
        fixture.write_text("approved payload\n", encoding="utf-8")
        payload = commit(repo, "synthetic FG2 payload")

    non_auth_digest = digest_non_auth_delta(repo, base, payload) if not squash else "sha256:" + "0" * 64
    branch = f"auth-{name}"
    git(repo, "checkout", "-qb", branch)
    if later_non_auth:
        (repo / "unreviewed.txt").write_text("late non-auth change\n", encoding="utf-8")
    auth_file = repo / auth_path
    auth_file.parent.mkdir(parents=True, exist_ok=True)
    text = authorization_text(base, payload, non_auth_digest)
    if auth_changes:
        text = auth_changes(text)
    auth_file.write_text(text, encoding="utf-8")
    auth_commit = commit(repo, "synthetic authorization file commit")
    git(repo, "checkout", payload)
    merge = git(repo, "merge", "--no-ff", "-m", "synthetic protected authorization merge", branch, check=False)
    if merge.returncode:
        raise RuntimeError("synthetic protected merge failed")
    candidate = git(repo, "rev-parse", "HEAD").stdout.strip()
    return repo, base, payload, auth_commit, candidate

def run_workflow(repo, candidate, payload, *, ddl_id=auth_id):
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": os.environ.get("HOME", "/tmp"),
        "DDL_AUTHORIZATION_ID": ddl_id,
        "CANDIDATE_SHA": candidate,
        "MIGRATION_MANIFEST": "fg2-profile-onboarding",
        "PAYLOAD_SHA": payload,
        "H2_EXPECTED_ELIGIBLE_COUNT": "",
        "H2_EXPECTED_COHORT_DIGEST": "",
    }
    return subprocess.run(
        ["bash", "-e", "-c", workflow_script], cwd=repo, env=env,
        text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )

def run_scope_guard(root, name, changed_path):
    repo = root / name
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "user.name", "Synthetic scope guard test")
    git(repo, "config", "user.email", "scope-fixture@example.invalid")
    guard = repo / "scripts/security/protected_path_scope_guard.sh"
    guard.parent.mkdir(parents=True)
    shutil.copyfile(guard_source, guard)
    guard.chmod(0o755)
    path = repo / changed_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("synthetic path only; no authorization status\n", encoding="utf-8")
    git(repo, "add", "--all")
    git(repo, "commit", "-qm", "scope baseline")
    baseline = git(repo, "rev-parse", "HEAD").stdout.strip()
    path.write_text("synthetic candidate content\n", encoding="utf-8")
    git(repo, "add", changed_path)
    git(repo, "commit", "-qm", "scope candidate")
    runner_temp = repo / "runner-temp"
    runner_temp.mkdir()
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": os.environ.get("HOME", "/tmp"),
        "PROTECTED_BASELINE_SHA": baseline,
        "RUNNER_TEMP": str(runner_temp),
        "GITHUB_EVENT_NAME": "pull_request",
        "GITHUB_BASE_REF": "desarrollo",
        "GITHUB_HEAD_REF": "fixture",
        "GITHUB_REF": "refs/pull/1/merge",
    }
    return subprocess.run(
        ["bash", str(guard), "--compare-candidate"], cwd=repo, env=env,
        text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )

with tempfile.TemporaryDirectory(prefix="fg2-ddl-workflow-contract-") as temp:
    root = Path(temp)
    scope_pass = run_scope_guard(root, "scope-exact", auth_path)
    if scope_pass.returncode or "protected H3 candidate paths are allowlisted" not in scope_pass.stdout:
        raise SystemExit("FG2 DDL workflow regression: exact auth path did not pass the real scope guard")
    scope_neighbor = ".context/operaciones/ddl_authorizations/DDL-FG2-PROFILE-ONBOARDING-PRO-20261122.md"
    scope_fail = run_scope_guard(root, "scope-neighbor", scope_neighbor)
    if scope_fail.returncode == 0 or "candidate path omitted" not in scope_fail.stdout + scope_fail.stderr:
        raise SystemExit("FG2 DDL workflow regression: neighboring auth path was not rejected by the real scope guard")
    if scope_neighbor in scope_fail.stdout + scope_fail.stderr:
        raise SystemExit("FG2 DDL workflow regression: rejected path was echoed by the real scope guard")

    repo, base, payload, auth_commit, candidate = make_fixture(root, "valid-merge")
    parents = git(repo, "rev-list", "--parents", "-n", "1", candidate).stdout.split()
    changed_after_payload = git(repo, "diff", "--name-only", payload, candidate).stdout.splitlines()
    if len(parents) != 3 or payload not in parents[1:] or auth_commit not in parents[1:]:
        raise SystemExit("FG2 DDL workflow regression: merge fixture does not preserve P/A ancestry")
    if changed_after_payload != [auth_path]:
        raise SystemExit("FG2 DDL workflow regression: protected merge changed more than auth_file")
    result = run_workflow(repo, candidate, payload)
    if result.returncode or "Production DDL authorization governance boundary passed" not in result.stdout:
        raise SystemExit("FG2 DDL workflow regression: synthetic approved P/A merge did not pass")
    if "FIXTURE_SENTINEL_DO_NOT_ECHO_8ea9121f" in result.stdout + result.stderr:
        raise SystemExit("FG2 DDL workflow regression: authorization body was printed")
    for case, options in (
        ("wrong-status", {"auth_changes": lambda value: value.replace("Status: APPROVED_FOR_PRODUCTION_DDL", "Status: DRAFT_NOT_AUTHORIZED")}),
        ("wrong-payload", {"auth_changes": lambda value: value.replace("Authorized payload SHA: ", "Authorized payload SHA: ffffffffffffffffffffffffffffffffffffffff # ")}),
        ("wrong-migration", {"auth_changes": lambda value: value.replace(f"sha256:{migration_sha}", "sha256:" + "0" * 64)}),
        ("wrong-digest", {"auth_changes": lambda value: re.sub(
            r"Authorized non-auth digest SHA256: sha256:[0-9a-f]{64}",
            "Authorized non-auth digest SHA256: sha256:" + "0" * 64,
            value,
        )}),
        ("late-non-auth", {"later_non_auth": True}),
    ):
        case_repo, _, case_payload, _, case_candidate = make_fixture(root, case, **options)
        case_result = run_workflow(case_repo, case_candidate, case_payload)
        if case_result.returncode == 0 or "Production DDL authorization governance boundary passed" in case_result.stdout:
            raise SystemExit(f"FG2 DDL workflow regression: invalid case was accepted: {case}")
        if "FIXTURE_SENTINEL_DO_NOT_ECHO_8ea9121f" in case_result.stdout + case_result.stderr:
            raise SystemExit(f"FG2 DDL workflow regression: authorization body leaked for {case}")
    neighbor_repo, _, neighbor_payload, _, neighbor_candidate = make_fixture(root, "neighbor-id")
    neighbor_result = run_workflow(
        neighbor_repo,
        neighbor_candidate,
        neighbor_payload,
        ddl_id="DDL-FG2-PROFILE-ONBOARDING-PRO-20261122",
    )
    if neighbor_result.returncode == 0:
        raise SystemExit("FG2 DDL workflow regression: neighboring authorization ID was accepted")
    invalid_id_result = run_workflow(
        neighbor_repo,
        neighbor_candidate,
        neighbor_payload,
        ddl_id="DDL-FG2-PROFILE-ONBOARDING-PRO-20261121/../other",
    )
    if invalid_id_result.returncode == 0:
        raise SystemExit("FG2 DDL workflow regression: malformed authorization ID was accepted")
    squash_repo, _, squash_payload, _, squash_candidate = make_fixture(root, "squash", squash=True)
    squash_result = run_workflow(squash_repo, squash_candidate, squash_payload)
    if squash_result.returncode == 0:
        raise SystemExit("FG2 DDL workflow regression: squash history without authorized ancestry was accepted")

print("FG2-DDL-workflow-contract=PASS|actual_yaml_step=1|synthetic_approved_record=temporary_only|P_A_merge_ancestry=preserved|auth_file_only=1|wrong_status_payload_migration_digest=4_rejected|neighbor_and_malformed_ID=2_rejected|post_payload_non_auth_drift=1_rejected|squash_ancestry=1_rejected|body_sentinel_not_echoed=1|real_approval=none|Pro=untouched")
PY
