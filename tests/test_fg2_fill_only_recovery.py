from __future__ import annotations

import copy
import hashlib

import pytest

from scripts.core.fg2_fill_only_recovery import (
    FillOnlyRecoveryError,
    _course_preserved_snapshot,
    _editorial_preserved_snapshot,
    _enriched_preserved_snapshot,
    _manifest_output_target,
    _validate_runtime_snapshot,
    apply_fill_only_manifest,
    build_fill_only_manifest_entry,
    build_fill_only_values,
    build_wp_rem_03_plan,
    canonical_fill_only_manifest_bytes,
    preflight_fill_only_manifest,
    validate_fill_only_manifest,
    verify_fill_only_manifest,
)
from scripts.core.fg2_payload_contract import staging_payload_invalid_reason
from scripts.core.fg2_bounded_run import course_identity_url, url_sha256
from scripts.shared.utils import ProviderOrchestrator


COURSE_ID = "10000000-0000-0000-0000-000000000001"
INST_ID = "20000000-0000-0000-0000-000000000001"
STAGING_ID = "30000000-0000-0000-0000-000000000001"
CLEANSED_ID = "40000000-0000-0000-0000-000000000001"
ENRICHED_ID = "50000000-0000-0000-0000-000000000001"
URL = "https://fixture.example/curso/analitica/"
IDENTITY = course_identity_url(URL)
CONTENT = "<html><body>curso fixture</body></html>"
CONTENT_SHA = hashlib.sha256(CONTENT.encode()).hexdigest()


def manifest_for(fields=("objectives",)):
    fields = list(fields)
    course = {
        "id": COURSE_ID, "institution_id": INST_ID, "url": URL,
        "name": "Curso fixture", "slug": "curso-fixture", "category": "Analítica",
        "is_active": True, "is_verified": True, "last_404_at": None,
        "duration": None, "mode": None, "syllabus": None, "objectives": None,
    }
    enriched = {
        "id": ENRICHED_ID, "cleansed_id": CLEANSED_ID, "institution_id": INST_ID,
        "url": URL, "status": "synced", "provider_used": "OpenAI", "is_mock_data": False,
        "duration_text": None, "modality": None, "curriculum_summary": None, "metadata": {},
    }
    editorial = {"editorial_status": "pending_review", "manual_overrides": {}, "version": 3}
    return {
        "schema_version": 1,
        "selection_mode": "exact_ids",
        "source_sha": "d08fd66c157afa7693cb69bf2835eb1123849812",
        "manifest_id": "FG2-FILL-PILOT-20261128",
        "limits": {
            "max_entries": 10,
            "max_enrichment_requests": 1,
            "max_provider_attempts": 2,
            "max_http_requests": 0,
        },
        "entries": [
            {
                "request_id": "FG2-REQUEST-000001",
                "course_id": COURSE_ID,
                "institution_id": INST_ID,
                "staging_id": STAGING_ID,
                "cleansed_id": CLEANSED_ID,
                "enriched_id": ENRICHED_ID,
                "identity_url": IDENTITY,
                "identity_url_sha256": url_sha256(IDENTITY),
                "source_content_sha256": CONTENT_SHA,
                "url_snapshots": {
                    "staging": URL,
                    "cleansed": URL,
                    "enriched": URL,
                    "course": URL,
                },
                "url_aliases": [URL],
                "allowed_fields": fields,
                "course_target_snapshot": {field: None for field in fields},
                "enriched_target_snapshot": {field: None for field in fields},
                "manual_overrides_snapshot": {},
                "field_ownership": {field: "hybrid_manual_preferred" for field in fields},
                "modality_provenance_snapshot": None,
                "editorial_state_version": 3,
                "course_preserved_snapshot": _course_preserved_snapshot(course, fields),
                "enriched_preserved_snapshot": _enriched_preserved_snapshot(enriched, fields),
                "editorial_preserved_snapshot": _editorial_preserved_snapshot(editorial),
            }
        ],
    }


def test_manifest_binds_exact_ids_hash_aliases_and_missing_targets():
    payload = validate_fill_only_manifest(manifest_for())
    assert payload["selection_mode"] == "exact_ids"
    assert payload["entries"][0]["allowed_fields"] == ["objectives"]


