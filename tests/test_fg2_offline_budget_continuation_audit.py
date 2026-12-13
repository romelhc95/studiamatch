from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
from urllib.parse import urlsplit

import pytest


TESTS_ROOT = Path(__file__).resolve().parent
AUDIT_PATH = TESTS_ROOT / "fg2_full_pipeline_pg17" / "audit_offline_budget_continuation.py"
RUN_ENTRYPOINT_PATH = TESTS_ROOT / "fg2_full_pipeline_pg17" / "run_entrypoint.py"
SPEC = importlib.util.spec_from_file_location("fg2_offline_budget_continuation_audit", AUDIT_PATH)
assert SPEC and SPEC.loader
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)


OWNER = "030f920b-5832-4771-9b89-3d683cd0d2ff"
IDS = [
    "a1ee7387-534a-4dfa-a345-9f0e98efde34",
    "13f4646f-7410-4357-ba3e-097d09e75c32",
    "3407d816-79bb-4612-a903-d79d9cda427c",
    "2df3bd02-75f3-4fa3-8265-8b2726365920",
]


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def discovery(staging_id: str) -> dict:
    return {
        "staging_id": staging_id,
        "institution_id": OWNER,
        "url_sha256": digest(f"https://fixture.example/{staging_id}"),
        "kind": "refresh_existing",
        "initial_status": "processed",
    }


def entry(staging_id: str) -> dict:
    row = discovery(staging_id)
    return {
        "staging_id": staging_id,
        "institution_id": OWNER,
        "url_sha256": row["url_sha256"],
        "content_sha256": digest(f"content:{staging_id}"),
        "kind": "refresh_existing",
    }


def alias_record(staging_id: str) -> dict:
    return {
        "source_staging_id": staging_id,
        "institution_id": OWNER,
        "source_url_sha256": discovery(staging_id)["url_sha256"],
        "decision_id": f"decision-{staging_id}",
    }


def fixtures() -> tuple[dict, dict, dict]:
    checkpoint = {
        "deferred_source_ids": [OWNER],
        "deferred_uncovered_staging_ids": IDS[:],
        "pending_staging_ids": [],
    }
    first = {
        "discovery_rows": [discovery(staging_id) for staging_id in IDS],
        "entries": [],
        "resolved_staging_aliases": [{"decision_id": f"decision-{IDS[0]}"}],
        "scheduled_alias_redirect_coverage": [alias_record(IDS[0])],
    }
    second = {
        "discovery_rows": [discovery(staging_id) for staging_id in IDS],
        "entries": [entry(IDS[1]), entry(IDS[2])],
        "resolved_staging_aliases": [{"decision_id": f"decision-{IDS[3]}"}],
        "scheduled_alias_redirect_coverage": [alias_record(IDS[3])],
    }
    return checkpoint, first, second


def accept_fixture_alias(record, *, resolutions, entries, discovery_rows):
    assert record["decision_id"] in {row["decision_id"] for row in resolutions}
    assert record["source_staging_id"] in {row["staging_id"] for row in discovery_rows}


def test_processed_deferred_rows_can_be_covered_across_windows_without_pending(monkeypatch):
    checkpoint, first, second = fixtures()
    calls = []

    def validator(record, **kwargs):
        calls.append(record["source_staging_id"])
        accept_fixture_alias(record, **kwargs)

    monkeypatch.setattr(audit, "validate_scheduled_alias_redirect_coverage_record", validator)
    uncovered, pending, coverage = audit.deferred_terminal_coverage(
        checkpoint, first, second, {OWNER}
    )

    assert uncovered == set(IDS)
    assert pending == set()
    assert coverage == {
        IDS[0]: "validated_alias_redirect",
        IDS[1]: "manifest_entry",
        IDS[2]: "manifest_entry",
        IDS[3]: "validated_alias_redirect",
    }
    assert calls == [IDS[0], IDS[3]]


