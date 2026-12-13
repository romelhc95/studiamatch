from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).parent / "fg2_full_pipeline_pg17"))
from fg2_291_lineage import (
    _cleansed_url_matches_observed_or_staging,
    validate_manifest_lineage,
    validate_harvest_transition,
    validate_real_source_coverage,
    validate_successful_source_progress,
    validate_protected_staging_bindings,
    validate_staging_scope,
    source_coverage_evidence,
    staging_rows_for_discoveries,
    is_justified_empty_manifest,
)
from scripts.core.fg2_bounded_run import cleansed_url_sha256_for_record, url_sha256


INST_A = "10000000-0000-0000-0000-000000000001"
INST_B = "10000000-0000-0000-0000-000000000002"
STAGE_A = "20000000-0000-0000-0000-000000000001"
STAGE_B = "20000000-0000-0000-0000-000000000002"
CLEAN_A = "30000000-0000-0000-0000-000000000001"
CLEAN_B = "30000000-0000-0000-0000-000000000002"
ENRICH_A = "40000000-0000-0000-0000-000000000001"
ENRICH_B = "40000000-0000-0000-0000-000000000002"
COURSE_A = "50000000-0000-0000-0000-000000000001"
COURSE_B = "50000000-0000-0000-0000-000000000002"
URL_A = "https://source.example/programs/existing"
URL_B = "https://source.example/programs/new"
SCHEDULE_SOURCE_IDS = {
    "10000000-0000-0000-0000-000000000001",
    "10000000-0000-0000-0000-000000000002",
    "10000000-0000-0000-0000-000000000003",
    "10000000-0000-0000-0000-000000000004",
    "10000000-0000-0000-0000-000000000005",
}
NATURAL_SELECTED_IDS = set(sorted(SCHEDULE_SOURCE_IDS)[:4])


def test_justified_noop_manifest_requires_success_reason_and_real_progress():
    manifest = {
        "entries": [],
        "institutions": [{
            "institution_id": INST_A,
            "result": "no_op",
            "result_reason": "successful_refresh_content_unchanged",
            "http_requests": 2,
            "unique_urls": 2,
        }],
    }
    assert is_justified_empty_manifest(manifest)
    manifest["institutions"][0]["http_requests"] = 0
    assert not is_justified_empty_manifest(manifest)


@pytest.mark.parametrize("result,reason", [
    ("blocked", "processing_rows_only"),
    ("deferred", "retry_after"),
    ("partial", "some_urls_blocked"),
    ("no_op", "unknown"),
])
def test_empty_manifest_cannot_hide_blocked_or_unjustified_work(result, reason):
    manifest = {
        "entries": [],
        "institutions": [{
            "institution_id": INST_A,
            "result": result,
            "result_reason": reason,
            "http_requests": 1,
            "unique_urls": 1,
        }],
    }
    assert not is_justified_empty_manifest(manifest)


