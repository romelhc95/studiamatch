"""Check the real scheduled-cohort output against the sanitized #291 cohort."""
from __future__ import annotations

import json
import sys
from pathlib import Path


def fail(code: str) -> None:
    raise SystemExit(f"phase=fg2_291_manifest|result=FAIL|code={code}")


def main() -> None:
    product_snapshot_path, cohort_path, manifest_path = map(Path, sys.argv[1:])
    product_snapshot = json.loads(product_snapshot_path.read_text(encoding="utf-8"))
    cohort = json.loads(cohort_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    profiles = product_snapshot["profiles"]
    results = manifest.get("institutions")
    if manifest.get("source_sha") != "c0bf60cb66cae83718c4e8463dae12e90d82cf56":
        fail("source_sha_mismatch")
    if not isinstance(results, list) or len(results) != 5:
        fail("selected_source_result_count")
    expected_ids = [row["institution_id"].lower() for row in cohort["institutions"]]
    if [row.get("institution_id", "").lower() for row in results] != expected_ids:
        fail("selected_source_order")
    for ordinal, row in enumerate(results, start=1):
        if row.get("result") == "preflight_passed":
            fail(f"source_{ordinal}_was_not_run")
        requests = row.get("http_requests")
        urls = row.get("unique_urls")
        if not isinstance(requests, int) or not 1 <= requests <= 20:
            fail(f"source_{ordinal}_http_budget")
        if not isinstance(urls, int) or not 1 <= urls <= 10:
            fail(f"source_{ordinal}_url_budget")
    first = results[0]
    if (
        first.get("result") != "deferred"
        or first.get("http_requests") != 10
        or first.get("unique_urls") != 10
        or first.get("stop") != {"phase": "course_detail", "reason_code": "url_budget_exhausted"}
    ):
        fail("certus_budget_stop_changed")
    second_id = expected_ids[1]
    second_refresh = [
        row for row in manifest.get("discovery_rows", [])
        if row.get("institution_id", "").lower() == second_id
        and row.get("initial_status") == "processed"
        and row.get("kind") == "refresh_existing"
    ]
    if len(second_refresh) != 5:
        fail("cibertec_processed_refresh_count")
    if not manifest.get("entries"):
        fail("scheduled_manifest_has_no_pipeline_entries")
    slug_by_id = {row["id"].lower(): row["slug"] for row in profiles}
    for row in results:
        print(
            "phase=fg2_291_source|result=PASS|slug="
            + slug_by_id[row["institution_id"].lower()]
            + "|outcome=" + row["result"]
            + "|http_requests=" + str(row["http_requests"])
            + "|unique_urls=" + str(row["unique_urls"])
        )
    print(
        "phase=fg2_291_manifest|result=PASS|sources=5|"
        "cibertec_processed_refreshes=5|certus_budget=10_http_10_urls|"
        f"entries={len(manifest['entries'])}"
    )


if __name__ == "__main__":
    main()
