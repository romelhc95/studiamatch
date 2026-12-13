"""Emit a sanitized summary of real scheduler source outcomes, not course data."""
from __future__ import annotations

import json
from pathlib import Path
import sys

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fg2_291_lineage import validate_successful_source_progress


def main() -> int:
    if len(sys.argv) != 3:
        print("phase=real_manifest|result=FAIL|code=expected_selector_and_manifest", file=sys.stderr)
        return 2
    selector = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    manifest = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    selected = selector.get("selected")
    outcomes = manifest.get("institutions")
    if not isinstance(selected, list) or not isinstance(outcomes, list):
        print("phase=real_manifest|result=FAIL|code=source_shape_invalid", file=sys.stderr)
        return 2
    slug_by_id = {
        str(item.get("institution_id") or "").lower(): str(item.get("slug") or "unknown")
        for item in selected
    }
    results_by_id = {
        str(item.get("institution_id") or item.get("id") or "").lower(): item
        for item in outcomes if isinstance(item, dict)
    }
    if not slug_by_id or set(slug_by_id) != set(results_by_id):
        print("phase=real_manifest|result=FAIL|code=selected_source_set_mismatch", file=sys.stderr)
        return 2
    progress_errors = validate_successful_source_progress(outcomes)
    if progress_errors:
        print(
            "phase=real_manifest|result=FAIL|code=successful_source_without_http_or_url_progress"
            + "|detail=" + progress_errors[0],
            file=sys.stderr,
        )
        return 2
    entries = manifest.get("entries")
    if not isinstance(entries, list):
        print("phase=real_manifest|result=FAIL|code=entries_shape_invalid", file=sys.stderr)
        return 2
    all_complete = True
    for institution_id, slug in sorted(slug_by_id.items(), key=lambda pair: pair[1]):
        outcome = results_by_id[institution_id]
        result = outcome.get("result")
        if result not in {"complete", "partial", "blocked", "deferred", "resumed", "no_op"}:
            print("phase=real_manifest|result=FAIL|code=source_outcome_invalid", file=sys.stderr)
            return 2
        if result == "no_op" and outcome.get("result_reason") not in {
            "successful_fetch_no_new_course_rows", "successful_refresh_content_unchanged",
        }:
            print("phase=real_manifest|result=FAIL|code=noop_without_success_evidence", file=sys.stderr)
            return 2
        if result not in {"complete", "no_op"}:
            all_complete = False
        print(
            "phase=real_manifest_source|result=" + result.upper()
            + "|slug=" + slug
            + "|http_requests=" + str(outcome.get("http_requests", 0))
            + "|unique_urls=" + str(outcome.get("unique_urls", 0))
            + "|reason=" + str(outcome.get("result_reason") or "none")
        )
    if not entries and any(
        outcome.get("result") not in {"blocked", "no_op"}
        for outcome in results_by_id.values()
    ):
        print("phase=real_manifest|result=FAIL|code=empty_entries_without_blocked_or_noop", file=sys.stderr)
        return 2
    print(
        "phase=real_manifest|result=PASS|selected_sources=" + str(len(selected))
        + "|entries=" + str(len(entries))
        + "|discoveries=" + str(len(manifest.get("discovery_rows") or []))
        + "|complete_cohort=" + str(all_complete).lower()
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
