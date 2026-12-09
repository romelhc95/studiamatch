from __future__ import annotations

import json
import uuid

import pytest

from scripts.core import discovery_institutions as discovery
from shared import db_client as db_client_module
from shared.db_client import (
    DatabaseAPIError,
    DatabaseClient,
    DatabaseWriteOutcomeUnknown,
)


class FakeDiscoveryDB:
    def __init__(self, institutions=None, profiles=None):
        self.institutions = list(institutions or [])
        self.profiles = list(profiles or [])
        self.inserted = []
        self.read_calls = []
        self.read_columns = []
        self.fail_insert_table = None
        self.ambiguous_after_insert = False
        self.fail_reads = set()

    def select_all_service_raise(self, table, **kwargs):
        self.read_calls.append(("all", table))
        self.read_columns.append((table, kwargs.get("columns")))
        if ("all", table) in self.fail_reads:
            raise DatabaseAPIError("synthetic catalog read denial", table=table, status_code=403)
        assert table == "institutions"
        return [dict(row) for row in self.institutions]

    def select_all_pipeline_raise(self, table, **kwargs):
        self.read_calls.append(("all", table))
        self.read_columns.append((table, kwargs.get("columns")))
        if ("all", table) in self.fail_reads:
            raise DatabaseAPIError("synthetic catalog read denial", table=table, status_code=403)
        assert table == "institution_site_profiles"
        return [dict(row) for row in self.profiles]

    def select_service_raise(self, table, filters=None, columns="*", limit=None, **_kwargs):
        self.read_calls.append(("service", table, filters))
        rows = self.institutions if table == "institutions" else []
        if filters and filters.startswith("slug=eq."):
            slug = filters.removeprefix("slug=eq.")
            rows = [row for row in rows if row.get("slug") == slug]
        elif filters and filters.startswith("id=eq."):
            institution_id = filters.removeprefix("id=eq.")
            rows = [row for row in rows if row.get("id") == institution_id]
        elif filters and filters.startswith("website_url=ilike."):
            # Reproduce the old substring semantics for the old query path.
            needle = filters.removeprefix("website_url=ilike.").strip("*")
            rows = [row for row in rows if needle.lower() in str(row.get("website_url") or "").lower()]
        if limit is not None:
            rows = rows[:limit]
        if columns != "*":
            requested = columns.split(",")
            rows = [{key: value for key, value in row.items() if key in requested} for row in rows]
        return [dict(row) for row in rows]

    def select_pipeline_raise(self, table, filters=None, columns="*", limit=None, **_kwargs):
        self.read_calls.append(("pipeline", table, filters))
        assert table == "institution_site_profiles"
        rows = self.profiles
        if filters and filters.startswith("institution_id=eq."):
            institution_id = filters.removeprefix("institution_id=eq.")
            rows = [row for row in rows if row.get("institution_id") == institution_id]
        if limit is not None:
            rows = rows[:limit]
        if columns != "*":
            requested = columns.split(",")
            rows = [{key: value for key, value in row.items() if key in requested} for row in rows]
        return [dict(row) for row in rows]

    def insert_once_raise(self, table, data):
        if table == self.fail_insert_table:
            raise DatabaseAPIError(f"DB insert failed for {table}: HTTP 403", table=table, status_code=403)
        row = dict(data)
        self.inserted.append((table, row))
        if table == "institutions":
            if any(existing.get("slug") == row.get("slug") for existing in self.institutions):
                raise DatabaseAPIError("DB insert failed for institutions: HTTP 409", table=table, status_code=409)
            row.update({"id": str(uuid.uuid4()), "status": "Activa", "type": None, "last_harvest_at": None})
            self.institutions.append(row)
        elif table == "institution_site_profiles":
            if any(existing.get("institution_id") == row.get("institution_id") for existing in self.profiles):
                raise DatabaseAPIError("DB insert failed for institution_site_profiles: HTTP 409", table=table, status_code=409)
            self.profiles.append(row)
        else:
            raise AssertionError(f"unexpected insert table {table}")
        if self.ambiguous_after_insert:
            self.ambiguous_after_insert = False
            raise db_client_module.DatabaseWriteOutcomeUnknown(
                "DB write outcome unknown", table=table
            )
        return [dict(row)]