@pytest.mark.parametrize("bad_limit", [False, "0", 1, None])
def test_manifest_requires_integer_zero_http_budget(bad_limit):
    payload = manifest_for()
    payload["limits"]["max_http_requests"] = bad_limit
    with pytest.raises(FillOnlyRecoveryError, match="limits"):
        validate_fill_only_manifest(payload)


def test_manifest_builder_path_is_exact_new_and_not_symlinked(tmp_path):
    relative = ".context/operaciones/fg2_fill_only/manifests/FG2-FILL-PILOT-20261128.json"
    target = _manifest_output_target(relative, root=tmp_path)
    assert target.parent == tmp_path / ".context/operaciones/fg2_fill_only/manifests"
    target.write_text("prior bytes", encoding="utf-8")
    with pytest.raises(FillOnlyRecoveryError, match="already exists"):
        _manifest_output_target(relative, root=tmp_path)
    with pytest.raises(FillOnlyRecoveryError, match="exact fill-only"):
        _manifest_output_target("/tmp/manifest.json", root=tmp_path)
    with pytest.raises(FillOnlyRecoveryError, match="exact fill-only"):
        _manifest_output_target(".context/operaciones/FG2-FILL-PILOT.json", root=tmp_path)


def test_manifest_builder_rejects_symlinked_output_directory(tmp_path):
    operations = tmp_path / ".context/operaciones"
    operations.mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    (operations / "fg2_fill_only").symlink_to(outside, target_is_directory=True)
    with pytest.raises(FillOnlyRecoveryError, match="symlink"):
        _manifest_output_target(
            ".context/operaciones/fg2_fill_only/manifests/FG2-FILL-PILOT-20261128.json",
            root=tmp_path,
        )


def test_manifest_aliases_must_exactly_cover_the_four_lineage_urls():
    payload = manifest_for()
    entry = payload["entries"][0]
    staging_alias = URL + "objetivos"
    entry["url_snapshots"]["staging"] = staging_alias
    entry["url_aliases"] = [URL, staging_alias]
    validate_fill_only_manifest(payload)

    entry["url_aliases"] = [URL]
    with pytest.raises(FillOnlyRecoveryError, match="alias"):
        validate_fill_only_manifest(payload)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda p: p["entries"][0].update(course_id="not-a-uuid"),
        lambda p: p["entries"][0].update(source_content_sha256="not-a-sha"),
        lambda p: p["entries"][0].update(url_aliases=["https://foreign.example/course"]),
        lambda p: p["entries"][0].update(allowed_fields=["price_pen"]),
        lambda p: p["entries"][0].update(course_target_snapshot={"objectives": "already present"}),
        lambda p: p["entries"][0].update(manual_overrides_snapshot={"objectives": ""}),
        lambda p: p["entries"][0].update(field_ownership={"objectives": "manual_owned"}),
        lambda p: p["entries"][0].update(editorial_state_version=True),
        lambda p: p.update(limits={"max_entries": 100, "max_enrichment_requests": 1, "max_http_requests": 1}),
    ],
)
def test_manifest_rejects_scope_or_precondition_drift(mutate):
    payload = manifest_for()
    mutate(payload)
    with pytest.raises(FillOnlyRecoveryError):
        validate_fill_only_manifest(payload)


def test_manifest_rejects_candidate_sha_drift_and_duplicate_ids():
    with pytest.raises(FillOnlyRecoveryError, match="candidate"):
        validate_fill_only_manifest(manifest_for(), expected_source_sha="1" * 40)
    payload = manifest_for()
    payload["entries"].append(copy.deepcopy(payload["entries"][0]))
    payload["limits"]["max_enrichment_requests"] = 2
    with pytest.raises(FillOnlyRecoveryError, match="duplicates"):
        validate_fill_only_manifest(payload)


def test_manifest_accepts_only_unrelated_overrides_and_snapshots_them_exactly():
    payload = manifest_for()
    entry = payload["entries"][0]
    entry["manual_overrides_snapshot"] = {"price_pen": 3500}
    entry["editorial_preserved_snapshot"]["manual_overrides"] = {"price_pen": 3500}
    validate_fill_only_manifest(payload)
    entry["manual_overrides_snapshot"]["objectives"] = "Editorial"
    entry["editorial_preserved_snapshot"]["manual_overrides"] = dict(entry["manual_overrides_snapshot"])
    with pytest.raises(FillOnlyRecoveryError, match="override"):
        validate_fill_only_manifest(payload)


