from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).parent / "fg2_full_pipeline_pg17"))
import real_schedule_readiness as schedule_readiness
from real_schedule_readiness import (
    assess_real_schedule_readiness,
    build_schedule_variable_matrix,
    extract_workflow_env_entries,
    extract_workflow_job_conditions,
    extract_workflow_job_needs,
    extract_workflow_run_blocks,
    selector_snapshot_binding_matches,
)
from freeze_real_service_effects import (
    WEB_HOSTS as REAL_REHEARSAL_WEB_HOSTS,
    effect_phase_specs,
    freeze_worktree,
    selected_profile_host_map,
    selected_provider_workload_map,
    validate_selected_profile_hosts,
    verify_secure_bindings,
)


REPO_ROOT = Path(__file__).parents[1]


def test_effect_freeze_accepts_published_descendant_without_changing_snapshot_base(tmp_path, monkeypatch):
    import freeze_real_service_effects as effects
    def git(*args):
        return subprocess.check_output(["git", "-C", str(tmp_path), *args], text=True).strip()
    git("init", "-q")
    git("config", "user.email", "fixture@example.invalid")
    git("config", "user.name", "Fixture")
    path = tmp_path / "fixture.txt"
    path.write_text("base\n")
    git("add", ".")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD")
    monkeypatch.setattr(effects, "BASE_SHA", base)
    path.write_text("published\n")
    git("commit", "-qam", "published")
    path.write_text("candidate\n")
    original_index = git("write-tree")
    tree, patch_sha, count = freeze_worktree(tmp_path)
    assert count == 1
    assert git("show", f"{tree}:fixture.txt") == "candidate"
    assert patch_sha == hashlib.sha256(subprocess.check_output(
        ["git", "-C", str(tmp_path), "diff", "--binary", base, tree, "--"]
    )).hexdigest()
    assert git("write-tree") == original_index
    git("add", ".")
    with pytest.raises(SystemExit, match="staged_changes_present"):
        freeze_worktree(tmp_path)
    git("reset", "--hard", "-q")
    git("checkout", "--orphan", "unrelated")
    git("commit", "-qam", "unrelated")
    with pytest.raises(SystemExit, match="base_head_changed"):
        freeze_worktree(tmp_path)
WORKFLOW = REPO_ROOT / ".github/workflows/production_pipeline.yml"
ENTRYPOINT = REPO_ROOT / "tests/fg2_full_pipeline_pg17/run_entrypoint.py"
REAL_REHEARSAL = REPO_ROOT / "tests/fg2_full_pipeline_pg17/real_service_rehearsal.inc.sh"


def fixture(source_count=4, protected_slug=None, excluded=None):
    institutions = []
    selected = []
    staging = []
    for index in range(source_count):
        institution_id = f"10000000-0000-0000-0000-{index + 1:012d}"
        slug = f"source-{index + 1}"
        seed = f"https://{slug}.example.edu/programs/{index + 1}"
        institutions.append({
            "id": institution_id,
            "slug": slug,
            "profile": {"site_type": "traditional_ssr", "seed_urls": [seed]},
        })
        selected.append({"institution_id": institution_id, "slug": slug, "seed_urls": [seed]})
        if slug == protected_slug:
            staging.append({
                "id": f"20000000-0000-0000-0000-{index + 1:012d}",
                "institution_id": institution_id,
                "url": seed,
                "status": "processing",
            })
    return (
        {"institutions": institutions, "staging": staging},
        {"selected": selected, "exclusions": excluded or []},
    )


def test_real_egress_host_allowlist_covers_each_selected_profile_and_rejects_neighbors():
    snapshot = {
        "institutions": [{
            "id": "10000000-0000-0000-0000-000000000001",
            "slug": "newhorizons",
            "website_url": "https://www.newhorizons.edu.pe/",
            "profile": {
                "seed_urls": ["https://www.newhorizons.edu.pe/catalog/"],
                "allowed_resource_origins": [],
            },
        }]
    }
    selector = {"selected": [{
        "institution_id": "10000000-0000-0000-0000-000000000001",
        "slug": "newhorizons",
    }]}
    host_map = selected_profile_host_map(snapshot, selector)
    assert host_map == {"newhorizons": ["www.newhorizons.edu.pe"]}
    validate_selected_profile_hosts(host_map)
    assert "www.newhorizons.edu.pe" in REAL_REHEARSAL_WEB_HOSTS

    neighbor_snapshot = {
        "institutions": [{
            **snapshot["institutions"][0],
            "profile": {"seed_urls": ["https://unreviewed.newhorizons.edu.pe/catalog/"]},
        }]
    }
    neighbor_map = selected_profile_host_map(neighbor_snapshot, selector)
    try:
        validate_selected_profile_hosts(neighbor_map)
    except ValueError as exc:
        assert str(exc) == "selected_profile_host_not_approved:unreviewed.newhorizons.edu.pe"
    else:
        raise AssertionError("unreviewed subdomain was admitted by the exact host list")


def test_readiness_uses_the_actual_natural_prefix_not_a_historical_count():
    snapshot, selector = fixture(source_count=4)
    result = assess_real_schedule_readiness(snapshot, selector)
    assert result["safe_to_attempt"] is True
    assert result["complete_cohort"] is True
    assert result["selected_source_count"] == 4
    assert result["expected_source_count"] is None
    assert result["safe_actionable_source_count"] == 4
    assert all(row["disposition"] == "actionable" for row in result["sources"])


def test_explicit_expected_count_still_detects_selector_artifact_drift():
    snapshot, selector = fixture(source_count=4)
    result = assess_real_schedule_readiness(snapshot, selector, expected_source_count=5)
    assert result["safe_to_attempt"] is False
    assert "selected_source_count_mismatch" in result["reasons"]


