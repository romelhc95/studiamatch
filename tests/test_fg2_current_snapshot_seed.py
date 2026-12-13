from pathlib import Path
import hashlib
import sys
import json
from datetime import datetime, timedelta, timezone

import pytest

sys.path.insert(0, str(Path(__file__).parent / "fg2_full_pipeline_pg17"))
import capture_current_rotation_state as rotation_capture
import run_entrypoint as fg2_entrypoint
from capture_current_rotation_state import selector_exclusions
from seed_utec_snapshot import _insert, _schema_sql
import seed_current_snapshot as current_snapshot_seed


def test_snapshot_sql_accepts_real_postgres_identifier_with_digits():
    statement = _insert("courses", {"id": "00000000-0000-0000-0000-000000000001", "last_404_at": None})
    assert "last_404_at" in statement
    schema = _schema_sql("courses", {"last_404_at": None}, prepare=False)
    assert any("last_404_at" in line for line in schema)


@pytest.mark.parametrize(
    "table,row",
    [
        ("courses;drop_table", {"id": "x"}),
        ("courses", {"id);drop_table": "x"}),
        ("a" * 64, {"id": "x"}),
    ],
)
def test_snapshot_sql_rejects_non_identifier_schema_names(table, row):
    with pytest.raises(SystemExit, match="unsafe_schema_identifier"):
        _insert(table, row)


def test_rotation_capture_partitions_every_unselected_source_with_a_reason():
    now = datetime(2026, 12, 4, 8, 0, tzinfo=timezone.utc)

    def institution(index: int, slug: str, profile: dict, **overrides) -> dict:
        return {
            "id": f"10000000-0000-0000-0000-{index:012d}",
            "name": slug,
            "slug": slug,
            "website_url": f"https://{slug}.example/",
            "last_harvest_at": None,
            "staging_row_count": 0,
            "profile": {"institution_id": f"10000000-0000-0000-0000-{index:012d}", **profile},
            **overrides,
        }

    def eligible_profile(**overrides) -> dict:
        return {
            "profile_status": "active",
            "discovery_enabled": True,
            "pipeline_enabled": True,
            "production_enabled": False,
            "circuit_open": False,
            "site_type": "traditional_ssr",
            "discovery_mode": "hardcoded_urls",
            "seed_urls": ["https://eligible.example/program"],
            "requires_stealth": False,
            "requires_cloudflare_bypass": False,
            "exclusion_patterns": [],
            **overrides,
        }

    rows = [
        institution(1, "selected", eligible_profile()),
        institution(2, "disabled", eligible_profile(discovery_enabled=False)),
        institution(3, "inactive", eligible_profile(profile_status="pending_review")),
        institution(
            4,
            "circuit",
            eligible_profile(circuit_open=True, circuit_opened_at=(now - timedelta(hours=2)).isoformat()),
        ),
        institution(
            5,
            "freshness",
            eligible_profile(),
            last_harvest_at=(now - timedelta(hours=2)).isoformat(),
            staging_row_count=51,
        ),
        institution(6, "invalid-profile", eligible_profile(seed_urls=[])),
        institution(
            7,
            "eligible-over-limit",
            eligible_profile(seed_urls=["https://eligible-over-limit.example/program"]),
        ),
    ]

    exclusions = selector_exclusions(
        rows,
        {rows[0]["id"]},
        now,
    )

    assert {row["slug"]: row["reason"] for row in exclusions} == {
        "disabled": "discovery_disabled",
        "inactive": "profile_status_not_active",
        "circuit": "circuit_open",
        "freshness": "freshness_guard_recent_harvest_gt_50_rows",
        "invalid-profile": "no_seed_urls",
        "eligible-over-limit": "eligible_but_outside_limit",
    }
    assert len({row["institution_id"] for row in exclusions}) == len(exclusions) == 6
    assert len(exclusions) + 1 == len(rows)


def test_rotation_capture_fails_closed_for_an_unexplainable_freshness_timestamp():
    now = datetime(2026, 12, 4, 8, 0, tzinfo=timezone.utc)
    row = {
        "id": "10000000-0000-0000-0000-000000000001",
        "name": "broken",
        "slug": "broken",
        "website_url": "https://broken.example/",
        "last_harvest_at": "not-a-timestamp",
        "staging_row_count": 0,
        "profile": {
            "institution_id": "10000000-0000-0000-0000-000000000001",
            "profile_status": "active",
            "discovery_enabled": True,
            "pipeline_enabled": True,
            "circuit_open": False,
            "site_type": "traditional_ssr",
            "discovery_mode": "hardcoded_urls",
            "seed_urls": [],
        },
    }
    with pytest.raises(SystemExit, match="excluded_source_freshness_timestamp_invalid"):
        selector_exclusions([row], set(), now)


