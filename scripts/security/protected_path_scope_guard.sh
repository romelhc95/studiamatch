#!/usr/bin/env bash
# Convert Git's NUL-delimited path list to safe line records for the allowlist.

protected_path_scope_capture() {
  local paths_file=$1 candidate=''

  if [[ ! -f "$paths_file" || ! -r "$paths_file" ]]; then
    printf '%s\n' '::error::protected path list is missing or unreadable' >&2
    return 2
  fi

  while :; do
    candidate=''
    if IFS= read -r -d '' candidate; then
      if [[ -z "$candidate" ]]; then
        printf '%s\n' '::error::protected path list contains an empty record' >&2
        return 2
      fi
      if [[ "$candidate" == *$'\n'* || "$candidate" == *$'\r'* || "$candidate" == *$'\t'* ]]; then
        printf '%s\n' '::error::protected path list contains an unsupported control character' >&2
        return 2
      fi
      printf '%s\n' "$candidate"
    else
      if [[ -z "$candidate" ]]; then
        break
      fi
      printf '%s\n' '::error::protected path list is malformed' >&2
      return 2
    fi
  done <"$paths_file"
}

# Validate additional promotion paths against immutable, separately pinned Git trees.
protected_path_promotion_scope() {
  python3 - "$@" <<'PY'
import json
import re
import subprocess
import sys

manifest_path, actual_base, expected_base, expected_source = sys.argv[1:]

def fail():
    print("::error::promotion path pins are invalid or have drifted", file=sys.stderr)
    raise SystemExit(1)

def git(*args):
    return subprocess.check_output(["git", *args], stderr=subprocess.DEVNULL)

def tree(sha):
    result = {}
    for record in git("ls-tree", "-r", "-z", sha).split(b"\0"):
        if record:
            metadata, path = record.split(b"\t", 1)
            result[path.decode("utf-8")] = tuple(part.decode("ascii") for part in metadata.split())
    return result

try:
    value = json.load(open(manifest_path, encoding="utf-8"))
    if (not re.fullmatch(r"[a-f0-9]{40}", expected_source)
        or actual_base != expected_base or value.get("schema_version") != 1
        or value.get("baseline_sha") != expected_base
        or value.get("source_sha") != expected_source):
        fail()
    git("merge-base", "--is-ancestor", expected_source, "HEAD")
    baseline, source, head = tree(expected_base), tree(expected_source), tree("HEAD")
    entries = value.get("entries")
    if not isinstance(entries, list) or not entries:
        fail()
    paths = set()
    for entry in entries:
        path = entry.get("path")
        if (not isinstance(path, str) or not path or path.startswith("/")
            or ".." in path.split("/") or any(ord(c) < 32 or ord(c) == 127 for c in path)
            or path in paths or path not in source or source[path] == baseline.get(path)
            or entry.get("baseline_blob") != baseline.get(path, (None, None, None))[2]
            or entry.get("source_blob") != source[path][2] or head.get(path) != source[path]):
            fail()
        paths.add(path)
    # No output until every pin validates; the caller never receives partial scope.
    print("\n".join(sorted(paths)))
except (OSError, ValueError, KeyError, AttributeError, TypeError, subprocess.SubprocessError):
    fail()
PY
}