def test_manifest_builder_uses_exact_rows_and_preserves_full_non_target_snapshots():
    entry = build_fill_only_manifest_entry(
        runtime_rows({}),
        request_id="FG2-REQUEST-BUILD-0001",
        allowed_fields=["objectives", "duration"],
        field_ownership={"duration": "hybrid_manual_preferred", "objectives": "hybrid_manual_preferred"},
    )
    assert entry["allowed_fields"] == ["duration", "objectives"]
    assert entry["course_target_snapshot"] == {"duration": None, "objectives": None}
    assert entry["editorial_preserved_snapshot"] == {
        "editorial_status": "pending_review", "manual_overrides": {}
    }
    payload = manifest_for(("duration", "objectives"))
    assert canonical_fill_only_manifest_bytes(payload).endswith(b"}")


def runtime_rows(entry, *, objective=None, version=3, content_hash=CONTENT_SHA):
    staging = {
        "id": STAGING_ID, "institution_id": INST_ID, "url": URL,
        "status": "processed", "raw_name": "Curso fixture", "raw_html": CONTENT,
        "content_hash": content_hash,
    }
    cleansed = {
        "id": CLEANSED_ID, "staging_id": STAGING_ID, "institution_id": INST_ID,
        "url": URL, "status": "enriched",
    }
    enriched = {
        "id": ENRICHED_ID, "cleansed_id": CLEANSED_ID, "institution_id": INST_ID,
        "url": URL, "status": "synced", "provider_used": "OpenAI", "is_mock_data": False,
        "duration_text": None, "modality": None, "curriculum_summary": None, "metadata": {},
    }
    course = {
        "id": COURSE_ID, "institution_id": INST_ID, "url": URL,
        "name": "Curso fixture", "slug": "curso-fixture", "category": "Analítica",
        "is_active": True, "is_verified": True, "last_404_at": None,
        "duration": None, "mode": None, "syllabus": None, "objectives": objective,
    }
    editorial = {
        "editorial_status": "pending_review", "quality_status": "pending",
        "manual_overrides": {}, "missing_fields": ["mode", "duration"],
        "field_sources": {}, "field_timestamps": {}, "version": version,
    }
    return {"staging": staging, "cleansed": cleansed, "enriched": enriched,
            "course": course, "editorial": editorial}


class FakeSnapshotDb:
    def __init__(self, rows, rpc_responses=None):
        self.rows = rows
        self.rpc_responses = rpc_responses or {}
        self.rpc_calls = []
        self.select_calls = []

    def select_pipeline_raise(self, table, **_kwargs):
        self.select_calls.append(("pipeline", table))
        name = {"staging_raw": "staging", "cleansed_programs": "cleansed", "enriched_programs": "enriched"}[table]
        return [self.rows[name]]

    def select_service_raise(self, table, **_kwargs):
        self.select_calls.append(("service", table))
        if table == "courses":
            return [self.rows["course"]]
        if table == "course_editorial_state":
            return [self.rows["editorial"]]
        if table == "fg2_fill_only_recovery_requests":
            raise AssertionError("ledger must not be read through direct table access")
        return []

    def rpc_raise(self, function_name, params=None):
        self.rpc_calls.append((function_name, params or {}))
        response = self.rpc_responses.get(function_name)
        if callable(response):
            return response(params or {})
        if response is None:
            raise AssertionError(f"unexpected RPC: {function_name}")
        return response


def test_preflight_is_read_only_and_does_not_touch_provider_or_ledger_rpc():
    payload = manifest_for()
    db = FakeSnapshotDb(runtime_rows(payload["entries"][0]))
    result = preflight_fill_only_manifest(db, payload, manifest_sha256="a" * 64)
    assert result["read_only"] is True
    assert result["entries"][0]["result"] == "ready"
    assert result["entries"][0]["enrichment_required"] is True
    assert db.rpc_calls == []
    assert not any(table == "fg2_fill_only_recovery_requests" for _scope, table in db.select_calls)


