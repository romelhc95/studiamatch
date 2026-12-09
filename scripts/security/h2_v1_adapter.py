"""Offline adapter proposal for the certification workflow's legacy H2 v1 ZIP.

It never calls GitHub/Supabase. A production caller must supply complete,
current GitHub run/job/artifact/PR reads. The pinned workflow blob is the only
source allowed to justify inferring Verify from the v1 payload's mislabelled
operation field.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import stat
import zipfile
from collections.abc import Callable, Mapping
from typing import Any

from scripts.security.build_h2_verify_v2_payload import (
    H2_EXPECTED_COUNT,
    H2_EXPECTED_DIGEST,
    H2_PROJECT_REF,
    HISTORICAL_CANDIDATE,
    build_payload,
)

EXPECTED_CERT_HEAD = "b5456a2b0470cf445a7b0ff07592be19a5e00d8d"
EXPECTED_WORKFLOW_PATH = ".github/workflows/db-sync-to-pro.yml"
EXPECTED_WORKFLOW_BLOB_SHA = "46eac06e45c154d2bed62dc2816bd1340fce5ec3"
EXPECTED_ARTIFACT_MEMBERS = frozenset({
    "h2-production-expand-verify-evidence.json",
    "supabase-performance-advisors.json",
    "supabase-security-advisors.json",
})
LEGACY_SCHEMA = "h2-main-production-expand-evidence-v1"
MAX_ZIP_BYTES = 16 * 1024 * 1024
MAX_MEMBER_BYTES = 4 * 1024 * 1024
NOOP_LOG = "operation=verify with no pending migrations; apply job is a no-op and succeeds."
VERIFY_LOG = "Target schema check PASSED"
NO_PENDING_REPORT_LOG = "No hay migrations pendientes. Todo al día."
MAX_LOG_BYTES = 8 * 1024 * 1024


def _fail(message: str) -> None:
    raise ValueError(message)


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _read_legacy_zip(raw: bytes) -> dict[str, bytes]:
    if not isinstance(raw, bytes) or not raw or len(raw) > MAX_ZIP_BYTES:
        _fail("legacy artifact missing or over size limit")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            infos = archive.infolist()
            names = [item.filename for item in infos]
            if len(names) != len(set(names)) or set(names) != EXPECTED_ARTIFACT_MEMBERS:
                _fail("legacy artifact members differ from exact v1 three-file contract")
            output: dict[str, bytes] = {}
            for info in infos:
                mode = info.external_attr >> 16
                if (
                    info.is_dir()
                    or "/" in info.filename
                    or "\\" in info.filename
                    or stat.S_ISLNK(mode)
                    or info.file_size > MAX_MEMBER_BYTES
                ):
                    _fail("legacy artifact contains a non-flat, linked or oversized member")
                output[info.filename] = archive.read(info)
            return output
    except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
        _fail(f"legacy artifact ZIP invalid: {exc}")


def _json_object(raw: bytes, label: str) -> Mapping[str, Any]:
    try:
        value = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        _fail(f"{label} is invalid JSON: {exc}")
    if not isinstance(value, Mapping):
        _fail(f"{label} must be a JSON object")
    return value


def extract_verified_job_log_markers(
    report_job_name: str,
    report_log_text: str,
    apply_job_name: str,
    apply_log_text: str,
    verify_job_name: str,
    verify_log_text: str,
) -> dict[str, str]:
    """Reduce three GitHub logs to fixed no-pending, no-op and Verify markers."""
    if (
        report_job_name != "Report pending migrations"
        or apply_job_name != "Apply pending migrations"
        or verify_job_name != "Verify target schema"
    ):
        _fail("job log names differ from the pinned Verify workflow")
    for name, value in ((apply_job_name, apply_log_text), (verify_job_name, verify_log_text)):
        if not isinstance(value, str) or len(value.encode("utf-8")) > MAX_LOG_BYTES:
            _fail(f"{name} log is missing or exceeds the size limit")
    extract_zero_pending_report_marker(report_job_name, report_log_text)
    if NOOP_LOG not in apply_log_text:
        _fail("Apply verify no-op log is missing")
    if VERIFY_LOG not in verify_log_text:
        _fail("Verify target schema success log is missing")
    return {
        report_job_name: NO_PENDING_REPORT_LOG,
        apply_job_name: NOOP_LOG,
        verify_job_name: VERIFY_LOG,
    }


def extract_zero_pending_report_marker(job_name: str, log_text: str) -> str:
    """Accept only an online ledger report whose output explicitly says zero pending."""
    if job_name != "Report pending migrations":
        _fail("job log names differ from the pinned Verify workflow")
    if not isinstance(log_text, str) or len(log_text.encode("utf-8")) > MAX_LOG_BYTES:
        _fail("Report pending migrations log is missing or exceeds the size limit")
    if (
        NO_PENDING_REPORT_LOG not in log_text
        or "Dry-run offline: no se pudo consultar ledger remoto" in log_text
    ):
        _fail("Report pending migrations log does not prove a complete zero-pending ledger read")
    if "PENDIENTE" in log_text or re.search(r"Migrations pendientes:\s*[1-9][0-9]*", log_text):
        _fail("Report pending migrations log contains pending migrations")
    return NO_PENDING_REPORT_LOG


def _blocking_count(value: Any) -> int:
    if isinstance(value, Mapping):
        severity = str(value.get("severity", value.get("level", ""))).lower()
        status = str(value.get("status", "")).lower()
        own = int(severity in {"critical", "high", "error"} and status not in {"passing", "ok", "resolved"})
        return own + sum(_blocking_count(child) for child in value.values())
    if isinstance(value, list):
        return sum(_blocking_count(child) for child in value)
    return 0


def _steps(job: Mapping[str, Any], name: str, conclusions: Mapping[str, str]) -> None:
    steps = job.get("steps")
    if not isinstance(steps, list):
        _fail(f"job {name} steps missing")
    by_name: dict[str, str] = {}
    for step in steps:
        if not isinstance(step, Mapping) or not isinstance(step.get("name"), str):
            continue
        step_name = step["name"]
        if step_name in by_name:
            _fail(f"duplicate workflow step: {name}/{step_name}")
        by_name[step_name] = step.get("conclusion")
    for step_name, expected in conclusions.items():
        if by_name.get(step_name) != expected:
            _fail(f"workflow step {name}/{step_name} was not {expected}")


def _validate_run_and_jobs(
    run: Mapping[str, Any],
    jobs: list[Mapping[str, Any]],
    jobs_total_count: int,
    logs: Mapping[str, str],
    artifact: Mapping[str, Any],
    pr: Mapping[str, Any],
    is_ancestor: Callable[[str, str], bool],
    zip_sha256: str,
) -> Mapping[str, Any]:
    expected_run = {
        "name": "DB Sync to Production",
        "path": EXPECTED_WORKFLOW_PATH,
        "head_branch": "certificacion",
        "head_sha": EXPECTED_CERT_HEAD,
        "event": "workflow_dispatch",
        "status": "completed",
        "conclusion": "success",
    }
    run_id = run.get("id")
    if type(run_id) is not int or run_id <= 0:
        _fail("workflow run id invalid")
    for key, expected in expected_run.items():
        if run.get(key) != expected:
            _fail(f"workflow run {key} differs from pinned Verify source")
    if jobs_total_count != len(jobs) or jobs_total_count != 7:
        _fail("workflow jobs API pagination is incomplete")
    if not all(isinstance(job, Mapping) and job.get("run_id") == run_id for job in jobs):
        _fail("workflow job run ids differ from run metadata")
    by_name = {job.get("name"): job for job in jobs}
    if len(by_name) != len(jobs):
        _fail("duplicate workflow job names")
    required = {
        "Detect DB changes",
        "DB Sync Detect Only",
        "DB contract preflight",
        "Report pending migrations",
        "Apply pending migrations",
        "Verify target schema",
        "FG2 deferred to scheduled production window",
    }
    if set(by_name) != required:
        _fail("workflow job set differs from pinned certification workflow")
    conclusions = {
        "Detect DB changes": "success",
        "DB Sync Detect Only": "skipped",
        "DB contract preflight": "success",
        "Report pending migrations": "success",
        "Apply pending migrations": "success",
        "Verify target schema": "success",
        "FG2 deferred to scheduled production window": "success",
    }
    for name, expected in conclusions.items():
        if by_name[name].get("conclusion") != expected:
            _fail(f"workflow job {name} was not {expected}")
    _steps(by_name["Detect DB changes"], "Detect DB changes", {
        "Resolve immutable candidate": "success",
        "Verify immutable candidate": "success",
        "Detect db path changes": "success",
    })
    _steps(by_name["DB contract preflight"], "DB contract preflight", {
        "Verify immutable candidate": "success",
        "Validate closed Pro manifest offline": "success",
    })
    _steps(by_name["Report pending migrations"], "Report pending migrations", {
        "Verify immutable candidate": "success",
        "Setup Python": "success",
        "Install dependencies": "success",
        "H2 Pro preflight digest report": "skipped",
        "Report pending migrations dry-run": "success",
        "Confirm report-only mode": "success",
        "Upload H2 Pro preflight report": "skipped",
    })
    _steps(by_name["Apply pending migrations"], "Apply pending migrations", {
        "Verify immutable candidate": "success",
        "Confirm verify no-op": "success",
        "Verify explicit DDL authorization": "skipped",
        "Setup Python": "skipped",
        "Install dependencies": "skipped",
        "Verify production controls before migrations": "skipped",
        "Apply migrations to Pro": "skipped",
    })
    _steps(by_name["Verify target schema"], "Verify target schema", {
        "Verify immutable candidate": "success",
        "Setup Python": "success",
        "Install dependencies": "success",
        "Run target schema check": "success",
        "Report target schema result": "success",
        "Write H2 production expand verify evidence": "success",
        "Upload H2 production expand verify evidence": "success",
    })
    _steps(by_name["FG2 deferred to scheduled production window"], "FG2 deferred to scheduled production window", {
        "Confirm deferred production scraping": "success",
    })
    if not isinstance(logs, Mapping):
        _fail("Report pending migrations zero-count log is missing")
    extract_zero_pending_report_marker("Report pending migrations", str(logs.get("Report pending migrations", "")))
    if NOOP_LOG not in str(logs.get("Apply pending migrations", "")):
        _fail("Apply verify no-op log is missing")
    if VERIFY_LOG not in str(logs.get("Verify target schema", "")):
        _fail("Verify target schema success log is missing")

    if (
        pr.get("number") != 607
        or pr.get("state") != "open"
        or pr.get("base_ref") != "main"
        or pr.get("same_repo") is not True
        or not isinstance(pr.get("head_sha"), str)
        or re.fullmatch(r"[0-9a-f]{40}", pr["head_sha"]) is None
    ):
        _fail("current same-repository open PR 607 metadata is invalid")
    try:
        ancestor_ok = is_ancestor(EXPECTED_CERT_HEAD, pr["head_sha"])
    except Exception as exc:
        _fail(f"PR ancestry could not be checked: {exc}")
    if ancestor_ok is not True:
        _fail("PR ancestry check failed: certification candidate is not an ancestor of current PR HEAD")

    expected_artifact_name = f"h2-production-expand-verify-{EXPECTED_CERT_HEAD}"
    if artifact.get("total_count") != 1 or not isinstance(artifact.get("artifacts"), list) or len(artifact["artifacts"]) != 1:
        _fail("GitHub artifact list must be complete and contain exactly one item")
    item = artifact["artifacts"][0]
    if (
        type(item.get("id")) is not int
        or item["id"] <= 0
        or item["id"] != artifact.get("requested_artifact_id")
        or item.get("name") != expected_artifact_name
        or item.get("expired") is not False
        or str(item.get("digest", "")).removeprefix("sha256:") != zip_sha256
        or not item.get("created_at")
        or not item.get("expires_at")
    ):
        _fail("GitHub artifact digest, identity or availability differs from downloaded ZIP")
    return {
        "run_id": run_id,
        "report_pending_count": 0,
        "report_pending_count_basis": "pinned workflow Verify condition requires report.pending_count == 0; report log confirms reachable ledger and no pending migration",
        "actual_operation": "verify",
        "apply_noop_step_conclusion": "success",
        "apply_migration_step_conclusion": "skipped",
        "verify_job_conclusion": "success",
        "artifact_id": item["id"],
        "artifact_name": item["name"],
        "artifact_retention_days_from_pinned_workflow": 30,
        "artifact_created_at": item["created_at"],
        "artifact_expires_at": item["expires_at"],
    }


def derive_legacy_verify_attestation(
    archive_bytes: bytes,
    *,
    workflow_blob_sha: str,
    workflow_path: str,
    github_run: Mapping[str, Any],
    github_jobs: list[Mapping[str, Any]],
    jobs_total_count: int,
    job_logs: Mapping[str, str],
    github_artifacts: Mapping[str, Any],
    artifact_id: int,
    pr: Mapping[str, Any],
    is_ancestor: Callable[[str, str], bool],
) -> dict[str, Any]:
    """Derive a v2 Verify observation from the existing exact legacy producer."""
    if workflow_path != EXPECTED_WORKFLOW_PATH:
        _fail("workflow path is not the pinned DB Sync producer")
    if workflow_blob_sha != EXPECTED_WORKFLOW_BLOB_SHA:
        _fail("workflow blob differs from pinned certification producer")
    if type(artifact_id) is not int or artifact_id <= 0:
        _fail("requested GitHub artifact id must be a positive integer")
    members = _read_legacy_zip(archive_bytes)
    legacy = _json_object(members["h2-production-expand-verify-evidence.json"], "legacy H2 evidence")
    expected_keys = {
        "schema", "workflow_name", "run_id", "branch", "operation", "manifest",
        "verify_result", "candidate_sha", "payload_sha", "h2_expected_eligible_count",
        "h2_expected_cohort_digest", "h2_advisors_reviewed", "h2_advisors_result",
        "h2_advisors_artifact",
    }
    expected_legacy = {
        "schema": LEGACY_SCHEMA,
        "workflow_name": "DB Sync to Production",
        "branch": "certificacion",
        "operation": "apply",  # known producer bug; do not rewrite source bytes
        "manifest": "h2-expand-compat",
        "verify_result": "success",
        "candidate_sha": EXPECTED_CERT_HEAD,
        "payload_sha": HISTORICAL_CANDIDATE,
        "h2_expected_eligible_count": H2_EXPECTED_COUNT,
        "h2_expected_cohort_digest": H2_EXPECTED_DIGEST,
        "h2_advisors_reviewed": True,
        "h2_advisors_result": "no_new_high_or_critical_h2_findings",
        "h2_advisors_artifact": True,
    }
    if set(legacy) != expected_keys:
        _fail("legacy H2 evidence fields differ from pinned v1 schema")
    for key, expected in expected_legacy.items():
        if legacy.get(key) != expected:
            _fail(f"legacy H2 evidence {key} mismatch")
    zip_sha = _sha256(archive_bytes)
    artifacts = dict(github_artifacts)
    artifacts["requested_artifact_id"] = artifact_id
    producer_proof = _validate_run_and_jobs(
        github_run, github_jobs, jobs_total_count, job_logs, artifacts, pr, is_ancestor, zip_sha
    )
    if type(legacy.get("run_id")) is not int or legacy["run_id"] != producer_proof["run_id"]:
        _fail("legacy payload run id differs from GitHub run")
    security_raw = members["supabase-security-advisors.json"]
    performance_raw = members["supabase-performance-advisors.json"]
    security = _json_object(security_raw, "security Advisors")
    performance = _json_object(performance_raw, "performance Advisors")
    if _blocking_count(security) + _blocking_count(performance):
        _fail("legacy artifact contains blocking advisor findings")
    current = build_payload(
        operation="verify",
        event="workflow_dispatch",
        branch="certificacion",
        candidate_sha=EXPECTED_CERT_HEAD,
        branch_head_sha=EXPECTED_CERT_HEAD,
        run_id=producer_proof["run_id"],
        historical_payload_reference_sha=HISTORICAL_CANDIDATE,
        project_ref=H2_PROJECT_REF,
        expected_eligible_count=H2_EXPECTED_COUNT,
        expected_cohort_digest=H2_EXPECTED_DIGEST,
        report_job_conclusion="success",
        report_pending_count=producer_proof["report_pending_count"],
        apply_job_conclusion="success",
        apply_noop_step_conclusion=producer_proof["apply_noop_step_conclusion"],
        apply_migration_step_conclusion=producer_proof["apply_migration_step_conclusion"],
        verify_contract_conclusion="success",
        security_advisors_raw=security_raw,
        performance_advisors_raw=performance_raw,
    )
    producer_proof.update({
        "format": "legacy-v1-verify-only-derived",
        "legacy_schema": LEGACY_SCHEMA,
        "legacy_operation_label": "apply",
        "effective_operation": "verify",
        "raw_artifact_sha256": zip_sha,
        "workflow_path": EXPECTED_WORKFLOW_PATH,
        "workflow_blob_sha": workflow_blob_sha,
        "pre_run_advisors_review_flag": True,
        "pre_run_advisors_review_status": "not_independently_attested",
        "post_run_human_review_required": True,
        "advisor_sha256": {
            "security": _sha256(security_raw),
            "performance": _sha256(performance_raw),
        },
    })
    return {"current_verification": current, "producer_proof": producer_proof}
