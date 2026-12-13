"""Fail-closed binding for retained web captures and their replay inputs."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit, urlunsplit


CAPTURE_MAP_SHA256 = "6cb6fe1bb1bee0b963200776b54ddc2a613032c550d610be070e07947f2e0ef2"
CERTUS_V4_SUPPLEMENT_MANIFEST_SHA256 = "30bc892eb87dac674bc0346bb326ef27338a108735da8d46ac7f73660c8b5e4f"
CAPTURE_SUPPLEMENT_MANIFEST_SHA256 = "0d92b0dd0cd7ea79971249f571d1c2dba06af28f2c952379721ef89be98c0c1e"
ALIAS_DECISION_MANIFEST_SHA256 = "6ba361762ab92005f8651f5862d7a5d453e311b9707802b64a3e48144a255bf9"
MARKETING_FIXTURE_DECISION_MANIFEST_SHA256 = "42001563d4b39e7d3508797ee94e567b5d5dc05081c0e1da4726f0af62edf0a0"
SITEMAP_URL = "https://www.certus.edu.pe/sitemap.xml"
SITEMAP_BODY_SHA256 = "4b51f6f30171712be0eb3d1f0431f45ecdc91d5570481bc362902df4423b19b7"
SITEMAP_BODY_BYTES = 11693
REPEATED_URL = "https://www.certus.edu.pe/curso/certificacion-cajero-financiero-y-comercial/"
REPEATED_BODY_SHA256S = (
    "c1971e2de76f3cdd1442183b65d23b2ea199bd13b924f85e178ce75fbafcf080",
    "50b5d1206ebd5973d617b629d1c7dd8bda84d38bdfef1773dea3e975add86ce5",
)
ALLOWED_HOSTS = {
    "educacioncontinua.cibertec.edu.pe",
    "www.newhorizons.edu.pe",
    "www.ulima.edu.pe",
    "posgrado.utec.edu.pe",
    "www.certus.edu.pe",
}
EXPECTED_ROUTE_KEYS = 51
EXPECTED_CERTUS_ROUTE_KEYS = 20
EXPECTED_CERTUS_CAPTURED_ROUTE_KEYS = 12
CERTUS_CAPTURED_TREE = "90574c62a0e55fad918797b6fa84e4c98669fbab"
CERTUS_SOURCE_REQUEST_SHA256 = "cbadb0c8ca2c94dc4c80f91b291984cbd9067d5482d7465ab64338eb29d4b33c"
CERTUS_SOURCE_LEDGER_SHA256 = "1eb741527fcbce930e42eac8448f43d562207cb228d6788f3ea78f1bae3e3498"
CERTUS_NEW_ROUTE_SHA256 = "d37083fa30ad1224ad5528928c0c04060c1d8228fe38e981cb0e188e96d24e73"
CERTUS_SUPPLEMENT_SHA256 = "f0e5889bc9cfbe94d6b71386281998a8fe01006b819bd3ee0b81680488c5db10"
ADMIN_ROUTE_REQUEST_SHA256 = "78fc213d3a41dabaf13fd6ce126cc9234ef8f9e6e4eac4ad0c5ec287a37898ea"
ADMIN_ROUTE_URL_SHA256 = "a111961df6b334b126ea6af8fdf4894e1002a6710f2aeb0fa01f234491503d08"
ADMIN_ROUTE_BODY_SHA256 = "704242669a31e206ac942ffa0ccf2492296099b1a0ecd377abdf652dd9b45cc0"
ADMIN_ROUTE_LEDGER_SHA256 = "6027dcc32a6a01d9747c650fecdc4ec41463b11be52d74d01e89f10c5f8d8c9c"
ADMIN_ROUTE_RESULT_SHA256 = "972bd014a8dbb2a2c6dd2198eea7ecaf12d55c1a5a7a86b3f7dd7004c9292d5f"
ADMIN_ROUTE_BODY_BYTES = 190734
ADMIN_ROUTE_SOURCE_HEAD = "d4466143ea24a80277da9cd8143e3ff6902d067d"
ADMIN_ROUTE_SOURCE_TREE = "1b8ac5677b13ae46dfaf6c5a6cfab153f80037e2"
BATCH_CAPTURE_REQUEST_SHA256 = "d9a626a12c60414f7dada47c07e57f519baca58e675d1ad983074ce9f4c9f669"
BATCH_CAPTURE_PACKAGE_BINDING_SHA256 = "01ff4e7a40915db9c96162ffbd3470520bb4eeab0506cb2714b9fba2ffe9bdd9"
BATCH_CAPTURE_RESULT_SHA256 = "5c12a7a8a17455ac7437575f0ba64a25b623aefda08cc372769a0f59b69f2616"
BATCH_CAPTURE_LEDGER_SHA256 = "24d3de399595f068a6c81e0bd5f8742e3729db0000ab9252ee41627aec86f366"
BATCH_CAPTURE_ADDITIONS_SHA256 = "32004b4bb13e4807b8aecd49c4f71d969e3a47f2f97e48049e53d00b8913b6f3"
BATCH_CAPTURE_BASE_MAP_SHA256 = "ffad15d2e29501560db179663ccf8e066ebc5cde9fdde0b5106dc2b3e9da5b57"
BATCH_CAPTURE_ROUTES = (
    ("https://www.certus.edu.pe/carrera/diseno-desarrollo-software", 200, 192351,
     "f86137a450a84abc0cf839ff7c2885252e86fe2f38ffbeb1ff864753aa527fe5", None),
    ("https://www.certus.edu.pe/curso/marketing-digital-y-comercio-electronico", 301, 0,
     "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
     "https://www.certus.edu.pe/curso/marketing-digital"),
    ("https://www.certus.edu.pe/carrera/marketing", 200, 189293,
     "668f31b0e183b0b395e2fe65e75a9494e8f1f200d93d36d991931b28958ab88f", None),
    ("https://www.certus.edu.pe/carrera/publicidad", 200, 183521,
     "085a071ee0399d42f2a0168c7765af683dca4c110f9c5d71458254e2f7774cff", None),
    ("https://www.certus.edu.pe/carrera/administracion-de-negocios-bancarios-y-financieros", 301, 0,
     "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
     "https://www.certus.edu.pe/carrera/administracion-financiera-y-banca-digital/"),
)
EXACT_ALIAS_CAPTURE_REQUEST_SHA256 = "9d661ec7f227ee6b1981df2d852b12c790d59af5458a435490e02c720502636d"
EXACT_ALIAS_CAPTURE_BASE_MAP_SHA256 = "ffad15d2e29501560db179663ccf8e066ebc5cde9fdde0b5106dc2b3e9da5b57"
EXACT_ALIAS_CAPTURE_RESULT_SHA256 = "1609444820f1502289b00b5a919c824606fe536a88b7dbe4be73046ecc239bff"
EXACT_ALIAS_CAPTURE_LEDGER_SHA256 = "b291c09d7bb0733015b2ac3b2621c9fdf0fa98791aa1616e2d64682705d53504"
EXACT_ALIAS_CAPTURE_ADDITIONS_SHA256 = "e5debb8089e9782fd4836bfa5e1e00124ea1dd538f98d0ce3a28b55a6fab63f1"
EXACT_ALIAS_CAPTURE_ROUTES = (
    ("https://www.certus.edu.pe/curso/gestion-de-creditos-y-cobranzas", 404, 97243,
     "e6255f66bb229aabdc0111f8d9dc60d8d87c4e5fe2aec11820ecf53d566a4688"),
    ("https://www.certus.edu.pe/curso/programa-cajero-de-tienda", 404, 97243,
     "5d12c3c9ed5ace5f46aa586e17e176df3a523ae8c459c73f65ae51e08859fe7d"),
)


def fail(code: str) -> None:
    raise SystemExit(f"phase=fg2_retained_capture_preflight|result=FAIL|code={code}")


def fixture_url_key(value: str) -> str:
    """Normalize transport key casing/fragment only; preserve path spelling exactly."""
    parsed = urlsplit(str(value))
    return urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), parsed.path or "/", parsed.query, ""))


def lookup_captured_route(
    request_url: str,
    routes: dict,
    *,
    require_exact_url: bool,
) -> tuple[str, str | None, dict | None, str | None]:
    """Resolve a route while keeping path variants distinct for strict captures."""
    request_key = fixture_url_key(request_url)
    exact = routes.get(request_key)
    if exact is not None:
        return request_key, request_key, exact, None
    if require_exact_url:
        return request_key, None, None, "exact_capture_missing"

    parsed = urlsplit(request_key)
    if parsed.hostname != "www.certus.edu.pe":
        return request_key, None, None, "capture_unmapped"
    alternate_path = parsed.path.rstrip("/") if parsed.path.endswith("/") else parsed.path + "/"
    alternate_key = urlunsplit((parsed.scheme, parsed.netloc, alternate_path or "/", parsed.query, ""))
    alternate = routes.get(alternate_key)
    if isinstance(alternate, dict) and alternate.get("certus_capture") is True:
        return request_key, alternate_key, alternate, None
    return request_key, None, None, "capture_unmapped"


def read_bound_json(path: str, expected_sha256: str, pinned_sha256: str, code: str) -> tuple[bytes, dict]:
    if expected_sha256 != pinned_sha256:
        fail(code + "_identity_not_pinned")
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        fail(code + "_file_invalid")
    try:
        raw = source.read_bytes()
        value = json.loads(raw)
    except (OSError, json.JSONDecodeError):
        fail(code + "_json_invalid")
    if hashlib.sha256(raw).hexdigest() != pinned_sha256:
        fail(code + "_sha256_mismatch")
    if not isinstance(value, dict):
        fail(code + "_shape_invalid")
    return raw, value


def _route_occurrences(url: str, value: object) -> list[dict]:
    if not isinstance(value, dict):
        fail("route_shape_invalid")
    occurrences = value.get("occurrences")
    if occurrences is None:
        rows = [value]
    else:
        if not isinstance(occurrences, list) or not occurrences:
            fail("route_occurrences_invalid")
        rows = occurrences
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("status"), int):
            fail("route_occurrence_shape_invalid")
        status = row["status"]
        if status in {200, 404}:
            if not isinstance(row.get("body"), str) or not row["body"]:
                fail("route_response_body_missing")
        elif status in {301, 302, 303, 307, 308}:
            headers = row.get("headers")
            location = headers.get("location") if isinstance(headers, dict) else None
            if not isinstance(location, str) or not location:
                fail("route_redirect_location_missing")
            target = urlsplit(location if "://" in location else urlsplit(url)._replace(path=location).geturl())
            if target.scheme != "https" or target.hostname != urlsplit(url).hostname:
                fail("route_redirect_origin_invalid")
        else:
            fail("route_status_not_replayable")
    return rows


def validate_capture(
    map_raw: bytes,
    routes: object,
    supplement_manifest_raw: bytes,
    supplement_manifest: object,
) -> tuple[int, int, int]:
    if hashlib.sha256(map_raw).hexdigest() != CAPTURE_MAP_SHA256:
        fail("response_map_sha256_mismatch")
    if hashlib.sha256(supplement_manifest_raw).hexdigest() != CAPTURE_SUPPLEMENT_MANIFEST_SHA256:
        fail("capture_supplement_manifest_sha256_mismatch")
    if not isinstance(routes, dict) or not isinstance(supplement_manifest, dict):
        fail("route_map_shape_invalid")
    legacy_supplement = supplement_manifest.get("base_v4_supplement_manifest")
    one_shot_capture = supplement_manifest.get("one_shot_capture")
    if (
        supplement_manifest.get("schema_version") != 4
        or supplement_manifest.get("base_v4_supplement_manifest_sha256") != CERTUS_V4_SUPPLEMENT_MANIFEST_SHA256
        or not isinstance(legacy_supplement, dict)
        or not isinstance(one_shot_capture, dict)
    ):
        fail("capture_supplement_manifest_binding_invalid")
    batch_capture = supplement_manifest.get("batch_w2_capture")
    if not isinstance(batch_capture, dict):
        fail("batch_capture_manifest_missing")
    exact_alias_capture = supplement_manifest.get("exact_alias_capture")
    if not isinstance(exact_alias_capture, dict):
        fail("exact_alias_capture_manifest_missing")
    if len(routes) != EXPECTED_ROUTE_KEYS:
        fail("route_map_inventory_mismatch")

    certus_routes = {}
    for url, value in routes.items():
        if not isinstance(url, str):
            fail("route_url_invalid")
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS or parsed.query or parsed.fragment:
            fail("route_origin_or_shape_invalid")
        _route_occurrences(url, value)
        if parsed.hostname == "www.certus.edu.pe":
            certus_routes[url] = value
    if len(certus_routes) != EXPECTED_CERTUS_ROUTE_KEYS:
        fail("certus_route_inventory_mismatch")
    captured_certus_routes = {
        url: value for url, value in certus_routes.items()
        if value.get("certus_capture") is True
    }
    if len(captured_certus_routes) != EXPECTED_CERTUS_CAPTURED_ROUTE_KEYS:
        fail("certus_captured_route_inventory_mismatch")

    if (
        batch_capture.get("schema_version") != 1
        or batch_capture.get("request_sha256") != BATCH_CAPTURE_REQUEST_SHA256
        or batch_capture.get("package_binding_sha256") != BATCH_CAPTURE_PACKAGE_BINDING_SHA256
        or batch_capture.get("candidate_head") != ADMIN_ROUTE_SOURCE_HEAD
        or batch_capture.get("candidate_tree") != ADMIN_ROUTE_SOURCE_TREE
        or batch_capture.get("source_response_map_sha256") != "d6abc1e5ca53c2e00b6678886c6ddf52daebe77895fb72d3bea96db415026dd6"
        or batch_capture.get("merged_response_map_sha256") != BATCH_CAPTURE_BASE_MAP_SHA256
        or batch_capture.get("result_json_sha256") != BATCH_CAPTURE_RESULT_SHA256
        or batch_capture.get("ledger_sha256") != BATCH_CAPTURE_LEDGER_SHA256
        or batch_capture.get("additions_sha256") != BATCH_CAPTURE_ADDITIONS_SHA256
        or batch_capture.get("terminal_reason") != "complete"
        or batch_capture.get("http_starts") != 5
        or batch_capture.get("primary_starts") != 5
        or batch_capture.get("conditional_starts") != 0
        or batch_capture.get("automatic_redirects_followed") != 0
        or batch_capture.get("retries") != 0
        or batch_capture.get("provider_calls") != 0
        or batch_capture.get("cloudflare_calls") != 0
        or batch_capture.get("database_writes") != 0
        or batch_capture.get("pro_writes") != 0
        or batch_capture.get("status_or_body_invented") is not False
        or not isinstance(batch_capture.get("routes"), list)
        or len(batch_capture["routes"]) != len(BATCH_CAPTURE_ROUTES)
    ):
        fail("batch_capture_manifest_binding_invalid")
    for sequence, (expected_url, expected_status, expected_bytes, expected_body_sha, expected_location) in enumerate(
        BATCH_CAPTURE_ROUTES, start=1
    ):
        batch_row = batch_capture["routes"][sequence - 1]
        route = routes.get(expected_url)
        if (
            not isinstance(batch_row, dict)
            or batch_row.get("sequence") != sequence
            or batch_row.get("url") != expected_url
            or batch_row.get("url_sha256") != hashlib.sha256(expected_url.encode("utf-8")).hexdigest()
            or batch_row.get("status") != expected_status
            or batch_row.get("final_url") != expected_url
            or batch_row.get("content_type") != "text/html; charset=UTF-8"
            or batch_row.get("location") != expected_location
            or batch_row.get("body_bytes") != expected_bytes
            or batch_row.get("body_sha256") != expected_body_sha
            or batch_row.get("body_text_sha256") != expected_body_sha
            or batch_row.get("redirect_followed") is not False
            or batch_row.get("conditional_target_body_in_bound_map") is not False
            or not isinstance(route, dict)
            or route.get("status") != expected_status
            or route.get("final_url") != expected_url
            or route.get("content_type") != "text/html; charset=UTF-8"
            or route.get("headers", {}).get("location") != expected_location
            or not isinstance(route.get("body"), str)
        ):
            fail("batch_capture_route_binding_invalid")
        route_body = route["body"].encode("utf-8")
        if len(route_body) != expected_bytes or hashlib.sha256(route_body).hexdigest() != expected_body_sha:
            fail("batch_capture_route_body_identity_mismatch")

    if (
        exact_alias_capture.get("schema_version") != 1
        or exact_alias_capture.get("request_sha256") != EXACT_ALIAS_CAPTURE_REQUEST_SHA256
        or exact_alias_capture.get("candidate_head") != ADMIN_ROUTE_SOURCE_HEAD
        or exact_alias_capture.get("candidate_tree") != ADMIN_ROUTE_SOURCE_TREE
        or exact_alias_capture.get("source_response_map_sha256") != EXACT_ALIAS_CAPTURE_BASE_MAP_SHA256
        or exact_alias_capture.get("merged_response_map_sha256") != CAPTURE_MAP_SHA256
        or exact_alias_capture.get("result_json_sha256") != EXACT_ALIAS_CAPTURE_RESULT_SHA256
        or exact_alias_capture.get("ledger_sha256") != EXACT_ALIAS_CAPTURE_LEDGER_SHA256
        or exact_alias_capture.get("additions_sha256") != EXACT_ALIAS_CAPTURE_ADDITIONS_SHA256
        or exact_alias_capture.get("http_starts") != 2
        or exact_alias_capture.get("primary_starts") != 2
        or exact_alias_capture.get("conditional_starts") != 0
        or exact_alias_capture.get("automatic_redirects_followed") != 0
        or exact_alias_capture.get("retries") != 0
        or exact_alias_capture.get("provider_calls") != 0
        or exact_alias_capture.get("cloudflare_calls") != 0
        or exact_alias_capture.get("database_writes") != 0
        or exact_alias_capture.get("pro_writes") != 0
        or exact_alias_capture.get("bytes_captured_total") != sum(row[2] for row in EXACT_ALIAS_CAPTURE_ROUTES)
        or exact_alias_capture.get("status_or_body_invented") is not False
        or not isinstance(exact_alias_capture.get("routes"), list)
        or len(exact_alias_capture["routes"]) != len(EXACT_ALIAS_CAPTURE_ROUTES)
    ):
        fail("exact_alias_capture_manifest_binding_invalid")
    for sequence, (expected_url, expected_status, expected_bytes, expected_body_sha) in enumerate(
        EXACT_ALIAS_CAPTURE_ROUTES, start=1
    ):
        capture_row = exact_alias_capture["routes"][sequence - 1]
        route = routes.get(expected_url)
        if (
            not isinstance(capture_row, dict)
            or capture_row.get("sequence") != sequence
            or capture_row.get("url") != expected_url
            or capture_row.get("url_sha256") != hashlib.sha256(expected_url.encode("utf-8")).hexdigest()
            or capture_row.get("status") != expected_status
            or capture_row.get("final_url") != expected_url
            or capture_row.get("content_type") != "text/html; charset=UTF-8"
            or capture_row.get("body_bytes") != expected_bytes
            or capture_row.get("body_sha256") != expected_body_sha
            or (
                "redirect_followed" in capture_row
                and capture_row.get("redirect_followed") is not False
            )
            or not isinstance(route, dict)
            or route.get("status") != expected_status
            or route.get("final_url") != expected_url
            or route.get("content_type") != "text/html; charset=UTF-8"
            or route.get("certus_capture") is True
            or not isinstance(route.get("body"), str)
        ):
            fail("exact_alias_capture_route_binding_invalid")
        route_body = route["body"].encode("utf-8")
        if len(route_body) != expected_bytes or hashlib.sha256(route_body).hexdigest() != expected_body_sha:
            fail("exact_alias_capture_body_identity_mismatch")

    primary_url = one_shot_capture.get("primary_url")
    primary_route = routes.get(primary_url) if isinstance(primary_url, str) else None
    if (
        one_shot_capture.get("schema_version") != 1
        or one_shot_capture.get("request_sha256") != ADMIN_ROUTE_REQUEST_SHA256
        or one_shot_capture.get("candidate_head") != ADMIN_ROUTE_SOURCE_HEAD
        or one_shot_capture.get("candidate_tree") != ADMIN_ROUTE_SOURCE_TREE
        or not isinstance(primary_url, str)
        or hashlib.sha256(primary_url.encode("utf-8")).hexdigest() != ADMIN_ROUTE_URL_SHA256
        or one_shot_capture.get("primary_url_sha256") != ADMIN_ROUTE_URL_SHA256
        or one_shot_capture.get("final_url") != primary_url
        or one_shot_capture.get("response_status") != 200
        or one_shot_capture.get("content_type") != "text/html"
        or one_shot_capture.get("body_bytes") != ADMIN_ROUTE_BODY_BYTES
        or one_shot_capture.get("body_sha256") != ADMIN_ROUTE_BODY_SHA256
        or one_shot_capture.get("ledger_sha256") != ADMIN_ROUTE_LEDGER_SHA256
        or one_shot_capture.get("result_json_sha256") != ADMIN_ROUTE_RESULT_SHA256
        or one_shot_capture.get("request_count") != 1
        or one_shot_capture.get("retries") != 0
        or one_shot_capture.get("automatic_redirects_followed") != 0
        or one_shot_capture.get("conditional_same_origin_gets") != 0
        or one_shot_capture.get("provider_calls") != 0
        or one_shot_capture.get("cloudflare_calls") != 0
        or one_shot_capture.get("database_writes") != 0
        or one_shot_capture.get("pro_writes") != 0
        or one_shot_capture.get("status_or_body_invented") is not False
        or not isinstance(primary_route, dict)
        or primary_route.get("certus_capture") is not True
        or primary_route.get("status") != 200
        or primary_route.get("content_type") != "text/html"
        or primary_route.get("final_url") != primary_url
        or not isinstance(primary_route.get("body"), str)
    ):
        fail("one_shot_capture_manifest_or_route_binding_invalid")
    primary_body = primary_route["body"].encode("utf-8")
    if len(primary_body) != ADMIN_ROUTE_BODY_BYTES or hashlib.sha256(primary_body).hexdigest() != ADMIN_ROUTE_BODY_SHA256:
        fail("one_shot_capture_body_identity_mismatch")

    sitemap = routes.get(SITEMAP_URL)
    if not isinstance(sitemap, dict) or sitemap.get("status") != 200 or sitemap.get("final_url") != SITEMAP_URL:
        fail("certus_sitemap_route_missing_or_changed")
    body = sitemap.get("body")
    if not isinstance(body, str):
        fail("certus_sitemap_body_missing")
    sitemap_bytes = body.encode("utf-8")
    if len(sitemap_bytes) != SITEMAP_BODY_BYTES or hashlib.sha256(sitemap_bytes).hexdigest() != SITEMAP_BODY_SHA256:
        fail("certus_sitemap_body_identity_mismatch")
    if not body.lstrip().startswith("<?xml") or "<urlset" not in body:
        fail("certus_sitemap_xml_invalid")

    supplement_occurrences = legacy_supplement.get("occurrences")
    if (
        legacy_supplement.get("schema_version") != 1
        or legacy_supplement.get("candidate_tree") != CERTUS_CAPTURED_TREE
        or legacy_supplement.get("new_route") != REPEATED_URL
        or legacy_supplement.get("new_route_sha256") != CERTUS_NEW_ROUTE_SHA256
        or legacy_supplement.get("external_requests") != 0
        or legacy_supplement.get("pro_accesses") != 0
        or legacy_supplement.get("providers") != 0
        or legacy_supplement.get("source_request_sha256") != CERTUS_SOURCE_REQUEST_SHA256
        or legacy_supplement.get("source_ledger_sha256") != CERTUS_SOURCE_LEDGER_SHA256
        or legacy_supplement.get("supplement_sha256") != CERTUS_SUPPLEMENT_SHA256
        or legacy_supplement.get("status_or_body_invented") is not False
        or legacy_supplement.get("order_preserved") is not True
        or not isinstance(supplement_occurrences, list)
    ):
        fail("certus_v4_occurrence_manifest_binding_invalid")

    repeated = captured_certus_routes.get(REPEATED_URL)
    if not isinstance(repeated, dict) or not isinstance(repeated.get("occurrences"), list):
        fail("certus_v4_ordered_occurrences_missing")
    occurrences = repeated["occurrences"]
    if len(occurrences) != 2 or len(supplement_occurrences) != 2:
        fail("certus_v4_occurrence_count_mismatch")
    expected_occurrences = (
        {
            "body_bytes": 123741,
            "body_sha256": REPEATED_BODY_SHA256S[0],
            "capture_index": 3,
            "redirect_parent_index": 2,
            "status": 200,
        },
        {
            "body_bytes": 123741,
            "body_sha256": REPEATED_BODY_SHA256S[1],
            "capture_index": 11,
            "redirect_parent_index": 10,
            "status": 200,
        },
    )
    expected_supplement_occurrences = (
        {
            **expected_occurrences[0],
            "content_type": "text/html; charset=UTF-8",
        },
        {
            **expected_occurrences[1],
            "content_type": "text/html; charset=UTF-8",
        },
    )
    if tuple(supplement_occurrences) != expected_supplement_occurrences:
        fail("certus_v4_supplement_occurrences_changed")
    expected_target_occurrences = (
        {
            "body_bytes": expected_occurrences[0]["body_bytes"],
            "body_sha256": expected_occurrences[0]["body_sha256"],
            "capture_index": expected_occurrences[0]["capture_index"],
            "content_type": "text/html; charset=UTF-8",
            "parent_status": 301,
            "parent_url_sha256": "2e15f37c72ea41e2402317bae348021b996fbc1fdf1fc7cae14e325b35e812b0",
            "redirect_parent_index": expected_occurrences[0]["redirect_parent_index"],
            "target_status": 200,
            "target_url_sha256": CERTUS_NEW_ROUTE_SHA256,
        },
        {
            "body_bytes": expected_occurrences[1]["body_bytes"],
            "body_sha256": expected_occurrences[1]["body_sha256"],
            "capture_index": expected_occurrences[1]["capture_index"],
            "content_type": "text/html; charset=UTF-8",
            "parent_status": 301,
            "parent_url_sha256": "290d46c8e37d72362d2967a5f5060aaec572e2a493f7e6200a07f12fdc02b5db",
            "redirect_parent_index": expected_occurrences[1]["redirect_parent_index"],
            "target_status": 200,
            "target_url_sha256": CERTUS_NEW_ROUTE_SHA256,
        },
    )
    # The standalone v4 occurrence file was temporary and is no longer retained.
    # The v7 envelope pins both the v4 supplement metadata and the response map;
    # bind their ordered occurrences directly instead of requiring that missing
    # intermediate file or reconstructing its former digest.
    for expected in expected_target_occurrences:
        parent_url_sha = expected["parent_url_sha256"]
        parents = [
            (url, value) for url, value in routes.items()
            if hashlib.sha256(url.encode("utf-8")).hexdigest() == parent_url_sha
        ]
        if len(parents) != 1:
            fail("certus_v4_redirect_parent_identity_invalid")
        parent_url, parent_route = parents[0]
        if (
            not isinstance(parent_route, dict)
            or parent_route.get("status") != expected["parent_status"]
            or parent_route.get("headers", {}).get("location") != REPEATED_URL
        ):
            fail("certus_v4_redirect_parent_binding_mismatch")

    occurrence_hashes = []
    for row, expected in zip(occurrences, expected_occurrences, strict=True):
        if (
            not isinstance(row, dict)
            or row.get("status") != expected["status"]
            or row.get("final_url") != REPEATED_URL
            or row.get("content_type") != "text/html; charset=UTF-8"
            or not isinstance(row.get("body"), str)
        ):
            fail("certus_v4_route_occurrence_shape_invalid")
        body = row["body"].encode("utf-8")
        occurrence_hashes.append(hashlib.sha256(body).hexdigest())
        if len(body) != expected["body_bytes"]:
            fail("certus_v4_route_occurrence_size_mismatch")
    if tuple(occurrence_hashes) != REPEATED_BODY_SHA256S:
        fail("certus_v4_occurrence_order_or_body_mismatch")
    return len(routes), len(certus_routes), len(captured_certus_routes), len(batch_capture["routes"])


def source_preflight(
    map_path: str,
    map_sha: str,
    supplement_manifest_path: str,
    supplement_manifest_sha: str,
) -> tuple[bytes, bytes, dict, dict]:
    map_raw, routes = read_bound_json(map_path, map_sha, CAPTURE_MAP_SHA256, "response_map")
    supplement_manifest_raw, supplement_manifest = read_bound_json(
        supplement_manifest_path, supplement_manifest_sha,
        CAPTURE_SUPPLEMENT_MANIFEST_SHA256, "capture_supplement_manifest"
    )
    route_count, certus_count, captured_count, batch_count = validate_capture(
        map_raw, routes, supplement_manifest_raw, supplement_manifest
    )
    print(
        "phase=fg2_retained_capture_preflight|result=PASS|source=retained_capture_v7"
        f"|response_map_sha256={CAPTURE_MAP_SHA256}|certus_occurrences_source=embedded_v4_manifest_and_response_map"
        f"|certus_supplement_manifest_sha256={CAPTURE_SUPPLEMENT_MANIFEST_SHA256}"
        f"|base_v4_supplement_manifest_sha256={CERTUS_V4_SUPPLEMENT_MANIFEST_SHA256}"
        f"|certus_sitemap_sha256={SITEMAP_BODY_SHA256}|certus_sitemap_bytes={SITEMAP_BODY_BYTES}"
        f"|route_keys={route_count}|certus_route_keys={certus_count}|certus_captured_routes={captured_count}"
        f"|certus_batch_routes={batch_count}"
        "|ordered_occurrences=2|one_shot_capture=1|external_http=0"
    )
    return map_raw, supplement_manifest_raw, routes, supplement_manifest


def alias_decision_preflight(path: str, expected_sha256: str) -> None:
    if expected_sha256 not in {
        ALIAS_DECISION_MANIFEST_SHA256,
        MARKETING_FIXTURE_DECISION_MANIFEST_SHA256,
    }:
        fail("alias_decision_manifest_not_pinned")
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        fail("alias_decision_manifest_file_invalid")
    try:
        raw = source.read_bytes()
    except OSError:
        fail("alias_decision_manifest_unreadable")
    actual_sha256 = hashlib.sha256(raw).hexdigest()
    if actual_sha256 != expected_sha256:
        fail("alias_decision_manifest_sha256_mismatch")
    try:
        from scripts.core.fg2_bounded_run import FG2ScheduledAliasDecisionManifest

        manifest = FG2ScheduledAliasDecisionManifest.load(source)
    except Exception:
        fail("alias_decision_manifest_rejected_by_runtime_contract")
    decisions = manifest.payload.get("decisions")
    expected_count = 1 if expected_sha256 == ALIAS_DECISION_MANIFEST_SHA256 else 2
    if not isinstance(decisions, list) or len(decisions) != expected_count:
        fail("alias_decision_manifest_inventory_mismatch")
    by_id = {
        decision.get("decision_id"): decision
        for decision in decisions
        if isinstance(decision, dict)
    }
    decision = by_id.get("fixture-one-offer-04f8-replay-v2")
    lineage = decision.get("selected_lineage") if isinstance(decision, dict) else None
    reviewed = lineage.get("reviewed_lineage") if isinstance(lineage, dict) else None
    if (
        not isinstance(decision, dict)
        or decision.get("decision_id") != "fixture-one-offer-04f8-replay-v2"
        or decision.get("approval_reference") != "fixture-only:user-one-offer-04f8-hypothesis;not-production-approval"
        or decision.get("institution_id") != "030f920b-5832-4771-9b89-3d683cd0d2ff"
        or decision.get("identity_url") != "https://www.certus.edu.pe/curso/certificacion-cajero-financiero-y-comercial"
        or decision.get("selected_staging_id") != "11cfef23-106c-4c90-8e9c-dc0e2647da0e"
        or len(decision.get("inventory", [])) != 3
        or len(decision.get("ignored_staging_ids", [])) != 2
        or not isinstance(lineage, dict)
        or lineage.get("course_id") != "04f8b1bc-6a8a-4cf5-ab1f-ebc4b6b4fc44"
        or not isinstance(reviewed, list)
        or len(reviewed) != 3
    ):
        fail("alias_decision_manifest_occurrence_binding_mismatch")
    if expected_sha256 == MARKETING_FIXTURE_DECISION_MANIFEST_SHA256:
        marketing = by_id.get("fixture-marketing-canonical-holder-v1")
        marketing_lineage = marketing.get("selected_lineage") if isinstance(marketing, dict) else None
        marketing_reviewed = (
            marketing_lineage.get("reviewed_lineage")
            if isinstance(marketing_lineage, dict)
            else None
        )
        if (
            not isinstance(marketing, dict)
            or marketing.get("approval_reference")
            != "fixture-only:user-directed canonical-holder hypothesis; snapshot=3d978cd70e99;not-production-approval"
            or marketing.get("institution_id") != "030f920b-5832-4771-9b89-3d683cd0d2ff"
            or marketing.get("identity_url") != "https://www.certus.edu.pe/curso/marketing-digital"
            or marketing.get("selected_staging_id") != "68ac8863-d93e-45bf-9564-42b390f3e251"
            or marketing.get("ignored_staging_ids") != ["f2ca660e-14fe-447b-9440-e04b89e6d3f7"]
            or len(marketing.get("inventory", [])) != 2
            or not isinstance(marketing_lineage, dict)
            or marketing_lineage.get("course_id") != "255b4cb5-046f-42c1-8614-5cb7f82cdb11"
            or marketing_lineage.get("ignored_course_ids") != ["0444e52c-0a70-4d16-87ac-d77a3e920d97"]
            or not isinstance(marketing_reviewed, list)
            or len(marketing_reviewed) != 2
        ):
            fail("marketing_fixture_alias_decision_binding_mismatch")
    marketing_hypothesis = (
        "255b4cb5-046f-42c1-8614-5cb7f82cdb11"
        if expected_count == 2
        else "absent"
    )
    print(
        "phase=fg2_retained_alias_decision_preflight|result=PASS|schema_version=4"
        f"|manifest_sha256={expected_sha256}|decision_count={expected_count}"
        "|fixture_only=true|production_approval=false"
        "|selected_course_hypothesis=04f8b1bc-6a8a-4cf5-ab1f-ebc4b6b4fc44"
        f"|marketing_hypothesis={marketing_hypothesis}"
        "|runtime_contract=PASS|external_http=0"
    )


def bind_selector(snapshot_path: str, selector_path: str, routes: dict) -> None:
    try:
        snapshot_raw = Path(snapshot_path).read_bytes()
        snapshot = json.loads(snapshot_raw)
        selector = json.loads(Path(selector_path).read_bytes())
    except (OSError, json.JSONDecodeError):
        fail("selector_binding_input_invalid")
    snapshot_sha = hashlib.sha256(snapshot_raw).hexdigest()
    if not isinstance(snapshot, dict) or not isinstance(selector, dict):
        fail("selector_binding_shape_invalid")
    if snapshot.get("main_sha") != "c0bf60cb66cae83718c4e8463dae12e90d82cf56":
        fail("snapshot_base_identity_mismatch")
    if selector.get("main_sha") != snapshot["main_sha"] or selector.get("snapshot_sha256") != snapshot_sha:
        fail("selector_snapshot_binding_mismatch")
    selected = selector.get("selected")
    if not isinstance(selected, list) or not selected:
        fail("selector_selected_sources_missing")
    certus = [row for row in selected if isinstance(row, dict) and row.get("slug") == "certus"]
    if len(certus) != 1 or certus[0].get("seed_urls") != [SITEMAP_URL]:
        fail("certus_selector_seed_changed")
    for source in selected:
        seed_urls = source.get("seed_urls") if isinstance(source, dict) else None
        if not isinstance(seed_urls, list) or not seed_urls:
            fail("selected_source_seed_list_invalid")
        for seed_url in seed_urls:
            if not isinstance(seed_url, str) or seed_url not in routes:
                fail("selected_seed_route_not_captured")
    print(
        "phase=fg2_retained_capture_binding|result=PASS|selector_snapshot_sha256=" + snapshot_sha
        + "|selected_sources=" + str(len(selected)) + "|certus_seed=sitemap_xml_sha256_bound"
        + "|missing_seed_routes=0|external_http=0"
    )


def write_private_copy(raw: bytes, destination: str) -> None:
    path = Path(destination)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        fail("response_map_output_already_exists")
    with os.fdopen(fd, "wb") as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    if hashlib.sha256(path.read_bytes()).hexdigest() != CAPTURE_MAP_SHA256:
        path.unlink(missing_ok=True)
        fail("response_map_copy_sha256_mismatch")


def main() -> int:
    if len(sys.argv) not in {4, 6, 9}:
        fail("expected_preflight_or_bind_arguments")
    mode = sys.argv[1]
    if mode == "alias-preflight" and len(sys.argv) == 4:
        alias_decision_preflight(sys.argv[2], sys.argv[3])
        return 0
    if mode == "preflight" and len(sys.argv) == 6:
        source_preflight(*sys.argv[2:])
        return 0
    if mode == "bind" and len(sys.argv) == 9:
        (
            snapshot_path, selector_path, map_path, map_sha,
            supplement_manifest_path, supplement_manifest_sha, output_path,
        ) = sys.argv[2:]
        map_raw, _, routes, _ = source_preflight(
            map_path, map_sha, supplement_manifest_path, supplement_manifest_sha,
        )
        bind_selector(snapshot_path, selector_path, routes)
        write_private_copy(map_raw, output_path)
        print(
            "phase=fg2_retained_capture_copy|result=PASS|response_map_sha256=" + CAPTURE_MAP_SHA256
            + "|destination=private_run_copy|mode=0600|external_http=0"
        )
        return 0
    fail("mode_or_argument_count_invalid")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
