"""Generate deterministic, explicitly synthetic web fixtures from a source snapshot."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from html import escape, unescape
import re
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit


def normalize_url(value: str) -> str:
    parsed = urlsplit(value)
    path = parsed.path or "/"
    if path.endswith("/") and len(path) > 1:
        path = path[:-1]
    return urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), path, "", ""))


def _course_page(slug: str, ordinal: int, canonical_url: str, revision: str) -> str:
    title = escape(f"Synthetic schedule fixture {slug} {ordinal}")
    canonical = escape(canonical_url, quote=True)
    return (
        "<!doctype html><html><head><title>" + title + "</title>"
        + '<link rel="canonical" href="' + canonical + '">'
        + '<meta name="description" content="Synthetic local test content for the actual FG2 pipeline">'
        + '<meta property="og:title" content="' + title + '">'
        + "</head><body><main><h1>" + title + "</h1>"
        + "<p>Synthetic education program fixture. Objectives, duration and program description. "
        + escape(revision) + "</p><h2>Objectives</h2><p>Local-only fixture section.</p>"
        + "</main></body></html>"
    )


def captured_routes(artifact_dir: Path, snapshot: dict, selector: dict) -> dict:
    """Replay exact captured bytes/statuses; never synthesize missing web content."""
    phase = artifact_dir / "real-evidence/scheduled_harvest_first_pass"
    ledger = [json.loads(line) for line in (phase / "egress-ledger.jsonl").read_text().splitlines()]
    bodies = {}
    candidates = set()
    original_selector = os.environ.get("FG2_CAPTURED_WEB_ORIGINAL_SELECTOR")
    captured_sources = json.loads(Path(original_selector).read_bytes())["selected"] if original_selector else []
    for source in [*selector["selected"], *captured_sources]:
        candidates.update(source["seed_urls"])
    for row in snapshot.get("staging", []):
        candidates.update(row[k] for k in ("url", "canonical_url", "effective_url") if row.get(k))
    for event in ledger:
        if event["event"] != "public_web_response_captured":
            continue
        name = event["path"]
        if Path(name).name != name:
            raise ValueError("captured_body_path_invalid")
        raw = (phase / "provider-responses" / name).read_bytes()
        if len(raw) != event["response_bytes"] or hashlib.sha256(raw).hexdigest() != event["response_sha256"]:
            raise ValueError("captured_body_digest_mismatch")
        body = raw.decode("utf-8")
        bodies[event["correlation_id"]] = body
        candidates.update(unescape(value) for value in re.findall(r'(?:href|content)=["\'](https://[^"\']+)["\']', body))
    for value in list(candidates):
        candidates.update((value.rstrip("/"), value.rstrip("/") + "/"))
    by_hash = {hashlib.sha256(value.encode()).hexdigest(): value for value in candidates}
    location_by_hash = dict(by_hash)
    location_by_hash.update({hashlib.sha256(urlsplit(value).path.encode()).hexdigest(): urlsplit(value).path for value in candidates})
    starts = {x["correlation_id"]: x for x in ledger if x["event"] == "public_web_request_started"}
    routes = {}
    redirects = 0
    for event in ledger:
        if event["event"] != "public_web_response_headers":
            continue
        start = starts[event["correlation_id"]]
        url = by_hash.get(start["url_sha256"])
        if not url or urlsplit(url).hostname != start["host"]:
            raise ValueError("captured_request_url_unresolved")
        status = event["status_code"]
        route = {"status": status, "content_type": "text/html; charset=utf-8", "final_url": url, "body": ""}
        if status == 200:
            if event["correlation_id"] not in bodies:
                raise ValueError("captured_response_body_missing")
            route["body"] = bodies[event["correlation_id"]]
        elif status in {301, 302, 303, 307, 308}:
            location = location_by_hash.get(event.get("location_sha256"))
            if not location:
                raise ValueError("captured_redirect_target_unresolved")
            route["headers"] = {"location": location}
            redirects += 1
        else:
            raise ValueError("captured_status_not_replayable")
        if url in routes and routes[url] != route:
            raise ValueError("captured_route_conflict")
        routes[url] = route
    headers = [x for x in ledger if x["event"] == "public_web_response_headers"]
    if (not bodies or len(bodies) != sum(x["status_code"] == 200 for x in headers)
        or len(routes) != len(headers) or len(headers) != len(starts)):
        raise ValueError("captured_route_set_incomplete")
    print(f"phase=fg2_captured_web_routes|result=PASS|captured_bodies={len(bodies)}|redirects={redirects}|routes={len(routes)}|external_http=0")
    return routes


def main() -> int:
    if len(sys.argv) != 6:
        raise SystemExit(
            "phase=fg2_current_snapshot_responses|result=FAIL|code=expected_snapshot_selector_sha_revision_output"
        )
    snapshot_path, selector_path, expected_sha, revision, output_path = sys.argv[1:]
    snapshot_bytes = Path(snapshot_path).read_bytes()
    snapshot_sha = hashlib.sha256(snapshot_bytes).hexdigest()
    if snapshot_sha != expected_sha.lower():
        raise SystemExit("phase=fg2_current_snapshot_responses|result=FAIL|code=snapshot_sha256_mismatch")
    snapshot = json.loads(snapshot_bytes)
    selector = json.loads(Path(selector_path).read_text(encoding="utf-8"))
    if snapshot.get("main_sha") != "c0bf60cb66cae83718c4e8463dae12e90d82cf56":
        raise SystemExit("phase=fg2_current_snapshot_responses|result=FAIL|code=snapshot_main_mismatch")
    if (
        selector.get("main_sha") != snapshot.get("main_sha")
        or selector.get("snapshot_sha256") != snapshot_sha
    ):
        raise SystemExit("phase=fg2_current_snapshot_responses|result=FAIL|code=selector_snapshot_binding_mismatch")
    profiles_by_id = {
        str(row.get("id", "")).lower(): row for row in snapshot.get("institutions", [])
        if isinstance(row, dict)
    }
    selected = selector.get("selected")
    if not isinstance(selected, list) or len(selected) > 10:
        raise SystemExit("phase=fg2_current_snapshot_responses|result=FAIL|code=selected_source_set_invalid")
    selected_ids = [str(row.get("institution_id") or "").lower() for row in selected if isinstance(row, dict)]
    if len(selected_ids) != len(selected) or any(not value for value in selected_ids) or len(set(selected_ids)) != len(selected_ids):
        raise SystemExit("phase=fg2_current_snapshot_responses|result=FAIL|code=selected_source_identity_invalid")

    staging_by_identity: dict[tuple[str, str], list[dict]] = {}
    for row in snapshot.get("staging", []):
        if not isinstance(row, dict):
            continue
        owner = str(row.get("institution_id") or "").lower()
        raw_url = row.get("url")
        if owner and isinstance(raw_url, str):
            staging_by_identity.setdefault((owner, normalize_url(raw_url)), []).append(row)

    responses: dict[str, dict] = {}
    route_owners: dict[str, str] = {}
    page_count = 0
    redirect_count = 0

    def add_route(url: str, institution_id: str, value: dict) -> None:
        key = normalize_url(url)
        prior_owner = route_owners.get(key)
        if prior_owner and prior_owner != institution_id:
            raise SystemExit("phase=fg2_current_snapshot_responses|result=FAIL|code=selected_seed_identity_collision")
        route_owners[key] = institution_id
        responses[url] = value
        responses[key] = value

    for source in selected:
        institution_id = str(source.get("institution_id", "")).lower()
        profile_row = profiles_by_id.get(institution_id)
        if not profile_row or not isinstance(profile_row.get("profile"), dict):
            raise SystemExit("phase=fg2_current_snapshot_responses|result=FAIL|code=selected_profile_missing")
        profile = profile_row["profile"]
        if (
            str(profile.get("institution_id") or "").lower() != institution_id
            or profile.get("profile_status", "active") != "active"
            or profile.get("discovery_enabled") is not True
            or profile.get("pipeline_enabled") is not True
        ):
            raise SystemExit("phase=fg2_current_snapshot_responses|result=FAIL|code=selected_profile_gate_invalid")
        slug = str(source.get("slug") or profile_row.get("slug") or "unknown")
        seed_urls = source.get("seed_urls")
        if not isinstance(seed_urls, list) or not seed_urls:
            raise SystemExit("phase=fg2_current_snapshot_responses|result=FAIL|code=selected_seed_list_missing")
        for ordinal, original in enumerate(seed_urls, start=1):
            if not isinstance(original, str):
                raise SystemExit("phase=fg2_current_snapshot_responses|result=FAIL|code=seed_url_invalid")
            url = normalize_url(original)
            parsed = urlsplit(url)
            if parsed.scheme != "https" or not parsed.hostname or parsed.query or parsed.fragment:
                raise SystemExit("phase=fg2_current_snapshot_responses|result=FAIL|code=seed_url_shape_invalid")
            matches = staging_by_identity.get((institution_id, url), [])
            if len(matches) > 1:
                # The real selector/harvester is responsible for quarantining
                # ambiguous identities before requesting them. A route is
                # still emitted so unrelated seeds in that source can run.
                matches = []
            prior = matches[0] if matches else {}
            effective = normalize_url(str(prior.get("effective_url") or url))
            canonical = normalize_url(str(prior.get("canonical_url") or effective))
            if effective != url:
                add_route(url, institution_id, {
                    "status": 301,
                    "content_type": "text/html; charset=utf-8",
                    "final_url": url,
                    "headers": {"location": effective},
                    "body": "",
                })
                redirect_count += 1
            add_route(effective, institution_id, {
                "status": 200,
                "content_type": "text/html; charset=utf-8",
                "final_url": effective,
                "body": _course_page(slug, ordinal, canonical, revision),
            })
            page_count += 1

    captured_dir = os.environ.get("FG2_CAPTURED_WEB_ARTIFACT_DIR")
    if captured_dir:
        responses = captured_routes(Path(captured_dir), snapshot, selector)
        supplement = os.environ.get("FG2_CAPTURED_WEB_SUPPLEMENT")
        if supplement:
            raw = Path(supplement).read_bytes()
            if hashlib.sha256(raw).hexdigest() != os.environ.get("FG2_CAPTURED_WEB_SUPPLEMENT_SHA256"):
                raise ValueError("capture supplement digest mismatch")
            extra = json.loads(raw)
            if any(not url.startswith("https://www.certus.edu.pe/") for url in extra):
                raise ValueError("capture supplement origin mismatch")
            if any(url in responses and responses[url] != route for url, route in extra.items()):
                raise ValueError("capture supplement conflicts with original")
            responses.update({url: {**route, "certus_capture": True} for url, route in extra.items()})
        page_count = sum(row["status"] == 200 for row in responses.values())
        redirect_count = sum(row["status"] == 301 for row in responses.values())
    encoded = json.dumps(responses, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    output = Path(output_path)
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        output.unlink(missing_ok=True)
        raise
    print(
        "phase=fg2_current_snapshot_responses|result=PASS|source=" + ("captured_real_web" if captured_dir else "synthetic")
        + f"|snapshot_sha256={snapshot_sha}|selected_sources={len(selected)}"
        + f"|pages={page_count}|redirects={redirect_count}|routes={len(responses)}"
        + f"|revision={revision}|external_http=0"
        + f"|sha256={hashlib.sha256(encoded).hexdigest()}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
