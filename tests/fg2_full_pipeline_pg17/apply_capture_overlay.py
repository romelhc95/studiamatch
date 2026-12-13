"""Apply the digest-bound, offline W2/R3 replay additions to a private base map."""
from __future__ import annotations
import hashlib
import json
import os
import sys
from pathlib import Path

BASE_MAP_SHA = "6cb6fe1bb1bee0b963200776b54ddc2a613032c550d610be070e07947f2e0ef2"
EXTENDED_MAP_SHA = "8235f331b8d1dd77dd2a8bfda2ab0e95950e0d8f6c3e047fdd793748957f387c"
BINDING_SHA = "4c34477dd98057c103a434f270d0b6c309842baf94c3115ff58d258be34cdb6c"
HEAD = "21ed18fa35e61d8d170ca35e9275cc45dfcb1083"
TREE = "d273525148b74a4af4cf91a0b0777ebe1586faee"
R3_URL = "https://www.certus.edu.pe/carrera/administracion-gestion-comercial/"
W2_URLS = [
 "https://www.certus.edu.pe/carrera/diseno-desarrollo-software/",
 "https://www.certus.edu.pe/curso/marketing-digital-y-comercio-electronico/",
 "https://www.certus.edu.pe/carrera/marketing/",
 "https://www.certus.edu.pe/carrera/publicidad/",
 "https://www.certus.edu.pe/carrera/administracion-de-negocios-bancarios-y-financieros/",
]

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def fail(code: str):
    raise SystemExit("phase=fg2_replay_capture_overlay|result=FAIL|code=" + code)

def read(path: Path):
    if path.is_symlink() or not path.is_file():
        fail("input_file_invalid")
    raw = path.read_bytes()
    try:
        return raw, json.loads(raw)
    except json.JSONDecodeError:
        fail("input_json_invalid")