def valid_postflight():
    raw = [
        {"id": STAGE_A, "institution_id": INST_A, "url": URL_A, "status": "processed", "content_hash": "b" * 64},
        {"id": STAGE_B, "institution_id": INST_B, "url": URL_B, "status": "processed", "content_hash": "c" * 64},
    ]
    cleansed = [
        {"id": CLEAN_A, "staging_id": STAGE_A, "institution_id": INST_A, "url": URL_A, "status": "enriched"},
        {"id": CLEAN_B, "staging_id": STAGE_B, "institution_id": INST_B, "url": URL_B, "status": "enriched"},
    ]
    enriched = [
        {"id": ENRICH_A, "cleansed_id": CLEAN_A, "institution_id": INST_A, "url": URL_A, "status": "synced"},
        {"id": ENRICH_B, "cleansed_id": CLEAN_B, "institution_id": INST_B, "url": URL_B, "status": "synced"},
    ]
    old_editorial = {
        "course_id": COURSE_A,
        "editorial_status": "published",
        "manual_overrides": {"name": "manual title"},
        "manual_updated_at": "2026-12-01T00:00:00Z",
        "manual_updated_by": "60000000-0000-0000-0000-000000000001",
        "is_sponsored": True,
        "lead_cta_enabled": False,
        "published_at": "2026-12-01T01:00:00Z",
        "archived_at": None,
        "field_sources": {"name": "manual_override", "mode": "pipeline"},
        "field_timestamps": {"name": "2026-12-01T00:00:00Z", "mode": "2026-12-01T00:00:00Z"},
    }
    new_editorial = {
        "course_id": COURSE_B,
        "editorial_status": "pending_review",
        "manual_overrides": {},
        "manual_updated_at": None,
        "manual_updated_by": None,
        "is_sponsored": False,
        "lead_cta_enabled": False,
        "published_at": None,
        "archived_at": None,
        "field_sources": {"name": "manual_override"},
        "field_timestamps": {"name": "2026-12-01T00:00:00Z"},
    }
    baseline_courses = [
        {"id": COURSE_A, "institution_id": INST_A, "url": URL_A, "is_active": True, "is_verified": True, "last_404_at": None}
    ]
    courses = baseline_courses + [
        {"id": COURSE_B, "institution_id": INST_B, "url": URL_B, "is_active": False, "is_verified": False, "last_404_at": None}
    ]
    discovery_rows = [
        {"institution_id": INST_A, "staging_id": STAGE_A, "url_sha256": url_sha256(URL_A), "initial_status": "processed", "content_sha256": "a" * 64, "kind": "refresh_existing", "course_id": COURSE_A},
        {"institution_id": INST_B, "staging_id": STAGE_B, "url_sha256": url_sha256(URL_B), "initial_status": "discovered", "kind": "new_discovery", "course_id": None},
    ]
    entries = [
        {"institution_id": INST_A, "staging_id": STAGE_A, "course_id": COURSE_A, "url_sha256": url_sha256(URL_A), "cleansed_url_sha256": cleansed_url_sha256_for_record(URL_A), "content_sha256": "b" * 64, "kind": "refresh_existing"},
        {"institution_id": INST_B, "staging_id": STAGE_B, "course_id": None, "url_sha256": url_sha256(URL_B), "cleansed_url_sha256": cleansed_url_sha256_for_record(URL_B), "content_sha256": "c" * 64, "kind": "new_discovery"},
    ]
    return {
        "manifest": {
            "entries": entries,
            "discovery_rows": discovery_rows,
            "institutions": [
                {"institution_id": INST_A, "result": "complete"},
                {"institution_id": INST_B, "result": "complete"},
            ],
        },
        "staging_rows": raw,
        "cleansed_rows": cleansed,
        "enriched_rows": enriched,
        "courses": courses,
        "editorial_states": [old_editorial, new_editorial],
        "baseline_courses": baseline_courses,
        "baseline_editorial_states": [deepcopy(old_editorial)],
        "public_course_ids": set(),
    }


def verify(case):
    return validate_manifest_lineage(**case)


def test_alias_postflight_allows_only_missing_cleansed_urls_matching_staging():
    canonical = "https://source.example/programs/holder"
    staging_digest = url_sha256(canonical)
    evidence = {
        "cleansed_canonical_url_sha256": None,
        "staging_canonical_url_sha256": staging_digest,
    }
    assert _cleansed_url_matches_observed_or_staging(
        {"canonical_url": canonical},
        cleansed_field="canonical_url",
        observed_cleansed_digest_field="cleansed_canonical_url_sha256",
        observed_staging_digest_field="staging_canonical_url_sha256",
        target_evidence=evidence,
    )
    assert not _cleansed_url_matches_observed_or_staging(
        {"canonical_url": "https://foreign.example/programs/other"},
        cleansed_field="canonical_url",
        observed_cleansed_digest_field="cleansed_canonical_url_sha256",
        observed_staging_digest_field="staging_canonical_url_sha256",
        target_evidence=evidence,
    )
    evidence["cleansed_canonical_url_sha256"] = url_sha256(
        "https://source.example/programs/older"
    )
    assert not _cleansed_url_matches_observed_or_staging(
        {"canonical_url": canonical},
        cleansed_field="canonical_url",
        observed_cleansed_digest_field="cleansed_canonical_url_sha256",
        observed_staging_digest_field="staging_canonical_url_sha256",
        target_evidence=evidence,
    )
    assert not _cleansed_url_matches_observed_or_staging(
        {"canonical_url": "not-a-url"},
        cleansed_field="canonical_url",
        observed_cleansed_digest_field="cleansed_canonical_url_sha256",
        observed_staging_digest_field="staging_canonical_url_sha256",
        target_evidence=evidence,
    )