def test_selector_binding_accepts_exact_status_only_local_trial_and_rejects_drift():
    from real_schedule_readiness import (
        LOCAL_TRIAL_REPAIR_IDS,
        LOCAL_TRIAL_REPAIR_SQL_SHA256,
        LOCAL_TRIAL_SOURCE_SNAPSHOT_SHA256,
    )

    trial_snapshot = {
        "main_sha": "c0bf60cb66cae83718c4e8463dae12e90d82cf56",
        "source_snapshot_sha256": LOCAL_TRIAL_SOURCE_SNAPSHOT_SHA256,
        "local_trial_status_repair": {
            "scope": "disposable_pg17_only",
            "sql_sha256": LOCAL_TRIAL_REPAIR_SQL_SHA256,
            "changed_columns": ["status"],
            "rows": sorted(LOCAL_TRIAL_REPAIR_IDS),
        },
    }
    selector = {
        "main_sha": trial_snapshot["main_sha"],
        "snapshot_sha256": LOCAL_TRIAL_SOURCE_SNAPSHOT_SHA256,
    }
    trial_file_sha = "b" * 64
    assert selector_snapshot_binding_matches(trial_snapshot, selector, trial_file_sha)
    assert not selector_snapshot_binding_matches(
        {**trial_snapshot, "source_snapshot_sha256": "a" * 64}, selector, trial_file_sha
    )
    assert not selector_snapshot_binding_matches(
        trial_snapshot, {**selector, "main_sha": "f" * 40}, trial_file_sha
    )
    assert not selector_snapshot_binding_matches(
        trial_snapshot,
        {**selector, "snapshot_sha256": "c" * 64},
        trial_file_sha,
    )
    invalid_marker = json.loads(json.dumps(trial_snapshot))
    invalid_marker["local_trial_status_repair"]["rows"] = None
    assert not selector_snapshot_binding_matches(invalid_marker, selector, trial_file_sha)
    invalid_marker["local_trial_status_repair"]["rows"] = [*sorted(LOCAL_TRIAL_REPAIR_IDS), "not-an-id"]
    assert not selector_snapshot_binding_matches(invalid_marker, selector, trial_file_sha)


def test_natural_rotation_subset_accepts_configured_urls_after_shared_normalization():
    snapshot, selector = fixture(source_count=1)
    configured = [
        "https://source-1.example.edu/programs/first/",
        "https://source-1.example.edu/programs/second/",
        "https://source-1.example.edu/programs/third/",
    ]
    snapshot["institutions"][0]["profile"]["seed_urls"] = configured
    selector["selected"][0]["seed_urls"] = [configured[2], configured[0]]
    result = assess_real_schedule_readiness(snapshot, selector)
    source = result["sources"][0]
    assert result["safe_to_attempt"] is True
    assert source["disposition"] == "actionable"
    assert source["actionable_seed_count"] == 2


def test_selector_seed_outside_profile_remains_invalid():
    snapshot, selector = fixture(source_count=1)
    selector["selected"][0]["seed_urls"] = ["https://foreign.example.edu/course"]
    result = assess_real_schedule_readiness(snapshot, selector)
    source = result["sources"][0]
    assert result["safe_to_attempt"] is False
    assert source["disposition"] == "invalid"
    assert "selected_seed_snapshot_mismatch" in source["reasons"]


def test_provider_workload_uses_shared_url_normalization_for_profile_seed_aliases():
    snapshot, selector = fixture(source_count=1)
    configured = "https://source-1.example.edu/programs/first/"
    snapshot["institutions"][0]["profile"].update({
        "discovery_mode": "hardcoded_urls",
        "seed_urls": [configured],
    })
    selector["selected"][0]["seed_urls"] = [configured[:-1]]

    workload = selected_provider_workload_map(snapshot, selector)

    assert workload == {
        selector["selected"][0]["institution_id"]: {
            "discovery_mode": "hardcoded_urls",
            "seed_urls": [configured[:-1]],
        }
    }


def test_provider_workload_rejects_normalized_duplicate_seed_aliases():
    snapshot, selector = fixture(source_count=1)
    configured = "https://source-1.example.edu/programs/first"
    snapshot["institutions"][0]["profile"].update({
        "discovery_mode": "hardcoded_urls",
        "seed_urls": [configured, configured + "/"],
    })
    selector["selected"][0]["seed_urls"] = [configured, configured + "/"]

    try:
        selected_provider_workload_map(snapshot, selector)
    except ValueError as exc:
        assert str(exc) == "selected_provider_workload_not_frozen_hardcoded_urls"
    else:
        raise AssertionError("two normalized aliases were frozen as separate provider work")


def test_provider_workload_rejects_seed_drift_unknown_owner_and_non_hardcoded_profile():
    snapshot, selector = fixture(source_count=1)
    profile = snapshot["institutions"][0]["profile"]
    profile.update({
        "discovery_mode": "hardcoded_urls",
        "seed_urls": [selector["selected"][0]["seed_urls"][0]],
    })
    selector["selected"][0]["seed_urls"] = ["https://foreign.example.edu/not-configured"]
    for mutated_snapshot, mutated_selector in (
        (snapshot, selector),
        (snapshot, {"selected": [{**selector["selected"][0], "institution_id": "missing"}]}),
        (
            {"institutions": [{**snapshot["institutions"][0], "profile": {**profile, "discovery_mode": "unsupported_mode"}}]},
            {"selected": [selector["selected"][0]]},
        ),
    ):
        try:
            selected_provider_workload_map(mutated_snapshot, mutated_selector)
        except ValueError as exc:
            assert str(exc) == "selected_provider_workload_not_frozen_hardcoded_urls"
        else:
            raise AssertionError("drifted or ineligible provider work was frozen")


def test_effect_freeze_uses_one_effect_phase_value_for_digest_and_budget():
    specs = effect_phase_specs({
        "first": {"max_openai_calls": 1},
        "second": {"max_openai_calls": 0, "effect_phase": "second_no_provider"},
    })
    assert specs == {
        "first": {"max_openai_calls": 1, "effect_phase": "first"},
        "second": {"max_openai_calls": 0, "effect_phase": "second_no_provider"},
    }