def test_verify_confirms_exact_ledger_source_quality_and_preservation_without_writes():
    payload = manifest_for(("objectives",))
    entry = payload["entries"][0]
    rows = runtime_rows(entry, objective="Objetivo aplicado", version=4)
    rows["enriched"]["metadata"] = {"objectives": "Objetivo aplicado"}
    rows["editorial"]["field_sources"] = {"objectives": "pipeline"}
    rows["editorial"]["field_timestamps"] = {"objectives": "2026-11-28T00:00:00Z"}
    digest = "a" * 64
    ledger = {
        "status": "applied", "request_id": entry["request_id"],
        "manifest_sha256": digest, "candidate_sha": payload["source_sha"],
        "course_id": entry["course_id"], "institution_id": entry["institution_id"],
        "staging_id": entry["staging_id"], "cleansed_id": entry["cleansed_id"],
        "enriched_id": entry["enriched_id"], "applied_fields": ["objectives"],
        "provider_used": "OpenAI", "result_sha256": "b" * 64,
    }
    db = FakeSnapshotDb(rows, {"fg2_read_fill_only_recovery": ledger})
    result = verify_fill_only_manifest(db, payload, manifest_sha256=digest)
    assert result["read_only"] is True
    assert result["outcomes"][0]["status"] == "applied"
    assert result["outcomes"][0]["h2_quality_v2"] == "PASS"
    assert [call[0] for call in db.rpc_calls] == ["fg2_read_fill_only_recovery"]
    assert not any(table == "fg2_fill_only_recovery_requests" for _scope, table in db.select_calls)


def test_apply_reuses_persisted_value_via_service_rpc_and_never_calls_worker():
    payload = manifest_for(("objectives",))
    entry = payload["entries"][0]
    entry["enriched_target_snapshot"]["objectives"] = "Objetivo persistido"
    rows = runtime_rows(entry)
    rows["enriched"]["metadata"] = {"objectives": "Objetivo persistido"}
    db = FakeSnapshotDb(rows, {
        "fg2_read_fill_only_recovery": {"status": "missing", "request_id": entry["request_id"]},
        "fg2_claim_fill_only_recovery": {"status": "claimed", "request_id": entry["request_id"]},
        "fg2_apply_fill_only_recovery": {"status": "applied", "logical_write_rows": 1},
    })

    class NoProviderWorker:
        def enrich_record(self, *_args, **_kwargs):
            raise AssertionError("persisted source value should avoid provider use")

    result = apply_fill_only_manifest(db, NoProviderWorker(), payload, manifest_sha256="a" * 64)
    assert result[0]["result"] == "applied"
    assert result[0]["enrichment_requests"] == 0
    assert result[0]["provider_attempts"] == 0
    assert [call[0] for call in db.rpc_calls] == [
        "fg2_read_fill_only_recovery", "fg2_claim_fill_only_recovery", "fg2_apply_fill_only_recovery"
    ]


def test_apply_checks_all_provider_request_caps_before_first_claim():
    payload = manifest_for(("objectives",))
    payload["limits"]["max_enrichment_requests"] = 0
    payload["limits"]["max_provider_attempts"] = 0
    db = FakeSnapshotDb(runtime_rows(payload["entries"][0]))

    with pytest.raises(FillOnlyRecoveryError, match="request cap"):
        apply_fill_only_manifest(db, object(), payload, manifest_sha256="a" * 64)
    assert db.rpc_calls == []


def test_completed_second_run_returns_noop_without_claim_provider_or_write():
    payload = manifest_for(("objectives",))
    entry = payload["entries"][0]
    rows = runtime_rows(entry, objective="Human or prior pipeline objective", version=4)
    rows["editorial"]["quality_status"] = "complete"
    db = FakeSnapshotDb(rows)

    class NoProviderWorker:
        def enrich_record(self, *_args, **_kwargs):
            raise AssertionError("complete target must not invoke enrichment")

    result = apply_fill_only_manifest(db, NoProviderWorker(), payload, manifest_sha256="a" * 64)
    assert result == [{
        "request_id": entry["request_id"], "result": "no_op_complete",
        "missing_fields": [], "enrichment_required": False,
        "enrichment_requests": 0, "provider_attempts": 0, "writes": 0,
    }]
    assert db.rpc_calls == []


