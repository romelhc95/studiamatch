"""Exit before any public egress unless the current natural cohort is usable."""
from __future__ import annotations

import json
import argparse
import hashlib
import re
import sys
from pathlib import Path
import time

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
_HELPER_DIR = str(Path(__file__).resolve().parent)
if _HELPER_DIR not in sys.path:
    sys.path.insert(0, _HELPER_DIR)

from real_schedule_readiness import (
    assess_real_schedule_readiness,
    build_schedule_variable_matrix,
    extract_workflow_run_blocks,
    selector_snapshot_binding_matches,
)
from freeze_real_service_effects import (
    selected_profile_host_map,
    validate_selected_profile_hosts,
)


def _extract_workflow_runs(workflow: Path, output_dir: Path) -> int:
    output_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    mapping = []
    for index, block in enumerate(extract_workflow_run_blocks(workflow)):
        label = re.sub(r"[^a-z0-9]+", "_", f"{block['job']}__{block['step']}".lower()).strip("_")
        filename = f"{index:02d}_{label}.sh"
        target = output_dir / filename
        target.write_text(block["script"], encoding="utf-8")
        target.chmod(0o700)
        mapping.append({"job": block["job"], "step": block["step"], "path": filename})
    (output_dir / "mapping.json").write_text(json.dumps(mapping, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (output_dir / "mapping.json").chmod(0o600)
    print(f"phase=schedule_workflow_scripts|result=PASS|blocks={len(mapping)}|output={output_dir}")
    return 0


def _build_matrix(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workflow", type=Path, required=True)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--base-sha", required=True)
    parser.add_argument("--candidate-tree", required=True)
    parser.add_argument("--diff-sha256", required=True)
    parser.add_argument("--selector-sha256", required=True)
    parser.add_argument("--first-run-id", default="291000100")
    parser.add_argument("--second-run-id", default="291000200")
    parser.add_argument("--harvesting-job-start-epoch", type=int)
    parser.add_argument("--second-harvesting-job-start-epoch", type=int)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    identity = hashlib.sha256(
        ("local-simulated-schedule\0" + args.base_sha + "\0" + args.candidate_tree + "\0" + args.diff_sha256).encode()
    ).hexdigest()[:40]
    epoch = args.harvesting_job_start_epoch if args.harvesting_job_start_epoch is not None else int(time.time())
    second_epoch = (
        args.second_harvesting_job_start_epoch
        if args.second_harvesting_job_start_epoch is not None else epoch + 1
    )
    run_ids = {"first_pass": args.first_run_id, "second_pass": args.second_run_id}
    job_starts = {
        "harvesting": epoch,
        "harvesting_job_start": epoch,
        "second_pass_harvesting": second_epoch,
        "second_pass_harvesting_job_start": second_epoch,
    }
    job_paths = {
        "main_ref_guard": "main-guard",
        "second_pass_main_ref_guard": "main-guard-second-pass",
        "production_control_preflight": "control",
        "second_pass_production_control_preflight": "control-second-pass",
        "harvesting_job_start": "harvesting-start",
        "second_pass_harvesting_job_start": "harvesting-start-2",
        "second_pass_harvesting": "harvesting-second-pass",
        "harvesting_preflight": "harvest-preflight",
        "second_pass_harvesting_preflight": "harvest-preflight-second-pass",
        "harvesting": "harvesting",
        "cleansing_preflight": "phase_1_5_cleansing-preflight",
        "second_pass_cleansing_preflight": "cleansing-preflight-second-pass",
        "cleansing_restore": "cleansing",
        "second_pass_cleansing_restore": "cleansing-second-pass",
        "cleansing": "cleansing",
        "second_pass_cleansing": "cleansing-second-pass",
        "enrichment_preflight": "phase_2_enrichment-preflight",
        "second_pass_enrichment_preflight": "enrichment-preflight-second-pass",
        "enrichment_restore": "enrichment",
        "second_pass_enrichment_restore": "enrichment-second-pass",
        "enrichment": "enrichment",
        "second_pass_enrichment": "enrichment-second-pass",
        "sync_preflight": "phase_3_sync-preflight",
        "second_pass_sync_preflight": "sync-preflight-second-pass",
        "sync_restore": "sync",
        "second_pass_sync_restore": "sync-second-pass",
        "sync": "sync",
        "second_pass_sync": "sync-second-pass",
        "audit": "audit",
        "second_pass_audit": "audit-second-pass",
    }
    paths = {
        stage: {
            "RUNNER_TEMP": f"/runner/{job}/temp",
            "GITHUB_OUTPUT": f"/runner/{job}/github/output",
            "GITHUB_ENV": f"/runner/{job}/github/env",
            "GITHUB_STEP_SUMMARY": f"/runner/{job}/github/summary",
        }
        for stage, job in job_paths.items()
    }
    matrix = build_schedule_variable_matrix(
        args.repo_root,
        args.workflow,
        base_sha=args.base_sha,
        candidate_tree=args.candidate_tree,
        diff_sha256=args.diff_sha256,
        selector_sha256=args.selector_sha256,
        simulated_sha=identity,
        run_ids=run_ids,
        job_start_epochs=job_starts,
        paths_by_stage=paths,
    )
    args.output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    args.output.write_text(json.dumps(matrix, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    args.output.chmod(0o600)
    if matrix["unresolved_variables"]:
        print(
            "phase=schedule_variable_matrix|result=FAIL|unresolved="
            + ",".join(matrix["unresolved_variables"]),
            file=sys.stderr,
        )
        return 3
    print(
        "phase=schedule_variable_matrix|result=PASS|rows=" + str(len(matrix["rows"]))
        + "|workflow_env=" + str(len(matrix["workflow_environment_entries"]))
        + "|candidate_tree=" + matrix["candidate_tree"]
        + "|diff_sha256=" + matrix["diff_sha256"]
        + "|synthetic_github_sha=" + matrix["synthetic_github_sha"]
        + "|unresolved=0|remote_profile_diagnostics=NO_DEMOSTRADO"
    )
    return 0


def main() -> int:
    if len(sys.argv) >= 2 and sys.argv[1] == "--extract-workflow-runs":
        if len(sys.argv) != 4:
            print("phase=schedule_workflow_scripts|result=FAIL|code=expected_workflow_and_output_dir", file=sys.stderr)
            return 2
        return _extract_workflow_runs(Path(sys.argv[2]), Path(sys.argv[3]))
    if len(sys.argv) >= 2 and sys.argv[1] == "--build-matrix":
        return _build_matrix(sys.argv[2:])
    require_complete = len(sys.argv) == 4 and sys.argv[3] == "--require-complete"
    if len(sys.argv) not in {3, 4} or (len(sys.argv) == 4 and not require_complete):
        print("phase=fg2_real_schedule_readiness|result=FAIL|code=expected_snapshot_and_selector", file=sys.stderr)
        return 2
    snapshot_path = Path(sys.argv[1])
    selector_path = Path(sys.argv[2])
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    selector = json.loads(selector_path.read_text(encoding="utf-8"))
    snapshot_file_sha256 = hashlib.sha256(snapshot_path.read_bytes()).hexdigest()
    if not selector_snapshot_binding_matches(snapshot, selector, snapshot_file_sha256):
        print("phase=fg2_real_schedule_readiness|result=FAIL|code=selector_snapshot_binding_mismatch", file=sys.stderr)
        return 6
    try:
        host_map = selected_profile_host_map(snapshot, selector)
        validate_selected_profile_hosts(host_map)
    except (KeyError, TypeError, ValueError) as exc:
        print(
            "phase=fg2_real_schedule_host_gate|result=FAIL|code="
            + str(exc).replace("\n", " ")[:180],
            file=sys.stderr,
        )
        return 4
    result = assess_real_schedule_readiness(snapshot, selector)
    for source in result["sources"]:
        print(
            "phase=fg2_real_schedule_source|result=" + source["disposition"].upper()
            + "|slug=" + source["slug"]
            + "|seeds=" + str(source["selected_seed_count"])
            + "|actionable=" + str(source["actionable_seed_count"])
            + "|protected_only=" + str(source["protected_only_seed_count"])
            + "|ambiguous=" + str(source["ambiguous_seed_count"])
            + "|safe_to_attempt=" + str(source["safe_to_attempt"]).lower()
            + "|reasons=" + (",".join(source["reasons"]) or "none")
        )
        for seed in source["seed_evidence"]:
            if seed["result"] not in {
                "ambiguous_blocked_per_seed", "unsafe_identity_conflict", "foreign_owner",
                "protected_blocked", "unsupported_state",
            }:
                continue
            matches = ";".join(
                ":".join((row["staging_id"], row["status"] or "missing", "+".join(row["matching_fields"])))
                for row in seed["matching_rows"]
            ) or "none"
            print(
                "phase=fg2_real_schedule_seed|result=" + seed["result"].upper()
                + "|slug=" + source["slug"]
                + "|seed_index=" + str(seed["seed_index"])
                + "|seed_sha256=" + seed["seed_sha256"]
                + "|classification=" + seed["result"]
                + "|matching_rows=" + matches
            )
    for exclusion in result["exclusions"]:
        print(
            "phase=fg2_real_schedule_exclusion|result=" + exclusion["disposition"].upper()
            + "|slug=" + exclusion["slug"] + "|reason=" + exclusion["reason"]
        )
    print(
        "phase=fg2_real_schedule_readiness|result=" + ("SAFE_TO_ATTEMPT" if result["safe_to_attempt"] else "BLOCKED")
        + "|selected=" + str(result["selected_source_count"])
        + "|safe_sources=" + str(result["safe_actionable_source_count"])
        + "|blocked_sources=" + str(result["blocked_source_count"])
        + "|partial_sources=" + str(result["partial_source_count"])
        + "|complete_cohort=" + str(result["complete_cohort"]).lower()
        + "|reasons=" + (",".join(result["reasons"]) or "none")
        + "|external_http=0|provider_calls=0"
    )
    if not result["safe_to_attempt"]:
        return 3
    if require_complete and not result["complete_cohort"]:
        print("phase=fg2_real_schedule_readiness_gate|result=BLOCKED|code=complete_cohort_required", file=sys.stderr)
        return 5
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
