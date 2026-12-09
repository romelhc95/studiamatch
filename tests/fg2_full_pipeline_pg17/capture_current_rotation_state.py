"""Capture a private, read-only snapshot and natural selector before pass two."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone, timedelta
import hashlib
import json
import os
from pathlib import Path
import sys

from scripts.core.fg2_bounded_run import InvalidControlledRun, validate_controlled_profile
from scripts.core.master_orchestrator import get_institutions
from scripts.core import master_orchestrator
from scripts.shared.db_client import get_db_client


def fail(code: str) -> None:
    raise SystemExit(f"phase=fg2_current_rotation_capture|result=FAIL|code={code}")


def write_private(path: Path, payload: dict) -> str:
    raw = (json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        fail("output_already_exists")
    with os.fdopen(fd, "wb") as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    return hashlib.sha256(raw).hexdigest()


_PROFILE_REASONS = {
    "eligible source has no configured seed URL": "no_seed_urls",
    "SPA/ecommerce profiles require a reusable sitemap or catalog source": "spa_without_reusable_catalog",
    "profile exclusion_patterns must be a list": "exclusion_patterns_shape_invalid",
    "source seed is outside the institution origin": "seed_wrong_origin",
    "hardcoded course seeds cannot contain query data": "seed_query_rejected",
    "controlled run requires a profile without stealth or bypass": "stealth_bypass_rejected",
}


def exclusion_reason(row: dict, captured_at: datetime) -> str:
    """Explain why the real selector omitted this source at the capture time."""
    profile = row.get("profile")
    if not isinstance(profile, dict):
        fail("excluded_source_profile_missing")
    if not profile.get("discovery_enabled"):
        return "discovery_disabled"
    if profile.get("profile_status", "active") != "active":
        return "profile_status_not_active"
    if profile.get("circuit_open"):
        try:
            opened_at = master_orchestrator._parse_timestamp(profile.get("circuit_opened_at"))
        except (TypeError, ValueError):
            opened_at = None
        if opened_at is None or captured_at - opened_at < master_orchestrator.CIRCUIT_COOLDOWN:
            return "circuit_open"
    try:
        last_harvest = master_orchestrator._parse_timestamp(row.get("last_harvest_at"))
    except (TypeError, ValueError):
        fail("excluded_source_freshness_timestamp_invalid")
    if (
        last_harvest
        and captured_at - last_harvest < timedelta(days=3)
        and int(row.get("staging_row_count", 0)) > 50
    ):
        return "freshness_guard_recent_harvest_gt_50_rows"
    institution = {
        key: row.get(key)
        for key in ("id", "name", "slug", "website_url", "last_harvest_at")
    }
    try:
        validate_controlled_profile(
            institution,
            profile,
            now=captured_at,
            scheduled_cohort=True,
        )
    except InvalidControlledRun as exc:
        reason = _PROFILE_REASONS.get(str(exc))
        if reason is None:
            fail("unmapped_controlled_profile_rejection")
        return reason
    return "eligible_but_outside_limit"


def selector_exclusions(institutions: list[dict], selected_ids: set[str], captured_at: datetime) -> list[dict]:
    ids = [str(row.get("id") or "").lower() for row in institutions]
    if not ids or any(not item for item in ids) or len(set(ids)) != len(ids):
        fail("selector_partition_institution_identity_invalid")
    if not selected_ids.issubset(set(ids)):
        fail("selector_partition_contains_unknown_selected_identity")
    exclusions = [
        {"institution_id": str(row["id"]).lower(), "slug": str(row["slug"]), "reason": exclusion_reason(row, captured_at)}
        for row in institutions
        if str(row["id"]).lower() not in selected_ids
    ]
    if len(selected_ids) + len(exclusions) != len(institutions):
        fail("selector_partition_incomplete")
    if any(not item["reason"] for item in exclusions):
        fail("selector_exclusion_reason_missing")
    return exclusions


def main() -> int:
    if len(sys.argv) != 4:
        fail("expected_base_snapshot_selector_output")
    base_path, selector_path, snapshot_output = map(Path, sys.argv[1:])
    read_phase = "base_snapshot"
    try:
        base_raw = base_path.read_bytes()
        base = json.loads(base_raw)
        if base.get("main_sha") != "c0bf60cb66cae83718c4e8463dae12e90d82cf56":
            fail("base_snapshot_main_mismatch")

        captured_at = datetime.now(timezone.utc)
        read_phase = "natural_selector"
        selected_rows = get_institutions(
            limit=10,
            now=captured_at,
            controlled=True,
            scheduled_cohort=True,
            approved_lot_selection="rotation_prefix",
        )
        if len(selected_rows) > 10:
            fail("natural_selector_limit_exceeded")

        db = get_db_client()
        read_phase = "institutions_read"
        institutions = db.select_all_service_raise(
            "institutions",
            columns="id,name,slug,website_url,last_harvest_at",
            batch_size=500,
            order="last_harvest_at.asc.nullsfirst",
        )
        read_phase = "profiles_read"
        profiles = db.select_all_pipeline_raise(
            "institution_site_profiles", batch_size=500, order="institution_id.asc"
        )
        read_phase = "staging_read"
        staging = db.select_all_pipeline_raise(
            "staging_raw",
            columns=(
                "id,institution_id,url,status,content_hash,canonical_url,effective_url,"
                "last_harvested_at,discard_reason,processing_error,metadata"
            ),
            batch_size=500,
            order="id.asc",
        )
        read_phase = "cleansed_read"
        cleansed = db.select_all_pipeline_raise("cleansed_programs", batch_size=500, order="id.asc")
        read_phase = "enriched_read"
        enriched = db.select_all_pipeline_raise("enriched_programs", batch_size=500, order="id.asc")
        read_phase = "courses_read"
        courses = db.select_all_service_raise("courses", batch_size=500, order="id.asc")
        read_phase = "editorial_read"
        editorial = db.select_all_service_raise("course_editorial_state", batch_size=500, order="course_id.asc")
        read_phase = "public_courses_read"
        public_rows = db.select_all_service_raise(
            "courses_public_effective", columns="id", batch_size=500, order="id.asc"
        )
    except SystemExit:
        raise
    except Exception as exc:
        fail(f"read_only_snapshot_capture_failed_{read_phase}_{type(exc).__name__}")

    profile_by_id: dict[str, list[dict]] = {}
    for row in profiles:
        profile_by_id.setdefault(str(row.get("institution_id") or "").lower(), []).append(row)
    institution_ids = [str(row.get("id") or "").lower() for row in institutions]
    if not institution_ids or len(set(institution_ids)) != len(institution_ids):
        fail("institution_identity_duplicate_or_missing")
    institution_by_id = {str(row["id"]).lower(): row for row in institutions}
    if any(len(profile_by_id.get(institution_id, [])) != 1 for institution_id in institution_ids):
        fail("profile_identity_missing_or_ambiguous")
    if len({str(row.get("id") or "").lower() for row in staging}) != len(staging):
        fail("staging_identity_duplicate_or_missing")
    if len({str(row.get("id") or "").lower() for row in courses}) != len(courses):
        fail("course_identity_duplicate_or_missing")
    if len({str(row.get("course_id") or "").lower() for row in editorial}) != len(editorial):
        fail("editorial_identity_duplicate_or_missing")

    # Re-read the selector at the exact captured timestamp and compare its
    # complete identity binding. This detects selector/config drift while the
    # read-only snapshot is being assembled instead of silently binding a
    # cohort to different profile or seed bytes.
    try:
        selector_confirmation = get_institutions(
            limit=10,
            now=captured_at,
            controlled=True,
            scheduled_cohort=True,
            approved_lot_selection="rotation_prefix",
        )
    except Exception:
        fail("selector_confirmation_failed")

    def selector_binding(rows: list[dict]) -> list[tuple[str, str, str, str]]:
        return sorted(
            (
                str(row.get("id") or "").lower(),
                str(row.get("slug") or ""),
                str(row.get("_controlled_profile_sha256") or ""),
                str(row.get("_controlled_seed_sha256") or ""),
            )
            for row in rows
        )

    if selector_binding(selected_rows) != selector_binding(selector_confirmation):
        fail("selector_changed_during_snapshot_capture")
    stage_counts = Counter(str(row.get("institution_id") or "").lower() for row in staging)

    current_institutions = []
    for row in institutions:
        institution_id = str(row["id"]).lower()
        current_institutions.append({
            **row,
            "profile": profile_by_id[institution_id][0],
            "staging_row_count": stage_counts.get(institution_id, 0),
        })

    current_snapshot = {
        **base,
        "institutions": current_institutions,
        "staging": staging,
        "cleansed": cleansed,
        "enriched": enriched,
        "courses": courses,
        "editorial": editorial,
        "public_course_ids": [str(row["id"]).lower() for row in public_rows],
        "source_snapshot_sha256": hashlib.sha256(base_raw).hexdigest(),
        "stage_snapshot_captured_at": captured_at.isoformat(),
        "profile_selector_snapshot_captured_at": captured_at.isoformat(),
        "selected_pipeline_state_captured_at": captured_at.isoformat(),
        "course_baseline_captured_at": captured_at.isoformat(),
        "downstream_snapshot_captured_at": captured_at.isoformat(),
    }
    snapshot_sha = write_private(snapshot_output, current_snapshot)
    selected = []
    for row in selected_rows:
        institution_id = str(row["id"]).lower()
        profile_matches = profile_by_id.get(institution_id, [])
        institution = institution_by_id.get(institution_id)
        if len(profile_matches) != 1 or not isinstance(profile_matches[0], dict) or not isinstance(institution, dict):
            fail("selected_profile_snapshot_invalid")
        captured_profile = validate_controlled_profile(
            {key: institution.get(key) for key in (
                "id", "name", "slug", "website_url", "last_harvest_at"
            )},
            profile_matches[0],
            now=captured_at,
            scheduled_cohort=True,
        )
        if (
            captured_profile.get("profile_sha256") != row.get("_controlled_profile_sha256")
            or captured_profile.get("seed_sha256") != row.get("_controlled_seed_sha256")
            or captured_profile.get("seed_urls") != row.get("_controlled_seed_urls")
        ):
            fail("selected_profile_or_seed_snapshot_drift")
        selected.append({
            "institution_id": institution_id,
            "slug": str(row["slug"]),
            "profile_sha256": row["_controlled_profile_sha256"],
            "seed_sha256": row["_controlled_seed_sha256"],
            "seed_urls": row["_controlled_seed_urls"],
        })
        if not selected[-1]["seed_urls"] or any(
            not isinstance(url, str) or not url.strip() for url in selected[-1]["seed_urls"]
        ):
            fail("selected_seed_snapshot_invalid")
    exclusions = selector_exclusions(
        current_institutions,
        {str(item["institution_id"]).lower() for item in selected},
        captured_at,
    )
    selector = {
        "schema_version": 1,
        "main_sha": base["main_sha"],
        "source_snapshot_sha256": hashlib.sha256(base_raw).hexdigest(),
        "snapshot_sha256": snapshot_sha,
        "selector_profile_snapshot_at": captured_at.isoformat(),
        "stage_snapshot_at": captured_at.isoformat(),
        "selected": selected,
        "exclusions": sorted(exclusions, key=lambda item: item["slug"]),
    }
    selector_sha = write_private(selector_path, selector)
    print(
        "phase=fg2_current_rotation_capture|result=PASS"
        + f"|selected={len(selected)}|excluded={len(exclusions)}|staging_rows={len(staging)}"
        + f"|courses={len(courses)}|editorial={len(editorial)}"
        + f"|snapshot_sha256={snapshot_sha}|selector_sha256={selector_sha}"
        + "|selector=actual_rotation_prefix|read_only=true"
    )
    for row in selected:
        print(
            "phase=fg2_current_rotation_source|result=SELECTED"
            + "|slug=" + row["slug"]
            + "|seed_count=" + str(len(row["seed_urls"]))
            + "|profile_sha256=" + row["profile_sha256"]
            + "|seed_sha256=" + row["seed_sha256"]
        )
    for row in selector["exclusions"]:
        print(
            "phase=fg2_current_rotation_exclusion|result=OBSERVED|slug=" + row["slug"]
            + "|reason=" + row["reason"]
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