def test_rotation_capture_fails_closed_for_an_unmapped_profile_rejection(monkeypatch):
    now = datetime(2026, 12, 4, 8, 0, tzinfo=timezone.utc)
    row = {
        "id": "10000000-0000-0000-0000-000000000001",
        "name": "source",
        "slug": "source",
        "website_url": "https://source.example/",
        "last_harvest_at": None,
        "staging_row_count": 0,
        "profile": {
            "institution_id": "10000000-0000-0000-0000-000000000001",
            "profile_status": "active",
            "discovery_enabled": True,
            "pipeline_enabled": True,
            "site_type": "traditional_ssr",
            "discovery_mode": "hardcoded_urls",
            "seed_urls": ["https://source.example/program"],
        },
    }

    def reject_with_new_reason(*args, **kwargs):
        raise rotation_capture.InvalidControlledRun("new profile rejection not yet classified")

    monkeypatch.setattr(rotation_capture, "validate_controlled_profile", reject_with_new_reason)
    with pytest.raises(SystemExit, match="unmapped_controlled_profile_rejection"):
        selector_exclusions([row], set(), now)


FIXTURE_TIMESTAMP = "2000-01-01T00:00:00+00:00"
PROFILE_METADATA_COLUMNS = {
    "created_at": {
        "data_type": "timestamp with time zone",
        "is_nullable": "YES",
        "column_default": "now()",
    },
    "updated_at": {
        "data_type": "timestamp with time zone",
        "is_nullable": "YES",
        "column_default": "now()",
    },
    "notes": {
        "data_type": "text",
        "is_nullable": "YES",
        "column_default": None,
    },
    "diagnostic_status": {
        "data_type": "text",
        "is_nullable": "NO",
        "column_default": "'not_requested'::text",
    },
    "diagnostic_observed": {
        "data_type": "jsonb",
        "is_nullable": "NO",
        "column_default": "'{}'::jsonb",
    },
    "diagnostic_suggested": {
        "data_type": "jsonb",
        "is_nullable": "NO",
        "column_default": "'{}'::jsonb",
    },
    "diagnostic_provenance": {
        "data_type": "jsonb",
        "is_nullable": "NO",
        "column_default": "'{}'::jsonb",
    },
}


def _snapshot_profile(seed_urls=None):
    return {
        "id": "10000000-0000-0000-0000-000000000001",
        "institution_id": "10000000-0000-0000-0000-000000000001",
        "profile_status": "active",
        "discovery_enabled": True,
        "pipeline_enabled": True,
        "production_enabled": False,
        "site_type": "traditional_ssr",
        "discovery_mode": "hardcoded_urls",
        "seed_urls": seed_urls or ["https://example.edu/programs/data-analytics"],
        "exclusion_patterns": ["/not-courses/"],
        "requires_stealth": False,
        "requires_cloudflare_bypass": False,
    }


def _profile_schema(profile, metadata=None):
    schema = {
        column: {
            "data_type": "jsonb" if column in {"seed_urls", "exclusion_patterns"} else "text",
            "is_nullable": "YES",
            "column_default": None,
        }
        for column in profile
    }
    schema.update(PROFILE_METADATA_COLUMNS if metadata is None else metadata)
    return schema


def test_current_snapshot_profile_fixture_marks_captured_and_fixture_fields_explicitly():
    profile = _snapshot_profile()
    original = {key: value.copy() if isinstance(value, list) else value for key, value in profile.items()}

    fixture, provenance = current_snapshot_seed.build_profile_fixture(
        profile,
        _profile_schema(profile),
    )

    assert profile == original
    assert fixture["created_at"] == FIXTURE_TIMESTAMP
    assert fixture["updated_at"] == FIXTURE_TIMESTAMP
    assert fixture["notes"] is None
    assert fixture["diagnostic_status"] == "not_requested"
    assert fixture["diagnostic_observed"] == {}
    assert fixture["diagnostic_suggested"] == {}
    assert fixture["diagnostic_provenance"] == {}
    assert provenance["captured_snapshot_fields"] == sorted(profile)
    assert provenance["fixture_added_fields"] == sorted(PROFILE_METADATA_COLUMNS)
    assert set(fixture) == set(profile) | set(PROFILE_METADATA_COLUMNS)


