"""Synthetic two-window scenario for the scheduled sitemap transport limit."""

import json
import hashlib
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

import requests

HOST = "https://ssr.fg2.example"
SOURCE = "20000000-0000-0000-0000-000000000001"
DETAILS = [f"/programas/formacion-{number:02d}" for number in range(1, 12)]
TERMINAL_DETAIL = DETAILS[0]


def write_responses(directory):
    responses = json.loads(Path(__file__).with_name("responses_initial.json").read_text())
    original_url = f"{HOST}/programas/analitica-aplicada"
    original = responses[original_url]
    for number, path in enumerate(DETAILS, 1):
        url = f"{HOST}{path}"
        body = original["body"].replace(original_url, url)
        body = body.replace("Analítica Aplicada", f"Formación Profesional {number}")
        if path == TERMINAL_DETAIL:
            body = body.replace(
                "<title>Programa Formación Profesional 1 SSR</title>",
                "<title>AB</title>",
            ).replace(
                "<h1>Programa Formación Profesional 1</h1>",
                "<h1>AB</h1>",
            )
        responses[url] = {**original, "body": body}
    responses[f"{HOST}/sitemap.xml"]["body"] = (
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(f"<url><loc>{HOST}{path}</loc></url>" for path in DETAILS)
        + "</urlset>"
    )
    (directory / "sitemap-windows-responses.json").write_text(json.dumps(responses))


def inspect(directory, first_only=False):
    first = json.loads((directory / "sitemap-window-1.json").read_text())
    current = json.loads((directory / "fg2-cohort-manifest.json").read_text())
    first_source = next(row for row in first["institutions"] if row["institution_id"] == SOURCE)
    current_source = next(row for row in current["institutions"] if row["institution_id"] == SOURCE)
    event_rows = [
        json.loads(line)
        for line in (directory / "fg2-http-events.jsonl").read_text().splitlines()
    ]
    runs = [first["run_id"]] if first_only else [first["run_id"], current["run_id"]]
    if first_only:
        assert first_source["result"] == "deferred", first_source
        assert first_source["unique_urls"] == 10 and first_source["http_requests"] <= 20
    observed = {
        run: {row["path"] for row in event_rows
              if row.get("run_id") == run and row.get("boundary") == "harvester_budget"
              and row.get("host") == "ssr.fg2.example" and row.get("path") in DETAILS
              and row.get("status") == 200}
        for run in runs
    }
    first_details = observed[first["run_id"]]
    assert len(first_details) == 9, observed
    if first_only:
        print(f"phase=sitemap_window_1|result=PASS|details={len(first_details)}|urls=10")
        return
    assert first["run_id"] != current["run_id"]
    assert current_source["unique_urls"] <= 10 and current_source["http_requests"] <= 20
    second_details = observed[current["run_id"]]
    remaining = set(DETAILS) - first_details
    repeated = second_details & first_details
    print(
        f"phase=sitemap_window_2|observed={len(second_details)}|repeated={sorted(repeated)}"
        f"|pending_before={sorted(remaining)}|pending_after={sorted(remaining-second_details)}"
        f"|source_outcome={current_source['result']}",
        flush=True,
    )
    if second_details != remaining or current_source["result"] != "complete":
        raise SystemExit("SITEMAP_WINDOW_RESUME_NOT_PROVEN")


def verify_admin():
    from verify_admin_queue import ADMIN_ID, _jwt, call

    token = _jwt(role="authenticated", sub=ADMIN_ID)
    payload = {
        "p_first": 20, "p_after_cursor": None, "p_editorial_status": "pending_review",
        "p_quality_status": None, "p_institution_slug": "fg2-ssr-onboard",
    }
    result = call("admin_get_course_queue_filtered", payload, token)
    assert result.status_code == 200
    [queue] = result.json()
    assert queue.get("error") is None
    courses = queue["courses"]
    valid_details = [path for path in DETAILS if path != TERMINAL_DETAIL]
    expected_urls = {HOST + path for path in valid_details}
    assert len(courses) == len(valid_details), len(courses)
    assert len({row["course_id"] for row in courses}) == len(valid_details)
    assert {row["course_url"].rstrip("/") for row in courses} == expected_urls
    assert all(row["editorial_status"] == "pending_review" for row in courses)
    verify_lineage(courses)
    verify_terminal_rejection()
    print(
        f"phase=sitemap_windows_admin|result=PASS|pending_review={len(courses)}|"
        "terminal_rejections=1|duplicates=0"
    )


