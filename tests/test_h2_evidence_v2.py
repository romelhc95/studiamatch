from __future__ import annotations

import hashlib
import io
import json
import copy
import unittest
import zipfile
from pathlib import Path

from scripts.security.h2_pro_evidence_v2 import (
    CURRENT_ARTIFACT_MEMBER,
    EVIDENCE_PATH,
    HISTORICAL_ARTIFACT_ID,
    HISTORICAL_ARTIFACT_SHA256,
    HISTORICAL_BOUNDARY,
    HISTORICAL_CANDIDATE,
    HISTORICAL_RECORD_PATH,
    H2_EXPECTED_COUNT,
    H2_EXPECTED_DIGEST,
    H2_PROJECT_REF,
    build_evidence_envelope,
    canonical_json_bytes,
    github_live_lookup_ids,
    validate_evidence_v2,
)
from scripts.security.build_h2_verify_v2_payload import build_payload


CURRENT_CERT_HEAD = "b5456a2b0470cf445a7b0ff07592be19a5e00d8d"
CURRENT_RUN_ID = 49900000001
CURRENT_ARTIFACT_ID = 19990000001
ARTIFACT_CREATED_AT = "2026-12-06T17:00:00Z"


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _zip_one(payload: bytes, member: str = CURRENT_ARTIFACT_MEMBER) -> bytes:
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(member, payload)
    return stream.getvalue()


def _historical_bytes() -> bytes:
    return Path(HISTORICAL_RECORD_PATH).read_bytes()


def _current_payload() -> dict:
    return build_payload(
        operation="verify",
        event="workflow_dispatch",
        branch="certificacion",
        candidate_sha=CURRENT_CERT_HEAD,
        branch_head_sha=CURRENT_CERT_HEAD,
        run_id=CURRENT_RUN_ID,
        historical_payload_reference_sha=HISTORICAL_CANDIDATE,
        project_ref=H2_PROJECT_REF,
        expected_eligible_count=H2_EXPECTED_COUNT,
        expected_cohort_digest=H2_EXPECTED_DIGEST,
        report_job_conclusion="success",
        report_pending_count=0,
        apply_job_conclusion="success",
        apply_noop_step_conclusion="success",
        apply_migration_step_conclusion="skipped",
        verify_contract_conclusion="success",
        security_advisors_raw=b'{"findings":[],"private_table":"must-not-ship"}',
        performance_advisors_raw=b'{"findings":[],"sql":"private advisor body"}',
    )


def _graph_ancestor(ancestor: str, descendant: str) -> bool:
    if ancestor == descendant:
        return True
    return (ancestor, descendant) in {
        (HISTORICAL_CANDIDATE, HISTORICAL_BOUNDARY),
        (HISTORICAL_BOUNDARY, CURRENT_CERT_HEAD),
        (HISTORICAL_CANDIDATE, CURRENT_CERT_HEAD),
    }


def _github_jobs() -> list[dict]:
    return [
        {
            "run_id": CURRENT_RUN_ID,
            "name": "Report pending migrations",
            "conclusion": "success",
            "steps": [
                {"name": "Verify immutable candidate", "conclusion": "success"},
                {"name": "Report pending migrations dry-run", "conclusion": "success"},
            ],
        },
        {
            "run_id": CURRENT_RUN_ID,
            "name": "Apply pending migrations",
            "conclusion": "success",
            "steps": [
                {"name": "Verify immutable candidate", "conclusion": "success"},
                {"name": "Confirm verify no-op", "conclusion": "success"},
                {"name": "Apply migrations to Pro", "conclusion": "skipped"},
            ],
        },
        {
            "run_id": CURRENT_RUN_ID,
            "name": "Verify target schema",
            "conclusion": "success",
            "steps": [
                {"name": "Verify immutable candidate", "conclusion": "success"},
                {"name": "Run target schema check", "conclusion": "success"},
                {"name": "Report target schema result", "conclusion": "success"},
                {"name": "Write H2 production expand verify evidence", "conclusion": "success"},
                {"name": "Upload H2 current Verify-only evidence", "conclusion": "success"},
            ],
        },
    ]