def source(name="Universidad del Pacífico", url="https://www.up.edu.pe/"):
    return {"name": name, "url": url}


def install_sources(monkeypatch, sources):
    monkeypatch.setattr(
        discovery,
        "load_sources",
        lambda _only_source_slug=None: discovery._validated_sources(list(sources)),
    )


def row(slug, url, *, institution_id=None, name="Existing institution"):
    return {
        "id": institution_id or str(uuid.uuid4()),
        "name": name,
        "slug": slug,
        "website_url": url,
        "status": "Activa",
        "type": "Univ",
        "last_harvest_at": None,
    }


def active_profile(institution_id):
    return {
        "institution_id": institution_id,
        "profile_status": "active",
        "site_type": "traditional_ssr",
        "discovery_mode": "sitemap_bfs",
        "discovery_enabled": True,
        "pipeline_enabled": True,
        "production_enabled": False,
        "seed_urls": [],
        "circuit_open": False,
        "circuit_opened_at": None,
    }


def test_catalog_reader_requests_only_fields_used_for_identity_and_gates(monkeypatch):
    fake_db = FakeDiscoveryDB()
    monkeypatch.setattr(discovery, "db", fake_db)

    discovery._read_catalog()

    assert fake_db.read_columns == [
        ("institutions", "id,name,slug,website_url,status,type"),
        (
            "institution_site_profiles",
            "institution_id,profile_status,site_type,discovery_mode,seed_urls,"
            "discovery_enabled,pipeline_enabled,production_enabled",
        ),
    ]


def test_unknown_source_slug_fails_before_any_database_read(monkeypatch):
    fake_db = FakeDiscoveryDB()
    monkeypatch.setattr(discovery, "db", fake_db)

    with pytest.raises(RuntimeError, match="source_slug not found in config/institution_sources.json"):
        discovery.run_discovery("fg1-source-not-in-versioned-config")

    assert fake_db.read_calls == []
    assert fake_db.inserted == []


def test_hostname_in_path_or_query_does_not_suppress_a_new_institution(monkeypatch, capsys):
    misleading = row(
        "unrelated-institution",
        "https://different.example.edu.pe/catalog/www.up.edu.pe?ref=www.up.edu.pe",
    )
    fake_db = FakeDiscoveryDB(institutions=[misleading])
    install_sources(monkeypatch, [source()])
    monkeypatch.setattr(discovery, "db", fake_db)

    assert discovery.run_discovery() == 0

    inserted = [data for table, data in fake_db.inserted if table == "institutions"]
    assert len(inserted) == 1
    assert inserted[0]["website_url"] == "https://www.up.edu.pe/"
    assert "pending_review" in capsys.readouterr().out


def test_www_alias_matches_host_but_does_not_rewrite_existing_rows(monkeypatch):
    existing = row("universidad-del-pacifico", "https://UP.EDU.PE:8443/programas/#catalog")
    profile = active_profile(existing["id"])
    fake_db = FakeDiscoveryDB(institutions=[existing], profiles=[profile])
    install_sources(monkeypatch, [source()])
    monkeypatch.setattr(discovery, "db", fake_db)
    before = (dict(existing), dict(profile))

    assert discovery.run_discovery() == 0

    assert fake_db.inserted == []
    assert (existing, profile) == before


def test_same_host_with_different_slug_fails_without_silent_merge(monkeypatch):
    existing = row("legacy-institution-slug", "https://www.up.edu.pe/")
    profile = active_profile(existing["id"])
    fake_db = FakeDiscoveryDB(institutions=[existing], profiles=[profile])
    install_sources(monkeypatch, [source()])
    monkeypatch.setattr(discovery, "db", fake_db)

    assert discovery.run_discovery() == 1
    assert fake_db.inserted == []
    assert existing["slug"] == "legacy-institution-slug"


def test_subdomain_is_not_implicitly_merged_with_root_domain(monkeypatch):
    existing = row("pacifico-catalog", "https://catalog.up.edu.pe/")
    fake_db = FakeDiscoveryDB(institutions=[existing])
    install_sources(monkeypatch, [source()])
    monkeypatch.setattr(discovery, "db", fake_db)

    assert discovery.run_discovery() == 0

    new_rows = [data for table, data in fake_db.inserted if table == "institutions"]
    assert len(new_rows) == 1
    assert new_rows[0]["slug"] == "universidad-del-pacifico"


