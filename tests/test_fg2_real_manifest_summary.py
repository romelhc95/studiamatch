from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


SCRIPT = Path(__file__).parent / "fg2_full_pipeline_pg17" / "summarize_real_manifest.py"
OFFLINE_COMPLETION_SCRIPT = (
    Path(__file__).parent / "fg2_full_pipeline_pg17" / "summarize_offline_cohort_completion.py"
)


def _run_offline_completion(
    tmp_path: Path,
    first_result: dict,
    second_result: dict,
    *,
    second_selected_id: str = "00000000-0000-0000-0000-000000000002",
) -> subprocess.CompletedProcess[str]:
    first_selector = tmp_path / "pass1-selector.json"
    first_manifest = tmp_path / "pass1-manifest.json"
    second_selector = tmp_path / "pass2-selector.json"
    second_manifest = tmp_path / "pass2-manifest.json"
    first_id = "00000000-0000-0000-0000-000000000001"
    first_selector.write_text(json.dumps({"selected": [{"institution_id": first_id}]}), encoding="utf-8")
    first_manifest.write_text(json.dumps({"institutions": [first_result]}), encoding="utf-8")
    second_selector.write_text(
        json.dumps({"selected": [{"institution_id": second_selected_id}]}), encoding="utf-8"
    )
    second_manifest.write_text(json.dumps({"institutions": [second_result]}), encoding="utf-8")
    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)
    return subprocess.run(
        [
            sys.executable,
            str(OFFLINE_COMPLETION_SCRIPT),
            str(first_selector), str(first_manifest), str(second_selector), str(second_manifest),
        ],
        check=False,
        capture_output=True,
        text=True,
        env=environment,
    )


def _run_summary(tmp_path: Path, outcomes: list[dict], entries: list[dict]) -> subprocess.CompletedProcess[str]:
    selector_path = tmp_path / "selector.json"
    manifest_path = tmp_path / "manifest.json"
    sources = [
        {"slug": "source-a", "institution_id": "00000000-0000-0000-0000-000000000001"},
        {"slug": "source-b", "institution_id": "00000000-0000-0000-0000-000000000002"},
    ]
    selector_path.write_text(json.dumps({"selected": sources}), encoding="utf-8")
    manifest_path.write_text(
        json.dumps({"institutions": outcomes, "entries": entries, "discovery_rows": []}),
        encoding="utf-8",
    )
    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(selector_path), str(manifest_path)],
        check=False,
        capture_output=True,
        text=True,
        env=environment,
    )


def _source(institution_id: str, result: str, **fields: object) -> dict:
    return {"institution_id": institution_id, "result": result, **fields}


def test_manifest_summary_accepts_complete_and_evidence_backed_noop(tmp_path: Path) -> None:
    result = _run_summary(
        tmp_path,
        [
            _source("00000000-0000-0000-0000-000000000001", "complete", http_requests=2, unique_urls=2),
            _source(
                "00000000-0000-0000-0000-000000000002",
                "no_op",
                http_requests=1,
                unique_urls=1,
                result_reason="successful_refresh_content_unchanged",
            ),
        ],
        [{"staging_id": "local-fixture-row"}],
    )

    assert result.returncode == 0
    assert "result=COMPLETE|slug=source-a|http_requests=2" in result.stdout
    assert "result=NO_OP|slug=source-b|http_requests=1" in result.stdout
    assert "complete_cohort=true" in result.stdout


def test_manifest_summary_allows_empty_entries_only_when_sources_are_blocked_or_noop(tmp_path: Path) -> None:
    result = _run_summary(
        tmp_path,
        [
            _source("00000000-0000-0000-0000-000000000001", "blocked", result_reason="identity"),
            _source(
                "00000000-0000-0000-0000-000000000002",
                "no_op",
                http_requests=1,
                unique_urls=1,
                result_reason="successful_fetch_no_new_course_rows",
            ),
        ],
        [],
    )

    assert result.returncode == 0
    assert "entries=0" in result.stdout
    assert "complete_cohort=false" in result.stdout


