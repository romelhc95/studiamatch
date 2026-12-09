"""Fixture-only API-key adapter for the isolated FG1 PostgREST E2E."""

import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import time
from urllib.parse import urlsplit, urlunsplit
import requests


def _b64url(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _jwt(role):
    secret = os.environ["FG1_FIXTURE_JWT_SECRET"].encode("utf-8")
    header = _b64url(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    claims = {"role": role, "iat": int(time.time()), "exp": int(time.time()) + 1800}
    payload = _b64url(json.dumps(claims, separators=(",", ":")).encode())
    signing_input = f"{header}.{payload}".encode("ascii")
    signature = _b64url(hmac.new(secret, signing_input, hashlib.sha256).digest())
    return f"{header}.{payload}.{signature}"


def _fixture_headers(self, use_service_role=None):
    role = os.environ.get("FG1_FIXTURE_DB_ROLE", "service_role")
    fixture_token = _jwt(role)
    return {
        "apikey": os.environ["NEXT_SUPABASE_SECRET_KEY"],
        "Authorization": f"Bearer {fixture_token}",
        "Content-Type": "application/json",
    }


from shared.db_client import DatabaseClient, DatabaseWriteOutcomeUnknown  # noqa: E402

DatabaseClient._get_headers = _fixture_headers

for _method_name in ("get", "post"):
    _original_request = getattr(requests, _method_name)

    def _install_postgrest_root_adapter(method_name, original_request):
        def _adapt(url, *args, **kwargs):
            parsed = urlsplit(str(url))
            if parsed.netloc == "postgrest:3000" and parsed.path.startswith("/rest/v1/"):
                url = urlunsplit((
                    parsed.scheme,
                    parsed.netloc,
                    parsed.path.removeprefix("/rest/v1"),
                    parsed.query,
                    "",
                ))
            return original_request(url, *args, **kwargs)

        return _adapt

    setattr(requests, _method_name, _install_postgrest_root_adapter(_method_name, _original_request))

_original_insert_once = DatabaseClient.insert_once_raise


def _insert_once_with_race_barrier(self, table, data):
    barrier = os.environ.get("FG1_FIXTURE_BARRIER_DIR")
    worker = os.environ.get("FG1_FIXTURE_WORKER")
    if table == "institutions" and barrier and worker:
        directory = Path(barrier)
        (directory / f"arrived-{worker}").touch(exist_ok=True)
        deadline = time.monotonic() + 20
        while not all((directory / f"arrived-{name}").exists() for name in ("a", "b")):
            if time.monotonic() >= deadline:
                raise RuntimeError("fixture_concurrency_barrier_timeout")
            time.sleep(0.02)
    rows = _original_insert_once(self, table, data)
    lost_response_slug = os.environ.get("FG1_FIXTURE_LOST_RESPONSE_SLUG")
    if table == "institutions" and lost_response_slug and data.get("slug") == lost_response_slug:
        raise DatabaseWriteOutcomeUnknown(
            "fixture lost the confirmed insert response after commit",
            table="institutions",
        )
    return rows


DatabaseClient.insert_once_raise = _insert_once_with_race_barrier
