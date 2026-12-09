"""Download only three allowlisted markers from pinned GitHub job logs.

The Actions API returns a short-lived redirect. The GitHub credential is used
only for the api.github.com request; the redirect target is fetched without it.
Raw job logs are read in memory under a strict cap and are never written to disk.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
import pathlib
import re
import sys
from collections.abc import Callable
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from scripts.security.h2_v1_adapter import (
    MAX_LOG_BYTES,
    extract_verified_job_log_markers,
    extract_zero_pending_report_marker,
)

API_ORIGIN = "https://api.github.com"
MAX_REDIRECT_URL_BYTES = 16 * 1024
MAX_REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _status(response) -> int | None:
    getter = getattr(response, "getcode", None)
    value = getter() if callable(getter) else getattr(response, "code", None)
    return value if type(value) is int else None


def _header(response, name: str) -> str | None:
    getter = getattr(response, "getheader", None)
    if callable(getter):
        return getter(name)
    headers = getattr(response, "headers", None)
    return headers.get(name) if headers is not None and hasattr(headers, "get") else None


def _validate_log_redirect(location: str | None) -> str:
    if not isinstance(location, str) or not location or len(location.encode("utf-8")) > MAX_REDIRECT_URL_BYTES:
        raise ValueError("GitHub job-log redirect URL is missing or oversized")
    try:
        parsed = urlsplit(location)
        port = parsed.port
        host = parsed.hostname
        if parsed.scheme != "https" or not host or parsed.username or parsed.password or port not in (None, 443):
            raise ValueError
        if parsed.fragment or "." not in host:
            raise ValueError
        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            raise ValueError
    except ValueError as exc:
        raise ValueError("GitHub job-log redirect must be an absolute HTTPS download URL") from exc
    return location


def _open(opener, request: Request):
    try:
        return opener.open(request, timeout=30)
    except HTTPError as exc:
        return exc
    except Exception as exc:
        raise ValueError("GitHub job-log request failed") from exc


def _read_log_body(response) -> str:
    if _status(response) != 200:
        raise ValueError("GitHub job-log download did not return HTTP 200")
    content_length = _header(response, "Content-Length")
    if content_length is not None:
        try:
            size = int(content_length)
        except (TypeError, ValueError) as exc:
            raise ValueError("GitHub job-log Content-Length is invalid") from exc
        if size < 0 or size > MAX_LOG_BYTES:
            raise ValueError("GitHub job log exceeds the size limit")
    try:
        raw = response.read(MAX_LOG_BYTES + 1)
    except Exception as exc:
        raise ValueError("GitHub job-log body could not be read") from exc
    if not isinstance(raw, bytes) or len(raw) > MAX_LOG_BYTES:
        raise ValueError("GitHub job log exceeds the size limit")
    return raw.decode("utf-8", errors="replace")


def _fetch_one(opener, repository: str, job_id: int, token: str) -> str:
    api_url = f"{API_ORIGIN}/repos/{repository}/actions/jobs/{job_id}/logs"
    api_request = Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "User-Agent": "StudiaMatch-H2-evidence-validator",
        },
    )
    redirect_response = _open(opener, api_request)
    try:
        if _status(redirect_response) != 302:
            raise ValueError("GitHub Actions job-log API did not return the expected HTTP 302")
        download_url = _validate_log_redirect(_header(redirect_response, "Location"))
    finally:
        close = getattr(redirect_response, "close", None)
        if callable(close):
            close()

    # Deliberately omit Authorization and do not follow any second redirect.
    download_request = Request(download_url, headers={"Accept": "text/plain"})
    download_response = _open(opener, download_request)
    try:
        return _read_log_body(download_response)
    finally:
        close = getattr(download_response, "close", None)
        if callable(close):
            close()


def fetch_h2_v1_job_log_markers(
    repository: str,
    report_job_id: int,
    apply_job_id: int,
    verify_job_id: int,
    token: str,
    *,
    opener=None,
) -> dict[str, str]:
    """Fetch Report, Apply and Verify logs; return only their fixed markers."""
    if API_ORIGIN != "https://api.github.com":
        raise ValueError("GitHub API origin is not approved")
    if not isinstance(repository, str) or MAX_REPO.fullmatch(repository) is None:
        raise ValueError("GitHub repository identity is invalid")
    job_ids = (report_job_id, apply_job_id, verify_job_id)
    if any(type(job_id) is not int or job_id <= 0 for job_id in job_ids):
        raise ValueError("GitHub job ids must be positive integers")
    if len(set(job_ids)) != len(job_ids):
        raise ValueError("Report, Apply and Verify job ids must be distinct")
    if not isinstance(token, str) or not token:
        raise ValueError("GitHub Actions read token is unavailable")
    active_opener = opener if opener is not None else build_opener(_NoRedirect())
    report_log = _fetch_one(active_opener, repository, report_job_id, token)
    extract_zero_pending_report_marker("Report pending migrations", report_log)
    apply_log = _fetch_one(active_opener, repository, apply_job_id, token)
    verify_log = _fetch_one(active_opener, repository, verify_job_id, token)
    return extract_verified_job_log_markers(
        "Report pending migrations", report_log,
        "Apply pending migrations", apply_log,
        "Verify target schema", verify_log,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repository", required=True)
    parser.add_argument("--report-job-id", required=True, type=int)
    parser.add_argument("--apply-job-id", required=True, type=int)
    parser.add_argument("--verify-job-id", required=True, type=int)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        markers = fetch_h2_v1_job_log_markers(
            args.repository, args.report_job_id, args.apply_job_id, args.verify_job_id,
            os.environ.get("GITHUB_TOKEN", "")
        )
        pathlib.Path(args.output).write_text(
            json.dumps(markers, ensure_ascii=True, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
    except (OSError, ValueError) as exc:
        print(f"H2 legacy job-log marker fetch failed: {exc}", file=sys.stderr)
        return 1
    print(f"H2 legacy job-log markers saved at {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
