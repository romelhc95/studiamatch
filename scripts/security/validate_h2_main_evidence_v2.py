"""Validate proposed H2 v2 evidence against trusted main or live GitHub APIs."""

from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
from collections.abc import Mapping

from scripts.security.h2_pro_evidence_v2 import (
    EVIDENCE_PATH,
    HISTORICAL_RECORD_PATH,
    validate_evidence_v2,
)


def _git_blob(revision: str, path: str) -> bytes | None:
    result = subprocess.run(
        ["git", "show", f"{revision}:{path}"],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    return result.stdout if result.returncode == 0 else None


def _is_ancestor(ancestor: str, descendant: str) -> bool:
    return subprocess.run(
        ["git", "merge-base", "--is-ancestor", ancestor, descendant],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).returncode == 0


def _git_head() -> str:
    return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()


def _read_json(path: str | None) -> Mapping[str, object] | None:
    if path is None:
        return None
    value = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, Mapping):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def _read_jobs(path: str | None) -> tuple[list[Mapping[str, object]] | None, int | None]:
    payload = _read_json(path)
    if payload is None:
        return None, None
    jobs = payload.get("jobs")
    total = payload.get("total_count")
    if not isinstance(jobs, list) or not all(isinstance(item, Mapping) for item in jobs):
        raise ValueError(f"{path} must contain a jobs list")
    if not isinstance(total, int) or total < 0:
        raise ValueError(f"{path} must contain a valid total_count")
    return jobs, total


def _read_reviews(path: str | None) -> list[Mapping[str, object]] | None:
    if path is None:
        return None
    value = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, list) or not all(isinstance(item, Mapping) for item in value):
        raise ValueError(f"{path} must contain a GitHub review list")
    return value


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-sha", required=True)
    parser.add_argument("--head-sha", required=True)
    parser.add_argument("--run-json")
    parser.add_argument("--jobs-json")
    parser.add_argument("--artifacts-json")
    parser.add_argument("--reviews-json")
    parser.add_argument("--job-logs-json")
    parser.add_argument("--pr-json")
    parser.add_argument("--workflow-path")
    parser.add_argument("--workflow-blob-sha")
    parser.add_argument("--live-artifact-zip")
    parser.add_argument("--pr-number", type=int)
    args = parser.parse_args()

    try:
        if _git_head() != args.head_sha:
            raise ValueError("checked out PR HEAD differs from the GitHub event SHA")
        candidate_envelope_bytes = pathlib.Path(EVIDENCE_PATH).read_bytes()
        envelope = json.loads(candidate_envelope_bytes)
        if not isinstance(envelope, Mapping):
            raise ValueError("candidate v2 evidence must be a JSON object")
        historical_record_bytes = pathlib.Path(HISTORICAL_RECORD_PATH).read_bytes()
        trusted_historical_record = _git_blob(args.base_sha, HISTORICAL_RECORD_PATH)
        if trusted_historical_record is None:
            raise ValueError("trusted main does not contain the historical v1 record")
        trusted_main_envelope_bytes = _git_blob(args.base_sha, EVIDENCE_PATH)
        jobs, jobs_total_count = _read_jobs(args.jobs_json)
        live_zip = pathlib.Path(args.live_artifact_zip).read_bytes() if args.live_artifact_zip else None
        result = validate_evidence_v2(
            envelope,
            historical_record_bytes=historical_record_bytes,
            trusted_main_historical_record_bytes=trusted_historical_record,
            candidate_envelope_bytes=candidate_envelope_bytes,
            trusted_main_envelope_bytes=trusted_main_envelope_bytes,
            live_artifact_zip_bytes=live_zip,
            github_run=_read_json(args.run_json),
            github_jobs=jobs,
            jobs_total_count=jobs_total_count,
            github_artifacts=_read_json(args.artifacts_json),
            github_reviews=_read_reviews(args.reviews_json),
            expected_pr_number=args.pr_number,
            expected_review_commit_sha=args.head_sha,
            is_ancestor=_is_ancestor,
            github_job_logs=_read_json(args.job_logs_json),
            github_pr=_read_json(args.pr_json),
            workflow_path=args.workflow_path,
            workflow_blob_sha=args.workflow_blob_sha,
        )
    except (OSError, ValueError, json.JSONDecodeError, subprocess.SubprocessError) as exc:
        print(f"H2 evidence v2 validation failed: {exc}", file=sys.stderr)
        return 1

    print(f"H2 evidence v2 validated: {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