def verify_terminal_rejection():
    """Prove the first-window rejection was current, bound and downstream-free."""
    from fg2_bounded_run import (
        course_identity_url,
        url_sha256,
        verified_current_terminal_cleansing_exclusion,
    )

    requested_url = f"{HOST}{TERMINAL_DETAIL}"
    stages = _service_select(
        "staging_raw",
        filters={"institution_id": SOURCE, "url": requested_url},
        columns="id,institution_id,url,status,content_hash,metadata,discard_reason",
    )
    if len(stages) != 1:
        raise SystemExit("phase=sitemap_windows_terminal|result=FAIL|code=staging_cardinality")
    stage = stages[0]
    first = json.loads((Path("/run") / "sitemap-window-1.json").read_text())
    entries = [
        row for row in first.get("entries", [])
        if row.get("institution_id") == SOURCE
        and row.get("url_sha256") == url_sha256(requested_url)
    ]
    discoveries = {
        row.get("staging_id"): row
        for row in first.get("discovery_rows", [])
        if isinstance(row, dict)
    }
    if len(entries) != 1 or entries[0].get("staging_id") != stage.get("id"):
        raise SystemExit("phase=sitemap_windows_terminal|result=FAIL|code=manifest_entry_binding")
    proof = verified_current_terminal_cleansing_exclusion(
        stage,
        entry=entries[0],
        discovery=discoveries.get(stage.get("id")),
    )
    if stage.get("status") != "discarded" or not proof or proof.get("reason") != "name_too_short":
        raise SystemExit("phase=sitemap_windows_terminal|result=FAIL|code=terminal_reason_or_lineage")
    cleansed = _service_select(
        "cleansed_programs",
        filters={"staging_id": stage["id"]},
        columns="id,staging_id,institution_id,url,status",
    )
    if cleansed:
        raise SystemExit("phase=sitemap_windows_terminal|result=FAIL|code=cleansed_row_exists")
    courses = _service_select(
        "courses",
        filters={"institution_id": SOURCE},
        columns="id,institution_id,url",
    )
    if any(course_identity_url(row.get("url") or "") == course_identity_url(requested_url) for row in courses):
        raise SystemExit("phase=sitemap_windows_terminal|result=FAIL|code=course_row_exists")
    print(
        "phase=sitemap_windows_terminal|result=PASS|reason=name_too_short|"
        "current_run=bound|downstream=0"
    )


def _service_select(table, *, filters, columns):
    from sitecustomize import SERVICE_JWT
    from verify_admin_queue import BASE_URL

    _require_local_postgrest_origin(BASE_URL)

    response = requests.get(
        f"{BASE_URL}/rest/v1/{table}",
        params={"select": columns, **{key: f"eq.{value}" for key, value in filters.items()}},
        headers={
            "apikey": os.environ["FG2_FIXTURE_SECRET_API_KEY"],
            "Authorization": f"Bearer {SERVICE_JWT}",
        },
        timeout=10,
    )
    if response.status_code != 200:
        raise SystemExit(f"phase=sitemap_windows_lineage|result=FAIL|code={table}_http_{response.status_code}")
    try:
        rows = response.json()
    except ValueError:
        raise SystemExit(f"phase=sitemap_windows_lineage|result=FAIL|code={table}_response_shape") from None
    if not isinstance(rows, list):
        raise SystemExit(f"phase=sitemap_windows_lineage|result=FAIL|code={table}_response_shape")
    return rows


def _require_local_postgrest_origin(base_url):
    try:
        parsed = urlsplit(base_url)
        port = parsed.port
    except ValueError:
        raise SystemExit("phase=sitemap_windows_lineage|result=FAIL|code=unsafe_postgrest_origin") from None
    if (
        parsed.scheme != "http"
        or parsed.hostname != "postgrest"
        or port != 3000
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
    ):
        raise SystemExit("phase=sitemap_windows_lineage|result=FAIL|code=unsafe_postgrest_origin")


