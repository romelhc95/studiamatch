"""Build a sanitized current H2 Verify-only artifact payload.

This script intentionally leaves post-result human review and GitHub artifact
identity to the later archival step; it never rewrites the historical Apply
record and never treats a pre-dispatch boolean as advisor review.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
from collections.abc import Mapping
from typing import Any


HISTORICAL_CANDIDATE = "17d2d9b57fe9e5f32430a83ec843a3c3df9baa3b"
H2_PROJECT_REF = "xwhtiqmboljkshrtviyw"
H2_EXPECTED_COUNT = 224
H2_EXPECTED_DIGEST = "sha256:c217dbffc9d50cca0e1f111fcddf1268db9a34e8671a409f3663dcfff1d735e9"


def _blocking_count(value: Any) -> int:
    if isinstance(value, Mapping):
        severity = str(value.get("severity", value.get("level", ""))).lower()
        status = str(value.get("status", "")).lower()
        own = int(severity in {"critical", "high", "error"} and status not in {"passing", "ok", "resolved"})
        return own + sum(_blocking_count(item) for item in value.values())
    if isinstance(value, list):
        return sum(_blocking_count(item) for item in value)
    return 0


def build_payload(
    *,
    operation: str,
    event: str,
    branch: str,
    candidate_sha: str,
    branch_head_sha: str,
    run_id: int,
    historical_payload_reference_sha: str,
    project_ref: str,
    expected_eligible_count: int,
    expected_cohort_digest: str,
    report_job_conclusion: str,
    report_pending_count: int,
    apply_job_conclusion: str,
    apply_noop_step_conclusion: str,
    apply_migration_step_conclusion: str,
    verify_contract_conclusion: str,
    security_advisors_raw: bytes,
    performance_advisors_raw: bytes,
) -> dict[str, Any]:
    if operation != "verify":
        raise ValueError("the v2 payload is reserved for operation=verify")
    if event != "workflow_dispatch" or branch != "certificacion":
        raise ValueError("H2 expand Verify must be a manual dispatch on certificacion")
    if not re.fullmatch(r"[0-9a-f]{40}", candidate_sha) or candidate_sha != branch_head_sha:
        raise ValueError("candidate must equal the full certification branch-head SHA")
    if run_id <= 0:
        raise ValueError("run id must be positive")
    if historical_payload_reference_sha != HISTORICAL_CANDIDATE:
        raise ValueError("historical payload reference differs from immutable Apply evidence")
    if project_ref != H2_PROJECT_REF:
        raise ValueError("Supabase project ref differs from Pro")
    if expected_eligible_count != H2_EXPECTED_COUNT or expected_cohort_digest != H2_EXPECTED_DIGEST:
        raise ValueError("H2 cohort inputs differ from the frozen contract")
    if report_job_conclusion != "success" or report_pending_count != 0:
        raise ValueError("Verify-only evidence requires a successful zero-pending dry-run Report")
    if apply_job_conclusion != "success":
        raise ValueError("Verify-only evidence requires the successful verify no-op Apply job")
    if apply_noop_step_conclusion != "success" or apply_migration_step_conclusion != "skipped":
        raise ValueError("Verify-only evidence requires successful no-op and skipped migration steps")
    if verify_contract_conclusion != "success":
        raise ValueError("target schema Verify did not succeed")

    try:
        security_payload = json.loads(security_advisors_raw)
        performance_payload = json.loads(performance_advisors_raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"advisor response is not valid JSON: {exc}") from exc
    blocking_count = _blocking_count(security_payload) + _blocking_count(performance_payload)
    if blocking_count:
        raise ValueError("advisor payload contains blocking findings")

    return {
        "schema": "h2-current-verification-attestation-v2",
        "workflow_name": "DB Sync to Production",
        "run_id": run_id,
        "event": event,
        "branch": branch,
        "branch_head_sha": branch_head_sha,
        "candidate_sha": candidate_sha,
        "operation": "verify",
        "manifest": "h2-expand-compat",
        "historical_payload_reference_sha": historical_payload_reference_sha,
        "apply_authorized": False,
        "backup_pitr_verified": False,
        "ddl_authorization_id": "",
        "project_ref": project_ref,
        "expected_eligible_count": expected_eligible_count,
        "expected_cohort_digest": expected_cohort_digest,
        "report_job_conclusion": report_job_conclusion,
        "report_pending_count": report_pending_count,
        "apply_job_conclusion": apply_job_conclusion,
        "apply_mode": "verify_noop",
        "apply_noop_step_conclusion": apply_noop_step_conclusion,
        "apply_migration_step_conclusion": apply_migration_step_conclusion,
        "verify_contract_conclusion": verify_contract_conclusion,
        "advisors": {
            "security_sha256": hashlib.sha256(security_advisors_raw).hexdigest(),
            "performance_sha256": hashlib.sha256(performance_advisors_raw).hexdigest(),
            "blocking_high_critical": blocking_count,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--security-file", required=True)
    parser.add_argument("--performance-file", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    payload = build_payload(
        operation=os.environ["OPERATION"],
        event=os.environ["EVENT_NAME"],
        branch=os.environ["BRANCH"],
        candidate_sha=os.environ["CANDIDATE_SHA"],
        branch_head_sha=os.environ["BRANCH_HEAD_SHA"],
        run_id=int(os.environ["RUN_ID"]),
        historical_payload_reference_sha=os.environ["PAYLOAD_SHA"],
        project_ref=os.environ["SUPABASE_PROJECT_REF"],
        expected_eligible_count=int(os.environ["H2_EXPECTED_ELIGIBLE_COUNT"]),
        expected_cohort_digest=os.environ["H2_EXPECTED_COHORT_DIGEST"],
        report_job_conclusion=os.environ["REPORT_JOB_CONCLUSION"],
        report_pending_count=int(os.environ["REPORT_PENDING_COUNT"]),
        apply_job_conclusion=os.environ["APPLY_JOB_CONCLUSION"],
        apply_noop_step_conclusion=os.environ["APPLY_NOOP_STEP_CONCLUSION"],
        apply_migration_step_conclusion=os.environ["APPLY_MIGRATION_STEP_CONCLUSION"],
        verify_contract_conclusion=os.environ["VERIFY_CONTRACT_CONCLUSION"],
        security_advisors_raw=pathlib.Path(args.security_file).read_bytes(),
        performance_advisors_raw=pathlib.Path(args.performance_file).read_bytes(),
    )
    pathlib.Path(args.output).write_text(
        json.dumps(payload, ensure_ascii=True, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