# Run the protected-path candidate comparison without embedding its large allowlist in workflow YAML.
protected_path_scope_compare_candidate() {
set -euo pipefail
if [ -z "$PROTECTED_BASELINE_SHA" ]; then
  echo "::error::protected-path checks require a trusted pull_request or push baseline"
  exit 1
fi
base="$PROTECTED_BASELINE_SHA"
if [ "$base" = "0000000000000000000000000000000000000000" ]; then
  base=$(git hash-object -t tree -w /dev/null)
else
  git cat-file -e "$base^{commit}"
fi
changed_path_file="$RUNNER_TEMP/protected-paths.nul"
if ! git diff --name-only -z "$base" HEAD -- \
  .context AGENTS.md README.md .env.example .github/pull_request_template.md web db supabase mock-server tests scripts/core scripts/shared scripts/maintenance scripts/security workers .githooks config .github/workflows .github/scripts/production_control_preflight.sh public/_redirects \
  .gitattributes Dockerfile docker-compose.yml docker-compose.yaml package.json package-lock.json \
  requirements.txt requirements-*.txt web/package.json web/package-lock.json \
  >"$changed_path_file"; then
    echo "::error::could not enumerate protected path changes"
    exit 1
fi
changed="$(protected_path_scope_capture "$changed_path_file")" || exit 1
if [ -n "$changed" ]; then
    echo "protected H2/H3 paths changed; validating the scoped H3 candidate"
    allowed_h3='^(\.context/(indice\.md|estado_del_proyecto\.md|evidencia/(h3-expanded-bff-2026-10-01[^/]*/[^/]+\.(json|png))|evidencias_cliente/sprint_1/atestado_aceptacion_plan_ingesta_editorial_auditoria_2026-10-01\.md|operaciones/(borrador_bff_httponly_admin_h3req1_2026-10-01|plan_remediacion_ingesta_editorial_auditoria_2026-10-01|plan_cierre_integral_h3req1_2026-10-04)\.md|hitos/hito_003\.md|matrices/matriz_hito_003\.md)|\.github/workflows/(fg1_inventory|fg3_integrity|production_pipeline|opencode|security-audit|protected-workflow-integrity)\.yml|Dockerfile|docker-compose\.(yml|yaml)|init-container\.sh|db/migrations/(20260927_h3_(admin_queue_facets_filter|publication_visibility_contract)|20260928_h3_invitation_accept_email_regex_fix|20261001_h3_(course_editorial_audit_availability|invitation_reservation_compensation)|20261004_h3_admin_queue_first_null_guard|20261004_h3_admin_rpc_signed_gateway_(expand|payload_bound_wrapper))\.sql|db/seeds/h3_admin_seed_local\.sql|supabase/functions/admin-invite/index\.ts|supabase/templates/(invite|password-recovery)\.html|web/functions/(_middleware\.ts|_lib/admin-bff\.ts)|web/src/app/admin/(layout|page|login/page|edit/page|users/page|auth/callback/page|reset-password/page)\.tsx|web/src/components/admin/(AdminSessionGuard|AdminCourseQueue|admin/(editorial-ui|CourseLivePreview))\.tsx|web/src/lib/(admin-auth|supabase|supabase-transport)\.ts|web/(next\.config\.js|package\.json|package-lock\.json|tsconfig\.json)|web/public/_redirects|mock-server/server\.js|tests/h3_(admin_bff_mock_uat|admin_invite_edge_uat|invitation_uat|local_uat|supabase_sdk_headers_uat)\.mjs|tests/sql/(h3_pg17_harness\.sql|h3_invitation_reservation_concurrency\.sh)|tests/test_(admin_invite_edge_contract|h3_admin_queue_ux_contract|h3_invitation_callback_contract|h3_mock_invitation_contract|h3_password_recovery_contract|mfa_compatibility_contract|password_policy_contract|security_flow|supabase_credentials_contract|fase09_9_certification_canary)\.py)$'
   allowed_h3_extra='^(\.gitattributes|AGENTS\.md|\.githooks/pre-push|tests/h3_admin_(auth_error_uat|invite_edge_typecheck|quota_uat|quota_runtime|quota_postgrest|safe_suspend_uat|safe_suspend_runtime_uat)\.mjs|tests/h3_local_runtime_(server|quota_fixture)\.mjs|tests/h3req1_c03_(cache_digest|startup_healthz_probe|safe_postgrest_error_code|replay_state_diagnostic)\.mjs|tests/h3req1_pipeline_postgrest_pg17_integration\.py|tests/h3req1-c03-(bootstrap/package\.json|edge-lock-output-r3/deno-edge-runtime-v1\.74\.3-r3\.lock|edge-lock-resolver/deno\.json|edge-main/index\.ts|startup-source-s1-v6\.sha256)|tests/h3req1_c03_postgrest_probe\.mjs|tests/h3req1_c03_docker_daemon_identity_f2d\.py|tests/test_h3req1_c03_docker_daemon_identity_f2d\.py|tests/sql/h3_admin_rpc_signed_gateway_harness\.sql|tests/sql/h3_invitation_(edge_runtime|onboarding)_harness\.sql|tests/sql/(h2_pro_pg17_harness|h3_from_h2_pro_pg17_harness|h3_safe_suspend_harness|h3_admin_quota_harness|h3_quota_postgrest_(fixture|assert))\.sql|db/(rollback/h3req1_safe_suspend|migrations/20261002_h3_admin_(quotas|quota_expand))\.sql|workers/admin-quota/(index\.ts|wrangler\.jsonc)|web/functions/_lib/admin-quota\.ts|scripts/security/(h2_web_mock_smoke\.sh|protected_workflow_review\.py|protected_path_scope_guard\.sh|scan_credentials\.sh|scan_worktree_file\.py)|scripts/security/pwi_worker/(README\.md|github\.mjs|index\.mjs|package\.json|package-lock\.json|policy\.mjs|test/pwi_worker\.test\.mjs|runtime-test/pwi_worker\.runtime\.test\.mjs|vitest\.config\.mjs|wrangler\.jsonc)|tests/test_(protected_workflow_review|obsidian_context_state)\.py|scripts/maintenance/taxonomy_roi_audit\.py|scripts/shared/site_diagnostics\.py|supabase/functions/send-lead-emails/index\.ts|tests/(test_(site_diagnostics_security|taxonomy_roi_audit_privacy)\.py|h3_send_lead_error_uat\.mjs)|web/eslint\.config\.mjs|\.context/evidencia/h3req1_(g10_remote_preparation_2026-10-18_r19|development_integration_package_2026-10-18_r19|pr_body_draft_local_review_2026-10-18_r19|remote_preparation_checks_2026-10-18_r19|remote_preparation_independent_review_2026-10-18_r19|pr_scope_manifest_2026-10-18_r19_reconciled|pr_scope_manifest_2026-10-19_r19_pwi_r3_reconciled|visual_evidence_redaction_2026-10-18_r19)\.(md|txt|json)|\.context/evidencia/(h3req1_g08_credentials_contract_r159_focused\.log|h3req1_g08_current_pytest_r160\.log|h3req1_g08_final_2026-10-10_r2/(h3req1_g08_app_regressions_inputs_r1\.sha256|quota-uat\.out)|h3req1_g09_onboarding_2026-10-11_r7/source-provenance-r7/source-inputs-r7\.sha256)|\.context/(sistema_db_supabase\.md|operaciones/(plan_go_h3req1_local_development_2026-10-02|h3req1_remediation_plan_2026-09-24|h3req1_ruta_ejecutable_go_pr_y_remoto_2026-10-06)\.md|evidencia/planes_historicos/(plan_go_h3req1_local_development_2026-10-02|h3req1_remediation_plan_2026-09-24|h3req1_ruta_ejecutable_go_pr_y_remoto_2026-10-06)\.md))$'
   # Exact H3 Pro manifest/remediation additions; siblings remain rejected.
   allowed_h3_migration_manifest='^(\.context/evidencia/h3req1_editorial_contract_candidate_scope_2026-10-28\.json|\.context/hitos/hito_001\.md|\.github/workflows/db-sync-to-pro\.yml|scripts/maintenance/(pro_h3_migration_manifest|check_db_parity|db_migrate|h2_pro_preflight_report)\.py|tests/(test_h3_pro_migration_manifest|test_fase10_main_boundary|test_h2_pro_preflight_report)\.py|tests/admin_audit_changes\.test\.mjs|web/src/lib/admin-audit-changes\.mjs|db/migrations/20261105_h3_first_admin_auth_bootstrap\.sql)$'
   # H1 bounded FG2 admission is limited to the exact paths the current guard rejected.
   allowed_h1_local=$(cat <<'H1_LOCAL_PATHS'
.context/componentes/utilidades_compartidas.md
.context/evidencia/h1req1_fg2_bounded_local_scope_2026-11-09.json
.context/operaciones/plan_cierre_hito1_ca1_only.md
.context/operaciones/plan_remediacion_f10_9_fg2_fg3.md
scripts/core/cleansing_worker.py
scripts/core/enrichment_worker.py
scripts/core/fg2_bounded_run.py
scripts/core/master_orchestrator.py
scripts/core/sync_vector_worker.py
scripts/shared/db_client.py
scripts/shared/site_profile_policy.py
scripts/maintenance/seed_site_profiles.py
.context/evidencia/h1req1_fg3_atomic_local_scope_2026-11-15.json
db/migrations/20261115234509_h1_fg3_atomic_public_transition.sql
tests/h1_fg3_atomic_public_transition_pg17.sh
tests/sql/h1_fg3_atomic_public_transition_pg17_assert.sql
tests/sql/h1_fg3_atomic_public_transition_pg17_expand.sql
tests/test_fg3_atomic_transition_contract.py
tests/test_fg2_bounded_orchestration.py
tests/test_fg2_bounded_run.py
tests/test_fg2_bounded_workers.py
tests/test_fg2_bounded_workflow.py
tests/fg2_full_pipeline_pg17/apply_capture_overlay.py
tests/fg2_full_pipeline_pg17/apply_marketing_capture_overlay.py
tests/fg2_full_pipeline_pg17/capture_sitemap_window_state.py
tests/test_fg2_marketing_capture_overlay.py
H1_LOCAL_PATHS
)
   # Exact complete-FG2 local candidate paths; neighbors remain rejected.
   allowed_fg2_full_local=$(cat <<'FG2_FULL_LOCAL_PATHS'
scripts/shared/openai_capacity.py
tests/fg2_full_pipeline_pg17/fg2_stored_response_replay.py
tests/fg2_full_pipeline_pg17/verify_rehearsal_phase_budget.py
tests/fg2_local_auth_adapter/fg2_openai_capacity.py
tests/test_fg2_offline_replay_runner_contract.py
tests/test_fg2_openai_capacity.py
tests/test_fg2_stored_response_replay.py
.context/arquitectura.md
.context/backend.md
.context/changelog.md
.context/ci_cd.md
.context/componentes/admin_portal.md
.context/componentes/admin_runtime.md
.context/componentes/database_migrations.md
.context/componentes/datos_pipeline.md
.context/componentes/infra_release.md
.context/componentes/pipeline.md
.context/componentes/pruebas_evidencia.md
.context/componentes/seguridad_tooling.md
.context/database.md
.context/estado_del_proyecto.md
.context/evidencia/fg2_field_use_review_2026-12-01.md
.context/evidencia/fg2_fill_only_general_recovery_local_2026-11-28.md
.context/frontend.md
.context/operaciones/dml_authorizations/FG2-FILL-DML-MODE-DATA-ANALYTICS-20261129.md
.context/operaciones/fg2_fill_only/manifests/FG2-FILL-MODE-DATA-ANALYTICS-20261129.json
.context/operaciones/fg2_fill_only_general_recovery_pilot_2026-11-28.md
.context/operacion.md
.context/pruebas.md
.context/evidencias_cliente/sprint_1/paquete_hito_001.md
.context/trazabilidad/registro_fuentes_componentes.json
.context/trazabilidad/registro_fuentes_componentes.md
evidence-preflight/schedule-variable-matrix.json
config/fg2_scheduled_alias_decisions.json
.github/workflows/db-sync-to-pro.yml
.github/workflows/fg2-fill-only-recovery.yml
.github/workflows/production_pipeline.yml
.github/workflows/security-audit.yml
db/migrations/20261120120000_fg2_profile_onboarding_state.sql
db/migrations/20261125152449_fg2_enrichment_modality_provenance.sql
db/migrations/20261128000100_fg2_fill_only_recovery.sql
db/migrations/20261208_fg2_sitemap_pending_receipt.sql
db/migrations/20261208_fg2_sitemap_window.sql
scripts/core/fg2_bounded_run.py
scripts/core/master_orchestrator.py
scripts/core/fg2_fill_only_recovery.py
scripts/core/fg2_payload_contract.py
scripts/core/profile_onboarding.py
scripts/core/sync_vector_worker.py
scripts/core/universal_harvester.py
scripts/maintenance/seed_site_profiles.py
scripts/maintenance/check_db_parity.py
scripts/maintenance/db_migrate.py
scripts/maintenance/pro_h3_migration_manifest.py
scripts/security/protected_path_scope_guard.sh
scripts/shared/editorial_contract.py
scripts/shared/site_diagnostics.py
scripts/shared/enrichment_values.py
scripts/shared/site_profile_policy.py
scripts/shared/utils.py
tests/fg2_full_pipeline_pg17/assert_state.sql
tests/fg2_full_pipeline_pg17/assert_post272_recovery.sql
tests/fg2_full_pipeline_pg17/assert_fill_only_recovery.sql
tests/fg2_full_pipeline_pg17/fixture_schema.sql
tests/fg2_full_pipeline_pg17/inject_one_cleansing_failure.sql
tests/sql/h3req1_pipeline_postgrest_pg17_setup_r1.sql
tests/fg2_full_pipeline_pg17/prepare_approved_lot.py
tests/fg2_full_pipeline_pg17/prepare_post272_recovery.py
tests/fg2_full_pipeline_pg17/prepare_refresh.sql
tests/fg2_full_pipeline_pg17/prepare_post272_recovery.sql
tests/fg2_full_pipeline_pg17/prepare_utec_identity_lot.py
tests/fg2_full_pipeline_pg17/responses_initial.json
tests/fg2_full_pipeline_pg17/responses_refresh.json
tests/fg2_full_pipeline_pg17/run.sh
tests/fg2_full_pipeline_pg17/run_entrypoint.py
tests/fg2_full_pipeline_pg17/seed_admin.sql
tests/fg2_full_pipeline_pg17/seed_profiles.sql
tests/fg2_full_pipeline_pg17/seed_utec_snapshot.py
tests/fg2_full_pipeline_pg17/sitecustomize.py
tests/fg2_full_pipeline_pg17/sitemap_windows_fixture.py
tests/fg2_full_pipeline_pg17/audit_offline_budget_continuation.py
tests/test_fg2_offline_budget_continuation_audit.py
tests/fg2_full_pipeline_pg17/config_only_natural_schedule.inc.sh
tests/fg2_full_pipeline_pg17/responses_config_only_natural_schedule.json
tests/fg2_full_pipeline_pg17/validate_offline_captured_response_map.py
tests/fg2_full_pipeline_pg17/verify_config_only_natural_schedule_admin.py
tests/fg2_full_pipeline_pg17/verify_config_only_natural_schedule_manifest.py
tests/fg2_full_pipeline_pg17/write_offline_incomplete_checkpoint.py
tests/fg2_full_pipeline_pg17/assert_scheduled_alias_postflight.sql
tests/fg2_full_pipeline_pg17/assert_scheduled_alias_continuation_postflight.sql
tests/fg2_full_pipeline_pg17/assert_scheduled_alias_counts.sql
tests/fg2_full_pipeline_pg17/build_scheduled_alias_decision.py
tests/fg2_full_pipeline_pg17/responses_scheduled_alias.json
tests/fg2_full_pipeline_pg17/responses_scheduled_alias_no_decision.json
tests/fg2_full_pipeline_pg17/seed_scheduled_alias_decision.sql
tests/fg2_full_pipeline_pg17/verify_scheduled_alias_admin.py
tests/fg2_full_pipeline_pg17/verify_scheduled_alias_manifest.py
tests/fg2_full_pipeline_pg17/verify_scheduled_alias_second_window_admin.py
tests/fg2_full_pipeline_pg17/verify_scheduled_alias_second_window_manifest.py
tests/fg2_full_pipeline_pg17/verify_scheduled_alias_transition_state.py
tests/fg2_full_pipeline_pg17/utec_real_identity_recovery.inc.sh
tests/fg2_full_pipeline_pg17/verify_admin_queue.py
tests/fg2_full_pipeline_pg17/build_fg2_291_responses.py
tests/fg2_full_pipeline_pg17/fg2_291_lineage.py
tests/fg2_full_pipeline_pg17/fg2_291_scheduled_replay.inc.sh
tests/fg2_full_pipeline_pg17/real_schedule_readiness.py
tests/fg2_full_pipeline_pg17/run_current_snapshot_readiness.sh
tests/fg2_full_pipeline_pg17/run_current_snapshot_selector.sh
tests/fg2_full_pipeline_pg17/seed_current_snapshot.py
tests/fg2_full_pipeline_pg17/seed_fg2_291_snapshot.py
tests/fg2_full_pipeline_pg17/verify_current_snapshot_schema.py
tests/fg2_full_pipeline_pg17/verify_current_snapshot_selector.py
tests/fg2_full_pipeline_pg17/verify_current_snapshot_staging_identity.py
tests/fg2_full_pipeline_pg17/verify_current_snapshot_staging_postflight.py
tests/fg2_full_pipeline_pg17/capture_current_rotation_state.py
tests/fg2_full_pipeline_pg17/freeze_real_service_effects.py
tests/fg2_full_pipeline_pg17/build_current_snapshot_responses.py
tests/fg2_full_pipeline_pg17/offline_current_snapshot_rehearsal.inc.sh
tests/fg2_full_pipeline_pg17/prepare_local_processing_repair.py
tests/fg2_full_pipeline_pg17/real_service_rehearsal.inc.sh
tests/fg2_full_pipeline_pg17/run_cloudflare_fallback_probe.py
tests/fg2_full_pipeline_pg17/schedule_variable_rehearsal.inc.sh
tests/fg2_full_pipeline_pg17/summarize_offline_cohort_completion.py
tests/fg2_full_pipeline_pg17/summarize_real_manifest.py
tests/fg2_full_pipeline_pg17/verify_fg2_291_admin.py
tests/fg2_full_pipeline_pg17/verify_fg2_291_manifest.py
tests/fg2_full_pipeline_pg17/verify_real_effect_ledger.py
tests/fg2_full_pipeline_pg17/verify_real_schedule_readiness.py
tests/fg2_full_pipeline_pg17/verify_schedule_effect_gate_offline.py
tests/fg2_full_pipeline_pg17/verify_schedule_process_evidence.py
tests/fg2_local_auth_adapter/fg2_real_external_policy.py
tests/fg2_local_auth_adapter/sitecustomize.py
tests/fg2_local_auth_adapter/verify_private_bindings.py
tests/test_fg2_291_admin_verifier.py
tests/test_fg2_current_snapshot_schema.py
tests/test_fg2_current_snapshot_seed.py
tests/test_fg2_real_external_policy.py
tests/test_fg2_real_schedule_readiness.py
tests/test_fg2_current_snapshot_responses.py
tests/test_fg2_real_manifest_summary.py
tests/test_fg2_second_pass_effect_cap.py
tests/test_protected_path_scope_guard.sh
tests/test_fg2_bounded_orchestration.py
tests/test_fg2_fill_only_recovery.py
tests/test_fg2_bounded_run.py
tests/test_fg2_bounded_workflow.py
tests/test_fg2_profile_onboarding.py
tests/test_h2_pipeline_contract.py
tests/test_h2_pro_migration_controls.py
tests/test_h3_admin_queue_ux_contract.py
tests/test_h3req1_local_pipeline_walk.py
tests/test_site_diagnostics_security.py
tests/test_supabase_credentials_contract.py
web/src/components/AdminCourseQueue.tsx
FG2_FULL_LOCAL_PATHS
)
   # Exact retired paths stay allowlisted so scoped deletions still run this gate.
   # R19's exact reconciled candidate and catalog-reference closure are checked against this list by
   # tests/test_protected_path_scope_guard.sh; keep deletions and ignored evidence explicit.
   # These exact FG2 JIT paths only reach the workflow's separate approval/content checks.
   allowed_h3_local=$(cat <<'H3_LOCAL_PATHS'
.context/evidencia/fg1_integral_matrix_executed_2026-12-02.csv
.context/evidencia/fg1_inventory_minimum_pro_snapshot_2026-12-02.json
scripts/core/discovery_institutions.py
tests/fg1_discovery_pg17/ambiguous_commit_source.json
tests/fg1_discovery_pg17/concurrent_source.json
tests/fg1_discovery_pg17/extra_sources.json
tests/fg1_discovery_pg17/fixture_schema.sql
tests/fg1_discovery_pg17/one_source.json
tests/fg1_discovery_pg17/partial_sources.json
tests/fg1_discovery_pg17/run.sh
tests/fg1_discovery_pg17/seed_pro_snapshot.sql
tests/fg1_discovery_pg17/seed_selector_cases.sql
tests/fg1_discovery_pg17/sitecustomize.py
tests/test_fg1_discovery_integrity.py
.context/evidencia/h3req1_certification_promotion_path_scope_2026-10-28.json
.context/evidencia/h3req1_main_promotion_path_scope_2026-10-31.json
.context/evidencia/h3req1_protected_path_scope_fix_2026-10-31.md
.context/evidencia/h3req1_pro_ledger_snapshot_2026-11-03.json
.context/evidencia/h3req1_first_admin_bootstrap_2026-11-05.md
.context/operaciones/h2_main_production_expand_evidence.json
.context/operaciones/h2_main_production_evidence_v2.json
.context/operaciones/ddl_authorizations/DDL-H3-EDITORIAL-EXPAND-PRO-20261101.md
.context/operaciones/ddl_authorizations/DDL-FG2-PROFILE-ONBOARDING-PRO-20261121.md
.context/operaciones/ddl_authorizations/DDL-FG2-MODALITY-PRO-20261126.md
.context/operaciones/ddl_authorizations/DDL-FG2-FILL-ONLY-RECOVERY-PRO-20261128.md
.context/operaciones/ddl_authorizations/DDL-H2-CURRENT-OBSERVATION-PRO-20261211.md
.context/operaciones/ddl_authorizations/DDL-FG2-SITEMAP-CONTINUATION-PRO-20261211.md
README.md
.env.example
.github/pull_request_template.md
.context/indice.md
.context/arquitectura.md
.context/tecnologias.md
.context/frontend.md
.context/backend.md
.context/database.md
.context/seguridad.md
.context/pruebas.md
.context/operacion.md
.context/ci_cd.md
.context/changelog.md
.context/requerimientos/README.md
.context/hitos/README.md
.context/decisiones/README.md
.context/h3req1_inventario_cobertura.md
.context/h3req1_mapa_reorganizacion.md
.context/evidencia/h3req1_documentacion_consolidacion_trazabilidad_2026-10-13_r11.md
.context/evidencia/h3req1_documentacion_estructura_2026-10-13_r10.md
.context/evidencia/h3req1_documentacion_semantica_reanudacion_2026-10-13_r10.md
.context/evidencia/h3req1_documentacion_semantica_reanudacion_2026-10-13_r11.md
.context/evidencia/h3req1_sem_admin_validacion_local_2026-10-13_r10.md
.context/evidencia/h3req1_d04_candidate_docs_scope_2026-10-25.json
.context/evidencia/h3req1_d04_candidate_pr_scope_2026-10-25.json
.context/evidencia/h3req1_d04_onboarding_forbidden_2026-10-25.md
.context/evidencia/h3req1_editorial_contract_2026-10-28.md
.context/evidencia/h3req1_editorial_contract_candidate_scope_2026-10-28.json
.context/evidencias_cliente/sprint_1/atestado_correccion_contrato_editorial_CA4_2026-10-28.md
.context/componentes/web_publico.md
.context/componentes/admin_portal.md
.context/componentes/admin_runtime.md
.context/componentes/database_migrations.md
.context/componentes/datos_pipeline.md
.context/componentes/infra_release.md
.context/componentes/pipeline.md
.context/componentes/pruebas_evidencia.md
.context/componentes/canarios.md
.context/componentes/legacy.md
.context/componentes/mantenimiento.md
.context/componentes/seguridad_tooling.md
.context/componentes/utilidades_compartidas.md
.context/trazabilidad/registro_fuentes_componentes.json
.context/trazabilidad/registro_fuentes_componentes.md
.context/trazabilidad/00_entrada_tecnica.md
.context/trazabilidad/cobertura_evidencia.md
.context/trazabilidad/contratos_dependencias.md
.context/trazabilidad/mapa_componentes.md
.context/trazabilidad/matriz_impacto.md
.context/trazabilidad/protocolo_constructor.md
tests/h3_first_admin_bootstrap_pg17.sh
tests/sql/h3_first_admin_bootstrap_harness.sql
tests/sql/h3_first_admin_bootstrap_pg17_harness.sql
tests/test_h3_first_admin_bootstrap_contract.py
scripts/maintenance/h3req1_documentation_integrity.mjs
scripts/security/run_documentation_integrity.sh
.context/backlog_tareas/req_est_001_sprint_1/_index.md
.context/backlog_tareas/req_est_001_sprint_1/adenda_cliente_001_sanitizada.md
.context/backlog_tareas/req_est_001_sprint_1/tarea_003_hito_3.md
.context/evidencia/trazabilidad_tecnica_proyecto_2026-10-07.md
.context/hitos/h3req1_implementation_report.md
.context/operaciones/estandar_prompts_retroalimentados.md
.context/operaciones/matriz_adopcion_db.md
.context/evidencia/planes_historicos/h3req1_ruta_ejecutable_go_pr_y_remoto_2026-10-06.md
.context/operaciones/h3req1_prompt_luna_6_max_cierre_local_2026-10-08.md
.context/operaciones/h3req1_avance_por_gates_y_prompt_luna_2026-10-08.md
.context/seguimiento/h3req1_estado_pr_y_remoto_2026-10-05.md
.context/seguimiento/h3req1_traspaso_avance_y_proximo_ciclo_2026-10-04.md
.context/seguimiento/mapa_documental_obsidian_2026-10-04.md
.context/operaciones/manifiesto_jit_h3_close03_d3_create_failure_inspect_2026-10-07.md
.context/operaciones/manifiesto_jit_h3_close03_d3_state_error_read_2026-10-07_j2.md
.context/operaciones/manifiesto_jit_h3_close03_d4_metadata_read_2026-10-07_j3.md
.context/operaciones/manifiesto_jit_h3_close03_f1_diagnostic_f2b_2026-10-08.md
.context/operaciones/manifiesto_jit_h3_close03_f1_diagnostic_f2c_2026-10-08.md
.context/operaciones/manifiesto_jit_h3_close03_f1_diagnostic_f2d_2026-10-08.md
.context/operaciones/manifiesto_jit_h3_close03_local_docker_peer_discovery_2026-10-07_f2a.md
.context/operaciones/manifiesto_jit_h3_close03_safe_resume_pg17_2026-10-05_v3.md
.context/operaciones/manifiesto_jit_h3_close03_safe_suspend_pg17_2026-10-05.md
.context/operaciones/manifiesto_jit_h3_close03_safe_suspend_pg17_2026-10-05_v2.md
.context/operaciones/manifiesto_jit_h3_close03_snapshot_diagnostic_2026-10-07_d3.md
.context/operaciones/manifiesto_jit_h3_close03_snapshot_diagnostic_2026-10-07_d4.md
.context/operaciones/manifiesto_jit_h3_close03_source_snapshot_2026-10-07_f1.md
.context/operaciones/manifiesto_jit_h3_close03_source_snapshot_f1_metadata_read_2026-10-07_f2.md
.context/operaciones/manifiesto_jit_h3_close03_startup_smoke_2026-10-06_s1.md
.context/operaciones/manifiesto_jit_pg17_postgrest_h3req1_2026-10-05.md
.context/operaciones/manifiesto_jit_pg17_postgrest_h3req1_2026-10-05_v2.md
.context/operaciones/manifiesto_jit_pg17_postgrest_h3req1_2026-10-05_v3.md
.context/operaciones/manifiesto_jit_pg17_postgrest_h3req1_2026-10-05_v4.md
.context/seguimiento/seguimiento_sprint_1_h2_h5.md
.context/seguimiento/h3req1_estado_pr_y_remoto_2026-10-05.md
.context/seguimiento/h3req1_traspaso_avance_y_proximo_ciclo_2026-10-04.md
.context/trazabilidad/00_entrada_tecnica.md
.context/trazabilidad/cobertura_evidencia.md
.context/trazabilidad/contratos_dependencias.md
.context/trazabilidad/mapa_componentes.md
.context/trazabilidad/matriz_impacto.md
.context/trazabilidad/protocolo_constructor.md
db/rollback/h3req1_safe_resume.sql
db/rollback/h3req1_safe_suspend.sql
db/migrations/20261010_h3_admin_members_service_select.sql
db/migrations/20261025_h3_admin_members_onboarding_forbidden_status.sql
db/migrations/20261028_h3_editorial_publication_snapshot.sql
db/migrations/20261028_h3_public_price_projection_empty_price_guard.sql
db/migrations/20261102_h3_legacy_public_withdrawal_guard.sql
scripts/core/integrity_ping.py
scripts/core/universal_harvester.py
scripts/security/scan_credentials.sh
scripts/security/scan_worktree_file.py
tests/test_h3req1_local_pipeline_walk.py
tests/h3_public_price_projection_pg17.sh
tests/sql/h3_public_price_projection_pg17_setup.sql
tests/sql/h3_public_price_projection_pg17_assert.sql
tests/test_h3_public_price_projection_migration.py
tests/h3_legacy_public_withdrawal_pg17.sh
tests/sql/h3_legacy_public_withdrawal_pg17_setup.sql
tests/sql/h3_legacy_public_withdrawal_pg17_reader_view.sql
tests/sql/h3_legacy_public_withdrawal_pg17_assert.sql
tests/test_h3_legacy_public_withdrawal_migration.py
tests/h3req1_pr528_ui_regressions.test.mjs
tests/test_h2_development_legacy_compat.py
tests/test_h2_pro_migration_controls.py
.githooks/pre-push
scripts/security/protected_workflow_review.py
tests/test_protected_workflow_review.py
tests/test_fase09_10_pre_main_controls.py
.github/scripts/production_control_preflight.sh
tests/test_h3_admin_onboarding_denial_contract.py
tests/test_integrity_ping_retirement_contract.py
tests/test_supabase_credentials_contract.py
web/src/components/admin/CourseLivePreview.tsx
web/src/components/admin/editorial-ui.tsx
web/src/app/HomeContent.tsx
web/src/app/compare/CompareContent.tsx
web/src/app/page.tsx
tests/h3req1-c03-edge-lock-resolver-r3.sha256
tests/h3req1-c03-edge-lock-resolver/deno.json
tests/h3req1-c03-f1-diagnostic-f2b-inputs.sha256
tests/h3req1-c03-f1-diagnostic-f2b.sha256
tests/h3req1-c03-f1-diagnostic-f2c-inputs.sha256
tests/h3req1-c03-f1-diagnostic-f2c.sha256
tests/h3req1-c03-f1-diagnostic-f2d-inputs.sha256
tests/h3req1-c03-f1-diagnostic-f2d.sha256
tests/h3req1-c03-integrated-diagnostic-r4-d1.sha256
tests/h3req1-c03-integrated-diagnostic-r4-d2.sha256
tests/h3req1-c03-integrated.sha256
tests/h3req1-c03-bootstrap/package.json
tests/h3req1-c03-bootstrap/package-lock.json
tests/h3req1-c03-snapshot-diagnostic-d3.sha256
tests/h3req1-c03-snapshot-diagnostic-d4.sha256
tests/h3req1-c03-source-snapshot-f1.sha256
tests/h3req1-c03-startup-smoke-s1.sha256
tests/h3req1-c03-startup-source-s1.sha256
tests/h3req1-c03-startup-source-s1-v6.sha256
tests/h3req1_c03_bootstrap_output_filter_s1.mjs
tests/h3req1_c03_cache_digest.mjs
tests/h3req1_c03_startup_healthz_probe.mjs
tests/h3req1_c03_safe_postgrest_error_code.mjs
tests/h3req1_c03_replay_state_diagnostic.mjs
tests/h3req1_c03_docker_daemon_identity.py
tests/h3req1_c03_docker_daemon_identity_f2c.py
tests/h3req1_c03_docker_daemon_identity_f2d.py
tests/h3req1_c03_docker_inspect_projection.sh
tests/h3req1_c03_postgrest_probe.mjs
tests/h3req1-c03-edge-lock-output-r3/deno-edge-runtime-v1.74.3-r3.lock
tests/h3req1-c03-edge-main/index.ts
tests/h3req1_c03_edge_lock_resolver_r3.sh
tests/h3req1_c03_f1_diagnostic_f2b.sh
tests/h3req1_c03_f1_diagnostic_f2c.sh
tests/h3req1_c03_f1_diagnostic_f2d.sh
tests/h3req1_c03_integrated_drill.sh
tests/h3req1_c03_integrated_runtime.mjs
tests/h3req1_c03_integrated_runtime_diag_d1.sh
tests/h3req1_c03_integrated_runtime_diag_d2.sh
tests/h3req1_c03_snapshot_diagnostic_d3.sh
tests/h3req1_c03_snapshot_diagnostic_d4.sh
tests/h3req1_c03_source_snapshot_f1.sh
tests/h3req1_c03_startup_smoke_s1.mjs
tests/h3req1_c03_startup_smoke_s1.sh
tests/sql/h3_admin_quota_harness.sql
tests/sql/h3_admin_rpc_signed_gateway_harness.sql
tests/sql/h3_from_h2_pro_pg17_harness.sql
tests/sql/h3_invitation_reservation_concurrency.sh
tests/sql/h3_quota_postgrest_assert.sql
tests/sql/h3_quota_postgrest_fixture.sql
tests/sql/h3_safe_suspend_harness.sql
tests/sql/h3req1_c03_integrated_assert_completed_suspended.sql
tests/sql/h3req1_c03_integrated_assert_final.sql
tests/sql/h3req1_c03_integrated_assert_inflight.sql
tests/sql/h3req1_c03_integrated_assert_recovered.sql
tests/sql/h3req1_c03_integrated_assert_suspended.sql
tests/sql/h3req1_c03_integrated_extension_setup.sql
tests/sql/h3req1_c03_integrated_setup.sql
tests/test_h3req1_c03_docker_inspect_projection.sh
tests/test_h3req1_c03_docker_daemon_identity_f2d.py
tests/test_scan_credentials.sh
tests/test_protected_path_scope_guard.sh
web/vendor/README.md
.context/evidencia/h3req1_documentacion_checks_2026-10-12.txt
.context/evidencia/h3req1_pr_scope_manifest_2026-10-12_r9_docs.json
web/vendor/braces-3.0.4-h3.1.tgz
.context/00_INDICE.md
.context/catalogos_historicos/admin_auth_editorial.md
.context/catalogos_historicos/c03_diagnosticos_runtime.md
.context/catalogos_historicos/c03_inicio_runtime.md
.context/catalogos_historicos/c03_integrado.md
.context/catalogos_historicos/c03_snapshot_fuentes.md
.context/catalogos_historicos/database_legacy.md
.context/catalogos_historicos/documentacion_trazabilidad.md
.context/catalogos_historicos/frontend_publico_uat.md
.context/catalogos_historicos/infra_seguridad_ci.md
.context/catalogos_historicos/operacion_jit.md
.context/catalogos_historicos/pipeline_base_datos.md
.context/catalogos_historicos/requerimientos_hitos.md
.context/catalogos_historicos/seguimiento_historico.md
.context/componentes/presentacion_web_compartida.md
.context/componentes/supabase_transport.md
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r36.txt
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r37.txt
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r38.txt
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r39.txt
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r40.txt
.context/evidencia/h3req1_documentacion_checks_2026-10-13_r12.txt
.context/evidencia/h3req1_documentacion_checks_2026-10-13_r13.txt
.context/evidencia/h3req1_documentacion_revision_independiente_2026-10-13_r12.txt
.context/evidencia/h3req1_documentacion_revision_independiente_2026-10-13_r13.txt
.context/evidencia/h3req1_g10_scope_scan_r182_2026-10-12.txt
.context/evidencia/h3req1_pr_scope_manifest_2026-10-13_r13_docs.json
.context/evidencia/h3req1_pr_scope_manifest_2026-10-12_r8.json
.context/hitos/hito_002.md
.context/hitos/hito_004.md
.context/hitos/hito_005.md
.context/transferencia.md
IMPLEMENTATION_PLAN.md
docs/PLAN_REMEDIACION_DEFINITIVA.md
docs/architecture/PIPELINE_PLAN.md
docs/orquestador-sdlc/01_BUSINESS_PLAN_INFRA.md
web/README.md
.context/evidencia/h3req1_c03_edge_lock_resolver_2026-10-06_r3.log
.context/evidencia/h3req1_c03_edge_transport_probe_r20_2026-10-10.txt
.context/evidencia/h3req1_c03_edge_transport_probe_r21_2026-10-10.txt
.context/evidencia/h3req1_c03_edge_transport_probe_r22_2026-10-10.txt
.context/evidencia/h3req1_c03_edge_transport_probe_r23_2026-10-10.txt
.context/evidencia/h3req1_c03_edge_transport_probe_r24_2026-10-10.txt
.context/evidencia/h3req1_c03_integrated_diagnostic_r10.txt
.context/evidencia/h3req1_c03_integrated_diagnostic_r10_v2.txt
.context/evidencia/h3req1_c03_integrated_diagnostic_r10_v3.txt
.context/evidencia/h3req1_c03_integrated_diagnostic_r10_v4.txt
.context/evidencia/h3req1_c03_integrated_diagnostic_r10_v5.txt
.context/evidencia/h3req1_c03_integrated_diagnostic_r11_v14.txt
.context/evidencia/h3req1_c03_integrated_diagnostic_r12_schema_dump_v2.txt
.context/evidencia/h3req1_c03_integrated_manifest_r10.sha256
.context/evidencia/h3req1_c03_integrated_manifest_r11.sha256
.context/evidencia/h3req1_c03_integrated_manifest_r12.sha256
.context/evidencia/h3req1_c03_integrated_manifest_r13.sha256
.context/evidencia/h3req1_c03_integrated_manifest_r14.sha256
.context/evidencia/h3req1_c03_integrated_manifest_r15.sha256
.context/evidencia/h3req1_c03_integrated_manifest_r16.sha256
.context/evidencia/h3req1_c03_integrated_manifest_r17.sha256
.context/evidencia/h3req1_c03_integrated_manifest_r18.sha256
.context/evidencia/h3req1_c03_integrated_manifest_r39.sha256
.context/evidencia/h3req1_c03_integrated_manifest_r4.sha256
.context/evidencia/h3req1_c03_integrated_manifest_r40.sha256
.context/evidencia/h3req1_c03_integrated_manifest_r41.sha256
.context/evidencia/h3req1_c03_integrated_manifest_r42.sha256
.context/evidencia/h3req1_c03_integrated_manifest_r43.sha256
.context/evidencia/h3req1_c03_integrated_manifest_r44.sha256
.context/evidencia/h3req1_c03_integrated_manifest_r45.sha256
.context/evidencia/h3req1_c03_integrated_manifest_r46.sha256
.context/evidencia/h3req1_c03_integrated_manifest_r9.sha256
.context/evidencia/h3req1_c03_integrated_network_inventory_precleanup_2026-10-10.txt
.context/evidencia/h3req1_c03_integrated_r10_shellcheck.txt
.context/evidencia/h3req1_c03_integrated_r10_static_validation.txt
.context/evidencia/h3req1_c03_integrated_r11_static_validation.txt
.context/evidencia/h3req1_c03_integrated_r12_static_validation.txt
.context/evidencia/h3req1_c03_integrated_r13_static_validation.txt
.context/evidencia/h3req1_c03_integrated_r14_static_validation.txt
.context/evidencia/h3req1_c03_integrated_run_2026-10-06_r1.log
.context/evidencia/h3req1_c03_integrated_run_2026-10-06_r2.log
.context/evidencia/h3req1_c03_integrated_run_2026-10-06_r4.log
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r10.log
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r11.log
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r14.log
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r15.log
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r16.log
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r17.log
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r18.log
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r19.txt
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r20.txt
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r21.txt
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r22.txt
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r34.txt
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r35.txt
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r41.txt
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r42.txt
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r43.txt
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r44.txt
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r45.txt
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r46.txt
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r49.txt
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r5.log
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r50.txt
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r51.txt
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r8.log
.context/evidencia/h3req1_c03_integrated_run_2026-10-10_r9.log
.context/evidencia/h3req1_c03_integrated_runtime_diag_2026-10-06_d1.log
.context/evidencia/h3req1_c03_integrated_runtime_diag_2026-10-06_d2.log
.context/evidencia/h3req1_c03_integrated_runtime_r18.mjs
.context/evidencia/h3req1_c03_miniflare_request_compatibility_2026-10-10.txt
.context/evidencia/h3req1_candidate_npm_audit_classifier_v3_runner_consumed_2026-10-09.sh
.context/evidencia/h3req1_ci_bootstrap_minimal.patch
.context/evidencia/h3req1_docker_candidate_cleanup_v6_once_2026-10-09.log
.context/evidencia/h3req1_docker_candidate_cutover_v4_once_2026-10-09.log
.context/evidencia/h3req1_docker_candidate_cutover_v5_once_2026-10-09.log
.context/evidencia/h3req1_g01_editorial_v6/preparation.md
.context/evidencia/h3req1_g03_r9_tsc_heap_and_pending_suites_2026-10-10_v4.txt
.context/evidencia/h3req1_g03_r9_tsc_heap_and_pending_suites_2026-10-10_v5.txt
.context/evidencia/h3req1_g03_r9_tsc_v1_execution_2026-10-10.txt
.context/evidencia/h3req1_g03_r9_v6_execution_2026-10-10.txt
.context/evidencia/h3req1_g03_r9_v7_execution_2026-10-10.txt
.context/evidencia/h3req1_g08_candidate_final_2026-10-11_r2/normal-mock-builds-r9-r10-reconciliation.log
.context/evidencia/h3req1_g08_delta_r70/credential-scan-r70.log
.context/evidencia/h3req1_g08_delta_r70/pytest-r70.log
.context/evidencia/h3req1_g08_final_2026-10-10_r2/progress.md
.context/evidencia/h3req1_g08_final_2026-10-10_r3/build-provenance-r5.md
.context/evidencia/h3req1_g08_final_2026-10-10_r3/mock-build-r5.log
.context/evidencia/h3req1_g08_final_r173_runner_precheck.log
.context/evidencia/h3req1_g08_npm_audit_2026-10-10_r7/output/npm-audit-r7.log
.context/evidencia/h3req1_g09_local_acceptance_r73/pipeline-partial-recovery-r73.log
.context/evidencia/h3req1_g09_local_acceptance_r74/pg17-static-identity-r74.json
.context/evidencia/h3req1_g09_local_acceptance_r74/windows-r12-public-detail-r74.json
.context/evidencia/h3req1_g09_local_inventory_r141/static-artifact-comparison.txt
.context/evidencia/h3req1_g09_onboarding_2026-10-10_r1/preparation.md
.context/evidencia/h3req1_g09_onboarding_2026-10-10_r2/preparation.md
.context/evidencia/h3req1_g09_onboarding_2026-10-10_r3/preparation.md
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r6/build-dispatch-r6-attempt5.md
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r6/build-dispatch-r6-attempt6.md
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r6/build-dispatch-r6-attempt7.md
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r6/build-dispatch-r6-attempt8.md
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r6/build-provenance-r6.md
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r6/onboarding-capture-r6-provenance.md
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r6/onboarding-r6-attempt1-preflight.md
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/build-provenance-r7.md
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/failed-r170/H3-UAT-002-desktop.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/failed-r170/H3-UAT-002-mobile.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/failed-r170/H3-UAT-002-tablet.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/failed-r170/H3-UAT-003-desktop.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/failed-r170/H3-UAT-003-mobile.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/failed-r170/H3-UAT-003-tablet.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/failed-r170/h3-expanded-uat-artifact-hashes.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/failed-r170/h3-expanded-uat-executions.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/failed-r170/h3-expanded-uat-manifest.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/failed-r170/h3-expanded-uat-matrix.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/failed-r170/h3-expanded-uat-progress.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/failed-r170/runner-summary.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r171/H3-UAT-002-desktop.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r171/H3-UAT-002-mobile.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r171/H3-UAT-002-tablet.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r171/H3-UAT-003-desktop.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r171/H3-UAT-003-mobile.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r171/H3-UAT-003-tablet.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r171/h3-expanded-uat-artifact-hashes.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r171/h3-expanded-uat-executions.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r171/h3-expanded-uat-manifest.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r171/h3-expanded-uat-matrix.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r171/h3-expanded-uat-progress.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r171/run-inputs-r171.sha256
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r171/runner-summary.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r172/H3-UAT-002-desktop.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r172/H3-UAT-002-mobile.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r172/H3-UAT-002-tablet.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r172/H3-UAT-003-desktop.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r172/H3-UAT-003-mobile.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r172/H3-UAT-003-tablet.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r172/h3-expanded-uat-artifact-hashes.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r172/h3-expanded-uat-executions.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r172/h3-expanded-uat-manifest.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r172/h3-expanded-uat-matrix.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r172/h3-expanded-uat-progress.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r172/runner-summary.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r172/runtime-identity.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r173/H3-UAT-002-desktop.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r173/H3-UAT-002-mobile.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r173/H3-UAT-002-tablet.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r173/H3-UAT-003-desktop.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r173/H3-UAT-003-mobile.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r173/H3-UAT-003-tablet.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r173/dispatch.log
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r173/h3-expanded-uat-artifact-hashes.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r173/h3-expanded-uat-executions.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r173/h3-expanded-uat-manifest.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r173/h3-expanded-uat-matrix.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r173/h3-expanded-uat-progress.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r173/runner-summary.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/r173/runtime-identity.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/run-artifacts-r172.sha256
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/run-artifacts-r173.sha256
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/run-inputs-r172.sha256
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/run-inputs-r173.sha256
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/inputs-r170/run_h3_uat002_003_r171.sh
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/onboarding-r8/onboarding-screenshots-r8.sha256
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/onboarding-r8/onboarding-summary-r8.json
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/onboarding-r8/onboarding-videos-r8.sha256
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/onboarding-r8/screenshots/INV-001.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/onboarding-r8/screenshots/INV-002.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/onboarding-r8/screenshots/INV-003.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/onboarding-r8/screenshots/INV-004.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/onboarding-r8/screenshots/INV-005.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/onboarding-r8/screenshots/INV-007.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/onboarding-r8/screenshots/INV-008.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/onboarding-r8/screenshots/INV-009.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/onboarding-r8/screenshots/INV-012.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/onboarding-r8/screenshots/INV-013.png
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/run-r7/onboarding-r8/videos/onboarding-user-flow.webm
.context/evidencia/h3req1_g09_onboarding_local_runner_r1.sh
.context/evidencia/h3req1_g09_onboarding_local_runner_r3.sh
.context/evidencia/h3req1_g09_pg17_harness_2026-10-10_r1.txt
.context/evidencia/h3req1_g09_pipeline_pg17_r140/container-identity.txt
.context/evidencia/h3req1_g09_pipeline_pg17_r140/pg17-atomic-cleansing.log
.context/evidencia/h3req1_g09_pipeline_postgrest_r161/exit.txt
.context/evidencia/h3req1_g09_pipeline_postgrest_r161/run-r10.log
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/a11y-build-r120/build-work-r120-v2/web/README.md
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/a11y-build-r120/build-work-r120-v2/web/vendor/README.md
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/a11y-build-r120/build-work-r120-v3/web/README.md
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/a11y-build-r120/build-work-r120-v3/web/vendor/README.md
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/a11y-build-r120/build-work-r120-v5/web/README.md
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/a11y-build-r120/build-work-r120-v5/web/vendor/README.md
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/a11y-build-r120/build-work/web/README.md
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/a11y-build-r120/build-work/web/vendor/README.md
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/build-context-final-r13/vendor/README.md
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/build-context-final-r14/vendor/README.md
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/build-context-final-r15/vendor/README.md
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/build-context-final-r16/vendor/README.md
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/build-context-final-r17/vendor/README.md
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/build-context-pre-r12/vendor/README.md
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/compare-build-r69/normal-build-r69.log
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/compare-build-r69/normal-fixture-r69.log
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/compare-build-r69/normal-out-r69.sha256
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/compare-build-r69/normal-static-param-fixture-r69.mjs
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/credential-scan-r72.log
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/h3req1_g09_uat_r72_exit.txt
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/h3req1_g09_uat_r72_runtime.log
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/h3req1_g09_uat_r72_stdout.json
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/local-pipeline-discovery-r12.stdout.txt
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/local-pipeline-discovery-r13-red.stdout.txt
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/local-pipeline-discovery-r14.stdout.txt
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/local-pipeline-discovery-r15.stdout.txt
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/local-pipeline-discovery-r16.stdout.txt
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/local-pipeline-discovery-r18.stdout.txt
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/local-pipeline-discovery-r3.stdout.txt
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/local-pipeline-discovery-r6.stdout.txt
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/local-pipeline-discovery-r7.stdout.txt
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/local-pipeline-walk-r1.stdout.txt
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/local-pipeline-walk-r2-handoff-2026-10-11.md
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/local-pipeline-walk-r2-result.json
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/local-pipeline-walk-r2.stdout.txt
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/pipeline-course-seed-r12.txt
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/r28_r29_catalog_reconciliation_2026-10-11.md
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/site-out-r41-verify.log
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-compare-and-pipeline-r70/H3-UAT-049-desktop.png
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-compare-and-pipeline-r70/H3-UAT-049-desktop.webm
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-compare-and-pipeline-r70/H3-UAT-049-mobile.png
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-compare-and-pipeline-r70/H3-UAT-049-tablet.png
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-compare-and-pipeline-r70/H3-UAT-064-desktop.png
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-compare-and-pipeline-r70/H3-UAT-064-mobile.png
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-compare-and-pipeline-r70/H3-UAT-064-tablet.png
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-compare-and-pipeline-r70/h3-expanded-uat-artifact-hashes.json
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-compare-and-pipeline-r70/h3-expanded-uat-matrix.json
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-compare-missing-location-r63/h3-expanded-uat-matrix.json
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-compare-missing-location-r64/h3-expanded-uat-matrix.json
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-compare-regression-r65/h3-expanded-uat-matrix.json
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-compare-regression-r66/h3-expanded-uat-matrix.json
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-compare-regression-r68/h3-expanded-uat-matrix.json
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-functional-targeted-r41-command.log
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-functional-targeted-r41-runner-exit.txt
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-functional-targeted-r41/H3-UAT-040-desktop.png
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-functional-targeted-r41/H3-UAT-040-mobile.png
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-functional-targeted-r41/H3-UAT-040-tablet.png
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-functional-targeted-r41/h3-expanded-uat-artifact-hashes.json
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-functional-win-access-r33/h3-expanded-uat-executions.json
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-public-inventory-r142/h3-expanded-uat-executions.json
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-static-details-r117/h3-expanded-uat-manifest.json
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-static-details-r119/h3-expanded-uat-manifest.json
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-static-details-r71/h3-expanded-uat-artifact-hashes.json
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-static-details-r71/h3-expanded-uat-matrix.json
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-static-details-r72/H3-UAT-065-desktop.png
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-static-details-r72/H3-UAT-065-mobile.png
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-static-details-r72/H3-UAT-065-tablet.png
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-static-details-r72/h3-expanded-uat-artifact-hashes.json
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-static-details-r72/h3-expanded-uat-manifest.json
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/uat-static-details-r72/h3-expanded-uat-matrix.json
.context/evidencia/h3req1_g09_uat_2026-10-10_r4/windows-local-access-r1.md
.context/evidencia/h3req1_g09_uat_resume_runner_r2.sh
.context/evidencia/h3req1_g10_credential_scan_r180_2026-10-12.txt
.context/evidencia/h3req1_g10_scope_allowlist_check_r180.py
.context/evidencia/h3req1_g10_security_audit_stage2_2026-10-12.patch
.context/evidencia/h3req1_g10_security_audit_stage2_2026-10-12_r8.patch
.context/evidencia/h3req1_g10_transition_check_r180.py
.context/evidencia/h3req1_pr_scope_manifest_2026-10-11.json
.context/evidencia/h3req1_pr_scope_manifest_2026-10-11_r2.json
.context/evidencia/h3req1_pr_scope_manifest_2026-10-11_r3.json
.context/evidencia/h3req1_pr_scope_manifest_2026-10-11_r4.json
.context/evidencia/h3req1_pr_scope_manifest_2026-10-11_r5.json
.context/evidencia/h3req1_pr_scope_manifest_2026-10-11_r6.json
.context/evidencia/h3req1_pr_scope_manifest_2026-10-12_r7.json
.context/evidencia/h3req1_pr_scope_manifest_2026-10-13_r12_docs.json
.context/evidencia/h3req1_pr_scope_manifest_2026-10-13_r14_reconciled.json
.context/evidencia/h3req1_reconciliation_checks_2026-10-13_r14.txt
.context/evidencia/h3req1_reconciliation_independent_review_2026-10-13_r14.txt
.context/evidencia/h3req1_g10_scope_scan_r181_2026-10-12.txt
.context/evidencia/h3req1_remote_preparation_checks_2026-10-13_r15.txt
.context/evidencia/h3req1_remote_preparation_independent_review_2026-10-13_r15.txt
.context/evidencia/h3req1_remote_preparation_manifest_2026-10-13_r15.json
.context/evidencia/h3req1_remote_preparation_checks_2026-10-14_r16.txt
.context/evidencia/h3req1_remote_preparation_independent_review_2026-10-14_r16.txt
.context/evidencia/h3req1_remote_preparation_manifest_2026-10-14_r16.json
.context/evidencia/h3req1_remote_preparation_checks_2026-10-14_r17.txt
.context/evidencia/h3req1_remote_preparation_independent_review_2026-10-14_r17.txt
.context/evidencia/h3req1_pr_scope_manifest_2026-10-14_r17_reconciled.json
.context/evidencia/h3req1_g10_remote_preparation_2026-10-14_r18.md
.context/evidencia/h3req1_development_integration_package_2026-10-14_r18.md
.context/evidencia/h3req1_pr_body_draft_local_review_2026-10-14_r18.md
.context/evidencia/h3req1_remote_preparation_checks_2026-10-14_r18.txt
.context/evidencia/h3req1_remote_preparation_independent_review_2026-10-14_r18.txt
.context/evidencia/h3req1_pr_scope_manifest_2026-10-14_r18_reconciled.json
.context/evidencia/h3req1_g10_remote_preparation_2026-10-18_r19.md
.context/evidencia/h3req1_development_integration_package_2026-10-18_r19.md
.context/evidencia/h3req1_pr_body_draft_local_review_2026-10-18_r19.md
.context/evidencia/h3req1_remote_preparation_checks_2026-10-18_r19.txt
.context/evidencia/h3req1_remote_preparation_independent_review_2026-10-18_r19.txt
.context/evidencia/h3req1_pr_scope_manifest_2026-10-18_r19_reconciled.json
.context/evidencia/h3req1_pr_scope_manifest_2026-10-19_r19_pwi_r3_reconciled.json
.context/evidencia/h3req1_visual_evidence_redaction_2026-10-18_r19.md
.context/evidencia/h3req1_g08_credentials_contract_r159_focused.log
.context/evidencia/h3req1_g08_current_pytest_r160.log
.context/evidencia/h3req1_g08_final_2026-10-10_r2/h3req1_g08_app_regressions_inputs_r1.sha256
.context/evidencia/h3req1_g08_final_2026-10-10_r2/quota-uat.out
.context/evidencia/h3req1_g09_onboarding_2026-10-11_r7/source-provenance-r7/source-inputs-r7.sha256
.context/operaciones/h3req1_ci_bootstrap_package_2026-10-08.md
.context/operaciones/h3req1_cierre_dependencias_wsl_y_ci_2026-10-08.md
.context/operaciones/h3req1_matriz_aceptacion_funcional_local_2026-10-10.md
.context/operaciones/h3req1_paquete_consolidado_cierre_local_luna_2026-10-08.md
.context/operaciones/jit_h3req1_candidate_v3_npm_audit_classifier_v2_fixed_capture_once_2026-10-09.md
.context/operaciones/jit_h3req1_candidate_v3_npm_audit_classifier_v2_once_2026-10-09.md
.context/operaciones/jit_h3req1_candidate_v3_npm_audit_classifier_v3_once_2026-10-09.md
.context/operaciones/jit_h3req1_candidate_v3_npm_audit_classifier_v4_once_2026-10-09.md
.context/operaciones/jit_h3req1_candidate_v3_npm_audit_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_candidate_cleanup_v6_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_candidate_cutover_v4_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_candidate_cutover_v5_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_candidate_rebuild_cutover_2026-10-09.md
.context/operaciones/jit_h3req1_docker_candidate_rebuild_cutover_dispatch_v2_2026-10-09.md
.context/operaciones/jit_h3req1_docker_candidate_rebuild_cutover_dispatch_v3_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_attestation_once_2026-10-08.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_classifier_v2_and_r9_once_2026-10-08.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_classifier_v2_fix_and_r9_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_classifier_v2_pin_corrected_and_r9_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_classifier_v2_synthetic_diagnostic_and_r9_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_classifier_v3_main_assertion_and_r9_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_classifier_v4_and_r9_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_classifier_v4_fix_and_r9_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_error_classification_once_2026-10-08.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_image_read_classifier_v9_bash_dispatch_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_image_read_classifier_v9_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_image_template_field_isolation_v10_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_socket_classifier_v1_and_r9_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_socket_classifier_v2_and_r9_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_socket_classifier_v3_escalated_and_r9_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_split_pair_v7_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_template_expression_probe_v8_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_template_nil_safe_v5_r9_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_template_smoke_classified_v7_r9_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_template_smoke_v6_r9_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_tmpfs_pair_diagnostic_v8_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_v10_gated_read_and_r9_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_v12_template_variant_and_r9_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_v13_label_classifier_then_r9_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_v14_output_capture_then_r9_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_v15_minimal_subset_diagnostic_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_v15_output_contract_v2_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_v15_output_contract_v2_tty_retry_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_f1_v15_output_contract_v3_once_2026-10-09.md
.context/operaciones/jit_h3req1_docker_desktop_wsl_output_capture_once_2026-10-08.md
.context/operaciones/jit_h3req1_editorial_atomicity_pg17_once_2026-10-09.md
.context/operaciones/jit_h3req1_editorial_atomicity_pg17_version_classifier_v2_once_2026-10-09.md
.context/operaciones/jit_h3req1_g03_r9_actionlint_continuation_v1_once_2026-10-09.md
.context/operaciones/jit_h3req1_g03_r9_actionlint_continuation_v2_once_2026-10-09.md
.context/operaciones/jit_h3req1_g03_r9_actionlint_continuation_v3_once_2026-10-09.md
.context/operaciones/jit_h3req1_g03_r9_actionlint_continuation_v4_once_2026-10-09.md
.context/operaciones/jit_h3req1_g03_r9_candidate_v4_once_2026-10-09.md
.context/operaciones/jit_h3req1_g03_r9_image_read_classified_v7_once_2026-10-10.md
.context/operaciones/jit_h3req1_g03_r9_output_capture_v6_once_2026-10-10.md
.context/operaciones/jit_h3req1_g03_r9_shellcheck_continuation_v5_once_2026-10-09.md
.context/operaciones/jit_h3req1_g03_r9_shellcheck_diagnostic_v1_once_2026-10-09.md
.context/operaciones/jit_h3req1_g03_r9_shellcheck_diagnostic_v2_once_2026-10-09.md
.context/operaciones/jit_h3req1_g03_r9_tsc_diagnostic_continuation_v1_once_2026-10-10.md
.context/operaciones/jit_h3req1_g03_r9_tsc_project_config_v1_once_2026-10-10.md
.context/operaciones/jit_h3req1_g03_r9_tsc_project_config_v2_once_2026-10-10.md
.context/operaciones/jit_h3req1_peer_phase_diagnostic_once_2026-10-08.md
.context/operaciones/jit_h3req1_peer_substep_diag_once_2026-10-08.md
.context/operaciones/jit_h3req1_pg17_pinned_image_version_once_2026-10-09.md
.context/operaciones/manifest_h3req1_editorial_atomicity_pg17_2026-10-09.sha256
.context/operaciones/manifiesto_jit_h3_close03_f1_diagnostic_f2d_2026-10-08_v1_pre_r4.md
.context/operaciones/manifiesto_jit_h3_g03_local_validation_r9_2026-10-08.md
.context/seguimiento/plantilla_pr_historica_2026-09-24.md
.github/workflows/production_canary.yml
scripts/core/certification_canary_manifest.py
scripts/core/certification_canary_state.py
scripts/core/production_canary_manifest.py
scripts/core/production_canary_source_preflight.py
scripts/core/production_canary_state.py
scripts/shared/roi_engine.py
tests/h3_local_uat_http_diagnostics.test.mjs
tests/h3_local_uat_sanitizer.test.mjs
tests/h3req1-c03-bootstrap/deno.lock
tests/h3req1-c03-integrated-r49.sha256
tests/h3req1-c03-integrated-r51.sha256
tests/h3req1-c03-integrated-r6.sha256
tests/h3req1-c03-source-snapshot-s16.sha256
tests/h3req1-c03-startup-runtime-s15.sha256
tests/h3req1-c03-startup-smoke-s3-resume-s4.sha256
tests/h3req1-c03-startup-smoke-s3.sha256
tests/h3req1-c03-startup-smoke-s5.sha256
tests/h3req1-c03-startup-smoke-s6.sha256
tests/h3req1-c03-startup-source-s1-v3.sha256
tests/h3req1-c03-startup-source-s1-v4.sha256
tests/h3req1-c03-startup-source-s1-v8.sha256
tests/h3req1_c03_atomicity_pg17/read_pinned_image_version_once.sh
tests/h3req1_c03_atomicity_pg17/run_editorial_atomicity_once.sh
tests/h3req1_c03_atomicity_pg17/run_editorial_atomicity_v2_once.sh
tests/h3req1_c03_atomicity_pg17/run_editorial_atomicity_v3_once.sh
tests/h3req1_c03_atomicity_pg17/run_editorial_atomicity_v4_once.sh
tests/h3req1_c03_atomicity_pg17/run_editorial_atomicity_v5_once.sh
tests/h3req1_c03_atomicity_pg17/run_editorial_atomicity_v6_once.sh
tests/h3req1_c03_edge_transport_probe_r20.sh
tests/h3req1_c03_edge_transport_probe_r21.sh
tests/h3req1_c03_edge_transport_probe_r22.sh
tests/h3req1_c03_edge_transport_probe_r23.sh
tests/h3req1_c03_edge_transport_probe_r24.sh
tests/h3req1_c03_integrated_diagnostic_r10.sh
tests/h3req1_c03_integrated_diagnostic_r11_v14_comparator.sh
tests/h3req1_c03_integrated_diagnostic_r12_schema_dump.sh
tests/h3req1_c03_integrated_drill_r10.sh
tests/h3req1_c03_integrated_drill_r10_contract.test.mjs
tests/h3req1_c03_integrated_drill_r11.sh
tests/h3req1_c03_integrated_drill_r11_contract.test.mjs
tests/h3req1_c03_integrated_drill_r12.sh
tests/h3req1_c03_integrated_drill_r12_contract.test.mjs
tests/h3req1_c03_integrated_drill_r13.sh
tests/h3req1_c03_integrated_drill_r13_contract.test.mjs
tests/h3req1_c03_integrated_drill_r14.sh
tests/h3req1_c03_integrated_drill_r14_contract.test.mjs
tests/h3req1_c03_integrated_drill_r15.sh
tests/h3req1_c03_integrated_drill_r15_contract.test.mjs
tests/h3req1_c03_integrated_drill_r16.sh
tests/h3req1_c03_integrated_drill_r16_contract.test.mjs
tests/h3req1_c03_integrated_drill_r17.sh
tests/h3req1_c03_integrated_drill_r17_contract.test.mjs
tests/h3req1_c03_integrated_drill_r18.sh
tests/h3req1_c03_integrated_drill_r18_contract.test.mjs
tests/h3req1_c03_integrated_drill_r19.sh
tests/h3req1_c03_integrated_drill_r19_contract.test.mjs
tests/h3req1_c03_integrated_drill_r20.sh
tests/h3req1_c03_integrated_drill_r20_contract.test.mjs
tests/h3req1_c03_integrated_drill_r21.sh
tests/h3req1_c03_integrated_drill_r21_contract.test.mjs
tests/h3req1_c03_integrated_drill_r22.sh
tests/h3req1_c03_integrated_drill_r22_contract.test.mjs
tests/h3req1_c03_integrated_drill_r23.sh
tests/h3req1_c03_integrated_drill_r23_contract.test.mjs
tests/h3req1_c03_integrated_drill_r24.sh
tests/h3req1_c03_integrated_drill_r24_contract.test.mjs
tests/h3req1_c03_integrated_drill_r25.sh
tests/h3req1_c03_integrated_drill_r25_contract.test.mjs
tests/h3req1_c03_integrated_drill_r26.sh
tests/h3req1_c03_integrated_drill_r26_contract.test.mjs
tests/h3req1_c03_integrated_drill_r27.sh
tests/h3req1_c03_integrated_drill_r27_contract.test.mjs
tests/h3req1_c03_integrated_drill_r28.sh
tests/h3req1_c03_integrated_drill_r28_contract.test.mjs
tests/h3req1_c03_integrated_drill_r29.sh
tests/h3req1_c03_integrated_drill_r29_contract.test.mjs
tests/h3req1_c03_integrated_drill_r30.sh
tests/h3req1_c03_integrated_drill_r30_contract.test.mjs
tests/h3req1_c03_integrated_drill_r31.sh
tests/h3req1_c03_integrated_drill_r31_contract.test.mjs
tests/h3req1_c03_integrated_drill_r32.sh
tests/h3req1_c03_integrated_drill_r32_contract.test.mjs
tests/h3req1_c03_integrated_drill_r33.sh
tests/h3req1_c03_integrated_drill_r33_contract.test.mjs
tests/h3req1_c03_integrated_drill_r34.sh
tests/h3req1_c03_integrated_drill_r34_contract.test.mjs
tests/h3req1_c03_integrated_drill_r35.sh
tests/h3req1_c03_integrated_drill_r35_contract.test.mjs
tests/h3req1_c03_integrated_drill_r36.sh
tests/h3req1_c03_integrated_drill_r36_contract.test.mjs
tests/h3req1_c03_integrated_drill_r37.sh
tests/h3req1_c03_integrated_drill_r37_contract.test.mjs
tests/h3req1_c03_integrated_drill_r38.sh
tests/h3req1_c03_integrated_drill_r38_contract.test.mjs
tests/h3req1_c03_integrated_drill_r39.sh
tests/h3req1_c03_integrated_drill_r39_contract.test.mjs
tests/h3req1_c03_integrated_drill_r40.sh
tests/h3req1_c03_integrated_drill_r40_contract.test.mjs
tests/h3req1_c03_integrated_drill_r41.sh
tests/h3req1_c03_integrated_drill_r41_contract.test.mjs
tests/h3req1_c03_integrated_drill_r42.sh
tests/h3req1_c03_integrated_drill_r42_contract.test.mjs
tests/h3req1_c03_integrated_drill_r43.sh
tests/h3req1_c03_integrated_drill_r43_contract.test.mjs
tests/h3req1_c03_integrated_drill_r44.sh
tests/h3req1_c03_integrated_drill_r44_contract.test.mjs
tests/h3req1_c03_integrated_drill_r45.sh
tests/h3req1_c03_integrated_drill_r45_contract.test.mjs
tests/h3req1_c03_integrated_drill_r46.sh
tests/h3req1_c03_integrated_drill_r46_contract.test.mjs
tests/h3req1_c03_integrated_drill_r47.sh
tests/h3req1_c03_integrated_drill_r47_contract.test.mjs
tests/h3req1_c03_integrated_drill_r48.sh
tests/h3req1_c03_integrated_drill_r48_contract.test.mjs
tests/h3req1_c03_integrated_drill_r49.sh
tests/h3req1_c03_integrated_drill_r49_contract.test.mjs
tests/h3req1_c03_integrated_drill_r5.sh
tests/h3req1_c03_integrated_drill_r50.sh
tests/h3req1_c03_integrated_drill_r50_contract.test.mjs
tests/h3req1_c03_integrated_drill_r51.sh
tests/h3req1_c03_integrated_drill_r51_contract.test.mjs
tests/h3req1_c03_integrated_drill_r5_contract.test.mjs
tests/h3req1_c03_integrated_drill_r6.sh
tests/h3req1_c03_integrated_drill_r6_contract.test.mjs
tests/h3req1_c03_integrated_drill_r7.sh
tests/h3req1_c03_integrated_drill_r7_contract.test.mjs
tests/h3req1_c03_integrated_drill_r8.sh
tests/h3req1_c03_integrated_drill_r8_contract.test.mjs
tests/h3req1_c03_integrated_drill_r9.sh
tests/h3req1_c03_integrated_drill_r9_contract.test.mjs
tests/h3req1_c03_login_result.mjs
tests/h3req1_c03_r10_diag/inputs.sha256
tests/h3req1_c03_r10_diag/integrated_diagnostic_contract.test.mjs
tests/h3req1_c03_r10_diag/postgres_log_classifier.test.mjs
tests/h3req1_c03_r10_diag/postgres_version_classifier.sh
tests/h3req1_c03_r10_diag/postgres_version_classifier.test.sh
tests/h3req1_c03_r10_diag/source_snapshot_verifier.test.mjs
tests/h3req1_c03_r10_diag/v14_comparator_contract.test.mjs
tests/h3req1_c03_r12_diag/schema_dump_classifier.test.mjs
tests/h3req1_c03_source_snapshot_f1_v2.sh
tests/h3req1_c03_source_snapshot_f1_v3.sh
tests/h3req1_c03_source_snapshot_projection_v2.sh
tests/h3req1_c03_source_snapshot_s10.sh
tests/h3req1_c03_source_snapshot_s11.sh
tests/h3req1_c03_source_snapshot_s12.sh
tests/h3req1_c03_source_snapshot_s13.sh
tests/h3req1_c03_source_snapshot_s14.sh
tests/h3req1_c03_source_snapshot_s15.sh
tests/h3req1_c03_source_snapshot_s16.sh
tests/h3req1_c03_source_snapshot_s17.sh
tests/h3req1_c03_source_snapshot_s17_recovery_selftest.sh
tests/h3req1_c03_source_snapshot_s18.sh
tests/h3req1_c03_source_snapshot_s9.sh
tests/h3req1_c03_startup_output_filter_s6.sh
tests/h3req1_c03_startup_output_filter_s7.sh
tests/h3req1_c03_startup_output_filter_s8.sh
tests/h3req1_c03_startup_runtime_contract_s15.test.mjs
tests/h3req1_c03_startup_runtime_diagnostic_s12.sh
tests/h3req1_c03_startup_runtime_diagnostic_s13.sh
tests/h3req1_c03_startup_runtime_diagnostic_s14.sh
tests/h3req1_c03_startup_runtime_diagnostic_s15.sh
tests/h3req1_c03_startup_runtime_diagnostic_s16.sh
tests/h3req1_c03_startup_runtime_recovery_s13_selftest.sh
tests/h3req1_c03_startup_runtime_recovery_s14_selftest.sh
tests/h3req1_c03_startup_runtime_recovery_s15_selftest.sh
tests/h3req1_c03_startup_smoke_s10.sh
tests/h3req1_c03_startup_smoke_s11.sh
tests/h3req1_c03_startup_smoke_s2.sh
tests/h3req1_c03_startup_smoke_s3.sh
tests/h3req1_c03_startup_smoke_s3_resume_s4.sh
tests/h3req1_c03_startup_smoke_s5.sh
tests/h3req1_c03_startup_smoke_s6.sh
tests/h3req1_c03_startup_smoke_s7.sh
tests/h3req1_c03_startup_smoke_s8.sh
tests/h3req1_c03_startup_smoke_s9.sh
tests/h3req1_docker_peer_substep_diag/classifier_synthetic_runner_v2.py
tests/h3req1_docker_peer_substep_diag/classifier_synthetic_runner_v3.py
tests/h3req1_docker_peer_substep_diag/classifier_synthetic_runner_v4.py
tests/h3req1_docker_peer_substep_diag/classifier_synthetic_runner_v5.py
tests/h3req1_docker_peer_substep_diag/classifier_synthetic_runner_v6.py
tests/h3req1_docker_peer_substep_diag/classifier_synthetic_runner_v7.py
tests/h3req1_docker_peer_substep_diag/classifier_synthetic_runner_v7_split_pair.py
tests/h3req1_docker_peer_substep_diag/docker_candidate_cleanup_v6.sh
tests/h3req1_docker_peer_substep_diag/docker_candidate_cutover_v4.sh
tests/h3req1_docker_peer_substep_diag/docker_candidate_cutover_v5.sh
tests/h3req1_docker_peer_substep_diag/docker_candidate_dispatch_v2.sh
tests/h3req1_docker_peer_substep_diag/docker_candidate_dispatch_v3.sh
tests/h3req1_docker_peer_substep_diag/r9_tsc_config_filter_v1.js
tests/h3req1_docker_peer_substep_diag/r9_tsc_config_filter_v2.js
tests/h3req1_docker_peer_substep_diag/run-in-container-r9-sanitized.sh
tests/h3req1_docker_peer_substep_diag/run-r9-actionlint-continuation-v1.sh
tests/h3req1_docker_peer_substep_diag/run-r9-actionlint-continuation-v2.sh
tests/h3req1_docker_peer_substep_diag/run-r9-actionlint-continuation-v3.sh
tests/h3req1_docker_peer_substep_diag/run-r9-actionlint-continuation-v4.sh
tests/h3req1_docker_peer_substep_diag/run-r9-actionlint-inner-v1.sh
tests/h3req1_docker_peer_substep_diag/run-r9-actionlint-inner-v2.sh
tests/h3req1_docker_peer_substep_diag/run-r9-r3-sanitized.sh
tests/h3req1_docker_peer_substep_diag/run-r9-r4-candidate-image-sanitized.sh
tests/h3req1_docker_peer_substep_diag/run-r9-shellcheck-continuation-inner-v3.sh
tests/h3req1_docker_peer_substep_diag/run-r9-shellcheck-continuation-v5.sh
tests/h3req1_docker_peer_substep_diag/run-r9-shellcheck-diagnostic-inner-v1.sh
tests/h3req1_docker_peer_substep_diag/run-r9-shellcheck-diagnostic-v1.sh
tests/h3req1_docker_peer_substep_diag/run-r9-shellcheck-diagnostic-v2-inner.sh
tests/h3req1_docker_peer_substep_diag/run-r9-shellcheck-diagnostic-v2.sh
tests/h3req1_docker_peer_substep_diag/run-r9-tsc-heap-continuation-host-v1.sh
tests/h3req1_docker_peer_substep_diag/run-r9-tsc-heap-continuation-inner-v1.sh
tests/h3req1_docker_peer_substep_diag/run_host_admin_once.sh
tests/h3req1_docker_peer_substep_diag/run_r9_tsc_diagnostic_dispatch_v1.sh
tests/h3req1_docker_peer_substep_diag/run_r9_tsc_diagnostic_host_v1.sh
tests/h3req1_docker_peer_substep_diag/run_r9_tsc_diagnostic_inner_v1.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_desktop_attestation_once.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_f1_classifier_v2_then_r9_once.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_f1_classifier_v3_assertions_then_r9_once.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_f1_classifier_v4_then_r9_once.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_f1_classifier_v5_then_r9_once.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_f1_classifier_v6_then_r9_once.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_f1_read_classification_once.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_f1_read_classification_v2_once.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_f1_socket_classifier_v1_then_r9_once.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_f1_socket_classifier_v2_then_r9_once.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_f1_socket_classifier_v3_then_r9_once.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_f1_split_pair_v7_once.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_f1_split_pair_v7_then_r9_once.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_f1_template_expression_probe_v10_once.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_f1_template_expression_probe_v8_once.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_f1_template_expression_probe_v9_once.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_f1_template_smoke_v7_then_r9_once.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_f1_v11_then_r9_once.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_f1_v12_then_r9_once.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_f1_v13_label_classifier_then_r9_once.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_f1_v14_output_capture_then_r9_once.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_f1_v15_minimal_subset_diagnostic_consumed_v1.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_f1_v15_minimal_subset_diagnostic_once.sh
tests/h3req1_docker_peer_substep_diag/run_wsl_f1_v15_output_contract_v3_once.sh
tests/h3req1_docker_peer_substep_diag/template_expression_probe_runner_v10.py
tests/h3req1_docker_peer_substep_diag/template_expression_probe_runner_v8.py
tests/h3req1_docker_peer_substep_diag/template_expression_probe_runner_v9.py
tests/h3req1_docker_peer_substep_diag/v3_npm_audit/run_candidate_npm_audit_v3_once.sh
tests/h3req1_docker_peer_substep_diag/v3_npm_audit_classifier_v2/run_candidate_npm_audit_classifier_v2_once.sh
tests/h3req1_docker_peer_substep_diag/v3_npm_audit_classifier_v3/run_candidate_npm_audit_classifier_v3_once.sh
tests/h3req1_docker_peer_substep_diag/v8_tmpfs_pair/run_wsl_f1_tmpfs_pair_diagnostic_v8_once.sh
tests/sql/h3_uat_functional_catalog_seed.sql
tests/sql/h3_uat_pipeline_course_seed.sql
tests/sql/h3_uat_synthetic_identity_fixup.sql
tests/sql/h3req1_c03_integrated_extension_setup_r10.sql
tests/sql/h3req1_c03_integrated_extension_setup_r11.sql
tests/sql/h3req1_c03_integrated_extension_setup_r12.sql
tests/sql/h3req1_c03_integrated_extension_setup_r13.sql
tests/sql/h3req1_pipeline_persistence_recovery_pg17_r1.sql
tests/sql/h3req1_pipeline_postgrest_pg17_setup_r1.sql
tests/sql/run_h3req1_pipeline_persistence_recovery_pg17_r1.sh
tests/sql/run_h3req1_pipeline_postgrest_pg17_r1.sh
tests/test_h3req1_c03_source_snapshot_projection_v2.sh
web/src/components/AdminCourseQueue.tsx
web/src/components/courses/CoursePublicRenderer.tsx
web/src/components/ui/badge.tsx
web/src/components/ui/button.tsx
web/src/components/ui/card.tsx
web/src/components/ui/input.tsx
web/src/components/ui/label.tsx
web/src/components/ui/select.tsx
web/src/lib/password-policy.ts
web/src/lib/utils.ts
.context/evidencia/h3_admin_email_header_local_cycle_2026-10-01.md
.context/evidencia/h3_course_editorial_local_cycle_2026-10-01.md
.context/evidencia/h3_invite_normal_preflight_2026-10-01.md
.context/evidencia/h3req1_activity_cookie_session_binding_2026-10-10.md
.context/evidencia/h3req1_analisis_sesion_01a11a7e_2026-10-08.md
.context/evidencia/h3req1_bff_local_cycle_2026-10-02.md
.context/evidencia/h3req1_bff_validation_access_2026-10-08.md
.context/evidencia/h3req1_c03_classifier_v2_assertion_failure_2026-10-09.md
.context/evidencia/h3req1_c03_classifier_v2_synthetic_runtime_failure_2026-10-09.md
.context/evidencia/h3req1_c03_classifier_v4_fix_f1_container_inspect_template_failure_2026-10-09.md
.context/evidencia/h3req1_c03_classifier_v4_review_and_prep_2026-10-09.md
.context/evidencia/h3req1_c03_classifier_v4_synthetic_output_mismatch_2026-10-09.md
.context/evidencia/h3req1_c03_d3_create_start_failure_reconciliation_2026-10-07.md
.context/evidencia/h3req1_c03_d4_metadata_mismatch_reconciliation_2026-10-07.md
.context/evidencia/h3req1_c03_d4_metadata_read_2026-10-07_j3.md
.context/evidencia/h3req1_c03_edge_transport_r20_r24_result_2026-10-10.md
.context/evidencia/h3req1_c03_engine_unavailable_and_socket_classifier_prep_2026-10-09.md
.context/evidencia/h3req1_c03_f1_classifier_v2_pin_mismatch_2026-10-09.md
.context/evidencia/h3req1_c03_f1_classifier_v2_synthetic_failure_2026-10-09.md
.context/evidencia/h3req1_c03_f1_daemon_diagnostic_f2b_2026-10-08.md
.context/evidencia/h3req1_c03_f1_daemon_diagnostic_f2c_2026-10-08.md
.context/evidencia/h3req1_c03_f1_daemon_diagnostic_f2d_2026-10-08.md
.context/evidencia/h3req1_c03_f2b_diagnostic_static_review_2026-10-08.md
.context/evidencia/h3req1_c03_f2c_diagnostic_static_review_2026-10-08.md
.context/evidencia/h3req1_c03_f2d_diagnostic_static_review_2026-10-08.md
.context/evidencia/h3req1_c03_f2d_diagnostic_static_review_r2_2026-10-08.md
.context/evidencia/h3req1_c03_integrated_network_cleanup_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_protocol_preflight_2026-10-05.md
.context/evidencia/h3req1_c03_integrated_r10_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r11_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r13_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r14_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r14_result_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r15_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r15_result_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r15_static_validation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r16_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r16_result_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r16_static_validation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r17_network_inventory_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r17_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r17_result_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r18_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r18_result_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r19_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r19_result_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r20_result_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r21_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r21_result_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r22_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r22_r23_diagnostics_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r35_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r36_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r37_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r38_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r39_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r40_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r41_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r42_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r43_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r44_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r45_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r46_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r49_compatibility_check_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r49_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r50_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r51_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r5_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r6_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r7_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r8_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_integrated_r9_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_r34_resource_inventory_2026-10-10.md
.context/evidencia/h3req1_c03_r35_resource_inventory_2026-10-10.md
.context/evidencia/h3req1_c03_r36_resource_inventory_2026-10-10.md
.context/evidencia/h3req1_c03_r37_resource_inventory_2026-10-10.md
.context/evidencia/h3req1_c03_r38_resource_inventory_2026-10-10.md
.context/evidencia/h3req1_c03_r39_resource_inventory_2026-10-10.md
.context/evidencia/h3req1_c03_r40_resource_inventory_2026-10-10.md
.context/evidencia/h3req1_c03_r41_resource_inventory_2026-10-10.md
.context/evidencia/h3req1_c03_r42_resource_inventory_2026-10-10.md
.context/evidencia/h3req1_c03_r43_result_inventory_2026-10-10.md
.context/evidencia/h3req1_c03_r44_result_inventory_2026-10-10.md
.context/evidencia/h3req1_c03_r45_result_inventory_2026-10-10.md
.context/evidencia/h3req1_c03_r46_result_inventory_2026-10-10.md
.context/evidencia/h3req1_c03_snapshot_d3_create_failure_inspect_2026-10-07.md
.context/evidencia/h3req1_c03_snapshot_d3_state_error_read_2026-10-07_j2.md
.context/evidencia/h3req1_c03_snapshot_diagnostic_2026-10-07_d3.md
.context/evidencia/h3req1_c03_snapshot_diagnostic_2026-10-07_d4.md
.context/evidencia/h3req1_c03_socket_classifier_v1_failure_and_v2_prep_2026-10-09.md
.context/evidencia/h3req1_c03_socket_classifier_v3_assertion_reporter_failure_2026-10-09.md
.context/evidencia/h3req1_c03_socket_connect_eperm_and_escalated_probe_prep_2026-10-09.md
.context/evidencia/h3req1_c03_source_snapshot_2026-10-07_f1.md
.context/evidencia/h3req1_c03_source_snapshot_2026-10-10_s10.md
.context/evidencia/h3req1_c03_source_snapshot_2026-10-10_s11.md
.context/evidencia/h3req1_c03_source_snapshot_2026-10-10_s12.md
.context/evidencia/h3req1_c03_source_snapshot_2026-10-10_s13.md
.context/evidencia/h3req1_c03_source_snapshot_2026-10-10_s14.md
.context/evidencia/h3req1_c03_source_snapshot_2026-10-10_s15.md
.context/evidencia/h3req1_c03_source_snapshot_2026-10-10_s16.md
.context/evidencia/h3req1_c03_source_snapshot_2026-10-10_s17.md
.context/evidencia/h3req1_c03_source_snapshot_2026-10-10_s18.md
.context/evidencia/h3req1_c03_source_snapshot_2026-10-10_s9.md
.context/evidencia/h3req1_c03_source_snapshot_2026-10-10_v2.md
.context/evidencia/h3req1_c03_source_snapshot_2026-10-10_v3.md
.context/evidencia/h3req1_c03_source_snapshot_f1_approval_2026-10-07.md
.context/evidencia/h3req1_c03_source_snapshot_f1_prestart_failure_reconciliation_2026-10-07.md
.context/evidencia/h3req1_c03_source_snapshot_f1_static_review_2026-10-07.md
.context/evidencia/h3req1_c03_source_snapshot_f2_static_review_2026-10-07.md
.context/evidencia/h3req1_c03_source_snapshot_s16_review_2026-10-10.md
.context/evidencia/h3req1_c03_source_snapshot_s17_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_startup_s12_diagnostic_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_startup_s13_diagnostic_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_startup_s14_diagnostic_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_startup_s15_correction_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_startup_s15_independent_review_2026-10-10.md
.context/evidencia/h3req1_c03_startup_s15_preparation_2026-10-10.md
.context/evidencia/h3req1_c03_startup_s16_preflight_2026-10-10.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-07_s1.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s11.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s11r2.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s12_diagnostic.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s13_diagnostic.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s14_diagnostic.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s15_diagnostic.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s16_diagnostic.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s2.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s2_diagnosis.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s3.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s3_diagnosis.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s4.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s4_diagnosis.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s5.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s5_diagnosis.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s6.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s6_diagnosis.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s7.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s8.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s8_diagnosis.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s8_preflight_failure.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s8_preparation.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s9.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s9_dispatch_failure.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s9_preflight1.md
.context/evidencia/h3req1_c03_startup_smoke_2026-10-10_s9_preparation.md
.context/evidencia/h3req1_c03_startup_smoke_s11_failure_and_correction_2026-10-10.md
.context/evidencia/h3req1_c03_v10_image_field_isolation_prep_2026-10-09.md
.context/evidencia/h3req1_c03_v10_image_template_field_isolation_result_2026-10-09.md
.context/evidencia/h3req1_c03_v11_combined_template_failure_2026-10-09.md
.context/evidencia/h3req1_c03_v11_f1_r9_preparation_2026-10-09.md
.context/evidencia/h3req1_c03_v12_synthetic_image_label_map_failure_2026-10-09.md
.context/evidencia/h3req1_c03_v12_template_variant_preparation_2026-10-09.md
.context/evidencia/h3req1_c03_v13_label_classifier_preparation_2026-10-09.md
.context/evidencia/h3req1_c03_v13_output_rejected_2026-10-09.md
.context/evidencia/h3req1_c03_v14_output_capture_preparation_2026-10-09.md
.context/evidencia/h3req1_c03_v14_template_field_interaction_failure_2026-10-09.md
.context/evidencia/h3req1_c03_v5_nil_safe_template_evaluation_failure_2026-10-09.md
.context/evidencia/h3req1_c03_v6_template_smoke_f1_reclassification_prep_2026-10-09.md
.context/evidencia/h3req1_c03_v6_template_smoke_inspect_failure_2026-10-09.md
.context/evidencia/h3req1_c03_v7_classified_template_smoke_prep_2026-10-09.md
.context/evidencia/h3req1_c03_v7_template_smoke_evaluation_failure_2026-10-09.md
.context/evidencia/h3req1_c03_v8_synthetic_image_read_failure_2026-10-09.md
.context/evidencia/h3req1_c03_v8_template_expression_probe_prep_2026-10-09.md
.context/evidencia/h3req1_c03_v9_image_read_classifier_prep_2026-10-09.md
.context/evidencia/h3req1_c03_v9_image_template_error_2026-10-09.md
.context/evidencia/h3req1_c03_v9_python_dispatch_failure_2026-10-09.md
.context/evidencia/h3req1_candidate_npm_audit_classifier_v3_preparation_2026-10-09.md
.context/evidencia/h3req1_ciclo_validacion_local_2026-10-10.md
.context/evidencia/h3req1_cierre_local_iterativo_2026-10-08.md
.context/evidencia/h3req1_corte_matriz_aceptacion_f1_2026-10-08.md
.context/evidencia/h3req1_desarrollo_existente_y_cierre_delta_2026-10-08.md
.context/evidencia/h3req1_development_candidate_cycle_2026-10-04.md
.context/evidencia/h3req1_development_integration_package_2026-10-13_r15.md
.context/evidencia/h3req1_development_integration_package_2026-10-14_r16.md
.context/evidencia/h3req1_development_integration_package_2026-10-14_r17_public_sanitized_r18.md
.context/evidencia/h3req1_diagnostic_ci_prep_2026-10-08.md
.context/evidencia/h3req1_docker_candidate_cutover_v4_preparation_2026-10-09.md
.context/evidencia/h3req1_documentacion_cierre_local_2026-10-13_r12.md
.context/evidencia/h3req1_documentacion_estructura_2026-10-12.md
.context/evidencia/h3req1_documentacion_integral_2026-10-12.md
.context/evidencia/h3req1_documentacion_navegacion_historica_2026-10-13_r13.md
.context/evidencia/h3req1_documentacion_semantica_reanudacion_2026-10-12.md
.context/evidencia/h3req1_editorial_atomicity_pg17_once_2026-10-09.md
.context/evidencia/h3req1_editorial_atomicity_pg17_preparation_2026-10-09.md
.context/evidencia/h3req1_editorial_atomicity_pg17_v2_once_2026-10-09.md
.context/evidencia/h3req1_editorial_atomicity_pg17_v2_preparation_2026-10-09.md
.context/evidencia/h3req1_estado_historico_2026-10-12_public_sanitized_r18.md
.context/evidencia/h3req1_g03_typegen_classifier_path_fix_2026-10-10.md
.context/evidencia/h3req1_g08_credential_history_scan_r174_2026-10-11.md
.context/evidencia/h3req1_g08_credential_tree_symlink_r175_2026-10-11.md
.context/evidencia/h3req1_g08_final_checks_reconciliation_2026-10-11.md
.context/evidencia/h3req1_g08_g09_closure_delta_r159_r169_2026-10-11.md
.context/evidencia/h3req1_g08_g09_current_candidate_r143_r144_2026-10-11.md
.context/evidencia/h3req1_g08_scanner_named_credentials_ci_allowlist_r176_2026-10-11.md
.context/evidencia/h3req1_g09_email_fallback_r170_r171_2026-10-11.md
.context/evidencia/h3req1_g09_email_fallback_r170_r173_2026-10-11.md
.context/evidencia/h3req1_g09_filters_windows_access_r24_r26_2026-10-11.md
.context/evidencia/h3req1_g09_final_review_r5_2026-10-11.md
.context/evidencia/h3req1_g09_local_acceptance_delta_r107_r108_2026-10-11.md
.context/evidencia/h3req1_g09_local_acceptance_delta_r113_r116_2026-10-11.md
.context/evidencia/h3req1_g09_local_acceptance_delta_r123_r126_2026-10-11.md
.context/evidencia/h3req1_g09_local_acceptance_delta_r127_r129_2026-10-11.md
.context/evidencia/h3req1_g09_local_acceptance_delta_r130_r133_2026-10-11.md
.context/evidencia/h3req1_g09_local_acceptance_delta_r135_r139_2026-10-11.md
.context/evidencia/h3req1_g09_local_acceptance_delta_r140_r142_2026-10-11.md
.context/evidencia/h3req1_g09_local_acceptance_delta_r58_2026-10-11.md
.context/evidencia/h3req1_g09_local_acceptance_delta_r64_r70_2026-10-11.md
.context/evidencia/h3req1_g09_local_acceptance_delta_r71_r72_2026-10-11.md
.context/evidencia/h3req1_g09_local_acceptance_delta_r73_2026-10-11.md
.context/evidencia/h3req1_g09_local_acceptance_delta_r74_2026-10-11.md
.context/evidencia/h3req1_g09_local_acceptance_delta_r75_2026-10-11.md
.context/evidencia/h3req1_g09_local_acceptance_delta_r76_2026-10-11.md
.context/evidencia/h3req1_g09_local_acceptance_delta_r77_r83_2026-10-11.md
.context/evidencia/h3req1_g09_local_acceptance_delta_r84_r90_2026-10-11.md
.context/evidencia/h3req1_g09_local_acceptance_delta_r91_2026-10-11.md
.context/evidencia/h3req1_g09_local_acceptance_delta_r92_r93_2026-10-11.md
.context/evidencia/h3req1_g09_local_acceptance_delta_r94_2026-10-11.md
.context/evidencia/h3req1_g09_local_acceptance_matrix_reconciliation_2026-10-11.md
.context/evidencia/h3req1_g09_local_close_r159_r171_2026-10-11.md
.context/evidencia/h3req1_g09_local_close_r159_r173_2026-10-11.md
.context/evidencia/h3req1_g09_local_close_r175_r177_2026-10-11.md
.context/evidencia/h3req1_g09_local_close_r178_2026-10-11.md
.context/evidencia/h3req1_g09_onboarding_r6_windows_access_2026-10-11.md
.context/evidencia/h3req1_g09_onboarding_r8_inv008_topology_2026-10-11.md
.context/evidencia/h3req1_g09_pg17_harness_2026-10-10_r1.md
.context/evidencia/h3req1_g09_security_review_r173_2026-10-11.md
.context/evidencia/h3req1_g09_uat_2026-10-11_r41_membership_keyboard.md
.context/evidencia/h3req1_g09_uat_r9_preparation_2026-10-10.md
.context/evidencia/h3req1_g09_uat_resume_failure_2026-10-10_r1.md
.context/evidencia/h3req1_g09_windows_access_combined_filters_r31_r33_2026-10-11.md
.context/evidencia/h3req1_g09_windows_loopback_r41_postflight_2026-10-11.md
.context/evidencia/h3req1_g10_bootstrap_transition_2026-10-12.md
.context/evidencia/h3req1_g10_bootstrap_transition_2026-10-12_r180.md
.context/evidencia/h3req1_g10_r8_review_corrections_r181_2026-10-12.md
.context/evidencia/h3req1_g10_remote_preparation_2026-10-13_r15.md
.context/evidencia/h3req1_g10_remote_preparation_2026-10-14_r16.md
.context/evidencia/h3req1_g10_remote_preparation_2026-10-14_r17_public_sanitized_r18.md
.context/evidencia/h3req1_h3_close03_integrated_preflight_2026-10-05.md
.context/evidencia/h3req1_helper_docker_fixture_2026-10-08.md
.context/evidencia/h3req1_historia_paths_local_2026-10-12.md
.context/evidencia/h3req1_maintenance_consumer_search_2026-10-12.md
.context/evidencia/h3req1_maintenance_static_inventory_2026-10-12.md
.context/evidencia/h3req1_npm_audit_classifier_v2_fixed_capture_once_2026-10-09.md
.context/evidencia/h3req1_peer_substep_diag_prep_2026-10-08.md
.context/evidencia/h3req1_pg17_and_npm_capture_execution_2026-10-09.md
.context/evidencia/h3req1_pg17_image_version_once_2026-10-09.md
.context/evidencia/h3req1_pg17_npm_v3_current_cycle_2026-10-09.md
.context/evidencia/h3req1_pg17_npm_v4_execution_and_preparation_2026-10-09.md
.context/evidencia/h3req1_pr_body_draft_local_review_2026-10-11.md
.context/evidencia/h3req1_pr_body_draft_local_review_2026-10-11_r2.md
.context/evidencia/h3req1_pr_body_draft_local_review_2026-10-11_r3.md
.context/evidencia/h3req1_pr_body_draft_local_review_2026-10-11_r4.md
.context/evidencia/h3req1_pr_body_draft_local_review_2026-10-11_r5.md
.context/evidencia/h3req1_pr_body_draft_local_review_2026-10-11_r6.md
.context/evidencia/h3req1_pr_body_draft_local_review_2026-10-12_r7.md
.context/evidencia/h3req1_pr_body_draft_local_review_2026-10-12_r8.md
.context/evidencia/h3req1_pr_body_draft_local_review_2026-10-12_r9_docs.md
.context/evidencia/h3req1_pr_body_draft_local_review_2026-10-13_r12_docs.md
.context/evidencia/h3req1_pr_body_draft_local_review_2026-10-13_r13_docs.md
.context/evidencia/h3req1_pr_body_draft_local_review_2026-10-13_r14_reconciled.md
.context/evidencia/h3req1_pr_body_draft_local_review_2026-10-13_r15_remote_prep.md
.context/evidencia/h3req1_pr_body_draft_local_review_2026-10-14_r16.md
.context/evidencia/h3req1_pr_body_draft_local_review_2026-10-14_r17_public_sanitized_r18.md
.context/evidencia/h3req1_readiness_continuation_2026-10-03.md
.context/evidencia/h3req1_reclasificacion_componentes_web_2026-10-13_r11.md
.context/evidencia/h3req1_reconciliacion_local_2026-10-13_r14.md
.context/evidencia/h3req1_relaciones_infra_local_2026-10-13.md
.context/evidencia/h3req1_relaciones_semanticas_c03_2026-10-13.md
.context/evidencia/h3req1_relaciones_semanticas_locales_2026-10-12.md
.context/evidencia/h3req1_revalidacion_hashes_2026-10-08.md
.context/evidencia/h3req1_revision_aprobaciones_y_ejecucion_2026-10-09.md
.context/evidencia/h3req1_revision_avance_sesion_01a11de1_2026-10-09.md
.context/evidencia/h3req1_revision_rumbo_y_avance_2026-10-09.md
.context/evidencia/h3req1_revision_sesion_01a11de1_bloqueos_2026-10-08.md
.context/evidencia/h3req1_sem_admin_cuota_relaciones_locales_2026-10-13_r11.md
.context/evidencia/h3req1_sem_pipeline_relaciones_locales_2026-10-13_r11.md
.context/evidencia/h3req1_sem_resolucion_relaciones_locales_2026-10-13_r11.md
.context/evidencia/h3req1_sem_utilidades_relaciones_locales_2026-10-13_r11.md
.context/evidencia/h3req1_v15_docker_sql_ci_reconciliation_2026-10-09.md
.context/evidencia/h3req1_v8_execution_capture_and_npm_audit_preparation_2026-10-09.md
.context/evidencia/h3req1_validacion_local_g01_g09_2026-10-10.md
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/candidate-acceptance-cycle-2026-10-24.md
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/candidate-pr-body-2026-10-24.md
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/candidate-pr-scope-2026-10-24.json
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/candidate-scope-manifest.json
.context/evidencia/h3req1_public_admin_corrections_2026-10-26/candidate-pr-body-2026-10-26.md
.context/evidencia/h3req1_public_admin_corrections_2026-10-26/candidate-pr-scope-2026-10-26.json
.context/evidencia/h3req1_public_admin_corrections_2026-10-26/candidate-scope-manifest-2026-10-26.json
tests/admin_header_responsive.test.mjs
tests/admin_queue_request_guard.test.mjs
web/src/lib/admin-queue-request-guard.mjs
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/canonical-runner.stdout
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/functional-catalog-seed-corrected.stdout
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/h3-expanded/H3-UAT-058-desktop.png
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/h3-expanded/H3-UAT-058-mobile.png
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/h3-expanded/H3-UAT-058-tablet.png
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/h3-expanded/H3-UAT-059-desktop.png
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/h3-expanded/H3-UAT-059-mobile.png
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/h3-expanded/H3-UAT-059-tablet.png
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/h3-expanded/h3-expanded-uat-artifact-hashes.json
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/h3-expanded/h3-expanded-uat-executions.json
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/h3-expanded/h3-expanded-uat-manifest.json
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-canonical-058-059-footer-20261024/h3-expanded/h3-expanded-uat-matrix.json
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-duration-parser-green/output.jsonl
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-duration-parser-red/actual-result.jsonl
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-duration-parser-red/output.jsonl
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-filter-overflow-red/observed.json
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-final-docker-checks-2026-10-24/eslint.stdout
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-final-docker-checks-2026-10-24/static-build-artifact.sha256
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-final-docker-checks-2026-10-24/static-build.stdout
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-final-docker-checks-2026-10-24/typescript.stdout
.context/evidencia/h3req1_public_projection_local_uat_2026-10-24/run-final-docker-checks-2026-10-24/uat-helper-unit-tests.stdout
tests/h3_uat_http_diagnostics.mjs
tests/h3_uat_sanitizer.mjs
tests/h3_duration_parser.test.mjs
web/src/components/Footer.tsx
H3_LOCAL_PATHS
)
   if [[ "$base" == "03515dee69fc42b10808d1c67cc4e00ebacd0c40" \
     && ( ( "${GITHUB_BASE_REF:-}" == "certificacion" && "${GITHUB_HEAD_REF:-}" == "desarrollo" ) \
       || ( "${GITHUB_EVENT_NAME:-}" == "push" && "${GITHUB_REF:-}" == "refs/heads/certificacion" ) ) ]]; then
     # Consume frozen pins only for the exact baseline they attest; later baselines use ordinary allowlists.
     promotion_paths=$(protected_path_promotion_scope \
       .context/evidencia/h3req1_certification_promotion_path_scope_2026-10-28.json \
       "$base" \
       03515dee69fc42b10808d1c67cc4e00ebacd0c40 \
       2d3ed36b02ecb4056a2a7508be5c8f66c7cb3734) || exit 1
     allowed_h3_local+=$'\n'"$promotion_paths"
   fi
   if [[ "$base" == "70d0f4fee885be0f6780e5d14f466b2a6c897961" \
     && ( ( "${GITHUB_BASE_REF:-}" == "main" && "${GITHUB_HEAD_REF:-}" == "certificacion" ) \
       || ( "${GITHUB_EVENT_NAME:-}" == "push" && "${GITHUB_REF:-}" == "refs/heads/main" ) ) ]]; then
     # Carry forward exact accumulated paths only at the baseline attested by these pins.
     promotion_paths=$(protected_path_promotion_scope \
       .context/evidencia/h3req1_main_promotion_path_scope_2026-10-31.json \
       "$base" \
       70d0f4fee885be0f6780e5d14f466b2a6c897961 \
       6d73b51bc687d9156f65f5c437bedb0f4f2c617c) || exit 1
     allowed_h3_local+=$'\n'"$promotion_paths"
   fi
   filter_remaining() {
     local content="$1" expression="$2" matcher_status
     if [ -z "$content" ]; then
       FILTERED=''
       return 0
     fi
     set +e
     FILTERED="$(printf '%s\n' "$content" | grep -Ev -- "$expression")"
     matcher_status=$?
     set -e
     if [ "$matcher_status" -gt 1 ]; then
       echo "::error::protected path allowlist matcher failed"
       return 2
     fi
     return 0
   }
   filter_remaining "$changed" "$allowed_h3" || exit 1
   scoped_candidates="$FILTERED"
   filter_remaining "$scoped_candidates" "$allowed_h3_extra" || exit 1
   scoped_candidates="$FILTERED"
   filter_remaining "$scoped_candidates" "$allowed_h3_migration_manifest" || exit 1
   scoped_candidates="$FILTERED"
   scoped_disallowed=''
   if [ -n "$scoped_candidates" ]; then
     while IFS= read -r candidate; do
       if [ -z "$candidate" ]; then
         echo "::error::protected path list contains an empty record"
         exit 1
       fi
       set +e
       grep -Fqx -- "$candidate" <<< "$allowed_h3_local"
       matcher_status=$?
       if [ "$matcher_status" -eq 1 ]; then
         grep -Fqx -- "$candidate" <<< "$allowed_h1_local"
         matcher_status=$?
       fi
       if [ "$matcher_status" -eq 1 ]; then
         grep -Fqx -- "$candidate" <<< "$allowed_fg2_full_local"
         matcher_status=$?
       fi
       set -e
       if [ "$matcher_status" -eq 1 ]; then
         if [ -z "$scoped_disallowed" ]; then
           scoped_disallowed="$candidate"
         else
           scoped_disallowed+=$'\n'"$candidate"
         fi
       elif [ "$matcher_status" -gt 1 ]; then
         echo "::error::protected path allowlist matcher failed"
         exit 1
       fi
     done <<< "$scoped_candidates"
   fi
   if [ -z "$scoped_disallowed" ]; then
     echo "protected H3 candidate paths are allowlisted"
     exit 0
   fi
  legacy_allowlist='^((\.context/decisiones/(README\.md|ADR-0029_h2_production_evidence_v2\.md)|\.context/operaciones/h2_production_remediation_plan\.md|docs/operations/h2-production-evidence-v2-proposal\.md|scripts/security/(build_h2_verify_v2_payload|fetch_h2_v1_job_log_markers|h2_pro_evidence_v2|h2_v1_adapter|package_h2_verify_v2_evidence|validate_h2_main_evidence_v2)\.py|tests/(test_h2_evidence_v2|test_h2_v1_job_log_fetcher|test_h2_v1_legacy_bootstrap|test_h2_v1_workflow_wiring)\.py)|db/migrations/(2026082[56]_h2_(editorial_layer.*|security_advisor_remediation|public_effective_view_public_fields_fix|seed_editorial_field_definitions|development_legacy_public_compat)|20260827_h2_pro_(expand_schema_compat|seed_editorial_field_definitions|backfill_editorial_state|capture_legacy_cohort|enable_legacy_cohort_rls|contract_public_reader|contract_legacy_cohort|rollback_public_reader_contract)|20261206_h2_pro_verify_current_observation)\.sql|db/migrations/(20260828_h3_admin_(auth|editorial_rpc|editorial_reader_rpc|course_queue_view|queue_rpc)|20260829_h3_rbac_users|20260830_h3_expanded_contract|20260902_h3_pr_contract|20260903_h3_rbac_contract_fix|20260927_h3_(admin_queue_facets_filter|publication_visibility_contract))\.sql|db/seeds/h3_admin_seed_local\.sql|supabase/functions/admin-invite/index\.ts|web/functions/_middleware\.ts|scripts/(shared/editorial_contract\.py|core/(cleansing_worker|enrichment_worker|sync_vector_worker)\.py|maintenance/(h2_(backfill_editorial_state|scan_unauthorized_writers)|h2_pro_preflight_report|pro_h3_migration_manifest|db_migrate|check_db_parity)\.py)|tests/(sql/(h2_pro_pg17_harness|h3_pg17_harness)\.sql|test_h2_(development_legacy_compat|pro_migration_controls)\.py|test_h3_admin_queue_ux_contract\.py|h3_local_uat\.mjs)|web/(next\.config\.js|package\.json|package-lock\.json|tsconfig\.json|public/_redirects|src/(lib/(supabase|admin-auth)\.ts|app/(page\.tsx|HomeContent\.tsx|admin/(layout|page)\.tsx|admin/(login|edit|users)/page\.tsx|compare/CompareContent\.tsx|courses/\[institution\]/\[slug\]/(page\.tsx|CourseDetailClient\.tsx))|components/(AdminCourseQueue|admin/(AdminSessionGuard|editorial-ui|CourseLivePreview)|courses/CoursePublicRenderer|ui/(label|select))\.tsx))|requirements\.txt|\.github/workflows/(security-audit|db-sync-to-pro)\.yml)$'
  filter_remaining "$scoped_disallowed" "$legacy_allowlist" || exit 1
  disallowed="$FILTERED"
  if [ -z "$disallowed" ]; then
    echo "protected H2/H3 paths changed with editorial safeguards present"
    exit 0
  fi
  echo "::error::protected path changed outside allowlists; candidate path omitted"
  exit 1
fi
echo "protected paths match baseline"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  if [[ "${1:-}" == "--compare-candidate" && "$#" -eq 1 ]]; then
    protected_path_scope_compare_candidate
  else
    printf '%s\n' '::error::expected --compare-candidate' >&2
    exit 2
  fi
fi