def main() -> int:
    if len(sys.argv) != 5:
        fail("usage_invalid")
    base_path, extended_path, binding_path, output_path = map(Path, sys.argv[1:])
    base_raw, base = read(base_path)
    extended_raw, extended = read(extended_path)
    binding_raw, binding = read(binding_path)
    if sha(base_raw) != BASE_MAP_SHA or sha(extended_raw) != EXTENDED_MAP_SHA or sha(binding_raw) != BINDING_SHA:
        fail("pinned_digest_mismatch")
    if not isinstance(base, dict) or not isinstance(extended, dict) or not isinstance(binding, dict):
        fail("map_shape_invalid")
    if (
        binding.get("schema_version") != 1
        or binding.get("candidate") != {"head": HEAD, "tree": TREE}
        or binding.get("base_response_map_sha256") != BASE_MAP_SHA
        or binding.get("base_supplement_manifest_sha256") != "0d92b0dd0cd7ea79971249f571d1c2dba06af28f2c952379721ef89be98c0c1e"
        or binding.get("merged_response_map_sha256") != EXTENDED_MAP_SHA
        or binding.get("route_count_before") != 51
        or binding.get("route_count_after") != 57
        or binding.get("certus_routes_added") != 6
        or binding.get("status_or_body_invented") is not False
        or binding.get("redirects_followed") != 0
        or binding.get("automatic_retries") != 0
        or binding.get("external_http_during_merge") != 0
        or binding.get("provider_calls_during_merge") != 0
        or binding.get("pro_accesses_during_merge") != 0
        or binding.get("database_writes_during_merge") != 0
    ):
        fail("binding_identity_or_effects_invalid")
    r3 = binding.get("r3_capture")
    w2 = binding.get("w2_capture")
    if not isinstance(r3, dict) or not isinstance(w2, dict):
        fail("capture_sources_missing")
    expected_r3 = {
        "source": "authorized_r3_single_capture",
        "request_sha256": "f49694638d8a3304f37e070a18bd72141f64ae379700149876fad011671ee06c",
        "result_sha256": "44d7f0e94f119aa1717f25e9638d5d2b5d00e08880a499ed228f7a1a9582d11f",
        "ledger_sha256": "d82a301064d8a8b32e936796080badf79702e90957574d5c37cd71a2d8875312",
        "marker_sha256": "c275c450d90bb0aec9a9fcec00a3419be35f190c4236a8c935d95ebe54655c6d",
        "supplement_sha256": "eba366240f33c669490aba00b6e0d71480af79b8e9588ef64dfd8e28fbec510e",
        "url": R3_URL,
        "url_sha256": "3a12a4dbc456366a4d2982cf2c9b4df1cf87efa65b7b67507b529e5fcc58d2ab",
        "status": 200,
        "body_bytes": 190737,
        "body_sha256": "0143369fcf1ca6dc2a317ec89b8fb452641fc49507f2747e12ae63a80d9c1b42",
    }
    if r3 != expected_r3:
        fail("r3_binding_invalid")
    expected_w2_core = {
        "source": "authorized_w2_five_route_capture",
        "request_sha256": "c6dd4bc2ec9b508c5d2ef460210e307b2c2ab4250bd9c8b44004abefaadb7240",
        "result_sha256": "8b13b65f6fcc04054f9372c9d0d28d47467e08fa00eae4b5fb4208615633d0ab",
        "ledger_sha256": "19816b85bcd26f7eba429ce6a5d7a98ded6c33946c5422918456c07853bdf75d",
        "marker_sha256": "305aaad343e26f6db7cd8ca14ee6b001b1919b2cd231ddf851358fb77402f80d",
        "source_response_map_sha256": BASE_MAP_SHA,
        "terminal_outcome": "completed_with_terminal_route_errors",
        "request_count": 5,
        "retries": 0,
        "automatic_redirects_followed": 0,
        "provider_calls": 0,
        "cloudflare_calls": 0,
        "database_writes": 0,
        "supabase_pro_reads": 0,
        "supabase_pro_writes": 0,
        "bytes_captured": 565174,
    }
    if any(w2.get(k) != v for k,v in expected_w2_core.items()) or not isinstance(w2.get("routes"), list) or len(w2["routes"]) != 5:
        fail("w2_binding_invalid")
    if len(base) != 51 or len(extended) != 57 or any(extended.get(k) != v for k,v in base.items()):
        fail("base_map_not_preserved")
    expected_urls = {R3_URL, *W2_URLS}
    new_urls = set(extended) - set(base)
    if new_urls != expected_urls:
        fail("route_addition_inventory_invalid")
    routes = {R3_URL: r3, **{row.get("url"): row for row in w2["routes"]}}
    if set(routes) != expected_urls:
        fail("route_binding_inventory_invalid")
    for url in expected_urls:
        route = extended.get(url)
        meta = routes[url]
        if not isinstance(route, dict) or route.get("final_url") != url or route.get("certus_capture") is not True:
            fail("route_metadata_invalid")
        if route.get("status") != meta.get("status") or route.get("content_type") != "text/html":
            fail("route_status_content_type_mismatch")
        if route.get("status") == 200:
            body = route.get("body")
            if not isinstance(body, str) or not body:
                fail("captured_body_missing")
            body_raw = body.encode("utf-8")
            if len(body_raw) != meta.get("body_bytes") or sha(body_raw) != meta.get("body_sha256"):
                fail("captured_body_digest_mismatch")
            if "location" in route.get("headers", {}):
                fail("captured_success_has_redirect_header")
        elif route.get("status") == 301:
            location = meta.get("location")
            if (
                not isinstance(location, str) or meta.get("body_captured") is not False
                or meta.get("location_sha256") != sha(location.encode("utf-8"))
                or route.get("body") != ""
                or route.get("headers") != {"location": location}
            ):
                fail("terminal_redirect_binding_invalid")
        else:
            fail("unexpected_route_status")
    if output_path.exists() or output_path.is_symlink():
        fail("output_exists")
    fd = os.open(output_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(extended_raw)
        stream.flush()
        os.fsync(stream.fileno())
    print(
        "phase=fg2_replay_capture_overlay|result=PASS"
        f"|base_routes=51|extended_routes=57|added=6|capture_map_sha256={EXTENDED_MAP_SHA}"
        f"|binding_sha256={BINDING_SHA}|r3_valid=1|w2_200=3|w2_301_terminal=2"
        "|redirects_followed=0|external_http=0|providers=0|pro=0|db_writes=0"
    )
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