def test_next_window_candidate_list_subtracts_accumulated_terminal_entries_and_aliases(monkeypatch):
    _, first, second = fixtures()
    extra_ids = ["extra-uncovered-a", "extra-uncovered-b"]
    for staging_id in extra_ids:
        row = discovery(staging_id)
        row["url_sha256"] = digest(f"https://fixture.example/{staging_id}")
        second["discovery_rows"].append(row)
    monkeypatch.setattr(audit, "validate_scheduled_alias_redirect_coverage_record", accept_fixture_alias)

    terminal, unresolved = audit.accumulated_terminal_coverage_for_deferred_ids(
        set(IDS + extra_ids), first, second, {OWNER}
    )

    assert terminal == {
        IDS[0]: "validated_alias_redirect",
        IDS[1]: "manifest_entry",
        IDS[2]: "manifest_entry",
        IDS[3]: "validated_alias_redirect",
    }
    assert unresolved == set(extra_ids)


def test_next_window_candidate_reduction_rejects_identity_drift_or_duplicate_claim(monkeypatch):
    _, first, second = fixtures()
    extra_id = "extra-uncovered-a"
    second["discovery_rows"].append(discovery(extra_id))
    second["discovery_rows"][-1]["url_sha256"] = digest(f"https://fixture.example/{extra_id}")
    second["discovery_rows"][0]["url_sha256"] = digest("https://fixture.example/drift")
    monkeypatch.setattr(audit, "validate_scheduled_alias_redirect_coverage_record", accept_fixture_alias)

    with pytest.raises(SystemExit, match="next_window_discovery_identity_drifted"):
        audit.accumulated_terminal_coverage_for_deferred_ids(
            set(IDS + [extra_id]), first, second, {OWNER}
        )

    _, first, second = fixtures()
    second["entries"].append(entry(IDS[0]))
    monkeypatch.setattr(audit, "validate_scheduled_alias_redirect_coverage_record", accept_fixture_alias)
    with pytest.raises(SystemExit, match="next_window_terminal_coverage_ambiguous"):
        audit.accumulated_terminal_coverage_for_deferred_ids(set(IDS), first, second, {OWNER})


def test_pending_staging_id_still_requires_second_window_entry(monkeypatch):
    checkpoint, first, second = fixtures()
    checkpoint["pending_staging_ids"] = [IDS[1]]
    next(row for row in first["discovery_rows"] if row["staging_id"] == IDS[1])["initial_status"] = "pending"
    second["entries"] = [entry(IDS[2])]
    monkeypatch.setattr(audit, "validate_scheduled_alias_redirect_coverage_record", accept_fixture_alias)

    with pytest.raises(SystemExit, match="pending_staging_rows_not_resumed"):
        audit.deferred_terminal_coverage(checkpoint, first, second, {OWNER})


def test_pending_rows_and_processed_alias_rows_can_both_be_accounted(monkeypatch):
    checkpoint, first, second = fixtures()
    checkpoint["pending_staging_ids"] = [IDS[1]]
    next(row for row in first["discovery_rows"] if row["staging_id"] == IDS[1])["initial_status"] = "pending"
    second["entries"] = [entry(IDS[1]), entry(IDS[2])]
    monkeypatch.setattr(audit, "validate_scheduled_alias_redirect_coverage_record", accept_fixture_alias)

    uncovered, pending, coverage = audit.deferred_terminal_coverage(
        checkpoint, first, second, {OWNER}
    )

    assert uncovered == set(IDS)
    assert pending == {IDS[1]}
    assert coverage[IDS[0]] == "validated_alias_redirect"
    assert coverage[IDS[1]] == "manifest_entry"


def test_coverage_rejects_an_omitted_deferred_identity(monkeypatch):
    checkpoint, first, second = fixtures()
    second["scheduled_alias_redirect_coverage"] = []
    monkeypatch.setattr(audit, "validate_scheduled_alias_redirect_coverage_record", accept_fixture_alias)

    with pytest.raises(SystemExit, match="deferred_staging_terminal_coverage_missing_or_ambiguous"):
        audit.deferred_terminal_coverage(checkpoint, first, second, {OWNER})


def test_coverage_rejects_duplicate_claims(monkeypatch):
    checkpoint, first, second = fixtures()
    second["scheduled_alias_redirect_coverage"].append(alias_record(IDS[0]))
    second["resolved_staging_aliases"].append({"decision_id": f"decision-{IDS[0]}"})
    monkeypatch.setattr(audit, "validate_scheduled_alias_redirect_coverage_record", accept_fixture_alias)

    with pytest.raises(SystemExit, match="deferred_staging_terminal_coverage_missing_or_ambiguous"):
        audit.deferred_terminal_coverage(checkpoint, first, second, {OWNER})