def test_current_snapshot_fixture_timestamps_are_deterministic_not_database_now():
    profile = _snapshot_profile()
    schema = _profile_schema(profile)

    first, _ = current_snapshot_seed.build_profile_fixture(profile, schema)
    second, _ = current_snapshot_seed.build_profile_fixture(profile, schema)

    assert first["created_at"] == second["created_at"] == FIXTURE_TIMESTAMP
    assert first["updated_at"] == second["updated_at"] == FIXTURE_TIMESTAMP


def test_current_snapshot_fixture_preserves_captured_seed_urls_without_substitution():
    original_urls = ["https://example.edu/programs/data-analytics"]
    changed_urls = ["https://example.edu/programs/data-analytics", "https://example.edu/programs/biostatistics"]
    profile = _snapshot_profile(seed_urls=original_urls)
    schema = _profile_schema(profile)

    fixture, provenance = current_snapshot_seed.build_profile_fixture(profile, schema)
    changed_fixture, changed_provenance = current_snapshot_seed.build_profile_fixture(
        _snapshot_profile(seed_urls=changed_urls),
        _profile_schema(_snapshot_profile(seed_urls=changed_urls)),
    )

    assert fixture["seed_urls"] == original_urls
    assert changed_fixture["seed_urls"] == changed_urls
    assert "seed_urls" in provenance["captured_snapshot_fields"]
    assert "seed_urls" not in provenance["fixture_added_fields"]
    assert "seed_urls" in changed_provenance["captured_snapshot_fields"]


def test_current_snapshot_fixture_rejects_unclassified_schema_columns(capsys):
    profile = _snapshot_profile()
    schema = _profile_schema(profile)
    schema["new_runtime_gate"] = {
        "data_type": "boolean",
        "is_nullable": "NO",
        "column_default": "false",
    }

    with pytest.raises((ValueError, SystemExit)) as error:
        current_snapshot_seed.build_profile_fixture(profile, schema)
    message = str(error.value) + capsys.readouterr().err
    assert "unclassified" in message or "unknown" in message or "unsupported" in message


def test_current_snapshot_fixture_rejects_incomplete_schema_metadata(capsys):
    profile = _snapshot_profile()
    schema = _profile_schema(profile)
    del schema["diagnostic_provenance"]["column_default"]

    with pytest.raises((ValueError, SystemExit)) as error:
        current_snapshot_seed.build_profile_fixture(profile, schema)
    message = str(error.value) + capsys.readouterr().err
    assert any(term in message for term in ("incomplete", "unclassified", "metadata", "schema"))


def test_current_snapshot_fixture_rejects_partially_missing_approved_metadata_set(capsys):
    profile = _snapshot_profile()
    metadata = {
        column: descriptor
        for column, descriptor in PROFILE_METADATA_COLUMNS.items()
        if column != "diagnostic_suggested"
    }

    with pytest.raises((ValueError, SystemExit)) as error:
        current_snapshot_seed.build_profile_fixture(profile, _profile_schema(profile, metadata))
    message = str(error.value) + capsys.readouterr().err
    assert any(term in message for term in ("partial", "missing", "metadata", "schema"))


def test_real_schedule_preflight_reselects_after_local_repair_before_freeze():
    runner = Path(__file__).parent / "fg2_full_pipeline_pg17" / "run_current_snapshot_selector.sh"
    text = runner.read_text(encoding="utf-8")
    repair = text.index('if [[ "${FG2_LOCAL_PROCESSING_REPAIR:-0}" == \'1\' ]]')
    reselect = text.index("selector_after_repair=", repair)
    readiness = text.index("trial_readiness_snapshot=''", reselect)
    freeze = text.index("freeze_real_service_effects.py", readiness)

    assert repair < reselect < readiness < freeze
    assert 'cmp -s "$selector_before_repair" "$selector_after_repair"' in text
    assert "POST_REPAIR_SELECTOR_SHA_INVALID" in text