def test_manifest_lineage_accepts_existing_refresh_and_new_pending_course():
    assert verify(valid_postflight()) == []


def test_admin_lineage_uses_manifest_rows_after_full_scope_drift_check():
    case = valid_postflight()
    unrelated_selected_source_row = {
        "id": "20000000-0000-0000-0000-000000000099",
        "institution_id": INST_A,
        "url": "https://source.example/unchanged-existing-row",
        "status": "processed",
        "content_hash": "d" * 64,
    }
    full_current_scope = [*case["staging_rows"], unrelated_selected_source_row]
    baseline_scope = deepcopy(full_current_scope)
    baseline_by_id = {row["id"]: row for row in baseline_scope}
    baseline_by_id[STAGE_A]["content_hash"] = "a" * 64
    baseline_by_id[STAGE_B]["status"] = "discovered"
    baseline_by_id[STAGE_B]["content_hash"] = None

    # The full selected-source inventory is checked for drift first; lineage
    # itself receives only rows that the manifest says entered this pass.
    assert validate_staging_scope(
        baseline_scope, full_current_scope, case["manifest"]
    ) == []
    lineage_rows, errors = staging_rows_for_discoveries(
        full_current_scope, case["manifest"]
    )
    assert errors == []
    assert {row["id"] for row in lineage_rows} == {STAGE_A, STAGE_B}
    assert verify({**case, "staging_rows": lineage_rows}) == []


def test_admin_lineage_scope_rejects_missing_or_duplicate_discovery_rows():
    case = valid_postflight()
    missing, errors = staging_rows_for_discoveries(
        [case["staging_rows"][0]], case["manifest"]
    )
    assert missing == []
    assert "discovery_staging_missing_or_duplicate" in errors

    duplicate, errors = staging_rows_for_discoveries(
        [*case["staging_rows"], deepcopy(case["staging_rows"][0])],
        case["manifest"],
    )
    assert duplicate == []
    assert "discovery_staging_missing_or_duplicate" in errors


def test_manifest_lineage_rejects_omitted_expected_entry():
    case = valid_postflight()
    case["manifest"]["entries"].pop()
    assert "manifest_entry_set_mismatch" in verify(case)


def test_manifest_lineage_rejects_duplicate_cleansed_lineage():
    case = valid_postflight()
    case["cleansed_rows"].append(deepcopy(case["cleansed_rows"][0]))
    errors = verify(case)
    assert "cleansed_lineage_not_one_to_one" in errors


def test_manifest_lineage_rejects_course_bound_to_wrong_owner():
    case = valid_postflight()
    case["courses"][0]["institution_id"] = INST_B
    errors = verify(case)
    assert "course_owner_mismatch" in errors


def test_manifest_lineage_rejects_new_course_publication():
    case = valid_postflight()
    case["public_course_ids"] = {COURSE_B}
    assert "new_course_public_leak" in verify(case)


def test_manifest_lineage_requires_real_provider_when_requested():
    case = valid_postflight()
    for row in case["enriched_rows"]:
        row["provider_used"] = "OpenAI"
        row["is_mock_data"] = False
    assert validate_manifest_lineage(**case, require_real_provider=True) == []


def test_manifest_lineage_rejects_fixture_provider_for_real_rehearsal():
    case = valid_postflight()
    for row in case["enriched_rows"]:
        row["provider_used"] = "fixture-provider"
        row["is_mock_data"] = True
    assert "entry_provider_not_real" in validate_manifest_lineage(**case, require_real_provider=True)


def test_manifest_lineage_rejects_changed_manual_field_source_or_timestamp():
    case = valid_postflight()
    case["editorial_states"][0]["field_sources"]["name"] = "pipeline"
    assert "existing_manual_field_lineage_changed" in verify(case)


def test_staging_scope_preserves_unselected_processing_and_discards():
    baseline = [
        {"id": "stage-processing", "institution_id": INST_A, "url": URL_A, "status": "processing", "content_hash": "a" * 64, "effective_url": URL_A, "canonical_url": URL_A, "last_harvested_at": None},
        {"id": "stage-discarded", "institution_id": INST_A, "url": URL_B, "status": "discarded", "content_hash": "b" * 64, "effective_url": URL_B, "canonical_url": URL_B, "last_harvested_at": None},
    ]
    manifest = {"discovery_rows": []}
    assert validate_staging_scope(baseline, deepcopy(baseline), manifest) == []
    changed = deepcopy(baseline)
    changed[0]["status"] = "discovered"
    assert "staging_outside_allowed_transition_changed" in validate_staging_scope(baseline, changed, manifest)