def test_manifest_summary_rejects_empty_entries_for_deferred_source(tmp_path: Path) -> None:
    result = _run_summary(
        tmp_path,
        [
            _source("00000000-0000-0000-0000-000000000001", "deferred", result_reason="http"),
            _source("00000000-0000-0000-0000-000000000002", "blocked", result_reason="identity"),
        ],
        [],
    )

    assert result.returncode == 2
    assert "empty_entries_without_blocked_or_noop" in result.stderr


def test_manifest_summary_rejects_noop_without_allowed_reason(tmp_path: Path) -> None:
    result = _run_summary(
        tmp_path,
        [
            _source(
                "00000000-0000-0000-0000-000000000001",
                "no_op",
                http_requests=1,
                unique_urls=1,
                result_reason="zero_rows_unknown",
            ),
            _source("00000000-0000-0000-0000-000000000002", "blocked", result_reason="identity"),
        ],
        [],
    )

    assert result.returncode == 2
    assert "noop_without_success_evidence" in result.stderr


@pytest.mark.parametrize(
    ("result_name", "progress"),
    [
        ("no_op", {"http_requests": 1, "unique_urls": 0}),
        ("no_op", {"http_requests": 0, "unique_urls": 1}),
        ("no_op", {"http_requests": 1}),
        ("complete", {"http_requests": 1, "unique_urls": 0}),
        ("complete", {"http_requests": 0, "unique_urls": 1}),
    ],
)
def test_manifest_summary_rejects_successful_source_without_http_and_url_progress(
    tmp_path: Path,
    result_name: str,
    progress: dict[str, int],
) -> None:
    result = _run_summary(
        tmp_path,
        [
            _source(
                "00000000-0000-0000-0000-000000000001",
                result_name,
                result_reason="successful_fetch_no_new_course_rows" if result_name == "no_op" else None,
                **progress,
            ),
            _source("00000000-0000-0000-0000-000000000002", "blocked", result_reason="identity"),
        ],
        [{"staging_id": "local-fixture-row"}],
    )

    assert result.returncode == 2
    assert "successful_source_without_http_or_url_progress" in result.stderr


def test_offline_completion_summary_reports_progressed_two_passes(tmp_path: Path) -> None:
    result = _run_offline_completion(
        tmp_path,
        {
            "institution_id": "00000000-0000-0000-0000-000000000001",
            "result": "complete", "http_requests": 2, "unique_urls": 2,
        },
        {
            "institution_id": "00000000-0000-0000-0000-000000000002",
            "result": "no_op", "result_reason": "successful_refresh_content_unchanged",
            "http_requests": 1, "unique_urls": 1,
        },
    )

    assert result.returncode == 0
    assert result.stdout.strip() == "true"


def test_offline_completion_summary_keeps_blocked_source_incomplete(tmp_path: Path) -> None:
    result = _run_offline_completion(
        tmp_path,
        {
            "institution_id": "00000000-0000-0000-0000-000000000001",
            "result": "complete", "http_requests": 1, "unique_urls": 1,
        },
        {"institution_id": "00000000-0000-0000-0000-000000000002", "result": "blocked"},
    )

    assert result.returncode == 0
    assert result.stdout.strip() == "false"


def test_offline_completion_summary_rejects_zero_progress_and_identity_mismatch(tmp_path: Path) -> None:
    result = _run_offline_completion(
        tmp_path,
        {
            "institution_id": "00000000-0000-0000-0000-000000000001",
            "result": "complete", "http_requests": 0, "unique_urls": 0,
        },
        {
            "institution_id": "00000000-0000-0000-0000-000000000099",
            "result": "complete", "http_requests": 1, "unique_urls": 1,
        },
    )

    assert result.returncode == 2
    assert "completion_source_identity_mismatch" in result.stderr