def test_effect_freeze_keeps_stdout_json_channel_free_and_moves_binding_diagnostics_to_stderr(
    tmp_path, capsys, monkeypatch
):
    private_dir = tmp_path / "private"
    adapter_dir = tmp_path / "adapter"
    private_dir.mkdir()
    adapter_dir.mkdir()
    for name in ("openai_api_key", "cloudflare_account_id", "cloudflare_api_token"):
        (private_dir / name).write_text("fixture-only-binding", encoding="utf-8")
    (adapter_dir / "sitecustomize.py").write_text(
        "print('binding loader diagnostic')\n"
        "import os\n"
        "os.environ['OPENAI_API_KEY']='fixture-openai'\n"
        "os.environ['CF_ACCOUNT_ID']='a'*32\n"
        "os.environ['CF_API_TOKEN']='fixture-cloudflare'\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("CF_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("CF_API_TOKEN", raising=False)
    monkeypatch.setenv("FG2_LOCAL_OPENAI_KEY_FILE", "preserve-this-binding-path")

    account_sha = verify_secure_bindings(private_dir, adapter_dir)

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "binding loader diagnostic\n"
    assert account_sha == ""
    assert os.environ["FG2_LOCAL_OPENAI_KEY_FILE"] == "preserve-this-binding-path"


@pytest.mark.parametrize("identity_field", ["url", "effective_url", "canonical_url"])
def test_schedule_inventory_matches_each_staging_identity_field(identity_field):
    snapshot, selector = fixture(source_count=1)
    seed = selector["selected"][0]["seed_urls"][0]
    row = {
        "id": "20000000-0000-0000-0000-000000000071",
        "institution_id": selector["selected"][0]["institution_id"],
        "url": "https://alias.example.edu/course",
        "effective_url": "https://other.example.edu/course",
        "canonical_url": "https://third.example.edu/course",
        "status": "processing",
    }
    row[identity_field] = seed
    snapshot["staging"] = [row]

    result = assess_real_schedule_readiness(snapshot, selector)

    source = result["sources"][0]
    assert result["safe_to_attempt"] is False
    assert source["disposition"] == "blocked_no_actionable_work"
    assert source["seed_evidence"][0]["matching_rows"][0]["matching_fields"] == [identity_field]
    assert source["seed_evidence"][0]["result"] == "protected_blocked"


def test_schedule_inventory_deduplicates_same_id_and_rejects_inconsistent_duplicate_id():
    snapshot, selector = fixture(source_count=1)
    seed = selector["selected"][0]["seed_urls"][0]
    row = {
        "id": "20000000-0000-0000-0000-000000000072",
        "institution_id": selector["selected"][0]["institution_id"],
        "url": seed,
        "effective_url": seed,
        "canonical_url": seed,
        "status": "processing",
        "content_hash": "a" * 64,
    }
    snapshot["staging"] = [row, json.loads(json.dumps(row))]
    result = assess_real_schedule_readiness(snapshot, selector)
    evidence = result["sources"][0]["seed_evidence"][0]
    assert evidence["result"] == "protected_blocked"
    assert len(evidence["matching_rows"]) == 1

    conflicting = json.loads(json.dumps(row))
    conflicting["institution_id"] = "99999999-0000-0000-0000-000000000001"
    snapshot["staging"] = [row, conflicting]
    result = assess_real_schedule_readiness(snapshot, selector)
    assert result["safe_to_attempt"] is False
    assert result["sources"][0]["disposition"] == "invalid"
    assert result["sources"][0]["seed_evidence"][0]["result"] == "unsafe_snapshot_identity_conflict"


def test_schedule_inventory_blocks_third_identity_before_any_write():
    snapshot, selector = fixture(source_count=1)
    seed = selector["selected"][0]["seed_urls"][0]
    owner = selector["selected"][0]["institution_id"]
    snapshot["staging"] = [
        {
            "id": f"20000000-0000-0000-0000-{index:012d}",
            "institution_id": owner,
            "url": seed if index == 1 else f"https://alias-{index}.example.edu/course",
            "effective_url": seed,
            "canonical_url": seed,
            "status": "processed",
            "content_hash": f"{index:064x}",
        }
        for index in (1, 2, 3)
    ]

    result = assess_real_schedule_readiness(snapshot, selector)

    evidence = result["sources"][0]["seed_evidence"][0]
    assert result["safe_to_attempt"] is False
    assert result["complete_cohort"] is False
    assert evidence["result"] == "ambiguous_blocked_per_seed"
    assert len(evidence["matching_rows"]) == 3


@pytest.mark.parametrize("identity_field", ["url", "effective_url", "canonical_url"])
def test_schedule_inventory_rejects_foreign_owner_in_each_alias_field(identity_field):
    snapshot, selector = fixture(source_count=1)
    seed = selector["selected"][0]["seed_urls"][0]
    owner = selector["selected"][0]["institution_id"]
    snapshot["staging"] = [{
        "id": "20000000-0000-0000-0000-000000000073",
        "institution_id": owner,
        "url": seed,
        "effective_url": "https://owner.example.edu/course",
        "canonical_url": "https://owner.example.edu/course",
        "status": "discovered",
    }, {
        "id": "20000000-0000-0000-0000-000000000074",
        "institution_id": "99999999-0000-0000-0000-000000000001",
        "url": "https://foreign.example.edu/course",
        "effective_url": "https://foreign.example.edu/course",
        "canonical_url": "https://foreign.example.edu/course",
        "status": "discarded",
    }]
    snapshot["staging"][1][identity_field] = seed

    result = assess_real_schedule_readiness(snapshot, selector)

    evidence = result["sources"][0]["seed_evidence"][0]
    assert result["safe_to_attempt"] is False
    assert result["sources"][0]["disposition"] == "invalid"
    assert evidence["result"] == "unsafe_identity_conflict"
    assert len(evidence["matching_rows"]) == 2


def test_processing_only_source_is_blocked_not_noop_but_other_sources_can_run():
    snapshot, selector = fixture(protected_slug="source-2")
    result = assess_real_schedule_readiness(snapshot, selector)
    source = next(row for row in result["sources"] if row["slug"] == "source-2")
    assert result["safe_to_attempt"] is True
    assert result["complete_cohort"] is False
    assert result["blocked_source_count"] == 1
    assert source["disposition"] == "blocked_no_actionable_work"
    assert source["safe_to_attempt"] is False
    assert source["actionable_seed_count"] == 0
    assert source["protected_only_seed_count"] == 1
    assert "selected_seed_state_protected" in source["reasons"]
    assert source["seed_evidence"][0]["result"] == "protected_blocked"
    assert source["seed_evidence"][0]["matching_rows"][0]["status"] == "processing"


def test_ambiguous_same_owner_alias_blocks_only_that_seed():
    snapshot, selector = fixture()
    seed = selector["selected"][0]["seed_urls"][0]
    identity = selector["selected"][0]["institution_id"]
    second_seed = "https://source-1.example.edu/programs/second"
    selector["selected"][0]["seed_urls"].append(second_seed)
    snapshot["institutions"][0]["profile"]["seed_urls"].append(second_seed)
    snapshot["staging"].extend([
        {"id": "20000000-0000-0000-0000-000000000091", "institution_id": identity, "url": seed, "status": "discovered"},
        {"id": "20000000-0000-0000-0000-000000000092", "institution_id": identity, "url": seed + "/", "status": "processed"},
    ])
    result = assess_real_schedule_readiness(snapshot, selector)
    source = next(row for row in result["sources"] if row["slug"] == "source-1")
    assert result["safe_to_attempt"] is True
    assert result["complete_cohort"] is False
    assert source["disposition"] == "partial_blocked"
    assert source["safe_to_attempt"] is True
    assert source["actionable_seed_count"] == 1
    assert source["ambiguous_seed_count"] == 1
    assert source["seed_evidence"][0]["result"] == "ambiguous_blocked_per_seed"
    assert len(source["seed_evidence"][0]["matching_rows"]) == 2
    assert all(row["matching_fields"] == ["url"] for row in source["seed_evidence"][0]["matching_rows"])


def test_complete_same_owner_alias_lineage_is_actionable_without_mutating_rows():
    snapshot, selector = fixture(source_count=1)
    seed = selector["selected"][0]["seed_urls"][0]
    owner = selector["selected"][0]["institution_id"]
    selected_id = "20000000-0000-0000-0000-000000000031"
    ignored_id = "20000000-0000-0000-0000-000000000032"
    selected = {
        "id": selected_id,
        "institution_id": owner,
        "url": seed + "?utm_source=prior",
        "canonical_url": seed,
        "effective_url": seed,
        "status": "processed",
        "content_hash": "a" * 64,
    }
    ignored = {
        "id": ignored_id,
        "institution_id": owner,
        "url": seed,
        "canonical_url": seed,
        "effective_url": seed,
        "status": "processed",
        "content_hash": "b" * 64,
    }
    snapshot["staging"] = [selected, ignored]
    snapshot["cleansed"] = [{
        "id": "30000000-0000-0000-0000-000000000031",
        "staging_id": selected_id,
        "institution_id": owner,
        "url": seed,
        "status": "enriched",
    }]
    snapshot["enriched"] = [{
        "id": "40000000-0000-0000-0000-000000000031",
        "cleansed_id": snapshot["cleansed"][0]["id"],
        "institution_id": owner,
        "url": seed,
        "status": "synced",
    }]
    snapshot["courses"] = [{
        "id": "50000000-0000-0000-0000-000000000031",
        "institution_id": owner,
        "url": seed,
    }]
    before = json.loads(json.dumps(snapshot))

    result = assess_real_schedule_readiness(snapshot, selector)

    assert result["safe_to_attempt"] is True
    assert result["complete_cohort"] is True
    source = result["sources"][0]
    evidence = source["seed_evidence"][0]
    assert source["disposition"] == "actionable"
    assert source["actionable_seed_count"] == 1
    assert source["ambiguous_seed_count"] == 0
    assert evidence["result"] == "resolved_unique_complete_lineage"
    assert evidence["selected_staging_id"] == selected_id
    assert evidence["ignored_staging_id"] == ignored_id
    assert snapshot == before


def test_duplicate_alias_with_partial_lineage_remains_blocked():
    snapshot, selector = fixture(source_count=1)
    seed = selector["selected"][0]["seed_urls"][0]
    owner = selector["selected"][0]["institution_id"]
    snapshot["staging"] = [
        {
            "id": "20000000-0000-0000-0000-000000000041",
            "institution_id": owner,
            "url": seed,
            "canonical_url": seed,
            "effective_url": seed,
            "status": "processed",
            "content_hash": "c" * 64,
        },
        {
            "id": "20000000-0000-0000-0000-000000000042",
            "institution_id": owner,
            "url": seed + "/",
            "canonical_url": seed,
            "effective_url": seed,
            "status": "processed",
            "content_hash": "d" * 64,
        },
    ]
    snapshot["cleansed"] = [{
        "id": "30000000-0000-0000-0000-000000000041",
        "staging_id": snapshot["staging"][0]["id"],
        "institution_id": owner,
        "url": seed,
        "status": "enriched",
    }]
    snapshot["enriched"] = []
    snapshot["courses"] = [{"id": "50000000-0000-0000-0000-000000000041", "institution_id": owner, "url": seed}]

    result = assess_real_schedule_readiness(snapshot, selector)

    assert result["safe_to_attempt"] is False
    assert result["complete_cohort"] is False
    assert result["sources"][0]["disposition"] == "blocked_no_actionable_work"
    assert result["sources"][0]["ambiguous_seed_count"] == 1
    assert result["sources"][0]["seed_evidence"][0]["result"] == "ambiguous_blocked_per_seed"


def test_foreign_owner_is_not_treated_as_a_skippable_same_owner_collision():
    snapshot, selector = fixture()
    seed = selector["selected"][0]["seed_urls"][0]
    snapshot["staging"].append({
        "id": "20000000-0000-0000-0000-000000000094",
        "institution_id": "99999999-0000-0000-0000-000000000001",
        "url": seed,
        "status": "processed",
    })
    result = assess_real_schedule_readiness(snapshot, selector)
    source = next(row for row in result["sources"] if row["slug"] == "source-1")
    assert result["safe_to_attempt"] is False
    assert source["disposition"] == "invalid"
    assert source["seed_evidence"][0]["result"] == "foreign_owner"


def test_freshness_exclusion_is_recorded_but_not_added_to_the_natural_cohort():
    excluded = [{
        "slug": "certus",
        "reason": "freshness_guard_recent_harvest_gt_50_rows",
    }]
    snapshot, selector = fixture(source_count=4, excluded=excluded)
    result = assess_real_schedule_readiness(snapshot, selector)
    assert result["selected_source_count"] == 4
    assert "certus" not in {row["slug"] for row in result["sources"]}
    assert result["exclusions"] == [{
        "slug": "certus",
        "reason": "freshness_guard_recent_harvest_gt_50_rows",
        "disposition": "justified_freshness_exclusion",
    }]


def test_all_selected_sources_blocked_is_not_a_safe_attempt_or_noop():
    snapshot, selector = fixture(source_count=2, protected_slug="source-1")
    other_seed = selector["selected"][1]["seed_urls"][0]
    snapshot["staging"].append({
        "id": "20000000-0000-0000-0000-000000000002",
        "institution_id": selector["selected"][1]["institution_id"],
        "url": other_seed,
        "status": "processing",
    })
    result = assess_real_schedule_readiness(snapshot, selector)
    assert result["safe_to_attempt"] is False
    assert "no_selected_source_has_safe_actionable_work" in result["reasons"]
    assert result["blocked_source_count"] == 2


def test_mismatched_selector_seed_snapshot_fails_closed():
    snapshot, selector = fixture()
    snapshot["institutions"][0]["profile"]["seed_urls"] = ["https://different.example.edu"]
    result = assess_real_schedule_readiness(snapshot, selector)
    assert result["safe_to_attempt"] is False
    assert "one_or_more_selected_profiles_are_invalid" in result["reasons"]
    source = next(row for row in result["sources"] if row["slug"] == "source-1")
    assert "selected_seed_snapshot_mismatch" in source["reasons"]


def test_schedule_matrix_tracks_real_yaml_scopes_and_provider_bindings_without_values(tmp_path, monkeypatch):
    entries = extract_workflow_env_entries(WORKFLOW)
    scoped = {(row["job"], row["step"], row["variable"]): row["expression"] for row in entries}
    assert scoped[("phase_1_harvesting", "Run Master Orchestrator (Harvest or Recovery Manifest)", "FG2_SCHEDULED_COHORT")] == "${{ github.event_name == 'schedule' && github.ref == 'refs/heads/main' }}"
    assert scoped[("phase_1_5_cleansing", "job", "FG2_COHORT_MANIFEST_B64")] == "${{ needs.phase_1_harvesting.outputs.cohort_manifest_b64 }}"
    assert scoped[("phase_2_enrichment", "OpenAI Enrichment", "OPENAI_API_KEY")] == "${{ secrets.OPENAI_API_KEY }}"
    assert ("phase_2_enrichment", "OpenAI Enrichment", "CF_API_TOKEN") not in scoped
    assert scoped[("phase_3_sync", "Sync to Production Courses", "SUPABASE_URL")] == "${{ secrets.SUPABASE_URL }}"

    matrix_kwargs = dict(
        base_sha="c0bf60cb66cae83718c4e8463dae12e90d82cf56",
        candidate_tree="1" * 40,
        diff_sha256="2" * 64,
        selector_sha256="4" * 64,
        simulated_sha="3" * 40,
        run_ids={"first_pass": "291000100", "second_pass": "291000200"},
        job_start_epochs={
            "harvesting": 1800000000,
            "harvesting_job_start": 1800000000,
            "second_pass_harvesting": 1800000100,
            "second_pass_harvesting_job_start": 1800000100,
        },
        paths_by_stage={
            "harvesting": {"RUNNER_TEMP": "/runner/harvesting/temp"},
            "cleansing_restore": {"RUNNER_TEMP": "/runner/cleansing/temp"},
            "enrichment": {"RUNNER_TEMP": "/runner/enrichment/temp"},
            "sync": {"RUNNER_TEMP": "/runner/sync/temp"},
            "second_pass_harvesting": {"RUNNER_TEMP": "/runner/harvesting-second-pass/temp"},
            "second_pass_cleansing_restore": {"RUNNER_TEMP": "/runner/cleansing-second-pass/temp"},
            "second_pass_enrichment": {"RUNNER_TEMP": "/runner/enrichment-second-pass/temp"},
            "second_pass_sync": {"RUNNER_TEMP": "/runner/sync-second-pass/temp"},
        },
    )
    matrix = build_schedule_variable_matrix(REPO_ROOT, WORKFLOW, **matrix_kwargs)
    assert matrix["evidence_kind"] == "local_rehearsal"
    assert matrix["local_simulated_schedule"] is True
    assert matrix["selector_sha256"] == "4" * 64
    assert matrix["unresolved_variables"] == []
    assert matrix["remote_profile_diagnostics"]
    assert set(matrix["workflow_job_needs"]["phase_4_audit"]) >= {"phase_1_harvesting", "phase_2_enrichment", "phase_3_sync"}
    assert "phase_3_sync.result == 'success'" in matrix["workflow_conditions"]["phase_4_audit"]

    def effective(stage, variable):
        matches = [row for row in matrix["rows"] if row["stage"] == stage and row["variable"] == variable]
        assert len(matches) == 1, (stage, variable, len(matches))
        return matches[0]

    assert effective("production_control_preflight", "AUTOMATION_ENABLED")["effective_local_value"] == "true"
    assert effective("production_control_preflight", "PRODUCTION_WRITERS_PAUSED")["effective_local_value"] == "false"
    assert effective("harvesting", "GITHUB_EVENT_NAME")["effective_local_value"] == "schedule"
    assert effective("harvesting", "GITHUB_REF")["effective_local_value"] == "refs/heads/main"
    assert effective("harvesting", "FG2_SCHEDULED_COHORT")["effective_local_value"] == "true"
    assert effective("harvesting", "FG2_CONTROLLED_FIRST_RUN")["effective_local_value"] == "false"
    assert effective("harvesting", "FG2_RECOVERY_ENRICHMENT")["effective_local_value"] == "false"
    assert effective("harvesting", "FG2_APPROVED_LOT_SELECTION")["effective_local_value"] == "rotation_prefix"
    assert effective("harvesting", "FG2_APPROVED_LOT_REFERENCE")["effective_local_value"] == ""
    assert effective("harvesting", "FG2_APPROVED_LOT_SHA256")["effective_local_value"] == ""
    assert effective("harvesting", "FG2_APPROVED_LOT_MANIFEST_B64")["effective_local_value"] == ""
    assert effective("harvesting", "JOB_START_TIME")["effective_local_value"] == "1800000000"
    assert effective("second_pass_harvesting", "GITHUB_RUN_ID")["effective_local_value"] == "291000200"
    assert effective("second_pass_harvesting", "JOB_START_TIME")["effective_local_value"] == "1800000100"
    assert effective("second_pass_harvesting_job_start", "GITHUB_RUN_ID")["effective_local_value"] == "291000200"
    assert effective("cleansing", "JOB_START_TIME")["effective_local_value"] == "unset outside the harvesting job"
    assert effective("cleansing", "FG2_COHORT_SCOPED")["effective_local_value"] == "true"
    assert effective("cleansing", "FG2_COHORT_MANIFEST_SHA256")["binding_origin"].startswith("workflow needs.phase_1_harvesting")
    assert effective("cleansing_restore", "RUNNER_TEMP")["effective_local_value"] == "/runner/cleansing/temp"
    assert effective("second_pass_cleansing_restore", "RUNNER_TEMP")["effective_local_value"] == "/runner/cleansing-second-pass/temp"
    assert effective("second_pass_cleansing", "GITHUB_RUN_ID")["effective_local_value"] == "291000200"
    assert effective("enrichment", "FG2_REQUIRE_REAL_PROVIDER")["effective_local_value"] == "true"
    assert effective("sync", "FG2_REQUIRE_REAL_PROVIDER")["effective_local_value"] == "true"
    assert effective("cleansing", "FG2_REQUIRE_REAL_PROVIDER")["effective_local_value"] == "unset outside Enrichment/Sync"
    assert effective("enrichment", "OPENAI_API_KEY")["secret_value_exposed"] is False
    assert effective("enrichment", "OPENAI_API_KEY")["effective_local_value"].endswith("value redacted")

    expected_mode_names = {
        "FG2_LOCAL_FIXTURE_PROFILE_ONLY",
        "FG2_OFFLINE_FULL_REHEARSAL",
        "FG2_OFFLINE_REQUIRE_RETAINED_CAPTURE_REPLAY",
        "FG2_REAL_SERVICE_REHEARSAL",
    }
    assert set(matrix["harness_mode_environment"]) == {
        "offline_retained_capture_replay", "real_service_rehearsal"
    }
    offline_mode = matrix["harness_mode_environment"]["offline_retained_capture_replay"]
    real_mode = matrix["harness_mode_environment"]["real_service_rehearsal"]
    assert set(offline_mode["values"]) == expected_mode_names
    assert set(real_mode["values"]) == expected_mode_names
    assert offline_mode["values"] == {
        "FG2_LOCAL_FIXTURE_PROFILE_ONLY": "1 only in explicit-clock selector subprocesses",
        "FG2_OFFLINE_FULL_REHEARSAL": "1 to select offline runner; also 1 in explicit-clock selector subprocesses",
        "FG2_OFFLINE_REQUIRE_RETAINED_CAPTURE_REPLAY": "1 only in explicit-clock selector subprocesses",
        "FG2_REAL_SERVICE_REHEARSAL": "unset (effective default 0)",
    }
    assert real_mode["values"] == {
        "FG2_LOCAL_FIXTURE_PROFILE_ONLY": "unset (effective default 0)",
        "FG2_OFFLINE_FULL_REHEARSAL": "unset (effective default 0)",
        "FG2_OFFLINE_REQUIRE_RETAINED_CAPTURE_REPLAY": "unset (effective default 0)",
        "FG2_REAL_SERVICE_REHEARSAL": "1 (explicit runner opt-in)",
    }
    assert "not production worker YAML" in offline_mode["scope"]
    assert "not a production workflow variable" in real_mode["scope"]
    assert set(offline_mode["source_paths"]) == {
        "tests/fg2_full_pipeline_pg17/offline_current_snapshot_rehearsal.inc.sh",
        "tests/fg2_full_pipeline_pg17/run_entrypoint.py",
        "tests/fg2_full_pipeline_pg17/run_current_snapshot_selector.sh",
    }
    assert expected_mode_names.isdisjoint({scope[2] for scope in scoped})
    for name in expected_mode_names:
        assert effective("harvesting", name)["effective_local_value"] == "mode-scoped; see harness_mode_environment"

    unknown_reader = tmp_path / "future_harness_reader.py"
    unknown_reader.write_text(
        "import os\nos.environ.get('FG2_FUTURE_HARNESS_SWITCH')\n",
        encoding="utf-8",
    )
    original_harvesting_readers = schedule_readiness.SCHEDULE_ENV_READERS["harvesting"]
    monkeypatch.setitem(
        schedule_readiness.SCHEDULE_ENV_READERS,
        "harvesting",
        (*original_harvesting_readers, str(unknown_reader)),
    )
    unknown_matrix = build_schedule_variable_matrix(REPO_ROOT, WORKFLOW, **matrix_kwargs)
    assert "FG2_FUTURE_HARNESS_SWITCH" in unknown_matrix["unresolved_variables"]
    assert any(
        row["stage"] == "harvesting"
        and row["variable"] == "FG2_FUTURE_HARNESS_SWITCH"
        and row["effective_local_value"] == "UNRESOLVED"
        for row in unknown_matrix["rows"]
    )
    assert effective("second_pass_enrichment", "OPENAI_API_KEY")["secret_value_exposed"] is False
    second_pass_effect = effective("second_pass_enrichment", "FG2_REAL_SECOND_ENRICHMENT_EFFECTS_SHA256")
    assert second_pass_effect["effective_local_value"] == "unset/N/A; no synthetic provider/response route"
    assert second_pass_effect["difference"] == "real-response mode remains disabled offline"
    assert not any(row["stage"] == "sync" and row["variable"] == "OPENAI_API_KEY" for row in matrix["rows"])
    serialized = str(matrix)
    assert "fixture-only value redacted" in serialized
    assert "api.openai.com" not in serialized


def test_explicit_fixture_selector_accepts_offline_mode_and_rejects_real_mode(tmp_path, monkeypatch):
    import run_entrypoint

    as_of = "2026-12-10T00:00:00+00:00"
    selector = tmp_path / "selector.json"
    selector.write_text(
        json.dumps({
            "fixture_clock": {
                "mode": "fixture_three_day_window_after_previous_selected_harvest",
                "as_of": as_of,
            },
            "selected": [],
        }),
        encoding="utf-8",
    )
    for name, value in {
        "FG2_FIXTURE_SELECTOR_CLOCK_MODE": "explicit_as_of",
        "FG2_OFFLINE_FULL_REHEARSAL": "1",
        "FG2_LOCAL_FIXTURE_PROFILE_ONLY": "1",
        "FG2_OFFLINE_REQUIRE_RETAINED_CAPTURE_REPLAY": "1",
        "FG2_REAL_SERVICE_REHEARSAL": "0",
        "GITHUB_EVENT_NAME": "schedule",
        "GITHUB_REF": "refs/heads/main",
        "FG2_FIXTURE_EXPECTED_SELECTOR": str(selector),
        "FG2_FIXTURE_SELECTOR_AS_OF": as_of,
    }.items():
        monkeypatch.setenv(name, value)

    observed_as_of, plan = run_entrypoint.explicit_fixture_selector_context()
    assert observed_as_of.isoformat() == as_of
    assert plan["selected"] == []

    monkeypatch.setenv("FG2_REAL_SERVICE_REHEARSAL", "1")
    with pytest.raises(SystemExit, match="fixture_clock_not_offline_scoped"):
        run_entrypoint.explicit_fixture_selector_context()


def test_actual_workflow_guards_restore_and_entrypoints_are_extracted_without_rewriting():
    blocks = extract_workflow_run_blocks(WORKFLOW)

    def script(job, step):
        matches = [item["script"] for item in blocks if item["job"] == job and item["step"] == step]
        assert len(matches) == 1, (job, step, len(matches))
        return matches[0]

    main_guard = script("main_ref_guard", "Reject non-main execution")
    assert '[[ "${GITHUB_REF:-}" != "refs/heads/main" ]]' in main_guard
    assert '"$FG2_APPROVED_LOT_SELECTION" == "reviewed_exact"' in main_guard
    control = script("production_control_preflight", "Resolve production controls")
    assert "production_control_preflight.sh FG2-HARVEST" in control
    assert 'if [[ "$FG2_RECOVERY_ENRICHMENT" == "true" ]]' in control

    job_start = script("phase_1_harvesting", "Set Job Start Time")
    assert job_start == 'echo "JOB_START_TIME=$(date +%s)" >> "$GITHUB_ENV"\n'
    for job, station in (
        ("phase_1_5_cleansing", "FG2-CLEANSING"),
        ("phase_2_enrichment", "FG2-ENRICHMENT"),
        ("phase_3_sync", "FG2-SYNC"),
    ):
        station_preflight = script(job, "Verify production controls before mutating station")
        assert station_preflight == f"bash .github/scripts/production_control_preflight.sh {station} --enforce\n"

    harvest = script("phase_1_harvesting", "Run Master Orchestrator (Harvest or Recovery Manifest)")
    assert "--scheduled-cohort" in harvest
    assert "--limit 10 --max-urls 10" in harvest
    assert "cohort_manifest_b64=" in harvest and "cohort_manifest_sha256=" in harvest
    assert "FG2_FIXTURE_MANIFEST" not in harvest

    restores = [item["script"] for item in blocks if item["step"] == "Restore exact controlled cohort manifest"]
    assert len(restores) == 3
    assert len(set(restores)) == 1
    for worker_script, step_name in (
        ("phase_1_5_cleansing", "Run Cleansing Worker"),
        ("phase_2_enrichment", "OpenAI Enrichment"),
        ("phase_3_sync", "Sync to Production Courses"),
    ):
        body = script(worker_script, step_name)
        assert "--cohort-manifest \"$RUNNER_TEMP/fg2-cohort-manifest.json\"" in body
        assert "--cohort-manifest-sha256 \"$FG2_COHORT_MANIFEST_SHA256\"" in body

    audit = script("phase_4_audit", "Declare CA1-only audit boundary")
    assert "CA1-only candidate stops after FG2 sync" in audit
    needs = extract_workflow_job_needs(WORKFLOW)
    assert needs["phase_4_audit"] == [
        "production_control_preflight", "phase_1_harvesting", "phase_1_5_cleansing",
        "phase_2_enrichment", "phase_3_sync", "main_ref_guard",
    ]
    rehearsal = REAL_REHEARSAL.read_text(encoding="utf-8")
    assert "FG2_FIXTURE_MANIFEST_B64" not in rehearsal
    assert "FG2_FIXTURE_MANIFEST_SHA256" not in rehearsal
    assert "FG2_COHORT_MANIFEST_B64" in rehearsal
    assert "FG2_COHORT_MANIFEST_SHA256" in rehearsal
    assert "FG2_LOCAL_SCHEDULE_EXPORT_MANIFEST" in rehearsal


def test_schedule_variable_matrix_rebuilds_stay_bound_to_the_same_selector():
    rehearsal = (REPO_ROOT / "tests/fg2_full_pipeline_pg17/schedule_variable_rehearsal.inc.sh").read_text(encoding="utf-8")
    assert rehearsal.count('--selector-sha256 "$SNAPSHOT_SELECTOR_SHA256"') == 2


def test_scheduled_pg17_harness_uses_explicit_local_manifest_export():
    run_script = (REPO_ROOT / "tests/fg2_full_pipeline_pg17/run.sh").read_text(encoding="utf-8")
    run_master = run_script.split("\nrun_master() {", 1)[1].split("\nprepare_approved_lot()", 1)[0]
    assert "FG2_LOCAL_SCHEDULE_EXPORT_MANIFEST=/run/fg2-cohort-manifest.json" in run_master
    assert "FG2_FIXTURE_EXPORT_MANIFEST" not in run_master

    replay = (REPO_ROOT / "tests/fg2_full_pipeline_pg17/fg2_291_scheduled_replay.inc.sh").read_text(encoding="utf-8")
    assert "FG2_LOCAL_SCHEDULE_EXPORT_MANIFEST=/run/fg2-cohort-manifest.json" in replay
    assert "FG2_FIXTURE_EXPORT_MANIFEST" not in replay

    full_runner = (REPO_ROOT / "tests/fg2_full_pipeline_pg17/run.sh").read_text(encoding="utf-8")
    common_args = full_runner.split("\ncommon_docker_args=(", 1)[1].split("\n)", 1)[0]
    assert "--env RUNNER_TEMP=/run" in common_args


def test_test_runner_restores_the_exact_workflow_manifest_binding(tmp_path):
    raw = b'{"entries":[],"source":"current-harvest-output"}'
    encoded = base64.b64encode(raw).decode("ascii")
    digest = hashlib.sha256(raw).hexdigest()
    temp = tmp_path / "runner-temp"
    script = tmp_path / "entrypoint_target.py"
    script.write_text("print('actual_target_entrypoint=PASS')\n", encoding="utf-8")
    env = {
        **os.environ,
        "FG2_COHORT_SCOPED": "true",
        "FG2_COHORT_MANIFEST_B64": encoded,
        "FG2_COHORT_MANIFEST_SHA256": digest,
        "FG2_FIXTURE_MANIFEST_B64": "must-not-be-used",
        "FG2_FIXTURE_MANIFEST_SHA256": "0" * 64,
        "RUNNER_TEMP": str(temp),
    }
    completed = subprocess.run(
        [sys.executable, str(ENTRYPOINT), str(script)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert completed.returncode != 0
    assert "fixture_route_with_workflow_binding" in completed.stderr
    assert not (temp / "fg2-cohort-manifest.json").exists()

    env.pop("FG2_FIXTURE_MANIFEST_B64")
    env.pop("FG2_FIXTURE_MANIFEST_SHA256")
    completed = subprocess.run(
        [sys.executable, str(ENTRYPOINT), str(script)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert completed.returncode == 0
    assert "binding=workflow" in completed.stdout
    assert (temp / "fg2-cohort-manifest.json").read_bytes() == raw


def test_test_runner_rejects_workflow_manifest_hash_drift_before_target_entrypoint(tmp_path):
    raw = b'{"entries":[],"source":"current-harvest-output"}'
    encoded = base64.b64encode(raw).decode("ascii")
    digest = hashlib.sha256(raw).hexdigest()
    temp = tmp_path / "runner-temp"
    script = tmp_path / "entrypoint_target.py"
    script.write_text("raise SystemExit('target_should_not_run')\n", encoding="utf-8")
    env = {
        **os.environ,
        "FG2_COHORT_SCOPED": "true",
        "FG2_COHORT_MANIFEST_B64": encoded,
        "FG2_COHORT_MANIFEST_SHA256": digest[:-1] + ("0" if digest[-1] != "0" else "1"),
        "RUNNER_TEMP": str(temp),
    }
    completed = subprocess.run(
        [sys.executable, str(ENTRYPOINT), str(script)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert completed.returncode != 0
    assert "digest_mismatch" in completed.stderr
    assert not (temp / "fg2-cohort-manifest.json").exists()


def test_sitemap_provider_demand_uses_runtime_url_ceiling_not_two_catalog_seeds():
    snapshot, selector = fixture(source_count=1)
    profile = snapshot['institutions'][0]['profile']
    profile['discovery_mode'] = 'sitemap_bfs'
    snapshot['institutions'][0]['website_url'] = 'https://source-1.example.edu/'
    selector['selected'][0]['seed_urls'] = ['https://source-1.example.edu/sitemap.xml']
    workload = selected_provider_workload_map(snapshot, selector)
    assert workload[selector['selected'][0]['institution_id']]['max_provider_work_items'] == 10


def test_certus_host_requires_explicit_proposed_allowlist(monkeypatch):
    import freeze_real_service_effects as freeze
    mapping = {'certus': ['www.certus.edu.pe']}
    old_hosts = freeze.WEB_HOSTS - {'www.certus.edu.pe'}
    with monkeypatch.context() as context:
        context.setattr(freeze, 'WEB_HOSTS', old_hosts)
        try:
            freeze.validate_selected_profile_hosts(mapping)
        except ValueError as error:
            assert 'www.certus.edu.pe' in str(error)
        else:
            raise AssertionError('old authorization accepted Certus')
    freeze.validate_selected_profile_hosts(mapping)
