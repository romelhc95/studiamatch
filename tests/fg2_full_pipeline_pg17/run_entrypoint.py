"""Restore one serialized Actions-style manifest, then execute a real CLI."""

from __future__ import annotations

import base64
import hashlib
import importlib
import json
from datetime import datetime, timezone
from urllib.parse import urlsplit
import os
import runpy
import sys
from pathlib import Path


def restore_manifest() -> None:
    encoded = os.environ.get("FG2_COHORT_MANIFEST_B64")
    expected = os.environ.get("FG2_COHORT_MANIFEST_SHA256")
    workflow_binding = bool(encoded or expected)
    if not workflow_binding:
        encoded = os.environ.get("FG2_FIXTURE_MANIFEST_B64")
        expected = os.environ.get("FG2_FIXTURE_MANIFEST_SHA256")
    elif any(name in os.environ for name in (
        "FG2_FIXTURE_MANIFEST_B64", "FG2_FIXTURE_MANIFEST_SHA256", "FG2_FIXTURE_RESTORED_MANIFEST"
    )):
        raise SystemExit("phase=manifest_restore|result=FAIL|code=fixture_route_with_workflow_binding")
    if not encoded and not expected:
        target_script = Path(sys.argv[1]).name if len(sys.argv) > 1 else ""
        if os.environ.get("FG2_COHORT_SCOPED") == "true" and target_script != "master_orchestrator.py":
            raise SystemExit("phase=manifest_restore|result=FAIL|code=missing_workflow_binding")
        return
    if not encoded or not expected:
        raise SystemExit("phase=manifest_restore|result=FAIL|code=missing_binding")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError):
        raise SystemExit("phase=manifest_restore|result=FAIL|code=invalid_base64") from None
    actual = hashlib.sha256(raw).hexdigest()
    if actual != expected.lower():
        raise SystemExit("phase=manifest_restore|result=FAIL|code=digest_mismatch")
    if workflow_binding:
        target = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "fg2-cohort-manifest.json"
    else:
        target = Path(os.environ.get("FG2_FIXTURE_RESTORED_MANIFEST", "/tmp/fg2-cohort-manifest.json"))
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    target.write_bytes(raw)
    print(f"phase=manifest_restore|result=PASS|binding={'workflow' if workflow_binding else 'test_fixture'}|sha256={actual}")


def export_manifest_for_host() -> None:
    target = os.environ.get("FG2_LOCAL_SCHEDULE_EXPORT_MANIFEST")
    if not target and os.environ.get("FG2_COHORT_SCOPED") != "true":
        target = os.environ.get("FG2_FIXTURE_EXPORT_MANIFEST")
    if not target:
        return
    if target != "/run/fg2-cohort-manifest.json":
        raise SystemExit("phase=manifest_export|result=FAIL|code=unexpected_path")
    try:
        os.chmod(target, 0o644)
    except OSError:
        raise SystemExit("phase=manifest_export|result=FAIL|code=chmod_failed") from None
    print("phase=manifest_export|result=PASS|binding=local_workflow_handoff|mode=0644")


def assert_current_selection(plan: dict, rows: list[dict], allowed_hosts: set[str]) -> None:
    """Compare the actual runtime selection before the master starts any worker."""
    def binding(items, runtime=False):
        return [(
            str(x.get("id" if runtime else "institution_id", "")).lower(),
            x.get("_controlled_profile_sha256" if runtime else "profile_sha256"),
            x.get("_controlled_seed_sha256" if runtime else "seed_sha256"),
            x.get("_controlled_seed_urls" if runtime else "seed_urls"),
        ) for x in items]
    if binding(plan.get("selected", [])) != binding(rows, True):
        raise SystemExit("phase=selection_pre_egress|result=FAIL|code=natural_selection_drift")
    for row in rows:
        for url in row.get("_controlled_seed_urls", []):
            if urlsplit(url).hostname not in allowed_hosts:
                raise SystemExit("phase=selection_pre_egress|result=FAIL|code=host_not_authorized")
    print("phase=selection_pre_egress|result=PASS|clock=runtime_current|external_requests=0")


