"""Capture a private, read-only snapshot and natural selector before pass two."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from scripts.core.fg2_bounded_run import (
    FG2ScheduledAliasDecisionManifest,
    InvalidControlledRun,
    uuid_in_filter,
    validate_controlled_profile,
)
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


def verify_post_w2_window_state(db) -> str | None:
    state_path = os.environ.get("FG2_FIXTURE_POST_W2_STATE", "").strip()
    if not state_path:
        if os.environ.get("FG2_FIXTURE_EXPECTED_PRIOR_WINDOW") == "second":
            fail("third_window_requires_post_w2_state_capture")
        return None
    expected_sha = os.environ.get("FG2_FIXTURE_POST_W2_STATE_SHA256", "").strip()
    manifest_path = os.environ.get("FG2_FIXTURE_PRIOR_WINDOW_MANIFEST", "").strip()
    checkpoint_path = os.environ.get("FG2_FIXTURE_PRIOR_WINDOW_CHECKPOINT", "").strip()
    selector_path = os.environ.get("FG2_FIXTURE_PRIOR_WINDOW_SELECTOR", "").strip()
    if not all((expected_sha, manifest_path, checkpoint_path, selector_path)):
        fail("post_w2_state_binding_inputs_missing")
    source = Path(state_path)
    if source.is_symlink() or not source.is_file():
        fail("post_w2_state_capture_missing_or_symlink")
    raw = source.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected_sha or not re.fullmatch(r"[0-9a-f]{64}", expected_sha):
        fail("post_w2_state_capture_digest_mismatch")
    try:
        captured = json.loads(raw)
        prior_manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
        prior_checkpoint = json.loads(Path(checkpoint_path).read_text(encoding="utf-8"))
        prior_selector = json.loads(Path(selector_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        fail("post_w2_state_binding_artifact_invalid")
    if (
        not isinstance(captured, dict)
        or captured.get("schema_version") != 1
        or captured.get("window") != "second"
        or captured.get("source_run_id") != prior_manifest.get("run_id")
        or captured.get("source_run_attempt") != prior_manifest.get("run_attempt")
        or captured.get("source_sha") != prior_manifest.get("source_sha")
        or captured.get("manifest_sha256") != hashlib.sha256(Path(manifest_path).read_bytes()).hexdigest()
        or captured.get("selector_sha256") != hashlib.sha256(Path(selector_path).read_bytes()).hexdigest()
        or captured.get("checkpoint_sha256") != hashlib.sha256(Path(checkpoint_path).read_bytes()).hexdigest()
        or prior_checkpoint.get("window") != "second"
        or prior_checkpoint.get("window_status") != "INCOMPLETE"
        or prior_checkpoint.get("continuation_eligible") is not True
        or prior_checkpoint.get("strict_admin_result") != "FAIL"
        or prior_checkpoint.get("incomplete_reason_class") != "contractual_url_budget_defer"
        or not isinstance(captured.get("selected_source_ids"), list)
        or not isinstance(captured.get("deferred_source_ids"), list)
        or not isinstance(captured.get("state_rows"), list)
    ):
        fail("post_w2_state_capture_context_mismatch")
    selected_ids = captured["selected_source_ids"]
    if (
        any(not isinstance(value, str) or not re.fullmatch(
            r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", value
        ) for value in selected_ids)
        or len(set(selected_ids)) != len(selected_ids)
    ):
        fail("post_w2_state_source_identity_invalid")
    expected_rows = captured["state_rows"]
    expected_by_id = {
        str(row.get("id") or "").lower(): row
        for row in expected_rows if isinstance(row, dict)
    }
    if (
        len(expected_by_id) != len(expected_rows)
        or not set(expected_by_id).issubset({value.lower() for value in selected_ids})
    ):
        fail("post_w2_state_rows_invalid")
    current_rows = db.select_service_raise(
        "fg2_sitemap_windows",
        filters=uuid_in_filter("id", selected_ids),
        columns="id,state",
        order="id.asc",
        limit=len(selected_ids) + 1,
    )
    if not isinstance(current_rows, list) or len(current_rows) > len(selected_ids):
        fail("post_w2_state_live_inventory_invalid")
    current_by_id = {
        str(row.get("id") or "").lower(): {
            "id": str(row.get("id") or "").lower(),
            "state": row.get("state"),
        }
        for row in current_rows if isinstance(row, dict)
    }
    if current_by_id != expected_by_id:
        fail("post_w2_state_drifted_before_natural_selection")
    if not set(value.lower() for value in captured["deferred_source_ids"]).issubset(current_by_id):
        fail("post_w2_deferred_state_missing")
    return digest


_PROFILE_REASONS = {
    "eligible source has no configured seed URL": "no_seed_urls",
    "SPA/ecommerce profiles require a reusable sitemap or catalog source": "spa_without_reusable_catalog",
    "profile exclusion_patterns must be a list": "exclusion_patterns_shape_invalid",
    "source seed is outside the institution origin": "seed_wrong_origin",
    "hardcoded course seeds cannot contain query data": "seed_query_rejected",
    "controlled run requires a profile without stealth or bypass": "stealth_bypass_rejected",
}


def exclusion_reason(
    row: dict,
    captured_at: datetime,
    scheduled_alias_decisions_sha256: str | None = None,
) -> str:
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
            scheduled_alias_decisions_sha256=scheduled_alias_decisions_sha256,
        )
    except InvalidControlledRun as exc:
        reason = _PROFILE_REASONS.get(str(exc))
        if reason is None:
            fail("unmapped_controlled_profile_rejection")
        return reason
    return "eligible_but_outside_limit"


def fixture_selector_clock(institutions: list[dict], wall_clock: datetime) -> tuple[datetime, dict, dict | None]:
    advance = os.environ.get("FG2_FIXTURE_ADVANCE_AFTER_BUDGET_DEFER") == "1"
    checkpoint_path = os.environ.get("FG2_FIXTURE_PRIOR_WINDOW_CHECKPOINT", "").strip()
    prior_selector_path = os.environ.get("FG2_FIXTURE_PRIOR_WINDOW_SELECTOR", "").strip()
    if not advance:
        if checkpoint_path or prior_selector_path:
            fail("fixture_checkpoint_without_advance_mode")
        return wall_clock, {"mode": "wall_clock", "wall_clock_at": wall_clock.isoformat()}, None
    if (
        os.environ.get("FG2_LOCAL_FIXTURE_PROFILE_ONLY") != "1"
        or os.environ.get("FG2_OFFLINE_FULL_REHEARSAL") != "1"
        or os.environ.get("FG2_REAL_SERVICE_REHEARSAL") == "1"
        or not checkpoint_path
        or not prior_selector_path
    ):
        fail("fixture_clock_advance_not_offline_scoped")
    try:
        checkpoint = json.loads(Path(checkpoint_path).read_text(encoding="utf-8"))
        prior_selector_raw = Path(prior_selector_path).read_bytes()
        prior_selector = json.loads(prior_selector_raw)
    except (OSError, json.JSONDecodeError):
        fail("fixture_prior_window_checkpoint_invalid")
    prior_selector_sha256 = hashlib.sha256(prior_selector_raw).hexdigest()
    expected_prior_window = os.environ.get("FG2_FIXTURE_EXPECTED_PRIOR_WINDOW")
    if (
        not isinstance(checkpoint, dict)
        or checkpoint.get("window") != expected_prior_window
        or checkpoint.get("window_status") != "INCOMPLETE"
        or checkpoint.get("strict_admin_result") != "FAIL"
        or checkpoint.get("noncoverage_admin_invariants") != "PASS"
        or checkpoint.get("incomplete_reason_class") != "contractual_url_budget_defer"
        or checkpoint.get("selector_sha256") != prior_selector_sha256
    ):
        fail("fixture_prior_window_not_budget_incomplete")
    if not isinstance(prior_selector, dict):
        fail("fixture_prior_window_selector_invalid")
    prior_selected = prior_selector.get("selected")
    prior_selector_as_of = prior_selector.get("selector_profile_snapshot_at")
    if (
        not isinstance(prior_selected, list)
        or not prior_selected
        or not isinstance(prior_selector_as_of, str)
        or not isinstance(prior_selector.get("fixture_clock"), dict)
    ):
        fail("fixture_prior_window_selector_invalid")
    try:
        prior_as_of = master_orchestrator._parse_timestamp(prior_selector_as_of)
    except (TypeError, ValueError):
        prior_as_of = None
    if prior_as_of is None or prior_as_of.tzinfo is None:
        fail("fixture_prior_window_selector_clock_invalid")
    if prior_as_of > wall_clock + timedelta(days=6, minutes=5):
        fail("fixture_prior_window_selector_clock_too_far_ahead")
    selected_ids = checkpoint.get("selected_source_ids")
    deferred_ids = checkpoint.get("deferred_source_ids")
    if (
        not isinstance(selected_ids, list)
        or not selected_ids
        or not isinstance(deferred_ids, list)
        or not deferred_ids
        or not set(deferred_ids).issubset(set(selected_ids))
        or any(not isinstance(value, str) or not value for value in selected_ids + deferred_ids)
    ):
        fail("fixture_prior_window_source_identity_invalid")
    by_id: dict[str, list[dict]] = {}
    for row in institutions:
        by_id.setdefault(str(row.get("id") or "").lower(), []).append(row)
    selected_rows = []
    harvested = []
    for institution_id in selected_ids:
        matches = by_id.get(institution_id.lower(), [])
        if len(matches) != 1:
            fail("fixture_prior_window_institution_missing_or_ambiguous")
        row = matches[0]
        selected_rows.append(row)
        try:
            value = master_orchestrator._parse_timestamp(row.get("last_harvest_at"))
        except (TypeError, ValueError):
            fail("fixture_prior_window_last_harvest_invalid")
        if institution_id in deferred_ids and value is None:
            fail("fixture_deferred_source_last_harvest_missing")
        if value is not None:
            if value > wall_clock + timedelta(minutes=5):
                fail("fixture_last_harvest_is_in_future")
            harvested.append((institution_id.lower(), value))
    if not harvested:
        fail("fixture_prior_window_harvest_clock_missing")
    anchor_id, anchor_time = max(harvested, key=lambda item: item[1])
    as_of = max(wall_clock, anchor_time, prior_as_of) + timedelta(days=3)
    if as_of > max(wall_clock, prior_as_of) + timedelta(days=3, minutes=5):
        fail("fixture_clock_advance_exceeds_three_day_window")
    metadata = {
        "mode": "fixture_three_day_window_after_previous_selected_harvest",
        "wall_clock_at": wall_clock.isoformat(),
        "anchor_institution_id": anchor_id,
        "anchor_last_harvest_at": anchor_time.isoformat(),
        "advance_seconds": int((as_of - max(wall_clock, anchor_time)).total_seconds()),
        "as_of": as_of.isoformat(),
        "prior_window_checkpoint_sha256": hashlib.sha256(Path(checkpoint_path).read_bytes()).hexdigest(),
        "prior_window": checkpoint.get("window"),
        "prior_window_selector_sha256": prior_selector_sha256,
        "prior_window_selector_as_of": prior_selector_as_of,
        "prior_selected_source_ids": sorted(value.lower() for value in selected_ids),
        "prior_deferred_source_ids": sorted(value.lower() for value in deferred_ids),
    }
    return as_of, metadata, checkpoint


def selector_exclusions(
    institutions: list[dict],
    selected_ids: set[str],
    captured_at: datetime,
    scheduled_alias_decisions_sha256: str | None = None,
) -> list[dict]:
    ids = [str(row.get("id") or "").lower() for row in institutions]
    if not ids or any(not item for item in ids) or len(set(ids)) != len(ids):
        fail("selector_partition_institution_identity_invalid")
    if not selected_ids.issubset(set(ids)):
        fail("selector_partition_contains_unknown_selected_identity")
    exclusions = [
        {
            "institution_id": str(row["id"]).lower(),
            "slug": str(row["slug"]),
            "reason": exclusion_reason(row, captured_at, scheduled_alias_decisions_sha256),
        }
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

        db = get_db_client()
        read_phase = "institutions_read"
        institutions = db.select_all_service_raise(
            "institutions",
            columns="id,name,slug,website_url,last_harvest_at",
            batch_size=500,
            order="last_harvest_at.asc.nullsfirst",
        )
        wall_clock = datetime.now(timezone.utc)
        captured_at, fixture_clock, prior_checkpoint = fixture_selector_clock(institutions, wall_clock)
        post_w2_state_sha256 = verify_post_w2_window_state(db)
        if post_w2_state_sha256 is not None:
            fixture_clock["post_w2_sitemap_window_state_sha256"] = post_w2_state_sha256
        alias_decision_path = Path(__file__).resolve().parents[2] / "config" / "fg2_scheduled_alias_decisions.json"
        try:
            scheduled_alias_decisions = FG2ScheduledAliasDecisionManifest.load(alias_decision_path)
        except InvalidControlledRun:
            fail("scheduled_alias_decision_manifest_rejected")
        read_phase = "natural_selector"
        selected_rows = get_institutions(
            limit=10,
            now=captured_at,
            controlled=True,
            scheduled_cohort=True,
            approved_lot_selection="rotation_prefix",
            scheduled_alias_decisions=scheduled_alias_decisions,
        )
        if len(selected_rows) > 10:
            fail("natural_selector_limit_exceeded")
        if prior_checkpoint is not None:
            deferred_ids = {str(value).lower() for value in prior_checkpoint["deferred_source_ids"]}
            selected_ids_now = {str(row.get("id") or "").lower() for row in selected_rows}
            if not deferred_ids.issubset(selected_ids_now):
                fail("deferred_source_not_admitted_by_natural_next_window")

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
        if post_w2_state_sha256 is not None and verify_post_w2_window_state(db) != post_w2_state_sha256:
            fail("post_w2_state_changed_during_snapshot_capture")
    except SystemExit:
        raise
    except Exception as exc:
        detail = ""
        if isinstance(exc, AttributeError):
            missing = getattr(exc, "name", None)
            target = getattr(exc, "obj", None)
            if isinstance(missing, str) and missing.isidentifier():
                detail += "_missing_" + missing
            if target is not None:
                detail += "_on_" + type(target).__name__
        fail(f"read_only_snapshot_capture_failed_{read_phase}_{type(exc).__name__}{detail}")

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
            scheduled_alias_decisions=scheduled_alias_decisions,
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
        "fixture_clock": fixture_clock,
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
            scheduled_alias_decisions_sha256=scheduled_alias_decisions.sha256,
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
        scheduled_alias_decisions.sha256,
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
        "fixture_clock": fixture_clock,
    }
    selector_sha = write_private(selector_path, selector)
    print(
        "phase=fg2_current_rotation_capture|result=PASS"
        + f"|selected={len(selected)}|excluded={len(exclusions)}|staging_rows={len(staging)}"
        + f"|courses={len(courses)}|editorial={len(editorial)}"
        + f"|snapshot_sha256={snapshot_sha}|selector_sha256={selector_sha}"
        + "|selector=actual_rotation_prefix|read_only=true|clock_mode=" + str(fixture_clock.get("mode"))
        + "|as_of=" + str(fixture_clock.get("as_of", captured_at.isoformat()))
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