@pytest.mark.parametrize("field", ["institution_id", "source_url_sha256"])
def test_coverage_rejects_alias_owner_or_identity_mismatch(monkeypatch, field):
    checkpoint, first, second = fixtures()
    second["scheduled_alias_redirect_coverage"][0][field] = "wrong"
    monkeypatch.setattr(audit, "validate_scheduled_alias_redirect_coverage_record", accept_fixture_alias)

    with pytest.raises(SystemExit, match="deferred_alias_identity_or_owner_changed"):
        audit.deferred_terminal_coverage(checkpoint, first, second, {OWNER})


def test_coverage_rejects_cross_window_owner_or_url_drift(monkeypatch):
    checkpoint, first, second = fixtures()
    second["discovery_rows"][0]["institution_id"] = "9ec85305-64a6-4ea0-9d0a-1828e7b477aa"
    monkeypatch.setattr(audit, "validate_scheduled_alias_redirect_coverage_record", accept_fixture_alias)

    with pytest.raises(SystemExit, match="deferred_discovery_owner_changed"):
        audit.deferred_terminal_coverage(checkpoint, first, second, {OWNER})


def test_coverage_rejects_cross_window_url_drift(monkeypatch):
    checkpoint, first, second = fixtures()
    second["discovery_rows"][0]["url_sha256"] = digest("https://fixture.example/changed")
    monkeypatch.setattr(audit, "validate_scheduled_alias_redirect_coverage_record", accept_fixture_alias)

    with pytest.raises(SystemExit, match="deferred_discovery_identity_drifted"):
        audit.deferred_terminal_coverage(checkpoint, first, second, {OWNER})


def test_coverage_does_not_treat_discarded_as_completed(monkeypatch):
    checkpoint, first, second = fixtures()
    next(row for row in first["discovery_rows"] if row["staging_id"] == IDS[1])["initial_status"] = "discarded"
    monkeypatch.setattr(audit, "validate_scheduled_alias_redirect_coverage_record", accept_fixture_alias)

    with pytest.raises(SystemExit, match="deferred_discovery_status_not_eligible"):
        audit.deferred_terminal_coverage(checkpoint, first, second, {OWNER})


def test_empty_uncovered_set_fails_closed(monkeypatch):
    checkpoint, first, second = fixtures()
    checkpoint["deferred_uncovered_staging_ids"] = []
    monkeypatch.setattr(audit, "validate_scheduled_alias_redirect_coverage_record", accept_fixture_alias)

    with pytest.raises(SystemExit, match="deferred_uncovered_ids_missing"):
        audit.deferred_terminal_coverage(checkpoint, first, second, {OWNER})


def test_alias_lineage_validation_failure_blocks_coverage(monkeypatch):
    checkpoint, first, second = fixtures()

    def reject_alias(*args, **kwargs):
        raise ValueError("synthetic lineage mismatch")

    monkeypatch.setattr(audit, "validate_scheduled_alias_redirect_coverage_record", reject_alias)
    with pytest.raises(SystemExit, match="deferred_alias_lineage_or_decision_invalid"):
        audit.deferred_terminal_coverage(checkpoint, first, second, {OWNER})


def test_budget_defer_can_remain_explicitly_pending_for_a_third_window(monkeypatch):
    checkpoint, first, second = fixtures()
    first["scheduled_alias_redirect_coverage"] = []
    first["resolved_staging_aliases"] = []
    second["entries"] = [entry(IDS[1]), entry(IDS[2])]
    second["scheduled_alias_redirect_coverage"] = []
    second["resolved_staging_aliases"] = []
    monkeypatch.setattr(audit, "validate_scheduled_alias_redirect_coverage_record", accept_fixture_alias)

    uncovered, pending, coverage = audit.deferred_terminal_coverage(
        checkpoint,
        first,
        second,
        {OWNER},
        next_window_pending_ids={IDS[0], IDS[3]},
    )

    assert uncovered == set(IDS)
    assert pending == set()
    assert coverage == {IDS[1]: "manifest_entry", IDS[2]: "manifest_entry"}