def test_staging_scope_requires_every_new_row_to_be_manifested():
    baseline = []
    current = [{"id": "unlisted", "institution_id": INST_A, "url": URL_A, "status": "discovered"}]
    assert "staging_row_outside_manifest" in validate_staging_scope(baseline, current, {"discovery_rows": []})


def _harvest_transition_case():
    refresh = {
        "id": STAGE_A,
        "institution_id": INST_A,
        "url": URL_A,
        "status": "processed",
        "content_hash": "a" * 64,
        "canonical_url": URL_A,
        "effective_url": URL_A,
        "last_harvested_at": "2026-12-02T00:00:00Z",
    }
    protected = [
        {
            "id": f"protected-{index}",
            "institution_id": INST_B,
            "url": f"https://source.example/protected/{index}",
            "status": "processing",
            "content_hash": f"{index:x}" * 64,
            "canonical_url": None,
            "effective_url": None,
            "last_harvested_at": None,
        }
        for index in range(1, 8)
    ]
    new_content = "b" * 64
    current_refresh = {**refresh, "status": "pending", "content_hash": new_content}
    discovery = {
        "institution_id": INST_A,
        "staging_id": STAGE_A,
        "url_sha256": url_sha256(URL_A),
        "initial_status": "processed",
        "content_sha256": "a" * 64,
        "kind": "refresh_existing",
        "course_id": COURSE_A,
    }
    entry = {
        "institution_id": INST_A,
        "staging_id": STAGE_A,
        "url_sha256": url_sha256(URL_A),
        "content_sha256": new_content,
        "kind": "refresh_existing",
        "course_id": COURSE_A,
    }
    return {
        "baseline": [refresh, *protected],
        "current": [current_refresh, *deepcopy(protected)],
        "protected": deepcopy(protected),
        "manifest": {
            "institutions": [{"institution_id": INST_A, "result": "complete"}],
            "discovery_rows": [discovery],
            "entries": [entry],
            "blocked_staging_rows": [],
        },
    }


def test_harvest_postflight_accepts_manifest_bound_processed_to_pending_refresh():
    case = _harvest_transition_case()
    assert validate_harvest_transition(
        case["baseline"], case["current"], case["manifest"], case["protected"]
    ) == []


def test_harvest_postflight_allows_unique_lineage_alias_refresh_but_protects_ignored_alias():
    selected_id = "20000000-0000-0000-0000-000000000011"
    ignored_id = "20000000-0000-0000-0000-000000000012"
    persisted_url = URL_A + "?utm_source=historical"
    selected = {
        "id": selected_id,
        "institution_id": INST_A,
        "url": persisted_url,
        "status": "processed",
        "content_hash": "a" * 64,
        "canonical_url": URL_A,
        "effective_url": URL_A,
        "last_harvested_at": "2026-12-02T00:00:00Z",
    }
    ignored = {
        **selected,
        "id": ignored_id,
        "url": URL_A,
    }
    refreshed = {**selected, "status": "pending", "content_hash": "b" * 64}
    discovery = {
        "institution_id": INST_A,
        "staging_id": selected_id,
        "url_sha256": url_sha256(persisted_url),
        "initial_status": "processed",
        "content_sha256": "a" * 64,
        "kind": "refresh_existing",
        "course_id": COURSE_A,
    }
    entry = {
        "institution_id": INST_A,
        "staging_id": selected_id,
        "url_sha256": url_sha256(persisted_url),
        "content_sha256": "b" * 64,
        "kind": "refresh_existing",
        "course_id": COURSE_A,
    }
    manifest = {
        "institutions": [{"institution_id": INST_A, "result": "complete"}],
        "discovery_rows": [discovery],
        "entries": [entry],
        "blocked_staging_rows": [],
        "resolved_staging_aliases": [{
            "institution_id": INST_A,
            "url_sha256": url_sha256(URL_A),
            "selected_staging_id": selected_id,
            "ignored_staging_ids": [ignored_id],
            "basis": "unique_complete_downstream_lineage",
            "cleansed_id": CLEAN_A,
            "enriched_id": ENRICH_A,
            "course_id": COURSE_A,
        }],
    }

    assert validate_harvest_transition(
        [selected, ignored], [refreshed, deepcopy(ignored)], manifest, [ignored]
    ) == []

    changed_ignored = {**ignored, "status": "discovered"}
    assert "protected_staging_binding_changed" in validate_harvest_transition(
        [selected, ignored], [refreshed, changed_ignored], manifest, [ignored]
    )


