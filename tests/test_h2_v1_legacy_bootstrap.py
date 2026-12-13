from __future__ import annotations

import hashlib
import io
import json
import unittest
import zipfile
from pathlib import Path

from scripts.security.h2_pro_evidence_v2 import (
    EVIDENCE_PATH,
    HISTORICAL_BOUNDARY,
    HISTORICAL_CANDIDATE,
    HISTORICAL_RECORD_PATH,
    H2_EXPECTED_COUNT,
    H2_EXPECTED_DIGEST,
    H2_PROJECT_REF,
    build_legacy_v1_evidence_envelope,
    canonical_json_bytes,
    validate_evidence_v2,
)
from scripts.security.h2_v1_adapter import (
    EXPECTED_CERT_HEAD,
    EXPECTED_WORKFLOW_BLOB_SHA,
    EXPECTED_WORKFLOW_PATH,
    extract_verified_job_log_markers,
)


RUN_ID = 49900001234
ARTIFACT_ID = 19990001234
PR_HEAD = "fff6d34e82d8a78af3c45691bdc328bb17715f89"
ARTIFACT_CREATED = "2026-12-06T17:00:00Z"


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _zip(members: dict[str, bytes]) -> bytes:
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, body in members.items():
            archive.writestr(name, body)
    return stream.getvalue()


def _graph_ancestor(ancestor: str, descendant: str) -> bool:
    return ancestor == descendant or (ancestor, descendant) in {
        (HISTORICAL_CANDIDATE, HISTORICAL_BOUNDARY),
        (HISTORICAL_BOUNDARY, EXPECTED_CERT_HEAD),
        (HISTORICAL_CANDIDATE, EXPECTED_CERT_HEAD),
        (EXPECTED_CERT_HEAD, PR_HEAD),
        (HISTORICAL_CANDIDATE, PR_HEAD),
    }


def _jobs() -> list[dict]:
    return [
        {"run_id": RUN_ID, "name": "Detect DB changes", "conclusion": "success", "steps": [
            {"name": "Resolve immutable candidate", "conclusion": "success"},
            {"name": "Verify immutable candidate", "conclusion": "success"},
            {"name": "Detect db path changes", "conclusion": "success"},
        ]},
        {"run_id": RUN_ID, "name": "DB Sync Detect Only", "conclusion": "skipped", "steps": []},
        {"run_id": RUN_ID, "name": "DB contract preflight", "conclusion": "success", "steps": [
            {"name": "Verify immutable candidate", "conclusion": "success"},
            {"name": "Validate closed Pro manifest offline", "conclusion": "success"},
        ]},
        {"run_id": RUN_ID, "name": "Report pending migrations", "conclusion": "success", "steps": [
            {"name": "Verify immutable candidate", "conclusion": "success"},
            {"name": "Setup Python", "conclusion": "success"},
            {"name": "Install dependencies", "conclusion": "success"},
            {"name": "H2 Pro preflight digest report", "conclusion": "skipped"},
            {"name": "Report pending migrations dry-run", "conclusion": "success"},
            {"name": "Confirm report-only mode", "conclusion": "success"},
            {"name": "Upload H2 Pro preflight report", "conclusion": "skipped"},
        ]},
        {"run_id": RUN_ID, "name": "Apply pending migrations", "conclusion": "success", "steps": [
            {"name": "Verify immutable candidate", "conclusion": "success"},
            {"name": "Confirm verify no-op", "conclusion": "success"},
            {"name": "Verify explicit DDL authorization", "conclusion": "skipped"},
            {"name": "Setup Python", "conclusion": "skipped"},
            {"name": "Install dependencies", "conclusion": "skipped"},
            {"name": "Verify production controls before migrations", "conclusion": "skipped"},
            {"name": "Apply migrations to Pro", "conclusion": "skipped"},
        ]},
        {"run_id": RUN_ID, "name": "Verify target schema", "conclusion": "success", "steps": [
            {"name": "Verify immutable candidate", "conclusion": "success"},
            {"name": "Setup Python", "conclusion": "success"},
            {"name": "Install dependencies", "conclusion": "success"},
            {"name": "Run target schema check", "conclusion": "success"},
            {"name": "Report target schema result", "conclusion": "success"},
            {"name": "Write H2 production expand verify evidence", "conclusion": "success"},
            {"name": "Upload H2 production expand verify evidence", "conclusion": "success"},
        ]},
        {"run_id": RUN_ID, "name": "FG2 deferred to scheduled production window", "conclusion": "success", "steps": [
            {"name": "Confirm deferred production scraping", "conclusion": "success"},
        ]},
    ]