def test_runtime_selection_guard_rejects_drift_before_sender():
    from run_entrypoint import assert_current_selection
    plan = {'selected': [{'institution_id': 'a', 'profile_sha256': 'p', 'seed_sha256': 's', 'seed_urls': ['https://allowed.example/course']}]}
    row = {'id': 'a', '_controlled_profile_sha256': 'p', '_controlled_seed_sha256': 's', '_controlled_seed_urls': ['https://allowed.example/course']}
    assert_current_selection(plan, [row], {'allowed.example'})
    for change in ({'id': 'b'}, {'_controlled_profile_sha256': 'changed'}, {'_controlled_seed_sha256': 'changed'}, {'_controlled_seed_urls': ['https://foreign.example/course']}):
        with pytest.raises(SystemExit, match='natural_selection_drift'):
            assert_current_selection(plan, [{**row, **change}], {'allowed.example'})
    with pytest.raises(SystemExit, match='natural_selection_drift'):
        assert_current_selection(plan, [row, {**row, 'id': 'extra'}], {'allowed.example'})
    with pytest.raises(SystemExit, match='host_not_authorized'):
        assert_current_selection(plan, [row], {'different.example'})


def test_explicit_fixture_selector_clock_is_bound_to_the_capture(tmp_path, monkeypatch):
    as_of = "2026-12-13T11:08:48.760243+00:00"
    selector_path = tmp_path / "selector.json"
    selector_path.write_text(
        json.dumps({
            "fixture_clock": {
                "mode": "fixture_three_day_window_after_previous_selected_harvest",
                "as_of": as_of,
            },
            "selected": [],
        }),
        encoding="utf-8",
    )
    monkeypatch.setenv("FG2_FIXTURE_SELECTOR_CLOCK_MODE", "explicit_as_of")
    monkeypatch.setenv("FG2_OFFLINE_FULL_REHEARSAL", "1")
    monkeypatch.setenv("FG2_LOCAL_FIXTURE_PROFILE_ONLY", "1")
    monkeypatch.setenv("FG2_REAL_SERVICE_REHEARSAL", "0")
    monkeypatch.setenv("FG2_REAL_EGRESS_MODE", "0")
    monkeypatch.setenv("FG2_OFFLINE_REQUIRE_RETAINED_CAPTURE_REPLAY", "1")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setenv("FG2_FIXTURE_EXPECTED_SELECTOR", str(selector_path))
    monkeypatch.setenv("FG2_FIXTURE_SELECTOR_AS_OF", as_of)

    observed, plan = fg2_entrypoint.explicit_fixture_selector_context()
    assert observed == datetime.fromisoformat(as_of)
    assert plan["fixture_clock"]["as_of"] == as_of

    monkeypatch.setenv("FG2_FIXTURE_SELECTOR_AS_OF", "2026-12-13T11:08:49+00:00")
    with pytest.raises(SystemExit, match="fixture_selector_clock_binding_mismatch"):
        fg2_entrypoint.explicit_fixture_selector_context()

    monkeypatch.setenv("FG2_FIXTURE_SELECTOR_AS_OF", as_of)
    monkeypatch.setenv("FG2_OFFLINE_FULL_REHEARSAL", "0")
    with pytest.raises(SystemExit, match="fixture_clock_not_offline_scoped"):
        fg2_entrypoint.explicit_fixture_selector_context()