def test_budget_defer_does_not_silently_allow_an_unclaimed_identity(monkeypatch):
    checkpoint, first, second = fixtures()
    first["scheduled_alias_redirect_coverage"] = []
    first["resolved_staging_aliases"] = []
    second["entries"] = [entry(IDS[1]), entry(IDS[2])]
    second["scheduled_alias_redirect_coverage"] = []
    second["resolved_staging_aliases"] = []
    monkeypatch.setattr(audit, "validate_scheduled_alias_redirect_coverage_record", accept_fixture_alias)

    with pytest.raises(SystemExit, match="deferred_staging_terminal_coverage_missing_or_ambiguous"):
        audit.deferred_terminal_coverage(checkpoint, first, second, {OWNER}, next_window_pending_ids={IDS[0]})


def test_budget_defer_does_not_allow_a_terminal_claim_to_remain_pending(monkeypatch):
    checkpoint, first, second = fixtures()
    monkeypatch.setattr(audit, "validate_scheduled_alias_redirect_coverage_record", accept_fixture_alias)

    with pytest.raises(SystemExit, match="deferred_staging_terminal_coverage_missing_or_ambiguous"):
        audit.deferred_terminal_coverage(checkpoint, first, second, {OWNER}, next_window_pending_ids={IDS[0]})


def _write_json(path: Path, value: dict) -> str:
    raw = __import__("json").dumps(value, sort_keys=True, separators=(",", ":")).encode() + b"\n"
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def _budget_pending_inputs(tmp_path: Path):
    from copy import deepcopy
    import json

    first_checkpoint_path = tmp_path / "first-checkpoint.json"
    first_checkpoint = {
        "window": "first",
        "window_status": "INCOMPLETE",
        "coverage_status": "NOT_PROVEN",
        "continuation_eligible": True,
    }
    previous_sha = _write_json(first_checkpoint_path, first_checkpoint)
    manifest_path = tmp_path / "second-manifest.json"
    manifest = {
        "run_id": "run-2",
        "institutions": [{
            "institution_id": OWNER,
            "result": "deferred",
            "stop": {"reason_code": "url_budget_exhausted"},
            "unique_urls": 10,
            "http_requests": 20,
        }],
        "discovery_rows": [discovery(IDS[0])],
        "entries": [],
    }
    manifest_sha = _write_json(manifest_path, manifest)
    selector_path = tmp_path / "second-selector.json"
    selector = {"selected": [{
        "institution_id": OWNER,
        "profile_sha256": digest("profile"),
        "seed_sha256": digest("seed"),
        "seed_urls": ["https://fixture.example/sitemap.xml"],
    }]}
    selector_sha = _write_json(selector_path, selector)
    snapshot_path = tmp_path / "second-snapshot.json"
    snapshot_sha = _write_json(snapshot_path, {"fixture": True})
    checkpoint_path = tmp_path / "second-checkpoint.json"
    checkpoint = {
        "window": "second",
        "window_status": "INCOMPLETE",
        "strict_admin_result": "FAIL",
        "strict_admin_code": "offline_manifest_coverage_source_did_not_complete",
        "noncoverage_admin_invariants": "PASS",
        "coverage_status": "NOT_PROVEN",
        "continuation_eligible": True,
        "incomplete_reason_class": "contractual_url_budget_defer",
        "manifest_sha256": manifest_sha,
        "selector_sha256": selector_sha,
        "snapshot_sha256": snapshot_sha,
        "previous_checkpoint_sha256": previous_sha,
        "deferred_source_ids": [OWNER],
        "deferred_uncovered_staging_ids": [IDS[0]],
        "pending_staging_ids": [],
    }
    _write_json(checkpoint_path, checkpoint)
    strict_path = tmp_path / "second-strict-admin.log"
    strict_path.write_text(
        "phase=fg2_291_admin|result=FAIL|code=offline_manifest_coverage_source_did_not_complete\n",
        encoding="utf-8",
    )
    diagnostic_path = tmp_path / "second-noncoverage-admin.log"
    diagnostic_path.write_text(
        "phase=fg2_291_postflight|result=PASS|selected_source_manifest_coverage=NOT_PROVEN|coverage_errors=source_did_not_complete\n",
        encoding="utf-8",
    )
    first_selector = deepcopy(selector)
    first_selector_path = tmp_path / "first-selector.json"
    _write_json(first_selector_path, first_selector)
    return {
        "checkpoint_path": str(checkpoint_path),
        "first_checkpoint_path": str(first_checkpoint_path),
        "second_manifest_path": str(manifest_path),
        "second_selector_path": str(selector_path),
        "second_snapshot_path": str(snapshot_path),
        "second_admin_path": str(strict_path),
        "second_diagnostic_admin_path": str(diagnostic_path),
        "first_deferred_source_ids": {OWNER},
        "first_selected_by_id": {OWNER: first_selector["selected"][0]},
        "second_selected_by_id": {OWNER: selector["selected"][0]},
        "second_manifest": manifest,
    }


