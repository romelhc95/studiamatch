import asyncio
import os
import json
import logging
import re
import sys
import hashlib
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4
from urllib.parse import quote, urljoin, urlparse, urlsplit
import xml.etree.ElementTree as ET

_FG2_DIAGNOSTIC_PREFIX = "[FG2_DIAGNOSTIC] "
_FG2_DIAGNOSTIC_PHASES = frozenset({
    "dependency_import",
    "module_initialization",
    "mode_validation",
    "input_decode",
    "harvester_initialization",
    "profile_gate",
    "browser_initialization",
    "source_discovery",
    "course_detail",
    "staging_write",
    "telemetry",
    "shutdown",
})
_FG2_DIAGNOSTIC_CATEGORIES = frozenset({
    "dependency_import_failed",
    "module_initialization_failed",
    "controlled_run_rejected",
    "invalid_input",
    "database_api_error",
    "database_write_outcome_unknown",
    "harvester_rejected",
    "source_request_error",
    "timeout",
    "os_error",
    "profile_missing",
    "circuit_open",
    "discovery_unavailable",
    "unexpected_exception",
})
_FG2_STOP_PHASES = frozenset({"source_discovery", "course_detail"})
_FG2_STOP_REASON_CODES = frozenset({
    "browser_transport_guard",
    "controlled_run_invariant",
    "controlled_stop_unclassified",
    "cross_origin_redirect",
    "http_budget_exhausted",
    "origin_previously_blocked",
    "origin_previously_deferred",
    "public_address_guard",
    "redirect_limit_exceeded",
    "request_pinning_unavailable",
    "response_body_limit_exceeded",
    "response_stream_invalid",
    "retry_after_exceeds_limit",
    "reviewed_lot_url_rejected",
    "reviewed_query_rejected",
    "shared_url_policy_rejected",
    "source_blocked_403",
    "source_blocked_429",
    "source_blocked_unknown",
    "transient_http_exhausted",
    "transient_transport_exhausted",
    "unsupported_compressed_sitemap",
    "url_budget_exhausted",
})
_FG2_DIAGNOSTIC_TABLES = frozenset({
    "institutions",
    "institution_site_profiles",
    "staging_raw",
    "fg2_sitemap_windows",
    "courses",
    "cleansed_programs",
    "enriched_programs",
})
_FG2_SAFE_ALIAS_REDIRECT_FAILURES = {
    "scheduled alias redirect lacks a versioned owner decision": "alias_decision_missing",
    "scheduled alias redirect source is not an observed ignored identity": "alias_source_binding_invalid",
    "scheduled alias redirect transport does not bind to source identity": "alias_transport_identity_mismatch",
    "scheduled alias redirect observation is missing or malformed": "alias_observation_invalid",
    "scheduled alias redirect hop is invalid": "alias_redirect_hop_invalid",
    "scheduled alias redirect chain does not bind its final URL": "alias_redirect_chain_invalid",
    "scheduled alias redirect did not reach the reviewed target URL": "alias_redirect_target_mismatch",
}
_FG2_SAFE_ALIAS_REDIRECT_FAILURE_CODES = frozenset(_FG2_SAFE_ALIAS_REDIRECT_FAILURES.values()) | {
    "alias_coverage_unclassified",
}
_FG2_DIAGNOSTIC_CODES = frozenset({
    "cas_exact_one_zero_rows",
    "database_api_error",
    "database_write_outcome_unknown",
    "harvester_partial_error",
    "harvester_run_error",
    "invalid_controlled_run",
    "json_decode_error",
    "os_error",
    "pending_promotion_payload_mismatch",
    "scheduled_staging_identity_ambiguous",
    "scheduled_sitemap_completed_detail_drift",
    "scheduled_sitemap_detail_outside_plan",
    "scheduled_sitemap_schema_unavailable",
    "scheduled_sitemap_window_already_claimed",
    "scheduled_sitemap_window_plan_drift",
    "source_request_error",
    "timeout",
    "type_error",
    "unexpected_exception",
    "value_error",
})
_FG2_CAUSE_CODES = frozenset({
    "database_api_error",
    "database_write_outcome_unknown",
    "harvester_partial_error",
    "harvester_run_error",
    "invalid_controlled_run",
    "json_decode_error",
    "none",
    "os_error",
    "scheduled_staging_identity_ambiguous",
    "source_request_error",
    "timeout",
    "type_error",
    "unexpected_exception",
    "value_error",
})
_FG2_TRACE_REASON_CODES = frozenset({
    "cas_exact_one_zero_rows",
    "pending_promotion_payload_mismatch",
    "scheduled_sitemap_completed_detail_drift",
    "scheduled_sitemap_detail_outside_plan",
    "scheduled_sitemap_window_already_claimed",
    "scheduled_sitemap_window_plan_drift",
    "scheduled_sitemap_schema_unavailable",
    "unclassified_failure",
})


def _fg2_diagnostics_enabled():
    return (
        bool(os.getenv("F10_PRODUCTION_CANARY_RUN_ID", "").strip())
        or os.getenv("FG2_CONTROLLED_FIRST_RUN", "").strip().lower() == "true"
        or os.getenv("FG2_COHORT_SCOPED", "").strip().lower() == "true"
    )


def _emit_fg2_diagnostic(
    phase,
    category,
    *,
    table=None,
    http_status=None,
    diagnostic_code=None,
    cause_code=None,
    outcome=None,
    reason_code=None,
    http_requests=None,
    unique_urls=None,
    run_id=None,
    source_sha=None,
):
    """Write a bounded, allowlisted event for the sensitive parent process."""
    if (
        not _fg2_diagnostics_enabled()
        or phase not in _FG2_DIAGNOSTIC_PHASES
        or category not in _FG2_DIAGNOSTIC_CATEGORIES
    ):
        return
    payload = {"version": 1, "phase": phase, "category": category}
    if table in _FG2_DIAGNOSTIC_TABLES:
        payload["table"] = table
    if (
        isinstance(http_status, int)
        and not isinstance(http_status, bool)
        and 100 <= http_status <= 599
    ):
        payload["http_status"] = http_status
    if diagnostic_code is not None:
        if not isinstance(diagnostic_code, str) or diagnostic_code not in _FG2_DIAGNOSTIC_CODES:
            return
        payload["diagnostic_code"] = diagnostic_code
    if cause_code is not None:
        if not isinstance(cause_code, str) or cause_code not in _FG2_CAUSE_CODES:
            return
        payload["cause_code"] = cause_code
    stop_values = (outcome, reason_code, http_requests, unique_urls, run_id, source_sha)
    if any(value is not None for value in stop_values):
        if (
            phase not in _FG2_STOP_PHASES
            or category != "source_request_error"
            or not isinstance(outcome, str)
            or outcome not in {"blocked", "deferred"}
            or not isinstance(reason_code, str)
            or reason_code not in _FG2_STOP_REASON_CODES
            or isinstance(http_requests, bool)
            or not isinstance(http_requests, int)
            or not 0 <= http_requests <= 20
            or isinstance(unique_urls, bool)
            or not isinstance(unique_urls, int)
            or not 0 <= unique_urls <= 10
            or not isinstance(run_id, str)
            or not run_id.isdigit()
            or len(run_id) > 20
            or not isinstance(source_sha, str)
            or len(source_sha) != 40
            or any(character not in "0123456789abcdef" for character in source_sha)
        ):
            return
        payload.update({
            "outcome": outcome,
            "reason_code": reason_code,
            "http_requests": http_requests,
            "unique_urls": unique_urls,
            "run_id": run_id,
            "source_sha": source_sha,
        })
    try:
        sys.stderr.write(
            _FG2_DIAGNOSTIC_PREFIX
            + json.dumps(payload, separators=(",", ":"), sort_keys=True)
            + "\n"
        )
        sys.stderr.flush()
    except Exception:
        # The diagnostic must never replace the original worker outcome.
        return


def _record_controlled_stop(harvester, *, manifest_path=None, institution_id=None):
    """Persist and emit a bounded stop reason without retaining source details."""
    result = "blocked" if harvester.controlled_stop_reason == "SourceBlocked" else "deferred"
    phase = getattr(harvester, "controlled_stop_phase", None)
    if not isinstance(phase, str) or phase not in _FG2_STOP_PHASES:
        phase = "source_discovery"
    reason_code = getattr(
        harvester, "controlled_stop_reason_code", "controlled_stop_unclassified"
    )
    if not isinstance(reason_code, str) or reason_code not in _FG2_STOP_REASON_CODES:
        reason_code = "controlled_stop_unclassified"
    snapshot = harvester.request_budget.snapshot()
    if manifest_path:
        update_manifest_institution(
            manifest_path,
            institution_id=institution_id,
            http_requests=snapshot["http_requests"],
            unique_urls=snapshot["unique_urls"],
            result=result,
            stop_phase=phase,
            reason_code=reason_code,
        )
    _emit_fg2_diagnostic(
        phase,
        "source_request_error",
        outcome=result,
        reason_code=reason_code,
        http_requests=snapshot["http_requests"],
        unique_urls=snapshot["unique_urls"],
        run_id=os.getenv("GITHUB_RUN_ID", ""),
        source_sha=os.getenv("GITHUB_SHA", "").lower(),
    )
    return result


try:
    import requests
    from bs4 import BeautifulSoup
    from playwright.async_api import async_playwright
    from curl_cffi import CurlOpt
    from curl_cffi.requests import AsyncSession
    from dotenv import load_dotenv
except Exception:
    _emit_fg2_diagnostic("dependency_import", "dependency_import_failed")
    raise

try:
    from playwright_stealth import Stealth
    STEALTH_AVAILABLE = True
except ImportError:
    STEALTH_AVAILABLE = False

try:
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from shared.utils import (
        clean_course_name,
        infer_course_type,
        standardize_category,
        slugify,
        normalize_url,
        get_random_user_agent,
        setup_lima_logging,
        normalize_url
    )
    from shared.db_client import DatabaseAPIError, DatabaseWriteOutcomeUnknown, get_db_client
    from shared.site_diagnostics import MAX_RESPONSE_BODY_BYTES
    from scripts.core.fg2_bounded_run import (
        FG2ApprovedLotManifest,
        FG2CohortManifest,
        FG2ScheduledAliasDecisionManifest,
        FG2_LIMITS,
        FG2_NON_HTML_EXTENSIONS,
        FG2RequestBudget,
        InvalidControlledRun,
        OriginDeferred,
        public_url_resolve_entry,
        ResponseBodyTooLarge,
        RunBudgetExceeded,
        SitemapBudgetYield,
        SourceBlocked,
        UnsafePublicTarget,
        append_manifest_entry,
        append_manifest_blocker,
        append_manifest_alias_resolution,
        append_manifest_redirect_coverage,
        append_manifest_scheduled_alias_redirect_coverage,
        append_manifest_discovery_row,
        build_scheduled_alias_redirect_coverage,
        approved_url_alias_filter,
        cleanse_course_url,
        course_identity_url,
        course_url_alias_filter,
        cleansed_url_sha256_for_record,
        effective_profile_course_limit,
        profile_gate_enabled,
        stable_json_sha256,
        scheduled_alias_identity_binding,
        scheduled_alias_inventory_binding,
        scheduled_alias_course_binding,
        scheduled_alias_content_sha256,
        scheduled_alias_editorial_transition_hashes,
        validate_scheduled_alias_transition_receipt,
        verified_terminal_cleansing_rejection,
        uuid_in_filter,
        _valid_sha256,
        _valid_uuid,
        update_manifest_institution,
        update_manifest_origin_state,
        validate_public_request_url,
        validate_public_url_shape,
        validate_public_redirect_target,
        _safe_regex as safe_regex,
        validate_controlled_profile,
        validate_fg2_profile_runtime_contract,
        validate_harvester_run_mode,
        verify_approved_lot_scope,
        profile_seed_role,
        _origin as _request_origin,
        url_sha256,
        _has_nested_quantified_group,
        is_safe_profile_regex,
        profile_url_policy_rejection,
        safe_profile_regex_search,
    )
except Exception:
    _emit_fg2_diagnostic("dependency_import", "dependency_import_failed")
    raise

def _initialize_module_runtime():
    try:
        runtime_logger = setup_lima_logging("UniversalHarvester")
        load_dotenv()
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        return runtime_logger
    except Exception:
        _emit_fg2_diagnostic("module_initialization", "module_initialization_failed")
        raise


logger = _initialize_module_runtime()


DISCOVERED_STATUS = "discovered"
PROTECTED_STAGING_STATUSES = frozenset({
    "pending",
    "processing",
    "processed",
    "discarded",
    "skipped",
    "error",
})
KNOWN_STAGING_STATUSES = PROTECTED_STAGING_STATUSES | {DISCOVERED_STATUS}
CONTROLLED_RESPONSE_BODY_LIMIT_BYTES = MAX_RESPONSE_BODY_BYTES

CANARY_RUN_METADATA_KEYS = (
    ("F10_PRODUCTION_CANARY_RUN_ID", "f10_production_canary_run_id"),
    ("F99_CERTIFICATION_CANARY_RUN_ID", "f99_certification_canary_run_id"),
)
from scripts.core.fg2_payload_contract import staging_payload_invalid_reason


def _active_canary_marker():
    for variable_name, metadata_key in CANARY_RUN_METADATA_KEYS:
        run_id = os.getenv(variable_name, "").strip()
        if run_id:
            return metadata_key, run_id
    return None, None


def _is_f10_production_canary():
    return bool(os.getenv("F10_PRODUCTION_CANARY_RUN_ID", "").strip())


def _is_sensitive_log_context():
    return (
        _is_f10_production_canary()
        or os.getenv("FG2_CONTROLLED_FIRST_RUN", "").strip().lower() == "true"
        or os.getenv("FG2_COHORT_SCOPED", "").strip().lower() == "true"
    )


def _safe_url_label(url=None):
    return "source_url=redacted" if _is_sensitive_log_context() else str(url)


def _safe_institution_label(value=None):
    return "canary_cohort=redacted" if _is_sensitive_log_context() else str(value)


def _safe_error_label(error):
    return type(error).__name__ if _is_sensitive_log_context() else str(error)


def _safe_pattern_label(pattern=None):
    return "profile_pattern=redacted" if _is_sensitive_log_context() else str(pattern)


def _prepare_controlled_request(url):
    resolve_entry = public_url_resolve_entry(url)
    return {CurlOpt.RESOLVE: [resolve_entry]} if resolve_entry else {}


def _redirect_observation_for_response(response, *, requested_url, canonical_url):
    """Return only validated-hop digests; omit raw redirect locations from manifests."""
    value = getattr(response, "_fg2_redirect_observation", None)
    if not isinstance(value, dict):
        return None
    return {
        **value,
        "schema_version": 2,
        "requested_identity_url_sha256": url_sha256(normalize_url(requested_url)),
        "canonical_url_sha256": url_sha256(canonical_url or requested_url),
    }


async def _close_controlled_response(response):
    """Stop a controlled stream without blocking its event loop during teardown."""
    quit_now = getattr(response, "quit_now", None)
    if quit_now is not None:
        quit_now.set()
    aclose = getattr(response, "aclose", None)
    if callable(aclose):
        await aclose()
        return
    close = getattr(response, "close", None)
    if callable(close):
        close()


async def _request_with_body_limit(session, url, impersonate, timeout, **request_options):
    """Read response headers first, then retain only a bounded streaming body."""
    body = bytearray()
    response = await session.get(
        url,
        impersonate=impersonate,
        timeout=timeout,
        stream=True,
        **request_options,
    )
    status_code = getattr(response, "status_code", None)
    if status_code in {403, 429}:
        response.content = b""
        await _close_controlled_response(response)
        raise SourceBlocked(
            f"origin stopped after HTTP {status_code}",
            reason_code=f"source_blocked_{status_code}",
        )

    try:
        async for chunk in response.aiter_content():
            if not isinstance(chunk, bytes):
                await _close_controlled_response(response)
                raise OriginDeferred(
                    "response stream returned a non-byte chunk",
                    reason_code="response_stream_invalid",
                )
            if len(body) + len(chunk) > CONTROLLED_RESPONSE_BODY_LIMIT_BYTES:
                await _close_controlled_response(response)
                if status_code != 200:
                    # Preserve headers for redirect/Retry-After handling without
                    # buffering an oversized non-success body.
                    response.content = bytes(body)
                    return response
                raise ResponseBodyTooLarge(
                    "controlled response body exceeds the approved byte limit"
                )
            body.extend(chunk)
    except (OriginDeferred, ResponseBodyTooLarge):
        raise
    except Exception:
        await _close_controlled_response(response)
        raise

    response.content = bytes(body)
    return response


async def _send_controlled_request(_session, url, curl_options, impersonate, timeout):
    """Send one pinned GET and retain only a fully received, bounded response."""
    async with AsyncSession(
        trust_env=False,
        proxies={},
        curl_options=curl_options or {},
        verify=True,
        allow_redirects=False,
        max_redirects=0,
        retry=0,
    ) as pinned_session:
        return await _request_with_body_limit(
            pinned_session,
            url,
            impersonate,
            timeout,
            allow_redirects=False,
            proxies={},
            verify=True,
        )


def _mark_canary_metadata(metadata):
    payload = dict(metadata or {})
    metadata_key, run_id = _active_canary_marker()
    if metadata_key and run_id:
        payload[metadata_key] = run_id
    return payload


def _mark_canary_notes(notes):
    metadata_key, run_id = _active_canary_marker()
    if not run_id:
        return notes
    label = "F10 production" if metadata_key == "f10_production_canary_run_id" else "F9.9 certification"
    marker = f"{label} canary run {run_id}"
    if notes:
        return f"{notes}\n{marker}"
    return marker


class HarvesterRunError(RuntimeError):
    """Raised when FG2 cannot prove a safe complete outcome."""


class ScheduledStagingIdentityAmbiguous(HarvesterRunError):
    """A same-owner URL collision blocks one scheduled seed, never either row."""


class HarvesterPartialError(HarvesterRunError):
    """Raised for a per-URL failure that must preserve the source state."""


def _is_expected_controlled_stop_error(error, harvester, *, max_depth=4):
    """Match only a typed, reason-identical stop wrapped by a detail parser."""
    reason = getattr(harvester, "controlled_stop_reason", None)
    reason_code = getattr(harvester, "controlled_stop_reason_code", None)
    stop_types = {
        "OriginDeferred": OriginDeferred,
        "ResponseBodyTooLarge": ResponseBodyTooLarge,
        "RunBudgetExceeded": RunBudgetExceeded,
        "SourceBlocked": SourceBlocked,
    }
    expected_type = stop_types.get(reason)
    if (
        expected_type is None
        or not isinstance(reason_code, str)
        or reason_code not in _FG2_STOP_REASON_CODES
        or isinstance(max_depth, bool)
        or not isinstance(max_depth, int)
        or max_depth < 1
    ):
        return False

    seen = set()
    current = error
    for _ in range(max_depth):
        if current is None or id(current) in seen:
            return False
        seen.add(id(current))
        if type(current) is expected_type and getattr(current, "reason_code", None) == reason_code:
            return True
        cause = getattr(current, "__cause__", None)
        if cause is not None:
            current = cause
        elif not getattr(current, "__suppress_context__", False):
            current = getattr(current, "__context__", None)
        else:
            current = None
    return False


def _emit_failure_for_exception(phase, error):
    if isinstance(error, DatabaseWriteOutcomeUnknown):
        category = "database_write_outcome_unknown"
    elif isinstance(error, DatabaseAPIError):
        category = "database_api_error"
    elif isinstance(error, InvalidControlledRun):
        category = "controlled_run_rejected"
    elif isinstance(error, HarvesterRunError):
        category = "harvester_rejected"
    elif isinstance(error, (asyncio.TimeoutError, TimeoutError)):
        category = "timeout"
    elif isinstance(error, requests.RequestException) or type(error).__name__ in {
        "RequestException",
        "ConnectionError",
        "ConnectTimeout",
        "ReadTimeout",
    }:
        category = "source_request_error"
    elif isinstance(error, OSError):
        category = "os_error"
    elif isinstance(error, (json.JSONDecodeError, TypeError, ValueError)):
        category = "invalid_input"
    else:
        category = "unexpected_exception"

    cause = getattr(error, "__cause__", None)
    diagnostic_codes = {
        DatabaseWriteOutcomeUnknown: "database_write_outcome_unknown",
        DatabaseAPIError: "database_api_error",
        InvalidControlledRun: "invalid_controlled_run",
        ScheduledStagingIdentityAmbiguous: "scheduled_staging_identity_ambiguous",
        HarvesterPartialError: "harvester_partial_error",
        HarvesterRunError: "harvester_run_error",
        TimeoutError: "timeout",
        OSError: "os_error",
        json.JSONDecodeError: "json_decode_error",
        requests.RequestException: "source_request_error",
        TypeError: "type_error",
        ValueError: "value_error",
    }
    diagnostic_code = next(
        (
            code
            for exception_class, code in diagnostic_codes.items()
            if isinstance(error, exception_class)
        ),
        "unexpected_exception",
    )
    cause_codes = {
        DatabaseWriteOutcomeUnknown: "database_write_outcome_unknown",
        DatabaseAPIError: "database_api_error",
        InvalidControlledRun: "invalid_controlled_run",
        ScheduledStagingIdentityAmbiguous: "scheduled_staging_identity_ambiguous",
        HarvesterPartialError: "harvester_partial_error",
        HarvesterRunError: "harvester_run_error",
        TimeoutError: "timeout",
        OSError: "os_error",
        json.JSONDecodeError: "json_decode_error",
        requests.RequestException: "source_request_error",
        TypeError: "type_error",
        ValueError: "value_error",
    }
    cause_code = next(
        (
            code
            for exception_class, code in cause_codes.items()
            if isinstance(cause, exception_class)
        ),
        "none" if cause is None else "unexpected_exception",
    )
    diagnostic_table = getattr(error, "table", None)
    diagnostic_status = getattr(error, "status_code", None)
    cause_table = getattr(cause, "table", None) if isinstance(cause, DatabaseAPIError) else None
    cause_status = getattr(cause, "status_code", None) if isinstance(cause, DatabaseAPIError) else None
    if diagnostic_table not in _FG2_DIAGNOSTIC_TABLES:
        diagnostic_table = cause_table
    if (
        not isinstance(diagnostic_status, int)
        or isinstance(diagnostic_status, bool)
        or not 100 <= diagnostic_status <= 599
    ):
        diagnostic_status = cause_status

    # Preserve the historical fixture-trace exception class separately from
    # the more specific operational diagnostic code below.
    trace_exception_types = {
        DatabaseWriteOutcomeUnknown: "database_write_outcome_unknown",
        DatabaseAPIError: "database_api_error",
        InvalidControlledRun: "invalid_controlled_run",
        HarvesterRunError: "harvester_run_error",
        TimeoutError: "timeout",
        OSError: "os_error",
        json.JSONDecodeError: "json_decode_error",
        TypeError: "type_error",
        ValueError: "value_error",
    }
    trace_exception_type = next(
        (
            name
            for exception_class, name in trace_exception_types.items()
            if isinstance(error, exception_class)
        ),
        "other",
    )
    trace_reason_code = "unclassified_failure"
    cause_message = str(cause) if isinstance(cause, DatabaseAPIError) else ""
    if (
        isinstance(cause, DatabaseAPIError)
        and getattr(cause, "table", None) == "staging_raw"
        and re.match(r"^DB patch expected exactly one row for staging_raw, got 0(?:\s|$)", cause_message)
    ):
        trace_reason_code = "cas_exact_one_zero_rows"
    elif type(error) is HarvesterRunError:
        safe_harvester_errors = {
            "pending promotion result is ambiguous": "pending_promotion_payload_mismatch",
            "scheduled sitemap window plan drifted": "scheduled_sitemap_window_plan_drift",
            "scheduled sitemap window already claimed": "scheduled_sitemap_window_already_claimed",
            "scheduled sitemap completed detail drifted": "scheduled_sitemap_completed_detail_drift",
            "scheduled sitemap detail outside continuation plan": "scheduled_sitemap_detail_outside_plan",
            "scheduled sitemap continuation schema preflight failed": "scheduled_sitemap_schema_unavailable",
        }
        safe_alias_reason = getattr(error, "_fg2_safe_reason_code", None)
        if safe_alias_reason in _FG2_SAFE_ALIAS_REDIRECT_FAILURE_CODES:
            trace_reason_code = safe_alias_reason
        else:
            trace_reason_code = safe_harvester_errors.get(str(error), trace_reason_code)
    if trace_reason_code != "unclassified_failure":
        diagnostic_code = trace_reason_code
    elif type(error) in {HarvesterRunError, InvalidControlledRun}:
        # Keep unknown failure detail private while allowing an offline
        # fixture trace to correlate it with a reviewed static error path.
        # The ordinary parent diagnostic remains the stable generic code.
        trace_reason_code = "unclassified_error_sha256_" + hashlib.sha256(
            str(error).encode("utf-8", errors="replace")
        ).hexdigest()[:16]

    trace_path = os.getenv("FG2_FIXTURE_TRACE_FAILURE_FILE")
    if trace_path:
        reason_code = trace_reason_code

        exception_type = trace_exception_type
        cause_type = (
            "database_write_outcome_unknown"
            if isinstance(cause, DatabaseWriteOutcomeUnknown)
            else "database_api_error"
            if isinstance(cause, DatabaseAPIError)
            else "other"
        )
        cause_table = getattr(cause, "table", None) if isinstance(cause, DatabaseAPIError) else None
        cause_table = cause_table if cause_table in _FG2_DIAGNOSTIC_TABLES else "unknown"
        cause_http = getattr(cause, "status_code", None) if isinstance(cause, DatabaseAPIError) else None
        if not isinstance(cause_http, int) or isinstance(cause_http, bool) or not 100 <= cause_http <= 599:
            cause_http = "unknown"
        safe_phase = phase if phase in _FG2_DIAGNOSTIC_PHASES else "unknown"
        try:
            with open(trace_path, "a", encoding="utf-8") as trace:
                trace.write(
                    f"{safe_phase}|{category}|{exception_type}|reason_code={reason_code}"
                    f"|cause_type={cause_type}|cause_table={cause_table}|cause_http={cause_http}\n"
                )
        except OSError:
            pass
    _emit_fg2_diagnostic(
        phase,
        category,
        table=diagnostic_table,
        http_status=diagnostic_status,
        diagnostic_code=diagnostic_code,
        cause_code=cause_code,
    )