def test_apply_rechecks_exact_rows_after_claim_and_finalizes_a_concurrent_fill_without_provider():
    payload = manifest_for(("objectives",))
    entry = payload["entries"][0]
    db = FakeSnapshotDb(runtime_rows(entry), {
        "fg2_read_fill_only_recovery": {"status": "missing", "request_id": entry["request_id"]},
        "fg2_claim_fill_only_recovery": lambda _params: (
            db.rows["course"].update(objectives="Concurrent synthetic fill")
            or {"status": "claimed", "request_id": entry["request_id"]}
        ),
        "fg2_apply_fill_only_recovery": {
            "status": "no_op", "logical_write_rows": 0, "ledger_write_rows": 1,
        },
    })

    class NoProviderWorker:
        def enrich_record(self, *_args, **_kwargs):
            raise AssertionError("concurrent completion must not spend a provider attempt")

    result = apply_fill_only_manifest(db, NoProviderWorker(), payload, manifest_sha256="a" * 64)
    assert result[0]["result"] == "no_op"
    assert result[0]["provider_attempts"] == 0
    apply_params = next(params for name, params in db.rpc_calls if name == "fg2_apply_fill_only_recovery")
    assert apply_params["p_course_fields"] == {}
    assert apply_params["p_enriched_fields"] == {}


def test_provider_orchestrator_enforces_fill_only_attempt_cap_without_eager_fallback():
    calls = []

    class Provider:
        def __init__(self, name, response):
            self.name = name
            self.response = response
            self.is_degraded = False

        def call_fn(self, _prompt):
            calls.append(self.name)
            return self.response

        def record_success(self):
            return None

        def record_fail(self):
            return None

    provider = Provider("first", '{"value":"ok"}')
    fallback = Provider("second", '{"value":"fallback"}')
    attempts = []
    orchestrator = ProviderOrchestrator([provider, fallback])
    result, used = orchestrator.call_with_fallback(
        "synthetic prompt", lambda value: value, max_attempts=1,
        on_attempt=attempts.append,
    )

    assert result == {"value": "ok"}
    assert used == "first"
    assert calls == ["first"]
    assert attempts == ["first"]


def test_runtime_preflight_rejects_content_hash_and_id_drift():
    entry = manifest_for()["entries"][0]
    rows = runtime_rows(entry, content_hash="0" * 64)
    with pytest.raises(FillOnlyRecoveryError, match="hash"):
        _validate_runtime_snapshot(entry, rows)
    rows = runtime_rows(entry)
    rows["enriched"]["id"] = "50000000-0000-0000-0000-000000000009"
    with pytest.raises(FillOnlyRecoveryError, match="identity drift"):
        _validate_runtime_snapshot(entry, rows)


def test_second_run_after_fill_is_noop_even_when_plan_snapshot_is_stale():
    entry = manifest_for()["entries"][0]
    rows = runtime_rows(entry, objective="Aplicar estadística", version=4)
    rows["editorial"]["quality_status"] = "complete"
    assert _validate_runtime_snapshot(entry, rows) == []