def test_budget_deferred_second_window_is_a_pending_state_not_go(tmp_path):
    result = audit.budget_deferred_second_window(**_budget_pending_inputs(tmp_path))
    checkpoint, pending, strict, diagnostic = result
    assert checkpoint["window_status"] == "INCOMPLETE"
    assert pending == {IDS[0]}
    assert "result=FAIL" in strict
    assert "result=PASS" in diagnostic


@pytest.mark.parametrize(
    ("field", "value", "failure"),
    [
        ("unique_urls", 11, "second_window_budget_counters_invalid"),
        ("http_requests", 21, "second_window_budget_counters_invalid"),
        ("result", "failed", "second_window_defer_not_budget_only"),
    ],
)
def test_budget_deferred_second_window_rejects_wrong_reason_or_over_budget(tmp_path, field, value, failure):
    args = _budget_pending_inputs(tmp_path)
    row = args["second_manifest"]["institutions"][0]
    if field == "result":
        row["result"] = value
        row["stop"]["reason_code"] = "transient_http_exhausted"
    else:
        row[field] = value
    _write_json(Path(args["second_manifest_path"]), args["second_manifest"])
    args["checkpoint_path"] = str(tmp_path / "second-checkpoint-updated.json")
    checkpoint = {
        "window": "second",
        "window_status": "INCOMPLETE",
        "strict_admin_result": "FAIL",
        "strict_admin_code": "offline_manifest_coverage_source_did_not_complete",
        "noncoverage_admin_invariants": "PASS",
        "coverage_status": "NOT_PROVEN",
        "continuation_eligible": True,
        "incomplete_reason_class": "contractual_url_budget_defer",
        "manifest_sha256": hashlib.sha256(Path(args["second_manifest_path"]).read_bytes()).hexdigest(),
        "selector_sha256": hashlib.sha256(Path(args["second_selector_path"]).read_bytes()).hexdigest(),
        "snapshot_sha256": hashlib.sha256(Path(args["second_snapshot_path"]).read_bytes()).hexdigest(),
        "previous_checkpoint_sha256": hashlib.sha256(Path(args["first_checkpoint_path"]).read_bytes()).hexdigest(),
        "deferred_source_ids": [OWNER],
        "deferred_uncovered_staging_ids": [IDS[0]],
        "pending_staging_ids": [],
    }
    _write_json(Path(args["checkpoint_path"]), checkpoint)
    with pytest.raises(SystemExit, match=failure):
        audit.budget_deferred_second_window(**args)


