"""Pure validation shared by FG2 harvesting and historical recovery planning."""

from __future__ import annotations

import hashlib
import re
from typing import Any

try:
    from scripts.shared.utils import normalize_url
except ModuleNotFoundError as exc:
    if exc.name != "scripts":
        raise
    from shared.utils import normalize_url


def staging_payload_invalid_reason(
    item: Any,
    *,
    expected_url: str,
    expected_institution_id: str,
    expected_status: str,
) -> str | None:
    """Return the first stable reason the production payload predicate rejects.

    Keep this ordered with UniversalHarvester._validate_pending_payload so a
    planner never treats text presence alone as proof of an ingestible row.
    """
    if not isinstance(item, dict):
        return "payload_malformed"
    if normalize_url(item.get("url") or "") != normalize_url(expected_url or ""):
        return "url_mismatch"
    if str(item.get("institution_id") or "") != str(expected_institution_id or ""):
        return "institution_mismatch"
    if item.get("status") != expected_status:
        return "status_mismatch"
    raw_html = item.get("raw_html")
    if not isinstance(raw_html, str) or not raw_html.strip():
        return "raw_html_empty"
    if "<html" not in raw_html[:1000].lower() and "<!doctype html" not in raw_html[:1000].lower():
        return "raw_html_not_html"
    raw_name = item.get("raw_name")
    if not isinstance(raw_name, str) or not raw_name.strip():
        return "raw_name_empty"
    content_hash = item.get("content_hash")
    if not isinstance(content_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", content_hash):
        return "content_hash_invalid"
    if content_hash != hashlib.sha256(raw_html.encode("utf-8")).hexdigest():
        return "content_hash_mismatch"
    return None