class UniversalHarvester:
    def __init__(
        self,
        institution,
        global_start=None,
        max_discovered_urls=None,
        controlled=False,
        cohort_manifest=None,
        approved_lot_manifest=None,
        approved_lot_reference=None,
        approved_lot_sha256=None,
        approved_lot_selection="rotation_prefix",
        require_approved_lot=False,
        scheduled_cohort=False,
        _controlled_transport=None,
    ):
        import time
        self.institution = institution
        self.db = get_db_client()
        self.visited_urls = set()
        self.course_urls = set()
        self._controlled_examined_urls = set()
        self._resumable_urls = []
        self._discovered_rows_by_url = {}
        self._sitemap_transport_by_identity = {}
        self._sitemap_transport_observations = ()
        self._discovery_fetch_attempts = 0
        self._discovery_fetch_successes = 0
        configured_url_limit = max_discovered_urls
        if configured_url_limit is None:
            configured_url_limit = FG2_LIMITS["max_urls_per_institution"]
        if isinstance(configured_url_limit, bool) or not isinstance(configured_url_limit, int) or configured_url_limit < 1:
            raise HarvesterRunError("FG2 URL limit must be a positive integer")
        self.max_discovered_urls = min(
            configured_url_limit,
            FG2_LIMITS["max_urls_per_institution"],
        )
        self.controlled = bool(controlled)
        self.scheduled_cohort = bool(scheduled_cohort)
        self.cohort_manifest_path = cohort_manifest
        self.request_budget = None
        self.controlled_stop_reason = None
        self.controlled_stop_reason_code = None
        self.controlled_stop_phase = None
        self.sitemap_budget_reached = False
        self.controlled_seed_urls = []
        self.controlled_source_urls = []
        self._browser_navigation_kind = "detail"
        self._browser_blocked_required_count = 0
        self._browser_blocked_resource_count = 0
        self.approved_lot = None
        self.approved_lot_scope = None
        self.approved_lot_scope_verified_for_write = False
        self._staging_rows_by_url = {}
        self._scheduled_alias_decisions = None
        self._scheduled_alias_decisions_sha256 = None
        self._recorded_blocker_ids = set()
        self._recorded_discovery_ids = set()
        self.impersonate = "chrome110"
        self.error_count = 0
        self.BLOCK_THRESHOLD = 5
        self.MAX_DEPTH = 3
        self.semaphore = asyncio.Semaphore(3)
        self.circuit_open = False
        self.profile = self._load_site_profile(allow_auto_detect=not self.controlled)
        try:
            validate_fg2_profile_runtime_contract(self.profile or {})
            self.max_discovered_urls = min(
                self.max_discovered_urls,
                effective_profile_course_limit(self.profile or {}),
            )
        except InvalidControlledRun as exc:
            raise HarvesterRunError("FG2 profile runtime contract rejected") from exc
        if self.controlled:
            if not self.cohort_manifest_path or not self.profile:
                raise HarvesterRunError("controlled run requires a configured profile and cohort manifest")
            approved_seed_urls = self.institution.get("_controlled_seed_urls")
            if self.scheduled_cohort:
                decision_path = Path(__file__).resolve().parents[2] / "config" / "fg2_scheduled_alias_decisions.json"
                try:
                    decision_manifest = FG2ScheduledAliasDecisionManifest.load(decision_path)
                except InvalidControlledRun as exc:
                    raise HarvesterRunError("scheduled alias decision manifest is invalid") from exc
                expected_decision_sha = self.institution.get("_fg2_scheduled_alias_decisions_sha256")
                if decision_manifest.sha256 != expected_decision_sha:
                    raise HarvesterRunError("scheduled alias decision manifest changed after master preflight")
                self._scheduled_alias_decisions = decision_manifest
                self._scheduled_alias_decisions_sha256 = decision_manifest.sha256
            if approved_lot_manifest and not isinstance(approved_seed_urls, list):
                raise HarvesterRunError("controlled run requires the approved seed selection")
            try:
                preflight = validate_controlled_profile(
                    self.institution,
                    self.profile,
                    selected_seed_urls=approved_seed_urls if approved_lot_manifest else None,
                    scheduled_cohort=scheduled_cohort,
                    scheduled_alias_decisions_sha256=self._scheduled_alias_decisions_sha256,
                )
            except InvalidControlledRun as exc:
                raise HarvesterRunError("controlled profile preflight rejected this institution") from exc
            if preflight["profile_sha256"] != institution.get("_controlled_profile_sha256"):
                raise HarvesterRunError("controlled profile changed after master preflight")
            if preflight["seed_sha256"] != institution.get("_controlled_seed_sha256"):
                raise HarvesterRunError("controlled seeds changed after master preflight")
            self.profile = preflight["effective_profile"]
            self.controlled_seed_urls = preflight["seed_urls"]
            self.controlled_source_urls = preflight["source_urls"]
            if require_approved_lot and not all((approved_lot_manifest, approved_lot_reference, approved_lot_sha256)):
                raise HarvesterRunError("controlled harvester requires the reviewed FG2 lot binding")
            if approved_lot_manifest:
                try:
                    self.approved_lot = FG2ApprovedLotManifest.load(
                        approved_lot_manifest,
                        expected_sha256=approved_lot_sha256,
                        expected_reference=approved_lot_reference,
                        expected_source_sha=os.getenv("GITHUB_SHA", ""),
                        expected_selection_mode=approved_lot_selection,
                    )
                    approved_institution = self.approved_lot.institution(str(self.institution.get("id")))
                    self.approved_lot.assert_institution_origin(
                        str(self.institution.get("id")),
                        str(self.institution.get("website_url") or ""),
                    )
                    current_institutions = self.db.select_service_raise(
                        "institutions",
                        filters=f"id=eq.{quote(str(self.institution.get('id')), safe='')}",
                        columns="id,slug,website_url",
                        limit=2,
                    )
                except (InvalidControlledRun, TypeError, ValueError) as exc:
                    raise HarvesterRunError("approved FG2 lot binding is invalid") from exc
                if len(current_institutions) != 1:
                    raise HarvesterRunError("approved FG2 lot institution is missing or duplicated")
                current_institution_fingerprint = stable_json_sha256(
                    {
                        "id": str(current_institutions[0].get("id", "")).lower(),
                        "slug": current_institutions[0].get("slug"),
                        "website_url": current_institutions[0].get("website_url"),
                    }
                )
                if (
                    approved_lot_sha256.lower() != self.approved_lot.sha256
                    or approved_lot_reference != self.approved_lot.reference
                    or current_institution_fingerprint != approved_institution["institution_sha256"]
                    or approved_institution["profile_sha256"] != preflight["profile_sha256"]
                    or approved_institution["seed_sha256"] != preflight["seed_sha256"]
                    or approved_institution["seed_urls"] != preflight["seed_urls"]
                ):
                    raise HarvesterRunError("approved FG2 lot institution or seeds drifted")
                self.approved_lot_scope = {
                    item["url"]: item
                    for item in self.approved_lot.scope_for_institution(str(self.institution.get("id")))
                }
                if not self.approved_lot_scope:
                    raise HarvesterRunError("approved FG2 lot has no URLs for this institution")
                verify_approved_lot_scope(
                    self.db,
                    self.approved_lot,
                    institution_ids=[str(self.institution.get("id"))],
                )
            elif require_approved_lot:
                raise HarvesterRunError("controlled harvester requires the reviewed FG2 lot")
            else:
                self.approved_lot_scope = None
            if self.profile.get("discovery_mode") == "hardcoded_urls":
                self.profile["seed_urls"] = list(self.controlled_seed_urls)
            try:
                self._controlled_manifest = FG2CohortManifest.load(
                    self.cohort_manifest_path,
                    expected_run_id=os.getenv("GITHUB_RUN_ID", ""),
                    expected_run_attempt=int(os.getenv("GITHUB_RUN_ATTEMPT", "")),
                    expected_source_sha=os.getenv("GITHUB_SHA", ""),
                    expected_approved_lot_reference=approved_lot_reference,
                    expected_approved_lot_sha256=approved_lot_sha256,
                    expected_approved_lot_selection=approved_lot_selection,
                    allow_empty=True,
                )
            except (InvalidControlledRun, TypeError, ValueError) as exc:
                raise HarvesterRunError("controlled cohort context is invalid") from exc
            self.request_budget = FG2RequestBudget(
                request_preparer=(
                    _controlled_transport.prepare
                    if _controlled_transport is not None
                    else _prepare_controlled_request
                ),
                requester=(
                    _controlled_transport.request
                    if _controlled_transport is not None
                    else _send_controlled_request
                ),
                origin_state=self._controlled_manifest.payload.get("origin_state", {}),
                on_origin_state_change=lambda origin_sha256, last_started, stop_reason: update_manifest_origin_state(
                    self.cohort_manifest_path,
                    origin_sha256=origin_sha256,
                    last_started_monotonic=last_started,
                    stop_reason=stop_reason,
                ),
                allowed_urls=(
                    tuple(self.approved_lot_scope)
                    if self.approved_lot_scope is not None
                    else None
                ),
                allowed_source_urls=tuple(self.controlled_source_urls),
                allowed_resource_origins=tuple(self._allowed_resource_origins()),
                url_validator=self._validate_profile_request_url,
            )
        else:
            self._controlled_manifest = None
            self.request_budget = FG2RequestBudget(
                request_preparer=_prepare_controlled_request,
                requester=_send_controlled_request,
                allowed_resource_origins=tuple(self._allowed_resource_origins()),
                url_validator=self._validate_profile_request_url,
            )
        self.exclusions = self._load_exclusions()

        # Fase 62: Perfil-driven config — todo el comportamiento diferenciado sale del perfil
        self.site_type = self.profile.get('site_type', 'traditional_ssr') if self.profile else 'traditional_ssr'
        self.discovery_mode = self.profile.get('discovery_mode', 'sitemap_bfs') if self.profile else 'sitemap_bfs'
        self.requires_stealth = self.profile.get('requires_stealth', False) if self.profile else False
        self.requires_cf_bypass = self.profile.get('requires_cloudflare_bypass', False) if self.profile else False
        self.popup_selectors = self.profile.get('popup_close_selectors', []) if self.profile else []
        self.detail_wait_ms = self.profile.get('detail_wait_ms', 2000) if self.profile else 2000
        self.warmup_url = self.profile.get('warmup_url') if self.profile else None
        self.catalog_link_selector = self.profile.get('catalog_link_selector') if self.profile else None
        self.catalog_max_pages = self.profile.get('catalog_max_pages', 5) if self.profile else 5
        self.catalog_scroll_iterations = self.profile.get('catalog_scroll_iterations', 0) if self.profile else 0
        self.section_keywords = self.profile.get('section_keywords', {}) if self.profile else {}
        self.field_defaults = self.profile.get('field_defaults', {}) if self.profile else {}
        # Fase 79B: Circuit Breaker
        self.max_consecutive_errors = self.profile.get('max_consecutive_errors', self.BLOCK_THRESHOLD) if self.profile else self.BLOCK_THRESHOLD
        db_circuit_open = self.profile.get('circuit_open', False) if self.profile else False
        db_circuit_opened_at = self.profile.get('circuit_opened_at') if self.profile else None
        if db_circuit_open and db_circuit_opened_at:
            opened = db_circuit_opened_at
            if isinstance(opened, str):
                opened = datetime.fromisoformat(opened.replace('Z', '+00:00'))
            hours_since = (datetime.now(timezone.utc) - opened).total_seconds() / 3600
            if hours_since < 24:
                self.circuit_open = True
                logger.warning(f"Circuito abierto para {_safe_institution_label(self.institution.get('name'))} (abierto hace {hours_since:.1f}h). Saltando.")
            else:
                logger.info(f"Circuito auto-cerrado para {_safe_institution_label(self.institution.get('name'))} (>24h desde apertura).")
                try:
                    self.db.patch('institution_site_profiles', filters=f"institution_id=eq.{self.institution.get('id')}", data={'circuit_open': False, 'circuit_opened_at': None})
                except Exception:
                    pass

        # ⏱️ TIME GUARD CONFIG
        self.global_start = global_start or time.time()
        self.MAX_RUN_TIME = 20400

    # StudIAMatch-Docs: .context/componentes/pipeline.md#primera-corrida-fg2-acotada
    def _can_discover_more(self):
        if self.max_discovered_urls is None:
            return True
        counted_urls = self.course_urls
        if self.controlled:
            counted_urls = counted_urls | self._controlled_examined_urls
        return len(counted_urls) < self.max_discovered_urls

    def _mark_controlled_url_examined(self, url):
        if not self.controlled:
            return True
        normalized = normalize_url(url)
        if normalized in self.course_urls or normalized in self._controlled_examined_urls:
            return True
        if not self._can_discover_more():
            return False
        self._controlled_examined_urls.add(normalized)
        return True

    def _limit_urls(self, urls):
        urls = list(urls)
        if self.max_discovered_urls is None or len(urls) <= self.max_discovered_urls:
            return urls
        logger.info(f"Canary URL limit applied: {self.max_discovered_urls}/{len(urls)} URLs")
        return urls[:self.max_discovered_urls]

    @staticmethod
    def _normalize_jsonb_list(value):
        """Convert JSONB string to list if needed (Bug 5 defensive fix)."""
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
                if isinstance(parsed, list):
                    return parsed
            except (json.JSONDecodeError, TypeError):
                pass
            return []
        if isinstance(value, list):
            return value
        return [] if value is None else value

    def _allowed_resource_origins(self):
        """Return exact, explicitly configured browser resource origins.

        The institutional origin is always included. Cross-origin CDN/API
        hosts are opt-in profile values; each request still gets DNS checked,
        pinned and charged to the institution budget.
        """
        website_url = self.institution.get("website_url")
        validate_public_url_shape(str(website_url or ""))
        origins = {_request_origin(str(website_url))}
        raw_origins = self.profile.get("allowed_resource_origins", []) if self.profile else []
        if isinstance(raw_origins, str):
            raw_origins = self._normalize_jsonb_list(raw_origins)
        if not isinstance(raw_origins, list):
            raise HarvesterRunError("browser resource origin allowlist is malformed")
        for value in raw_origins:
            if not isinstance(value, str) or not value.strip():
                raise HarvesterRunError("browser resource origin allowlist is malformed")
            candidate = value.strip()
            validate_public_url_shape(candidate)
            parsed = urlsplit(candidate)
            if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
                raise HarvesterRunError("browser resource allowlist must contain exact origins")
            origins.add(_request_origin(candidate))
        return origins

    def _validate_profile_request_url(self, url, request_kind):
        role = {
            "detail": "course_detail",
            "sitemap": "sitemap_source",
            "catalog_source": "catalog_source",
            "subresource": "subresource",
        }.get(request_kind)
        if role is None:
            return "invalid_url_role"
        return profile_url_policy_rejection(
            url,
            str(self.institution.get("website_url") or ""),
            self.profile,
            approved_lot_scope=(
                self.approved_lot_scope if role == "course_detail" else None
            ),
            role=role,
            regex_module=safe_regex,
        )

    @staticmethod
    def _is_safe_profile_regex(pattern):
        return is_safe_profile_regex(pattern)

    @staticmethod
    def _safe_profile_search(pattern, text):
        evaluated, match = safe_profile_regex_search(
            pattern,
            text,
            regex_module=safe_regex,
        )
        if not evaluated:
            logger.error("Profile regex evaluation failed; URL policy fails closed")
            return None
        return match

    def _load_site_profile(self, allow_auto_detect=True):
        inst_id = self.institution.get('id')
        profiles = self.db.select_pipeline_raise(
            'institution_site_profiles',
            filters=f'institution_id=eq.{inst_id}',
            limit=1,
        )
        if profiles and len(profiles) > 0:
            profile = profiles[0]
            if profile.get("profile_status") == "pending_review":
                logger.info("Profile onboarding is pending review; the harvester will not infer an effective mode.")
                return profile
            has_site_type = profile.get('site_type')
            has_discovery = profile.get('discovery_mode')
            if has_site_type and has_discovery:
                norm_fields = ['catalog_url_patterns', 'exclusion_patterns',
                               'allowed_url_patterns', 'seed_urls']
                for field in norm_fields:
                    if field in profile:
                        profile[field] = self._normalize_jsonb_list(profile[field])
                logger.info(f"Loaded site profile: site_type={profile.get('site_type')}, discovery_mode={profile.get('discovery_mode')}")
                return profile
            logger.info("Profile is incomplete; onboarding owns diagnostics and the harvester fails closed.")
            return profile
        logger.info("No effective site profile exists; an allowlisted FG2 onboarding phase must diagnose it first.")
        return {}

    def _auto_detect_profile(self):
        """Legacy hook intentionally fails closed; onboarding runs before selection."""
        logger.info("Inline profile auto-detection is disabled; use the allowlisted onboarding phase.")
        return {}

    def _load_exclusions(self):
        try:
            if self.profile and self.profile.get('exclusion_patterns'):
                raw = self.profile['exclusion_patterns']
                compiled = []
                for exc in raw:
                    if isinstance(exc, str):
                        if exc.startswith('re:'):
                            pat = exc[3:]
                            if len(pat) > 200:
                                logger.warning(f"Regex pattern too long, skipping: {_safe_pattern_label(pat)}")
                                continue
                            if _has_nested_quantified_group(pat):
                                logger.warning(f"ReDoS-risk pattern rejected: {_safe_pattern_label(pat)}")
                                continue
                            try:
                                compiled.append(('re', pat))
                            except re.error as e:
                                logger.warning(f"Invalid regex pattern {_safe_pattern_label(pat)}: {_safe_error_label(e)}")
                                continue
                        else:
                            compiled.append(exc.lower())
                return compiled
            return []
        except Exception as e:
            logger.warning(f"Error loading exclusions: {_safe_error_label(e)}")
            return []

    def _gate_enabled(self, gate_name):
        return profile_gate_enabled(self.profile or {}, gate_name)

    def check_time_guard(self):
        """Checks if the global execution time limit has been reached."""
        import time
        elapsed = time.time() - self.global_start
        if elapsed > self.MAX_RUN_TIME:
            logger.warning(f"⚠️ [TIME GUARD] Límite de ejecución global alcanzado ({elapsed/3600:.2f}h). Solicitando detención...")
            self.circuit_open = True
            return True
        return False

    def _extract_canonical(self, html_content):
        if not html_content: return None
        try:
            soup = BeautifulSoup(html_content, "html.parser")
            canonical = soup.find("link", rel="canonical")
            if canonical and canonical.get("href"):
                return normalize_url(canonical["href"].strip())
        except Exception as e:
            logger.warning(f"Error extracting canonical URL: {_safe_error_label(e)}")
        return None

    def _generate_hash(self, text):
        return hashlib.sha256(text.encode('utf-8')).hexdigest()

    async def _check_if_changed(self, url, html_content, effective_url=None, canonical_url=None, force_changed=False):
        content_hash = self._generate_hash(html_content)
        if force_changed:
            return True, content_hash
        try:
            ids = [url, effective_url, canonical_url]
            ids = [normalize_url(i) for i in ids if i]
            data = self.db.select_pipeline_raise(
                "staging_raw",
                filters=f"url=eq.{quote(normalize_url(url), safe='')}",
                columns="content_hash",
            )
            if data and len(data) > 0:
                old_hash = data[0].get('content_hash')
                if old_hash == content_hash:
                    return False, content_hash
        except Exception as exc:
            raise DatabaseAPIError(
                "Backend read failed while checking staging content hash"
            ) from exc
        return True, content_hash

    def _is_html_response(self, response):
        headers = getattr(response, "headers", {}) or {}
        content_type = ""
        if isinstance(headers, dict):
            content_type = headers.get("content-type") or headers.get("Content-Type") or ""
        if content_type and "html" not in str(content_type).lower():
            return False
        text = getattr(response, "text", "") or ""
        lowered = text[:1000].lower()
        return "<html" in lowered or "<!doctype html" in lowered

    # StudIAMatch-Docs: .context/componentes/pipeline.md#primera-corrida-fg2-acotada
    def _set_controlled_stop(self, error, *, request_kind):
        self.controlled_stop_reason = type(error).__name__
        self.controlled_stop_reason_code = getattr(
            error, "reason_code", "controlled_stop_unclassified"
        )
        if self.controlled_stop_reason_code not in _FG2_STOP_REASON_CODES:
            self.controlled_stop_reason_code = "controlled_stop_unclassified"
        self.controlled_stop_phase = (
            "source_discovery"
            if request_kind in {"sitemap", "catalog_source"}
            else "course_detail"
        )
        self.circuit_open = True

    async def _safe_request(self, session, url, *, request_kind="detail"):
        try:
            if self.controlled and self.approved_lot is not None and self.request_budget.http_requests == 0:
                self._verify_approved_institution_binding()
                try:
                    verify_approved_lot_scope(
                        self.db,
                        self.approved_lot,
                        institution_ids=[str(self.institution.get("id"))],
                    )
                except InvalidControlledRun as exc:
                    raise HarvesterRunError(
                        "approved FG2 lot state drifted before the first source request"
                    ) from exc
            allowed_origin = (
                _request_origin(url)
                if request_kind == "subresource"
                else self.institution.get("website_url")
            )
            return await self.request_budget.get(
                session,
                url,
                allowed_origin=allowed_origin,
                impersonate=self.impersonate,
                timeout=25,
                request_kind=request_kind,
            )
        except SitemapBudgetYield:
            if request_kind not in {"sitemap", "catalog_source"}:
                raise
            self.sitemap_budget_reached = True
            logger.info(
                "FG2 source traversal yielded its allocation; course-detail capacity remains reserved."
            )
            raise
        except (SourceBlocked, OriginDeferred, RunBudgetExceeded) as exc:
            self._set_controlled_stop(exc, request_kind=request_kind)
            logger.warning(
                "FG2 institution stopped for this run: %s",
                self.controlled_stop_reason,
            )
            raise

    async def _fetch_sitemap(self, session, sitemap_url):
        if self.check_time_guard() or self.controlled_stop_reason:
            return []
        if getattr(self, "sitemap_budget_reached", False):
            return []
        if self._is_compressed_sitemap_url(sitemap_url):
            self.controlled_stop_reason = "UnsupportedCompressedSitemap"
            self.controlled_stop_reason_code = "unsupported_compressed_sitemap"
            self.controlled_stop_phase = "source_discovery"
            self.circuit_open = True
            logger.warning("FG2 stopped on an unsupported compressed sitemap source.")
            return []
        logger.info(f"Checking Sitemap: {_safe_url_label(sitemap_url)}")
        links = []
        self._discovery_fetch_attempts += 1
        try:
            resp = await self._safe_request(session, sitemap_url, request_kind="sitemap")
        except SitemapBudgetYield:
            self.sitemap_budget_reached = True
            return links
        except (SourceBlocked, OriginDeferred, RunBudgetExceeded):
            return links
        if not resp or resp.status_code != 200: return links
        self._discovery_fetch_successes += 1
        try:
            root = ET.fromstring(resp.content)

            def sitemap_location(node):
                element = node.find('{http://www.sitemaps.org/schemas/sitemap/0.9}loc')
                value = element.text if element is not None else None
                return value.strip() if isinstance(value, str) and value.strip() else None

            for sitemap in root.findall('{http://www.sitemaps.org/schemas/sitemap/0.9}sitemap'):
                if self.check_time_guard() or self.controlled_stop_reason or (
                    self.controlled and getattr(self, "sitemap_budget_reached", False)
                ):
                    break
                loc = sitemap_location(sitemap)
                if loc:
                    links.extend(await self._fetch_sitemap(session, loc))
            for url in root.findall('{http://www.sitemaps.org/schemas/sitemap/0.9}url'):
                if self.check_time_guard(): break
                loc = sitemap_location(url)
                if loc:
                    links.append(loc)
        except Exception as e:
            logger.warning(f"Failed to parse sitemap {_safe_url_label(sitemap_url)}: {type(e).__name__}")
        return list(dict.fromkeys(links)) if self.controlled else list(set(links))

    async def _bfs_crawl(self, start_url, existing_urls):
        queue = [(start_url, 0)]
        self.visited_urls.add(start_url)
        async with AsyncSession() as session:
            while queue and len(self.course_urls) < 500 and self._can_discover_more():
                if self.circuit_open or self.check_time_guard(): break
                current_batch = [queue.pop(0) for _ in range(min(len(queue), 3))]
                tasks = []
                for url, depth in current_batch:
                    if depth < self.MAX_DEPTH:
                        tasks.append(self._fetch_and_parse(session, url, depth))
                results = await asyncio.gather(*tasks)
                for links, next_depth in results:
                    if self.check_time_guard(): break
                    for link in links:
                        if not self._can_discover_more():
                            break
                        if self._is_valid_crawl_url(link):
                            normalized = normalize_url(link)
                            if normalized not in self.course_urls and normalized not in existing_urls:
                                row = self._queue_discovered_candidate(normalized)
                                if row["status"] == DISCOVERED_STATUS:
                                    self.course_urls.add(normalized)
                            if self._is_valid_crawl_url(link) and link not in self.visited_urls:
                                queue.append((link, next_depth))

    NON_HTML_EXTENSIONS = FG2_NON_HTML_EXTENSIONS

    def _is_valid_crawl_url(self, url):
        profile = getattr(self, "profile", None)
        if not isinstance(profile, dict) or not profile:
            # Keep the legacy/test construction contract fail-closed while
            # routing all decisions through the shared FG2 URL policy.
            exclusions = getattr(self, "exclusions", [])
            normalized_exclusions = []
            for exclusion in exclusions:
                if isinstance(exclusion, tuple) and len(exclusion) == 2 and exclusion[0] == "re":
                    normalized_exclusions.append(f"re:{exclusion[1]}")
                elif isinstance(exclusion, str):
                    normalized_exclusions.append(exclusion)
            profile = {"exclusion_patterns": normalized_exclusions}
        rejection = profile_url_policy_rejection(
            url,
            self.institution.get("website_url"),
            profile,
            approved_lot_scope=getattr(self, "approved_lot_scope", None),
            regex_module=safe_regex,
        )
        if rejection:
            logger.debug("[URL POLICY] Course candidate rejected: %s", rejection)
            return False
        return True

    async def _fetch_and_parse(self, session, url, depth):
        links = []
        if self.circuit_open or self.check_time_guard(): return list(set(links)), depth + 1
        try:
            self._discovery_fetch_attempts += 1
            response = await self._safe_request(session, url, request_kind="catalog_source")
            if response and response.status_code == 200:
                self._discovery_fetch_successes += 1
                html = response.text
                parser = 'xml' if html.strip().startswith('<?xml') or '<urlset' in html else 'html.parser'
                soup = BeautifulSoup(html, parser)
                for a in soup.find_all('a', href=True):
                    full_url = urljoin(url, a['href']).split('#')[0].strip()
                    if full_url.startswith('http'):
                        links.append(full_url)
        except Exception:
            pass
        return list(set(links)), depth + 1

    def _merge_resumable_urls(self, urls):
        final_urls = []
        resumable = [] if self.controlled else self._resumable_urls
        for url in resumable + list(urls):
            normalized = normalize_url(url)
            if normalized not in final_urls:
                final_urls.append(normalized)
        return final_urls

    def _remember_discovered_row(self, row):
        normalized = normalize_url(row.get('url') or '')
        self._discovered_rows_by_url[normalized] = {
            "id": row.get('id'),
            "url": normalized,
            "status": row.get('status'),
            "content_hash": row.get('content_hash'),
            "kind": row.get('kind'),
            "course_id": row.get('course_id'),
            "original_status": row.get("original_status") or row.get("status"),
            "previous_content_hash": row.get("previous_content_hash"),
            "expected_staging_url": row.get("expected_staging_url") or row.get("url"),
            "course_snapshot": row.get("course_snapshot"),
            "expected_staging_aliases": row.get("expected_staging_aliases", {
                field: row[field] for field in ("effective_url", "canonical_url") if field in row
            }),
        }

    def _scheduled_staging_alias_inventory(self, urls, *, course_aliases=False, error_context):
        """Read a bounded global union of all persisted URL identity columns.

        PostgREST cannot OR across columns through the current client helper, so
        query each identity column independently and deduplicate the union by
        staging ID. Four rows per query distinguish the reviewed three-row
        case from a fourth alias; a full page is rejected fail-closed.
        """
        normalized_urls = sorted({normalize_url(value) for value in urls if value})
        if not normalized_urls:
            raise HarvesterRunError("scheduled staging identity is malformed")
        alias_filter = (
            course_url_alias_filter(normalized_urls)
            if course_aliases
            else approved_url_alias_filter(normalized_urls)
        )
        rows_by_id = {}
        columns = (
            "id,url,status,institution_id,content_hash,effective_url,canonical_url,"
            "discard_reason,processing_error"
        )
        identity_fields = (
            "id", "url", "status", "institution_id", "content_hash",
            "effective_url", "canonical_url",
        )
        for column in ("url", "effective_url", "canonical_url"):
            filters = alias_filter.replace("url=", f"{column}=", 1)
            try:
                rows = self.db.select_pipeline_raise(
                    "staging_raw",
                    filters=filters,
                    columns=columns,
                    order="id.asc",
                    limit=4,
                )
            except Exception as exc:
                raise HarvesterRunError(
                    f"failed to verify {error_context} staging identity"
                ) from exc
            if not isinstance(rows, list) or len(rows) > 3:
                raise HarvesterRunError(f"malformed {error_context} staging inventory")
            for candidate in rows:
                if (
                    not isinstance(candidate, dict)
                    or not isinstance(candidate.get("id"), str)
                    or not candidate["id"]
                ):
                    raise HarvesterRunError(f"malformed {error_context} staging inventory")
                candidate_id = candidate["id"].lower()
                previous = rows_by_id.get(candidate_id)
                if previous is not None and any(
                    previous.get(field) != candidate.get(field) for field in identity_fields
                ):
                    raise HarvesterRunError(f"inconsistent {error_context} staging inventory")
                rows_by_id.setdefault(candidate_id, dict(candidate))
        return [rows_by_id[key] for key in sorted(rows_by_id)]

    def _resolve_scheduled_staging_alias_decision(
        self, normalized_url, rows, decision, *, record=True,
        allow_transition=False, incoming_content_sha256=None,
        read_only_checkpoint=False,
    ):
        """Apply an exact versioned owner decision to a bounded current inventory."""
        owner_id = str(self.institution.get("id") or "").lower()
        selected_id = str(decision.get("selected_staging_id") or "").lower()
        ignored_ids = {str(value).lower() for value in decision.get("ignored_staging_ids", [])}
        identity_bindings = sorted(
            [scheduled_alias_identity_binding(row) for row in rows],
            key=lambda item: item["staging_id"],
        )
        observed_bindings = sorted(
            [scheduled_alias_inventory_binding(row) for row in rows],
            key=lambda item: item["staging_id"],
        )
        if (
            len(rows) not in {2, 3}
            or decision.get("institution_id", "").lower() != owner_id
            or decision.get("identity_url") != normalized_url
            or stable_json_sha256(identity_bindings) != decision.get("inventory_sha256")
            or identity_bindings != decision.get("inventory")
            or any(row.get("status") != "processed" for row in rows)
        ):
            raise HarvesterRunError("scheduled staging identity is ambiguous")
        rows_by_id = {str(row.get("id") or "").lower(): row for row in rows}
        if set(rows_by_id) != {selected_id, *ignored_ids}:
            raise HarvesterRunError("scheduled staging identity is ambiguous")
        selected = rows_by_id.get(selected_id)
        if (
            selected is None
            or selected.get("status") != "processed"
            or any(
                normalize_url(
                    row.get("canonical_url") or row.get("effective_url") or row.get("url") or ""
                ) != normalized_url
                for row in rows
            )
        ):
            raise HarvesterRunError("scheduled staging identity is ambiguous")
        lineage = decision["selected_lineage"]
        selected_cleansed_id = None
        selected_enriched_id = None
        cleansed_status = None
        enriched_status = None
        try:
            reviewed_expected = lineage.get("reviewed_lineage")
            if not isinstance(reviewed_expected, list):
                raise HarvesterRunError("scheduled alias reviewed lineage is missing")
            expected_by_staging = {
                str(item.get("staging_id") or "").lower(): item
                for item in reviewed_expected
                if isinstance(item, dict)
            }
            if set(expected_by_staging) != set(rows_by_id):
                raise HarvesterRunError("scheduled alias reviewed lineage does not cover staging inventory")
            stage_ids = sorted(rows_by_id)
            cleansed_rows = self.db.select_pipeline_raise(
                "cleansed_programs",
                filters=uuid_in_filter("staging_id", stage_ids),
                columns=(
                    "id,staging_id,institution_id,url,effective_url,canonical_url,"
                    "clean_name,clean_description,modality,location,base_price,currency,status,metadata"
                ),
                order="id.asc",
                limit=4,
            )
            if not isinstance(cleansed_rows, list) or len(cleansed_rows) > 3:
                raise HarvesterRunError("scheduled alias cleansing lineage is malformed")
            cleansed_by_staging = {}
            for candidate in cleansed_rows:
                if not isinstance(candidate, dict):
                    raise HarvesterRunError("scheduled alias cleansing lineage is malformed")
                staging_key = str(candidate.get("staging_id") or "").lower()
                if staging_key not in rows_by_id or staging_key in cleansed_by_staging:
                    raise HarvesterRunError("scheduled alias cleansing lineage is duplicated or foreign")
                stage_row = rows_by_id[staging_key]
                stage_alias_identities = {
                    course_identity_url(value)
                    for value in (
                        stage_row.get("url"),
                        stage_row.get("effective_url"),
                        stage_row.get("canonical_url"),
                    )
                    if isinstance(value, str) and value
                }
                cleansed_identity = course_identity_url(candidate.get("url") or "")
                if (
                    str(candidate.get("institution_id") or "").lower() != owner_id
                    or cleansed_identity not in stage_alias_identities
                ):
                    raise HarvesterRunError("scheduled alias cleansing lineage ownership or identity drifted")
                cleansed_by_staging[staging_key] = candidate
            cleansed_ids = sorted(str(row.get("id") or "").lower() for row in cleansed_rows)
            if cleansed_ids:
                enriched_rows = self.db.select_pipeline_raise(
                    "enriched_programs",
                    filters=uuid_in_filter("cleansed_id", cleansed_ids),
                    columns=(
                        "id,cleansed_id,institution_id,url,official_name,duration_text,duration_months,"
                        "total_cost_est,requirements,graduate_profile,curriculum_summary,modality,primary_campus,"
                        "degree_type,start_date,partnerships,certifications,language,categories,difficulty_level,"
                        "ai_summary,status,provider_used,is_mock_data,metadata"
                    ),
                    order="id.asc",
                    limit=4,
                )
            else:
                enriched_rows = []
            if not isinstance(enriched_rows, list) or len(enriched_rows) > 3:
                raise HarvesterRunError("scheduled alias enrichment lineage is malformed")
            enriched_by_cleansed = {}
            for candidate in enriched_rows:
                if not isinstance(candidate, dict):
                    raise HarvesterRunError("scheduled alias enrichment lineage is malformed")
                cleansed_key = str(candidate.get("cleansed_id") or "").lower()
                if cleansed_key not in cleansed_ids or cleansed_key in enriched_by_cleansed:
                    raise HarvesterRunError("scheduled alias enrichment lineage is duplicated or foreign")
                parent_clean = next(
                    (row for row in cleansed_rows if str(row.get("id") or "").lower() == cleansed_key),
                    None,
                )
                stage_row = (
                    rows_by_id.get(str(parent_clean.get("staging_id") or "").lower())
                    if parent_clean
                    else None
                )
                stage_alias_identities = {
                    course_identity_url(value)
                    for value in (
                        (stage_row or {}).get("url"),
                        (stage_row or {}).get("effective_url"),
                        (stage_row or {}).get("canonical_url"),
                    )
                    if isinstance(value, str) and value
                }
                enriched_identity = course_identity_url(candidate.get("url") or "")
                if (
                    str(candidate.get("institution_id") or "").lower() != owner_id
                    or parent_clean is None
                    or enriched_identity not in stage_alias_identities
                    or enriched_identity != course_identity_url(parent_clean.get("url") or "")
                ):
                    raise HarvesterRunError("scheduled alias enrichment lineage ownership or identity drifted")
                enriched_by_cleansed[cleansed_key] = candidate
            course_rows = self._scheduled_course_alias_inventory([
                value
                for row in rows
                for value in (row.get("url"), row.get("effective_url"), row.get("canonical_url"))
                if isinstance(value, str) and value
            ])
            course_bindings = sorted(
                [scheduled_alias_course_binding(row) for row in course_rows],
                key=lambda item: item["course_id"],
            )
            expected_course_ids = {
                str(lineage["course_id"]).lower(),
                *(str(value).lower() for value in lineage["ignored_course_ids"]),
            }
            if (
                course_bindings != lineage["course_inventory"]
                or stable_json_sha256(course_bindings) != lineage["course_inventory_sha256"]
                or {item["course_id"] for item in course_bindings} != expected_course_ids
            ):
                raise HarvesterRunError("scheduled alias course inventory drifted")
            course_by_id = {str(row["id"]).lower(): row for row in course_rows}
            course_ids = sorted(course_by_id)
            if course_ids:
                editorial_rows = self.db.select_service_raise(
                    "course_editorial_state",
                    filters=uuid_in_filter("course_id", course_ids),
                    columns=(
                        "course_id,editorial_status,quality_status,manual_overrides,missing_fields,field_sources,"
                        "field_timestamps,editorial_metadata,is_sponsored,sponsored_priority,sponsorship_label,"
                        "lead_cta_enabled,availability_status,manual_start_date,manual_updated_by,published_at,"
                        "archived_at,version"
                    ),
                    order="course_id.asc",
                    limit=4,
                )
            else:
                editorial_rows = []
            if not isinstance(editorial_rows, list) or len(editorial_rows) > len(course_ids):
                raise HarvesterRunError("scheduled alias editorial lineage is malformed")
            editorial_by_course = {}
            for candidate in editorial_rows:
                course_key = str(candidate.get("course_id") or "").lower() if isinstance(candidate, dict) else ""
                if course_key not in course_by_id or course_key in editorial_by_course:
                    raise HarvesterRunError("scheduled alias editorial lineage is duplicated or foreign")
                editorial_by_course[course_key] = candidate
            observed_reviewed_lineage = []
            reviewed_lineage_evidence = []
            observed_lineage_evidence = []
            for staging_key in stage_ids:
                stage_row = rows_by_id[staging_key]
                expected = expected_by_staging[staging_key]
                cleansed_row = cleansed_by_staging.get(staging_key)
                cleansed_key = str(cleansed_row.get("id") or "").lower() if cleansed_row else None
                if cleansed_key != expected.get("cleansed_id"):
                    raise HarvesterRunError("scheduled alias reviewed cleansing identity drifted")
                enriched_row = enriched_by_cleansed.get(cleansed_key) if cleansed_key else None
                enriched_key = str(enriched_row.get("id") or "").lower() if enriched_row else None
                if enriched_key != expected.get("enriched_id"):
                    raise HarvesterRunError("scheduled alias reviewed enrichment identity drifted")
                course_key = expected.get("course_id")
                course_row = course_by_id.get(str(course_key).lower()) if course_key else None
                if course_key is not None and course_row is None:
                    raise HarvesterRunError("scheduled alias reviewed course identity is missing")
                editorial_row = editorial_by_course.get(str(course_key).lower()) if course_key else None
                observed = {
                    "staging_id": staging_key,
                    "staging_content_sha256": scheduled_alias_content_sha256("staging_raw", stage_row),
                    "cleansed_id": cleansed_key,
                    "cleansed_content_sha256": scheduled_alias_content_sha256("cleansed_programs", cleansed_row),
                    "enriched_id": enriched_key,
                    "enriched_content_sha256": scheduled_alias_content_sha256("enriched_programs", enriched_row),
                    "course_id": str(course_key).lower() if course_key else None,
                    "course_content_sha256": scheduled_alias_content_sha256("courses", course_row),
                    "editorial_state_sha256": scheduled_alias_content_sha256(
                        "course_editorial_state", editorial_row,
                        absent_identity=str(course_key) if course_key and editorial_row is None else None,
                    ) if course_key else None,
                }
                observed_reviewed_lineage.append(observed)
                identity_evidence = {
                    "institution_id": owner_id,
                    "staging_url_sha256": url_sha256(stage_row.get("url") or ""),
                    "staging_identity_url_sha256": url_sha256(
                        normalize_url(stage_row.get("url") or "")
                    ),
                    "staging_effective_url_sha256": url_sha256(stage_row["effective_url"])
                    if stage_row.get("effective_url") else None,
                    "staging_effective_identity_url_sha256": url_sha256(
                        normalize_url(stage_row["effective_url"])
                    ) if stage_row.get("effective_url") else None,
                    "staging_canonical_url_sha256": url_sha256(stage_row["canonical_url"])
                    if stage_row.get("canonical_url") else None,
                    "staging_canonical_identity_url_sha256": url_sha256(
                        normalize_url(stage_row["canonical_url"])
                    ) if stage_row.get("canonical_url") else None,
                    "staging_status": stage_row.get("status"),
                    "cleansed_url_sha256": url_sha256(cleansed_row.get("url") or "")
                    if cleansed_row else None,
                    "cleansed_effective_url_sha256": url_sha256(cleansed_row["effective_url"])
                    if cleansed_row and cleansed_row.get("effective_url") else None,
                    "cleansed_effective_identity_url_sha256": url_sha256(
                        normalize_url(cleansed_row["effective_url"])
                    ) if cleansed_row and cleansed_row.get("effective_url") else None,
                    "cleansed_canonical_url_sha256": url_sha256(cleansed_row["canonical_url"])
                    if cleansed_row and cleansed_row.get("canonical_url") else None,
                    "cleansed_canonical_identity_url_sha256": url_sha256(
                        normalize_url(cleansed_row["canonical_url"])
                    ) if cleansed_row and cleansed_row.get("canonical_url") else None,
                    "cleansed_status": cleansed_row.get("status") if cleansed_row else None,
                    "enriched_url_sha256": url_sha256(enriched_row.get("url") or "")
                    if enriched_row else None,
                    "enriched_status": enriched_row.get("status") if enriched_row else None,
                    "course_url_sha256": url_sha256(course_row.get("url") or "")
                    if course_row else None,
                    **(
                        scheduled_alias_editorial_transition_hashes(
                            editorial_row,
                            absent_identity=str(course_key or staging_key)
                            if editorial_row is None else None,
                        )
                        if course_key or staging_key else {"editorial_protected_state_sha256": None}
                    ),
                }
                reviewed_lineage_evidence.append({**expected, **identity_evidence})
                observed_lineage_evidence.append({**observed, **identity_evidence})
            observed_reviewed_lineage.sort(key=lambda item: item["staging_id"])
            if stable_json_sha256(observed_reviewed_lineage) != lineage.get("reviewed_lineage_sha256"):
                if not allow_transition:
                    raise HarvesterRunError("scheduled alias reviewed content lineage drifted")
                state = getattr(self, "_sitemap_window_state", None)
                transitions = state.get("alias_transitions") if isinstance(state, dict) else None
                transition = (
                    transitions.get(stable_json_sha256(decision))
                    if isinstance(transitions, dict) else None
                )
                # The transition receipt is sealed by the completed prior
                # window.  ``alias_transitions`` accumulates those receipts,
                # while ``window_run`` and ``completed`` describe only the most
                # recently completed window.  A W1 receipt therefore must be
                # validated against its own binding and lineage, not the W2
                # summary that replaced the top-level pointer.
                window_binding = state.get("binding") if isinstance(state, dict) else None
                current_run_id = str(
                    getattr(self, "_controlled_manifest", None).payload.get("run_id", "")
                    if getattr(self, "_controlled_manifest", None) is not None else ""
                )
                decision_manifest_sha256 = getattr(
                    getattr(self, "_scheduled_alias_decisions", None), "sha256", None
                )
                if (
                    not isinstance(state, dict)
                    or not isinstance(transition, dict)
                    or not _valid_sha256(window_binding)
                    or not _valid_sha256(getattr(self, "_sitemap_window_binding", None))
                    or not current_run_id
                    or not _valid_sha256(decision_manifest_sha256)
                    or (
                        incoming_content_sha256 is None
                        and not read_only_checkpoint
                    )
                    or (
                        incoming_content_sha256 is not None
                        and incoming_content_sha256 != selected.get("content_hash")
                    )
                ):
                    raise HarvesterRunError("scheduled alias reviewed content lineage drifted")
                try:
                    transition_receipt_sha256 = validate_scheduled_alias_transition_receipt(
                        transition,
                        decision=decision,
                        decision_manifest_sha256=decision_manifest_sha256,
                        current_lineage=observed_lineage_evidence,
                        window_binding_sha256=window_binding,
                        current_run_id=current_run_id,
                        institution_id=owner_id,
                    )
                except InvalidControlledRun as exc:
                    raise HarvesterRunError("scheduled alias post-Sync transition receipt is invalid") from exc
            else:
                transition_receipt_sha256 = None
                observed_reviewed_lineage = observed_reviewed_lineage
            if transition_receipt_sha256 is None and observed_reviewed_lineage != [
                {key: item.get(key) for key in (
                    "staging_id", "staging_content_sha256", "cleansed_id", "cleansed_content_sha256",
                    "enriched_id", "enriched_content_sha256", "course_id", "course_content_sha256",
                    "editorial_state_sha256",
                )}
                for item in reviewed_lineage_evidence
            ]:
                raise HarvesterRunError("scheduled alias reviewed lineage digest drifted")
            selected_cleansed = cleansed_by_staging.get(selected_id)
            selected_enriched = enriched_by_cleansed.get(str(selected_cleansed.get("id") or "").lower()) if selected_cleansed else None
            selected_cleansed_id = str(selected_cleansed.get("id") or "").lower() if selected_cleansed else None
            selected_enriched_id = str(selected_enriched.get("id") or "").lower() if selected_enriched else None
            cleansed_status = selected_cleansed.get("status") if selected_cleansed else None
            enriched_status = selected_enriched.get("status") if selected_enriched else None
            if (
                not _valid_uuid(selected_cleansed_id)
                or cleansed_status not in {"pending", "enriched"}
                or not _valid_uuid(selected_enriched_id)
                or enriched_status not in {"pending", "synced"}
            ):
                raise HarvesterRunError("scheduled alias selected downstream lineage is missing or protected")
        except HarvesterRunError:
            raise
        except Exception as exc:
            raise HarvesterRunError("failed to verify scheduled alias decision lineage") from exc
        ignored_discovery_bindings = []
        for staging_key in sorted(ignored_ids):
            expected = expected_by_staging[staging_key]
            course_key = expected.get("course_id")
            if course_key is None:
                continue
            stage_row = rows_by_id[staging_key]
            ignored_discovery_bindings.append({
                "institution_id": owner_id,
                "staging_id": staging_key,
                "url_sha256": url_sha256(stage_row.get("url") or ""),
                "initial_status": "processed",
                "kind": "refresh_existing",
                "course_id": str(course_key).lower(),
                "content_sha256": stage_row.get("content_hash"),
            })
        resolution = {
            "institution_id": owner_id,
            "url_sha256": url_sha256(normalized_url),
            "selected_staging_id": selected_id,
            "ignored_staging_ids": sorted(ignored_ids),
            "basis": "versioned_owner_decision",
            "cleansed_id": selected_cleansed_id,
            "enriched_id": selected_enriched_id,
            "course_id": lineage["course_id"],
            "decision_id": decision["decision_id"],
            "decision_sha256": stable_json_sha256(decision),
            "decision_manifest_sha256": getattr(
                getattr(self, "_scheduled_alias_decisions", None), "sha256", None
            ),
            "inventory_sha256": decision["inventory_sha256"],
            "observed_inventory_sha256": stable_json_sha256(observed_bindings),
            "selected_content_sha256": selected.get("content_hash"),
            "cleansed_status_before": cleansed_status,
            "enriched_status_before": enriched_status,
            "ignored_course_ids": sorted(
                str(value).lower() for value in lineage["ignored_course_ids"]
            ),
            "course_inventory_sha256": lineage["course_inventory_sha256"],
            "observed_course_inventory_sha256": stable_json_sha256(course_bindings),
            "reviewed_lineage_sha256": lineage["reviewed_lineage_sha256"],
            "reviewed_lineage": reviewed_lineage_evidence,
            "observed_lineage": observed_lineage_evidence,
            "ignored_discovery_bindings": ignored_discovery_bindings,
        }
        if transition_receipt_sha256 is not None:
            resolution["transition_receipt_sha256"] = transition_receipt_sha256
        if not _valid_sha256(resolution["decision_manifest_sha256"]) or not _valid_sha256(
            resolution["selected_content_sha256"]
        ):
            raise HarvesterRunError("scheduled alias decision receipt is malformed")
        if record:
            append_manifest_alias_resolution(
                self.cohort_manifest_path,
                resolution,
            )
            self._scheduled_resolved_staging_aliases = getattr(
                self, "_scheduled_resolved_staging_aliases", {}
            )
            self._scheduled_resolved_staging_aliases[normalized_url] = dict(resolution)
        else:
            recorded = getattr(self, "_scheduled_resolved_staging_aliases", {}).get(normalized_url)
            if not isinstance(recorded, dict) or recorded != resolution:
                raise HarvesterRunError("scheduled alias observation drifted before promotion")
        return selected

    def _scheduled_course_alias_inventory(self, identity_urls):
        """Read the bounded course union for every staging URL in an approved alias decision."""
        if isinstance(identity_urls, str):
            identity_urls = [identity_urls]
        if not isinstance(identity_urls, (list, tuple, set)) or not identity_urls or len(identity_urls) > 9:
            raise HarvesterRunError("scheduled alias course inventory input is malformed")
        normalized_urls = set()
        for value in identity_urls:
            if not isinstance(value, str) or not value.strip():
                raise HarvesterRunError("scheduled alias course inventory input is malformed")
            try:
                normalized_urls.add(normalize_url(value))
            except (TypeError, ValueError) as exc:
                raise HarvesterRunError("scheduled alias course inventory input is malformed") from exc
        if not normalized_urls:
            raise HarvesterRunError("scheduled alias course inventory input is malformed")

        allowed_course_identities = {course_identity_url(value) for value in normalized_urls}
        course_rows_by_id = {}
        columns = (
            "id,institution_id,name,slug,price_pen,price_status,mode,address,duration,category,category_id,"
            "category_confirmed,url,description_long,syllabus,target_audience,requirements,certification,"
            "benefits,objectives,expected_monthly_salary,seniority_level,roi_months,course_type,brochure_url,"
            "brochure_text,is_active,is_verified,start_date_text,last_404_at"
        )
        try:
            for identity_url in sorted(normalized_urls):
                rows = self.db.select_service_raise(
                    "courses",
                    filters=course_url_alias_filter([identity_url]),
                    columns=columns,
                    order="id.asc",
                    limit=4,
                )
                if not isinstance(rows, list) or len(rows) > 3:
                    raise HarvesterRunError(
                        "scheduled alias course inventory is malformed or over the alias limit"
                    )
                for row in rows:
                    try:
                        binding = scheduled_alias_course_binding(row)
                    except InvalidControlledRun as exc:
                        raise HarvesterRunError("scheduled alias course inventory is malformed") from exc
                    if (
                        binding["institution_id"] != str(self.institution.get("id") or "").lower()
                        or course_identity_url(row.get("url") or "") not in allowed_course_identities
                    ):
                        raise HarvesterRunError(
                            "scheduled alias course inventory ownership or identity drifted"
                        )
                    course_id = binding["course_id"]
                    previous = course_rows_by_id.get(course_id)
                    if previous is not None and previous != row:
                        raise HarvesterRunError(
                            "scheduled alias course inventory changed during bounded read"
                        )
                    course_rows_by_id[course_id] = dict(row)
                    if len(course_rows_by_id) > 3:
                        raise HarvesterRunError(
                            "scheduled alias course inventory is malformed or over the alias limit"
                        )
        except HarvesterRunError:
            raise
        except Exception as exc:
            raise HarvesterRunError("failed to verify scheduled alias course inventory") from exc
        return [course_rows_by_id[key] for key in sorted(course_rows_by_id)]

    def _select_staging_rows_by_url(self, url):
        normalized_url = normalize_url(url)
        if self.approved_lot is not None:
            approved_scope = self.approved_lot_scope.get(normalized_url)
            if not approved_scope:
                raise HarvesterRunError("staging URL is outside the reviewed FG2 lot")
            expected_rows = approved_scope["snapshot"]["staging_rows"]
            try:
                if expected_rows:
                    rows = []
                    for expected in expected_rows:
                        current = self.db.select_pipeline_raise(
                            "staging_raw",
                            filters=f"id=eq.{quote(expected['id'], safe='')}",
                            columns=(
                                "id,url,status,institution_id,content_hash,effective_url,canonical_url"
                            ),
                            limit=2,
                        )
                        if len(current) != 1:
                            raise HarvesterRunError("approved FG2 lot staging identity is missing or duplicated")
                        actual = current[0]
                        identity_fields = tuple(
                            field for field in ("effective_url", "canonical_url") if field in expected
                        )
                        if any(actual.get(field) != expected.get(field) for field in (
                            "id", "url", "status", "institution_id", "content_hash", *identity_fields
                        )):
                            raise HarvesterRunError("approved FG2 lot staging row drifted")
                        if normalize_url(actual.get("url") or "") != normalized_url:
                            raise HarvesterRunError("approved FG2 lot staging URL identity drifted")
                        rows.append(actual)
                    return rows

                institution_id = str(self.institution.get("id") or "")
                if institution_id.lower() != str(approved_scope.get("institution_id") or "").lower():
                    raise HarvesterRunError("approved FG2 lot institution identity drifted")
                filters = (
                    f"institution_id=eq.{quote(institution_id, safe='')}&"
                    f"{approved_url_alias_filter([normalized_url])}"
                )
                current_rows = self.db.select_pipeline_raise(
                    "staging_raw",
                    filters=filters,
                    columns="id,url,status,institution_id,content_hash",
                    order="id.asc",
                    limit=2,
                )
            except HarvesterRunError:
                raise
            except Exception as exc:
                raise HarvesterRunError("failed to verify approved FG2 staging identity") from exc
            if not isinstance(current_rows, list):
                raise HarvesterRunError("malformed approved FG2 staging inventory")
            if any(
                isinstance(row, dict) and normalize_url(row.get("url") or "") == normalized_url
                for row in current_rows
            ):
                raise HarvesterRunError("approved FG2 lot staging identity appeared after preflight")
            return []
        if self.controlled and getattr(self, "scheduled_cohort", False):
            rows = self._scheduled_staging_alias_inventory(
                [normalized_url], error_context="scheduled"
            )
            expected_owner = str(self.institution.get("id") or "").lower()
            if any(
                str(row.get("institution_id") or "").lower() != expected_owner
                for row in rows
            ):
                raise HarvesterRunError("scheduled staging owner identity drifted")
            if len(rows) > 1:
                decision_manifest = getattr(self, "_scheduled_alias_decisions", None)
                decision = (
                    decision_manifest.for_identity(expected_owner, normalized_url)
                    if decision_manifest is not None
                    else None
                )
                if decision is not None:
                    selected = self._resolve_scheduled_staging_alias_decision(
                        normalized_url,
                        rows,
                        decision,
                        allow_transition=True,
                        read_only_checkpoint=True,
                    )
                    self._scheduled_resolved_staging_aliases = getattr(
                        self, "_scheduled_resolved_staging_aliases", {}
                    )
                    cached = dict(selected)
                    self._staging_rows_by_url[normalized_url] = cached
                    return [cached]
            if len(rows) > 2:
                self._record_ambiguous_staging_blockers(normalized_url, rows)
                raise ScheduledStagingIdentityAmbiguous(
                    "scheduled staging identity is ambiguous"
                )
            if len(rows) > 1:
                owner_ids = {
                    str(row.get("institution_id") or "").lower()
                    for row in rows if isinstance(row, dict)
                }
                expected_owner = str(self.institution.get("id") or "").lower()
                if len(owner_ids) == 1 and owner_ids == {expected_owner}:
                    selected = self._resolve_scheduled_staging_aliases(normalized_url, rows)
                    if selected is not None:
                        self._scheduled_resolved_staging_aliases = getattr(
                            self, "_scheduled_resolved_staging_aliases", {}
                        )
                        self._scheduled_resolved_staging_aliases[normalized_url] = {
                            "selected_staging_id": selected.get("id"),
                            "ignored_staging_ids": sorted(
                                row.get("id") for row in rows if row.get("id") != selected.get("id")
                            ),
                        }
                        cached = dict(selected)
                        self._staging_rows_by_url[normalized_url] = cached
                        return [cached]
                    self._record_ambiguous_staging_blockers(normalized_url, rows)
                    raise ScheduledStagingIdentityAmbiguous(
                        "scheduled staging identity is ambiguous"
                    )
                raise HarvesterRunError("scheduled staging identity is ambiguous")
            if not rows:
                return []

            row = rows[0]
            if not isinstance(row, dict):
                raise HarvesterRunError("malformed scheduled staging identity")
            row_id = row.get("id")
            row_url = row.get("url")
            status = row.get("status")
            if not isinstance(row_id, str) or not row_id:
                raise HarvesterRunError("malformed scheduled staging identity")
            if not isinstance(row_url, str) or not row_url or normalize_url(row_url) != normalized_url:
                raise HarvesterRunError("scheduled staging URL identity drifted")
            if status not in KNOWN_STAGING_STATUSES:
                raise HarvesterRunError("unknown scheduled staging status")
            if str(row.get("institution_id") or "").lower() != str(
                self.institution.get("id") or ""
            ).lower():
                raise HarvesterRunError("scheduled staging owner identity drifted")

            # Keep the persisted spelling for exact CAS filters; use the
            # normalized URL only as the in-memory identity/cache key.
            cached = dict(row)
            self._staging_rows_by_url[normalized_url] = cached
            return [cached]
        try:
            rows = self.db.select_pipeline_raise(
                "staging_raw",
                filters=f"url=eq.{quote(normalized_url, safe='')}",
                columns="id,url,status,institution_id,content_hash",
            )
        except Exception as exc:
            raise HarvesterRunError("failed to verify URL ownership") from exc
        if not isinstance(rows, list):
            raise HarvesterRunError("malformed URL ownership payload")
        return rows

    def _resolve_scheduled_staging_aliases(self, normalized_url, rows):
        """Select one processed same-owner row only when its full lineage is unique.

        All aliases remain unchanged. Any partial, duplicated, foreign, or
        inconsistent lineage returns None so the caller records both rows as
        blocked and performs no writes.
        """
        if (
            len(rows) != 2
            or any(not isinstance(row, dict) for row in rows)
            or any(row.get("status") != "processed" for row in rows)
        ):
            return None
        owner_id = str(self.institution.get("id") or "").lower()
        identity_rows = []
        for row in rows:
            row_id = row.get("id")
            content_hash = row.get("content_hash")
            row_owner = str(row.get("institution_id") or "").lower()
            row_identity = normalize_url(
                row.get("canonical_url") or row.get("effective_url") or row.get("url") or ""
            )
            if (
                not isinstance(row_id, str)
                or not row_id
                or row_owner != owner_id
                or row_identity != normalized_url
                or not isinstance(content_hash, str)
                or not re.fullmatch(r"[0-9a-f]{64}", content_hash)
            ):
                return None
            identity_rows.append(row)

        lineage_by_staging = {}
        try:
            for row in identity_rows:
                children = self.db.select_pipeline_raise(
                    "cleansed_programs",
                    filters=f"staging_id=eq.{quote(row['id'], safe='')}",
                    columns="id,staging_id,institution_id,url,status",
                    order="id.asc",
                    limit=2,
                )
                if not isinstance(children, list) or len(children) > 1:
                    return None
                lineage_by_staging[row["id"]] = children
            winners = [row for row in identity_rows if len(lineage_by_staging[row["id"]]) == 1]
            if len(winners) != 1:
                return None
            winner = winners[0]
            cleansed = lineage_by_staging[winner["id"]][0]
            cleansed_id = cleansed.get("id")
            if (
                not isinstance(cleansed_id, str)
                or not cleansed_id
                or str(cleansed.get("staging_id") or "").lower() != winner["id"].lower()
                or str(cleansed.get("institution_id") or "").lower() != owner_id
                or cleansed.get("status") != "enriched"
                or course_identity_url(cleansed.get("url") or "")
                != course_identity_url(normalized_url)
            ):
                return None
            enriched_rows = self.db.select_pipeline_raise(
                "enriched_programs",
                filters=f"cleansed_id=eq.{quote(cleansed_id, safe='')}",
                columns="id,cleansed_id,institution_id,url,status",
                order="id.asc",
                limit=2,
            )
            if not isinstance(enriched_rows, list) or len(enriched_rows) != 1:
                return None
            enriched = enriched_rows[0]
            enriched_id = enriched.get("id")
            if (
                not isinstance(enriched_id, str)
                or not enriched_id
                or str(enriched.get("cleansed_id") or "").lower() != cleansed_id.lower()
                or str(enriched.get("institution_id") or "").lower() != owner_id
                or enriched.get("status") != "synced"
                or course_identity_url(enriched.get("url") or "")
                != course_identity_url(normalized_url)
            ):
                return None
            courses = self.db.select_service_raise(
                "courses",
                filters=course_url_alias_filter([normalized_url]),
                columns="id,institution_id,url,is_active,is_verified",
                order="id.asc",
                limit=2,
            )
            if not isinstance(courses, list) or len(courses) != 1:
                return None
            course = courses[0]
            course_id = course.get("id")
            if (
                not isinstance(course_id, str)
                or not course_id
                or str(course.get("institution_id") or "").lower() != owner_id
                or course_identity_url(course.get("url") or "")
                != course_identity_url(normalized_url)
            ):
                return None
        except Exception as exc:
            raise HarvesterRunError("failed to verify scheduled alias lineage") from exc

        ignored_ids = sorted(
            row["id"] for row in identity_rows if row["id"] != winner["id"]
        )
        append_manifest_alias_resolution(
            self.cohort_manifest_path,
            {
                "institution_id": owner_id,
                "url_sha256": url_sha256(normalized_url),
                "selected_staging_id": winner["id"],
                "ignored_staging_ids": ignored_ids,
                "basis": "unique_complete_downstream_lineage",
                "cleansed_id": cleansed_id,
                "enriched_id": enriched_id,
                "course_id": course_id,
            },
        )
        return winner

    def _record_existing_staging_blocker(self, normalized_url):
        row = self._staging_rows_by_url.get(normalized_url)
        if row and row.get("status") in PROTECTED_STAGING_STATUSES:
            self._record_refresh_blocker(row)

    def _record_ambiguous_staging_blockers(self, normalized_url, rows):
        """Record same-owner alias conflicts without selecting or changing a row."""
        if not self.controlled or not getattr(self, "scheduled_cohort", False):
            return
        owner_id = str(self.institution.get("id") or "")
        digest = url_sha256(normalized_url)
        max_rows = FG2_LIMITS["max_urls_per_institution"] * 2
        for row in rows:
            if not isinstance(row, dict):
                raise HarvesterRunError("malformed scheduled staging identity")
            staging_id = row.get("id")
            status = row.get("status")
            if (
                not isinstance(staging_id, str)
                or not staging_id
                or str(row.get("institution_id") or "").lower() != owner_id.lower()
                or status not in KNOWN_STAGING_STATUSES
            ):
                raise HarvesterRunError("malformed scheduled staging identity")
            # A newly discovered row is not a protected-history blocker and the
            # manifest schema deliberately rejects it here. Keep the collision
            # fail-closed, while recording only statuses the blocker contract
            # permits so the caller can emit the stable ambiguity result.
            if status not in PROTECTED_STAGING_STATUSES:
                continue
            if staging_id in self._recorded_blocker_ids:
                continue
            if len(self._recorded_blocker_ids) >= max_rows:
                raise HarvesterRunError("scheduled staging blocker budget exceeded")
            content_hash = row.get("content_hash")
            blocker = {
                "institution_id": owner_id,
                "staging_id": staging_id,
                "url_sha256": digest,
                "content_sha256": content_hash,
                "status": status,
                "reason": "ambiguous_url_identity",
            }
            append_manifest_blocker(self.cohort_manifest_path, blocker)
            self._recorded_blocker_ids.add(staging_id)

    def _record_discovery_row(self, row):
        if not self.controlled or not isinstance(row, dict) or row.get("status") != DISCOVERED_STATUS:
            return
        staging_id = row.get("id")
        if not staging_id or staging_id in self._recorded_discovery_ids:
            return
        initial_status = row.get("original_status") or DISCOVERED_STATUS
        discovery_record = {
            "institution_id": self.institution["id"],
            "staging_id": staging_id,
            "url_sha256": url_sha256(
                row.get("expected_staging_url") or row.get("url") or ""
            ),
            "initial_status": initial_status,
            "kind": row.get("kind") or "new_discovery",
            "course_id": row.get("course_id"),
        }
        if initial_status == "processed":
            discovery_record["content_sha256"] = row.get("previous_content_hash")
        append_manifest_discovery_row(self.cohort_manifest_path, discovery_record)
        self._recorded_discovery_ids.add(staging_id)

    def _course_for_refresh(
        self, normalized_url, *, allow_transition=False,
        incoming_content_sha256=None, read_only_checkpoint=False,
    ):
        normalized_url = normalize_url(normalized_url)
        expected_course_identity = course_identity_url(normalized_url)
        if getattr(self, "controlled", False) and getattr(self, "scheduled_cohort", False):
            owner_id = str(self.institution.get("id") or "").lower()
            decision_manifest = getattr(self, "_scheduled_alias_decisions", None)
            decision = (
                decision_manifest.for_identity(owner_id, normalized_url)
                if decision_manifest is not None
                else None
            )
            resolution = getattr(self, "_scheduled_resolved_staging_aliases", {}).get(normalized_url)
            if decision is not None and isinstance(resolution, dict):
                if (
                    resolution.get("basis") != "versioned_owner_decision"
                    or resolution.get("decision_id") != decision.get("decision_id")
                    or resolution.get("decision_sha256") != stable_json_sha256(decision)
                ):
                    raise HarvesterRunError("scheduled alias decision changed before course selection")
                current_rows = self._scheduled_staging_alias_inventory(
                    [normalized_url], error_context="course selection"
                )
                selected_staging = self._resolve_scheduled_staging_alias_decision(
                    normalized_url,
                    current_rows,
                    decision,
                    record=False,
                    allow_transition=allow_transition,
                    incoming_content_sha256=incoming_content_sha256,
                    read_only_checkpoint=read_only_checkpoint,
                )
                if str(selected_staging.get("id") or "").lower() != str(
                    resolution.get("selected_staging_id") or ""
                ).lower():
                    raise HarvesterRunError("scheduled alias selected staging identity drifted before course selection")
                course_rows = self._scheduled_course_alias_inventory([
                    value
                    for row in current_rows
                    for value in (row.get("url"), row.get("effective_url"), row.get("canonical_url"))
                    if isinstance(value, str) and value
                ])
                course_bindings = sorted(
                    [scheduled_alias_course_binding(row) for row in course_rows],
                    key=lambda item: item["course_id"],
                )
                lineage = decision["selected_lineage"]
                expected_course_ids = {
                    str(lineage["course_id"]).lower(),
                    *(str(value).lower() for value in lineage["ignored_course_ids"]),
                }
                if (
                    course_bindings != lineage["course_inventory"]
                    or stable_json_sha256(course_bindings) != lineage["course_inventory_sha256"]
                    or {item["course_id"] for item in course_bindings} != expected_course_ids
                ):
                    raise HarvesterRunError("scheduled alias course inventory drifted before selection")
                selected_course = next(
                    (
                        row for row in course_rows
                        if str(row.get("id") or "").lower() == str(lineage["course_id"]).lower()
                    ),
                    None,
                )
                if selected_course is None:
                    raise HarvesterRunError("scheduled alias selected course is missing")
                if (
                    type(selected_course.get("is_active")) is not bool
                    or type(selected_course.get("is_verified")) is not bool
                    or (
                        selected_course.get("last_404_at") is not None
                        and not isinstance(selected_course.get("last_404_at"), str)
                    )
                ):
                    raise HarvesterRunError("scheduled alias selected course state is malformed")
                return {
                    "kind": "refresh_existing",
                    "course_id": selected_course["id"],
                    "course_is_active": selected_course["is_active"],
                    "course_is_verified": selected_course["is_verified"],
                    "course_url": selected_course["url"],
                    "course_last_404_at": selected_course["last_404_at"],
                    "course_snapshot": {
                        "id": selected_course["id"],
                        "institution_id": selected_course["institution_id"],
                        "url": selected_course["url"],
                        "is_active": selected_course["is_active"],
                        "is_verified": selected_course["is_verified"],
                        "last_404_at": selected_course["last_404_at"],
                    },
                }
        if self.approved_lot is not None:
            approved_scope = self.approved_lot_scope.get(normalized_url)
            if not approved_scope:
                raise HarvesterRunError("course URL is outside the reviewed FG2 lot")
            expected_rows = approved_scope["snapshot"]["course_rows"]
            if not expected_rows:
                try:
                    rows = self.db.select_service_raise(
                        "courses",
                        filters=course_url_alias_filter([normalized_url]),
                        columns="id,institution_id,url,is_active,is_verified,last_404_at",
                        limit=2,
                    )
                except Exception as exc:
                    raise HarvesterRunError("failed to verify approved FG2 course identity") from exc
                if not isinstance(rows, list):
                    raise HarvesterRunError("malformed approved FG2 course inventory")
                if rows:
                    raise HarvesterRunError("approved FG2 new-course identity appeared after preflight")
                return {"kind": "new_discovery", "course_id": None}

            expected = expected_rows[0]
            rows = self.db.select_service_raise(
                "courses",
                filters=f"id=eq.{quote(expected['id'], safe='')}",
                columns="id,institution_id,url,is_active,is_verified,last_404_at",
                limit=2,
            )
            if len(rows) != 1:
                raise HarvesterRunError("approved FG2 course identity is missing or duplicated")
            actual = rows[0]
            if any(actual.get(field) != expected.get(field) for field in (
                "id", "institution_id", "url", "is_active", "is_verified", "last_404_at"
            )):
                raise HarvesterRunError("approved FG2 course row drifted")
            if course_identity_url(actual.get("url") or "") != expected_course_identity:
                raise HarvesterRunError("approved FG2 course URL identity drifted")
            return {
                "kind": "refresh_existing",
                "course_id": actual.get("id"),
                "course_is_active": actual.get("is_active"),
                "course_is_verified": actual.get("is_verified"),
                "course_url": actual.get("url"),
                "course_last_404_at": actual.get("last_404_at"),
            }

        # Cleansing groups detail-page aliases (for example /presentacion)
        # back to the same course URL that sync resolves in courses.
        rows = self.db.select_service_raise(
            "courses",
            filters=course_url_alias_filter([normalized_url]),
            columns="id,institution_id,url,is_active,is_verified",
            limit=2,
        )
        if len(rows) > 1:
            raise HarvesterRunError("known course URL does not resolve to one courses row")
        if not rows:
            return {"kind": "new_discovery", "course_id": None}
        if str(rows[0].get("institution_id")) != str(self.institution.get("id")):
            raise HarvesterRunError("known course URL belongs to another institution")
        result = {"kind": "refresh_existing", "course_id": rows[0].get("id")}
        if getattr(self, "controlled", False):
            result["course_snapshot"] = {
                "id": rows[0].get("id"),
                "institution_id": rows[0].get("institution_id"),
                "url": rows[0].get("url"),
                "is_active": rows[0].get("is_active"),
                "is_verified": rows[0].get("is_verified"),
                "last_404_at": rows[0].get("last_404_at"),
            }
        if self.approved_lot is not None:
            result["course_is_active"] = rows[0].get("is_active")
            result["course_is_verified"] = rows[0].get("is_verified")
        return result

    def _verify_approved_institution_binding(self):
        if self.approved_lot is None:
            return
        institution_id = str(self.institution.get("id", ""))
        expected = self.approved_lot.institution(institution_id)
        try:
            profile = self._load_site_profile(allow_auto_detect=False)
            preflight = validate_controlled_profile(
                self.institution,
                profile,
                selected_seed_urls=expected["seed_urls"],
            )
        except InvalidControlledRun as exc:
            raise HarvesterRunError(
                "approved FG2 lot institution, profile, or seeds drifted"
            ) from exc
        current_institutions = self.db.select_service_raise(
            "institutions",
            filters=f"id=eq.{quote(institution_id, safe='')}",
            columns="id,slug,website_url",
            limit=2,
        )
        if len(current_institutions) != 1:
            raise HarvesterRunError("approved FG2 lot institution is missing or duplicated")
        current_fingerprint = stable_json_sha256(
            {
                "id": str(current_institutions[0].get("id", "")).lower(),
                "slug": current_institutions[0].get("slug"),
                "website_url": current_institutions[0].get("website_url"),
            }
        )
        self.approved_lot.assert_institution_origin(
            institution_id,
            str(current_institutions[0].get("website_url") or ""),
        )
        if (
            current_fingerprint != expected["institution_sha256"]
            or preflight["profile_sha256"] != expected["profile_sha256"]
            or preflight["seed_sha256"] != expected["seed_sha256"]
            or preflight["seed_urls"] != expected["seed_urls"]
        ):
            raise HarvesterRunError("approved FG2 lot institution, profile, or seeds drifted")

    def _preflight_approved_scope_before_write(
        self,
        normalized_url,
        staging_rows,
        course,
        *,
        revalidate_snapshot=False,
    ):
        if self.approved_lot is None:
            return
        approved_scope = self.approved_lot_scope.get(normalized_url)
        if not approved_scope:
            raise HarvesterRunError("URL is outside the reviewed FG2 lot")
        if not self.approved_lot_scope_verified_for_write or revalidate_snapshot:
            try:
                self._verify_approved_institution_binding()
                verify_approved_lot_scope(
                    self.db,
                    self.approved_lot,
                    institution_ids=[str(self.institution.get("id"))],
                    scope_urls=[normalized_url] if revalidate_snapshot else None,
                )
            except InvalidControlledRun as exc:
                checkpoint = "before refresh write" if revalidate_snapshot else "before the first write"
                raise HarvesterRunError(f"approved FG2 lot state drifted {checkpoint}") from exc
        expected_staging = approved_scope["snapshot"]["staging_rows"]
        identity_fields = tuple(
            field for field in ("effective_url", "canonical_url")
            if expected_staging and field in expected_staging[0]
        )
        actual_staging = [
            {
                "id": str(row.get("id", "")).lower(),
                "institution_id": str(row.get("institution_id", "")).lower(),
                "url": row.get("url"),
                "status": row.get("status"),
                "content_hash": row.get("content_hash"),
                **{field: row.get(field) for field in identity_fields},
            }
            for row in staging_rows
        ]
        actual_staging.sort(key=lambda row: row["id"])
        if actual_staging != expected_staging:
            raise HarvesterRunError("approved FG2 lot staging row drifted before write")
        expected_courses = approved_scope["snapshot"]["course_rows"]
        expected_course_id = expected_courses[0]["id"] if expected_courses else None
        expected_kind = "refresh_existing" if expected_courses else "new_discovery"
        if course.get("course_id") != expected_course_id or course.get("kind") != expected_kind:
            raise HarvesterRunError("approved FG2 lot course identity drifted before write")
        if expected_courses and (
            course.get("course_is_active") != expected_courses[0]["is_active"]
            or course.get("course_is_verified") != expected_courses[0]["is_verified"]
            or course.get("course_url") != expected_courses[0]["url"]
            or course.get("course_last_404_at") != expected_courses[0]["last_404_at"]
        ):
            raise HarvesterRunError("approved FG2 lot course state drifted before write")

    def _record_refresh_blocker(self, row):
        if not self.controlled or not isinstance(row, dict):
            return
        staging_id = row.get("id")
        if not staging_id or staging_id in self._recorded_blocker_ids:
            return
        if len(self._recorded_blocker_ids) >= FG2_LIMITS["max_urls_per_institution"]:
            return
        blocker = {
            "institution_id": self.institution["id"],
            "staging_id": staging_id,
            "url_sha256": url_sha256(row.get("url") or ""),
            "content_sha256": row.get("content_hash"),
            "status": row.get("status"),
            "reason": "historical_staging_state_protected",
        }
        append_manifest_blocker(self.cohort_manifest_path, blocker)
        self._recorded_blocker_ids.add(staging_id)

    def _verify_controlled_refresh_course(self, row, normalized_url):
        snapshot = row.get("course_snapshot")
        course_id = row.get("course_id")
        if not isinstance(snapshot, dict) or not course_id or snapshot.get("id") != course_id:
            raise HarvesterRunError("controlled refresh course snapshot is missing")
        try:
            current = self.db.select_service_raise(
                "courses",
                filters=f"id=eq.{quote(str(course_id), safe='')}",
                columns="id,institution_id,url,is_active,is_verified,last_404_at",
                limit=2,
            )
        except Exception as exc:
            raise HarvesterRunError("failed to revalidate controlled refresh course identity") from exc
        if not isinstance(current, list) or len(current) != 1:
            raise HarvesterRunError("controlled refresh course identity is missing or ambiguous")
        actual = current[0]
        expected_identity = course_identity_url(normalized_url)
        if (
            str(actual.get("id", "")).lower() != str(course_id).lower()
            or str(actual.get("institution_id", "")).lower() != str(self.institution.get("id", "")).lower()
            or course_identity_url(actual.get("url") or "") != expected_identity
            or any(actual.get(field) != snapshot.get(field) for field in (
                "id", "institution_id", "url", "is_active", "is_verified", "last_404_at"
            ))
        ):
            raise HarvesterRunError("controlled refresh course identity or state drifted")

    def _discovered_row_for_url(self, url):
        normalized = normalize_url(url)
        row = self._discovered_rows_by_url.get(normalized)
        if row:
            return row
        rows = self.db.select_pipeline_raise(
            "staging_raw",
            filters=(
                f"institution_id=eq.{quote(str(self.institution['id']), safe='')}"
                f"&url=eq.{quote(normalized, safe='')}"
                "&status=eq.discovered"
            ),
            columns="id,url,status,content_hash",
            limit=2,
        )
        if len(rows) != 1:
            raise HarvesterRunError(f"expected exactly one discovered row for {normalized}, got {len(rows)}")
        self._remember_discovered_row(rows[0])
        return self._discovered_rows_by_url[normalized]

    def _validate_pending_payload(self, row, item):
        reason = staging_payload_invalid_reason(
            item,
            expected_url=row.get("url") or "",
            expected_institution_id=self.institution.get("id") or "",
            expected_status="pending",
        )
        messages = {
            "payload_malformed": "pending payload is malformed",
            "url_mismatch": "pending payload URL does not match discovered row",
            "institution_mismatch": "pending payload institution mismatch",
            "status_mismatch": "pending payload status is not pending",
            "raw_html_empty": "pending payload raw_html is empty",
            "raw_html_not_html": "pending payload raw_html is not HTML",
            "raw_name_empty": "pending payload raw_name is empty",
            "content_hash_invalid": "pending payload content_hash is invalid",
            "content_hash_mismatch": "pending payload content_hash does not match raw_html",
        }
        if reason is not None:
            raise HarvesterPartialError(messages[reason])

    def _verify_resolved_staging_identity(self, row, item):
        """Fail closed when a controlled redirect resolves to another staging row."""
        if not self.controlled:
            return
        requested_url = normalize_url(item.get("url") or "")
        resolved_value = item.get("canonical_url") or item.get("effective_url") or requested_url
        resolved_url = normalize_url(resolved_value or "")
        if not requested_url or not resolved_url:
            raise HarvesterRunError("resolved staging identity is malformed")
        if not getattr(self, "scheduled_cohort", False):
            if course_identity_url(requested_url) == course_identity_url(resolved_url):
                return
            institution_id = str(self.institution.get("id") or "")
            if not institution_id:
                raise HarvesterRunError("resolved staging identity has no institution binding")
            current_id = str(row.get("id") or "").lower()
            alias_filter = course_url_alias_filter([resolved_url])
            seen_ids = set()
            for column in ("url", "effective_url", "canonical_url"):
                field_filter = alias_filter.replace("url=", f"{column}=", 1)
                try:
                    rows = self.db.select_pipeline_raise(
                        "staging_raw",
                        filters=(
                            f"{field_filter}"
                            f"&institution_id=eq.{quote(institution_id, safe='')}"
                        ),
                        columns="id,institution_id,url,status,content_hash",
                        limit=2,
                    )
                except Exception as exc:
                    raise HarvesterRunError(
                        "failed to verify resolved staging identity before promotion"
                    ) from exc
                if not isinstance(rows, list) or len(rows) > 2:
                    raise HarvesterRunError("resolved staging identity lookup is malformed")
                for candidate in rows:
                    if not isinstance(candidate, dict) or not isinstance(candidate.get("id"), str):
                        raise HarvesterRunError("resolved staging identity lookup is malformed")
                    candidate_id = candidate["id"].lower()
                    if candidate_id == current_id or candidate_id in seen_ids:
                        continue
                    raise HarvesterRunError(
                        "resolved staging identity is already bound to another staging row"
                    )
                seen_ids.update(
                    candidate["id"].lower()
                    for candidate in rows
                    if isinstance(candidate, dict) and isinstance(candidate.get("id"), str)
                )
            return

        institution_id = str(self.institution.get("id") or "")
        if not institution_id:
            raise HarvesterRunError("resolved staging identity has no institution binding")
        current_id = str(row.get("id") or "").lower()
        rows = self._scheduled_staging_alias_inventory(
            [requested_url, resolved_url],
            course_aliases=True,
            error_context="resolved",
        )
        if any(
            str(candidate.get("institution_id") or "").lower() != institution_id.lower()
            for candidate in rows
        ):
            raise HarvesterRunError("resolved staging identity has a foreign owner")
        candidate_ids = {str(candidate["id"]).lower() for candidate in rows}
        if current_id not in candidate_ids:
            raise HarvesterRunError("resolved staging identity no longer includes current staging row")
        if len(candidate_ids) > 3:
            raise HarvesterRunError("resolved staging identity is ambiguous")
        resolution = getattr(self, "_scheduled_resolved_staging_aliases", {}).get(
            requested_url
        )
        decision_manifest = getattr(self, "_scheduled_alias_decisions", None)
        decision = (
            decision_manifest.for_identity(institution_id, requested_url)
            if decision_manifest is not None
            else None
        )
        if isinstance(resolution, dict) and resolution.get("basis") == "versioned_owner_decision":
            if (
                not isinstance(resolution, dict)
                or resolution.get("basis") != "versioned_owner_decision"
                or decision is None
                or resolution.get("decision_id") != decision.get("decision_id")
                or resolution.get("decision_sha256") != stable_json_sha256(decision)
                or str(resolution.get("selected_staging_id") or "").lower() != current_id
            ):
                raise HarvesterRunError("resolved staging identity is ambiguous")
            selected = self._resolve_scheduled_staging_alias_decision(
                requested_url,
                rows,
                decision,
                record=False,
                allow_transition=True,
                incoming_content_sha256=item.get("content_hash"),
            )
            if str(selected.get("id") or "").lower() != current_id:
                raise HarvesterRunError("resolved staging identity is ambiguous")
            return
        if len(candidate_ids) > 2:
            raise HarvesterRunError("resolved staging identity is ambiguous")
        if len(candidate_ids) == 2:
            ignored_ids = {
                str(value).lower()
                for value in (resolution or {}).get("ignored_staging_ids", [])
            }
            selected_id = str((resolution or {}).get("selected_staging_id") or "").lower()
            if selected_id != current_id or candidate_ids != {current_id, *ignored_ids}:
                raise HarvesterRunError(
                    "resolved staging identity is already bound to another staging row"
                )
            if resolution.get("inventory_sha256") is not None and stable_json_sha256(rows) != resolution["inventory_sha256"]:
                raise HarvesterRunError("resolved redirect inventory drifted before promotion")

    def _promote_discovered_to_pending(self, row, item):
        self._validate_pending_payload(row, item)
        normalized_url = normalize_url(item.get("url") or "")
        original_status = row.get("original_status") or DISCOVERED_STATUS
        if self.controlled and self.approved_lot is not None and (
            not self.approved_lot_scope_verified_for_write or original_status == "processed"
        ):
            staging_rows = self._select_staging_rows_by_url(normalized_url)
            course = self._course_for_refresh(normalized_url)
            self._preflight_approved_scope_before_write(
                normalized_url,
                staging_rows,
                course,
                revalidate_snapshot=original_status == "processed",
            )
        expected_id = row["id"]
        previous_content_hash = row.get("previous_content_hash")
        if original_status == "processed":
            if not self.controlled or row.get("kind") != "refresh_existing":
                raise HarvesterRunError("processed staging refresh requires a controlled existing-course identity")
            if not re.fullmatch(r"[0-9a-f]{64}", str(previous_content_hash or "")):
                raise HarvesterRunError("processed staging refresh has no valid prior content hash")
            if item.get("content_hash") == previous_content_hash:
                return {
                    "id": expected_id,
                    "url": row["url"],
                    "status": "processed",
                    "institution_id": self.institution["id"],
                    "content_hash": previous_content_hash,
                }
        elif original_status != DISCOVERED_STATUS:
            raise HarvesterRunError("staging row is not eligible for controlled promotion")
        self._verify_resolved_staging_identity(row, item)
        if self.controlled and row.get("kind") == "refresh_existing" and self.approved_lot is None:
            self._verify_controlled_refresh_course(row, normalize_url(item.get("url") or ""))
        expected_staging_url = row.get("expected_staging_url") or row.get("url")
        if not isinstance(expected_staging_url, str) or normalize_url(expected_staging_url) != normalize_url(item.get("url") or ""):
            raise HarvesterRunError("controlled staging URL identity changed before promotion")
        # Redirect observations are transient response evidence consumed by
        # scheduled alias validation and the cohort manifest. They are not a
        # staging_raw column and must never be sent in the PostgREST PATCH.
        patch_payload = dict(item)
        patch_payload.pop("fg2_redirect_observation", None)
        if self.controlled and self.approved_lot is not None:
            approved_scope = self.approved_lot_scope.get(normalize_url(item.get("url") or ""))
            expected_staging = approved_scope["snapshot"]["staging_rows"] if approved_scope else []
            if expected_staging:
                expected_staging_url = expected_staging[0]["url"]
                if (
                    not isinstance(expected_staging_url, str)
                    or normalize_url(expected_staging_url) != normalize_url(item.get("url") or "")
                ):
                    raise HarvesterRunError("approved staging URL identity changed before promotion")
        patch_payload["url"] = expected_staging_url
        receipt = patch_payload.get("fg2_sitemap_pending_receipt")
        filters = (
            f"id=eq.{quote(str(expected_id), safe='')}"
            f"&institution_id=eq.{quote(str(self.institution['id']), safe='')}"
            f"&url=eq.{quote(expected_staging_url, safe='')}"
            f"&status=eq.{original_status}"
        )
        if original_status == "processed":
            filters += f"&content_hash=eq.{quote(previous_content_hash, safe='')}"
            for field, value in row.get("expected_staging_aliases", {}).items():
                filters += f"&{field}=" + ("is.null" if value is None else f"eq.{quote(value, safe='')}")

        def matches_pending_row(candidate):
            return (
                isinstance(candidate, dict)
                and candidate.get("id") == expected_id
                and candidate.get("status") == "pending"
                and candidate.get("institution_id") == self.institution.get("id")
                and candidate.get("url") == patch_payload.get("url")
                and normalize_url(candidate.get("url") or "") == normalize_url(item["url"])
                and candidate.get("content_hash") == item.get("content_hash")
                and (receipt is None or candidate.get("fg2_sitemap_pending_receipt") == receipt)
                and all(candidate.get(field) == patch_payload.get(field)
                        for field in ("effective_url", "canonical_url") if field in patch_payload)
            )

        try:
            promoted = self.db.patch_exact_one_raise(
                "staging_raw", filters, patch_payload, expected_id
            )
        except Exception as patch_error:
            # The server may commit a PATCH before its response is lost. Prove
            # the exact persisted row before allowing it into the run manifest.
            try:
                rows = self.db.select_pipeline_raise(
                    "staging_raw",
                    filters=f"id=eq.{quote(str(expected_id), safe='')}",
                    columns=(
                        "id,url,status,institution_id,content_hash,effective_url,canonical_url"
                        + (",fg2_sitemap_pending_receipt" if receipt is not None else "")
                    ),
                    limit=2,
                )
            except Exception as read_error:
                raise HarvesterRunError(
                    "pending promotion result is ambiguous; exact staging row could not be read"
                ) from read_error
            if (
                not isinstance(rows, list)
                or len(rows) != 1
                or not isinstance(rows[0], dict)
            ):
                raise HarvesterRunError(
                    "pending promotion result is ambiguous; exact staging row is missing or duplicated"
                ) from patch_error
            promoted = rows[0]
            if not matches_pending_row(promoted):
                raise HarvesterRunError(
                    "pending promotion result is ambiguous; persisted row does not match the approved payload"
                ) from patch_error

        if not matches_pending_row(promoted):
            raise HarvesterRunError(
                "pending promotion result does not match the exact pending row and payload"
            )
        if self.controlled and self.approved_lot is not None:
            self.approved_lot_scope_verified_for_write = True
        self._discovered_rows_by_url.pop(normalize_url(item["url"]), None)
        return promoted

    async def _load_existing_urls(self, pipeline_enabled=None):
        inst_id = self.institution.get('id')
        if pipeline_enabled is None:
            pipeline_enabled = self._gate_enabled('pipeline_enabled')
        self._resumable_urls = []
        self._discovered_rows_by_url = {}
        self._staging_rows_by_url = {}
        if self.controlled and self.approved_lot is not None:
            scope = getattr(self, "approved_lot_scope", None)
            if not isinstance(scope, dict) or not scope:
                raise HarvesterRunError("approved FG2 lot scope is empty")
            scope_urls = [
                normalize_url(scoped_url)
                for scoped_url in scope
                if isinstance(scoped_url, str)
            ]
            if (
                len(scope_urls) != len(scope)
                or any(not scoped_url for scoped_url in scope_urls)
                or len(set(scope_urls)) != len(scope_urls)
            ):
                raise HarvesterRunError("approved FG2 lot URL identity is ambiguous")
            existing = set()
            for normalized in sorted(scope_urls):
                rows = self._select_staging_rows_by_url(normalized)
                if len(rows) > 1:
                    raise HarvesterRunError("approved FG2 lot staging identity is ambiguous")
                if not rows:
                    continue
                row = rows[0]
                if not isinstance(row, dict):
                    raise HarvesterRunError("malformed approved FG2 staging identity")
                row_id = row.get("id")
                row_url = row.get("url")
                status = row.get("status")
                if not isinstance(row_id, str) or not row_id:
                    raise HarvesterRunError("malformed approved FG2 staging identity")
                if not isinstance(row_url, str) or normalize_url(row_url) != normalized:
                    raise HarvesterRunError("approved FG2 lot staging URL identity drifted")
                if status not in KNOWN_STAGING_STATUSES:
                    raise HarvesterRunError("unknown approved FG2 staging status")
                existing.add(normalized)
                self._staging_rows_by_url[normalized] = dict(row, url=normalized)
                if status == DISCOVERED_STATUS:
                    self._remember_discovered_row(row)
                elif status == "processed" and self.controlled:
                    course = self._course_for_refresh(normalized)
                    if course.get("kind") == "refresh_existing":
                        existing.discard(normalized)
                    else:
                        self._record_refresh_blocker(row)
            logger.info(
                "Loaded %s staging URLs from the reviewed FG2 lot scope.",
                len(existing),
            )
            self.visited_urls.update(existing)
            return existing
        if self.controlled and getattr(self, "scheduled_cohort", False):
            # The schedule resolves staging identity lazily for each discovered
            # URL. Historical rows outside this selected cohort must not block it.
            logger.info("Scheduled FG2 will resolve staging identity per selected URL.")
            return set()
        statuses = "discovered,pending,processing,processed,discarded,skipped,error"
        try:
            data = self.db.select_all_pipeline(
                "staging_raw",
                filters=(
                    f"institution_id=eq.{quote(str(inst_id), safe='')}"
                    f"&status=in.({statuses})"
                ),
                columns="id,url,status,content_hash",
                order="url.asc,id.asc",
            )
        except Exception as exc:
            raise HarvesterRunError("failed to load existing URLs from DB") from exc
        if not isinstance(data, list):
            raise HarvesterRunError("malformed existing URL payload")

        existing = set()
        for index, row in enumerate(data):
            if not isinstance(row, dict):
                raise HarvesterRunError(f"malformed existing URL row at {index}")
            row_id = row.get('id')
            url = row.get('url')
            status = row.get('status')
            if not isinstance(row_id, str) or not row_id:
                raise HarvesterRunError(f"malformed staging id at {index}")
            if not isinstance(url, str) or not url:
                raise HarvesterRunError(f"malformed staging URL at {index}")
            if status not in KNOWN_STAGING_STATUSES:
                raise HarvesterRunError(f"unknown staging status in URL inventory: {status}")
            normalized = normalize_url(url)
            if normalized in existing:
                raise HarvesterRunError(f"duplicate URL in staging inventory: {normalized}")
            existing.add(normalized)
            self._staging_rows_by_url[normalized] = dict(row, url=normalized)
            if status == DISCOVERED_STATUS:
                self._remember_discovered_row(row)
                if pipeline_enabled and not self.controlled:
                    self._resumable_urls.append(normalized)

        logger.info(
            "Loaded %s known staging URLs (%s resumable discovered, %s protected).",
            len(existing),
            len(self._resumable_urls),
            len(existing) - len(self._resumable_urls),
        )
        self.visited_urls.update(existing)
        return existing

    # ─────────────────────────────────────────────────────────
    # Fase 62B: Discovery Modes
    # ─────────────────────────────────────────────────────────

    async def discover_hardcoded_urls(self):
        discovery_mode = self.profile.get('discovery_mode', '')
        seed_urls = self.profile.get('seed_urls', [])
        if discovery_mode != 'hardcoded_urls' or not seed_urls:
            return None
        inst_id = self.institution.get('id')
        seen = set()
        clean_seeds = []
        for u in seed_urls:
            clean_u = normalize_url(u)
            if clean_u not in seen:
                seen.add(clean_u)
                clean_seeds.append(u)
        logger.info(f"[HARDCODED] Loaded {len(clean_seeds)} seed URLs for {_safe_institution_label(self.institution.get('name'))}")
        existing_urls = await self._load_existing_urls()
        new_urls = []
        for url in clean_seeds:
            if self.check_time_guard():
                break
            if not self._can_discover_more():
                break
            normalized = normalize_url(url)
            if not self._mark_controlled_url_examined(normalized):
                break
            if normalized not in existing_urls and self._is_valid_crawl_url(normalized):
                row = self._queue_discovered_candidate(normalized)
                if row["status"] == DISCOVERED_STATUS:
                    new_urls.append(normalized)
                    self.course_urls.add(normalized)
            elif self.controlled and normalized in existing_urls:
                existing = self._staging_rows_by_url.get(normalized, {})
                if existing.get("status") == DISCOVERED_STATUS:
                    self._save_discovered_url(normalized)
                    new_urls.append(normalized)
                    self.course_urls.add(normalized)
                else:
                    self._record_existing_staging_blocker(normalized)
        logger.info(f"Total Discovery (hardcoded): {len(new_urls)} NEW from {len(clean_seeds)} seeds.")
        return self._limit_urls(new_urls)

    async def discover_paginated_catalog(self, browser=None):
        """Discovery mode: iterate catalog_url_patterns with pagination (replaces PUCP harvester)."""
        catalog_patterns = self.profile.get('catalog_url_patterns', [])
        if not catalog_patterns:
            return None
        if self.controlled:
            catalog_urls = list(self.controlled_source_urls)
            if not catalog_urls:
                self.controlled_stop_reason = "InvalidControlledRun"
                self.controlled_stop_reason_code = "controlled_run_invariant"
                self.controlled_stop_phase = "source_discovery"
                logger.error("Controlled paginated catalog has no preflighted source pages.")
                return []
        else:
            catalog_urls = [
                pattern.replace('{page}', str(page_num))
                for pattern in catalog_patterns
                for page_num in range(1, self.catalog_max_pages + 1)
            ]
        logger.info(
            "📑 [PAGINATED CATALOG] Starting pagination discovery "
            f"({len(catalog_patterns)} patterns, {len(catalog_urls)} bounded source pages)"
        )
        existing_urls = await self._load_existing_urls()
        new_urls = []
        async with AsyncSession() as session:
            for page_num, url in enumerate(catalog_urls, start=1):
                if self.check_time_guard():
                    break
                if not self._can_discover_more():
                    break
                links = []
                if browser and self.site_type in ('spa_js_heavy', 'ecommerce'):
                    page = await self._new_browser_page(browser, request_kind="catalog_source")
                    try:
                        self._discovery_fetch_attempts += 1
                        page_response = await self._navigate_browser_page(
                            page,
                            url,
                            request_kind="catalog_source",
                            wait_until="domcontentloaded",
                            timeout=45000,
                        )
                        if not page_response or page_response.status != 200:
                            status = getattr(page_response, "status", None)
                            raise HarvesterPartialError(f"catalog page returned HTTP {status} for {_safe_url_label(url)}")
                        self._discovery_fetch_successes += 1
                        await asyncio.sleep(2)
                        if self.catalog_link_selector:
                            els = await page.query_selector_all(self.catalog_link_selector)
                            for el in els:
                                href = await el.get_attribute('href')
                                if href:
                                    links.append(urljoin(url, href))
                    except Exception as e:
                        logger.warning(f"Error loading catalog page {_safe_url_label(url)}: {type(e).__name__}")
                    finally:
                        await self._close_browser_page(page)
                else:
                    self._discovery_fetch_attempts += 1
                    try:
                        resp = await self._safe_request(
                            session,
                            url,
                            request_kind="catalog_source",
                        )
                    except (SourceBlocked, OriginDeferred, RunBudgetExceeded):
                        # Preserve already discovered staging rows for a later
                        # run, but stop this institution without downstream work.
                        return []
                    except SitemapBudgetYield:
                        return self._limit_urls(new_urls)
                    if not resp or resp.status_code != 200:
                        continue
                    self._discovery_fetch_successes += 1
                    soup = BeautifulSoup(resp.text, 'html.parser')
                    if self.catalog_link_selector:
                        for a in soup.select(self.catalog_link_selector):
                            href = a.get('href')
                            if href:
                                links.append(urljoin(url, href))
                for link in links:
                    if not self._can_discover_more():
                        break
                    full_url = normalize_url(link)
                    if self._is_valid_crawl_url(full_url):
                        if not self._mark_controlled_url_examined(full_url):
                            break
                        if full_url in self.course_urls:
                            continue
                        if full_url in existing_urls:
                            if self.controlled:
                                existing = self._staging_rows_by_url.get(full_url, {})
                                if existing.get("status") == DISCOVERED_STATUS:
                                    self._save_discovered_url(full_url)
                                    new_urls.append(full_url)
                                    self.course_urls.add(full_url)
                                else:
                                    self._record_existing_staging_blocker(full_url)
                        else:
                            row = self._queue_discovered_candidate(full_url)
                            if row["status"] == DISCOVERED_STATUS:
                                new_urls.append(full_url)
                                self.course_urls.add(full_url)
                logger.debug(f"  Page {page_num}: {len(links)} links found")
        logger.info(f"Total Paginated Catalog: {len(new_urls)} NEW URLs")
        return self._limit_urls(new_urls)

    async def discover_catalog_links(self, browser):
        """Discovery mode: Playwright scroll + link extraction (replaces SmartData/New Horizons).
        Navigates through seed_urls (from profile) and fallback to website_url."""
        if not browser:
            logger.warning("Catalog link extraction requires Playwright browser")
            return None
        logger.info(f"[CATALOG LINKS] Starting scroll discovery for {_safe_institution_label(self.institution.get('name'))}")
        existing_urls = await self._load_existing_urls()
        new_urls = []
        if self.controlled:
            catalog_urls = list(self.controlled_source_urls)
        else:
            seed_urls = self.profile.get('seed_urls', []) if self.profile else []
            catalog_urls = list(seed_urls) if seed_urls else []
            fallback_url = self.institution.get('website_url')
            if fallback_url and fallback_url not in catalog_urls:
                catalog_urls.append(fallback_url)
        page = await self._new_browser_page(browser, request_kind="catalog_source")
        try:
            if self.requires_stealth and STEALTH_AVAILABLE:
                stealth_local = Stealth()
                await stealth_local.apply_stealth_async(page)
            for catalog_url in catalog_urls:
                if self.check_time_guard():
                    break
                if not self._can_discover_more():
                    break
                logger.info(f"  Navigating to catalog page: {_safe_url_label(catalog_url)}")
                self._discovery_fetch_attempts += 1
                page_response = await self._navigate_browser_page(
                    page,
                    catalog_url,
                    request_kind="catalog_source",
                    wait_until="domcontentloaded",
                    timeout=60000,
                )
                if not page_response or page_response.status != 200:
                    status = getattr(page_response, "status", None)
                    raise HarvesterPartialError(f"catalog page returned HTTP {status} for {_safe_url_label(catalog_url)}")
                self._discovery_fetch_successes += 1
                await self._dismiss_popups(page)
                for iteration in range(1, self.catalog_scroll_iterations + 1):
                    if self.check_time_guard():
                        break
                    scroll_y = 400 + iteration * 100
                    await page.evaluate(f'window.scrollBy(0, {scroll_y})')
                    await asyncio.sleep(2)
                    if self.catalog_link_selector:
                        els = await page.query_selector_all(self.catalog_link_selector)
                        for el in els:
                            if not self._can_discover_more():
                                break
                            href = await el.get_attribute('href')
                            if href:
                                full_url = normalize_url(urljoin(catalog_url, href))
                                if self._is_valid_crawl_url(full_url) and full_url not in existing_urls:
                                    row = self._queue_discovered_candidate(full_url)
                                    if row["status"] == DISCOVERED_STATUS:
                                        new_urls.append(full_url)
                                        self.course_urls.add(full_url)
                    if iteration % 5 == 0:
                        logger.info(f"  Scroll {iteration}/{self.catalog_scroll_iterations}: {len(new_urls)} new URLs so far")
                    has_footer = await page.evaluate('() => document.querySelector("footer") !== null && window.scrollY + window.innerHeight >= document.body.scrollHeight')
                    if has_footer:
                        logger.info("  Reached page bottom, stopping scroll")
                        break
        except Exception as e:
            logger.warning(f"Error during catalog scroll discovery: {_safe_error_label(e)}")
        finally:
            await self._close_browser_page(page)
        logger.info(f"Total Catalog Links: {len(new_urls)} NEW URLs")
        return self._limit_urls(new_urls)

    # ─────────────────────────────────────────────────────────
    # Fase 62A: Discovery routing
    # ─────────────────────────────────────────────────────────

    @staticmethod
    def _is_sitemap_seed_url(url):
        filename = urlsplit(str(url or "")).path.rsplit("/", 1)[-1].lower()
        return filename.endswith((".xml", ".xml.gz")) or filename.startswith("sitemap")

    @staticmethod
    def _is_compressed_sitemap_url(url):
        return urlsplit(str(url or "")).path.lower().endswith(".xml.gz")

    async def discover_courses(self, browser=None):
        start_url = self.institution.get('website_url')
        if not start_url: return []
        discovery_mode = self.profile.get('discovery_mode', '')
        if (
            self.controlled
            and getattr(self, "scheduled_cohort", False)
            and discovery_mode == "sitemap_bfs"
            and self._gate_enabled("pipeline_enabled")
        ):
            self._preflight_sitemap_continuation_schema()
        existing_urls = await self._load_existing_urls()

        if (
            self.controlled
            and self.approved_lot is not None
            and not getattr(self, "scheduled_cohort", False)
            and discovery_mode != "sitemap_bfs"
        ):
            # A reviewed lot materializes exact course-detail URLs. Profile
            # seeds bind the discovery configuration, but catalog/sitemap
            # seeds are sources and must never be treated as course rows here.
            # This also keeps processed refresh URLs in the controlled cohort.
            selected_urls = []
            for normalized in self.approved_lot_scope:
                rejection = profile_url_policy_rejection(
                    normalized,
                    str(self.institution.get("website_url") or ""),
                    self.profile,
                    approved_lot_scope=self.approved_lot_scope,
                    role="course_detail",
                    regex_module=safe_regex,
                )
                if rejection:
                    raise HarvesterRunError(
                        "approved FG2 lot contains a URL that is not an eligible course detail"
                    )
                if self.check_time_guard() or not self._can_discover_more():
                    break
                if not self._mark_controlled_url_examined(normalized):
                    break
                if normalized in existing_urls:
                    existing = self._staging_rows_by_url.get(normalized, {})
                    if existing.get("status") == DISCOVERED_STATUS:
                        row = self._save_discovered_url(normalized)
                    else:
                        self._record_existing_staging_blocker(normalized)
                        continue
                else:
                    row = self._queue_discovered_candidate(normalized)
                if row.get("status") == DISCOVERED_STATUS:
                    self.course_urls.add(normalized)
                    selected_urls.append(normalized)
            return self._limit_urls(selected_urls)

        if self.controlled and discovery_mode == "sitemap_bfs":
            if self.approved_lot is not None and not getattr(self, "scheduled_cohort", False):
                # Manual lot seeds may be course pages or actual sitemap files.
                # Never send an HTML page to the XML parser; keep both paths
                # inside the exact reviewed seed set.
                sitemap_links = []
                if any(self._is_sitemap_seed_url(seed) for seed in self.controlled_seed_urls):
                    async with AsyncSession() as session:
                        for seed in self.controlled_seed_urls:
                            if (
                                self.check_time_guard()
                                or not self._can_discover_more()
                            ):
                                break
                            if self._is_sitemap_seed_url(seed):
                                if getattr(self, "sitemap_budget_reached", False):
                                    continue
                                sitemap_links.extend(await self._fetch_sitemap(session, seed))
                            else:
                                sitemap_links.append(seed)
                else:
                    sitemap_links = list(self.controlled_seed_urls)

                approved_detail_urls = []
                for normalized in self.approved_lot_scope:
                    if self._is_sitemap_seed_url(normalized):
                        continue
                    rejection = profile_url_policy_rejection(
                        normalized,
                        str(self.institution.get("website_url") or ""),
                        self.profile,
                        approved_lot_scope=self.approved_lot_scope,
                        role="course_detail",
                        regex_module=safe_regex,
                    )
                    if rejection:
                        raise HarvesterRunError(
                            "approved FG2 lot contains a URL that is not an eligible course detail"
                        )
                    approved_detail_urls.append(normalized)
                sitemap_links.extend(
                    url for url in approved_detail_urls if url not in sitemap_links
                )
            else:
                sitemap_links = []
                async with AsyncSession() as session:
                    for sitemap_seed in self.controlled_seed_urls:
                        if (
                            self.check_time_guard()
                            or self.controlled_stop_reason
                            or not self._can_discover_more()
                            or getattr(self, "sitemap_budget_reached", False)
                        ):
                            break
                        sitemap_links.extend(await self._fetch_sitemap(session, sitemap_seed))
            stop_reason = getattr(self, "controlled_stop_reason", None)
            if stop_reason and (
                not getattr(self, "scheduled_cohort", False)
                or stop_reason != "RunBudgetExceeded"
            ):
                # A blocked/deferred source ends this institution before any
                # partial links are queued. Scheduled mode preserves links
                # already read before its run budget is exhausted.
                return []
            if getattr(self, "scheduled_cohort", False):
                sitemap_links = self._scheduled_sitemap_transport_candidates(sitemap_links)
            if (
                getattr(self, "scheduled_cohort", False)
                and getattr(self, "_controlled_manifest", None) is not None
                and self._gate_enabled("pipeline_enabled")
                and not stop_reason
                and not getattr(self, "sitemap_budget_reached", False)
                and self._discovery_fetch_successes
            ):
                candidates = list(sitemap_links)
                sitemap_links = self._prepare_sitemap_window(candidates)
            selected_urls = []
            for link in sitemap_links:
                if self.check_time_guard() or not self._can_discover_more():
                    break
                if not self._is_valid_crawl_url(link):
                    continue
                normalized = normalize_url(link)
                # Existing sitemap URLs use the same ownership, alias and CAS
                # refresh contract as hardcoded/catalog discovery. Protected
                # rows still return their original status from this helper.
                was_already_counted = (
                    normalized in self.course_urls
                    or normalized in self._controlled_examined_urls
                )
                if not self._mark_controlled_url_examined(normalized):
                    break
                row = self._queue_discovered_candidate(normalized)
                if row["status"] == DISCOVERED_STATUS:
                    self.course_urls.add(normalized)
                    selected_urls.append(
                        self._sitemap_transport_by_identity.get(normalized, link)
                        if getattr(self, "scheduled_cohort", False)
                        else normalized
                    )
                elif self.controlled and not was_already_counted:
                    # Protected or ambiguous staging identities do not trigger
                    # a course-detail request. Keep their blocker/alias evidence,
                    # but return the reservation so later eligible sitemap URLs
                    # can still use this window's bounded transport budget.
                    self._controlled_examined_urls.discard(normalized)
            chosen_urls = selected_urls if hasattr(self, "_sitemap_window_plan") else self.course_urls
            if getattr(self, "scheduled_cohort", False) and hasattr(self, "_sitemap_window_plan"):
                # The window plan binds the exact publisher spelling used for
                # transport. Staging and CAS continue to use normalized identity.
                return self._limit_urls(chosen_urls)
            return self._limit_urls(self._merge_resumable_urls(chosen_urls))

        if discovery_mode == 'hardcoded_urls':
            hardcoded_result = await self.discover_hardcoded_urls()
            if hardcoded_result is not None:
                return self._limit_urls(self._merge_resumable_urls(hardcoded_result))
        elif discovery_mode == 'paginated_catalog':
            cat_result = await self.discover_paginated_catalog(browser)
            if cat_result is not None:
                if self.controlled_stop_reason:
                    return []
                return self._limit_urls(self._merge_resumable_urls(cat_result))
        elif discovery_mode == 'catalog_link_extraction':
            cat_result = await self.discover_catalog_links(browser)
            if cat_result is not None:
                if self.controlled_stop_reason:
                    return []
                return self._limit_urls(self._merge_resumable_urls(cat_result))

        # sitemap_bfs (default)
        logger.info(f"Starting sitemap/BFS discovery for {_safe_institution_label(self.institution.get('name'))}")
        sitemap_url = urljoin(start_url, '/sitemap.xml')
        async with AsyncSession() as session:
            sitemap_links = await self._fetch_sitemap(session, sitemap_url)
        for link in sitemap_links:
            if self.check_time_guard(): break
            if not self._can_discover_more(): break
            if self._is_valid_crawl_url(link):
                normalized = normalize_url(link)
                if normalized in existing_urls:
                    existing = self._staging_rows_by_url.get(normalized, {})
                    if self.controlled and existing.get("status") == DISCOVERED_STATUS:
                        self._save_discovered_url(normalized)
                        self.course_urls.add(normalized)
                    else:
                        self._record_existing_staging_blocker(normalized)
                elif normalized not in self.course_urls:
                    row = self._queue_discovered_candidate(normalized)
                    if row["status"] == DISCOVERED_STATUS:
                        self.course_urls.add(normalized)
        if self.controlled:
            # Controlled mode never expands into an unbounded breadth-first crawl.
            pass
        elif len(self.course_urls) > 50:
            logger.info(f"🚀 [FAST PATH] Found {len(self.course_urls)} courses via Sitemap. Skipping slow BFS crawl.")
        elif not self.circuit_open:
            await self._bfs_crawl(start_url, existing_urls)
        selected_urls = list(self.course_urls) if self.controlled else [url for url in list(self.course_urls) if url not in existing_urls]
        final_urls = self._limit_urls(self._merge_resumable_urls(selected_urls))
        logger.info(f"Total Discovery: {len(final_urls)} NEW potential courses.")
        return final_urls

    # ─────────────────────────────────────────────────────────
    # Fase 62A+62D: Extraction with site_type routing and anti-bot
    # ─────────────────────────────────────────────────────────

    async def scrape_course_detail(self, session, page, url):
        """Playwright-based extraction for spa_js_heavy and ecommerce sites."""
        if self.circuit_open:
            raise HarvesterPartialError(f"circuit is open before scraping {_safe_url_label(url)}")
        logger.info(f"Scraping {_safe_url_label(url)}")
        try:
            response = await self._safe_request(session, url)
            if not response:
                raise HarvesterPartialError(f"request failed for {_safe_url_label(url)}")
            if response.status_code != 200:
                raise HarvesterPartialError(f"invalid HTTP status {response.status_code} for {_safe_url_label(url)}")
            if not self._is_html_response(response):
                raise HarvesterPartialError(f"non-HTML content for {_safe_url_label(url)}")
            eff_url = normalize_url(response.url)
            can_url = self._extract_canonical(response.text)
            if eff_url and not self._is_valid_crawl_url(eff_url):
                raise HarvesterPartialError(f"redirected to excluded URL: {_safe_url_label(eff_url)}")
            if can_url and not self._is_valid_crawl_url(can_url):
                raise HarvesterPartialError(f"canonical URL is excluded: {_safe_url_label(can_url)}")
            discovered_row = self._discovered_row_for_url(url)
            has_changed, _ = await self._check_if_changed(
                url,
                response.text[:200000],
                eff_url,
                can_url,
                force_changed=discovered_row["status"] == DISCOVERED_STATUS,
            )
            if not has_changed:
                logger.info(f"Skipping {_safe_url_label(url)} - No changes.")
                return None

            # Fase 62D: Anti-bot — Playwright page setup
            await self._navigate_browser_page(
                page,
                response.url,
                request_kind="detail",
                prefetched_response=response,
                wait_until="domcontentloaded",
                timeout=45000,
            )
            if self._browser_blocked_required_count:
                raise HarvesterPartialError("required browser resource was blocked by the FG2 request policy")
            await self._dismiss_popups(page)
            if self.requires_cf_bypass:
                await self._check_cloudflare_challenge(page)
            # Fase 62D: Profile-driven wait instead of hardcoded
            wait_sec = self.detail_wait_ms / 1000
            await asyncio.sleep(random.uniform(wait_sec * 0.5, wait_sec * 1.5))

            raw_html = (await page.content())[:200000]
            if not raw_html.strip():
                raise HarvesterPartialError(f"empty rendered HTML for {_safe_url_label(url)}")
            content_hash = self._generate_hash(raw_html)
            json_ld = await self._extract_json_ld(page)
            og_tags = await self._extract_og_tags(page)
            title = await self._extract_title(page, og_tags, json_ld)
            if not str(title or '').strip():
                raise HarvesterPartialError(f"empty raw_name for {_safe_url_label(url)}")
            description = await self._extract_description(page, og_tags, json_ld)

            # Fase 62C: Section keywords extraction from rendered HTML
            sections = self._extract_sections(raw_html)

            redirect_observation = _redirect_observation_for_response(
                response,
                requested_url=url,
                canonical_url=can_url or eff_url,
            )

            # Fase 94: WooCommerce structured data extraction
            woocommerce_price = None
            woocommerce_start_date = None
            woocommerce_category = None
            # Extract price from Product JSON-LD (now a dict of blocks with 'product' key)
            product_ld = json_ld.get('product', {}) if isinstance(json_ld, dict) else {}
            if product_ld:
                offers = product_ld.get('offers')
                if isinstance(offers, list) and len(offers) > 0:
                    offer = offers[0]
                    if isinstance(offer, dict):
                        ps = offer.get('priceSpecification')
                        if isinstance(ps, list) and len(ps) > 0 and isinstance(ps[0], dict):
                            woocommerce_price = ps[0].get('price')
                if not woocommerce_price:
                    woocommerce_price = product_ld.get('price')
            # Extract start_date from data-fecha-inicio attribute via Playwright
            try:
                woocommerce_start_date = await page.evaluate('() => document.querySelector("[data-fecha-inicio]")?.getAttribute("data-fecha-inicio") || null')
            except Exception:
                pass
            # Extract category: from raw_html (breadcrumb), second choice from URL
            # Check raw_html for WooCommerce product category
            cat_match = re.search(r'categoria-produto[^"]*[/]([^/]+)', raw_html[:10000])
            if cat_match:
                woocommerce_category = cat_match.group(1).rstrip('/')
            if not woocommerce_category:
                for seg in url.split('/'):
                    if seg in ('cursos', 'diplomas', 'especializaciones', 'certificaciones'):
                        woocommerce_category = seg
                        break

            return {
                "raw_name": title,
                "url": url,
                "effective_url": eff_url,
                "canonical_url": can_url,
                "raw_description": description,
                "raw_json_ld": json_ld,
                "raw_og_tags": og_tags,
                "raw_html": raw_html,
                "content_hash": content_hash,
                "fg2_redirect_observation": redirect_observation,
                "institution_id": self.institution['id'],
                "status": "pending",
                "metadata": json.dumps(_mark_canary_metadata({
                    "extracted_sections": sections,
                    "field_defaults": self.field_defaults,
                    "woocommerce_price": woocommerce_price,
                    "woocommerce_start_date": woocommerce_start_date,
                    "woocommerce_category": woocommerce_category,
                })),
            }
        except DatabaseAPIError:
            raise
        except HarvesterRunError:
            raise
        except Exception as e:
            raise HarvesterPartialError(f"parser/browser error scraping {_safe_url_label(url)}: {_safe_error_label(e)}") from e

    async def _scrape_http(self, session, url):
        """Fase 62A: HTTP-only extraction for traditional_ssr sites (faster, no Playwright overhead)."""
        if self.circuit_open:
            raise HarvesterPartialError(f"circuit is open before scraping {_safe_url_label(url)}")
        logger.info(f"Scraping (HTTP) {_safe_url_label(url)}")
        try:
            response = await self._safe_request(session, url)
            if not response:
                raise HarvesterPartialError(f"request failed for {_safe_url_label(url)}")
            if response.status_code != 200:
                raise HarvesterPartialError(f"invalid HTTP status {response.status_code} for {_safe_url_label(url)}")
            if not self._is_html_response(response):
                raise HarvesterPartialError(f"non-HTML content for {_safe_url_label(url)}")
            eff_url = normalize_url(response.url)
            can_url = self._extract_canonical(response.text)
            if eff_url and not self._is_valid_crawl_url(eff_url):
                raise HarvesterPartialError(f"redirected to excluded URL: {_safe_url_label(eff_url)}")
            if can_url and not self._is_valid_crawl_url(can_url):
                raise HarvesterPartialError(f"canonical URL is excluded: {_safe_url_label(can_url)}")
            # The request transport enforces the response byte ceiling before
            # materializing this body. Do not truncate by characters here:
            # it drops trailing evidence and makes the stored digest represent
            # only a prefix of the fetched response.
            raw_html = response.text
            if not raw_html.strip():
                raise HarvesterPartialError(f"empty HTML payload for {_safe_url_label(url)}")
            discovered_row = self._discovered_rows_by_url.get(normalize_url(url))
            has_changed, _ = await self._check_if_changed(
                url,
                raw_html,
                eff_url,
                can_url,
                force_changed=(
                    self.controlled
                    and self.approved_lot is not None
                    and discovered_row is None
                ) or bool(
                    discovered_row
                    and discovered_row.get("status") == DISCOVERED_STATUS
                ),
            )
            if not has_changed:
                logger.info(f"Skipping {_safe_url_label(url)} - No changes.")
                return None

            html = raw_html
            soup = BeautifulSoup(html, 'html.parser')

            # Extract JSON-LD
            json_ld = {}
            for script in soup.select('script[type="application/ld+json"]'):
                try:
                    json_ld = json.loads(script.string)
                    break
                except Exception:
                    continue

            # Extract OG tags
            og_tags = {}
            for meta in soup.select('meta[property^="og:"]'):
                og_tags[meta.get('property')] = meta.get('content')

            # Extract title
            title = og_tags.get('og:title') or (json_ld.get('name') if isinstance(json_ld, dict) else None) or ''
            if not title:
                title_tag = soup.find('title')
                if title_tag:
                    title = title_tag.string or ''
            title = title.strip()
            if not title:
                raise HarvesterPartialError(f"empty raw_name for {_safe_url_label(url)}")

            # Extract description
            desc = og_tags.get('og:description') or (json_ld.get('description') if isinstance(json_ld, dict) else None) or ''
            if not desc:
                meta_desc = soup.find('meta', attrs={'name': 'description'})
                if meta_desc:
                    desc = meta_desc.get('content', '')

            # Fase 62C: Section keywords extraction
            sections = self._extract_sections(html)
            redirect_observation = _redirect_observation_for_response(
                response,
                requested_url=url,
                canonical_url=can_url or eff_url,
            )

            return {
                "raw_name": title,
                "url": url,
                "effective_url": eff_url,
                "canonical_url": can_url,
                "raw_description": desc,
                "raw_json_ld": json_ld,
                "raw_og_tags": og_tags,
                "raw_html": raw_html,
                "content_hash": self._generate_hash(raw_html),
                "fg2_redirect_observation": redirect_observation,
                "institution_id": self.institution['id'],
                "status": "pending",
                "metadata": json.dumps(_mark_canary_metadata({"extracted_sections": sections, "field_defaults": self.field_defaults})),
            }
        except DatabaseAPIError:
            raise
        except HarvesterRunError:
            raise
        except Exception as e:
            raise HarvesterPartialError(f"parser error scraping {_safe_url_label(url)}: {_safe_error_label(e)}") from e

    # ─────────────────────────────────────────────────────────
    # Fase 62C: Section keywords extraction from headings
    # ─────────────────────────────────────────────────────────

    def _extract_sections(self, html: str) -> dict:
        """Scan H2/H3/H4 headings and map to profile section_keywords.

        Handles Bricks/Elementor nested structures: if no direct sibling content
        is found, falls back to searching for the next content block in the
        document after the heading.
        """
        if not self.section_keywords or not html:
            return {}
        soup = BeautifulSoup(html, 'html.parser')
        result = {}
        for heading in soup.find_all(['h2', 'h3', 'h4']):
            text = heading.get_text(strip=True)
            if not text:
                continue
            text_lower = text.lower()
            for keyword, field_name in self.section_keywords.items():
                if keyword.lower() in text_lower:
                    next_el = heading.find_next_sibling()
                    content_parts = []
                    while next_el and next_el.name not in ('h2', 'h3', 'h4'):
                        if next_el.name in ('p', 'ul', 'ol', 'div'):
                            content_parts.append(next_el.get_text(strip=True))
                        next_el = next_el.find_next_sibling()
                    # Fallback: if no sibling content, try parent container
                    if not content_parts:
                        parent = heading.find_parent(['div', 'section', 'article'])
                        if parent:
                            for sibling in parent.find_next_siblings():
                                txt = sibling.get_text(strip=True)
                                if txt and len(txt) > 20:
                                    content_parts.append(txt)
                                if content_parts:
                                    break
                    if not content_parts:
                        content_parts.append(heading.get_text(strip=True))
                    result[field_name] = ' '.join(content_parts)[:1000]
        return result

    # ─────────────────────────────────────────────────────────
    # Fase 62D: Anti-bot helpers
    # ─────────────────────────────────────────────────────────

    @staticmethod
    def _browser_response_headers(response):
        headers = getattr(response, "headers", {}) or {}
        allowed = {
            "content-type",
            "cache-control",
            "etag",
            "last-modified",
            "access-control-allow-origin",
            "access-control-allow-methods",
            "access-control-allow-headers",
            "access-control-max-age",
        }
        return {
            str(key).lower(): str(value)
            for key, value in headers.items()
            if str(key).lower() in allowed
        }

    async def _new_browser_page(self, browser, *, request_kind="detail"):
        """Create a page whose every network request crosses the FG2 budget."""
        context = await browser.new_context(
            user_agent=get_random_user_agent(),
            service_workers="block",
        )
        try:
            route_web_socket = getattr(context, "route_web_socket", None)
            if not callable(route_web_socket):
                raise HarvesterRunError("FG2 browser WebSocket guard is unavailable")

            async def block_websocket(websocket_route):
                self._browser_blocked_resource_count += 1
                self._browser_blocked_required_count += 1
                self.controlled_stop_reason = "BrowserWebSocketBlocked"
                self.controlled_stop_reason_code = "browser_transport_guard"
                self.controlled_stop_phase = "course_detail"
                self.circuit_open = True
                try:
                    await websocket_route.close(
                        code=1008,
                        reason="FG2 browser transport disabled",
                    )
                    logger.warning("FG2 browser WebSocket blocked by transport policy.")
                except Exception:
                    self.controlled_stop_reason = "BrowserTransportGuardFailed"
                    self.controlled_stop_reason_code = "browser_transport_guard"
                    self.controlled_stop_phase = "course_detail"
                    logger.error("FG2 browser WebSocket guard failed closed.")

            # HTTP routing does not mediate WebSocket. Install this before any
            # page exists so browser-created connections cannot bypass the
            # pinned HTTP client, request budget, or per-origin policy.
            await route_web_socket("**/*", block_websocket)
            await context.add_init_script(
                """(() => {
                    for (const name of [
                        "RTCPeerConnection",
                        "webkitRTCPeerConnection",
                        "WebTransport",
                    ]) {
                        const descriptor = Object.getOwnPropertyDescriptor(globalThis, name);
                        if (descriptor && descriptor.configurable === false && globalThis[name] !== undefined) {
                            throw new Error("unmediated browser transport cannot be disabled");
                        }
                        Object.defineProperty(globalThis, name, {
                            value: undefined,
                            configurable: false,
                            writable: false,
                        });
                    }
                    Object.defineProperty(globalThis, "__studiamatch_transport_guard__", {
                        value: true,
                        configurable: false,
                        writable: false,
                    });
                })();"""
            )
            page = await context.new_page()
            await page.goto("about:blank", wait_until="load", timeout=5000)
            transport_guard_ready = await page.evaluate(
                """() => window.__studiamatch_transport_guard__ === true
                    && window.RTCPeerConnection === undefined
                    && window.webkitRTCPeerConnection === undefined
                    && window.WebTransport === undefined"""
            )
            if not transport_guard_ready:
                raise HarvesterRunError("FG2 browser transport guard failed closed")

            page._fg2_navigation_kind = request_kind
            page._fg2_prefetched = {}
            await context.route(
                "**/*", lambda route: self._route_browser_request(page, route)
            )
            return page
        except Exception:
            await context.close()
            raise

    async def _close_browser_page(self, page):
        context = getattr(page, "context", None)
        if callable(context):
            context = context()
        if context is not None:
            await context.close()
        else:
            await page.close()

    async def _route_browser_request(self, page, route):
        request = route.request
        resource_type = str(getattr(request, "resource_type", "other") or "other").lower()
        try:
            request_page = request.frame.page
            if request_page != page:
                self._browser_blocked_resource_count += 1
                self._browser_blocked_required_count += 1
                await route.abort()
                return
            is_main_document = bool(
                request.is_navigation_request()
                and request.frame == page.main_frame
            )
        except Exception:
            is_main_document = False

        if is_main_document:
            kind = getattr(page, "_fg2_navigation_kind", self._browser_navigation_kind)
        else:
            kind = "subresource"
        if str(getattr(request, "method", "GET")).upper() != "GET":
            self._browser_blocked_resource_count += 1
            if resource_type in {"document", "script", "xhr", "fetch"}:
                self._browser_blocked_required_count += 1
            await route.abort()
            return

        url = str(getattr(request, "url", "") or "")
        try:
            validate_public_url_shape(url)
            if kind == "detail":
                rejection = profile_url_policy_rejection(
                    url,
                    str(self.institution.get("website_url") or ""),
                    self.profile,
                    approved_lot_scope=self.approved_lot_scope,
                    role="course_detail",
                    regex_module=safe_regex,
                )
                if rejection:
                    raise InvalidControlledRun("browser course URL rejected by shared policy")

            if kind == "subresource":
                response = await self._safe_request(
                    None,
                    url,
                    request_kind="subresource",
                )
            else:
                prefetched = getattr(page, "_fg2_prefetched", {})
                cache_key = normalize_url(url)
                response = prefetched.pop(cache_key, None)
                if response is None:
                    response = await self._safe_request(
                        None,
                        url,
                        request_kind=kind,
                    )
            if response is None:
                raise OriginDeferred(
                    "browser request was not completed through FG2 transport",
                    reason_code="browser_transport_guard",
                )

            body = getattr(response, "content", b"") or b""
            if not isinstance(body, bytes) or len(body) > CONTROLLED_RESPONSE_BODY_LIMIT_BYTES:
                raise ResponseBodyTooLarge("browser response exceeded the FG2 body limit")
            await route.fulfill(
                status=int(getattr(response, "status_code", 502) or 502),
                headers=self._browser_response_headers(response),
                body=body,
            )
        except (SourceBlocked, OriginDeferred, RunBudgetExceeded) as exc:
            self._set_controlled_stop(exc, request_kind=kind)
            if resource_type in {"document", "script", "xhr", "fetch"}:
                self._browser_blocked_required_count += 1
            self._browser_blocked_resource_count += 1
            logger.warning("FG2 browser request stopped: %s", type(exc).__name__)
            await route.abort()
        except Exception as exc:
            if resource_type in {"document", "script", "xhr", "fetch"}:
                self._browser_blocked_required_count += 1
            self._browser_blocked_resource_count += 1
            logger.warning("FG2 browser request rejected: %s", type(exc).__name__)
            await route.abort()

    async def _navigate_browser_page(
        self,
        page,
        url,
        *,
        request_kind="detail",
        prefetched_response=None,
        **kwargs,
    ):
        """Navigate only through the route handler and per-institution budget."""
        validate_public_url_shape(url)
        if self.controlled and getattr(self, "request_budget", None) is None:
            raise HarvesterRunError(
                "controlled browser navigation is outside the request budget"
            )
        page._fg2_navigation_kind = request_kind
        self._browser_blocked_required_count = 0
        if prefetched_response is not None:
            final_url = getattr(prefetched_response, "url", None)
            if final_url:
                page._fg2_prefetched[normalize_url(final_url)] = prefetched_response
        return await page.goto(url, **kwargs)

    async def _warmup_browser(self, browser):
        """Warm up the browser with a homepage visit + mouse simulation for Cloudflare."""
        if not self.warmup_url:
            return
        logger.info(f"Warming up browser at {_safe_url_label(self.warmup_url)}")
        page = await self._new_browser_page(browser, request_kind="catalog_source")
        try:
            await self._navigate_browser_page(
                page, self.warmup_url, wait_until="domcontentloaded", timeout=60000
            )
            await page.mouse.move(random.randint(100, 500), random.randint(100, 500))
            await asyncio.sleep(2)
        except Exception as e:
            logger.warning(f"Warm-up page failed: {_safe_error_label(e)}")
        finally:
            await self._close_browser_page(page)

    async def _check_cloudflare_challenge(self, page):
        """Detect and wait for Cloudflare challenge to pass."""
        for attempt in range(12):
            title = await page.title()
            if "just a moment" not in title.lower():
                return True
            logger.info(f"Cloudflare challenge detected, waiting... (attempt {attempt + 1}/12)")
            await asyncio.sleep(10)
        logger.warning("Cloudflare challenge did not pass after 12 attempts (2 min)")
        return False

    async def _dismiss_popups(self, page):
        """Auto-dismiss popups using profile-driven selectors."""
        for selector in self.popup_selectors:
            try:
                if await page.is_visible(selector, timeout=2000):
                    await page.click(selector)
                    await asyncio.sleep(0.5)
                    logger.debug(f"Dismissed popup via selector: {selector}")
            except Exception:
                pass

    # ─────────────────────────────────────────────────────────
    # Extraction helpers
    # ─────────────────────────────────────────────────────────

    async def _extract_json_ld(self, page):
        scripts = await page.query_selector_all('script[type="application/ld+json"]')
        all_json = []
        for script in scripts:
            try:
                content = await script.inner_text()
                all_json.append(json.loads(content))
            except Exception:
                continue
        # Return dict with all blocks: 'product' (WooCommerce) and 'first' (Yoast fallback)
        result = {}
        for item in all_json:
            if isinstance(item, dict):
                if item.get('@type') == 'Product' or 'offers' in item:
                    result['product'] = item
                elif '@graph' in item:
                    result['seo'] = item
                    for node in item['@graph']:
                        if isinstance(node, dict) and node.get('@type') == 'Product':
                            result['product'] = node
                else:
                    result['first'] = item
        return result  # Returns dict with 'product' and/or 'seo' and/or 'first'

    async def _extract_og_tags(self, page):
        return await page.evaluate('''() => {
            const tags = {};
            document.querySelectorAll('meta[property^="og:"]').forEach(m => {
                tags[m.getAttribute('property')] = m.content;
            });
            return tags;
        }''')

    async def _extract_title(self, page, og, ld):
        # ld is a dict of blocks: {'product': ..., 'seo': ..., 'first': ...}
        ld_block = None
        if isinstance(ld, dict):
            ld_block = ld.get('seo') or ld.get('first') or ld.get('product')
        title = og.get('og:title') or (ld_block.get('name') if isinstance(ld_block, dict) else None)
        if not title:
            title = await page.title()
        return title

    async def _extract_description(self, page, og, ld):
        ld_block = None
        if isinstance(ld, dict):
            ld_block = ld.get('seo') or ld.get('first')
        desc = og.get('og:description') or (ld_block.get('description') if isinstance(ld_block, dict) else None)
        if not desc:
            desc = await page.evaluate('() => document.querySelector("meta[name=\'description\']")?.content || ""')
        return desc

    def _queue_discovered_candidate(self, url):
        normalized = normalize_url(url)
        if self.controlled and self.approved_lot is not None:
            if normalized not in (self.approved_lot_scope or {}):
                raise HarvesterRunError("discovered URL is outside the reviewed FG2 lot")
            if normalized not in self._staging_rows_by_url:
                # Do not persist a new candidate until its bounded detail body
                # has completed and passed HTML parsing.
                return {
                    "id": None,
                    "url": normalized,
                    "status": DISCOVERED_STATUS,
                    "kind": "new_discovery",
                    "course_id": None,
                }
        try:
            return self._save_discovered_url(normalized)
        except ScheduledStagingIdentityAmbiguous:
            if not (self.controlled and getattr(self, "scheduled_cohort", False)):
                raise
            return {
                "id": None,
                "url": normalized,
                "status": "identity_blocked",
                "kind": "blocked_identity",
                "course_id": None,
            }

    def _save_discovered_url(self, url):
        normalized = normalize_url(url)
        if self.controlled and self.approved_lot is not None:
            if normalized not in self.approved_lot_scope:
                raise HarvesterRunError("discovered URL is outside the reviewed FG2 lot")
        staging_rows = self._select_staging_rows_by_url(normalized)
        if self.controlled:
            for row in staging_rows:
                owner = row.get("institution_id")
                status = row.get("status")
                if owner != self.institution.get("id"):
                    raise HarvesterRunError(f"cross-institution URL collision for {normalized}")
                if status in PROTECTED_STAGING_STATUSES and status != "processed":
                    if not self._recover_sitemap_pending(row, normalized):
                        self._record_refresh_blocker(row)
                    return {"id": row["id"], "url": normalized, "status": status}
        course = (
            self._course_for_refresh(
                normalized,
                allow_transition=bool(getattr(self, "scheduled_cohort", False)),
                read_only_checkpoint=bool(getattr(self, "scheduled_cohort", False)),
            )
            if self.controlled else {}
        )
        if self.controlled and getattr(self, "scheduled_cohort", False):
            resolution = getattr(self, "_scheduled_resolved_staging_aliases", {}).get(normalized)
            if (
                isinstance(resolution, dict)
                and resolution.get("basis") == "versioned_owner_decision"
                and (
                    course.get("kind") != "refresh_existing"
                    or str(course.get("course_id") or "").lower()
                    != str(resolution.get("course_id") or "").lower()
                )
            ):
                raise HarvesterRunError("scheduled alias course lineage changed before discovery")
        if self.controlled and self.approved_lot is not None:
            self._preflight_approved_scope_before_write(normalized, staging_rows, course)
        for row in staging_rows:
            owner = row.get("institution_id")
            status = row.get("status")
            if owner != self.institution.get('id'):
                raise HarvesterRunError(f"cross-institution URL collision for {normalized}")
            if status == DISCOVERED_STATUS:
                stored = {
                    "id": row["id"],
                    "url": normalized,
                    "expected_staging_url": row.get("url"),
                    "status": DISCOVERED_STATUS,
                    **course,
                }
                self._remember_discovered_row(stored)
                self._record_discovery_row(stored)
                return stored
            if status == "processed" and self.controlled and course.get("kind") == "refresh_existing":
                previous_hash = row.get("content_hash")
                if not isinstance(previous_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", previous_hash):
                    self._record_refresh_blocker(row)
                    return {"id": row["id"], "url": normalized, "status": status}
                stored = {
                    **row,
                    "url": normalized,
                    "expected_staging_url": row.get("url"),
                    "status": DISCOVERED_STATUS,
                    "original_status": "processed",
                    "previous_content_hash": previous_hash,
                    **course,
                }
                self._remember_discovered_row(stored)
                self._record_discovery_row(stored)
                return stored
            if status in PROTECTED_STAGING_STATUSES:
                if self.controlled:
                    self._record_refresh_blocker(row)
                return {"id": row["id"], "url": normalized, "status": status}
            raise HarvesterRunError(f"unknown staging status for {normalized}: {status}")

        discovered_data = {
            "url": normalized,
            "institution_id": self.institution['id'],
            "status": DISCOVERED_STATUS,
        }
        discovered_metadata = _mark_canary_metadata({})
        if discovered_metadata:
            discovered_data["metadata"] = json.dumps(discovered_metadata)
        inserted = self.db.insert("staging_raw", discovered_data)
        if inserted is None:
            raise HarvesterRunError(f"failed to insert discovered URL {normalized}")
        rows = self.db.select_pipeline_raise(
            "staging_raw",
            filters=(
                f"institution_id=eq.{quote(str(self.institution['id']), safe='')}"
                f"&url=eq.{quote(normalized, safe='')}"
                "&status=eq.discovered"
            ),
            columns="id,url,status",
            limit=2,
        )
        if len(rows) != 1:
            raise HarvesterRunError(f"failed to verify discovered URL {normalized}")
        if self.controlled and self.approved_lot is not None:
            self.approved_lot_scope_verified_for_write = True
        stored = {
            "id": rows[0]["id"],
            "url": normalize_url(rows[0]["url"]),
            "status": rows[0]["status"],
            **course,
        }
        self._remember_discovered_row(stored)
        self._record_discovery_row(stored)
        return stored

    def _redirect_to_existing_course(self, row, item):
        """Refresh a proven canonical course without rewriting its source alias."""
        if not (self.controlled and getattr(self, "scheduled_cohort", False)):
            return None
        requested = normalize_url(item.get("url") or "")
        resolved = normalize_url(item.get("canonical_url") or item.get("effective_url") or requested)
        if course_identity_url(requested) == course_identity_url(resolved):
            return None
        rows = self._scheduled_staging_alias_inventory(
            [requested, resolved], course_aliases=True, error_context="redirect"
        )
        owner = str(self.institution["id"]).lower()
        if any(str(x.get("institution_id", "")).lower() != owner for x in rows):
            raise HarvesterRunError("redirect target has a foreign owner")
        decision_manifest = getattr(self, "_scheduled_alias_decisions", None)
        decision = (
            decision_manifest.for_identity(owner, resolved)
            if decision_manifest is not None
            else None
        )
        # A versioned decision covers two- and three-row historical clusters.
        # Without one, keep the narrow legacy path for a new discovered source;
        # any unreviewed larger inventory still fails closed.
        if len(rows) > 2 or decision is not None:
            identity = normalize_url(resolved)
            requested_row = next(
                (
                    candidate for candidate in rows
                    if candidate.get("id") == row.get("id")
                    and course_identity_url(candidate.get("url") or "")
                    == course_identity_url(requested)
                ),
                None,
            )
            decision_urls = {
                binding.get("url_sha256")
                for binding in (decision or {}).get("inventory", [])
                if isinstance(binding, dict)
            }
            if (
                not isinstance(decision, dict)
                or decision.get("identity_url") != identity
                or course_identity_url(decision.get("identity_url") or "")
                != course_identity_url(resolved)
                or requested_row is None
                or url_sha256(requested_row["url"]) not in decision_urls
            ):
                raise HarvesterRunError("redirect target has an unreviewed staging identity set")

            # Resolve only the exact v4 inventory and lineage; never infer a
            # holder from cardinality or extend the decision to another URL.
            selected = self._resolve_scheduled_staging_alias_decision(
                identity,
                rows,
                decision,
                allow_transition=True,
                incoming_content_sha256=item.get("content_hash"),
            )
            if str(selected.get("id") or "").lower() != str(
                decision.get("selected_staging_id") or ""
            ).lower():
                raise HarvesterRunError("redirect target selected staging identity drifted")
            course = self._course_for_refresh(
                identity,
                allow_transition=True,
                incoming_content_sha256=item.get("content_hash"),
            )
            if (
                course.get("kind") != "refresh_existing"
                or str(course.get("course_id") or "").lower()
                != str(decision["selected_lineage"]["course_id"]).lower()
            ):
                raise HarvesterRunError("redirect target has no reviewed existing course")
            resolution = getattr(self, "_scheduled_resolved_staging_aliases", {}).get(identity)
            try:
                alias_redirect_coverage = build_scheduled_alias_redirect_coverage(
                    resolution,
                    source_staging_id=requested_row["id"],
                    requested_transport_url=item.get("url"),
                    observation=item.get("fg2_redirect_observation"),
                    content_sha256=item.get("content_hash"),
                )
            except InvalidControlledRun as exc:
                error = HarvesterRunError(
                    "scheduled alias redirect lacks exact observed coverage"
                )
                error._fg2_safe_reason_code = _FG2_SAFE_ALIAS_REDIRECT_FAILURES.get(
                    str(exc), "alias_coverage_unclassified"
                )
                raise error from exc
            current = self._scheduled_staging_alias_inventory(
                [requested, resolved], course_aliases=True, error_context="redirect"
            )
            if current != rows:
                raise HarvesterRunError("redirect inventory drifted before refresh")
            # Revalidate the pinned content and downstream lineage after the
            # final inventory read, before handing the selected identity to the
            # normal CAS refresh path.
            self._resolve_scheduled_staging_alias_decision(
                identity,
                current,
                decision,
                record=False,
                allow_transition=True,
                incoming_content_sha256=item.get("content_hash"),
            )
            target_refresh = {
                **selected,
                "url": identity,
                "expected_staging_url": selected["url"],
                "status": "discovered",
                "original_status": "processed",
                "previous_content_hash": selected.get("content_hash"),
                **course,
            }
            cached = self._discovered_rows_by_url.get(identity)
            if cached is not None and cached.get("id") != selected.get("id"):
                raise HarvesterRunError("redirect target discovery cache drifted")
            self._remember_discovered_row(target_refresh)
            self._record_discovery_row(target_refresh)
            self._staging_rows_by_url[identity] = dict(selected)
            promoted = self._save_to_staging({**item, "url": identity})
            if (
                str(promoted.get("id") or "").lower() != str(selected.get("id") or "").lower()
                or promoted.get("content_hash") != item.get("content_hash")
            ):
                raise HarvesterRunError("scheduled alias redirect holder refresh result changed")
            append_manifest_scheduled_alias_redirect_coverage(
                self.cohort_manifest_path,
                alias_redirect_coverage,
            )
            return promoted
        if len(rows) < 2:
            return None
        source = next((x for x in rows if x["id"] == row["id"]), None)
        target = next((x for x in rows if x["id"] != row["id"]), None)
        prior_source = self._staging_rows_by_url.get(requested)
        if (source is None or target is None or source.get("status") != "discovered"
            or not isinstance(prior_source, dict) or source != prior_source
            or course_identity_url(source.get("url") or "") != course_identity_url(requested)
            or course_identity_url(target.get("canonical_url") or target.get("effective_url") or target.get("url") or "") != course_identity_url(resolved)
            or target.get("status") not in {"processed", "pending"}):
            raise HarvesterRunError("redirect source or target identity drifted")
        # The source must have no downstream identity. The canonical target must
        # have exactly one complete existing lineage, including a unique course.
        source_children = self.db.select_pipeline_raise("cleansed_programs",
            filters=f"staging_id=eq.{quote(source['id'], safe='')}", columns="id", limit=2)
        clean = self.db.select_pipeline_raise("cleansed_programs",
            filters=f"staging_id=eq.{quote(target['id'], safe='')}",
            columns="id,staging_id,institution_id,url,status", limit=2)
        if source_children or not isinstance(clean, list) or len(clean) != 1:
            raise HarvesterRunError("redirect target lineage is incomplete or ambiguous")
        c = clean[0]
        enriched = self.db.select_pipeline_raise("enriched_programs",
            filters=f"cleansed_id=eq.{quote(c['id'], safe='')}",
            columns="id,cleansed_id,institution_id,url,status", limit=2)
        if not isinstance(enriched, list) or len(enriched) != 1:
            raise HarvesterRunError("redirect target lineage is incomplete or ambiguous")
        e = enriched[0]
        if (c.get("staging_id") != target["id"] or c.get("status") != "enriched"
            or e.get("cleansed_id") != c["id"] or e.get("status") != "synced"
            or any(str(x.get("institution_id", "")).lower() != owner
                   or course_identity_url(x.get("url") or "") != course_identity_url(resolved) for x in (c, e))):
            raise HarvesterRunError("redirect target lineage identity drifted")
        course = self._course_for_refresh(resolved)
        if course.get("kind") != "refresh_existing":
            raise HarvesterRunError("redirect target has no existing course")
        # Re-read the entire global inventory after lineage reads, before any
        # CAS. The source stays untouched; the target CAS still binds old hash,
        # state, owner and the exact persisted URL spelling.
        current = self._scheduled_staging_alias_inventory(
            [requested, resolved], course_aliases=True, error_context="redirect"
        )
        if current != rows:
            raise HarvesterRunError("redirect inventory drifted before refresh")
        manifest = FG2CohortManifest.load(self.cohort_manifest_path, allow_empty=True).payload
        entry = next((x for x in manifest["entries"] if x["staging_id"] == target["id"]), None)
        if target["status"] == "pending":
            if (entry is None or entry.get("kind") != "refresh_existing"
                or entry.get("course_id") != course["course_id"]
                or entry.get("content_sha256") != item["content_hash"]
                or target.get("content_hash") != item["content_hash"]):
                raise HarvesterRunError("redirect target is not covered by this run")
            promoted = target
        else:
            # Reuse only the target proven above. Re-discovering its URL would
            # conflate the preserved source alias with the processed target.
            self._scheduled_resolved_staging_aliases = getattr(self, "_scheduled_resolved_staging_aliases", {})
            self._scheduled_resolved_staging_aliases[resolved] = {
                "selected_staging_id": target["id"], "ignored_staging_ids": [source["id"]],
                "inventory_sha256": stable_json_sha256(current),
            }
            self._staging_rows_by_url[resolved] = dict(target)
            target_refresh = {**target, "url": resolved, "expected_staging_url": target["url"],
                "status": "discovered", "original_status": "processed",
                "previous_content_hash": target.get("content_hash"), **course}
            self._remember_discovered_row(target_refresh)
            self._record_discovery_row(target_refresh)
            promoted = self._save_to_staging({**item, "url": resolved})
        # Both paths have actual current-run target discovery/entry evidence;
        # an unchanged processed target is explicitly verified, never invented.
        append_manifest_redirect_coverage(self.cohort_manifest_path, {
            "institution_id": self.institution["id"],
            "source_staging_id": source["id"], "source_url_sha256": url_sha256(source["url"]),
            "source_state_sha256": stable_json_sha256({k: source.get(k) for k in (
                "id", "url", "status", "institution_id", "content_hash", "effective_url", "canonical_url"
            )}),
            "target_staging_id": target["id"], "target_url_sha256": url_sha256(target["url"]),
            "course_id": course["course_id"], "content_sha256": item["content_hash"],
            "cleansed_id": c["id"], "enriched_id": e["id"],
        })
        return promoted

    def _patch_sitemap_window(self, expected, target):
        institution_id = self.institution["id"]
        if not self._sitemap_window_row_exists:
            if target is None:
                return
            [row] = self.db.insert_once_raise(
                "fg2_sitemap_windows", {"id": institution_id, "state": target}
            )
            self._sitemap_window_row_exists = True
        else:
            filters = f"id=eq.{quote(str(institution_id), safe='')}"
            filters += (
                "&state=is.null" if expected is None else
                f"&state->>token=eq.{quote(expected['token'], safe='')}"
            )
            row = self.db.patch_exact_one_raise(
                "fg2_sitemap_windows", filters=filters, data={"state": target},
                expected_id=institution_id,
            )
        if row.get("id") != institution_id or row.get("state") != target:
            raise HarvesterRunError("scheduled sitemap window CAS did not persist")

    def _preflight_sitemap_continuation_schema(self):
        """Fail before source traffic if durable sitemap continuation is unavailable."""
        institution_id = str(self.institution.get("id") or "")
        if not _valid_uuid(institution_id):
            raise HarvesterRunError("scheduled sitemap continuation schema preflight failed")
        try:
            self.db.select_service_raise(
                "fg2_sitemap_windows",
                filters=f"id=eq.{quote(institution_id, safe='')}",
                columns="id,state",
                limit=1,
            )
            self.db.select_pipeline_raise(
                "staging_raw",
                filters=f"id=eq.{quote(institution_id, safe='')}",
                columns="id,fg2_sitemap_pending_receipt",
                limit=1,
            )
        except Exception as exc:
            raise HarvesterRunError(
                "scheduled sitemap continuation schema preflight failed"
            ) from exc

    def _sitemap_progress_proof(self, url, staging_id, *, require_downstream=False, course_id=None):
        owner = self.institution["id"]
        targets = self.db.select_pipeline_raise(
            "staging_raw",
            filters=f"id=eq.{quote(str(staging_id), safe='')}",
            columns="id,url,status,institution_id,content_hash,effective_url,canonical_url,discard_reason,processing_error",
            limit=2,
        )
        if len(targets) != 1 or targets[0].get("institution_id") != owner:
            raise HarvesterRunError("scheduled sitemap window target identity drifted")
        target = targets[0]
        rows = self._scheduled_staging_alias_inventory(
            [url, target.get("url"), target.get("effective_url"), target.get("canonical_url")],
            course_aliases=True, error_context="window",
        )
        if not rows or len(rows) > 3 or any(row.get("institution_id") != owner for row in rows):
            raise HarvesterRunError("scheduled sitemap window staging ownership drifted")
        alias_decision = None
        alias_decision_manifest = None
        if len(rows) > 2:
            alias_decision_manifest = getattr(self, "_scheduled_alias_decisions", None)
            decision_candidates = {}
            identity_urls = {
                normalize_url(row.get("canonical_url") or row.get("effective_url") or row.get("url") or "")
                for row in rows
            }
            try:
                if alias_decision_manifest is not None:
                    for identity_url in identity_urls:
                        decision = alias_decision_manifest.for_identity(owner, identity_url)
                        if decision is not None:
                            decision_candidates[decision["decision_id"]] = (identity_url, decision)
            except Exception as exc:
                raise HarvesterRunError("scheduled sitemap alias decision lookup is ambiguous") from exc
            selected_candidate = next(iter(decision_candidates.values())) if len(decision_candidates) == 1 else None
            decision_identity_url, decision = selected_candidate or (None, None)
            identities = sorted(
                [scheduled_alias_identity_binding(row) for row in rows],
                key=lambda item: item["staging_id"],
            )
            selected_id = str((decision or {}).get("selected_staging_id") or "").lower()
            ignored_ids = {
                str(value).lower()
                for value in (decision or {}).get("ignored_staging_ids", [])
            }
            requested_url_sha = url_sha256(normalize_url(url))
            inventory_url_shas = {
                url_sha256(normalize_url(value))
                for row in rows
                for value in (row.get("url"), row.get("effective_url"), row.get("canonical_url"))
                if value
            }
            selected_course_id = str(
                ((decision or {}).get("selected_lineage") or {}).get("course_id") or ""
            ).lower()
            current_resolutions = [
                value
                for value in getattr(self, "_scheduled_resolved_staging_aliases", {}).values()
                if isinstance(value, dict)
                and value.get("basis") == "versioned_owner_decision"
                and value.get("decision_id") == (decision or {}).get("decision_id")
            ]
            if (
                not isinstance(decision, dict)
                or decision_identity_url != decision.get("identity_url")
                or identity_urls != {decision.get("identity_url")}
                or requested_url_sha not in inventory_url_shas
                or len(rows) != 3
                or identities != decision.get("inventory")
                or stable_json_sha256(identities) != decision.get("inventory_sha256")
                or {str(row.get("id") or "").lower() for row in rows}
                != {selected_id, *ignored_ids}
                or str(target.get("id") or "").lower() != selected_id
                or any(
                    row.get("status") != "processed"
                    for row in rows
                    if str(row.get("id") or "").lower() != selected_id
                )
                or not _valid_sha256(getattr(alias_decision_manifest, "sha256", None))
                or not selected_course_id
                or (course_id is not None and str(course_id).lower() != selected_course_id)
            ):
                raise HarvesterRunError("scheduled sitemap window staging ownership drifted")
            # A new run has no in-memory resolution receipt. The durable window
            # proof below binds this decision's digest; only a same-run detail
            # write requires the resolver's receipt in memory.
            if not require_downstream and (
                not current_resolutions
                or any(
                    value.get("decision_sha256") != stable_json_sha256(decision)
                    or value.get("decision_manifest_sha256") != alias_decision_manifest.sha256
                    or value.get("url_sha256") != url_sha256(decision_identity_url)
                    or value.get("inventory_sha256") != decision.get("inventory_sha256")
                    or str(value.get("selected_staging_id") or "").lower() != selected_id
                    or str(value.get("course_id") or "").lower() != selected_course_id
                    for value in current_resolutions
                )
            ):
                raise HarvesterRunError("scheduled sitemap window alias resolution is missing or stale")
            alias_decision = decision
        matches = [row for row in rows if row.get("id") == staging_id]
        target_identity_fields = (
            "id", "url", "status", "institution_id", "content_hash",
            "effective_url", "canonical_url",
        )
        if (
            len(matches) != 1
            or any(matches[0].get(field) != target.get(field) for field in target_identity_fields)
            or target.get("status") not in {"pending", "processed", "discarded"}
        ):
            raise HarvesterRunError("scheduled sitemap window staging identity drifted")
        if require_downstream:
            selected = matches[0]
            if selected["status"] == "discarded":
                terminal_rows = self.db.select_pipeline_raise(
                    "staging_raw",
                    filters=f"id=eq.{quote(str(staging_id), safe='')}",
                    columns=(
                        "id,institution_id,url,status,content_hash,effective_url,canonical_url,"
                        "metadata,discard_reason"
                    ),
                    limit=2,
                )
                if (
                    len(terminal_rows) != 1
                    or any(terminal_rows[0].get(field) != target.get(field) for field in (
                        "id", "institution_id", "url", "status", "content_hash",
                        "effective_url", "canonical_url", "discard_reason",
                    ))
                    or verified_terminal_cleansing_rejection(terminal_rows[0]) is None
                ):
                    raise HarvesterRunError("scheduled sitemap terminal cleansing rejection is unverified")
                return stable_json_sha256([
                    {**{field: row.get(field) for field in (
                        "id", "institution_id", "url", "effective_url", "canonical_url", "content_hash"
                    )}, "state": "promoted" if row["id"] == staging_id else row.get("status")}
                    for row in rows
                ])
            if selected["status"] != "processed":
                raise HarvesterRunError("scheduled sitemap window prior detail is still pending")
            canonical = normalize_url(selected.get("canonical_url") or selected.get("effective_url") or url)
            expected_url = course_identity_url(canonical)
            clean = self.db.select_pipeline_raise(
                "cleansed_programs",
                filters=f"staging_id=eq.{quote(str(staging_id), safe='')}",
                columns="id,staging_id,institution_id,url,status", limit=3,
            )
            if any(row.get("institution_id") != owner for row in clean):
                raise HarvesterRunError("scheduled sitemap window has foreign cleansed lineage")
            current_clean = [row for row in clean if course_identity_url(row.get("url") or "") == expected_url]
            if len(clean) >= 3 or len(current_clean) > 1:
                raise HarvesterRunError("scheduled sitemap window cleansed lineage drifted")
            selected_clean = current_clean[0] if current_clean else None
            if selected_clean is None and len(clean) == 1 and course_id is not None:
                # A controlled refresh can preserve the existing Cleansed URL
                # key while the staging row records a new effective/canonical
                # URL. Reuse that key only when the persisted course ID still
                # proves the same owner and source identity; never choose among
                # multiple Cleansed children by URL or row order.
                persisted_clean = clean[0]
                persisted_identity = course_identity_url(persisted_clean.get("url") or "")
                source_identity = course_identity_url(selected.get("url") or "")
                try:
                    persisted_courses = self.db.select_service_raise(
                        "courses",
                        filters=f"id=eq.{quote(str(course_id), safe='')}",
                        columns="id,institution_id,url",
                        limit=2,
                    )
                except Exception as exc:
                    raise HarvesterRunError(
                        "failed to verify scheduled sitemap persisted course identity"
                    ) from exc
                if (
                    not _valid_uuid(str(course_id))
                    or not isinstance(persisted_courses, list)
                    or len(persisted_courses) != 1
                    or str(persisted_courses[0].get("id") or "").lower() != str(course_id).lower()
                    or str(persisted_courses[0].get("institution_id") or "").lower() != owner
                    or course_identity_url(persisted_courses[0].get("url") or "") != persisted_identity
                    or (
                        alias_decision is None
                        and persisted_identity != source_identity
                    )
                    or (
                        alias_decision is not None
                        and str(alias_decision["selected_lineage"].get("course_id") or "").lower()
                        != str(course_id).lower()
                    )
                ):
                    raise HarvesterRunError("scheduled sitemap window cleansed lineage drifted")
                selected_clean = persisted_clean
            if selected_clean is None or selected_clean.get("status") != "enriched":
                raise HarvesterRunError("scheduled sitemap window cleansed lineage drifted")
            cleansed_identity = course_identity_url(selected_clean.get("url") or "")
            enriched = self.db.select_pipeline_raise(
                "enriched_programs",
                filters=f"cleansed_id=eq.{quote(str(selected_clean['id']), safe='')}",
                columns="id,cleansed_id,institution_id,url,status", limit=2,
            )
            if (
                len(enriched) != 1
                or enriched[0].get("institution_id") != owner
                or enriched[0].get("status") != "synced"
                or course_identity_url(enriched[0].get("url") or "") != cleansed_identity
            ):
                raise HarvesterRunError("scheduled sitemap window synced lineage drifted")
            # Sync preserves an existing course URL during fill-only writes,
            # even when the current cleansed/enriched identity is canonical.
            if alias_decision is not None:
                decision_lineage = alias_decision["selected_lineage"]
                current_courses = self._scheduled_course_alias_inventory([
                    value
                    for row in rows
                    for value in (row.get("url"), row.get("effective_url"), row.get("canonical_url"))
                    if isinstance(value, str) and value
                ])
                current_course_bindings = sorted(
                    [scheduled_alias_course_binding(row) for row in current_courses],
                    key=lambda item: item["course_id"],
                )
                selected_course = next(
                    (
                        row for row in current_courses
                        if str(row.get("id") or "").lower()
                        == str(decision_lineage["course_id"]).lower()
                    ),
                    None,
                )
                if (
                    current_course_bindings != decision_lineage["course_inventory"]
                    or stable_json_sha256(current_course_bindings)
                    != decision_lineage["course_inventory_sha256"]
                    or selected_course is None
                    or str(selected_course.get("institution_id") or "").lower() != owner
                    or type(selected_course.get("is_active")) is not bool
                    or type(selected_course.get("is_verified")) is not bool
                    or (
                        selected_course.get("last_404_at") is not None
                        and not isinstance(selected_course.get("last_404_at"), str)
                    )
                ):
                    raise HarvesterRunError("scheduled sitemap window course identity drifted")
                resolved = {str(selected_course["id"]).lower()}
            else:
                identities = [self._course_for_refresh(alias).get("course_id") for alias in dict.fromkeys(
                    (canonical, normalize_url(selected["url"]))
                )]
                resolved = {identity for identity in identities if identity is not None}
            if len(resolved) != 1 or (course_id is not None and resolved != {course_id}):
                raise HarvesterRunError("scheduled sitemap window course identity drifted")
        identity_proof = [
            {**{field: row.get(field) for field in (
                "id", "institution_id", "url", "effective_url", "canonical_url", "content_hash"
            )}, "state": "promoted" if row["id"] == staging_id else row.get("status")}
            for row in rows
        ]
        if alias_decision is not None:
            return stable_json_sha256({
                "staging_inventory": identity_proof,
                "alias_decision": {
                    "decision_id": alias_decision["decision_id"],
                    "decision_sha256": stable_json_sha256(alias_decision),
                    "decision_manifest_sha256": alias_decision_manifest.sha256,
                    "identity_url_sha256": url_sha256(alias_decision["identity_url"]),
                    "selected_staging_id": str(alias_decision["selected_staging_id"]).lower(),
                    "selected_course_id": str(alias_decision["selected_lineage"]["course_id"]).lower(),
                    "inventory_sha256": alias_decision["inventory_sha256"],
                },
            })
        return stable_json_sha256(identity_proof)

    def _prepare_sitemap_window(self, urls):
        context = self._sitemap_receipt_context()
        binding = stable_json_sha256({
            "institution_id": self.institution["id"],
            "website_url": self.institution["website_url"],
            "source_sha": context["source_sha"],
            "profile_sha256": context["profile_sha256"],
            "seeds_sha256": context["seeds_sha256"],
            "details": list(getattr(self, "_sitemap_transport_observations", urls)),
        })
        institution_id = self.institution["id"]
        rows = self.db.select_service_raise(
            "fg2_sitemap_windows", filters=f"id=eq.{quote(str(institution_id), safe='')}",
            columns="id,state", limit=2,
        )
        if len(rows) > 1 or (rows and rows[0].get("id") != institution_id):
            raise HarvesterRunError("scheduled sitemap window institution changed")
        self._sitemap_window_row_exists = bool(rows)
        current = rows[0]["state"] if rows else None
        self._sitemap_window_plan = {url_sha256(url): url for url in urls}
        self._sitemap_window_binding = binding
        self._sitemap_window_completed = {}
        self._sitemap_window_claim = None
        # Keep the exact persisted predecessor available while validating its
        # completed proofs.  Alias transitions are bound to that state, while
        # ``_sitemap_window_binding`` above is the distinct current-run plan.
        self._sitemap_window_state = current
        if current is None:
            return urls
        now = datetime.now(timezone.utc)
        if (
            current.get("version") != 1 or current.get("binding") != binding
            or not isinstance(current.get("completed"), dict)
        ):
            raise HarvesterRunError("scheduled sitemap window plan drifted")
        if current.get("claimed_until") and datetime.fromisoformat(current["claimed_until"]) > now:
            raise HarvesterRunError("scheduled sitemap window already claimed")
        for digest, proof in current["completed"].items():
            url = self._sitemap_window_plan.get(digest)
            if not url or self._sitemap_progress_proof(
                url, proof["staging_id"], require_downstream=True, course_id=proof.get("course_id")
            ) != proof["identity_sha256"]:
                raise HarvesterRunError("scheduled sitemap completed detail drifted")
        claim = {
            **current, "token": uuid4().hex,
            "claimed_until": (now + timedelta(hours=6)).isoformat(),
        }
        self._patch_sitemap_window(current, claim)
        self._sitemap_window_claim = claim
        self._sitemap_window_state = claim
        self._sitemap_window_completed = dict(current["completed"])
        return [url for url in urls if url_sha256(url) not in self._sitemap_window_completed]

    def _scheduled_sitemap_transport_candidates(self, sitemap_links):
        """Preserve the first validated sitemap spelling for each URL identity.

        Trailing slashes can be significant to the publisher's HTTP endpoint even
        though ``normalize_url`` intentionally removes them for staging identity.
        Keep both representations: identity keys drive selection/CAS, while the
        literal value is returned to the HTTP transport and bound to continuation.
        """
        transport_by_identity = {}
        observations = []
        for published_url in sitemap_links:
            if not isinstance(published_url, str):
                continue
            transport_url = published_url.strip()
            if not transport_url or not self._is_valid_crawl_url(transport_url):
                continue
            identity_url = normalize_url(transport_url)
            if not identity_url:
                continue
            observations.append(transport_url)
            transport_by_identity.setdefault(identity_url, transport_url)
        self._sitemap_transport_by_identity = transport_by_identity
        self._sitemap_transport_observations = tuple(observations)
        return list(transport_by_identity.values())

    def _record_sitemap_window_detail(self, url, promoted):
        if not hasattr(self, "_sitemap_window_plan"):
            return
        digest = url_sha256(url)
        if digest not in self._sitemap_window_plan:
            raise HarvesterRunError("scheduled sitemap detail outside continuation plan")
        if promoted.get("status") not in {"pending", "processed"}:
            return
        staging_id = promoted["id"]
        manifest = FG2CohortManifest.load(self.cohort_manifest_path, allow_empty=True).payload
        entry = next((row for row in manifest["entries"] if row["staging_id"] == staging_id), None)
        self._sitemap_window_completed[digest] = {
            "staging_id": staging_id,
            "course_id": entry.get("course_id") if entry else None,
            "identity_sha256": self._sitemap_progress_proof(
                url,
                staging_id,
                course_id=entry.get("course_id") if entry else None,
            ),
        }

    def _save_sitemap_window(self, *, deferred):
        if not hasattr(self, "_sitemap_window_plan"):
            return
        claim = self._sitemap_window_claim
        if not deferred and claim is None:
            return
        completed = self._sitemap_window_completed
        remaining = self._sitemap_window_plan.keys() - completed.keys()
        target = None
        if remaining:
            manifest_payload = FG2CohortManifest.load(
                self.cohort_manifest_path, allow_empty=True
            ).payload
            run_id = str(manifest_payload.get("run_id") or "")
            run_attempt = manifest_payload.get("run_attempt")
            source_sha = manifest_payload.get("source_sha")
            alias_resolutions = sorted(
                [
                    item for item in manifest_payload.get("resolved_staging_aliases", [])
                    if isinstance(item, dict)
                    and item.get("institution_id") == str(self.institution["id"]).lower()
                    and item.get("basis") == "versioned_owner_decision"
                ],
                key=lambda item: (item.get("url_sha256", ""), item.get("decision_id", "")),
            )
            window_run = {
                "run_id": run_id,
                "run_attempt": run_attempt,
                "source_sha": source_sha,
                "alias_resolution_sha256": stable_json_sha256(alias_resolutions),
            }
            if (
                not run_id.isdigit()
                or isinstance(run_attempt, bool)
                or not isinstance(run_attempt, int)
                or run_attempt < 1
                or not isinstance(source_sha, str)
                or not re.fullmatch(r"[0-9a-f]{40,64}", source_sha)
            ):
                raise HarvesterRunError("scheduled sitemap window run binding is malformed")
            target = {
                "version": 1, "binding": self._sitemap_window_binding,
                "token": uuid4().hex, "claimed_until": None, "completed": completed,
                "window_run": window_run,
            }
            transitions = (
                self._sitemap_window_state.get("alias_transitions")
                if isinstance(self._sitemap_window_state, dict) else None
            )
            if transitions is not None:
                if not isinstance(transitions, dict):
                    raise HarvesterRunError("scheduled sitemap alias transition state is malformed")
                target["alias_transitions"] = transitions
        self._patch_sitemap_window(claim, target)
        self._sitemap_window_state = target

    def _sitemap_receipt_context(self):
        if not (
            self.controlled
            and getattr(self, "scheduled_cohort", False)
            and getattr(self, "discovery_mode", None) == "sitemap_bfs"
        ):
            return None
        manifest = self._controlled_manifest.payload
        return {
            "schema_version": 1,
            "run_id": manifest["run_id"],
            "source_sha": manifest["source_sha"],
            "profile_sha256": self.institution["_controlled_profile_sha256"],
            "seeds_sha256": stable_json_sha256(list(self.controlled_seed_urls)),
        }

    def _recover_sitemap_pending(self, row, url):
        context = self._sitemap_receipt_context()
        if context is None or row["status"] != "pending":
            return False
        matches = self.db.select_pipeline_raise(
            "staging_raw",
            filters=f"id=eq.{quote(str(row['id']), safe='')}",
            columns="id,url,status,institution_id,content_hash,effective_url,canonical_url,fg2_sitemap_pending_receipt",
            limit=2,
        )
        if len(matches) != 1 or any(matches[0].get(key) != row.get(key) for key in (
            "id", "url", "status", "institution_id", "content_hash", "effective_url", "canonical_url"
        )):
            raise HarvesterRunError("scheduled sitemap pending identity drifted")
        receipt = matches[0].get("fg2_sitemap_pending_receipt")
        if receipt is None:
            return False
        if not isinstance(receipt, dict) or receipt.get("context") != context:
            return False
        entry = receipt.get("entry")
        discovery = receipt.get("discovery")
        if not isinstance(entry, dict) or not isinstance(discovery, dict):
            raise HarvesterRunError("scheduled sitemap receipt is malformed")
        expected = {
            "institution_id": self.institution["id"],
            "staging_id": row["id"],
            "url_sha256": url_sha256(row["url"]),
        }
        aliases = (row["url"], row.get("effective_url"), row.get("canonical_url"))
        inventory = self._scheduled_staging_alias_inventory(
            aliases, course_aliases=True, error_context="receipt"
        )
        if (
            any(entry.get(key) != value or discovery.get(key) != value for key, value in expected.items())
            or entry.get("content_sha256") != row["content_hash"]
            or entry.get("cleansed_url_sha256") != cleansed_url_sha256_for_record(
                url, effective_url=row.get("effective_url"), canonical_url=row.get("canonical_url")
            )
            or receipt.get("aliases_sha256") != stable_json_sha256(list(aliases))
            or len(inventory) != 1
            or any(inventory[0].get(key) != row.get(key) for key in (
                "id", "url", "status", "institution_id", "content_hash", "effective_url", "canonical_url"
            ))
            or row.get("institution_id") != expected["institution_id"]
        ):
            raise HarvesterRunError("scheduled sitemap receipt identity drifted")
        course = self._course_for_refresh(url)
        if (
            entry.get("kind") != course.get("kind")
            or entry.get("course_id") != course.get("course_id")
            or discovery.get("kind") != entry["kind"]
            or discovery.get("course_id") != entry.get("course_id")
        ):
            raise HarvesterRunError("scheduled sitemap receipt course drifted")
        append_manifest_discovery_row(self.cohort_manifest_path, discovery)
        manifest = FG2CohortManifest.load(self.cohort_manifest_path, allow_empty=True).payload
        existing = [record for record in manifest["entries"] if record["staging_id"] == row["id"]]
        if existing and existing != [entry]:
            raise HarvesterRunError("scheduled sitemap receipt conflicts with manifest")
        if not existing:
            append_manifest_entry(self.cohort_manifest_path, entry)
            self._recovered_sitemap_pending = getattr(self, "_recovered_sitemap_pending", 0) + 1
        return True

    def _save_to_staging(self, item):
        normalized_url = normalize_url(item.get("url") or "")
        row = self._discovered_rows_by_url.get(normalized_url)
        if row is None and self.controlled and self.approved_lot is not None:
            row = self._save_discovered_url(normalized_url)
        elif row is None:
            row = self._discovered_row_for_url(normalized_url)
        if self.controlled and not row.get("kind"):
            row.update(self._course_for_refresh(
                normalized_url,
                allow_transition=bool(getattr(self, "scheduled_cohort", False)),
                incoming_content_sha256=item.get("content_hash")
                if getattr(self, "scheduled_cohort", False) else None,
                read_only_checkpoint=bool(getattr(self, "scheduled_cohort", False))
                and not item.get("content_hash"),
            ))
        redirected = self._redirect_to_existing_course(row, item)
        if redirected is not None:
            return redirected
        manifest_entry = None
        if self.controlled:
            manifest_url = item.get("url")
            if getattr(self, "scheduled_cohort", False):
                manifest_url = row.get("expected_staging_url") or row.get("url") or manifest_url
            if self.approved_lot is not None:
                approved_scope = self.approved_lot_scope.get(normalized_url)
                if approved_scope is None:
                    raise HarvesterRunError("URL is outside the reviewed FG2 lot")
                expected_staging = approved_scope["snapshot"]["staging_rows"]
                if expected_staging:
                    manifest_url = expected_staging[0].get("url")
            if not isinstance(manifest_url, str) or normalize_url(manifest_url) != normalized_url:
                raise HarvesterRunError("approved FG2 staging URL identity is missing or drifted")
            manifest_entry = {
                "institution_id": self.institution["id"],
                "staging_id": row["id"],
                "course_id": row.get("course_id"),
                "url_sha256": url_sha256(manifest_url),
                "cleansed_url_sha256": cleansed_url_sha256_for_record(
                    item["url"],
                    effective_url=item.get("effective_url"),
                    canonical_url=item.get("canonical_url"),
                ),
                "content_sha256": item["content_hash"],
                "kind": row.get("kind") or "new_discovery",
            }
        context = self._sitemap_receipt_context()
        if context is not None and manifest_entry is not None:
            discovery = {
                key: manifest_entry[key]
                for key in ("institution_id", "staging_id", "url_sha256", "kind", "course_id")
            }
            discovery["initial_status"] = row.get("original_status") or DISCOVERED_STATUS
            if discovery["initial_status"] == "processed":
                discovery["content_sha256"] = row["previous_content_hash"]
            item = {**item, "fg2_sitemap_pending_receipt": {
                "context": context,
                "entry": manifest_entry,
                "discovery": discovery,
                "aliases_sha256": stable_json_sha256([
                    manifest_url, item.get("effective_url"), item.get("canonical_url")
                ]),
            }}
        promoted = self._promote_discovered_to_pending(row, item)
        if manifest_entry is not None and promoted.get("status") == "pending":
            append_manifest_entry(self.cohort_manifest_path, manifest_entry)
        if promoted.get("status") == "processed":
            logger.info("Controlled refresh unchanged; processed staging row was not requeued.")
        else:
            logger.info(f"Harvested to Staging: {_safe_url_label(item['url'])}")
        return promoted


def _record_scheduled_attempt(db, institution, *, started_at, completed_at=None):
    completed_at = completed_at or datetime.now()
    institution_id = institution["id"]
    duration = max(0, int(completed_at.timestamp() - started_at))
    db.patch_exact_one_raise(
        "institutions",
        filters=f"id=eq.{quote(str(institution_id), safe='')}",
        data={
            "last_harvest_at": completed_at.isoformat(),
            "last_harvest_duration_sec": duration,
        },
        expected_id=institution_id,
    )


async def main(argv=None):
    import argparse
    import time

    parser = argparse.ArgumentParser()
    parser.add_argument("institution", help="JSON string of the institution")
    parser.add_argument("--global-start", type=float, help="Timestamp when the master orchestrator started")
    parser.add_argument("--max-urls", type=int, default=None, help="Maximum discovered URLs to harvest in this run")
    parser.add_argument("--controlled", action="store_true", help="Enable the approved first-run request/cohort limits")
    parser.add_argument("--scheduled-cohort", action="store_true", help="Enable the bounded main-schedule cohort")
    parser.add_argument("--cohort-manifest", help="Exact manifest path shared by the controlled run")
    parser.add_argument("--approved-lot-manifest", help="Private reviewed FG2 lot payload path")
    parser.add_argument("--approved-lot-reference", help="Human review reference bound to the FG2 lot")
    parser.add_argument("--approved-lot-sha256", help="SHA-256 of the reviewed FG2 lot bytes")
    parser.add_argument(
        "--approved-lot-selection",
        choices=("rotation_prefix", "reviewed_exact"),
        default=os.getenv("FG2_APPROVED_LOT_SELECTION", "").strip() or "rotation_prefix",
        help="Selection rule bound to the reviewed FG2 lot",
    )
    args = parser.parse_args(argv)
    if args.controlled:
        os.environ["FG2_CONTROLLED_FIRST_RUN"] = "true"
    if args.scheduled_cohort:
        os.environ["FG2_COHORT_SCOPED"] = "true"
    try:
        cohort_mode = validate_harvester_run_mode(
            controlled=args.controlled,
            scheduled=args.scheduled_cohort,
            cohort_manifest=args.cohort_manifest,
            approved_lot_manifest=args.approved_lot_manifest,
            approved_lot_reference=args.approved_lot_reference,
            approved_lot_sha256=args.approved_lot_sha256,
            max_urls=args.max_urls,
            event_name=os.getenv("GITHUB_EVENT_NAME", ""),
            git_ref=os.getenv("GITHUB_REF", ""),
            approved_lot_selection=args.approved_lot_selection,
        )
    except InvalidControlledRun as exc:
        _emit_failure_for_exception("mode_validation", exc)
        logger.error("FG2 run mode rejected before database or source access: %s", _safe_error_label(exc))
        return 1
    cohort_scoped = cohort_mode != "ordinary"

    start_time = time.time()
    global_start = args.global_start or start_time
    MAX_RUN_TIME = 20400

    try:
        inst = json.loads(args.institution)
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        _emit_failure_for_exception("input_decode", exc)
        logger.error("FG2 institution input rejected before database or source access: %s", type(exc).__name__)
        return 1
    harvester = None
    browser = None
    pw = None
    phase = "harvester_initialization"

    try:
        harvester = UniversalHarvester(
            inst,
            global_start=global_start,
            max_discovered_urls=args.max_urls,
            controlled=cohort_scoped,
            cohort_manifest=args.cohort_manifest,
            approved_lot_manifest=args.approved_lot_manifest,
            approved_lot_reference=args.approved_lot_reference,
            approved_lot_sha256=args.approved_lot_sha256,
            approved_lot_selection=args.approved_lot_selection,
            require_approved_lot=args.controlled,
            scheduled_cohort=args.scheduled_cohort,
        )
        phase = "profile_gate"
        # Fase 75: Require profile
        if not harvester.profile:
            _emit_fg2_diagnostic("profile_gate", "profile_missing")
            logger.error(f"SKIP {_safe_institution_label(inst['name'])}: No existe entrada en institution_site_profiles. "
                         f"Crea un perfil antes de ejecutar el pipeline.")
            return 1
        if (
            harvester.profile.get("profile_status", "active") != "active"
            or harvester.profile.get("site_type") not in {"traditional_ssr", "spa_js_heavy", "ecommerce"}
            or harvester.profile.get("discovery_mode") not in {
                "sitemap_bfs", "hardcoded_urls", "paginated_catalog", "catalog_link_extraction"
            }
        ):
            _emit_fg2_diagnostic("profile_gate", "profile_missing")
            logger.error("FG2 profile is pending review or lacks an effective supported mode; harvester fails closed.")
            return 1
        if not harvester._gate_enabled('discovery_enabled'):
            logger.info(f"SKIP {_safe_institution_label(inst['name'])}: discovery_enabled=false.")
            return 0
        if harvester.circuit_open:
            _emit_fg2_diagnostic("profile_gate", "circuit_open")
            logger.error(f"Circuit is open for {_safe_institution_label(inst['name'])}; failing closed.")
            return 1
        pipeline_enabled = harvester._gate_enabled('pipeline_enabled')
        if not pipeline_enabled:
            logger.info(f"DISCOVERY-ONLY {_safe_institution_label(inst['name'])}: pipeline_enabled=false. "
                        f"Harvester will discover URLs into staging_raw for review. "
                        f"Cleansing/enrichment/sync will skip until pipeline_enabled=true.")

        # Fase 62A: Determine if Playwright is needed based on site_type and discovery_mode
        need_browser = (
            harvester.site_type in ('spa_js_heavy', 'ecommerce') or
            harvester.discovery_mode == 'catalog_link_extraction'
        )
        extraction_needs_browser = harvester.site_type in ('spa_js_heavy', 'ecommerce')

        if need_browser:
            phase = "browser_initialization"
            pw = await async_playwright().start()
            launch_kwargs = {"headless": True}
            if harvester.requires_stealth:
                launch_kwargs["slow_mo"] = 50
            browser = await pw.chromium.launch(**launch_kwargs)
            phase = "source_discovery"
            urls = await harvester.discover_courses(browser)
        else:
            phase = "source_discovery"
            urls = await harvester.discover_courses()

        if cohort_scoped and harvester.controlled_stop_reason:
            result = _record_controlled_stop(
                harvester,
                manifest_path=args.cohort_manifest,
                institution_id=inst["id"],
            )
            if args.scheduled_cohort:
                _record_scheduled_attempt(
                    harvester.db,
                    inst,
                    started_at=start_time,
                )
            return 0
        if harvester.controlled_stop_reason:
            _record_controlled_stop(harvester)
            logger.error("FG2 stopped the institution after a source or budget failure.")
            return 1

        if (
            pipeline_enabled
            and not urls
            and harvester._discovery_fetch_attempts > 0
            and harvester._discovery_fetch_successes == 0
        ):
            _emit_fg2_diagnostic("source_discovery", "discovery_unavailable")
            logger.error(f"FG2 discovery failed closed for {_safe_institution_label(inst['name'])}: all discovery fetches failed.")
            return 1

        if not pipeline_enabled:
            logger.info(f"DISCOVERY-ONLY complete for {_safe_institution_label(inst['name'])}: {len(urls)} URLs discovered; detail scraping skipped.")
            return 0

        failures = []
        promoted_count = getattr(harvester, "_recovered_sitemap_pending", 0)
        phase = "course_detail"
        async with AsyncSession() as session:
            for i, url in enumerate(urls):
                phase = "course_detail"
                elapsed_total = time.time() - global_start
                if elapsed_total > MAX_RUN_TIME:
                    failures.append((url, "time guard reached"))
                    logger.warning(f"⚠️ [TIME GUARD] Límite de ejecución alcanzado ({elapsed_total/3600:.2f}h).")
                    break

                logger.info(f"Processing {i + 1}/{len(urls)}: {_safe_url_label(url)}")
                page = None
                try:
                    if extraction_needs_browser and browser:
                        page = await harvester._new_browser_page(
                            browser,
                            request_kind="detail",
                        )
                        if harvester.requires_stealth and STEALTH_AVAILABLE:
                            stealth = Stealth()
                            await stealth.apply_stealth_async(page)
                        item = await harvester.scrape_course_detail(session, page, url)
                    else:
                        item = await harvester._scrape_http(session, url)
                    if item:
                        item["status"] = "pending"
                        phase = "staging_write"
                        promoted = harvester._save_to_staging(item)
                        if hasattr(harvester, "_sitemap_window_plan"):
                            harvester._record_sitemap_window_detail(url, promoted)
                        if promoted.get("status") == "pending":
                            promoted_count += 1
                except Exception as exc:
                    expected_controlled_stop = _is_expected_controlled_stop_error(exc, harvester)
                    if not expected_controlled_stop:
                        _emit_failure_for_exception(phase, exc)
                    failures.append((url, type(exc).__name__))
                    if expected_controlled_stop:
                        logger.info(
                            "FG2 detail stopped by the active bounded control: reason=%s",
                            harvester.controlled_stop_reason_code,
                        )
                    else:
                        logger.error(
                            f"Partial harvesting failure for {_safe_url_label(url)}: {type(exc).__name__}"
                        )
                    if harvester.controlled_stop_reason:
                        break
                finally:
                    if page:
                        await harvester._close_browser_page(page)

        if hasattr(harvester, "_sitemap_window_plan"):
            harvester._save_sitemap_window(deferred=(
                harvester.controlled_stop_reason == "RunBudgetExceeded"
            ))

        if failures:
            if harvester.controlled_stop_reason and not cohort_scoped:
                logger.error("FG2 stopped this institution after a source or request-budget failure.")
                return 1
            if cohort_scoped and harvester.controlled_stop_reason:
                _record_controlled_stop(
                    harvester,
                    manifest_path=args.cohort_manifest,
                    institution_id=inst["id"],
                )
                if args.scheduled_cohort:
                    _record_scheduled_attempt(
                        harvester.db,
                        inst,
                        started_at=start_time,
                    )
                return 0
            if cohort_scoped and promoted_count:
                snapshot = harvester.request_budget.snapshot()
                update_manifest_institution(
                    args.cohort_manifest,
                    institution_id=inst["id"],
                    http_requests=snapshot["http_requests"],
                    unique_urls=snapshot["unique_urls"],
                    result="partial",
                )
                if args.scheduled_cohort:
                    _record_scheduled_attempt(
                        harvester.db,
                        inst,
                        started_at=start_time,
                    )
                logger.warning(
                    "FG2 harvest partial for %s: successful manifest rows will continue downstream; failures=%s",
                    _safe_institution_label(inst["name"]),
                    len(failures),
                )
                return 0
            logger.error(f"FG2 finished PARTIAL/FAIL for {_safe_institution_label(inst['name'])}: {len(failures)} failures, {promoted_count} promoted.")
            return 1

        if cohort_scoped:
            snapshot = harvester.request_budget.snapshot()
            blocker_count = len(getattr(harvester, "_recorded_blocker_ids", set()))
            if getattr(harvester, "sitemap_budget_reached", False):
                outcome = "partial"
                result_reason = "protected_or_ambiguous_rows_skipped" if blocker_count else None
            elif promoted_count:
                outcome = "partial" if blocker_count else "complete"
                result_reason = "protected_or_ambiguous_rows_skipped" if blocker_count else None
            elif blocker_count:
                blockers = FG2CohortManifest.load(args.cohort_manifest, allow_empty=True).payload.get(
                    "blocked_staging_rows", []
                )
                source_blockers = [
                    row for row in blockers
                    if str(row.get("institution_id", "")).lower() == str(inst["id"]).lower()
                ]
                reasons = {row.get("reason") for row in source_blockers}
                outcome = "blocked"
                result_reason = (
                    "identity_conflicts_without_actionable_rows"
                    if reasons == {"ambiguous_url_identity"}
                    else "protected_staging_rows_only"
                    if reasons == {"historical_staging_state_protected"}
                    else "protected_or_ambiguous_rows_skipped"
                )
            else:
                successful_no_op = bool(
                    snapshot["http_requests"] > 0
                    and (
                        bool(urls)
                        or getattr(harvester, "_discovery_fetch_successes", 0) > 0
                    )
                )
                outcome = "no_op" if successful_no_op else "blocked"
                result_reason = (
                    "successful_refresh_content_unchanged"
                    if urls
                    else "successful_fetch_no_new_course_rows"
                    if successful_no_op
                    else "no_successful_discovery_evidence"
                )
            update_manifest_institution(
                args.cohort_manifest,
                institution_id=inst["id"],
                http_requests=snapshot["http_requests"],
                unique_urls=snapshot["unique_urls"],
                result=outcome,
                result_reason=result_reason,
            )
            if not promoted_count:
                if args.scheduled_cohort:
                    _record_scheduled_attempt(
                        harvester.db,
                        inst,
                        started_at=start_time,
                    )
                return 0

        phase = "telemetry"
        duration = int(time.time() - start_time)
        harvester.db.patch_exact_one_raise("institutions", filters=f"id=eq.{quote(str(inst['id']), safe='')}", data={
            "last_harvest_at": datetime.now().isoformat(),
            "last_harvest_duration_sec": duration
        }, expected_id=inst['id'])
        logger.info(f"Telemetry updated for {_safe_institution_label(inst['name'])}: {duration}s")
        return 0
    except Exception as exc:
        _emit_failure_for_exception(phase, exc)
        logger.error(f"FG2 failed closed for {_safe_institution_label(inst.get('name'))}: {type(exc).__name__}")
        if cohort_scoped and harvester and harvester.controlled_stop_reason:
            _record_controlled_stop(
                harvester,
                manifest_path=args.cohort_manifest,
                institution_id=inst["id"],
            )
            if args.scheduled_cohort:
                _record_scheduled_attempt(
                    harvester.db,
                    inst,
                    started_at=start_time,
                )
            return 0
        return 1
    finally:
        if browser:
            try:
                await browser.close()
            except Exception as exc:
                _emit_failure_for_exception("shutdown", exc)
                raise
        if pw:
            try:
                await pw.stop()
            except Exception as exc:
                _emit_failure_for_exception("shutdown", exc)
                raise


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    sys.exit(asyncio.run(main()))