def explicit_fixture_selector_context() -> tuple[datetime, dict]:
    """Load the exact as-of already bound into an offline selector artifact."""
    if (
        os.environ.get("FG2_FIXTURE_SELECTOR_CLOCK_MODE") != "explicit_as_of"
        or os.environ.get("FG2_OFFLINE_FULL_REHEARSAL") != "1"
        or os.environ.get("FG2_LOCAL_FIXTURE_PROFILE_ONLY") != "1"
        or os.environ.get("FG2_REAL_SERVICE_REHEARSAL") == "1"
        or os.environ.get("FG2_REAL_EGRESS_MODE") == "1"
        or os.environ.get("FG2_OFFLINE_REQUIRE_RETAINED_CAPTURE_REPLAY") != "1"
        or os.environ.get("GITHUB_EVENT_NAME") != "schedule"
        or os.environ.get("GITHUB_REF") != "refs/heads/main"
    ):
        raise SystemExit("phase=selection_pre_egress|result=FAIL|code=fixture_clock_not_offline_scoped")
    selector_path = os.environ.get("FG2_FIXTURE_EXPECTED_SELECTOR", "")
    source = Path(selector_path)
    if not source.is_absolute() or source.is_symlink() or not source.is_file():
        raise SystemExit("phase=selection_pre_egress|result=FAIL|code=fixture_selector_path_invalid")
    try:
        plan = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise SystemExit("phase=selection_pre_egress|result=FAIL|code=fixture_selector_unreadable") from None
    clock = plan.get("fixture_clock") if isinstance(plan, dict) else None
    requested = os.environ.get("FG2_FIXTURE_SELECTOR_AS_OF", "")
    if (
        not isinstance(clock, dict)
        or clock.get("mode") != "fixture_three_day_window_after_previous_selected_harvest"
        or not isinstance(clock.get("as_of"), str)
        or requested != clock.get("as_of")
    ):
        raise SystemExit("phase=selection_pre_egress|result=FAIL|code=fixture_selector_clock_binding_mismatch")
    try:
        as_of = datetime.fromisoformat(requested.replace("Z", "+00:00"))
    except ValueError:
        raise SystemExit("phase=selection_pre_egress|result=FAIL|code=fixture_selector_clock_invalid") from None
    if as_of.tzinfo is None or as_of.utcoffset() != timezone.utc.utcoffset(as_of):
        raise SystemExit("phase=selection_pre_egress|result=FAIL|code=fixture_selector_clock_not_utc")
    return as_of, plan


def assert_fixture_expected_selection(plan: dict, rows: list[dict]) -> None:
    """Fail before harvest if runtime selection differs from the captured plan."""
    selected = plan.get("selected") if isinstance(plan, dict) else None
    if not isinstance(selected, list) or not selected:
        raise SystemExit("phase=selection_pre_egress|result=FAIL|code=fixture_selector_sources_missing")

    def expected_binding(items):
        return [
            (
                str(item.get("institution_id") or "").lower(),
                item.get("slug"),
                item.get("profile_sha256"),
                item.get("seed_sha256"),
                item.get("seed_urls"),
            )
            for item in items
        ]

    def runtime_binding(items):
        return [
            (
                str(item.get("id") or "").lower(),
                item.get("slug"),
                item.get("_controlled_profile_sha256"),
                item.get("_controlled_seed_sha256"),
                item.get("_controlled_seed_urls"),
            )
            for item in items
        ]

    if expected_binding(selected) != runtime_binding(rows):
        raise SystemExit("phase=selection_pre_egress|result=FAIL|code=natural_selection_drift")
    clock = plan.get("fixture_clock") if isinstance(plan, dict) else None
    as_of = clock.get("as_of", "not_applicable") if isinstance(clock, dict) else "not_applicable"
    print(
        "phase=selection_pre_egress|result=PASS|clock=explicit_as_of"
        f"|selected_sources={len(rows)}|as_of={as_of}"
        "|external_requests=0"
    )