def test_pacifico_new_slug_uses_the_shared_normalizer_and_creates_closed_profile(monkeypatch):
    fake_db = FakeDiscoveryDB()
    install_sources(monkeypatch, [source()])
    monkeypatch.setattr(discovery, "db", fake_db)

    assert discovery.run_discovery() == 0

    institution = fake_db.institutions[0]
    profile = fake_db.profiles[0]
    assert institution["slug"] == discovery.source_slug("Universidad del Pacífico")
    assert institution["slug"] == "universidad-del-pacifico"
    assert profile["institution_id"] == institution["id"]
    assert profile["profile_status"] == "pending_review"
    assert profile["site_type"] is None
    assert profile["discovery_mode"] is None
    assert profile["seed_urls"] == []
    assert profile["discovery_enabled"] is False
    assert profile["pipeline_enabled"] is False
    assert profile["production_enabled"] is False


def test_slug_collision_with_a_different_host_fails_without_rewriting(monkeypatch):
    existing = row("universidad-del-pacifico", "https://another-university.example/")
    fake_db = FakeDiscoveryDB(institutions=[existing])
    install_sources(monkeypatch, [source()])
    monkeypatch.setattr(discovery, "db", fake_db)

    assert discovery.run_discovery() == 1

    assert fake_db.inserted == []
    assert existing["website_url"] == "https://another-university.example/"


def test_duplicate_catalog_ids_abort_before_insert(monkeypatch):
    shared_id = str(uuid.uuid4())
    fake_db = FakeDiscoveryDB(
        institutions=[
            row("first-existing", "https://first.example/", institution_id=shared_id),
            row("second-existing", "https://second.example/", institution_id=shared_id),
        ]
    )
    install_sources(monkeypatch, [source()])
    monkeypatch.setattr(discovery, "db", fake_db)

    assert discovery.run_discovery() == 1
    assert fake_db.inserted == []


def test_duplicate_hostname_candidates_abort_before_insert(monkeypatch):
    fake_db = FakeDiscoveryDB(
        institutions=[
            row("up-old", "https://up.edu.pe/old"),
            row("up-second", "https://www.up.edu.pe/new"),
        ]
    )
    install_sources(monkeypatch, [source()])
    monkeypatch.setattr(discovery, "db", fake_db)

    assert discovery.run_discovery() == 1
    assert fake_db.inserted == []


def test_existing_profile_is_preserved_and_missing_profile_is_explicitly_pending(monkeypatch, capsys):
    profiled = row("universidad-del-pacifico", "https://www.up.edu.pe/")
    profile = active_profile(profiled["id"])
    fake_db = FakeDiscoveryDB(institutions=[profiled], profiles=[profile])
    install_sources(monkeypatch, [source()])
    monkeypatch.setattr(discovery, "db", fake_db)

    assert discovery.run_discovery() == 0
    assert fake_db.inserted == []
    assert profile == active_profile(profiled["id"])

    profileless = row("universidad-del-pacifico", "https://www.up.edu.pe/")
    fake_db = FakeDiscoveryDB(institutions=[profileless])
    monkeypatch.setattr(discovery, "db", fake_db)
    assert discovery.run_discovery() == 0
    assert fake_db.profiles[0]["profile_status"] == "pending_review"
    assert "pending_review" in capsys.readouterr().out


def test_pending_new_institution_is_not_selected_by_real_fg2_selector(monkeypatch):
    active = row("eligible-source", "https://eligible.example/")
    pending = row("universidad-del-pacifico", "https://www.up.edu.pe/")
    pending_profile = {
        "institution_id": pending["id"],
        "profile_status": "pending_review",
        "site_type": None,
        "discovery_mode": None,
        "discovery_enabled": False,
        "pipeline_enabled": False,
        "production_enabled": False,
        "seed_urls": [],
        "circuit_open": False,
        "circuit_opened_at": None,
    }
    fake_db = FakeDiscoveryDB(
        institutions=[active, pending],
        profiles=[active_profile(active["id"]), pending_profile],
    )
    from scripts.core import master_orchestrator

    monkeypatch.setattr(master_orchestrator, "_get_db", lambda: fake_db)
    selected = master_orchestrator.get_institutions(limit=10)

    assert [item["id"] for item in selected] == [active["id"]]


