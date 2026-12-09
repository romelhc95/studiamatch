#!/usr/bin/env python3
"""Report whether two selector/manifest pairs completed with local progress."""

from __future__ import annotations

import json
from pathlib import Path
import sys


_SUCCESS_NOOP_REASONS = {
    "successful_fetch_no_new_course_rows",
    "successful_refresh_content_unchanged",
}


def _load(path: str) -> dict:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("evidence_document_must_be_object")
    return value


def _positive_progress(row: dict) -> bool:
    try:
        return int(row.get("http_requests") or 0) > 0 and int(row.get("unique_urls") or 0) > 0
    except (TypeError, ValueError):
        return False


def _source_succeeded(row: dict) -> bool:
    if row.get("result") == "complete":
        return _positive_progress(row)
    return (
        row.get("result") == "no_op"
        and row.get("result_reason") in _SUCCESS_NOOP_REASONS
        and _positive_progress(row)
    )


def _pair_complete(selector_path: str, manifest_path: str) -> bool:
    selector = _load(selector_path)
    manifest = _load(manifest_path)
    selected = selector.get("selected")
    results = manifest.get("institutions")
    if not isinstance(selected, list) or not selected or not isinstance(results, list) or not results:
        raise ValueError("completion_evidence_shape_invalid")

    selected_ids = [str(row.get("institution_id") or "").lower() for row in selected if isinstance(row, dict)]
    result_ids = [
        str(row.get("institution_id") or row.get("id") or "").lower()
        for row in results if isinstance(row, dict)
    ]
    if (
        len(selected_ids) != len(selected)
        or len(result_ids) != len(results)
        or any(not value for value in selected_ids + result_ids)
        or len(selected_ids) != len(set(selected_ids))
        or len(result_ids) != len(set(result_ids))
        or set(selected_ids) != set(result_ids)
    ):
        raise ValueError("completion_source_identity_mismatch")
    return all(_source_succeeded(row) for row in results)


def main(argv: list[str]) -> int:
    if len(argv) != 4:
        print(
            "usage: summarize_offline_cohort_completion.py selector1 manifest1 selector2 manifest2",
            file=sys.stderr,
        )
        return 2
    try:
        checks = [_pair_complete(argv[0], argv[1]), _pair_complete(argv[2], argv[3])]
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        reason = str(exc).replace("\r", " ").replace("\n", " ")
        print(f"offline_completion_summary_invalid:{reason}", file=sys.stderr)
        return 2
    print(str(all(checks)).lower())
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
