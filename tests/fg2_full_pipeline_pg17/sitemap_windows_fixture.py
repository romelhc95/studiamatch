"""Synthetic two-window scenario for the scheduled sitemap transport limit."""

import json
import sys
from pathlib import Path

HOST = "https://ssr.fg2.example"
SOURCE = "20000000-0000-0000-0000-000000000001"
DETAILS = [f"/programas/formacion-{number:02d}" for number in range(1, 12)]


def write_responses(directory):
    responses = json.loads(Path(__file__).with_name("responses_initial.json").read_text())
    original_url = f"{HOST}/programas/analitica-aplicada"
    original = responses[original_url]
    for number, path in enumerate(DETAILS, 1):
        url = f"{HOST}{path}"
        body = original["body"].replace(original_url, url)
        body = body.replace("Analítica Aplicada", f"Formación Profesional {number}")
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
    assert len(courses) == len(DETAILS), len(courses)
    assert len({row["course_id"] for row in courses}) == len(DETAILS)
    assert {row["course_url"].rstrip("/") for row in courses} == {HOST + path for path in DETAILS}
    assert all(row["editorial_status"] == "pending_review" for row in courses)
    print(f"phase=sitemap_windows_admin|result=PASS|pending_review={len(courses)}|duplicates=0")


if __name__ == "__main__":
    command = sys.argv[1]
    directory = Path("/run")
    if command == "generate":
        write_responses(directory)
    elif command == "admin":
        verify_admin()
    else:
        inspect(directory, first_only=command == "first")
