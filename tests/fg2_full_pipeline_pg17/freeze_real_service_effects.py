"""Freeze a full WIP tree and derive phase-bound effect digests without egress."""
from __future__ import annotations

import argparse
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit, urljoin

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from scripts.shared.utils import normalize_url


BASE_SHA = "c0bf60cb66cae83718c4e8463dae12e90d82cf56"
SNAPSHOT = Path("/tmp/fg2-291-pro-inputs-20261203/current-combined-snapshot.json")
SELECTOR = Path("/tmp/fg2-291-pro-inputs-20261203/current-selector-evidence/selector.json")
SCHEMA = Path("/tmp/fg2-291-pro-inputs-20261203/current-schema.json")
WORKFLOW_REL = Path(".github/workflows/production_pipeline.yml")
EXPECTED_SNAPSHOT_SHA256 = "3ac7b3f2cff1c58d5093d924eb10b7da4dd208efa326cc4cebbeee6895d5a159"
EXPECTED_SCHEMA_SHA256 = "0801cf90e6b677c2485ffb8732755486e7cb12492c8123765f8c5be37de9d09a"
EXPECTED_WORKFLOW_SHA256 = "71c1a4ccbbf742181906046805665ec5dc92597920617c77956e01a7da6614aa"
WEB_HOSTS = {
    "educacioncontinua.cibertec.edu.pe",
    "www.newhorizons.edu.pe",
    "www.ulima.edu.pe",
    "posgrado.utec.edu.pe",
    "www.certus.edu.pe",
}


def selected_profile_host_map(snapshot: dict, selector: dict) -> dict[str, list[str]]:
    institutions = {
        str(row.get("id", "")).lower(): row
        for row in snapshot.get("institutions", [])
        if isinstance(row, dict)
    }
    selected = selector.get("selected")
    if not isinstance(selected, list) or not selected:
        raise ValueError("selected_sources_missing")
    result: dict[str, list[str]] = {}
    for item in selected:
        institution_id = str(item.get("institution_id", "")).lower()
        institution = institutions.get(institution_id)
        profile = institution.get("profile") if isinstance(institution, dict) else None
        if not isinstance(profile, dict):
            raise ValueError("selected_profile_missing")
        raw_urls = [institution.get("website_url"), profile.get("warmup_url")]
        raw_urls.extend(profile.get("seed_urls", []) if isinstance(profile.get("seed_urls"), list) else [])
        raw_urls.extend(
            profile.get("allowed_resource_origins", [])
            if isinstance(profile.get("allowed_resource_origins"), list) else []
        )
        hosts: set[str] = set()
        for raw in raw_urls:
            if not isinstance(raw, str) or not raw.strip():
                continue
            parsed = urlsplit(raw.strip() if "://" in raw else "https://" + raw.strip().lstrip("/"))
            host = (parsed.hostname or "").lower().rstrip(".")
            if not host or parsed.username or parsed.password:
                raise ValueError("selected_profile_origin_invalid")
            hosts.add(host)
        if not hosts:
            raise ValueError("selected_profile_hosts_missing")
        slug = str(item.get("slug") or institution.get("slug") or institution_id)
        result[slug] = sorted(hosts)
    return result