def test_harvest_postflight_rejects_processed_to_pending_without_manifest_entry():
    case = _harvest_transition_case()
    case["manifest"]["entries"] = []
    assert "pending_staging_row_without_manifest_entry" in validate_harvest_transition(
        case["baseline"], case["current"], case["manifest"], case["protected"]
    )


def test_harvest_postflight_rejects_content_hash_drift_from_manifest():
    case = _harvest_transition_case()
    case["current"][0]["content_hash"] = "c" * 64
    assert "pending_staging_manifest_entry_mismatch" in validate_harvest_transition(
        case["baseline"], case["current"], case["manifest"], case["protected"]
    )


def test_harvest_postflight_allows_unchanged_protected_rows_from_prior_unselected_pass():
    case = _harvest_transition_case()
    case["manifest"]["resolved_staging_aliases"] = []
    assert validate_harvest_transition(
        case["baseline"], case["current"], case["manifest"], case["protected"]
    ) == []


def test_harvest_postflight_requires_every_current_blocker_in_protected_baseline():
    case = _harvest_transition_case()
    case["manifest"].update({
        "resolved_staging_aliases": [],
        "blocked_staging_rows": [{"staging_id": "90000000-0000-0000-0000-000000000099"}],
    })
    assert "protected_staging_manifest_binding_missing" in validate_harvest_transition(
        case["baseline"], case["current"], case["manifest"], case["protected"]
    )


@pytest.mark.parametrize("field", ["url", "canonical_url", "effective_url"])
def test_harvest_postflight_rejects_processed_refresh_identity_drift(field):
    case = _harvest_transition_case()
    case["current"][0][field] = "https://source.example/changed-identity"
    errors = validate_harvest_transition(
        case["baseline"], case["current"], case["manifest"], case["protected"]
    )
    assert "processed_refresh_identity_changed" in errors


def test_harvest_postflight_rejects_unmanifested_alias_of_protected_staging_identity():
    case = _harvest_transition_case()
    protected = case["protected"][0]
    alias = {
        "id": "unmanifested-protected-alias",
        "institution_id": protected["institution_id"],
        "url": protected["url"] + "/",
        "status": "discovered",
        "content_hash": None,
        "canonical_url": protected["canonical_url"],
        "effective_url": protected["effective_url"],
        "last_harvested_at": None,
    }
    case["current"].append(deepcopy(alias))
    case["manifest"]["discovery_rows"].append({
        "institution_id": alias["institution_id"],
        "staging_id": alias["id"],
        "url_sha256": url_sha256(alias["url"]),
        "initial_status": "discovered",
        "kind": "new_discovery",
        "course_id": None,
    })
    case["manifest"]["institutions"].append({
        "institution_id": alias["institution_id"], "result": "partial"
    })
    assert "protected_staging_alias_binding_changed" in validate_harvest_transition(
        case["baseline"], case["current"], case["manifest"], case["protected"]
    )


def test_harvest_postflight_rejects_invalid_prior_url_without_traceback():
    case = _harvest_transition_case()
    case["baseline"][0]["url"] = "file:///etc/passwd"
    errors = validate_harvest_transition(
        case["baseline"], case["current"], case["manifest"], case["protected"]
    )
    assert "harvest_discovery_prior_binding_mismatch" in errors


@pytest.mark.parametrize("field", ["status", "url", "canonical_url", "effective_url", "content_hash", "last_harvested_at"])
def test_harvest_postflight_rejects_changes_to_protected_rows(field):
    case = _harvest_transition_case()
    case["current"][1][field] = "changed"
    assert "protected_staging_binding_changed" in validate_harvest_transition(
        case["baseline"], case["current"], case["manifest"], case["protected"]
    )


