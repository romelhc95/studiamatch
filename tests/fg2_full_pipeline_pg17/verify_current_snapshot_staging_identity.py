"""Exercise current scheduler staging outcomes against an isolated PG17 snapshot."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

from scripts.core.fg2_bounded_run import (
    FG2CohortManifest,
    approved_url_alias_filter,
    course_identity_url,
    initialize_manifest,
)
from scripts.core.universal_harvester import UniversalHarvester
from scripts.shared.db_client import get_db_client
from scripts.shared.utils import normalize_url


def fail(code: str) -> None:
    raise SystemExit(f"phase=fg2_current_staging_identity|result=FAIL|code={code}")


def row_binding(rows: list[dict]) -> list[tuple[str, ...]]:
    return sorted(
        (
            str(row.get("id", "")).lower(),
            str(row.get("institution_id", "")).lower(),
            str(row.get("url", "")),
            str(row.get("status", "")).lower(),
            str(row.get("content_hash", "")),
            str(row.get("canonical_url", "")),
            str(row.get("effective_url", "")),
            str(row.get("last_harvested_at", "")),
        )
        for row in rows
    )


def _rows_for_seed(db, seed: str) -> list[dict]:
    return db.select_pipeline_raise(
        "staging_raw",
        filters=approved_url_alias_filter([seed]),
        columns="id,url,status,institution_id,content_hash,canonical_url,effective_url,last_harvested_at",
        order="id.asc",
        limit=2,
    )


def _write_protected_baseline(path: Path, rows: list[dict]) -> None:
    fields = (
        "id", "institution_id", "url", "status", "content_hash",
        "canonical_url", "effective_url", "last_harvested_at",
    )
    indexed: dict[str, dict] = {}
    for row in rows:
        staging_id = str(row.get("id") or "").lower()
        if not staging_id or staging_id in indexed:
            fail("protected_baseline_identity_duplicate_or_missing")
        indexed[staging_id] = {field: row.get(field) for field in fields}
    if not indexed:
        fail("protected_baseline_row_count_mismatch")
    payload = {
        "schema_version": 1,
        "expected_count": len(indexed),
        "protected_staging_rows": [indexed[key] for key in sorted(indexed)],
    }
    encoded = (json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        raise


def _harvester(institution: dict, db, manifest_path: Path) -> UniversalHarvester:
    harvester = UniversalHarvester.__new__(UniversalHarvester)
    harvester.institution = institution
    harvester.controlled = True
    harvester.scheduled_cohort = True
    harvester.approved_lot = None
    harvester.db = db
    harvester.cohort_manifest_path = manifest_path
    harvester._staging_rows_by_url = {}
    harvester._discovered_rows_by_url = {}
    harvester._recorded_blocker_ids = set()
    harvester._recorded_discovery_ids = set()
    return harvester


def _init_manifest(path: Path, sources: list[dict]) -> None:
    entries = []
    for source in sources:
        seeds = source.get("seed_urls")
        entries.append({
            "institution_id": source["institution_id"],
            "profile_sha256": hashlib.sha256(source["slug"].encode()).hexdigest(),
            "seed_sha256": hashlib.sha256(json.dumps(seeds, sort_keys=True).encode()).hexdigest(),
            "http_requests": 0,
            "unique_urls": 0,
            "result": "preflight_passed",
        })
    initialize_manifest(
        path,
        run_id="123456789",
        run_attempt=1,
        source_sha="c0bf60cb66cae83718c4e8463dae12e90d82cf56",
        institutions=entries,
    )


def main() -> int:
    if len(sys.argv) not in {3, 4}:
        fail("expected_snapshot_and_selector")
    snapshot = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    selector = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    profiles = {str(row["id"]).lower(): row for row in snapshot.get("institutions", [])}
    staging = snapshot.get("staging")
    selected_by_slug = {
        row.get("slug"): row for row in selector.get("selected", []) if isinstance(row, dict)
    }
    if not isinstance(staging, list):
        fail("current_staging_snapshot_missing")
    lima = selected_by_slug.get("universidad-de-lima")
    new_horizons = selected_by_slug.get("newhorizons")
    if not isinstance(lima, dict) or not isinstance(new_horizons, dict):
        fail("current_selected_sources_missing")

    # Freeze exactly the two currently relevant sources in a private local
    # manifest; it is a fixture, not an Actions run artifact.
    with tempfile.TemporaryDirectory(prefix="fg2-current-identity-") as temporary:
        manifest_path = Path(temporary) / "cohort.json"
        _init_manifest(manifest_path, [lima, new_horizons])
        db = get_db_client()

        nh_profile = profiles.get(str(new_horizons["institution_id"]).lower())
        if not isinstance(nh_profile, dict):
            fail("new_horizons_profile_missing")
        nh_before: dict[str, list[dict]] = {}
        nh_rows: list[dict] = []
        for seed in new_horizons.get("seed_urls", []):
            rows = _rows_for_seed(db, seed)
            if len(rows) != 1:
                fail("new_horizons_processing_identity_not_unique")
            row = rows[0]
            if (
                str(row.get("institution_id", "")).lower() != str(new_horizons["institution_id"]).lower()
                or row.get("status") not in {"processing", "discovered"}
            ):
                fail("new_horizons_staging_state_not_supported")
            nh_before[seed] = rows
            nh_rows.extend(rows)

        nh_states = {str(row.get("status")) for row in nh_rows}
        if len(nh_states) != 1:
            fail("new_horizons_seed_states_are_inconsistent")
        new_horizons_state = next(iter(nh_states))
        nh_manifest = FG2CohortManifest.load(manifest_path, allow_empty=True)
        nh_blockers = [
            item for item in nh_manifest.payload.get("blocked_staging_rows", [])
            if item.get("institution_id") == new_horizons["institution_id"]
        ]
        if new_horizons_state == "processing":
            nh_harvester = _harvester(nh_profile, db, manifest_path)
            for seed in new_horizons["seed_urls"]:
                result = nh_harvester._queue_discovered_candidate(seed)
                if result.get("status") != "processing":
                    fail("processing_row_not_reported_as_blocked_work")
            nh_manifest = FG2CohortManifest.load(manifest_path, allow_empty=True)
            nh_blockers = [
                item for item in nh_manifest.payload.get("blocked_staging_rows", [])
                if item.get("institution_id") == new_horizons["institution_id"]
            ]
            if len(nh_blockers) != len(new_horizons["seed_urls"]):
                fail("processing_blockers_not_recorded_per_seed")
            if any(item.get("reason") != "historical_staging_state_protected" for item in nh_blockers):
                fail("processing_blocker_reason_changed")
        elif nh_blockers:
            fail("discovered_rows_were_misclassified_as_protected_blockers")
        for seed, before in nh_before.items():
            after = _rows_for_seed(db, seed)
            if row_binding(before) != row_binding(after):
                fail("processing_row_changed_during_readiness_probe")

        owner = str(lima["institution_id"]).lower()
        lima_profile = profiles.get(owner)
        if not isinstance(lima_profile, dict):
            fail("lima_profile_missing")
        alias_matches = []
        for index, seed in enumerate(lima.get("seed_urls", []), start=1):
            rows = _rows_for_seed(db, seed)
            if len({str(row.get("id", "")).lower() for row in rows}) > 1:
                alias_matches.append((index, seed, rows))
        if len(alias_matches) != 1:
            fail("expected_exactly_one_current_lima_identity_collision")

        collision_index, collision_seed, collision_before = alias_matches[0]
        if len(collision_before) != 2 or any(
            str(row.get("institution_id", "")).lower() != owner
            or row.get("status") != "processed"
            for row in collision_before
        ):
            fail("lima_collision_is_not_the_reviewed_same_owner_processed_case")
        lineage_by_stage = {
            str(row.get("staging_id", "")).lower(): row
            for row in snapshot.get("cleansed", [])
            if isinstance(row, dict)
        }
        lineage_candidates = [
            row for row in collision_before
            if str(row.get("id", "")).lower() in lineage_by_stage
        ]
        if len(lineage_candidates) != 1:
            fail("lima_collision_does_not_have_one_cleansed_lineage_candidate")
        expected_selected = lineage_candidates[0]
        selected_cleansed = lineage_by_stage.get(str(expected_selected.get("id", "")).lower())
        if not isinstance(selected_cleansed, dict):
            fail("lima_selected_cleansed_lineage_missing")
        selected_enriched = [
            row for row in snapshot.get("enriched", [])
            if str(row.get("cleansed_id", "")).lower() == str(selected_cleansed.get("id", "")).lower()
        ]
        if len(selected_enriched) != 1:
            fail("lima_selected_enrichment_lineage_not_unique")
        selected_course_identity = course_identity_url(selected_enriched[0].get("url") or "")
        selected_courses = [
            row for row in snapshot.get("courses", [])
            if str(row.get("institution_id", "")).lower() == owner
            and course_identity_url(row.get("url") or "") == selected_course_identity
        ]
        if len(selected_courses) != 1:
            fail("lima_selected_course_lineage_not_unique")
        lima_harvester = _harvester(lima_profile, db, manifest_path)
        resolved = lima_harvester._queue_discovered_candidate(collision_seed)
        if resolved.get("status") != "discovered":
            fail("unique_complete_alias_lineage_was_not_resolved")
        if str(resolved.get("id", "")).lower() != str(expected_selected.get("id", "")).lower():
            fail("resolved_alias_selected_the_wrong_staging_row")
        after_collision = _rows_for_seed(db, collision_seed)
        if row_binding(collision_before) != row_binding(after_collision):
            fail("resolved_alias_probe_changed_staging_state")

        collision_ids = {str(row.get("id", "")).lower() for row in collision_before}
        next_safe = None
        for index, seed in enumerate(lima.get("seed_urls", []), start=1):
            if index == collision_index:
                continue
            rows = _rows_for_seed(db, seed)
            if (
                len(rows) == 1
                and str(rows[0].get("institution_id", "")).lower() == owner
                and rows[0].get("status") == "processed"
            ):
                next_safe = (index, seed, rows)
                break
        if next_safe is None:
            fail("no_existing_lima_processed_seed_for_continue_check")
        safe_index, safe_seed, safe_before = next_safe
        safe_result = lima_harvester._queue_discovered_candidate(safe_seed)
        if safe_result.get("status") != "discovered":
            fail("later_unambiguous_processed_seed_did_not_remain_actionable")
        if row_binding(safe_before) != row_binding(_rows_for_seed(db, safe_seed)):
            fail("safe_processed_seed_changed_during_identity_probe")

        final_manifest = FG2CohortManifest.load(manifest_path, allow_empty=True)
        blockers = final_manifest.payload.get("blocked_staging_rows", [])
        lima_blockers = [item for item in blockers if item.get("institution_id") == lima["institution_id"]]
        if lima_blockers:
            fail("lineage_resolved_lima_alias_was_recorded_as_blocked")
        resolutions = [
            item for item in final_manifest.payload.get("resolved_staging_aliases", [])
            if item.get("institution_id") == lima["institution_id"]
        ]
        if len(resolutions) != 1:
            fail("lima_alias_resolution_evidence_missing")
        resolution = resolutions[0]
        expected_ignored = sorted(collision_ids - {str(expected_selected["id"]).lower()})
        if (
            str(resolution.get("selected_staging_id", "")).lower()
            != str(expected_selected["id"]).lower()
            or sorted(str(value).lower() for value in resolution.get("ignored_staging_ids", []))
            != expected_ignored
            or resolution.get("basis") != "unique_complete_downstream_lineage"
            or str(resolution.get("cleansed_id", "")).lower()
            != str(selected_cleansed.get("id", "")).lower()
            or str(resolution.get("enriched_id", "")).lower()
            != str(selected_enriched[0].get("id", "")).lower()
            or str(resolution.get("course_id", "")).lower()
            != str(selected_courses[0].get("id", "")).lower()
        ):
            fail("lima_alias_resolution_lineage_drifted")
        if final_manifest.payload.get("entries"):
            fail("readiness_probe_created_downstream_entries")
        if any(
            row_binding(before) != row_binding(_rows_for_seed(db, seed))
            for seed, before in nh_before.items()
        ):
            fail("new_horizons_state_changed_after_lima_probe")

        identity_rows = nh_rows + collision_before
        ignored_alias_rows = [
            row for row in collision_before
            if str(row.get("id", "")).lower()
            != str(expected_selected.get("id", "")).lower()
        ]
        protected_rows = (nh_rows if new_horizons_state == "processing" else []) + ignored_alias_rows
        if len({str(row.get("id", "")).lower() for row in identity_rows}) != 7:
            fail("identity_baseline_row_count_mismatch")
        if len({str(row.get("id", "")).lower() for row in protected_rows}) != len(protected_rows):
            fail("protected_baseline_row_count_mismatch")
        if len(sys.argv) == 4:
            baseline_path = Path(sys.argv[3])
            _write_protected_baseline(baseline_path, protected_rows)

        print(
            "phase=fg2_current_staging_identity|result=PASS"
            + "|newhorizons=5_" + new_horizons_state + ("_rows_blocked_no_write" if new_horizons_state == "processing" else "_candidates_preserved_for_harvest")
            + "|newhorizons_ids=" + ",".join(row[0] for row in row_binding(nh_rows))
            + "|lima_collision_seed_index=" + str(collision_index)
            + "|lima_collision_ids=" + ",".join(sorted(collision_ids))
            + "|lima_collision_states=processed,processed"
            + "|lineage_selected=" + str(expected_selected["id"])
            + "|ignored_alias_unchanged=" + ",".join(expected_ignored)
            + "|alias_seed=discovered_no_write"
            + "|next_existing_seed_index=" + str(safe_index)
            + "|next_existing_seed=discovered_without_write"
            + "|postgrest_state=unchanged"
            + "|identity_rows=7"
            + "|protected_rows=" + str(len(protected_rows))
            + "|manifest_blockers=" + str(len(nh_blockers) + len(lima_blockers))
            + "|manifest_entries=0"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
