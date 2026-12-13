"""Package a live H2 Verify-only artifact into a sanitized durable envelope.

Inputs are offline snapshots of the GitHub run/jobs/artifacts API and the live
Actions ZIP. The command makes no network requests and no production calls.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
from collections.abc import Mapping

from scripts.security.h2_pro_evidence_v2 import (
    CURRENT_ARTIFACT_MEMBER,
    EVIDENCE_PATH,
    HISTORICAL_RECORD_PATH,
    build_evidence_envelope,
    build_legacy_v1_evidence_envelope,
    canonical_json_bytes,
)


def _read_object(path: str) -> Mapping[str, object]:
    value = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, Mapping):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def _read_list_payload(path: str, list_key: str) -> tuple[list[Mapping[str, object]], int]:
    value = _read_object(path)
    entries = value.get(list_key)
    count = value.get("total_count")
    if not isinstance(entries, list) or not all(isinstance(item, Mapping) for item in entries):
        raise ValueError(f"{path} must contain a {list_key} list")
    if not isinstance(count, int) or count != len(entries):
        raise ValueError(f"{path} is incomplete or requires API pagination")
    return entries, count


def _is_ancestor(ancestor: str, descendant: str) -> bool:
    return subprocess.run(
        ["git", "merge-base", "--is-ancestor", ancestor, descendant],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).returncode == 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-format", choices=("sanitized-v2-live-artifact", "legacy-v1-verify-only-derived"), default="sanitized-v2-live-artifact")
    parser.add_argument("--live-artifact-zip", required=True)
    parser.add_argument("--run-json", required=True)
    parser.add_argument("--jobs-json", required=True)
    parser.add_argument("--artifacts-json", required=True)
    parser.add_argument("--legacy-job-logs-json")
    parser.add_argument("--legacy-pr-json")
    parser.add_argument("--legacy-artifact-id", type=int)
    parser.add_argument("--legacy-workflow-path")
    parser.add_argument("--legacy-workflow-blob-sha")
    parser.add_argument("--output", default=EVIDENCE_PATH)
    args = parser.parse_args()

    try:
        artifact_zip = pathlib.Path(args.live_artifact_zip).read_bytes()
        run = _read_object(args.run_json)
        jobs, jobs_total_count = _read_list_payload(args.jobs_json, "jobs")
        artifacts, artifact_total_count = _read_list_payload(args.artifacts_json, "artifacts")
        historical = pathlib.Path(HISTORICAL_RECORD_PATH).read_bytes()
        github_artifacts = {"total_count": artifact_total_count, "artifacts": artifacts}
        if args.source_format == "legacy-v1-verify-only-derived":
            missing = [name for name in (
                "legacy_job_logs_json", "legacy_pr_json", "legacy_artifact_id",
                "legacy_workflow_path", "legacy_workflow_blob_sha",
            ) if getattr(args, name) is None]
            if missing:
                raise ValueError(f"legacy v1 packaging requires: {', '.join(missing)}")
            job_logs = _read_object(args.legacy_job_logs_json)
            pr = _read_object(args.legacy_pr_json)
            envelope = build_legacy_v1_evidence_envelope(
                artifact_zip,
                historical_record_bytes=historical,
                workflow_blob_sha=args.legacy_workflow_blob_sha,
                workflow_path=args.legacy_workflow_path,
                github_run=run,
                github_jobs=jobs,
                jobs_total_count=jobs_total_count,
                job_logs=job_logs,
                github_artifacts=github_artifacts,
                artifact_id=args.legacy_artifact_id,
                pr=pr,
                is_ancestor=_is_ancestor,
            )
        else:
            from scripts.security.h2_pro_evidence_v2 import _unpack_live_artifact

            current_raw = _unpack_live_artifact(artifact_zip)
            current = json.loads(current_raw)
            if not isinstance(current, Mapping):
                raise ValueError(f"{CURRENT_ARTIFACT_MEMBER} must be a JSON object")
            envelope = build_evidence_envelope(
                current,
                historical_record_bytes=historical,
                live_artifact_zip_bytes=artifact_zip,
                github_run=run,
                github_jobs=jobs,
                jobs_total_count=jobs_total_count,
                github_artifacts=github_artifacts,
                is_ancestor=_is_ancestor,
            )
        output = pathlib.Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(canonical_json_bytes(envelope))
    except (OSError, ValueError, json.JSONDecodeError, subprocess.SubprocessError) as exc:
        print(f"H2 Verify v2 evidence packaging failed: {exc}", file=sys.stderr)
        return 1

    print(f"Sanitized H2 Verify v2 evidence packaged at {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