def _json_object(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return None
    return value if isinstance(value, dict) else None


def _digest_json(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def verify_lineage(admin_courses):
    """Bind every synthetic sitemap detail from source bytes through Admin."""
    core = Path(__file__).resolve().parents[2] / "scripts" / "core"
    if str(core) not in sys.path:
        sys.path.insert(0, str(core))
    from fg2_bounded_run import course_identity_url, url_sha256

    course_by_url = {
        course_identity_url(row.get("course_url") or ""): row.get("course_id")
        for row in admin_courses
    }
    expected_urls = {f"{HOST}{path}" for path in DETAILS if path != TERMINAL_DETAIL}
    if set(course_by_url) != {course_identity_url(url) for url in expected_urls}:
        raise SystemExit("phase=sitemap_windows_lineage|result=FAIL|code=admin_identity_set")

    proofs = []
    for requested_url in sorted(expected_urls):
        expected_identity = course_identity_url(requested_url)
        stages = _service_select(
            "staging_raw",
            filters={"institution_id": SOURCE, "url": requested_url},
            columns="id,institution_id,url,status,content_hash,effective_url,canonical_url",
        )
        if len(stages) != 1:
            raise SystemExit("phase=sitemap_windows_lineage|result=FAIL|code=staging_cardinality")
        stage = stages[0]
        content_sha = str(stage.get("content_hash") or "").lower()
        if (
            stage.get("status") != "processed"
            or len(content_sha) != 64
            or any(char not in "0123456789abcdef" for char in content_sha)
        ):
            raise SystemExit("phase=sitemap_windows_lineage|result=FAIL|code=staging_content_binding")

        cleansed_rows = _service_select(
            "cleansed_programs",
            filters={"staging_id": stage["id"]},
            columns="id,staging_id,institution_id,url,status,metadata",
        )
        if len(cleansed_rows) != 1:
            raise SystemExit("phase=sitemap_windows_lineage|result=FAIL|code=cleansed_cardinality")
        cleansed = cleansed_rows[0]
        clean_meta = _json_object(cleansed.get("metadata"))
        clean_evidence = (clean_meta or {}).get("modality_evidence")
        source_identity = course_identity_url(
            stage.get("canonical_url") or stage.get("effective_url") or stage.get("url") or ""
        )
        if (
            cleansed.get("staging_id") != stage["id"]
            or cleansed.get("institution_id") != SOURCE
            or cleansed.get("status") != "enriched"
            or course_identity_url(cleansed.get("url") or "") != source_identity
            or not isinstance(clean_evidence, dict)
            or clean_evidence.get("version") != 1
            or clean_evidence.get("source") != "cleansing_text"
            or clean_evidence.get("staging_id") != stage["id"]
            or clean_evidence.get("institution_id") != SOURCE
            or clean_evidence.get("source_content_sha256") != content_sha
            or clean_evidence.get("source_url_sha256") != url_sha256(stage["url"])
            or clean_evidence.get("cleansed_url_sha256") != url_sha256(cleansed["url"])
        ):
            raise SystemExit("phase=sitemap_windows_lineage|result=FAIL|code=cleansed_content_lineage")

        enriched_rows = _service_select(
            "enriched_programs",
            filters={"cleansed_id": cleansed["id"]},
            columns="id,cleansed_id,institution_id,url,status,metadata",
        )
        if len(enriched_rows) != 1:
            raise SystemExit("phase=sitemap_windows_lineage|result=FAIL|code=enriched_cardinality")
        enriched = enriched_rows[0]
        enriched_meta = _json_object(enriched.get("metadata"))
        field_provenance = (enriched_meta or {}).get("field_provenance")
        modality_provenance = (
            field_provenance.get("modality") if isinstance(field_provenance, dict) else None
        )
        if (
            enriched.get("cleansed_id") != cleansed["id"]
            or enriched.get("institution_id") != SOURCE
            or enriched.get("status") != "synced"
            or course_identity_url(enriched.get("url") or "") != source_identity
            or not isinstance(modality_provenance, dict)
            or modality_provenance.get("cleansed_id") != cleansed["id"]
            or modality_provenance.get("staging_id") != stage["id"]
            or modality_provenance.get("institution_id") != SOURCE
            or modality_provenance.get("url_sha256") != url_sha256(cleansed["url"])
        ):
            raise SystemExit("phase=sitemap_windows_lineage|result=FAIL|code=enriched_identity_lineage")

        extraction_trace = (enriched_meta or {}).get("extraction_trace", [])
        if not isinstance(extraction_trace, list):
            raise SystemExit("phase=sitemap_windows_lineage|result=FAIL|code=extraction_trace_shape")
        for item in extraction_trace:
            if not isinstance(item, dict):
                raise SystemExit("phase=sitemap_windows_lineage|result=FAIL|code=extraction_trace_entry")
            if item.get("source_content_sha256") is not None and (
                item.get("source_content_sha256") != content_sha
                or item.get("staging_id") != stage["id"]
                or item.get("institution_id") != SOURCE
                or item.get("source_url_sha256") != url_sha256(stage["url"])
                or item.get("cleansed_url_sha256") != url_sha256(cleansed["url"])
            ):
                raise SystemExit("phase=sitemap_windows_lineage|result=FAIL|code=extraction_trace_lineage")

        course_id = course_by_url[expected_identity]
        course_rows = _service_select(
            "courses", filters={"id": course_id},
            columns="id,institution_id,url",
        )
        if (
            len(course_rows) != 1
            or course_rows[0].get("institution_id") != SOURCE
            or course_identity_url(course_rows[0].get("url") or "") != source_identity
        ):
            raise SystemExit("phase=sitemap_windows_lineage|result=FAIL|code=course_identity_lineage")
        editorial_rows = _service_select(
            "course_editorial_state", filters={"course_id": course_id},
            columns="course_id,editorial_status,published_at",
        )
        if (
            len(editorial_rows) != 1
            or editorial_rows[0].get("editorial_status") != "pending_review"
            or editorial_rows[0].get("published_at") is not None
        ):
            raise SystemExit("phase=sitemap_windows_lineage|result=FAIL|code=editorial_gate")

        cleansed_digest = _digest_json({
            "id": cleansed["id"],
            "staging_id": cleansed["staging_id"],
            "institution_id": cleansed["institution_id"],
            "url_sha256": url_sha256(cleansed["url"]),
            "status": cleansed["status"],
            "source_content_sha256": clean_evidence["source_content_sha256"],
        })
        enriched_digest = _digest_json({
            "id": enriched["id"],
            "cleansed_id": enriched["cleansed_id"],
            "institution_id": enriched["institution_id"],
            "url_sha256": url_sha256(enriched["url"]),
            "status": enriched["status"],
            "source_content_sha256": content_sha,
            "cleansed_lineage_sha256": cleansed_digest,
            "modality_provenance": {
                key: modality_provenance.get(key)
                for key in (
                    "source", "value", "cleansed_id", "staging_id",
                    "institution_id", "url_sha256",
                )
            },
        })
        proof = {
            "requested_url_sha256": url_sha256(requested_url),
            "staging_id": stage["id"],
            "source_content_sha256": content_sha,
            "cleansed_id": cleansed["id"],
            "cleansed_content_sha256": clean_evidence["source_content_sha256"],
            "cleansed_lineage_sha256": cleansed_digest,
            "enriched_id": enriched["id"],
            "enriched_source_stage_id": modality_provenance["staging_id"],
            "enriched_lineage_sha256": enriched_digest,
            "course_id": course_id,
            "editorial_status": editorial_rows[0]["editorial_status"],
        }
        proofs.append(proof)

    if len({item["staging_id"] for item in proofs}) != len(expected_urls):
        raise SystemExit("phase=sitemap_windows_lineage|result=FAIL|code=duplicate_staging_identity")
    digest = hashlib.sha256(
        json.dumps(proofs, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    print(
        f"phase=sitemap_windows_lineage|result=PASS|rows={len(proofs)}|"
        f"stage_clean_enriched_course={len(expected_urls)}|content_hash_links={len(expected_urls)}|"
        f"cleansed_enriched_hashes={len(expected_urls)}|editorial=pending_review|"
        f"lineage_sha256={digest}"
    )


if __name__ == "__main__":
    command = sys.argv[1]
    directory = Path("/run")
    if command == "generate":
        write_responses(directory)
    elif command == "admin":
        verify_admin()
    else:
        inspect(directory, first_only=command == "first")