def test_apply_environment_binds_manual_main_run_auth_payload_and_pause(monkeypatch):
    from scripts.core.fg2_fill_only_recovery import _authorized_apply_environment

    payload = manifest_for()
    payload_sha = payload["source_sha"]
    manifest_digest = "a" * 64
    values = {
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_SHA": "f" * 40,
        "FG2_FILL_ONLY_EXECUTION_SHA": "f" * 40,
        "FG2_FILL_ONLY_APPLY_AUTHORIZED": "true",
        "FG2_FILL_ONLY_AUTHORIZATION_ID": "FG2-FILL-DML-PILOT-20261128",
        "FG2_FILL_ONLY_AUTHORIZED_MANIFEST_SHA256": manifest_digest,
        "FG2_FILL_ONLY_AUTHORIZED_PAYLOAD_SHA": payload_sha,
        "AUTOMATION_ENABLED": "false",
        "PRODUCTION_WRITERS_PAUSED": "false",
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    _authorized_apply_environment(payload, payload_sha, manifest_digest)

    for key, bad_value in (
        ("GITHUB_REF", "refs/heads/certificacion"),
        ("FG2_FILL_ONLY_EXECUTION_SHA", "e" * 40),
        ("FG2_FILL_ONLY_AUTHORIZED_MANIFEST_SHA256", "b" * 64),
        ("FG2_FILL_ONLY_AUTHORIZED_PAYLOAD_SHA", "c" * 40),
        ("AUTOMATION_ENABLED", "true"),
        ("PRODUCTION_WRITERS_PAUSED", "true"),
    ):
        monkeypatch.setenv(key, bad_value)
        with pytest.raises(FillOnlyRecoveryError):
            _authorized_apply_environment(payload, payload_sha, manifest_digest)
        monkeypatch.setenv(key, values[key])


@pytest.mark.parametrize("field,value,expected", [
    ("duration_text", "8 meses", "duration"),
    ("modality", "Remoto", "mode"),
    ("curriculum_summary", {"pilares": ["Fundamentos", "Proyecto"]}, "syllabus"),
    ("objectives", "Aplicar análisis estadístico", "objectives"),
])
def test_existing_enrichment_contract_maps_each_allowed_field(field, value, expected):
    allowed = (expected,)
    payload = manifest_for(allowed)
    entry = payload["entries"][0]
    save = {"is_mock_data": False, "provider_used": "OpenAI", "metadata": {}}
    save[field] = value
    if expected == "mode":
        save["metadata"] = {"field_provenance": {"modality": {
            "cleansed_id": CLEANSED_ID,
            "staging_id": STAGING_ID,
            "institution_id": INST_ID,
            "url_sha256": url_sha256(URL),
            "source": "provider",
            "value": "Remoto",
        }}}
    course_fields, enriched_fields, _ = build_fill_only_values(save, entry)
    assert list(course_fields) == [expected]
    assert course_fields[expected]
    assert enriched_fields


@pytest.mark.parametrize("field,value,expected", [
    ("duration", "9 meses", "9 meses"),
    ("mode", "Híbrido", "Hibrido"),
    ("syllabus", {"pilares": ["Fundamentos"]}, "- Fundamentos"),
    ("objectives", "Diseñar soluciones", "Diseñar soluciones"),
])
def test_existing_persisted_enrichment_is_reused_without_rewrite(field, value, expected):
    from scripts.core.fg2_fill_only_recovery import build_existing_fill_only_values

    payload = manifest_for((field,))
    entry = payload["entries"][0]
    row = runtime_rows(entry)["enriched"]
    if field == "duration":
        row["duration_text"] = value
    elif field == "mode":
        row["modality"] = value
        row["metadata"] = {"field_provenance": {"modality": {
            "cleansed_id": CLEANSED_ID,
            "staging_id": STAGING_ID,
            "institution_id": INST_ID,
            "url_sha256": url_sha256(URL),
            "source": "provider",
            "value": value,
        }}}
        entry["modality_provenance_snapshot"] = row["metadata"]["field_provenance"]["modality"]
    elif field == "syllabus":
        row["curriculum_summary"] = value
    else:
        row["metadata"] = {"objectives": value}
    course_fields, enriched_fields, _ = build_existing_fill_only_values(row, entry)
    assert course_fields[field] == expected
    assert enriched_fields == {}


def test_runtime_complete_target_is_noop_before_enrichment_snapshot_drift():
    entry = manifest_for()["entries"][0]
    rows = runtime_rows(entry, objective="Aplicar estadística", version=4)
    rows["editorial"]["quality_status"] = "complete"
    rows["enriched"]["metadata"] = {"objectives": "Aplicar estadística"}
    assert _validate_runtime_snapshot(entry, rows) == []


@pytest.mark.parametrize("placeholder", [None, "", "   ", "Consultar", "a consultar", "sin confirmar", "None", "nan"])
@pytest.mark.parametrize("field", ["duration", "mode", "syllabus", "objectives"])
def test_provider_placeholders_never_become_fill_only_values(field, placeholder):
    payload = manifest_for((field,))
    source_key = {
        "duration": "duration_text", "mode": "modality",
        "syllabus": "curriculum_summary", "objectives": "objectives",
    }[field]
    candidate, _, _ = build_fill_only_values(
        {source_key: placeholder, "is_mock_data": False, "provider_used": "OpenAI", "metadata": {}},
        payload["entries"][0],
    )
    assert candidate == {}


def test_provider_enrichment_can_fill_all_four_authorized_fields_together():
    payload = manifest_for(("duration", "mode", "syllabus", "objectives"))
    entry = payload["entries"][0]
    modality_provenance = {
        "source": "provider", "value": "Híbrido", "staging_id": STAGING_ID,
        "cleansed_id": CLEANSED_ID, "institution_id": INST_ID,
        "url_sha256": url_sha256(URL),
    }
    save_data = {
        "duration_text": "8 meses", "modality": "Híbrido",
        "curriculum_summary": {"pilares": ["Fundamentos", "Proyecto"]},
        "objectives": "Construir modelos con evidencia",
        "provider_used": "OpenAI", "is_mock_data": False,
        "metadata": {"field_provenance": {"modality": modality_provenance}},
    }
    course_fields, enriched_fields, returned_provenance = build_fill_only_values(save_data, entry)
    assert course_fields == {
        "duration": "8 meses", "mode": "Hibrido",
        "syllabus": "- Fundamentos\n- Proyecto",
        "objectives": "Construir modelos con evidencia",
    }
    assert enriched_fields["duration_text"] == "8 meses"
    assert enriched_fields["modality"] == "Híbrido"
    assert enriched_fields["objectives"] == "Construir modelos con evidencia"
    assert returned_provenance == modality_provenance


def test_mode_candidate_requires_exact_modality_provenance():
    payload = manifest_for(("mode",))
    with pytest.raises(FillOnlyRecoveryError, match="provenance"):
        build_fill_only_values(
            {"modality": "Híbrido", "is_mock_data": False, "provider_used": "OpenAI", "metadata": {}},
            payload["entries"][0],
        )


def valid_processing_row(**changes):
    raw = {
        "id": STAGING_ID,
        "institution_id": INST_ID,
        "url": URL,
        "status": "processing",
        "raw_name": "Curso fixture",
        "raw_html": CONTENT,
        "content_hash": CONTENT_SHA,
    }
    raw.update(changes)
    return raw


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"raw_html": ""}, "raw_html_empty"),
        ({"raw_html": "plain text"}, "raw_html_not_html"),
        ({"raw_name": ""}, "raw_name_empty"),
        ({"content_hash": "bad"}, "content_hash_invalid"),
        ({"content_hash": "0" * 64}, "content_hash_mismatch"),
        ({"institution_id": "20000000-0000-0000-0000-000000000099"}, "institution_mismatch"),
        ({"status": "discarded"}, "status_mismatch"),
    ],
)
def test_real_harvest_payload_predicate_returns_specific_reasons(changes, reason):
    row = valid_processing_row(**changes)
    assert staging_payload_invalid_reason(
        row, expected_url=URL, expected_institution_id=INST_ID, expected_status="processing"
    ) == reason


