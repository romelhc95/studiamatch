"""Build offline HTML fixtures from the selected-profile snapshot; performs no HTTP."""
from __future__ import annotations

import hashlib
import json
import sys
from html import escape
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit


def normalize(value: str) -> str:
    parsed = urlsplit(value)
    path = parsed.path or "/"
    if path != "/":
        path = path.rstrip("/")
    return urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), path, parsed.query, ""))


def html_page(label: str, canonical: str, revision: str) -> str:
    escaped = escape(canonical, quote=True)
    title = escape("Fixture local course " + label)
    description = escape(
        "Contenido sintético de regresión, aislado en PG17. "
        "Incluye objetivos, duración y descripción para ejercitar el flujo completo."
    )
    return (
        "<!doctype html><html><head><title>" + title + "</title>"
        '<link rel="canonical" href="' + escaped + '">'
        '<meta name="description" content="' + description + '">'
        "</head><body><main><h1>" + title + "</h1><p>" + description
        + "</p><h2>Objetivos</h2><p>Contenido local sintético para el E2E. "
        + escape(revision) + "</p>"
        "</main></body></html>"
    )


def main() -> None:
    if len(sys.argv) != 4:
        raise SystemExit("phase=fg2_291_responses|result=FAIL|code=expected_snapshot_output_and_revision")
    raw = Path(sys.argv[1]).read_bytes()
    snapshot = json.loads(raw)
    profiles = snapshot["profiles"]
    rows = snapshot["rows"]
    blocked = snapshot["blocked"]
    if len(profiles) != 5 or len(rows) != 14 or len(blocked) != 1:
        raise SystemExit("phase=fg2_291_responses|result=FAIL|code=snapshot_shape_mismatch")
    response_rows = {}
    for row in rows:
        response_rows.setdefault(str(row["institution_id"]).lower(), []).append(row)

    responses = {}
    certus = next(item for item in profiles if item["slug"] == "certus")
    certus_rows = response_rows[str(certus["id"]).lower()]
    certus_urls = [row["url"] for row in certus_rows]
    budget_tail = urlunsplit(
        (urlsplit(certus["website_url"]).scheme, urlsplit(certus["website_url"]).netloc,
         "/curso/fg2-budget-tail/", "", "")
    )
    certus_urls.append(budget_tail)
    locs = "".join("<url><loc>" + escape(url) + "</loc></url>" for url in certus_urls)
    sitemap = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + locs + "</urlset>"
    )
    sitemap_url = urlunsplit(
        (urlsplit(certus["website_url"]).scheme, urlsplit(certus["website_url"]).netloc, "/sitemap.xml", "", "")
    )
    responses[normalize(sitemap_url)] = {
        "status": 200,
        "content_type": "application/xml; charset=utf-8",
        "final_url": normalize(sitemap_url),
        "body": sitemap,
    }

    row_by_url = {normalize(row["url"]): row for row in rows}
    for profile_item in profiles:
        institution_id = str(profile_item["id"]).lower()
        profile = profile_item["profile"]
        urls = certus_urls if profile_item["slug"] == "certus" else list(profile.get("seed_urls") or [])
        # Scheduled selection rotates the full seed list before the harvester
        # applies its per-institution URL budget. Provide deterministic offline
        # pages for every captured seed so the fixture does not depend on the
        # current rotation offset.
        for ordinal, original in enumerate(urls):
            key = normalize(original)
            row = row_by_url.get(key)
            canonical = normalize((row or {}).get("canonical_url") or original)
            effective = normalize((row or {}).get("effective_url") or original)
            label = profile_item["slug"] + "-" + str(ordinal + 1)
            body = html_page(label, canonical, sys.argv[3])
            responses[key] = {
                "status": 200,
                "content_type": "text/html; charset=utf-8",
                "final_url": effective,
                "body": body,
            }

    target = Path(sys.argv[2])
    target.write_text(json.dumps(responses, ensure_ascii=False, sort_keys=True, separators=(",", ":")), encoding="utf-8")
    target.chmod(0o644)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    print(
        "phase=fg2_291_responses|result=PASS|profiles=5|routes="
        + str(len(responses)) + "|source=synthetic|http=0|sha256=" + digest
    )


if __name__ == "__main__":
    main()
