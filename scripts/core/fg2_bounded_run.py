"""Fail-closed primitives for the opt-in, first controlled FG2 run.

This module is deliberately independent of Supabase and external services so
its request and cohort contracts can be exercised with synthetic fixtures.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import ipaddress
import json
import logging
import math
import os
import re
import socket
import tempfile
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Callable, Mapping
from urllib.parse import parse_qsl, quote, urlencode, urljoin, urlsplit, urlunsplit

try:
    import regex as _safe_regex
except ImportError:
    _safe_regex = None

_DEFAULT_PROFILE_REGEX = object()
_PROFILE_REGEX_DIAGNOSTICS_REPORTED: set[tuple[str, str]] = set()
_PROFILE_REGEX_DIAGNOSTIC_LIMIT = 512


def _report_profile_regex_issue(category: str, pattern: str, *, level: int) -> None:
    """Log a bounded, sanitized regex diagnostic once per rule and category."""
    pattern_digest = hashlib.sha256(str(pattern).encode("utf-8", errors="replace")).hexdigest()
    key = (category, pattern_digest)
    if key in _PROFILE_REGEX_DIAGNOSTICS_REPORTED:
        return
    if len(_PROFILE_REGEX_DIAGNOSTICS_REPORTED) >= _PROFILE_REGEX_DIAGNOSTIC_LIMIT:
        _PROFILE_REGEX_DIAGNOSTICS_REPORTED.clear()
    _PROFILE_REGEX_DIAGNOSTICS_REPORTED.add(key)
    logging.getLogger(__name__).log(
        level,
        "FG2 profile regex category=%s; URL policy fails closed or ignores the rule",
        category,
    )

try:
    from scripts.shared.utils import (
        course_modality_sha256 as _course_modality_sha256,
        normalize_course_modality as _normalize_course_modality,
        normalize_url as _normalize_url,
    )
except ModuleNotFoundError as exc:
    if exc.name != "scripts":
        raise
    from shared.utils import (
        course_modality_sha256 as _course_modality_sha256,
        normalize_course_modality as _normalize_course_modality,
        normalize_url as _normalize_url,
    )


FG2_LIMITS = {
    "max_urls_per_institution": 10,
    "max_http_requests_per_institution": 20,
    "min_request_interval_seconds": 5,
    "max_retry_after_seconds": 30,
    "max_concurrent_requests_per_origin": 1,
    "max_attempts_per_url": 3,
}
FG2_STOP_PHASES = frozenset({"source_discovery", "course_detail"})
FG2_STOP_REASON_CODES = frozenset({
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
# Supabase JS uses 8,000 characters as a client-side URL-length advisory. Keep
# every approved-lot URL-alias snapshot SELECT under this local ceiling; it is
# not a server or intermediary request-target guarantee.
APPROVED_SNAPSHOT_MAX_URL_CHARS = 8000
_COURSE_LOOKUP_COLUMNS = "id,institution_id,url,is_active,is_verified,last_404_at"
_CLEANSING_URL_SUFFIXES = (
    "presentacion", "beneficios", "plana-docente", "malla-curricular",
    "admision", "objetivos", "certificacion", "requisitos", "requirements",
    "Paginas/curso-actualizacion.aspx", "sustentacion-tesis",
    "ranking-eduniversal", "contactenos",
)
_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SOURCE_SHA = re.compile(r"^[0-9a-f]{40}$")
_REDIRECTS = {301, 302, 303, 307, 308}
_TRANSIENT = {408, 425} | set(range(500, 600))
_NON_HTML_EXTENSIONS = (
    ".pdf", ".xlsx", ".xls", ".docx", ".doc", ".pptx", ".ppt",
    ".zip", ".rar", ".7z", ".tar", ".gz",
    ".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".bmp", ".ico",
    ".mp4", ".mp3", ".avi", ".mov", ".wmv",
    ".css", ".js", ".json", ".xml",
)
FG2_NON_HTML_EXTENSIONS = _NON_HTML_EXTENSIONS

# StudIAMatch-Docs: .context/componentes/pipeline.md#recuperacion-fg2-acotada-enrichment-y-sync-2026-11-24
# One-time recovery contract for #272. The source artifact is evidence from
# an older run; these values are never copied into the new run identity.
FG2_POST272_RECOVERY_SOURCE = {
    "run_id": "45342980592",
    "run_attempt": 1,
    "source_sha": "9dd7962ae50822d5bc1bbf56b375fa199209f3ff",
    "workflow_id": 261386590,
    "artifact_id": "14896234555",
    "artifact_sha256": "a313fbcbcece66f61e66a91d174126051a26e4d8461327514912243b16ee4864",
    "manifest_sha256": "5bb5f594b3e49c1369cd50d233db72b852e1ca3d48d8451a4a523ca7c50c0450",
    "approved_lot_reference": "fg2-e9-main-9dd7962-20261124-certus-refresh-v2",
    "approved_lot_sha256": "fbc280cb303962b877d8690cf87628726e64cc721688dcabc9a87351f8e22444",
}
FG2_POST272_RECOVERY_INSTITUTION_ID = "030f920b-5832-4771-9b89-3d683cd0d2ff"
FG2_POST272_RECOVERY_SOURCE_SUMMARY = {
    "result": "deferred",
    "http_requests": 7,
    "unique_urls": 7,
    "entry_count": 6,
    "discovery_row_count": 8,
}
FG2_POST272_RECOVERY_COURSE_STAGING_IDS = {
    "083fbada-6935-4f53-96d5-0799f6eee708": "52c5c77d-8919-4f8a-ba07-e954f0d4c2b5",
    "f055f332-eb40-4bcf-81a5-7b0b42c1efab": "3407d816-79bb-4612-a903-d79d9cda427c",
    "52864cfe-179c-42da-82e0-a2910a32d197": "56d0c1a7-7f67-445c-bda0-445e603339a2",
    "e5ae061f-c89b-4c84-a74d-0fefc6877436": "45650d8e-0d78-493e-8578-951be0531e18",
    "be316efe-2256-4040-a45e-b1728bccbccb": "2df3bd02-75f3-4fa3-8265-8b2726365920",
    "04f8b1bc-6a8a-4cf5-ab1f-ebc4b6b4fc44": "11cfef23-106c-4c90-8e9c-dc0e2647da0e",
}
FG2_POST272_RECOVERY_EXCLUDED_COURSE_ID = "04f8b1bc-6a8a-4cf5-ab1f-ebc4b6b4fc44"


class InvalidControlledRun(ValueError):
    """Invalid or mismatched controlled-run input; callers must fail closed."""


class UnsafePublicTarget(InvalidControlledRun):
    """A controlled request cannot be pinned to a public destination."""


class SourceBlocked(RuntimeError):
    """An origin returned an explicit source block (403 or 429)."""

    def __init__(self, message: str, *, reason_code: str = "source_blocked_unknown") -> None:
        super().__init__(message)
        self.reason_code = reason_code if reason_code in FG2_STOP_REASON_CODES else "source_blocked_unknown"


class OriginDeferred(RuntimeError):
    """An origin must be deferred for this run without another request."""

    def __init__(self, message: str, *, reason_code: str = "controlled_stop_unclassified") -> None:
        super().__init__(message)
        self.reason_code = reason_code if reason_code in FG2_STOP_REASON_CODES else "controlled_stop_unclassified"


class ResponseBodyTooLarge(OriginDeferred):
    """A controlled response exceeded its byte cap and its origin is deferred."""

    def __init__(self, message: str) -> None:
        super().__init__(message, reason_code="response_body_limit_exceeded")


class RunBudgetExceeded(RuntimeError):
    """The institution's approved URL or HTTP request budget was exhausted."""

    def __init__(self, message: str, *, reason_code: str = "http_budget_exhausted") -> None:
        super().__init__(message)
        self.reason_code = reason_code if reason_code in FG2_STOP_REASON_CODES else "http_budget_exhausted"


class SitemapBudgetYield(RuntimeError):
    """Sitemap traversal reached its allocation while detail capacity remains reserved."""


def _quantifier_end(pattern: str, index: int) -> int | None:
    """Return the end of a quantifier token at index without regex matching."""
    if index >= len(pattern):
        return None
    if pattern[index] in "*+?":
        return index + 1
    if pattern[index] != "{":
        return None

    cursor = index + 1
    first_digits = cursor
    while cursor < len(pattern) and pattern[cursor].isdigit():
        cursor += 1
    if cursor == first_digits:
        return None
    if cursor < len(pattern) and pattern[cursor] == ",":
        cursor += 1
        while cursor < len(pattern) and pattern[cursor].isdigit():
            cursor += 1
    return cursor + 1 if cursor < len(pattern) and pattern[cursor] == "}" else None


def _has_nested_quantified_group(pattern: str) -> bool:
    """Reject quantified groups containing a repeated atom in one linear scan."""
    groups: list[bool] = []
    in_character_class = False
    escaped = False
    index = 0

    while index < len(pattern):
        char = pattern[index]
        if escaped:
            escaped = False
            index += 1
            continue
        if char == "\\":
            escaped = True
            index += 1
            continue
        if in_character_class:
            if char == "]":
                in_character_class = False
            index += 1
            continue
        if char == "[":
            in_character_class = True
            index += 1
            continue
        if char == "(":
            groups.append(False)
            index += 2 if index + 1 < len(pattern) and pattern[index + 1] == "?" else 1
            continue
        if char == ")":
            if not groups:
                index += 1
                continue
            contains_quantifier = groups.pop()
            end = _quantifier_end(pattern, index + 1)
            if contains_quantifier and end is not None:
                return True
            if groups:
                groups[-1] = groups[-1] or contains_quantifier or end is not None
            index = end if end is not None else index + 1
            continue
        if char in "*+?":
            if groups:
                groups[-1] = True
            index += 1
            if index < len(pattern) and pattern[index] in "?+":
                index += 1
            continue
        if char == "{":
            end = _quantifier_end(pattern, index)
            if end is not None:
                if groups:
                    groups[-1] = True
                index = end
                if index < len(pattern) and pattern[index] in "?+":
                    index += 1
                continue
        index += 1

    return False


def is_safe_profile_regex(pattern: Any) -> bool:
    """Match the bounded allow-pattern checks used by FG2 runtime filtering."""
    if not isinstance(pattern, str) or len(pattern) > 200:
        return False
    unsafe = (r"\\[1-9]", r"\(\?([=!<])")
    return not _has_nested_quantified_group(pattern) and not any(
        re.search(expression, pattern) for expression in unsafe
    )


def safe_profile_regex_search(
    pattern: str,
    text: str,
    *,
    regex_module: Any = _DEFAULT_PROFILE_REGEX,
) -> tuple[bool, Any]:
    """Return (evaluated, match); no-match is distinct from a fail-closed error."""
    engine = _safe_regex if regex_module is _DEFAULT_PROFILE_REGEX else regex_module
    if engine is None:
        _report_profile_regex_issue(
            "dependency_unavailable", pattern, level=logging.ERROR
        )
        return False, None
    try:
        sample = str(text or "")[:2000]
        return True, engine.search(pattern, sample, engine.IGNORECASE, timeout=0.05)
    except TimeoutError:
        _report_profile_regex_issue("timeout", pattern, level=logging.WARNING)
        return False, None
    except Exception:
        _report_profile_regex_issue(
            "evaluation_failed", pattern, level=logging.ERROR
        )
        return False, None


def profile_gate_enabled(profile: Mapping[str, Any], gate_name: str) -> bool:
    """Read independent FG2 gates; only pipeline_enabled has a legacy alias."""
    if not isinstance(profile, Mapping):
        return False
    if gate_name == "pipeline_enabled":
        if gate_name in profile:
            return profile.get(gate_name) is True
        return profile.get("pipeline_ready") is True
    if gate_name in {"discovery_enabled", "production_enabled"}:
        return profile.get(gate_name) is True
    return False


def effective_profile_course_limit(profile: Mapping[str, Any]) -> int:
    """Apply a profile course cap without exceeding the hard FG2 URL limit."""
    configured = profile.get("max_courses_per_run") if isinstance(profile, Mapping) else None
    if configured is None:
        return FG2_LIMITS["max_urls_per_institution"]
    if isinstance(configured, bool) or not isinstance(configured, int) or configured < 1:
        raise InvalidControlledRun("profile max_courses_per_run must be a positive integer")
    return min(configured, FG2_LIMITS["max_urls_per_institution"])


def validate_fg2_profile_runtime_contract(profile: Mapping[str, Any]) -> None:
    """Reject unsupported destructive or unsafe profile settings before work starts."""
    if not isinstance(profile, Mapping):
        raise InvalidControlledRun("FG2 profile is malformed")
    if profile.get("soft_delete_before_scrape") is True:
        raise InvalidControlledRun(
            "profile soft_delete_before_scrape=true is unsupported by FG2"
        )
    effective_profile_course_limit(profile)
    duration_pattern = profile.get("duration_regex")
    if duration_pattern not in (None, ""):
        if not isinstance(duration_pattern, str) or not is_safe_profile_regex(duration_pattern):
            raise InvalidControlledRun("profile duration_regex is unsafe or malformed")
        try:
            re.compile(duration_pattern)
        except re.error as exc:
            raise InvalidControlledRun("profile duration_regex is invalid") from exc
def _canonical_source_url(url: str) -> str:
    """Canonicalize a discovery URL while retaining bounded pagination data."""
    parsed = urlsplit(url)
    kept: list[tuple[str, str]] = []
    seen: set[str] = set()
    try:
        parameters = parse_qsl(parsed.query, keep_blank_values=True, max_num_fields=20)
    except ValueError as exc:
        raise InvalidControlledRun("discovery source query is malformed") from exc
    for key, value in parameters:
        normalized_key = key.strip().lower()
        if normalized_key.startswith("utm_") or normalized_key in _TRACKING_QUERY_KEYS:
            continue
        if normalized_key not in _PAGINATION_QUERY_KEYS or normalized_key in seen:
            raise InvalidControlledRun("discovery source query is not an approved pagination parameter")
        if not value.isdecimal() or len(value) > 7:
            raise InvalidControlledRun("discovery source pagination value is malformed")
        numeric_value = int(value)
        upper_bound = 1_000_000 if normalized_key == "offset" else 1_000
        if numeric_value < 1 or numeric_value > upper_bound:
            raise InvalidControlledRun("discovery source pagination value is out of range")
        seen.add(normalized_key)
        kept.append((normalized_key, str(numeric_value)))
    kept.sort()
    return urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), parsed.path or "/", urlencode(kept), ""))


def profile_url_policy_rejection(
    url: str,
    website_url: str,
    profile: Mapping[str, Any] | None,
    *,
    approved_lot_scope: Mapping[str, Any] | set[str] | None = None,
    role: str = "course_detail",
    regex_module: Any = _DEFAULT_PROFILE_REGEX,
) -> str | None:
    """Return a stable rejection code for the URL policy shared by preflight/runtime.

    Discovery sources (sitemaps/catalog pages) are origin-checked but do not
    inherit course-detail exclusions, file extensions, or positive URL rules.
    """
    if not isinstance(url, str) or not url.strip():
        return "malformed_url"
    url = url.strip()
    profile = profile if isinstance(profile, Mapping) else {}
    if role not in {"course_detail", "sitemap_source", "catalog_source", "subresource"}:
        return "invalid_url_role"
    try:
        parsed = urlsplit(url)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
            return "unsupported_scheme"
        request_origin = _origin(url)
        website_origin = _origin(str(website_url or ""))
    except (InvalidControlledRun, TypeError, ValueError):
        return "malformed_url"

    if role in {"sitemap_source", "catalog_source"}:
        try:
            _canonical_source_url(url)
        except (InvalidControlledRun, TypeError, ValueError):
            return "unsupported_source_query"

    if request_origin != website_origin:
        if role != "subresource":
            return "outside_institution_origin"
        try:
            configured_origins = _json_list(
                profile.get("allowed_resource_origins", []), "allowed_resource_origins"
            )
        except InvalidControlledRun:
            return "invalid_profile_url_policy"
        permitted_origins = {website_origin}
        for configured in configured_origins:
            if not isinstance(configured, str) or not configured.strip():
                return "invalid_profile_url_policy"
            try:
                validate_public_url_shape(configured.strip())
                configured_parts = urlsplit(configured.strip())
                if (
                    configured_parts.path not in {"", "/"}
                    or configured_parts.query
                    or configured_parts.fragment
                ):
                    return "invalid_profile_url_policy"
                permitted_origins.add(_origin(configured.strip()))
            except (InvalidControlledRun, TypeError, ValueError):
                return "invalid_profile_url_policy"
        if request_origin not in permitted_origins:
            return "outside_institution_origin"

    policy_url = url
    policy_parsed = parsed
    if role == "course_detail":
        try:
            # Runtime discovery normalizes detail URLs before adding them to
            # the cohort. Evaluate the same identity here so query-only rules
            # cannot admit a URL that runtime later fetches without its query.
            policy_url = _normalize_url(url)
            policy_parsed = urlsplit(policy_url)
            if _origin(policy_url) != _origin(str(website_url or "")):
                return "outside_institution_origin"
        except (InvalidControlledRun, TypeError, ValueError):
            return "malformed_url"

    if approved_lot_scope is not None:
        try:
            scope_url = policy_url if role == "course_detail" else _normalize_url(url)
            if scope_url not in approved_lot_scope:
                return "outside_approved_lot"
        except (TypeError, ValueError):
            return "malformed_url"

    if role in {"sitemap_source", "catalog_source", "subresource"}:
        if role == "sitemap_source" and policy_parsed.path.lower().endswith(".xml.gz"):
            return "unsupported_compressed_sitemap"
        return None

    low_url = policy_url.lower()
    low_path = policy_parsed.path.lower()
    # URL identity normalization removes a trailing slash, but legacy profile
    # exclusions often include it (for example /pregrado/). Evaluate both
    # equivalent path spellings so the shared preflight/runtime policy keeps
    # that exclusion effective after normalization.
    exclusion_urls = {low_url}
    if policy_parsed.path != "/":
        exclusion_urls.add(
            urlunsplit((policy_parsed.scheme, policy_parsed.netloc, policy_parsed.path.rstrip("/") + "/", policy_parsed.query, "")).lower()
        )
    allowed_paths = {low_path}
    if policy_parsed.path != "/":
        allowed_paths.add(policy_parsed.path.rstrip("/").lower() + "/")
    if low_path.endswith(_NON_HTML_EXTENSIONS):
        return "non_html_extension"
    try:
        exclusions = _json_list(profile.get("exclusion_patterns", []), "exclusion_patterns")
        allowed_patterns = _json_list(profile.get("allowed_url_patterns", []), "allowed_url_patterns")
    except InvalidControlledRun:
        return "invalid_profile_url_policy"

    invalid_regex_policy = False
    for exclusion in exclusions:
        if not isinstance(exclusion, str) or not exclusion:
            return "invalid_profile_url_policy"
        if exclusion.startswith("re:"):
            pattern = exclusion[3:]
            if not is_safe_profile_regex(pattern):
                _report_profile_regex_issue(
                    "unsafe_exclusion_complexity", pattern, level=logging.WARNING
                )
                invalid_regex_policy = True
                continue
            for candidate in exclusion_urls:
                evaluated, match = safe_profile_regex_search(
                    pattern, candidate, regex_module=regex_module
                )
                if not evaluated:
                    invalid_regex_policy = True
                    break
                if match:
                    return "excluded_by_profile"
        elif any(exclusion.lower() in candidate for candidate in exclusion_urls):
            return "excluded_by_profile"

    allowed_match = False
    if allowed_patterns:
        for pattern in allowed_patterns:
            if not isinstance(pattern, str):
                continue
            if pattern.startswith("re:"):
                regex_pattern = pattern[3:]
                if not is_safe_profile_regex(regex_pattern):
                    _report_profile_regex_issue(
                        "unsafe_allow_pattern_complexity", regex_pattern, level=logging.WARNING
                    )
                    invalid_regex_policy = True
                    continue
                for candidate_path in allowed_paths:
                    evaluated, match = safe_profile_regex_search(
                        regex_pattern, candidate_path, regex_module=regex_module
                    )
                    if not evaluated:
                        invalid_regex_policy = True
                    elif match:
                        allowed_match = True
            elif any(pattern.lower() in candidate for candidate in exclusion_urls):
                allowed_match = True
        if invalid_regex_policy:
            return "invalid_profile_url_policy"
        if allowed_match:
            return None
        return "not_allowed_by_profile"
    if invalid_regex_policy:
        return "invalid_profile_url_policy"
    return None