def test_ambiguous_commit_is_reconciled_by_slug_without_a_second_insert(monkeypatch):
    fake_db = FakeDiscoveryDB()
    fake_db.ambiguous_after_insert = True
    install_sources(monkeypatch, [source()])
    monkeypatch.setattr(discovery, "db", fake_db)

    assert discovery.run_discovery() == 0

    assert len([1 for table, _ in fake_db.inserted if table == "institutions"]) == 1
    assert len(fake_db.institutions) == 1
    assert len(fake_db.profiles) == 1


def test_database_profile_insert_denial_counts_confirmed_institution_and_reports_error(monkeypatch, capsys):
    fake_db = FakeDiscoveryDB()
    fake_db.fail_insert_table = "institution_site_profiles"
    install_sources(monkeypatch, [source()])
    monkeypatch.setattr(discovery, "db", fake_db)

    assert discovery.run_discovery() == 1

    assert len(fake_db.institutions) == 1
    assert fake_db.profiles == []
    assert fake_db.institutions[0]["slug"] == "universidad-del-pacifico"
    output = capsys.readouterr().out
    assert "partial=confirmed_institution_profile_unconfirmed" in output
    assert "SUMMARY: new_institutions=1 pending_profiles=0 skipped=0 errors=1" in output


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("https://WWW.UP.EDU.PE.:8443/path?x=1#part", "up.edu.pe"),
        ("https://up.edu.pe/", "up.edu.pe"),
        ("https://catalog.up.edu.pe/", "catalog.up.edu.pe"),
        ("https://xn--caf-dma.example/", "xn--caf-dma.example"),
        ("https://café.example/", "xn--caf-dma.example"),
        ("https://user:pass@up.edu.pe/", None),
        ("javascript://up.edu.pe/", None),
    ],
)
def test_hostname_normalization_policy(value, expected):
    assert discovery._canonical_hostname(value) == expected


def test_config_rejects_duplicate_canonical_hosts_before_any_database_read(tmp_path, monkeypatch):
    config = tmp_path / "sources.json"
    config.write_text(
        json.dumps([
            {"name": "University Root", "url": "https://up.edu.pe/"},
            {"name": "University WWW", "url": "https://www.up.edu.pe/catalog"},
        ]),
        encoding="utf-8",
    )
    fake_db = FakeDiscoveryDB()
    monkeypatch.setattr(discovery, "db", fake_db)

    with pytest.raises(RuntimeError, match="duplicate canonical host"):
        discovery.load_sources(config_path=config)
    assert fake_db.read_calls == []


def test_config_rejects_empty_slug_userinfo_and_duplicate_slug_before_database_read(tmp_path, monkeypatch):
    fake_db = FakeDiscoveryDB()
    monkeypatch.setattr(discovery, "db", fake_db)
    bad_configs = [
        [{"name": "!!!", "url": "https://university.example/"}],
        [{"name": "Safe Name", "url": "https://user:pass@university.example/"}],
        [
            {"name": "University X", "url": "https://x.example/"},
            {"name": "University X!", "url": "https://y.example/"},
        ],
    ]
    for index, value in enumerate(bad_configs):
        config = tmp_path / f"bad-{index}.json"
        config.write_text(json.dumps(value), encoding="utf-8")
        with pytest.raises(RuntimeError):
            discovery.load_sources(config_path=config)
    assert fake_db.read_calls == []


