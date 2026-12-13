"""Verify the real scheduled entrypoint's exact v4 alias decision receipt."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from scripts.core.fg2_bounded_run import url_sha256
from scripts.shared.utils import normalize_url

INSTITUTION_ID = "25000000-0000-0000-0000-000000000001"
SELECTED_STAGING_ID = "45000000-0000-0000-0000-000000000001"
IGNORED_STAGING_ID = "45000000-0000-0000-0000-000000000002"
SELECTED_COURSE_ID = "75000000-0000-0000-0000-000000000001"
IGNORED_COURSE_ID = "75000000-0000-0000-0000-000000000002"
CLEANSED_ID = "55000000-0000-0000-0000-000000000001"
ENRICHED_ID = "65000000-0000-0000-0000-000000000001"
ALIAS_URL = "https://synthetic-alias.example/programas/oferta-legacy/"
HOLDER_URL = "https://synthetic-alias.example/programas/oferta/"
WINDOW_ONE_NEW_URLS = [
    "https://synthetic-alias.example/programas/segunda-oferta/",
    *[
        f"https://synthetic-alias.example/programas/extra-{index:02d}/"
        for index in range(1, 7)
    ],
]


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("phase=scheduled_alias_manifest|result=FAIL|code=arguments")
    path = Path(sys.argv[1])
    expected_run_id = sys.argv[2]
    payload = json.loads(path.read_bytes())
    config_raw = Path("/workspace/config/fg2_scheduled_alias_decisions.json").read_bytes()
    config = json.loads(config_raw)
    config_sha = hashlib.sha256(config_raw).hexdigest()
    resolutions = payload.get("resolved_staging_aliases")
    entries = payload.get("entries")
    institutions = payload.get("institutions")
    discoveries = payload.get("discovery_rows")
    redirect_coverage = payload.get("scheduled_alias_redirect_coverage")
    if (
        config.get("schema_version") != 4
        or len(config.get("decisions", [])) != 1
        or payload.get("schema_version") != 1
        or payload.get("run_id") != expected_run_id
        or payload.get("source_sha") != "467406edcb1ea70ada36036c73d024110ed4a5a5"
        or payload.get("scheduled_alias_decisions_sha256") != config_sha
        or not isinstance(resolutions, list)
        or len(resolutions) != 1
        or not isinstance(entries, list)
        or len(entries) != 8
        or not isinstance(institutions, list)
        or len(institutions) != 1
        or not isinstance(discoveries, list)
        or len(discoveries) < 10
        or not isinstance(redirect_coverage, list)
        or len(redirect_coverage) != 1
    ):
        raise SystemExit("phase=scheduled_alias_manifest|result=FAIL|code=run_or_decision_binding")

    [receipt] = resolutions
    [institution] = institutions
    [coverage] = redirect_coverage
    refresh_entries = [entry for entry in entries if entry.get("kind") == "refresh_existing"]
    new_entries = [entry for entry in entries if entry.get("kind") == "new_discovery"]
    expected_new_hashes = {url_sha256(normalize_url(url)) for url in WINDOW_ONE_NEW_URLS}
    actual_new_hashes = {entry.get("url_sha256") for entry in new_entries}
    selected_refresh = refresh_entries[0] if len(refresh_entries) == 1 else {}
    decision = config["decisions"][0]
    response = json.loads(
        Path("/workspace/tests/fg2_full_pipeline_pg17/responses_scheduled_alias.json").read_bytes()
    )
    current_html = response[HOLDER_URL]["body"]
    current_hash = hashlib.sha256(current_html.encode("utf-8")).hexdigest()
    if (
        decision.get("decision_id") != "fixture-two-complete-course-chains-v1"
        or decision.get("approval_reference") != "fixture-only:hypothetical-two-chain-holder"
        or decision.get("selected_staging_id") != SELECTED_STAGING_ID
        or set(decision.get("ignored_staging_ids", [])) != {IGNORED_STAGING_ID}
        or receipt.get("basis") != "versioned_owner_decision"
        or receipt.get("institution_id") != INSTITUTION_ID
        or receipt.get("selected_staging_id") != SELECTED_STAGING_ID
        or set(receipt.get("ignored_staging_ids", [])) != {IGNORED_STAGING_ID}
        or receipt.get("course_id") != SELECTED_COURSE_ID
        or receipt.get("decision_manifest_sha256") != config_sha
        or receipt.get("cleansed_status_before") != "enriched"
        or receipt.get("enriched_status_before") != "synced"
        or len(receipt.get("reviewed_lineage", [])) != 2
        or len(receipt.get("observed_lineage", [])) != 2
        or len(refresh_entries) != 1
        or len(new_entries) != 7
        or actual_new_hashes != expected_new_hashes
        or selected_refresh.get("staging_id") != SELECTED_STAGING_ID
        or selected_refresh.get("course_id") != SELECTED_COURSE_ID
        or selected_refresh.get("content_sha256") != current_hash
        or institution.get("http_requests") != 10
        or institution.get("unique_urls") != 10
        or institution.get("result") != "deferred"
        or institution.get("stop", {}).get("reason_code") != "url_budget_exhausted"
        or not expected_new_hashes.issubset({row.get("url_sha256") for row in discoveries})
        or institution.get("institution_id") != INSTITUTION_ID
        or coverage.get("institution_id") != INSTITUTION_ID
        or coverage.get("decision_id") != decision.get("decision_id")
        or coverage.get("source_staging_id") != IGNORED_STAGING_ID
        or coverage.get("target_staging_id") != SELECTED_STAGING_ID
        or coverage.get("course_id") != SELECTED_COURSE_ID
        or coverage.get("cleansed_id") != CLEANSED_ID
        or coverage.get("enriched_id") != ENRICHED_ID
        or coverage.get("content_sha256") != current_hash
        or coverage.get("redirect_observation", {}).get("requested_url_sha256")
        != hashlib.sha256(ALIAS_URL.encode("utf-8")).hexdigest()
        or coverage.get("redirect_observation", {}).get("final_url_sha256")
        != hashlib.sha256(HOLDER_URL.encode("utf-8")).hexdigest()
    ):
        raise SystemExit("phase=scheduled_alias_manifest|result=FAIL|code=decision_or_redirect_receipt_binding")

    print(
        "phase=scheduled_alias_manifest|result=PASS|"
        f"run_id={expected_run_id}|entries=8|deferred=2|redirect_coverage=1|lineage=2|"
        "transport=10/10|hypothetical_decision=true"
    )


if __name__ == "__main__":
    main()