def _selector_and_evidence(tmp_path: Path, *, schema_version: int = 2):
    as_of = "2026-12-15T04:14:43.889841+00:00"
    selector = {
        "selector_profile_snapshot_at": as_of,
        "fixture_clock": {"as_of": as_of},
        "selected": [
            {"institution_id": "source-a", "slug": "school-a", "profile_sha256": digest("profile-a"), "seed_sha256": digest("seed-a"), "seed_urls": ["https://a.example/sitemap.xml"]},
            {"institution_id": "source-b", "slug": "school-b", "profile_sha256": digest("profile-b"), "seed_sha256": digest("seed-b"), "seed_urls": ["https://b.example/sitemap.xml"]},
        ],
    }
    selector_path = tmp_path / "selector.json"
    selector_raw = (json.dumps(selector, sort_keys=True, separators=(",", ":")) + "\n").encode()
    selector_path.write_bytes(selector_raw)
    selector_sha = hashlib.sha256(selector_raw).hexdigest()
    evidence = {
        "schema_version": schema_version,
        "result": "PASS",
        "clock_mode": "explicit_as_of",
        "external_requests": 0,
        "as_of": as_of,
        "selected_source_ids": ["source-a", "source-b"],
        "selector_sha256": selector_sha,
        "selection_binding_sha256": digest("opaque binding"),
    }
    if schema_version == 2:
        evidence["selection_binding_algorithm"] = "sha256-canonical-json-v1"
        payload = {
            "as_of": as_of,
            "schema_version": 2,
            "selected_source_ids": evidence["selected_source_ids"],
            "selector_sha256": selector_sha,
        }
        binding = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        evidence["selection_binding_sha256"] = hashlib.sha256(binding).hexdigest()
    else:
        legacy_binding = [
            (
                str(row["institution_id"]).lower(),
                row["slug"],
                row["profile_sha256"],
                row["seed_sha256"],
                row["seed_urls"],
            )
            for row in selector["selected"]
        ]
        binding = json.dumps(legacy_binding, sort_keys=True, separators=(",", ":")).encode()
        evidence["selection_binding_sha256"] = hashlib.sha256(binding).hexdigest()
    evidence_path = tmp_path / "second-selection-pre-egress.json"
    evidence_path.write_text(json.dumps(evidence, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    return selector, selector_path, evidence, evidence_path


def test_pre_egress_evidence_binds_clock_order_and_selector_bytes(tmp_path):
    selector, selector_path, evidence, evidence_path = _selector_and_evidence(tmp_path)
    result = audit.validate_runtime_selector_evidence(
        str(evidence_path), selector_path=str(selector_path), selector=selector
    )
    assert result["as_of"] == selector["selector_profile_snapshot_at"]
    assert result["selected_source_ids"] == ["source-a", "source-b"]
    assert result["external_requests"] == 0
    assert result["evidence_sha256"] == hashlib.sha256(evidence_path.read_bytes()).hexdigest()


def test_pre_egress_evidence_accepts_retained_v1_attestation(tmp_path):
    selector, selector_path, evidence, evidence_path = _selector_and_evidence(tmp_path, schema_version=1)
    result = audit.validate_runtime_selector_evidence(
        str(evidence_path), selector_path=str(selector_path), selector=selector
    )
    assert result["selection_binding_sha256"] == evidence["selection_binding_sha256"]
    assert result["selection_binding_validation"] == "retained_v1_runtime_tuple_list_sha256_verified"


def test_pre_egress_evidence_rejects_valid_shape_but_incorrect_v1_digest(tmp_path):
    selector, selector_path, evidence, evidence_path = _selector_and_evidence(tmp_path, schema_version=1)
    evidence["selection_binding_sha256"] = digest("different but valid sha256")
    evidence_path.write_text(json.dumps(evidence, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="runtime_selector_evidence_binding_invalid"):
        audit.validate_runtime_selector_evidence(
            str(evidence_path), selector_path=str(selector_path), selector=selector
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("as_of", "2026-12-15T04:14:44+00:00"),
        ("selected_source_ids", ["source-b", "source-a"]),
        ("external_requests", 1),
        ("selector_sha256", digest("other selector")),
        ("selection_binding_sha256", digest("tampered binding")),
    ],
)
def test_pre_egress_evidence_rejects_clock_selection_or_binding_drift(tmp_path, field, value):
    selector, selector_path, evidence, evidence_path = _selector_and_evidence(tmp_path)
    evidence[field] = value
    evidence_path.write_text(json.dumps(evidence, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="runtime_selector_evidence_binding_invalid"):
        audit.validate_runtime_selector_evidence(
            str(evidence_path), selector_path=str(selector_path), selector=selector
        )


def test_pre_egress_evidence_rejects_symlink(tmp_path):
    selector, selector_path, _, evidence_path = _selector_and_evidence(tmp_path)
    actual = tmp_path / "actual.json"
    actual.write_bytes(evidence_path.read_bytes())
    evidence_path.unlink()
    evidence_path.symlink_to(actual)
    with pytest.raises(SystemExit, match="runtime_selector_evidence_missing_or_unsafe"):
        audit.validate_runtime_selector_evidence(
            str(evidence_path), selector_path=str(selector_path), selector=selector
        )


def test_pre_egress_evidence_rejects_boolean_schema_version(tmp_path):
    selector, selector_path, evidence, evidence_path = _selector_and_evidence(tmp_path)
    evidence["schema_version"] = True
    evidence_path.write_text(json.dumps(evidence, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="runtime_selector_evidence_binding_invalid"):
        audit.validate_runtime_selector_evidence(
            str(evidence_path), selector_path=str(selector_path), selector=selector
        )


def test_fixture_entrypoint_writes_bound_private_pre_egress_receipt(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("fg2_test_run_entrypoint", RUN_ENTRYPOINT_PATH)
    assert spec and spec.loader
    entrypoint = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entrypoint)
    selector, selector_path, _, _ = _selector_and_evidence(tmp_path)
    destination = tmp_path / "runtime-evidence.json"
    monkeypatch.setenv("FG2_FIXTURE_EXPECTED_SELECTOR", str(selector_path))
    monkeypatch.setenv("FG2_FIXTURE_SELECTOR_EVIDENCE_PATH", str(destination))
    rows = [{"id": row["institution_id"]} for row in selector["selected"]]
    entrypoint.write_fixture_selection_evidence(selector, rows)
    assert destination.stat().st_mode & 0o777 == 0o600
    assert audit.validate_runtime_selector_evidence(
        str(destination), selector_path=str(selector_path), selector=selector
    )["external_requests"] == 0


def _event_row(url: str, status: int) -> dict:
    parts = urlsplit(url)
    return {
        "boundary": "harvester_budget",
        "host": parts.hostname,
        "path": parts.path,
        "query": parts.query,
        "status": status,
    }


def _write_event_rows(path: Path, rows: list[tuple[str, int]]) -> None:
    path.write_text(
        "".join(json.dumps(_event_row(url, status), sort_keys=True) + "\n" for url, status in rows),
        encoding="utf-8",
    )


def _refetch_fixture(tmp_path: Path, *, natural_reselections: int = 23):
    target_id = "completed-cajero"
    source_id = "redirecting-alias"
    source_url = "https://www.certus.edu.pe/curso/programa-cajero-de-tienda/"
    target_url = "https://www.certus.edu.pe/curso/certificacion-cajero-financiero-y-comercial/"
    source_sha = audit.url_sha256(source_url)
    target_sha = audit.url_sha256(target_url)
    first_entries = [{
        "institution_id": OWNER,
        "staging_id": target_id,
        "url_sha256": target_sha,
        "content_sha256": digest("completed content"),
    }]
    unrelated_rows = []
    unrelated_discoveries = []
    unrelated_selected_source_ids = set()
    for index in range(natural_reselections):
        owner = f"other-owner-{index}"
        url = f"https://other-{index}.example/course/{index}"
        first_entries.append({
            "institution_id": owner,
            "staging_id": f"other-staging-{index}",
            "url_sha256": audit.url_sha256(url),
            "content_sha256": digest(f"content-{index}"),
        })
        unrelated_rows.append((url, 200))
        unrelated_discoveries.append({
            "staging_id": f"other-staging-{index}",
            "institution_id": owner,
            "url_sha256": audit.url_sha256(url),
        })
        unrelated_selected_source_ids.add(owner)
    record = {
        "source_staging_id": source_id,
        "institution_id": OWNER,
        "source_url_sha256": source_sha,
        "target_staging_id": target_id,
        "target_url_sha256": target_sha,
        "decision_id": "fixture-decision",
        "redirect_observation": {"hops": [{
            "from_url_sha256": source_sha,
            "status_code": 301,
            "to_url_sha256": target_sha,
        }]},
    }
    second = {
        "entries": [],
        "discovery_rows": [
            {"staging_id": source_id, "institution_id": OWNER, "url_sha256": source_sha},
            {"staging_id": target_id, "institution_id": OWNER, "url_sha256": target_sha},
        ] + unrelated_discoveries,
        "scheduled_alias_redirect_coverage": [record],
        "resolved_staging_aliases": [{"decision_id": "fixture-decision"}],
    }
    event_path = tmp_path / "events.jsonl"
    _write_event_rows(event_path, unrelated_rows + [(source_url, 301), (target_url, 200)])
    return (
        {"institution_id": OWNER, "entries": first_entries}, second, event_path, record,
        source_url, target_url, unrelated_selected_source_ids | {OWNER},
    )


def _accept_refetch_fixture_record(record, *, resolutions, entries, discovery_rows):
    assert record["decision_id"] in {row["decision_id"] for row in resolutions}
    by_id = {row["staging_id"]: row for row in discovery_rows}
    source = by_id[record["source_staging_id"]]
    target = by_id[record["target_staging_id"]]
    assert source["institution_id"] == record["institution_id"]
    assert target["institution_id"] == record["institution_id"]
    assert source["url_sha256"] == record["source_url_sha256"]
    assert target["url_sha256"] == record["target_url_sha256"]


def test_continued_completed_target_reuse_requires_exact_redirect_and_counts_other_sources(monkeypatch, tmp_path):
    first, second, events, _, _, _, selected = _refetch_fixture(tmp_path)
    monkeypatch.setattr(audit, "validate_scheduled_alias_redirect_coverage_record", _accept_refetch_fixture_record)
    assert audit.validate_continued_source_detail_refetches(
        first=first,
        second=second,
        continued_source_ids={OWNER},
        second_selected_source_ids=selected,
        second_events_path=str(events),
    ) == {
        "continued_source_direct_refetch_count": 0,
        "validated_redirect_target_reuse_count": 1,
        "completed_source_natural_reselection_count": 23,
    }


def test_continued_source_direct_repeat_without_receipt_fails(monkeypatch, tmp_path):
    first, second, events, _, _, target_url, selected = _refetch_fixture(tmp_path, natural_reselections=0)
    second["scheduled_alias_redirect_coverage"] = []
    _write_event_rows(events, [(target_url, 200)])
    monkeypatch.setattr(audit, "validate_scheduled_alias_redirect_coverage_record", _accept_refetch_fixture_record)
    with pytest.raises(SystemExit, match="continued_completed_url_refetch_not_bound_to_unique_redirect"):
        audit.validate_continued_source_detail_refetches(
            first=first, second=second, continued_source_ids={OWNER},
            second_selected_source_ids=selected, second_events_path=str(events)
        )


@pytest.mark.parametrize("tamper", ["event_source", "event_status", "owner", "ambiguous_receipt", "reused_receipt"])
def test_continued_target_reuse_rejects_unbound_redirect_evidence(monkeypatch, tmp_path, tamper):
    first, second, events, record, source_url, target_url, selected = _refetch_fixture(tmp_path, natural_reselections=0)
    if tamper == "event_source":
        _write_event_rows(events, [("https://www.certus.edu.pe/curso/wrong/", 301), (target_url, 200)])
    elif tamper == "event_status":
        _write_event_rows(events, [(source_url, 200), (target_url, 200)])
    elif tamper == "owner":
        record["institution_id"] = "wrong-owner"
    elif tamper == "ambiguous_receipt":
        second["scheduled_alias_redirect_coverage"].append(dict(record))
        second["resolved_staging_aliases"].append({"decision_id": "fixture-decision"})
    elif tamper == "reused_receipt":
        _write_event_rows(events, [(source_url, 301), (target_url, 200), (source_url, 301), (target_url, 200)])
    monkeypatch.setattr(audit, "validate_scheduled_alias_redirect_coverage_record", _accept_refetch_fixture_record)
    with pytest.raises(SystemExit):
        audit.validate_continued_source_detail_refetches(
            first=first, second=second, continued_source_ids={OWNER},
            second_selected_source_ids=selected, second_events_path=str(events)
        )


def test_duplicate_completed_identity_is_ambiguous_and_fails_closed(monkeypatch, tmp_path):
    first, second, events, _, _, _, selected = _refetch_fixture(tmp_path, natural_reselections=0)
    first["entries"].append(dict(first["entries"][0], staging_id="duplicate-target-id"))
    monkeypatch.setattr(audit, "validate_scheduled_alias_redirect_coverage_record", _accept_refetch_fixture_record)
    with pytest.raises(SystemExit, match="completed_entry_identity_ambiguous"):
        audit.validate_continued_source_detail_refetches(
            first=first, second=second, continued_source_ids={OWNER},
            second_selected_source_ids=selected, second_events_path=str(events)
        )


def test_completed_source_reselection_requires_current_selection_and_manifest_discovery(monkeypatch, tmp_path):
    first, second, events, _, _, _, selected = _refetch_fixture(tmp_path, natural_reselections=1)
    selected.discard("other-owner-0")
    monkeypatch.setattr(audit, "validate_scheduled_alias_redirect_coverage_record", _accept_refetch_fixture_record)
    with pytest.raises(SystemExit, match="completed_source_natural_reselection_not_bound"):
        audit.validate_continued_source_detail_refetches(
            first=first,
            second=second,
            continued_source_ids={OWNER},
            second_selected_source_ids=selected,
            second_events_path=str(events),
        )