def test_wp_rem_03_plan_is_deterministic_and_never_authorizes_reset():
    valid = valid_processing_row()
    invalid = valid_processing_row(
        id="30000000-0000-0000-0000-000000000002",
        url="https://fixture.example/curso/invalid-payload/",
        raw_html="",
    )
    cleansed = [{
        "id": CLEANSED_ID, "staging_id": STAGING_ID, "institution_id": INST_ID,
        "url": URL, "status": "enriched",
    }]
    enriched = [{
        "id": ENRICHED_ID, "cleansed_id": CLEANSED_ID, "institution_id": INST_ID,
        "url": URL, "status": "synced",
    }]
    course = [{"id": COURSE_ID, "institution_id": INST_ID, "url": URL,
               "is_active": True, "is_verified": True}]
    first = build_wp_rem_03_plan([invalid, valid], cleansed_rows=cleansed, enriched_rows=enriched, course_rows=course)
    second = build_wp_rem_03_plan([valid, invalid], cleansed_rows=cleansed, enriched_rows=enriched, course_rows=course)
    assert first == second
    assert first["write_actions"] == []
    assert first["apply_authorized"] is False
    assert {item["action"] for item in first["entries"]} == {"read_only_classification"}
    broken = next(item for item in first["entries"] if item["payload_reason"])
    assert broken["payload_reason"] == "raw_html_empty"
    assert broken["proposed_state"] == "discovered"
    valid_entry = next(item for item in first["entries"] if not item["payload_reason"])
    assert valid_entry["proposed_state"] == "processed"
    assert "curso fixture" not in json_text(first)


