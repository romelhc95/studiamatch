"""Restore one serialized Actions-style manifest, then execute a real CLI."""

from __future__ import annotations

import base64
import hashlib
import importlib
import json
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
