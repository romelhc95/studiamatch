"""Run the real rotation-prefix selector against the isolated PG17/PostgREST snapshot."""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

from scripts.core import master_orchestrator
from scripts.core.fg2_bounded_run import InvalidControlledRun, validate_controlled_profile


def fail(code: str) -> None:
    raise SystemExit(f"phase=fg2_current_selector|result=FAIL|code={code}")


def main() -> None:
    if len(sys.argv) != 3:
        fail("expected_snapshot_and_output")
    snapshot_path, output_path = map(Path, sys.argv[1:])
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    if snapshot.get("main_sha") != "c0bf60cb66cae83718c4e8463dae12e90d82cf56":
        fail("snapshot_main_mismatch")
    captured_at = datetime.fromisoformat(
        snapshot["profile_selector_snapshot_captured_at"].replace("Z", "+00:00")
    )
    selected = master_orchestrator.get_institutions(
        limit=10,
        now=captured_at,
        controlled=True,
        scheduled_cohort=True,
    )
    selected_ids = {str(row["id"]).lower() for row in selected}
    expected_slugs = ["cibertec", "newhorizons", "universidad-de-lima", "utec"]
    selected_slugs = [row["slug"] for row in selected]
    if selected_slugs != expected_slugs:
        fail("natural_rotation_prefix_changed")

    exclusions = []
    known = {
        "eligible source has no configured seed URL": "no_seed_urls",
        "SPA/ecommerce profiles require a reusable sitemap or catalog source": "spa_without_reusable_catalog",
        "profile exclusion_patterns must be a list": "exclusion_patterns_shape_invalid",
        "source seed is outside the institution origin": "seed_wrong_origin",
        "hardcoded course seeds cannot contain query data": "seed_query_rejected",
        "controlled run requires a profile without stealth or bypass": "stealth_bypass_rejected",
    }
    for row in snapshot["institutions"]:
        if str(row["id"]).lower() in selected_ids:
            continue
        profile = row["profile"]
        if not profile.get("discovery_enabled"):
            reason = "discovery_disabled"
        elif (
            row.get("last_harvest_at")
            and captured_at - datetime.fromisoformat(row["last_harvest_at"].replace("Z", "+00:00")) < timedelta(days=3)
            and int(row.get("staging_row_count", 0)) > 50
        ):
            reason = "freshness_guard_recent_harvest_gt_50_rows"
        else:
            try:
                validate_controlled_profile(
                    {key: row.get(key) for key in ("id", "name", "slug", "website_url", "last_harvest_at")},
                    profile,
                    now=captured_at,
                    scheduled_cohort=True,
                )
            except InvalidControlledRun as exc:
                reason = known.get(str(exc), "controlled_profile_rejected")
            else:
                reason = "eligible_but_outside_limit"
        exclusions.append({"slug": row["slug"], "reason": reason})

    counts = {}
    for item in exclusions:
        counts[item["reason"]] = counts.get(item["reason"], 0) + 1
    if counts != {
        "discovery_disabled": 5,
        "stealth_bypass_rejected": 8,
        "no_seed_urls": 4,
        "spa_without_reusable_catalog": 3,
        "exclusion_patterns_shape_invalid": 1,
        "seed_wrong_origin": 1,
        "seed_query_rejected": 1,
        "freshness_guard_recent_harvest_gt_50_rows": 1,
    }:
        fail("profile_exclusion_reason_matrix_changed:" + json.dumps(counts, sort_keys=True, separators=(",", ":")))
    if len(selected) != 4 or len(exclusions) != 24:
        fail("selector_profile_partition_changed")

    artifact = {
        "schema_version": 1,
        "main_sha": snapshot["main_sha"],
        "selector_profile_snapshot_at": snapshot["profile_selector_snapshot_captured_at"],
        "stage_snapshot_at": snapshot["stage_snapshot_captured_at"],
        "snapshot_sha256": hashlib.sha256(snapshot_path.read_bytes()).hexdigest(),
        "selected": [
            {
                "institution_id": row["id"],
                "slug": row["slug"],
                "profile_sha256": row["_controlled_profile_sha256"],
                "seed_sha256": row["_controlled_seed_sha256"],
                "seed_urls": row["_controlled_seed_urls"],
            }
            for row in selected
        ],
        "exclusions": sorted(exclusions, key=lambda item: item["slug"]),
        "profile_reason_counts": counts,
        "staging_rows_by_selected_source": {
            row["slug"]: row["staging_row_count"]
            for row in snapshot["institutions"] if row["slug"] in expected_slugs
        },
    }
    output_path.write_text(json.dumps(artifact, ensure_ascii=False, sort_keys=True, separators=(",", ":")), encoding="utf-8")
    output_path.chmod(0o600)
    print(
        "phase=fg2_current_selector|result=PASS|mode=real_rotation_prefix|"
        f"selected={len(selected)}|excluded={len(exclusions)}|"
        "disabled=5|contract_invalid=18|freshness=1|eligible_sources=4|"
        f"snapshot_sha256={artifact['snapshot_sha256']}"
    )
    for row in selected:
        print(
            "phase=fg2_current_selector_source|result=PASS|slug=" + row["slug"]
            + "|seed_urls=" + str(len(row["_controlled_seed_urls"]))
            + "|seed_sha256=" + row["_controlled_seed_sha256"]
        )
    for row in artifact["exclusions"]:
        print("phase=fg2_current_selector_exclusion|result=PASS|slug=" + row["slug"] + "|reason=" + row["reason"])


if __name__ == "__main__":
    main()
