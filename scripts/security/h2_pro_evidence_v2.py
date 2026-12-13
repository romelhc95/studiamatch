"""Fail-closed validator for the proposed H2 evidence lifecycle v2.

The immutable v1 Apply record and its expired artifact metadata remain separate
from a current Verify-only attestation. Only the sanitized attestation is
versioned; raw Supabase Advisor responses are never part of this format.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from typing import Any


HISTORICAL_CANDIDATE = "17d2d9b57fe9e5f32430a83ec843a3c3df9baa3b"
HISTORICAL_BOUNDARY = "646f14afa845ea3200f40ce919e273f090059c63"
HISTORICAL_ARTIFACT_ID = 13481325792
HISTORICAL_ARTIFACT_SHA256 = "7d370b48fb23a563a3ca3b9c51406b1b4bbaa5278f39fca2409bf4b97cb85a45"
HISTORICAL_RECORD_PATH = ".context/operaciones/h2_main_production_expand_evidence.json"
HISTORICAL_RECORD_SHA256 = "7082bb5a19f08a10f56cfb0d1198bb38021d575d05e18c144f81e799aed252f9"
EVIDENCE_PATH = ".context/operaciones/h2_main_production_evidence_v2.json"
H2_PROJECT_REF = "xwhtiqmboljkshrtviyw"
H2_EXPECTED_COUNT = 224
H2_EXPECTED_DIGEST = "sha256:c217dbffc9d50cca0e1f111fcddf1268db9a34e8671a409f3663dcfff1d735e9"
CURRENT_ARTIFACT_MEMBER = "h2-current-verification-evidence-v2.json"
LEGACY_V1_SOURCE_FORMAT = "legacy-v1-verify-only-derived"
CURRENT_V2_SOURCE_FORMAT = "sanitized-v2-live-artifact"
MAX_ARCHIVE_BYTES = 16 * 1024 * 1024
MAX_MEMBER_BYTES = 1024 * 1024


def _fail(message: str) -> None:
    raise ValueError(message)


def _is_sha(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}", value) is not None


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical_json_bytes(value: Mapping[str, Any]) -> bytes:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, indent=2).encode("utf-8") + b"\n"


def _json_object(raw: bytes, label: str) -> Mapping[str, Any]:
    try:
        value = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        _fail(f"{label} is not valid JSON: {exc}")
    if not isinstance(value, Mapping):
        _fail(f"{label} must be a JSON object")
    return value


def _is_ancestor(is_ancestor: Callable[[str, str], bool], ancestor: str, descendant: str, label: str) -> None:
    try:
        valid = is_ancestor(ancestor, descendant)
    except Exception as exc:
        _fail(f"{label} ancestry could not be checked: {exc}")
    if valid is not True:
        _fail(f"{label} ancestry mismatch")


def _validate_historical_installation(
    history: Mapping[str, Any],
    historical_record_bytes: bytes,
    is_ancestor: Callable[[str, str], bool],
) -> None:
    if history.get("record_path") != HISTORICAL_RECORD_PATH:
        _fail("historical evidence record path mismatch")
    if not isinstance(historical_record_bytes, bytes) or not historical_record_bytes:
        _fail("original historical evidence record is missing")
    if history.get("record_sha256") != sha256(historical_record_bytes):
        _fail("historical evidence record bytes changed")
    if sha256(historical_record_bytes) != HISTORICAL_RECORD_SHA256:
        _fail("historical evidence record differs from trusted v1 bytes")

    old_record = _json_object(historical_record_bytes, "historical evidence record")
    expected_record = {
        "schema": "h2-main-production-expand-evidence-v1",
        "workflow_name": "DB Sync to Production",
        "run_id": 42170267471,
        "branch": "certificacion",
        "candidate_sha": HISTORICAL_CANDIDATE,
        "payload_sha": HISTORICAL_CANDIDATE,
        "operation": "apply",
        "manifest": "h2-expand-compat",
        "verify_result": "success",
        "h2_expected_eligible_count": H2_EXPECTED_COUNT,
        "h2_expected_cohort_digest": H2_EXPECTED_DIGEST,
        "h2_advisors_reviewed": True,
        "h2_advisors_result": "no_new_high_or_critical_h2_findings",
        "h2_advisors_artifact": True,
    }
    if dict(old_record) != expected_record:
        _fail("historical Apply record does not match immutable v1 evidence")

    expected_artifact = {
        "id": HISTORICAL_ARTIFACT_ID,
        "name": f"h2-production-expand-verify-{HISTORICAL_CANDIDATE}",
        "sha256": HISTORICAL_ARTIFACT_SHA256,
        "retention_days": 30,
        "availability": "expired_unavailable",
        "bytes_recovered": False,
    }
    if dict(history.get("artifact", {})) != expected_artifact:
        _fail("historical artifact must remain explicitly expired and unavailable")
    if history.get("verified_main_boundary_sha") != HISTORICAL_BOUNDARY:
        _fail("historical verified-main boundary changed")
    _is_ancestor(is_ancestor, HISTORICAL_CANDIDATE, HISTORICAL_BOUNDARY, "historical candidate/boundary")


def _unpack_live_artifact(raw: bytes) -> bytes:
    if not isinstance(raw, bytes) or not raw or len(raw) > MAX_ARCHIVE_BYTES:
        _fail("current live artifact is missing or exceeds the size limit")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            infos = archive.infolist()
            names = [info.filename for info in infos]
            if len(names) != len(set(names)):
                _fail("current artifact contains duplicate member names")
            if names != [CURRENT_ARTIFACT_MEMBER]:
                _fail("current artifact members differ from the one-file sanitized allowlist")
            info = infos[0]
            if info.is_dir() or "/" in info.filename or "\\" in info.filename:
                _fail("current artifact member must be a flat file")
            if info.file_size > MAX_MEMBER_BYTES:
                _fail("current artifact member exceeds the size limit")
            return archive.read(info)
    except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
        _fail(f"current live artifact is invalid: {exc}")


def _parse_utc(value: Any, label: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        _fail(f"{label} timestamp is missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        _fail(f"{label} timestamp is invalid: {exc}")
    if parsed.tzinfo is None:
        _fail(f"{label} timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def _validate_current_record(
    current: Mapping[str, Any],
    is_ancestor: Callable[[str, str], bool],
) -> None:
    if current.get("schema") != "h2-current-verification-attestation-v2":
        _fail("current Verify attestation schema mismatch")
    if current.get("workflow_name") != "DB Sync to Production":
        _fail("current verification workflow mismatch")
    if not isinstance(current.get("run_id"), int) or current["run_id"] <= 0:
        _fail("current verification run id missing")
    if current.get("event") != "workflow_dispatch" or current.get("branch") != "certificacion":
        _fail("current verification must be a certificacion workflow_dispatch")

    candidate = current.get("candidate_sha")
    branch_head = current.get("branch_head_sha")
    if not _is_sha(candidate) or candidate != branch_head:
        _fail("candidate must equal the current certification HEAD")
    _is_ancestor(is_ancestor, HISTORICAL_BOUNDARY, candidate, "current candidate/boundary")
    _is_ancestor(is_ancestor, HISTORICAL_CANDIDATE, candidate, "current candidate/history")

    expected = {
        "operation": "verify",
        "manifest": "h2-expand-compat",
        "historical_payload_reference_sha": HISTORICAL_CANDIDATE,
        "apply_authorized": False,
        "backup_pitr_verified": False,
        "ddl_authorization_id": "",
        "project_ref": H2_PROJECT_REF,
        "expected_eligible_count": H2_EXPECTED_COUNT,
        "expected_cohort_digest": H2_EXPECTED_DIGEST,
        "report_job_conclusion": "success",
        "report_pending_count": 0,
        "apply_job_conclusion": "success",
        "apply_noop_step_conclusion": "success",
        "apply_migration_step_conclusion": "skipped",
        "verify_contract_conclusion": "success",
    }
    for key, expected_value in expected.items():
        if current.get(key) != expected_value:
            _fail(f"current Verify {key} mismatch")
    advisors = current.get("advisors")
    if not isinstance(advisors, Mapping):
        _fail("sanitized advisor evidence summary is missing")
    if not _is_sha256(advisors.get("security_sha256")) or not _is_sha256(advisors.get("performance_sha256")):
        _fail("advisor response digest missing or invalid")
    if advisors.get("blocking_high_critical") != 0:
        _fail("advisor evidence reports blocking findings")
    if set(advisors) != {"security_sha256", "performance_sha256", "blocking_high_critical"}:
        _fail("advisor summary contains non-allowlisted fields")


def _validate_source_artifact(source: Mapping[str, Any], current: Mapping[str, Any]) -> None:
    source_format = source.get("format", CURRENT_V2_SOURCE_FORMAT)
    if source_format == LEGACY_V1_SOURCE_FORMAT:
        from scripts.security.h2_v1_adapter import (
            EXPECTED_CERT_HEAD,
            EXPECTED_WORKFLOW_BLOB_SHA,
            EXPECTED_WORKFLOW_PATH,
            LEGACY_SCHEMA,
        )

        expected = {
            "format": LEGACY_V1_SOURCE_FORMAT,
            "id": source.get("id"),
            "name": f"h2-production-expand-verify-{EXPECTED_CERT_HEAD}",
            "sha256": source.get("sha256"),
            "retention_days": 30,
            "workflow_path": EXPECTED_WORKFLOW_PATH,
            "workflow_blob_sha": EXPECTED_WORKFLOW_BLOB_SHA,
            "legacy_schema": LEGACY_SCHEMA,
            "legacy_operation_label": "apply",
            "effective_operation": "verify",
            "pre_run_advisors_review_flag": True,
            "pre_run_advisors_review_status": "not_independently_attested",
            "artifact_created_at": source.get("artifact_created_at"),
        }
        if dict(source) != expected:
            _fail("legacy v1 Verify source provenance differs from the pinned producer")
        if current.get("candidate_sha") != EXPECTED_CERT_HEAD:
            _fail("legacy v1 source candidate is not the pinned certification HEAD")
        if not isinstance(source.get("id"), int) or source["id"] <= 0:
            _fail("legacy v1 source artifact id is missing")
        if not _is_sha256(source.get("sha256")):
            _fail("legacy v1 source artifact digest must be a bare SHA-256")
        if not isinstance(source.get("artifact_created_at"), str) or not source["artifact_created_at"]:
            _fail("legacy v1 source artifact creation time is missing")
        return

    if source_format != CURRENT_V2_SOURCE_FORMAT:
        _fail("current source artifact format is not allowlisted")
    expected_name = f"h2-production-expand-verify-v2-{current['candidate_sha']}-{current['run_id']}"
    if source.get("name") != expected_name:
        _fail("current artifact name must bind candidate and run id")
    if not isinstance(source.get("id"), int) or source["id"] <= 0:
        _fail("current artifact id is missing")
    if not _is_sha256(source.get("sha256")):
        _fail("current artifact digest must be a bare SHA-256")
    if source.get("retention_days") != 90:
        _fail("current artifact retention policy differs from the Verify-only contract")


def github_live_lookup_ids(envelope: Mapping[str, Any]) -> tuple[int, int]:
    """Return safe numeric IDs for fixed-host GitHub API reads from a candidate envelope."""
    current = envelope.get("current_verification")
    source = envelope.get("source_artifact")
    if not isinstance(current, Mapping) or not isinstance(source, Mapping):
        _fail("current verification and source artifact objects are required")
    run_id = current.get("run_id")
    artifact_id = source.get("id")
    if type(run_id) is not int or run_id <= 0:
        _fail("current GitHub run id must be a positive integer")
    if type(artifact_id) is not int or artifact_id <= 0:
        _fail("current GitHub artifact id must be a positive integer")
    candidate = current.get("candidate_sha")
    if not _is_sha(candidate):
        _fail("current GitHub candidate SHA is invalid")
    source_format = source.get("format", CURRENT_V2_SOURCE_FORMAT)
    if source_format == LEGACY_V1_SOURCE_FORMAT:
        from scripts.security.h2_v1_adapter import EXPECTED_CERT_HEAD

        expected_name = f"h2-production-expand-verify-{EXPECTED_CERT_HEAD}"
    elif source_format == CURRENT_V2_SOURCE_FORMAT:
        expected_name = f"h2-production-expand-verify-v2-{candidate}-{run_id}"
    else:
        _fail("current GitHub source artifact format is not allowlisted")
    if source.get("name") != expected_name:
        _fail("current GitHub artifact name is not bound to candidate and run id")
    return run_id, artifact_id


def _validate_durable_attestation(durable: Mapping[str, Any], current_bytes: bytes) -> None:
    if durable.get("format") != "versioned-sanitized-attestation-v2":
        _fail("durable evidence must be a versioned sanitized attestation")
    if durable.get("path") != EVIDENCE_PATH:
        _fail("durable attestation path mismatch")
    if durable.get("sha256") != sha256(current_bytes):
        _fail("durable attestation digest differs from the current Verify record")


def _validate_review(
    github_reviews: list[Mapping[str, Any]] | None,
    source: Mapping[str, Any],
    current_bytes: bytes,
    artifact_created_at: str,
    expected_pr_number: int | None,
    expected_review_commit_sha: str | None,
) -> None:
    if not isinstance(github_reviews, list):
        _fail("new or changed v2 evidence requires the actual GitHub PR review record")
    if expected_pr_number is None or not _is_sha(expected_review_commit_sha):
        _fail("current PR identity is required to validate human review")
    required_receipts = (
        f"H2-VERIFY-ARTIFACT-SHA256: {source.get('sha256')}",
        f"H2-VERIFY-ATTESTATION-SHA256: {sha256(current_bytes)}",
    )
    is_legacy = source.get("format") == LEGACY_V1_SOURCE_FORMAT
    required_state = "APPROVED" if is_legacy else "COMMENTED"
    expected_pr_url = f"https://api.github.com/repos/romelhc95/studiamatch/pulls/{expected_pr_number}"
    native_receipt = ["H2-VERIFY-REVIEW: CONFIRMED", *required_receipts]
    artifact_created = _parse_utc(artifact_created_at, "source artifact creation")
    valid = []
    for item in github_reviews:
        if not isinstance(item, Mapping):
            continue
        user = item.get("user")
        body = item.get("body")
        if (
            not isinstance(user, Mapping)
            or user.get("login") != "romelhc95-approver"
            or item.get("state") != required_state
            or item.get("pull_request_url") != expected_pr_url
            or item.get("commit_id") != expected_review_commit_sha
            or not isinstance(body, str)
        ):
            continue
        if is_legacy:
            if not all(receipt in body for receipt in required_receipts):
                continue
        elif body.splitlines() != native_receipt:
            continue
        submitted_at = _parse_utc(item.get("submitted_at"), "GitHub PR review")
        if submitted_at > artifact_created:
            valid.append(item)
    if len(valid) != 1:
        review_kind = "human approval" if is_legacy else "H2 review receipt"
        _fail(f"no unique authorized {review_kind} binds the live artifact and attestation to the current PR HEAD")


def _validate_github_run_and_artifact(
    current: Mapping[str, Any],
    source: Mapping[str, Any],
    github_run: Mapping[str, Any],
    github_jobs: list[Mapping[str, Any]],
    jobs_total_count: int,
    github_artifacts: Mapping[str, Any],
    live_zip_sha256: str,
) -> str:
    run_id = current["run_id"]
    for key, expected in (
        ("id", run_id),
        ("name", "DB Sync to Production"),
        ("head_branch", "certificacion"),
        ("head_sha", current["candidate_sha"]),
        ("event", "workflow_dispatch"),
        ("conclusion", "success"),
    ):
        if github_run.get(key) != expected:
            _fail(f"GitHub run {key} does not match the archived Verify record")

    required_jobs = {
        "Report pending migrations": {"Verify immutable candidate": "success", "Report pending migrations dry-run": "success"},
        "Apply pending migrations": {
            "Verify immutable candidate": "success",
            "Confirm verify no-op": "success",
            "Apply migrations to Pro": "skipped",
        },
        "Verify target schema": {
            "Verify immutable candidate": "success",
            "Run target schema check": "success",
            "Report target schema result": "success",
            "Write H2 production expand verify evidence": "success",
            "Upload H2 current Verify-only evidence": "success",
        },
    }
    if jobs_total_count != len(github_jobs):
        _fail("GitHub jobs API response is incomplete or pagination is required")
    seen: set[str] = set()
    for job in github_jobs:
        name = job.get("name")
        if name not in required_jobs:
            continue
        if name in seen:
            _fail(f"duplicate GitHub job record: {name}")
        seen.add(name)
        if job.get("run_id") != run_id or job.get("conclusion") != "success":
            _fail(f"GitHub job did not succeed in the expected run: {name}")
        steps = {step.get("name"): step.get("conclusion") for step in job.get("steps", [])}
        for step_name, conclusion in required_jobs[name].items():
            if steps.get(step_name) != conclusion:
                _fail(f"GitHub step {name}/{step_name} did not have conclusion {conclusion}")
    if seen != set(required_jobs):
        _fail("required Report/Apply-no-op/Verify jobs are missing")

    if not isinstance(github_artifacts, Mapping):
        _fail("GitHub artifacts API response is invalid")
    artifacts = github_artifacts.get("artifacts")
    total_count = github_artifacts.get("total_count")
    if not isinstance(artifacts, list) or not isinstance(total_count, int) or total_count != len(artifacts):
        _fail("GitHub artifacts API response is incomplete or pagination is required")
    matches = [item for item in artifacts if isinstance(item, Mapping) and item.get("id") == source.get("id")]
    if len(matches) != 1:
        _fail("expected exactly one live GitHub artifact id")
    live = matches[0]
    if live.get("name") != source.get("name"):
        _fail("GitHub artifact name differs from the sanitized attestation")
    if live.get("expired") is not False:
        _fail("new current artifact is expired or its availability is unknown")
    live_digest = str(live.get("digest", "")).removeprefix("sha256:")
    if live_digest != source.get("sha256") or live_digest != live_zip_sha256:
        _fail("GitHub artifact digest differs from the source metadata or live ZIP")
    created_at = live.get("created_at")
    if not isinstance(created_at, str) or not created_at:
        _fail("GitHub artifact creation time is missing")
    return created_at


def build_evidence_envelope(
    current: Mapping[str, Any],
    *,
    historical_record_bytes: bytes,
    live_artifact_zip_bytes: bytes,
    github_run: Mapping[str, Any],
    github_jobs: list[Mapping[str, Any]],
    jobs_total_count: int,
    github_artifacts: Mapping[str, Any],
    is_ancestor: Callable[[str, str], bool],
) -> dict[str, Any]:
    """Build the durable sanitized envelope after validating one live run.

    Human approval is intentionally not embedded here: the PR reviewer must
    approve the envelope commit with both digests in the review body, and the
    PR gate validates that live review against the exact head.
    """
    _validate_current_record(current, is_ancestor)
    current_bytes = canonical_json_bytes(current)
    if _unpack_live_artifact(live_artifact_zip_bytes) != current_bytes:
        _fail("live artifact member differs from the sanitized current Verify record")
    matching = [
        item for item in github_artifacts.get("artifacts", [])
        if isinstance(item, Mapping)
        and item.get("name") == f"h2-production-expand-verify-v2-{current['candidate_sha']}-{current['run_id']}"
    ] if isinstance(github_artifacts, Mapping) else []
    if len(matching) != 1:
        _fail("expected exactly one live Verify artifact with the candidate/run name")
    api_artifact = dict(matching[0])
    api_artifact["sha256"] = str(api_artifact.get("digest", "")).removeprefix("sha256:")
    source = {
        "format": CURRENT_V2_SOURCE_FORMAT,
        "id": api_artifact.get("id"),
        "name": api_artifact.get("name"),
        "sha256": api_artifact.get("sha256"),
        "retention_days": 90,
    }
    _validate_github_run_and_artifact(
        current,
        source,
        github_run,
        github_jobs,
        jobs_total_count,
        github_artifacts,
        sha256(live_artifact_zip_bytes),
    )
    history = {
        "record_path": HISTORICAL_RECORD_PATH,
        "record_sha256": sha256(historical_record_bytes),
        "verified_main_boundary_sha": HISTORICAL_BOUNDARY,
        "artifact": {
            "id": HISTORICAL_ARTIFACT_ID,
            "name": f"h2-production-expand-verify-{HISTORICAL_CANDIDATE}",
            "sha256": HISTORICAL_ARTIFACT_SHA256,
            "retention_days": 30,
            "availability": "expired_unavailable",
            "bytes_recovered": False,
        },
    }
    _validate_historical_installation(history, historical_record_bytes, is_ancestor)
    return {
        "schema": "h2-main-production-evidence-v2",
        "historical_installation": history,
        "current_verification": dict(current),
        "source_artifact": source,
        "durable_attestation": {
            "format": "versioned-sanitized-attestation-v2",
            "path": EVIDENCE_PATH,
            "sha256": sha256(current_bytes),
        },
    }


def build_legacy_v1_evidence_envelope(
    archive_bytes: bytes,
    *,
    historical_record_bytes: bytes,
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
    """Adapt the pinned three-file v1 ZIP into a separate Verify-only v2 record.

    The legacy `operation=apply` label is retained in `source_artifact`; only
    successful pinned-workflow step outcomes can justify the effective
    Verify-only operation. This does not claim that the legacy boolean input
    is independent proof of a prior human Advisor review.
    """
    from scripts.security.h2_v1_adapter import (
        EXPECTED_WORKFLOW_BLOB_SHA,
        EXPECTED_WORKFLOW_PATH,
        LEGACY_SCHEMA,
        derive_legacy_verify_attestation,
    )

    if type(artifact_id) is not int or artifact_id <= 0:
        _fail("legacy v1 artifact id must be a positive integer")
    result = derive_legacy_verify_attestation(
        archive_bytes,
        workflow_blob_sha=workflow_blob_sha,
        workflow_path=workflow_path,
        github_run=github_run,
        github_jobs=github_jobs,
        jobs_total_count=jobs_total_count,
        job_logs=job_logs,
        github_artifacts=github_artifacts,
        artifact_id=artifact_id,
        pr=pr,
        is_ancestor=is_ancestor,
    )
    current = result["current_verification"]
    proof = result["producer_proof"]
    if workflow_path != EXPECTED_WORKFLOW_PATH or workflow_blob_sha != EXPECTED_WORKFLOW_BLOB_SHA:
        _fail("legacy v1 workflow source is not pinned")
    _validate_current_record(current, is_ancestor)
    source = {
        "format": LEGACY_V1_SOURCE_FORMAT,
        "id": artifact_id,
        "name": proof["artifact_name"],
        "sha256": proof["raw_artifact_sha256"],
        "retention_days": proof["artifact_retention_days_from_pinned_workflow"],
        "workflow_path": workflow_path,
        "workflow_blob_sha": workflow_blob_sha,
        "legacy_schema": LEGACY_SCHEMA,
        "legacy_operation_label": proof["legacy_operation_label"],
        "effective_operation": proof["effective_operation"],
        "pre_run_advisors_review_flag": proof["pre_run_advisors_review_flag"],
        "pre_run_advisors_review_status": proof["pre_run_advisors_review_status"],
        "artifact_created_at": proof["artifact_created_at"],
    }
    _validate_source_artifact(source, current)
    history = {
        "record_path": HISTORICAL_RECORD_PATH,
        "record_sha256": sha256(historical_record_bytes),
        "verified_main_boundary_sha": HISTORICAL_BOUNDARY,
        "artifact": {
            "id": HISTORICAL_ARTIFACT_ID,
            "name": f"h2-production-expand-verify-{HISTORICAL_CANDIDATE}",
            "sha256": HISTORICAL_ARTIFACT_SHA256,
            "retention_days": 30,
            "availability": "expired_unavailable",
            "bytes_recovered": False,
        },
    }
    _validate_historical_installation(history, historical_record_bytes, is_ancestor)
    current_bytes = canonical_json_bytes(current)
    return {
        "schema": "h2-main-production-evidence-v2",
        "historical_installation": history,
        "current_verification": dict(current),
        "source_artifact": source,
        "durable_attestation": {
            "format": "versioned-sanitized-attestation-v2",
            "path": EVIDENCE_PATH,
            "sha256": sha256(current_bytes),
        },
    }


def validate_evidence_v2(
    envelope: Mapping[str, Any],
    *,
    historical_record_bytes: bytes,
    trusted_main_historical_record_bytes: bytes,
    candidate_envelope_bytes: bytes,
    trusted_main_envelope_bytes: bytes | None,
    live_artifact_zip_bytes: bytes | None,
    github_run: Mapping[str, Any] | None,
    github_jobs: list[Mapping[str, Any]] | None,
    jobs_total_count: int | None,
    github_artifacts: Mapping[str, Any] | None,
    github_reviews: list[Mapping[str, Any]] | None,
    expected_pr_number: int | None,
    expected_review_commit_sha: str | None,
    is_ancestor: Callable[[str, str], bool],
    github_job_logs: Mapping[str, str] | None = None,
    github_pr: Mapping[str, Any] | None = None,
    workflow_blob_sha: str | None = None,
    workflow_path: str | None = None,
) -> str:
    """Validate an immutable v1 history and separate sanitized Verify attestation.

    A byte-identical v2 envelope trusted by the PR base is reused even after its
    temporary Actions ZIP expires. Any new/changed envelope requires the live
    artifact ZIP plus complete GitHub run, jobs and artifact metadata.
    """
    if not isinstance(envelope, Mapping) or envelope.get("schema") != "h2-main-production-evidence-v2":
        _fail("H2 evidence v2 schema mismatch")
    if candidate_envelope_bytes != canonical_json_bytes(envelope):
        _fail("candidate envelope bytes are not the canonical archived record")
    if historical_record_bytes != trusted_main_historical_record_bytes:
        _fail("historical v1 evidence must remain byte-identical to trusted main")

    history = envelope.get("historical_installation")
    if not isinstance(history, Mapping):
        _fail("historical installation provenance missing")
    _validate_historical_installation(history, historical_record_bytes, is_ancestor)

    current = envelope.get("current_verification")
    if not isinstance(current, Mapping):
        _fail("current verification record missing; expired historical artifact is not a substitute")
    _validate_current_record(current, is_ancestor)
    if not _is_sha(expected_review_commit_sha):
        _fail("current PR HEAD SHA is required to bind H2 Verify evidence")
    _is_ancestor(
        is_ancestor,
        current["candidate_sha"],
        expected_review_commit_sha,
        "current Verify candidate/PR HEAD",
    )
    current_bytes = canonical_json_bytes(current)

    source = envelope.get("source_artifact")
    durable = envelope.get("durable_attestation")
    if not isinstance(source, Mapping):
        _fail("current source artifact metadata missing")
    if not isinstance(durable, Mapping):
        _fail("durable sanitized attestation metadata missing")
    _validate_source_artifact(source, current)
    _validate_durable_attestation(durable, current_bytes)

    unchanged = trusted_main_envelope_bytes is not None and candidate_envelope_bytes == trusted_main_envelope_bytes
    if unchanged:
        return "trusted-main-attestation"

    if live_artifact_zip_bytes is None:
        _fail("new or changed v2 evidence requires a live GitHub Verify artifact")
    if github_run is None or github_jobs is None or jobs_total_count is None or github_artifacts is None:
        _fail("new or changed v2 evidence requires complete live GitHub run/job/artifact metadata")
    if jobs_total_count < 0:
        _fail("GitHub jobs total_count is invalid")
    if source.get("format") == LEGACY_V1_SOURCE_FORMAT:
        if github_job_logs is None or github_pr is None or workflow_blob_sha is None or workflow_path is None:
            _fail("new or changed legacy v1 evidence requires pinned workflow, job logs and current PR metadata")
        expected_envelope = build_legacy_v1_evidence_envelope(
            live_artifact_zip_bytes,
            historical_record_bytes=historical_record_bytes,
            workflow_blob_sha=workflow_blob_sha,
            workflow_path=workflow_path,
            github_run=github_run,
            github_jobs=github_jobs,
            jobs_total_count=jobs_total_count,
            job_logs=github_job_logs,
            github_artifacts=github_artifacts,
            artifact_id=source["id"],
            pr=github_pr,
            is_ancestor=is_ancestor,
        )
        if (
            canonical_json_bytes(expected_envelope["current_verification"]) != current_bytes
            or expected_envelope["source_artifact"] != dict(source)
            or expected_envelope["durable_attestation"] != dict(durable)
        ):
            _fail("legacy v1-derived current Verify envelope differs from live pinned evidence")
        _validate_review(
            github_reviews,
            source,
            current_bytes,
            source["artifact_created_at"],
            expected_pr_number,
            expected_review_commit_sha,
        )
        return "live-legacy-v1-verify-artifact-validated"

    live_member = _unpack_live_artifact(live_artifact_zip_bytes)
    if live_member != current_bytes:
        _fail("live artifact member differs from the sanitized current Verify record")
    zip_digest = sha256(live_artifact_zip_bytes)
    artifact_created_at = _validate_github_run_and_artifact(
        current,
        source,
        github_run,
        github_jobs,
        jobs_total_count,
        github_artifacts,
        zip_digest,
    )
    _validate_review(
        github_reviews,
        source,
        current_bytes,
        artifact_created_at,
        expected_pr_number,
        expected_review_commit_sha,
    )
    return "live-verify-artifact-validated"


def canonical_json_sha256(value: Mapping[str, Any]) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")).hexdigest()