def test_protected_postflight_compares_exact_seven_rows_without_queue_probe():
    case = _harvest_transition_case()
    assert validate_protected_staging_bindings(case["protected"], case["current"]) == []
    changed = deepcopy(case["current"])
    changed[-1]["institution_id"] = INST_A
    assert "protected_staging_binding_changed" in validate_protected_staging_bindings(
        case["protected"], changed
    )


def test_harvest_postflight_rejects_unmanifested_new_staging_row():
    case = _harvest_transition_case()
    case["current"].append({
        "id": "unmanifested-new", "institution_id": INST_A, "url": URL_B,
        "status": "pending", "content_hash": "d" * 64,
    })
    assert "harvest_new_row_outside_manifest" in validate_harvest_transition(
        case["baseline"], case["current"], case["manifest"], case["protected"]
    )


def test_real_source_coverage_uses_the_natural_selected_set_not_a_fixed_cohort_size():
    results = [
        {"institution_id": identity, "result": "complete", "http_requests": 1, "unique_urls": 1}
        for identity in sorted(NATURAL_SELECTED_IDS)
    ]
    assert validate_real_source_coverage(results, NATURAL_SELECTED_IDS) == []


@pytest.mark.parametrize("boundary", ["synthetic_loopback", "synthetic_fixture", "stored_response_replay"])
def test_synthetic_source_manifest_cannot_claim_real_site_coverage(boundary):
    results = [
        {"institution_id": identity, "result": "complete", "http_requests": 1, "unique_urls": 1}
        for identity in sorted(NATURAL_SELECTED_IDS)
    ]
    errors = validate_real_source_coverage(results, NATURAL_SELECTED_IDS)
    assert errors == []
    assert source_coverage_evidence(
        boundary, errors, real_egress_enabled=False
    ) == ("PASS", "NOT_PROVEN")


def test_real_source_coverage_requires_guarded_egress_context_and_clean_source_results():
    results = [
        {"institution_id": identity, "result": "complete", "http_requests": 1, "unique_urls": 1}
        for identity in sorted(NATURAL_SELECTED_IDS)
    ]
    errors = validate_real_source_coverage(results, NATURAL_SELECTED_IDS)
    assert source_coverage_evidence(
        "real_external", errors, real_egress_enabled=False
    ) == ("PASS", "NOT_PROVEN")
    assert source_coverage_evidence(
        "real_external", errors, real_egress_enabled=True
    ) == ("PASS", "PASS")
    assert source_coverage_evidence(
        "real_external", ["source_did_not_complete"], real_egress_enabled=True
    ) == ("NOT_PROVEN", "NOT_PROVEN")


@pytest.mark.parametrize(
    ("result", "http_requests", "unique_urls", "expected_error"),
    [
        ("no_op", 1, 0, "source_real_url_progress_missing"),
        ("no_op", 0, 1, "source_real_http_progress_missing"),
        ("complete", 1, 0, "source_real_url_progress_missing"),
        ("complete", 0, 1, "source_real_http_progress_missing"),
    ],
)
def test_successful_source_progress_requires_positive_http_and_url_counts(
    result, http_requests, unique_urls, expected_error
):
    outcomes = [{
        "institution_id": next(iter(NATURAL_SELECTED_IDS)),
        "result": result,
        "http_requests": http_requests,
        "unique_urls": unique_urls,
    }]

    assert expected_error in validate_successful_source_progress(outcomes)


def test_successful_source_progress_does_not_reclassify_blocked_source_as_success():
    assert validate_successful_source_progress([{
        "institution_id": next(iter(NATURAL_SELECTED_IDS)),
        "result": "blocked",
        "http_requests": 0,
        "unique_urls": 0,
    }]) == []


@pytest.mark.parametrize("outcome", ["deferred", "blocked", "partial"])
def test_real_source_coverage_does_not_count_noncomplete_sources(outcome):
    results = [
        {"institution_id": identity, "result": "complete", "http_requests": 1, "unique_urls": 1}
        for identity in sorted(SCHEDULE_SOURCE_IDS)
    ]
    results[2]["result"] = outcome
    assert "source_did_not_complete" in validate_real_source_coverage(results, SCHEDULE_SOURCE_IDS)


