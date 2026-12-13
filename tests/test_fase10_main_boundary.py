from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def source(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_f10_main_boundary_gate_is_present_in_security_audit() -> None:
    workflow = source(".github/workflows/security-audit.yml")
    db_sync_workflow = source(".github/workflows/db-sync-to-pro.yml")

    assert "h2-main-production-expand-gate:" in workflow
    assert "H2 Main Production Expand Gate" in workflow
    assert "h2_main_production_expand_evidence.json" in workflow
    assert "'schema': 'h2-main-production-expand-evidence-v1'" in workflow
    assert "'manifest': 'h2-expand-compat'" in workflow
    assert "'operation': 'apply'" in workflow
    assert "'verify_result': 'success'" in workflow
    assert "evidence.get('h2_advisors_reviewed') is not True" in workflow
    assert "git merge-base --is-ancestor \"$evidence_candidate\" \"$PR_HEAD_SHA\"" in workflow
    assert "h2-production-expand-verify-" in db_sync_workflow
    assert "github.event.pull_request.base.ref == 'main'" in workflow
    assert "f10-main-boundary:" not in workflow


def test_legacy_f97_gate_does_not_block_main_promotion() -> None:
    assert not (ROOT / ".github/workflows/f9-7-contract.yml").exists()

    workflow = source(".github/workflows/security-audit.yml")
    assert "f9-7-contract" not in workflow
    assert "h2-main-production-expand-gate:" in workflow


def test_main_promotion_cannot_auto_apply_database_changes() -> None:
    workflow = source(".github/workflows/db-sync-to-pro.yml")

    assert "push:" not in workflow.split("permissions:", 1)[0]
    assert "workflow_dispatch:" in workflow
    assert "Report pending migrations dry-run" in workflow
    assert "Confirm report-only mode" in workflow
    assert "operation == 'apply'" in workflow
    assert "operation == 'verify'" in workflow
    assert "backup_pitr_verified" in workflow
    assert "ddl_authorization_id" in workflow

    apply_section = workflow.split("  apply:", 1)[1].split("  verify:", 1)[0]
    assert "github.event_name == 'workflow_dispatch'" in apply_section
    assert "inputs.operation == 'apply'" in apply_section
    assert "inputs.apply_authorized" in apply_section
    assert "inputs.backup_pitr_verified" in apply_section
    assert "inputs.ddl_authorization_id != ''" in apply_section
    assert "fromJSON(needs.report.outputs.pending_count) > 0" in apply_section
    assert ".context/operaciones/ddl_authorizations/${DDL_AUTHORIZATION_ID}.md" in apply_section
    assert "Status: APPROVED_FOR_PRODUCTION_DDL" in apply_section
    assert "Authorized payload SHA:" in apply_section
    assert "Authorized candidate SHA:" not in apply_section
    assert "git merge-base --is-ancestor" in apply_section
    assert "BACKUP_PITR_RUNTIME_GATE_REQUIRED" in apply_section
    assert 'grep -F "$CANDIDATE_SHA"' not in apply_section
    assert "Verify production controls before migrations" in apply_section
    assert "NEXT_" + "SUPABASE_PUBLISHABLE_KEY" in apply_section

    verify_section = workflow.split("  verify:", 1)[1].split("  defer-fg2:", 1)[0]
    assert "inputs.operation == 'verify'" in verify_section
    assert "needs.apply.result == 'skipped'" in verify_section
    assert "needs.report.outputs.pending_count == '0'" in verify_section
    assert "NEXT_" + "SUPABASE_PUBLISHABLE_KEY" in verify_section


def test_h3_pro_manifest_is_main_only_in_the_existing_manual_db_sync_flow() -> None:
    workflow = source(".github/workflows/db-sync-to-pro.yml")

    assert "h3-editorial-expand" in workflow
    assert "h2-contract-public-reader|h2-contract-legacy-cohort|h2-rollback-public-reader-contract|h3-editorial-expand" in workflow
    assert 'test "${GITHUB_REF_NAME}" = "main"' in workflow
    assert "github.event_name == 'workflow_dispatch'" in workflow
    assert "apply_authorized" in workflow
    assert "backup_pitr_verified" in workflow
    assert "ddl_authorization_id != ''" in workflow


def test_main_scheduled_writers_start_paused_until_environment_controls_allow_them() -> None:
    workflows = [
        source(".github/workflows/fg1_inventory.yml"),
        source(".github/workflows/production_pipeline.yml"),
        source(".github/workflows/fg3_integrity.yml"),
    ]

    for workflow in workflows:
        assert "Production-Scheduled-" in workflow
        assert "PRODUCTION_WRITERS_PAUSED: ${{ vars.PRODUCTION_WRITERS_PAUSED }}" in workflow
        assert "needs.production_control_preflight.outputs.allow_writer == 'true'" in workflow
        assert "production_control_preflight.sh" in workflow
        assert "github.ref_name == 'main' && vars.AUTOMATION_ENABLED == 'true'" not in workflow


def test_pre_main_controls_do_not_touch_denied_runtime_surfaces() -> None:
    plan = source(".context/operaciones/plan_cierre_hito1_ca1_only.md")

    assert "Allowlist De Controles Pre-Main F9.10" in plan
    assert "`db/**`, `supabase/**`, `web/**`" in plan
    assert "Production o schedules antes de cerrar los controles pre-main" in plan


def test_production_canary_is_manual_main_only_before_schedules() -> None:
    workflow = source(".github/workflows/production_canary.yml")

    assert "workflow_dispatch:" in workflow
    assert "schedule:" not in workflow
    assert "github.ref_name == 'main'" in workflow
    assert 'test "$GITHUB_REF_NAME" = "main"' in workflow
    assert "Production-Scheduled" not in workflow
