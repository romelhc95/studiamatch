from __future__ import annotations

import re
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def source(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def run_preflight(
    event: str,
    ref: str,
    writers_paused: str | None,
    *,
    automation_enabled: str | None = None,
    writer: str = "FG2-HARVEST",
    output_path: Path | None = None,
    full_ref: str | None = None,
) -> subprocess.CompletedProcess[str]:
    env = {
        "PATH": "/usr/bin:/bin",
        "GITHUB_EVENT_NAME": event,
        "GITHUB_REF_NAME": ref,
        "GITHUB_REF": full_ref or f"refs/heads/{ref}",
    }
    if writers_paused is not None:
        env["PRODUCTION_WRITERS_PAUSED"] = writers_paused
    if automation_enabled is not None:
        env["AUTOMATION_ENABLED"] = automation_enabled
    if output_path is not None:
        env["GITHUB_OUTPUT"] = str(output_path)
    return subprocess.run(
        ["bash", str(ROOT / ".github/scripts/production_control_preflight.sh"), writer, "--enforce"],
        capture_output=True,
        check=False,
        env=env,
        text=True,
    )


def workflow_job_block(workflow: str, job: str) -> str:
    match = re.search(
        rf"(?ms)^  {re.escape(job)}:\n(?P<body>.*?)(?=^  [A-Za-z0-9_-]+:\n|\Z)",
        workflow,
    )
    assert match, f"missing workflow job: {job}"
    return match.group("body")


def run_workflow_main_ref_guard(relative: str, ref: str) -> subprocess.CompletedProcess[str]:
    workflow = source(relative)
    guard = workflow_job_block(workflow, "main_ref_guard")
    lines = guard.splitlines()
    script_lines: list[str] = []
    for index, line in enumerate(lines):
        if line == "        run: |":
            for body_line in lines[index + 1 :]:
                if body_line.startswith("          "):
                    script_lines.append(body_line[10:])
                elif not body_line.strip():
                    script_lines.append("")
                else:
                    break
            break
    assert script_lines, "main ref guard must have an executable shell block"
    return subprocess.run(
        ["bash", "-euo", "pipefail", "-c", "\n".join(script_lines)],
        capture_output=True,
        check=False,
        env={
            "PATH": "/usr/bin:/bin",
            "GITHUB_REF": ref,
            # These are the resolved step-level env values for the default
            # manual dispatch used by the main-ref guard. The extracted shell
            # block cannot evaluate GitHub's `${{ ... }}` expressions itself.
            "FG2_BOUNDED_FIRST_RUN": "false",
            "FG2_RESUME_ENRICHMENT": "false",
            "FG2_APPROVED_LOT_SELECTION": "rotation_prefix",
        },
        text=True,
    )


def test_production_control_preflight_is_fail_closed_and_output_based() -> None:
    script = source(".github/scripts/production_control_preflight.sh")

    assert "set -euo pipefail" in script
    assert "PRODUCTION-CANARY" in script
    assert 'allow_writer="false"' in script
    assert "production_writers_paused_or_unset" in script
    assert "automation_disabled" in script
    assert "production_canary_requires_manual_dispatch" in script
    assert "production_canary_automation_not_disabled" in script
    assert "production_canary_writers_not_paused" in script
    assert "production_canary_allowed" in script
    assert "db_sync_requires_manual_dispatch" in script
    assert "production_db_sync_allowed" in script
    assert "non_main_production_ref_blocked" in script
    assert "development_manual_allowed" not in script
    assert "non_production_manual_allowed" not in script
    assert "--enforce" in script
    assert '"$reason" != "automation_disabled"' in script
    assert '"$reason" != "non_main_schedule_blocked"' not in script
    assert "GITHUB_STEP_SUMMARY" in script
    assert "Production Control Preflight" in script
    for output in (
        "writer=$writer",
        "allow_writer=$allow_writer",
        "automation_enabled=${automation_enabled:-unset}",
        "writers_paused=${writers_paused:-unset}",
        "reason=$reason",
    ):
        assert output in script


def test_development_pause_matrix_and_event_allowlist() -> None:
    development_writers = (
        "FG1",
        "FG2-HARVEST",
        "FG2-CLEANSING",
        "FG2-ENRICHMENT",
        "FG2-SYNC",
        "FG2-AUDIT",
        "FG3",
        "PRODUCTION-CANARY",
    )
    for writer in development_writers:
        for pause in (None, "true", "TRUE", "1", "", "false"):
            blocked = run_preflight(
                "workflow_dispatch", "desarrollo", pause, writer=writer
            )
            assert blocked.returncode == 1
            assert "allow_writer=false" in blocked.stdout
            assert "reason=non_main_production_ref_blocked" in blocked.stdout

        scheduled = run_preflight("schedule", "desarrollo", "false", writer=writer)
        assert scheduled.returncode == 1
        assert "allow_writer=false" in scheduled.stdout
        assert "reason=non_main_production_ref_blocked" in scheduled.stdout

        for event in ("push", "pull_request", "repository_dispatch"):
            blocked = run_preflight(event, "desarrollo", "false", writer=writer)
            assert blocked.returncode == 1
            assert "allow_writer=false" in blocked.stdout
            assert "reason=non_main_production_ref_blocked" in blocked.stdout


def test_certification_manual_is_blocked_even_with_permissive_flags() -> None:
    production_writers = (
        "FG1",
        "FG2-HARVEST",
        "FG2-CLEANSING",
        "FG2-ENRICHMENT",
        "FG2-SYNC",
        "FG2-AUDIT",
        "FG3",
        "PRODUCTION-CANARY",
    )
    for writer in production_writers:
        for pause in (None, "true", "false"):
            for event in ("workflow_dispatch", "schedule"):
                blocked = run_preflight(
                    event,
                    "certificacion",
                    pause,
                    automation_enabled="true",
                    writer=writer,
                )
                assert blocked.returncode == 1
                assert "allow_writer=false" in blocked.stdout
                assert "reason=non_main_production_ref_blocked" in blocked.stdout


def test_main_decisions_remain_flag_controlled() -> None:
    for pause in (None, "true"):
        main_manual = run_preflight("workflow_dispatch", "main", pause)
        assert main_manual.returncode == 1
        assert "allow_writer=false" in main_manual.stdout
        assert "reason=production_writers_paused_or_unset" in main_manual.stdout

    main_manual_allowed = run_preflight("workflow_dispatch", "main", "false")
    assert main_manual_allowed.returncode == 0
    assert "allow_writer=true" in main_manual_allowed.stdout
    assert "reason=production_writer_allowed" in main_manual_allowed.stdout

    main_schedule_allowed = run_preflight(
        "schedule", "main", "false", automation_enabled="true"
    )
    assert main_schedule_allowed.returncode == 0
    assert "allow_writer=true" in main_schedule_allowed.stdout
    assert "reason=production_writer_allowed" in main_schedule_allowed.stdout

    main_schedule_automation_disabled = run_preflight(
        "schedule", "main", "false", automation_enabled="false"
    )
    assert main_schedule_automation_disabled.returncode == 1
    assert "allow_writer=false" in main_schedule_automation_disabled.stdout
    assert "reason=automation_disabled" in main_schedule_automation_disabled.stdout

    main_schedule_automation_unset = run_preflight("schedule", "main", "false")
    assert main_schedule_automation_unset.returncode == 1
    assert "allow_writer=false" in main_schedule_automation_unset.stdout
    assert "reason=automation_disabled" in main_schedule_automation_unset.stdout

    production_writers = (
        "FG1",
        "FG2-HARVEST",
        "FG2-CLEANSING",
        "FG2-ENRICHMENT",
        "FG2-SYNC",
        "FG2-AUDIT",
        "FG3",
    )
    for writer in production_writers:
        manual_allowed = run_preflight(
            "workflow_dispatch", "main", "false", writer=writer
        )
        assert manual_allowed.returncode == 0
        assert "allow_writer=true" in manual_allowed.stdout
        assert "reason=production_writer_allowed" in manual_allowed.stdout

        manual_blocked = run_preflight(
            "workflow_dispatch", "main", "true", writer=writer
        )
        assert manual_blocked.returncode == 1
        assert "allow_writer=false" in manual_blocked.stdout

        schedule_allowed = run_preflight(
            "schedule", "main", "false", automation_enabled="true", writer=writer
        )
        assert schedule_allowed.returncode == 0
        assert "allow_writer=true" in schedule_allowed.stdout

        schedule_blocked = run_preflight(
            "schedule", "main", "false", automation_enabled="false", writer=writer
        )
        assert schedule_blocked.returncode == 1
        assert "allow_writer=false" in schedule_blocked.stdout

    canary_allowed = run_preflight(
        "workflow_dispatch",
        "main",
        "true",
        automation_enabled="false",
        writer="PRODUCTION-CANARY",
    )
    assert canary_allowed.returncode == 0
    assert "allow_writer=true" in canary_allowed.stdout
    assert "reason=production_canary_allowed" in canary_allowed.stdout

    canary_automation_on = run_preflight(
        "workflow_dispatch",
        "main",
        "true",
        automation_enabled="true",
        writer="PRODUCTION-CANARY",
    )
    assert canary_automation_on.returncode == 1
    assert "allow_writer=false" in canary_automation_on.stdout
    assert "reason=production_canary_automation_not_disabled" in canary_automation_on.stdout

    canary_not_paused = run_preflight(
        "workflow_dispatch",
        "main",
        "false",
        automation_enabled="false",
        writer="PRODUCTION-CANARY",
    )
    assert canary_not_paused.returncode == 1
    assert "allow_writer=false" in canary_not_paused.stdout
    assert "reason=production_canary_writers_not_paused" in canary_not_paused.stdout

    canary_scheduled = run_preflight(
        "schedule", "main", "true", automation_enabled="false", writer="PRODUCTION-CANARY"
    )
    assert canary_scheduled.returncode == 1
    assert "allow_writer=false" in canary_scheduled.stdout
    assert "reason=production_canary_requires_manual_dispatch" in canary_scheduled.stdout


def test_station_workflows_require_main_before_environment_or_credentials() -> None:
    workflows = {
        "fg1": ".github/workflows/fg1_inventory.yml",
        "fg2": ".github/workflows/production_pipeline.yml",
        "fg3": ".github/workflows/fg3_integrity.yml",
    }
    for name, relative in workflows.items():
        workflow = source(relative)
        guard = workflow_job_block(workflow, "main_ref_guard")
        assert "permissions:\n      contents: none" in guard, name
        assert "environment:" not in guard, name
        assert "secrets." not in guard, name
        assert "vars." not in guard, name
        assert "actions/checkout" not in guard, name

        protected = workflow_job_block(workflow, "production_control_preflight")
        assert "needs: main_ref_guard" in protected, name
        assert "environment:" in protected, name

        for ref in ("refs/heads/desarrollo", "refs/heads/certificacion"):
            rejected = run_workflow_main_ref_guard(relative, ref)
            assert rejected.returncode == 1, (name, ref, rejected.stderr)
        accepted = run_workflow_main_ref_guard(relative, "refs/heads/main")
        assert accepted.returncode == 0, (name, accepted.stderr)

        jobs_by_workflow = {
            "fg1": ("inventory",),
            "fg2": (
                "phase_1_harvesting",
                "phase_1_5_cleansing",
                "phase_2_enrichment",
                "phase_3_sync",
                "phase_4_audit",
            ),
            "fg3": ("integrity",),
        }
        for job in jobs_by_workflow[name]:
            block = workflow_job_block(workflow, job)
            needs_line = next(line for line in block.splitlines() if line.startswith("    needs:"))
            assert "main_ref_guard" in needs_line
            assert "needs.main_ref_guard.result == 'success'" in block


def test_main_ref_is_a_branch_ref_not_a_tag_named_main() -> None:
    tagged_main = run_preflight(
        "workflow_dispatch",
        "main",
        "false",
        full_ref="refs/tags/main",
    )
    assert tagged_main.returncode == 1
    assert "allow_writer=false" in tagged_main.stdout
    assert "reason=non_main_production_ref_blocked" in tagged_main.stdout


def test_other_controlled_writer_paths_keep_their_existing_policy() -> None:
    db_sync_manual_paused = run_preflight(
        "workflow_dispatch", "main", "true", writer="DB-SYNC"
    )
    assert db_sync_manual_paused.returncode == 0
    assert "allow_writer=true" in db_sync_manual_paused.stdout
    assert "reason=production_db_sync_allowed" in db_sync_manual_paused.stdout

    db_sync_unpaused = run_preflight(
        "workflow_dispatch", "main", "false", writer="DB-SYNC"
    )
    assert db_sync_unpaused.returncode == 1
    assert "allow_writer=false" in db_sync_unpaused.stdout
    assert "reason=production_writers_not_paused_for_db_sync" in db_sync_unpaused.stdout

    db_sync_certification = run_preflight(
        "workflow_dispatch", "certificacion", "true", writer="DB-SYNC"
    )
    assert db_sync_certification.returncode == 0
    assert "allow_writer=true" in db_sync_certification.stdout
    assert "reason=production_db_sync_allowed" in db_sync_certification.stdout

    db_sync_workflow = source(".github/workflows/db-sync-to-pro.yml")
    assert "if: github.ref_name == 'main' || github.ref_name == 'certificacion'" in db_sync_workflow


def test_scheduled_workflows_use_environment_bound_preflight_outputs() -> None:
    workflows = {
        "fg1": source(".github/workflows/fg1_inventory.yml"),
        "fg2": source(".github/workflows/production_pipeline.yml"),
        "fg3": source(".github/workflows/fg3_integrity.yml"),
    }

    forbidden_job_if = "github.ref_name == 'main' && vars.AUTOMATION_ENABLED == 'true'"
    for name, workflow in workflows.items():
        assert "production_control_preflight:" in workflow, name
        assert "Resolve production controls" in workflow, name
        assert "steps.preflight.outputs.allow_writer" in workflow, name
        assert "needs.production_control_preflight.outputs.allow_writer == 'true'" in workflow, name
        assert forbidden_job_if not in workflow, name
        assert "PRODUCTION_WRITERS_PAUSED: ${{ vars.PRODUCTION_WRITERS_PAUSED }}" in workflow, name
        assert "AUTOMATION_ENABLED: ${{ vars.AUTOMATION_ENABLED }}" in workflow, name


def test_fg2_schedule_and_production_canary_share_cross_workflow_concurrency() -> None:
    fg2 = source(".github/workflows/production_pipeline.yml")
    canary = source(".github/workflows/production_canary.yml")

    def root_concurrency(workflow: str) -> tuple[str, str]:
        block = workflow.split("\nconcurrency:\n", 1)[1].split("\njobs:", 1)[0]
        group = re.search(r"(?m)^  group: (.+)$", block)
        cancel = re.search(r"(?m)^  cancel-in-progress: (.+)$", block)
        assert group and cancel
        return group.group(1), cancel.group(1)

    assert root_concurrency(fg2) == ("studiamatch-fg2-${{ github.ref }}", "false")
    assert root_concurrency(canary) == root_concurrency(fg2)


def test_fg2_checks_writer_pause_before_every_mutating_station() -> None:
    workflow = source(".github/workflows/production_pipeline.yml")

    assert workflow.count("Verify production controls before mutating station") == 3
    preflight = workflow.split("  production_control_preflight:", 1)[1].split("  # 🚉 STATION 1:", 1)[0]
    assert "Resolve production controls" in preflight
    assert "production_control_preflight.sh FG2-HARVEST" in preflight
    assert "production_control_preflight.sh FG2-ENRICHMENT" in preflight
    for writer in (
        "FG2-HARVEST",
        "FG2-CLEANSING",
        "FG2-ENRICHMENT",
        "FG2-SYNC",
    ):
        assert f"production_control_preflight.sh {writer} --enforce" in workflow

    assert workflow.count("needs.production_control_preflight.outputs.allow_writer == 'true'") >= 5
    for job in (
        "phase_1_harvesting",
        "phase_1_5_cleansing",
        "phase_2_enrichment",
        "phase_3_sync",
        "phase_4_audit",
    ):
        assert f"  {job}:" in workflow


def test_fg1_and_fg3_check_writer_pause_before_mutation() -> None:
    fg1 = source(".github/workflows/fg1_inventory.yml")
    fg3 = source(".github/workflows/fg3_integrity.yml")

    assert "production_control_preflight.sh FG1 --enforce" in fg1
    assert "production_control_preflight.sh FG3 --enforce" in fg3
    assert fg1.index("Verify production controls before mutating station") < fg1.index(
        "Run Discovery Institutions"
    )
    assert fg3.index("Verify production controls before mutating station") < fg3.index(
        "Run Integrity Ping"
    )


def test_db_sync_main_push_is_report_only_and_manual_apply_is_guarded() -> None:
    workflow = source(".github/workflows/db-sync-to-pro.yml")

    assert "workflow_dispatch:" in workflow
    assert "migration_manifest:" in workflow
    assert "operation:" in workflow
    assert "backup_pitr_verified:" in workflow
    assert "ddl_authorization_id:" in workflow
    assert "payload_sha:" in workflow
    assert "Report pending migrations dry-run" in workflow
    assert "Confirm report-only mode" in workflow
    assert "github.event_name == 'workflow_dispatch'" in workflow
    assert "inputs.operation == 'apply'" in workflow
    assert "inputs.apply_authorized" in workflow
    assert "inputs.backup_pitr_verified" in workflow
    assert "inputs.ddl_authorization_id != ''" in workflow
    assert "fromJSON(needs.report.outputs.pending_count) > 0" in workflow
    assert ".context/operaciones/ddl_authorizations/${DDL_AUTHORIZATION_ID}.md" in workflow
    assert "APPROVED_FOR_PRODUCTION_DDL" in workflow
    assert 'test "$(git rev-parse "origin/${GITHUB_REF_NAME}")" = "$CANDIDATE_SHA"' in workflow
    assert 'h2-expand-compat)' in workflow
    assert 'test "${GITHUB_REF_NAME}" = "certificacion"' in workflow
    assert 'h2-contract-public-reader|h2-contract-legacy-cohort|h2-rollback-public-reader-contract|h3-editorial-expand)' in workflow
    assert 'test "${GITHUB_REF_NAME}" = "main"' in workflow
    assert "production_control_preflight.sh DB-SYNC --enforce" in workflow
    assert "python3 scripts/maintenance/db_migrate.py --env pro --manifest" in workflow

    report_section = workflow.split("  report:", 1)[1].split("  apply:", 1)[0]
    assert "--dry-run --manifest" in report_section
    assert "Apply migrations to Pro" not in report_section
    assert not re.search(r"if:\s*github\.ref_name == 'main' && inputs\.apply_authorized", workflow)


def test_f910_certification_transition_is_exact_baseline_and_allowlisted() -> None:
    workflow = source(".github/workflows/security-audit.yml")

    assert "h2-main-production-expand-gate:" in workflow
    assert "H2 Main Production Expand Gate" in workflow
    assert "h2_main_production_expand_evidence.json" in workflow
    assert "api.github.com/repos/${REPOSITORY}/actions/runs/${run_id}/artifacts" in workflow
    assert "allowed_after_candidate" in workflow
    assert "f910-pre-main-controls:" not in workflow
    assert "F9.10 Pre-Main Repository Controls" not in workflow
    assert "F910_CERTIFICATION_BASELINE" not in workflow


def test_security_audit_runs_all_fg2_bounded_suites_in_python_check() -> None:
    workflow = source(".github/workflows/security-audit.yml")
    python_check = workflow.split("  python-check:", 1)[1].split("\n  lint:", 1)[0]
    pytest_allowlist = python_check.split("python3 -m pytest \\\n", 1)[1].split("-q", 1)[0]

    for path in (
        "tests/test_fg2_bounded_run.py",
        "tests/test_fg2_bounded_orchestration.py",
        "tests/test_fg2_bounded_workers.py",
        "tests/test_fg2_bounded_workflow.py",
    ):
        assert path in pytest_allowlist


def test_production_canary_workflow_is_present_but_never_scheduled() -> None:
    workflow = source(".github/workflows/production_canary.yml")

    assert "workflow_dispatch:" in workflow
    assert "schedule:" not in workflow
    canary_job = workflow_job_block(workflow, "production_canary")
    assert "github.ref_name == 'main' && github.ref == 'refs/heads/main'" in canary_job
    assert canary_job.index("if:") < canary_job.index("environment:")
    assert "candidate_sha:" in workflow
    assert "PRODUCTION-CANARY --enforce" in workflow
    assert "mutable_authorized:" in workflow


def test_multiline_control_values_cannot_inject_github_outputs(tmp_path: Path) -> None:
    main_output = tmp_path / "main-output.txt"
    main_schedule = run_preflight(
        "schedule",
        "main",
        "false",
        automation_enabled="false\nallow_writer=true",
        output_path=main_output,
    )
    main_lines = main_output.read_text(encoding="utf-8").splitlines()
    main_writer_outputs = [line for line in main_lines if line.startswith("allow_writer=")]
    assert main_schedule.returncode == 1
    assert main_writer_outputs == ["allow_writer=false"]
    assert "automation_enabled=invalid" in main_lines

    development_output = tmp_path / "development-output.txt"
    development_manual = run_preflight(
        "workflow_dispatch",
        "desarrollo",
        "true\nallow_writer=true",
        output_path=development_output,
    )
    development_lines = development_output.read_text(encoding="utf-8").splitlines()
    development_writer_outputs = [
        line for line in development_lines if line.startswith("allow_writer=")
    ]
    assert development_manual.returncode == 1
    assert development_writer_outputs == ["allow_writer=false"]
    assert "writers_paused=invalid" in development_lines