def test_real_source_coverage_rejects_noop_even_if_other_sources_pass():
    results = [
        {"institution_id": identity, "result": "complete", "http_requests": 1, "unique_urls": 1}
        for identity in sorted(SCHEDULE_SOURCE_IDS)
    ]
    results[1].update({"result": "no_op", "http_requests": 0, "unique_urls": 0})
    errors = validate_real_source_coverage(results, SCHEDULE_SOURCE_IDS)
    assert "source_noop_unjustified" in errors
    assert "source_real_http_progress_missing" in errors
    assert "source_real_url_progress_missing" in errors


def test_real_source_coverage_requires_fetch_progress_even_with_a_valid_noop_reason():
    results = [
        {"institution_id": identity, "result": "complete", "http_requests": 1, "unique_urls": 1}
        for identity in sorted(NATURAL_SELECTED_IDS)
    ]
    results[0].update({
        "result": "no_op",
        "result_reason": "successful_refresh_content_unchanged",
        "http_requests": 0,
        "unique_urls": 0,
    })
    errors = validate_real_source_coverage(results, NATURAL_SELECTED_IDS)
    assert "source_did_not_complete" not in errors
    assert "source_real_http_progress_missing" in errors
    assert "source_real_url_progress_missing" in errors


@pytest.mark.parametrize(
    "reason",
    ["successful_fetch_no_new_course_rows", "successful_refresh_content_unchanged"],
)
def test_real_source_coverage_accepts_only_fetch_backed_justified_noop(reason):
    results = [
        {"institution_id": identity, "result": "complete", "http_requests": 1, "unique_urls": 1}
        for identity in sorted(NATURAL_SELECTED_IDS)
    ]
    results[0].update(
        {"result": "no_op", "result_reason": reason, "http_requests": 1, "unique_urls": 1}
    )
    assert validate_real_source_coverage(results, NATURAL_SELECTED_IDS) == []


@pytest.mark.parametrize(
    "reason",
    [None, "no_successful_discovery_evidence", "protected_or_ambiguous_rows_skipped"],
)
def test_real_source_coverage_rejects_noop_without_successful_refresh_evidence(reason):
    results = [
        {"institution_id": identity, "result": "complete", "http_requests": 1, "unique_urls": 1}
        for identity in sorted(NATURAL_SELECTED_IDS)
    ]
    results[0].update(
        {"result": "no_op", "result_reason": reason, "http_requests": 1, "unique_urls": 1}
    )
    assert "source_noop_unjustified" in validate_real_source_coverage(
        results, NATURAL_SELECTED_IDS
    )


def test_real_source_coverage_can_pin_historical_fixture_count_separately():
    results = [
        {"institution_id": identity, "result": "complete", "http_requests": 1, "unique_urls": 1}
        for identity in sorted(NATURAL_SELECTED_IDS)
    ]
    assert "selected_source_count_mismatch" in validate_real_source_coverage(
        results, NATURAL_SELECTED_IDS, expected_source_count=5
    )


def test_real_source_coverage_enforces_source_request_limits():
    results = [
        {"institution_id": identity, "result": "complete", "http_requests": 1, "unique_urls": 1}
        for identity in sorted(SCHEDULE_SOURCE_IDS)
    ]
    results[0].update({"http_requests": 21, "unique_urls": 11})
    errors = validate_real_source_coverage(results, SCHEDULE_SOURCE_IDS)
    assert "source_http_budget_exceeded" in errors
    assert "source_url_budget_exceeded" in errors


def test_real_source_coverage_rejects_missing_and_duplicate_source_outcomes():
    results = [
        {"institution_id": identity, "result": "complete", "http_requests": 1, "unique_urls": 1}
        for identity in sorted(SCHEDULE_SOURCE_IDS)
    ]
    missing = validate_real_source_coverage(results[:-1], SCHEDULE_SOURCE_IDS)
    assert "source_result_set_mismatch" in missing
    duplicated = [*results, deepcopy(results[0])]
    assert "source_result_identity_duplicate" in validate_real_source_coverage(duplicated, SCHEDULE_SOURCE_IDS)