def selected_provider_workload_map(snapshot: dict, selector: dict) -> dict[str, dict]:
    """Freeze the exact hardcoded URL work items that can reach enrichment."""
    institutions = {
        str(row.get("id", "")).lower(): row
        for row in snapshot.get("institutions", [])
        if isinstance(row, dict)
    }
    selected = selector.get("selected")
    if not isinstance(selected, list) or not selected:
        raise ValueError("selected_sources_missing")
    result: dict[str, dict] = {}
    seen_institution_ids: set[str] = set()
    for item in selected:
        if not isinstance(item, dict):
            raise ValueError("selected_provider_workload_not_frozen_hardcoded_urls")
        institution_id = str(item.get("institution_id", "")).lower()
        institution = institutions.get(institution_id)
        profile = institution.get("profile") if isinstance(institution, dict) else None
        selected_seeds = item.get("seed_urls")
        profile_seeds = profile.get("seed_urls") if isinstance(profile, dict) else None
        if isinstance(profile, dict) and profile.get("discovery_mode") == "sitemap_bfs":
            profile_seeds = [urljoin(institution["website_url"], "/sitemap.xml")]
        normalized_selected: list[str] = []
        normalized_profile: set[str] = set()
        normalized_profile_count = 0
        if isinstance(selected_seeds, list):
            for seed in selected_seeds:
                if not isinstance(seed, str) or not seed.strip():
                    break
                normalized = normalize_url(seed.strip())
                parsed = urlsplit(normalized)
                if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
                    break
                normalized_selected.append(normalized)
        if isinstance(profile_seeds, list):
            for seed in profile_seeds:
                if not isinstance(seed, str) or not seed.strip():
                    break
                normalized = normalize_url(seed.strip())
                parsed = urlsplit(normalized)
                if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
                    break
                normalized_profile.add(normalized)
                normalized_profile_count += 1
        if (
            not isinstance(profile, dict)
            or profile.get("discovery_mode") not in {"hardcoded_urls", "sitemap_bfs"}
            or not isinstance(selected_seeds, list)
            or not selected_seeds
            or not isinstance(profile_seeds, list)
            or not profile_seeds
            or normalized_profile_count != len(profile_seeds)
            or len(normalized_selected) != len(selected_seeds)
            or len(normalized_profile) == 0
            or len(set(normalized_selected)) != len(normalized_selected)
            or not set(normalized_selected).issubset(normalized_profile)
            or not institution_id
            or institution_id in seen_institution_ids
        ):
            raise ValueError("selected_provider_workload_not_frozen_hardcoded_urls")
        seen_institution_ids.add(institution_id)
        result[institution_id] = {
            "discovery_mode": profile["discovery_mode"],
            "seed_urls": normalized_selected,
            **({"max_provider_work_items": 10} if profile["discovery_mode"] == "sitemap_bfs" else {}),
        }
    return result


def validate_selected_profile_hosts(host_map: dict[str, list[str]]) -> None:
    selected_hosts = {host for hosts in host_map.values() for host in hosts}
    missing = sorted(selected_hosts - WEB_HOSTS)
    if missing:
        raise ValueError("selected_profile_host_not_approved:" + ",".join(missing))


def effect_phase_specs(phase_specs: dict[str, dict]) -> dict[str, dict]:
    """Return one canonical effect_phase value per digest/budget specification."""
    return {
        key: {**spec, "effect_phase": spec.get("effect_phase", key)}
        for key, spec in phase_specs.items()
    }


def git(root: Path, args: list[str], env: dict[str, str]) -> bytes:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    ).stdout


def freeze_worktree(root: Path) -> tuple[str, str, int]:
    head = git(root, ["rev-parse", "HEAD"], os.environ.copy()).decode().strip()
    ancestry = subprocess.run(
        ["git", "-C", str(root), "merge-base", "--is-ancestor", BASE_SHA, head],
        check=False,
    )
    if ancestry.returncode != 0:
        raise SystemExit("phase=effect_freeze|result=FAIL|code=base_head_changed")
    staged = subprocess.run(
        ["git", "-C", str(root), "diff", "--cached", "--quiet", head, "--"],
        check=False,
    )
    if staged.returncode != 0:
        raise SystemExit("phase=effect_freeze|result=FAIL|code=staged_changes_present")
    with tempfile.NamedTemporaryFile(prefix="fg2-effect-index-", dir="/tmp", delete=False) as handle:
        index_path = Path(handle.name)
    try:
        env = os.environ.copy()
        env["GIT_INDEX_FILE"] = str(index_path)
        git(root, ["read-tree", BASE_SHA], env)
        git(root, ["add", "-A", "--", "."], env)
        candidate_tree = git(root, ["write-tree"], env).decode().strip()
        patch_bytes = git(root, ["diff", "--cached", "--binary", BASE_SHA, "--"], env)
        changed_paths = git(root, ["diff", "--cached", "--name-only", BASE_SHA, "--"], env)
        return candidate_tree, hashlib.sha256(patch_bytes).hexdigest(), len(
            [line for line in changed_paths.splitlines() if line]
        )
    finally:
        index_path.unlink(missing_ok=True)


def verify_artifact(path: Path, expected: str, label: str) -> str:
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise SystemExit(f"phase=effect_freeze|result=FAIL|code={label}_sha_mismatch")
    return actual