@pytest.mark.parametrize(
    "content",
    [
        None,
        "{not-json",
        "[]",
        "{}",
        '["not-an-object"]',
        '[{"name":"Missing URL"}]',
        '[{"name":"Bad URL","url":"ftp://catalog.example/"}]',
        '[{"name":"Bad Port","url":"https://catalog.example:99999/"}]',
        '[{"name":42,"url":"https://catalog.example/"}]',
        '[{"name":"Bad IPv6","url":"https://[invalid/"}]',
    ],
)
def test_config_invalid_states_fail_before_any_database_read(tmp_path, monkeypatch, content):
    config = tmp_path / "sources.json"
    if content is not None:
        config.write_text(content, encoding="utf-8")
    fake_db = FakeDiscoveryDB()
    monkeypatch.setattr(discovery, "db", fake_db)
    with pytest.raises(RuntimeError):
        discovery.load_sources(config_path=config)
    assert fake_db.read_calls == []


def test_no_insert_canary_rejects_missing_rows_without_writes(monkeypatch):
    fake_db = FakeDiscoveryDB()
    install_sources(monkeypatch, [source()])
    monkeypatch.setattr(discovery, "db", fake_db)
    assert discovery.run_discovery(allow_insert=False) == 1
    assert fake_db.inserted == []


def test_catalog_read_failure_aborts_before_any_insert(monkeypatch):
    fake_db = FakeDiscoveryDB()
    fake_db.fail_reads.add(("all", "institution_site_profiles"))
    install_sources(monkeypatch, [source()])
    monkeypatch.setattr(discovery, "db", fake_db)
    assert discovery.run_discovery() == 1
    assert fake_db.inserted == []


def test_second_pass_is_noop_and_preserves_created_rows(monkeypatch):
    fake_db = FakeDiscoveryDB()
    install_sources(monkeypatch, [source()])
    monkeypatch.setattr(discovery, "db", fake_db)
    assert discovery.run_discovery() == 0
    before_institutions = [dict(item) for item in fake_db.institutions]
    before_profiles = [dict(item) for item in fake_db.profiles]
    first_insert_count = len(fake_db.inserted)
    assert discovery.run_discovery() == 0
    assert fake_db.institutions == before_institutions
    assert fake_db.profiles == before_profiles
    assert len(fake_db.inserted) == first_insert_count


def test_profile_conflict_reconciliation_does_not_overcount_concurrent_write(monkeypatch, capsys):
    institution = row("universidad-del-pacifico", "https://www.up.edu.pe/")

    class ProfileConflictDB(FakeDiscoveryDB):
        def insert_once_raise(self, table, data):
            if table == "institution_site_profiles":
                self.profiles.append(dict(data))
                raise DatabaseAPIError(
                    "synthetic concurrent unique conflict",
                    table=table,
                    status_code=409,
                )
            return super().insert_once_raise(table, data)

    fake_db = ProfileConflictDB(institutions=[institution])
    install_sources(monkeypatch, [source()])
    monkeypatch.setattr(discovery, "db", fake_db)

    assert discovery.run_discovery() == 0
    assert "SUMMARY: new_institutions=0 pending_profiles=0 skipped=1 errors=0" in capsys.readouterr().out


class FakeHTTPResponse:
    def __init__(self, status_code, payload, content_range=None):
        self.status_code = status_code
        self._payload = payload
        self.headers = {"Content-Range": content_range} if content_range else {}
        self.content = json.dumps(payload).encode()
        self.text = ""

    def json(self):
        return self._payload


def _bare_client():
    client = DatabaseClient.__new__(DatabaseClient)
    client.supabase_url = "http://postgrest.test"
    client._get_headers = lambda use_service_role=None: {}
    return client


def test_service_catalog_reader_paginates_by_proven_range(monkeypatch):
    client = _bare_client()
    responses = [
        FakeHTTPResponse(206, [{"id": "1"}, {"id": "2"}], "0-1/3"),
        FakeHTTPResponse(200, [{"id": "3"}], "2-2/3"),
    ]
    calls = []

    def fake_get(url, **kwargs):
        calls.append((url, kwargs))
        return responses.pop(0)

    monkeypatch.setattr(db_client_module.requests, "get", fake_get)
    assert client.select_all_service_raise("institutions", batch_size=2) == [
        {"id": "1"}, {"id": "2"}, {"id": "3"}
    ]
    assert len(calls) == 2
    assert calls[0][1]["headers"]["Range"] == "0-1"
    assert calls[1][1]["headers"]["Range"] == "2-3"