@pytest.mark.parametrize('drift',[None,'raw_hash','old_clean','old_enriched','missing_reason'])
def test_terminal_refresh_rejection_preserves_old_downstream_and_requires_reason(drift):
    case=valid_postflight()
    case['staging_rows'][0].update(status='discarded',metadata={'discard_reason':'obsolete_date'})
    case['enriched_rows'][0]['status']='pending'
    case['baseline_cleansed']=deepcopy(case['cleansed_rows'][:1])
    case['baseline_enriched']=deepcopy(case['enriched_rows'][:1])
    if drift=='raw_hash':case['staging_rows'][0]['content_hash']='e'*64
    elif drift=='old_clean':case['cleansed_rows'][0]['url']=URL_B
    elif drift=='old_enriched':case['enriched_rows'][0]['status']='synced'
    elif drift=='missing_reason':case['staging_rows'][0]['metadata']={}
    errors=verify(case)
    if drift is None:assert errors==[]
    else:assert errors


@pytest.mark.parametrize('drift',[None,'state','hash','owner','reason','partial'])
def test_replay_blocker_acceptance_preserves_blocked_label_and_checks_baseline(drift):
    from fg2_291_lineage import verified_replay_terminal_blockers
    raw={'id':STAGE_A,'institution_id':INST_A,'url':URL_A,'status':'discarded','content_hash':'a'*64,'metadata':{'discard_reason':'expired_start_date'}}
    m={'entries':[],'institutions':[{'institution_id':INST_A,'result':'blocked'}],
       'blocked_staging_rows':[{'staging_id':STAGE_A,'institution_id':INST_A,'status':'discarded','reason':'historical_staging_state_protected','content_sha256':'a'*64,'url_sha256':url_sha256(URL_A)}]}
    if drift=='state':raw['status']='processing'
    elif drift=='hash':raw['content_hash']='b'*64
    elif drift=='owner':raw['institution_id']=INST_B
    elif drift=='reason':raw['metadata']={}
    elif drift=='partial':m['institutions'][0]['result']='partial'
    assert verified_replay_terminal_blockers(m,{'staging':[raw]}) == (drift is None)
    assert m['institutions'][0]['result'] in {'blocked','partial'}
    assert not is_justified_empty_manifest(m)


def test_admin_snapshot_binding_accepts_only_exact_local_synthetic_identity(monkeypatch):
    import hashlib
    monkeypatch.setenv("SUPABASE_URL", "http://postgrest:3000")
    monkeypatch.setenv("FG2_FIXTURE_JWT_SECRET", "fixture")
    monkeypatch.setenv("FG2_FIXTURE_PUBLISHABLE_API_KEY", "fixture")
    monkeypatch.setenv("FG2_FIXTURE_SECRET_API_KEY", "fixture")
    from verify_fg2_291_admin import is_local_postgrest_target, manifest_matches_snapshot
    assert is_local_postgrest_target("http://postgrest:3000")
    assert is_local_postgrest_target("http://postgrest:3000/")
    for target in (
        "https://project.supabase.co",
        "http://postgrest:3001",
        "http://user:password@postgrest:3000",
        "http://postgrest:3000/rest/v1",
        "http://postgrest:3000/?redirect=https://project.supabase.co",
        "http://postgrest:3000/#remote",
    ):
        assert not is_local_postgrest_target(target)
    base, tree, diff = "a" * 40, "b" * 40, "c" * 64
    synthetic = hashlib.sha256(("local-simulated-schedule\0" + "\0".join((base, tree, diff))).encode()).hexdigest()[:40]
    env = {"FG2_REAL_DB_TARGET": "snapshot_seeded_pg17_postgrest", "FG2_REAL_EGRESS_BASE_SHA": base, "FG2_REAL_CANDIDATE_TREE": tree, "FG2_REAL_DIFF_SHA256": diff, "GITHUB_SHA": synthetic}
    assert manifest_matches_snapshot(base, base, {})
    assert manifest_matches_snapshot(base, synthetic, env)
    for key, value in [("FG2_REAL_DB_TARGET", "pro"), ("FG2_REAL_EGRESS_BASE_SHA", "d" * 40), ("FG2_REAL_CANDIDATE_TREE", "d" * 40), ("FG2_REAL_DIFF_SHA256", "d" * 64), ("GITHUB_SHA", "d" * 40)]:
        assert not manifest_matches_snapshot(base, synthetic, {**env, key: value})
    assert not manifest_matches_snapshot(base, "d" * 40, env)