def valid_fixture() -> dict:
    current = _current_payload()
    current_bytes = canonical_json_bytes(current)
    zip_bytes = _zip_one(current_bytes)
    zip_sha = _sha(zip_bytes)
    historical_bytes = _historical_bytes()
    envelope = {
        "schema": "h2-main-production-evidence-v2",
        "historical_installation": {
            "record_path": HISTORICAL_RECORD_PATH,
            "record_sha256": _sha(historical_bytes),
            "verified_main_boundary_sha": HISTORICAL_BOUNDARY,
            "artifact": {
                "id": HISTORICAL_ARTIFACT_ID,
                "name": f"h2-production-expand-verify-{HISTORICAL_CANDIDATE}",
                "sha256": HISTORICAL_ARTIFACT_SHA256,
                "retention_days": 30,
                "availability": "expired_unavailable",
                "bytes_recovered": False,
            },
        },
        "current_verification": current,
        "source_artifact": {
            "id": CURRENT_ARTIFACT_ID,
            "name": f"h2-production-expand-verify-v2-{CURRENT_CERT_HEAD}-{CURRENT_RUN_ID}",
            "sha256": zip_sha,
            "retention_days": 90,
        },
        "durable_attestation": {
            "format": "versioned-sanitized-attestation-v2",
            "path": EVIDENCE_PATH,
            "sha256": _sha(current_bytes),
        },
    }
    run = {
        "id": CURRENT_RUN_ID,
        "name": "DB Sync to Production",
        "head_branch": "certificacion",
        "head_sha": CURRENT_CERT_HEAD,
        "event": "workflow_dispatch",
        "conclusion": "success",
    }
    artifacts = {
        "total_count": 1,
        "artifacts": [{
            "id": CURRENT_ARTIFACT_ID,
            "name": envelope["source_artifact"]["name"],
            "expired": False,
            "digest": f"sha256:{zip_sha}",
            "created_at": ARTIFACT_CREATED_AT,
        }],
    }
    reviews = [{
        "id": 123456,
        "user": {"login": "romelhc95-approver"},
        "state": "COMMENTED",
        "pull_request_url": "https://api.github.com/repos/romelhc95/studiamatch/pulls/607",
        "commit_id": CURRENT_CERT_HEAD,
        "submitted_at": "2026-12-06T18:00:00Z",
        "body": (
            "H2-VERIFY-REVIEW: CONFIRMED\n"
            f"H2-VERIFY-ARTIFACT-SHA256: {zip_sha}\n"
            f"H2-VERIFY-ATTESTATION-SHA256: {_sha(current_bytes)}"
        ),
    }]
    return {
        "envelope": envelope,
        "envelope_bytes": canonical_json_bytes(envelope),
        "zip_bytes": zip_bytes,
        "historical_bytes": historical_bytes,
        "run": run,
        "jobs": _github_jobs(),
        "jobs_total_count": 3,
        "artifacts": artifacts,
        "reviews": reviews,
    }


def _validate(fixture: dict, **overrides) -> str:
    args = {
        "historical_record_bytes": fixture["historical_bytes"],
        "trusted_main_historical_record_bytes": fixture["historical_bytes"],
        "candidate_envelope_bytes": fixture["envelope_bytes"],
        "trusted_main_envelope_bytes": None,
        "live_artifact_zip_bytes": fixture["zip_bytes"],
        "github_run": fixture["run"],
        "github_jobs": fixture["jobs"],
        "jobs_total_count": fixture["jobs_total_count"],
        "github_artifacts": fixture["artifacts"],
        "github_reviews": fixture["reviews"],
        "expected_pr_number": 607,
        "expected_review_commit_sha": CURRENT_CERT_HEAD,
        "is_ancestor": _graph_ancestor,
    }
    args.update(overrides)
    return validate_evidence_v2(fixture["envelope"], **args)


def _reserialize(fixture: dict) -> None:
    fixture["envelope_bytes"] = canonical_json_bytes(fixture["envelope"])


