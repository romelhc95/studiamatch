"""Verify that the natural second run resumes only the deferred fixture URL."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from scripts.core.fg2_bounded_run import url_sha256
from scripts.shared.utils import normalize_url

INSTITUTION_ID = "25000000-0000-0000-0000-000000000001"
DEFERRED_URLS = {
    f"https://synthetic-alias.example/programas/extra-{index:02d}/"
    for index in (7, 8)
}


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("phase=scheduled_alias_window_2_manifest|result=FAIL|code=arguments")
    payload = json.loads(Path(sys.argv[1]).read_bytes())
    entries = payload.get("entries")
    institutions = payload.get("institutions")
    discoveries = payload.get("discovery_rows")
    if (
        payload.get("schema_version") != 1
        or payload.get("run_id") != "9000102"
        or payload.get("source_sha") != "467406edcb1ea70ada36036c73d024110ed4a5a5"
        or not isinstance(entries, list)
        or len(entries) != 2
        or not isinstance(institutions, list)
        or len(institutions) != 1
        or institutions[0].get("institution_id") != INSTITUTION_ID
        or institutions[0].get("http_requests") != 3
        or institutions[0].get("unique_urls") != 3
        or institutions[0].get("result") != "complete"
        or not isinstance(discoveries, list)
        or len(discoveries) != 2
    ):
        raise SystemExit("phase=scheduled_alias_window_2_manifest|result=FAIL|code=run_or_count_binding")
    entry_hashes = {entry.get("url_sha256") for entry in entries}
    discovery_hashes = {row.get("url_sha256") for row in discoveries}
    expected_hashes = {url_sha256(normalize_url(url)) for url in DEFERRED_URLS}
    entries_by_hash = {entry.get("url_sha256"): entry for entry in entries}
    discoveries_by_hash = {row.get("url_sha256"): row for row in discoveries}
    if (
        entry_hashes != expected_hashes
        or discovery_hashes != expected_hashes
        or any(
            entry.get("institution_id") != INSTITUTION_ID
            or entry.get("kind") != "new_discovery"
            or entry.get("staging_id") != discoveries_by_hash[digest].get("staging_id")
            or discoveries_by_hash[digest].get("institution_id") != INSTITUTION_ID
            or discoveries_by_hash[digest].get("kind") != "new_discovery"
            for digest, entry in entries_by_hash.items()
        )
        or payload.get("resolved_staging_aliases") not in ([], None)
        or payload.get("scheduled_alias_redirect_coverage") not in ([], None)
    ):
        raise SystemExit("phase=scheduled_alias_window_2_manifest|result=FAIL|code=deferred_identity_or_alias_repeated")
    print(
        "phase=scheduled_alias_window_2_manifest|result=PASS|run_id=9000102|"
        "entries=2|resumed_details=extra-07,extra-08|alias_refetch=0"
    )


if __name__ == "__main__":
    main()
