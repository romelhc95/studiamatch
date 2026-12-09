"""Local PostgREST auth bridge and opt-in, bounded real-egress rehearsal guard."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import stat
import sys
import time
import re
import platform
import sys
import threading
from urllib.parse import urlsplit, urlunsplit

import requests
from fg2_real_external_policy import (
    ExternalEffectRejected,
    ProviderTicket,
    WebTicket,
    policy_from_environment,
)


def _load_private_binding(file_variable: str, value_variable: str, *, required: bool) -> None:
    raw_path = os.environ.get(file_variable, "")
    if not raw_path:
        if required:
            raise RuntimeError("local_provider_secret_unavailable") from None
        return
    path = Path(raw_path)
    nofollow = getattr(os, "O_NOFOLLOW", None)
    if nofollow is None:
        raise RuntimeError("local_provider_secret_no_follow_unavailable") from None
    flags = os.O_RDONLY | nofollow
    try:
        descriptor = os.open(path, flags)
        handle = None
        try:
            info = os.fstat(descriptor)
            if (
                not stat.S_ISREG(info.st_mode)
                or stat.S_IMODE(info.st_mode) != 0o600
                or info.st_nlink != 1
                or info.st_size < 1
                or info.st_size > 4096
            ):
                raise RuntimeError("local_provider_secret_metadata_invalid") from None
            handle = os.fdopen(descriptor, "rb")
            raw = handle.read(4097)
        except BaseException:
            if handle is not None:
                handle.close()
            else:
                try:
                    os.close(descriptor)
                except OSError:
                    pass
            raise
        else:
            handle.close()
    except OSError:
        raise RuntimeError("local_provider_secret_unavailable") from None
    if len(raw) > 4096:
        raise RuntimeError("local_provider_secret_metadata_invalid") from None
    try:
        value = raw.decode("ascii").rstrip("\r\n")
    except UnicodeDecodeError:
        raise RuntimeError("local_provider_secret_metadata_invalid") from None
    if not value or any(char in value for char in "\r\n\x00"):
        raise RuntimeError("local_provider_secret_metadata_invalid") from None
    os.environ[value_variable] = value


_real_mode = os.environ.get("FG2_REAL_EGRESS_MODE") == "1"
_local_schedule = os.environ.get("FG2_LOCAL_SCHEDULE_SIMULATION") == "1"
_local_schedule_preflight_only = os.environ.get("FG2_LOCAL_SCHEDULE_PREFLIGHT_ONLY") == "1"
_local_process_stage = os.environ.get("FG2_LOCAL_PROCESS_STAGE", "unknown")
_local_write_budget_raw = os.environ.get("FG2_LOCAL_DB_MAX_WRITES", "100")
try:
    _local_write_budget = int(_local_write_budget_raw)
except ValueError:
    raise RuntimeError("local_schedule_write_budget_invalid") from None
if _local_schedule and not 0 <= _local_write_budget <= 1000:
    raise RuntimeError("local_schedule_write_budget_invalid")

if _local_schedule:
    for _db_url_name in ("SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_URL"):
        _db_url = os.environ.get(_db_url_name, "")
        _db_parts = urlsplit(_db_url)
        if (
            _db_parts.scheme != "http"
            or _db_parts.hostname != "postgrest"
            or _db_parts.port != 3000
            or _db_parts.path not in {"", "/"}
            or _db_parts.username is not None
            or _db_parts.password is not None
            or _db_parts.query
            or _db_parts.fragment
        ):
            raise RuntimeError("local_schedule_database_destination_rejected") from None
    if os.environ.get("PYTHON_DOTENV_DISABLED") != "1":
        raise RuntimeError("local_schedule_dotenv_not_disabled") from None
    if any(os.environ.get(name, "").strip() for name in (
        "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"
    )):
        raise RuntimeError("local_schedule_proxy_environment_rejected") from None
    if os.environ.get("FG2_LOCAL_SCHEDULE_PREFLIGHT_ONLY") != "1":
        raise RuntimeError("local_schedule_egress_policy_missing") from None
    if (
        os.environ.get("GITHUB_EVENT_NAME") != "schedule"
        or os.environ.get("GITHUB_REF") != "refs/heads/main"
        or os.environ.get("GITHUB_REF_NAME") != "main"
        or not re.fullmatch(r"[0-9]+", os.environ.get("GITHUB_RUN_ID", ""))
        or not re.fullmatch(r"[1-9][0-9]*", os.environ.get("GITHUB_RUN_ATTEMPT", ""))
        or not re.fullmatch(r"[0-9a-f]{40}", os.environ.get("GITHUB_SHA", ""))
    ):
        raise RuntimeError("local_schedule_context_rejected") from None

    _script_name = Path(sys.argv[0] if sys.argv else "").name
    _process_stage = os.environ.get("FG2_LOCAL_PROCESS_STAGE", "")
    _is_harvest_process = _script_name in {"master_orchestrator.py", "universal_harvester.py"} or _process_stage == "harvesting"
    if _is_harvest_process:
        if (
            os.environ.get("FG2_SCHEDULED_COHORT") != "true"
            or os.environ.get("FG2_COHORT_SCOPED") != "true"
            or os.environ.get("FG2_CONTROLLED_FIRST_RUN") != "false"
            or os.environ.get("FG2_RECOVERY_ENRICHMENT") != "false"
            or os.environ.get("FG2_APPROVED_LOT_SELECTION") != "rotation_prefix"
            or any(os.environ.get(name, "") for name in (
                "FG2_APPROVED_LOT_REFERENCE", "FG2_APPROVED_LOT_SHA256", "FG2_APPROVED_LOT_MANIFEST_B64"
            ))
            or not re.fullmatch(r"[0-9]{10}", os.environ.get("JOB_START_TIME", ""))
        ):
            raise RuntimeError("local_schedule_harvest_flags_rejected") from None

    if _process_stage in {"cleansing", "enrichment", "sync"} or _script_name in {
        "cleansing_worker.py", "enrichment_worker.py", "sync_vector_worker.py"
    }:
        try:
            _manifest_b64 = os.environ["FG2_COHORT_MANIFEST_B64"]
            _manifest_sha = os.environ["FG2_COHORT_MANIFEST_SHA256"].lower()
            _manifest_raw = base64.b64decode(_manifest_b64, validate=True)
            _manifest_path = Path(os.environ["RUNNER_TEMP"]) / "fg2-cohort-manifest.json"
        except (KeyError, ValueError, base64.binascii.Error):
            raise RuntimeError("local_schedule_manifest_binding_rejected") from None
        if (
            not re.fullmatch(r"[0-9a-f]{64}", _manifest_sha)
            or hashlib.sha256(_manifest_raw).hexdigest() != _manifest_sha
            or not _manifest_path.is_file()
            or hashlib.sha256(_manifest_path.read_bytes()).hexdigest() != _manifest_sha
            or _manifest_raw != _manifest_path.read_bytes()
        ):
            raise RuntimeError("local_schedule_manifest_binding_rejected") from None
    if _process_stage in {"enrichment", "sync"} or _script_name in {"enrichment_worker.py", "sync_vector_worker.py"}:
        if os.environ.get("FG2_REQUIRE_REAL_PROVIDER") != "true":
            raise RuntimeError("local_schedule_real_provider_required") from None
    if _process_stage == "enrichment" or _script_name == "enrichment_worker.py":
        if os.environ.get("FG2_LOCAL_REQUIRE_PROVIDER_BINDINGS") != "1":
            raise RuntimeError("local_provider_secret_binding_required") from None
    if any(os.environ.get(name) == "1" for name in (
        "FG2_FIXTURE_PROVIDER_ADAPTER", "FG2_FIXTURE_PROVIDER_HTTP", "FG2_FIXTURE_TRACE_FAILURE_FILE"
    )) or any(name in os.environ for name in (
        "FG2_FIXTURE_MANIFEST_B64", "FG2_FIXTURE_MANIFEST_SHA256", "FG2_FIXTURE_RESTORED_MANIFEST"
    )):
        raise RuntimeError("local_schedule_fixture_route_rejected") from None


def _safe_process_stage() -> str:
    basename = Path(sys.argv[0] if sys.argv else "").name
    return {
        "master_orchestrator.py": "harvesting_master",
        "universal_harvester.py": "harvesting_child",
        "cleansing_worker.py": "cleansing",
        "enrichment_worker.py": "enrichment",
        "sync_vector_worker.py": "sync",
        "run_entrypoint.py": _local_process_stage,
    }.get(basename, _local_process_stage)


def _schedule_log(event: dict) -> None:
    if not _local_schedule:
        return
    target_dir = Path(os.environ.get("FG2_SCHEDULE_EVIDENCE_DIR", "/runner/evidence"))
    target_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(target_dir, 0o700)
    target = target_dir / "local-schedule-boundaries.jsonl"
    line = json.dumps(event, sort_keys=True, separators=(",", ":")).encode() + b"\n"
    descriptor = os.open(target, os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
    try:
        os.write(descriptor, line)
    finally:
        os.close(descriptor)


def _write_effective_schedule_config() -> None:
    if not _local_schedule:
        return
    run_temp = Path(os.environ.get("RUNNER_TEMP", "/runner/temp"))
    manifest_path = run_temp / "fg2-cohort-manifest.json"
    manifest_file_sha = hashlib.sha256(manifest_path.read_bytes()).hexdigest() if manifest_path.is_file() else None
    manifest_b64_sha = None
    manifest_b64 = os.environ.get("FG2_COHORT_MANIFEST_B64")
    if manifest_b64:
        try:
            manifest_b64_sha = hashlib.sha256(base64.b64decode(manifest_b64, validate=True)).hexdigest()
        except (ValueError, base64.binascii.Error):
            manifest_b64_sha = "invalid_base64"
    manifest_sha = manifest_file_sha or manifest_b64_sha
    manifest_sha_env = os.environ.get("FG2_COHORT_MANIFEST_SHA256")
    manifest_matches = None
    if manifest_sha_env:
        manifest_matches = manifest_sha == manifest_sha_env
    secret_names = (
        "NEXT_SUPABASE_PUBLISHABLE_KEY", "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY",
        "NEXT_SUPABASE_SECRET_KEY", "OPENAI_API_KEY", "CF_API_TOKEN", "CF_ACCOUNT_ID",
    )
    url_hosts = {}
    for name in ("SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_URL"):
        url_hosts[name] = urlsplit(os.environ.get(name, "")).hostname
    report = {
        "evidence_kind": "local_rehearsal",
        "local_simulated_schedule": True,
        "stage": _safe_process_stage(),
        "script": Path(sys.argv[0] if sys.argv else "").name,
        "event": os.environ.get("GITHUB_EVENT_NAME"),
        "ref": os.environ.get("GITHUB_REF"),
        "ref_name": os.environ.get("GITHUB_REF_NAME"),
        "run_id": os.environ.get("GITHUB_RUN_ID"),
        "run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
        "source_sha": os.environ.get("GITHUB_SHA"),
        "job_start_time": os.environ.get("JOB_START_TIME"),
        "automation_enabled": os.environ.get("AUTOMATION_ENABLED"),
        "production_writers_paused": os.environ.get("PRODUCTION_WRITERS_PAUSED"),
        "scheduled_cohort": os.environ.get("FG2_SCHEDULED_COHORT"),
        "cohort_scoped": os.environ.get("FG2_COHORT_SCOPED"),
        "controlled_first_run": os.environ.get("FG2_CONTROLLED_FIRST_RUN"),
        "recovery_enrichment": os.environ.get("FG2_RECOVERY_ENRICHMENT"),
        "approved_lot_selection": os.environ.get("FG2_APPROVED_LOT_SELECTION"),
        "approved_lot_reference_present": bool(os.environ.get("FG2_APPROVED_LOT_REFERENCE")),
        "approved_lot_sha256_present": bool(os.environ.get("FG2_APPROVED_LOT_SHA256")),
        "approved_lot_manifest_present": bool(os.environ.get("FG2_APPROVED_LOT_MANIFEST_B64")),
        "require_real_provider": os.environ.get("FG2_REQUIRE_REAL_PROVIDER"),
        "python_dotenv_disabled": os.environ.get("PYTHON_DOTENV_DISABLED"),
        "python_path": os.environ.get("PYTHONPATH"),
        "python_encoding": os.environ.get("PYTHONIOENCODING"),
        "python_dontwritebytecode": os.environ.get("PYTHONDONTWRITEBYTECODE"),
        "schedule_preflight_only": _local_schedule_preflight_only,
        "local_db_max_writes": _local_write_budget,
        "proxy_vars_set": any(os.environ.get(name, "").strip() for name in (
            "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"
        )),
        "database_hosts": url_hosts,
        "secret_presence_only": {name: bool(os.environ.get(name)) for name in secret_names},
        "private_binding_file_presence_only": {
            name: bool(os.environ.get(name)) and Path(os.environ[name]).is_file()
            for name in (
                "FG2_LOCAL_OPENAI_KEY_FILE", "FG2_LOCAL_CLOUDFLARE_ACCOUNT_ID_FILE",
                "FG2_LOCAL_CLOUDFLARE_API_TOKEN_FILE",
            )
        },
        "manifest_sha256": manifest_sha,
        "manifest_file_sha256": manifest_file_sha,
        "manifest_b64_sha256": manifest_b64_sha,
        "manifest_sha_env": manifest_sha_env,
        "manifest_environment_matches_file": manifest_matches,
        "runner_paths": {
            name: os.environ.get(name)
            for name in ("RUNNER_TEMP", "GITHUB_OUTPUT", "GITHUB_ENV", "GITHUB_STEP_SUMMARY")
        },
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "actions_node24_flag": os.environ.get("FORCE_JAVASCRIPT_ACTIONS_TO_NODE24"),
        "offline_egress_block": _local_schedule_preflight_only,
    }
    target_dir = Path(os.environ.get("FG2_SCHEDULE_EVIDENCE_DIR", "/runner/evidence"))
    target_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(target_dir, 0o700)
    filename = f"process-{os.environ.get('GITHUB_RUN_ID', 'unknown')}-{report['stage']}-{os.getpid()}.json"
    target = target_dir / filename
    descriptor = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        os.write(descriptor, json.dumps(report, sort_keys=True, separators=(",", ":")).encode())
    finally:
        os.close(descriptor)


_local_write_lock = threading.Lock()
_local_writes = 0


def _guard_curl_preflight() -> None:
    if not _local_schedule_preflight_only:
        return
    try:
        from curl_cffi.requests import AsyncSession as _CurlAsyncSession
        from curl_cffi.requests import Session as _CurlSession
    except ImportError:
        return

    def _deny_sync(self, method, url, *args, **kwargs):
        host = urlsplit(str(url)).hostname or "invalid"
        _schedule_log({"event": "external_request_blocked_before_transport", "host": host, "method": str(method).upper(), "stage": _safe_process_stage()})
        raise ExternalEffectRejected("local_schedule_preflight_external_transport_blocked")

    async def _deny_async(self, method, url, *args, **kwargs):
        host = urlsplit(str(url)).hostname or "invalid"
        _schedule_log({"event": "external_request_blocked_before_transport", "host": host, "method": str(method).upper(), "stage": _safe_process_stage()})
        raise ExternalEffectRejected("local_schedule_preflight_external_transport_blocked")

    _CurlSession.request = _deny_sync
    _CurlAsyncSession.request = _deny_async


_guard_curl_preflight()
_openai_budget = os.environ.get("FG2_REAL_OPENAI_MAX_CALLS", "0")
try:
    _openai_budget = int(_openai_budget)
except ValueError:
    raise RuntimeError("provider_call_limit_invalid") from None
if not 0 <= _openai_budget <= 50:
    raise RuntimeError("provider_call_limit_invalid")
_load_private_binding(
    "FG2_LOCAL_OPENAI_KEY_FILE",
    "OPENAI_API_KEY",
    required=(_real_mode and _openai_budget > 0)
    or (
        _local_schedule
        and _local_process_stage == "enrichment"
        and os.environ.get("FG2_LOCAL_REQUIRE_PROVIDER_BINDINGS") == "1"
    ),
)

_cloudflare_budget = os.environ.get("FG2_REAL_CLOUDFLARE_MAX_CALLS", "0")
try:
    _cloudflare_budget = int(_cloudflare_budget)
except ValueError:
    raise RuntimeError("cloudflare_call_limit_invalid") from None
if not 0 <= _cloudflare_budget <= 50:
    raise RuntimeError("cloudflare_call_limit_invalid")
_cloudflare_enabled = _cloudflare_budget > 0
# Generic adapter retains unrelated CF fixtures only under an explicit nonzero
# CF effect budget. FG2's frozen policy always fixes that budget at zero.
if _cloudflare_enabled:
    _load_private_binding("FG2_LOCAL_CLOUDFLARE_ACCOUNT_ID_FILE", "CF_ACCOUNT_ID", required=_real_mode)
    _load_private_binding("FG2_LOCAL_CLOUDFLARE_API_TOKEN_FILE", "CF_API_TOKEN", required=_real_mode)

_write_effective_schedule_config()


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _jwt(role: str, subject: str | None = None) -> str:
    secret = os.environ["FG2_FIXTURE_JWT_SECRET"].encode("utf-8")
    now = int(time.time())
    claims = {"role": role, "iat": now, "exp": now + 7200}
    if subject:
        claims.update({"sub": subject, "aal": "aal2"})
    head = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    body = _b64(json.dumps(claims, separators=(",", ":")).encode())
    payload = f"{head}.{body}"
    signature = _b64(hmac.new(secret, payload.encode("ascii"), hashlib.sha256).digest())
    return f"{payload}.{signature}"


def _headers(self, use_service_role=None):
    service_jwt = _jwt("service_role")
    return {
        "apikey": os.environ["FG2_FIXTURE_SECRET_API_KEY"],
        "Authorization": f"Bearer {service_jwt}",
        "Content-Type": "application/json",
    }


_scripts_dir = str(Path("/workspace/scripts"))
if Path(_scripts_dir).is_dir() and _scripts_dir not in sys.path:
    sys.path.append(_scripts_dir)
for _module_name in ("scripts.shared.db_client", "shared.db_client"):
    try:
        _db_client = __import__(_module_name, fromlist=["DatabaseClient"])
    except ImportError:
        # File-only helper processes do not need a DB client.
        continue
    _db_client.DatabaseClient._get_headers = _headers

_real_external_policy = policy_from_environment()
if _real_external_policy is not None:
    from curl_cffi.requests import AsyncSession as _CurlAsyncSession
    from curl_cffi.requests import Session as _CurlSession

    _real_external_policy.install_curl_session_guard(_CurlAsyncSession, _real_external_policy)
    _real_external_policy.install_curl_session_guard(_CurlSession, _real_external_policy)

def _local_postgrest_route(method_name, original_request):
    def _wrapped(url, *args, **kwargs):
        global _local_writes
        parsed = urlsplit(str(url))
        if _local_schedule_preflight_only and parsed.hostname != "postgrest":
            _schedule_log({"event": "external_request_blocked_before_transport", "host": parsed.hostname or "invalid", "method": method_name.upper(), "stage": _safe_process_stage()})
            raise ExternalEffectRejected("local_schedule_preflight_external_transport_blocked")
        if (
            parsed.hostname == "postgrest"
            and method_name.lower() in {"post", "patch", "put", "delete"}
            and os.environ.get("FG2_REAL_DB_WRITE_MODE") == "blocked"
        ):
            if _real_external_policy is not None:
                _real_external_policy.record_local_database_write_blocked(method_name)
            raise ExternalEffectRejected("second_pass_database_write_forbidden")
        if (
            _local_schedule
            and parsed.hostname == "postgrest"
            and method_name.lower() in {"post", "patch", "put", "delete"}
        ):
            with _local_write_lock:
                if _local_writes >= _local_write_budget:
                    _schedule_log({"event": "local_database_write_budget_blocked", "method": method_name.upper(), "stage": _safe_process_stage()})
                    raise ExternalEffectRejected("local_schedule_database_write_budget_exhausted")
                _local_writes += 1
        if (
            parsed.hostname == "postgrest"
            and method_name.lower() in {"post", "patch", "put", "delete"}
            and _real_external_policy is not None
        ):
            _real_external_policy.authorize_local_database_write(method_name)
        routed_url = url
        effect_ticket = None
        if parsed.netloc == "postgrest:3000" and parsed.path.startswith("/rest/v1/"):
            # Supabase Kong owns /rest/v1; standalone PostgREST serves the same
            # resource at its root. Preserve request method, headers and body.
            routed_url = urlunsplit((
                parsed.scheme, parsed.netloc, parsed.path.removeprefix("/rest/v1"), parsed.query, ""
            ))
        elif _real_external_policy is not None:
            effect_ticket = _real_external_policy.authorize(method_name, str(url), kwargs)
        try:
            response = original_request(routed_url, *args, **kwargs)
        except BaseException as error:
            if isinstance(effect_ticket, ProviderTicket):
                _real_external_policy.record_provider_failure(effect_ticket, error)
            elif isinstance(effect_ticket, WebTicket):
                _real_external_policy.record_web_failure(effect_ticket, error)
            raise
        if isinstance(effect_ticket, ProviderTicket):
            _real_external_policy.record_response(effect_ticket, response)
        elif isinstance(effect_ticket, WebTicket):
            _real_external_policy.record_web_response(effect_ticket, response)
        if parsed.hostname == "postgrest" and response.status_code >= 400:
            try:
                payload = response.json()
            except (ValueError, requests.RequestException):
                payload = {}
            code = str(payload.get("code", "unknown"))
            message = re.sub(r"[^A-Za-z0-9 _.:-]", "?", str(payload.get("message", "")))[:120]
            print(
                f"phase=local_postgrest_error|method={method_name}|status={response.status_code}|code={code}|message={message}",
                file=sys.stderr,
                flush=True,
            )
        return response

    return _wrapped


for _method_name in ("get", "post", "patch", "put", "delete"):
    setattr(
        requests,
        _method_name,
        _local_postgrest_route(_method_name, getattr(requests, _method_name)),
    )