class H2EvidenceV2Tests(unittest.TestCase):
    def test_live_github_lookup_ids_are_positive_integers_bound_to_artifact_name(self):
        envelope = valid_fixture()["envelope"]
        self.assertEqual(
            github_live_lookup_ids(envelope),
            (CURRENT_RUN_ID, CURRENT_ARTIFACT_ID),
        )

        for bad_run_id in (True, 0, -1, str(CURRENT_RUN_ID)):
            changed = copy.deepcopy(envelope)
            changed["current_verification"]["run_id"] = bad_run_id
            with self.subTest(run_id=bad_run_id), self.assertRaisesRegex(ValueError, "positive integer"):
                github_live_lookup_ids(changed)

        for bad_artifact_id in (True, 0, -1, str(CURRENT_ARTIFACT_ID)):
            changed = copy.deepcopy(envelope)
            changed["source_artifact"]["id"] = bad_artifact_id
            with self.subTest(artifact_id=bad_artifact_id), self.assertRaisesRegex(ValueError, "positive integer"):
                github_live_lookup_ids(changed)

        changed = copy.deepcopy(envelope)
        changed["source_artifact"]["name"] = "../../unexpected"
        with self.assertRaisesRegex(ValueError, "artifact name"):
            github_live_lookup_ids(changed)

    def test_live_verify_artifact_run_jobs_and_advisors_are_bound(self):
        fixture = valid_fixture()
        self.assertEqual(_validate(fixture), "live-verify-artifact-validated")
        current = fixture["envelope"]["current_verification"]
        self.assertEqual(set(current["advisors"]), {"security_sha256", "performance_sha256", "blocking_high_critical"})
        self.assertNotIn(b"private_table", fixture["zip_bytes"])
        self.assertNotIn(b"private advisor body", fixture["zip_bytes"])

    def test_packager_creates_public_sanitized_envelope_only_from_live_verified_artifact(self):
        fixture = valid_fixture()
        envelope = build_evidence_envelope(
            fixture["envelope"]["current_verification"],
            historical_record_bytes=fixture["historical_bytes"],
            live_artifact_zip_bytes=fixture["zip_bytes"],
            github_run=fixture["run"],
            github_jobs=fixture["jobs"],
            jobs_total_count=fixture["jobs_total_count"],
            github_artifacts=fixture["artifacts"],
            is_ancestor=_graph_ancestor,
        )
        self.assertEqual(envelope["schema"], "h2-main-production-evidence-v2")
        self.assertNotIn("post_result_human_review", envelope)
        self.assertEqual(envelope["source_artifact"]["sha256"], _sha(fixture["zip_bytes"]))
        self.assertEqual(envelope["durable_attestation"]["path"], EVIDENCE_PATH)
        self.assertNotIn(b"private advisor body", canonical_json_bytes(envelope))

        fixture["artifacts"]["artifacts"][0]["digest"] = "sha256:" + "0" * 64
        with self.assertRaisesRegex(ValueError, "GitHub artifact digest differs"):
            build_evidence_envelope(
                fixture["envelope"]["current_verification"],
                historical_record_bytes=fixture["historical_bytes"],
                live_artifact_zip_bytes=fixture["zip_bytes"],
                github_run=fixture["run"],
                github_jobs=fixture["jobs"],
                jobs_total_count=fixture["jobs_total_count"],
                github_artifacts=fixture["artifacts"],
                is_ancestor=_graph_ancestor,
            )

    def test_unchanged_trusted_main_attestation_is_reused_after_actions_artifact_expires(self):
        fixture = valid_fixture()
        self.assertEqual(
            _validate(
                fixture,
                trusted_main_envelope_bytes=fixture["envelope_bytes"],
                live_artifact_zip_bytes=None,
                github_run=None,
                github_jobs=None,
                jobs_total_count=None,
                github_artifacts=None,
            ),
            "trusted-main-attestation",
        )

    def test_expired_live_artifact_fails_for_new_or_changed_evidence(self):
        fixture = valid_fixture()
        fixture["artifacts"]["artifacts"][0]["expired"] = True
        with self.assertRaisesRegex(ValueError, "expired or its availability is unknown"):
            _validate(fixture)

    def test_historical_zip_or_record_alone_cannot_replace_current_verify(self):
        fixture = valid_fixture()
        fixture["envelope"]["current_verification"] = None
        _reserialize(fixture)
        with self.assertRaisesRegex(ValueError, "current verification record missing"):
            _validate(fixture)

    def test_historical_v1_bytes_remain_identical_to_trusted_main(self):
        fixture = valid_fixture()
        with self.assertRaisesRegex(ValueError, "byte-identical to trusted main"):
            _validate(fixture, historical_record_bytes=fixture["historical_bytes"] + b" ")

    def test_wrong_historical_candidate_or_boundary_is_rejected(self):
        fixture = valid_fixture()
        with self.assertRaisesRegex(ValueError, "historical candidate/boundary ancestry mismatch"):
            _validate(fixture, is_ancestor=lambda _a, _b: False)

    def test_current_candidate_must_descend_from_original_boundary(self):
        fixture = valid_fixture()
        with self.assertRaisesRegex(ValueError, "current candidate/boundary ancestry mismatch"):
            _validate(fixture, is_ancestor=lambda a, b: a == HISTORICAL_CANDIDATE and b == HISTORICAL_BOUNDARY)

    def test_current_candidate_must_equal_full_branch_head(self):
        fixture = valid_fixture()
        fixture["envelope"]["current_verification"]["branch_head_sha"] = "f" * 40
        _reserialize(fixture)
        fixture["zip_bytes"] = _zip_one(canonical_json_bytes(fixture["envelope"]["current_verification"]))
        with self.assertRaisesRegex(ValueError, "candidate must equal the current certification HEAD"):
            _validate(fixture)

    def test_failed_run_is_rejected(self):
        fixture = valid_fixture()
        fixture["run"]["conclusion"] = "failure"
        with self.assertRaisesRegex(ValueError, "GitHub run conclusion"):
            _validate(fixture)

    def test_apply_operation_wrong_project_and_nonzero_report_are_rejected(self):
        for field, value, expected in (
            ("operation", "apply", "operation mismatch"),
            ("project_ref", "wrong-project", "project_ref mismatch"),
            ("report_pending_count", 1, "report_pending_count mismatch"),
        ):
            with self.subTest(field=field):
                fixture = valid_fixture()
                fixture["envelope"]["current_verification"][field] = value
                _reserialize(fixture)
                with self.assertRaisesRegex(ValueError, expected):
                    _validate(fixture)

    def test_required_jobs_and_apply_noop_are_verified(self):
        fixture = valid_fixture()
        fixture["jobs"][1]["steps"][2]["conclusion"] = "success"
        with self.assertRaisesRegex(ValueError, "Apply migrations to Pro"):
            _validate(fixture)

    def test_missing_job_or_incomplete_jobs_pagination_fails_closed(self):
        fixture = valid_fixture()
        fixture["jobs"].pop()
        fixture["jobs_total_count"] = 3
        with self.assertRaisesRegex(ValueError, "jobs API response is incomplete"):
            _validate(fixture)
        fixture = valid_fixture()
        fixture["jobs"].pop()
        fixture["jobs_total_count"] = 2
        with self.assertRaisesRegex(ValueError, "required Report/Apply-no-op/Verify jobs"):
            _validate(fixture)

    def test_artifact_hash_and_api_digest_must_match_exact_live_zip(self):
        fixture = valid_fixture()
        fixture["zip_bytes"] = b"tampered"
        with self.assertRaisesRegex(ValueError, "current live artifact is invalid"):
            _validate(fixture)
        fixture = valid_fixture()
        fixture["artifacts"]["artifacts"][0]["digest"] = "sha256:" + "0" * 64
        with self.assertRaisesRegex(ValueError, "GitHub artifact digest differs"):
            _validate(fixture)

    def test_artifact_with_raw_advisor_members_is_rejected(self):
        fixture = valid_fixture()
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr(CURRENT_ARTIFACT_MEMBER, canonical_json_bytes(fixture["envelope"]["current_verification"]))
            archive.writestr("supabase-security-advisors.json", b'{"findings":[]}')
        fixture["zip_bytes"] = stream.getvalue()
        with self.assertRaisesRegex(ValueError, "one-file sanitized allowlist"):
            _validate(fixture)

    def test_artifact_duplicate_or_nested_members_are_rejected(self):
        for members in (
            [(CURRENT_ARTIFACT_MEMBER, b"{}"), (CURRENT_ARTIFACT_MEMBER, b"{}")],
            [("nested/" + CURRENT_ARTIFACT_MEMBER, b"{}")],
        ):
            with self.subTest(members=len(members)):
                fixture = valid_fixture()
                stream = io.BytesIO()
                with zipfile.ZipFile(stream, "w") as archive:
                    for name, raw in members:
                        archive.writestr(name, raw)
                fixture["zip_bytes"] = stream.getvalue()
                with self.assertRaises(ValueError):
                    _validate(fixture)

    def test_missing_or_blocking_advisor_summary_is_rejected(self):
        for advisors in (None, {"security_sha256": "bad", "performance_sha256": "0" * 64, "blocking_high_critical": 0},
                         {"security_sha256": "0" * 64, "performance_sha256": "1" * 64, "blocking_high_critical": 1}):
            with self.subTest(advisors=advisors):
                fixture = valid_fixture()
                fixture["envelope"]["current_verification"]["advisors"] = advisors
                _reserialize(fixture)
                with self.assertRaises(ValueError):
                    _validate(fixture)

    def test_new_or_changed_evidence_cannot_skip_live_api_validation(self):
        fixture = valid_fixture()
        with self.assertRaisesRegex(ValueError, "requires a live GitHub Verify artifact"):
            _validate(
                fixture,
                trusted_main_envelope_bytes=b"different trusted main blob",
                live_artifact_zip_bytes=None,
                github_run=None,
                github_jobs=None,
                jobs_total_count=None,
                github_artifacts=None,
            )

    def test_unchanged_envelope_cannot_differ_from_trusted_main(self):
        fixture = valid_fixture()
        with self.assertRaisesRegex(ValueError, "requires a live GitHub Verify artifact"):
            _validate(
                fixture,
                trusted_main_envelope_bytes=b"tampered trusted-main envelope",
                live_artifact_zip_bytes=None,
                github_run=None,
                github_jobs=None,
                jobs_total_count=None,
                github_artifacts=None,
            )

    def test_current_verify_candidate_must_be_ancestor_of_reviewed_pr_head(self):
        fixture = valid_fixture()
        reviewed_pr_head = "e" * 40
        fixture["reviews"][0]["commit_id"] = reviewed_pr_head

        with self.assertRaisesRegex(ValueError, "current Verify candidate/PR HEAD ancestry mismatch"):
            _validate(
                fixture,
                expected_review_commit_sha=reviewed_pr_head,
            )

    def test_h2_review_sequence_accepts_certified_ancestor_and_post_artifact_pr_head(self):
        fixture = valid_fixture()
        reviewed_pr_head = "e" * 40
        fixture["reviews"][0]["commit_id"] = reviewed_pr_head

        self.assertEqual(
            _validate(
                fixture,
                expected_review_commit_sha=reviewed_pr_head,
                is_ancestor=lambda ancestor, descendant: (
                    _graph_ancestor(ancestor, descendant)
                    or (ancestor == CURRENT_CERT_HEAD and descendant == reviewed_pr_head)
                ),
            ),
            "live-verify-artifact-validated",
        )

    def test_actual_human_review_must_bind_to_artifact_attestation_and_follow_run(self):
        fixture = valid_fixture()
        fixture["reviews"][0]["body"] = "Approved"
        with self.assertRaisesRegex(ValueError, "no unique authorized H2 review receipt"):
            _validate(fixture)
        fixture = valid_fixture()
        fixture["reviews"][0]["submitted_at"] = "2026-12-06T16:59:00Z"
        with self.assertRaisesRegex(ValueError, "no unique authorized H2 review receipt"):
            _validate(fixture)

    def test_native_receipt_must_be_unique_and_match_pr_head_actor_and_digests(self):
        valid = valid_fixture()["reviews"][0]
        invalid_fields = (
            {"state": "APPROVED"},
            {"state": "DISMISSED"},
            {"commit_id": "f" * 40},
            {"user": {"login": "another-reviewer"}},
            {"pull_request_url": valid["pull_request_url"].replace("studiamatch", "other")},
            {"pull_request_url": valid["pull_request_url"].replace("/607", "/608")},
            {"body": valid["body"].split("\n", 1)[1]},
            {"body": valid["body"] + "\n" + valid["body"]},
            {"body": "quoted: " + valid["body"]},
            {"body": valid["body"][:-1] + ("0" if valid["body"][-1] != "0" else "1")},
        )
        for fields in invalid_fields:
            with self.subTest(fields=fields):
                fixture = valid_fixture()
                fixture["reviews"][0].update(fields)
                with self.assertRaisesRegex(ValueError, "no unique authorized H2 review receipt"):
                    _validate(fixture)
        fixture = valid_fixture()
        fixture["reviews"].append({**fixture["reviews"][0], "id": 123457})
        with self.assertRaisesRegex(ValueError, "no unique authorized H2 review receipt"):
            _validate(fixture)

    def test_verify_producer_uploads_only_sanitized_v2_and_requires_post_run_review(self):
        workflow = Path(".github/workflows/db-sync-to-pro.yml").read_text(encoding="utf-8")
        self.assertIn("path: " + CURRENT_ARTIFACT_MEMBER, workflow)
        self.assertIn("Upload H2 current Verify-only evidence", workflow)
        self.assertIn("build_h2_verify_v2_payload.py", workflow)
        self.assertNotIn("supabase-security-advisors.json", workflow)
        self.assertNotIn("supabase-performance-advisors.json", workflow)
        self.assertIn("retention-days: 90", workflow)
        self.assertIn("post_run_human_review_required", Path("scripts/security/h2_v1_adapter.py").read_text())

        audit = Path(".github/workflows/security-audit.yml").read_text(encoding="utf-8")
        self.assertIn("pull-requests: read", audit)
        self.assertIn("github_live_lookup_ids", audit)
        self.assertIn("actions/artifacts/{wanted}/zip", audit)
        self.assertNotIn("archive_download_url", audit)
        self.assertIn("historical H2 run id differs from the immutable v1 record", audit)
        self.assertIn("H2-VERIFY-ARTIFACT-SHA256", audit + workflow + str(Path("scripts/security/h2_pro_evidence_v2.py").read_text()))

    def test_builder_rejects_preapproved_or_apply_semantics(self):
        common = {
            "event": "workflow_dispatch", "branch": "certificacion",
            "candidate_sha": CURRENT_CERT_HEAD, "branch_head_sha": CURRENT_CERT_HEAD,
            "run_id": CURRENT_RUN_ID, "historical_payload_reference_sha": HISTORICAL_CANDIDATE,
            "project_ref": H2_PROJECT_REF, "expected_eligible_count": H2_EXPECTED_COUNT,
            "expected_cohort_digest": H2_EXPECTED_DIGEST, "report_job_conclusion": "success",
            "report_pending_count": 0, "apply_job_conclusion": "success",
            "apply_noop_step_conclusion": "success", "apply_migration_step_conclusion": "skipped",
            "verify_contract_conclusion": "success", "security_advisors_raw": b'{"findings":[]}',
            "performance_advisors_raw": b'{"findings":[]}',
        }
        with self.assertRaisesRegex(ValueError, "reserved for operation=verify"):
            build_payload(operation="apply", **common)
        with self.assertRaisesRegex(ValueError, "zero-pending dry-run Report"):
            build_payload(operation="verify", **{**common, "report_pending_count": 1})
        with self.assertRaisesRegex(ValueError, "no-op and skipped migration steps"):
            build_payload(operation="verify", **{**common, "apply_migration_step_conclusion": "success"})

    def test_builder_output_is_sanitized_and_contains_only_raw_hashes_and_blocker_count(self):
        payload = _current_payload()
        serialized = canonical_json_bytes(payload)
        self.assertNotIn(b"must-not-ship", serialized)
        self.assertNotIn(b"private advisor body", serialized)
        self.assertEqual(payload["advisors"]["blocking_high_critical"], 0)
        self.assertEqual(set(payload["advisors"]), {"security_sha256", "performance_sha256", "blocking_high_critical"})


if __name__ == "__main__":
    unittest.main()
