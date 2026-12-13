"""Reject an undersized exact-phase budget before its first transport request."""
from __future__ import annotations

import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).parents[1] / "fg2_local_auth_adapter"))
from fg2_real_external_policy import SCHEDULED_HTTP_REQUESTS_PER_INSTITUTION


PHASES = {
    "first": ("scheduled_harvest_first_pass", "scheduled_enrichment_first_pass"),
    "second": ("scheduled_second_pass_harvest", "scheduled_second_pass_enrichment"),
}


def reject(code: str) -> int:
    print(
        f"phase=fg2_rehearsal_budget_preflight|result=FAIL|code={code}",
        file=sys.stderr,
    )
    return 2


def _limit(spec: dict, key: str) -> int | None:
    value = spec.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def main(argv: list[str]) -> int:
    if len(argv) != 4 or argv[1] not in PHASES:
        return reject("expected_phase_freeze_and_selector")
    phase, freeze_path, selector_path = argv[1], Path(argv[2]), Path(argv[3])
    try:
        freeze = json.loads(freeze_path.read_text(encoding="utf-8"))
        selector = json.loads(selector_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return reject("freeze_or_selector_unreadable")
    if (
        not isinstance(freeze, dict)
        or not isinstance(selector, dict)
        or freeze.get("base_sha") != selector.get("main_sha")
        or not isinstance(selector.get("selected"), list)
    ):
        return reject("freeze_selector_binding_invalid")

    selected = selector["selected"]
    if not selected:
        return reject("selected_cohort_empty")
    institution_ids = []
    seeds = 0
    host_sources: dict[str, set[str]] = {}
    provider_workloads = freeze.get("selected_provider_workloads")
    if not isinstance(provider_workloads, dict):
        return reject("provider_workload_freeze_missing")
    for source in selected:
        if not isinstance(source, dict):
            return reject("selected_source_malformed")
        institution_id = source.get("institution_id")
        seed_urls = source.get("seed_urls")
        if (
            not isinstance(institution_id, str)
            or not institution_id
            or not isinstance(seed_urls, list)
            or not seed_urls
            or any(not isinstance(url, str) for url in seed_urls)
        ):
            return reject("selected_source_identity_or_seeds_invalid")
        institution_ids.append(institution_id.lower())
        frozen_workload = provider_workloads.get(institution_id.lower())
        if (
            not isinstance(frozen_workload, dict)
            or frozen_workload.get("discovery_mode") not in {"hardcoded_urls", "sitemap_bfs"}
            or frozen_workload.get("seed_urls") != seed_urls
        ):
            return reject("provider_workload_profile_or_seed_drift")
        mode = frozen_workload["discovery_mode"]
        demand = len(seed_urls) if mode == "hardcoded_urls" else 10
        if mode == "sitemap_bfs" and frozen_workload.get("max_provider_work_items") != demand:
            return reject("provider_discovery_bound_missing")
        seeds += demand
        source_hosts = set()
        for url in seed_urls:
            try:
                parsed = urlsplit(url)
                host = (parsed.hostname or "").lower()
            except ValueError:
                return reject("selected_seed_url_invalid")
            if parsed.scheme != "https" or not host or parsed.username or parsed.password:
                return reject("selected_seed_url_invalid")
            source_hosts.add(host)
        if not source_hosts:
            return reject("selected_source_host_missing")
        for host in source_hosts:
            host_sources.setdefault(host, set()).add(institution_id.lower())

    if len(set(institution_ids)) != len(institution_ids):
        return reject("selected_source_identity_duplicated")
    approved_hosts = freeze.get("web_hosts")
    if (
        not isinstance(approved_hosts, list)
        or not set(host_sources).issubset(set(approved_hosts))
    ):
        return reject("selected_hosts_outside_effect_freeze")

    budget_specs = freeze.get("phase_budgets")
    if not isinstance(budget_specs, dict):
        return reject("phase_budget_freeze_missing")
    web_phase, provider_phase = PHASES[phase]
    web_spec = budget_specs.get(web_phase)
    provider_spec = budget_specs.get(provider_phase)
    if not isinstance(web_spec, dict) or not isinstance(provider_spec, dict):
        return reject("phase_budget_spec_missing")

    required_web = len(selected) * SCHEDULED_HTTP_REQUESTS_PER_INSTITUTION
    required_host = max(
        len(source_ids) * SCHEDULED_HTTP_REQUESTS_PER_INSTITUTION
        for source_ids in host_sources.values()
    )
    required_providers = seeds
    web_cap = _limit(web_spec, "max_web_requests")
    host_cap = _limit(web_spec, "max_web_requests_per_host")
    openai_cap = _limit(provider_spec, "max_openai_calls")
    cloudflare_cap = _limit(provider_spec, "max_cloudflare_calls")
    if None in {web_cap, host_cap, openai_cap, cloudflare_cap}:
        return reject("phase_budget_value_invalid")
    if web_cap < required_web:
        return reject("web_total_budget_insufficient")
    if host_cap < required_host:
        return reject("web_per_host_budget_insufficient")
    if openai_cap < required_providers:
        return reject("openai_budget_insufficient")
    if cloudflare_cap != 0:
        return reject("cloudflare_disabled")

    print(
        "phase=fg2_rehearsal_budget_preflight|result=PASS"
        + f"|pass={phase}|sources={len(selected)}|seed_entries={seeds}"
        + f"|required_get_starts={required_web}|cap_get_starts={web_cap}"
        + f"|required_per_host={required_host}|cap_per_host={host_cap}"
        + f"|required_provider_work_items={seeds}"
        + f"|primary_provider_cap={openai_cap}|fallback_provider_cap={cloudflare_cap}"
        + "|retries_redirects_included=true|before_first_request=true"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