def _origin(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise InvalidControlledRun("controlled request URL must be absolute HTTP(S)")
    if parsed.username is not None or parsed.password is not None:
        raise InvalidControlledRun("controlled request URL cannot contain userinfo")
    scheme = parsed.scheme.lower()
    host = parsed.hostname.lower()
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    try:
        port = parsed.port
    except ValueError as exc:
        raise InvalidControlledRun("controlled request URL has an invalid port") from exc
    default_port = 80 if scheme == "http" else 443
    port_suffix = f":{port}" if port is not None and port != default_port else ""
    return f"{scheme}://{host}{port_suffix}"


def _is_public_ip(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return False
    if getattr(address, "ipv4_mapped", None):
        address = address.ipv4_mapped
    return address.is_global and not (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_multicast
        or address.is_reserved
        or address.is_unspecified
    )


def validate_public_url_shape(url: str) -> tuple[str, int, bool]:
    """Validate the controlled transport's URL shape without resolving DNS."""
    parsed = urlsplit(url)
    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"} or not parsed.hostname:
        raise UnsafePublicTarget("controlled target must be absolute HTTP(S)")
    if parsed.username is not None or parsed.password is not None:
        raise UnsafePublicTarget("controlled target cannot contain userinfo")
    host = parsed.hostname.lower()
    normalized_host = host.rstrip(".")
    if (
        not normalized_host
        or "%" in host
        or normalized_host == "localhost"
        or normalized_host.endswith(".localhost")
    ):
        raise UnsafePublicTarget("controlled target hostname is not public")
    try:
        port = parsed.port
    except ValueError as exc:
        raise UnsafePublicTarget("controlled target port is invalid") from exc
    port = port if port is not None else (80 if scheme == "http" else 443)
    if port != (80 if scheme == "http" else 443):
        raise UnsafePublicTarget("controlled target port is unsupported")

    try:
        literal = ipaddress.ip_address(normalized_host)
    except ValueError:
        literal = None
    if literal is not None:
        if not _is_public_ip(str(literal)):
            raise UnsafePublicTarget("controlled target resolves to a non-public address")
        return host, port, True
    if "." not in normalized_host:
        raise UnsafePublicTarget("controlled target hostname is not fully qualified")
    return host, port, False


def public_url_resolve_entry(
    url: str,
    *,
    resolver: Callable[..., list[tuple[Any, ...]]] | None = None,
) -> str | None:
    """Resolve one controlled URL and return a curl CURLOPT_RESOLVE entry.

    All returned addresses must be globally routable. Callers apply the entry
    to a fresh, direct curl session for each HTTP hop, pinning that connection
    against DNS rebinding. A public IP literal is already pinned by the URL.
    """
    host, port, is_ip_literal = validate_public_url_shape(url)
    if is_ip_literal:
        return None

    getaddrinfo = resolver or socket.getaddrinfo
    try:
        records = getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, ValueError) as exc:
        raise UnsafePublicTarget("controlled target DNS resolution failed") from exc
    addresses: list[str] = []
    for record in records:
        try:
            address = str(record[4][0]).split("%", 1)[0]
        except (IndexError, TypeError):
            raise UnsafePublicTarget("controlled target DNS response is invalid")
        if not _is_public_ip(address):
            raise UnsafePublicTarget("controlled target resolves to a non-public address")
        if address not in addresses:
            addresses.append(address)
    if not addresses:
        raise UnsafePublicTarget("controlled target DNS response is empty")

    pinned_addresses = ",".join(
        f"[{address}]" if ":" in address else address
        for address in addresses
    )
    return f"{host}:{port}:{pinned_addresses}"


# StudIAMatch-Docs: .context/componentes/pipeline.md#primera-corrida-fg2-acotada
def validate_public_request_url(
    url: str,
    *,
    expected_origin: str | None = None,
    resolver: Callable[..., list[tuple[Any, ...]]] | None = None,
) -> tuple[str, str | None]:
    """Validate a request hop and return its origin plus the DNS pin to use."""
    origin = _origin(url)
    if expected_origin is not None and origin != _origin(expected_origin):
        raise UnsafePublicTarget("request hop changed the approved origin")
    return origin, public_url_resolve_entry(url, resolver=resolver)


def validate_public_redirect_target(
    current_url: str,
    location: str,
    *,
    expected_origin: str | None = None,
    resolver: Callable[..., list[tuple[Any, ...]]] | None = None,
) -> tuple[str, str | None]:
    """Validate and pin a redirect hop before the caller starts its next request."""
    if not isinstance(location, str) or not location.strip():
        raise UnsafePublicTarget("redirect target is empty")
    try:
        target = _canonical_request_url(urljoin(current_url, location.strip()))
    except (TypeError, ValueError) as exc:
        raise UnsafePublicTarget("redirect target is malformed") from exc
    origin, resolve_entry = validate_public_request_url(
        target,
        expected_origin=expected_origin,
        resolver=resolver,
    )
    return target, resolve_entry


def _origin_digest(origin: str) -> str:
    """Return a non-reversible key for sharing source pacing without storing hosts."""
    return hashlib.sha256(origin.encode("utf-8")).hexdigest()


def _canonical_request_url(url: str) -> str:
    parsed = urlsplit(url)
    origin = _origin(url)
    netloc = origin.split("://", 1)[1]
    return urlunsplit((parsed.scheme.lower(), netloc, parsed.path or "/", parsed.query, ""))


def _approved_scope_url(url: str) -> str:
    """Match the harvester's URL identity without discarding stored URL values."""
    return _normalize_url(url)


def profile_seed_role(mode: str, url: str) -> str:
    """Classify a configured seed as a course identity or a discovery source."""
    if mode == "hardcoded_urls":
        return "course_detail"
    if mode == "sitemap_bfs":
        path = urlsplit(str(url or "")).path.lower()
        if path.endswith((".xml", ".xml.gz")) or "sitemap" in path:
            return "sitemap_source"
        # Legacy profiles used page seeds with sitemap_bfs. Those pages are
        # discovery sources and must not inherit course-detail exclusions.
        return "catalog_source"
    if mode in {"paginated_catalog", "catalog_link_extraction"}:
        return "catalog_source"
    return "invalid_url_role"


def _header(headers: Any, name: str) -> str | None:
    if not headers:
        return None
    wanted = name.lower()
    try:
        for key, value in headers.items():
            if str(key).lower() == wanted:
                return str(value).strip()
    except AttributeError:
        return None
    return None


def parse_retry_after(value: str | None, now: datetime) -> int | float | None:
    """Parse RFC Retry-After seconds/date; invalid values return None."""
    if not value:
        return None
    value = str(value).strip()
    if re.fullmatch(r"[0-9]+", value):
        # Values beyond the approved wait are represented as infinity. This
        # avoids Python's integer digit cap and ensures the caller defers them.
        normalized = value.lstrip("0") or "0"
        if len(normalized) > 18:
            return math.inf
        return int(normalized)
    try:
        parsed = parsedate_to_datetime(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        return max(0.0, (parsed - now).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return None


class FG2RequestBudget:
    """Serializes and accounts for every outbound request made by one institution."""

    def __init__(
        self,
        *,
        max_unique_urls: int = FG2_LIMITS["max_urls_per_institution"],
        max_http_requests: int = FG2_LIMITS["max_http_requests_per_institution"],
        min_interval_seconds: float = FG2_LIMITS["min_request_interval_seconds"],
        max_retry_after_seconds: float = FG2_LIMITS["max_retry_after_seconds"],
        max_attempts_per_url: int = FG2_LIMITS["max_attempts_per_url"],
        max_redirects: int = 5,
        detail_redirect_reserve: int = 1,
        allowed_urls: tuple[str, ...] | list[str] | None = None,
        allowed_source_urls: tuple[str, ...] | list[str] | None = None,
        allowed_resource_origins: tuple[str, ...] | list[str] | None = None,
        origin_state: Mapping[str, Mapping[str, Any]] | None = None,
        on_origin_state_change: Callable[[str, float | None, str | None], Any] | None = None,
        request_preparer: Callable[[str], Any] | None = None,
        requester: Callable[[Any, str, Any, str, int], Any] | None = None,
        url_validator: Callable[[str, str], str | None] | None = None,
        monotonic: Callable[[], float] | None = None,
        sleeper: Callable[[float], Any] | None = None,
        utcnow: Callable[[], datetime] | None = None,
    ) -> None:
        if max_unique_urls < 1 or max_http_requests < 1 or max_attempts_per_url < 1:
            raise ValueError("request limits must be positive")
        if (
            min_interval_seconds < 0
            or max_retry_after_seconds < 0
            or max_redirects < 0
            or detail_redirect_reserve < 0
        ):
            raise ValueError("request delays and redirects cannot be negative")
        if (request_preparer is None) != (requester is None):
            raise ValueError("controlled request preparation and sender must be configured together")
        self.max_unique_urls = max_unique_urls
        self.max_http_requests = max_http_requests
        self.min_interval_seconds = float(min_interval_seconds)
        self.max_retry_after_seconds = float(max_retry_after_seconds)
        self.max_attempts_per_url = max_attempts_per_url
        self.max_redirects = max_redirects
        self.detail_redirect_reserve = min(detail_redirect_reserve, max_redirects)
        self._detail_reserved_unique_urls = min(1 + self.detail_redirect_reserve, max_unique_urls)
        self._detail_reserved_http_requests = min(
            max_http_requests,
            max_attempts_per_url * (1 + self.detail_redirect_reserve),
        )
        self.allowed_urls = (
            {_approved_scope_url(value) for value in allowed_urls}
            if allowed_urls is not None
            else None
        )
        self.allowed_source_urls = (
            {_canonical_request_url(value) for value in allowed_source_urls}
            if allowed_source_urls is not None
            else None
        )
        self.allowed_resource_origins = (
            {_origin(value) for value in allowed_resource_origins}
            if allowed_resource_origins is not None
            else {
                _origin(value)
                for value in tuple(allowed_urls or ()) + tuple(allowed_source_urls or ())
            }
        )
        self._monotonic = monotonic or __import__("time").monotonic
        self._sleep = sleeper or asyncio.sleep
        self._utcnow = utcnow or (lambda: datetime.now(timezone.utc))
        self._semaphores: dict[str, asyncio.Semaphore] = {}
        self._state_lock = asyncio.Lock()
        self._last_started: dict[str, float] = {}
        self._unique_urls: set[str] = set()
        self._blocked_origins: set[str] = set()
        self._deferred_origins: set[str] = set()
        self._on_origin_state_change = on_origin_state_change
        self._request_preparer = request_preparer
        self._requester = requester
        self._url_validator = url_validator
        for digest, state in (origin_state or {}).items():
            if not _SHA256.fullmatch(str(digest)) or not isinstance(state, Mapping):
                raise ValueError("invalid persisted origin state")
            last_started = state.get("last_started_monotonic")
            if last_started is not None:
                if isinstance(last_started, bool) or not isinstance(last_started, (int, float)):
                    raise ValueError("invalid persisted origin start time")
                if not math.isfinite(float(last_started)) or float(last_started) < 0:
                    raise ValueError("invalid persisted origin start time")
                self._last_started[str(digest)] = float(last_started)
            stop_reason = state.get("stop_reason")
            if stop_reason == "blocked":
                self._blocked_origins.add(str(digest))
            elif stop_reason == "deferred":
                self._deferred_origins.add(str(digest))
            elif stop_reason is not None:
                raise ValueError("invalid persisted origin stop reason")
        self._run_exhausted = False
        self.http_requests = 0

    @property
    def unique_urls(self) -> tuple[str, ...]:
        return tuple(sorted(self._unique_urls))

    def snapshot(self) -> dict[str, int]:
        return {"http_requests": self.http_requests, "unique_urls": len(self._unique_urls)}

    def _semaphore(self, origin: str) -> asyncio.Semaphore:
        if origin not in self._semaphores:
            self._semaphores[origin] = asyncio.Semaphore(1)
        return self._semaphores[origin]

    def _publish_origin_state(self, digest: str) -> None:
        if not self._on_origin_state_change:
            return
        stop_reason = (
            "blocked" if digest in self._blocked_origins
            else "deferred" if digest in self._deferred_origins
            else None
        )
        self._on_origin_state_change(digest, self._last_started.get(digest), stop_reason)

    async def _defer(self, origin: str) -> None:
        digest = _origin_digest(origin)
        async with self._state_lock:
            if digest not in self._blocked_origins:
                self._deferred_origins.add(digest)
            self._publish_origin_state(digest)

    async def _reserve_unique_url(self, canonical: str, origin: str, *, request_kind: str) -> None:
        digest = _origin_digest(origin)
        async with self._state_lock:
            if digest in self._blocked_origins:
                raise SourceBlocked("origin stopped after HTTP 403/429", reason_code="origin_previously_blocked")
            if digest in self._deferred_origins:
                raise OriginDeferred("origin deferred for this run", reason_code="origin_previously_deferred")
            if self._run_exhausted:
                raise RunBudgetExceeded("institution HTTP budget exhausted", reason_code="http_budget_exhausted")
            if request_kind == "subresource":
                # Browser assets/API reads consume HTTP attempts, but do not
                # consume one of the ten approved course/source URL slots.
                return
            if canonical not in self._unique_urls:
                sitemap_limit = self.max_unique_urls - self._detail_reserved_unique_urls
                if request_kind in {"sitemap", "catalog_source"} and len(self._unique_urls) >= sitemap_limit:
                    raise SitemapBudgetYield("source URL allocation reached; detail URL capacity remains reserved")
                if len(self._unique_urls) >= self.max_unique_urls:
                    self._run_exhausted = True
                    raise RunBudgetExceeded("institution unique URL budget exhausted", reason_code="url_budget_exhausted")
                self._unique_urls.add(canonical)

    async def _one_request(
        self,
        session: Any,
        url: str,
        *,
        impersonate: str,
        timeout: int,
        request_kind: str,
    ):
        origin = _origin(url)
        digest = _origin_digest(origin)
        async with self._semaphore(origin):
            if digest in self._blocked_origins:
                raise SourceBlocked("origin stopped after HTTP 403/429", reason_code="origin_previously_blocked")
            if digest in self._deferred_origins:
                raise OriginDeferred("origin deferred for this run", reason_code="origin_previously_deferred")
            if self._run_exhausted:
                raise RunBudgetExceeded("institution HTTP budget exhausted", reason_code="http_budget_exhausted")

            delay = max(
                0.0,
                self._last_started.get(digest, float("-inf"))
                + self.min_interval_seconds
                - self._monotonic(),
            )
            if delay:
                await self._sleep(delay)

            try:
                prepared_request = (
                    self._request_preparer(url)
                    if self._request_preparer is not None
                    else None
                )
            except UnsafePublicTarget as exc:
                await self._defer(origin)
                raise OriginDeferred(
                    "controlled target failed the public-address guard",
                    reason_code="public_address_guard",
                ) from exc

            async with self._state_lock:
                if digest in self._blocked_origins:
                    raise SourceBlocked("origin stopped after HTTP 403/429", reason_code="origin_previously_blocked")
                if digest in self._deferred_origins:
                    raise OriginDeferred("origin deferred for this run", reason_code="origin_previously_deferred")
                if self._run_exhausted or self.http_requests >= self.max_http_requests:
                    self._run_exhausted = True
                    raise RunBudgetExceeded("institution HTTP budget exhausted", reason_code="http_budget_exhausted")
                sitemap_http_limit = self.max_http_requests - self._detail_reserved_http_requests
                if request_kind in {"sitemap", "catalog_source"} and self.http_requests >= sitemap_http_limit:
                    raise SitemapBudgetYield("source HTTP allocation reached; detail request capacity remains reserved")
                self.http_requests += 1
                self._last_started[digest] = self._monotonic()
                # Persist before the outbound call so the next institution process
                # inherits both the pacing mark and the fail-closed stop state.
                self._publish_origin_state(digest)

            try:
                if self._requester is not None:
                    response = await self._requester(
                        session,
                        url,
                        prepared_request,
                        impersonate,
                        timeout,
                    )
                else:
                    if prepared_request:
                        raise UnsafePublicTarget("controlled transport cannot apply DNS pinning")
                    response = await session.get(
                        url,
                        impersonate=impersonate,
                        timeout=timeout,
                        allow_redirects=False,
                    )
            except UnsafePublicTarget as exc:
                await self._defer(origin)
                raise OriginDeferred(
                    "controlled target could not be pinned",
                    reason_code="request_pinning_unavailable",
                ) from exc
            except SourceBlocked:
                async with self._state_lock:
                    self._blocked_origins.add(digest)
                    self._publish_origin_state(digest)
                raise
            except OriginDeferred:
                await self._defer(origin)
                raise
            except Exception as exc:
                return None, exc

            if getattr(response, "status_code", None) in {403, 429}:
                async with self._state_lock:
                    self._blocked_origins.add(digest)
                    self._publish_origin_state(digest)
            return response, None

    async def get(
        self,
        session: Any,
        url: str,
        *,
        allowed_origin: str | None = None,
        impersonate: str = "chrome110",
        timeout: int = 25,
        request_kind: str = "detail",
    ) -> Any:
        """GET with explicit redirect accounting, pacing, retry and stop rules."""
        if request_kind not in {"detail", "sitemap", "catalog_source", "subresource"}:
            raise InvalidControlledRun("controlled request kind is unsupported")
        current = _canonical_request_url(url)
        origin = _origin(current)
        permitted_origin = _origin(allowed_origin) if allowed_origin else origin
        if origin != permitted_origin:
            raise InvalidControlledRun("initial request is outside the preflighted origin")
        if self._url_validator is not None:
            rejection = self._url_validator(current, request_kind)
            if rejection:
                raise InvalidControlledRun("request URL rejected by shared FG2 policy")
        if request_kind == "subresource" and origin not in self.allowed_resource_origins:
            raise InvalidControlledRun("browser resource origin is outside the reviewed profile")
        if request_kind == "detail" and self.allowed_urls is not None:
            if urlsplit(current).query:
                raise InvalidControlledRun("reviewed FG2 requests cannot contain query data")
            if _approved_scope_url(current) not in self.allowed_urls:
                raise InvalidControlledRun("request URL is outside the reviewed FG2 lot")
        if request_kind in {"sitemap", "catalog_source"} and self.allowed_source_urls is not None:
            if current not in self.allowed_source_urls:
                raise InvalidControlledRun("discovery source is outside the preflighted profile seeds")
        requested_url = current
        redirect_hops: list[dict[str, Any]] = []
        await self._reserve_unique_url(current, permitted_origin, request_kind=request_kind)
        redirects = 0

        while True:
            response = None
            for attempt in range(1, self.max_attempts_per_url + 1):
                response, error = await self._one_request(
                    session,
                    current,
                    impersonate=impersonate,
                    timeout=timeout,
                    request_kind=request_kind,
                )
                if error is not None:
                    if attempt == self.max_attempts_per_url:
                        await self._defer(permitted_origin)
                        raise OriginDeferred(
                            "transient request failed; origin deferred",
                            reason_code="transient_transport_exhausted",
                        ) from error
                    await self._sleep(min(5.0 * (2 ** (attempt - 1)), self.max_retry_after_seconds))
                    continue

                status = getattr(response, "status_code", None)
                if status in {403, 429}:
                    raise SourceBlocked(f"origin stopped after HTTP {status}", reason_code=f"source_blocked_{status}")
                if status in _TRANSIENT:
                    if attempt == self.max_attempts_per_url:
                        await self._defer(permitted_origin)
                        raise OriginDeferred(
                            "transient HTTP status exhausted per-URL attempts",
                            reason_code="transient_http_exhausted",
                        )
                    retry_after = parse_retry_after(_header(getattr(response, "headers", {}), "retry-after"), self._utcnow())
                    if retry_after is not None and retry_after > self.max_retry_after_seconds:
                        await self._defer(permitted_origin)
                        raise OriginDeferred(
                            "Retry-After exceeds the approved maximum",
                            reason_code="retry_after_exceeds_limit",
                        )
                    delay = retry_after if retry_after is not None else min(
                        5.0 * (2 ** (attempt - 1)), self.max_retry_after_seconds
                    )
                    await self._sleep(delay)
                    continue
                break

            status = getattr(response, "status_code", None)
            location = _header(getattr(response, "headers", {}), "location")
            if status not in _REDIRECTS or not location:
                try:
                    response._fg2_redirect_observation = {
                        "schema_version": 2,
                        "requested_url_sha256": url_sha256(requested_url),
                        "final_url_sha256": url_sha256(current),
                        "requested_identity_url_sha256": url_sha256(_normalize_url(requested_url)),
                        "final_identity_url_sha256": url_sha256(_normalize_url(current)),
                        "hops": redirect_hops,
                    }
                except Exception:
                    # Ordinary harvesting remains available for response types
                    # that disallow attributes; alias coverage will fail closed.
                    pass
                return response
            if redirects >= self.max_redirects:
                close = getattr(response, "close", None)
                if callable(close):
                    close()
                await self._defer(permitted_origin)
                raise OriginDeferred("redirect limit exceeded", reason_code="redirect_limit_exceeded")
            target = _canonical_request_url(urljoin(current, location))
            if _origin(target) != permitted_origin:
                close = getattr(response, "close", None)
                if callable(close):
                    close()
                await self._defer(permitted_origin)
                raise OriginDeferred("cross-origin redirect rejected", reason_code="cross_origin_redirect")
            if self._url_validator is not None:
                rejection = self._url_validator(target, request_kind)
                if rejection:
                    close = getattr(response, "close", None)
                    if callable(close):
                        close()
                    await self._defer(permitted_origin)
                    raise OriginDeferred(
                        "redirect target rejected by shared FG2 policy",
                        reason_code="shared_url_policy_rejected",
                    )
            if self.allowed_urls is not None and request_kind == "detail" and urlsplit(target).query:
                close = getattr(response, "close", None)
                if callable(close):
                    close()
                await self._defer(permitted_origin)
                raise OriginDeferred(
                    "redirect query is outside the reviewed FG2 lot",
                    reason_code="reviewed_query_rejected",
                )
            if self.allowed_urls is not None and request_kind == "detail" and _approved_scope_url(target) not in self.allowed_urls:
                close = getattr(response, "close", None)
                if callable(close):
                    close()
                await self._defer(permitted_origin)
                raise OriginDeferred(
                    "redirect target is outside the reviewed FG2 lot",
                    reason_code="reviewed_lot_url_rejected",
                )
            redirect_hops.append({
                "from_url_sha256": url_sha256(current),
                "status_code": status,
                "location_sha256": hashlib.sha256(location.encode("utf-8")).hexdigest(),
                "to_url_sha256": url_sha256(target),
            })
            close = getattr(response, "close", None)
            if callable(close):
                close()
            await self._reserve_unique_url(target, permitted_origin, request_kind=request_kind)
            current = target
            redirects += 1


def _valid_uuid(value: Any) -> bool:
    return isinstance(value, str) and bool(_UUID.fullmatch(value))


def _valid_sha256(value: Any) -> bool:
    return isinstance(value, str) and bool(_SHA256.fullmatch(value))


@dataclass(frozen=True)
class FG2CohortManifest:
    """Immutable input contract shared by controlled FG2 downstream jobs."""

    payload: dict[str, Any]

    @classmethod
    def load(
        cls,
        path: str | Path,
        *,
        expected_sha256: str | None = None,
        expected_run_id: str | None = None,
        expected_run_attempt: int | None = None,
        expected_source_sha: str | None = None,
        expected_approved_lot_reference: str | None = None,
        expected_approved_lot_sha256: str | None = None,
        expected_approved_lot_selection: str | None = None,
        allow_empty: bool = False,
    ) -> "FG2CohortManifest":
        source = Path(path)
        try:
            raw = source.read_bytes()
            payload = json.loads(raw)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise InvalidControlledRun("cohort manifest is missing or invalid JSON") from exc
        if expected_sha256 is not None and hashlib.sha256(raw).hexdigest() != expected_sha256.lower():
            raise InvalidControlledRun("cohort manifest digest mismatch")
        return cls.from_payload(
            payload,
            expected_run_id=expected_run_id,
            expected_run_attempt=expected_run_attempt,
            expected_source_sha=expected_source_sha,
            expected_approved_lot_reference=expected_approved_lot_reference,
            expected_approved_lot_sha256=expected_approved_lot_sha256,
            expected_approved_lot_selection=expected_approved_lot_selection,
            allow_empty=allow_empty,
        )

    @classmethod
    def from_payload(
        cls,
        payload: Any,
        *,
        expected_run_id: str | None = None,
        expected_run_attempt: int | None = None,
        expected_source_sha: str | None = None,
        expected_approved_lot_reference: str | None = None,
        expected_approved_lot_sha256: str | None = None,
        expected_approved_lot_selection: str | None = None,
        allow_empty: bool = False,
    ) -> "FG2CohortManifest":
        if not isinstance(payload, dict) or payload.get("schema_version") != 1:
            raise InvalidControlledRun("unsupported cohort manifest schema")
        if not isinstance(payload.get("run_id"), str) or not payload["run_id"].isdigit():
            raise InvalidControlledRun("invalid workflow run id")
        if not isinstance(payload.get("run_attempt"), int) or payload["run_attempt"] < 1:
            raise InvalidControlledRun("invalid workflow run attempt")
        if not isinstance(payload.get("source_sha"), str) or not _SOURCE_SHA.fullmatch(payload["source_sha"]):
            raise InvalidControlledRun("invalid source SHA")
        if expected_run_id is not None and payload["run_id"] != str(expected_run_id):
            raise InvalidControlledRun("cohort manifest run id mismatch")
        if expected_run_attempt is not None and payload["run_attempt"] != int(expected_run_attempt):
            raise InvalidControlledRun("cohort manifest run attempt mismatch")
        if expected_source_sha is not None and payload["source_sha"] != expected_source_sha.lower():
            raise InvalidControlledRun("cohort manifest source SHA mismatch")
        if (
            expected_approved_lot_reference is not None
            and payload.get("approved_lot_reference") != expected_approved_lot_reference
        ):
            raise InvalidControlledRun("cohort manifest approved-lot reference mismatch")
        if (
            expected_approved_lot_sha256 is not None
            and payload.get("approved_lot_sha256") != expected_approved_lot_sha256.lower()
        ):
            raise InvalidControlledRun("cohort manifest approved-lot digest mismatch")
        selection_mode = payload.get("approved_lot_selection", "rotation_prefix")
        if selection_mode not in FG2_APPROVED_LOT_SELECTION_MODES:
            raise InvalidControlledRun("cohort manifest approved-lot selection is unsupported")
        if expected_approved_lot_selection is not None and selection_mode != expected_approved_lot_selection:
            raise InvalidControlledRun("cohort manifest approved-lot selection mismatch")
        payload["approved_lot_selection"] = selection_mode
        alias_decision_sha = payload.get("scheduled_alias_decisions_sha256")
        if alias_decision_sha is not None and not _valid_sha256(alias_decision_sha):
            raise InvalidControlledRun("scheduled alias decision manifest digest is invalid")
        if payload.get("limits") != FG2_LIMITS:
            raise InvalidControlledRun("cohort manifest limits differ from the approved candidate")
        recovery_source = payload.get("recovery_source")
        if recovery_source is not None:
            required_recovery_fields = {
                "run_id", "run_attempt", "source_sha", "workflow_id", "artifact_id",
                "artifact_sha256", "manifest_sha256", "approved_lot_reference",
                "approved_lot_sha256", "mode", "source_summary", "row_evidence",
                "excluded_courses",
            }
            if not isinstance(recovery_source, dict) or set(recovery_source) != required_recovery_fields:
                raise InvalidControlledRun("recovery manifest provenance is malformed")
            source_run_id = recovery_source.get("run_id")
            source_attempt = recovery_source.get("run_attempt")
            source_sha = recovery_source.get("source_sha")
            if (
                not isinstance(source_run_id, str)
                or not source_run_id.isdigit()
                or source_run_id == payload.get("run_id")
                or isinstance(source_attempt, bool)
                or not isinstance(source_attempt, int)
                or source_attempt < 1
                or not isinstance(source_sha, str)
                or not _SOURCE_SHA.fullmatch(source_sha)
                or source_sha == payload.get("source_sha")
            ):
                raise InvalidControlledRun("recovery source identity is invalid or aliases the current run")
            if (
                isinstance(recovery_source.get("workflow_id"), bool)
                or not isinstance(recovery_source.get("workflow_id"), int)
                or recovery_source["workflow_id"] <= 0
                or not isinstance(recovery_source.get("artifact_id"), str)
                or not recovery_source["artifact_id"].isdigit()
                or any(
                    not _valid_sha256(recovery_source.get(field))
                    for field in ("artifact_sha256", "manifest_sha256", "approved_lot_sha256")
                )
                or not isinstance(recovery_source.get("approved_lot_reference"), str)
                or not _APPROVED_REFERENCE.fullmatch(recovery_source["approved_lot_reference"])
                or recovery_source.get("mode") != "enrichment_sync_only"
            ):
                raise InvalidControlledRun("recovery source artifact binding is invalid")
            excluded_courses = recovery_source.get("excluded_courses")
            if not isinstance(excluded_courses, list):
                raise InvalidControlledRun("recovery exclusions are malformed")
            excluded_course_ids: set[str] = set()
            excluded_staging_ids: set[str] = set()
            for excluded in excluded_courses:
                if (
                    not isinstance(excluded, dict)
                    or set(excluded) != {"course_id", "staging_id", "reason"}
                    or not _valid_uuid(excluded.get("course_id"))
                    or not _valid_uuid(excluded.get("staging_id"))
                    or excluded.get("reason") != "outside_approved_recovery_scope"
                ):
                    raise InvalidControlledRun("recovery exclusion is invalid")
                course_id = excluded["course_id"].lower()
                staging_id = excluded["staging_id"].lower()
                if course_id in excluded_course_ids or staging_id in excluded_staging_ids:
                    raise InvalidControlledRun("recovery exclusion contains duplicate identities")
                excluded_course_ids.add(course_id)
                excluded_staging_ids.add(staging_id)
            if (
                excluded_course_ids != {FG2_POST272_RECOVERY_EXCLUDED_COURSE_ID}
                or excluded_staging_ids != {
                    FG2_POST272_RECOVERY_COURSE_STAGING_IDS[
                        FG2_POST272_RECOVERY_EXCLUDED_COURSE_ID
                    ]
                }
                or not isinstance(recovery_source.get("source_summary"), dict)
                or set(recovery_source["source_summary"]) != set(FG2_POST272_RECOVERY_SOURCE_SUMMARY)
                or recovery_source["source_summary"].get("result") != "deferred"
                or any(
                    isinstance(recovery_source["source_summary"].get(field), bool)
                    or not isinstance(recovery_source["source_summary"].get(field), int)
                    or recovery_source["source_summary"][field] != expected
                    for field, expected in FG2_POST272_RECOVERY_SOURCE_SUMMARY.items()
                    if field != "result"
                )
                or any(
                    recovery_source.get(field) != expected
                    for field, expected in FG2_POST272_RECOVERY_SOURCE.items()
                )
            ):
                raise InvalidControlledRun("recovery provenance or exclusion differs from the pinned #272 source")
        lot_reference = payload.get("approved_lot_reference")
        lot_digest = payload.get("approved_lot_sha256")
        if lot_reference is not None or lot_digest is not None:
            if (
                not isinstance(lot_reference, str)
                or not _APPROVED_REFERENCE.fullmatch(lot_reference)
                or not _valid_sha256(lot_digest)
            ):
                raise InvalidControlledRun("cohort manifest approved-lot binding is invalid")
        elif selection_mode != "rotation_prefix":
            raise InvalidControlledRun("cohort manifest selection mode requires an approved lot binding")

        institutions = payload.get("institutions")
        if not isinstance(institutions, list) or not institutions or len(institutions) > 10:
            raise InvalidControlledRun("cohort institution set must contain 1..10 entries")
        institution_ids: set[str] = set()
        institution_results: dict[str, str] = {}
        for item in institutions:
            if not isinstance(item, dict) or not _valid_uuid(item.get("institution_id")):
                raise InvalidControlledRun("invalid institution id in cohort manifest")
            institution_id = item["institution_id"].lower()
            if institution_id in institution_ids:
                raise InvalidControlledRun("duplicate institution in cohort manifest")
            institution_ids.add(institution_id)
            institution_results[institution_id] = item.get("result")
            if not _valid_sha256(item.get("profile_sha256")) or not _valid_sha256(item.get("seed_sha256")):
                raise InvalidControlledRun("invalid profile or seed digest")
            if isinstance(item.get("http_requests"), bool) or not isinstance(item.get("http_requests"), int) or not 0 <= item["http_requests"] <= FG2_LIMITS["max_http_requests_per_institution"]:
                raise InvalidControlledRun("institution HTTP count is outside its budget")
            if isinstance(item.get("unique_urls"), bool) or not isinstance(item.get("unique_urls"), int) or not 0 <= item["unique_urls"] <= FG2_LIMITS["max_urls_per_institution"]:
                raise InvalidControlledRun("institution URL count is outside its budget")
            if item.get("result") not in {"preflight_passed", "complete", "partial", "no_op", "blocked", "deferred", "failed", "resumed"}:
                raise InvalidControlledRun("invalid institution result")
            result_reason = item.get("result_reason")
            if result_reason is not None and result_reason not in {
                "successful_fetch_no_new_course_rows",
                "protected_staging_rows_only",
                "identity_conflicts_without_actionable_rows",
                "protected_or_ambiguous_rows_skipped",
                "successful_refresh_content_unchanged",
                "no_successful_discovery_evidence",
            }:
                raise InvalidControlledRun("invalid institution result reason")
            if item.get("result") in {"complete", "no_op"} and (
                isinstance(item.get("http_requests"), bool)
                or not isinstance(item.get("http_requests"), int)
                or item.get("http_requests", 0) < 1
                or isinstance(item.get("unique_urls"), bool)
                or not isinstance(item.get("unique_urls"), int)
                or item.get("unique_urls", 0) < 1
            ):
                raise InvalidControlledRun(
                    "successful source outcome requires HTTP and URL progress"
                )
            if item.get("result") == "no_op" and (
                result_reason not in {
                    "successful_fetch_no_new_course_rows",
                    "successful_refresh_content_unchanged",
                }
            ):
                raise InvalidControlledRun("NOOP must include a justified successful-fetch reason")
            stop = item.get("stop")
            if stop is not None:
                if (
                    item.get("result") not in {"blocked", "deferred"}
                    or not isinstance(stop, dict)
                    or set(stop) != {"phase", "reason_code"}
                    or not isinstance(stop.get("phase"), str)
                    or stop.get("phase") not in FG2_STOP_PHASES
                    or not isinstance(stop.get("reason_code"), str)
                    or stop.get("reason_code") not in FG2_STOP_REASON_CODES
                ):
                    raise InvalidControlledRun("invalid controlled institution stop diagnostic")

        origin_state = payload.get("origin_state", {})
        if not isinstance(origin_state, dict):
            raise InvalidControlledRun("invalid shared source-origin state")
        for digest, state in origin_state.items():
            if not _valid_sha256(digest) or not isinstance(state, dict):
                raise InvalidControlledRun("invalid shared source-origin state")
            last_started = state.get("last_started_monotonic")
            if last_started is not None:
                if isinstance(last_started, bool) or not isinstance(last_started, (int, float)):
                    raise InvalidControlledRun("invalid shared source-origin start time")
                if not math.isfinite(float(last_started)) or float(last_started) < 0:
                    raise InvalidControlledRun("invalid shared source-origin start time")
            if state.get("stop_reason") not in {None, "blocked", "deferred"}:
                raise InvalidControlledRun("invalid shared source-origin stop reason")
            if state.get("stop_reason") == "blocked" and last_started is None:
                raise InvalidControlledRun("source origin cannot be blocked before an HTTP request")

        entries = payload.get("entries")
        if not isinstance(entries, list) or (not entries and not allow_empty):
            raise InvalidControlledRun("controlled cohort is empty")
        discovery_rows = payload.get("discovery_rows", [])
        if not isinstance(discovery_rows, list):
            raise InvalidControlledRun("invalid controlled discovery-row list")
        discovery_ids: set[str] = set()
        for row in discovery_rows:
            if not isinstance(row, dict):
                raise InvalidControlledRun("invalid controlled discovery row")
            institution_id = row.get("institution_id")
            staging_id = row.get("staging_id")
            if not _valid_uuid(institution_id) or institution_id.lower() not in institution_ids:
                raise InvalidControlledRun("discovery row institution is outside the frozen cohort")
            if not _valid_uuid(staging_id) or staging_id.lower() in discovery_ids:
                raise InvalidControlledRun("invalid or duplicate controlled discovery-row id")
            if not _valid_sha256(row.get("url_sha256")):
                raise InvalidControlledRun("controlled discovery-row URL digest is invalid")
            initial_status = row.get("initial_status")
            if row.get("kind") not in {"new_discovery", "refresh_existing"}:
                raise InvalidControlledRun("invalid controlled discovery-row classification")
            course_id = row.get("course_id")
            if course_id is not None and not _valid_uuid(course_id):
                raise InvalidControlledRun("invalid controlled discovery course id")
            if (row["kind"] == "refresh_existing") != (course_id is not None):
                raise InvalidControlledRun("controlled discovery classification does not match its course reference")
            if initial_status == "processed":
                if row["kind"] != "refresh_existing" or not _valid_sha256(row.get("content_sha256")):
                    raise InvalidControlledRun("processed refresh discovery must bind its course and prior content hash")
            elif initial_status != "discovered":
                raise InvalidControlledRun("controlled discovery row has an unsupported initial status")
            discovery_ids.add(staging_id.lower())

        entry_ids: set[str] = set()
        urls_by_institution: dict[str, set[str]] = {}
        counts_by_institution: dict[str, int] = {}
        for entry in entries:
            if not isinstance(entry, dict):
                raise InvalidControlledRun("invalid cohort entry")
            institution_id = entry.get("institution_id")
            staging_id = entry.get("staging_id")
            if not _valid_uuid(institution_id) or institution_id.lower() not in institution_ids:
                raise InvalidControlledRun("entry institution is outside the frozen cohort")
            if not _valid_uuid(staging_id) or staging_id.lower() in entry_ids:
                raise InvalidControlledRun("invalid or duplicate staging id")
            if not _valid_sha256(entry.get("url_sha256")) or not _valid_sha256(entry.get("content_sha256")):
                raise InvalidControlledRun("invalid URL or content digest")
            if "cleansed_url_sha256" in entry and not _valid_sha256(entry.get("cleansed_url_sha256")):
                raise InvalidControlledRun("invalid cleansed URL digest")
            if entry.get("kind") not in {"new_discovery", "refresh_existing"}:
                raise InvalidControlledRun("invalid URL classification")
            course_id = entry.get("course_id")
            if course_id is not None and not _valid_uuid(course_id):
                raise InvalidControlledRun("invalid existing course id")
            if (entry["kind"] == "refresh_existing") != (course_id is not None):
                raise InvalidControlledRun("cohort classification does not match its course reference")
            entry_ids.add(staging_id.lower())
            key = institution_id.lower()
            if not allow_empty and institution_results.get(key) not in {"complete", "partial", "blocked", "deferred", "resumed"}:
                raise InvalidControlledRun("institution result is not eligible for downstream work")
            urls_by_institution.setdefault(key, set()).add(entry["url_sha256"])
            counts_by_institution[key] = counts_by_institution.get(key, 0) + 1
        for institution_id, count in counts_by_institution.items():
            if count > FG2_LIMITS["max_urls_per_institution"]:
                raise InvalidControlledRun("institution cohort exceeds the approved URL cap")
            if len(urls_by_institution[institution_id]) != count:
                raise InvalidControlledRun("duplicate URL hash in institution cohort")
        blockers = payload.get("blocked_staging_rows", [])
        if not isinstance(blockers, list):
            raise InvalidControlledRun("invalid historical staging blocker list")
        blocker_ids: set[str] = set()
        for blocker in blockers:
            if not isinstance(blocker, dict):
                raise InvalidControlledRun("invalid historical staging blocker")
            institution_id = blocker.get("institution_id")
            staging_id = blocker.get("staging_id")
            if not _valid_uuid(institution_id) or institution_id.lower() not in institution_ids:
                raise InvalidControlledRun("historical blocker institution is outside the frozen cohort")
            if not _valid_uuid(staging_id) or staging_id.lower() in blocker_ids or staging_id.lower() in entry_ids:
                raise InvalidControlledRun("invalid or duplicate historical staging blocker id")
            if not _valid_sha256(blocker.get("url_sha256")):
                raise InvalidControlledRun("historical blocker URL digest is invalid")
            content_sha = blocker.get("content_sha256")
            if content_sha is not None and not _valid_sha256(content_sha):
                raise InvalidControlledRun("historical blocker content digest is invalid")
            if blocker.get("status") not in {"pending", "processing", "processed", "discarded", "skipped", "error"}:
                raise InvalidControlledRun("historical blocker must retain a protected state")
            if blocker.get("reason") not in {
                "historical_staging_state_protected",
                "ambiguous_url_identity",
            }:
                raise InvalidControlledRun("historical blocker reason is not recognized")
            blocker_ids.add(staging_id.lower())
        resolved_aliases = payload.get("resolved_staging_aliases", [])
        if not isinstance(resolved_aliases, list):
            raise InvalidControlledRun("invalid resolved staging-alias list")
        resolved_alias_selected_ids: set[str] = set()
        resolved_alias_ignored_ids: set[str] = set()
        resolved_alias_keys: set[tuple[str, str]] = set()
        for resolution in resolved_aliases:
            common_resolution_fields = {
                "institution_id", "url_sha256", "selected_staging_id",
                "ignored_staging_ids", "basis", "cleansed_id", "enriched_id",
                "course_id",
            }
            basis = resolution.get("basis") if isinstance(resolution, dict) else None
            decision_resolution_fields = {
                "decision_id", "decision_sha256", "decision_manifest_sha256",
                "inventory_sha256", "observed_inventory_sha256",
                "selected_content_sha256", "cleansed_status_before",
                "enriched_status_before", "ignored_course_ids",
                "course_inventory_sha256", "observed_course_inventory_sha256",
                "reviewed_lineage_sha256", "ignored_discovery_bindings",
            }
            decision_lineage_fields = {"reviewed_lineage", "observed_lineage"}
            transition_resolution_fields = {"transition_receipt_sha256"}
            expected_resolution_fields = (
                common_resolution_fields
                if basis == "unique_complete_downstream_lineage"
                else common_resolution_fields | decision_resolution_fields | (
                    decision_lineage_fields
                    if isinstance(resolution, dict) and "reviewed_lineage" in resolution
                    else set()
                ) | (
                    transition_resolution_fields
                    if isinstance(resolution, dict) and "transition_receipt_sha256" in resolution
                    else set()
                )
                if basis == "versioned_owner_decision"
                else set()
            )
            base_malformed = (
                not isinstance(resolution, dict)
                or set(resolution) != expected_resolution_fields
                or not _valid_uuid(resolution.get("institution_id"))
                or resolution["institution_id"].lower() not in institution_ids
                or not _valid_sha256(resolution.get("url_sha256"))
                or not _valid_uuid(resolution.get("selected_staging_id"))
                or not _valid_uuid(resolution.get("cleansed_id"))
                or not _valid_uuid(resolution.get("enriched_id"))
                or not _valid_uuid(resolution.get("course_id"))
                or not isinstance(resolution.get("ignored_staging_ids"), list)
                or not resolution["ignored_staging_ids"]
                or any(not _valid_uuid(value) for value in resolution["ignored_staging_ids"])
            )
            decision_malformed = basis == "versioned_owner_decision" and (
                not isinstance(resolution.get("decision_id"), str)
                or not _SCHEDULED_ALIAS_DECISION_ID.fullmatch(resolution["decision_id"])
                or not _valid_sha256(resolution.get("decision_sha256"))
                or not _valid_sha256(resolution.get("decision_manifest_sha256"))
                or resolution.get("decision_manifest_sha256") != alias_decision_sha
                or not _valid_sha256(resolution.get("inventory_sha256"))
                or not _valid_sha256(resolution.get("observed_inventory_sha256"))
                or not _valid_sha256(resolution.get("selected_content_sha256"))
                or not isinstance(resolution.get("ignored_course_ids"), list)
                or len(resolution["ignored_course_ids"]) > 2
                or any(not _valid_uuid(value) for value in resolution["ignored_course_ids"])
                or resolution["course_id"].lower() in {
                    value.lower() for value in resolution["ignored_course_ids"]
                }
                or len({value.lower() for value in resolution["ignored_course_ids"]})
                != len(resolution["ignored_course_ids"])
                or not _valid_sha256(resolution.get("course_inventory_sha256"))
                or not _valid_sha256(resolution.get("observed_course_inventory_sha256"))
                or not _valid_sha256(resolution.get("reviewed_lineage_sha256"))
                or not isinstance(resolution.get("ignored_discovery_bindings"), list)
                or len(resolution.get("ignored_discovery_bindings", [])) > 2
                or resolution.get("cleansed_status_before") not in {"pending", "enriched"}
                or resolution.get("enriched_status_before") not in {"pending", "synced"}
                or (
                    "transition_receipt_sha256" in resolution
                    and not _valid_sha256(resolution.get("transition_receipt_sha256"))
                )
            )
            if base_malformed or decision_malformed:
                raise InvalidControlledRun("resolved staging-alias evidence is malformed")
            if basis == "versioned_owner_decision":
                if "reviewed_lineage" not in resolution:
                    if "transition_receipt_sha256" in resolution or "observed_lineage" in resolution:
                        raise InvalidControlledRun("legacy alias evidence cannot carry a transition receipt")
                    evidence_rows = observed_rows = None
                else:
                    if not isinstance(resolution.get("reviewed_lineage_sha256"), str):
                        raise InvalidControlledRun("resolved staging-alias reviewed lineage is malformed")
                    evidence_rows = _validate_scheduled_alias_lineage_evidence(
                        resolution["reviewed_lineage"],
                        institution_id=resolution["institution_id"],
                        require_editorial_transition="transition_receipt_sha256" in resolution,
                    )
                    observed_rows = _validate_scheduled_alias_lineage_evidence(
                        resolution.get("observed_lineage"),
                        institution_id=resolution["institution_id"],
                        require_editorial_transition="transition_receipt_sha256" in resolution,
                    )
                if evidence_rows is None:
                    # Read historical output-only v1 receipts without granting them transition authority.
                    pass
                else:
                    projected = [
                        {key: row.get(key) for key in _SCHEDULED_ALIAS_REVIEWED_LINEAGE_FIELDS}
                        for row in evidence_rows
                    ]
                    expected_ids = {
                        resolution["selected_staging_id"].lower(),
                        *(value.lower() for value in resolution["ignored_staging_ids"]),
                    }
                    observed_by_id = {row["staging_id"].lower(): row for row in observed_rows}
                    evidence_by_id = {row["staging_id"].lower(): row for row in evidence_rows}
                    identity_fields = {
                        "institution_id", "staging_id", "cleansed_id", "enriched_id", "course_id",
                        "staging_url_sha256", "staging_identity_url_sha256",
                        "staging_effective_url_sha256", "staging_canonical_url_sha256",
                        "cleansed_url_sha256", "cleansed_effective_url_sha256", "cleansed_canonical_url_sha256",
                        "enriched_url_sha256", "course_url_sha256",
                    }
                    if "transition_receipt_sha256" in resolution:
                        identity_fields.difference_update({
                            "staging_effective_url_sha256", "staging_canonical_url_sha256",
                            "cleansed_effective_url_sha256", "cleansed_canonical_url_sha256",
                        })
                        identity_fields.update({
                            "staging_effective_identity_url_sha256",
                            "staging_canonical_identity_url_sha256",
                            "cleansed_effective_identity_url_sha256",
                            "cleansed_canonical_identity_url_sha256",
                        })
                        identity_fields.update(_SCHEDULED_ALIAS_EDITORIAL_TRANSITION_FIELDS)
                    if (
                        {row["staging_id"].lower() for row in evidence_rows} != expected_ids
                        or set(observed_by_id) != expected_ids
                        or stable_json_sha256(projected) != resolution["reviewed_lineage_sha256"]
                        or any(
                            any(evidence_by_id[staging_id].get(field) != observed_by_id[staging_id].get(field)
                                for field in identity_fields)
                            for staging_id in expected_ids
                        )
                        or (
                            "transition_receipt_sha256" not in resolution
                            and [
                                {key: row.get(key) for key in _SCHEDULED_ALIAS_REVIEWED_LINEAGE_FIELDS}
                                for row in observed_rows
                            ] != projected
                        )
                    ):
                        raise InvalidControlledRun("resolved staging-alias reviewed lineage is malformed")
            selected_id = resolution["selected_staging_id"].lower()
            ignored_ids = [value.lower() for value in resolution["ignored_staging_ids"]]
            if (
                selected_id in ignored_ids
                or len(set(ignored_ids)) != len(ignored_ids)
                or selected_id in resolved_alias_selected_ids
                or any(value in resolved_alias_ignored_ids for value in ignored_ids)
                or any(value in resolved_alias_selected_ids for value in ignored_ids)
                or selected_id in blocker_ids
                or any(value in blocker_ids or value in entry_ids for value in ignored_ids)
            ):
                raise InvalidControlledRun("resolved staging-alias evidence repeats a protected identity")
            if basis == "versioned_owner_decision":
                discovery_bindings = resolution["ignored_discovery_bindings"]
                expected_discovery_fields = {
                    "institution_id", "staging_id", "url_sha256", "initial_status",
                    "kind", "course_id", "content_sha256",
                }
                discovery_bindings_by_id: dict[str, dict[str, Any]] = {}
                for binding in discovery_bindings:
                    if (
                        not isinstance(binding, dict)
                        or set(binding) != expected_discovery_fields
                        or not _valid_uuid(binding.get("institution_id"))
                        or binding["institution_id"].lower() != resolution["institution_id"].lower()
                        or not _valid_uuid(binding.get("staging_id"))
                        or binding["staging_id"].lower() not in ignored_ids
                        or binding["staging_id"].lower() in discovery_bindings_by_id
                        or not _valid_sha256(binding.get("url_sha256"))
                        or binding.get("initial_status") != "processed"
                        or binding.get("kind") != "refresh_existing"
                        or not _valid_uuid(binding.get("course_id"))
                        or binding["course_id"].lower() not in {
                            value.lower() for value in resolution["ignored_course_ids"]
                        }
                        or not _valid_sha256(binding.get("content_sha256"))
                    ):
                        raise InvalidControlledRun(
                            "resolved staging-alias discovery binding is malformed"
                        )
                    discovery_bindings_by_id[binding["staging_id"].lower()] = binding
                for row in discovery_rows:
                    staging_key = str(row.get("staging_id") or "").lower()
                    if staging_key not in ignored_ids:
                        continue
                    expected_binding = discovery_bindings_by_id.get(staging_key)
                    if expected_binding is None or row != expected_binding:
                        raise InvalidControlledRun(
                            "resolved staging-alias discovery identity changed"
                        )
            elif any(value in discovery_ids for value in ignored_ids):
                # A legacy lineage-only resolution has no versioned inventory
                # evidence that can authorize a processed alias discovery row.
                raise InvalidControlledRun(
                    "resolved staging-alias evidence repeats a protected identity"
                )
            selected_entries = [
                entry for entry in entries
                if str(entry.get("staging_id", "")).lower() == selected_id
            ]
            resolution_owner = str(resolution["institution_id"]).lower()
            resolution_course = str(resolution["course_id"]).lower()
            if selected_entries and any(
                str(entry.get("institution_id", "")).lower() != resolution_owner
                or entry.get("kind") != "refresh_existing"
                or str(entry.get("course_id", "")).lower() != resolution_course
                for entry in selected_entries
            ):
                raise InvalidControlledRun("resolved staging-alias selected entry changed course lineage")
            key = (resolution["institution_id"].lower(), resolution["url_sha256"])
            if key in resolved_alias_keys:
                raise InvalidControlledRun("resolved staging-alias identity is repeated")
            resolved_alias_keys.add(key)
            resolved_alias_selected_ids.add(selected_id)
            resolved_alias_ignored_ids.update(ignored_ids)
        if resolved_alias_selected_ids & resolved_alias_ignored_ids:
            raise InvalidControlledRun("resolved staging-alias evidence selects an ignored identity")
        redirect_coverage = payload.get("redirect_course_coverage", [])
        if not isinstance(redirect_coverage, list):
            raise InvalidControlledRun("redirect course coverage must be a list")
        covered_sources = set()
        for coverage in redirect_coverage:
            fields = {"institution_id", "source_staging_id", "source_url_sha256",
                      "source_state_sha256", "target_staging_id", "target_url_sha256",
                      "course_id", "content_sha256", "cleansed_id", "enriched_id"}
            if not isinstance(coverage, dict) or set(coverage) != fields:
                raise InvalidControlledRun("redirect course coverage shape is invalid")
            if any(not _valid_uuid(coverage.get(k)) for k in (
                "institution_id", "source_staging_id", "target_staging_id", "course_id", "cleansed_id", "enriched_id"
            )) or any(not _valid_sha256(coverage.get(k)) for k in (
                "source_url_sha256", "source_state_sha256", "target_url_sha256", "content_sha256"
            )):
                raise InvalidControlledRun("redirect course coverage identity is invalid")
            source_id, target_id = coverage["source_staging_id"], coverage["target_staging_id"]
            source = next((x for x in discovery_rows if x["staging_id"] == source_id), None)
            target = next((x for x in discovery_rows if x["staging_id"] == target_id), None)
            entry = next((x for x in entries if x["staging_id"] == target_id), None)
            if (source_id == target_id or source_id in covered_sources or source is None or target is None
                or source.get("initial_status") != "discovered" or source_id in entry_ids
                or source.get("institution_id") != coverage["institution_id"]
                or source.get("url_sha256") != coverage["source_url_sha256"]
                or target.get("institution_id") != coverage["institution_id"]
                or target.get("url_sha256") != coverage["target_url_sha256"]
                or target.get("kind") != "refresh_existing" or target.get("course_id") != coverage["course_id"]
                or (entry or target).get("content_sha256") != coverage["content_sha256"]):
                raise InvalidControlledRun("redirect course coverage lacks exact target evidence")
            covered_sources.add(source_id)
        alias_redirect_coverage = payload.get("scheduled_alias_redirect_coverage", [])
        if not isinstance(alias_redirect_coverage, list):
            raise InvalidControlledRun("scheduled alias redirect coverage must be a list")
        alias_covered_sources: set[str] = set()
        for coverage in alias_redirect_coverage:
            source_id = str(coverage.get("source_staging_id") or "").lower() if isinstance(coverage, dict) else ""
            if not source_id or source_id in alias_covered_sources or source_id in covered_sources:
                raise InvalidControlledRun("scheduled alias redirect source is repeated")
            validate_scheduled_alias_redirect_coverage_record(
                coverage,
                resolutions=resolved_aliases,
                entries=entries,
                discovery_rows=discovery_rows,
            )
            alias_covered_sources.add(source_id)
        if recovery_source is not None:
            expected_recovery_courses = set(FG2_POST272_RECOVERY_COURSE_STAGING_IDS) - {
                FG2_POST272_RECOVERY_EXCLUDED_COURSE_ID
            }
            expected_recovery_staging = {
                FG2_POST272_RECOVERY_COURSE_STAGING_IDS[course_id]
                for course_id in expected_recovery_courses
            }
            entry_by_staging = {
                str(entry["staging_id"]).lower(): entry for entry in entries
            }
            row_evidence = recovery_source.get("row_evidence")
            if not isinstance(row_evidence, list) or len(row_evidence) != 5:
                raise InvalidControlledRun("recovery per-row provenance is incomplete")
            evidence_by_staging: dict[str, dict[str, Any]] = {}
            evidence_course_ids: set[str] = set()
            evidence_cleanse_ids: set[str] = set()
            required_row_fields = {
                "course_id", "staging_id", "source_discovery_url_sha256",
                "source_entry_url_sha256", "source_discovery_content_sha256",
                "source_discovery_initial_status", "source_discovery_kind",
                "source_entry_content_sha256", "current_content_sha256", "staging_status",
                "cleansed_id", "cleansed_url_sha256", "cleansed_modality_sha256",
                "cleansed_modality_snapshot", "cleansing_status",
            }
            for evidence in row_evidence:
                if (
                    not isinstance(evidence, dict)
                    or set(evidence) != required_row_fields
                    or not _valid_uuid(evidence.get("course_id"))
                    or not _valid_uuid(evidence.get("staging_id"))
                    or not _valid_uuid(evidence.get("cleansed_id"))
                    or evidence.get("source_discovery_initial_status") != "processed"
                    or evidence.get("source_discovery_kind") != "refresh_existing"
                    or any(
                        not _valid_sha256(evidence.get(field))
                        for field in (
                            "source_discovery_url_sha256",
                            "source_entry_url_sha256",
                            "source_discovery_content_sha256",
                            "source_entry_content_sha256",
                            "current_content_sha256",
                            "cleansed_url_sha256",
                            "cleansed_modality_sha256",
                        )
                    )
                    or evidence.get("staging_status") != "processed"
                    or evidence.get("cleansing_status") != "pending"
                ):
                    raise InvalidControlledRun("recovery per-row provenance is invalid")
                course_id = evidence["course_id"].lower()
                staging_id = evidence["staging_id"].lower()
                cleanse_id = evidence["cleansed_id"].lower()
                if (
                    course_id in evidence_course_ids
                    or staging_id in evidence_by_staging
                    or cleanse_id in evidence_cleanse_ids
                    or course_id not in expected_recovery_courses
                    or staging_id not in expected_recovery_staging
                ):
                    raise InvalidControlledRun("recovery per-row provenance repeats or escapes the approved scope")
                entry = entry_by_staging.get(staging_id)
                if (
                    entry is None
                    or str(entry.get("course_id", "")).lower() != course_id
                    or entry.get("url_sha256") != evidence["source_entry_url_sha256"]
                    or entry.get("content_sha256") != evidence["source_entry_content_sha256"]
                    or entry.get("content_sha256") != evidence["current_content_sha256"]
                    or entry.get("kind") != "refresh_existing"
                    or entry.get("cleansed_url_sha256") != evidence["cleansed_url_sha256"]
                    or evidence["source_discovery_content_sha256"]
                    == evidence["source_entry_content_sha256"]
                ):
                    raise InvalidControlledRun("recovery per-row hashes or stage references do not reconcile")

                modality_snapshot = evidence["cleansed_modality_snapshot"]
                if modality_snapshot is not None:
                    required_modality_snapshot_fields = {
                        "version", "authorization_basis", "approved_lot_reference",
                        "approved_lot_sha256", "course_id", "staging_id", "cleansed_id",
                        "institution_id", "cleansed_url_sha256", "value", "value_sha256",
                    }
                    snapshot_value = (
                        _normalize_course_modality(modality_snapshot.get("value"))
                        if isinstance(modality_snapshot, dict) else None
                    )
                    if (
                        not isinstance(modality_snapshot, dict)
                        or set(modality_snapshot) != required_modality_snapshot_fields
                        or isinstance(modality_snapshot.get("version"), bool)
                        or modality_snapshot.get("version") != 1
                        or modality_snapshot.get("authorization_basis") != "approved_lot_exact_digest"
                        or modality_snapshot.get("approved_lot_reference") != lot_reference
                        or modality_snapshot.get("approved_lot_sha256") != lot_digest
                        or str(modality_snapshot.get("course_id", "")).lower() != course_id
                        or str(modality_snapshot.get("staging_id", "")).lower() != staging_id
                        or str(modality_snapshot.get("cleansed_id", "")).lower() != cleanse_id
                        or str(modality_snapshot.get("institution_id", "")).lower()
                        != str(entry.get("institution_id", "")).lower()
                        or modality_snapshot.get("cleansed_url_sha256") != evidence["cleansed_url_sha256"]
                        or not isinstance(modality_snapshot.get("value"), str)
                        or len(modality_snapshot["value"]) > 80
                        or snapshot_value is None
                        or not _valid_sha256(modality_snapshot.get("value_sha256"))
                        or modality_snapshot["value_sha256"]
                        != _course_modality_sha256(modality_snapshot["value"])
                        or modality_snapshot["value_sha256"] != evidence["cleansed_modality_sha256"]
                    ):
                        raise InvalidControlledRun("recovery modality snapshot is invalid or not authorized")
                evidence_course_ids.add(course_id)
                evidence_cleanse_ids.add(cleanse_id)
                evidence_by_staging[staging_id] = evidence
            if (
                len(entries) != 5
                or institution_ids != {FG2_POST272_RECOVERY_INSTITUTION_ID}
                or len(institutions) != 1
                or institutions[0].get("result") != "resumed"
                or isinstance(institutions[0].get("http_requests"), bool)
                or institutions[0].get("http_requests") != 0
                or isinstance(institutions[0].get("unique_urls"), bool)
                or institutions[0].get("unique_urls") != 0
                or {str(entry.get("course_id", "")).lower() for entry in entries} != expected_recovery_courses
                or entry_ids != expected_recovery_staging
                # A recovery run performs no discovery. Historical discovery
                # rows remain in row_evidence/source artifact provenance; do
                # not republish them as events of the new run.
                or discovery_rows
                or discovery_ids
                or blockers
                or set(evidence_by_staging) != expected_recovery_staging
                or evidence_course_ids != expected_recovery_courses
            ):
                raise InvalidControlledRun("recovery cohort differs from the exact five-course approved scope")
        return cls(payload)

    @property
    def staging_ids(self) -> tuple[str, ...]:
        return tuple(entry["staging_id"] for entry in self.payload["entries"])

    @property
    def institution_ids(self) -> tuple[str, ...]:
        return tuple(item["institution_id"] for item in self.payload["institutions"])

    def assert_stage_records(
        self,
        records: list[dict[str, Any]],
        *,
        allowed_ids: tuple[str, ...] | list[str],
        stage: str,
        require_exact: bool = False,
    ) -> None:
        allowed = {str(value).lower() for value in allowed_ids}
        seen: set[str] = set()
        for row in records:
            row_id = row.get("id") if isinstance(row, dict) else None
            if not _valid_uuid(row_id):
                raise InvalidControlledRun(f"{stage} returned an invalid row id")
            normalized = row_id.lower()
            if normalized not in allowed:
                raise InvalidControlledRun(f"{stage} returned a row outside the frozen cohort")
            if normalized in seen:
                raise InvalidControlledRun(f"{stage} returned a duplicate row id")
            seen.add(normalized)
        if require_exact and seen != allowed:
            raise InvalidControlledRun(f"{stage} did not return the exact frozen id set")

    def assert_related_stage_records(
        self,
        records: list[dict[str, Any]],
        *,
        foreign_key: str,
        allowed_ids: tuple[str, ...] | list[str],
        stage: str,
    ) -> None:
        """Reject downstream rows whose parent ID is outside the raw cohort."""
        allowed = {str(value).lower() for value in allowed_ids}
        seen: set[str] = set()
        for row in records:
            if not isinstance(row, dict) or not _valid_uuid(row.get("id")):
                raise InvalidControlledRun(f"{stage} returned a row with an invalid id")
            row_id = row["id"].lower()
            if row_id in seen:
                raise InvalidControlledRun(f"{stage} returned a duplicate row id")
            seen.add(row_id)
            parent_id = row.get(foreign_key)
            if not _valid_uuid(parent_id) or parent_id.lower() not in allowed:
                raise InvalidControlledRun(f"{stage} returned a row outside the frozen cohort")


def manifest_file_sha256(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_manifest_b64(
    encoded: str,
    *,
    expected_sha256: str,
    expected_run_id: str,
    expected_run_attempt: int,
    expected_source_sha: str,
    allow_empty: bool = False,
) -> FG2CohortManifest:
    """Load a compact Actions job output and verify its exact byte digest."""
    try:
        raw = base64.b64decode(encoded, validate=True)
        payload = json.loads(raw)
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InvalidControlledRun("cohort manifest job output is invalid") from exc
    if not _valid_sha256(expected_sha256) or hashlib.sha256(raw).hexdigest() != expected_sha256.lower():
        raise InvalidControlledRun("cohort manifest job output digest mismatch")
    return FG2CohortManifest.from_payload(
        payload,
        expected_run_id=expected_run_id,
        expected_run_attempt=expected_run_attempt,
        expected_source_sha=expected_source_sha,
        allow_empty=allow_empty,
    )


def uuid_in_filter(column: str, values: tuple[str, ...] | list[str]) -> str:
    """Build a PostgREST `in` filter from validated UUID values only."""
    if not isinstance(column, str) or not re.fullmatch(r"[a-z_][a-z0-9_]*", column):
        raise InvalidControlledRun("invalid PostgREST filter column")
    normalized = [str(value).lower() for value in values]
    if not normalized or any(not _valid_uuid(value) for value in normalized):
        raise InvalidControlledRun("UUID filter must contain only valid IDs")
    if len(set(normalized)) != len(normalized):
        raise InvalidControlledRun("UUID filter cannot contain duplicate IDs")
    return f"{column}=in.({','.join(normalized)})"


def require_manifest_sha256(manifest_path: str | None, expected_sha256: str | None) -> str | None:
    """Require an exact digest whenever a worker enters controlled-manifest mode."""
    has_manifest = bool(manifest_path)
    has_digest = bool(expected_sha256)
    if has_manifest and (not has_digest or not _valid_sha256(expected_sha256)):
        raise InvalidControlledRun("controlled cohort requires an expected SHA-256")
    if has_digest and not has_manifest:
        raise InvalidControlledRun("cohort SHA-256 supplied without a manifest")
    return expected_sha256.lower() if expected_sha256 else None


def write_manifest_atomic(path: str | Path, payload: dict[str, Any]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    fd, temp_path = tempfile.mkstemp(prefix=f".{target.name}.", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, target)
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)


def stable_json_sha256(value: Any) -> str:
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


_CLEANSING_TERMINAL_REASONS = frozenset({
    "is_institution_homepage",
    "is_hub_page",
    "name_too_short",
    "profile_exclusion",
    "soft_404_detected",
})


def verified_terminal_cleansing_rejection(raw_row: Mapping[str, Any]) -> str | None:
    """Return only a reason emitted by Cleansing for an exact discarded row."""
    if not isinstance(raw_row, Mapping) or raw_row.get("status") != "discarded":
        return None
    metadata = raw_row.get("metadata") or {}
    if isinstance(metadata, str):
        try:
            metadata = json.loads(metadata)
        except (TypeError, ValueError):
            return None
    if not isinstance(metadata, Mapping):
        return None
    column_reason = raw_row.get("discard_reason")
    metadata_reason = metadata.get("discard_reason")
    if column_reason is not None and metadata_reason is not None and column_reason != metadata_reason:
        return None
    reason = column_reason if column_reason is not None else metadata_reason
    if not isinstance(reason, str) or not reason or len(reason) > 256 or reason != reason.strip():
        return None
    if any(ord(char) < 32 for char in reason):
        return None
    if reason in _CLEANSING_TERMINAL_REASONS:
        return reason
    if reason.startswith("hard_db_exclusion:") and reason.removeprefix("hard_db_exclusion:").strip():
        return reason
    if reason.startswith("noise_name_pattern:") and reason.removeprefix("noise_name_pattern:").strip():
        return reason
    if re.fullmatch(r"obsolete_year_context:20\d{2}", reason):
        return reason
    if reason.startswith("expired_start_date:") and reason.removeprefix("expired_start_date:").strip():
        return reason
    return None


def verified_current_terminal_cleansing_exclusion(
    raw_row: Mapping[str, Any], *, entry: Mapping[str, Any], discovery: Mapping[str, Any]
) -> dict[str, str] | None:
    """Bind an exact terminal rejection to this run's discovery and content."""
    reason = verified_terminal_cleansing_rejection(raw_row)
    if reason is None or not isinstance(entry, Mapping) or not isinstance(discovery, Mapping):
        return None
    staging_id = raw_row.get("id")
    institution_id = raw_row.get("institution_id")
    raw_url = raw_row.get("url")
    content_sha = raw_row.get("content_hash")
    expected_id = entry.get("staging_id")
    expected_owner = entry.get("institution_id")
    initial_status = discovery.get("initial_status")
    if (
        not _valid_uuid(staging_id)
        or not _valid_uuid(institution_id)
        or not isinstance(raw_url, str)
        or not raw_url
        or not _valid_sha256(content_sha)
        or str(staging_id).lower() != str(expected_id or "").lower()
        or str(institution_id).lower() != str(expected_owner or "").lower()
        or entry.get("url_sha256") != url_sha256(raw_url)
        or entry.get("content_sha256") != content_sha
        or str(discovery.get("staging_id") or "").lower() != str(staging_id).lower()
        or str(discovery.get("institution_id") or "").lower() != str(institution_id).lower()
        or discovery.get("url_sha256") != url_sha256(raw_url)
        or discovery.get("kind") != entry.get("kind")
        or initial_status not in {"discovered", "processed"}
        or (initial_status == "discovered" and entry.get("kind") != "new_discovery")
        or (initial_status == "processed" and (
            entry.get("kind") != "refresh_existing"
            or not _valid_sha256(discovery.get("content_sha256"))
        ))
    ):
        return None
    return {
        "reason": reason,
        "evidence_sha256": stable_json_sha256({
            "staging_id": str(staging_id).lower(),
            "institution_id": str(institution_id).lower(),
            "url_sha256": url_sha256(raw_url),
            "content_sha256": content_sha,
            "reason": reason,
            "discovery_initial_status": initial_status,
        }),
    }


_SCHEDULED_ALIAS_DECISION_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{2,63}$")
_SCHEDULED_ALIAS_DECISION_FIELDS = {
    "decision_id",
    "institution_id",
    "identity_url",
    "selected_staging_id",
    "ignored_staging_ids",
    "inventory",
    "inventory_sha256",
    "selected_lineage",
    "supersedes_decision_sha256",
    "approval_reference",
}
_SCHEDULED_ALIAS_ROW_FIELDS = {
    "staging_id",
    "institution_id",
    "url_sha256",
    "effective_url_sha256",
    "canonical_url_sha256",
}
_SCHEDULED_ALIAS_COURSE_FIELDS = {
    "course_id",
    "institution_id",
    "url_sha256",
}
_SCHEDULED_ALIAS_LINEAGE_FIELDS = {
    "course_id",
    "ignored_course_ids",
    "course_inventory",
    "course_inventory_sha256",
    "reviewed_lineage",
    "reviewed_lineage_sha256",
}
_SCHEDULED_ALIAS_REVIEWED_LINEAGE_FIELDS = {
    "staging_id",
    "staging_content_sha256",
    "cleansed_id",
    "cleansed_content_sha256",
    "enriched_id",
    "enriched_content_sha256",
    "course_id",
    "course_content_sha256",
    "editorial_state_sha256",
}
_SCHEDULED_ALIAS_REDIRECT_COVERAGE_FIELDS = {
    "schema_version",
    "institution_id",
    "decision_id",
    "decision_sha256",
    "decision_manifest_sha256",
    "inventory_sha256",
    "source_staging_id",
    "source_url_sha256",
    "source_state_sha256",
    "target_staging_id",
    "target_url_sha256",
    "course_id",
    "cleansed_id",
    "enriched_id",
    "content_sha256",
    "redirect_observation",
    "redirect_observation_sha256",
}
_SCHEDULED_ALIAS_REDIRECT_OBSERVATION_FIELDS = {
    "schema_version", "requested_url_sha256", "final_url_sha256",
    "canonical_url_sha256", "hops",
}
_SCHEDULED_ALIAS_REDIRECT_OBSERVATION_V2_FIELDS = _SCHEDULED_ALIAS_REDIRECT_OBSERVATION_FIELDS | {
    "requested_identity_url_sha256",
    "final_identity_url_sha256",
}
_SCHEDULED_ALIAS_REDIRECT_HOP_FIELDS = {
    "from_url_sha256", "status_code", "location_sha256", "to_url_sha256",
}
_SCHEDULED_ALIAS_LINEAGE_EVIDENCE_FIELDS = _SCHEDULED_ALIAS_REVIEWED_LINEAGE_FIELDS | {
    "institution_id",
    "staging_url_sha256",
    "staging_identity_url_sha256",
    "staging_effective_url_sha256",
    "staging_effective_identity_url_sha256",
    "staging_canonical_url_sha256",
    "staging_canonical_identity_url_sha256",
    "staging_status",
    "cleansed_url_sha256",
    "cleansed_effective_url_sha256",
    "cleansed_effective_identity_url_sha256",
    "cleansed_canonical_url_sha256",
    "cleansed_canonical_identity_url_sha256",
    "cleansed_status",
    "enriched_url_sha256",
    "enriched_status",
    "course_url_sha256",
    "editorial_protected_state_sha256",
}
_SCHEDULED_ALIAS_EDITORIAL_TRANSITION_FIELDS = frozenset({
    "editorial_protected_state_sha256",
})
_SCHEDULED_ALIAS_TRANSITION_RECEIPT_FIELDS = {
    "schema_version",
    "institution_id",
    "window_binding_sha256",
    "run_id",
    "run_attempt",
    "source_sha",
    "window_alias_resolution_sha256",
    "source_resolution_sha256",
    "decision_id",
    "decision_sha256",
    "decision_manifest_sha256",
    "identity_url_sha256",
    "inventory_sha256",
    "selected_staging_id",
    "selected_course_id",
    "ignored_staging_ids",
    "ignored_course_ids",
    "pre_lineage",
    "pre_lineage_sha256",
    "post_lineage",
    "post_lineage_sha256",
    "receipt_sha256",
}
_SCHEDULED_ALIAS_EDITORIAL_PIPELINE_FIELDS = frozenset({
    "quality_status", "missing_fields", "field_sources", "field_timestamps", "version",
})

_SCHEDULED_ALIAS_CONTENT_FIELDS = {
    "staging_raw": (
        "id", "institution_id", "url", "status", "content_hash",
        "effective_url", "canonical_url", "discard_reason", "processing_error",
    ),
    "cleansed_programs": (
        "id", "staging_id", "institution_id", "url", "effective_url",
        "canonical_url", "clean_name", "clean_description", "modality",
        "location", "base_price", "currency", "status", "metadata",
    ),
    "enriched_programs": (
        "id", "cleansed_id", "institution_id", "url", "official_name",
        "duration_text", "duration_months", "total_cost_est", "requirements",
        "graduate_profile", "curriculum_summary", "modality", "primary_campus",
        "degree_type", "start_date", "partnerships", "certifications", "language",
        "categories", "difficulty_level", "ai_summary", "status", "provider_used",
        "is_mock_data", "metadata",
    ),
    "courses": (
        "id", "institution_id", "name", "slug", "price_pen", "price_status",
        "mode", "address", "duration", "category", "category_id",
        "category_confirmed", "url", "description_long", "syllabus", "target_audience",
        "requirements", "certification", "benefits", "objectives", "expected_monthly_salary",
        "seniority_level", "roi_months", "course_type", "brochure_url", "brochure_text",
        "is_active", "is_verified", "start_date_text", "last_404_at",
    ),
    "course_editorial_state": (
        "course_id", "editorial_status", "quality_status", "manual_overrides",
        "missing_fields", "field_sources", "field_timestamps", "editorial_metadata",
        "is_sponsored", "sponsored_priority", "sponsorship_label", "lead_cta_enabled",
        "availability_status", "manual_start_date", "manual_updated_by", "published_at",
        "archived_at", "version",
    ),
}


def scheduled_alias_identity_binding(row: Mapping[str, Any]) -> dict[str, Any]:
    """Bind stable alias ownership and URLs, not mutable refresh state."""
    if not isinstance(row, Mapping):
        raise InvalidControlledRun("scheduled alias inventory row is malformed")
    staging_id = row.get("id")
    institution_id = row.get("institution_id")
    url = row.get("url")
    if not _valid_uuid(staging_id) or not _valid_uuid(institution_id) or not isinstance(url, str) or not url:
        raise InvalidControlledRun("scheduled alias inventory identity is malformed")
    effective_url = row.get("effective_url")
    canonical_url = row.get("canonical_url")
    for value in (effective_url, canonical_url):
        if value is not None and (not isinstance(value, str) or not value):
            raise InvalidControlledRun("scheduled alias URL evidence is malformed")
    return {
        "staging_id": staging_id.lower(),
        "institution_id": institution_id.lower(),
        "url_sha256": url_sha256(url),
        "effective_url_sha256": url_sha256(effective_url) if effective_url else None,
        "canonical_url_sha256": url_sha256(canonical_url) if canonical_url else None,
    }


def scheduled_alias_inventory_binding(row: Mapping[str, Any]) -> dict[str, Any]:
    """Return current identity and mutable state for per-run drift checks."""
    if not isinstance(row, Mapping):
        raise InvalidControlledRun("scheduled alias inventory row is malformed")
    staging_id = row.get("id")
    institution_id = row.get("institution_id")
    status = row.get("status")
    content_sha = row.get("content_hash")
    url = row.get("url")
    if (
        not _valid_uuid(staging_id)
        or not _valid_uuid(institution_id)
        or status not in {"pending", "processing", "processed", "discarded", "skipped", "error", "discovered"}
        or not _valid_sha256(content_sha)
        or not isinstance(url, str)
        or not url
    ):
        raise InvalidControlledRun("scheduled alias inventory identity is malformed")
    effective_url = row.get("effective_url")
    canonical_url = row.get("canonical_url")
    for value in (effective_url, canonical_url):
        if value is not None and (not isinstance(value, str) or not value):
            raise InvalidControlledRun("scheduled alias URL evidence is malformed")
    return {
        "staging_id": staging_id.lower(),
        "institution_id": institution_id.lower(),
        "url_sha256": url_sha256(url),
        "status": status,
        "content_sha256": content_sha,
        "effective_url_sha256": url_sha256(effective_url) if effective_url else None,
        "canonical_url_sha256": url_sha256(canonical_url) if canonical_url else None,
    }


def scheduled_alias_course_binding(row: Mapping[str, Any]) -> dict[str, Any]:
    """Bind stable identity for every course row competing for an alias.

    Mutable publication/verification state is re-read by each consumer instead
    of being pinned in the owner decision. A successful Sync refresh can update
    `is_verified` without invalidating its own alias decision.
    """
    if not isinstance(row, Mapping):
        raise InvalidControlledRun("scheduled alias course inventory row is malformed")
    course_id = row.get("id")
    institution_id = row.get("institution_id")
    url = row.get("url")
    if (
        not _valid_uuid(course_id)
        or not _valid_uuid(institution_id)
        or not isinstance(url, str)
        or not url
    ):
        raise InvalidControlledRun("scheduled alias course inventory identity is malformed")
    return {
        "course_id": course_id.lower(),
        "institution_id": institution_id.lower(),
        "url_sha256": url_sha256(url),
    }


def scheduled_alias_content_sha256(
    stage: str, row: Mapping[str, Any] | None, *, absent_identity: str | None = None
) -> str | None:
    """Digest reviewed business content for one exact alias-lineage row.

    The digest contains no source or editorial body in the decision manifest.
    Timestamps and generated embeddings are excluded; row identity, state,
    ownership, source content and all fields consumed downstream are included.
    """
    fields = _SCHEDULED_ALIAS_CONTENT_FIELDS.get(stage)
    if fields is None:
        raise InvalidControlledRun("scheduled alias content stage is unsupported")
    if row is None:
        if stage != "course_editorial_state" or not _valid_uuid(absent_identity):
            return None
        return stable_json_sha256({
            "stage": stage,
            "identity": absent_identity.lower(),
            "exists": False,
        })
    if not isinstance(row, Mapping) or any(field not in row for field in fields):
        raise InvalidControlledRun("scheduled alias reviewed content is incomplete")
    content = {field: row[field] for field in fields}
    for field in ("id", "institution_id", "staging_id", "cleansed_id", "course_id", "manual_updated_by"):
        value = content.get(field)
        if isinstance(value, str) and _valid_uuid(value):
            content[field] = value.lower()
    if stage == "course_editorial_state":
        identity = content.get("course_id")
        if not _valid_uuid(identity):
            raise InvalidControlledRun("scheduled alias editorial identity is malformed")
    return stable_json_sha256({"stage": stage, "content": content})


def scheduled_alias_editorial_transition_hashes(
    row: Mapping[str, Any] | None,
    *,
    absent_identity: str | None = None,
) -> dict[str, str]:
    """Bind human editorial controls separately from Sync-owned H2 quality fields."""
    stage = "course_editorial_state"
    if row is None:
        if not _valid_uuid(absent_identity):
            raise InvalidControlledRun("scheduled alias editorial identity is malformed")
        return {
            "editorial_protected_state_sha256": stable_json_sha256({
                "stage": stage, "view": "protected", "identity": absent_identity.lower(), "exists": False,
            }),
        }
    fields = _SCHEDULED_ALIAS_CONTENT_FIELDS[stage]
    if not isinstance(row, Mapping) or any(field not in row for field in fields):
        raise InvalidControlledRun("scheduled alias reviewed content is incomplete")
    content = {field: row[field] for field in fields}
    for field in ("course_id", "manual_updated_by"):
        value = content.get(field)
        if isinstance(value, str) and _valid_uuid(value):
            content[field] = value.lower()
    if not _valid_uuid(content.get("course_id")):
        raise InvalidControlledRun("scheduled alias editorial identity is malformed")
    protected = {
        field: value for field, value in content.items()
        if field not in _SCHEDULED_ALIAS_EDITORIAL_PIPELINE_FIELDS
    }
    return {
        "editorial_protected_state_sha256": stable_json_sha256({
            "stage": stage, "view": "protected", "content": protected,
        }),
    }


def _validate_scheduled_alias_lineage_evidence(
    value: Any,
    *,
    institution_id: str,
    require_editorial_transition: bool = False,
) -> list[dict[str, Any]]:
    if not isinstance(value, list) or len(value) not in {2, 3}:
        raise InvalidControlledRun("scheduled alias transition lineage is malformed")
    rows: list[dict[str, Any]] = []
    ids: set[str] = set()
    digest_fields = _SCHEDULED_ALIAS_REVIEWED_LINEAGE_FIELDS - {
        "staging_id", "cleansed_id", "enriched_id", "course_id"
    }
    url_digest_fields = {
        "staging_url_sha256", "staging_identity_url_sha256",
        "staging_effective_url_sha256", "staging_effective_identity_url_sha256",
        "staging_canonical_url_sha256", "staging_canonical_identity_url_sha256",
        "cleansed_url_sha256", "cleansed_effective_url_sha256",
        "cleansed_effective_identity_url_sha256", "cleansed_canonical_url_sha256",
        "cleansed_canonical_identity_url_sha256",
        "enriched_url_sha256", "course_url_sha256",
    }
    legacy_fields = _SCHEDULED_ALIAS_LINEAGE_EVIDENCE_FIELDS - _SCHEDULED_ALIAS_EDITORIAL_TRANSITION_FIELDS
    id_fields = {"cleansed_id", "enriched_id", "course_id"}
    for row in value:
        if not isinstance(row, dict):
            raise InvalidControlledRun("scheduled alias transition lineage fields are malformed")
        row_fields = set(row)
        if (
            frozenset(row_fields) not in {
                frozenset(legacy_fields), frozenset(_SCHEDULED_ALIAS_LINEAGE_EVIDENCE_FIELDS)
            }
            or (require_editorial_transition and row_fields != _SCHEDULED_ALIAS_LINEAGE_EVIDENCE_FIELDS)
        ):
            raise InvalidControlledRun("scheduled alias transition lineage fields are malformed")
        staging_id = row.get("staging_id")
        if (
            not _valid_uuid(staging_id)
            or staging_id.lower() in ids
            or not _valid_uuid(row.get("institution_id"))
            or row["institution_id"].lower() != institution_id.lower()
            or any(row.get(field) is not None and not _valid_uuid(row.get(field)) for field in id_fields)
            or row.get("staging_status") not in {
                "discovered", "pending", "processing", "processed", "discarded", "skipped", "error"
            }
            or row.get("cleansed_status") not in {None, "pending", "processing", "enriched", "discarded", "error"}
            or row.get("enriched_status") not in {None, "pending", "synced", "discarded", "error"}
            or any(row.get(field) is not None and not _valid_sha256(row.get(field))
                   for field in digest_fields | url_digest_fields | (_SCHEDULED_ALIAS_EDITORIAL_TRANSITION_FIELDS & row_fields))
            or (
                require_editorial_transition
                and not _valid_sha256(row.get("editorial_protected_state_sha256"))
            )
        ):
            raise InvalidControlledRun("scheduled alias transition lineage identity is invalid")
        ids.add(staging_id.lower())
        rows.append(dict(row))
    rows.sort(key=lambda item: item["staging_id"].lower())
    return rows


def _validate_scheduled_alias_transition_delta(
    pre_lineage: list[dict[str, Any]],
    post_lineage: list[dict[str, Any]],
    *,
    selected_staging_id: str,
    selected_course_id: str,
    ignored_staging_ids: list[str],
    institution_id: str,
) -> None:
    pre = _validate_scheduled_alias_lineage_evidence(
        pre_lineage, institution_id=institution_id, require_editorial_transition=True
    )
    post = _validate_scheduled_alias_lineage_evidence(
        post_lineage, institution_id=institution_id, require_editorial_transition=True
    )
    pre_by_id = {row["staging_id"].lower(): row for row in pre}
    post_by_id = {row["staging_id"].lower(): row for row in post}
    selected_id = selected_staging_id.lower()
    ignored_ids = {value.lower() for value in ignored_staging_ids}
    if set(pre_by_id) != {selected_id, *ignored_ids} or set(post_by_id) != set(pre_by_id):
        raise InvalidControlledRun("scheduled alias transition staging inventory changed")
    identity_fields = {
        "institution_id", "staging_id", "cleansed_id", "enriched_id", "course_id",
        "staging_url_sha256", "staging_identity_url_sha256",
        # Effective/canonical transport spellings may be normalized by the
        # scheduled refresh. Their separately retained identity digests remain
        # strict, and the full raw hashes are sealed in the post-Sync receipt.
        "staging_effective_identity_url_sha256",
        "staging_canonical_identity_url_sha256",
        "cleansed_url_sha256",
        "enriched_url_sha256", "course_url_sha256",
    }
    cleansed_identity_completion = {
        "cleansed_effective_identity_url_sha256": "staging_effective_identity_url_sha256",
        "cleansed_canonical_identity_url_sha256": "staging_canonical_identity_url_sha256",
    }
    for staging_id, old in pre_by_id.items():
        new = post_by_id[staging_id]
        changed_identity_fields = sorted(
            field for field in identity_fields if old.get(field) != new.get(field)
        )
        if changed_identity_fields:
            logging.getLogger(__name__).warning(
                "FG2 scheduled alias transition identity drift fields=%s",
                ",".join(changed_identity_fields),
            )
            raise InvalidControlledRun("scheduled alias transition owner, URL, or lineage changed")
        if staging_id in ignored_ids:
            if old != new:
                raise InvalidControlledRun("scheduled alias ignored lineage changed")
            continue
        for cleansed_field, staging_field in cleansed_identity_completion.items():
            old_identity = old.get(cleansed_field)
            new_identity = new.get(cleansed_field)
            if old_identity != new_identity and not (
                old_identity is None
                and new_identity is not None
                and new_identity == old.get(staging_field)
                and new_identity == new.get(staging_field)
            ):
                changed_identity_fields.append(cleansed_field)
        if changed_identity_fields:
            logging.getLogger(__name__).warning(
                "FG2 scheduled alias transition identity drift fields=%s",
                ",".join(sorted(changed_identity_fields)),
            )
            raise InvalidControlledRun("scheduled alias transition owner, URL, or lineage changed")
        if old.get("course_id", "").lower() != selected_course_id.lower():
            raise InvalidControlledRun("scheduled alias transition selected course changed")
        if old.get("editorial_protected_state_sha256") != new.get("editorial_protected_state_sha256"):
            raise InvalidControlledRun("scheduled alias transition protected editorial state changed")
        if (
            new.get("staging_status") != "processed"
            or new.get("cleansed_status") != "enriched"
            or new.get("enriched_status") != "synced"
        ):
            raise InvalidControlledRun("scheduled alias transition is not terminal through Sync")


def _validate_scheduled_alias_redirect_observation(
    observation: Any,
    *,
    source_identity_url_sha256: str,
    identity_url_sha256: str,
    requested_transport_url_sha256: str,
) -> dict[str, Any]:
    schema_version = observation.get("schema_version") if isinstance(observation, dict) else None
    expected_fields = (
        _SCHEDULED_ALIAS_REDIRECT_OBSERVATION_V2_FIELDS
        if schema_version == 2
        else _SCHEDULED_ALIAS_REDIRECT_OBSERVATION_FIELDS
    )
    requested_identity_sha256 = (
        observation.get("requested_identity_url_sha256")
        if schema_version == 2 and isinstance(observation, dict)
        else observation.get("requested_url_sha256")
        if isinstance(observation, dict)
        else None
    )
    if (
        not isinstance(observation, dict)
        or schema_version not in {1, 2}
        or set(observation) != expected_fields
        or (
            schema_version == 2
            and requested_identity_sha256 != source_identity_url_sha256
        )
        or (
            schema_version == 1
            and requested_identity_sha256 != requested_transport_url_sha256
        )
        or not _valid_sha256(observation.get("requested_url_sha256"))
        or observation.get("requested_url_sha256") != requested_transport_url_sha256
        or observation.get("canonical_url_sha256") != identity_url_sha256
        or not _valid_sha256(observation.get("final_url_sha256"))
        or (
            schema_version == 2
            and not _valid_sha256(observation.get("final_identity_url_sha256"))
        )
        or not isinstance(observation.get("hops"), list)
        or not 1 <= len(observation["hops"]) <= 5
    ):
        raise InvalidControlledRun("scheduled alias redirect observation is missing or malformed")
    # The first redirect hop starts from the exact transport spelling. The
    # separately validated identity digest binds that spelling to the reviewed
    # normalized staging row.
    prior_to = observation["requested_url_sha256"]
    for hop in observation["hops"]:
        if (
            not isinstance(hop, dict)
            or set(hop) != _SCHEDULED_ALIAS_REDIRECT_HOP_FIELDS
            or hop.get("from_url_sha256") != prior_to
            or isinstance(hop.get("status_code"), bool)
            or hop.get("status_code") not in {301, 302, 303, 307, 308}
            or not _valid_sha256(hop.get("location_sha256"))
            or not _valid_sha256(hop.get("to_url_sha256"))
        ):
            raise InvalidControlledRun("scheduled alias redirect hop is invalid")
        prior_to = hop["to_url_sha256"]
    if prior_to != observation["final_url_sha256"]:
        raise InvalidControlledRun("scheduled alias redirect chain does not bind its final URL")
    return observation


def _scheduled_alias_redirect_final_matches_lineage(
    redirect: Mapping[str, Any],
    *,
    source_lineage: Mapping[str, Any],
    target_lineage: Mapping[str, Any],
) -> bool:
    """Bind the final transport URL to the selected holder, including observed source spellings.

    Legacy v1 observations do not carry a normalized final URL digest. In that
    case a source effective/canonical spelling is acceptable only when its
    pinned identity digest is also present in the selected target lineage.
    """
    target_identity_digests = {
        target_lineage.get("staging_identity_url_sha256"),
        target_lineage.get("staging_effective_identity_url_sha256"),
        target_lineage.get("staging_canonical_identity_url_sha256"),
    } - {None}
    target_transport_digests = {
        target_lineage.get("staging_url_sha256"),
        target_lineage.get("staging_effective_url_sha256"),
        target_lineage.get("staging_canonical_url_sha256"),
    } - {None}
    if redirect.get("schema_version") == 2:
        final_identity = redirect.get("final_identity_url_sha256")
        final_transport = redirect.get("final_url_sha256")
        if final_identity not in target_identity_digests:
            return False
        if final_transport in target_transport_digests:
            return True
    else:
        final_transport = redirect.get("final_url_sha256")
        if final_transport in target_transport_digests:
            return True

    source_transport_identity_pairs = (
        (
            source_lineage.get("staging_effective_url_sha256"),
            source_lineage.get("staging_effective_identity_url_sha256"),
        ),
        (
            source_lineage.get("staging_canonical_url_sha256"),
            source_lineage.get("staging_canonical_identity_url_sha256"),
        ),
    )
    return any(
        transport_digest == final_transport
        and identity_digest in target_identity_digests
        for transport_digest, identity_digest in source_transport_identity_pairs
    )


def build_scheduled_alias_redirect_coverage(
    resolution: Mapping[str, Any],
    *,
    source_staging_id: str,
    requested_transport_url: str,
    observation: Any,
    content_sha256: str,
) -> dict[str, Any]:
    """Bind one observed ignored alias to the reviewed holder without widening the decision."""
    if not isinstance(resolution, Mapping) or resolution.get("basis") != "versioned_owner_decision":
        raise InvalidControlledRun("scheduled alias redirect lacks a versioned owner decision")
    source_id = str(source_staging_id or "").lower()
    ignored = {str(value).lower() for value in resolution.get("ignored_staging_ids", [])}
    source_binding = next((
        row for row in resolution.get("ignored_discovery_bindings", [])
        if isinstance(row, dict) and str(row.get("staging_id") or "").lower() == source_id
    ), None)
    source_lineage = next((
        row for row in resolution.get("observed_lineage", [])
        if isinstance(row, dict) and str(row.get("staging_id") or "").lower() == source_id
    ), None)
    selected_id = str(resolution.get("selected_staging_id") or "").lower()
    target_lineage = next((
        row for row in resolution.get("observed_lineage", [])
        if isinstance(row, dict) and str(row.get("staging_id") or "").lower() == selected_id
    ), None)
    if (
        source_id not in ignored
        or source_id == selected_id
        or not isinstance(source_binding, dict)
        or source_binding.get("initial_status") != "processed"
        or source_binding.get("kind") != "refresh_existing"
        or not isinstance(source_lineage, dict)
        or not isinstance(target_lineage, dict)
        or not _valid_sha256(source_binding.get("url_sha256"))
        or source_binding.get("url_sha256") != source_lineage.get("staging_url_sha256")
        or not _valid_sha256(source_lineage.get("staging_identity_url_sha256"))
        or not _valid_sha256(content_sha256)
    ):
        raise InvalidControlledRun("scheduled alias redirect source is not an observed ignored identity")
    if (
        not isinstance(requested_transport_url, str)
        or not requested_transport_url
        or url_sha256(_normalize_url(requested_transport_url))
        != source_lineage["staging_identity_url_sha256"]
    ):
        raise InvalidControlledRun("scheduled alias redirect transport does not bind to source identity")
    redirect = _validate_scheduled_alias_redirect_observation(
        observation,
        source_identity_url_sha256=source_lineage["staging_identity_url_sha256"],
        identity_url_sha256=str(resolution.get("url_sha256") or ""),
        requested_transport_url_sha256=url_sha256(requested_transport_url),
    )
    if not _scheduled_alias_redirect_final_matches_lineage(
        redirect,
        source_lineage=source_lineage,
        target_lineage=target_lineage,
    ):
        raise InvalidControlledRun("scheduled alias redirect did not reach the reviewed target URL")
    record = {
        "schema_version": 1,
        "institution_id": str(resolution["institution_id"]).lower(),
        "decision_id": resolution["decision_id"],
        "decision_sha256": resolution["decision_sha256"],
        "decision_manifest_sha256": resolution["decision_manifest_sha256"],
        "inventory_sha256": resolution["inventory_sha256"],
        "source_staging_id": source_id,
        "source_url_sha256": source_binding["url_sha256"],
        "source_state_sha256": stable_json_sha256(source_lineage),
        "target_staging_id": selected_id,
        "target_url_sha256": target_lineage["staging_url_sha256"],
        "course_id": str(resolution["course_id"]).lower(),
        "cleansed_id": str(resolution["cleansed_id"]).lower(),
        "enriched_id": str(resolution["enriched_id"]).lower(),
        "content_sha256": content_sha256,
        "redirect_observation": redirect,
        "redirect_observation_sha256": stable_json_sha256(redirect),
    }
    return record


def validate_scheduled_alias_redirect_coverage_record(
    record: Any,
    *,
    resolutions: list[dict[str, Any]],
    entries: list[dict[str, Any]],
    discovery_rows: list[dict[str, Any]],
) -> None:
    if (
        not isinstance(record, dict)
        or set(record) != _SCHEDULED_ALIAS_REDIRECT_COVERAGE_FIELDS
        or record.get("schema_version") != 1
        or any(not _valid_uuid(record.get(key)) for key in (
            "institution_id", "source_staging_id", "target_staging_id", "course_id", "cleansed_id", "enriched_id"
        ))
        or any(not _valid_sha256(record.get(key)) for key in (
            "decision_sha256", "decision_manifest_sha256", "inventory_sha256", "source_url_sha256",
            "source_state_sha256", "target_url_sha256", "content_sha256", "redirect_observation_sha256"
        ))
    ):
        raise InvalidControlledRun("scheduled alias redirect coverage shape is invalid")
    resolution = next((
        item for item in resolutions
        if isinstance(item, dict) and item.get("decision_id") == record.get("decision_id")
    ), None)
    if not isinstance(resolution, dict):
        raise InvalidControlledRun("scheduled alias redirect coverage decision is absent")
    source_id = str(record["source_staging_id"]).lower()
    target_id = str(record["target_staging_id"]).lower()
    binding = next((
        item for item in resolution.get("ignored_discovery_bindings", [])
        if isinstance(item, dict) and str(item.get("staging_id") or "").lower() == source_id
    ), None)
    source_lineage = next((
        item for item in resolution.get("observed_lineage", [])
        if isinstance(item, dict) and str(item.get("staging_id") or "").lower() == source_id
    ), None)
    target_lineage = next((
        item for item in resolution.get("observed_lineage", [])
        if isinstance(item, dict) and str(item.get("staging_id") or "").lower() == target_id
    ), None)
    target_entries = [item for item in entries if str(item.get("staging_id") or "").lower() == target_id]
    target_discoveries = [item for item in discovery_rows if str(item.get("staging_id") or "").lower() == target_id]
    if (
        resolution.get("basis") != "versioned_owner_decision"
        or record.get("institution_id") != resolution.get("institution_id")
        or record.get("decision_sha256") != resolution.get("decision_sha256")
        or record.get("decision_manifest_sha256") != resolution.get("decision_manifest_sha256")
        or record.get("inventory_sha256") != resolution.get("inventory_sha256")
        or source_id not in {str(value).lower() for value in resolution.get("ignored_staging_ids", [])}
        or source_id == str(resolution.get("selected_staging_id") or "").lower()
        or target_id != str(resolution.get("selected_staging_id") or "").lower()
        or not isinstance(binding, dict)
        or binding.get("initial_status") != "processed"
        or binding.get("kind") != "refresh_existing"
        or binding.get("institution_id") != record.get("institution_id")
        or binding.get("url_sha256") != record.get("source_url_sha256")
        or not isinstance(source_lineage, dict)
        or record.get("source_state_sha256") != stable_json_sha256(source_lineage)
        or not isinstance(target_lineage, dict)
        or record.get("target_url_sha256") != target_lineage.get("staging_url_sha256")
        or record.get("course_id") != resolution.get("course_id")
        or record.get("cleansed_id") != resolution.get("cleansed_id")
        or record.get("enriched_id") != resolution.get("enriched_id")
        or record.get("redirect_observation_sha256") != stable_json_sha256(record.get("redirect_observation"))
        or (target_entries and (
            len(target_entries) != 1
            or target_entries[0].get("institution_id") != record.get("institution_id")
            or target_entries[0].get("kind") != "refresh_existing"
            or target_entries[0].get("course_id") != record.get("course_id")
            or target_entries[0].get("content_sha256") != record.get("content_sha256")
        ))
        or (not target_entries and (
            record.get("content_sha256") != resolution.get("selected_content_sha256")
            or not target_discoveries
        ))
        or any(str(item.get("staging_id") or "").lower() == source_id for item in entries)
    ):
        raise InvalidControlledRun("scheduled alias redirect coverage decision or holder changed")
    observation = _validate_scheduled_alias_redirect_observation(
        record.get("redirect_observation"),
        source_identity_url_sha256=(
            source_lineage.get("staging_identity_url_sha256", "")
            if isinstance(source_lineage, dict) else ""
        ),
        identity_url_sha256=resolution.get("url_sha256", ""),
        requested_transport_url_sha256=(
            record.get("redirect_observation", {}).get("requested_url_sha256")
            if isinstance(record.get("redirect_observation"), dict)
            else ""
        ),
    )
    if not _scheduled_alias_redirect_final_matches_lineage(
        observation,
        source_lineage=source_lineage,
        target_lineage=target_lineage,
    ):
        raise InvalidControlledRun("scheduled alias redirect did not reach the reviewed target URL")


def build_scheduled_alias_transition_receipt(
    resolution: Mapping[str, Any],
    post_lineage: list[dict[str, Any]],
    *,
    window_binding_sha256: str,
    run_id: str,
    run_attempt: int,
    source_sha: str,
    window_alias_resolution_sha256: str,
) -> dict[str, Any]:
    """Seal an exact post-Sync alias transition into private continuation state."""
    if not isinstance(resolution, Mapping) or resolution.get("basis") != "versioned_owner_decision":
        raise InvalidControlledRun("scheduled alias transition source resolution is invalid")
    institution_id = str(resolution.get("institution_id") or "").lower()
    selected_id = str(resolution.get("selected_staging_id") or "").lower()
    selected_course_id = str(resolution.get("course_id") or "").lower()
    ignored_ids = resolution.get("ignored_staging_ids")
    ignored_course_ids = resolution.get("ignored_course_ids")
    pre_lineage = resolution.get("reviewed_lineage")
    if (
        not _valid_uuid(institution_id)
        or not _valid_uuid(selected_id)
        or not _valid_uuid(selected_course_id)
        or not isinstance(ignored_ids, list)
        or not isinstance(ignored_course_ids, list)
        or not _valid_sha256(window_binding_sha256)
        or not isinstance(run_id, str)
        or not run_id.isdigit()
        or isinstance(run_attempt, bool)
        or not isinstance(run_attempt, int)
        or run_attempt < 1
        or not isinstance(source_sha, str)
        or not _SOURCE_SHA.fullmatch(source_sha)
        or not _valid_sha256(window_alias_resolution_sha256)
        or not _valid_sha256(resolution.get("decision_sha256"))
        or not _valid_sha256(resolution.get("decision_manifest_sha256"))
        or not _valid_sha256(resolution.get("reviewed_lineage_sha256"))
        or not isinstance(pre_lineage, list)
    ):
        raise InvalidControlledRun("scheduled alias transition source binding is malformed")
    pre_rows = _validate_scheduled_alias_lineage_evidence(
        pre_lineage, institution_id=institution_id, require_editorial_transition=True
    )
    post_rows = _validate_scheduled_alias_lineage_evidence(
        post_lineage, institution_id=institution_id, require_editorial_transition=True
    )
    decision_lineage = [
        {key: row.get(key) for key in _SCHEDULED_ALIAS_REVIEWED_LINEAGE_FIELDS}
        for row in pre_rows
    ]
    if stable_json_sha256(decision_lineage) != resolution["reviewed_lineage_sha256"]:
        raise InvalidControlledRun("scheduled alias transition pre-lineage digest changed")
    _validate_scheduled_alias_transition_delta(
        pre_rows,
        post_rows,
        selected_staging_id=selected_id,
        selected_course_id=selected_course_id,
        ignored_staging_ids=ignored_ids,
        institution_id=institution_id,
    )
    receipt = {
        "schema_version": 1,
        "institution_id": institution_id,
        "window_binding_sha256": window_binding_sha256,
        "run_id": run_id,
        "run_attempt": run_attempt,
        "source_sha": source_sha,
        "window_alias_resolution_sha256": window_alias_resolution_sha256,
        "source_resolution_sha256": stable_json_sha256(dict(resolution)),
        "decision_id": resolution.get("decision_id"),
        "decision_sha256": resolution["decision_sha256"],
        "decision_manifest_sha256": resolution["decision_manifest_sha256"],
        "identity_url_sha256": resolution.get("url_sha256"),
        "inventory_sha256": resolution.get("inventory_sha256"),
        "selected_staging_id": selected_id,
        "selected_course_id": selected_course_id,
        "ignored_staging_ids": sorted(value.lower() for value in ignored_ids),
        "ignored_course_ids": sorted(value.lower() for value in ignored_course_ids),
        "pre_lineage": pre_rows,
        "pre_lineage_sha256": stable_json_sha256(pre_rows),
        "post_lineage": post_rows,
        "post_lineage_sha256": stable_json_sha256(post_rows),
    }
    if (
        not isinstance(receipt["decision_id"], str)
        or not _valid_sha256(receipt["source_resolution_sha256"])
        or not _valid_sha256(receipt["identity_url_sha256"])
        or not _valid_sha256(receipt["inventory_sha256"])
    ):
        raise InvalidControlledRun("scheduled alias transition decision binding is malformed")
    receipt["receipt_sha256"] = stable_json_sha256(receipt)
    return receipt


def validate_scheduled_alias_transition_receipt(
    receipt: Mapping[str, Any],
    *,
    decision: Mapping[str, Any],
    decision_manifest_sha256: str,
    current_lineage: list[dict[str, Any]],
    window_binding_sha256: str,
    current_run_id: str,
    institution_id: str,
) -> str:
    """Fail closed unless a prior run's private post-Sync receipt matches exactly."""
    if not isinstance(receipt, Mapping) or set(receipt) != _SCHEDULED_ALIAS_TRANSITION_RECEIPT_FIELDS:
        raise InvalidControlledRun("scheduled alias transition receipt is malformed")
    payload = dict(receipt)
    receipt_sha256 = payload.pop("receipt_sha256", None)
    if (
        payload.get("schema_version") != 1
        or payload.get("institution_id") != institution_id.lower()
        or payload.get("window_binding_sha256") != window_binding_sha256
        or not isinstance(payload.get("run_id"), str)
        or not payload["run_id"].isdigit()
        or payload.get("run_id") == str(current_run_id)
        or isinstance(payload.get("run_attempt"), bool)
        or not isinstance(payload.get("run_attempt"), int)
        or payload["run_attempt"] < 1
        or not isinstance(payload.get("source_sha"), str)
        or not _SOURCE_SHA.fullmatch(payload["source_sha"])
        or not _valid_sha256(payload.get("window_alias_resolution_sha256"))
        or not _valid_sha256(payload.get("source_resolution_sha256"))
        or not _valid_sha256(payload.get("decision_manifest_sha256"))
        or not _valid_sha256(receipt_sha256)
        or stable_json_sha256(payload) != receipt_sha256
        or payload.get("decision_id") != decision.get("decision_id")
        or payload.get("decision_sha256") != stable_json_sha256(dict(decision))
        or payload.get("decision_manifest_sha256") != decision_manifest_sha256
        or payload.get("identity_url_sha256") != url_sha256(decision.get("identity_url", ""))
        or payload.get("inventory_sha256") != decision.get("inventory_sha256")
        or payload.get("selected_staging_id") != str(decision.get("selected_staging_id") or "").lower()
        or payload.get("selected_course_id") != str(
            (decision.get("selected_lineage") or {}).get("course_id") or ""
        ).lower()
        or payload.get("ignored_staging_ids") != sorted(
            str(value).lower() for value in decision.get("ignored_staging_ids", [])
        )
        or payload.get("ignored_course_ids") != sorted(
            str(value).lower() for value in (decision.get("selected_lineage") or {}).get("ignored_course_ids", [])
        )
        or not _valid_sha256(payload.get("pre_lineage_sha256"))
        or stable_json_sha256(payload.get("pre_lineage")) != payload.get("pre_lineage_sha256")
        or not _valid_sha256(payload.get("post_lineage_sha256"))
        or stable_json_sha256(payload.get("post_lineage")) != payload.get("post_lineage_sha256")
    ):
        raise InvalidControlledRun("scheduled alias transition receipt binding changed")
    pre_rows = _validate_scheduled_alias_lineage_evidence(
        payload.get("pre_lineage"), institution_id=institution_id, require_editorial_transition=True
    )
    post_rows = _validate_scheduled_alias_lineage_evidence(
        payload.get("post_lineage"), institution_id=institution_id, require_editorial_transition=True
    )
    expected_pre = (decision.get("selected_lineage") or {}).get("reviewed_lineage")
    expected_pre_digest = (decision.get("selected_lineage") or {}).get("reviewed_lineage_sha256")
    actual_pre_projection = [
        {key: row.get(key) for key in _SCHEDULED_ALIAS_REVIEWED_LINEAGE_FIELDS}
        for row in pre_rows
    ]
    if (
        actual_pre_projection != expected_pre
        or stable_json_sha256(actual_pre_projection) != expected_pre_digest
        or post_rows != _validate_scheduled_alias_lineage_evidence(
            current_lineage, institution_id=institution_id, require_editorial_transition=True
        )
    ):
        raise InvalidControlledRun("scheduled alias transition current content drifted")
    _validate_scheduled_alias_transition_delta(
        pre_rows,
        post_rows,
        selected_staging_id=payload["selected_staging_id"],
        selected_course_id=payload["selected_course_id"],
        ignored_staging_ids=payload["ignored_staging_ids"],
        institution_id=institution_id,
    )
    return str(receipt_sha256)


@dataclass(frozen=True)
class FG2ScheduledAliasDecisionManifest:
    """Versioned, digest-bound input for explicitly reviewed scheduled aliases.

    This is deliberately separate from `reviewed_exact` lot selection and from
    the cohort manifest's output-only `resolved_staging_aliases` receipt.
    """

    payload: dict[str, Any]
    sha256: str

    @classmethod
    def load(cls, path: str | Path) -> "FG2ScheduledAliasDecisionManifest":
        source = Path(path)
        try:
            raw = source.read_bytes()
            payload = json.loads(raw)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise InvalidControlledRun("scheduled alias decision manifest is missing or invalid JSON") from exc
        return cls.from_payload(payload, sha256=hashlib.sha256(raw).hexdigest())

    @classmethod
    def from_payload(
        cls, payload: Any, *, sha256: str | None = None
    ) -> "FG2ScheduledAliasDecisionManifest":
        if (
            not isinstance(payload, dict)
            or set(payload) != {"schema_version", "decisions"}
            or payload.get("schema_version") != 4
            or not isinstance(payload.get("decisions"), list)
        ):
            raise InvalidControlledRun("scheduled alias decision manifest schema is invalid")
        seen_ids: set[str] = set()
        seen_keys: set[tuple[str, str]] = set()
        for decision in payload["decisions"]:
            if not isinstance(decision, dict) or set(decision) != _SCHEDULED_ALIAS_DECISION_FIELDS:
                raise InvalidControlledRun("scheduled alias decision shape is invalid")
            decision_id = decision.get("decision_id")
            institution_id = decision.get("institution_id")
            identity_url = decision.get("identity_url")
            selected_id = decision.get("selected_staging_id")
            ignored_ids = decision.get("ignored_staging_ids")
            inventory = decision.get("inventory")
            lineage = decision.get("selected_lineage")
            course_inventory = lineage.get("course_inventory") if isinstance(lineage, dict) else None
            ignored_course_ids = lineage.get("ignored_course_ids") if isinstance(lineage, dict) else None
            reviewed_lineage = lineage.get("reviewed_lineage") if isinstance(lineage, dict) else None
            approval_reference = decision.get("approval_reference")
            supersedes_sha = decision.get("supersedes_decision_sha256")
            if (
                not isinstance(decision_id, str)
                or not _SCHEDULED_ALIAS_DECISION_ID.fullmatch(decision_id)
                or not _valid_uuid(institution_id)
                or not isinstance(identity_url, str)
                or not identity_url
                or _normalize_url(identity_url) != identity_url
                or not _valid_uuid(selected_id)
                or not isinstance(ignored_ids, list)
                or not 1 <= len(ignored_ids) <= 2
                or any(not _valid_uuid(value) for value in ignored_ids)
                or not isinstance(inventory, list)
                or not 2 <= len(inventory) <= 3
                or not _valid_sha256(decision.get("inventory_sha256"))
                or not isinstance(lineage, dict)
                or set(lineage) != _SCHEDULED_ALIAS_LINEAGE_FIELDS
                or not isinstance(ignored_course_ids, list)
                or len(ignored_course_ids) > 2
                or any(not _valid_uuid(value) for value in ignored_course_ids)
                or not isinstance(course_inventory, list)
                or not 1 <= len(course_inventory) <= 3
                or not _valid_sha256(lineage.get("course_inventory_sha256"))
                or not isinstance(reviewed_lineage, list)
                or not 2 <= len(reviewed_lineage) <= 3
                or not _valid_sha256(lineage.get("reviewed_lineage_sha256"))
                or (supersedes_sha is not None and not _valid_sha256(supersedes_sha))
                or not isinstance(approval_reference, str)
                or not approval_reference.strip()
                or len(approval_reference) > 160
            ):
                raise InvalidControlledRun("scheduled alias decision fields are invalid")
            normalized_institution = institution_id.lower()
            normalized_selected = selected_id.lower()
            normalized_ignored = [value.lower() for value in ignored_ids]
            if (
                len(set(normalized_ignored)) != len(normalized_ignored)
                or normalized_selected in normalized_ignored
                or decision_id in seen_ids
            ):
                raise InvalidControlledRun("scheduled alias decision repeats an identity")
            normalized_ignored_courses = [value.lower() for value in ignored_course_ids]
            normalized_course_inventory = []
            course_ids: set[str] = set()
            for course in course_inventory:
                if not isinstance(course, dict) or set(course) != _SCHEDULED_ALIAS_COURSE_FIELDS:
                    raise InvalidControlledRun("scheduled alias course binding shape is invalid")
                if (
                    not _valid_uuid(course.get("course_id"))
                    or not _valid_uuid(course.get("institution_id"))
                    or course["institution_id"].lower() != normalized_institution
                    or not _valid_sha256(course.get("url_sha256"))
                ):
                    raise InvalidControlledRun("scheduled alias course binding is invalid")
                course_id = course["course_id"].lower()
                if course_id in course_ids:
                    raise InvalidControlledRun("scheduled alias course inventory repeats a course ID")
                course_ids.add(course_id)
                normalized_course_inventory.append(dict(course, course_id=course_id, institution_id=normalized_institution))
            normalized_course_inventory.sort(key=lambda item: item["course_id"])
            selected_course_id = str(lineage.get("course_id") or "").lower()
            if (
                course_ids != {selected_course_id, *normalized_ignored_courses}
                or len(set(normalized_ignored_courses)) != len(normalized_ignored_courses)
                or selected_course_id in normalized_ignored_courses
                or stable_json_sha256(normalized_course_inventory) != lineage["course_inventory_sha256"]
            ):
                raise InvalidControlledRun("scheduled alias course inventory digest or selection is inconsistent")
            row_ids: set[str] = set()
            normalized_inventory = []
            for row in inventory:
                if not isinstance(row, dict) or set(row) != _SCHEDULED_ALIAS_ROW_FIELDS:
                    raise InvalidControlledRun("scheduled alias inventory binding shape is invalid")
                if (
                    not _valid_uuid(row.get("staging_id"))
                    or not _valid_uuid(row.get("institution_id"))
                    or row["institution_id"].lower() != normalized_institution
                    or not _valid_sha256(row.get("url_sha256"))
                    or any(
                        value is not None and not _valid_sha256(value)
                        for value in (row.get("effective_url_sha256"), row.get("canonical_url_sha256"))
                    )
                ):
                    raise InvalidControlledRun("scheduled alias inventory binding is invalid")
                row_id = row["staging_id"].lower()
                if row_id in row_ids:
                    raise InvalidControlledRun("scheduled alias inventory repeats a staging ID")
                row_ids.add(row_id)
                normalized_inventory.append(dict(row, staging_id=row_id, institution_id=normalized_institution))
            normalized_inventory.sort(key=lambda item: item["staging_id"])
            if (
                row_ids != {normalized_selected, *normalized_ignored}
                or normalized_selected not in row_ids
                or stable_json_sha256(normalized_inventory) != decision["inventory_sha256"]
            ):
                raise InvalidControlledRun("scheduled alias inventory digest or selection is inconsistent")
            normalized_reviewed_lineage = []
            reviewed_staging_ids: set[str] = set()
            reviewed_course_ids: set[str] = set()
            for reviewed in reviewed_lineage:
                if not isinstance(reviewed, dict) or set(reviewed) != _SCHEDULED_ALIAS_REVIEWED_LINEAGE_FIELDS:
                    raise InvalidControlledRun("scheduled alias reviewed lineage shape is invalid")
                staging_id = reviewed.get("staging_id")
                if not _valid_uuid(staging_id):
                    raise InvalidControlledRun("scheduled alias reviewed lineage identity is invalid")
                normalized_staging_id = staging_id.lower()
                if (
                    normalized_staging_id in reviewed_staging_ids
                    or normalized_staging_id not in row_ids
                    or not _valid_sha256(reviewed.get("staging_content_sha256"))
                ):
                    raise InvalidControlledRun("scheduled alias reviewed lineage repeats or omits staging content")
                normalized_reviewed = dict(reviewed, staging_id=normalized_staging_id)
                for id_field, sha_field in (
                    ("cleansed_id", "cleansed_content_sha256"),
                    ("enriched_id", "enriched_content_sha256"),
                    ("course_id", "course_content_sha256"),
                ):
                    row_id = reviewed.get(id_field)
                    row_sha = reviewed.get(sha_field)
                    if row_id is None:
                        if row_sha is not None:
                            raise InvalidControlledRun("scheduled alias reviewed lineage digest lacks its row ID")
                        normalized_reviewed[id_field] = None
                        continue
                    if not _valid_uuid(row_id) or not _valid_sha256(row_sha):
                        raise InvalidControlledRun("scheduled alias reviewed lineage content binding is invalid")
                    normalized_reviewed[id_field] = row_id.lower()
                if normalized_reviewed["enriched_id"] is not None and normalized_reviewed["cleansed_id"] is None:
                    raise InvalidControlledRun("scheduled alias reviewed enrichment lacks its cleansing lineage")
                course_id = normalized_reviewed["course_id"]
                editorial_sha = reviewed.get("editorial_state_sha256")
                if course_id is None:
                    if editorial_sha is not None:
                        raise InvalidControlledRun("scheduled alias editorial digest lacks its course ID")
                else:
                    if not _valid_sha256(editorial_sha) or course_id not in course_ids:
                        raise InvalidControlledRun("scheduled alias reviewed editorial/course binding is invalid")
                    if course_id in reviewed_course_ids:
                        raise InvalidControlledRun("scheduled alias reviewed lineage repeats a course ID")
                    reviewed_course_ids.add(course_id)
                reviewed_staging_ids.add(normalized_staging_id)
                normalized_reviewed_lineage.append(normalized_reviewed)
            normalized_reviewed_lineage.sort(key=lambda item: item["staging_id"])
            selected_review = next(
                (row for row in normalized_reviewed_lineage if row["staging_id"] == normalized_selected),
                None,
            )
            if (
                reviewed_staging_ids != row_ids
                or selected_review is None
                or selected_review["cleansed_id"] is None
                or selected_review["enriched_id"] is None
                or selected_review["course_id"] != selected_course_id
                or reviewed_course_ids != course_ids
                or stable_json_sha256(normalized_reviewed_lineage) != lineage["reviewed_lineage_sha256"]
            ):
                raise InvalidControlledRun("scheduled alias reviewed lineage digest or selection is inconsistent")
            lineage = dict(
                lineage,
                course_id=selected_course_id,
                ignored_course_ids=sorted(normalized_ignored_courses),
                course_inventory=normalized_course_inventory,
                reviewed_lineage=normalized_reviewed_lineage,
            )
            key = (normalized_institution, url_sha256(identity_url))
            if key in seen_keys:
                raise InvalidControlledRun("scheduled alias decision URL is duplicated")
            seen_ids.add(decision_id)
            seen_keys.add(key)
        actual_sha = sha256 or stable_json_sha256(payload)
        if not _valid_sha256(actual_sha):
            raise InvalidControlledRun("scheduled alias decision manifest digest is invalid")
        return cls(payload=json.loads(json.dumps(payload)), sha256=actual_sha.lower())

    def for_identity(self, institution_id: str, identity_url: str) -> dict[str, Any] | None:
        key_institution = str(institution_id or "").lower()
        key_url = url_sha256(_normalize_url(identity_url or "")) if identity_url else ""
        matches = [
            decision for decision in self.payload["decisions"]
            if decision["institution_id"].lower() == key_institution
            and url_sha256(decision["identity_url"]) == key_url
        ]
        if len(matches) > 1:
            raise InvalidControlledRun("scheduled alias decision lookup is ambiguous")
        return dict(matches[0]) if matches else None

    @property
    def empty(self) -> bool:
        return not self.payload["decisions"]


def url_sha256(url: str) -> str:
    return hashlib.sha256(_canonical_request_url(url).encode("utf-8")).hexdigest()


def cleanse_course_url(url: str) -> str:
    """Mirror the URL grouping performed by cleansing_worker for manifest checks."""
    clean_url = str(url or "").rstrip("/") + "/"
    for suffix in _CLEANSING_URL_SUFFIXES:
        pattern = re.escape(suffix) + r"/?$"
        if re.search(pattern, clean_url, re.IGNORECASE):
            return re.sub(pattern, "", clean_url, flags=re.IGNORECASE).rstrip("/") + "/"
    return clean_url


def cleansed_url_sha256(url: str) -> str:
    return url_sha256(cleanse_course_url(url))


def cleansed_url_sha256_for_record(
    requested_url: str,
    *,
    effective_url: str | None = None,
    canonical_url: str | None = None,
) -> str:
    """Hash the same canonical/effective/requested URL identity cleansing selects."""
    identity_url = _normalize_url(canonical_url or effective_url or requested_url)
    return cleansed_url_sha256(identity_url)


def manifest_semantic_url_sha256(entry: dict, persisted_url: str) -> str:
    """Recovery binds the literal persisted key. Compare semantic URLs in normalized form.

    Callers check the exact persisted key separately. A preserved raw key
    with a different manifest target must still resolve to that target.
    """
    expected = entry.get("cleansed_url_sha256", entry["url_sha256"])
    if url_sha256(persisted_url) == expected:
        return cleansed_url_sha256_for_record(persisted_url)
    return expected


def validate_harvester_run_mode(
    *,
    controlled: bool,
    scheduled: bool,
    cohort_manifest: str | None,
    approved_lot_manifest: str | None,
    approved_lot_reference: str | None,
    approved_lot_sha256: str | None,
    max_urls: int | None,
    event_name: str,
    git_ref: str,
    approved_lot_selection: str = "rotation_prefix",
) -> str:
    """Keep ordinary schedule cohorts distinct from the manually reviewed lot."""
    if approved_lot_selection not in FG2_APPROVED_LOT_SELECTION_MODES:
        raise InvalidControlledRun("approved FG2 lot selection mode is unsupported")
    if controlled and scheduled:
        raise InvalidControlledRun("harvester cannot be both controlled-first-run and scheduled")
    if controlled:
        if event_name != "workflow_dispatch" or git_ref != "refs/heads/main":
            raise InvalidControlledRun("controlled first run requires manual workflow_dispatch on main")
        if max_urls != FG2_LIMITS["max_urls_per_institution"] or not cohort_manifest:
            raise InvalidControlledRun("controlled first run requires the exact URL bound and cohort manifest")
        if not all((approved_lot_manifest, approved_lot_reference, approved_lot_sha256)):
            raise InvalidControlledRun("controlled first run requires the reviewed FG2 lot binding")
        return "controlled_first_run"
    if approved_lot_selection != "rotation_prefix":
        raise InvalidControlledRun("reviewed-exact lot selection requires a controlled manual first run")
    if scheduled:
        if (
            max_urls != FG2_LIMITS["max_urls_per_institution"]
            or not cohort_manifest
            or any((approved_lot_manifest, approved_lot_reference, approved_lot_sha256))
        ):
            raise InvalidControlledRun("scheduled cohort requires only the exact URL bound and cohort manifest")
        if event_name != "schedule" or git_ref != "refs/heads/main":
            raise InvalidControlledRun("scheduled cohort is limited to the main-branch schedule")
        return "scheduled_cohort"
    if any((cohort_manifest, approved_lot_manifest, approved_lot_reference, approved_lot_sha256)):
        raise InvalidControlledRun("ordinary harvester cannot receive cohort or approved-lot bindings")
    return "ordinary"


APPROVED_LOT_MAX_BYTES = 40 * 1024
FG2_APPROVED_LOT_SELECTION_MODES = frozenset({"rotation_prefix", "reviewed_exact"})
_APPROVED_REFERENCE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}$")
_APPROVED_SNAPSHOT_KEYS = (
    "staging_rows",
    "course_rows",
    "cleansed_rows",
    "enriched_rows",
)
_PAGINATION_QUERY_KEYS = frozenset({
    "page", "paged", "offset", "limit", "per_page", "page_size", "pagesize"
})
_TRACKING_QUERY_KEYS = frozenset({"gclid", "fbclid", "msclkid"})


def reviewed_exact_progress_missing(cohort_manifest: Any, effective_count: int) -> bool:
    """Require each non-empty manual reviewed_exact stage to do real work."""
    if cohort_manifest is None or effective_count > 0:
        return False
    payload = getattr(cohort_manifest, "payload", {})
    if not isinstance(payload, dict):
        return False
    return bool(
        payload.get("approved_lot_selection", "rotation_prefix") == "reviewed_exact"
        and getattr(cohort_manifest, "staging_ids", ())
        and not payload.get("recovery_source")
    )


@dataclass(frozen=True)
class FG2ApprovedLotManifest:
    """Human-reviewed, immutable course-detail scope for a controlled FG2 run.

    Profile seeds remain bound in the institution fingerprint, but discovery
    source URLs are not course candidates and therefore need not appear in the
    detail URL scope.
    """

    payload: dict[str, Any]
    sha256: str

    @classmethod
    def load(
        cls,
        path: str | Path,
        *,
        expected_sha256: str,
        expected_reference: str,
        expected_source_sha: str,
        expected_selection_mode: str | None = None,
    ) -> "FG2ApprovedLotManifest":
        try:
            raw = Path(path).read_bytes()
            payload = json.loads(raw)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise InvalidControlledRun("approved FG2 lot is missing or invalid JSON") from exc
        return cls.from_bytes(
            raw,
            payload,
            expected_sha256=expected_sha256,
            expected_reference=expected_reference,
            expected_source_sha=expected_source_sha,
            expected_selection_mode=expected_selection_mode,
        )

    @classmethod
    def from_base64(
        cls,
        encoded: str,
        *,
        path: str | Path,
        expected_sha256: str,
        expected_reference: str,
        expected_source_sha: str,
        expected_selection_mode: str | None = None,
    ) -> "FG2ApprovedLotManifest":
        if not isinstance(encoded, str) or not encoded or len(encoded) > 4 * APPROVED_LOT_MAX_BYTES // 3 + 8:
            raise InvalidControlledRun("approved FG2 lot payload is missing or too large")
        try:
            raw = base64.b64decode(encoded, validate=True)
            payload = json.loads(raw)
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise InvalidControlledRun("approved FG2 lot payload is invalid") from exc
        approved = cls.from_bytes(
            raw,
            payload,
            expected_sha256=expected_sha256,
            expected_reference=expected_reference,
            expected_source_sha=expected_source_sha,
            expected_selection_mode=expected_selection_mode,
        )
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
        finally:
            try:
                os.chmod(target, 0o600)
            except OSError:
                pass
        return approved

    @classmethod
    def from_bytes(
        cls,
        raw: bytes,
        payload: Any,
        *,
        expected_sha256: str,
        expected_reference: str,
        expected_source_sha: str,
        expected_selection_mode: str | None = None,
    ) -> "FG2ApprovedLotManifest":
        digest = hashlib.sha256(raw).hexdigest()
        if len(raw) > APPROVED_LOT_MAX_BYTES:
            raise InvalidControlledRun("approved FG2 lot exceeds its size limit")
        if not _valid_sha256(expected_sha256) or digest != expected_sha256.lower():
            raise InvalidControlledRun("approved FG2 lot digest mismatch")
        validated = cls.validate_payload(
            payload,
            expected_reference=expected_reference,
            expected_source_sha=expected_source_sha,
            expected_selection_mode=expected_selection_mode,
        )
        return cls(validated, digest)

    @classmethod
    def validate_payload(
        cls,
        payload: Any,
        *,
        expected_reference: str,
        expected_source_sha: str,
        expected_selection_mode: str | None = None,
    ) -> dict[str, Any]:
        if not isinstance(payload, dict) or payload.get("schema_version") != 1:
            raise InvalidControlledRun("unsupported approved FG2 lot schema")
        reference = payload.get("reference")
        if (
            not isinstance(reference, str)
            or not _APPROVED_REFERENCE.fullmatch(reference)
            or reference != expected_reference
        ):
            raise InvalidControlledRun("approved FG2 lot reference mismatch")
        source_sha = payload.get("source_sha")
        if (
            not isinstance(source_sha, str)
            or not _SOURCE_SHA.fullmatch(source_sha)
            or source_sha != expected_source_sha.lower()
        ):
            raise InvalidControlledRun("approved FG2 lot source SHA mismatch")
        if payload.get("limits") != FG2_LIMITS:
            raise InvalidControlledRun("approved FG2 lot limits differ from the reviewed candidate")
        selection_mode = payload.get("selection_mode", "rotation_prefix")
        if selection_mode not in FG2_APPROVED_LOT_SELECTION_MODES:
            raise InvalidControlledRun("approved FG2 lot selection mode is unsupported")
        if expected_selection_mode is not None and selection_mode != expected_selection_mode:
            raise InvalidControlledRun("approved FG2 lot selection mode does not match the dispatch")
        payload["selection_mode"] = selection_mode

        institutions = payload.get("institutions")
        if not isinstance(institutions, list) or not 1 <= len(institutions) <= 10:
            raise InvalidControlledRun("approved FG2 lot must contain 1..10 institutions")
        institution_ids: list[str] = []
        for item in institutions:
            if not isinstance(item, dict) or not _valid_uuid(item.get("institution_id")):
                raise InvalidControlledRun("approved FG2 lot contains an invalid institution")
            institution_id = item["institution_id"].lower()
            if institution_id in institution_ids:
                raise InvalidControlledRun("approved FG2 lot repeats an institution")
            institution_ids.append(institution_id)
            for field in ("institution_sha256", "profile_sha256", "seed_sha256"):
                if not _valid_sha256(item.get(field)):
                    raise InvalidControlledRun(f"approved FG2 lot has an invalid {field}")
            seed_urls = item.get("seed_urls")
            if not isinstance(seed_urls, list) or not seed_urls or len(seed_urls) > 10:
                raise InvalidControlledRun("approved FG2 lot has an invalid seed set")
            for seed in seed_urls:
                if not isinstance(seed, str):
                    raise InvalidControlledRun("approved FG2 lot seeds are malformed")
                validate_public_url_shape(seed)
                if urlsplit(seed).fragment:
                    raise InvalidControlledRun("approved FG2 lot seeds cannot contain fragments")
            try:
                normalized_seeds = [_canonical_source_url(seed) for seed in seed_urls if isinstance(seed, str)]
            except InvalidControlledRun as exc:
                raise InvalidControlledRun("approved FG2 lot has an invalid discovery seed") from exc
            if len(normalized_seeds) != len(seed_urls) or len(set(normalized_seeds)) != len(seed_urls):
                raise InvalidControlledRun("approved FG2 lot seeds are malformed or duplicated")
            if stable_json_sha256(normalized_seeds) != item["seed_sha256"]:
                raise InvalidControlledRun("approved FG2 lot seed digest does not match its seeds")
            item["seed_urls"] = normalized_seeds

        scope = payload.get("scope")
        if not isinstance(scope, list) or not scope:
            raise InvalidControlledRun("approved FG2 lot URL scope is empty")
        seen_urls: set[str] = set()
        seen_course_identities: set[str] = set()
        seen_snapshot_ids = {key: set() for key in _APPROVED_SNAPSHOT_KEYS}
        url_counts: dict[str, int] = {}
        for item in scope:
            if not isinstance(item, dict):
                raise InvalidControlledRun("approved FG2 lot contains an invalid URL scope row")
            institution_id = item.get("institution_id")
            if not _valid_uuid(institution_id) or institution_id.lower() not in institution_ids:
                raise InvalidControlledRun("approved FG2 lot URL belongs to an unapproved institution")
            raw_url = item.get("url")
            if not isinstance(raw_url, str) or len(raw_url) > 2048:
                raise InvalidControlledRun("approved FG2 lot URL is malformed")
            validate_public_url_shape(raw_url)
            parsed = urlsplit(raw_url)
            if parsed.query or parsed.fragment:
                raise InvalidControlledRun("approved FG2 lot URLs cannot contain query or fragment data")
            normalized_url = _approved_scope_url(raw_url)
            if normalized_url in seen_urls:
                raise InvalidControlledRun("approved FG2 lot repeats a URL")
            seen_urls.add(normalized_url)
            course_identity = course_identity_url(normalized_url)
            if course_identity in seen_course_identities:
                raise InvalidControlledRun("approved FG2 lot repeats a canonical course identity")
            seen_course_identities.add(course_identity)
            item["url"] = normalized_url
            if not _valid_sha256(item.get("url_sha256")) or item["url_sha256"] != url_sha256(normalized_url):
                raise InvalidControlledRun("approved FG2 lot URL digest mismatch")
            item["institution_id"] = institution_id.lower()
            if item.get("kind") not in {"new_discovery", "refresh_existing"}:
                raise InvalidControlledRun("approved FG2 lot has an invalid URL classification")
            snapshot = item.get("snapshot")
            if not isinstance(snapshot, dict) or set(snapshot) != set(_APPROVED_SNAPSHOT_KEYS):
                raise InvalidControlledRun("approved FG2 lot has an incomplete database snapshot")
            for key in _APPROVED_SNAPSHOT_KEYS:
                if not isinstance(snapshot[key], list):
                    raise InvalidControlledRun("approved FG2 lot has an invalid database snapshot")
            if len(snapshot["staging_rows"]) > 1 or len(snapshot["course_rows"]) > 1:
                raise InvalidControlledRun("approved FG2 lot URL resolves to multiple unique rows")
            if len(snapshot["cleansed_rows"]) > 1 or len(snapshot["enriched_rows"]) > 1:
                raise InvalidControlledRun("approved FG2 lot URL has ambiguous downstream references")
            for table_key, required in (
                ("staging_rows", ("id", "institution_id", "url", "status", "content_hash")),
                ("course_rows", ("id", "institution_id", "url", "is_active", "is_verified", "last_404_at")),
                ("cleansed_rows", ("id", "staging_id", "institution_id", "url", "status")),
                ("enriched_rows", ("id", "cleansed_id", "institution_id", "url", "status")),
            ):
                for row in snapshot[table_key]:
                    if not isinstance(row, dict) or any(field not in row for field in required):
                        raise InvalidControlledRun("approved FG2 lot snapshot row is incomplete")
                    if not _valid_uuid(row.get("id")) or str(row.get("institution_id", "")).lower() != institution_id.lower():
                        raise InvalidControlledRun("approved FG2 lot snapshot row has a mismatched owner")
                    row["id"] = row["id"].lower()
                    if row["id"] in seen_snapshot_ids[table_key]:
                        raise InvalidControlledRun("approved FG2 lot repeats a snapshot row identity")
                    seen_snapshot_ids[table_key].add(row["id"])
                    row["institution_id"] = row["institution_id"].lower()
                    row_url = row.get("url")
                    if not isinstance(row_url, str) or len(row_url) > 2048:
                        raise InvalidControlledRun("approved FG2 lot snapshot URL is malformed")
                    validate_public_url_shape(row_url)
                    row_url_parts = urlsplit(row_url)
                    row_identity = (
                        course_identity_url(row_url)
                        if table_key in {"course_rows", "cleansed_rows", "enriched_rows"}
                        else _approved_scope_url(row_url)
                    )
                    scope_identity = (
                        course_identity_url(normalized_url)
                        if table_key in {"course_rows", "cleansed_rows", "enriched_rows"}
                        else normalized_url
                    )
                    if row_url_parts.query or row_url_parts.fragment or row_identity != scope_identity:
                        raise InvalidControlledRun("approved FG2 lot snapshot URL does not match its scope")
                    for foreign_key in ("staging_id", "cleansed_id"):
                        if foreign_key in row and row[foreign_key] is not None and not _valid_uuid(row[foreign_key]):
                            raise InvalidControlledRun("approved FG2 lot snapshot has an invalid downstream reference")
                        if foreign_key in row and isinstance(row[foreign_key], str):
                            row[foreign_key] = row[foreign_key].lower()
                    if table_key == "course_rows" and (
                        not isinstance(row["is_active"], bool) or not isinstance(row["is_verified"], bool)
                    ):
                        raise InvalidControlledRun("approved FG2 lot course state is invalid")
                    if table_key == "course_rows" and row["last_404_at"] is not None and not isinstance(row["last_404_at"], str):
                        raise InvalidControlledRun("approved FG2 lot course 404 state is invalid")
                    if table_key == "staging_rows":
                        for identity_field in ("effective_url", "canonical_url"):
                            if identity_field not in row or row[identity_field] is None:
                                continue
                            identity_url = row[identity_field]
                            if not isinstance(identity_url, str) or len(identity_url) > 2048:
                                raise InvalidControlledRun(
                                    "approved FG2 lot staging URL identity is malformed"
                                )
                            validate_public_url_shape(identity_url)
                    if table_key == "staging_rows" and row["content_hash"] is not None and not _valid_sha256(row["content_hash"]):
                        raise InvalidControlledRun("approved FG2 lot staging hash is invalid")
                    if table_key == "staging_rows" and isinstance(row["content_hash"], str):
                        row["content_hash"] = row["content_hash"].lower()
                    if table_key in {"cleansed_rows", "enriched_rows"} and not isinstance(row["status"], str):
                        raise InvalidControlledRun("approved FG2 lot downstream status is invalid")
            course_rows = snapshot["course_rows"]
            if (item["kind"] == "refresh_existing") != bool(course_rows):
                raise InvalidControlledRun("approved FG2 lot classification does not match its course row")
            staging_rows = snapshot["staging_rows"]
            if staging_rows:
                staging_status = staging_rows[0]["status"]
                if staging_status == "discovered":
                    pass
                elif staging_status == "processed" and item["kind"] == "refresh_existing":
                    if not _valid_sha256(staging_rows[0].get("content_hash")):
                        raise InvalidControlledRun(
                            "approved FG2 processed refresh requires a valid prior content hash"
                        )
                    if len(course_rows) != 1:
                        raise InvalidControlledRun(
                            "approved FG2 processed refresh requires one existing course identity"
                        )
                    if len(snapshot["cleansed_rows"]) != 1 or len(snapshot["enriched_rows"]) != 1:
                        raise InvalidControlledRun(
                            "approved FG2 processed refresh requires verifiable downstream references"
                        )
                else:
                    raise InvalidControlledRun(
                        "approved FG2 lot cannot reopen this protected staging state"
                    )
            staging_ids = {row["id"] for row in snapshot["staging_rows"]}
            cleansed_ids = {row["id"] for row in snapshot["cleansed_rows"]}
            if any(row["staging_id"] not in staging_ids for row in snapshot["cleansed_rows"]):
                raise InvalidControlledRun("approved FG2 lot has a conflicting staging-to-cleansed reference")
            if any(row["cleansed_id"] not in cleansed_ids for row in snapshot["enriched_rows"]):
                raise InvalidControlledRun("approved FG2 lot has a conflicting cleansed-to-enriched reference")
            url_counts[institution_id.lower()] = url_counts.get(institution_id.lower(), 0) + 1
            if url_counts[institution_id.lower()] > FG2_LIMITS["max_urls_per_institution"]:
                raise InvalidControlledRun("approved FG2 lot exceeds the institution URL limit")

        if set(url_counts) != set(institution_ids):
            raise InvalidControlledRun(
                "approved FG2 lot must include at least one URL for every institution"
            )

        return payload

    @property
    def reference(self) -> str:
        return self.payload["reference"]

    @property
    def selection_mode(self) -> str:
        return self.payload.get("selection_mode", "rotation_prefix")

    @property
    def institution_ids(self) -> tuple[str, ...]:
        return tuple(item["institution_id"].lower() for item in self.payload["institutions"])

    def institution(self, institution_id: str) -> dict[str, Any]:
        normalized = institution_id.lower()
        matches = [
            item for item in self.payload["institutions"]
            if item["institution_id"].lower() == normalized
        ]
        if len(matches) != 1:
            raise InvalidControlledRun("institution is not uniquely present in the approved FG2 lot")
        return matches[0]

    def scope_for_institution(self, institution_id: str) -> list[dict[str, Any]]:
        normalized = institution_id.lower()
        return [item for item in self.payload["scope"] if item["institution_id"].lower() == normalized]

    def assert_institution_origin(self, institution_id: str, website_url: str) -> None:
        expected_origin = _origin(website_url)
        institution = self.institution(institution_id)
        if any(_origin(seed) != expected_origin for seed in institution["seed_urls"]):
            raise InvalidControlledRun("approved FG2 lot seed is outside the institution origin")
        if any(
            _origin(item["url"]) != expected_origin
            for item in self.scope_for_institution(institution_id)
        ):
            raise InvalidControlledRun("approved FG2 lot URL is outside the institution origin")


def _postgrest_url_in_filter(urls: list[str]) -> str:
    quoted = []
    for value in urls:
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        quoted.append(quote(f'"{escaped}"', safe=""))
    return f"url=in.({','.join(quoted)})"


def _ascii_case_insensitive_regex_literal(value: str) -> str:
    """Match URL scheme/host case-insensitively without folding path case."""
    pieces = []
    for character in value:
        if character.isascii() and character.isalpha():
            pieces.append(f"[{character.lower()}{character.upper()}]")
        else:
            pieces.append(re.escape(character))
    return "".join(pieces)


def _approved_url_alias_pattern(url: str) -> str:
    """Return an anchored regex for stored URLs with this normalized identity."""
    normalized = _approved_scope_url(url)
    parsed = urlsplit(normalized)
    if not parsed.scheme or not parsed.netloc:
        raise InvalidControlledRun("approved URL alias lookup requires an absolute URL")

    path = parsed.path
    if path == "/":
        # normalize_url preserves one root slash and collapses exactly one
        # trailing slash from a double-root path.
        path_pattern = r"//?"
    elif not path:
        path_pattern = ""
    else:
        segments = path[1:].split("/") if path.startswith("/") else path.split("/")
        path_pattern = "/" + "/".join(
            f"(en/)?{re.escape(segment)}" for segment in segments
        ) + "/?"

    return (
        _ascii_case_insensitive_regex_literal(parsed.scheme)
        + r"://"
        + _ascii_case_insensitive_regex_literal(parsed.netloc)
        + path_pattern
        + r"([?][^#]*)?(#.*)?"
    )


def _literal_choice_pattern(values: list[str]) -> str:
    """Match exactly these literals, factoring their shared prefix and suffix."""
    choices = sorted(set(values))
    if not choices:
        raise InvalidControlledRun("approved URL alias lookup requires literal choices")
    if len(choices) == 1:
        return re.escape(choices[0])

    prefix = choices[0]
    for value in choices[1:]:
        common = 0
        while common < min(len(prefix), len(value)) and prefix[common] == value[common]:
            common += 1
        prefix = prefix[:common]
        if not prefix:
            break

    residuals = [value[len(prefix):] for value in choices]
    suffix = residuals[0]
    for value in residuals[1:]:
        common = 0
        while common < min(len(suffix), len(value)) and suffix[-common - 1] == value[-common - 1]:
            common += 1
        suffix = suffix[len(suffix) - common:] if common else ""
        if not suffix:
            break

    terminal = object()
    root: dict[Any, Any] = {}
    for value in residuals:
        middle = value[:len(value) - len(suffix)] if suffix else value
        node = root
        for character in middle:
            node = node.setdefault(character, {})
        node[terminal] = True

    rendered: dict[int, str] = {}
    stack = [(root, False)]
    while stack:
        node, ready = stack.pop()
        children = sorted(
            ((character, child) for character, child in node.items() if character is not terminal),
            key=lambda item: item[0],
        )
        if not ready:
            stack.append((node, True))
            stack.extend((child, False) for _character, child in children)
            continue

        branches = [re.escape(character) + rendered[id(child)] for character, child in children]
        if node.get(terminal):
            rendered[id(node)] = "" if not branches else f"({'|'.join(branches)})?"
        elif not branches:
            raise InvalidControlledRun("approved URL alias literal trie is malformed")
        else:
            rendered[id(node)] = branches[0] if len(branches) == 1 else f"({'|'.join(branches)})"

    return re.escape(prefix) + rendered[id(root)] + re.escape(suffix)


def _url_path_alias_trie_pattern(paths: set[tuple[str, ...]]) -> str:
    """Factor shared path segments while preserving optional ``en/`` aliases."""
    if not paths:
        raise InvalidControlledRun("approved URL alias lookup requires at least one path")

    terminal = object()
    root: dict[Any, Any] = {}
    for segments in paths:
        node = root
        for segment in segments:
            node = node.setdefault(segment, {})
        node[terminal] = True

    signatures: dict[int, int] = {}
    interned_signatures: dict[tuple[bool, tuple[tuple[str, int], ...]], int] = {}
    next_signature = 0
    stack = [(root, False)]
    while stack:
        node, ready = stack.pop()
        children = sorted(
            ((segment, child) for segment, child in node.items() if segment is not terminal),
            key=lambda item: item[0],
        )
        if not ready:
            stack.append((node, True))
            stack.extend((child, False) for _segment, child in children)
            continue

        signature = (
            bool(node.get(terminal)),
            tuple((segment, signatures[id(child)]) for segment, child in children),
        )
        signature_id = interned_signatures.get(signature)
        if signature_id is None:
            signature_id = next_signature
            next_signature += 1
            interned_signatures[signature] = signature_id
        signatures[id(node)] = signature_id

    rendered: dict[int, str] = {}
    stack = [(root, False)]
    while stack:
        node, ready = stack.pop()
        children = sorted(
            ((segment, child) for segment, child in node.items() if segment is not terminal),
            key=lambda item: item[0],
        )
        if not ready:
            stack.append((node, True))
            stack.extend((child, False) for _segment, child in children)
            continue

        grouped_children: dict[int, list[tuple[str, dict[Any, Any]]]] = {}
        for segment, child in children:
            grouped_children.setdefault(signatures[id(child)], []).append((segment, child))
        branches = []
        for equivalent_children in sorted(grouped_children.values(), key=lambda group: group[0][0]):
            segment_pattern = _literal_choice_pattern([segment for segment, _child in equivalent_children])
            child_pattern = rendered[id(equivalent_children[0][1])]
            branches.append(f"/(en/)?{segment_pattern}{child_pattern}")
        if node.get(terminal):
            rendered[id(node)] = "" if not branches else f"({'|'.join(branches)})?"
        elif not branches:
            raise InvalidControlledRun("approved URL alias path trie is malformed")
        else:
            rendered[id(node)] = branches[0] if len(branches) == 1 else f"({'|'.join(branches)})"

    return rendered[id(root)]


def approved_url_alias_filter(urls: list[str]) -> str:
    """Build a compact anchored regex for the approved URL aliases."""
    if not urls:
        raise InvalidControlledRun("approved URL alias lookup requires at least one URL")

    groups: dict[str, dict[str, Any]] = {}
    suffix_pattern = r"([?][^#]*)?(#.*)?"
    for url in urls:
        normalized = _approved_scope_url(url)
        parsed = urlsplit(normalized)
        if not parsed.scheme or not parsed.netloc:
            raise InvalidControlledRun("approved URL alias lookup requires an absolute URL")
        origin_pattern = (
            _ascii_case_insensitive_regex_literal(parsed.scheme)
            + r"://"
            + _ascii_case_insensitive_regex_literal(parsed.netloc)
        )
        group = groups.setdefault(
            origin_pattern,
            {"empty_path": False, "root_path": False, "paths": set()},
        )
        if parsed.path == "/":
            group["root_path"] = True
        elif not parsed.path:
            group["empty_path"] = True
        else:
            segments = tuple(
                parsed.path[1:].split("/") if parsed.path.startswith("/") else parsed.path.split("/")
            )
            group["paths"].add(segments)

    origin_patterns = []
    for origin_pattern, group in sorted(groups.items()):
        path_patterns = []
        if group["empty_path"]:
            path_patterns.append("")
        if group["root_path"]:
            path_patterns.append("//?")
        if group["paths"]:
            path_patterns.append(_url_path_alias_trie_pattern(group["paths"]) + "/?")
        if not path_patterns:
            raise InvalidControlledRun("approved URL alias lookup has no path patterns")
        path_pattern = (
            path_patterns[0]
            if len(path_patterns) == 1
            else "(" + "|".join(f"({item})" for item in path_patterns) + ")"
        )
        origin_patterns.append(origin_pattern + path_pattern + suffix_pattern)

    pattern = "^(" + "|".join(origin_patterns) + ")$"
    return f"url=match.{quote(pattern, safe='')}"


def course_identity_url(url: str) -> str:
    """Resolve detail-page and language aliases to the URL identity used by sync."""
    return _approved_scope_url(cleanse_course_url(_approved_scope_url(url)))


def course_url_alias_filter(urls: list[str]) -> str:
    """Select canonical and known detail-page spellings for course identities."""
    return approved_url_alias_filter(_course_url_alias_candidates(urls))


def _course_url_alias_candidates(urls: list[str]) -> list[str]:
    """Return every approved spelling checked for a course identity."""
    if not urls:
        raise InvalidControlledRun("course URL alias lookup requires at least one URL")
    candidates: set[str] = set()
    for url in urls:
        requested = _approved_scope_url(url)
        identity = course_identity_url(requested)
        candidates.update((requested, identity))
        for suffix in _CLEANSING_URL_SUFFIXES:
            detail_alias = _approved_scope_url(f"{identity.rstrip('/')}/{suffix}")
            if course_identity_url(detail_alias) == identity:
                candidates.add(detail_alias)
    return sorted(candidates)


def _bounded_url_alias_filters(
    candidates: list[str],
    *,
    client: Any,
    table: str,
    columns: str,
    limit: int,
) -> list[str]:
    """Partition URL aliases so every complete snapshot request URL stays bounded."""
    if not candidates:
        raise InvalidControlledRun("approved URL alias lookup requires at least one URL")
    base_url = getattr(client, "supabase_url", None)
    if not isinstance(base_url, str) or not base_url or not base_url.isascii():
        raise InvalidControlledRun("approved FG2 lot database endpoint is unavailable")

    def request_url(filters: str) -> str:
        return (
            f"{base_url}/rest/v1/{table}?select={columns}"
            f"&{filters}&order=id.asc&limit={limit}"
        )

    label = "course" if table == "courses" else table
    filters: list[str] = []
    current: list[str] = []
    for candidate in candidates:
        proposed = [*current, candidate]
        proposed_filter = approved_url_alias_filter(proposed)
        if len(request_url(proposed_filter)) <= APPROVED_SNAPSHOT_MAX_URL_CHARS:
            current = proposed
            continue

        if not current:
            raise InvalidControlledRun(
                f"approved {label} URL alias exceeds the bounded request URL size"
            )
        filters.append(approved_url_alias_filter(current))
        current = [candidate]
        single_filter = approved_url_alias_filter(current)
        if len(request_url(single_filter)) > APPROVED_SNAPSHOT_MAX_URL_CHARS:
            raise InvalidControlledRun(
                f"approved {label} URL alias exceeds the bounded request URL size"
            )

    if current:
        filters.append(approved_url_alias_filter(current))
    return filters


def course_url_alias_filters(
    urls: list[str],
    *,
    client: Any,
    limit: int,
) -> list[str]:
    """Partition course aliases so each complete PostgREST URL stays bounded."""
    return _bounded_url_alias_filters(
        _course_url_alias_candidates(urls),
        client=client,
        table="courses",
        columns=_COURSE_LOOKUP_COLUMNS,
        limit=limit,
    )


def verify_approved_lot_scope(
    client: Any,
    approved_lot: FG2ApprovedLotManifest,
    *,
    institution_ids: tuple[str, ...] | list[str] | None = None,
    scope_urls: tuple[str, ...] | list[str] | None = None,
) -> None:
    """Read current table rows and fail closed unless the approved IDs/states still match."""
    selected_ids = {
        value.lower() for value in (institution_ids or approved_lot.institution_ids)
    }
    if not selected_ids or not selected_ids.issubset(set(approved_lot.institution_ids)):
        raise InvalidControlledRun("scope verification institution set is outside the approved FG2 lot")
    scope_rows = [
        item for item in approved_lot.payload["scope"]
        if item["institution_id"].lower() in selected_ids
    ]
    if scope_urls is not None:
        if not isinstance(scope_urls, (tuple, list)) or not scope_urls:
            raise InvalidControlledRun("scope verification URL set is empty or malformed")
        normalized_urls = []
        for value in scope_urls:
            if not isinstance(value, str) or not value:
                raise InvalidControlledRun("scope verification URL is malformed")
            normalized_urls.append(_approved_scope_url(value))
        if len(set(normalized_urls)) != len(normalized_urls):
            raise InvalidControlledRun("scope verification URL set contains duplicates")
        approved_urls = {item["url"] for item in scope_rows}
        if not set(normalized_urls).issubset(approved_urls):
            raise InvalidControlledRun("scope verification URL is outside the approved FG2 lot")
        scope_rows = [item for item in scope_rows if item["url"] in set(normalized_urls)]
        if len(scope_rows) != len(normalized_urls):
            raise InvalidControlledRun("approved FG2 lot URL is not uniquely present for verification")
    if not scope_rows:
        raise InvalidControlledRun("approved FG2 lot has no database rows for scope verification")
    actual_by_url = {
        item["url"]: {key: [] for key in _APPROVED_SNAPSHOT_KEYS}
        for item in scope_rows
    }
    staging_scope_by_id: dict[str, str] = {}
    cleansed_scope_by_id: dict[str, str] = {}
    for item in scope_rows:
        for row in item["snapshot"]["staging_rows"]:
            staging_scope_by_id[row["id"].lower()] = item["url"]
        for row in item["snapshot"]["cleansed_rows"]:
            cleansed_scope_by_id[row["id"].lower()] = item["url"]

    urls_by_institution: dict[str, list[str]] = {}
    for item in scope_rows:
        urls_by_institution.setdefault(item["institution_id"].lower(), []).append(item["url"])
    course_scope_by_identity: dict[str, str] = {}
    scope_item_by_url = {item["url"]: item for item in scope_rows}
    for item in scope_rows:
        identity = course_identity_url(item["url"])
        if identity in course_scope_by_identity:
            raise InvalidControlledRun("approved FG2 lot repeats a canonical course identity")
        course_scope_by_identity[identity] = item["url"]

    records_by_table: dict[str, dict[str, dict[str, Any]]] = {}
    for institution_id, urls in urls_by_institution.items():
        institution_scope_rows = [
            item for item in scope_rows if item["institution_id"].lower() == institution_id
        ]
        staging_ids = [
            row["id"]
            for item in institution_scope_rows
            for row in item["snapshot"]["staging_rows"]
        ]
        cleansed_ids = [
            row["id"]
            for item in institution_scope_rows
            for row in item["snapshot"]["cleansed_rows"]
        ]
        max_rows_per_url_query = len(institution_scope_rows)
        staging_columns = "id,institution_id,url,status,content_hash,effective_url,canonical_url"
        cleansed_columns = "id,staging_id,institution_id,url,status,modality"
        enriched_columns = "id,cleansed_id,institution_id,url,status"
        staging_url_filters = _bounded_url_alias_filters(
            urls,
            client=client,
            table="staging_raw",
            columns=staging_columns,
            limit=max_rows_per_url_query + 1,
        )
        course_url_filters = course_url_alias_filters(
            urls,
            client=client,
            limit=max_rows_per_url_query + 1,
        )
        cleansed_url_filters = _bounded_url_alias_filters(
            urls,
            client=client,
            table="cleansed_programs",
            columns=cleansed_columns,
            limit=max_rows_per_url_query + 1,
        )
        enriched_url_filters = _bounded_url_alias_filters(
            urls,
            client=client,
            table="enriched_programs",
            columns=enriched_columns,
            limit=max_rows_per_url_query + 1,
        )
        queries = [
            ("staging_raw", "staging_rows", staging_columns, True, staging_url_filters, max_rows_per_url_query),
            ("courses", "course_rows", _COURSE_LOOKUP_COLUMNS, False, course_url_filters, max_rows_per_url_query),
            ("cleansed_programs", "cleansed_rows", cleansed_columns, True, cleansed_url_filters, max_rows_per_url_query),
            ("enriched_programs", "enriched_rows", enriched_columns, True, enriched_url_filters, max_rows_per_url_query),
        ]
        if staging_ids:
            queries.append((
                "cleansed_programs",
                "cleansed_rows",
                "id,staging_id,institution_id,url,status,modality",
                True,
                uuid_in_filter("staging_id", staging_ids),
                len(staging_ids),
            ))
        if cleansed_ids:
            queries.append((
                "enriched_programs",
                "enriched_rows",
                "id,cleansed_id,institution_id,url,status",
                True,
                uuid_in_filter("cleansed_id", cleansed_ids),
                len(cleansed_ids),
            ))

        for table, key, columns, pipeline, filters, max_expected_rows in queries:
            target = records_by_table.setdefault(key, {})
            chunked_url_lookup = isinstance(filters, list)
            query_filters = filters if chunked_url_lookup else [filters]
            institution_query_rows: dict[str, dict[str, Any]] = {}
            for query_filter in query_filters:
                if pipeline:
                    records = client.select_pipeline_raise(
                        table,
                        filters=query_filter,
                        columns=columns,
                        limit=max_expected_rows + 1,
                        order="id.asc",
                    )
                else:
                    records = client.select_service_raise(
                        table,
                        filters=query_filter,
                        columns=columns,
                        limit=max_expected_rows + 1,
                        order="id.asc",
                    )
                if not isinstance(records, list):
                    raise InvalidControlledRun("approved FG2 lot database snapshot is malformed")
                if len(records) > max_expected_rows:
                    if key == "course_rows":
                        raise InvalidControlledRun("canonical course URL is ambiguous")
                    if key == "staging_rows":
                        raise InvalidControlledRun("canonical staging URL is ambiguous")
                    raise InvalidControlledRun("approved FG2 lot downstream URL is ambiguous")
                for record in records:
                    if not isinstance(record, dict) or not _valid_uuid(record.get("id")):
                        raise InvalidControlledRun("approved FG2 lot database snapshot row is malformed")
                    row_id = record["id"].lower()
                    destination = institution_query_rows if chunked_url_lookup else target
                    if row_id in destination and destination[row_id] != record:
                        raise InvalidControlledRun("approved FG2 lot downstream reference is inconsistent")
                    destination[row_id] = record

            if chunked_url_lookup:
                if len(institution_query_rows) > max_expected_rows:
                    if key == "course_rows":
                        raise InvalidControlledRun("canonical course URL is ambiguous")
                    if key == "staging_rows":
                        raise InvalidControlledRun("canonical staging URL is ambiguous")
                    raise InvalidControlledRun("approved FG2 lot downstream URL is ambiguous")
                for row_id, record in institution_query_rows.items():
                    if row_id in target and target[row_id] != record:
                        raise InvalidControlledRun("approved FG2 lot downstream reference is inconsistent")
                    target[row_id] = record

    for key, records in records_by_table.items():
        for record in records.values():
            url_value = record.get("url")
            identity_uses_course_url = key in {"course_rows", "cleansed_rows", "enriched_rows"}
            normalized_url = (
                course_identity_url(url_value)
                if isinstance(url_value, str) and identity_uses_course_url
                else _approved_scope_url(url_value) if isinstance(url_value, str) else None
            )
            foreign_key = {
                "cleansed_rows": "staging_id",
                "enriched_rows": "cleansed_id",
            }.get(key)
            related_url = None
            if foreign_key:
                related_id = record.get(foreign_key)
                if isinstance(related_id, str):
                    related_map = staging_scope_by_id if key == "cleansed_rows" else cleansed_scope_by_id
                    related_url = related_map.get(related_id.lower())
            if related_url and normalized_url and course_identity_url(related_url) != course_identity_url(url_value):
                raise InvalidControlledRun("approved FG2 lot downstream URL reference changed")
            scope_url = related_url or normalized_url
            if key == "course_rows" and normalized_url is not None:
                scope_url = course_scope_by_identity.get(normalized_url)
            if scope_url not in actual_by_url:
                continue
            fields = {
                "staging_rows": ("id", "institution_id", "url", "status", "content_hash"),
                "course_rows": ("id", "institution_id", "url", "is_active", "is_verified", "last_404_at"),
                "cleansed_rows": ("id", "staging_id", "institution_id", "url", "status"),
                "enriched_rows": ("id", "cleansed_id", "institution_id", "url", "status"),
            }[key]
            if key == "staging_rows":
                expected_rows = scope_item_by_url[scope_url]["snapshot"]["staging_rows"]
                expected_by_id = {
                    str(row.get("id", "")).lower(): row for row in expected_rows
                }
                expected_staging = expected_by_id.get(str(record.get("id", "")).lower(), {})
                fields = (*fields, *(
                    identity_field
                    for identity_field in ("effective_url", "canonical_url")
                    if identity_field in expected_staging
                ))
            if (
                key == "cleansed_rows"
                and len(scope_item_by_url[scope_url]["snapshot"]["cleansed_rows"]) == 1
                and "modality" in scope_item_by_url[scope_url]["snapshot"]["cleansed_rows"][0]
            ):
                fields = (*fields, "modality")
            projected = {field: record.get(field) for field in fields}
            for field in ("id", "institution_id", "staging_id", "cleansed_id"):
                if field in projected and isinstance(projected[field], str):
                    projected[field] = projected[field].lower()
            if key == "staging_rows" and isinstance(projected["content_hash"], str):
                projected["content_hash"] = projected["content_hash"].lower()
            actual_by_url[scope_url][key].append(projected)

    for item in scope_rows:
        actual = actual_by_url[item["url"]]
        if len(actual["course_rows"]) > 1:
            raise InvalidControlledRun("canonical course URL is ambiguous")
        if len(actual["staging_rows"]) > 1:
            raise InvalidControlledRun("canonical staging URL is ambiguous")
        if any(
            row["institution_id"] != item["institution_id"]
            for key in ("course_rows", "staging_rows")
            for row in actual[key]
        ):
            raise InvalidControlledRun("canonical URL owner drifted from the approved institution")
        for values in actual.values():
            values.sort(key=lambda row: row.get("id", ""))
        if actual != item["snapshot"]:
            raise InvalidControlledRun("approved FG2 lot database state drift detected")


def _json_list(value: Any, field: str) -> list[Any]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError as exc:
            raise InvalidControlledRun(f"profile {field} is not valid JSON") from exc
    if not isinstance(value, list):
        raise InvalidControlledRun(f"profile {field} must be a list")
    return value


def _profile_seed_role(discovery_mode: str, url: str) -> str:
    """Compatibility alias for the shared, role-aware seed classifier."""
    return profile_seed_role(discovery_mode, url)


def validate_controlled_profile(
    institution: Mapping[str, Any],
    profile: Mapping[str, Any],
    *,
    now: datetime | None = None,
    selected_seed_urls: list[str] | tuple[str, ...] | None = None,
    scheduled_cohort: bool = False,
    scheduled_alias_decisions_sha256: str | None = None,
) -> dict[str, Any]:
    """Validate gates and configured seeds without making a network request.

    A reviewed lot may choose an ordered subset of configured seeds, but every
    selected hardcoded course URL must also pass the harvester's runtime URL
    policy. An unreviewed selection takes the first ten runtime-eligible seeds
    in configured order.
    """
    if not isinstance(institution, Mapping) or not isinstance(profile, Mapping):
        raise InvalidControlledRun("institution/profile preflight payload is malformed")
    if scheduled_alias_decisions_sha256 is not None and (
        not scheduled_cohort or not _valid_sha256(scheduled_alias_decisions_sha256)
    ):
        raise InvalidControlledRun("scheduled alias decision binding is invalid")
    if profile.get("profile_status", "active") != "active":
        raise InvalidControlledRun("institution profile is pending review")
    if not _valid_uuid(institution.get("id")):
        raise InvalidControlledRun("institution id is invalid")
    normalized_profile = dict(profile)
    for field in (
        "catalog_url_patterns",
        "exclusion_patterns",
        "allowed_url_patterns",
        "allowed_resource_origins",
        "seed_urls",
    ):
        if field in normalized_profile:
            normalized_profile[field] = (
                [] if normalized_profile[field] is None else _json_list(normalized_profile[field], field)
            )
    # Discovery, pipeline processing, and public activation are independent.
    # This preflight admits discovery and ETL only. The workflow's writer gate
    # authorizes production writes, while production_enabled controls whether a
    # synced course can become active/publicly eligible.
    validate_fg2_profile_runtime_contract(normalized_profile)
    for gate in ("discovery_enabled", "pipeline_enabled"):
        if not profile_gate_enabled(profile, gate):
            raise InvalidControlledRun(f"institution {gate} is not enabled")
    course_limit = effective_profile_course_limit(normalized_profile)

    effective_profile = dict(normalized_profile)
    circuit_expired = False
    if profile.get("circuit_open") is True:
        opened_value = profile.get("circuit_opened_at")
        if not isinstance(opened_value, str) or not opened_value.strip():
            raise InvalidControlledRun("open source circuit has no valid timestamp")
        try:
            opened = datetime.fromisoformat(opened_value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise InvalidControlledRun("open source circuit timestamp is invalid") from exc
        if opened.tzinfo is None:
            opened = opened.replace(tzinfo=timezone.utc)
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            current = current.replace(tzinfo=timezone.utc)
        if current - opened < timedelta(hours=24):
            raise InvalidControlledRun("source circuit is still within its cooldown")
        circuit_expired = True
        effective_profile["circuit_open"] = False
        effective_profile["circuit_opened_at"] = None

    site_type = profile.get("site_type")
    if site_type not in {"traditional_ssr", "spa_js_heavy", "ecommerce"}:
        raise InvalidControlledRun("profile site type is not an enabled FG2 mode")
    if profile.get("requires_stealth") is True or profile.get("requires_cloudflare_bypass") is True:
        raise InvalidControlledRun("controlled run requires a profile without stealth or bypass")

    website_url = institution.get("website_url")
    validate_public_url_shape(str(website_url or ""))
    website_origin = _origin(str(website_url or ""))
    mode = profile.get("discovery_mode")
    if site_type in {"spa_js_heavy", "ecommerce"} and mode == "hardcoded_urls":
        raise InvalidControlledRun("SPA/ecommerce profiles require a reusable sitemap or catalog source")
    if mode == "hardcoded_urls":
        seeds = _json_list(profile.get("seed_urls", []), "seed_urls")
    elif mode == "sitemap_bfs":
        configured = _json_list(profile.get("seed_urls", []), "seed_urls")
        if scheduled_cohort:
            # Ordinary sitemap_bfs has always started from the origin sitemap;
            # profile seed_urls may describe catalog/course pages, not XML maps.
            seeds = [urljoin(str(website_url), "/sitemap.xml")]
        else:
            seeds = configured or [urljoin(str(website_url), "/sitemap.xml")]
    elif mode == "paginated_catalog":
        patterns = _json_list(profile.get("catalog_url_patterns", []), "catalog_url_patterns")
        seeds = [str(item).replace("{page}", "1") for item in patterns]
    elif mode == "catalog_link_extraction":
        seeds = _json_list(profile.get("seed_urls", []), "seed_urls")
    else:
        raise InvalidControlledRun("discovery mode is not supported by FG2")
    if not seeds:
        raise InvalidControlledRun("eligible source has no configured seed URL")

    resource_origins = normalized_profile.get("allowed_resource_origins", [])
    for raw_origin in resource_origins:
        if not isinstance(raw_origin, str) or not raw_origin.strip():
            raise InvalidControlledRun("browser resource origin is malformed")
        validate_public_url_shape(raw_origin.strip())
        parsed_origin = urlsplit(raw_origin.strip())
        if parsed_origin.path not in {"", "/"} or parsed_origin.query or parsed_origin.fragment:
            raise InvalidControlledRun("browser resource allowlist must contain exact origins")

    normalized_seeds: list[str] = []
    seen: set[str] = set()
    for seed in seeds:
        if not isinstance(seed, str) or not seed.strip():
            raise InvalidControlledRun("source seed is empty or malformed")
        raw_seed = seed.strip()
        validate_public_url_shape(raw_seed)
        raw_parts = urlsplit(raw_seed)
        if raw_parts.fragment:
            raise InvalidControlledRun("source seed cannot contain fragment data")
        if mode == "hardcoded_urls":
            if raw_parts.query:
                raise InvalidControlledRun("hardcoded course seeds cannot contain query data")
            normalized = _canonical_request_url(_normalize_url(raw_seed))
        else:
            if mode == "sitemap_bfs" and raw_parts.path.lower().endswith(".xml.gz"):
                raise InvalidControlledRun("compressed sitemap seeds are unsupported in controlled runs")
            normalized = _canonical_source_url(raw_seed)
        if _origin(normalized) != website_origin:
            raise InvalidControlledRun("source seed is outside the institution origin")
        role = profile_seed_role(str(mode), normalized)
        rejection = profile_url_policy_rejection(
            normalized, str(website_url), normalized_profile, role=role
        )
        if rejection is not None and mode != "hardcoded_urls":
            raise InvalidControlledRun("configured seed conflicts with the runtime URL policy")
        if normalized not in seen:
            seen.add(normalized)
            normalized_seeds.append(normalized)
    if selected_seed_urls is None:
        eligible_seeds = [
            seed for seed in normalized_seeds
            if profile_url_policy_rejection(
                seed,
                str(website_url),
                normalized_profile,
                role=_profile_seed_role(str(mode), seed),
            ) is None
        ]
        selected_seeds = []
        selected_course_count = 0
        for seed in eligible_seeds:
            if len(selected_seeds) >= FG2_LIMITS["max_urls_per_institution"]:
                break
            if profile_seed_role(str(mode), seed) == "course_detail":
                if selected_course_count >= course_limit:
                    continue
                selected_course_count += 1
            selected_seeds.append(seed)
        if not selected_seeds and mode == "sitemap_bfs" and any(
            urlsplit(seed).path.lower().endswith(".xml.gz") for seed in normalized_seeds
        ):
            raise InvalidControlledRun("compressed sitemap seeds are unsupported in controlled runs")
    else:
        if not isinstance(selected_seed_urls, (list, tuple)) or not selected_seed_urls:
            raise InvalidControlledRun("approved seed selection is empty or malformed")
        if len(selected_seed_urls) > FG2_LIMITS["max_urls_per_institution"]:
            raise InvalidControlledRun("approved seed selection exceeds the institution URL limit")
        requested_seeds: list[str] = []
        requested_seen: set[str] = set()
        for seed in selected_seed_urls:
            if not isinstance(seed, str) or not seed.strip():
                raise InvalidControlledRun("approved seed selection is malformed")
            raw_seed = seed.strip()
            validate_public_url_shape(raw_seed)
            raw_parts = urlsplit(raw_seed)
            if raw_parts.fragment:
                raise InvalidControlledRun("approved FG2 lot seed contains a fragment")
            if mode == "hardcoded_urls":
                if raw_parts.query:
                    raise InvalidControlledRun("approved FG2 lot course seed cannot contain query data")
                normalized = _canonical_request_url(_normalize_url(raw_seed))
            else:
                normalized = _canonical_source_url(raw_seed)
            if _origin(normalized) != website_origin:
                raise InvalidControlledRun("approved seed selection is outside the institution origin")
            rejection = profile_url_policy_rejection(
                normalized,
                str(website_url),
                normalized_profile,
                role=profile_seed_role(str(mode), normalized),
            )
            if rejection is not None:
                if profile_seed_role(str(mode), normalized) == "course_detail":
                    raise InvalidControlledRun(
                        "approved seed selection contains a runtime-rejected URL"
                    )
                raise InvalidControlledRun("approved source selection conflicts with the runtime URL policy")
            if normalized in requested_seen:
                raise InvalidControlledRun("approved seed selection contains duplicates")
            requested_seen.add(normalized)
            requested_seeds.append(normalized)
        configured_seeds = set(normalized_seeds)
        if not requested_seen.issubset(configured_seeds):
            raise InvalidControlledRun("approved seed selection is outside the configured profile")
        selected_seeds = [seed for seed in normalized_seeds if seed in requested_seen]
        if selected_seeds != requested_seeds:
            raise InvalidControlledRun("approved seed selection order differs from the configured profile")
        if sum(
            profile_seed_role(str(mode), seed) == "course_detail"
            for seed in selected_seeds
        ) > course_limit:
            raise InvalidControlledRun("approved seed selection exceeds profile max_courses_per_run")
    if not selected_seeds:
        raise InvalidControlledRun("source has no runtime-eligible seed URLs")

    controlled_source_urls = [
        seed for seed in selected_seeds
        if profile_seed_role(str(mode), seed) != "course_detail"
    ]
    if mode == "paginated_catalog":
        raw_page_limit = profile.get("catalog_max_pages", 5)
        if isinstance(raw_page_limit, bool) or not isinstance(raw_page_limit, int) or raw_page_limit < 1:
            raise InvalidControlledRun("catalog page limit is invalid")
        # Leave room for one detail URL and the configured redirect reserve.
        source_page_limit = max(1, FG2_LIMITS["max_urls_per_institution"] - 2)
        page_limit = min(raw_page_limit, source_page_limit)
        selected_seed_set = set(selected_seeds)
        expanded_sources: list[str] = []
        seen_sources: set[str] = set()
        for raw_pattern in _json_list(profile.get("catalog_url_patterns", []), "catalog_url_patterns"):
            if not isinstance(raw_pattern, str) or not raw_pattern.strip():
                raise InvalidControlledRun("catalog URL pattern is malformed")
            first_page = _canonical_source_url(raw_pattern.replace("{page}", "1"))
            if first_page not in selected_seed_set:
                continue
            for page_number in range(1, page_limit + 1):
                source_url = _canonical_source_url(raw_pattern.replace("{page}", str(page_number)))
                if source_url in seen_sources:
                    continue
                seen_sources.add(source_url)
                if len(expanded_sources) >= source_page_limit:
                    break
                expanded_sources.append(source_url)
            if len(expanded_sources) >= source_page_limit:
                break
        if not expanded_sources:
            raise InvalidControlledRun("paginated catalog has no bounded source pages")
        controlled_source_urls = expanded_sources
        effective_profile["catalog_url_patterns"] = [
            pattern for pattern in _json_list(profile.get("catalog_url_patterns", []), "catalog_url_patterns")
            if _canonical_source_url(str(pattern).replace("{page}", "1")) in selected_seed_set
        ]
        effective_profile["catalog_max_pages"] = len(expanded_sources)

    if mode == "sitemap_bfs" and any(
        urlsplit(seed).path.lower().endswith(".xml.gz") for seed in selected_seeds
    ):
        raise InvalidControlledRun("compressed sitemap seeds are unsupported in controlled runs")

    profile_sha256 = (
        stable_json_sha256(normalized_profile)
        if scheduled_alias_decisions_sha256 is None
        else stable_json_sha256({
            "profile": normalized_profile,
            "scheduled_alias_decisions_sha256": scheduled_alias_decisions_sha256.lower(),
        })
    )
    return {
        "effective_profile": effective_profile,
        "seed_urls": selected_seeds,
        "profile_sha256": profile_sha256,
        "seed_sha256": stable_json_sha256(selected_seeds),
        "source_urls": controlled_source_urls,
        "circuit_expired": circuit_expired,
    }


def initialize_manifest(
    path: str | Path,
    *,
    run_id: str,
    run_attempt: int,
    source_sha: str,
    institutions: list[dict[str, Any]],
    approved_lot_reference: str | None = None,
    approved_lot_sha256: str | None = None,
    approved_lot_selection: str = "rotation_prefix",
    scheduled_alias_decisions_sha256: str | None = None,
    recovery_source: dict[str, Any] | None = None,
) -> str:
    payload = {
        "schema_version": 1,
        "run_id": str(run_id),
        "run_attempt": int(run_attempt),
        "source_sha": source_sha.lower(),
        "limits": dict(FG2_LIMITS),
        "institutions": institutions,
        "origin_state": {},
        "approved_lot_reference": approved_lot_reference,
        "approved_lot_sha256": approved_lot_sha256,
        "approved_lot_selection": approved_lot_selection,
        "entries": [],
        "discovery_rows": [],
        "blocked_staging_rows": [],
        "resolved_staging_aliases": [],
        "scheduled_alias_redirect_coverage": [],
    }
    if scheduled_alias_decisions_sha256 is not None:
        if not _valid_sha256(scheduled_alias_decisions_sha256):
            raise InvalidControlledRun("scheduled alias decision manifest digest is invalid")
        payload["scheduled_alias_decisions_sha256"] = scheduled_alias_decisions_sha256.lower()
    if recovery_source is not None:
        payload["recovery_source"] = recovery_source
    FG2CohortManifest.from_payload(payload, allow_empty=True)
    write_manifest_atomic(path, payload)
    return manifest_file_sha256(path)


# StudIAMatch-Docs: .context/componentes/pipeline.md#recuperacion-fg2-acotada-enrichment-y-sync-2026-11-24
# StudIAMatch-Docs: .context/componentes/pipeline.md#recuperacion-fg2-acotada-enrichment-y-sync-2026-11-24
def build_post272_enrichment_recovery_manifest(
    path: str | Path,
    *,
    source_manifest_path: str | Path,
    approved_lot: FG2ApprovedLotManifest,
    run_id: str,
    run_attempt: int,
    source_sha: str,
    profile_sha256: str,
    seed_sha256: str,
) -> str:
    """Build a new-run enrichment-only manifest from the immutable #272 artifact.

    Database/profile revalidation is performed by the caller immediately
    before this pure binding step. No source HTTP or state transition occurs.
    """
    source_contract = FG2_POST272_RECOVERY_SOURCE
    source_manifest = FG2CohortManifest.load(
        source_manifest_path,
        expected_sha256=source_contract["manifest_sha256"],
        expected_run_id=source_contract["run_id"],
        expected_run_attempt=source_contract["run_attempt"],
        expected_source_sha=source_contract["source_sha"],
        expected_approved_lot_reference=source_contract["approved_lot_reference"],
        expected_approved_lot_sha256=source_contract["approved_lot_sha256"],
    )
    if (
        source_manifest.payload.get("run_id") != source_contract["run_id"]
        or source_manifest.payload.get("run_attempt") != source_contract["run_attempt"]
        or source_manifest.payload.get("source_sha") != source_contract["source_sha"]
        or source_manifest.payload.get("approved_lot_reference") != source_contract["approved_lot_reference"]
        or source_manifest.payload.get("approved_lot_sha256") != source_contract["approved_lot_sha256"]
    ):
        raise InvalidControlledRun("historical recovery run binding mismatch")
    if (
        source_manifest.payload.get("run_id") == str(run_id)
        or source_sha == source_contract["source_sha"]
        or not _SOURCE_SHA.fullmatch(source_sha)
        or not _valid_sha256(profile_sha256)
        or not _valid_sha256(seed_sha256)
    ):
        raise InvalidControlledRun("new recovery run identity or profile binding is invalid")
    FG2CohortManifest.from_payload(
        source_manifest.payload,
        expected_run_id=source_contract["run_id"],
        expected_run_attempt=source_contract["run_attempt"],
        expected_source_sha=source_contract["source_sha"],
        expected_approved_lot_reference=source_contract["approved_lot_reference"],
        expected_approved_lot_sha256=source_contract["approved_lot_sha256"],
    )
    source_institutions = source_manifest.payload.get("institutions")
    if (
        len(source_manifest.payload["entries"]) != 6
        or len(source_manifest.payload["discovery_rows"]) != 8
        or source_manifest.institution_ids != (FG2_POST272_RECOVERY_INSTITUTION_ID,)
        or not isinstance(source_institutions, list)
        or len(source_institutions) != 1
    ):
        raise InvalidControlledRun("historical recovery artifact has an unexpected cohort shape")
    source_institution = source_institutions[0]
    source_summary = {
        "result": source_institution.get("result"),
        "http_requests": source_institution.get("http_requests"),
        "unique_urls": source_institution.get("unique_urls"),
        "entry_count": len(source_manifest.payload["entries"]),
        "discovery_row_count": len(source_manifest.payload["discovery_rows"]),
    }
    if (
        source_summary != FG2_POST272_RECOVERY_SOURCE_SUMMARY
        or any(
            isinstance(source_institution.get(field), bool)
            or not isinstance(source_institution.get(field), int)
            for field in ("http_requests", "unique_urls")
        )
    ):
        raise InvalidControlledRun("historical recovery source summary differs from the pinned deferred result")

    source_entries: dict[str, dict[str, Any]] = {}
    for entry in source_manifest.payload["entries"]:
        course_id = str(entry.get("course_id", "")).lower()
        staging_id = str(entry.get("staging_id", "")).lower()
        expected_staging = FG2_POST272_RECOVERY_COURSE_STAGING_IDS.get(course_id)
        if (
            course_id in source_entries
            or expected_staging is None
            or staging_id != expected_staging
            or str(entry.get("institution_id", "")).lower() != FG2_POST272_RECOVERY_INSTITUTION_ID
            or entry.get("kind") != "refresh_existing"
            or not _valid_sha256(entry.get("url_sha256"))
            or not _valid_sha256(entry.get("content_sha256"))
            or not _valid_sha256(entry.get("cleansed_url_sha256"))
        ):
            raise InvalidControlledRun("historical recovery entry identity or digest is invalid")
        source_entries[course_id] = entry
    if set(source_entries) != set(FG2_POST272_RECOVERY_COURSE_STAGING_IDS):
        raise InvalidControlledRun("historical recovery artifact entry set changed")

    source_discoveries: dict[str, dict[str, Any]] = {}
    for row in source_manifest.payload["discovery_rows"]:
        staging_id = str(row.get("staging_id", "")).lower()
        if (
            staging_id in source_discoveries
            or not _valid_uuid(staging_id)
            or str(row.get("institution_id", "")).lower() != FG2_POST272_RECOVERY_INSTITUTION_ID
            or not _valid_uuid(row.get("course_id"))
            or not _valid_sha256(row.get("url_sha256"))
            or not _valid_sha256(row.get("content_sha256"))
            or row.get("initial_status") != "processed"
            or row.get("kind") != "refresh_existing"
        ):
            raise InvalidControlledRun("historical recovery discovery provenance is invalid")
        source_discoveries[staging_id] = row
    if len(source_discoveries) != 8:
        raise InvalidControlledRun("historical recovery discovery identities are duplicated")

    # `_record_discovery_row` captures the pre-harvest content baseline for a
    # refresh. `append_manifest_entry` records the processed raw-row hash and
    # the URL hashes of its stored raw row and downstream cleansed identity.
    # The old discovery hash must differ from the entry content hash to prove
    # that the source run refreshed this row. A cleanse content digest is not
    # part of this manifest contract; the cleanse is bound by row ID, parent,
    # status, and URL identity.
    for course_id, entry in source_entries.items():
        staging_id = str(entry["staging_id"]).lower()
        discovery = source_discoveries.get(staging_id)
        if (
            discovery is None
            or str(discovery.get("course_id", "")).lower() != course_id
            or discovery.get("content_sha256") == entry.get("content_sha256")
        ):
            raise InvalidControlledRun("historical recovery entry lacks changed per-row harvest evidence")

    approved_institutions = approved_lot.institution_ids
    if approved_institutions != (FG2_POST272_RECOVERY_INSTITUTION_ID,):
        raise InvalidControlledRun("recovery approved-lot institution drifted")
    lot_institution = approved_lot.institution(FG2_POST272_RECOVERY_INSTITUTION_ID)
    if (
        lot_institution["profile_sha256"] != profile_sha256
        or lot_institution["seed_sha256"] != seed_sha256
    ):
        raise InvalidControlledRun("recovery profile or seed digest drifted")
    scopes = approved_lot.scope_for_institution(FG2_POST272_RECOVERY_INSTITUTION_ID)
    expected_courses = set(FG2_POST272_RECOVERY_COURSE_STAGING_IDS) - {
        FG2_POST272_RECOVERY_EXCLUDED_COURSE_ID
    }
    scope_course_ids = {
        str(item["snapshot"]["course_rows"][0]["id"]).lower()
        for item in scopes
        if isinstance(item.get("snapshot"), dict)
        and isinstance(item["snapshot"].get("course_rows"), list)
        and len(item["snapshot"]["course_rows"]) == 1
    }
    if scope_course_ids != expected_courses or len(scopes) != 5:
        raise InvalidControlledRun("recovery scope must contain exactly the five reviewed identities")

    entries_by_course: dict[
        str, tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]
    ] = {}
    row_evidence: list[dict[str, Any]] = []
    for item in scopes:
        snapshot = item["snapshot"]
        course_rows = snapshot["course_rows"]
        staging_rows = snapshot["staging_rows"]
        cleansed_rows = snapshot["cleansed_rows"]
        enriched_rows = snapshot["enriched_rows"]
        course_id = course_rows[0]["id"] if len(course_rows) == 1 else ""
        old_entry = source_entries.get(course_id)
        old_discovery = source_discoveries.get(str(old_entry["staging_id"]).lower()) if old_entry else None
        if old_entry is None or course_id == FG2_POST272_RECOVERY_EXCLUDED_COURSE_ID:
            raise InvalidControlledRun("recovery lot contains an unapproved or ambiguous course identity")
        if (
            len(staging_rows) != 1
            or len(cleansed_rows) != 1
            or len(enriched_rows) != 1
            or str(staging_rows[0]["id"]).lower() != FG2_POST272_RECOVERY_COURSE_STAGING_IDS[course_id]
            or str(staging_rows[0]["id"]).lower() != str(old_entry["staging_id"]).lower()
            or str(staging_rows[0]["institution_id"]).lower() != FG2_POST272_RECOVERY_INSTITUTION_ID
            or staging_rows[0]["status"] != "processed"
            or not _valid_sha256(staging_rows[0].get("content_hash"))
            or staging_rows[0]["content_hash"] != old_entry["content_sha256"]
            or old_discovery is None
            or url_sha256(item["url"]) != old_discovery["url_sha256"]
            or url_sha256(staging_rows[0]["url"]) != old_entry["url_sha256"]
            or course_identity_url(item["url"]) != course_identity_url(course_rows[0]["url"])
            or course_identity_url(item["url"]) != course_identity_url(staging_rows[0]["url"])
            or str(cleansed_rows[0]["institution_id"]).lower() != FG2_POST272_RECOVERY_INSTITUTION_ID
            or cleansed_rows[0]["status"] != "pending"
            or str(cleansed_rows[0]["staging_id"]).lower() != str(staging_rows[0]["id"]).lower()
            or str(cleansed_rows[0]["id"]).lower() != str(enriched_rows[0]["cleansed_id"]).lower()
            or str(enriched_rows[0]["institution_id"]).lower() != FG2_POST272_RECOVERY_INSTITUTION_ID
            or enriched_rows[0]["status"] not in {"pending", "synced"}
            or course_identity_url(item["url"]) != course_identity_url(cleansed_rows[0]["url"])
            or course_identity_url(item["url"]) != course_identity_url(enriched_rows[0]["url"])
            or url_sha256(cleansed_rows[0]["url"]) != old_entry["cleansed_url_sha256"]
            or item["kind"] != "refresh_existing"
        ):
            raise InvalidControlledRun("recovery downstream identity, hash, or status drifted")
        entries_by_course[course_id] = (item, old_entry, old_discovery, cleansed_rows[0])
        cleaned_modality_snapshot = None
        raw_snapshot_modality = cleansed_rows[0].get("modality")
        if _normalize_course_modality(raw_snapshot_modality) is not None:
            cleaned_modality_snapshot = {
                "version": 1,
                "authorization_basis": "approved_lot_exact_digest",
                "approved_lot_reference": approved_lot.reference,
                "approved_lot_sha256": approved_lot.sha256,
                "course_id": str(course_id).lower(),
                "staging_id": str(staging_rows[0]["id"]).lower(),
                "cleansed_id": str(cleansed_rows[0]["id"]).lower(),
                "institution_id": str(cleansed_rows[0]["institution_id"]).lower(),
                "cleansed_url_sha256": url_sha256(cleansed_rows[0]["url"]),
                "value": raw_snapshot_modality,
                "value_sha256": _course_modality_sha256(raw_snapshot_modality),
            }
        row_evidence.append({
            "course_id": course_id,
            "staging_id": str(staging_rows[0]["id"]).lower(),
            "source_discovery_url_sha256": old_discovery["url_sha256"],
            "source_entry_url_sha256": old_entry["url_sha256"],
            "source_discovery_content_sha256": old_discovery["content_sha256"],
            "source_discovery_initial_status": old_discovery["initial_status"],
            "source_discovery_kind": old_discovery["kind"],
            "source_entry_content_sha256": old_entry["content_sha256"],
            "current_content_sha256": staging_rows[0]["content_hash"],
            "staging_status": staging_rows[0]["status"],
            "cleansed_id": str(cleansed_rows[0]["id"]).lower(),
            "cleansed_url_sha256": old_entry["cleansed_url_sha256"],
            "cleansed_modality_sha256": _course_modality_sha256(cleansed_rows[0].get("modality")),
            "cleansed_modality_snapshot": cleaned_modality_snapshot,
            "cleansing_status": cleansed_rows[0]["status"],
        })

    excluded_source = source_entries[FG2_POST272_RECOVERY_EXCLUDED_COURSE_ID]
    recovery_source = {
        **source_contract,
        "mode": "enrichment_sync_only",
        "source_summary": source_summary,
        "row_evidence": row_evidence,
        "excluded_courses": [{
            "course_id": FG2_POST272_RECOVERY_EXCLUDED_COURSE_ID,
            "staging_id": str(excluded_source["staging_id"]).lower(),
            "reason": "outside_approved_recovery_scope",
        }],
    }
    institution_binding = {
        "institution_id": FG2_POST272_RECOVERY_INSTITUTION_ID,
        "profile_sha256": profile_sha256,
        "seed_sha256": seed_sha256,
        "http_requests": 0,
        "unique_urls": 0,
        "result": "resumed",
    }
    payload = {
        "schema_version": 1,
        "run_id": str(run_id),
        "run_attempt": int(run_attempt),
        "source_sha": source_sha.lower(),
        "limits": dict(FG2_LIMITS),
        "institutions": [institution_binding],
        "origin_state": {},
        "approved_lot_reference": approved_lot.reference,
        "approved_lot_sha256": approved_lot.sha256,
        "entries": [],
        "discovery_rows": [],
        "blocked_staging_rows": [],
        "recovery_source": recovery_source,
    }
    for item in scopes:
        course_id = item["snapshot"]["course_rows"][0]["id"]
        _, old_entry, _old_discovery, _clean_row = entries_by_course[course_id]
        raw_row = item["snapshot"]["staging_rows"][0]
        clean_row = item["snapshot"]["cleansed_rows"][0]
        payload["entries"].append({
            "institution_id": FG2_POST272_RECOVERY_INSTITUTION_ID,
            "staging_id": raw_row["id"],
            "course_id": course_id,
            "url_sha256": old_entry["url_sha256"],
            "cleansed_url_sha256": url_sha256(clean_row["url"]),
            "content_sha256": raw_row["content_hash"],
            "kind": "refresh_existing",
        })
    FG2CohortManifest.from_payload(
        payload,
        expected_run_id=run_id,
        expected_run_attempt=run_attempt,
        expected_source_sha=source_sha,
        expected_approved_lot_reference=approved_lot.reference,
        expected_approved_lot_sha256=approved_lot.sha256,
    )
    write_manifest_atomic(path, payload)
    return manifest_file_sha256(path)


def append_manifest_entry(path: str | Path, entry: dict[str, Any]) -> str:
    target = Path(path)
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InvalidControlledRun("cannot append to missing/invalid cohort manifest") from exc
    payload.setdefault("entries", []).append(entry)
    FG2CohortManifest.from_payload(payload, allow_empty=True)
    write_manifest_atomic(target, payload)
    return manifest_file_sha256(target)


def append_manifest_discovery_row(path: str | Path, row: dict[str, Any]) -> str:
    """Record a persisted discovered row even if extraction later stops or defers."""
    target = Path(path)
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InvalidControlledRun("cannot read controlled cohort manifest") from exc
    discoveries = payload.setdefault("discovery_rows", [])
    if not isinstance(discoveries, list):
        raise InvalidControlledRun("invalid controlled discovery-row list")
    existing = next(
        (item for item in discoveries if isinstance(item, dict) and item.get("staging_id") == row.get("staging_id")),
        None,
    )
    if existing is not None:
        if existing != row:
            raise InvalidControlledRun("controlled discovery row changed after being frozen")
        return manifest_file_sha256(target)
    discoveries.append(row)
    FG2CohortManifest.from_payload(payload, allow_empty=True)
    write_manifest_atomic(target, payload)
    return manifest_file_sha256(target)


def append_manifest_blocker(path: str | Path, blocker: dict[str, Any]) -> str:
    target = Path(path)
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InvalidControlledRun("cannot append to missing/invalid cohort manifest") from exc
    payload.setdefault("blocked_staging_rows", []).append(blocker)
    FG2CohortManifest.from_payload(payload, allow_empty=True)
    write_manifest_atomic(target, payload)
    return manifest_file_sha256(target)


def append_manifest_alias_resolution(path: str | Path, resolution: dict[str, Any]) -> str:
    """Record a read-only, lineage-proven choice among same-owner URL aliases."""
    target = Path(path)
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InvalidControlledRun("cannot read controlled cohort manifest") from exc
    resolutions = payload.setdefault("resolved_staging_aliases", [])
    if not isinstance(resolutions, list):
        raise InvalidControlledRun("invalid resolved staging-alias list")
    existing = next(
        (
            item for item in resolutions
            if isinstance(item, dict)
            and item.get("institution_id") == resolution.get("institution_id")
            and item.get("url_sha256") == resolution.get("url_sha256")
        ),
        None,
    )
    if existing is not None:
        if existing != resolution:
            raise InvalidControlledRun("resolved staging-alias evidence changed after it was frozen")
        return manifest_file_sha256(target)
    resolutions.append(resolution)
    FG2CohortManifest.from_payload(payload, allow_empty=True)
    write_manifest_atomic(target, payload)
    return manifest_file_sha256(target)


def append_manifest_redirect_coverage(path: str | Path, coverage: dict[str, Any]) -> str:
    """Bind a preserved source identity to an actually checked canonical course."""
    target = Path(path)
    payload = json.loads(target.read_text(encoding="utf-8"))
    records = payload.setdefault("redirect_course_coverage", [])
    prior = next((x for x in records if x.get("source_staging_id") == coverage["source_staging_id"]), None)
    if prior is not None:
        if prior != coverage:
            raise InvalidControlledRun("redirect course coverage drifted")
        return manifest_file_sha256(target)
    records.append(coverage)
    FG2CohortManifest.from_payload(payload, allow_empty=True)
    write_manifest_atomic(target, payload)
    return manifest_file_sha256(target)


def append_manifest_scheduled_alias_redirect_coverage(
    path: str | Path, coverage: dict[str, Any]
) -> str:
    """Append one alias only after its decision and observed holder are bound."""
    target = Path(path)
    payload = json.loads(target.read_text(encoding="utf-8"))
    records = payload.setdefault("scheduled_alias_redirect_coverage", [])
    source_id = str(coverage.get("source_staging_id") or "").lower()
    prior = next((row for row in records if row.get("source_staging_id") == source_id), None)
    if prior is not None:
        if prior != coverage:
            raise InvalidControlledRun("scheduled alias redirect coverage changed after freeze")
        return manifest_file_sha256(target)
    resolution = next((
        row for row in payload.get("resolved_staging_aliases", [])
        if isinstance(row, dict) and row.get("decision_id") == coverage.get("decision_id")
    ), None)
    validate_scheduled_alias_redirect_coverage_record(
        coverage,
        resolutions=[resolution] if resolution is not None else [],
        entries=payload.get("entries", []),
        discovery_rows=payload.get("discovery_rows", []),
    )
    records.append(coverage)
    FG2CohortManifest.from_payload(payload, allow_empty=True)
    write_manifest_atomic(target, payload)
    return manifest_file_sha256(target)


def update_manifest_institution(
    path: str | Path,
    *,
    institution_id: str,
    http_requests: int,
    unique_urls: int,
    result: str,
    result_reason: str | None = None,
    stop_phase: str | None = None,
    reason_code: str | None = None,
) -> str:
    if (stop_phase is None) != (reason_code is None):
        raise InvalidControlledRun("controlled stop diagnostic requires both phase and reason code")
    allowed_result_reasons = {
        "successful_fetch_no_new_course_rows",
        "protected_staging_rows_only",
        "identity_conflicts_without_actionable_rows",
        "protected_or_ambiguous_rows_skipped",
        "successful_refresh_content_unchanged",
        "no_successful_discovery_evidence",
    }
    if result_reason is not None and result_reason not in allowed_result_reasons:
        raise InvalidControlledRun("invalid institution result reason")
    if result in {"complete", "no_op"} and (
        isinstance(http_requests, bool)
        or not isinstance(http_requests, int)
        or http_requests < 1
        or isinstance(unique_urls, bool)
        or not isinstance(unique_urls, int)
        or unique_urls < 1
    ):
        raise InvalidControlledRun(
            "successful source outcome requires HTTP and URL progress"
        )
    if result == "no_op" and (
        result_reason not in {
            "successful_fetch_no_new_course_rows",
            "successful_refresh_content_unchanged",
        }
    ):
        raise InvalidControlledRun("NOOP must include a justified successful-fetch reason")
    if stop_phase is not None and (
        not isinstance(stop_phase, str)
        or stop_phase not in FG2_STOP_PHASES
        or not isinstance(reason_code, str)
        or reason_code not in FG2_STOP_REASON_CODES
        or result not in {"blocked", "deferred"}
    ):
        raise InvalidControlledRun("invalid controlled stop diagnostic")
    target = Path(path)
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InvalidControlledRun("cannot update missing/invalid cohort manifest") from exc
    matches = [
        item for item in payload.get("institutions", [])
        if item.get("institution_id", "").lower() == institution_id.lower()
    ]
    if len(matches) != 1:
        raise InvalidControlledRun("institution is not uniquely present in frozen manifest")
    matches[0].update({
        "http_requests": int(http_requests),
        "unique_urls": int(unique_urls),
        "result": result,
    })
    if result_reason is None:
        matches[0].pop("result_reason", None)
    else:
        matches[0]["result_reason"] = result_reason
    if stop_phase is not None:
        matches[0]["stop"] = {"phase": stop_phase, "reason_code": reason_code}
    else:
        matches[0].pop("stop", None)
    FG2CohortManifest.from_payload(payload, allow_empty=True)
    write_manifest_atomic(target, payload)
    return manifest_file_sha256(target)


def update_manifest_origin_state(
    path: str | Path,
    *,
    origin_sha256: str,
    last_started_monotonic: float | None,
    stop_reason: str | None = None,
) -> str:
    """Persist per-run pacing and source-stop state without retaining hostnames."""
    if not _valid_sha256(origin_sha256):
        raise InvalidControlledRun("invalid source-origin digest")
    if last_started_monotonic is not None:
        if isinstance(last_started_monotonic, bool) or not isinstance(last_started_monotonic, (int, float)):
            raise InvalidControlledRun("invalid source-origin start time")
        if not math.isfinite(float(last_started_monotonic)) or float(last_started_monotonic) < 0:
            raise InvalidControlledRun("invalid source-origin start time")
    if stop_reason not in {None, "blocked", "deferred"}:
        raise InvalidControlledRun("invalid source-origin stop reason")

    target = Path(path)
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InvalidControlledRun("cannot update missing/invalid cohort manifest") from exc
    origin_state = payload.setdefault("origin_state", {})
    if not isinstance(origin_state, dict):
        raise InvalidControlledRun("invalid shared source-origin state")
    existing = origin_state.get(origin_sha256, {})
    if not isinstance(existing, dict):
        raise InvalidControlledRun("invalid shared source-origin state")
    prior_start = existing.get("last_started_monotonic")
    if prior_start is not None and (
        isinstance(prior_start, bool)
        or not isinstance(prior_start, (int, float))
        or not math.isfinite(float(prior_start))
        or float(prior_start) < 0
    ):
        raise InvalidControlledRun("invalid persisted source-origin start time")
    latest_start = last_started_monotonic
    if prior_start is not None:
        latest_start = max(float(prior_start), float(latest_start or prior_start))
    prior_stop = existing.get("stop_reason")
    if prior_stop == "blocked":
        stop_reason = "blocked"
    elif stop_reason is None:
        stop_reason = prior_stop
    origin_state[origin_sha256] = {
        "last_started_monotonic": latest_start,
        "stop_reason": stop_reason,
    }
    FG2CohortManifest.from_payload(payload, allow_empty=True)
    write_manifest_atomic(target, payload)
    return manifest_file_sha256(target)