def test_wp_rem_03_classifies_valid_payload_without_descendants_as_pending():
    plan = build_wp_rem_03_plan(
        [valid_processing_row()], cleansed_rows=[], enriched_rows=[], course_rows=[]
    )
    assert plan["entries"][0]["proposed_state"] == "pending"
    assert plan["entries"][0]["reason_codes"] == ["payload_valid_no_downstream"]
    assert plan["write_actions"] == []


def test_wp_rem_03_holds_invalid_payload_when_downstream_evidence_exists():
    invalid = valid_processing_row(raw_html="")
    plan = build_wp_rem_03_plan(
        [invalid],
        cleansed_rows=[{"id": CLEANSED_ID, "staging_id": STAGING_ID}],
        enriched_rows=[],
        course_rows=[],
    )
    entry = plan["entries"][0]
    assert entry["proposed_state"] == "HOLD_MANUAL"
    assert "invalid_payload_with_downstream_evidence" in entry["reason_codes"]
    assert plan["write_actions"] == []


@pytest.mark.parametrize(
    "clean_rows,enriched_rows,course_rows",
    [
        ([{"id": CLEANSED_ID, "staging_id": STAGING_ID},
          {"id": "40000000-0000-0000-0000-000000000009", "staging_id": STAGING_ID}], [], []),
        ([{"id": CLEANSED_ID, "staging_id": STAGING_ID, "institution_id": INST_ID,
           "url": URL, "status": "processing"}], [], []),
        ([{"id": CLEANSED_ID, "staging_id": STAGING_ID, "institution_id": INST_ID,
           "url": URL, "status": "enriched"}],
         [{"id": ENRICHED_ID, "cleansed_id": CLEANSED_ID, "institution_id": INST_ID,
           "url": URL, "status": "synced"}],
         [{"id": COURSE_ID, "institution_id": INST_ID, "url": URL, "is_active": True,
           "is_verified": True},
          {"id": "10000000-0000-0000-0000-000000000009", "institution_id": INST_ID,
           "url": URL, "is_active": True, "is_verified": True}]),
        ([{"id": CLEANSED_ID, "staging_id": "30000000-0000-0000-0000-000000000009",
           "institution_id": INST_ID, "url": URL, "status": "enriched"}],
         [{"id": ENRICHED_ID, "cleansed_id": CLEANSED_ID, "institution_id": INST_ID,
           "url": URL, "status": "synced"}],
         [{"id": COURSE_ID, "institution_id": INST_ID, "url": URL, "is_active": True,
           "is_verified": True}]),
    ],
)
def test_wp_rem_03_holds_ambiguous_or_incompatible_dependencies(clean_rows, enriched_rows, course_rows):
    plan = build_wp_rem_03_plan(
        [valid_processing_row()], cleansed_rows=clean_rows,
        enriched_rows=enriched_rows, course_rows=course_rows,
    )
    assert plan["entries"][0]["proposed_state"] == "HOLD_DEPENDENCY_CONFLICT"
    assert plan["write_actions"] == []


def test_wp_rem_03_fingerprint_ignores_non_processing_rows_and_unrelated_institutions():
    row = valid_processing_row()
    baseline = build_wp_rem_03_plan([row], cleansed_rows=[], enriched_rows=[], course_rows=[])
    augmented = build_wp_rem_03_plan(
        [row, valid_processing_row(id="30000000-0000-0000-0000-000000000099", status="discarded")],
        cleansed_rows=[],
        enriched_rows=[],
        course_rows=[{"id": "10000000-0000-0000-0000-000000000099",
                      "institution_id": "20000000-0000-0000-0000-000000000099",
                      "url": URL, "is_active": True, "is_verified": True}],
    )
    assert baseline == augmented


def json_text(value):
    import json

    return json.dumps(value, sort_keys=True)
