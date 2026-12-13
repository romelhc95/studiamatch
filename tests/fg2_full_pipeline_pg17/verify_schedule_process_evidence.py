"""Validate sanitized, per-process effective configuration for both local passes."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys


WORKERS = {
    "cleansing_worker.py": "cleansing",
    "enrichment_worker.py": "enrichment",
    "sync_vector_worker.py": "sync",
}
HARVESTERS = {"master_orchestrator.py", "universal_harvester.py"}
PROVIDER_NAMES = {"OPENAI_API_KEY"}
PROVIDER_FILES = {
    "FG2_LOCAL_OPENAI_KEY_FILE",
}


def fail(code: str) -> None:
    raise SystemExit(f"phase=schedule_process_evidence|result=FAIL|code={code}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--process-dir", type=Path, required=True)
    parser.add_argument("--first-run-id", required=True)
    parser.add_argument("--second-run-id", required=True)
    parser.add_argument("--first-manifest-sha256", required=True)
    parser.add_argument("--second-manifest-sha256", required=True)
    parser.add_argument("--synthetic-sha", required=True)
    args = parser.parse_args()
    expected_manifests = {
        args.first_run_id: args.first_manifest_sha256,
        args.second_run_id: args.second_manifest_sha256,
    }
    if any(not re.fullmatch(r"[0-9a-f]{64}", digest) for digest in expected_manifests.values()):
        fail("manifest_digest_argument_invalid")
    if not re.fullmatch(r"[0-9a-f]{40}", args.synthetic_sha):
        fail("synthetic_sha_argument_invalid")

    records = []
    for path in sorted(args.process_dir.glob("process-*.json")):
        try:
            row = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            fail("process_record_unreadable")
        if not isinstance(row, dict):
            fail("process_record_not_object")
        records.append(row)
    if not records:
        fail("no_effective_process_records")

    run_counts = {args.first_run_id: 0, args.second_run_id: 0}
    worker_counts = {run_id: {name: 0 for name in WORKERS.values()} for run_id in expected_manifests}
    harvester_counts = {run_id: {name: 0 for name in HARVESTERS} for run_id in expected_manifests}
    enrichment_with_real_bindings = {run_id: 0 for run_id in expected_manifests}
    for row in records:
        run_id = str(row.get("run_id") or "")
        if run_id not in expected_manifests:
            continue
        run_counts[run_id] += 1
        if (
            row.get("evidence_kind") != "local_rehearsal"
            or row.get("local_simulated_schedule") is not True
            or row.get("event") != "schedule"
            or row.get("ref") != "refs/heads/main"
            or row.get("ref_name") != "main"
            or row.get("run_attempt") != "1"
            or row.get("source_sha") != args.synthetic_sha
            or row.get("python_dotenv_disabled") != "1"
            or row.get("python_dontwritebytecode") != "1"
            or row.get("schedule_preflight_only") is not True
            or row.get("offline_egress_block") is not True
            or row.get("proxy_vars_set") is not False
            or row.get("python_encoding") != "utf-8"
            or row.get("local_db_max_writes") != 100
            or row.get("database_hosts") != {
                "SUPABASE_URL": "postgrest",
                "NEXT_PUBLIC_SUPABASE_URL": "postgrest",
            }
        ):
            fail("simulated_context_or_local_destination_drift")
        paths = row.get("runner_paths")
        if not isinstance(paths, dict) or any(not isinstance(paths.get(key), str) or not paths[key].startswith("/runner/") for key in (
            "RUNNER_TEMP", "GITHUB_OUTPUT", "GITHUB_ENV", "GITHUB_STEP_SUMMARY"
        )):
            fail("runner_file_paths_not_isolated")
        if row.get("automation_enabled") not in {None, "true"} or row.get("production_writers_paused") not in {None, "false"}:
            fail("simulated_scheduled_controls_drift")

        script = str(row.get("script") or "")
        stage = str(row.get("stage") or "")
        if script in HARVESTERS:
            if (
                row.get("scheduled_cohort") != "true"
                or row.get("cohort_scoped") != "true"
                or row.get("controlled_first_run") != "false"
                or row.get("recovery_enrichment") != "false"
                or row.get("approved_lot_selection") != "rotation_prefix"
                or row.get("approved_lot_reference_present") is not False
                or row.get("approved_lot_sha256_present") is not False
                or row.get("approved_lot_manifest_present") is not False
                or not re.fullmatch(r"[0-9]{10}", str(row.get("job_start_time") or ""))
            ):
                fail("natural_harvest_flags_or_clock_drift")
            if row.get("secret_presence_only", {}).get("OPENAI_API_KEY") or row.get("secret_presence_only", {}).get("CF_API_TOKEN"):
                fail("provider_binding_leaked_into_harvesting")
            harvester_counts[run_id][script] += 1

        if script in WORKERS:
            expected_stage = WORKERS[script]
            if stage != expected_stage:
                fail("worker_stage_identity_mismatch")
            if row.get("cohort_scoped") != "true" or row.get("approved_lot_selection") != "rotation_prefix":
                fail("worker_selection_mode_drift")
            if (
                row.get("manifest_sha256") != expected_manifests[run_id]
                or row.get("manifest_sha_env") != expected_manifests[run_id]
                or row.get("manifest_environment_matches_file") is not True
                or row.get("manifest_file_sha256") != expected_manifests[run_id]
                or row.get("manifest_b64_sha256") != expected_manifests[run_id]
            ):
                fail("worker_manifest_handoff_mismatch")
            if not row.get("require_real_provider") == ("true" if expected_stage in {"enrichment", "sync"} else None):
                fail("worker_real_provider_requirement_drift")
            presence = row.get("secret_presence_only")
            file_presence = row.get("private_binding_file_presence_only")
            if not isinstance(presence, dict) or not isinstance(file_presence, dict):
                fail("secret_presence_evidence_missing")
            if expected_stage == "enrichment":
                if not all(presence.get(name) is True for name in PROVIDER_NAMES):
                    fail("enrichment_real_provider_bindings_missing")
                if not all(file_presence.get(name) is True for name in PROVIDER_FILES):
                    fail("enrichment_private_binding_mount_missing")
                enrichment_with_real_bindings[run_id] += 1
            elif any(presence.get(name) is True for name in PROVIDER_NAMES) or any(file_presence.get(name) is True for name in PROVIDER_FILES):
                fail("provider_binding_outside_enrichment")
            worker_counts[run_id][expected_stage] += 1

    for run_id in expected_manifests:
        if run_counts[run_id] == 0:
            fail("pass_has_no_process_evidence")
        if not all(harvester_counts[run_id].values()):
            fail("scheduled_harvester_process_evidence_incomplete")
        if any(value != 1 for value in worker_counts[run_id].values()):
            fail("workflow_worker_process_evidence_incomplete_or_duplicated")
        if enrichment_with_real_bindings[run_id] != 1:
            fail("enrichment_binding_process_evidence_incomplete")

    print(
        "phase=schedule_process_evidence|result=PASS"
        f"|process_records={len(records)}|first_pass_processes={run_counts[args.first_run_id]}"
        f"|second_pass_processes={run_counts[args.second_run_id]}"
        "|workers_per_pass=cleansing,enrichment,sync|provider_values=not_recorded"
        "|provider_bindings=enrichment_only|db_target=local_postgrest"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