def verify_secure_bindings(private_dir: Path, adapter_dir: Path) -> str:
    binding_paths = {
        "FG2_LOCAL_OPENAI_KEY_FILE": private_dir / "openai_api_key",
    }
    touched_variables = (*binding_paths, "OPENAI_API_KEY", "CF_ACCOUNT_ID", "CF_API_TOKEN")
    original_environment = {key: os.environ.get(key) for key in touched_variables}
    adapter_path = str(adapter_dir)
    adapter_path_was_present = adapter_path in sys.path
    captured_stdout = io.StringIO()
    try:
        for variable, path in binding_paths.items():
            os.environ[variable] = str(path)
        if not adapter_path_was_present:
            sys.path.insert(0, adapter_path)
        import importlib.util
        import re

        spec = importlib.util.spec_from_file_location(
            "fg2_effect_freeze_sitecustomize", adapter_dir / "sitecustomize.py"
        )
        if spec is None or spec.loader is None:
            raise SystemExit("phase=effect_freeze|result=FAIL|code=private_loader_unavailable")
        sitecustomize = importlib.util.module_from_spec(spec)
        with redirect_stdout(captured_stdout):
            spec.loader.exec_module(sitecustomize)

        if not os.environ.get("OPENAI_API_KEY"):
            raise SystemExit("phase=effect_freeze|result=FAIL|code=openai_binding_missing")
        return ""
    finally:
        diagnostics = captured_stdout.getvalue()
        if diagnostics:
            sys.stderr.write(diagnostics)
        for key, value in original_environment.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        if not adapter_path_was_present:
            try:
                sys.path.remove(adapter_path)
            except ValueError:
                pass


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--private-dir", type=Path, required=True)
    parser.add_argument("--selector-sha256", required=True)
    parser.add_argument("--local-trial-state-sha256", required=True)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if len(args.local_trial_state_sha256) != 64 or any(
        char not in "0123456789abcdef" for char in args.local_trial_state_sha256
    ):
        raise SystemExit("phase=effect_freeze|result=FAIL|code=local_trial_state_sha_invalid")
    root = Path(__file__).resolve().parents[2]
    adapter_dir = root / "tests/fg2_local_auth_adapter"
    tree, patch_sha, path_count = freeze_worktree(root)
    snapshot_sha = verify_artifact(SNAPSHOT, EXPECTED_SNAPSHOT_SHA256, "snapshot")
    selector_sha = verify_artifact(SELECTOR, args.selector_sha256, "selector")
    schema_sha = verify_artifact(SCHEMA, EXPECTED_SCHEMA_SHA256, "schema")
    workflow_sha = verify_artifact(root / WORKFLOW_REL, EXPECTED_WORKFLOW_SHA256, "workflow")
    snapshot_obj = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    selector_obj = json.loads(SELECTOR.read_text(encoding="utf-8"))
    if snapshot_obj.get("main_sha") != BASE_SHA or selector_obj.get("main_sha") != BASE_SHA:
        raise SystemExit("phase=effect_freeze|result=FAIL|code=snapshot_main_binding_mismatch")
    if selector_obj.get("snapshot_sha256") != snapshot_sha:
        raise SystemExit("phase=effect_freeze|result=FAIL|code=selector_snapshot_binding_mismatch")

    selected_web_host_map = selected_profile_host_map(snapshot_obj, selector_obj)
    try:
        selected_provider_workloads = selected_provider_workload_map(snapshot_obj, selector_obj)
    except (TypeError, ValueError) as exc:
        raise SystemExit("phase=effect_freeze|result=FAIL|code=" + str(exc)) from None
    try:
        validate_selected_profile_hosts(selected_web_host_map)
    except ValueError as exc:
        raise SystemExit("phase=effect_freeze|result=FAIL|code=" + str(exc)) from None

    account_sha = verify_secure_bindings(args.private_dir, adapter_dir)
    sys.path.insert(0, str(adapter_dir))
    from fg2_real_external_policy import egress_effects_sha256
    from fg2_real_external_policy import (
        SCHEDULED_FIRST_PASS_PROVIDER_BUDGET,
        SCHEDULED_FIRST_PASS_LOCAL_DATABASE_WRITE_BUDGET,
        SCHEDULED_FIRST_PASS_WEB_BUDGET,
        SCHEDULED_SECOND_PASS_PROVIDER_BUDGET,
        SCHEDULED_SECOND_PASS_WEB_BUDGET,
    )

    common = {
        "base_sha": BASE_SHA,
        "candidate_tree": tree,
        "diff_sha256": patch_sha,
        "snapshot_sha256": snapshot_sha,
        "local_trial_state_sha256": args.local_trial_state_sha256,
        "selector_sha256": selector_sha,
        "workflow_sha256": workflow_sha,
        "pro_schema_sha256": schema_sha,
        "web_hosts": WEB_HOSTS,
    }
    phase_specs = {
        "scheduled_harvest_first_pass": {
            "max_openai_calls": 0, "max_cloudflare_calls": 0,
            "max_web_requests": SCHEDULED_FIRST_PASS_WEB_BUDGET[0],
            "max_web_requests_per_host": SCHEDULED_FIRST_PASS_WEB_BUDGET[1],
            "max_local_database_writes": 100,
            "db_write_mode": "local_fixture_writes_allowed",
        },
        "scheduled_enrichment_first_pass": {
            "max_openai_calls": SCHEDULED_FIRST_PASS_PROVIDER_BUDGET[0],
            "max_cloudflare_calls": 0,
            "cloudflare_account_id_sha256": account_sha,
            "max_web_requests": 0, "max_web_requests_per_host": 0,
            "max_local_database_writes": 100,
            "db_write_mode": "local_fixture_writes_allowed",
        },
        "scheduled_local_workers_first_pass": {
            "max_openai_calls": 0, "max_cloudflare_calls": 0,
            "max_web_requests": 0, "max_web_requests_per_host": 0,
            "max_local_database_writes": SCHEDULED_FIRST_PASS_LOCAL_DATABASE_WRITE_BUDGET,
            "db_write_mode": "local_fixture_writes_allowed",
        },
        "scheduled_second_pass_harvest": {
            "max_openai_calls": 0, "max_cloudflare_calls": 0,
            "max_web_requests": SCHEDULED_SECOND_PASS_WEB_BUDGET[0],
            "max_web_requests_per_host": SCHEDULED_SECOND_PASS_WEB_BUDGET[1],
            "max_local_database_writes": 100,
            "db_write_mode": "local_fixture_writes_allowed",
            "effect_phase": "scheduled_second_pass_no_provider",
        },
        "scheduled_second_pass_workers": {
            "max_openai_calls": 0, "max_cloudflare_calls": 0,
            "max_web_requests": 0, "max_web_requests_per_host": 0,
            "max_local_database_writes": 100,
            "db_write_mode": "local_fixture_writes_allowed",
            "effect_phase": "scheduled_second_pass_no_provider",
        },
        "scheduled_second_pass_enrichment": {
            "max_openai_calls": SCHEDULED_SECOND_PASS_PROVIDER_BUDGET[0],
            "max_cloudflare_calls": 0,
            "cloudflare_account_id_sha256": account_sha,
            "max_web_requests": 0, "max_web_requests_per_host": 0,
            "max_local_database_writes": 100,
            "db_write_mode": "local_fixture_writes_allowed",
        },
    }
    budget_specs = effect_phase_specs(phase_specs)
    effects = {
        key: egress_effects_sha256(**common, **spec)
        for key, spec in budget_specs.items()
    }
    result = {
        "base_sha": BASE_SHA,
        "candidate_tree": tree,
        "diff_sha256": patch_sha,
        "changed_paths": path_count,
        "snapshot_sha256": snapshot_sha,
        "local_trial_state_sha256": args.local_trial_state_sha256,
        "selector_sha256": selector_sha,
        "pro_schema_sha256": schema_sha,
        "workflow_sha256": workflow_sha,
        "selected_sources": [row["slug"] for row in selector_obj.get("selected", [])],
        "selected_web_host_map": selected_web_host_map,
        "selected_provider_workloads": selected_provider_workloads,
        "selected_web_hosts": sorted({host for hosts in selected_web_host_map.values() for host in hosts}),
        "excluded_sources": len(selector_obj.get("exclusions", [])),
        "web_hosts": sorted(WEB_HOSTS),
        "cloudflare_account_id_sha256": account_sha,
        "phase_budgets": budget_specs,
        "effect_digests": effects,
        "spend_cap_usd": None,
    }
    print(json.dumps(result, sort_keys=True, separators=(",", ":")) if args.json else json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
