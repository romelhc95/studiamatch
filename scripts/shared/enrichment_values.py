"""Canonical transformations shared by enrichment, Sync, and fill-only repair."""

from __future__ import annotations

import json
from typing import Any


def curriculum_summary_to_text(curriculum_summary: Any) -> str | None:
    """Convert enrichment JSON into the exact plain-text course syllabus."""
    if not curriculum_summary:
        return None
    if isinstance(curriculum_summary, str):
        stripped = curriculum_summary.strip()
        if not stripped or stripped in ("{}", "[]"):
            return None
        try:
            curriculum_summary = json.loads(stripped)
        except json.JSONDecodeError:
            return stripped
    if isinstance(curriculum_summary, dict):
        pilares = curriculum_summary.get("pilares")
        if isinstance(pilares, list):
            lines = [f"- {str(item).strip()}" for item in pilares if str(item or "").strip()]
            return "\n".join(lines) if lines else None
        values = [str(value).strip() for value in curriculum_summary.values() if isinstance(value, str) and value.strip()]
        return "\n".join(values) if values else None
    if isinstance(curriculum_summary, list):
        lines = [f"- {str(item).strip()}" for item in curriculum_summary if str(item or "").strip()]
        return "\n".join(lines) if lines else None
    return str(curriculum_summary).strip() or None