def write_fixture_selection_evidence(plan: dict, rows: list[dict]) -> None:
    """Persist a private, pre-egress binding after the natural selector matches."""
    destination_text = os.environ.get("FG2_FIXTURE_SELECTOR_EVIDENCE_PATH", "")
    selector_text = os.environ.get("FG2_FIXTURE_EXPECTED_SELECTOR", "")
    destination = Path(destination_text)
    selector_path = Path(selector_text)
    if (
        not destination.is_absolute()
        or destination.is_symlink()
        or destination.exists()
        or not selector_path.is_absolute()
        or selector_path.is_symlink()
        or not selector_path.is_file()
    ):
        raise SystemExit("phase=selection_pre_egress_evidence|result=FAIL|code=output_or_selector_path_invalid")
    clock = plan.get("fixture_clock")
    planned_selected = plan.get("selected")
    selected_ids = [str(row.get("id") or "").lower() for row in rows]
    planned_ids = [
        str(row.get("institution_id") or "").lower()
        for row in planned_selected
        if isinstance(row, dict)
    ] if isinstance(planned_selected, list) else []
    if (
        not isinstance(clock, dict)
        or not isinstance(clock.get("as_of"), str)
        or clock.get("as_of") != plan.get("selector_profile_snapshot_at")
        or not selected_ids
        or selected_ids != planned_ids
        or any(not value for value in selected_ids)
        or len(set(selected_ids)) != len(selected_ids)
    ):
        raise SystemExit("phase=selection_pre_egress_evidence|result=FAIL|code=runtime_selection_identity_invalid")
    selector_sha = hashlib.sha256(selector_path.read_bytes()).hexdigest()
    binding_payload = {
        "as_of": clock["as_of"],
        "schema_version": 2,
        "selected_source_ids": selected_ids,
        "selector_sha256": selector_sha,
    }
    binding_raw = json.dumps(
        binding_payload, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    evidence = {
        "schema_version": 2,
        "result": "PASS",
        "clock_mode": "explicit_as_of",
        "external_requests": 0,
        "as_of": clock["as_of"],
        "selected_source_ids": selected_ids,
        "selector_sha256": selector_sha,
        "selection_binding_algorithm": "sha256-canonical-json-v1",
        "selection_binding_sha256": hashlib.sha256(binding_raw).hexdigest(),
    }
    raw = (json.dumps(evidence, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
    try:
        fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except OSError:
        raise SystemExit("phase=selection_pre_egress_evidence|result=FAIL|code=output_create_failed") from None
    with os.fdopen(fd, "wb") as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    print(
        "phase=selection_pre_egress_evidence|result=PASS|schema=2"
        f"|selected_sources={len(selected_ids)}|selector_sha256={selector_sha}"
        "|external_requests=0|mode=0600"
    )


def install_fixture_public_dns_map(namespace: dict):
    """Resolve only the synthetic E2E origin to a known public address, offline."""
    origin = os.environ.get("FG2_FIXTURE_SAFE_PUBLIC_ORIGIN")
    if not origin:
        return lambda: None
    if origin != "https://synthetic-alias.example":
        raise SystemExit("phase=fixture_public_dns_map|result=FAIL|code=unexpected_origin")
    integrity_ping = importlib.import_module("integrity_ping")
    original_resolver = integrity_ping.resolve_public_host
    synthetic_ip = "93.184.216.34"

    def resolve_fixture_or_public_host(host, budget=None):
        if str(host).lower() == "synthetic-alias.example":
            if not integrity_ping.is_safe_public_ip(synthetic_ip):
                raise integrity_ping.ProbeFailure("dns_resolution", "unsafe_dns_answer")
            return [synthetic_ip]
        return original_resolver(host, budget=budget)

    integrity_ping.resolve_public_host = resolve_fixture_or_public_host
    is_safe_public_url = namespace.get("is_safe_public_url")
    if (
        not callable(is_safe_public_url)
        or not is_safe_public_url(f"{origin}/programas/oferta/")
        or is_safe_public_url(f"http://{origin.removeprefix('https://')}/programas/oferta/")
        or is_safe_public_url(f"{origin.replace('://', '://user@')}/programas/oferta/")
        or is_safe_public_url("https://127.0.0.1/programas/oferta/")
    ):
        integrity_ping.resolve_public_host = original_resolver
        raise SystemExit("phase=fixture_public_dns_map|result=FAIL|code=url_guard_regression")
    print(
        "phase=fixture_public_dns_map|result=PASS|host=synthetic-alias.example|"
        "resolver=offline_public_ip|url_shape_negatives=3"
    )

    def restore_resolver():
        integrity_ping.resolve_public_host = original_resolver

    return restore_resolver


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("phase=entrypoint|result=FAIL|code=missing_target")
    restore_manifest()
    script = sys.argv[1]
    args = sys.argv[2:]
    # Match ``python /path/to/script.py`` semantics used by Actions: Python
    # adds the entrypoint directory to sys.path. ``runpy.run_path`` does not.
    script_path = Path(script).resolve()
    if str(script_path.parent) not in sys.path:
        sys.path.insert(0, str(script_path.parent))
    sys.argv = [script, *args]
    try:
        if (
            script_path.name == "sync_vector_worker.py"
            and os.environ.get("FG2_FIXTURE_PROVIDER_ADAPTER") == "1"
        ):
            # The fixture must exercise the candidate's real CLI and main()
            # while allowing its explicitly synthetic provider result to pass
            # the production provenance guard. runpy's __main__ namespace is
            # distinct from the module patched by sitecustomize, so load the
            # same entrypoint without auto-running it, set the fixture-only
            # class attribute in that namespace, then invoke its real main().
            namespace = runpy.run_path(str(script_path), run_name="fg2_fixture_entrypoint")
            worker_class = namespace.get("SyncVectorWorker")
            entrypoint_main = namespace.get("main")
            if worker_class is None or not callable(entrypoint_main):
                raise SystemExit("phase=entrypoint|result=FAIL|code=sync_fixture_entrypoint_unavailable")
            worker_class._fg2_fixture_provider_allowed = True
            restore_public_dns = install_fixture_public_dns_map(namespace)
            try:
                entrypoint_main()
            finally:
                restore_public_dns()
        elif (
            script_path.name == "master_orchestrator.py"
            and os.environ.get("FG2_FIXTURE_SELECTOR_CLOCK_MODE") == "explicit_as_of"
        ):
            as_of, plan = explicit_fixture_selector_context()
            namespace = runpy.run_path(str(script_path), run_name="fg2_fixture_explicit_selector_clock")
            entrypoint = namespace["main"]
            original = entrypoint.__globals__["get_institutions"]

            def select_at_bound_as_of(*args, **kwargs):
                if kwargs.get("now") not in (None, as_of):
                    raise SystemExit("phase=selection_pre_egress|result=FAIL|code=fixture_selector_clock_override_conflict")
                kwargs["now"] = as_of
                rows = original(*args, **kwargs)
                assert_fixture_expected_selection(plan, rows)
                write_fixture_selection_evidence(plan, rows)
                return rows

            entrypoint.__globals__["get_institutions"] = select_at_bound_as_of
            raise SystemExit(entrypoint())
        elif script_path.name == "master_orchestrator.py" and os.environ.get("FG2_REAL_EGRESS_MODE") == "1":
            plan = json.loads(Path(os.environ["FG2_291_SELECTOR"]).read_text())
            allowed = set(os.environ["FG2_REAL_WEB_HOSTS"].split(","))
            namespace = runpy.run_path(str(script_path), run_name="fg2_local_master")
            entrypoint = namespace["main"]
            original = entrypoint.__globals__["get_institutions"]
            def guarded_selection(*args, **kwargs):
                rows = original(*args, **kwargs)
                assert_current_selection(plan, rows, allowed)
                return rows
            entrypoint.__globals__["get_institutions"] = guarded_selection
            raise SystemExit(entrypoint())
        elif (
            script_path.name == "master_orchestrator.py"
            and os.environ.get("FG2_FIXTURE_SITEMAP_WINDOW_CLOCK") == "later"
            and os.environ.get("FG2_FIXTURE_PROVIDER_ADAPTER") == "1"
        ):
            from datetime import datetime, timedelta, timezone

            namespace = runpy.run_path(str(script_path), run_name="fg2_fixture_sitemap_window")
            entrypoint = namespace["main"]
            selector = entrypoint.__globals__["get_institutions"]

            def select_in_later_window(*args, **kwargs):
                kwargs["now"] = datetime.now(timezone.utc) + timedelta(days=4)
                return selector(*args, **kwargs)

            entrypoint.__globals__["get_institutions"] = select_in_later_window
            raise SystemExit(entrypoint())
        else:
            runpy.run_path(str(script_path), run_name="__main__")
    except SystemExit as exc:
        if exc.code not in (None, 0):
            raise
        export_manifest_for_host()
        raise
    else:
        export_manifest_for_host()


if __name__ == "__main__":
    main()