def _fixture() -> dict:
    legacy = {
        "schema": "h2-main-production-expand-evidence-v1",
        "workflow_name": "DB Sync to Production",
        "run_id": RUN_ID,
        "branch": "certificacion",
        "operation": "apply",  # pinned v1 producer bug; must remain visible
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
    raw_zip = _zip({
        "h2-production-expand-verify-evidence.json": canonical_json_bytes(legacy),
        "supabase-performance-advisors.json": b'{"findings":[],"private_detail":"do not persist"}',
        "supabase-security-advisors.json": b'{"findings":[],"private_detail":"do not persist"}',
    })
    run = {
        "id": RUN_ID,
        "name": "DB Sync to Production",
        "path": EXPECTED_WORKFLOW_PATH,
        "head_branch": "certificacion",
        "head_sha": EXPECTED_CERT_HEAD,
        "event": "workflow_dispatch",
        "status": "completed",
        "conclusion": "success",
    }
    jobs = _jobs()
    artifacts = {"total_count": 1, "artifacts": [{
        "id": ARTIFACT_ID,
        "name": f"h2-production-expand-verify-{EXPECTED_CERT_HEAD}",
        "expired": False,
        "digest": f"sha256:{_sha(raw_zip)}",
        "created_at": ARTIFACT_CREATED,
        "expires_at": "2027-01-05T17:00:00Z",
    }]}
    pr = {"number": 607, "state": "open", "base_ref": "main", "same_repo": True, "head_sha": PR_HEAD}
    logs = {
        "Report pending migrations": "No hay migrations pendientes. Todo al día.\n",
        "Apply pending migrations": "operation=verify with no pending migrations; apply job is a no-op and succeeds.\n",
        "Verify target schema": "Target schema check PASSED\n",
    }
    return {
        "zip": raw_zip, "run": run, "jobs": jobs, "jobs_total_count": len(jobs),
        "artifacts": artifacts, "pr": pr, "logs": logs,
        "historical": Path(HISTORICAL_RECORD_PATH).read_bytes(),
    }


def _build(f: dict) -> dict:
    return build_legacy_v1_evidence_envelope(
        f["zip"], historical_record_bytes=f["historical"],
        workflow_blob_sha=EXPECTED_WORKFLOW_BLOB_SHA,
        workflow_path=EXPECTED_WORKFLOW_PATH, github_run=f["run"],
        github_jobs=f["jobs"], jobs_total_count=f["jobs_total_count"],
        job_logs=f["logs"], github_artifacts=f["artifacts"],
        artifact_id=ARTIFACT_ID, pr=f["pr"], is_ancestor=_graph_ancestor,
    )


def _reviews(envelope: dict) -> list[dict]:
    source_sha = envelope["source_artifact"]["sha256"]
    current_sha = _sha(canonical_json_bytes(envelope["current_verification"]))
    return [{
        "user": {"login": "romelhc95-approver"},
        "state": "APPROVED",
        "pull_request_url": "https://api.github.com/repos/romelhc95/studiamatch/pulls/607",
        "commit_id": PR_HEAD,
        "submitted_at": "2026-12-06T18:00:00Z",
        "body": f"H2-VERIFY-ARTIFACT-SHA256: {source_sha}\nH2-VERIFY-ATTESTATION-SHA256: {current_sha}",
    }]


def _validate(f: dict, envelope: dict, **overrides) -> str:
    args = {
        "historical_record_bytes": f["historical"],
        "trusted_main_historical_record_bytes": f["historical"],
        "candidate_envelope_bytes": canonical_json_bytes(envelope),
        "trusted_main_envelope_bytes": None,
        "live_artifact_zip_bytes": f["zip"],
        "github_run": f["run"],
        "github_jobs": f["jobs"],
        "jobs_total_count": f["jobs_total_count"],
        "github_artifacts": f["artifacts"],
        "github_reviews": _reviews(envelope),
        "expected_pr_number": 607,
        "expected_review_commit_sha": PR_HEAD,
        "github_job_logs": f["logs"],
        "github_pr": f["pr"],
        "workflow_blob_sha": EXPECTED_WORKFLOW_BLOB_SHA,
        "workflow_path": EXPECTED_WORKFLOW_PATH,
        "is_ancestor": _graph_ancestor,
    }
    args.update(overrides)
    return validate_evidence_v2(envelope, **args)


class LegacyV1BootstrapTests(unittest.TestCase):
    def test_only_required_log_markers_are_retained_and_missing_marker_fails(self):
        evidence = extract_verified_job_log_markers(
            "Report pending migrations",
            "No hay migrations pendientes. Todo al día.\nprivate-report-line\n",
            "Apply pending migrations",
            "::group::Confirm verify no-op\noperation=verify with no pending migrations; apply job is a no-op and succeeds.\n::endgroup::secret-marker-must-not-persist\n",
            "Verify target schema",
            "Target schema check PASSED\nsecret-marker-must-not-persist\n",
        )
        self.assertEqual(set(evidence), {"Report pending migrations", "Apply pending migrations", "Verify target schema"})
        self.assertEqual(evidence["Report pending migrations"], "No hay migrations pendientes. Todo al día.")
        self.assertNotIn("private-report-line", json.dumps(evidence))
        self.assertNotIn("secret-marker", json.dumps(evidence))
        with self.assertRaisesRegex(ValueError, "Report pending migrations"):
            extract_verified_job_log_markers(
                "Report pending migrations", "Migrations pendientes: 1 PENDIENTE\n",
                "Apply pending migrations", "operation=verify with no pending migrations; apply job is a no-op and succeeds.",
                "Verify target schema", "Target schema check PASSED",
            )
        with self.assertRaisesRegex(ValueError, "no-op log"):
            extract_verified_job_log_markers(
                "Report pending migrations", "No hay migrations pendientes. Todo al día.",
                "Apply pending migrations", "", "Verify target schema", "Target schema check PASSED",
            )

    def test_real_v1_contract_fixture_builds_separate_sanitized_verify_envelope(self):
        f = _fixture()
        envelope = _build(f)
        source = envelope["source_artifact"]
        self.assertEqual(source["format"], "legacy-v1-verify-only-derived")
        self.assertEqual(source["legacy_operation_label"], "apply")
        self.assertEqual(source["effective_operation"], "verify")
        self.assertEqual(source["sha256"], _sha(f["zip"]))
        self.assertEqual(envelope["current_verification"]["operation"], "verify")
        self.assertNotIn(b"private_detail", canonical_json_bytes(envelope))
        self.assertEqual(_validate(f, envelope), "live-legacy-v1-verify-artifact-validated")

    def test_v1_mislabel_is_preserved_and_must_not_be_rewritten_as_verify(self):
        f = _fixture()
        with zipfile.ZipFile(io.BytesIO(f["zip"])) as source:
            members = {name: source.read(name) for name in source.namelist()}
        legacy = json.loads(members["h2-production-expand-verify-evidence.json"])
        legacy["operation"] = "verify"
        members["h2-production-expand-verify-evidence.json"] = canonical_json_bytes(legacy)
        f["zip"] = _zip(members)
        f["artifacts"]["artifacts"][0]["digest"] = f"sha256:{_sha(f['zip'])}"
        with self.assertRaisesRegex(ValueError, "legacy H2 evidence operation"):
            _build(f)

    def test_v1_noop_and_skipped_migration_are_both_required(self):
        for step_name, conclusion in (("Confirm verify no-op", "skipped"), ("Apply migrations to Pro", "success")):
            f = _fixture()
            job = next(job for job in f["jobs"] if job["name"] == "Apply pending migrations")
            next(step for step in job["steps"] if step["name"] == step_name)["conclusion"] = conclusion
            with self.subTest(step=step_name), self.assertRaises(ValueError):
                _build(f)

    def test_v1_report_must_confirm_no_pending_and_verify_gate_is_bound_to_that_result(self):
        f = _fixture()
        f["logs"]["Report pending migrations"] = "Migrations pendientes: 1\nPENDIENTE\n"
        with self.assertRaisesRegex(ValueError, "Report pending migrations"):
            _build(f)
        f = _fixture()
        f["logs"]["Report pending migrations"] = "Dry-run offline: no se pudo consultar ledger remoto\n"
        with self.assertRaisesRegex(ValueError, "Report pending migrations"):
            _build(f)

    def test_v1_pinned_source_run_refs_and_job_pagination_are_required(self):
        f = _fixture()
        with self.assertRaisesRegex(ValueError, "workflow blob"):
            build_legacy_v1_evidence_envelope(
                f["zip"], historical_record_bytes=f["historical"], workflow_blob_sha="0" * 40,
                workflow_path=EXPECTED_WORKFLOW_PATH, github_run=f["run"], github_jobs=f["jobs"],
                jobs_total_count=f["jobs_total_count"], job_logs=f["logs"], github_artifacts=f["artifacts"],
                artifact_id=ARTIFACT_ID, pr=f["pr"], is_ancestor=_graph_ancestor,
            )
        f = _fixture()
        f["jobs_total_count"] += 1
        with self.assertRaisesRegex(ValueError, "pagination"):
            _build(f)
        f = _fixture()
        f["run"]["head_sha"] = "0" * 40
        with self.assertRaisesRegex(ValueError, "head_sha"):
            _build(f)

    def test_v1_artifact_digest_expiry_and_advisor_findings_fail_closed(self):
        f = _fixture()
        f["artifacts"]["artifacts"][0]["digest"] = f"sha256:{'0' * 64}"
        with self.assertRaisesRegex(ValueError, "artifact digest"):
            _build(f)
        f = _fixture()
        f["artifacts"]["artifacts"][0]["expired"] = True
        with self.assertRaisesRegex(ValueError, "artifact digest"):
            _build(f)
        f = _fixture()
        with zipfile.ZipFile(io.BytesIO(f["zip"])) as source:
            members = {name: source.read(name) for name in source.namelist()}
        members["supabase-security-advisors.json"] = b'{"findings":[{"severity":"critical","status":"open"}]}'
        f["zip"] = _zip(members)
        f["artifacts"]["artifacts"][0]["digest"] = f"sha256:{_sha(f['zip'])}"
        with self.assertRaisesRegex(ValueError, "blocking advisor"):
            _build(f)

    def test_new_legacy_evidence_needs_actual_post_run_review_and_live_inputs(self):
        f = _fixture()
        envelope = _build(f)
        with self.assertRaisesRegex(ValueError, "authorized human approval"):
            _validate(f, envelope, github_reviews=[])
        with self.assertRaisesRegex(ValueError, "live GitHub Verify artifact"):
            _validate(f, envelope, live_artifact_zip_bytes=None, github_run=None, github_jobs=None,
                      jobs_total_count=None, github_artifacts=None, github_job_logs=None, github_pr=None,
                      workflow_blob_sha=None, workflow_path=None)

    def test_unchanged_trusted_legacy_envelope_can_be_reused_after_zip_expires(self):
        f = _fixture()
        envelope = _build(f)
        self.assertEqual(
            _validate(f, envelope, trusted_main_envelope_bytes=canonical_json_bytes(envelope),
                      live_artifact_zip_bytes=None, github_run=None, github_jobs=None, jobs_total_count=None,
                      github_artifacts=None, github_reviews=None, github_job_logs=None, github_pr=None,
                      workflow_blob_sha=None, workflow_path=None),
            "trusted-main-attestation",
        )


if __name__ == "__main__":
    unittest.main()