def test_service_catalog_reader_rejects_truncated_page(monkeypatch):
    client = _bare_client()
    responses = [
        FakeHTTPResponse(206, [{"id": "1"}], "0-0/3"),
        FakeHTTPResponse(206, [], "1-1/3"),
    ]
    monkeypatch.setattr(db_client_module.requests, "get", lambda *_args, **_kwargs: responses.pop(0))
    with pytest.raises(DatabaseAPIError, match="incomplete page"):
        client.select_all_service_raise("institutions", batch_size=2)


def test_service_catalog_reader_rejects_total_drift_during_pagination(monkeypatch):
    client = _bare_client()
    responses = [
        FakeHTTPResponse(206, [{"id": "1"}], "0-0/2"),
        FakeHTTPResponse(206, [{"id": "2"}], "1-1/3"),
    ]
    monkeypatch.setattr(db_client_module.requests, "get", lambda *_args, **_kwargs: responses.pop(0))
    with pytest.raises(DatabaseAPIError, match="total changed"):
        client.select_all_service_raise("institutions", batch_size=1)


def test_service_catalog_reader_rejects_missing_content_range(monkeypatch):
    client = _bare_client()
    monkeypatch.setattr(
        db_client_module.requests,
        "get",
        lambda *_args, **_kwargs: FakeHTTPResponse(200, [{"id": "1"}]),
    )
    with pytest.raises(DatabaseAPIError, match="missing or invalid Content-Range"):
        client.select_all_service_raise("institutions", batch_size=1)


def test_pipeline_catalog_reader_rejects_non_pipeline_table():
    with pytest.raises(ValueError, match="non-pipeline table"):
        _bare_client().select_all_pipeline_raise("institutions")


def test_single_insert_transport_timeout_is_unknown_and_never_retried(monkeypatch):
    client = _bare_client()
    client._get_headers = lambda use_service_role=None: {}
    post_calls = []

    def timeout_post(*_args, **_kwargs):
        post_calls.append(1)
        raise db_client_module.requests.Timeout("synthetic timeout")

    monkeypatch.setattr(db_client_module.requests, "post", timeout_post)
    monkeypatch.setattr(
        db_client_module,
        "_request_with_retry",
        lambda *_args, **_kwargs: pytest.fail("single-attempt insert used retry helper"),
    )
    with pytest.raises(DatabaseWriteOutcomeUnknown, match="no retry was made"):
        client.insert_once_raise("institutions", {"name": "Test"})
    assert post_calls == [1]


def test_single_insert_known_denial_is_not_ambiguous(monkeypatch):
    client = _bare_client()
    client._get_headers = lambda use_service_role=None: {}
    monkeypatch.setattr(
        db_client_module.requests,
        "post",
        lambda *_args, **_kwargs: FakeHTTPResponse(403, {"message": "denied"}),
    )
    with pytest.raises(DatabaseAPIError, match="HTTP 403") as error:
        client.insert_once_raise("institutions", {"name": "Test"})
    assert error.value.status_code == 403


@pytest.mark.parametrize(
    "response",
    [
        FakeHTTPResponse(201, []),
        FakeHTTPResponse(202, [{"id": "maybe"}]),
        FakeHTTPResponse(204, []),
    ],
)
def test_single_insert_rejects_unprovable_representation_without_retry(monkeypatch, response):
    client = _bare_client()
    post_calls = []
    monkeypatch.setattr(
        db_client_module.requests,
        "post",
        lambda *_args, **_kwargs: post_calls.append(1) or response,
    )
    with pytest.raises(DatabaseWriteOutcomeUnknown):
        client.insert_once_raise("institutions", {"name": "Test"})
    assert post_calls == [1]


def test_single_insert_rejects_unreadable_success_representation(monkeypatch):
    class BadJSONResponse(FakeHTTPResponse):
        def json(self):
            raise ValueError("synthetic malformed JSON")

    client = _bare_client()
    monkeypatch.setattr(
        db_client_module.requests,
        "post",
        lambda *_args, **_kwargs: BadJSONResponse(201, []),
    )
    with pytest.raises(DatabaseWriteOutcomeUnknown, match="response unreadable"):
        client.insert_once_raise("institutions", {"name": "Test"})
