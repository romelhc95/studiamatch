"""Apply the retained, one-URL Marketing capture to the validated v8 map."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path


BASE_MAP_SHA256 = "8235f331b8d1dd77dd2a8bfda2ab0e95950e0d8f6c3e047fdd793748957f387c"
FINAL_MAP_SHA256 = "db0203d32a8aa9bfb5858ec3961cdd10bf8fecadc8dfe59b163bcc111b3ea086"
BINDING_SHA256 = "19d32a41333ed218fd568a467e631287f7f87cf61ea60aead00e8dc6a7ca74f7"
V8_BINDING_SHA256 = "4c34477dd98057c103a434f270d0b6c309842baf94c3115ff58d258be34cdb6c"
MARKETING_URL = "https://www.certus.edu.pe/curso/marketing-digital"
MARKETING_URL_SHA256 = "4349a25f5bc8b12d28fe8c67225212205c1f7a9a7a8a6b583fd27e1c07b22392"
BASE_ROUTE_COUNT = 57
FINAL_ROUTE_COUNT = 58
CAPTURE_BINDING = {
    "automatic_redirects_followed": 0,
    "body_bytes": 138004,
    "body_sha256": "d6b804864d17b7709d7fbb80035bef2080bf9f58f95962d943d5fb0f77bbf2ae",
    "cloudflare_calls": 0,
    "content_type": "text/html",
    "database_writes": 0,
    "ledger_sha256": "2297fd2f9b7c298e19727101d21d73461c772e1d20ba961751363533d036188c",
    "marker_sha256": "a5b9e634a65860dfe6dd9bf91298f86b8835abdee3291de58e22a0bd3bb31216",
    "provider_calls": 0,
    "request_count": 1,
    "request_sha256": "a457641faa553d75d0dabadf4b303ac716da605c19b3974d498e0914a50f9d2e",
    "result_sha256": "1f21aad7a5e00226f70e65421c8064524949c1c854af0b5ec5c29b3c526d9332",
    "retries": 0,
    "status": 200,
    "supabase_pro_reads": 0,
    "supabase_pro_writes": 0,
}
CANDIDATE_BINDING = {
    "head": "884e514a8c532952243f4f1d58bab247530af41d",
    "tree": "94fe072f2945b3d24c8d045c6469f61690237851",
}


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _fail(code: str) -> None:
    raise SystemExit(f"phase=fg2_marketing_capture_overlay|result=FAIL|code={code}")


def _read_json(path: Path, code: str) -> tuple[bytes, object]:
    if path.is_symlink() or not path.is_file():
        _fail(code + "_file_invalid")
    try:
        raw = path.read_bytes()
        value = json.loads(raw)
    except (OSError, json.JSONDecodeError):
        _fail(code + "_json_invalid")
    return raw, value


def build_overlay(base_path: Path, final_path: Path, binding_path: Path, output_path: Path) -> dict[str, str | int]:
    base_raw, base = _read_json(base_path, "base_map")
    final_raw, final = _read_json(final_path, "final_map")
    binding_raw, binding = _read_json(binding_path, "binding")

    if _sha(base_raw) != BASE_MAP_SHA256 or _sha(final_raw) != FINAL_MAP_SHA256:
        _fail("map_digest_mismatch")
    if _sha(binding_raw) != BINDING_SHA256:
        _fail("binding_digest_mismatch")
    if not isinstance(base, dict) or not isinstance(final, dict) or not isinstance(binding, dict):
        _fail("input_shape_invalid")

    expected_binding = {
        "schema_version": 1,
        "added_exact_url": MARKETING_URL,
        "added_url_sha256": MARKETING_URL_SHA256,
        "base_capture_map_binding_sha256": V8_BINDING_SHA256,
        "base_response_map_sha256": BASE_MAP_SHA256,
        "candidate": CANDIDATE_BINDING,
        "capture": CAPTURE_BINDING,
        "effects_during_map_merge": {
            "cloudflare_calls": 0,
            "database_writes": 0,
            "external_http_gets": 0,
            "pro_accesses": 0,
            "provider_calls": 0,
        },
        "merged_response_map_sha256": FINAL_MAP_SHA256,
        "route_count_after": FINAL_ROUTE_COUNT,
        "route_count_before": BASE_ROUTE_COUNT,
        "status_or_body_invented": False,
    }
    if binding != expected_binding:
        _fail("capture_binding_invalid")
    if len(base) != BASE_ROUTE_COUNT or len(final) != FINAL_ROUTE_COUNT:
        _fail("route_count_invalid")
    if set(final) - set(base) != {MARKETING_URL}:
        _fail("added_route_inventory_invalid")
    if any(final.get(url) != value for url, value in base.items()):
        _fail("base_routes_changed")

    route = final.get(MARKETING_URL)
    if not isinstance(route, dict):
        _fail("marketing_route_missing")
    body = route.get("body")
    if (
        route.get("status") != 200
        or route.get("content_type") != "text/html"
        or route.get("final_url") != MARKETING_URL
        or route.get("headers", {}) != {}
        or route.get("certus_capture") is not True
        or not isinstance(body, str)
        or len(body.encode("utf-8")) != CAPTURE_BINDING["body_bytes"]
        or _sha(body.encode("utf-8")) != CAPTURE_BINDING["body_sha256"]
    ):
        _fail("marketing_response_not_bound")

    if output_path.exists() or output_path.is_symlink():
        _fail("output_already_exists")
    fd = os.open(output_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as output:
        output.write(final_raw)
        output.flush()
        os.fsync(output.fileno())
    return {
        "routes_before": len(base),
        "routes_after": len(final),
        "map_sha256": FINAL_MAP_SHA256,
        "binding_sha256": BINDING_SHA256,
        "added_url_sha256": MARKETING_URL_SHA256,
        "body_sha256": CAPTURE_BINDING["body_sha256"],
        "body_bytes": CAPTURE_BINDING["body_bytes"],
    }


def main(argv: list[str]) -> int:
    if len(argv) != 5:
        _fail("usage_invalid")
    result = build_overlay(*(Path(value) for value in argv[1:]))
    print(
        "phase=fg2_marketing_capture_overlay|result=PASS"
        f"|routes={result['routes_before']}->{result['routes_after']}"
        f"|map_sha256={result['map_sha256']}|binding_sha256={result['binding_sha256']}"
        f"|added_url_sha256={result['added_url_sha256']}|body_sha256={result['body_sha256']}"
        f"|body_bytes={result['body_bytes']}|external_http=0|providers=0|pro=0|db_writes=0"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
