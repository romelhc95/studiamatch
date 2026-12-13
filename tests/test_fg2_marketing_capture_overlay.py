from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest


SCRIPT = Path(__file__).parent / "fg2_full_pipeline_pg17" / "apply_marketing_capture_overlay.py"
SPEC = importlib.util.spec_from_file_location("apply_marketing_capture_overlay", SCRIPT)
assert SPEC and SPEC.loader
OVERLAY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(OVERLAY)


def _raw(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def _sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, body: str = "retained marketing page"):
    base = {
        "https://www.certus.edu.pe/curso/marketing-digital-y-comercio-electronico/": {
            "body": "",
            "content_type": "text/html",
            "final_url": "https://www.certus.edu.pe/curso/marketing-digital-y-comercio-electronico/",
            "headers": {"location": "https://www.certus.edu.pe/curso/marketing-digital"},
            "status": 301,
        }
    }
    final = {
        **base,
        OVERLAY.MARKETING_URL: {
            "body": body,
            "content_type": "text/html",
            "final_url": OVERLAY.MARKETING_URL,
            "certus_capture": True,
            "status": 200,
        },
    }
    body_raw = body.encode()
    capture = {
        "automatic_redirects_followed": 0,
        "body_bytes": len(body_raw),
        "body_sha256": _sha(body_raw),
        "cloudflare_calls": 0,
        "content_type": "text/html",
        "database_writes": 0,
        "ledger_sha256": "ledger-fixture",
        "marker_sha256": "marker-fixture",
        "provider_calls": 0,
        "request_count": 1,
        "request_sha256": "request-fixture",
        "result_sha256": "result-fixture",
        "retries": 0,
        "status": 200,
        "supabase_pro_reads": 0,
        "supabase_pro_writes": 0,
    }
    base_raw = _raw(base)
    final_raw = _raw(final)
    binding = {
        "schema_version": 1,
        "added_exact_url": OVERLAY.MARKETING_URL,
        "added_url_sha256": _sha(OVERLAY.MARKETING_URL.encode()),
        "base_capture_map_binding_sha256": "v8-binding-fixture",
        "base_response_map_sha256": _sha(base_raw),
        "candidate": {"head": "capture-source-head", "tree": "capture-source-tree"},
        "capture": capture,
        "effects_during_map_merge": {
            "cloudflare_calls": 0,
            "database_writes": 0,
            "external_http_gets": 0,
            "pro_accesses": 0,
            "provider_calls": 0,
        },
        "merged_response_map_sha256": _sha(final_raw),
        "route_count_after": 2,
        "route_count_before": 1,
        "status_or_body_invented": False,
    }
    binding_raw = _raw(binding)

    monkeypatch.setattr(OVERLAY, "BASE_MAP_SHA256", _sha(base_raw))
    monkeypatch.setattr(OVERLAY, "FINAL_MAP_SHA256", _sha(final_raw))
    monkeypatch.setattr(OVERLAY, "BINDING_SHA256", _sha(binding_raw))
    monkeypatch.setattr(OVERLAY, "V8_BINDING_SHA256", "v8-binding-fixture")
    monkeypatch.setattr(OVERLAY, "MARKETING_URL_SHA256", _sha(OVERLAY.MARKETING_URL.encode()))
    monkeypatch.setattr(OVERLAY, "BASE_ROUTE_COUNT", 1)
    monkeypatch.setattr(OVERLAY, "FINAL_ROUTE_COUNT", 2)
    monkeypatch.setattr(OVERLAY, "CAPTURE_BINDING", capture)
    monkeypatch.setattr(OVERLAY, "CANDIDATE_BINDING", binding["candidate"])

    base_path = tmp_path / "base.json"
    final_path = tmp_path / "final.json"
    binding_path = tmp_path / "binding.json"
    base_path.write_bytes(base_raw)
    final_path.write_bytes(final_raw)
    binding_path.write_bytes(binding_raw)
    return base_path, final_path, binding_path, final


def test_applies_one_exact_marketing_route_and_preserves_v8_base(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    base_path, final_path, binding_path, expected = _fixture(tmp_path, monkeypatch)
    output = tmp_path / "output.json"

    result = OVERLAY.build_overlay(base_path, final_path, binding_path, output)

    assert json.loads(output.read_text()) == expected
    assert result["routes_before"] == 1
    assert result["routes_after"] == 2
    assert result["map_sha256"] == _sha(final_path.read_bytes())


def test_rejects_body_tampering_even_when_outer_map_and_binding_hashes_are_recomputed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base_path, final_path, binding_path, _ = _fixture(tmp_path, monkeypatch)
    final = json.loads(final_path.read_text())
    final[OVERLAY.MARKETING_URL]["body"] = "tampered body"
    final_raw = _raw(final)
    binding = json.loads(binding_path.read_text())
    binding["merged_response_map_sha256"] = _sha(final_raw)
    binding_raw = _raw(binding)
    final_path.write_bytes(final_raw)
    binding_path.write_bytes(binding_raw)
    monkeypatch.setattr(OVERLAY, "FINAL_MAP_SHA256", _sha(final_raw))
    monkeypatch.setattr(OVERLAY, "BINDING_SHA256", _sha(binding_raw))
    output = tmp_path / "output.json"

    with pytest.raises(SystemExit, match="marketing_response_not_bound"):
        OVERLAY.build_overlay(base_path, final_path, binding_path, output)
    assert not output.exists()


def test_rejects_modified_existing_v8_route(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    base_path, final_path, binding_path, final = _fixture(tmp_path, monkeypatch)
    base = json.loads(base_path.read_text())
    final[next(iter(base))]["status"] = 200
    base_raw = _raw(base)
    final_raw = _raw(final)
    binding = json.loads(binding_path.read_text())
    binding["base_response_map_sha256"] = _sha(base_raw)
    binding["merged_response_map_sha256"] = _sha(final_raw)
    binding_raw = _raw(binding)
    final_path.write_bytes(final_raw)
    binding_path.write_bytes(binding_raw)
    monkeypatch.setattr(OVERLAY, "FINAL_MAP_SHA256", _sha(final_raw))
    monkeypatch.setattr(OVERLAY, "BINDING_SHA256", _sha(binding_raw))
    output = tmp_path / "output.json"

    with pytest.raises(SystemExit, match="base_routes_changed"):
        OVERLAY.build_overlay(base_path, final_path, binding_path, output)
    assert not output.exists()


def test_shell_chains_marketing_overlay_only_after_validated_v8_overlay() -> None:
    include = (SCRIPT.parent / "offline_current_snapshot_rehearsal.inc.sh").read_text(encoding="utf-8")
    prepare = include.split("offline_prepare_response_map() {", 1)[1].split("\noffline_manifest_count()", 1)[0]

    assert "FG2_OFFLINE_MARKETING_CAPTURE_MAP_SHA256" in prepare
    assert OVERLAY.FINAL_MAP_SHA256 in prepare
    assert OVERLAY.BINDING_SHA256 in prepare
    assert "apply_marketing_capture_overlay.py" in prepare
    assert "--network none" in prepare
    assert "retained_capture_v7_plus_validated_c6dd_v8_plus_authorized_marketing_v9" in prepare
    assert prepare.index("response-map-v8.json") < prepare.index("response-map-v9.json")
