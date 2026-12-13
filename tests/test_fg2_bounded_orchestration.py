"""Offline tests for rotation and exact cohort selection in controlled FG2."""

from __future__ import annotations

import ast
from datetime import datetime, timedelta, timezone
import base64
import asyncio
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import subprocess
from unittest.mock import AsyncMock, Mock, patch
from types import SimpleNamespace
from urllib.parse import unquote

import pytest

from scripts.core import master_orchestrator as orchestrator
from scripts.core import fg2_bounded_run as fg2_run
from scripts.core.master_orchestrator import _approved_lot_preflight_error_label
from scripts.core import universal_harvester as harvester_module
from scripts.core.universal_harvester import HarvesterRunError, UniversalHarvester
from scripts.core.fg2_bounded_run import (
    FG2ApprovedLotManifest,
    FG2CohortManifest,
    FG2ScheduledAliasDecisionManifest,
    FG2RequestBudget,
    FG2_LIMITS,
    append_manifest_blocker,
    append_manifest_discovery_row,
    append_manifest_entry,
    cleansed_url_sha256_for_record,
    initialize_manifest,
    stable_json_sha256,
    scheduled_alias_identity_binding,
    scheduled_alias_inventory_binding,
    scheduled_alias_course_binding,
    update_manifest_institution,
    OriginDeferred,
    InvalidControlledRun,
    UnsafePublicTarget,
    url_sha256,
    validate_controlled_profile,
    profile_url_policy_rejection,
)
from scripts.shared.db_client import DatabaseAPIError


INSTITUTION_A = "00000000-0000-0000-0000-000000000001"
INSTITUTION_B = "00000000-0000-0000-0000-000000000002"
STAGING_B = "40000000-0000-0000-0000-000000000002"
COURSE_B = "70000000-0000-0000-0000-000000000002"
URL_B = "https://b.example/programs"
SOURCE_SHA = "a" * 40


def _complete_alias_content_row(stage: str, row: dict) -> dict:
    fields = fg2_run._SCHEDULED_ALIAS_CONTENT_FIELDS[stage]
    completed = {field: None for field in fields}
    completed.update(row)
    return completed


def _reviewed_alias_lineage(
    staging_rows: list[dict],
    *,
    courses_by_staging: dict[str, dict],
    cleansed_by_staging: dict[str, dict] | None = None,
    enriched_by_cleansed: dict[str, dict] | None = None,
    editorial_by_course: dict[str, dict] | None = None,
) -> list[dict]:
    cleansed_by_staging = cleansed_by_staging or {}
    enriched_by_cleansed = enriched_by_cleansed or {}
    editorial_by_course = editorial_by_course or {}
    result = []
    for raw in sorted(staging_rows, key=lambda row: str(row["id"]).lower()):
        staging_id = str(raw["id"]).lower()
        cleansed = cleansed_by_staging.get(staging_id)
        cleansed_id = str(cleansed["id"]).lower() if cleansed else None
        enriched = enriched_by_cleansed.get(cleansed_id) if cleansed_id else None
        enriched_id = str(enriched["id"]).lower() if enriched else None
        course = courses_by_staging.get(staging_id)
        course_id = str(course["id"]).lower() if course else None
        editorial = editorial_by_course.get(course_id) if course_id else None
        result.append({
            "staging_id": staging_id,
            "staging_content_sha256": fg2_run.scheduled_alias_content_sha256(
                "staging_raw", _complete_alias_content_row("staging_raw", raw)
            ),
            "cleansed_id": cleansed_id,
            "cleansed_content_sha256": (
                fg2_run.scheduled_alias_content_sha256(
                    "cleansed_programs", _complete_alias_content_row("cleansed_programs", cleansed)
                ) if cleansed else None
            ),
            "enriched_id": enriched_id,
            "enriched_content_sha256": (
                fg2_run.scheduled_alias_content_sha256(
                    "enriched_programs", _complete_alias_content_row("enriched_programs", enriched)
                ) if enriched else None
            ),
            "course_id": course_id,
            "course_content_sha256": (
                fg2_run.scheduled_alias_content_sha256(
                    "courses", _complete_alias_content_row("courses", course)
                ) if course else None
            ),
            "editorial_state_sha256": (
                fg2_run.scheduled_alias_content_sha256(
                    "course_editorial_state",
                    _complete_alias_content_row("course_editorial_state", editorial),
                ) if editorial else fg2_run.scheduled_alias_content_sha256(
                    "course_editorial_state", None, absent_identity=course_id
                )
            ) if course_id else None,
        })
    return result


async def _synthetic_budget_requester(_session, url, curl_options, impersonate, timeout):
    """Use the test's pinned-session factory while retaining request options."""
    async with harvester_module.AsyncSession(
        trust_env=False,
        proxies={},
        curl_options=curl_options or {},
        verify=True,
        allow_redirects=False,
        max_redirects=0,
        retry=0,
    ) as session:
        return await session.get(
            url,
            impersonate=impersonate,
            timeout=timeout,
            allow_redirects=False,
            proxies={},
            verify=True,
        )


def _synthetic_harvester_budget():
    return FG2RequestBudget(
        request_preparer=harvester_module._prepare_controlled_request,
        requester=_synthetic_budget_requester,
        min_interval_seconds=0,
        max_attempts_per_url=1,
    )


class FakeDB:
    def __init__(self) -> None:
        self.supabase_url = "https://test.supabase.co"
        self.institutions = [
            {"id": INSTITUTION_A, "name": "A", "slug": "a", "website_url": "https://a.example", "last_harvest_at": None},
            {"id": INSTITUTION_B, "name": "B", "slug": "b", "website_url": "https://b.example", "last_harvest_at": None},
        ]
        self.profiles = [
            {
                "institution_id": INSTITUTION_A,
                "discovery_enabled": True,
                "pipeline_enabled": True,
                "production_enabled": True,
                "circuit_open": False,
                "site_type": "traditional_ssr",
                "discovery_mode": "hardcoded_urls",
                "seed_urls": [],
            },
            {
                "institution_id": INSTITUTION_B,
                "discovery_enabled": True,
                "pipeline_enabled": True,
                "production_enabled": True,
                "circuit_open": False,
                "site_type": "traditional_ssr",
                "discovery_mode": "hardcoded_urls",
                "seed_urls": ["https://b.example/programs/"],
            },
        ]
        self.staging_rows = [
            {
                "id": STAGING_B,
                "institution_id": INSTITUTION_B,
                "url": URL_B,
                "status": "discovered",
                "content_hash": "f" * 64,
            }
        ]
        self.course_rows = [
            {
                "id": COURSE_B,
                "institution_id": INSTITUTION_B,
                "url": URL_B,
                "is_active": True,
                "is_verified": True,
            }
        ]
        self.cleansed_rows = []
        self.enriched_rows = []
        self.writes: list[tuple] = []
        self.pipeline_reads: list[tuple[str, dict]] = []

    def select_pipeline_raise(self, table: str, **kwargs):
        self.pipeline_reads.append((table, dict(kwargs)))
        if table == "institution_site_profiles":
            filters = kwargs.get("filters", "")
            institution_id = filters.removeprefix("institution_id=eq.").lower()
            rows = [
                row for row in self.profiles
                if not filters or str(row.get("institution_id", "")).lower() == institution_id
            ]
        elif table == "staging_raw":
            rows = list(self.staging_rows)
        elif table == "cleansed_programs":
            rows = list(self.cleansed_rows)
        elif table == "enriched_programs":
            rows = list(self.enriched_rows)
        else:
            raise AssertionError(f"unexpected pipeline read: {table}")
        return self._apply_scoped_query(rows, **kwargs)

    def _apply_scoped_query(self, rows: list[dict], **kwargs):
        filters = kwargs.get("filters") or ""
        match_field = next(
            (
                field for field in ("url", "effective_url", "canonical_url")
                if filters.startswith(f"{field}=match.")
            ),
            None,
        )
        if match_field is not None:
            url_filter = filters.split("&", 1)[0]
            pattern = unquote(url_filter.removeprefix(f"{match_field}=match."))
            rows = [row for row in rows if re.fullmatch(pattern, row.get(match_field, "") or "")]
        elif "=in.(" in filters:
            column, values = filters.split("=in.(", 1)
            ids = set(values.removesuffix(")").split(","))
            rows = [row for row in rows if str(row.get(column)) in ids]
        elif filters.startswith("institution_id=eq."):
            wanted = filters.removeprefix("institution_id=eq.").lower()
            rows = [row for row in rows if str(row.get("institution_id", "")).lower() == wanted]
        elif filters.startswith("id=eq."):
            wanted = filters.removeprefix("id=eq.").lower()
            rows = [row for row in rows if str(row.get("id", "")).lower() == wanted]
        elif filters.startswith(("staging_id=eq.", "cleansed_id=eq.")):
            field, wanted = filters.split("=eq.", 1)
            rows = [row for row in rows if str(row.get(field, "")).lower() == unquote(wanted).lower()]
        elif filters.startswith("url=eq."):
            wanted = unquote(filters.removeprefix("url=eq."))
            rows = [row for row in rows if row.get("url") == wanted]
        if "&institution_id=eq." in filters:
            wanted_institution = unquote(filters.split("&institution_id=eq.", 1)[1].split("&", 1)[0]).lower()
            rows = [
                row for row in rows
                if str(row.get("institution_id", "")).lower() == wanted_institution
            ]
        if kwargs.get("order") == "id.asc":
            rows = sorted(rows, key=lambda row: str(row.get("id", "")))
        limit = kwargs.get("limit")
        return rows[:limit] if limit is not None else rows

    def select_service_raise(self, table: str, **kwargs):
        if table == "institutions":
            filters = kwargs.get("filters", "")
            institution_id = filters.removeprefix("id=eq.").lower()
            rows = [
                row for row in self.institutions
                if not filters or str(row.get("id", "")).lower() == institution_id
            ]
        elif table == "courses":
            rows = list(self.course_rows)
        else:
            raise AssertionError(f"unexpected service read: {table}")
        return self._apply_scoped_query(rows, **kwargs)

    def select_all_pipeline(self, table: str, **_kwargs):
        rows = list(
            {
                "staging_raw": self.staging_rows,
                "cleansed_programs": self.cleansed_rows,
                "enriched_programs": self.enriched_rows,
            }[table]
        )
        return self._apply_exact_url_filter(rows, _kwargs.get("filters", ""))

    def select_all_service(self, table: str, **_kwargs):
        assert table == "courses"
        return self._apply_exact_url_filter(list(self.course_rows), _kwargs.get("filters", ""))

    @staticmethod
    def _apply_exact_url_filter(rows: list[dict], filters: str) -> list[dict]:
        marker = "url=in.("
        if not filters or marker not in filters:
            return rows
        encoded = filters.split(marker, 1)[1].split(")", 1)[0]
        urls = {value.strip('"') for value in unquote(encoded).split(",")}
        return [row for row in rows if row.get("url") in urls]

    def count_pipeline_raise(self, *_args, **_kwargs):
        return 0

    def patch(self, *args, **kwargs):
        self.writes.append((args, kwargs))

    def patch_exact_one_raise(self, table: str, filters: str, data: dict, expected_id: str):
        rows = {
            "staging_raw": self.staging_rows,
            "courses": self.course_rows,
        }[table]
        match = next((row for row in rows if row.get("id") == expected_id), None)
        if match is None:
            raise AssertionError(f"synthetic fixture did not find {table}/{expected_id}")
        match.update(data)
        self.writes.append((table, filters, dict(data)))
        return dict(match)

    def insert(self, *args, **kwargs):
        self.writes.append((args, kwargs))
        return None


class PersistedUrlCasFakeDB(FakeDB):
    """Model PostgREST's exact URL/status/hash compare-and-set predicate."""

    def __init__(self) -> None:
        super().__init__()
        self.cas_attempts: list[tuple[str, str, str]] = []

    def patch_exact_one_raise(self, table: str, filters: str, data: dict, expected_id: str):
        assert table == "staging_raw"
        row = next((item for item in self.staging_rows if item.get("id") == expected_id), None)
        assert row is not None
        url_match = re.search(r"(?:^|&)url=eq.([^&]*)", filters)
        status_match = re.search(r"(?:^|&)status=eq.([^&]*)", filters)
        hash_match = re.search(r"(?:^|&)content_hash=eq.([^&]*)", filters)
        expected_url = unquote(url_match.group(1)) if url_match else ""
        expected_status = unquote(status_match.group(1)) if status_match else ""
        expected_hash = unquote(hash_match.group(1)) if hash_match else None
        self.cas_attempts.append((expected_url, expected_status, expected_hash or ""))
        if (
            row.get("url") != expected_url
            or row.get("status") != expected_status
            or (expected_hash is not None and row.get("content_hash") != expected_hash)
            or any(
                (match.group(1) == "is.null" and row.get(field) is not None)
                or (match.group(1).startswith("eq.") and row.get(field) != unquote(match.group(1)[3:]))
                for field in ("effective_url", "canonical_url")
                if (match := re.search(r"(?:^|&)" + field + r"=([^&]*)", filters))
            )
        ):
            raise DatabaseAPIError(
                "DB patch expected exactly one row for staging_raw, got 0",
                table="staging_raw",
                status_code=200,
            )
        row.update(data)
        self.writes.append((table, filters, dict(data)))
        return dict(row)


def approved_lot(
    database: FakeDB,
    *,
    selected_seed_urls: list[str] | None = None,
    selection_mode: str = "rotation_prefix",
) -> tuple[dict, bytes, str]:
    institution = next(row for row in database.institutions if row["id"] == INSTITUTION_B)
    profile = next(row for row in database.profiles if row["institution_id"] == INSTITUTION_B)
    preflight = validate_controlled_profile(
        institution,
        profile,
        selected_seed_urls=selected_seed_urls,
    )
    payload = {
        "schema_version": 1,
        "reference": "H1REQ1-FG2-LOT-REVIEW-001",
        "source_sha": SOURCE_SHA,
        "selection_mode": selection_mode,
        "limits": dict(FG2_LIMITS),
        "institutions": [
            {
                "institution_id": INSTITUTION_B,
                "institution_sha256": stable_json_sha256(
                    {"id": INSTITUTION_B, "slug": "b", "website_url": "https://b.example"}
                ),
                "profile_sha256": preflight["profile_sha256"],
                "seed_sha256": preflight["seed_sha256"],
                "seed_urls": preflight["seed_urls"],
            }
        ],
        "scope": [
            {
                "institution_id": INSTITUTION_B,
                "url": URL_B,
                "url_sha256": url_sha256(URL_B),
                "kind": "refresh_existing",
                "snapshot": {
                    "staging_rows": [
                        {
                            "id": STAGING_B,
                            "institution_id": INSTITUTION_B,
                            "url": database.staging_rows[0]["url"],
                            "status": "discovered",
                            "content_hash": "f" * 64,
                        }
                    ],
                    "course_rows": [
                        {
                            "id": COURSE_B,
                            "institution_id": INSTITUTION_B,
                            "url": database.course_rows[0]["url"],
                            "is_active": True,
                            "is_verified": True,
                            "last_404_at": None,
                        }
                    ],
                    "cleansed_rows": [],
                    "enriched_rows": [],
                },
            }
        ],
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return payload, raw, hashlib.sha256(raw).hexdigest()


def approved_lot_for_urls(
    database: FakeDB,
    urls: list[str],
    *,
    refresh_urls: set[str] | None = None,
) -> FG2ApprovedLotManifest:
    database.profiles[1]["seed_urls"] = list(urls)
    payload, _raw, _digest = approved_lot(database, selected_seed_urls=urls)
    refresh_urls = set(urls) if refresh_urls is None else refresh_urls
    database.staging_rows = []
    database.cleansed_rows = []
    database.enriched_rows = []
    database.course_rows = []
    scope = []
    for index, url in enumerate(urls, start=1):
        snapshot = {
            "staging_rows": [],
            "course_rows": [],
            "cleansed_rows": [],
            "enriched_rows": [],
        }
        kind = "new_discovery"
        if url in refresh_urls:
            course = {
                "id": f"70000000-0000-0000-0000-{index:012d}",
                "institution_id": INSTITUTION_B,
                "url": url,
                "is_active": True,
                "is_verified": True,
                "last_404_at": None,
            }
            database.course_rows.append(dict(course))
            snapshot["course_rows"] = [course]
            kind = "refresh_existing"
        scope.append(
            {
                "institution_id": INSTITUTION_B,
                "url": url,
                "url_sha256": url_sha256(url),
                "kind": kind,
                "snapshot": snapshot,
            }
        )
    payload["scope"] = scope
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()
    return FG2ApprovedLotManifest.from_bytes(
        raw,
        payload,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
    )


def run_approved_dispatch(
    database: FakeDB,
    tmp_path: Path,
    *,
    source_runner,
    approved=None,
    lot_reference=None,
    lot_digest=None,
    source_sha=SOURCE_SHA,
):
    payload, raw, digest = approved or approved_lot(database)
    approved_path = tmp_path / "approved-lot.json"
    cohort_path = tmp_path / "result-cohort.json"
    ref = lot_reference or payload["reference"]
    digest = lot_digest or digest
    env = {
        "GITHUB_RUN_ID": "123456789",
        "GITHUB_RUN_ATTEMPT": "1",
        "GITHUB_SHA": source_sha,
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "FG2_APPROVED_LOT_SELECTION": payload.get("selection_mode", "rotation_prefix"),
        "FG2_APPROVED_LOT_MANIFEST_B64": base64.b64encode(raw).decode("ascii"),
    }
    args = [
        "--controlled-first-run",
        "--skip-cleansing",
        "--cohort-manifest",
        str(cohort_path),
        "--approved-lot-manifest",
        str(approved_path),
        "--approved-lot-reference",
        ref,
        "--approved-lot-sha256",
        digest,
        "--approved-lot-selection",
        payload.get("selection_mode", "rotation_prefix"),
    ]
    with (
        patch.dict(os.environ, env, clear=False),
        patch.object(orchestrator, "_get_db", return_value=database),
        patch.object(orchestrator, "run_script", side_effect=source_runner),
    ):
        result = orchestrator.main(args)
    return result, payload, raw, digest, approved_path, cohort_path


def test_controlled_selection_preserves_rotation_but_skips_missing_seeds_before_run() -> None:
    database = FakeDB()
    with patch.object(orchestrator, "_get_db", return_value=database):
        selected = orchestrator.get_institutions(
            limit=1,
            controlled=True,
            now=datetime(2026, 11, 9, tzinfo=timezone.utc),
        )

    assert [row["id"] for row in selected] == [INSTITUTION_B]
    assert selected[0]["_controlled_seed_urls"] == ["https://b.example/programs"]
    assert len(selected[0]["_controlled_profile_sha256"]) == 64
    assert len(selected[0]["_controlled_seed_sha256"]) == 64
    assert database.writes == []


def test_scheduled_selector_caps_oversized_profile_but_rejects_oversized_reviewed_lot() -> None:
    database = FakeDB()
    configured_seeds = [
        f"https://b.example/program-{index:03d}/" for index in range(1, 102)
    ]
    database.profiles[1]["seed_urls"] = configured_seeds

    with patch.object(orchestrator, "_get_db", return_value=database):
        selected = orchestrator.get_institutions(
            limit=1,
            controlled=True,
            scheduled_cohort=True,
            now=datetime(2026, 11, 30, tzinfo=timezone.utc),
        )

    assert [row["id"] for row in selected] == [INSTITUTION_B]
    expected_rotation = [
        url.removesuffix("/")
        for url in configured_seeds[:FG2_LIMITS["max_urls_per_institution"]]
    ]
    assert selected[0]["_controlled_seed_urls"] == expected_rotation
    assert len(selected[0]["_controlled_seed_urls"]) == 10
    with pytest.raises(InvalidControlledRun, match="exceeds the institution URL limit"):
        validate_controlled_profile(
            database.institutions[1],
            database.profiles[1],
            selected_seed_urls=configured_seeds,
            scheduled_cohort=True,
        )
    assert database.writes == []


def test_scheduled_selector_applies_order_freshness_circuit_profile_and_limit_gates() -> None:
    now = datetime(2026, 11, 27, 19, 0, tzinfo=timezone.utc)
    ids = {
        name: f"00000000-0000-0000-0000-{index:012d}"
        for index, name in enumerate(
            [
                "pucp-malformed",
                "recent-circuit",
                "freshness-blocked",
                "freshness-allowed",
                "expired-circuit",
                "pending-review",
                "after-limit",
            ],
            start=11,
        )
    }

    def institution(name: str, checked_at: str | None) -> dict:
        return {
            "id": ids[name],
            "name": name,
            "slug": name,
            "website_url": f"https://{name}.example/",
            "last_harvest_at": checked_at,
        }

    def profile(name: str, **overrides) -> dict:
        row = {
            "institution_id": ids[name],
            "discovery_enabled": True,
            "pipeline_enabled": True,
            "production_enabled": False,
            "profile_status": "active",
            "circuit_open": False,
            "site_type": "traditional_ssr",
            "discovery_mode": "sitemap_bfs",
            "seed_urls": [],
            "exclusion_patterns": [],
        }
        row.update(overrides)
        return row

    class SelectorDatabase:
        def __init__(self) -> None:
            # Deliberately unsorted: get_institutions requests the stable DB order.
            self.institutions = [
                institution("after-limit", "2026-11-27T18:04:00+00:00"),
                institution("expired-circuit", "2026-11-27T18:03:00+00:00"),
                institution("freshness-allowed", "2026-11-27T18:02:00+00:00"),
                institution("freshness-blocked", "2026-11-27T18:01:00+00:00"),
                institution("recent-circuit", "2026-10-01T00:00:00+00:00"),
                institution("pucp-malformed", None),
                institution("pending-review", "2026-11-27T18:05:00+00:00"),
            ]
            self.profiles = [
                profile(
                    "pucp-malformed",
                    exclusion_patterns={"Count": 21, "value": ["/admision/"]},
                ),
                profile(
                    "recent-circuit",
                    circuit_open=True,
                    circuit_opened_at=(now - timedelta(hours=1)).isoformat(),
                ),
                profile("freshness-blocked"),
                profile("freshness-allowed"),
                profile(
                    "expired-circuit",
                    circuit_open=True,
                    circuit_opened_at=(now - timedelta(hours=25)).isoformat(),
                ),
                profile("pending-review", profile_status="pending_review"),
                profile("after-limit"),
            ]
            self.staging_counts = {
                ids["freshness-blocked"]: 51,
                ids["freshness-allowed"]: 50,
            }
            self.calls: list[tuple[str, dict]] = []
            self.writes: list = []

        def select_service_raise(self, table: str, **kwargs):
            self.calls.append((table, dict(kwargs)))
            assert table == "institutions"
            rows = list(self.institutions)
            if kwargs.get("order") == "last_harvest_at.asc.nullsfirst":
                rows.sort(
                    key=lambda row: (
                        row.get("last_harvest_at") is not None,
                        row.get("last_harvest_at") or "",
                    )
                )
            return rows

        def select_pipeline_raise(self, table: str, **kwargs):
            self.calls.append((table, dict(kwargs)))
            assert table == "institution_site_profiles"
            return [dict(row) for row in self.profiles]

        def count_pipeline_raise(self, table: str, *, filters: str):
            self.calls.append(("count:" + table, {"filters": filters}))
            institution_id = filters.removeprefix("institution_id=eq.")
            return self.staging_counts.get(institution_id, 0)

    database = SelectorDatabase()
    with patch.object(orchestrator, "_get_db", return_value=database):
        selected = orchestrator.get_institutions(
            limit=2,
            controlled=True,
            scheduled_cohort=True,
            now=now,
        )

    assert [row["id"] for row in selected] == [ids["freshness-allowed"], ids["expired-circuit"]]
    assert all(row["_controlled_seed_urls"] == [f"https://{row['slug']}.example/sitemap.xml"] for row in selected)
    assert all(row["production_enabled"] is False for row in [
        next(profile_row for profile_row in database.profiles if profile_row["institution_id"] == row["id"])
        for row in selected
    ])
    assert ("institutions", {
        "columns": "id,name,slug,website_url,last_harvest_at",
        "order": "last_harvest_at.asc.nullsfirst",
    }) in database.calls
    assert any(call[0] == "count:staging_raw" and ids["freshness-blocked"] in call[1]["filters"] for call in database.calls)
    assert any(call[0] == "count:staging_raw" and ids["freshness-allowed"] in call[1]["filters"] for call in database.calls)
    assert all(row["id"] != ids["pucp-malformed"] for row in selected)
    assert all(row["id"] != ids["after-limit"] for row in selected)
    assert database.writes == []


def test_controlled_orchestrator_requires_manifest_delegation_before_database_or_harvester(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("GITHUB_RUN_ID", "123456789")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")
    monkeypatch.setenv("GITHUB_SHA", SOURCE_SHA)
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setattr(
        orchestrator,
        "_get_db",
        lambda: pytest.fail("invalid controlled invocation must stop before DB access"),
    )
    monkeypatch.setattr(
        orchestrator,
        "run_script",
        lambda *_args, **_kwargs: pytest.fail("invalid invocation must not launch a worker"),
    )

    result = orchestrator.main(
        [
            "--controlled-first-run",
            "--cohort-manifest",
            str(tmp_path / "cohort.json"),
            "--approved-lot-manifest",
            str(tmp_path / "approved.json"),
            "--approved-lot-reference",
            "h1-lot-2026-11-09",
            "--approved-lot-sha256",
            "a" * 64,
        ]
    )

    assert result == 1


def _make_inventory_harvester(database, *, scheduled_cohort=False, approved_lot=None, approved_scope=None):
    harvester = object.__new__(UniversalHarvester)
    harvester.institution = {
        "id": INSTITUTION_B,
        "name": "B",
        "slug": "b",
        "website_url": "https://b.example",
    }
    harvester.db = database
    harvester.controlled = True
    harvester.scheduled_cohort = scheduled_cohort
    harvester.approved_lot = approved_lot
    harvester.approved_lot_scope = approved_scope
    harvester._resumable_urls = []
    harvester._discovered_rows_by_url = {}
    harvester._staging_rows_by_url = {}
    harvester.visited_urls = set()
    harvester._recorded_blocker_ids = set()
    harvester._recorded_discovery_ids = set()
    return harvester


@pytest.mark.parametrize("missing_schema", ["window_table", "pending_receipt_column"])
def test_scheduled_sitemap_schema_preflight_stops_before_source_requests(missing_schema):
    database = Mock()
    if missing_schema == "window_table":
        database.select_service_raise.side_effect = DatabaseAPIError(
            "DB select failed for fg2_sitemap_windows: HTTP 404",
            table="fg2_sitemap_windows",
            status_code=404,
        )
    else:
        database.select_service_raise.return_value = []
        database.select_pipeline_raise.side_effect = DatabaseAPIError(
            "DB select failed for staging_raw: HTTP 400",
            table="staging_raw",
            status_code=400,
        )
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)
    harvester.profile = {"discovery_mode": "sitemap_bfs"}
    harvester._gate_enabled = lambda _gate: True
    harvester._load_existing_urls = AsyncMock(side_effect=AssertionError("source work started before schema preflight"))
    harvester._fetch_sitemap = AsyncMock(side_effect=AssertionError("HTTP started before schema preflight"))

    with pytest.raises(HarvesterRunError, match="continuation schema preflight failed"):
        asyncio.run(harvester.discover_courses())

    harvester._load_existing_urls.assert_not_awaited()
    harvester._fetch_sitemap.assert_not_awaited()
    database.insert_once_raise.assert_not_called()
    database.patch_exact_one_raise.assert_not_called()


def test_approved_lot_inventory_ignores_unrelated_staging_rows():
    expected = {
        "id": STAGING_B,
        "institution_id": INSTITUTION_B,
        "url": URL_B,
        "status": "processing",
        "content_hash": "d" * 64,
        "effective_url": f"{URL_B}/canonical-course",
        "canonical_url": f"{URL_B}/canonical-course",
    }
    database = Mock()
    database.select_pipeline_raise.return_value = [expected]
    database.select_all_pipeline.side_effect = AssertionError("unscoped inventory read")

    harvester = _make_inventory_harvester(
        database,
        approved_lot=object(),
        approved_scope={
            URL_B: {"snapshot": {"staging_rows": [expected]}},
        },
    )

    existing = asyncio.run(harvester._load_existing_urls(pipeline_enabled=True))

    assert existing == {URL_B}
    database.select_all_pipeline.assert_not_called()
    database.select_pipeline_raise.assert_called_once_with(
        "staging_raw",
        filters=f"id=eq.{STAGING_B}",
        columns="id,url,status,institution_id,content_hash,effective_url,canonical_url",
        limit=2,
    )


def test_approved_lot_rejects_empty_scope_without_reading_inventory():
    database = Mock()
    database.select_all_pipeline.side_effect = AssertionError("unscoped inventory read")
    harvester = _make_inventory_harvester(
        database,
        approved_lot=object(),
        approved_scope={},
    )

    with pytest.raises(HarvesterRunError, match="approved FG2 lot scope is empty"):
        asyncio.run(harvester._load_existing_urls(pipeline_enabled=True))

    database.select_all_pipeline.assert_not_called()
    database.select_pipeline_raise.assert_not_called()


def test_approved_lot_rejects_duplicate_normalized_scope_before_inventory_reads():
    database = Mock()
    harvester = _make_inventory_harvester(
        database,
        approved_lot=object(),
        approved_scope={
            URL_B: {"snapshot": {"staging_rows": []}},
            f"{URL_B}/": {"snapshot": {"staging_rows": []}},
        },
    )

    with pytest.raises(HarvesterRunError, match="approved FG2 lot URL identity is ambiguous"):
        asyncio.run(harvester._load_existing_urls(pipeline_enabled=True))

    database.select_all_pipeline.assert_not_called()
    database.select_pipeline_raise.assert_not_called()


def test_scheduled_cohort_reads_staging_only_for_selected_url_identity():
    expected = {
        "id": STAGING_B,
        "institution_id": INSTITUTION_B,
        "url": URL_B,
        "status": "processing",
        "content_hash": "e" * 64,
    }
    database = Mock()
    database.select_pipeline_raise.return_value = [expected]
    database.select_all_pipeline.side_effect = AssertionError("unscoped inventory read")
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)

    existing = asyncio.run(harvester._load_existing_urls(pipeline_enabled=True))
    rows = harvester._select_staging_rows_by_url(URL_B)

    assert existing == set()
    assert rows == [expected]
    database.select_all_pipeline.assert_not_called()
    assert database.select_pipeline_raise.call_count == 3
    assert [
        call.kwargs["filters"].split("=", 1)[0]
        for call in database.select_pipeline_raise.call_args_list
    ] == ["url", "effective_url", "canonical_url"]
    assert all(call.kwargs["limit"] == 4 for call in database.select_pipeline_raise.call_args_list)
    assert all("institution_id=" not in call.kwargs["filters"] for call in database.select_pipeline_raise.call_args_list)
    assert all(
        call.kwargs["columns"] == (
            "id,url,status,institution_id,content_hash,effective_url,canonical_url,"
            "discard_reason,processing_error"
        )
        for call in database.select_pipeline_raise.call_args_list
    )
    assert harvester._staging_rows_by_url[URL_B]["id"] == STAGING_B


@pytest.mark.parametrize("identity_field", ["url", "effective_url", "canonical_url"])
@pytest.mark.parametrize("third_status", ["processing", "discovered"])
def test_scheduled_alias_inventory_rejects_third_identity_in_every_column_before_lineage(
    tmp_path, identity_field, third_status
):
    rows = [
        {
            "id": STAGING_B,
            "institution_id": INSTITUTION_B,
            "url": URL_B,
            "status": "discovered",
            "content_hash": "a" * 64,
        },
        {
            "id": "40000000-0000-0000-0000-000000000061",
            "institution_id": INSTITUTION_B,
            "url": "https://b.example/programs/alias-two",
            "effective_url": None,
            "canonical_url": None,
            "status": "processing",
            "content_hash": "b" * 64,
        },
        {
            "id": "40000000-0000-0000-0000-000000000062",
            "institution_id": INSTITUTION_B,
            "url": "https://b.example/programs/alias-three",
            "effective_url": None,
            "canonical_url": None,
            "status": third_status,
            "content_hash": "c" * 64,
        },
    ]
    rows[1][identity_field] = URL_B
    rows[2][identity_field] = URL_B
    database = FakeDB()
    database.staging_rows = rows
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)
    cohort_path = tmp_path / f"third-alias-{identity_field}-{third_status}.json"
    initialize_manifest(
        cohort_path,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        institutions=[{
            "institution_id": INSTITUTION_B,
            "profile_sha256": "b" * 64,
            "seed_sha256": "c" * 64,
            "http_requests": 0,
            "unique_urls": 0,
            "result": "preflight_passed",
        }],
    )
    harvester.cohort_manifest_path = cohort_path

    with pytest.raises(HarvesterRunError, match="scheduled staging identity is ambiguous"):
        harvester._select_staging_rows_by_url(URL_B)

    assert database.writes == []
    assert len(database.pipeline_reads) == 3
    assert database.pipeline_reads[0][1]["limit"] == 4
    manifest = FG2CohortManifest.load(cohort_path, allow_empty=True)
    assert manifest.payload["entries"] == []
    blockers = manifest.payload["blocked_staging_rows"]
    expected_blocked_ids = {
        row["id"] for row in rows[1:]
        if row["status"] in {"processing", "processed"}
    }
    assert {row["staging_id"] for row in blockers} == expected_blocked_ids
    assert all(row["status"] in {"processing", "processed"} for row in blockers)
    assert all(row["staging_id"] != STAGING_B for row in blockers)


def test_scheduled_alias_inventory_deduplicates_one_row_found_in_all_three_columns():
    row = {
        "id": STAGING_B,
        "institution_id": INSTITUTION_B,
        "url": URL_B,
        "effective_url": URL_B,
        "canonical_url": URL_B,
        "status": "processing",
        "content_hash": "d" * 64,
    }
    database = FakeDB()
    database.staging_rows = [row]
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)

    assert harvester._select_staging_rows_by_url(URL_B) == [row]
    assert len(database.pipeline_reads) == 3
    assert database.writes == []


@pytest.mark.parametrize("identity_field", ["url", "effective_url", "canonical_url"])
def test_scheduled_alias_inventory_rejects_foreign_owner_hidden_in_each_column(identity_field):
    current = {
        "id": STAGING_B,
        "institution_id": INSTITUTION_B,
        "url": URL_B,
        "status": "discovered",
        "content_hash": "a" * 64,
    }
    foreign = {
        "id": "40000000-0000-0000-0000-000000000063",
        "institution_id": INSTITUTION_A,
        "url": "https://a.example/programs/unrelated",
        "status": "discarded",
        "content_hash": "b" * 64,
    }
    foreign[identity_field] = URL_B
    database = FakeDB()
    database.staging_rows = [current, foreign]
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)

    with pytest.raises(HarvesterRunError, match="scheduled staging owner identity drifted"):
        harvester._select_staging_rows_by_url(URL_B)

    assert database.writes == []
    assert len(database.pipeline_reads) == 3


def test_scheduled_cohort_preserves_persisted_url_when_selecting_normalized_alias():
    persisted_alias = f"{URL_B}/"
    row = {
        "id": STAGING_B,
        "institution_id": INSTITUTION_B,
        "url": persisted_alias,
        "status": "processed",
        "content_hash": "e" * 64,
    }
    database = Mock()
    database.select_pipeline_raise.return_value = [row]
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)

    selected = harvester._select_staging_rows_by_url(URL_B)

    assert selected[0]["url"] == persisted_alias
    assert harvester._staging_rows_by_url[URL_B]["url"] == persisted_alias


def test_local_failure_trace_uses_safe_codes_and_never_emits_exception_text(tmp_path, monkeypatch):
    trace_path = tmp_path / "sanitized-failure.trace"
    monkeypatch.setenv("FG2_FIXTURE_TRACE_FAILURE_FILE", str(trace_path))
    error = HarvesterRunError(
        "pending promotion result is ambiguous password=outer-secret "
        "Authorization: Bearer sb_secret_outer"
    )
    error.__cause__ = harvester_module.DatabaseAPIError(
        "DB patch expected exactly one row for staging_raw, got 0 "
        "url=https://private.example/programs/one "
        "id=40000000-0000-0000-0000-000000000091 "
        f"hash={'a' * 64} password=inner-secret Authorization: Bearer sb_secret_inner",
        table="staging_raw",
    )

    harvester_module._emit_failure_for_exception("staging_write", error)

    trace = trace_path.read_text(encoding="utf-8")
    assert trace.startswith("staging_write|harvester_rejected|harvester_run_error|")
    assert "reason_code=cas_exact_one_zero_rows" in trace
    assert "cause_type=database_api_error|cause_table=staging_raw|cause_http=unknown" in trace
    for forbidden in (
        "pending promotion result is ambiguous",
        "DB patch expected exactly one row",
        "private.example",
        "40000000-0000-0000-0000-000000000091",
        "a" * 64,
        "outer-secret",
        "inner-secret",
        "sb_secret_outer",
        "sb_secret_inner",
        "Authorization",
    ):
        assert forbidden not in trace


def test_unknown_local_harvester_error_trace_fingerprints_without_message(tmp_path, monkeypatch):
    trace_path = tmp_path / "unknown-failure.trace"
    message = "scheduled alias inventory changed at https://private.example/path token=secret-value"
    monkeypatch.setenv("FG2_FIXTURE_TRACE_FAILURE_FILE", str(trace_path))

    harvester_module._emit_failure_for_exception(
        "source_discovery", HarvesterRunError(message)
    )

    trace = trace_path.read_text(encoding="utf-8")
    fingerprint = hashlib.sha256(message.encode("utf-8")).hexdigest()[:16]
    assert f"reason_code=unclassified_error_sha256_{fingerprint}" in trace
    assert "|cause_type=other|cause_table=unknown|cause_http=unknown" in trace
    assert message not in trace
    assert "private.example" not in trace
    assert "secret-value" not in trace


def test_unknown_controlled_run_trace_fingerprints_without_message(tmp_path, monkeypatch):
    trace_path = tmp_path / "unknown-controlled-run.trace"
    message = "controlled lineage rejected url=https://private.example/path token=secret-value"
    monkeypatch.setenv("FG2_FIXTURE_TRACE_FAILURE_FILE", str(trace_path))

    harvester_module._emit_failure_for_exception(
        "staging_write", InvalidControlledRun(message)
    )

    trace = trace_path.read_text(encoding="utf-8")
    fingerprint = hashlib.sha256(message.encode("utf-8")).hexdigest()[:16]
    assert trace.startswith("staging_write|controlled_run_rejected|invalid_controlled_run|")
    assert f"reason_code=unclassified_error_sha256_{fingerprint}" in trace
    assert message not in trace
    assert "private.example" not in trace
    assert "secret-value" not in trace


@pytest.mark.parametrize(
    ("message", "reason_code"),
    [
        ("scheduled sitemap window plan drifted", "scheduled_sitemap_window_plan_drift"),
        ("scheduled sitemap window already claimed", "scheduled_sitemap_window_already_claimed"),
        ("scheduled sitemap completed detail drifted", "scheduled_sitemap_completed_detail_drift"),
        ("scheduled sitemap detail outside continuation plan", "scheduled_sitemap_detail_outside_plan"),
    ],
)
def test_scheduled_sitemap_failure_trace_classifies_only_allowlisted_messages(
    tmp_path, monkeypatch, message, reason_code
):
    trace_path = tmp_path / "scheduled-sitemap-failure.trace"
    monkeypatch.setenv("FG2_FIXTURE_TRACE_FAILURE_FILE", str(trace_path))

    harvester_module._emit_failure_for_exception("source_discovery", HarvesterRunError(message))

    trace = trace_path.read_text(encoding="utf-8")
    assert f"reason_code={reason_code}" in trace
    assert message not in trace


def test_scheduled_cohort_rejects_selected_staging_row_owned_by_another_institution():
    foreign_row = {
        "id": STAGING_B,
        "institution_id": INSTITUTION_A,
        "url": URL_B,
        "status": "processing",
        "content_hash": "b" * 64,
    }
    database = Mock()
    database.select_pipeline_raise.return_value = [foreign_row]
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)

    with pytest.raises(HarvesterRunError, match="scheduled staging owner identity drifted"):
        harvester._select_staging_rows_by_url(URL_B)

    database.insert.assert_not_called()
    database.patch_exact_one_raise.assert_not_called()


def test_scheduled_processing_row_is_blocked_before_course_identity_reads(tmp_path: Path):
    processing = {
        "id": STAGING_B,
        "institution_id": INSTITUTION_B,
        "url": URL_B,
        "status": "processing",
        "content_hash": "a" * 64,
    }
    database = Mock()
    database.select_pipeline_raise.return_value = [processing]
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)
    cohort_path = tmp_path / "processing-only.json"
    initialize_manifest(
        cohort_path,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        institutions=[{
            "institution_id": INSTITUTION_B,
            "profile_sha256": "b" * 64,
            "seed_sha256": "c" * 64,
            "http_requests": 0,
            "unique_urls": 0,
            "result": "preflight_passed",
        }],
    )
    harvester.cohort_manifest_path = cohort_path

    result = harvester._save_discovered_url(URL_B)

    assert result == {"id": STAGING_B, "url": URL_B, "status": "processing"}
    database.select_service_raise.assert_not_called()
    database.insert.assert_not_called()
    database.patch_exact_one_raise.assert_not_called()
    manifest = FG2CohortManifest.load(cohort_path, allow_empty=True)
    assert manifest.payload["blocked_staging_rows"] == [{
        "institution_id": INSTITUTION_B,
        "staging_id": STAGING_B,
        "url_sha256": url_sha256(URL_B),
        "content_sha256": "a" * 64,
        "status": "processing",
        "reason": "historical_staging_state_protected",
    }]


def test_scheduled_cohort_records_same_owner_identity_conflict_without_selecting_either_row(tmp_path: Path):
    first = {
        "id": STAGING_B,
        "institution_id": INSTITUTION_B,
        "url": URL_B,
        "status": "processing",
        "content_hash": "a" * 64,
    }
    duplicate = {
        **first,
        "id": "40000000-0000-0000-0000-000000000003",
        "url": f"{URL_B}/",
    }
    database = Mock()
    database.select_pipeline_raise.return_value = [first, duplicate]
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)
    cohort_path = tmp_path / "identity-conflict.json"
    initialize_manifest(
        cohort_path,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        institutions=[{
            "institution_id": INSTITUTION_B,
            "profile_sha256": "b" * 64,
            "seed_sha256": "c" * 64,
            "http_requests": 0,
            "unique_urls": 0,
            "result": "preflight_passed",
        }],
    )
    harvester.cohort_manifest_path = cohort_path

    with pytest.raises(HarvesterRunError, match="scheduled staging identity is ambiguous"):
        harvester._select_staging_rows_by_url(URL_B)

    manifest = FG2CohortManifest.load(cohort_path, allow_empty=True)
    database.insert.assert_not_called()
    database.patch_exact_one_raise.assert_not_called()
    assert manifest.payload["entries"] == []
    assert {row["staging_id"] for row in manifest.payload["blocked_staging_rows"]} == {
        STAGING_B,
        duplicate["id"],
    }
    assert all(row["reason"] == "ambiguous_url_identity" for row in manifest.payload["blocked_staging_rows"])


def test_scheduled_candidate_quarantines_ambiguous_identity_and_returns_to_other_seeds(tmp_path: Path):
    first = {
        "id": STAGING_B,
        "institution_id": INSTITUTION_B,
        "url": URL_B,
        "status": "processed",
        "content_hash": "a" * 64,
    }
    duplicate = {
        **first,
        "id": "40000000-0000-0000-0000-000000000003",
        "url": f"{URL_B}/",
    }
    database = Mock()
    database.select_pipeline_raise.return_value = [first, duplicate]
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)
    cohort_path = tmp_path / "identity-conflict-continued.json"
    initialize_manifest(
        cohort_path,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        institutions=[{
            "institution_id": INSTITUTION_B,
            "profile_sha256": "b" * 64,
            "seed_sha256": "c" * 64,
            "http_requests": 0,
            "unique_urls": 0,
            "result": "preflight_passed",
        }],
    )
    harvester.cohort_manifest_path = cohort_path

    blocked = harvester._queue_discovered_candidate(URL_B)

    manifest = FG2CohortManifest.load(cohort_path, allow_empty=True)
    assert blocked["status"] == "identity_blocked"
    assert manifest.payload["entries"] == []
    assert len(manifest.payload["blocked_staging_rows"]) == 2
    database.insert.assert_not_called()
    database.patch_exact_one_raise.assert_not_called()


def test_scheduled_three_way_alias_collision_fails_closed_without_truncated_lineage(tmp_path: Path):
    rows = [
        {
            "id": STAGING_B,
            "institution_id": INSTITUTION_B,
            "url": URL_B,
            "status": "processed",
            "content_hash": "a" * 64,
            "effective_url": URL_B,
            "canonical_url": URL_B,
        },
        {
            "id": "40000000-0000-0000-0000-000000000053",
            "institution_id": INSTITUTION_B,
            "url": f"{URL_B}/",
            "status": "processed",
            "content_hash": "b" * 64,
            "effective_url": URL_B,
            "canonical_url": URL_B,
        },
        {
            "id": "40000000-0000-0000-0000-000000000054",
            "institution_id": INSTITUTION_B,
            "url": f"{URL_B}?source=older",
            "status": "processed",
            "content_hash": "c" * 64,
            "effective_url": URL_B,
            "canonical_url": URL_B,
        },
    ]
    database = Mock()
    database.select_pipeline_raise.return_value = rows
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)
    cohort_path = tmp_path / "three-way-alias.json"
    initialize_manifest(
        cohort_path,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        institutions=[{
            "institution_id": INSTITUTION_B,
            "profile_sha256": "b" * 64,
            "seed_sha256": "c" * 64,
            "http_requests": 0,
            "unique_urls": 0,
            "result": "preflight_passed",
        }],
    )
    harvester.cohort_manifest_path = cohort_path
    rows_before = json.loads(json.dumps(rows))

    with pytest.raises(HarvesterRunError, match="scheduled staging identity is ambiguous"):
        harvester._select_staging_rows_by_url(URL_B)

    manifest = FG2CohortManifest.load(cohort_path, allow_empty=True)
    assert rows == rows_before
    assert database.select_pipeline_raise.call_count == 3
    database.select_service_raise.assert_not_called()
    database.insert.assert_not_called()
    database.patch_exact_one_raise.assert_not_called()
    assert manifest.payload["entries"] == []
    assert manifest.payload["discovery_rows"] == []
    assert manifest.payload["resolved_staging_aliases"] == []
    assert {
        blocker["staging_id"] for blocker in manifest.payload["blocked_staging_rows"]
    } == {row["id"] for row in rows}
    assert all(
        blocker["reason"] == "ambiguous_url_identity"
        for blocker in manifest.payload["blocked_staging_rows"]
    )


def test_scheduled_three_way_alias_requires_and_records_exact_versioned_decision(tmp_path: Path):
    ignored_ids = [
        "40000000-0000-0000-0000-000000000061",
        "40000000-0000-0000-0000-000000000062",
    ]
    rows = [
        {
            "id": STAGING_B,
            "institution_id": INSTITUTION_B,
            "url": "https://b.example/programs/holder",
            "status": "processed",
            "content_hash": "a" * 64,
            "effective_url": URL_B,
            "canonical_url": URL_B,
        },
        {
            "id": ignored_ids[0],
            "institution_id": INSTITUTION_B,
            "url": "https://b.example/programs/legacy-one",
            "status": "processed",
            "content_hash": "b" * 64,
            "effective_url": URL_B,
            "canonical_url": URL_B,
        },
        {
            "id": ignored_ids[1],
            "institution_id": INSTITUTION_B,
            "url": "https://b.example/programs/legacy-two",
            "status": "processed",
            "content_hash": "c" * 64,
            "effective_url": URL_B,
            "canonical_url": URL_B,
        },
    ]
    rows = [_complete_alias_content_row("staging_raw", row) for row in rows]
    bindings = sorted(
        [scheduled_alias_identity_binding(row) for row in rows],
        key=lambda row: row["staging_id"],
    )
    selected_course = _complete_alias_content_row("courses", {
        "id": "70000000-0000-0000-0000-000000000065",
        "institution_id": INSTITUTION_B,
        "url": URL_B,
        "is_active": False,
        "is_verified": False,
        "last_404_at": None,
    })
    ignored_courses = [_complete_alias_content_row("courses", row) for row in [
        {
            "id": "70000000-0000-0000-0000-000000000066",
            "institution_id": INSTITUTION_B,
            "url": f"{URL_B}/presentacion",
            "is_active": False,
            "is_verified": False,
            "last_404_at": None,
        },
        {
            "id": "70000000-0000-0000-0000-000000000067",
            "institution_id": INSTITUTION_B,
            "url": f"{URL_B}/beneficios",
            "is_active": False,
            "is_verified": False,
            "last_404_at": None,
        },
    ]]
    course_inventory = sorted(
        [scheduled_alias_course_binding(row) for row in [selected_course, *ignored_courses]],
        key=lambda row: row["course_id"],
    )
    selected_cleansed = _complete_alias_content_row("cleansed_programs", {
        "id": "40000000-0000-0000-0000-000000000063",
        "staging_id": STAGING_B,
        "institution_id": INSTITUTION_B,
        "url": URL_B,
        "status": "pending",
    })
    selected_enriched = _complete_alias_content_row("enriched_programs", {
        "id": "40000000-0000-0000-0000-000000000064",
        "cleansed_id": selected_cleansed["id"],
        "institution_id": INSTITUTION_B,
        "url": URL_B,
        "status": "synced",
    })
    courses = [selected_course, *ignored_courses]
    reviewed_lineage = _reviewed_alias_lineage(
        rows,
        courses_by_staging={row["id"]: course for row, course in zip(rows, courses)},
        cleansed_by_staging={STAGING_B: selected_cleansed},
        enriched_by_cleansed={selected_cleansed["id"]: selected_enriched},
    )
    decision = {
        "decision_id": "fixture-one-offer-holder",
        "institution_id": INSTITUTION_B,
        "identity_url": URL_B,
        "selected_staging_id": STAGING_B,
        "ignored_staging_ids": ignored_ids,
        "inventory": bindings,
        "inventory_sha256": stable_json_sha256(bindings),
        "selected_lineage": {
            "course_id": selected_course["id"],
            "ignored_course_ids": [row["id"] for row in ignored_courses],
            "course_inventory": course_inventory,
            "course_inventory_sha256": stable_json_sha256(course_inventory),
            "reviewed_lineage": reviewed_lineage,
            "reviewed_lineage_sha256": stable_json_sha256(reviewed_lineage),
        },
        "supersedes_decision_sha256": None,
        "approval_reference": "fixture-only:human-hypothesis",
    }
    decision_manifest = FG2ScheduledAliasDecisionManifest.from_payload({
        "schema_version": 4,
        "decisions": [decision],
    })
    database = Mock()

    def select_pipeline(table, filters="", **_kwargs):
        if table == "staging_raw":
            return rows
        if table == "cleansed_programs":
            return [selected_cleansed] if STAGING_B in filters else []
        if table == "enriched_programs":
            return [selected_enriched] if selected_cleansed["id"] in filters else []
        raise AssertionError(f"unexpected pipeline read: {table}")

    database.select_pipeline_raise.side_effect = select_pipeline
    database.select_service_raise.side_effect = lambda table, **_kwargs: courses if table == "courses" else []
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)
    harvester._scheduled_alias_decisions = decision_manifest
    manifest_path = tmp_path / "versioned-alias-decision.json"
    initialize_manifest(
        manifest_path,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        institutions=[{
            "institution_id": INSTITUTION_B,
            "profile_sha256": "b" * 64,
            "seed_sha256": "c" * 64,
            "http_requests": 0,
            "unique_urls": 0,
            "result": "preflight_passed",
        }],
        scheduled_alias_decisions_sha256=decision_manifest.sha256,
    )
    harvester.cohort_manifest_path = manifest_path
    ignored_discovery_rows = []
    for row, course in zip(rows[1:], ignored_courses):
        discovery = {
            "institution_id": INSTITUTION_B,
            "staging_id": row["id"],
            "url_sha256": url_sha256(row["url"]),
            "initial_status": "processed",
            "kind": "refresh_existing",
            "course_id": course["id"],
            "content_sha256": row["content_hash"],
        }
        append_manifest_discovery_row(manifest_path, discovery)
        ignored_discovery_rows.append(discovery)

    result = harvester._select_staging_rows_by_url(URL_B)

    assert [row["id"] for row in result] == [STAGING_B]
    assert result[0]["status"] == "processed"
    refresh = harvester._course_for_refresh(URL_B)
    assert refresh["course_id"] == selected_course["id"]
    assert refresh["course_snapshot"] == {
        "id": selected_course["id"],
        "institution_id": selected_course["institution_id"],
        "url": selected_course["url"],
        "is_active": selected_course["is_active"],
        "is_verified": selected_course["is_verified"],
        "last_404_at": selected_course["last_404_at"],
    }
    courses[2]["is_verified"] = True
    with pytest.raises(HarvesterRunError, match="reviewed content lineage drifted"):
        harvester._course_for_refresh(URL_B)
    courses[2]["is_verified"] = False
    selected_url = selected_course["url"]
    selected_course["url"] = f"{URL_B}/different-course"
    with pytest.raises(HarvesterRunError, match="course inventory ownership or identity drifted"):
        harvester._course_for_refresh(URL_B)
    selected_course["url"] = selected_url
    selected_owner = selected_course["institution_id"]
    selected_course["institution_id"] = INSTITUTION_A
    with pytest.raises(HarvesterRunError, match="ownership or identity drifted"):
        harvester._course_for_refresh(URL_B)
    selected_course["institution_id"] = selected_owner
    courses.append({
        "id": "70000000-0000-0000-0000-000000000068",
        "institution_id": INSTITUTION_B,
        "url": f"{URL_B}/admision",
        "is_active": False,
        "is_verified": False,
        "last_404_at": None,
    })
    with pytest.raises(HarvesterRunError, match="course inventory is malformed or over the alias limit"):
        harvester._course_for_refresh(URL_B)
    courses.pop()
    payload = FG2CohortManifest.load(manifest_path, allow_empty=True).payload
    assert payload["blocked_staging_rows"] == []
    assert len(payload["resolved_staging_aliases"]) == 1
    resolution = payload["resolved_staging_aliases"][0]
    assert set(resolution) == {
        "institution_id", "url_sha256", "selected_staging_id", "ignored_staging_ids",
        "basis", "cleansed_id", "enriched_id", "course_id", "decision_id",
        "decision_sha256", "decision_manifest_sha256", "inventory_sha256",
        "observed_inventory_sha256", "selected_content_sha256", "cleansed_status_before",
        "enriched_status_before", "ignored_course_ids", "course_inventory_sha256",
        "observed_course_inventory_sha256", "reviewed_lineage_sha256", "reviewed_lineage",
        "observed_lineage", "ignored_discovery_bindings",
    }
    assert resolution["institution_id"] == INSTITUTION_B
    assert resolution["url_sha256"] == harvester_module.url_sha256(URL_B)
    assert resolution["selected_staging_id"] == STAGING_B
    assert resolution["ignored_staging_ids"] == sorted(ignored_ids)
    assert resolution["basis"] == "versioned_owner_decision"
    assert resolution["cleansed_id"] == selected_cleansed["id"]
    assert resolution["enriched_id"] == selected_enriched["id"]
    assert resolution["course_id"] == selected_course["id"]
    assert resolution["decision_id"] == decision["decision_id"]
    assert resolution["decision_sha256"] == stable_json_sha256(decision)
    assert resolution["decision_manifest_sha256"] == decision_manifest.sha256
    assert resolution["inventory_sha256"] == decision["inventory_sha256"]
    assert resolution["observed_inventory_sha256"] == stable_json_sha256(
        sorted([scheduled_alias_inventory_binding(row) for row in rows], key=lambda item: item["staging_id"])
    )
    assert resolution["selected_content_sha256"] == "a" * 64
    assert resolution["cleansed_status_before"] == "pending"
    assert resolution["enriched_status_before"] == "synced"
    assert resolution["ignored_course_ids"] == sorted(row["id"] for row in ignored_courses)
    assert resolution["course_inventory_sha256"] == decision["selected_lineage"]["course_inventory_sha256"]
    assert resolution["observed_course_inventory_sha256"] == decision["selected_lineage"]["course_inventory_sha256"]
    assert resolution["reviewed_lineage_sha256"] == decision["selected_lineage"]["reviewed_lineage_sha256"]
    reviewed_lineage_by_id = {
        row["staging_id"]: row for row in resolution["reviewed_lineage"]
    }
    assert set(reviewed_lineage_by_id) == {row["id"] for row in rows}
    assert reviewed_lineage_by_id[STAGING_B]["staging_content_sha256"] == (
        fg2_run.scheduled_alias_content_sha256("staging_raw", rows[0])
    )
    assert reviewed_lineage_by_id[STAGING_B]["cleansed_id"] == selected_cleansed["id"]
    assert reviewed_lineage_by_id[STAGING_B]["enriched_id"] == selected_enriched["id"]
    assert reviewed_lineage_by_id[STAGING_B]["course_id"] == selected_course["id"]
    observed_lineage = resolution["observed_lineage"]
    assert {row["staging_id"] for row in observed_lineage} == {row["id"] for row in rows}
    selected_observation = next(row for row in observed_lineage if row["staging_id"] == STAGING_B)
    assert selected_observation["cleansed_id"] == selected_cleansed["id"]
    assert selected_observation["enriched_id"] == selected_enriched["id"]
    assert selected_observation["course_id"] == selected_course["id"]
    assert selected_observation["cleansed_status"] == "pending"
    assert selected_observation["enriched_status"] == "synced"
    assert resolution["ignored_discovery_bindings"] == ignored_discovery_rows
    assert payload["discovery_rows"] == ignored_discovery_rows
    for field, changed in (
        ("institution_id", INSTITUTION_A),
        ("url_sha256", "f" * 64),
        ("course_id", "70000000-0000-0000-0000-000000000068"),
        ("content_sha256", "f" * 64),
        ("initial_status", "discarded"),
    ):
        tampered = json.loads(json.dumps(payload))
        tampered["discovery_rows"][0][field] = changed
        with pytest.raises(InvalidControlledRun):
            FG2CohortManifest.from_payload(tampered, allow_empty=True)
    missing_binding = json.loads(json.dumps(payload))
    missing_binding["resolved_staging_aliases"][0]["ignored_discovery_bindings"].pop()
    with pytest.raises(InvalidControlledRun, match="discovery identity changed"):
        FG2CohortManifest.from_payload(missing_binding, allow_empty=True)
    assert harvester._resolve_scheduled_staging_alias_decision(
        URL_B, rows, decision, record=False
    ) == rows[0]
    rows[0]["content_hash"] = "d" * 64
    with pytest.raises(HarvesterRunError, match="scheduled alias reviewed content lineage drifted"):
        harvester._resolve_scheduled_staging_alias_decision(
            URL_B, rows, decision, record=False
        )
    rows[0]["content_hash"] = "e" * 64
    selected_cleansed["status"] = "enriched"
    selected_enriched["status"] = "synced"
    with pytest.raises(HarvesterRunError, match="reviewed content lineage drifted"):
        harvester._resolve_scheduled_staging_alias_decision(URL_B, rows, decision, record=False)


def test_scheduled_alias_decision_v4_pins_reviewed_stage_content_and_downstream_ids():
    bindings = [
        {
            "staging_id": STAGING_B,
            "institution_id": INSTITUTION_B,
            "url_sha256": url_sha256(URL_B),
            "effective_url_sha256": url_sha256(URL_B),
            "canonical_url_sha256": url_sha256(URL_B),
        },
        {
            "staging_id": "40000000-0000-0000-0000-000000000077",
            "institution_id": INSTITUTION_B,
            "url_sha256": url_sha256(f"{URL_B}/legacy"),
            "effective_url_sha256": url_sha256(URL_B),
            "canonical_url_sha256": url_sha256(URL_B),
        },
    ]
    reviewed_lineage = [
        {
            "staging_id": STAGING_B,
            "staging_content_sha256": "a" * 64,
            "cleansed_id": "50000000-0000-0000-0000-000000000011",
            "cleansed_content_sha256": "b" * 64,
            "enriched_id": "60000000-0000-0000-0000-000000000011",
            "enriched_content_sha256": "c" * 64,
            "course_id": COURSE_B,
            "course_content_sha256": "d" * 64,
            "editorial_state_sha256": "e" * 64,
        },
        {
            "staging_id": "40000000-0000-0000-0000-000000000077",
            "staging_content_sha256": "f" * 64,
            "cleansed_id": None,
            "cleansed_content_sha256": None,
            "enriched_id": None,
            "enriched_content_sha256": None,
            "course_id": None,
            "course_content_sha256": None,
            "editorial_state_sha256": None,
        },
    ]
    selected_course = {
        "id": COURSE_B,
        "institution_id": INSTITUTION_B,
        "url": URL_B,
        "is_active": False,
        "is_verified": False,
        "last_404_at": None,
    }
    course_inventory = [scheduled_alias_course_binding(selected_course)]
    decision = {
        "decision_id": "fixture-alias-reviewed-content-v4",
        "institution_id": INSTITUTION_B,
        "identity_url": URL_B,
        "selected_staging_id": STAGING_B,
        "ignored_staging_ids": ["40000000-0000-0000-0000-000000000077"],
        "inventory": bindings,
        "inventory_sha256": stable_json_sha256(bindings),
        "selected_lineage": {
            "course_id": COURSE_B,
            "ignored_course_ids": [],
            "course_inventory": course_inventory,
            "course_inventory_sha256": stable_json_sha256(course_inventory),
            "reviewed_lineage": reviewed_lineage,
            "reviewed_lineage_sha256": stable_json_sha256(reviewed_lineage),
        },
        "supersedes_decision_sha256": None,
        "approval_reference": "fixture-only:one-offer-hypothesis",
    }
    payload = {"schema_version": 4, "decisions": [decision]}

    parsed = FG2ScheduledAliasDecisionManifest.from_payload(payload)

    assert parsed.for_identity(INSTITUTION_B, URL_B)["selected_lineage"]["reviewed_lineage_sha256"] == stable_json_sha256(reviewed_lineage)
    changed = json.loads(json.dumps(payload))
    changed["decisions"][0]["selected_lineage"]["reviewed_lineage"][0]["enriched_id"] = "60000000-0000-0000-0000-000000000099"
    with pytest.raises(InvalidControlledRun, match="reviewed lineage"):
        FG2ScheduledAliasDecisionManifest.from_payload(changed)

    incomplete = json.loads(json.dumps(payload))
    incomplete["decisions"][0]["selected_lineage"]["reviewed_lineage"][0]["course_content_sha256"] = None
    incomplete["decisions"][0]["selected_lineage"]["reviewed_lineage_sha256"] = stable_json_sha256(
        incomplete["decisions"][0]["selected_lineage"]["reviewed_lineage"]
    )
    with pytest.raises(InvalidControlledRun, match="reviewed lineage"):
        FG2ScheduledAliasDecisionManifest.from_payload(incomplete)


def test_scheduled_alias_decision_rejects_course_lookup_drift_before_discovery(tmp_path: Path):
    row = {
        "id": STAGING_B,
        "institution_id": INSTITUTION_B,
        "url": URL_B,
        "status": "processed",
        "content_hash": "a" * 64,
    }
    manifest_path = tmp_path / "course-lineage-drift.json"
    initialize_manifest(
        manifest_path,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        institutions=[{
            "institution_id": INSTITUTION_B,
            "profile_sha256": "b" * 64,
            "seed_sha256": "c" * 64,
            "http_requests": 0,
            "unique_urls": 0,
            "result": "preflight_passed",
        }],
    )
    harvester = _make_inventory_harvester(Mock(), scheduled_cohort=True)
    harvester.cohort_manifest_path = manifest_path
    harvester._select_staging_rows_by_url = lambda _url: [row]
    harvester._scheduled_resolved_staging_aliases = {
        URL_B: {"basis": "versioned_owner_decision", "course_id": "70000000-0000-0000-0000-000000000065"}
    }
    harvester._course_for_refresh = lambda _url, **_kwargs: {
        "kind": "refresh_existing",
        "course_id": "70000000-0000-0000-0000-000000000066",
    }

    with pytest.raises(HarvesterRunError, match="scheduled alias course lineage changed"):
        harvester._save_discovered_url(URL_B)

    payload = FG2CohortManifest.load(manifest_path, allow_empty=True).payload
    assert payload["discovery_rows"] == []
    assert payload["entries"] == []


@pytest.mark.parametrize("drift", ["foreign_owner", "fourth_alias", "canonical_url", "ignored_discarded", "selected_pending"])
def test_versioned_alias_decision_rejects_inventory_drift_before_writes(tmp_path: Path, drift: str):
    rows = [
        {
            "id": STAGING_B,
            "institution_id": INSTITUTION_B,
            "url": "https://b.example/programs/holder",
            "status": "processed",
            "content_hash": "a" * 64,
            "effective_url": URL_B,
            "canonical_url": URL_B,
        },
        {
            "id": "40000000-0000-0000-0000-000000000071",
            "institution_id": INSTITUTION_B,
            "url": "https://b.example/programs/legacy-one",
            "status": "processed",
            "content_hash": "b" * 64,
            "effective_url": URL_B,
            "canonical_url": URL_B,
        },
        {
            "id": "40000000-0000-0000-0000-000000000072",
            "institution_id": INSTITUTION_B,
            "url": "https://b.example/programs/legacy-two",
            "status": "processed",
            "content_hash": "c" * 64,
            "effective_url": URL_B,
            "canonical_url": URL_B,
        },
    ]
    rows = [_complete_alias_content_row("staging_raw", row) for row in rows]
    bindings = sorted(
        [scheduled_alias_identity_binding(row) for row in rows],
        key=lambda row: row["staging_id"],
    )
    selected_course = _complete_alias_content_row("courses", {
        "id": "70000000-0000-0000-0000-000000000075",
        "institution_id": INSTITUTION_B,
        "url": URL_B,
        "is_active": False,
        "is_verified": False,
        "last_404_at": None,
    })
    course_inventory = [scheduled_alias_course_binding(selected_course)]
    selected_cleansed = _complete_alias_content_row("cleansed_programs", {
        "id": "50000000-0000-0000-0000-000000000075",
        "staging_id": STAGING_B,
        "institution_id": INSTITUTION_B,
        "url": URL_B,
        "status": "pending",
    })
    selected_enriched = _complete_alias_content_row("enriched_programs", {
        "id": "60000000-0000-0000-0000-000000000075",
        "cleansed_id": selected_cleansed["id"],
        "institution_id": INSTITUTION_B,
        "url": URL_B,
        "status": "synced",
    })
    reviewed_lineage = _reviewed_alias_lineage(
        rows,
        courses_by_staging={STAGING_B: selected_course},
        cleansed_by_staging={STAGING_B: selected_cleansed},
        enriched_by_cleansed={selected_cleansed["id"]: selected_enriched},
    )
    decision = {
        "decision_id": "fixture-owner-bound-decision",
        "institution_id": INSTITUTION_B,
        "identity_url": URL_B,
        "selected_staging_id": STAGING_B,
        "ignored_staging_ids": [row["id"] for row in rows[1:]],
        "inventory": bindings,
        "inventory_sha256": stable_json_sha256(bindings),
        "selected_lineage": {
            "course_id": selected_course["id"],
            "ignored_course_ids": [],
            "course_inventory": course_inventory,
            "course_inventory_sha256": stable_json_sha256(course_inventory),
            "reviewed_lineage": reviewed_lineage,
            "reviewed_lineage_sha256": stable_json_sha256(reviewed_lineage),
        },
        "supersedes_decision_sha256": None,
        "approval_reference": "fixture-only:human-hypothesis",
    }
    decision_manifest = FG2ScheduledAliasDecisionManifest.from_payload({
        "schema_version": 4,
        "decisions": [decision],
    })
    current = json.loads(json.dumps(rows))
    if drift == "foreign_owner":
        current[2]["institution_id"] = INSTITUTION_A
    elif drift == "fourth_alias":
        current.append({
            "id": "40000000-0000-0000-0000-000000000076",
            "institution_id": INSTITUTION_B,
            "url": "https://b.example/programs/fourth",
            "status": "processed",
            "content_hash": "d" * 64,
            "effective_url": URL_B,
            "canonical_url": URL_B,
        })
    elif drift == "ignored_discarded":
        current[2]["status"] = "discarded"
    elif drift == "selected_pending":
        current[0]["status"] = "pending"
    else:
        current[0]["canonical_url"] = "https://b.example/programs/changed-holder"
    database = Mock()
    database.select_pipeline_raise.return_value = current
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)
    harvester._scheduled_alias_decisions = decision_manifest
    manifest_path = tmp_path / f"versioned-alias-{drift}.json"
    initialize_manifest(
        manifest_path,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        institutions=[{
            "institution_id": INSTITUTION_B,
            "profile_sha256": "b" * 64,
            "seed_sha256": "c" * 64,
            "http_requests": 0,
            "unique_urls": 0,
            "result": "preflight_passed",
        }],
    )
    harvester.cohort_manifest_path = manifest_path

    with pytest.raises(HarvesterRunError, match="scheduled staging identity is ambiguous|owner identity drifted|malformed scheduled staging inventory"):
        harvester._select_staging_rows_by_url(URL_B)

    payload = FG2CohortManifest.load(manifest_path, allow_empty=True).payload
    assert payload["entries"] == []
    assert payload["resolved_staging_aliases"] == []
    database.insert.assert_not_called()
    database.patch_exact_one_raise.assert_not_called()


def test_scheduled_cohort_resolves_alias_only_with_unique_complete_downstream_lineage(tmp_path: Path):
    ignored_id = "40000000-0000-0000-0000-000000000004"
    persisted_alias = f"{URL_B}?utm_source=historical"
    selected = {
        "id": STAGING_B,
        "institution_id": INSTITUTION_B,
        "url": persisted_alias,
        "status": "processed",
        "content_hash": "a" * 64,
        "effective_url": URL_B,
        "canonical_url": URL_B,
    }
    ignored = {
        "id": ignored_id,
        "institution_id": INSTITUTION_B,
        "url": URL_B,
        "status": "processed",
        "content_hash": "b" * 64,
        "effective_url": URL_B,
        "canonical_url": URL_B,
    }
    cleansed = {
        "id": "40000000-0000-0000-0000-000000000014",
        "staging_id": STAGING_B,
        "institution_id": INSTITUTION_B,
        "url": f"{URL_B}/",
        "status": "enriched",
    }
    enriched = {
        "id": "40000000-0000-0000-0000-000000000024",
        "cleansed_id": cleansed["id"],
        "institution_id": INSTITUTION_B,
        "url": URL_B,
        "status": "synced",
    }
    course = {
        "id": "40000000-0000-0000-0000-000000000034",
        "institution_id": INSTITUTION_B,
        "url": f"{URL_B}/",
        "is_active": True,
        "is_verified": False,
    }
    database = Mock()

    def select_pipeline(table, filters="", **_kwargs):
        if table == "staging_raw":
            return [selected, ignored]
        if table == "cleansed_programs":
            return [cleansed] if STAGING_B in filters else []
        if table == "enriched_programs":
            return [enriched] if cleansed["id"] in filters else []
        raise AssertionError(f"unexpected pipeline read: {table}")

    database.select_pipeline_raise.side_effect = select_pipeline
    database.select_service_raise.return_value = [course]
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)
    manifest_path = tmp_path / "resolved-alias.json"
    initialize_manifest(
        manifest_path,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        institutions=[{
            "institution_id": INSTITUTION_B,
            "profile_sha256": "b" * 64,
            "seed_sha256": "c" * 64,
            "http_requests": 0,
            "unique_urls": 0,
            "result": "preflight_passed",
        }],
    )
    harvester.cohort_manifest_path = manifest_path

    result = harvester._queue_discovered_candidate(URL_B)
    harvester._verify_resolved_staging_identity(
        result,
        {
            "url": URL_B,
            "effective_url": URL_B,
            "canonical_url": URL_B,
        },
    )

    manifest = FG2CohortManifest.load(manifest_path, allow_empty=True)
    assert result["status"] == "discovered"
    assert result["id"] == STAGING_B
    assert harvester._staging_rows_by_url[URL_B]["url"] == persisted_alias
    assert manifest.payload["entries"] == []
    assert manifest.payload["blocked_staging_rows"] == []
    assert manifest.payload["discovery_rows"] == [{
        "institution_id": INSTITUTION_B,
        "staging_id": STAGING_B,
        "url_sha256": harvester_module.url_sha256(persisted_alias),
        "initial_status": "processed",
        "kind": "refresh_existing",
        "course_id": course["id"],
        "content_sha256": selected["content_hash"],
    }]
    assert manifest.payload["resolved_staging_aliases"] == [{
        "institution_id": INSTITUTION_B,
        "url_sha256": harvester_module.url_sha256(URL_B),
        "selected_staging_id": STAGING_B,
        "ignored_staging_ids": [ignored_id],
        "basis": "unique_complete_downstream_lineage",
        "cleansed_id": cleansed["id"],
        "enriched_id": enriched["id"],
        "course_id": course["id"],
    }]
    database.insert.assert_not_called()
    database.patch_exact_one_raise.assert_not_called()


@pytest.mark.parametrize("identity_field", ["url", "effective_url", "canonical_url"])
def test_scheduled_resolved_identity_equal_url_still_rejects_third_row_before_write(
    identity_field,
):
    institution_id = INSTITUTION_B
    rows = [
        {
            "id": STAGING_B,
            "institution_id": institution_id,
            "url": URL_B,
            "status": "discovered",
            "content_hash": "a" * 64,
        },
        {
            "id": "40000000-0000-0000-0000-000000000071",
            "institution_id": institution_id,
            "url": "https://b.example/programs/alias-two",
            "status": "processed",
            "content_hash": "b" * 64,
        },
        {
            "id": "40000000-0000-0000-0000-000000000072",
            "institution_id": institution_id,
            "url": "https://b.example/programs/alias-three",
            "status": "processed",
            "content_hash": "c" * 64,
        },
    ]
    rows[1][identity_field] = URL_B
    rows[2][identity_field] = URL_B
    database = FakeDB()
    database.staging_rows = rows
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)

    with pytest.raises(HarvesterRunError, match="resolved staging identity is ambiguous"):
        harvester._verify_resolved_staging_identity(
            rows[0],
            {
                "url": URL_B,
                "effective_url": URL_B,
                "canonical_url": URL_B,
            },
        )

    assert database.writes == []
    assert database.staging_rows == rows


def test_scheduled_resolved_identity_equal_url_rejects_foreign_owner_before_write():
    current = {
        "id": STAGING_B,
        "institution_id": INSTITUTION_B,
        "url": URL_B,
        "status": "discovered",
        "content_hash": "a" * 64,
    }
    foreign = {
        "id": "40000000-0000-0000-0000-000000000073",
        "institution_id": INSTITUTION_A,
        "url": "https://a.example/programs/foreign",
        "effective_url": URL_B,
        "status": "discarded",
        "content_hash": "b" * 64,
    }
    database = FakeDB()
    database.staging_rows = [current, foreign]
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)

    with pytest.raises(HarvesterRunError, match="resolved staging identity has a foreign owner"):
        harvester._verify_resolved_staging_identity(
            current,
            {
                "url": URL_B,
                "effective_url": URL_B,
                "canonical_url": URL_B,
            },
        )

    assert database.writes == []
    assert database.staging_rows == [current, foreign]


def test_scheduled_resolved_identity_equal_url_accepts_single_current_row():
    current = {
        "id": STAGING_B,
        "institution_id": INSTITUTION_B,
        "url": URL_B,
        "status": "discovered",
        "content_hash": "a" * 64,
    }
    database = FakeDB()
    database.staging_rows = [current]
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)

    harvester._verify_resolved_staging_identity(
        current,
        {"url": URL_B, "effective_url": URL_B, "canonical_url": URL_B},
    )

    assert database.writes == []


def test_scheduled_cohort_keeps_partial_alias_lineage_blocked_without_writes(tmp_path: Path):
    first = {
        "id": STAGING_B,
        "institution_id": INSTITUTION_B,
        "url": URL_B,
        "status": "processed",
        "content_hash": "a" * 64,
        "effective_url": URL_B,
        "canonical_url": URL_B,
    }
    second = {
        **first,
        "id": "40000000-0000-0000-0000-000000000044",
        "url": f"{URL_B}/",
    }
    partial_cleanse = {
        "id": "40000000-0000-0000-0000-000000000045",
        "staging_id": STAGING_B,
        "institution_id": INSTITUTION_B,
        "url": URL_B,
        "status": "pending",
    }
    database = Mock()

    def select_pipeline(table, filters="", **_kwargs):
        if table == "staging_raw":
            return [first, second]
        if table == "cleansed_programs":
            return [partial_cleanse] if STAGING_B in filters else []
        raise AssertionError(f"lineage must stop before {table}")

    database.select_pipeline_raise.side_effect = select_pipeline
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)
    manifest_path = tmp_path / "partial-alias.json"
    initialize_manifest(
        manifest_path,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        institutions=[{
            "institution_id": INSTITUTION_B,
            "profile_sha256": "b" * 64,
            "seed_sha256": "c" * 64,
            "http_requests": 0,
            "unique_urls": 0,
            "result": "preflight_passed",
        }],
    )
    harvester.cohort_manifest_path = manifest_path

    result = harvester._queue_discovered_candidate(URL_B)
    manifest = FG2CohortManifest.load(manifest_path, allow_empty=True)

    assert result["status"] == "identity_blocked"
    assert manifest.payload["entries"] == []
    assert manifest.payload["discovery_rows"] == []
    assert manifest.payload["resolved_staging_aliases"] == []
    assert {row["staging_id"] for row in manifest.payload["blocked_staging_rows"]} == {
        STAGING_B,
        second["id"],
    }
    assert database.select_service_raise.call_count == 0
    database.insert.assert_not_called()
    database.patch_exact_one_raise.assert_not_called()


def test_scheduled_cohort_stops_after_blocked_sitemap_without_queueing_partial_links(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    harvester = object.__new__(UniversalHarvester)
    harvester.institution = {"website_url": "https://b.example"}
    harvester.profile = {"discovery_mode": "sitemap_bfs"}
    harvester.controlled = True
    harvester.scheduled_cohort = True
    harvester.approved_lot = None
    harvester.db = Mock()
    harvester.db.select_all_pipeline.return_value = []
    harvester.controlled_seed_urls = [
        "https://b.example/sitemap-one.xml",
        "https://b.example/sitemap-two.xml",
    ]
    harvester.sitemap_budget_reached = False
    harvester.controlled_stop_reason = None
    harvester.course_urls = set()
    harvester._controlled_examined_urls = set()
    harvester.visited_urls = set()
    harvester._load_existing_urls = AsyncMock(return_value=set())
    harvester.check_time_guard = Mock(return_value=False)
    harvester._can_discover_more = Mock(return_value=True)
    harvester._is_valid_crawl_url = Mock(return_value=True)
    harvester._mark_controlled_url_examined = Mock(return_value=True)
    harvester._queue_discovered_candidate = Mock(return_value={"status": "discovered"})
    harvester._merge_resumable_urls = lambda urls: list(urls)
    harvester._limit_urls = lambda urls: list(urls)
    fetches: list[str] = []

    async def blocked_sitemap(_session, url):
        fetches.append(url)
        harvester.controlled_stop_reason = "SourceBlocked"
        return ["https://b.example/partial-course"]

    harvester._fetch_sitemap = AsyncMock(side_effect=blocked_sitemap)

    class OfflineSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

    monkeypatch.setattr(harvester_module, "AsyncSession", OfflineSession)

    result = asyncio.run(harvester.discover_courses())

    assert result == []
    assert fetches == ["https://b.example/sitemap-one.xml"]
    harvester._queue_discovered_candidate.assert_not_called()
    harvester._mark_controlled_url_examined.assert_not_called()


@pytest.mark.parametrize(
    ("published_urls", "expected_transport_url"),
    [
        (
            ["https://b.example/programs/course/", "https://b.example/programs/course"],
            "https://b.example/programs/course/",
        ),
        (
            ["https://b.example/programs/course", "https://b.example/programs/course/"],
            "https://b.example/programs/course",
        ),
    ],
)
def test_scheduled_sitemap_preserves_publisher_transport_url_and_dedupes_by_identity(
    monkeypatch: pytest.MonkeyPatch,
    published_urls: list[str],
    expected_transport_url: str,
) -> None:
    identity_url = harvester_module.normalize_url(expected_transport_url)
    harvester = object.__new__(UniversalHarvester)
    harvester.institution = {"id": INSTITUTION_B, "website_url": "https://b.example"}
    harvester.profile = {"discovery_mode": "sitemap_bfs"}
    harvester.controlled = True
    harvester.scheduled_cohort = True
    harvester.approved_lot = None
    harvester.db = Mock()
    harvester.controlled_seed_urls = ["https://b.example/sitemap.xml"]
    harvester.sitemap_budget_reached = False
    harvester.controlled_stop_reason = None
    harvester.controlled_stop_reason_code = None
    harvester._controlled_manifest = object()
    harvester._preflight_sitemap_continuation_schema = Mock()
    harvester._discovery_fetch_successes = 0
    harvester._discovery_fetch_attempts = 0
    harvester.course_urls = set()
    harvester._controlled_examined_urls = set()
    harvester.visited_urls = set()
    harvester._load_existing_urls = AsyncMock(return_value=set())
    harvester.check_time_guard = Mock(return_value=False)
    harvester._can_discover_more = Mock(return_value=True)
    harvester._is_valid_crawl_url = Mock(return_value=True)
    examined: list[str] = []
    harvester._mark_controlled_url_examined = lambda value: examined.append(value) or True
    queued: list[str] = []
    harvester._queue_discovered_candidate = lambda value: queued.append(value) or {
        "status": "discovered"
    }
    harvester._limit_urls = lambda urls: list(urls)
    harvester._merge_resumable_urls = lambda _urls: pytest.fail(
        "scheduled sitemap transport URLs must not be normalized during return"
    )
    prepared: list[list[str]] = []

    def prepare_window(urls: list[str]) -> list[str]:
        prepared.append(list(urls))
        harvester._sitemap_window_plan = {url_sha256(url): url for url in urls}
        return list(urls)

    harvester._prepare_sitemap_window = prepare_window

    async def fetch_sitemap(_session, _url):
        harvester._discovery_fetch_successes += 1
        return list(published_urls)

    harvester._fetch_sitemap = AsyncMock(side_effect=fetch_sitemap)

    class OfflineSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

    monkeypatch.setattr(harvester_module, "AsyncSession", OfflineSession)
    monkeypatch.setattr(harvester, "_gate_enabled", lambda _gate: True, raising=False)

    result = asyncio.run(harvester.discover_courses())

    assert prepared == [[expected_transport_url]]
    assert result == [expected_transport_url]
    assert queued == [identity_url]
    assert examined == [identity_url]
    assert harvester.course_urls == {identity_url}
    assert harvester._sitemap_transport_by_identity == {identity_url: expected_transport_url}
    assert harvester._sitemap_transport_observations == tuple(published_urls)


def test_scheduled_sitemap_window_binds_exact_transport_spelling_across_restart(tmp_path) -> None:
    from types import SimpleNamespace

    published_url = "https://b.example/programs/course/"
    identity_url = harvester_module.normalize_url(published_url)
    seeds = ["https://b.example/sitemap.xml"]
    profile_sha = "a" * 64
    state_holder = {"state": None}

    class WindowDB:
        def select_service_raise(self, _table, **_kwargs):
            state = state_holder["state"]
            return [] if state is None else [{"id": INSTITUTION_B, "state": state}]

    db = WindowDB()
    manifest_path = tmp_path / "cohort.json"
    initialize_manifest(
        manifest_path,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        institutions=[{
            "institution_id": INSTITUTION_B,
            "profile_sha256": profile_sha,
            "seed_sha256": stable_json_sha256(seeds),
            "http_requests": 1,
            "unique_urls": 1,
            "result": "preflight_passed",
        }],
    )

    def make_harvester(observations):
        harvester = object.__new__(UniversalHarvester)
        harvester.controlled = True
        harvester.scheduled_cohort = True
        harvester.discovery_mode = "sitemap_bfs"
        harvester.controlled_seed_urls = list(seeds)
        harvester._controlled_manifest = SimpleNamespace(
            payload={"run_id": "123456789", "source_sha": SOURCE_SHA}
        )
        harvester.institution = {
            "id": INSTITUTION_B,
            "website_url": "https://b.example",
            "_controlled_profile_sha256": profile_sha,
        }
        harvester.cohort_manifest_path = manifest_path
        harvester.db = db
        harvester._sitemap_transport_observations = tuple(observations)

        def patch_window(current, replacement):
            assert state_holder["state"] == current
            state_holder["state"] = replacement

        harvester._patch_sitemap_window = patch_window
        return harvester

    first = make_harvester([published_url, identity_url])
    assert first._prepare_sitemap_window([published_url]) == [published_url]
    first._save_sitemap_window(deferred=True)
    persisted = {
        **state_holder["state"],
        "completed": {
            url_sha256(published_url): {
                "staging_id": STAGING_B,
                "course_id": None,
                "identity_sha256": "b" * 64,
            }
        },
    }
    state_holder["state"] = persisted
    assert persisted["binding"] == first._sitemap_window_binding
    assert persisted["claimed_until"] is None

    restarted = make_harvester([published_url, identity_url])
    restarted._sitemap_progress_proof = lambda *_args, **_kwargs: "b" * 64
    assert restarted._prepare_sitemap_window([published_url]) == []
    assert restarted._sitemap_window_binding == persisted["binding"]

    # A later sitemap spelling is a source drift even when it maps to the same
    # normalized staging identity. It must stop before replacing the checkpoint.
    changed_source = make_harvester([identity_url])
    with pytest.raises(HarvesterRunError, match="scheduled sitemap window plan drifted"):
        changed_source._prepare_sitemap_window([identity_url])
    assert state_holder["state"]["binding"] == persisted["binding"]


def test_sitemap_detail_request_keeps_exact_transport_spelling_without_404_fallback() -> None:
    from types import SimpleNamespace

    slash_url = "https://synthetic.example/program/x/"
    no_slash_url = "https://synthetic.example/program/x"
    requests: list[str] = []
    harvester = object.__new__(UniversalHarvester)
    harvester.circuit_open = False
    harvester.controlled = True
    harvester.approved_lot = None
    harvester.institution = {"id": INSTITUTION_B}
    harvester.profile = {"discovery_mode": "sitemap_bfs"}
    harvester.field_defaults = {}
    harvester._discovered_rows_by_url = {}
    harvester._is_valid_crawl_url = lambda _url: True
    harvester._extract_canonical = lambda _html: None
    harvester._extract_sections = lambda _html: {}
    harvester._check_if_changed = AsyncMock(return_value=(True, None))

    async def exact_request(_session, url):
        requests.append(url)
        return SimpleNamespace(
            status_code=200 if url == slash_url else 404,
            url=url,
            headers={"content-type": "text/html"},
            text="<html><title>Synthetic program</title></html>" if url == slash_url else "not found",
        )

    harvester._safe_request = exact_request

    item = asyncio.run(harvester._scrape_http(None, slash_url))
    assert item["url"] == slash_url
    with pytest.raises(HarvesterRunError, match="invalid HTTP status 404"):
        asyncio.run(harvester._scrape_http(None, no_slash_url))
    assert requests == [slash_url, no_slash_url]


def test_scheduled_orchestrator_continues_only_with_frozen_eligible_cohort_after_blocked_child(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    database = FakeDB()
    database.profiles[0]["discovery_mode"] = "sitemap_bfs"
    database.profiles[0]["seed_urls"] = []
    institution_c = {
        "id": "00000000-0000-0000-0000-000000000003",
        "name": "C",
        "slug": "c",
        "website_url": "https://c.example",
        "last_harvest_at": None,
    }
    database.institutions.append(institution_c)
    database.profiles.append(
        {
            "institution_id": institution_c["id"],
            "discovery_enabled": False,
            "pipeline_enabled": True,
            "production_enabled": True,
            "circuit_open": False,
            "site_type": "traditional_ssr",
            "discovery_mode": "hardcoded_urls",
            "seed_urls": ["https://c.example/course"],
        }
    )
    started: list[str] = []
    cohort_path = tmp_path / "scheduled-cohort.json"

    def run_child(script, args=None, **_kwargs):
        assert script.endswith("universal_harvester.py")
        child = json.loads(args[0])
        started.append(child["id"])
        # SourceBlocked is recorded by the child as a completed blocked outcome
        # (exit 0); the parent may continue only through the frozen cohort.
        update_manifest_institution(
            cohort_path,
            institution_id=child["id"],
            http_requests=1 if child["id"] == INSTITUTION_A else 2,
            unique_urls=1 if child["id"] == INSTITUTION_A else 2,
            result="blocked" if child["id"] == INSTITUTION_A else "complete",
        )
        return True

    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setenv("GITHUB_RUN_ID", "123456789")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")
    monkeypatch.setenv("GITHUB_SHA", SOURCE_SHA)
    monkeypatch.setattr(orchestrator, "_get_db", lambda: database)
    monkeypatch.setattr(orchestrator, "run_script", run_child)

    result = orchestrator.main(
        [
            "--scheduled-cohort",
            "--skip-cleansing",
            "--limit",
            "10",
            "--max-urls",
            "10",
            "--cohort-manifest",
            str(cohort_path),
        ]
    )

    assert result == 0
    assert started == [INSTITUTION_A, INSTITUTION_B]
    manifest = FG2CohortManifest.load(
        cohort_path,
        expected_run_id="123456789",
        expected_run_attempt=1,
        expected_source_sha=SOURCE_SHA,
        allow_empty=True,
    )
    assert manifest.institution_ids == (INSTITUTION_A, INSTITUTION_B)
    assert [item["result"] for item in manifest.payload["institutions"]] == ["blocked", "complete"]


def test_scheduled_cohort_freezes_main_rotation_selection_without_source_or_database_writes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    database = FakeDB()
    database.profiles[1]["discovery_mode"] = "sitemap_bfs"
    database.profiles[1]["seed_urls"] = ["https://b.example/catalog/program-one"]
    cohort_path = tmp_path / "scheduled-cohort.json"
    started: list[tuple[str, list[str]]] = []
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setenv("GITHUB_RUN_ID", "123456789")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")
    monkeypatch.setenv("GITHUB_SHA", SOURCE_SHA)
    monkeypatch.setattr(orchestrator, "_get_db", lambda: database)
    monkeypatch.setattr(
        orchestrator,
        "run_script",
        lambda script, args=None, **_kwargs: started.append((script, list(args or []))) or True,
    )

    result = orchestrator.main(
        [
            "--scheduled-cohort",
            "--skip-cleansing",
            "--limit",
            "10",
            "--max-urls",
            "10",
            "--cohort-manifest",
            str(cohort_path),
        ]
    )

    assert result == 0
    assert len(started) == 1
    script, args = started[0]
    assert script.endswith("universal_harvester.py")
    assert "--scheduled-cohort" in args
    assert "--controlled" not in args
    assert "--cohort-manifest" in args
    assert "--approved-lot-manifest" not in args
    child_institution = json.loads(args[0])
    assert child_institution["id"] == INSTITUTION_B
    assert child_institution["_controlled_seed_urls"] == ["https://b.example/sitemap.xml"]
    manifest = FG2CohortManifest.load(
        cohort_path,
        expected_run_id="123456789",
        expected_run_attempt=1,
        expected_source_sha=SOURCE_SHA,
        allow_empty=True,
    )
    assert manifest.institution_ids == (INSTITUTION_B,)
    assert manifest.staging_ids == ()
    assert database.writes == []


def test_scheduled_noop_records_rotation_attempt_without_refresh(monkeypatch: pytest.MonkeyPatch) -> None:
    database = Mock()
    completed_at = datetime(2026, 11, 11, 12, tzinfo=timezone.utc)
    started_at = completed_at.timestamp() - 17.8

    harvester_module._record_scheduled_attempt(
        database,
        {"id": INSTITUTION_B},
        started_at=started_at,
        completed_at=completed_at,
    )

    database.patch_exact_one_raise.assert_called_once_with(
        "institutions",
        filters=f"id=eq.{INSTITUTION_B}",
        data={
            "last_harvest_at": completed_at.isoformat(),
            "last_harvest_duration_sec": 17,
        },
        expected_id=INSTITUTION_B,
    )


@pytest.mark.parametrize(
    ("stop_reason", "has_protected_blocker", "expected_result"),
    [
        (None, False, "no_op"),
        (None, True, "blocked"),
        ("SourceBlocked", False, "blocked"),
        ("OriginDeferred", False, "deferred"),
    ],
)
def test_scheduled_harvester_noop_or_controlled_stop_updates_rotation_and_manifest_without_lot(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys,
    stop_reason: str | None,
    has_protected_blocker: bool,
    expected_result: str,
) -> None:
    institution = {"id": INSTITUTION_B, "name": "B"}
    cohort_path = tmp_path / "scheduled-cohort.json"
    initialize_manifest(
        cohort_path,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        institutions=[
            {
                "institution_id": INSTITUTION_B,
                "profile_sha256": "b" * 64,
                "seed_sha256": "c" * 64,
                "http_requests": 0,
                "unique_urls": 0,
                "result": "preflight_passed",
            }
        ],
    )
    if has_protected_blocker:
        append_manifest_blocker(
            cohort_path,
            {
                "institution_id": INSTITUTION_B,
                "staging_id": STAGING_B,
                "url_sha256": url_sha256(URL_B),
                "content_sha256": "d" * 64,
                "status": "processing",
                "reason": "historical_staging_state_protected",
            },
        )
    database = Mock()

    class EmptyScheduleHarvester:
        def __init__(self, *_args, **kwargs) -> None:
            assert kwargs["controlled"] is True
            assert kwargs["scheduled_cohort"] is True
            assert kwargs["require_approved_lot"] is False
            assert kwargs["approved_lot_manifest"] is None
            self.cohort_manifest_path = kwargs["cohort_manifest"]
            self._recorded_blocker_ids = {STAGING_B} if has_protected_blocker else set()
            self.profile = {
                "profile_status": "active",
                "site_type": "traditional_ssr",
                "discovery_mode": "hardcoded_urls",
            }
            self.db = database
            self.site_type = "traditional_ssr"
            self.discovery_mode = "hardcoded_urls"
            self.requires_stealth = False
            self.warmup_url = None
            self.requires_cf_bypass = False
            self.circuit_open = False
            self.controlled_stop_reason = stop_reason
            self.controlled_stop_reason_code = (
                "source_blocked_429" if stop_reason == "SourceBlocked"
                else "retry_after_exceeds_limit" if stop_reason == "OriginDeferred"
                else None
            )
            self.controlled_stop_phase = "source_discovery" if stop_reason else None
            self._discovery_fetch_attempts = 1
            self._discovery_fetch_successes = 1
            self.request_budget = SimpleNamespace(
                snapshot=lambda: {"http_requests": 1, "unique_urls": 1}
            )

        @staticmethod
        def _gate_enabled(_name: str) -> bool:
            return True

        @staticmethod
        async def discover_courses():
            return []

    class EmptyAsyncSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

    monkeypatch.setattr(harvester_module, "UniversalHarvester", EmptyScheduleHarvester)
    monkeypatch.setattr(harvester_module, "AsyncSession", EmptyAsyncSession)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setenv("GITHUB_RUN_ID", "123456789")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")
    monkeypatch.setenv("GITHUB_SHA", SOURCE_SHA)

    result = asyncio.run(
        harvester_module.main(
            [
                json.dumps(institution),
                "--scheduled-cohort",
                "--max-urls",
                "10",
                "--cohort-manifest",
                str(cohort_path),
            ]
        )
    )

    assert result == 0
    database.patch_exact_one_raise.assert_called_once()
    call_args, call_kwargs = database.patch_exact_one_raise.call_args
    assert call_args[0] == "institutions"
    assert call_kwargs["expected_id"] == INSTITUTION_B
    assert call_kwargs["data"]["last_harvest_duration_sec"] >= 0
    assert call_kwargs["data"]["last_harvest_at"]
    manifest = FG2CohortManifest.load(
        cohort_path,
        expected_run_id="123456789",
        expected_run_attempt=1,
        expected_source_sha=SOURCE_SHA,
        allow_empty=True,
    )
    assert manifest.payload["institutions"][0]["result"] == expected_result
    assert manifest.payload["entries"] == []
    if expected_result == "no_op":
        assert manifest.payload["institutions"][0]["result_reason"] == "successful_fetch_no_new_course_rows"
        assert manifest.payload["institutions"][0]["http_requests"] == 1
    elif has_protected_blocker:
        assert manifest.payload["institutions"][0]["result_reason"] == "protected_staging_rows_only"
        assert manifest.payload["institutions"][0].get("stop") is None
        assert manifest.payload["blocked_staging_rows"][0]["status"] == "processing"
    if expected_result in {"blocked", "deferred"} and not has_protected_blocker:
        assert manifest.payload["institutions"][0]["stop"] == {
            "phase": "source_discovery",
            "reason_code": "source_blocked_429" if expected_result == "blocked" else "retry_after_exceeds_limit",
        }
        diagnostic_line = next(
            line for line in capsys.readouterr().err.splitlines()
            if line.startswith("[FG2_DIAGNOSTIC] ")
        )
        event = json.loads(diagnostic_line.removeprefix("[FG2_DIAGNOSTIC] "))
        assert event["outcome"] == expected_result
        assert event["reason_code"] == manifest.payload["institutions"][0]["stop"]["reason_code"]
        assert event["http_requests"] == 1
        assert event["unique_urls"] == 1
        assert event["run_id"] == "123456789"
        assert event["source_sha"] == SOURCE_SHA


@pytest.mark.parametrize(
    ("result", "http_requests", "unique_urls", "result_reason"),
    [
        ("no_op", 1, 0, "successful_fetch_no_new_course_rows"),
        ("complete", 1, 0, None),
    ],
)
def test_cohort_manifest_rejects_successful_outcomes_without_url_progress(
    tmp_path: Path,
    result: str,
    http_requests: int,
    unique_urls: int,
    result_reason: str | None,
) -> None:
    cohort_path = tmp_path / "successful-source-without-url.json"
    initialize_manifest(
        cohort_path,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        institutions=[{
            "institution_id": INSTITUTION_B,
            "profile_sha256": "b" * 64,
            "seed_sha256": "c" * 64,
            "http_requests": 0,
            "unique_urls": 0,
            "result": "preflight_passed",
        }],
    )
    payload = json.loads(cohort_path.read_text(encoding="utf-8"))
    source = payload["institutions"][0]
    source.update({
        "result": result,
        "http_requests": http_requests,
        "unique_urls": unique_urls,
    })
    if result_reason is not None:
        source["result_reason"] = result_reason

    with pytest.raises(InvalidControlledRun, match="successful source outcome requires HTTP and URL progress"):
        FG2CohortManifest.from_payload(payload, allow_empty=True)


def test_update_manifest_rejects_noop_without_url_progress(tmp_path: Path) -> None:
    cohort_path = tmp_path / "update-noop-without-url.json"
    initialize_manifest(
        cohort_path,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        institutions=[{
            "institution_id": INSTITUTION_B,
            "profile_sha256": "b" * 64,
            "seed_sha256": "c" * 64,
            "http_requests": 0,
            "unique_urls": 0,
            "result": "preflight_passed",
        }],
    )

    with pytest.raises(InvalidControlledRun, match="successful source outcome requires HTTP and URL progress"):
        update_manifest_institution(
            cohort_path,
            institution_id=INSTITUTION_B,
            http_requests=1,
            unique_urls=0,
            result="no_op",
            result_reason="successful_fetch_no_new_course_rows",
        )


def test_scheduled_partial_harvest_preserves_successes_for_downstream_workers(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    institution = {"id": INSTITUTION_B, "name": "B"}
    successful_url = URL_B
    failed_url = f"{URL_B}/later-404"
    cohort_path = tmp_path / "scheduled-partial-cohort.json"
    initialize_manifest(
        cohort_path,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        institutions=[
            {
                "institution_id": INSTITUTION_B,
                "profile_sha256": "b" * 64,
                "seed_sha256": "c" * 64,
                "http_requests": 0,
                "unique_urls": 0,
                "result": "preflight_passed",
            }
        ],
    )
    database = Mock()

    class PartialScheduleHarvester:
        def __init__(self, *_args, **kwargs) -> None:
            self.db = database
            self.cohort_manifest_path = kwargs["cohort_manifest"]
            self.profile = {
                "profile_status": "active",
                "site_type": "traditional_ssr",
                "discovery_mode": "hardcoded_urls",
            }
            self.site_type = "traditional_ssr"
            self.discovery_mode = "hardcoded_urls"
            self.requires_stealth = False
            self.warmup_url = None
            self.requires_cf_bypass = False
            self.circuit_open = False
            self.controlled_stop_reason = None
            self._discovery_fetch_attempts = 2
            self._discovery_fetch_successes = 2
            self.request_budget = SimpleNamespace(
                snapshot=lambda: {"http_requests": 2, "unique_urls": 2}
            )

        @staticmethod
        def _gate_enabled(_name: str) -> bool:
            return True

        @staticmethod
        async def discover_courses():
            return [successful_url, failed_url]

        async def _scrape_http(self, _session, url):
            if url == failed_url:
                raise harvester_module.HarvesterPartialError("synthetic 404")
            return {"url": url, "content_hash": "d" * 64, "raw_html": "synthetic"}

        def _save_to_staging(self, item):
            append_manifest_discovery_row(
                self.cohort_manifest_path,
                {
                    "institution_id": INSTITUTION_B,
                    "staging_id": STAGING_B,
                    "url_sha256": url_sha256(item["url"]),
                    "initial_status": "discovered",
                    "kind": "new_discovery",
                    "course_id": None,
                },
            )
            append_manifest_entry(
                self.cohort_manifest_path,
                {
                    "institution_id": INSTITUTION_B,
                    "staging_id": STAGING_B,
                    "url_sha256": url_sha256(item["url"]),
                    "content_sha256": item["content_hash"],
                    "kind": "new_discovery",
                    "course_id": None,
                },
            )
            return {"id": STAGING_B, "url": item["url"], "status": "pending"}

    class SyntheticAsyncSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

    monkeypatch.setattr(harvester_module, "UniversalHarvester", PartialScheduleHarvester)
    monkeypatch.setattr(harvester_module, "AsyncSession", SyntheticAsyncSession)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setenv("GITHUB_RUN_ID", "123456789")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")
    monkeypatch.setenv("GITHUB_SHA", SOURCE_SHA)

    result = asyncio.run(
        harvester_module.main(
            [
                json.dumps(institution),
                "--scheduled-cohort",
                "--max-urls",
                "10",
                "--cohort-manifest",
                str(cohort_path),
            ]
        )
    )

    manifest = FG2CohortManifest.load(
        cohort_path,
        expected_run_id="123456789",
        expected_run_attempt=1,
        expected_source_sha=SOURCE_SHA,
    )
    assert result == 0
    assert manifest.payload["institutions"][0]["result"] == "partial"
    assert [entry["url_sha256"] for entry in manifest.payload["entries"]] == [
        url_sha256(successful_url)
    ]
    database.patch_exact_one_raise.assert_called_once()


def test_scheduled_cohort_rejects_non_main_before_database_or_worker(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/desarrollo")
    monkeypatch.setenv("GITHUB_RUN_ID", "123456789")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")
    monkeypatch.setenv("GITHUB_SHA", SOURCE_SHA)
    monkeypatch.setattr(
        orchestrator,
        "_get_db",
        lambda: pytest.fail("non-main schedule must stop before database selection"),
    )
    monkeypatch.setattr(
        orchestrator,
        "run_script",
        lambda *_args, **_kwargs: pytest.fail("non-main schedule must not launch the harvester"),
    )

    result = orchestrator.main(
        [
            "--scheduled-cohort",
            "--skip-cleansing",
            "--limit",
            "10",
            "--max-urls",
            "10",
            "--cohort-manifest",
            str(tmp_path / "scheduled-cohort.json"),
        ]
    )

    assert result == 1


def test_approved_lot_rejects_a_newly_eligible_institution_ahead_of_its_rotation_slot() -> None:
    database = FakeDB()
    payload, raw, digest = approved_lot(database)
    approved = FG2ApprovedLotManifest.from_bytes(
        raw,
        payload,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
    )
    database.profiles[0]["seed_urls"] = ["https://a.example/programs/"]

    with patch.object(orchestrator, "_get_db", return_value=database):
        with pytest.raises(orchestrator.InvalidControlledRun, match="eligible rotation prefix"):
            orchestrator.get_institutions(
                limit=10,
                controlled=True,
                approved_lot=approved,
                now=datetime(2026, 11, 9, tzinfo=timezone.utc),
            )

    assert database.writes == []


def test_reviewed_exact_lot_selects_only_approved_institution_when_rotation_prefix_differs() -> None:
    database = FakeDB()
    database.profiles[0]["seed_urls"] = ["https://a.example/programs/"]
    approved = approved_lot(database, selection_mode="reviewed_exact")
    payload, raw, digest = approved
    manifest = FG2ApprovedLotManifest.from_bytes(
        raw,
        payload,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
        expected_selection_mode="reviewed_exact",
    )

    with patch.object(orchestrator, "_get_db", return_value=database):
        selected = orchestrator.get_institutions(
            limit=10,
            controlled=True,
            approved_lot=manifest,
            approved_lot_selection="reviewed_exact",
            now=datetime(2026, 11, 9, tzinfo=timezone.utc),
        )

    assert [row["id"] for row in selected] == [INSTITUTION_B]
    assert selected[0]["_controlled_seed_urls"] == ["https://b.example/programs"]
    assert database.writes == []


def test_reviewed_exact_dispatch_skips_global_onboarding_and_preserves_manifest_mode(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    database = FakeDB()
    database.profiles[0]["seed_urls"] = ["https://a.example/programs/"]
    approved = approved_lot(database, selection_mode="reviewed_exact")
    started: list[list[str]] = []

    def capture_child(_script, args, **_kwargs):
        started.append(list(args))
        cohort_path = Path(args[args.index("--cohort-manifest") + 1])
        update_manifest_institution(
            cohort_path,
            institution_id=INSTITUTION_B,
            http_requests=1,
            unique_urls=1,
            result="complete",
        )
        append_manifest_discovery_row(
            cohort_path,
            {
                "institution_id": INSTITUTION_B,
                "staging_id": STAGING_B,
                "url_sha256": url_sha256(URL_B),
                "initial_status": "discovered",
                "kind": "refresh_existing",
                "course_id": COURSE_B,
            },
        )
        append_manifest_entry(
            cohort_path,
            {
                "institution_id": INSTITUTION_B,
                "staging_id": STAGING_B,
                "course_id": COURSE_B,
                "url_sha256": url_sha256(URL_B),
                "content_sha256": "e" * 64,
                "kind": "refresh_existing",
            },
        )
        return True

    monkeypatch.setenv("FG2_PROFILE_DIAGNOSTICS_ENABLED", "true")
    with patch.object(orchestrator, "run_profile_onboarding", side_effect=AssertionError("onboarding must not run")):
        with caplog.at_level(logging.INFO, logger=orchestrator.logger.name):
            result, payload, _raw, _digest, _approved_path, cohort_path = run_approved_dispatch(
                database,
                tmp_path,
                source_runner=capture_child,
                approved=approved,
            )

    assert result == 0
    cohort = FG2CohortManifest.load(
        cohort_path,
        expected_run_id="123456789",
        expected_source_sha=SOURCE_SHA,
        expected_approved_lot_reference=payload["reference"],
        expected_approved_lot_sha256=hashlib.sha256(_raw).hexdigest(),
        expected_approved_lot_selection="reviewed_exact",
        allow_empty=True,
    )
    assert cohort.payload["approved_lot_selection"] == "reviewed_exact"
    assert len(started) == 1
    assert started[0][started[0].index("--approved-lot-selection") + 1] == "reviewed_exact"
    assert (
        "FG2_SELECTION mode=reviewed_exact outcome=accepted approved_institutions=1 "
        "approved_urls=1 selected_institutions=1 category=none"
    ) in caplog.text
    assert "https://b.example/programs" not in caplog.text


def test_rotation_rejection_logs_stable_sanitized_selection_result(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    database = FakeDB()
    database.profiles[0]["seed_urls"] = ["https://a.example/programs/"]
    approved = approved_lot(database)

    with caplog.at_level(logging.INFO, logger=orchestrator.logger.name):
        result, _payload, _raw, _digest, _approved_path, _cohort_path = run_approved_dispatch(
            database,
            tmp_path,
            source_runner=lambda *_args, **_kwargs: pytest.fail("rejected lot must not launch a worker"),
            approved=approved,
        )

    assert result == 1
    assert (
        "FG2_SELECTION mode=rotation_prefix outcome=rejected approved_institutions=1 "
        "approved_urls=1 selected_institutions=0 category=outside_eligible_rotation_prefix"
    ) in caplog.text
    assert "https://b.example/programs" not in caplog.text


def test_approved_lot_rejects_institution_without_scope_before_database_or_worker(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    database = FakeDB()
    database.profiles[0]["seed_urls"] = ["https://a.example/programs/"]
    payload, _raw, _digest = approved_lot(database, selection_mode="reviewed_exact")
    institution_a = database.institutions[0]
    profile_a = database.profiles[0]
    preflight_a = validate_controlled_profile(institution_a, profile_a)
    payload["institutions"].append(
        {
            "institution_id": INSTITUTION_A,
            "institution_sha256": stable_json_sha256(
                {"id": INSTITUTION_A, "slug": "a", "website_url": "https://a.example"}
            ),
            "profile_sha256": preflight_a["profile_sha256"],
            "seed_sha256": preflight_a["seed_sha256"],
            "seed_urls": preflight_a["seed_urls"],
        }
    )
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()

    monkeypatch.setenv("GITHUB_RUN_ID", "123456789")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")
    monkeypatch.setenv("GITHUB_SHA", SOURCE_SHA)
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    monkeypatch.setenv("FG2_APPROVED_LOT_MANIFEST_B64", base64.b64encode(raw).decode("ascii"))
    monkeypatch.setattr(
        orchestrator,
        "_get_db",
        lambda: pytest.fail("incomplete exact lot must be rejected before database reads"),
    )
    monkeypatch.setattr(
        orchestrator,
        "run_script",
        lambda *_args, **_kwargs: pytest.fail("incomplete exact lot must not start a worker"),
    )

    result = orchestrator.main(
        [
            "--controlled-first-run",
            "--skip-cleansing",
            "--cohort-manifest",
            str(tmp_path / "cohort.json"),
            "--approved-lot-manifest",
            str(tmp_path / "approved-lot.json"),
            "--approved-lot-reference",
            payload["reference"],
            "--approved-lot-sha256",
            digest,
            "--approved-lot-selection",
            "reviewed_exact",
        ]
    )

    assert result == 1


def test_reviewed_exact_manifest_cannot_be_silently_downgraded_to_rotation_prefix() -> None:
    database = FakeDB()
    approved = approved_lot(database, selection_mode="reviewed_exact")
    payload, raw, digest = approved
    manifest = FG2ApprovedLotManifest.from_bytes(
        raw,
        payload,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
    )
    with patch.object(orchestrator, "_get_db", return_value=database):
        with pytest.raises(InvalidControlledRun, match="does not match the dispatch"):
            orchestrator.get_institutions(
                limit=10,
                controlled=True,
                approved_lot=manifest,
                approved_lot_selection="rotation_prefix",
            )
    with pytest.raises(InvalidControlledRun, match="does not match the dispatch"):
        FG2ApprovedLotManifest.from_bytes(
            raw,
            payload,
            expected_sha256=digest,
            expected_reference=payload["reference"],
            expected_source_sha=SOURCE_SHA,
            expected_selection_mode="rotation_prefix",
        )


def test_legacy_approved_lot_without_selection_mode_remains_rotation_prefix() -> None:
    database = FakeDB()
    payload, _raw, _digest = approved_lot(database)
    payload.pop("selection_mode")
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()
    manifest = FG2ApprovedLotManifest.from_bytes(
        raw,
        payload,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
    )
    assert manifest.selection_mode == "rotation_prefix"


@pytest.mark.parametrize(
    ("drift", "message"),
    [
        ("profile_status", "pending review"),
        ("pipeline_enabled", "pipeline_enabled is not enabled"),
        ("circuit_open", "source circuit is open"),
        ("freshness", "freshness eligible"),
        ("seed_urls", "outside the configured profile"),
        ("website_url", "source seed is outside the institution origin"),
    ],
)
def test_reviewed_exact_does_not_skip_selected_profile_circuit_seed_or_origin_gates(
    drift: str, message: str
) -> None:
    database = FakeDB()
    approved = approved_lot(database, selection_mode="reviewed_exact")
    payload, raw, digest = approved
    manifest = FG2ApprovedLotManifest.from_bytes(
        raw,
        payload,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
        expected_selection_mode="reviewed_exact",
    )
    target = database.profiles[1]
    if drift == "profile_status":
        target[drift] = "pending_review"
    elif drift == "pipeline_enabled":
        target[drift] = False
    elif drift == "circuit_open":
        target[drift] = True
        target["circuit_opened_at"] = "2026-11-27T00:00:00+00:00"
    elif drift == "freshness":
        database.institutions[1]["last_harvest_at"] = "2026-11-26T23:00:00+00:00"
        database.count_pipeline_raise = lambda *_args, **_kwargs: 51
    elif drift == "seed_urls":
        target[drift] = ["https://b.example/changed/seed"]
    elif drift == "website_url":
        database.institutions[1][drift] = "https://other.example/"

    with patch.object(orchestrator, "_get_db", return_value=database):
        with pytest.raises(InvalidControlledRun, match=message):
            orchestrator.get_institutions(
                limit=10,
                controlled=True,
                approved_lot=manifest,
                approved_lot_selection="reviewed_exact",
                now=datetime(2026, 11, 27, 0, 30, tzinfo=timezone.utc),
            )
    assert database.writes == []


def test_reviewed_exact_is_rejected_before_recovery_or_schedule_database_reads(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        orchestrator,
        "_get_db",
        lambda: pytest.fail("reviewed-exact mode must be rejected before database reads"),
    )
    recovery = orchestrator.main(
        [
            "--limit", "5", "--skip-cleansing", "--prepare-post272-enrichment-recovery",
            "--approved-lot-selection", "reviewed_exact",
        ]
    )
    schedule = orchestrator.main(
        [
            "--limit", "10", "--max-urls", "10", "--skip-cleansing", "--scheduled-cohort",
            "--cohort-manifest", str(tmp_path / "schedule.json"),
            "--approved-lot-selection", "reviewed_exact",
        ]
    )
    assert recovery == 1
    assert schedule == 1


def test_recovery_rejects_reviewed_exact_lot_before_database_reads(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    database = FakeDB()
    payload, raw, digest = approved_lot(database, selection_mode="reviewed_exact")
    monkeypatch.setattr(
        orchestrator,
        "_get_db",
        lambda: pytest.fail("recovery must reject an exact-mode lot before database reads"),
    )
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setenv("GITHUB_RUN_ID", "123456789")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")
    monkeypatch.setenv("GITHUB_SHA", SOURCE_SHA)
    monkeypatch.setenv("FG2_APPROVED_LOT_MANIFEST_B64", base64.b64encode(raw).decode("ascii"))
    args = SimpleNamespace(
        source_cohort_manifest=str(tmp_path / "historical.json"),
        cohort_manifest=str(tmp_path / "recovery.json"),
        approved_lot_manifest=str(tmp_path / "approved-lot.json"),
        approved_lot_reference=payload["reference"],
        approved_lot_sha256=digest,
    )

    assert orchestrator._prepare_post272_enrichment_recovery(args) == 1
    assert not (tmp_path / "approved-lot.json").exists()


def test_approved_lot_passes_non_prefix_seed_subset_to_child_without_writes(tmp_path: Path) -> None:
    database = FakeDB()
    database.profiles[1]["max_courses_per_run"] = 1
    first_seed = "https://b.example/catalog/"
    selected_seed = "https://b.example/programs/"
    database.profiles[1]["seed_urls"] = [first_seed, selected_seed]
    approved = approved_lot(database, selected_seed_urls=[selected_seed])
    started: list[list[str]] = []

    def construct_child(_script, args, **_kwargs):
        started.append(list(args))
        child_institution = json.loads(args[0])

        def option(name: str) -> str:
            return args[args.index(name) + 1]

        with patch("scripts.core.universal_harvester.get_db_client", return_value=database):
            child = UniversalHarvester(
                child_institution,
                max_discovered_urls=10,
                controlled=True,
                cohort_manifest=option("--cohort-manifest"),
                approved_lot_manifest=option("--approved-lot-manifest"),
                approved_lot_reference=option("--approved-lot-reference"),
                approved_lot_sha256=option("--approved-lot-sha256"),
                require_approved_lot=True,
            )
        assert child.controlled_seed_urls == ["https://b.example/programs"]
        assert child.max_discovered_urls == 1
        return False

    result, payload, _raw, _digest, _approved_path, _cohort_path = run_approved_dispatch(
        database,
        tmp_path,
        source_runner=construct_child,
        approved=approved,
    )

    assert result == 1
    assert len(started) == 1
    child_institution = json.loads(started[0][0])
    assert child_institution["_controlled_seed_urls"] == ["https://b.example/programs"]
    assert child_institution["_controlled_seed_sha256"] == payload["institutions"][0]["seed_sha256"]
    assert database.writes == []


def test_hardcoded_preflight_and_runtime_share_exclusion_allowlist_and_lot_policy() -> None:
    institution = {"website_url": "https://institution.example/"}
    profile = {
        "exclusion_patterns": ["re:/legacy/"],
        "allowed_url_patterns": ["re:^/courses/"],
    }
    allowed_scope = {"https://institution.example/courses/current": {}}
    harvester = UniversalHarvester.__new__(UniversalHarvester)
    harvester.institution = institution
    harvester.profile = profile
    harvester.approved_lot_scope = allowed_scope

    cases = {
        "https://institution.example/courses/current/": True,
        "https://institution.example/courses/legacy/": False,
        "https://institution.example/catalog/current/": False,
        "https://elsewhere.example/courses/current/": False,
        "https://institution.example/courses/other/": False,
    }
    for url, expected in cases.items():
        # The fixture URLs are deliberately synthetic; only the policy result
        # is shared with the production call path.
        reason = profile_url_policy_rejection(
            url,
            institution["website_url"],
            profile,
            approved_lot_scope=allowed_scope,
        )
        assert (reason is None) is expected
        assert harvester._is_valid_crawl_url(url) is expected


def test_approved_non_prefix_seed_drift_fails_before_child_without_substitution(tmp_path: Path) -> None:
    database = FakeDB()
    selected_seed = "https://b.example/programs/"
    database.profiles[1]["seed_urls"] = ["https://b.example/catalog/", selected_seed]
    approved = approved_lot(database, selected_seed_urls=[selected_seed])
    database.profiles[1]["seed_urls"][1] = "https://b.example/changed/"
    started: list[list[str]] = []

    result, _payload, _raw, _digest, _approved_path, _cohort_path = run_approved_dispatch(
        database,
        tmp_path,
        source_runner=lambda _script, args, **_kwargs: started.append(list(args)) or True,
        approved=approved,
    )

    assert result == 1
    assert started == []
    assert database.writes == []


def test_controlled_selection_rejects_seed_on_different_origin_without_mutation() -> None:
    database = FakeDB()
    database.profiles[0]["seed_urls"] = ["https://elsewhere.example/programs/"]
    database.profiles[1]["seed_urls"] = []
    with patch.object(orchestrator, "_get_db", return_value=database):
        selected = orchestrator.get_institutions(
            limit=10,
            controlled=True,
            now=datetime(2026, 11, 9, tzinfo=timezone.utc),
        )

    assert selected == []
    assert database.writes == []


def test_controlled_orchestrator_stops_after_approved_institution_failure(tmp_path: Path) -> None:
    database = FakeDB()
    started: list[list[str]] = []
    result, _payload, _raw, _digest, _approved_path, _cohort_path = run_approved_dispatch(
        database,
        tmp_path,
        source_runner=lambda _path, args, **_kwargs: started.append(args) or False,
    )

    assert result == 1
    assert len(started) == 1
    assert "--controlled" in started[0]
    assert "--cohort-manifest" in started[0]
    assert "--approved-lot-reference" in started[0]


def test_controlled_child_arguments_and_output_are_redacted(caplog) -> None:
    private_url = "https://institution.example/program?token=fixture-secret"
    child = subprocess.CompletedProcess(
        args=["worker"],
        returncode=0,
        stdout=private_url,
        stderr=private_url,
    )
    with patch.dict(os.environ, {"FG2_CONTROLLED_FIRST_RUN": "true"}, clear=False), patch.object(
        orchestrator.subprocess, "run", return_value=child
    ) as run:
        assert orchestrator.run_script("scripts/core/universal_harvester.py", [private_url]) is True

    assert run.call_args.kwargs["capture_output"] is True
    assert "args=redacted" in caplog.text
    assert "STDOUT REDACTED" in caplog.text
    assert private_url not in caplog.text
    assert "fixture-secret" not in caplog.text


def test_success_exit_with_deferred_diagnostic_is_not_reported_as_stage_success(caplog) -> None:
    private = "https://private.example/path?token=SECRET_SENTINEL"
    diagnostic = {
        "version": 1,
        "phase": "source_discovery",
        "category": "source_request_error",
        "outcome": "deferred",
        "reason_code": "retry_after_exceeds_limit",
        "http_requests": 1,
        "unique_urls": 1,
        "run_id": "123456789",
        "source_sha": SOURCE_SHA,
    }
    child = subprocess.CompletedProcess(
        args=["worker"],
        returncode=0,
        stdout=private,
        stderr="[FG2_DIAGNOSTIC] " + json.dumps(diagnostic, separators=(",", ":")),
    )
    caplog.set_level(logging.INFO)

    with (
        patch.dict(
            os.environ,
            {
                "FG2_CONTROLLED_FIRST_RUN": "true",
                "GITHUB_RUN_ID": "123456789",
                "GITHUB_SHA": SOURCE_SHA,
            },
            clear=False,
        ),
        patch.object(orchestrator.subprocess, "run", return_value=child),
    ):
        assert orchestrator.run_script("scripts/core/universal_harvester.py", [private]) is True

    assert "[STAGE RESULT]" in caplog.text
    assert "outcome=deferred" in caplog.text
    assert "reason_code=retry_after_exceeds_limit" in caplog.text
    assert "http_requests=1" in caplog.text
    assert "unique_urls=1" in caplog.text
    assert "run_id=123456789" in caplog.text
    assert f"source_sha={SOURCE_SHA}" in caplog.text
    assert "[STAGE SUCCESS]" not in caplog.text
    assert "private.example" not in caplog.text
    assert "SECRET_SENTINEL" not in caplog.text


def test_parent_rejects_unbounded_child_stop_diagnostic_fields() -> None:
    private_event = {
        "version": 1,
        "phase": "source_discovery",
        "category": "source_request_error",
        "outcome": "deferred",
        "reason_code": "private message",
        "http_requests": 999999,
        "unique_urls": 1,
        "run_id": "not-a-run",
        "source_sha": "not-a-sha",
    }
    stderr = "[FG2_DIAGNOSTIC] " + json.dumps(private_event)

    assert orchestrator._parse_child_diagnostic("", stderr) == {
        "phase": "source_discovery",
        "category": "invalid_controlled_stop_diagnostic",
        "invalid": True,
    }


def test_parent_prefers_reasoned_stop_after_legacy_failure_event() -> None:
    generic = {
        "version": 1,
        "phase": "course_detail",
        "category": "harvester_rejected",
    }
    stopped = {
        "version": 1,
        "phase": "course_detail",
        "category": "source_request_error",
        "outcome": "deferred",
        "reason_code": "retry_after_exceeds_limit",
        "http_requests": 1,
        "unique_urls": 1,
        "run_id": "123456789",
        "source_sha": SOURCE_SHA,
    }
    stderr = "\n".join(
        "[FG2_DIAGNOSTIC] " + json.dumps(event, separators=(",", ":"))
        for event in (generic, stopped)
    )

    assert orchestrator._parse_child_diagnostic("", stderr) == {
        "phase": "course_detail",
        "category": "source_request_error",
        "outcome": "deferred",
        "reason_code": "retry_after_exceeds_limit",
        "http_requests": 1,
        "unique_urls": 1,
        "run_id": "123456789",
        "source_sha": SOURCE_SHA,
    }


def test_parent_rejects_invalid_diagnostic_after_valid_stop_across_streams() -> None:
    stop = {
        "version": 1,
        "phase": "source_discovery",
        "category": "source_request_error",
        "outcome": "deferred",
        "reason_code": "retry_after_exceeds_limit",
        "http_requests": 1,
        "unique_urls": 1,
        "run_id": "123456789",
        "source_sha": SOURCE_SHA,
    }
    invalid = {
        "version": 1,
        "phase": "staging_write",
        "category": "harvester_rejected",
        "diagnostic_code": "PRIVATE_EXCEPTION_AND_SECRET",
    }

    parsed = orchestrator._parse_child_diagnostic(
        "[FG2_DIAGNOSTIC] " + json.dumps(invalid),
        "[FG2_DIAGNOSTIC] " + json.dumps(stop),
    )

    assert parsed == {
        "phase": "staging_write",
        "category": "invalid_controlled_child_diagnostic",
        "invalid": True,
    }


def test_parent_rejects_unknown_code_after_valid_stop_in_any_stream_order() -> None:
    stop = {
        "version": 1,
        "phase": "source_discovery",
        "category": "source_request_error",
        "outcome": "deferred",
        "reason_code": "retry_after_exceeds_limit",
        "http_requests": 1,
        "unique_urls": 1,
        "run_id": "123456789",
        "source_sha": SOURCE_SHA,
    }
    unknown = {
        "version": 1,
        "phase": "staging_write",
        "category": "harvester_rejected",
        "diagnostic_code": "unreviewed_failure_code",
    }
    stop_line = "[FG2_DIAGNOSTIC] " + json.dumps(stop, separators=(",", ":"))
    unknown_line = "[FG2_DIAGNOSTIC] " + json.dumps(unknown, separators=(",", ":"))
    cases = (
        (stop_line + "\n" + unknown_line, ""),
        (unknown_line + "\n" + stop_line, ""),
        (stop_line, unknown_line),
        (unknown_line, stop_line),
        ("", stop_line + "\n" + unknown_line),
        ("", unknown_line + "\n" + stop_line),
    )

    expected = {
        "phase": "staging_write",
        "category": "invalid_controlled_child_diagnostic",
        "invalid": True,
    }
    assert all(orchestrator._parse_child_diagnostic(stdout, stderr) == expected
               for stdout, stderr in cases)


def test_parent_keeps_v1_legacy_event_after_valid_stop_as_compatible_fallback() -> None:
    stop = {
        "version": 1,
        "phase": "source_discovery",
        "category": "source_request_error",
        "outcome": "deferred",
        "reason_code": "retry_after_exceeds_limit",
        "http_requests": 1,
        "unique_urls": 1,
        "run_id": "123456789",
        "source_sha": SOURCE_SHA,
    }
    legacy = {
        "version": 1,
        "phase": "staging_write",
        "category": "harvester_rejected",
    }

    parsed = orchestrator._parse_child_diagnostic(
        "[FG2_DIAGNOSTIC] " + json.dumps(legacy),
        "[FG2_DIAGNOSTIC] " + json.dumps(stop),
    )

    assert parsed == {
        "phase": "source_discovery",
        "category": "source_request_error",
        "outcome": "deferred",
        "reason_code": "retry_after_exceeds_limit",
        "http_requests": 1,
        "unique_urls": 1,
        "run_id": "123456789",
        "source_sha": SOURCE_SHA,
    }


def test_parent_prefers_confirmed_failure_over_stop_in_either_stream_order() -> None:
    stop = {
        "version": 1,
        "phase": "source_discovery",
        "category": "source_request_error",
        "outcome": "deferred",
        "reason_code": "retry_after_exceeds_limit",
        "http_requests": 1,
        "unique_urls": 1,
        "run_id": "123456789",
        "source_sha": SOURCE_SHA,
    }
    failure = {
        "version": 1,
        "phase": "staging_write",
        "category": "harvester_rejected",
        "diagnostic_code": "cas_exact_one_zero_rows",
        "cause_code": "database_api_error",
        "table": "staging_raw",
        "http_status": 409,
    }
    stop_line = "[FG2_DIAGNOSTIC] " + json.dumps(stop, separators=(",", ":"))
    failure_line = "[FG2_DIAGNOSTIC] " + json.dumps(failure, separators=(",", ":"))

    expected = {
        **{key: value for key, value in failure.items() if key != "version"},
        "confirmed_failure": True,
    }
    cases = (
        (failure_line, stop_line),
        (stop_line, failure_line),
        (failure_line + "\n" + stop_line, ""),
        (stop_line + "\n" + failure_line, ""),
        ("", failure_line + "\n" + stop_line),
        ("", stop_line + "\n" + failure_line),
    )
    assert all(orchestrator._parse_child_diagnostic(stdout, stderr) == expected
               for stdout, stderr in cases)


def test_parent_selects_confirmed_failure_deterministically_when_multiple_exist() -> None:
    later_phase = {
        "version": 1,
        "phase": "staging_write",
        "category": "harvester_rejected",
        "diagnostic_code": "cas_exact_one_zero_rows",
        "cause_code": "database_api_error",
        "table": "staging_raw",
        "http_status": 409,
    }
    earlier_phase = {
        "version": 1,
        "phase": "course_detail",
        "category": "harvester_rejected",
        "diagnostic_code": "harvester_run_error",
        "cause_code": "timeout",
    }
    later_line = "[FG2_DIAGNOSTIC] " + json.dumps(later_phase, separators=(",", ":"))
    earlier_line = "[FG2_DIAGNOSTIC] " + json.dumps(earlier_phase, separators=(",", ":"))
    expected = {
        **{key: value for key, value in earlier_phase.items() if key != "version"},
        "confirmed_failure": True,
    }
    cases = (
        (later_line + "\n" + earlier_line, ""),
        (earlier_line + "\n" + later_line, ""),
        (later_line, earlier_line),
        (earlier_line, later_line),
    )

    assert all(orchestrator._parse_child_diagnostic(stdout, stderr) == expected
               for stdout, stderr in cases)


def test_success_exit_with_stop_and_confirmed_failure_is_not_success(caplog) -> None:
    stop = {
        "version": 1,
        "phase": "source_discovery",
        "category": "source_request_error",
        "outcome": "deferred",
        "reason_code": "retry_after_exceeds_limit",
        "http_requests": 1,
        "unique_urls": 1,
        "run_id": "123456789",
        "source_sha": SOURCE_SHA,
    }
    failure = {
        "version": 1,
        "phase": "staging_write",
        "category": "harvester_rejected",
        "diagnostic_code": "cas_exact_one_zero_rows",
        "cause_code": "database_api_error",
        "table": "staging_raw",
        "http_status": 409,
    }
    child = subprocess.CompletedProcess(
        args=["worker"],
        returncode=0,
        stdout="[FG2_DIAGNOSTIC] " + json.dumps(failure, separators=(",", ":")),
        stderr="[FG2_DIAGNOSTIC] " + json.dumps(stop, separators=(",", ":")),
    )
    caplog.set_level(logging.INFO)

    with (
        patch.dict(os.environ, {"FG2_CONTROLLED_FIRST_RUN": "true"}, clear=False),
        patch.object(orchestrator.subprocess, "run", return_value=child),
    ):
        assert orchestrator.run_script("scripts/core/universal_harvester.py", []) is False

    assert "failure_class=harvester_rejected" in caplog.text
    assert "diagnostic_code=cas_exact_one_zero_rows" in caplog.text
    assert "[STAGE SUCCESS]" not in caplog.text


def test_controlled_stop_exception_chain_requires_matching_typed_reason() -> None:
    expected_stop = harvester_module.RunBudgetExceeded(
        "budget reached", reason_code="url_budget_exhausted"
    )
    wrapped = harvester_module.HarvesterPartialError("detail wrapper")
    wrapped.__cause__ = expected_stop
    harvester = SimpleNamespace(
        controlled_stop_reason="RunBudgetExceeded",
        controlled_stop_reason_code="url_budget_exhausted",
    )

    assert harvester_module._is_expected_controlled_stop_error(wrapped, harvester)

    unrelated = harvester_module.HarvesterPartialError("unrelated parser failure")
    unrelated.__cause__ = ValueError("parse failure")
    assert not harvester_module._is_expected_controlled_stop_error(unrelated, harvester)

    mismatched = harvester_module.HarvesterPartialError("wrong budget stop")
    mismatched.__cause__ = harvester_module.RunBudgetExceeded(
        "other budget", reason_code="http_budget_exhausted"
    )
    assert not harvester_module._is_expected_controlled_stop_error(mismatched, harvester)


def test_success_exit_with_invalid_stop_diagnostic_fails_closed(caplog) -> None:
    child = subprocess.CompletedProcess(
        args=["worker"],
        returncode=0,
        stdout="",
        stderr=(
            '[FG2_DIAGNOSTIC] {"version":1,"phase":"source_discovery",'
            '"category":"source_request_error","outcome":"deferred",'
            '"reason_code":"unbounded private message"}'
        ),
    )
    caplog.set_level(logging.INFO)
    with (
        patch.dict(os.environ, {"FG2_CONTROLLED_FIRST_RUN": "true"}, clear=False),
        patch.object(orchestrator.subprocess, "run", return_value=child),
    ):
        assert orchestrator.run_script("scripts/core/universal_harvester.py", []) is False

    assert "failure_class=invalid_controlled_stop_diagnostic" in caplog.text
    assert "[STAGE SUCCESS]" not in caplog.text


def test_manifest_stop_reason_is_allowlisted_and_survives_readback(tmp_path: Path) -> None:
    path = tmp_path / "stop-cohort.json"
    initialize_manifest(
        path,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        institutions=[{
            "institution_id": INSTITUTION_B,
            "profile_sha256": "b" * 64,
            "seed_sha256": "c" * 64,
            "http_requests": 0,
            "unique_urls": 0,
            "result": "preflight_passed",
        }],
    )

    with pytest.raises(InvalidControlledRun, match="invalid controlled stop diagnostic"):
        update_manifest_institution(
            path,
            institution_id=INSTITUTION_B,
            http_requests=1,
            unique_urls=1,
            result="deferred",
            stop_phase="source_discovery",
            reason_code="private message",
        )
    unchanged = FG2CohortManifest.load(path, expected_run_id="123456789", allow_empty=True)
    assert unchanged.payload["institutions"][0]["result"] == "preflight_passed"
    assert "stop" not in unchanged.payload["institutions"][0]

    update_manifest_institution(
        path,
        institution_id=INSTITUTION_B,
        http_requests=1,
        unique_urls=1,
        result="deferred",
        stop_phase="source_discovery",
        reason_code="retry_after_exceeds_limit",
    )
    stopped = FG2CohortManifest.load(path, expected_run_id="123456789", allow_empty=True)
    institution = stopped.payload["institutions"][0]
    assert institution["result"] == "deferred"
    assert institution["http_requests"] == 1
    assert institution["unique_urls"] == 1
    assert institution["stop"] == {
        "phase": "source_discovery",
        "reason_code": "retry_after_exceeds_limit",
    }


def test_sensitive_child_exit_is_structured_without_private_output(caplog) -> None:
    private_argument = "https://private.example/hidden/path?token=ARGUMENT_SENTINEL"
    private_stdout = "BODY_SENTINEL https://private.example/hidden\nsecond line"
    private_stderr = "SECRET_SENTINEL request body must stay private"
    child = subprocess.CompletedProcess(
        args=["worker"],
        returncode=1,
        stdout=private_stdout,
        stderr=private_stderr,
    )
    caplog.set_level(logging.INFO)

    with (
        patch.dict(os.environ, {"FG2_CONTROLLED_FIRST_RUN": "true"}, clear=False),
        patch.object(orchestrator.subprocess, "run", return_value=child) as run,
    ):
        assert orchestrator.run_script(
            "scripts/core/universal_harvester.py",
            [private_argument],
            timeout=30,
        ) is False

    message = caplog.text
    assert "[STAGE FAILURE]" in message
    assert "stage=harvester" in message
    assert "failure_class=child_process_exit" in message
    assert "exit_code=1" in message
    assert "stdout_lines=2" in message
    assert "stderr_lines=1" in message
    assert private_argument not in message
    assert "private.example" not in message
    assert "ARGUMENT_SENTINEL" not in message
    assert "BODY_SENTINEL" not in message
    assert "SECRET_SENTINEL" not in message
    assert run.call_args.kwargs["capture_output"] is True
    assert run.call_args.kwargs["text"] is True


def test_child_database_failure_emits_safe_phase_category_and_parent_preserves_it(
    capsys, caplog
) -> None:
    private_message = "DATABASE_SENTINEL https://private.example/path?token=SECRET_SENTINEL body=BODY_SENTINEL"
    failure = harvester_module.DatabaseAPIError(
        private_message,
        table="institution_site_profiles",
        status_code=400,
    )
    caplog.set_level(logging.INFO)

    with (
        patch.dict(os.environ, {"FG2_CONTROLLED_FIRST_RUN": "true"}, clear=False),
        patch.object(harvester_module, "validate_harvester_run_mode", return_value="controlled"),
        patch.object(harvester_module, "UniversalHarvester", side_effect=failure),
    ):
        child_exit = asyncio.run(
            harvester_module.main(
                [
                    json.dumps({"id": INSTITUTION_B, "name": "Synthetic"}),
                    "--controlled",
                    "--cohort-manifest",
                    "/private/cohort.json",
                ]
            )
        )

    child_stderr = capsys.readouterr().err
    assert child_exit == 1
    assert "[FG2_DIAGNOSTIC]" in child_stderr
    diagnostic_line = next(
        line for line in child_stderr.splitlines() if "[FG2_DIAGNOSTIC] " in line
    )
    diagnostic = json.loads(diagnostic_line.split("[FG2_DIAGNOSTIC] ", 1)[1])
    assert diagnostic["phase"] == "harvester_initialization"
    assert diagnostic["category"] == "database_api_error"
    assert diagnostic["table"] == "institution_site_profiles"
    assert diagnostic["http_status"] == 400

    completed = subprocess.CompletedProcess(
        args=["worker"],
        returncode=child_exit,
        stdout="",
        stderr=child_stderr,
    )
    with (
        patch.dict(os.environ, {"FG2_CONTROLLED_FIRST_RUN": "true"}, clear=False),
        patch.object(orchestrator.subprocess, "run", return_value=completed),
    ):
        assert orchestrator.run_script("scripts/core/universal_harvester.py", ["<redacted>"]) is False

    message = caplog.text
    assert "phase=harvester_initialization" in message
    assert "failure_class=database_api_error" in message
    assert "table=institution_site_profiles" in message
    assert "http_status=400" in message
    for sentinel in (
        "DATABASE_SENTINEL",
        "private.example",
        "SECRET_SENTINEL",
        "BODY_SENTINEL",
        "/private/cohort.json",
    ):
        assert sentinel not in child_stderr
        assert sentinel not in message


def test_staging_write_failure_emits_allowlisted_cause_without_exception_text(
    capsys, caplog, tmp_path: Path
) -> None:
    private_cause = (
        "DB patch expected exactly one row for staging_raw, got 0 "
        "PRIVATE_SENTINEL https://private.example/?token=SECRET_SENTINEL"
    )
    cause = harvester_module.DatabaseAPIError(
        private_cause,
        table="staging_raw",
        status_code=409,
    )
    error = HarvesterRunError(
        "wrapper PRIVATE_WRAPPER https://private.example/body=BODY_SENTINEL"
    )
    error.__cause__ = cause
    caplog.set_level(logging.INFO)

    with (
        patch.dict(
            os.environ,
            {
                "FG2_CONTROLLED_FIRST_RUN": "true",
                "FG2_FIXTURE_TRACE_FAILURE_FILE": str(tmp_path / "trace.log"),
                "GITHUB_RUN_ID": "48105706842",
                "GITHUB_SHA": SOURCE_SHA,
            },
            clear=False,
        ),
    ):
        harvester_module._emit_failure_for_exception("staging_write", error)

    child_stderr = capsys.readouterr().err
    diagnostic_line = next(
        line for line in child_stderr.splitlines() if line.startswith("[FG2_DIAGNOSTIC] ")
    )
    diagnostic = json.loads(diagnostic_line.removeprefix("[FG2_DIAGNOSTIC] "))
    assert diagnostic == {
        "version": 1,
        "phase": "staging_write",
        "category": "harvester_rejected",
        "diagnostic_code": "cas_exact_one_zero_rows",
        "cause_code": "database_api_error",
        "table": "staging_raw",
        "http_status": 409,
    }

    child = subprocess.CompletedProcess(
        args=["worker"],
        returncode=1,
        stdout="",
        stderr=child_stderr,
    )
    with (
        patch.dict(os.environ, {"FG2_CONTROLLED_FIRST_RUN": "true"}, clear=False),
        patch.object(orchestrator.subprocess, "run", return_value=child),
    ):
        assert orchestrator.run_script("scripts/core/universal_harvester.py", []) is False

    assert "diagnostic_code=cas_exact_one_zero_rows" in caplog.text
    assert "cause_code=database_api_error" in caplog.text
    assert "table=staging_raw" in caplog.text
    assert "http_status=409" in caplog.text
    for sentinel in (
        "PRIVATE_SENTINEL",
        "PRIVATE_WRAPPER",
        "private.example",
        "SECRET_SENTINEL",
        "BODY_SENTINEL",
    ):
        assert sentinel not in child_stderr
        assert sentinel not in caplog.text


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("diagnostic_code", "private exception message https://secret.example/?token=SECRET"),
        ("cause_code", "unapproved provider response BODY_SENTINEL"),
    ],
)
def test_parent_rejects_unallowlisted_failure_diagnostic_codes_without_echo(
    field, value, caplog
) -> None:
    payload = {
        "version": 1,
        "phase": "staging_write",
        "category": "harvester_rejected",
        field: value,
    }
    child = subprocess.CompletedProcess(
        args=["worker"],
        returncode=0,
        stdout="",
        stderr="[FG2_DIAGNOSTIC] " + json.dumps(payload, separators=(",", ":")),
    )
    caplog.set_level(logging.INFO)

    with (
        patch.dict(os.environ, {"FG2_CONTROLLED_FIRST_RUN": "true"}, clear=False),
        patch.object(orchestrator.subprocess, "run", return_value=child),
    ):
        assert orchestrator.run_script("scripts/core/universal_harvester.py", []) is False

    assert "invalid_controlled_child_diagnostic" in caplog.text
    assert "[STAGE SUCCESS]" not in caplog.text
    assert "private exception message" not in caplog.text
    assert "secret.example" not in caplog.text
    assert "SECRET" not in caplog.text
    assert "BODY_SENTINEL" not in caplog.text


def test_browser_start_failure_reports_its_phase_without_exception_details(
    capsys, caplog
) -> None:
    private_message = "BROWSER_START_SENTINEL https://private.example/path?token=SECRET_SENTINEL"

    class BrowserStartHarvester:
        def __init__(self, *_args, **_kwargs):
            self.profile = {
                "profile_status": "active",
                "site_type": "spa_js_heavy",
                "discovery_mode": "catalog_link_extraction",
            }
            self.site_type = "spa_js_heavy"
            self.discovery_mode = "hardcoded_urls"
            self.requires_stealth = False
            self.requires_cf_bypass = False
            self.warmup_url = None
            self.circuit_open = False

        @staticmethod
        def _gate_enabled(_name):
            return True

    with (
        patch.dict(os.environ, {"F10_PRODUCTION_CANARY_RUN_ID": "synthetic"}, clear=False),
        patch.object(harvester_module, "validate_harvester_run_mode", return_value="ordinary"),
        patch.object(harvester_module, "UniversalHarvester", BrowserStartHarvester),
        patch.object(harvester_module, "async_playwright", side_effect=RuntimeError(private_message)),
    ):
        result = asyncio.run(
            harvester_module.main(
                [json.dumps({"id": INSTITUTION_B, "name": "Synthetic"})]
            )
        )

    child_stderr = capsys.readouterr().err
    diagnostic_line = next(
        line for line in child_stderr.splitlines() if "[FG2_DIAGNOSTIC] " in line
    )
    diagnostic = json.loads(diagnostic_line.split("[FG2_DIAGNOSTIC] ", 1)[1])
    assert result == 1
    assert diagnostic == {
        "version": 1,
        "phase": "browser_initialization",
        "category": "unexpected_exception",
        "diagnostic_code": "unexpected_exception",
        "cause_code": "none",
    }
    assert "BROWSER_START_SENTINEL" not in child_stderr
    assert "private.example" not in child_stderr
    assert "SECRET_SENTINEL" not in child_stderr
    assert private_message not in caplog.text


def test_module_startup_failure_emits_safe_phase_and_category(capsys) -> None:
    private_message = "STARTUP_SENTINEL https://private.example/path?token=SECRET_SENTINEL"

    with (
        patch.dict(os.environ, {"FG2_CONTROLLED_FIRST_RUN": "true"}, clear=False),
        patch.object(
            harvester_module,
            "setup_lima_logging",
            side_effect=RuntimeError(private_message),
        ),
    ):
        with pytest.raises(RuntimeError):
            harvester_module._initialize_module_runtime()

    child_stderr = capsys.readouterr().err
    diagnostic_line = next(
        line for line in child_stderr.splitlines() if "[FG2_DIAGNOSTIC] " in line
    )
    diagnostic = json.loads(diagnostic_line.split("[FG2_DIAGNOSTIC] ", 1)[1])
    assert diagnostic["phase"] == "module_initialization"
    assert diagnostic["category"] == "module_initialization_failed"
    assert orchestrator._parse_child_diagnostic("", child_stderr) == {
        "phase": "module_initialization",
        "category": "module_initialization_failed",
    }
    assert "STARTUP_SENTINEL" not in child_stderr
    assert "private.example" not in child_stderr
    assert "SECRET_SENTINEL" not in child_stderr


def test_sensitive_subprocess_start_failure_is_classified_without_error_text(caplog) -> None:
    caplog.set_level(logging.INFO)
    with (
        patch.dict(os.environ, {"FG2_CONTROLLED_FIRST_RUN": "true"}, clear=False),
        patch.object(
            orchestrator.subprocess,
            "run",
            side_effect=FileNotFoundError("START_SENTINEL https://private.example/path"),
        ),
    ):
        assert orchestrator.run_script("scripts/core/universal_harvester.py", ["SECRET_SENTINEL"]) is False

    message = caplog.text
    assert "phase=subprocess_start" in message
    assert "failure_class=process_start_failed" in message
    assert "error_class=FileNotFoundError" in message
    assert "START_SENTINEL" not in message
    assert "private.example" not in message
    assert "SECRET_SENTINEL" not in message


def test_sensitive_child_diagnostic_rejects_non_integer_version(caplog) -> None:
    private_output = (
        '[FG2_DIAGNOSTIC] {"version":true,"phase":"harvester_initialization",'
        '"category":"database_api_error","table":"courses",'
        '"http_status":400,"message":"DIAGNOSTIC_SENTINEL"}'
    )
    child = subprocess.CompletedProcess(
        args=["worker"],
        returncode=1,
        stdout="",
        stderr=private_output,
    )
    caplog.set_level(logging.INFO)

    with (
        patch.dict(os.environ, {"FG2_CONTROLLED_FIRST_RUN": "true"}, clear=False),
        patch.object(orchestrator.subprocess, "run", return_value=child),
    ):
        assert orchestrator.run_script("scripts/core/universal_harvester.py", ["<redacted>"]) is False

    message = caplog.text
    assert "phase=unknown" in message
    assert "failure_class=child_process_exit" in message
    assert "table=unknown" in message
    assert "http_status=unknown" in message
    assert "DIAGNOSTIC_SENTINEL" not in message


def test_parent_rejects_diagnostic_marker_inside_other_output() -> None:
    embedded_event = (
        'REMOTE_OUTPUT [FG2_DIAGNOSTIC] {"version":1,"phase":"harvester_initialization",'
        '"category":"database_api_error"}'
    )

    assert orchestrator._parse_child_diagnostic("", embedded_event) is None


def test_approved_lot_exact_match_starts_only_approved_institution_after_clean_preflight(tmp_path) -> None:
    database = FakeDB()
    started: list[list[str]] = []
    source_requests: list[str] = []

    def simulated_child(_script, args, **_kwargs):
        started.append(list(args))
        cohort_path = Path(args[args.index("--cohort-manifest") + 1])
        manifest = FG2CohortManifest.load(cohort_path, allow_empty=True)
        update_manifest_institution(
            cohort_path,
            institution_id=INSTITUTION_B,
            http_requests=1,
            unique_urls=1,
            result="complete",
        )
        append_manifest_discovery_row(
            cohort_path,
            {
                "institution_id": INSTITUTION_B,
                "staging_id": STAGING_B,
                "url_sha256": url_sha256(URL_B),
                "initial_status": "discovered",
                "kind": "refresh_existing",
                "course_id": COURSE_B,
            },
        )
        append_manifest_entry(
            cohort_path,
            {
                "institution_id": INSTITUTION_B,
                "staging_id": STAGING_B,
                "course_id": COURSE_B,
                "url_sha256": url_sha256(URL_B),
                "content_sha256": "e" * 64,
                "kind": "refresh_existing",
            },
        )
        assert manifest.institution_ids == (INSTITUTION_B,)
        return True

    result, payload, _raw, digest, approved_path, _cohort_path = run_approved_dispatch(
        database, tmp_path, source_runner=simulated_child
    )

    assert result == 0
    assert approved_path.exists()
    child_institution = json.loads(started[0][0])
    assert child_institution["id"] == INSTITUTION_B
    assert started[0][started[0].index("--approved-lot-manifest") + 1] == str(approved_path)
    assert started[0][started[0].index("--approved-lot-reference") + 1] == payload["reference"]
    assert started[0][started[0].index("--approved-lot-sha256") + 1] == digest
    verified = FG2ApprovedLotManifest.load(
        approved_path,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
    )
    assert [item["url"] for item in verified.scope_for_institution(INSTITUTION_B)] == [URL_B]
    assert len(started) == 1
    assert database.writes == []
    assert source_requests == []


def test_approved_lot_rejects_fragment_in_raw_seed_before_canonicalizing() -> None:
    database = FakeDB()
    payload, _raw, _digest = approved_lot(database)
    payload["institutions"][0]["seed_urls"][0] += "#not-sent-to-origin"
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()

    with pytest.raises(ValueError, match="seeds cannot contain fragments"):
        FG2ApprovedLotManifest.from_bytes(
            raw,
            payload,
            expected_sha256=digest,
            expected_reference=payload["reference"],
            expected_source_sha=SOURCE_SHA,
        )


def test_approved_lot_profile_drift_fails_before_harvester_without_substitution(tmp_path) -> None:
    database = FakeDB()
    approved = approved_lot(database)
    database.profiles[0]["seed_urls"] = ["https://a.example/programs/"]
    database.profiles[1]["seed_urls"] = ["https://b.example/changed/"]
    started: list[list[str]] = []

    result, _payload, _raw, _digest, _approved_path, _cohort_path = run_approved_dispatch(
        database,
        tmp_path,
        source_runner=lambda _script, args, **_kwargs: started.append(list(args)) or True,
        approved=approved,
    )

    assert result == 1
    assert started == []
    assert database.writes == []
    assert database.staging_rows[0]["status"] == "discovered"


@pytest.mark.parametrize(
    ("lot_reference", "lot_digest", "source_sha"),
    [
        ("H1REQ1-FG2-LOT-OTHER", None, SOURCE_SHA),
        (None, "0" * 64, SOURCE_SHA),
        (None, None, "b" * 40),
    ],
)
def test_dispatch_rejects_wrong_lot_reference_digest_or_candidate_before_selection(
    tmp_path,
    lot_reference,
    lot_digest,
    source_sha,
) -> None:
    database = FakeDB()
    approved = approved_lot(database)
    started: list[list[str]] = []

    with patch.object(orchestrator, "get_institutions", wraps=orchestrator.get_institutions) as select:
        result, _payload, _raw, _digest, approved_path, _cohort_path = run_approved_dispatch(
            database,
            tmp_path,
            source_runner=lambda _script, args, **_kwargs: started.append(list(args)) or True,
            approved=approved,
            lot_reference=lot_reference,
            lot_digest=lot_digest,
            source_sha=source_sha,
        )

    assert result == 1
    select.assert_not_called()
    assert started == []
    assert not approved_path.exists()
    assert database.writes == []


@pytest.mark.parametrize(
    "status",
    ["pending", "processing", "processed", "discarded", "skipped", "error"],
)
def test_approved_lot_staging_state_drift_fails_before_harvester(tmp_path, status) -> None:
    database = FakeDB()
    approved = approved_lot(database)
    database.staging_rows[0]["status"] = status
    started: list[list[str]] = []

    result, _payload, _raw, _digest, _approved_path, _cohort_path = run_approved_dispatch(
        database,
        tmp_path,
        source_runner=lambda _script, args, **_kwargs: started.append(list(args)) or True,
        approved=approved,
    )

    assert result == 1
    assert started == []
    assert database.writes == []
    assert database.staging_rows[0]["status"] == status


@pytest.mark.parametrize("alias_url", [f"{URL_B}/", "https://b.example/en/programs"])
def test_approved_lot_matches_canonical_url_aliases_to_the_exact_snapshot(alias_url: str) -> None:
    database = FakeDB()
    database.staging_rows[0]["url"] = alias_url
    database.course_rows[0]["url"] = alias_url
    payload, raw, digest = approved_lot(database)
    approved = FG2ApprovedLotManifest.from_bytes(
        raw,
        payload,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
    )

    orchestrator.verify_approved_lot_scope(database, approved)


def test_prepared_curl_dns_pin_is_one_resolve_list_entry(monkeypatch) -> None:
    resolve_entry = "b.example:443:93.184.216.34"
    monkeypatch.setattr(
        harvester_module,
        "public_url_resolve_entry",
        lambda _url: resolve_entry,
    )

    assert harvester_module._prepare_controlled_request(URL_B) == {
        harvester_module.CurlOpt.RESOLVE: [resolve_entry]
    }


def test_curl_cffi_accepts_the_dns_resolve_list_without_network() -> None:
    from curl_cffi import Curl

    curl = Curl()
    try:
        curl.setopt(
            harvester_module.CurlOpt.RESOLVE,
            ["synthetic.example:443:93.184.216.34"],
        )
    finally:
        curl.close()


class BoundedReadDB(FakeDB):
    """Fake that exposes only the bounded, fail-closed lookup interface."""

    def __init__(self) -> None:
        super().__init__()
        self.scoped_reads: list[tuple[str, str, int | None]] = []
        self.request_urls: list[tuple[str, str]] = []
        self.course_result_ids: list[tuple[str, ...]] = []

    def select_all_pipeline(self, *_args, **_kwargs):
        raise AssertionError("approved-lot verification must not scan a full pipeline table")

    def select_all_service(self, *_args, **_kwargs):
        raise AssertionError("approved-lot verification must not scan the full courses table")

    def _select_scoped(self, table: str, rows: list[dict], **kwargs):
        filters = kwargs.get("filters") or ""
        limit = kwargs.get("limit")
        self.scoped_reads.append((table, filters, limit))
        request_url = f"{self.supabase_url}/rest/v1/{table}?select={kwargs.get('columns', '*')}"
        if filters:
            request_url += f"&{filters}"
        if kwargs.get("order"):
            request_url += f"&order={kwargs['order']}"
        if limit:
            request_url += f"&limit={limit}"
        self.request_urls.append((table, request_url))
        for clause in filters.split("&"):
            if clause.startswith("url=match."):
                pattern = unquote(clause.removeprefix("url=match."))
                rows = [row for row in rows if re.fullmatch(pattern, row.get("url", ""))]
            elif "=in.(" in clause:
                column, values = clause.split("=in.(", 1)
                ids = set(values.removesuffix(")").split(","))
                rows = [row for row in rows if str(row.get(column)) in ids]
            elif clause.startswith("institution_id=eq."):
                wanted = clause.removeprefix("institution_id=eq.").lower()
                rows = [row for row in rows if str(row.get("institution_id", "")).lower() == wanted]
            elif clause.startswith("id=eq."):
                wanted = clause.removeprefix("id=eq.").lower()
                rows = [row for row in rows if str(row.get("id", "")).lower() == wanted]
        if kwargs.get("order") == "id.asc":
            rows = sorted(rows, key=lambda row: str(row.get("id", "")))
        return rows[:limit] if limit is not None else rows

    def select_pipeline_raise(self, table: str, **kwargs):
        rows = {
            "institution_site_profiles": self.profiles,
            "staging_raw": self.staging_rows,
            "cleansed_programs": self.cleansed_rows,
            "enriched_programs": self.enriched_rows,
        }[table]
        return self._select_scoped(table, list(rows), **kwargs)

    def select_service_raise(self, table: str, **kwargs):
        rows = {"institutions": self.institutions, "courses": self.course_rows}[table]
        records = self._select_scoped(table, list(rows), **kwargs)
        if table == "courses":
            self.course_result_ids.append(tuple(row["id"] for row in records))
        return records


def _approved_processed_refresh_lot(database: BoundedReadDB):
    previous_html = "<html><body>previously synced synthetic course</body></html>"
    previous_hash = hashlib.sha256(previous_html.encode()).hexdigest()
    database.profiles[1]["seed_urls"] = [URL_B]
    database.staging_rows[0].update(status="processed", content_hash=previous_hash)
    database.course_rows[0]["last_404_at"] = None
    database.cleansed_rows = [
        {
            "id": "50000000-0000-0000-0000-000000000002",
            "staging_id": STAGING_B,
            "institution_id": INSTITUTION_B,
            "url": URL_B,
            "status": "enriched",
        }
    ]
    database.enriched_rows = [
        {
            "id": "60000000-0000-0000-0000-000000000002",
            "cleansed_id": database.cleansed_rows[0]["id"],
            "institution_id": INSTITUTION_B,
            "url": URL_B,
            "status": "synced",
        }
    ]
    payload, _raw, _digest = approved_lot(database, selected_seed_urls=[URL_B])
    snapshot = payload["scope"][0]["snapshot"]
    snapshot["staging_rows"] = [
        {
            "id": database.staging_rows[0]["id"],
            "institution_id": database.staging_rows[0]["institution_id"],
            "url": database.staging_rows[0]["url"],
            "status": database.staging_rows[0]["status"],
            "content_hash": database.staging_rows[0]["content_hash"],
        }
    ]
    snapshot["cleansed_rows"] = [dict(database.cleansed_rows[0])]
    snapshot["enriched_rows"] = [dict(database.enriched_rows[0])]
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()
    approved = FG2ApprovedLotManifest.from_bytes(
        raw,
        payload,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
    )
    return payload, raw, digest, approved


def test_approved_lot_accepts_exact_processed_refresh_and_verifies_downstream_chain() -> None:
    database = BoundedReadDB()
    payload, _raw, _digest, approved = _approved_processed_refresh_lot(database)

    orchestrator.verify_approved_lot_scope(database, approved)

    assert payload["scope"][0]["kind"] == "refresh_existing"
    assert {table for table, _filters, _limit in database.scoped_reads} >= {
        "staging_raw",
        "courses",
        "cleansed_programs",
        "enriched_programs",
    }
    assert any("staging_id=in." in filters for table, filters, _limit in database.scoped_reads if table == "cleansed_programs")
    assert any("cleansed_id=in." in filters for table, filters, _limit in database.scoped_reads if table == "enriched_programs")


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        ("invalid_hash", "staging hash is invalid"),
        ("missing_course", "classification does not match its course row"),
        ("missing_cleansed", "verifiable downstream references"),
        ("missing_enriched", "verifiable downstream references"),
        ("unsupported_status", "protected staging state"),
        ("wrong_staging_reference", "conflicting staging-to-cleansed reference"),
        ("wrong_enriched_reference", "conflicting cleansed-to-enriched reference"),
        ("wrong_downstream_owner", "mismatched owner"),
    ],
)
def test_approved_lot_rejects_ambiguous_or_drifted_processed_refresh(
    mutation: str, message: str
) -> None:
    database = BoundedReadDB()
    payload, _raw, _digest, _approved = _approved_processed_refresh_lot(database)
    scope = payload["scope"][0]
    snapshot = scope["snapshot"]
    if mutation == "invalid_hash":
        snapshot["staging_rows"][0]["content_hash"] = "invalid"
    elif mutation == "missing_course":
        snapshot["course_rows"] = []
    elif mutation == "missing_cleansed":
        snapshot["cleansed_rows"] = []
    elif mutation == "missing_enriched":
        snapshot["enriched_rows"] = []
    elif mutation == "unsupported_status":
        snapshot["staging_rows"][0]["status"] = "processing"
    elif mutation == "wrong_staging_reference":
        snapshot["cleansed_rows"][0]["staging_id"] = "40000000-0000-0000-0000-000000000009"
    elif mutation == "wrong_enriched_reference":
        snapshot["enriched_rows"][0]["cleansed_id"] = "50000000-0000-0000-0000-000000000009"
    elif mutation == "wrong_downstream_owner":
        snapshot["enriched_rows"][0]["institution_id"] = INSTITUTION_A
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()

    with pytest.raises(InvalidControlledRun, match=message):
        FG2ApprovedLotManifest.from_bytes(
            raw,
            payload,
            expected_sha256=digest,
            expected_reference=payload["reference"],
            expected_source_sha=SOURCE_SHA,
        )


def _processed_refresh_harvester(database, approved):
    scope = approved.scope_for_institution(INSTITUTION_B)[0]
    harvester = object.__new__(UniversalHarvester)
    harvester.db = database
    harvester.institution = dict(database.institutions[1])
    harvester.controlled = True
    harvester.approved_lot = approved
    harvester.approved_lot_scope = {scope["url"]: scope}
    harvester.approved_lot_scope_verified_for_write = True
    harvester._discovered_rows_by_url = {}
    return harvester


def test_approved_processed_refresh_changed_content_revalidates_then_patches_exact_row() -> None:
    database = BoundedReadDB()
    _payload, _raw, _digest, approved = _approved_processed_refresh_lot(database)
    harvester = _processed_refresh_harvester(database, approved)
    prior_hash = database.staging_rows[0]["content_hash"]
    changed_html = "<html><body>changed synthetic approved refresh</body></html>"
    item = {
        "url": URL_B,
        "institution_id": INSTITUTION_B,
        "status": "pending",
        "raw_html": changed_html,
        "raw_name": "Synthetic course",
        "content_hash": hashlib.sha256(changed_html.encode()).hexdigest(),
    }
    row = {
        "id": STAGING_B,
        "url": URL_B,
        "status": "discovered",
        "original_status": "processed",
        "previous_content_hash": prior_hash,
        "kind": "refresh_existing",
        "course_id": COURSE_B,
    }

    promoted = harvester._promote_discovered_to_pending(row, item)

    assert promoted["id"] == STAGING_B
    assert promoted["status"] == "pending"
    assert promoted["content_hash"] == item["content_hash"]
    assert database.staging_rows[0]["status"] == "pending"
    assert len(database.writes) == 1
    assert "&status=eq.processed&content_hash=eq." in database.writes[0][1]
    assert {table for table, _filters, _limit in database.scoped_reads} >= {
        "staging_raw",
        "courses",
        "cleansed_programs",
        "enriched_programs",
    }


def test_approved_processed_refresh_identical_content_is_noop_without_write() -> None:
    database = BoundedReadDB()
    _payload, _raw, _digest, approved = _approved_processed_refresh_lot(database)
    harvester = _processed_refresh_harvester(database, approved)
    prior_html = "<html><body>previously synced synthetic course</body></html>"
    prior_hash = database.staging_rows[0]["content_hash"]
    item = {
        "url": URL_B,
        "institution_id": INSTITUTION_B,
        "status": "pending",
        "raw_html": prior_html,
        "raw_name": "Synthetic course",
        "content_hash": hashlib.sha256(prior_html.encode()).hexdigest(),
    }
    assert item["content_hash"] == prior_hash
    row = {
        "id": STAGING_B,
        "url": URL_B,
        "status": "discovered",
        "original_status": "processed",
        "previous_content_hash": prior_hash,
        "kind": "refresh_existing",
        "course_id": COURSE_B,
    }
    harvester.db.patch_exact_one_raise = Mock(wraps=database.patch_exact_one_raise)

    unchanged = harvester._promote_discovered_to_pending(row, item)

    assert unchanged["status"] == "processed"
    assert database.staging_rows[0]["status"] == "processed"
    harvester.db.patch_exact_one_raise.assert_not_called()
    assert database.writes == []


def test_approved_processed_refresh_revalidates_downstream_snapshot_before_patch() -> None:
    database = BoundedReadDB()
    _payload, _raw, _digest, approved = _approved_processed_refresh_lot(database)
    harvester = _processed_refresh_harvester(database, approved)
    database.enriched_rows[0]["status"] = "discarded"
    harvester.db.patch_exact_one_raise = Mock(wraps=database.patch_exact_one_raise)
    prior_hash = database.staging_rows[0]["content_hash"]
    changed_html = "<html><body>changed synthetic refresh</body></html>"
    item = {
        "url": URL_B,
        "institution_id": INSTITUTION_B,
        "status": "pending",
        "raw_html": changed_html,
        "raw_name": "Synthetic course",
        "content_hash": hashlib.sha256(changed_html.encode()).hexdigest(),
    }
    row = {
        "id": STAGING_B,
        "url": URL_B,
        "status": "discovered",
        "original_status": "processed",
        "previous_content_hash": prior_hash,
        "kind": "refresh_existing",
        "course_id": COURSE_B,
    }

    with pytest.raises(HarvesterRunError, match="state drifted before refresh write"):
        harvester._promote_discovered_to_pending(row, item)

    harvester.db.patch_exact_one_raise.assert_not_called()
    assert database.writes == []
    assert database.staging_rows[0]["status"] == "processed"


def test_controlled_promotion_rejects_redirect_identity_bound_to_discarded_staging_row() -> None:
    database = FakeDB()
    institution_id = "50d8779c-54fd-437e-b941-e817e202e60c"
    requested_url = "https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-inteligencia-artificial"
    resolved_url = "https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-e-inteligencia-artificial"
    old_row = {
        "id": "792b1600-9939-4cf3-95fd-5056d8f5d99c",
        "institution_id": institution_id,
        "url": requested_url,
        "effective_url": requested_url,
        "canonical_url": requested_url,
        "status": "discovered",
        "content_hash": "f05f5beb61a19d62b65c25530d4eda59ddfce2b8e8ba26c593203fd5a8d963ce",
    }
    discarded_row = {
        "id": "a1d10e6a-0058-4798-82ba-9cf86e0b5077",
        "institution_id": institution_id,
        "url": resolved_url,
        "effective_url": resolved_url,
        "canonical_url": resolved_url,
        "status": "discarded",
        "content_hash": "4ffc587dc49a2789acde46fdba984b698508f82ef49b49ba4580b75bd984427c",
        "discard_reason": None,
        "processing_error": None,
    }
    database.staging_rows = [old_row.copy(), discarded_row.copy()]
    harvester = object.__new__(UniversalHarvester)
    harvester.db = database
    harvester.institution = {"id": institution_id}
    harvester.controlled = True
    harvester.approved_lot = None
    harvester._discovered_rows_by_url = {}
    raw_html = "<html><body>synthetic redirected UTEC course</body></html>"
    item = {
        "url": requested_url,
        "effective_url": requested_url,
        "canonical_url": resolved_url,
        "institution_id": institution_id,
        "status": "pending",
        "raw_html": raw_html,
        "raw_name": "Ciencia de Datos e Inteligencia Artificial",
        "content_hash": hashlib.sha256(raw_html.encode("utf-8")).hexdigest(),
    }
    discovered = {
        "id": old_row["id"],
        "url": requested_url,
        "status": "discovered",
        "kind": "new_discovery",
    }

    with pytest.raises(HarvesterRunError, match="resolved staging identity is already bound"):
        harvester._promote_discovered_to_pending(discovered, item)

    assert database.writes == []
    assert database.staging_rows == [old_row, discarded_row]


def test_controlled_redirect_identity_without_existing_staging_alias_remains_eligible() -> None:
    database = FakeDB()
    institution_id = "50d8779c-54fd-437e-b941-e817e202e60c"
    requested_url = "https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-inteligencia-artificial"
    resolved_url = "https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-e-inteligencia-artificial"
    old_row = {
        "id": "792b1600-9939-4cf3-95fd-5056d8f5d99c",
        "institution_id": institution_id,
        "url": requested_url,
        "status": "discovered",
        "content_hash": "f05f5beb61a19d62b65c25530d4eda59ddfce2b8e8ba26c593203fd5a8d963ce",
    }
    database.staging_rows = [old_row.copy()]
    harvester = object.__new__(UniversalHarvester)
    harvester.db = database
    harvester.institution = {"id": institution_id}
    harvester.controlled = True
    harvester.approved_lot = None
    harvester._discovered_rows_by_url = {}
    raw_html = "<html><body>synthetic redirected UTEC course</body></html>"
    item = {
        "url": requested_url,
        "effective_url": resolved_url,
        "canonical_url": None,
        "institution_id": institution_id,
        "status": "pending",
        "raw_html": raw_html,
        "raw_name": "Ciencia de Datos e Inteligencia Artificial",
        "content_hash": hashlib.sha256(raw_html.encode("utf-8")).hexdigest(),
        "fg2_redirect_observation": {
            "schema_version": 1,
            "requested_url_sha256": url_sha256(requested_url),
            "final_url_sha256": url_sha256(resolved_url),
            "canonical_url_sha256": url_sha256(resolved_url),
            "hops": [],
        },
    }
    discovered = {
        "id": old_row["id"],
        "url": requested_url,
        "status": "discovered",
        "kind": "new_discovery",
    }

    promoted = harvester._promote_discovered_to_pending(discovered, item)

    assert promoted["status"] == "pending"
    assert database.staging_rows[0]["status"] == "pending"
    assert database.staging_rows[0]["effective_url"] == resolved_url
    assert database.staging_rows[0]["canonical_url"] is None
    assert len(database.writes) == 1
    assert "fg2_redirect_observation" not in database.writes[0][2]
    assert "fg2_redirect_observation" not in database.staging_rows[0]


def test_controlled_redirect_identity_lookup_failure_fails_closed() -> None:
    database = FakeDB()
    institution_id = "50d8779c-54fd-437e-b941-e817e202e60c"
    requested_url = "https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-inteligencia-artificial"
    resolved_url = "https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-e-inteligencia-artificial"
    old_row = {
        "id": "792b1600-9939-4cf3-95fd-5056d8f5d99c",
        "institution_id": institution_id,
        "url": requested_url,
        "status": "discovered",
        "content_hash": "f05f5beb61a19d62b65c25530d4eda59ddfce2b8e8ba26c593203fd5a8d963ce",
    }
    database.staging_rows = [old_row.copy()]
    database.select_pipeline_raise = Mock(side_effect=RuntimeError("synthetic read failure"))
    harvester = object.__new__(UniversalHarvester)
    harvester.db = database
    harvester.institution = {"id": institution_id}
    harvester.controlled = True
    harvester.approved_lot = None
    harvester._discovered_rows_by_url = {}
    raw_html = "<html><body>synthetic redirected UTEC course</body></html>"
    item = {
        "url": requested_url,
        "effective_url": resolved_url,
        "canonical_url": resolved_url,
        "institution_id": institution_id,
        "status": "pending",
        "raw_html": raw_html,
        "raw_name": "Ciencia de Datos e Inteligencia Artificial",
        "content_hash": hashlib.sha256(raw_html.encode("utf-8")).hexdigest(),
    }

    with pytest.raises(HarvesterRunError, match="failed to verify resolved staging identity"):
        harvester._promote_discovered_to_pending(
            {"id": old_row["id"], "url": requested_url, "status": "discovered", "kind": "new_discovery"},
            item,
        )

    assert database.writes == []
    assert database.staging_rows == [old_row]


@pytest.mark.parametrize(
    "alias_url",
    [
        "https://B.EXAMPLE/en/programs/",
        "https://b.example/programs/",
    ],
)
def test_approved_lot_alias_validation_uses_bounded_url_reads(alias_url: str) -> None:
    database = BoundedReadDB()
    database.staging_rows[0]["url"] = alias_url
    database.course_rows[0]["url"] = alias_url
    payload, raw, digest = approved_lot(database)
    approved = FG2ApprovedLotManifest.from_bytes(
        raw,
        payload,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
    )

    orchestrator.verify_approved_lot_scope(database, approved)

    assert database.scoped_reads
    assert all(filters and limit == 2 for _table, filters, limit in database.scoped_reads)
    assert {table for table, _filters, _limit in database.scoped_reads} >= {
        "staging_raw",
        "courses",
        "cleansed_programs",
        "enriched_programs",
    }


def test_approved_lot_course_alias_reads_obey_final_url_budget_and_cover_all_aliases() -> None:
    database = BoundedReadDB()
    urls = [f"https://b.example/programs/course-{index:02d}" for index in range(10)]
    approved = approved_lot_for_urls(database, urls)

    orchestrator.verify_approved_lot_scope(database, approved)

    course_reads = [
        (filters, limit)
        for table, filters, limit in database.scoped_reads
        if table == "courses"
    ]
    course_request_urls = [
        request_url
        for table, request_url in database.request_urls
        if table == "courses"
    ]
    assert len(course_reads) == 1
    assert all(limit == len(urls) + 1 for _filters, limit in course_reads)
    assert all(len(request_url) <= fg2_run.APPROVED_SNAPSHOT_MAX_URL_CHARS for request_url in course_request_urls)

    aliases = set()
    for url in urls:
        identity = fg2_run.course_identity_url(url)
        aliases.update((url, identity))
        for suffix in fg2_run._CLEANSING_URL_SUFFIXES:
            detail_alias = fg2_run._approved_scope_url(f"{identity.rstrip('/')}/{suffix}")
            if fg2_run.course_identity_url(detail_alias) == identity:
                aliases.add(detail_alias)
    patterns = [unquote(filters.removeprefix("url=match.")) for filters, _limit in course_reads]
    assert all(any(re.fullmatch(pattern, alias) for pattern in patterns) for alias in aliases)


def test_approved_lot_pipeline_url_alias_reads_obey_final_url_budget_and_cover_all_urls() -> None:
    database = BoundedReadDB()
    urls = []
    for index in range(10):
        prefix = f"https://b.example/programs/course-{index:02d}-"
        urls.append(prefix + "a" * (1100 - len(prefix)))
    approved = approved_lot_for_urls(database, urls)

    orchestrator.verify_approved_lot_scope(database, approved)

    for table in ("staging_raw", "cleansed_programs", "enriched_programs"):
        reads = [
            (filters, limit)
            for read_table, filters, limit in database.scoped_reads
            if read_table == table and filters.startswith("url=match.")
        ]
        request_urls = [
            request_url
            for request_table, request_url in database.request_urls
            if request_table == table and "&url=match." in request_url
        ]
        assert len(reads) == 1
        assert all(limit == len(urls) + 1 for _filters, limit in reads)
        assert all(len(request_url) <= fg2_run.APPROVED_SNAPSHOT_MAX_URL_CHARS for request_url in request_urls)

        patterns = [unquote(filters.removeprefix("url=match.")) for filters, _limit in reads]
        assert all(any(re.fullmatch(pattern, url) for pattern in patterns) for url in urls)


def test_long_course_aliases_compact_shared_paths_without_changing_matches() -> None:
    database = BoundedReadDB()
    base = "https://b.example/programs/course-"
    urls = [
        base + f"{index:02d}-" + "a" * (2048 - len(base) - len(f"{index:02d}-"))
        for index in range(10)
    ]
    candidates = fg2_run._course_url_alias_candidates(urls)
    filters = fg2_run.course_url_alias_filters(urls, client=database, limit=len(urls) + 1)
    request_urls = [
        f"{database.supabase_url}/rest/v1/courses?select={fg2_run._COURSE_LOOKUP_COLUMNS}"
        f"&{query_filter}&order=id.asc&limit={len(urls) + 1}"
        for query_filter in filters
    ]
    actual_patterns = [unquote(item.removeprefix("url=match.")) for item in filters]
    original_patterns = [fg2_run._approved_url_alias_pattern(url) for url in candidates]

    root_url = "https://b.example/"
    root_pattern = unquote(fg2_run.approved_url_alias_filter([root_url]).removeprefix("url=match."))
    reference_root_pattern = fg2_run._approved_url_alias_pattern(root_url)
    for variant in (
        root_url,
        "https://b.example//",
        "https://b.example/en/",
        "https://b.example/en//",
        "https://b.example/?source=fixture",
        "https://b.example/en/?source=fixture",
        "https://b.example/programs",
    ):
        assert bool(re.fullmatch(root_pattern, variant)) is bool(
            re.fullmatch(reference_root_pattern, variant)
        )

    assert len(filters) == 1
    assert all(len(request_url) <= fg2_run.APPROVED_SNAPSHOT_MAX_URL_CHARS for request_url in request_urls)
    for candidate in candidates:
        variants = (
            candidate,
            f"{candidate}/",
            f"{candidate}?source=fixture",
            f"{candidate}#section",
            candidate.replace("https://b.example", "HTTPS://B.EXAMPLE", 1),
            candidate.replace("/programs/", "/programs/en/", 1),
            f"{candidate}-not-approved",
        )
        for variant in variants:
            expected = any(re.fullmatch(pattern, variant) for pattern in original_patterns)
            actual = any(re.fullmatch(pattern, variant) for pattern in actual_patterns)
            assert actual is expected

    pipeline_tables = (
        ("staging_raw", "id,institution_id,url,status,content_hash"),
        ("cleansed_programs", "id,staging_id,institution_id,url,status"),
        ("enriched_programs", "id,cleansed_id,institution_id,url,status"),
    )
    for table, columns in pipeline_tables:
        pipeline_filters = fg2_run._bounded_url_alias_filters(
            urls,
            client=database,
            table=table,
            columns=columns,
            limit=len(urls) + 1,
        )
        assert len(pipeline_filters) == 1
        pipeline_url = (
            f"{database.supabase_url}/rest/v1/{table}?select={columns}"
            f"&{pipeline_filters[0]}&order=id.asc&limit={len(urls) + 1}"
        )
        assert len(pipeline_url) <= fg2_run.APPROVED_SNAPSHOT_MAX_URL_CHARS
        pipeline_pattern = unquote(pipeline_filters[0].removeprefix("url=match."))
        original_pipeline_patterns = [fg2_run._approved_url_alias_pattern(url) for url in urls]
        for url in urls:
            variants = (url, f"{url}/", f"{url}?source=fixture", url.replace("/programs/", "/programs/en/", 1))
            for variant in variants:
                expected = any(re.fullmatch(pattern, variant) for pattern in original_pipeline_patterns)
                assert bool(re.fullmatch(pipeline_pattern, variant)) is expected

    with pytest.raises(fg2_run.InvalidControlledRun, match="approved FG2 lot exceeds its size limit"):
        approved_lot_for_urls(BoundedReadDB(), urls)


def test_valid_long_url_lot_alias_reads_stay_bounded() -> None:
    base = "https://b.example/programs/course-"
    urls = [
        base + f"{index:02d}-" + "a" * (2048 - len(base) - len(f"{index:02d}-"))
        for index in range(6)
    ]
    database = BoundedReadDB()
    approved = approved_lot_for_urls(database, urls)
    orchestrator.verify_approved_lot_scope(database, approved)
    reads_by_table = {}
    for table, _filters, _limit in database.scoped_reads:
        reads_by_table[table] = reads_by_table.get(table, 0) + 1
    assert reads_by_table == {
        "staging_raw": 1,
        "courses": 1,
        "cleansed_programs": 1,
        "enriched_programs": 1,
    }

    high_entropy_base = "https://b.example/programs/"
    high_entropy_urls = [
        high_entropy_base
        + hashlib.shake_256(f"long-url-{index}".encode()).hexdigest(1024)[
            : 2048 - len(high_entropy_base)
        ]
        for index in range(6)
    ]
    high_entropy_database = BoundedReadDB()
    high_entropy_approved = approved_lot_for_urls(high_entropy_database, high_entropy_urls)
    orchestrator.verify_approved_lot_scope(high_entropy_database, high_entropy_approved)
    high_entropy_reads_by_table = {}
    for table, _filters, _limit in high_entropy_database.scoped_reads:
        high_entropy_reads_by_table[table] = high_entropy_reads_by_table.get(table, 0) + 1
    assert high_entropy_reads_by_table == {
        "staging_raw": 2,
        "courses": 2,
        "cleansed_programs": 2,
        "enriched_programs": 2,
    }
    assert all(
        len(request_url) <= fg2_run.APPROVED_SNAPSHOT_MAX_URL_CHARS
        for _table, request_url in high_entropy_database.request_urls
    )


def test_many_path_segments_use_iterative_alias_trie() -> None:
    high_entropy_base = "https://b.example/programs/"
    deep_segment_url = high_entropy_base + "a/" * 1010
    deep_segment_pattern = unquote(
        fg2_run.approved_url_alias_filter([deep_segment_url]).removeprefix("url=match.")
    )
    reference_deep_pattern = fg2_run._approved_url_alias_pattern(deep_segment_url)
    for variant in (
        deep_segment_url,
        deep_segment_url.rstrip("/"),
        deep_segment_url.replace("/programs/", "/programs/en/", 1),
        f"{deep_segment_url}?source=fixture",
    ):
        assert bool(re.fullmatch(deep_segment_pattern, variant)) is bool(
            re.fullmatch(reference_deep_pattern, variant)
        )


def test_approved_course_alias_rejects_single_filter_over_url_budget(monkeypatch) -> None:
    database = BoundedReadDB()
    monkeypatch.setattr(fg2_run, "APPROVED_SNAPSHOT_MAX_URL_CHARS", 300)
    long_url = f"https://b.example/programs/{'a' * 256}"

    with pytest.raises(
        fg2_run.InvalidControlledRun,
        match="approved course URL alias exceeds the bounded request URL size",
    ):
        fg2_run.course_url_alias_filters([long_url], client=database, limit=2)


def test_approved_lot_deduplicates_course_ids_repeated_across_alias_chunks(monkeypatch) -> None:
    database = BoundedReadDB()
    approved = approved_lot_for_urls(database, [URL_B])
    expected_course_id = database.course_rows[0]["id"]
    monkeypatch.setattr(fg2_run, "APPROVED_SNAPSHOT_MAX_URL_CHARS", 500)
    original_select = database.select_service_raise

    def repeat_course_match(table: str, **kwargs):
        if table != "courses":
            return original_select(table, **kwargs)
        database._select_scoped(table, [], **kwargs)
        database.course_result_ids.append((expected_course_id,))
        return [dict(database.course_rows[0])]

    monkeypatch.setattr(database, "select_service_raise", repeat_course_match)

    orchestrator.verify_approved_lot_scope(database, approved)

    repeated_ids = [row_id for batch in database.course_result_ids for row_id in batch]
    assert len(database.course_result_ids) > 1
    assert repeated_ids.count(expected_course_id) > 1


def test_approved_lot_detects_course_alias_ambiguity_across_chunks(monkeypatch) -> None:
    database = BoundedReadDB()
    detail_url = f"{URL_B}/presentacion"
    approved = approved_lot_for_urls(database, [detail_url])
    expected_course_id = database.course_rows[0]["id"]
    database.course_rows.append(
        {
            "id": "70000000-0000-0000-0000-000000000099",
            "institution_id": INSTITUTION_B,
            "url": URL_B,
            "is_active": True,
            "is_verified": True,
            "last_404_at": None,
        }
    )
    monkeypatch.setattr(fg2_run, "APPROVED_SNAPSHOT_MAX_URL_CHARS", 500)

    with pytest.raises(orchestrator.InvalidControlledRun, match="canonical course URL is ambiguous"):
        orchestrator.verify_approved_lot_scope(database, approved)

    returned_ids = {row_id for batch in database.course_result_ids for row_id in batch}
    assert len(database.course_result_ids) > 1
    assert returned_ids == {expected_course_id, "70000000-0000-0000-0000-000000000099"}


def test_approved_lot_preflight_error_label_separates_read_failure_from_snapshot_mismatch() -> None:
    read_error = orchestrator.DatabaseAPIError(
        "DB select failed for courses: HTTP 400",
        table="courses",
        status_code=400,
    )
    mismatch = fg2_run.InvalidControlledRun("approved FG2 lot state drift detected")

    assert _approved_lot_preflight_error_label(read_error) == (
        "database_read_failed table=courses http_status=400"
    )
    assert _approved_lot_preflight_error_label(mismatch) == (
        "snapshot_mismatch: InvalidControlledRun"
    )


def test_approved_lot_new_staging_alias_check_uses_bounded_url_read() -> None:
    database = BoundedReadDB()
    payload, raw, digest = approved_lot(database)
    payload["scope"][0]["snapshot"]["staging_rows"] = []
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()
    approved = FG2ApprovedLotManifest.from_bytes(
        raw,
        payload,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
    )
    database.staging_rows = []
    harvester = object.__new__(UniversalHarvester)
    harvester.db = database
    harvester.institution = {"id": INSTITUTION_B}
    harvester.approved_lot = approved
    harvester.approved_lot_scope = {
        item["url"]: item for item in approved.scope_for_institution(INSTITUTION_B)
    }

    assert harvester._select_staging_rows_by_url(URL_B) == []
    assert len(database.scoped_reads) == 1
    table, filters, limit = database.scoped_reads[0]
    assert table == "staging_raw"
    assert filters.startswith(f"institution_id=eq.{INSTITUTION_B}&url=match.")
    assert limit == 2

    database.staging_rows.append(
        {
            "id": "70000000-0000-0000-0000-000000000098",
            "institution_id": INSTITUTION_A,
            "url": "https://b.example/en/programs/",
            "status": "discovered",
            "content_hash": "e" * 64,
        }
    )
    assert harvester._select_staging_rows_by_url(URL_B) == []

    database.staging_rows.append(
        {
            "id": STAGING_B,
            "institution_id": INSTITUTION_B,
            "url": "https://b.example/en/programs/",
            "status": "discovered",
            "content_hash": "f" * 64,
        }
    )
    with pytest.raises(HarvesterRunError, match="staging identity appeared after preflight"):
        harvester._select_staging_rows_by_url(URL_B)
    assert database.writes == []


def test_approved_lot_detects_new_query_alias_with_bounded_reads() -> None:
    database = BoundedReadDB()
    payload, raw, digest = approved_lot(database)
    approved = FG2ApprovedLotManifest.from_bytes(
        raw,
        payload,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
    )
    database.course_rows.append(
        {
            "id": "70000000-0000-0000-0000-000000000099",
            "institution_id": INSTITUTION_B,
            "url": f"{URL_B}?source=late-alias",
            "is_active": True,
            "is_verified": True,
            "last_404_at": None,
        }
    )

    with pytest.raises(orchestrator.InvalidControlledRun, match="canonical course URL is ambiguous"):
        orchestrator.verify_approved_lot_scope(database, approved)


@pytest.mark.parametrize(
    ("table", "expected_message"),
    [
        ("courses", "canonical course URL is ambiguous"),
        ("staging_raw", "canonical staging URL is ambiguous"),
    ],
)
def test_approved_lot_rejects_canonical_alias_drift_before_harvester(
    tmp_path, table: str, expected_message: str
) -> None:
    database = FakeDB()
    approved = approved_lot(database)
    if table == "courses":
        database.course_rows.append(
            {
                "id": "70000000-0000-0000-0000-000000000099",
                "institution_id": INSTITUTION_B,
                "url": f"{URL_B}/",
                "is_active": True,
                "is_verified": True,
            }
        )
    else:
        database.staging_rows.append(
            {
                "id": "40000000-0000-0000-0000-000000000099",
                "institution_id": INSTITUTION_B,
                "url": f"{URL_B}/",
                "status": "discovered",
                "content_hash": "e" * 64,
            }
        )
    approved_manifest = FG2ApprovedLotManifest.from_bytes(
        approved[1],
        approved[0],
        expected_sha256=approved[2],
        expected_reference=approved[0]["reference"],
        expected_source_sha=SOURCE_SHA,
    )
    with pytest.raises(orchestrator.InvalidControlledRun, match=expected_message):
        orchestrator.verify_approved_lot_scope(database, approved_manifest)

    started: list[list[str]] = []

    result, _payload, _raw, _digest, _approved_path, _cohort_path = run_approved_dispatch(
        database,
        tmp_path,
        source_runner=lambda _script, args, **_kwargs: started.append(list(args)) or False,
        approved=approved,
    )

    assert result == 1
    assert started == []
    assert database.writes == []


@pytest.mark.parametrize("drift_field", ["effective_url", "canonical_url"])
def test_approved_lot_revalidates_staging_effective_and_canonical_urls(drift_field: str) -> None:
    database = FakeDB()
    database.staging_rows[0].update({"effective_url": URL_B, "canonical_url": URL_B})
    payload, _raw, _digest = approved_lot(database, selection_mode="reviewed_exact")
    expected_staging = payload["scope"][0]["snapshot"]["staging_rows"][0]
    expected_staging.update({"effective_url": URL_B, "canonical_url": URL_B})
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()
    approved = FG2ApprovedLotManifest.from_bytes(
        raw,
        payload,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
        expected_selection_mode="reviewed_exact",
    )

    orchestrator.verify_approved_lot_scope(database, approved)
    database.staging_rows[0][drift_field] = "https://b.example/programs/drifted"

    with pytest.raises(orchestrator.InvalidControlledRun, match="database state drift"):
        orchestrator.verify_approved_lot_scope(database, approved)


def test_harvester_reads_approved_course_and_staging_rows_by_exact_id() -> None:
    database = FakeDB()
    alias_url = f"{URL_B}/"
    database.staging_rows[0]["url"] = alias_url
    database.course_rows[0]["url"] = alias_url
    payload, raw, digest = approved_lot(database)
    approved = FG2ApprovedLotManifest.from_bytes(
        raw,
        payload,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
    )
    harvester = object.__new__(UniversalHarvester)
    harvester.db = database
    harvester.institution = {"id": INSTITUTION_B}
    harvester.approved_lot = approved
    harvester._discovered_rows_by_url = {}
    harvester.approved_lot_scope = {
        item["url"]: item for item in approved.scope_for_institution(INSTITUTION_B)
    }

    staging = harvester._select_staging_rows_by_url(URL_B)
    course = harvester._course_for_refresh(URL_B)

    assert staging == database.staging_rows
    assert staging[0]["url"] == alias_url
    assert course == {
        "kind": "refresh_existing",
        "course_id": COURSE_B,
        "course_is_active": True,
        "course_is_verified": True,
        "course_url": alias_url,
        "course_last_404_at": None,
    }
    harvester.controlled = True
    harvester.approved_lot_scope_verified_for_write = True
    harvester._preflight_approved_scope_before_write(URL_B, staging, course)
    raw_html = "<html><body>synthetic refreshed program</body></html>"
    item = {
        "url": URL_B,
        "institution_id": INSTITUTION_B,
        "status": "pending",
        "raw_html": raw_html,
        "raw_name": "Synthetic program",
        "content_hash": hashlib.sha256(raw_html.encode()).hexdigest(),
    }
    promoted = harvester._promote_discovered_to_pending(
        {"id": STAGING_B, "url": URL_B},
        item,
    )

    assert promoted["url"] == alias_url
    assert database.staging_rows[0]["url"] == alias_url
    assert database.staging_rows[0]["status"] == "pending"


def test_approved_lot_manifest_hash_matches_exact_alias_url_persisted_to_staging(tmp_path: Path) -> None:
    database = FakeDB()
    alias_url = "https://b.example/en/programs/"
    database.staging_rows[0]["url"] = alias_url
    database.course_rows[0]["url"] = alias_url
    payload, raw, digest = approved_lot(database)
    approved = FG2ApprovedLotManifest.from_bytes(
        raw,
        payload,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
    )
    scope = approved.scope_for_institution(INSTITUTION_B)[0]
    cohort_path = tmp_path / "result-cohort.json"
    initialize_manifest(
        cohort_path,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        institutions=[
            {
                "institution_id": INSTITUTION_B,
                "profile_sha256": payload["institutions"][0]["profile_sha256"],
                "seed_sha256": payload["institutions"][0]["seed_sha256"],
                "http_requests": 0,
                "unique_urls": 0,
                "result": "preflight_passed",
            }
        ],
        approved_lot_reference=payload["reference"],
        approved_lot_sha256=digest,
    )
    harvester = object.__new__(UniversalHarvester)
    harvester.db = database
    harvester.institution = {"id": INSTITUTION_B}
    harvester.controlled = True
    harvester.approved_lot = approved
    harvester.approved_lot_scope = {URL_B: scope}
    harvester.approved_lot_scope_verified_for_write = True
    harvester._discovered_rows_by_url = {
        URL_B: {
            "id": STAGING_B,
            "url": URL_B,
            "status": "discovered",
            "kind": "refresh_existing",
            "course_id": COURSE_B,
        }
    }
    harvester.cohort_manifest_path = cohort_path
    raw_html = "<html><body>synthetic refreshed program</body></html>"
    item = {
        "url": URL_B,
        "institution_id": INSTITUTION_B,
        "status": "pending",
        "raw_html": raw_html,
        "raw_name": "Synthetic program",
        "content_hash": hashlib.sha256(raw_html.encode()).hexdigest(),
    }

    promoted = harvester._save_to_staging(item)
    manifest = FG2CohortManifest.load(cohort_path, allow_empty=True)

    assert promoted["url"] == alias_url
    assert database.staging_rows[0]["status"] == "pending"
    assert database.staging_rows[0]["url"] == alias_url
    assert manifest.payload["entries"][0]["url_sha256"] == url_sha256(alias_url)


def test_failed_discovered_promotion_does_not_enter_controlled_manifest(tmp_path: Path) -> None:
    database = FakeDB()
    payload, raw, digest = approved_lot(database)
    approved = FG2ApprovedLotManifest.from_bytes(
        raw,
        payload,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
    )
    scope = approved.scope_for_institution(INSTITUTION_B)[0]
    cohort_path = tmp_path / "result-cohort.json"
    initialize_manifest(
        cohort_path,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        institutions=[
            {
                "institution_id": INSTITUTION_B,
                "profile_sha256": payload["institutions"][0]["profile_sha256"],
                "seed_sha256": payload["institutions"][0]["seed_sha256"],
                "http_requests": 0,
                "unique_urls": 0,
                "result": "preflight_passed",
            }
        ],
        approved_lot_reference=payload["reference"],
        approved_lot_sha256=digest,
    )
    harvester = object.__new__(UniversalHarvester)
    harvester.db = database
    harvester.institution = {"id": INSTITUTION_B}
    harvester.controlled = True
    harvester.approved_lot = approved
    harvester.approved_lot_scope = {URL_B: scope}
    harvester.approved_lot_scope_verified_for_write = True
    harvester._discovered_rows_by_url = {
        URL_B: {
            "id": STAGING_B,
            "url": URL_B,
            "status": "discovered",
            "kind": "refresh_existing",
            "course_id": COURSE_B,
        }
    }
    harvester.cohort_manifest_path = cohort_path
    database.patch_exact_one_raise = Mock(
        side_effect=HarvesterRunError("synthetic pending PATCH failure")
    )
    raw_html = "<html><body>synthetic refreshed program</body></html>"
    item = {
        "url": URL_B,
        "institution_id": INSTITUTION_B,
        "status": "pending",
        "raw_html": raw_html,
        "raw_name": "Synthetic program",
        "content_hash": hashlib.sha256(raw_html.encode()).hexdigest(),
    }

    with pytest.raises(HarvesterRunError, match="pending promotion result is ambiguous"):
        harvester._save_to_staging(item)

    database.patch_exact_one_raise.assert_called_once()
    manifest = FG2CohortManifest.load(cohort_path, allow_empty=True)
    assert manifest.payload["entries"] == []
    assert database.staging_rows[0]["status"] == "discovered"


def test_lost_promotion_response_reconciles_exact_pending_row_into_manifest(tmp_path: Path) -> None:
    database = FakeDB()
    payload, raw, digest = approved_lot(database)
    approved = FG2ApprovedLotManifest.from_bytes(
        raw,
        payload,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
    )
    scope = approved.scope_for_institution(INSTITUTION_B)[0]
    cohort_path = tmp_path / "result-cohort.json"
    initialize_manifest(
        cohort_path,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        institutions=[
            {
                "institution_id": INSTITUTION_B,
                "profile_sha256": payload["institutions"][0]["profile_sha256"],
                "seed_sha256": payload["institutions"][0]["seed_sha256"],
                "http_requests": 0,
                "unique_urls": 0,
                "result": "preflight_passed",
            }
        ],
        approved_lot_reference=payload["reference"],
        approved_lot_sha256=digest,
    )
    harvester = object.__new__(UniversalHarvester)
    harvester.db = database
    harvester.institution = {"id": INSTITUTION_B}
    harvester.controlled = True
    harvester.approved_lot = approved
    harvester.approved_lot_scope = {URL_B: scope}
    harvester.approved_lot_scope_verified_for_write = True
    harvester._discovered_rows_by_url = {
        URL_B: {
            "id": STAGING_B,
            "url": URL_B,
            "status": "discovered",
            "kind": "refresh_existing",
            "course_id": COURSE_B,
        }
    }
    harvester.cohort_manifest_path = cohort_path
    raw_html = "<html><body>synthetic refreshed program</body></html>"
    item = {
        "url": URL_B,
        "institution_id": INSTITUTION_B,
        "status": "pending",
        "raw_html": raw_html,
        "raw_name": "Synthetic program",
        "content_hash": hashlib.sha256(raw_html.encode()).hexdigest(),
    }

    def apply_patch_then_lose_response(table, _filters, data, expected_id):
        row = next(row for row in database.staging_rows if row["id"] == expected_id)
        row.update(data)
        database.writes.append((table, _filters, dict(data)))
        raise HarvesterRunError("synthetic response lost after PATCH applied")

    database.patch_exact_one_raise = Mock(side_effect=apply_patch_then_lose_response)
    original_select = database.select_pipeline_raise
    database.select_pipeline_raise = Mock(wraps=original_select)

    promoted = harvester._save_to_staging(item)
    manifest = FG2CohortManifest.load(cohort_path, allow_empty=True)

    assert promoted["id"] == STAGING_B
    assert promoted["url"] == URL_B
    assert promoted["status"] == "pending"
    assert promoted["institution_id"] == INSTITUTION_B
    assert promoted["content_hash"] == item["content_hash"]
    assert manifest.payload["entries"] == [
        {
            "institution_id": INSTITUTION_B,
            "staging_id": STAGING_B,
            "course_id": COURSE_B,
            "url_sha256": url_sha256(URL_B),
            "cleansed_url_sha256": cleansed_url_sha256_for_record(URL_B),
            "content_sha256": item["content_hash"],
            "kind": "refresh_existing",
        }
    ]
    database.select_pipeline_raise.assert_called_once_with(
        "staging_raw",
        filters=f"id=eq.{STAGING_B}",
        columns="id,url,status,institution_id,content_hash,effective_url,canonical_url",
        limit=2,
    )


def test_schedule_refresh_resolves_cleansing_suffix_to_existing_course_id() -> None:
    database = FakeDB()
    alias_url = f"{URL_B}/presentacion"
    harvester = object.__new__(UniversalHarvester)
    harvester.db = database
    harvester.institution = {"id": INSTITUTION_B}
    harvester.approved_lot = None

    course = harvester._course_for_refresh(alias_url)

    assert course == {"kind": "refresh_existing", "course_id": COURSE_B}


def test_schedule_refresh_resolves_language_alias_to_existing_course_id() -> None:
    database = FakeDB()
    database.course_rows[0]["url"] = URL_B.replace("https://b.example/", "https://b.example/en/", 1)
    harvester = object.__new__(UniversalHarvester)
    harvester.db = database
    harvester.institution = {"id": INSTITUTION_B}
    harvester.approved_lot = None

    course = harvester._course_for_refresh(URL_B)

    assert course == {"kind": "refresh_existing", "course_id": COURSE_B}


@pytest.mark.parametrize("requested_url", [URL_B, f"{URL_B}/presentacion"])
def test_schedule_refresh_finds_existing_course_stored_as_detail_alias(requested_url: str) -> None:
    database = FakeDB()
    database.course_rows[0]["url"] = f"{URL_B}/presentacion"
    database.course_rows.append(
        {
            "id": "70000000-0000-0000-0000-000000000099",
            "institution_id": INSTITUTION_B,
            "url": f"{URL_B}/presentacion-extra",
            "is_active": True,
            "is_verified": True,
        }
    )
    harvester = object.__new__(UniversalHarvester)
    harvester.db = database
    harvester.institution = {"id": INSTITUTION_B}
    harvester.approved_lot = None

    course = harvester._course_for_refresh(requested_url)

    assert course == {"kind": "refresh_existing", "course_id": COURSE_B}


def _processed_schedule_refresh(tmp_path: Path, database_factory=FakeDB):
    database = database_factory()
    previous_html = "<html><body>prior synced course</body></html>"
    database.staging_rows[0].update(
        status="processed",
        content_hash=hashlib.sha256(previous_html.encode()).hexdigest(),
        raw_html=previous_html,
    )
    cohort_path = tmp_path / "processed-refresh-cohort.json"
    initialize_manifest(
        cohort_path,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        institutions=[
            {
                "institution_id": INSTITUTION_B,
                "profile_sha256": "b" * 64,
                "seed_sha256": "c" * 64,
                "http_requests": 0,
                "unique_urls": 0,
                "result": "preflight_passed",
            }
        ],
    )
    harvester = object.__new__(UniversalHarvester)
    harvester.db = database
    harvester.institution = {"id": INSTITUTION_B}
    harvester.controlled = True
    harvester.scheduled_cohort = True
    harvester.approved_lot = None
    harvester.cohort_manifest_path = cohort_path
    harvester._discovered_rows_by_url = {}
    harvester._recorded_discovery_ids = set()
    harvester._recorded_blocker_ids = set()
    harvester.approved_lot_scope_verified_for_write = False
    harvester._select_staging_rows_by_url = Mock(return_value=[database.staging_rows[0]])
    return database, harvester, cohort_path


def test_processed_refresh_requeues_only_changed_html_with_exact_identity_and_hash(tmp_path: Path) -> None:
    database, harvester, cohort_path = _processed_schedule_refresh(tmp_path)
    discovered = harvester._save_discovered_url(URL_B)
    changed_html = "<html><body>updated synthetic course</body></html>"
    item = {
        "url": URL_B,
        "institution_id": INSTITUTION_B,
        "status": "pending",
        "raw_html": changed_html,
        "raw_name": "Synthetic course",
        "content_hash": hashlib.sha256(changed_html.encode()).hexdigest(),
    }

    promoted = harvester._save_to_staging(item)
    manifest = FG2CohortManifest.load(cohort_path, allow_empty=True)

    assert discovered["status"] == "discovered"
    assert discovered["original_status"] == "processed"
    assert discovered["kind"] == "refresh_existing"
    assert database.staging_rows[0]["id"] == STAGING_B
    assert database.staging_rows[0]["status"] == "pending"
    assert database.staging_rows[0]["content_hash"] == item["content_hash"]
    assert database.writes[-1][1].endswith(
        f"&status=eq.processed&content_hash=eq.{hashlib.sha256(b'<html><body>prior synced course</body></html>').hexdigest()}"
    )
    assert manifest.payload["discovery_rows"] == [
        {
            "institution_id": INSTITUTION_B,
            "staging_id": STAGING_B,
            "url_sha256": url_sha256(URL_B),
            "initial_status": "processed",
            "kind": "refresh_existing",
            "course_id": COURSE_B,
            "content_sha256": hashlib.sha256(b"<html><body>prior synced course</body></html>").hexdigest(),
        }
    ]
    assert manifest.payload["entries"][0]["kind"] == "refresh_existing"
    assert manifest.payload["entries"][0]["course_id"] == COURSE_B
    assert promoted["status"] == "pending"


def test_scheduled_processed_refresh_manifest_hashes_the_persisted_alias_url(tmp_path: Path) -> None:
    database, harvester, cohort_path = _processed_schedule_refresh(tmp_path)
    persisted_alias = f"{URL_B}/"
    database.staging_rows[0]["url"] = persisted_alias
    database.course_rows[0]["url"] = persisted_alias
    discovered = harvester._save_discovered_url(URL_B)
    changed_html = "<html><body>scheduled alias content changed</body></html>"
    item = {
        "url": URL_B,
        "institution_id": INSTITUTION_B,
        "status": "pending",
        "raw_html": changed_html,
        "raw_name": "Synthetic course",
        "content_hash": hashlib.sha256(changed_html.encode()).hexdigest(),
    }

    promoted = harvester._save_to_staging(item)
    manifest = FG2CohortManifest.load(cohort_path, allow_empty=True)

    assert discovered["expected_staging_url"] == persisted_alias
    assert promoted["url"] == persisted_alias
    assert database.staging_rows[0]["url"] == persisted_alias
    assert manifest.payload["discovery_rows"][0]["url_sha256"] == url_sha256(persisted_alias)
    assert manifest.payload["entries"][0]["url_sha256"] == url_sha256(persisted_alias)
    assert manifest.payload["entries"][0]["cleansed_url_sha256"] == cleansed_url_sha256_for_record(URL_B)


def test_fg2_292_trailing_slash_cas_rejection_is_fixed_without_rewriting_identity(tmp_path: Path) -> None:
    persisted_alias = f"{URL_B}/"

    def fixture(name: str):
        database, harvester, cohort_path = _processed_schedule_refresh(
            tmp_path / name, database_factory=PersistedUrlCasFakeDB
        )
        row = database.staging_rows[0]
        row.update(
            url=persisted_alias,
            canonical_url=URL_B,
            effective_url=URL_B,
        )
        del harvester._select_staging_rows_by_url
        harvester._staging_rows_by_url = {}
        return database, harvester, cohort_path, row

    changed_html = "<html><body>new public course content</body></html>"
    item = {
        "url": URL_B,
        "institution_id": INSTITUTION_B,
        "status": "pending",
        "raw_html": changed_html,
        "raw_name": "Synthetic course",
        "content_hash": hashlib.sha256(changed_html.encode()).hexdigest(),
    }

    # Reproduce the pre-fix cache assignment exactly: the normalized alias is
    # placed back into the row used to build PostgREST's exact CAS predicate.
    old_db, old_harvester, _old_manifest, old_row = fixture("pre-fix")
    actual_selector = old_harvester._select_staging_rows_by_url

    def legacy_selector(url: str):
        rows = actual_selector(url)
        if not rows:
            return rows
        normalized = harvester_module.normalize_url(url)
        cached = dict(rows[0], url=normalized)
        old_harvester._staging_rows_by_url[normalized] = cached
        return [cached]

    old_harvester._select_staging_rows_by_url = legacy_selector
    old_harvester._save_discovered_url(URL_B)
    with pytest.raises(HarvesterRunError, match="pending promotion result is ambiguous"):
        old_harvester._save_to_staging(item)
    assert old_db.cas_attempts[0][0] == URL_B
    assert old_db.cas_attempts[0][0] != old_row["url"]
    assert old_db.writes == []
    assert old_row["url"] == persisted_alias
    assert old_row["status"] == "processed"

    # The candidate keeps the selected row's stored spelling for the same
    # exact-one CAS, while using the normalized spelling only as a lookup key.
    fixed_db, fixed_harvester, _fixed_manifest, fixed_row = fixture("candidate")
    fixed_harvester._save_discovered_url(URL_B)
    promoted = fixed_harvester._save_to_staging(item)

    assert fixed_db.cas_attempts[0][0] == persisted_alias
    assert fixed_db.cas_attempts[0][1] == "processed"
    assert fixed_db.cas_attempts[0][2] == hashlib.sha256(
        b"<html><body>prior synced course</body></html>"
    ).hexdigest()
    assert len(fixed_db.writes) == 1
    assert promoted["status"] == "pending"
    assert fixed_row["url"] == persisted_alias
    assert fixed_row["status"] == "pending"
    assert fixed_row["canonical_url"] == URL_B
    assert fixed_row["effective_url"] == URL_B
    assert url_sha256(fixed_row["url"]) == url_sha256(persisted_alias)
    assert url_sha256(fixed_row["effective_url"]) == url_sha256(URL_B)
    assert url_sha256(fixed_row["canonical_url"]) == url_sha256(URL_B)
    assert url_sha256(fixed_row["url"]) != url_sha256(fixed_row["effective_url"])


def test_processed_refresh_with_unchanged_content_keeps_processed_row_out_of_cohort(tmp_path: Path) -> None:
    database, harvester, cohort_path = _processed_schedule_refresh(tmp_path)
    previous_hash = database.staging_rows[0]["content_hash"]
    harvester._save_discovered_url(URL_B)
    item = {
        "url": URL_B,
        "institution_id": INSTITUTION_B,
        "status": "pending",
        "raw_html": database.staging_rows[0]["raw_html"],
        "raw_name": "Synthetic course",
        "content_hash": previous_hash,
    }

    promoted = harvester._save_to_staging(item)
    manifest = FG2CohortManifest.load(cohort_path, allow_empty=True)

    assert promoted["status"] == "processed"
    assert database.staging_rows[0]["status"] == "processed"
    assert database.writes == []
    assert manifest.staging_ids == ()
    assert manifest.payload["discovery_rows"][0]["initial_status"] == "processed"


def test_processed_refresh_without_exact_existing_course_remains_blocked(tmp_path: Path) -> None:
    database, harvester, cohort_path = _processed_schedule_refresh(tmp_path)
    database.course_rows.clear()

    row = harvester._save_discovered_url(URL_B)
    manifest = FG2CohortManifest.load(cohort_path, allow_empty=True)

    assert row["status"] == "processed"
    assert database.staging_rows[0]["status"] == "processed"
    assert manifest.payload["entries"] == []
    assert manifest.payload["blocked_staging_rows"][0]["staging_id"] == STAGING_B


def test_approved_lot_binds_detail_alias_to_existing_parent_course() -> None:
    database = FakeDB()
    alias_url = f"{URL_B}/presentacion"
    database.course_rows[0]["url"] = alias_url
    next(profile for profile in database.profiles if profile["institution_id"] == INSTITUTION_B)[
        "seed_urls"
    ] = [alias_url]
    payload, _raw, _digest = approved_lot(database)
    scope = payload["scope"][0]
    scope["url"] = alias_url
    scope["url_sha256"] = url_sha256(alias_url)
    scope["snapshot"]["staging_rows"] = []
    scope["snapshot"]["course_rows"][0]["url"] = alias_url
    database.staging_rows = []
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()
    approved = FG2ApprovedLotManifest.from_bytes(
        raw,
        payload,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
    )

    orchestrator.verify_approved_lot_scope(database, approved)

    harvester = object.__new__(UniversalHarvester)
    harvester.db = database
    harvester.institution = {"id": INSTITUTION_B}
    harvester.approved_lot = approved
    harvester.approved_lot_scope = {alias_url: approved.scope_for_institution(INSTITUTION_B)[0]}
    assert harvester._course_for_refresh(alias_url)["kind"] == "refresh_existing"
    assert harvester._course_for_refresh(alias_url)["course_id"] == COURSE_B


def test_approved_lot_rejects_two_urls_for_one_canonical_course_identity() -> None:
    database = FakeDB()
    payload, _raw, _digest = approved_lot(database)
    alias_url = f"{URL_B}/presentacion"
    alias_scope = json.loads(json.dumps(payload["scope"][0]))
    alias_scope["url"] = alias_url
    alias_scope["url_sha256"] = url_sha256(alias_url)
    payload["scope"].append(alias_scope)
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()

    with pytest.raises(ValueError, match="repeats a canonical course identity"):
        FG2ApprovedLotManifest.from_bytes(
            raw,
            payload,
            expected_sha256=digest,
            expected_reference=payload["reference"],
            expected_source_sha=SOURCE_SHA,
        )


def test_scope_drift_after_harvest_stops_before_first_staging_write(tmp_path) -> None:
    database = FakeDB()
    payload, raw, digest = approved_lot(database)
    lot_path = tmp_path / "approved-lot.json"
    lot_path.write_bytes(raw)
    lot = FG2ApprovedLotManifest.load(
        lot_path,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
    )
    database.staging_rows[0]["status"] = "processed"
    harvester = object.__new__(UniversalHarvester)
    harvester.institution = {"id": INSTITUTION_B, "slug": "b", "website_url": "https://b.example"}
    harvester.db = database
    harvester.controlled = True
    harvester.approved_lot = lot
    harvester.approved_lot_scope = {URL_B: lot.scope_for_institution(INSTITUTION_B)[0]}
    harvester.approved_lot_scope_verified_for_write = False
    harvester._discovered_rows_by_url = {}
    harvester._recorded_discovery_ids = set()
    harvester._recorded_blocker_ids = set()
    harvester.cohort_manifest_path = tmp_path / "result-cohort.json"

    with pytest.raises(HarvesterRunError, match="approved FG2 lot staging row drifted"):
        harvester._save_discovered_url(URL_B)

    assert database.writes == []
    assert database.staging_rows[0]["status"] == "processed"


def test_refresh_scope_drift_after_source_contact_stops_before_first_patch(tmp_path) -> None:
    database = FakeDB()
    payload, raw, digest = approved_lot(database)
    lot_path = tmp_path / "approved-lot.json"
    lot_path.write_bytes(raw)
    lot = FG2ApprovedLotManifest.load(
        lot_path,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
    )
    database.staging_rows[0]["content_hash"] = "e" * 64
    database.patch_exact_one_raise = Mock()
    harvester = object.__new__(UniversalHarvester)
    harvester.institution = {"id": INSTITUTION_B, "slug": "b", "website_url": "https://b.example"}
    harvester.db = database
    harvester.controlled = True
    harvester.approved_lot = lot
    harvester.approved_lot_scope = {URL_B: lot.scope_for_institution(INSTITUTION_B)[0]}
    harvester.approved_lot_scope_verified_for_write = False
    harvester._discovered_rows_by_url = {}

    raw_html = "<html><body>new source content</body></html>"
    item = {
        "url": URL_B,
        "institution_id": INSTITUTION_B,
        "status": "pending",
        "raw_html": raw_html,
        "raw_name": "Program",
        "content_hash": harvester._generate_hash(raw_html),
    }
    row = {"id": STAGING_B, "url": URL_B, "status": "discovered"}

    with pytest.raises(HarvesterRunError, match="approved FG2 lot staging row drifted"):
        harvester._promote_discovered_to_pending(row, item)

    database.patch_exact_one_raise.assert_not_called()
    assert database.writes == []


@pytest.mark.parametrize(
    ("drift", "expected_message"),
    [
        ("course_state", "approved FG2 course row drifted"),
        ("downstream_reference", "approved FG2 lot state drifted before the first write"),
    ],
)
def test_course_or_downstream_snapshot_drift_stops_before_first_write(
    tmp_path, drift: str, expected_message: str
) -> None:
    database = FakeDB()
    payload, raw, digest = approved_lot(database)
    lot_path = tmp_path / "approved-lot.json"
    lot_path.write_bytes(raw)
    lot = FG2ApprovedLotManifest.load(
        lot_path,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
    )
    if drift == "course_state":
        database.course_rows[0]["is_verified"] = False
    else:
        database.cleansed_rows.append(
            {
                "id": "50000000-0000-0000-0000-000000000002",
                "staging_id": STAGING_B,
                "institution_id": INSTITUTION_B,
                "url": URL_B,
                "status": "pending",
            }
        )
    harvester = object.__new__(UniversalHarvester)
    harvester.institution = {"id": INSTITUTION_B, "slug": "b", "website_url": "https://b.example"}
    harvester.db = database
    harvester.controlled = True
    harvester.approved_lot = lot
    harvester.approved_lot_scope = {URL_B: lot.scope_for_institution(INSTITUTION_B)[0]}
    harvester.approved_lot_scope_verified_for_write = False
    harvester._discovered_rows_by_url = {}
    harvester._recorded_blocker_ids = set()
    harvester._recorded_discovery_ids = set()
    harvester.cohort_manifest_path = tmp_path / "result-cohort.json"

    with pytest.raises(HarvesterRunError, match=expected_message):
        harvester._save_discovered_url(URL_B)

    assert database.writes == []


def test_unapproved_url_is_rejected_before_a_staging_write(tmp_path) -> None:
    database = FakeDB()
    payload, raw, digest = approved_lot(database)
    lot_path = tmp_path / "approved-lot.json"
    lot_path.write_bytes(raw)
    lot = FG2ApprovedLotManifest.load(
        lot_path,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
    )
    harvester = object.__new__(UniversalHarvester)
    harvester.institution = {"id": INSTITUTION_B, "slug": "b", "website_url": "https://b.example"}
    harvester.db = database
    harvester.controlled = True
    harvester.approved_lot = lot
    harvester.approved_lot_scope = {URL_B: lot.scope_for_institution(INSTITUTION_B)[0]}

    with pytest.raises(HarvesterRunError, match="outside the reviewed FG2 lot"):
        harvester._save_discovered_url("https://b.example/unreviewed")

    assert database.writes == []


def test_profile_or_seed_drift_after_harvest_stops_before_first_staging_write(tmp_path) -> None:
    database = FakeDB()
    payload, raw, digest = approved_lot(database)
    lot_path = tmp_path / "approved-lot.json"
    lot_path.write_bytes(raw)
    lot = FG2ApprovedLotManifest.load(
        lot_path,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
    )
    database.profiles[1]["seed_urls"] = ["https://b.example/changed/"]
    harvester = object.__new__(UniversalHarvester)
    harvester.institution = {"id": INSTITUTION_B, "slug": "b", "website_url": "https://b.example"}
    harvester.db = database
    harvester.controlled = True
    harvester.approved_lot = lot
    harvester.approved_lot_scope = {URL_B: lot.scope_for_institution(INSTITUTION_B)[0]}
    harvester.approved_lot_scope_verified_for_write = False
    harvester._discovered_rows_by_url = {}
    harvester._recorded_discovery_ids = set()
    harvester._recorded_blocker_ids = set()
    harvester.cohort_manifest_path = tmp_path / "result-cohort.json"

    with pytest.raises(HarvesterRunError, match="institution, profile, or seeds drifted"):
        harvester._save_discovered_url(URL_B)

    assert database.writes == []
    assert database.staging_rows[0]["status"] == "discovered"


def test_profile_or_seed_drift_fails_before_first_source_request(tmp_path) -> None:
    database = FakeDB()
    payload, raw, digest = approved_lot(database)
    lot_path = tmp_path / "approved-lot.json"
    lot_path.write_bytes(raw)
    lot = FG2ApprovedLotManifest.load(
        lot_path,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
    )
    database.profiles[1]["seed_urls"] = ["https://b.example/changed/"]
    harvester = object.__new__(UniversalHarvester)
    harvester.institution = {"id": INSTITUTION_B, "slug": "b", "website_url": "https://b.example"}
    harvester.db = database
    harvester.controlled = True
    harvester.approved_lot = lot
    harvester.approved_lot_scope = {URL_B: lot.scope_for_institution(INSTITUTION_B)[0]}
    harvester.request_budget = SimpleNamespace(http_requests=0, get=AsyncMock())

    async def scenario():
        with pytest.raises(HarvesterRunError, match="institution, profile, or seeds drifted"):
            await harvester._safe_request(object(), URL_B)

    asyncio.run(scenario())

    harvester.request_budget.get.assert_not_awaited()
    assert database.writes == []


def test_controlled_browser_navigation_fails_before_playwright_request() -> None:
    harvester = object.__new__(UniversalHarvester)
    harvester.controlled = True
    page = SimpleNamespace(goto=AsyncMock())

    async def scenario() -> None:
        with pytest.raises(HarvesterRunError, match="outside the request budget"):
            await harvester._navigate_browser_page(page, URL_B, wait_until="domcontentloaded")

    asyncio.run(scenario())
    page.goto.assert_not_awaited()


def test_ordinary_browser_navigation_preserves_existing_page_goto_without_interceptor() -> None:
    class SyntheticPage:
        def __init__(self) -> None:
            self.goto = AsyncMock(return_value="loaded")
            self.route_calls = []

        async def route(self, pattern, handler):
            self.route_calls.append((pattern, handler))

    harvester = object.__new__(UniversalHarvester)
    harvester.controlled = False
    harvester._browser_guarded_page_ids = set()
    page = SyntheticPage()

    async def scenario() -> None:
        response = await harvester._navigate_browser_page(page, URL_B, wait_until="domcontentloaded")
        assert response == "loaded"

    asyncio.run(scenario())
    page.goto.assert_awaited_once()
    assert page.route_calls == []


def test_paginated_catalog_deduplicates_same_url_across_pages(monkeypatch: pytest.MonkeyPatch) -> None:
    class SyntheticSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

    response = SimpleNamespace(
        status_code=200,
        text='<a class="course" href="/program/course">Course</a>',
    )
    monkeypatch.setattr(harvester_module, "AsyncSession", SyntheticSession)
    harvester = object.__new__(UniversalHarvester)
    harvester.profile = {
        "catalog_url_patterns": ["https://synthetic.example/catalog?page={page}"],
    }
    harvester.catalog_max_pages = 2
    harvester.catalog_link_selector = "a.course"
    harvester.site_type = "traditional_ssr"
    harvester.controlled = False
    harvester._discovery_fetch_attempts = 0
    harvester._discovery_fetch_successes = 0
    harvester.course_urls = set()
    harvester.max_discovered_urls = None
    harvester.check_time_guard = lambda: False
    harvester._can_discover_more = lambda: True
    harvester._load_existing_urls = AsyncMock(return_value=set())
    harvester._safe_request = AsyncMock(return_value=response)
    harvester._is_valid_crawl_url = lambda _url: True
    queued = Mock(return_value={"status": "discovered"})
    harvester._queue_discovered_candidate = queued
    harvester._merge_resumable_urls = lambda urls: urls
    harvester._limit_urls = lambda urls: urls

    result = asyncio.run(harvester.discover_paginated_catalog())

    assert result == ["https://synthetic.example/program/course"]
    queued.assert_called_once_with("https://synthetic.example/program/course")


def test_controlled_paginated_catalog_uses_only_preflighted_query_pages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class SyntheticSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

    response = SimpleNamespace(
        status_code=200,
        text='<a class="course" href="/program/new">New program</a>',
    )
    monkeypatch.setattr(harvester_module, "AsyncSession", SyntheticSession)
    harvester = object.__new__(UniversalHarvester)
    harvester.profile = {
        "catalog_url_patterns": ["https://synthetic.example/catalog?page={page}"],
    }
    harvester.catalog_max_pages = 1
    harvester.catalog_link_selector = "a.course"
    harvester.site_type = "traditional_ssr"
    harvester.controlled = True
    harvester.controlled_source_urls = [
        "https://synthetic.example/catalog?page=1",
        "https://synthetic.example/catalog?page=2",
    ]
    harvester._discovery_fetch_attempts = 0
    harvester._discovery_fetch_successes = 0
    harvester.course_urls = set()
    harvester.max_discovered_urls = 10
    harvester.check_time_guard = lambda: False
    harvester._can_discover_more = lambda: True
    harvester._load_existing_urls = AsyncMock(return_value=set())
    requested_urls = []

    async def safe_request(_session, url, *, request_kind):
        assert request_kind == "catalog_source"
        requested_urls.append(url)
        return response

    harvester._safe_request = safe_request
    harvester._is_valid_crawl_url = lambda _url: True
    harvester._mark_controlled_url_examined = lambda _url: True
    harvester._queue_discovered_candidate = Mock(return_value={"status": "discovered"})
    harvester._merge_resumable_urls = lambda urls: urls
    harvester._limit_urls = lambda urls: urls

    result = asyncio.run(harvester.discover_paginated_catalog())

    assert requested_urls == harvester.controlled_source_urls
    assert result == ["https://synthetic.example/program/new"]


def test_controlled_catalog_link_extraction_does_not_add_unreviewed_homepage() -> None:
    class SyntheticPage:
        pass

    harvester = object.__new__(UniversalHarvester)
    harvester.controlled = True
    harvester.controlled_source_urls = ["https://synthetic.example/catalog"]
    harvester.profile = {"seed_urls": ["https://synthetic.example/catalog"]}
    harvester.institution = {"website_url": "https://synthetic.example/"}
    harvester.max_discovered_urls = 10
    harvester.requires_stealth = False
    harvester.catalog_scroll_iterations = 0
    harvester.catalog_link_selector = "a.program"
    harvester._discovery_fetch_attempts = 0
    harvester._discovery_fetch_successes = 0
    harvester.check_time_guard = lambda: False
    harvester._can_discover_more = lambda: True
    harvester._load_existing_urls = AsyncMock(return_value=set())
    harvester._new_browser_page = AsyncMock(return_value=SyntheticPage())
    harvester._close_browser_page = AsyncMock()
    harvester._dismiss_popups = AsyncMock()
    navigated = []

    async def navigate(_page, url, **kwargs):
        assert kwargs["request_kind"] == "catalog_source"
        navigated.append(url)
        return SimpleNamespace(status=200)

    harvester._navigate_browser_page = navigate

    result = asyncio.run(harvester.discover_catalog_links(browser=object()))

    assert navigated == ["https://synthetic.example/catalog"]
    assert result == []


@pytest.mark.parametrize(
    "blocked_url",
    [
        "http://127.0.0.1/sitemap.xml",
        "http://10.0.0.9/sitemap.xml",
        "http://169.254.169.254/latest/meta-data/",
    ],
)
def test_ordinary_harvester_blocks_nonpublic_initial_request_before_transport(
    blocked_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    harvester = object.__new__(UniversalHarvester)
    harvester.controlled = False
    harvester.institution = {"name": "Synthetic", "website_url": blocked_url}
    harvester.request_budget = _synthetic_harvester_budget()
    harvester.impersonate = "chrome110"
    harvester.error_count = 0
    harvester.max_consecutive_errors = 3
    harvester.circuit_open = False
    monkeypatch.setattr(
        harvester_module,
        "public_url_resolve_entry",
        lambda _url: (_ for _ in ()).throw(UnsafePublicTarget("nonpublic fixture")),
    )
    monkeypatch.setattr(
        harvester_module,
        "AsyncSession",
        lambda **_kwargs: pytest.fail("nonpublic URL reached HTTP transport"),
    )

    with pytest.raises(OriginDeferred):
        asyncio.run(harvester._safe_request(object(), blocked_url))


def test_ordinary_harvester_rejects_private_redirect_before_second_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    redirect_response = SimpleNamespace(
        status_code=302,
        url=URL_B,
        headers={"location": "http://169.254.169.254/latest/meta-data/"},
        close=Mock(),
    )

    class PinnedSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get(self, url: str, **_kwargs):
            calls.append(url)
            return redirect_response

    harvester = object.__new__(UniversalHarvester)
    harvester.controlled = False
    harvester.institution = {"name": "Synthetic", "website_url": URL_B}
    harvester.request_budget = _synthetic_harvester_budget()
    harvester.error_count = 0
    harvester.max_consecutive_errors = 3
    harvester.circuit_open = False
    harvester.impersonate = "chrome110"
    def validate_request(url: str, **_kwargs):
        if "169.254.169.254" in url:
            raise UnsafePublicTarget("private redirect fixture")
        return "https://b.example:443", "b.example:443:93.184.216.34"

    monkeypatch.setattr(harvester_module, "public_url_resolve_entry", lambda _url: "b.example:443:93.184.216.34")

    def validate_redirect(_current: str, location: str, **_kwargs):
        assert "169.254.169.254" in location
        raise UnsafePublicTarget("private redirect fixture")

    monkeypatch.setattr(harvester_module, "AsyncSession", lambda **_kwargs: PinnedSession())
    monkeypatch.setattr(harvester_module.asyncio, "sleep", AsyncMock())

    with pytest.raises(OriginDeferred):
        asyncio.run(harvester._safe_request(object(), URL_B))
    assert calls == [URL_B]
    redirect_response.close.assert_called_once()


def test_ordinary_harvester_pins_each_public_redirect_with_a_resolve_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    redirect_url = "https://b.example/programs/next"
    responses = [
        SimpleNamespace(
            status_code=302,
            url=URL_B,
            headers={"location": "/programs/next"},
            close=Mock(),
        ),
        SimpleNamespace(status_code=200, url=redirect_url, headers={}, close=Mock()),
    ]
    session_options: list[dict[str, Any]] = []
    request_urls: list[str] = []

    class PinnedSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get(self, url: str, **_kwargs):
            request_urls.append(url)
            return responses.pop(0)

    def create_session(**kwargs):
        session_options.append(kwargs)
        return PinnedSession()

    monkeypatch.setattr(
        harvester_module,
        "public_url_resolve_entry",
        lambda url: (
            "b.example:443:93.184.216.34"
            if url == URL_B
            else "b.example:443:93.184.216.35"
        ),
    )
    monkeypatch.setattr(harvester_module, "AsyncSession", create_session)
    monkeypatch.setattr(harvester_module.asyncio, "sleep", AsyncMock())
    monkeypatch.setattr(harvester_module.random, "uniform", lambda *_args: 0)

    harvester = object.__new__(UniversalHarvester)
    harvester.controlled = False
    harvester.institution = {"name": "Synthetic", "website_url": URL_B}
    harvester.request_budget = _synthetic_harvester_budget()
    harvester.error_count = 0
    harvester.max_consecutive_errors = 3
    harvester.circuit_open = False
    harvester.impersonate = "chrome110"

    result = asyncio.run(harvester._safe_request(object(), URL_B))

    assert result.status_code == 200
    assert request_urls == [URL_B, redirect_url]
    assert [
        options["curl_options"][harvester_module.CurlOpt.RESOLVE]
        for options in session_options
    ] == [
        ["b.example:443:93.184.216.34"],
        ["b.example:443:93.184.216.35"],
    ]


def test_all_direct_playwright_navigation_is_behind_the_controlled_mode_guard() -> None:
    source = Path(__file__).parents[1] / "scripts/core/universal_harvester.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    navigation_calls: list[tuple[str | None, str | None]] = []

    class NavigationVisitor(ast.NodeVisitor):
        def __init__(self) -> None:
            self.function_name: str | None = None

        def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
            previous = self.function_name
            self.function_name = node.name
            self.generic_visit(node)
            self.function_name = previous

        def visit_Call(self, node: ast.Call) -> None:
            function = node.func
            if (
                isinstance(function, ast.Attribute)
                and function.attr == "goto"
                and isinstance(function.value, ast.Name)
                and function.value.id == "page"
            ):
                    try:
                        first_argument = ast.literal_eval(node.args[0])
                    except (IndexError, ValueError, TypeError):
                        first_argument = None
                    navigation_calls.append(
                        (self.function_name, first_argument if isinstance(first_argument, str) else None)
                    )
            self.generic_visit(node)

    NavigationVisitor().visit(tree)
    assert navigation_calls == [
        ("_new_browser_page", "about:blank"),
        ("_navigate_browser_page", None),
    ]


def test_staging_state_drift_fails_before_first_source_request(tmp_path) -> None:
    database = FakeDB()
    payload, raw, digest = approved_lot(database)
    lot_path = tmp_path / "approved-lot.json"
    lot_path.write_bytes(raw)
    lot = FG2ApprovedLotManifest.load(
        lot_path,
        expected_sha256=digest,
        expected_reference=payload["reference"],
        expected_source_sha=SOURCE_SHA,
    )
    database.staging_rows[0]["status"] = "processing"
    harvester = object.__new__(UniversalHarvester)
    harvester.institution = {"id": INSTITUTION_B, "slug": "b", "website_url": "https://b.example"}
    harvester.db = database
    harvester.controlled = True
    harvester.approved_lot = lot
    harvester.approved_lot_scope = {URL_B: lot.scope_for_institution(INSTITUTION_B)[0]}
    harvester.request_budget = SimpleNamespace(http_requests=0, get=AsyncMock())

    async def scenario():
        with pytest.raises(HarvesterRunError, match="state drifted before the first source request"):
            await harvester._safe_request(object(), URL_B)

    asyncio.run(scenario())

    harvester.request_budget.get.assert_not_awaited()
    assert database.writes == []


@pytest.mark.parametrize("status", [200, 403, 429])
def test_controlled_stream_uses_pinned_curl_cffi_response_content(status: int) -> None:
    from curl_cffi.requests import Response

    class SyntheticCurlResponse(Response):
        def __init__(self) -> None:
            super().__init__()
            self.status_code = status
            self.chunks_read = 0
            self.closed_for_test = False

        async def aiter_content(self):
            self.chunks_read += 1
            yield b"<html>fixture</html>"

        async def aclose(self):
            self.closed_for_test = True

    class SyntheticSession:
        def __init__(self, response) -> None:
            self.response = response
            self.calls = 0

        async def get(self, *_args, **_kwargs):
            self.calls += 1
            return self.response

    response = SyntheticCurlResponse()
    session = SyntheticSession(response)

    async def scenario() -> None:
        if status in {403, 429}:
            with pytest.raises(harvester_module.SourceBlocked):
                await harvester_module._request_with_body_limit(
                    session, "https://fixture.invalid/", "chrome", 1
                )
            assert response.content == b""
            assert response.chunks_read == 0
            assert response.closed_for_test
        else:
            result = await harvester_module._request_with_body_limit(
                session, "https://fixture.invalid/", "chrome", 1
            )
            assert result is response
            assert response.content == b"<html>fixture</html>"
            assert response.chunks_read == 1
        assert session.calls == 1

    asyncio.run(scenario())


def _redirect_existing_course_case(tmp_path, source_alias=None):
    database = PersistedUrlCasFakeDB()
    source_url = URL_B + '/old'
    target_url = URL_B
    source_id = '40000000-0000-0000-0000-000000000093'
    database.staging_rows = [
        {'id': source_id, 'institution_id': INSTITUTION_B, 'url': source_url,
         'effective_url': source_url, 'canonical_url': source_url,
         'status': 'discovered', 'content_hash': 'c' * 64},
        {'id': STAGING_B, 'institution_id': INSTITUTION_B, 'url': target_url + '/',
         'effective_url': target_url, 'canonical_url': target_url,
         'status': 'processed', 'content_hash': 'a' * 64},
    ]
    database.cleansed_rows = [{'id':'50000000-0000-0000-0000-000000000093', 'staging_id':STAGING_B,
        'institution_id': INSTITUTION_B, 'url':target_url, 'status':'enriched'}]
    database.enriched_rows = [{'id':'60000000-0000-0000-0000-000000000093',
        'cleansed_id':database.cleansed_rows[0]['id'], 'institution_id':INSTITUTION_B,
        'url':target_url, 'status':'synced'}]
    database.course_rows[0]['url'] = target_url + '/'
    if source_alias:
        database.staging_rows[0][source_alias] = target_url
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)
    harvester.cohort_manifest_path = tmp_path/'redirect-cohort.json'
    initialize_manifest(harvester.cohort_manifest_path, run_id='123456789', run_attempt=1,
        source_sha=SOURCE_SHA, institutions=[{'institution_id':INSTITUTION_B,
        'profile_sha256':'b'*64,'seed_sha256':'c'*64,'http_requests':0,'unique_urls':0,'result':'preflight_passed'}])
    harvester._queue_discovered_candidate(source_url)
    html='<html><head><title>Existing course</title></head><body>Changed public educational content</body></html>'
    item={'url':source_url,'effective_url':target_url,'canonical_url':target_url,
        'institution_id':INSTITUTION_B,'status':'pending','raw_name':'Existing course',
        'raw_html':html,'content_hash':hashlib.sha256(html.encode()).hexdigest()}
    return harvester, database, item


@pytest.mark.parametrize('source_alias', [None, 'effective_url', 'canonical_url'])
def test_scheduled_redirect_refreshes_canonical_preserving_discovered_origin(tmp_path, source_alias):
    h, db, item = _redirect_existing_course_case(tmp_path, source_alias)
    original=dict(db.staging_rows[0])
    result=h._save_to_staging(item)
    assert result['id']==STAGING_B and result['status']=='pending'
    assert db.staging_rows[0]==original
    assert len(db.writes)==1
    assert db.writes[0][2]['url']==URL_B+'/'
    assert '&status=eq.processed&content_hash=eq.' in db.writes[0][1]
    manifest=FG2CohortManifest.load(h.cohort_manifest_path,allow_empty=True).payload
    assert len(manifest['entries'])==1
    assert manifest['entries'][0]['course_id']==COURSE_B
    assert manifest['redirect_course_coverage'][0]['source_staging_id']==original['id']
    assert manifest['redirect_course_coverage'][0]['content_sha256']==item['content_hash']


@pytest.mark.parametrize('case',['foreign','third','missing_clean','missing_enriched','duplicate_clean','source_lineage','source_drift','target_drift'])
def test_scheduled_redirect_rejects_unsafe_target_without_data_writes(tmp_path,case):
    h,db,item=_redirect_existing_course_case(tmp_path)
    if case=='foreign':db.staging_rows[1]['institution_id']=INSTITUTION_A
    elif case=='third':db.staging_rows.append({**db.staging_rows[1],'id':'40000000-0000-0000-0000-000000000094','url':URL_B+'/third','status':'discovered'})
    elif case=='missing_clean':db.cleansed_rows=[]
    elif case=='missing_enriched':db.enriched_rows=[]
    elif case=='duplicate_clean':db.cleansed_rows.append({**db.cleansed_rows[0],'id':'50000000-0000-0000-0000-000000000094'})
    elif case=='source_lineage':db.cleansed_rows.append({**db.cleansed_rows[0],'staging_id':db.staging_rows[0]['id']})
    elif case=='source_drift':db.staging_rows[0]['content_hash']='d'*64
    elif case=='target_drift':
        real_select=db.select_pipeline_raise
        calls=[0]
        def drift(table,**kwargs):
            if table=='staging_raw':
                calls[0]+=1
                if calls[0]==4:db.staging_rows[1]['content_hash']='e'*64
            return real_select(table,**kwargs)
        db.select_pipeline_raise=drift
    with pytest.raises(HarvesterRunError):h._save_to_staging(item)
    assert db.writes==[]


def test_scheduled_redirect_unchanged_target_is_verified_without_writes(tmp_path):
    h,db,item=_redirect_existing_course_case(tmp_path)
    db.staging_rows[1]['content_hash']=item['content_hash']
    before=[dict(x) for x in db.staging_rows]
    result=h._save_to_staging(item)
    assert result['id']==STAGING_B and result['status']=='processed'
    assert db.staging_rows==before and db.writes==[]
    m=FG2CohortManifest.load(h.cohort_manifest_path,allow_empty=True).payload
    assert m['entries']==[]
    assert {x['staging_id'] for x in m['discovery_rows']}=={x['id'] for x in before}
    assert m['redirect_course_coverage'][0]['content_sha256']==item['content_hash']


def test_scheduled_redirect_already_covered_target_does_not_write_twice(tmp_path):
    h,db,item=_redirect_existing_course_case(tmp_path)
    h._save_discovered_url(URL_B)
    h._save_to_staging({**item,'url':URL_B})
    assert len(db.writes)==1
    original=dict(db.staging_rows[0])
    h._save_to_staging(item)
    assert len(db.writes)==1 and db.staging_rows[0]==original
    m=FG2CohortManifest.load(h.cohort_manifest_path,allow_empty=True).payload
    assert len(m['entries'])==1 and len(m['redirect_course_coverage'])==1


def test_scheduled_redirect_pending_without_current_run_evidence_is_not_noop(tmp_path):
    h,db,item=_redirect_existing_course_case(tmp_path)
    db.staging_rows[1].update(status='pending',content_hash=item['content_hash'])
    with pytest.raises(HarvesterRunError,match='not covered by this run'):h._save_to_staging(item)
    assert db.writes==[]


def test_scheduled_redirect_coverage_rejects_content_or_source_drift(tmp_path):
    import copy
    h,db,item=_redirect_existing_course_case(tmp_path)
    h._save_to_staging(item)
    m=FG2CohortManifest.load(h.cohort_manifest_path,allow_empty=True).payload
    changed=copy.deepcopy(m);changed['redirect_course_coverage'][0]['content_sha256']='f'*64
    with pytest.raises(InvalidControlledRun,match='target evidence'):
        FG2CohortManifest.from_payload(changed,allow_empty=True)
    from tests.fg2_full_pipeline_pg17.fg2_291_lineage import validate_redirect_coverage
    assert validate_redirect_coverage(m,db.staging_rows)==[]
    db.staging_rows[0]['canonical_url']=URL_B
    assert validate_redirect_coverage(m,db.staging_rows)==['redirect_source_or_target_binding_changed']


@pytest.mark.parametrize('field',['canonical_url','effective_url'])
def test_redirect_alias_race_between_final_read_and_cas_is_rejected(tmp_path,field):
    h,db,item=_redirect_existing_course_case(tmp_path,'canonical_url')
    real_patch=db.patch_exact_one_raise
    def mutate_then_cas(table,filters,data,expected_id):
        assert '&canonical_url=eq.' in filters and '&effective_url=eq.' in filters
        db.staging_rows[1][field]=URL_B+'/foreign-identity'
        return real_patch(table,filters,data,expected_id)
    db.patch_exact_one_raise=mutate_then_cas
    with pytest.raises(HarvesterRunError,match='ambiguous; persisted row'):
        h._save_to_staging(item)
    assert db.writes==[]
    assert db.staging_rows[0]['status']=='discovered'


@pytest.mark.parametrize('field',['clean_url','enriched_url','course_url','owner','ids'])
def test_redirect_unchanged_coverage_postflight_rejects_downstream_drift(tmp_path,field):
    from tests.fg2_full_pipeline_pg17.fg2_291_lineage import validate_redirect_coverage
    h,db,item=_redirect_existing_course_case(tmp_path)
    db.staging_rows[1]['content_hash']=item['content_hash']
    h._save_to_staging(item)
    m=FG2CohortManifest.load(h.cohort_manifest_path,allow_empty=True).payload
    def check():return validate_redirect_coverage(m,db.staging_rows,cleansed_rows=db.cleansed_rows,enriched_rows=db.enriched_rows,courses=db.course_rows)
    assert check()==[]
    if field=='clean_url':db.cleansed_rows[0]['url']=URL_B+'/other'
    elif field=='enriched_url':db.enriched_rows[0]['url']=URL_B+'/other'
    elif field=='course_url':db.course_rows[0]['url']=URL_B+'/other'
    elif field=='owner':db.course_rows[0]['institution_id']=INSTITUTION_A
    else:db.cleansed_rows[0]['id']='50000000-0000-0000-0000-000000000099'
    assert check()==['redirect_canonical_lineage_unproven']


def test_scheduled_sitemap_existing_processed_uses_shared_refresh_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    harvester = object.__new__(UniversalHarvester)
    harvester.institution = {"website_url": "https://b.example"}
    harvester.profile = {"discovery_mode": "sitemap_bfs"}
    harvester.controlled = True
    harvester.scheduled_cohort = True
    harvester.approved_lot = None
    harvester.db = Mock()
    harvester.db.select_all_pipeline.return_value = []
    harvester.controlled_seed_urls = [
        "https://b.example/sitemap-one.xml",
        "https://b.example/sitemap-two.xml",
    ]
    harvester.sitemap_budget_reached = False
    harvester.controlled_stop_reason = None
    harvester.course_urls = set()
    harvester._controlled_examined_urls = set()
    harvester.visited_urls = set()
    harvester._load_existing_urls = AsyncMock(return_value={"https://b.example/partial-course"})
    harvester._staging_rows_by_url = {"https://b.example/partial-course": {"status": "processed"}}
    harvester._record_existing_staging_blocker = Mock()
    harvester.check_time_guard = Mock(return_value=False)
    harvester._can_discover_more = Mock(return_value=True)
    harvester._is_valid_crawl_url = Mock(return_value=True)
    harvester._mark_controlled_url_examined = Mock(return_value=True)
    harvester._queue_discovered_candidate = Mock(return_value={"status": "discovered"})
    harvester._merge_resumable_urls = lambda urls: list(urls)
    harvester._limit_urls = lambda urls: list(urls)
    fetches: list[str] = []

    async def blocked_sitemap(_session, url):
        fetches.append(url)
        harvester.controlled_stop_reason = None
        return ["https://b.example/partial-course"]

    harvester._fetch_sitemap = AsyncMock(side_effect=blocked_sitemap)

    class OfflineSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

    monkeypatch.setattr(harvester_module, "AsyncSession", OfflineSession)

    result = asyncio.run(harvester.discover_courses())

    assert result == ["https://b.example/partial-course"]
    assert fetches == ["https://b.example/sitemap-one.xml", "https://b.example/sitemap-two.xml"]
    assert harvester._queue_discovered_candidate.call_count == 1
    harvester._record_existing_staging_blocker.assert_not_called()
    assert harvester._mark_controlled_url_examined.call_count == 1


def test_scheduled_sitemap_recovers_pending_receipt_after_manifest_write_failure(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from scripts.core import universal_harvester as harvest_module

    path = tmp_path / "cohort.json"
    initialize_manifest(
        path, run_id="123456789", run_attempt=1, source_sha=SOURCE_SHA,
        institutions=[{
            "institution_id": INSTITUTION_B, "profile_sha256": "a" * 64,
            "seed_sha256": "b" * 64, "http_requests": 0, "unique_urls": 0,
            "result": "preflight_passed",
        }],
    )
    database = FakeDB()
    raw = database.staging_rows[0]
    raw.update(status="discovered", url=URL_B)

    def worker():
        h = object.__new__(UniversalHarvester)
        h.db = database
        h.controlled = h.scheduled_cohort = True
        h.discovery_mode = "sitemap_bfs"
        h.institution = {"id": INSTITUTION_B, "_controlled_profile_sha256": "a" * 64}
        h.controlled_seed_urls = ["https://b.example/sitemap.xml"]
        h.approved_lot = None
        h.cohort_manifest_path = path
        h._controlled_manifest = FG2CohortManifest.load(path, allow_empty=True)
        h._discovered_rows_by_url = {URL_B: {
            "id": STAGING_B, "url": URL_B, "status": "discovered",
            "kind": "new_discovery", "course_id": None,
        }}
        h._course_for_refresh = lambda _: {"kind": "new_discovery", "course_id": None}
        h._verify_resolved_staging_identity = lambda *args: None
        h._scheduled_staging_alias_inventory = lambda *args, **kwargs: [dict(raw)]
        return h

    html = "<html><body>New program</body></html>"
    item = {
        "url": URL_B, "institution_id": INSTITUTION_B, "status": "pending",
        "raw_html": html, "raw_name": "New program", "metadata": {"original": True},
        "content_hash": hashlib.sha256(html.encode()).hexdigest(),
    }

    def lose_manifest_write(*args):
        raise OSError("simulated interruption after PATCH")

    with monkeypatch.context() as fault:
        fault.setattr(harvest_module, "append_manifest_entry", lose_manifest_write)
        with pytest.raises(OSError, match="interruption after PATCH"):
            worker()._save_to_staging(item)
    assert raw["status"] == "pending"
    assert raw["metadata"] == {"original": True}
    assert not FG2CohortManifest.load(path, allow_empty=True).payload["entries"]

    resumed = worker()
    resumed.db = SimpleNamespace(select_pipeline_raise=lambda *args, **kwargs: [dict(raw)])
    assert resumed._recover_sitemap_pending(dict(raw), URL_B)
    assert resumed._recover_sitemap_pending(dict(raw), URL_B)
    assert len(FG2CohortManifest.load(path, allow_empty=True).payload["entries"]) == 1

    drifted = worker()
    drifted.db = resumed.db
    drifted.institution["_controlled_profile_sha256"] = "c" * 64
    assert not drifted._recover_sitemap_pending(dict(raw), URL_B)

    resumed._scheduled_staging_alias_inventory = lambda *args, **kwargs: [
        dict(raw),
        {**raw, "id": "99999999-9999-4999-8999-999999999999"},
    ]
    with pytest.raises(HarvesterRunError, match="receipt identity drifted"):
        resumed._recover_sitemap_pending(dict(raw), URL_B)
    assert len(FG2CohortManifest.load(path, allow_empty=True).payload["entries"]) == 1


@pytest.mark.parametrize("drift", ["profile", "sitemap", "owner", "already_claimed", "none"])
def test_scheduled_sitemap_window_filters_completed_only_on_unchanged_binding(drift):
    from types import SimpleNamespace
    from scripts.core.fg2_bounded_run import stable_json_sha256

    owner = INSTITUTION_B
    source_url = "https://b.example/"
    seeds = ["https://b.example/sitemap.xml"]
    urls = ["https://b.example/programs/first", "https://b.example/programs/second"]
    profile_sha = "a" * 64
    binding = stable_json_sha256({
        "institution_id": owner, "website_url": source_url, "source_sha": SOURCE_SHA,
        "profile_sha256": profile_sha, "seeds_sha256": stable_json_sha256(seeds),
        "details": urls,
    })
    state = {
        "version": 1, "binding": binding, "token": "first", "claimed_until": None,
        "completed": {url_sha256(urls[0]): {
            "staging_id": STAGING_B, "identity_sha256": "b" * 64,
        }},
    }
    h = object.__new__(UniversalHarvester)
    h.controlled = h.scheduled_cohort = True
    h.discovery_mode = "sitemap_bfs"
    h.controlled_seed_urls = seeds
    h._controlled_manifest = SimpleNamespace(payload={"run_id": "2", "source_sha": SOURCE_SHA})
    h.institution = {"id": owner, "website_url": source_url, "_controlled_profile_sha256": profile_sha}
    h.db = SimpleNamespace(
        select_service_raise=lambda *args, **kwargs: [{"id": owner, "state": state}],
        select_pipeline_raise=lambda *args, **kwargs: [{"id": STAGING_B, "institution_id": "foreign"}],
    )
    claims = []
    h._patch_sitemap_window = lambda old, new: claims.append((old, new))
    if drift != "owner":
        h._sitemap_progress_proof = lambda *args, **kwargs: "b" * 64
    if drift == "profile":
        h.institution["_controlled_profile_sha256"] = "d" * 64
    elif drift == "sitemap":
        urls.append("https://b.example/programs/new")
    elif drift == "already_claimed":
        state["claimed_until"] = "2099-01-01T00:00:00+00:00"
    if drift != "none":
        with pytest.raises(HarvesterRunError):
            h._prepare_sitemap_window(urls)
        assert claims == []
    else:
        assert h._prepare_sitemap_window(urls) == [urls[1]]
        assert len(claims) == 1
        assert claims[0][0]["token"] == "first"
        assert claims[0][1]["token"] != "first"


@pytest.mark.parametrize("canonical_owner", [None, COURSE_B, "00000000-0000-4000-8000-000000000099"])
def test_sitemap_continuation_preserves_existing_course_url_after_canonical_refresh(canonical_owner):
    from types import SimpleNamespace

    requested = "https://b.example/programs/old"
    canonical = "https://b.example/programs/canonical"
    stage = {
        "id": STAGING_B, "institution_id": INSTITUTION_B, "url": requested,
        "status": "processed", "canonical_url": canonical, "effective_url": canonical,
        "content_hash": "d" * 64,
    }
    clean = {"id": "clean", "institution_id": INSTITUTION_B, "url": canonical, "status": "enriched"}
    historical = {**clean, "id": "historical", "url": requested}
    enriched = {"institution_id": INSTITUTION_B, "url": canonical, "status": "synced"}
    h = object.__new__(UniversalHarvester)
    h.institution = {"id": INSTITUTION_B}
    h.db = SimpleNamespace(select_pipeline_raise=lambda table, **_: {
        "staging_raw": [stage], "cleansed_programs": [historical, clean], "enriched_programs": [enriched],
    }[table])
    h._scheduled_staging_alias_inventory = lambda *args, **kwargs: [stage]
    h._course_for_refresh = lambda url: {
        "kind": "refresh_existing" if url == requested or canonical_owner else "new_discovery",
        "course_id": COURSE_B if url == requested else canonical_owner,
    }
    if canonical_owner not in (None, COURSE_B):
        with pytest.raises(HarvesterRunError, match="course identity drifted"):
            h._sitemap_progress_proof(requested, STAGING_B, require_downstream=True, course_id=COURSE_B)
    else:
        assert len(h._sitemap_progress_proof(
            requested, STAGING_B, require_downstream=True, course_id=COURSE_B
        )) == 64


def _persisted_cleansed_key_continuation_fixture(*, drift=None):
    from types import SimpleNamespace

    requested = "https://b.example/programs/legacy"
    canonical = "https://b.example/programs/canonical"
    stage = {
        "id": STAGING_B, "institution_id": INSTITUTION_B, "url": requested,
        "status": "processed", "canonical_url": canonical, "effective_url": canonical,
        "content_hash": "d" * 64,
    }
    clean = {
        "id": "50000000-0000-4000-8000-000000000001",
        "staging_id": STAGING_B, "institution_id": INSTITUTION_B,
        "url": requested, "status": "enriched",
    }
    enriched = {
        "id": "60000000-0000-4000-8000-000000000001",
        "cleansed_id": clean["id"], "institution_id": INSTITUTION_B,
        "url": requested, "status": "synced",
    }
    course = {
        "id": COURSE_B, "institution_id": INSTITUTION_B, "url": requested,
    }
    if drift == "clean_url":
        clean["url"] = "https://b.example/programs/foreign"
    elif drift == "clean_owner":
        clean["institution_id"] = INSTITUTION_A
    elif drift == "enriched_url":
        enriched["url"] = "https://b.example/programs/foreign"
    elif drift == "enriched_owner":
        enriched["institution_id"] = INSTITUTION_A
    elif drift == "course_owner":
        course["institution_id"] = INSTITUTION_A
    elif drift == "course_url":
        course["url"] = "https://b.example/programs/foreign"
    cleansed_rows = [clean, {**clean, "id": "50000000-0000-4000-8000-000000000002"}] if drift == "duplicate_clean" else [clean]

    def select_pipeline(table, **_):
        return {
            "staging_raw": [stage],
            "cleansed_programs": cleansed_rows,
            "enriched_programs": [enriched],
        }[table]

    def select_service(table, **_):
        assert table == "courses"
        return [] if drift == "missing_course" else [course]

    h = object.__new__(UniversalHarvester)
    h.institution = {"id": INSTITUTION_B}
    h.db = SimpleNamespace(
        select_pipeline_raise=select_pipeline,
        select_service_raise=select_service,
    )
    h._scheduled_staging_alias_inventory = lambda *args, **kwargs: [stage]
    h._course_for_refresh = lambda url: {
        "kind": "refresh_existing" if url == requested else "new_discovery",
        "course_id": COURSE_B if url == requested else None,
    }
    return h, requested


def test_sitemap_continuation_accepts_only_course_bound_persisted_cleansed_key():
    harvester, requested = _persisted_cleansed_key_continuation_fixture()
    proof = harvester._sitemap_progress_proof(
        requested, STAGING_B, require_downstream=True, course_id=COURSE_B
    )
    assert len(proof) == 64


@pytest.mark.parametrize(
    "drift",
    ["clean_url", "clean_owner", "enriched_url", "enriched_owner", "course_owner", "course_url",
     "duplicate_clean", "missing_course", "wrong_course_id", "unbound_course_id"],
)
def test_sitemap_continuation_rejects_unbound_persisted_cleansed_key(drift):
    harvester, requested = _persisted_cleansed_key_continuation_fixture(
        drift=None if drift == "wrong_course_id" else drift
    )
    selected_course_id = "70000000-0000-0000-0000-000000000099" if drift == "wrong_course_id" else (
        None if drift == "unbound_course_id" else COURSE_B
    )
    with pytest.raises(
        HarvesterRunError,
        match="foreign cleansed lineage|cleansed lineage drifted|synced lineage drifted|course identity drifted",
    ):
        harvester._sitemap_progress_proof(
            requested, STAGING_B, require_downstream=True, course_id=selected_course_id
        )


def _sitemap_window_alias_fixture(
    *, source_alias_trailing_slash=False, source_effective_trailing_slash=False
):
    canonical = "https://b.example/programs/canonical-holder"
    requested = "https://b.example/programs/legacy-a"
    if source_alias_trailing_slash:
        requested += "/"
    owner = INSTITUTION_B
    source_effective = canonical + "/" if source_effective_trailing_slash else canonical
    stage_rows = [
        {
            "id": STAGING_B,
            "institution_id": owner,
            "url": "https://b.example/programs/current",
            "status": "processed",
            "content_hash": "a" * 64,
            "effective_url": canonical,
            "canonical_url": canonical,
        },
        {
            "id": "10000000-0000-4000-8000-000000000011",
            "institution_id": owner,
            "url": requested,
            "status": "processed",
            "content_hash": "b" * 64,
            "effective_url": source_effective,
            "canonical_url": source_effective,
        },
        {
            "id": "10000000-0000-4000-8000-000000000012",
            "institution_id": owner,
            "url": "https://b.example/programs/legacy-b",
            "status": "processed",
            "content_hash": "c" * 64,
            "effective_url": canonical,
            "canonical_url": canonical,
        },
    ]
    course_rows = [
        {
            "id": COURSE_B,
            "institution_id": owner,
            "url": stage_rows[0]["url"],
            "is_active": True,
            "is_verified": False,
            "last_404_at": None,
        },
        {
            "id": "70000000-0000-0000-0000-000000000011",
            "institution_id": owner,
            "url": stage_rows[1]["url"],
            "is_active": False,
            "is_verified": False,
            "last_404_at": None,
        },
        {
            "id": "70000000-0000-0000-0000-000000000012",
            "institution_id": owner,
            "url": stage_rows[2]["url"],
            "is_active": False,
            "is_verified": False,
            "last_404_at": None,
        },
    ]
    cleansed_rows = [
        {
            "id": "50000000-0000-0000-0000-000000000002",
            "staging_id": STAGING_B,
            "institution_id": owner,
            "url": canonical,
            "status": "enriched",
        },
        {
            "id": "50000000-0000-0000-0000-000000000011",
            "staging_id": stage_rows[1]["id"],
            "institution_id": owner,
            "url": stage_rows[1]["url"],
            "status": "enriched",
        },
        {
            "id": "50000000-0000-0000-0000-000000000012",
            "staging_id": stage_rows[2]["id"],
            "institution_id": owner,
            "url": stage_rows[2]["url"],
            "status": "enriched",
        },
    ]
    enriched_rows = [
        {
            "id": "60000000-0000-0000-0000-000000000002",
            "cleansed_id": cleansed_rows[0]["id"],
            "institution_id": owner,
            "url": canonical,
            "status": "synced",
        },
        {
            "id": "60000000-0000-0000-0000-000000000011",
            "cleansed_id": cleansed_rows[1]["id"],
            "institution_id": owner,
            "url": cleansed_rows[1]["url"],
            "status": "synced",
        },
        {
            "id": "60000000-0000-0000-0000-000000000012",
            "cleansed_id": cleansed_rows[2]["id"],
            "institution_id": owner,
            "url": cleansed_rows[2]["url"],
            "status": "synced",
        },
    ]
    complete_courses = {
        row["id"]: _complete_alias_content_row("courses", row) for row in course_rows
    }
    complete_cleansed = {
        row["staging_id"]: _complete_alias_content_row("cleansed_programs", row)
        for row in cleansed_rows
    }
    complete_enriched = {
        row["cleansed_id"]: _complete_alias_content_row("enriched_programs", row)
        for row in enriched_rows
    }
    complete_staging = [
        _complete_alias_content_row("staging_raw", row) for row in stage_rows
    ]
    course_inventory = sorted(
        [scheduled_alias_course_binding(row) for row in course_rows],
        key=lambda row: row["course_id"],
    )
    inventory = sorted(
        [scheduled_alias_identity_binding(row) for row in stage_rows],
        key=lambda row: row["staging_id"],
    )
    reviewed_lineage = _reviewed_alias_lineage(
        complete_staging,
        courses_by_staging={
            stage_rows[index]["id"]: complete_courses[course_rows[index]["id"]]
            for index in range(len(stage_rows))
        },
        cleansed_by_staging=complete_cleansed,
        enriched_by_cleansed=complete_enriched,
    )
    decision = {
        "decision_id": "fixture-sitemap-alias-v1",
        "institution_id": owner,
        "identity_url": canonical,
        "selected_staging_id": STAGING_B,
        "ignored_staging_ids": sorted(row["id"] for row in stage_rows[1:]),
        "inventory": inventory,
        "inventory_sha256": stable_json_sha256(inventory),
        "selected_lineage": {
            "course_id": COURSE_B,
            "ignored_course_ids": sorted(row["id"] for row in course_rows[1:]),
            "course_inventory": course_inventory,
            "course_inventory_sha256": stable_json_sha256(course_inventory),
            "reviewed_lineage": reviewed_lineage,
            "reviewed_lineage_sha256": stable_json_sha256(reviewed_lineage),
        },
        "supersedes_decision_sha256": None,
        "approval_reference": "fixture-only:sitemap-alias-decision",
    }
    manifest = FG2ScheduledAliasDecisionManifest.from_payload({
        "schema_version": 4,
        "decisions": [decision],
    })
    return {
        "canonical": canonical,
        "requested": requested,
        "owner": owner,
        "staging": stage_rows,
        "courses": course_rows,
        "cleansed": cleansed_rows,
        "enriched": enriched_rows,
        "decision": decision,
        "manifest": manifest,
    }


def _two_chain_scheduled_alias_fixture():
    """Build a synthetic v4 decision over two complete existing course chains."""
    source = _sitemap_window_alias_fixture()
    staging = [
        _complete_alias_content_row("staging_raw", row)
        for row in source["staging"][:2]
    ]
    cleansed = [
        _complete_alias_content_row("cleansed_programs", row)
        for row in source["cleansed"][:2]
    ]
    enriched = [
        _complete_alias_content_row("enriched_programs", row)
        for row in source["enriched"][:2]
    ]
    courses = [
        _complete_alias_content_row("courses", row)
        for row in source["courses"][:2]
    ]
    inventory = sorted(
        [scheduled_alias_identity_binding(row) for row in staging],
        key=lambda item: item["staging_id"],
    )
    course_inventory = sorted(
        [scheduled_alias_course_binding(row) for row in courses],
        key=lambda item: item["course_id"],
    )
    reviewed_lineage = _reviewed_alias_lineage(
        staging,
        courses_by_staging={
            staging[index]["id"]: courses[index] for index in range(2)
        },
        cleansed_by_staging={row["staging_id"]: row for row in cleansed},
        enriched_by_cleansed={row["cleansed_id"]: row for row in enriched},
    )
    decision = {
        "decision_id": "fixture-two-complete-course-chains",
        "institution_id": source["owner"],
        "identity_url": source["canonical"],
        "selected_staging_id": staging[0]["id"],
        "ignored_staging_ids": [staging[1]["id"]],
        "inventory": inventory,
        "inventory_sha256": fg2_run.stable_json_sha256(inventory),
        "selected_lineage": {
            "course_id": courses[0]["id"],
            "ignored_course_ids": [courses[1]["id"]],
            "course_inventory": course_inventory,
            "course_inventory_sha256": fg2_run.stable_json_sha256(course_inventory),
            "reviewed_lineage": reviewed_lineage,
            "reviewed_lineage_sha256": fg2_run.stable_json_sha256(reviewed_lineage),
        },
        "supersedes_decision_sha256": None,
        "approval_reference": "fixture-only:two-course-editorial-hypothesis",
    }
    manifest = FG2ScheduledAliasDecisionManifest.from_payload({
        "schema_version": 4,
        "decisions": [decision],
    })
    return {
        "canonical": source["canonical"],
        "owner": source["owner"],
        "staging": staging,
        "cleansed": cleansed,
        "enriched": enriched,
        "courses": courses,
        "decision": decision,
        "manifest": manifest,
    }


def _two_chain_scheduled_redirect_harvester(
    tmp_path, *, decision=True, drift=None, save_mode="changed"
):
    fixture = _two_chain_scheduled_alias_fixture()
    current_rows = [dict(row) for row in fixture["staging"]]
    if drift == "foreign_owner":
        current_rows[1]["institution_id"] = INSTITUTION_A
    elif drift == "staging_hash":
        current_rows[1]["content_hash"] = "f" * 64
    elif drift == "fourth_alias":
        current_rows.append({
            **current_rows[0],
            "id": "10000000-0000-4000-8000-000000000099",
            "url": "https://b.example/programs/unreviewed-fourth",
        })
    if drift == "cleansed_lineage":
        fixture["cleansed"][1]["url"] = "https://b.example/programs/unreviewed-lineage"

    database = Mock()

    def select_pipeline(table, **_kwargs):
        return {
            "cleansed_programs": fixture["cleansed"],
            "enriched_programs": fixture["enriched"],
        }[table]

    database.select_pipeline_raise.side_effect = select_pipeline
    database.select_service_raise.side_effect = lambda table, **_kwargs: (
        fixture["courses"] if table == "courses" else []
    )
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)
    harvester._scheduled_alias_decisions = (
        fixture["manifest"] if decision else FG2ScheduledAliasDecisionManifest.from_payload({
            "schema_version": 4, "decisions": [],
        })
    )
    inventory_calls = 0

    def inventory(*_args, **_kwargs):
        nonlocal inventory_calls
        inventory_calls += 1
        rows = [dict(row) for row in current_rows]
        if drift == "inventory_race" and inventory_calls > 1:
            rows[1]["content_hash"] = "e" * 64
        return rows

    harvester._scheduled_staging_alias_inventory = inventory
    harvester._course_for_refresh = lambda *_args, **_kwargs: {
        "kind": "refresh_existing",
        "course_id": fixture["decision"]["selected_lineage"]["course_id"],
    }
    handoffs = []
    manifest_path = tmp_path / "two-chain-alias-redirect.json"
    initialize_manifest(
        manifest_path,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        institutions=[{
            "institution_id": fixture["owner"],
            "profile_sha256": "b" * 64,
            "seed_sha256": "c" * 64,
            "http_requests": 1,
            "unique_urls": 1,
            "result": "preflight_passed",
        }],
        scheduled_alias_decisions_sha256=harvester._scheduled_alias_decisions.sha256,
    )
    harvester.cohort_manifest_path = manifest_path

    def save_to_staging(item):
        """Mirror the manifest side effect of an actual controlled refresh."""
        handoffs.append(dict(item))
        selected = fixture["staging"][0]
        unchanged = item["content_hash"] == selected.get("content_hash")
        if not unchanged and save_mode == "changed":
            append_manifest_entry(manifest_path, {
                "institution_id": fixture["owner"],
                "staging_id": selected["id"],
                "course_id": fixture["decision"]["selected_lineage"]["course_id"],
                "url_sha256": url_sha256(selected["url"]),
                "cleansed_url_sha256": cleansed_url_sha256_for_record(
                    item["url"],
                    effective_url=item.get("effective_url"),
                    canonical_url=item.get("canonical_url"),
                ),
                "content_sha256": item["content_hash"],
                "kind": "refresh_existing",
            })
        return {
            "id": fixture["decision"]["selected_staging_id"],
            "content_hash": item["content_hash"],
            "status": "processed" if unchanged else "pending",
        }

    harvester._save_to_staging = save_to_staging
    harvester._scheduled_course_alias_inventory = lambda *_args, **_kwargs: fixture["courses"]
    requested = fixture["staging"][1]["url"]
    canonical = fixture["canonical"]
    location = "/programs/canonical-holder"
    item = {
        "url": requested,
        "effective_url": canonical,
        "canonical_url": canonical,
        "institution_id": fixture["owner"],
        "status": "pending",
        "raw_html": "<html>fixture capture</html>",
        "content_hash": (
            fixture["staging"][0]["content_hash"]
            if save_mode == "unchanged"
            else "d" * 64
        ),
        "fg2_redirect_observation": {
            "schema_version": 1,
            "requested_url_sha256": url_sha256(requested),
            "final_url_sha256": url_sha256(canonical),
            "canonical_url_sha256": url_sha256(canonical),
            "hops": [{
                "from_url_sha256": url_sha256(requested),
                "status_code": 301,
                "location_sha256": hashlib.sha256(location.encode("utf-8")).hexdigest(),
                "to_url_sha256": url_sha256(canonical),
            }],
        },
    }
    return harvester, fixture, manifest_path, item, handoffs, current_rows


def test_scheduled_redirect_two_complete_chains_uses_exact_v4_decision(tmp_path):
    harvester, fixture, manifest_path, item, handoffs, _ = (
        _two_chain_scheduled_redirect_harvester(tmp_path)
    )

    result = harvester._redirect_to_existing_course(fixture["staging"][1], item)

    assert result["id"] == fixture["decision"]["selected_staging_id"]
    assert len(handoffs) == 1
    assert handoffs[0]["url"] == fixture["canonical"]
    payload = FG2CohortManifest.load(manifest_path, allow_empty=True).payload
    assert len(payload["entries"]) == 1
    assert payload["entries"][0]["content_sha256"] == item["content_hash"]
    assert payload["resolved_staging_aliases"][0]["basis"] == "versioned_owner_decision"
    assert len(payload["scheduled_alias_redirect_coverage"]) == 1
    coverage = payload["scheduled_alias_redirect_coverage"][0]
    assert coverage["source_staging_id"] == fixture["staging"][1]["id"]
    assert coverage["target_staging_id"] == fixture["decision"]["selected_staging_id"]


def test_scheduled_redirect_two_complete_chains_unchanged_content_needs_no_entry(tmp_path):
    harvester, fixture, manifest_path, item, _handoffs, _ = (
        _two_chain_scheduled_redirect_harvester(tmp_path, save_mode="unchanged")
    )

    result = harvester._redirect_to_existing_course(fixture["staging"][1], item)

    assert result["id"] == fixture["decision"]["selected_staging_id"]
    assert result["content_hash"] == fixture["staging"][0]["content_hash"]
    payload = FG2CohortManifest.load(manifest_path, allow_empty=True).payload
    assert payload["entries"] == []
    assert len(payload["scheduled_alias_redirect_coverage"]) == 1


def test_scheduled_redirect_two_complete_chains_changed_hash_without_entry_rejects(tmp_path):
    harvester, fixture, manifest_path, item, _handoffs, _ = (
        _two_chain_scheduled_redirect_harvester(tmp_path, save_mode="changed_without_entry")
    )

    with pytest.raises(InvalidControlledRun, match="decision or holder changed"):
        harvester._redirect_to_existing_course(fixture["staging"][1], item)

    payload = FG2CohortManifest.load(manifest_path, allow_empty=True).payload
    assert payload["entries"] == []
    assert payload["scheduled_alias_redirect_coverage"] == []


@pytest.mark.parametrize("drift", ["foreign_owner", "staging_hash", "cleansed_lineage", "fourth_alias", "inventory_race"])
def test_scheduled_redirect_two_chain_v4_decision_rejects_drift_before_refresh(tmp_path, drift):
    harvester, fixture, manifest_path, item, handoffs, _ = (
        _two_chain_scheduled_redirect_harvester(tmp_path, drift=drift)
    )

    with pytest.raises(HarvesterRunError):
        harvester._redirect_to_existing_course(fixture["staging"][1], item)

    assert handoffs == []
    payload = FG2CohortManifest.load(manifest_path, allow_empty=True).payload
    if drift == "inventory_race":
        assert len(payload["resolved_staging_aliases"]) == 1
        assert payload["resolved_staging_aliases"][0]["decision_id"] == (
            fixture["decision"]["decision_id"]
        )
    else:
        assert payload["resolved_staging_aliases"] == []
    assert payload["scheduled_alias_redirect_coverage"] == []


def test_scheduled_redirect_two_complete_chains_without_decision_stays_blocked(tmp_path):
    harvester, fixture, manifest_path, item, handoffs, _ = (
        _two_chain_scheduled_redirect_harvester(tmp_path, decision=False)
    )

    with pytest.raises(HarvesterRunError, match="redirect source or target identity drifted"):
        harvester._redirect_to_existing_course(fixture["staging"][1], item)

    assert handoffs == []
    payload = FG2CohortManifest.load(manifest_path, allow_empty=True).payload
    assert payload["resolved_staging_aliases"] == []
    assert payload["scheduled_alias_redirect_coverage"] == []


def test_scheduled_course_alias_inventory_unions_each_staging_url():
    fixture = _sitemap_window_alias_fixture()
    identity_urls = sorted({
        value
        for row in fixture["staging"]
        for value in (row.get("url"), row.get("effective_url"), row.get("canonical_url"))
        if isinstance(value, str) and value
    })
    courses_by_identity = {}
    for identity_url in identity_urls:
        identity = fg2_run.course_identity_url(identity_url)
        courses_by_identity[fg2_run.course_url_alias_filter([identity_url])] = [
            row for row in fixture["courses"]
            if fg2_run.course_identity_url(row["url"]) == identity
        ]
    database = Mock()
    database.select_service_raise.side_effect = lambda _table, **kwargs: courses_by_identity[
        kwargs["filters"]
    ]
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)

    rows = harvester._scheduled_course_alias_inventory(identity_urls)

    assert sorted(row["id"] for row in rows) == sorted(
        row["id"] for row in fixture["courses"]
    )
    assert database.select_service_raise.call_count == len(identity_urls)
    assert all(call.kwargs["limit"] == 4 for call in database.select_service_raise.call_args_list)


def test_scheduled_course_alias_inventory_rejects_fourth_course():
    fixture = _sitemap_window_alias_fixture()
    identity_urls = [row["url"] for row in fixture["staging"]]
    fourth_course = {
        "id": "70000000-0000-0000-0000-000000000099",
        "institution_id": fixture["owner"],
        "url": fixture["staging"][0]["url"],
        "is_active": False,
        "is_verified": False,
        "last_404_at": None,
    }
    database = Mock()
    database.select_service_raise.side_effect = [
        [*fixture["courses"], fourth_course],
    ]
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)

    with pytest.raises(HarvesterRunError, match="over the alias limit"):
        harvester._scheduled_course_alias_inventory(identity_urls)


def test_scheduled_staging_alias_inventory_reads_complete_reviewed_digest_projection():
    row = _complete_alias_content_row("staging_raw", {
        "id": STAGING_B,
        "institution_id": INSTITUTION_B,
        "url": URL_B,
        "status": "processed",
        "content_hash": "a" * 64,
        "discard_reason": None,
        "processing_error": None,
    })
    database = Mock()
    database.select_pipeline_raise.side_effect = lambda *_args, **_kwargs: [dict(row)]
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)

    observed = harvester._scheduled_staging_alias_inventory(
        [URL_B], error_context="reviewed"
    )

    assert len(observed) == 1
    expected_fields = set(fg2_run._SCHEDULED_ALIAS_CONTENT_FIELDS["staging_raw"])
    assert database.select_pipeline_raise.call_count == 3
    for call in database.select_pipeline_raise.call_args_list:
        assert expected_fields <= set(call.kwargs["columns"].split(","))
    assert fg2_run.scheduled_alias_content_sha256("staging_raw", observed[0]) == (
        fg2_run.scheduled_alias_content_sha256("staging_raw", row)
    )


@pytest.mark.parametrize("drift", [
    None, "fourth_alias", "staging_content", "cleansed_url", "enriched_url",
    "owner", "inventory_race", "unlisted_url", "course_inventory",
    "missing_observation", "observation_source", "observation_final", "observation_identity",
    "transport_trailing_slash", "transport_observation_mismatch", "transport_identity_mismatch",
    "transport_final_identity_mismatch", "source_row_trailing_slash",
    "source_effective_trailing_slash",
])
def test_scheduled_redirect_uses_only_exact_v4_alias_decision(tmp_path, drift):
    from copy import deepcopy

    fixture = _sitemap_window_alias_fixture(
        source_alias_trailing_slash=drift == "source_row_trailing_slash",
        source_effective_trailing_slash=drift == "source_effective_trailing_slash",
    )
    owner = fixture["owner"]
    stage_rows = [
        _complete_alias_content_row("staging_raw", row)
        for row in deepcopy(fixture["staging"])
    ]
    cleansed_rows = [
        _complete_alias_content_row("cleansed_programs", row)
        for row in deepcopy(fixture["cleansed"])
    ]
    enriched_rows = [
        _complete_alias_content_row("enriched_programs", row)
        for row in deepcopy(fixture["enriched"])
    ]
    course_rows = [
        _complete_alias_content_row("courses", row)
        for row in deepcopy(fixture["courses"])
    ]
    current_rows = [dict(row) for row in stage_rows]
    if drift == "fourth_alias":
        current_rows.append({
            **current_rows[0],
            "id": "10000000-0000-4000-8000-000000000099",
            "url": "https://b.example/programs/legacy-fourth",
        })
    elif drift == "staging_content":
        current_rows[0]["content_hash"] = "f" * 64
    elif drift == "cleansed_url":
        cleansed_rows[1]["url"] = "https://b.example/programs/unreviewed-clean-lineage"
    elif drift == "enriched_url":
        enriched_rows[1]["url"] = "https://b.example/programs/unreviewed-enriched-lineage"
    elif drift == "owner":
        current_rows[1]["institution_id"] = INSTITUTION_A
    elif drift == "course_inventory":
        course_rows.pop()

    database = Mock()

    def select_pipeline(table, **_kwargs):
        return {
            "staging_raw": current_rows,
            "cleansed_programs": cleansed_rows,
            "enriched_programs": enriched_rows,
        }[table]

    database.select_pipeline_raise.side_effect = select_pipeline
    database.select_service_raise.side_effect = lambda table, **_kwargs: (
        course_rows if table == "courses" else []
    )
    harvester = _make_inventory_harvester(database, scheduled_cohort=True)
    harvester._scheduled_alias_decisions = fixture["manifest"]
    harvester._scheduled_staging_alias_inventory = lambda *_args, **_kwargs: [
        dict(row) for row in current_rows
    ]
    manifest_path = tmp_path / f"redirect-decision-{drift or 'exact'}.json"
    initialize_manifest(
        manifest_path,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        institutions=[{
            "institution_id": owner,
            "profile_sha256": "b" * 64,
            "seed_sha256": "c" * 64,
            "http_requests": 0,
            "unique_urls": 0,
            "result": "preflight_passed",
        }],
        scheduled_alias_decisions_sha256=fixture["manifest"].sha256,
    )
    harvester.cohort_manifest_path = manifest_path
    requested = fixture["staging"][1]["url"]
    if drift in {"transport_trailing_slash", "transport_final_identity_mismatch"}:
        requested += "/"
    if drift == "unlisted_url":
        requested = "https://b.example/programs/not-in-reviewed-inventory"
    observation_url = requested
    if drift == "transport_observation_mismatch":
        observation_url = fixture["staging"][1]["url"] + "/"
    final_transport_url = (
        fixture["canonical"] + "/"
        if drift == "source_effective_trailing_slash"
        else fixture["canonical"]
    )
    item = {
        "url": requested,
        "effective_url": final_transport_url,
        "canonical_url": final_transport_url,
        "institution_id": owner,
        "status": "pending",
        "raw_name": "Reviewed existing course",
        "raw_html": "<html>new captured content</html>",
        "content_hash": "d" * 64,
    }
    location = "/programs/canonical-holder"
    item["fg2_redirect_observation"] = {
        "schema_version": 2 if observation_url.endswith("/") else 1,
        "requested_url_sha256": url_sha256(observation_url),
        "final_url_sha256": url_sha256(final_transport_url),
        "canonical_url_sha256": url_sha256(fixture["canonical"]),
        "hops": [{
            "from_url_sha256": url_sha256(observation_url),
            "status_code": 301,
            "location_sha256": hashlib.sha256(location.encode("utf-8")).hexdigest(),
            "to_url_sha256": url_sha256(final_transport_url),
        }],
    }
    if item["fg2_redirect_observation"]["schema_version"] == 2:
        item["fg2_redirect_observation"]["requested_identity_url_sha256"] = url_sha256(
            harvester_module.normalize_url(observation_url)
        )
        item["fg2_redirect_observation"]["final_identity_url_sha256"] = url_sha256(
            harvester_module.normalize_url(final_transport_url)
        )
        assert item["fg2_redirect_observation"]["requested_identity_url_sha256"] == url_sha256(
            harvester_module.normalize_url(fixture["staging"][1]["url"])
        )
        assert item["fg2_redirect_observation"]["requested_url_sha256"] == url_sha256(
            observation_url
        )
    if drift == "missing_observation":
        item.pop("fg2_redirect_observation")
    elif drift == "observation_source":
        item["fg2_redirect_observation"]["requested_url_sha256"] = "f" * 64
    elif drift == "observation_final":
        item["fg2_redirect_observation"]["final_url_sha256"] = "e" * 64
    elif drift == "observation_identity":
        item["fg2_redirect_observation"]["canonical_url_sha256"] = "e" * 64
    elif drift == "transport_identity_mismatch":
        item["fg2_redirect_observation"]["requested_identity_url_sha256"] = "e" * 64
    elif drift == "transport_final_identity_mismatch":
        item["fg2_redirect_observation"]["final_identity_url_sha256"] = "e" * 64

    if drift == "inventory_race":
        inventory_calls = 0

        def inventory_with_race(*_args, **_kwargs):
            nonlocal inventory_calls
            inventory_calls += 1
            result = [dict(row) for row in current_rows]
            if inventory_calls == 3:
                result[0]["content_hash"] = "e" * 64
            return result

        harvester._scheduled_staging_alias_inventory = inventory_with_race

    handoffs = []

    def capture_refresh_handoff(refresh_item):
        handoffs.append((
            dict(refresh_item),
            dict(harvester._discovered_rows_by_url[fixture["canonical"]]),
        ))
        append_manifest_entry(manifest_path, {
            "institution_id": owner,
            "staging_id": fixture["decision"]["selected_staging_id"],
            "course_id": fixture["decision"]["selected_lineage"]["course_id"],
            "url_sha256": url_sha256(fixture["staging"][0]["url"]),
            "cleansed_url_sha256": cleansed_url_sha256_for_record(
                refresh_item["url"],
                effective_url=refresh_item.get("effective_url"),
                canonical_url=refresh_item.get("canonical_url"),
            ),
            "content_sha256": item["content_hash"],
            "kind": "refresh_existing",
        })
        return {
            "id": fixture["decision"]["selected_staging_id"],
            "url": fixture["staging"][0]["url"],
            "status": "pending",
            "institution_id": owner,
            "content_hash": item["content_hash"],
        }

    harvester._save_to_staging = capture_refresh_handoff
    if drift in {
        None, "transport_trailing_slash", "source_row_trailing_slash",
        "source_effective_trailing_slash",
    }:
        result = harvester._redirect_to_existing_course(
            fixture["staging"][1], item
        )
        assert result["id"] == fixture["decision"]["selected_staging_id"]
        assert len(handoffs) == 1
        refresh_item, refresh_row = handoffs[0]
        assert refresh_item["url"] == fixture["canonical"]
        assert refresh_row["id"] == fixture["decision"]["selected_staging_id"]
        assert refresh_row["original_status"] == "processed"
        assert refresh_row["previous_content_hash"] == fixture["staging"][0]["content_hash"]
        assert refresh_row["expected_staging_url"] == fixture["staging"][0]["url"]
        payload = FG2CohortManifest.load(manifest_path, allow_empty=True).payload
        assert payload["resolved_staging_aliases"][0]["selected_staging_id"] == fixture["decision"]["selected_staging_id"]
        assert payload["discovery_rows"] == [{
            "institution_id": owner,
            "staging_id": fixture["decision"]["selected_staging_id"],
            "url_sha256": url_sha256(fixture["staging"][0]["url"]),
            "initial_status": "processed",
            "kind": "refresh_existing",
            "course_id": fixture["decision"]["selected_lineage"]["course_id"],
            "content_sha256": fixture["staging"][0]["content_hash"],
        }]
        assert payload.get("redirect_course_coverage", []) == []
        assert len(payload["scheduled_alias_redirect_coverage"]) == 1
        coverage = payload["scheduled_alias_redirect_coverage"][0]
        assert coverage["source_staging_id"] == fixture["staging"][1]["id"]
        assert coverage["target_staging_id"] == fixture["staging"][0]["id"]
        assert coverage["redirect_observation"]["hops"][0]["status_code"] == 301
        assert coverage["redirect_observation"]["requested_url_sha256"] == url_sha256(requested)
        assert coverage["redirect_observation"].get("requested_identity_url_sha256", url_sha256(requested)) == url_sha256(
            harvester_module.normalize_url(fixture["staging"][1]["url"])
        )
        from tests.fg2_full_pipeline_pg17.fg2_291_lineage import validate_redirect_coverage
        from copy import deepcopy

        post_staging = deepcopy(stage_rows)
        post_staging[0]["status"] = "processed"
        post_staging[0]["content_hash"] = item["content_hash"]
        postflight = lambda: validate_redirect_coverage(
            payload,
            post_staging,
            cleansed_rows=cleansed_rows,
            enriched_rows=enriched_rows,
            courses=course_rows,
            editorial_states=[],
        )
        assert postflight() == []
        source_clean = next(
            row for row in cleansed_rows
            if str(row.get("staging_id", "")).lower() == coverage["source_staging_id"]
        )
        source_clean_name = source_clean["clean_name"]
        source_clean["clean_name"] = "unreviewed alias-lineage drift"
        assert postflight() == ["scheduled_alias_redirect_source_lineage_unproven"]
        source_clean["clean_name"] = source_clean_name
        post_staging[1]["content_hash"] = "e" * 64
        assert postflight() == ["scheduled_alias_redirect_staging_binding_changed"]
        post_staging[1]["content_hash"] = stage_rows[1]["content_hash"]
        post_staging[0]["institution_id"] = INSTITUTION_A
        assert postflight() == ["scheduled_alias_redirect_staging_binding_changed"]
    else:
        with pytest.raises(HarvesterRunError) as rejected:
            harvester._redirect_to_existing_course(
                fixture["staging"][1], item
            )
        if drift == "transport_final_identity_mismatch":
            assert rejected.value._fg2_safe_reason_code == "alias_redirect_target_mismatch"
        assert handoffs == []
        assert database.patch_exact_one_raise.call_count == 0
        payload = FG2CohortManifest.load(manifest_path, allow_empty=True).payload
        assert payload.get("scheduled_alias_redirect_coverage", []) == []


def test_scheduled_alias_decision_without_a_visited_redirect_does_not_create_coverage(tmp_path):
    fixture = _sitemap_window_alias_fixture()
    manifest_path = tmp_path / "unvisited-alias.json"
    initialize_manifest(
        manifest_path,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        institutions=[{
            "institution_id": fixture["owner"],
            "profile_sha256": "b" * 64,
            "seed_sha256": "c" * 64,
            "http_requests": 0,
            "unique_urls": 0,
            "result": "preflight_passed",
        }],
        scheduled_alias_decisions_sha256=fixture["manifest"].sha256,
    )
    payload = FG2CohortManifest.load(manifest_path, allow_empty=True).payload
    assert payload["scheduled_alias_redirect_coverage"] == []


@pytest.mark.parametrize("drift", [None, "identity", "fourth_alias", "unlisted_url", "missing_receipt"])
def test_sitemap_window_accepts_only_versioned_three_row_alias_decision(drift):
    from types import SimpleNamespace

    fixture = _sitemap_window_alias_fixture()
    owner = fixture["owner"]
    rows = [dict(row) for row in fixture["staging"]]
    requested = fixture["requested"]
    if drift == "identity":
        rows[2]["canonical_url"] = "https://b.example/programs/drifted"
    elif drift == "fourth_alias":
        rows.append({
            **rows[0],
            "id": "10000000-0000-4000-8000-000000000013",
            "url": "https://b.example/programs/legacy-c",
        })
    elif drift == "unlisted_url":
        requested = "https://b.example/programs/not-in-decision"
    receipt = {
        "basis": "versioned_owner_decision",
        "url_sha256": url_sha256(fixture["canonical"]),
        "selected_staging_id": STAGING_B,
        "course_id": COURSE_B,
        "decision_id": fixture["decision"]["decision_id"],
        "decision_sha256": stable_json_sha256(fixture["decision"]),
        "decision_manifest_sha256": fixture["manifest"].sha256,
        "inventory_sha256": fixture["decision"]["inventory_sha256"],
    }
    harvester = object.__new__(UniversalHarvester)
    harvester.institution = {"id": owner}
    harvester._scheduled_alias_decisions = fixture["manifest"]
    harvester._scheduled_resolved_staging_aliases = (
        {} if drift == "missing_receipt" else {fixture["canonical"]: receipt}
    )
    harvester.db = SimpleNamespace(
        select_pipeline_raise=lambda table, **_: [fixture["staging"][0]] if table == "staging_raw" else []
    )
    harvester._scheduled_staging_alias_inventory = lambda *args, **kwargs: rows

    if drift is None:
        assert len(harvester._sitemap_progress_proof(
            requested, STAGING_B, course_id=COURSE_B
        )) == 64
    else:
        with pytest.raises(HarvesterRunError, match="staging ownership drifted|resolution is missing"):
            harvester._sitemap_progress_proof(requested, STAGING_B, course_id=COURSE_B)


def test_sitemap_window_recovers_alias_decision_without_current_run_receipt():
    from types import SimpleNamespace

    fixture = _sitemap_window_alias_fixture()
    owner = fixture["owner"]
    database = SimpleNamespace(select_pipeline_raise=lambda table, **_: {
        "staging_raw": [fixture["staging"][0]],
        "cleansed_programs": [fixture["cleansed"][0]],
        "enriched_programs": [fixture["enriched"][0]],
    }[table])
    harvester = object.__new__(UniversalHarvester)
    harvester.institution = {"id": owner}
    harvester._scheduled_alias_decisions = fixture["manifest"]
    harvester._scheduled_resolved_staging_aliases = {}
    harvester.db = database
    harvester._scheduled_staging_alias_inventory = lambda *args, **kwargs: fixture["staging"]
    harvester._scheduled_course_alias_inventory = lambda identity_url: fixture["courses"]
    harvester._course_for_refresh = lambda _: pytest.fail(
        "continuation recovery must validate the durable alias decision without in-memory state"
    )

    proof = harvester._sitemap_progress_proof(
        fixture["requested"], STAGING_B, require_downstream=True, course_id=COURSE_B
    )
    assert len(proof) == 64


def _alias_transition_evidence(fixture, *, staging=None, cleansed=None, enriched=None, courses=None):
    from copy import deepcopy

    staging = deepcopy(staging if staging is not None else fixture["staging"])
    cleansed = deepcopy(cleansed if cleansed is not None else fixture["cleansed"])
    enriched = deepcopy(enriched if enriched is not None else fixture["enriched"])
    courses = deepcopy(courses if courses is not None else fixture["courses"])
    clean_by_stage = {str(row["staging_id"]).lower(): row for row in cleansed}
    enriched_by_clean = {str(row["cleansed_id"]).lower(): row for row in enriched}
    course_by_id = {str(row["id"]).lower(): row for row in courses}
    output = []
    for raw in sorted(staging, key=lambda row: row["id"].lower()):
        raw = _complete_alias_content_row("staging_raw", raw)
        clean = clean_by_stage.get(raw["id"].lower())
        clean = _complete_alias_content_row("cleansed_programs", clean) if clean else None
        enriched_row = enriched_by_clean.get(str((clean or {}).get("id") or "").lower()) if clean else None
        enriched_row = _complete_alias_content_row("enriched_programs", enriched_row) if enriched_row else None
        course_id = next(
            (
                str(item.get("course_id") or "").lower()
                for item in fixture["decision"]["selected_lineage"]["reviewed_lineage"]
                if item["staging_id"].lower() == raw["id"].lower()
            ),
            None,
        )
        course = course_by_id.get(course_id) if course_id else None
        course = _complete_alias_content_row("courses", course) if course else None
        editorial_hash = fg2_run.scheduled_alias_content_sha256(
            "course_editorial_state", None, absent_identity=course_id
        ) if course_id else None
        editorial_protected_hash = fg2_run.scheduled_alias_editorial_transition_hashes(
            None, absent_identity=course_id or raw["id"]
        )["editorial_protected_state_sha256"]
        output.append({
            "staging_id": raw["id"].lower(),
            "staging_content_sha256": fg2_run.scheduled_alias_content_sha256("staging_raw", raw),
            "cleansed_id": str(clean["id"]).lower() if clean else None,
            "cleansed_content_sha256": fg2_run.scheduled_alias_content_sha256("cleansed_programs", clean),
            "enriched_id": str(enriched_row["id"]).lower() if enriched_row else None,
            "enriched_content_sha256": fg2_run.scheduled_alias_content_sha256("enriched_programs", enriched_row),
            "course_id": course_id,
            "course_content_sha256": fg2_run.scheduled_alias_content_sha256("courses", course),
            "editorial_state_sha256": editorial_hash,
            "editorial_protected_state_sha256": editorial_protected_hash,
            "institution_id": raw["institution_id"].lower(),
            "staging_url_sha256": url_sha256(raw["url"]),
            "staging_identity_url_sha256": url_sha256(
                harvester_module.normalize_url(raw["url"])
            ),
            "staging_effective_url_sha256": url_sha256(raw["effective_url"]) if raw["effective_url"] else None,
            "staging_effective_identity_url_sha256": url_sha256(
                harvester_module.normalize_url(raw["effective_url"])
            ) if raw["effective_url"] else None,
            "staging_canonical_url_sha256": url_sha256(raw["canonical_url"]) if raw["canonical_url"] else None,
            "staging_canonical_identity_url_sha256": url_sha256(
                harvester_module.normalize_url(raw["canonical_url"])
            ) if raw["canonical_url"] else None,
            "staging_status": raw["status"],
            "cleansed_url_sha256": url_sha256(clean["url"]) if clean else None,
            "cleansed_effective_url_sha256": url_sha256(clean["effective_url"]) if clean and clean["effective_url"] else None,
            "cleansed_effective_identity_url_sha256": url_sha256(
                harvester_module.normalize_url(clean["effective_url"])
            ) if clean and clean["effective_url"] else None,
            "cleansed_canonical_url_sha256": url_sha256(clean["canonical_url"]) if clean and clean["canonical_url"] else None,
            "cleansed_canonical_identity_url_sha256": url_sha256(
                harvester_module.normalize_url(clean["canonical_url"])
            ) if clean and clean["canonical_url"] else None,
            "cleansed_status": clean["status"] if clean else None,
            "enriched_url_sha256": url_sha256(enriched_row["url"]) if enriched_row else None,
            "enriched_status": enriched_row["status"] if enriched_row else None,
            "course_url_sha256": url_sha256(course["url"]) if course else None,
        })
    return output


def _alias_transition_resolution(fixture, pre_lineage):
    decision = fixture["decision"]
    selected_id = decision["selected_staging_id"]
    selected_clean = next(row for row in fixture["cleansed"] if row["staging_id"] == selected_id)
    selected_enriched = next(row for row in fixture["enriched"] if row["cleansed_id"] == selected_clean["id"])
    inventory = sorted([scheduled_alias_inventory_binding(row) for row in fixture["staging"]], key=lambda row: row["staging_id"])
    course_inventory = sorted([scheduled_alias_course_binding(row) for row in fixture["courses"]], key=lambda row: row["course_id"])
    return {
        "institution_id": fixture["owner"],
        "url_sha256": url_sha256(decision["identity_url"]),
        "selected_staging_id": selected_id,
        "ignored_staging_ids": sorted(decision["ignored_staging_ids"]),
        "basis": "versioned_owner_decision",
        "cleansed_id": selected_clean["id"],
        "enriched_id": selected_enriched["id"],
        "course_id": decision["selected_lineage"]["course_id"],
        "decision_id": decision["decision_id"],
        "decision_sha256": stable_json_sha256(decision),
        "decision_manifest_sha256": fixture["manifest"].sha256,
        "inventory_sha256": decision["inventory_sha256"],
        "observed_inventory_sha256": stable_json_sha256(inventory),
        "selected_content_sha256": next(row["content_hash"] for row in fixture["staging"] if row["id"] == selected_id),
        "cleansed_status_before": selected_clean["status"],
        "enriched_status_before": selected_enriched["status"],
        "ignored_course_ids": sorted(decision["selected_lineage"]["ignored_course_ids"]),
        "course_inventory_sha256": decision["selected_lineage"]["course_inventory_sha256"],
        "observed_course_inventory_sha256": stable_json_sha256(course_inventory),
        "reviewed_lineage_sha256": decision["selected_lineage"]["reviewed_lineage_sha256"],
        "reviewed_lineage": pre_lineage,
        "observed_lineage": pre_lineage,
        "ignored_discovery_bindings": [],
    }


def test_sync_post_lineage_keeps_transport_and_normalized_identity_hashes():
    from scripts.core.sync_vector_worker import SyncVectorWorker

    fixture = _sitemap_window_alias_fixture(
        source_alias_trailing_slash=True,
        source_effective_trailing_slash=True,
    )
    pre_lineage = _alias_transition_evidence(fixture)
    resolution = _alias_transition_resolution(fixture, pre_lineage)
    staging_rows = [
        _complete_alias_content_row("staging_raw", row) for row in fixture["staging"]
    ]
    cleansed_rows = [
        _complete_alias_content_row("cleansed_programs", row) for row in fixture["cleansed"]
    ]
    enriched_rows = [
        _complete_alias_content_row("enriched_programs", row) for row in fixture["enriched"]
    ]
    course_rows = [
        _complete_alias_content_row("courses", row) for row in fixture["courses"]
    ]
    database = Mock()

    def select_pipeline(table, **_kwargs):
        return {
            "staging_raw": staging_rows,
            "cleansed_programs": cleansed_rows,
            "enriched_programs": enriched_rows,
        }[table]

    def select_service(table, **_kwargs):
        if table == "courses":
            return course_rows
        if table == "course_editorial_state":
            return []
        raise AssertionError(f"unexpected service table: {table}")

    database.select_pipeline_raise.side_effect = select_pipeline
    database.select_service_raise.side_effect = select_service
    worker = SyncVectorWorker.__new__(SyncVectorWorker)
    worker.db = database

    post_lineage = worker._capture_scheduled_alias_post_lineage(resolution)
    accepted = fg2_run._validate_scheduled_alias_lineage_evidence(
        post_lineage,
        institution_id=fixture["owner"],
        require_editorial_transition=True,
    )

    source_id = fixture["staging"][1]["id"].lower()
    source = next(row for row in accepted if row["staging_id"] == source_id)
    raw_stage = fixture["staging"][1]
    assert source["staging_url_sha256"] == url_sha256(raw_stage["url"])
    assert source["staging_identity_url_sha256"] == url_sha256(
        harvester_module.normalize_url(raw_stage["url"])
    )
    assert source["staging_effective_url_sha256"] == url_sha256(raw_stage["effective_url"])
    assert source["staging_effective_identity_url_sha256"] == url_sha256(
        harvester_module.normalize_url(raw_stage["effective_url"])
    )
    assert source["staging_canonical_url_sha256"] == url_sha256(raw_stage["canonical_url"])
    assert source["staging_canonical_identity_url_sha256"] == url_sha256(
        harvester_module.normalize_url(raw_stage["canonical_url"])
    )
    assert source["staging_url_sha256"] != source["staging_identity_url_sha256"]
    assert source["staging_effective_url_sha256"] != source[
        "staging_effective_identity_url_sha256"
    ]
    assert source["staging_canonical_url_sha256"] != source[
        "staging_canonical_identity_url_sha256"
    ]


def test_scheduled_alias_editorial_transition_hash_excludes_only_sync_owned_quality_fields():
    from copy import deepcopy

    editorial = _complete_alias_content_row("course_editorial_state", {
        "course_id": COURSE_B,
        "editorial_status": "reviewed",
        "quality_status": "needs_review",
        "missing_fields": ["modality"],
        "field_sources": {"modality": "sync"},
        "field_timestamps": {"modality": "2026-12-10T00:00:00Z"},
        "editorial_metadata": {"review_note": "human-reviewed"},
        "manual_overrides": {"start_date_text": "2027-01"},
        "availability_status": "upcoming",
        "manual_updated_by": INSTITUTION_A,
        "version": 3,
    })
    after_sync = deepcopy(editorial)
    after_sync.update({
        "quality_status": "complete",
        "missing_fields": [],
        "field_sources": {"modality": "course"},
        "field_timestamps": {"modality": "2026-12-10T00:01:00Z"},
        "version": 4,
    })
    before_full = fg2_run.scheduled_alias_content_sha256("course_editorial_state", editorial)
    after_full = fg2_run.scheduled_alias_content_sha256("course_editorial_state", after_sync)
    before_protected = fg2_run.scheduled_alias_editorial_transition_hashes(editorial)
    after_protected = fg2_run.scheduled_alias_editorial_transition_hashes(after_sync)
    assert before_full != after_full
    assert before_protected == after_protected

    changed_manual_state = deepcopy(after_sync)
    changed_manual_state["availability_status"] = "cancelled"
    assert fg2_run.scheduled_alias_editorial_transition_hashes(changed_manual_state) != after_protected
    changed_override = deepcopy(after_sync)
    changed_override["manual_overrides"]["start_date_text"] = "2027-02"
    assert fg2_run.scheduled_alias_editorial_transition_hashes(changed_override) != after_protected


def test_scheduled_alias_transition_receipt_is_bound_to_post_sync_state_and_fail_closed():
    from copy import deepcopy

    fixture = _sitemap_window_alias_fixture()
    pre = _alias_transition_evidence(fixture)
    selected_id = fixture["decision"]["selected_staging_id"]
    pre_selected = next(row for row in pre if row["staging_id"] == selected_id)
    # The legacy row was observed with slash-terminated effective/canonical
    # transport URLs. The scheduled refresh records the same normalized
    # identity without that trailing slash; the receipt must bind both sides
    # while rejecting any change to their normalized identity digests.
    pre_selected["staging_effective_url_sha256"] = url_sha256(
        fixture["canonical"] + "/"
    )
    pre_selected["staging_canonical_url_sha256"] = url_sha256(
        fixture["canonical"] + "/"
    )
    pre_selected["cleansed_effective_url_sha256"] = url_sha256(
        fixture["canonical"] + "/"
    )
    pre_selected["cleansed_canonical_url_sha256"] = url_sha256(
        fixture["canonical"] + "/"
    )
    resolution = _alias_transition_resolution(fixture, pre)
    post_staging = deepcopy(fixture["staging"])
    post_cleansed = deepcopy(fixture["cleansed"])
    post_enriched = deepcopy(fixture["enriched"])
    post_courses = deepcopy(fixture["courses"])
    post_staging[0]["content_hash"] = "d" * 64
    post_cleansed[0]["clean_name"] = "Updated by the completed Sync"
    post_enriched[0]["official_name"] = "Updated by the completed Sync"
    post_courses[0]["name"] = "Updated by the completed Sync"
    post = _alias_transition_evidence(
        fixture,
        staging=post_staging,
        cleansed=post_cleansed,
        enriched=post_enriched,
        courses=post_courses,
    )
    post_selected = next(row for row in post if row["staging_id"] == selected_id)
    assert pre_selected["staging_effective_url_sha256"] != post_selected[
        "staging_effective_url_sha256"
    ]
    assert pre_selected["staging_canonical_url_sha256"] != post_selected[
        "staging_canonical_url_sha256"
    ]
    assert pre_selected["staging_effective_identity_url_sha256"] == post_selected[
        "staging_effective_identity_url_sha256"
    ]
    assert pre_selected["staging_canonical_identity_url_sha256"] == post_selected[
        "staging_canonical_identity_url_sha256"
    ]
    assert pre_selected["cleansed_effective_url_sha256"] != post_selected[
        "cleansed_effective_url_sha256"
    ]
    assert pre_selected["cleansed_canonical_url_sha256"] != post_selected[
        "cleansed_canonical_url_sha256"
    ]
    assert pre_selected["cleansed_effective_identity_url_sha256"] == post_selected[
        "cleansed_effective_identity_url_sha256"
    ]
    assert pre_selected["cleansed_canonical_identity_url_sha256"] == post_selected[
        "cleansed_canonical_identity_url_sha256"
    ]
    # Sync is allowed to refresh its computed H2 quality fields. The full
    # editorial digest remains recorded on both sides, while human-controlled
    # editorial state stays separately bound and unchanged.
    post_selected["editorial_state_sha256"] = "e" * 64
    assert pre_selected["editorial_state_sha256"] != post_selected["editorial_state_sha256"]
    assert pre_selected["editorial_protected_state_sha256"] == post_selected[
        "editorial_protected_state_sha256"
    ]
    binding = "f" * 64
    alias_list_sha = stable_json_sha256([resolution])
    receipt = fg2_run.build_scheduled_alias_transition_receipt(
        resolution,
        post,
        window_binding_sha256=binding,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        window_alias_resolution_sha256=alias_list_sha,
    )
    assert fg2_run.validate_scheduled_alias_transition_receipt(
        receipt,
        decision=fixture["decision"],
        decision_manifest_sha256=fixture["manifest"].sha256,
        current_lineage=post,
        window_binding_sha256=binding,
        current_run_id="123456790",
        institution_id=fixture["owner"],
    ) == receipt["receipt_sha256"]

    for current_run, wrong_binding, changed in (
        ("123456789", binding, post),
        ("123456790", "e" * 64, post),
        (
            "123456790",
            binding,
            [
                {**row, "course_url_sha256": "e" * 64}
                if row["staging_id"] == fixture["decision"]["selected_staging_id"]
                else row
                for row in post
            ],
        ),
    ):
        with pytest.raises(InvalidControlledRun):
            fg2_run.validate_scheduled_alias_transition_receipt(
                receipt,
                decision=fixture["decision"],
                decision_manifest_sha256=fixture["manifest"].sha256,
                current_lineage=changed,
                window_binding_sha256=wrong_binding,
                current_run_id=current_run,
                institution_id=fixture["owner"],
            )

    for drift in (
        "ignored_content",
        "holder_url",
        "holder_effective_identity",
        "holder_canonical_identity",
        "holder_cleansed_effective_identity",
        "holder_cleansed_canonical_identity",
        "editorial",
    ):
        rejected = deepcopy(post)
        selected_id = fixture["decision"]["selected_staging_id"]
        target = next(row for row in rejected if row["staging_id"] == selected_id)
        if drift == "ignored_content":
            next(row for row in rejected if row["staging_id"] != selected_id)["staging_content_sha256"] = "e" * 64
        elif drift == "holder_url":
            target["course_url_sha256"] = "e" * 64
        elif drift == "holder_effective_identity":
            target["staging_effective_identity_url_sha256"] = "e" * 64
        elif drift == "holder_canonical_identity":
            target["staging_canonical_identity_url_sha256"] = "e" * 64
        elif drift == "holder_cleansed_effective_identity":
            target["cleansed_effective_identity_url_sha256"] = "e" * 64
        elif drift == "holder_cleansed_canonical_identity":
            target["cleansed_canonical_identity_url_sha256"] = "e" * 64
        else:
            target["editorial_state_sha256"] = "e" * 64
            target["editorial_protected_state_sha256"] = "f" * 64
        with pytest.raises(InvalidControlledRun):
            fg2_run.build_scheduled_alias_transition_receipt(
                resolution,
                rejected,
                window_binding_sha256=binding,
                run_id="123456789",
                run_attempt=1,
                source_sha=SOURCE_SHA,
                window_alias_resolution_sha256=alias_list_sha,
            )

    incomplete_editorial = deepcopy(post)
    next(row for row in incomplete_editorial if row["staging_id"] == selected_id).pop(
        "editorial_protected_state_sha256"
    )
    with pytest.raises(InvalidControlledRun, match="lineage fields are malformed"):
        fg2_run.build_scheduled_alias_transition_receipt(
            resolution,
            incomplete_editorial,
            window_binding_sha256=binding,
            run_id="123456789",
            run_attempt=1,
            source_sha=SOURCE_SHA,
            window_alias_resolution_sha256=alias_list_sha,
        )

    tampered = deepcopy(receipt)
    tampered["post_lineage_sha256"] = "e" * 64
    with pytest.raises(InvalidControlledRun):
        fg2_run.validate_scheduled_alias_transition_receipt(
            tampered,
            decision=fixture["decision"],
            decision_manifest_sha256=fixture["manifest"].sha256,
            current_lineage=post,
            window_binding_sha256=binding,
            current_run_id="123456790",
            institution_id=fixture["owner"],
        )


def test_scheduled_alias_transition_allows_only_missing_cleansed_identity_completion():
    from copy import deepcopy

    fixture = _sitemap_window_alias_fixture()
    selected_id = fixture["decision"]["selected_staging_id"]
    selected_stage = next(row for row in fixture["staging"] if row["id"] == selected_id)
    pre_cleansed = deepcopy(fixture["cleansed"])
    selected_clean = next(row for row in pre_cleansed if row["staging_id"] == selected_id)
    selected_clean["effective_url"] = None
    selected_clean["canonical_url"] = None
    pre = _alias_transition_evidence(fixture, cleansed=pre_cleansed)
    resolution = _alias_transition_resolution(fixture, pre)

    post_cleansed = deepcopy(pre_cleansed)
    selected_post_clean = next(row for row in post_cleansed if row["staging_id"] == selected_id)
    selected_post_clean["effective_url"] = selected_stage["effective_url"]
    selected_post_clean["canonical_url"] = selected_stage["canonical_url"]
    post = _alias_transition_evidence(fixture, cleansed=post_cleansed)
    binding = "f" * 64
    receipt = fg2_run.build_scheduled_alias_transition_receipt(
        resolution,
        post,
        window_binding_sha256=binding,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        window_alias_resolution_sha256=stable_json_sha256([resolution]),
    )
    assert receipt["post_lineage_sha256"] == stable_json_sha256(receipt["post_lineage"])

    changed_to_foreign_identity = deepcopy(post)
    selected_post = next(row for row in changed_to_foreign_identity if row["staging_id"] == selected_id)
    selected_post["cleansed_canonical_identity_url_sha256"] = "e" * 64
    with pytest.raises(InvalidControlledRun, match="owner, URL, or lineage changed"):
        fg2_run.build_scheduled_alias_transition_receipt(
            resolution,
            changed_to_foreign_identity,
            window_binding_sha256=binding,
            run_id="123456789",
            run_attempt=1,
            source_sha=SOURCE_SHA,
            window_alias_resolution_sha256=stable_json_sha256([resolution]),
        )

    stale_existing_identity = deepcopy(pre)
    stale_selected = next(row for row in stale_existing_identity if row["staging_id"] == selected_id)
    stale_selected["cleansed_canonical_identity_url_sha256"] = "d" * 64
    stale_resolution = _alias_transition_resolution(fixture, stale_existing_identity)
    with pytest.raises(InvalidControlledRun, match="owner, URL, or lineage changed"):
        fg2_run.build_scheduled_alias_transition_receipt(
            stale_resolution,
            post,
            window_binding_sha256=binding,
            run_id="123456789",
            run_attempt=1,
            source_sha=SOURCE_SHA,
            window_alias_resolution_sha256=stable_json_sha256([stale_resolution]),
        )


def test_scheduled_alias_post_sync_receipt_resumes_only_through_real_resolver(tmp_path: Path):
    from copy import deepcopy

    fixture = _sitemap_window_alias_fixture()
    staging = [_complete_alias_content_row("staging_raw", row) for row in fixture["staging"]]
    cleansed = [_complete_alias_content_row("cleansed_programs", row) for row in fixture["cleansed"]]
    enriched = [_complete_alias_content_row("enriched_programs", row) for row in fixture["enriched"]]
    courses = [_complete_alias_content_row("courses", row) for row in fixture["courses"]]
    db = Mock()

    def select_pipeline(table, **_kwargs):
        return {
            "staging_raw": staging,
            "cleansed_programs": cleansed,
            "enriched_programs": enriched,
        }[table]

    def select_service(table, **_kwargs):
        if table == "courses":
            return courses
        if table == "course_editorial_state":
            return []
        raise AssertionError(f"unexpected service table: {table}")

    db.select_pipeline_raise.side_effect = select_pipeline
    db.select_service_raise.side_effect = select_service

    def make_harvester(path, *, run_id, state=None):
        harvester = _make_inventory_harvester(db, scheduled_cohort=True)
        harvester._scheduled_alias_decisions = fixture["manifest"]
        harvester._scheduled_resolved_staging_aliases = {}
        harvester.cohort_manifest_path = path
        harvester._controlled_manifest = SimpleNamespace(payload={"run_id": run_id})
        harvester._sitemap_window_binding = "f" * 64
        harvester._sitemap_window_state = state
        initialize_manifest(
            path,
            run_id=run_id,
            run_attempt=1,
            source_sha=SOURCE_SHA,
            institutions=[{
                "institution_id": fixture["owner"],
                "profile_sha256": "b" * 64,
                "seed_sha256": "c" * 64,
                "http_requests": 1,
                "unique_urls": 1,
                "result": "preflight_passed",
            }],
            scheduled_alias_decisions_sha256=fixture["manifest"].sha256,
        )
        for stage, course in zip(staging[1:], courses[1:]):
            append_manifest_discovery_row(path, {
                "institution_id": fixture["owner"],
                "staging_id": stage["id"],
                "url_sha256": url_sha256(stage["url"]),
                "initial_status": "processed",
                "kind": "refresh_existing",
                "course_id": course["id"],
                "content_sha256": stage["content_hash"],
            })
        return harvester

    # First-window resolution records the exact evidence that Sync later seals.
    first = make_harvester(tmp_path / "first.json", run_id="123456789")
    selected = first._resolve_scheduled_staging_alias_decision(
        fixture["canonical"], staging, fixture["decision"]
    )
    assert selected["id"] == fixture["decision"]["selected_staging_id"]
    first_manifest = FG2CohortManifest.load(first.cohort_manifest_path, allow_empty=True).payload
    resolution = first_manifest["resolved_staging_aliases"][0]

    # Mimic completed Sync: mutate only the selected holder and preserve all
    # ignored alias rows and the selected course's editorial absence/content.
    post_staging = deepcopy(staging)
    post_cleansed = deepcopy(cleansed)
    post_enriched = deepcopy(enriched)
    post_courses = deepcopy(courses)
    post_staging[0]["content_hash"] = "d" * 64
    post_cleansed[0]["clean_name"] = "post-sync holder"
    post_enriched[0]["official_name"] = "post-sync holder"
    post_courses[0]["name"] = "post-sync holder"
    post_lineage = _alias_transition_evidence(
        fixture,
        staging=post_staging,
        cleansed=post_cleansed,
        enriched=post_enriched,
        courses=post_courses,
    )
    binding = "f" * 64
    alias_resolution_sha256 = stable_json_sha256([resolution])
    receipt = fg2_run.build_scheduled_alias_transition_receipt(
        resolution,
        post_lineage,
        window_binding_sha256=binding,
        run_id="123456789",
        run_attempt=1,
        source_sha=SOURCE_SHA,
        window_alias_resolution_sha256=alias_resolution_sha256,
    )
    prior_state = {
        "version": 1,
        "binding": binding,
        "token": "completed-token",
        "claimed_until": None,
        "completed": {
            url_sha256(fixture["canonical"]): {
                "staging_id": fixture["decision"]["selected_staging_id"],
                "course_id": fixture["decision"]["selected_lineage"]["course_id"],
                "identity_sha256": "a" * 64,
            },
        },
        "window_run": {
            "run_id": "123456789",
            "run_attempt": 1,
            "source_sha": SOURCE_SHA,
            "alias_resolution_sha256": alias_resolution_sha256,
        },
        "alias_transitions": {stable_json_sha256(fixture["decision"]): receipt},
    }
    staging[:] = post_staging
    cleansed[:] = post_cleansed
    enriched[:] = post_enriched
    courses[:] = post_courses

    second = make_harvester(
        tmp_path / "second.json", run_id="123456790", state=prior_state
    )
    # The next run has a different plan binding; its transition must still be
    # validated against the exact persisted binding of the completed window.
    second._sitemap_window_binding = "c" * 64
    # The transition permits a new run to classify the reviewed holder, but it
    # is bound to the completed prior window and exact incoming content hash.
    resumed = second._resolve_scheduled_staging_alias_decision(
        fixture["canonical"],
        staging,
        fixture["decision"],
        allow_transition=True,
        incoming_content_sha256=staging[0]["content_hash"],
    )
    assert resumed["id"] == fixture["decision"]["selected_staging_id"]
    current_manifest = FG2CohortManifest.load(second.cohort_manifest_path, allow_empty=True).payload
    assert current_manifest["resolved_staging_aliases"][0]["transition_receipt_sha256"] == receipt["receipt_sha256"]

    # A later completed window replaces the state row's top-level run and
    # completion summary, while preserving the earlier post-Sync receipt.
    # A third run must validate that receipt from its own immutable bindings,
    # not require it to match the latest window summary.
    second_window_state = deepcopy(prior_state)
    second_window_state["window_run"] = {
        "run_id": "123456790",
        "run_attempt": 1,
        "source_sha": SOURCE_SHA,
        "alias_resolution_sha256": stable_json_sha256([]),
    }
    second_window_state["completed"] = {
        url_sha256("https://continuation.example/other-detail"): {
            "staging_id": "12345678-1234-4234-8234-123456789abc",
            "course_id": "87654321-4321-4321-8321-cba987654321",
            "identity_sha256": "b" * 64,
        },
    }
    third = make_harvester(
        tmp_path / "third.json", run_id="123456791", state=second_window_state
    )
    resumed_after_second_window = third._resolve_scheduled_staging_alias_decision(
        fixture["canonical"],
        staging,
        fixture["decision"],
        allow_transition=True,
        incoming_content_sha256=staging[0]["content_hash"],
    )
    assert resumed_after_second_window["id"] == fixture["decision"]["selected_staging_id"]
    third_manifest = FG2CohortManifest.load(third.cohort_manifest_path, allow_empty=True).payload
    assert third_manifest["resolved_staging_aliases"][0]["transition_receipt_sha256"] == receipt["receipt_sha256"]

    # Exercise the actual no-write continuation path: the historical alias
    # resolves through the receipt, the holder is selected, and an unchanged
    # payload returns without reaching a staging PATCH.
    refresh_course = second._course_for_refresh(
        fixture["canonical"], allow_transition=True, read_only_checkpoint=True
    )
    assert refresh_course["course_id"] == fixture["decision"]["selected_lineage"]["course_id"]
    captured = []
    second._save_to_staging = lambda item: captured.append(item) or {
        "id": fixture["decision"]["selected_staging_id"],
        "status": "processed",
        "content_hash": staging[0]["content_hash"],
    }
    resumed_item = {
        "url": fixture["requested"],
        "effective_url": fixture["canonical"],
        "canonical_url": fixture["canonical"],
        "content_hash": staging[0]["content_hash"],
        "raw_html": "<html>retained fixture</html>",
        "fg2_redirect_observation": {
            "schema_version": 1,
            "requested_url_sha256": url_sha256(fixture["requested"]),
            "final_url_sha256": url_sha256(fixture["canonical"]),
            "canonical_url_sha256": url_sha256(fixture["canonical"]),
            "hops": [{
                "from_url_sha256": url_sha256(fixture["requested"]),
                "status_code": 301,
                "location_sha256": hashlib.sha256(
                    "/programs/canonical-holder".encode("utf-8")
                ).hexdigest(),
                "to_url_sha256": url_sha256(fixture["canonical"]),
            }],
        },
    }
    redirected = second._redirect_to_existing_course(staging[1], resumed_item)
    assert redirected["status"] == "processed"
    assert captured[0]["url"] == fixture["canonical"]
    assert captured[0]["content_hash"] == staging[0]["content_hash"]
    selected_refresh = second._discovered_rows_by_url[fixture["canonical"]]
    second._verify_resolved_staging_identity(selected_refresh, captured[0])

    for receipt_state, incoming_hash in (
        ({**prior_state, "alias_transitions": {}}, staging[0]["content_hash"]),
        ({**prior_state, "binding": "e" * 64}, staging[0]["content_hash"]),
        (prior_state, "e" * 64),
    ):
        rejected = make_harvester(
            tmp_path / f"rejected-{len(list(tmp_path.iterdir()))}.json",
            run_id="123456790",
            state=receipt_state,
        )
        with pytest.raises(
            HarvesterRunError,
            match="reviewed content lineage drifted|post-Sync transition receipt is invalid",
        ):
            rejected._resolve_scheduled_staging_alias_decision(
                fixture["canonical"],
                staging,
                fixture["decision"],
                allow_transition=True,
                incoming_content_sha256=incoming_hash,
            )
        rejected_manifest = FG2CohortManifest.load(
            rejected.cohort_manifest_path, allow_empty=True
        ).payload
        assert rejected_manifest["resolved_staging_aliases"] == []