def test_next_fixture_window_advances_from_exact_prior_selector_and_checkpoint(tmp_path, monkeypatch):
    wall = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
    owner = "10000000-0000-0000-0000-000000000001"
    prior_as_of = (wall + timedelta(days=3)).isoformat()
    prior_selector = {
        "selector_profile_snapshot_at": prior_as_of,
        "fixture_clock": {"mode": "fixture_three_day_window_after_previous_selected_harvest"},
        "selected": [{"institution_id": owner}],
    }
    selector_path = tmp_path / "prior-selector.json"
    selector_raw = (json.dumps(prior_selector, sort_keys=True, separators=(",", ":")) + "\n").encode()
    selector_path.write_bytes(selector_raw)
    checkpoint = {
        "window": "second",
        "window_status": "INCOMPLETE",
        "strict_admin_result": "FAIL",
        "noncoverage_admin_invariants": "PASS",
        "incomplete_reason_class": "contractual_url_budget_defer",
        "selected_source_ids": [owner],
        "deferred_source_ids": [owner],
        "selector_sha256": hashlib.sha256(selector_raw).hexdigest(),
    }
    checkpoint_path = tmp_path / "prior-checkpoint.json"
    checkpoint_path.write_text(json.dumps(checkpoint), encoding="utf-8")
    monkeypatch.setenv("FG2_FIXTURE_ADVANCE_AFTER_BUDGET_DEFER", "1")
    monkeypatch.setenv("FG2_LOCAL_FIXTURE_PROFILE_ONLY", "1")
    monkeypatch.setenv("FG2_OFFLINE_FULL_REHEARSAL", "1")
    monkeypatch.setenv("FG2_REAL_SERVICE_REHEARSAL", "0")
    monkeypatch.setenv("FG2_FIXTURE_EXPECTED_PRIOR_WINDOW", "second")
    monkeypatch.setenv("FG2_FIXTURE_PRIOR_WINDOW_CHECKPOINT", str(checkpoint_path))
    monkeypatch.setenv("FG2_FIXTURE_PRIOR_WINDOW_SELECTOR", str(selector_path))
    row = {"id": owner, "last_harvest_at": wall.isoformat()}

    as_of, metadata, returned_checkpoint = rotation_capture.fixture_selector_clock([row], wall)

    assert as_of == wall + timedelta(days=6)
    assert metadata["prior_window"] == "second"
    assert metadata["prior_window_selector_sha256"] == hashlib.sha256(selector_raw).hexdigest()
    assert metadata["prior_window_selector_as_of"] == prior_as_of
    assert returned_checkpoint == checkpoint

    checkpoint["selector_sha256"] = "a" * 64
    checkpoint_path.write_text(json.dumps(checkpoint), encoding="utf-8")
    with pytest.raises(SystemExit, match="fixture_prior_window_not_budget_incomplete"):
        rotation_capture.fixture_selector_clock([row], wall)


def test_explicit_fixture_selector_rejects_natural_selection_drift():
    plan = {
        "selected": [{
            "institution_id": "10000000-0000-0000-0000-000000000001",
            "slug": "fixture-school",
            "profile_sha256": "profile-sha",
            "seed_sha256": "seed-sha",
            "seed_urls": ["https://fixture-school.example/sitemap.xml"],
        }]
    }
    row = {
        "id": plan["selected"][0]["institution_id"],
        "slug": "fixture-school",
        "_controlled_profile_sha256": "profile-sha",
        "_controlled_seed_sha256": "seed-sha",
        "_controlled_seed_urls": ["https://fixture-school.example/sitemap.xml"],
    }
    fg2_entrypoint.assert_fixture_expected_selection(plan, [row])
    for change in (
        {"id": "10000000-0000-0000-0000-000000000002"},
        {"_controlled_profile_sha256": "changed-profile"},
        {"_controlled_seed_sha256": "changed-seed"},
        {"_controlled_seed_urls": ["https://foreign.example/sitemap.xml"]},
    ):
        with pytest.raises(SystemExit, match="natural_selection_drift"):
            fg2_entrypoint.assert_fixture_expected_selection(plan, [{**row, **change}])


@pytest.mark.parametrize('kind,window', [('freshness', timedelta(days=3)), ('circuit', timedelta(hours=24))])
def test_selector_temporal_boundaries_use_explicit_observation(kind, window):
    as_of = datetime(2026, 12, 6, 20, tzinfo=timezone.utc)
    row = {'id': '10000000-0000-0000-0000-000000000001', 'name': 'a', 'slug': 'a', 'website_url': 'https://a.example/', 'staging_row_count': 51, 'profile': {}}
    row['profile'] = {'profile_status': 'active', 'discovery_enabled': True, 'pipeline_enabled': True, 'production_enabled': False, 'site_type': 'traditional_ssr', 'discovery_mode': 'hardcoded_urls', 'seed_urls': ['https://a.example/course'], 'requires_stealth': False, 'requires_cloudflare_bypass': False, 'exclusion_patterns': []}
    if kind == 'freshness':
        row['last_harvest_at'] = as_of.isoformat()
        expected = 'freshness_guard_recent_harvest_gt_50_rows'
    else:
        row['profile'].update(circuit_open=True, circuit_opened_at=as_of.isoformat())
        expected = 'circuit_open'
    assert rotation_capture.exclusion_reason(row, as_of + window - timedelta(seconds=1)) == expected
    assert rotation_capture.exclusion_reason(row, as_of + window) == 'eligible_but_outside_limit'
