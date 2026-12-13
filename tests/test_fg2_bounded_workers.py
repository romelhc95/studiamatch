"""Synthetic queue isolation contracts for every downstream FG2 stage."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

core_script_dir = str(Path(__file__).resolve().parents[1] / "scripts" / "core")
if core_script_dir not in sys.path:
    sys.path.insert(0, core_script_dir)

from scripts.core.cleansing_worker import CleansingWorker
from scripts.core.enrichment_worker import ControlledEnrichmentUnavailable, EnrichmentWorker
from scripts.core.fg2_bounded_run import (
    FG2CohortManifest,
    InvalidControlledRun,
    FG2_LIMITS,
    cleanse_course_url,
    cleansed_url_sha256,
    reviewed_exact_progress_missing,
    url_sha256,
)
from scripts.core.sync_vector_worker import SyncVectorWorker


INSTITUTION_ID = "00000000-0000-0000-0000-000000000001"
RAW_ID = "40000000-0000-0000-0000-000000000001"
CLEANSED_ID = "50000000-0000-0000-0000-000000000001"
ENRICHED_ID = "60000000-0000-0000-0000-000000000001"
URL = "https://synthetic.example/program/known"
RAW_HTML = "<!doctype html><html><title>Known Program</title><body>synthetic fixture</body></html>"
CONTENT_SHA = hashlib.sha256(RAW_HTML.encode()).hexdigest()


def cohort_manifest(result: str = "complete") -> FG2CohortManifest:
    payload = {
        "schema_version": 1,
        "run_id": "123456789",
        "run_attempt": 1,
        "source_sha": "a" * 40,
        "limits": dict(FG2_LIMITS),
        "institutions": [
            {
                "institution_id": INSTITUTION_ID,
                "profile_sha256": "b" * 64,
                "seed_sha256": "c" * 64,
                "http_requests": 2,
                "unique_urls": 1,
                "result": result,
            }
        ],
        "entries": [
            {
                "institution_id": INSTITUTION_ID,
                "staging_id": RAW_ID,
                "course_id": "70000000-0000-0000-0000-000000000001",
                "url_sha256": url_sha256(URL),
                "cleansed_url_sha256": cleansed_url_sha256(URL),
                "content_sha256": CONTENT_SHA,
                "kind": "refresh_existing",
            }
        ],
        "blocked_staging_rows": [],
    }
    return FG2CohortManifest.from_payload(payload)


class SelectAdapter:
    def __init__(self, responses: dict[str, list[dict]], profiles: list[dict] | None = None) -> None:
        self.responses = responses
        self.profiles = profiles or [
            {"institution_id": INSTITUTION_ID, "pipeline_enabled": True, "exclusion_patterns": []}
        ]
        self.calls: list[tuple[str, str]] = []
        self.writes: list[tuple[str, str, dict]] = []
        self.rpc_calls: list[tuple[str, dict]] = []

    def select_pipeline_raise(self, table: str, **_kwargs):
        if table == "institution_site_profiles":
            return [dict(row) for row in self.profiles]
        return [dict(row) for row in self.responses.get(table, [])]

    def select_service_raise(self, table: str, **_kwargs):
        if table == "institutions":
            return [{"website_url": "https://synthetic.example/"}]
        return [dict(row) for row in self.responses.get(table, [])]

    def select_all_pipeline(self, table: str, filters: str = "", **_kwargs):
        self.calls.append((table, filters))
        return [dict(row) for row in self.responses.get(table, [])]

    def upsert(self, table: str, data: dict, **_kwargs):
        self.writes.append(("upsert", table, data))
        return {"id": data.get("id")}

    def patch(self, table: str, filters: str, data: dict, **_kwargs):
        self.writes.append(("patch", table, data))
        return True

    def patch_raise(self, table: str, filters: str, data: dict, **_kwargs):
        return self.patch(table, filters, data, **_kwargs)

    def rpc_raise(self, name: str, params: dict):
        self.rpc_calls.append((name, params))
        return True


def raw_row() -> dict:
    return {
        "id": RAW_ID,
        "institution_id": INSTITUTION_ID,
        "url": URL,
        "content_hash": CONTENT_SHA,
        "raw_html": RAW_HTML,
        "status": "pending",
    }


@pytest.mark.parametrize("reverse_profiles", [False, True])
def test_cleansing_profile_exclusions_are_global_or_scoped_to_their_owner(
    reverse_profiles: bool,
) -> None:
    utec_id = "50d8779c-54fd-437e-b941-e817e202e60c"
    pacifico_id = "a4fd99a6-d161-4854-bdc8-6b5f1bd8163e"
    profiles = [
        {
            "institution_id": utec_id,
            "pipeline_enabled": True,
            "exclusion_patterns": json.dumps([".pdf", "/noticias/", "/utec-only/", "re:utec-regex/"]),
        },
        {
            "institution_id": pacifico_id,
            "pipeline_enabled": True,
            "exclusion_patterns": [".pdf", "/maestrias/", "re:[", "re:(a+)+$"],
        },
    ]
    if reverse_profiles:
        profiles.reverse()
    worker = CleansingWorker(db_client=SelectAdapter({}, profiles=profiles))
    worker._get_institution_website = lambda _institution_id: ""
    worker._get_noise_patterns_for_inst = lambda _institution_id: []

    utec_maestria = "https://posgrado.utec.edu.pe/maestrias/programa"
    pacifico_maestria = "https://posgrado.pacifico.edu.pe/maestrias/programa"
    assert worker.is_invalid_course("Programa de maestría", "", utec_maestria, institution_id=utec_id) is None
    assert worker.is_invalid_course("Programa de maestría", "", pacifico_maestria, institution_id=pacifico_id) == "hard_db_exclusion:/maestrias/"

    assert worker.is_invalid_course("Noticias", "", "https://posgrado.utec.edu.pe/noticias/programa", institution_id=utec_id) == "hard_db_exclusion:/noticias/"
    assert worker.is_invalid_course("Programa", "", "https://posgrado.pacifico.edu.pe/noticias/programa", institution_id=pacifico_id) == "hard_db_exclusion:/noticias/"
    assert worker.is_invalid_course("Programa", "", "https://posgrado.utec.edu.pe/utec-only/programa", institution_id=utec_id) == "hard_db_exclusion:/utec-only/"
    assert worker.is_invalid_course("Programa", "", "https://posgrado.pacifico.edu.pe/utec-only/programa", institution_id=pacifico_id) is None
    assert worker.is_invalid_course("Programa", "", "https://posgrado.utec.edu.pe/utec-regex/programa", institution_id=utec_id) == "hard_db_exclusion:regex:utec-regex/"

    # The exact global default remains active for both profiles.
    assert worker.is_invalid_course("Documento", "", "https://posgrado.utec.edu.pe/plan.pdf", institution_id=utec_id) == "hard_db_exclusion:.pdf"
    assert worker.is_invalid_course("Documento", "", "https://posgrado.pacifico.edu.pe/plan.pdf", institution_id=pacifico_id) == "hard_db_exclusion:.pdf"


@pytest.mark.parametrize("operation", ["add", "modify", "delete"])
def test_third_profile_changes_preserve_utec_pacifico_classification_and_scope_its_rules(
    operation: str,
) -> None:
    utec_id = "50d8779c-54fd-437e-b941-e817e202e60c"
    pacifico_id = "a4fd99a6-d161-4854-bdc8-6b5f1bd8163e"
    third_id = "30000000-0000-0000-0000-000000000003"
    base_profiles = [
        {"institution_id": utec_id, "pipeline_enabled": True, "exclusion_patterns": ["/utec-only/"]},
        {"institution_id": pacifico_id, "pipeline_enabled": True, "exclusion_patterns": ["/maestrias/"]},
    ]
    third_profile = {
        "institution_id": third_id,
        "pipeline_enabled": True,
        "exclusion_patterns": ["/third-only/"],
    }
    initial_profiles = [*base_profiles, third_profile] if operation != "add" else list(base_profiles)
    changed_third_profile = {
        **third_profile,
        "exclusion_patterns": ["re:/maestrias/|/third-only/"],
    }
    if operation == "add":
        changed_profiles = [*base_profiles, changed_third_profile]
    elif operation == "modify":
        changed_profiles = [
            changed_third_profile if profile["institution_id"] == third_id else profile
            for profile in initial_profiles
        ]
    else:
        changed_profiles = [profile for profile in initial_profiles if profile["institution_id"] != third_id]

    utec_url = "https://posgrado.utec.edu.pe/maestrias/programa"
    pacifico_url = "https://posgrado.pacifico.edu.pe/maestrias/programa"

    def classify(profiles: list[dict], institution_id: str, url: str):
        worker = CleansingWorker(db_client=SelectAdapter({}, profiles=profiles))
        worker._get_institution_website = lambda _institution_id: ""
        worker._get_noise_patterns_for_inst = lambda _institution_id: []
        return worker.is_invalid_course("Programa de maestría", "", url, institution_id=institution_id)

    before = {
        (utec_id, utec_url): classify(initial_profiles, utec_id, utec_url),
        (pacifico_id, pacifico_url): classify(initial_profiles, pacifico_id, pacifico_url),
    }
    after = {
        (utec_id, utec_url): classify(changed_profiles, utec_id, utec_url),
        (pacifico_id, pacifico_url): classify(changed_profiles, pacifico_id, pacifico_url),
    }

    assert before == after
    assert after == {
        (utec_id, utec_url): None,
        (pacifico_id, pacifico_url): "hard_db_exclusion:/maestrias/",
    }
    if operation != "delete":
        assert classify(changed_profiles, third_id, utec_url) == "hard_db_exclusion:regex:/maestrias/|/third-only/"
        assert classify(
            changed_profiles,
            third_id,
            "https://catalog.third.example/third-only/programa",
        ) == "hard_db_exclusion:regex:/maestrias/|/third-only/"
        assert classify(
            changed_profiles,
            third_id,
            "https://catalog.third.example/utec-only/programa",
        ) is None
    else:
        assert classify(
            initial_profiles,
            third_id,
            "https://catalog.third.example/third-only/programa",
        ) == "hard_db_exclusion:/third-only/"


def test_foreign_profile_changes_leave_all_28_owner_classifications_unchanged() -> None:
    profiles = [
        {
            "institution_id": f"00000000-0000-0000-0000-{index:012d}",
            "pipeline_enabled": True,
            "exclusion_patterns": [f"/owner-{index}-only/"],
        }
        for index in range(1, 29)
    ]
    results = []
    for owner_index, profile in enumerate(profiles):
        owner_id = profile["institution_id"]
        foreign_index = (owner_index + 1) % len(profiles)
        foreign_id = profiles[foreign_index]["institution_id"]
        url = f"https://owner-{owner_index + 1}.example/fg2-policy-regression/course"
        before = CleansingWorker(
            db_client=SelectAdapter({}, profiles=profiles)
        )
        changed_profiles = [dict(candidate, exclusion_patterns=list(candidate["exclusion_patterns"])) for candidate in profiles]
        foreign_profile = next(item for item in changed_profiles if item["institution_id"] == foreign_id)
        foreign_profile["exclusion_patterns"].append("/fg2-policy-regression/")
        after = CleansingWorker(db_client=SelectAdapter({}, profiles=changed_profiles))
        before._get_institution_website = lambda _institution_id: ""
        after._get_institution_website = lambda _institution_id: ""
        before._get_noise_patterns_for_inst = lambda _institution_id: []
        after._get_noise_patterns_for_inst = lambda _institution_id: []
        decision_before = before.is_invalid_course("Programa válido", "", url, institution_id=owner_id)
        decision_after = after.is_invalid_course("Programa válido", "", url, institution_id=owner_id)
        results.append(decision_before is None and decision_after is None)

    assert len(results) == 28
    assert all(results)


@pytest.mark.parametrize("selected_identity_field", ["canonical_url", "effective_url", "url"])
def test_unmsm_admission_exclusion_runs_before_sibling_grouping(
    selected_identity_field: str,
) -> None:
    unmsm_id = "312d1aa3-69f2-4a46-87de-3f4f8f2d1352"
    allowed_url = "https://unmsm.edu.pe/formacion-academica/"
    admission_url = "https://unmsm.edu.pe/formacion-academica/admision"
    worker_db = SelectAdapter({}, profiles=[
        {
            "institution_id": unmsm_id,
            "pipeline_enabled": True,
            "exclusion_patterns": ["/admision/"],
        },
    ])
    worker = CleansingWorker(db_client=worker_db)
    worker._get_institution_website = lambda _institution_id: "https://unmsm.edu.pe/"
    worker._get_noise_patterns_for_inst = lambda _institution_id: []

    # Reproduce the old caller failure: the grouping identity erases /admision,
    # so evaluating exclusions only after cleanse_course_url misses the rule.
    assert worker._get_base_url(admission_url) == allowed_url
    assert worker.is_invalid_course(
        "Programa académico", "", worker._get_base_url(admission_url), institution_id=unmsm_id
    ) is None

    excluded_row = dict(
        raw_row(),
        institution_id=unmsm_id,
        url=admission_url if selected_identity_field == "url" else allowed_url,
        raw_name="Admisión académica",
    )
    if selected_identity_field == "effective_url":
        excluded_row["effective_url"] = admission_url
    elif selected_identity_field == "canonical_url":
        excluded_row["effective_url"] = allowed_url
        excluded_row["canonical_url"] = admission_url
    valid_sibling = dict(
        raw_row(),
        id="40000000-0000-0000-0000-000000000002",
        institution_id=unmsm_id,
        url=allowed_url,
        raw_name="Programa válido de formación académica",
    )

    processed = worker.process_batch([excluded_row, valid_sibling])

    assert processed == 1
    assert len(worker_db.rpc_calls) == 1
    rpc_name, rpc_params = worker_db.rpc_calls[0]
    assert rpc_name == "atomic_cleansing_promote"
    assert rpc_params["p_staging_ids"] == [valid_sibling["id"]]
    assert [item["staging_id"] for item in rpc_params["p_cleansed_data"]] == [valid_sibling["id"]]
    assert rpc_params["p_cleansed_data"][0]["url"] == allowed_url
    assert worker_db.writes == [
        (
            "patch",
            "staging_raw",
            {
                "status": "discarded",
                "metadata": {"discard_reason": "hard_db_exclusion:/admision/"},
            },
        )
    ]


def test_canonical_identity_has_priority_over_excluded_effective_and_requested_urls() -> None:
    unmsm_id = "312d1aa3-69f2-4a46-87de-3f4f8f2d1352"
    allowed_url = "https://unmsm.edu.pe/formacion-academica/"
    admission_url = "https://unmsm.edu.pe/formacion-academica/admision"
    worker_db = SelectAdapter({}, profiles=[
        {
            "institution_id": unmsm_id,
            "pipeline_enabled": True,
            "exclusion_patterns": ["/admision/"],
        },
    ])
    worker = CleansingWorker(db_client=worker_db)
    worker._get_institution_website = lambda _institution_id: "https://unmsm.edu.pe/"
    worker._get_noise_patterns_for_inst = lambda _institution_id: []
    canonical_wins = dict(
        raw_row(),
        institution_id=unmsm_id,
        url=admission_url,
        effective_url=admission_url,
        canonical_url=allowed_url,
        raw_name="Programa válido de formación académica",
    )

    assert worker.process_batch([canonical_wins]) == 1
    assert worker_db.rpc_calls[0][1]["p_cleansed_data"][0]["url"] == allowed_url
    assert worker_db.writes == []


@pytest.mark.parametrize("persisted_key_kind", ["raw", "semantic"])
@pytest.mark.parametrize("enriched_status", ["pending", "synced"])
def test_scheduled_refresh_reuses_exact_persisted_cleansed_key(
    persisted_key_kind: str,
    enriched_status: str,
) -> None:
    raw_url = "https://synthetic.example/program/legacy/"
    canonical_url = "https://synthetic.example/program/current"
    course_id = "70000000-0000-0000-0000-000000000001"
    cleansed_id = "50000000-0000-0000-0000-000000000011"
    enriched_id = "60000000-0000-0000-0000-000000000011"
    row = {
        **raw_row(),
        "url": raw_url,
        "effective_url": canonical_url,
        "canonical_url": canonical_url,
        "raw_name": "Programa vigente de diseño",
    }
    persisted_url = raw_url if persisted_key_kind == "raw" else f"{canonical_url}/"
    entry = {
        "institution_id": INSTITUTION_ID,
        "staging_id": RAW_ID,
        "course_id": course_id,
        "url_sha256": url_sha256(raw_url),
        "cleansed_url_sha256": cleansed_url_sha256(canonical_url),
        "content_sha256": CONTENT_SHA,
        "kind": "refresh_existing",
    }
    responses = {
        "cleansed_programs": [{
            "id": cleansed_id,
            "staging_id": RAW_ID,
            "institution_id": INSTITUTION_ID,
            "url": persisted_url,
            "status": "enriched",
        }],
        "enriched_programs": [{
            "id": enriched_id,
            "cleansed_id": cleansed_id,
            "institution_id": INSTITUTION_ID,
            "url": persisted_url,
            "status": enriched_status,
        }],
    }

    class RefreshAdapter(SelectAdapter):
        def select_service_raise(self, table: str, **_kwargs):
            if table == "courses":
                return [{
                    "id": course_id,
                    "institution_id": INSTITUTION_ID,
                    "url": persisted_url,
                }]
            return super().select_service_raise(table, **_kwargs)

    worker_db = RefreshAdapter(responses)
    worker = CleansingWorker(db_client=worker_db)
    worker._cohort_manifest_entries = {RAW_ID.lower(): entry}
    worker._get_institution_website = lambda _institution_id: ""
    worker._get_noise_patterns_for_inst = lambda _institution_id: []

    assert worker.process_batch([row]) == 1
    assert len(worker_db.rpc_calls) == 1
    payload = worker_db.rpc_calls[0][1]["p_cleansed_data"][0]
    assert payload["url"] == persisted_url
    assert payload["effective_url"] == canonical_url
    assert payload["canonical_url"] == canonical_url
    assert payload["staging_id"] == RAW_ID
    assert payload["metadata"]["modality_evidence"]["cleansed_url_sha256"] == url_sha256(persisted_url)


@pytest.mark.parametrize(
    "drift",
    ["duplicate_clean", "foreign_owner", "enriched_url", "course_url", "manifest_cleaned_digest", "enriched_discarded"],
)
def test_scheduled_refresh_rejects_drift_before_cleansing_rpc(drift: str) -> None:
    raw_url = "https://synthetic.example/program/legacy/"
    canonical_url = "https://synthetic.example/program/current"
    course_id = "70000000-0000-0000-0000-000000000001"
    cleansed_id = "50000000-0000-0000-0000-000000000011"
    enriched_id = "60000000-0000-0000-0000-000000000011"
    row = {
        **raw_row(),
        "url": raw_url,
        "effective_url": canonical_url,
        "canonical_url": canonical_url,
        "raw_name": "Programa vigente de diseño",
    }
    entry = {
        "institution_id": INSTITUTION_ID,
        "staging_id": RAW_ID,
        "course_id": course_id,
        "url_sha256": url_sha256(raw_url),
        "cleansed_url_sha256": cleansed_url_sha256(canonical_url),
        "content_sha256": CONTENT_SHA,
        "kind": "refresh_existing",
    }
    if drift == "manifest_cleaned_digest":
        entry["cleansed_url_sha256"] = cleansed_url_sha256("https://synthetic.example/program/unbound")
    clean = {
        "id": cleansed_id,
        "staging_id": RAW_ID,
        "institution_id": INSTITUTION_ID,
        "url": raw_url,
        "status": "enriched",
    }
    enriched = {
        "id": enriched_id,
        "cleansed_id": cleansed_id,
        "institution_id": INSTITUTION_ID,
        "url": raw_url,
        "status": "synced",
    }
    course = {"id": course_id, "institution_id": INSTITUTION_ID, "url": raw_url}
    if drift == "duplicate_clean":
        cleansed_rows = [clean, {**clean, "id": "50000000-0000-0000-0000-000000000012"}]
    else:
        cleansed_rows = [clean]
    if drift == "foreign_owner":
        cleansed_rows[0] = {**clean, "institution_id": "00000000-0000-0000-0000-000000000099"}
    if drift == "enriched_url":
        enriched = {**enriched, "url": "https://synthetic.example/program/foreign/"}
    if drift == "course_url":
        course = {**course, "url": "https://synthetic.example/program/foreign/"}
    if drift == "enriched_discarded":
        enriched = {**enriched, "status": "discarded"}
    responses = {"cleansed_programs": cleansed_rows, "enriched_programs": [enriched]}

    class RefreshAdapter(SelectAdapter):
        def select_service_raise(self, table: str, **_kwargs):
            if table == "courses":
                return [course]
            return super().select_service_raise(table, **_kwargs)

    worker_db = RefreshAdapter(responses)
    worker = CleansingWorker(db_client=worker_db)
    worker._cohort_manifest_entries = {RAW_ID.lower(): entry}
    worker._get_institution_website = lambda _institution_id: ""
    worker._get_noise_patterns_for_inst = lambda _institution_id: []

    with pytest.raises(RuntimeError):
        worker.process_batch([row])
    assert worker_db.rpc_calls == []


def test_malformed_pucp_profile_fails_closed_without_blocking_another_owner() -> None:
    pucp_id = "f6b22a7f-62e8-4ef4-a91b-56096a6a7b6b"
    other_id = "00000000-0000-0000-0000-000000000009"
    worker_db = SelectAdapter({}, profiles=[
        {
            "institution_id": pucp_id,
            "pipeline_enabled": True,
            "exclusion_patterns": {"Count": 21, "value": ["/admision/"]},
        },
        {"institution_id": other_id, "pipeline_enabled": True, "exclusion_patterns": []},
    ])
    worker = CleansingWorker(db_client=worker_db)
    worker._get_institution_website = lambda _institution_id: ""
    worker._get_noise_patterns_for_inst = lambda _institution_id: []
    assert pucp_id not in worker.ready_inst_ids
    assert other_id in worker.ready_inst_ids

    malformed = dict(
        raw_row(),
        institution_id=pucp_id,
        url="https://www.pucp.edu.pe/programas/datos",
        raw_name="Programa PUCP de datos",
    )
    valid = dict(
        raw_row(),
        id="40000000-0000-0000-0000-000000000003",
        institution_id=other_id,
        url="https://other.example/programas/datos",
        raw_name="Programa válido de datos",
    )

    assert worker.process_batch([malformed, valid]) == 1
    assert worker_db.rpc_calls[0][1]["p_staging_ids"] == [valid["id"]]
    assert worker_db.writes == [
        (
            "patch",
            "staging_raw",
            {
                "status": "error",
                "metadata": {"processing_error": "invalid_profile_exclusion_policy"},
            },
        )
    ]


def test_all_discarded_reviewed_exact_cleansing_is_not_green_but_scheduler_noop_is_valid() -> None:
    utec_id = "50d8779c-54fd-437e-b941-e817e202e60c"
    worker_db = SelectAdapter({}, profiles=[
        {"institution_id": utec_id, "pipeline_enabled": True, "exclusion_patterns": ["/utec-only/"]},
    ])
    worker = CleansingWorker(db_client=worker_db)
    worker._get_institution_website = lambda _institution_id: ""
    worker._get_noise_patterns_for_inst = lambda _institution_id: []

    rejected_url = "https://posgrado.utec.edu.pe/utec-only/programa"
    row = dict(raw_row(), institution_id=utec_id, url=rejected_url, raw_name="Known Program")
    processed = worker.process_batch([row])
    assert processed == 0
    assert worker_db.writes == [
        ("patch", "staging_raw", {"status": "discarded", "metadata": {"discard_reason": "hard_db_exclusion:/utec-only/"}})
    ]

    payload = dict(cohort_manifest().payload)
    payload["approved_lot_selection"] = "reviewed_exact"
    payload["approved_lot_reference"] = "fixture-reviewed-progress"
    payload["approved_lot_sha256"] = "d" * 64
    payload["entries"] = [dict(payload["entries"][0], url_sha256=url_sha256(rejected_url))]
    manual_manifest = FG2CohortManifest.from_payload(payload)
    assert reviewed_exact_progress_missing(manual_manifest, processed)

    scheduled_manifest = cohort_manifest()
    assert not reviewed_exact_progress_missing(scheduled_manifest, 0)


def test_cleansing_unknown_or_missing_profile_identity_never_falls_back_to_another_profile() -> None:
    utec_id = "50d8779c-54fd-437e-b941-e817e202e60c"
    pacifico_id = "a4fd99a6-d161-4854-bdc8-6b5f1bd8163e"
    worker = CleansingWorker(db_client=SelectAdapter({}, profiles=[
        {"institution_id": utec_id, "pipeline_enabled": True, "exclusion_patterns": ["/utec-only/"]},
        {"institution_id": pacifico_id, "pipeline_enabled": True, "exclusion_patterns": ["/maestrias/"]},
        {"institution_id": "invalid", "pipeline_enabled": True, "exclusion_patterns": ["/foreign-invalid/"]},
    ]))
    worker._get_institution_website = lambda _institution_id: ""
    worker._get_noise_patterns_for_inst = lambda _institution_id: []

    foreign_urls = [
        "https://unknown.example/utec-only/programa",
        "https://unknown.example/maestrias/programa",
        "https://unknown.example/foreign-invalid/programa",
    ]
    assert [worker.is_invalid_course("Programa", "", url, institution_id="a4fd99a6-d161-4854-bdc8-6b5f1bd8163f") for url in foreign_urls] == [None, None, None]
    assert [worker.is_invalid_course("Programa", "", url, institution_id="") for url in foreign_urls] == [None, None, None]

    with pytest.raises(RuntimeError, match="invalid_institution_identity"):
        worker.process_batch([dict(raw_row(), institution_id=None)])
    with pytest.raises(RuntimeError, match="invalid_institution_identity"):
        worker.process_batch([dict(raw_row(), institution_id="not-a-uuid")])
    with pytest.raises(RuntimeError, match="missing_institution_site_profile"):
        worker.process_batch([dict(raw_row(), institution_id="00000000-0000-0000-0000-000000000003")])


def test_duplicate_cleansing_profiles_for_an_institution_fail_closed() -> None:
    profiles = [
        {"institution_id": INSTITUTION_ID, "pipeline_enabled": True, "exclusion_patterns": []},
        {"institution_id": INSTITUTION_ID.upper(), "pipeline_enabled": True, "exclusion_patterns": ["/foreign/"]},
    ]
    with pytest.raises(RuntimeError, match="duplicate_institution_site_profile"):
        CleansingWorker(db_client=SelectAdapter({}, profiles=profiles))


def test_cleansing_rejects_same_normalized_url_owned_by_multiple_institutions() -> None:
    profiles = [
        {"institution_id": INSTITUTION_ID, "pipeline_enabled": True, "exclusion_patterns": []},
        {"institution_id": "00000000-0000-0000-0000-000000000002", "pipeline_enabled": True, "exclusion_patterns": []},
    ]
    worker = CleansingWorker(db_client=SelectAdapter({}, profiles=profiles))
    with pytest.raises(RuntimeError, match="cross_institution_url_collision"):
        worker.process_batch([
            raw_row(),
            dict(raw_row(), id="40000000-0000-0000-0000-000000000002", institution_id="00000000-0000-0000-0000-000000000002"),
        ])


def test_reviewed_exact_requires_real_progress_but_schedule_and_recovery_noops_remain_valid() -> None:
    manifest = cohort_manifest()
    manifest.payload["approved_lot_selection"] = "reviewed_exact"
    assert reviewed_exact_progress_missing(manifest, 0)
    assert not reviewed_exact_progress_missing(manifest, 1)

    manifest.payload["approved_lot_selection"] = "rotation_prefix"
    assert not reviewed_exact_progress_missing(manifest, 0)

    manifest.payload["approved_lot_selection"] = "reviewed_exact"
    manifest.payload["recovery_source"] = {"mode": "enrichment_sync_only"}
    assert not reviewed_exact_progress_missing(manifest, 0)

    empty_payload = dict(manifest.payload)
    empty_payload.pop("recovery_source", None)
    empty_payload["entries"] = []
    empty_payload["approved_lot_selection"] = "rotation_prefix"
    empty_manifest = FG2CohortManifest.from_payload(empty_payload, allow_empty=True)
    assert not reviewed_exact_progress_missing(empty_manifest, 0)


@pytest.mark.parametrize("result", ["complete", "partial"])
def test_cleansing_reads_only_manifest_staging_ids_and_rejects_queue_leak(result: str) -> None:
    manifest = cohort_manifest(result)
    database = SelectAdapter({"staging_raw": [raw_row()]})
    worker = CleansingWorker(db_client=database)
    rows = list(worker.stream_pending_staging(cohort_manifest=manifest))
    assert [row["id"] for row in rows] == [RAW_ID]
    assert database.calls == [("staging_raw", f"id=in.({RAW_ID})")]

    database.responses["staging_raw"].append(
        dict(raw_row(), id="40000000-0000-0000-0000-000000000099")
    )
    with pytest.raises(InvalidControlledRun, match="outside the frozen cohort"):
        list(worker.stream_pending_staging(cohort_manifest=manifest))


def test_empty_schedule_manifest_never_falls_back_to_global_worker_queues() -> None:
    payload = dict(cohort_manifest().payload)
    payload["entries"] = []
    manifest = FG2CohortManifest.from_payload(payload, allow_empty=True)
    database = SelectAdapter(
        {
            "staging_raw": [raw_row()],
            "cleansed_programs": [
                {
                    "id": CLEANSED_ID,
                    "staging_id": RAW_ID,
                    "institution_id": INSTITUTION_ID,
                    "url": URL,
                    "status": "pending",
                }
            ],
            "enriched_programs": [
                {
                    "id": ENRICHED_ID,
                    "cleansed_id": CLEANSED_ID,
                    "institution_id": INSTITUTION_ID,
                    "url": URL,
                    "status": "pending",
                }
            ],
        }
    )
    cleansing = CleansingWorker(db_client=database)
    enrichment = EnrichmentWorker.__new__(EnrichmentWorker)
    enrichment.db = database
    enrichment.ready_inst_ids = {INSTITUTION_ID}
    sync = SyncVectorWorker.__new__(SyncVectorWorker)
    sync.db = database
    sync.ready_inst_ids = {INSTITUTION_ID}

    assert list(cleansing.stream_pending_staging(cohort_manifest=manifest)) == []
    assert enrichment.get_pending_cleansed(cohort_manifest=manifest) == []
    assert sync.get_pending_enriched(cohort_manifest=manifest) == []
    assert database.calls == []
    assert database.writes == []


@pytest.mark.parametrize("result", ["complete", "partial"])
def test_enrichment_reads_only_cleansed_children_of_manifest_raw_ids(result: str) -> None:
    manifest = cohort_manifest(result)
    cleansed = {
        "id": CLEANSED_ID,
        "staging_id": RAW_ID,
        "institution_id": INSTITUTION_ID,
        "url": URL,
        "status": "pending",
    }
    database = SelectAdapter({"cleansed_programs": [cleansed]})
    worker = EnrichmentWorker.__new__(EnrichmentWorker)
    worker.db = database
    worker.ready_inst_ids = {INSTITUTION_ID}

    expected_cleansed = dict(
        cleansed,
        _fg2_expected_url_sha256=url_sha256(URL),
        _fg2_expected_semantic_url_sha256=cleansed_url_sha256(URL),
        _fg2_expected_raw_url_sha256=url_sha256(URL),
        _fg2_manifest_staging_id=RAW_ID,
        _fg2_manifest_content_sha256=CONTENT_SHA,
        _fg2_manifest_course_id="70000000-0000-0000-0000-000000000001",
    )
    assert worker.get_pending_cleansed(cohort_manifest=manifest) == [expected_cleansed]
    assert database.calls == [
        ("cleansed_programs", f"status=eq.pending&staging_id=in.({RAW_ID})")
    ]

    database.responses["cleansed_programs"].append(
        dict(cleansed, id="50000000-0000-0000-0000-000000000099", staging_id="40000000-0000-0000-0000-000000000099")
    )
    with pytest.raises(InvalidControlledRun, match="outside the frozen cohort"):
        worker.get_pending_cleansed(cohort_manifest=manifest)


def test_enrichment_rejects_url_substitution_after_selection_before_provider_or_write() -> None:
    manifest = cohort_manifest()
    changed_url = "https://synthetic.example/program/substituted"
    row = {
        "id": CLEANSED_ID,
        "staging_id": RAW_ID,
        "institution_id": INSTITUTION_ID,
        "url": URL,
        "status": "pending",
    }
    database = SelectAdapter(
        {
            "cleansed_programs": [row],
            "staging_raw": [
                {
                    "id": RAW_ID,
                    "institution_id": INSTITUTION_ID,
                    "url": URL,
                    "status": "processed",
                    "content_hash": CONTENT_SHA,
                }
            ],
        }
    )
    database.responses["courses"] = [{
        "id": "70000000-0000-0000-0000-000000000001",
        "institution_id": INSTITUTION_ID,
        "url": URL,
    }]
    worker = EnrichmentWorker.__new__(EnrichmentWorker)
    worker.db = database
    worker.ready_inst_ids = {INSTITUTION_ID}
    selected = worker.get_pending_cleansed(cohort_manifest=manifest)
    assert len(selected) == 1
    database.responses["cleansed_programs"][0]["url"] = changed_url
    database.responses["staging_raw"][0]["url"] = changed_url
    worker._fetch_sr_enrichment_data = lambda *_args: pytest.fail(
        "URL drift must stop before source lookup/provider work"
    )

    with pytest.raises(InvalidControlledRun, match="enrichment cohort URL identity changed before write"):
        worker.enrich_record(selected[0])
    assert database.writes == []


@pytest.mark.parametrize("result", ["complete", "partial"])
def test_sync_reads_only_enriched_children_of_manifest_cleansed_ids(result: str) -> None:
    manifest = cohort_manifest(result)
    cleansed = {
        "id": CLEANSED_ID,
        "staging_id": RAW_ID,
        "institution_id": INSTITUTION_ID,
        "url": URL,
        "status": "enriched",
    }
    enriched = {
        "id": ENRICHED_ID,
        "cleansed_id": CLEANSED_ID,
        "institution_id": INSTITUTION_ID,
        "url": URL,
        "status": "pending",
    }
    database = SelectAdapter({"cleansed_programs": [cleansed], "enriched_programs": [enriched]})
    worker = SyncVectorWorker.__new__(SyncVectorWorker)
    worker.db = database
    worker.ready_inst_ids = {INSTITUTION_ID}

    assert worker.get_pending_enriched(cohort_manifest=manifest) == [
        dict(
            enriched,
            _fg2_approved_course_id="70000000-0000-0000-0000-000000000001",
            _fg2_expected_url_sha256=url_sha256(URL),
            _fg2_expected_semantic_url_sha256=cleansed_url_sha256(URL),
            _fg2_expected_raw_url_sha256=url_sha256(URL),
            _fg2_manifest_staging_id=RAW_ID,
            _fg2_manifest_cleansed_id=CLEANSED_ID,
            _fg2_manifest_content_sha256=CONTENT_SHA,
        )
    ]
    assert database.calls == [
        ("cleansed_programs", f"staging_id=in.({RAW_ID})"),
        ("enriched_programs", f"status=eq.pending&cleansed_id=in.({CLEANSED_ID})"),
    ]

    database.responses["enriched_programs"].append(
        dict(enriched, id="60000000-0000-0000-0000-000000000099", cleansed_id="50000000-0000-0000-0000-000000000099")
    )
    with pytest.raises(InvalidControlledRun, match="outside the frozen cohort"):
        worker.get_pending_enriched(cohort_manifest=manifest)


def test_sync_rejects_url_substitution_after_selection_before_course_writer() -> None:
    manifest = cohort_manifest()
    changed_url = "https://synthetic.example/program/substituted"
    database = SelectAdapter(
        {
            "staging_raw": [
                {
                    "id": RAW_ID,
                    "institution_id": INSTITUTION_ID,
                    "url": URL,
                    "status": "processed",
                    "content_hash": CONTENT_SHA,
                }
            ],
            "cleansed_programs": [
                {
                    "id": CLEANSED_ID,
                    "staging_id": RAW_ID,
                    "institution_id": INSTITUTION_ID,
                    "url": URL,
                    "status": "enriched",
                }
            ],
            "enriched_programs": [
                {
                    "id": ENRICHED_ID,
                    "cleansed_id": CLEANSED_ID,
                    "institution_id": INSTITUTION_ID,
                    "url": URL,
                    "status": "pending",
                }
            ],
        }
    )
    worker = SyncVectorWorker.__new__(SyncVectorWorker)
    worker.db = database
    worker.ready_inst_ids = {INSTITUTION_ID}
    selected = worker.get_pending_enriched(cohort_manifest=manifest)
    assert len(selected) == 1
    database.responses["staging_raw"][0]["url"] = changed_url
    database.responses["cleansed_programs"][0]["url"] = changed_url
    database.responses["enriched_programs"][0]["url"] = changed_url
    with pytest.raises(InvalidControlledRun, match="URL identity changed"):
        worker.sync_to_production(selected[0])
    assert database.writes == []


def test_manifest_identity_accepts_cleansing_url_normalization_and_still_checks_raw_url() -> None:
    raw_url = "https://synthetic.example/program/presentacion/"
    cleansed_url = cleanse_course_url(raw_url)
    payload = dict(cohort_manifest().payload)
    payload["entries"] = [
        dict(
            payload["entries"][0],
            url_sha256=url_sha256(raw_url),
            cleansed_url_sha256=cleansed_url_sha256(raw_url),
        )
    ]
    manifest = FG2CohortManifest.from_payload(payload)
    raw = dict(raw_row(), url=raw_url, status="processed")
    cleansed = {
        "id": CLEANSED_ID,
        "staging_id": RAW_ID,
        "institution_id": INSTITUTION_ID,
        "url": cleansed_url,
        "status": "pending",
    }
    database = SelectAdapter({"cleansed_programs": [cleansed], "staging_raw": [raw]})
    database.responses["courses"] = [{
        "id": "70000000-0000-0000-0000-000000000001",
        "institution_id": INSTITUTION_ID,
        "url": raw_url,
    }]
    enrichment = EnrichmentWorker.__new__(EnrichmentWorker)
    enrichment.db = database
    enrichment.ready_inst_ids = {INSTITUTION_ID}

    selected_cleansed = enrichment.get_pending_cleansed(cohort_manifest=manifest)
    assert selected_cleansed[0]["url"] == cleansed_url
    enrichment._verify_fg2_manifest_url_identity(selected_cleansed[0])

    enriched = {
        "id": ENRICHED_ID,
        "cleansed_id": CLEANSED_ID,
        "institution_id": INSTITUTION_ID,
        "url": cleansed_url,
        "status": "pending",
    }
    database.responses["cleansed_programs"][0]["status"] = "enriched"
    database.responses["enriched_programs"] = [enriched]
    sync = SyncVectorWorker.__new__(SyncVectorWorker)
    sync.db = database
    sync.ready_inst_ids = {INSTITUTION_ID}

    selected_enriched = sync.get_pending_enriched(cohort_manifest=manifest)
    assert selected_enriched[0]["url"] == cleansed_url
    sync._verify_fg2_manifest_url_identity(selected_enriched[0])

    database.responses["staging_raw"][0]["url"] = "https://synthetic.example/changed/"
    with pytest.raises(InvalidControlledRun, match="URL identity changed"):
        enrichment._verify_fg2_manifest_url_identity(selected_cleansed[0])


def test_controlled_sync_rejects_mock_enrichment_before_any_write() -> None:
    manifest = cohort_manifest()
    database = SelectAdapter(
        {
            "staging_raw": [dict(raw_row(), status="processed")],
            "cleansed_programs": [
                {
                    "id": CLEANSED_ID,
                    "staging_id": RAW_ID,
                    "institution_id": INSTITUTION_ID,
                    "url": URL,
                    "status": "enriched",
                }
            ],
            "enriched_programs": [
                {
                    "id": ENRICHED_ID,
                    "cleansed_id": CLEANSED_ID,
                    "institution_id": INSTITUTION_ID,
                    "url": URL,
                    "status": "pending",
                    "official_name": "Synthetic Program",
                    "is_mock_data": True,
                }
            ],
        }
    )
    worker = SyncVectorWorker.__new__(SyncVectorWorker)
    worker.db = database
    worker.ready_inst_ids = {INSTITUTION_ID}
    selected = worker.get_pending_enriched(cohort_manifest=manifest)

    assert len(selected) == 1
    assert worker.sync_to_production(selected[0]) is False
    assert database.writes == []


def test_sync_rejects_unbounded_mock_enrichment_without_provider_flag(monkeypatch) -> None:
    monkeypatch.delenv("FG2_REQUIRE_REAL_PROVIDER", raising=False)
    database = SelectAdapter({})
    worker = SyncVectorWorker.__new__(SyncVectorWorker)
    worker.db = database

    assert worker.sync_to_production(
        {
            "id": ENRICHED_ID,
            "institution_id": INSTITUTION_ID,
            "url": URL,
            "status": "pending",
            "provider_used": "mock",
            "is_mock_data": True,
        }
    ) is False
    assert database.writes == []


def test_sync_rejects_mock_provider_label_without_provider_flag(monkeypatch) -> None:
    monkeypatch.delenv("FG2_REQUIRE_REAL_PROVIDER", raising=False)
    database = SelectAdapter({})
    worker = SyncVectorWorker.__new__(SyncVectorWorker)
    worker.db = database

    assert worker.sync_to_production(
        {
            "id": ENRICHED_ID,
            "institution_id": INSTITUTION_ID,
            "url": URL,
            "status": "pending",
            "provider_used": "smart-mock",
            "is_mock_data": False,
        }
    ) is False
    assert database.writes == []


def test_sync_rejects_unbounded_unknown_provider_without_provider_flag(monkeypatch) -> None:
    monkeypatch.delenv("FG2_REQUIRE_REAL_PROVIDER", raising=False)
    monkeypatch.delattr(SyncVectorWorker, "_fg2_fixture_provider_allowed", raising=False)
    database = SelectAdapter({})
    worker = SyncVectorWorker.__new__(SyncVectorWorker)
    worker.db = database

    assert worker.sync_to_production(
        {
            "id": ENRICHED_ID,
            "institution_id": INSTITUTION_ID,
            "url": URL,
            "status": "pending",
            "provider_used": "fixture-provider",
            "is_mock_data": False,
        }
    ) is False
    assert database.writes == []


def test_production_sync_rejects_mock_provider_even_when_flag_claims_real(monkeypatch) -> None:
    monkeypatch.setenv("FG2_REQUIRE_REAL_PROVIDER", "true")
    database = SelectAdapter({})
    worker = SyncVectorWorker.__new__(SyncVectorWorker)
    worker.db = database

    assert worker.sync_to_production(
        {
            "id": ENRICHED_ID,
            "institution_id": INSTITUTION_ID,
            "url": URL,
            "status": "pending",
            "provider_used": "mock",
            "is_mock_data": False,
        }
    ) is False
    assert database.writes == []


def test_production_sync_rejects_unknown_provider_provenance_before_any_write(monkeypatch) -> None:
    monkeypatch.setenv("FG2_REQUIRE_REAL_PROVIDER", "true")
    database = SelectAdapter({})
    worker = SyncVectorWorker.__new__(SyncVectorWorker)
    worker.db = database

    assert worker.sync_to_production(
        {
            "id": ENRICHED_ID,
            "institution_id": INSTITUTION_ID,
            "url": URL,
            "status": "pending",
            "provider_used": "fixture-provider",
            "is_mock_data": False,
        }
    ) is False
    assert database.writes == []


def test_sync_provenance_allowlist_accepts_openai_identity() -> None:
    from scripts.core.sync_vector_worker import REAL_ENRICHMENT_PROVIDERS

    assert "openai" in REAL_ENRICHMENT_PROVIDERS


def test_enrichment_persists_openai_provider_identity_without_mock_provenance(monkeypatch) -> None:
    from scripts.core import enrichment_worker

    class FixtureDB:
        def __init__(self):
            self.writes = []

        def rpc_raise(self, function, params):
            self.writes.append((function, params))
            return [{"success": True}]

    enriched = {
        "official_name": "Synthetic OpenAI course",
        "duration_text": None,
        "duration_months": None,
        "total_cost_est": None,
        "requirements": [],
        "graduate_profile": None,
        "target_audience": None,
        "objectives": None,
        "benefits": None,
        "certification": None,
        "curriculum_summary": {"pilares": []},
        "modality": None,
        "primary_campus": None,
        "degree_type": None,
        "start_date": None,
        "categories": [],
        "difficulty_level": None,
        "ai_summary": None,
    }
    worker = EnrichmentWorker.__new__(EnrichmentWorker)
    worker.db = FixtureDB()
    worker.profiles = []
    worker.require_real_provider = True
    worker._fetch_sr_enrichment_data = lambda *_args: ({}, {}, {})
    worker._call_llm_for_pillars = lambda *_args, **_kwargs: (dict(enriched), "OpenAI")
    worker._merge_pre_extracted = lambda result, _pre_extracted: result
    worker._ensure_canary_enriched_metadata = lambda *_args: None
    worker._verify_canary_enriched_row = lambda *_args: None
    monkeypatch.setattr(enrichment_worker, "_mark_canary_metadata", lambda metadata: metadata)

    assert worker.enrich_record({
        "id": CLEANSED_ID,
        "staging_id": RAW_ID,
        "institution_id": INSTITUTION_ID,
        "url": URL,
        "clean_name": "Synthetic OpenAI course",
        "clean_description": "Synthetic public course fixture",
    }) is True

    function, params = worker.db.writes[0]
    assert function == "atomic_enrichment_promote"
    assert params["p_enriched_data"][0]["provider_used"] == "OpenAI"
    assert params["p_enriched_data"][0]["is_mock_data"] is False


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Remoto", "Remoto"),
        ("online", "Remoto"),
        ("Presencial", "Presencial"),
        ("Híbrido", "Híbrido"),
        ("hibrida", "Híbrido"),
        ("Semipresencial", "Híbrido"),
        (None, None),
        ("", None),
        ("No especificado", None),
        ("Presencial o remoto", None),
    ],
)
def test_fg2_modality_normalization_is_strict_and_rejects_ambiguity(value, expected) -> None:
    from scripts.shared.utils import normalize_course_modality

    assert normalize_course_modality(value) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Modalidad: Remoto", "Remoto"),
        ("Clases presenciales", "Presencial"),
        ("Modalidad híbrida", "Híbrido"),
        ("Sin información de modalidad", None),
        ("Clases presenciales o virtuales", None),
    ],
)
def test_cleansing_detects_only_explicit_unambiguous_modality(text, expected) -> None:
    from scripts.shared.utils import detect_course_modality

    assert detect_course_modality(text) == expected


@pytest.mark.parametrize(
    ("provider_value", "cleaned_value", "expected", "source"),
    [
        ("Remoto", "Presencial", "Remoto", "provider"),
        (None, "Presencial", "Presencial", "cleansed_programs"),
        ("Campus", "Híbrido", "Híbrido", "cleansed_programs"),
        (None, None, None, "unavailable"),
        ("No especificado", "No especificado", None, "unavailable"),
    ],
)
def test_enrichment_modality_selection_preserves_provider_or_uses_bound_cleansing(
    monkeypatch, provider_value, cleaned_value, expected, source
) -> None:
    from scripts.core import enrichment_worker

    raw = {**raw_row(), "status": "processed"}
    marker = {
        "version": 1,
        "source": "cleansing_text",
        "value": cleaned_value,
        "staging_id": RAW_ID,
        "institution_id": INSTITUTION_ID,
        "source_url_sha256": url_sha256(URL),
        "cleansed_url_sha256": url_sha256(URL),
        "source_content_sha256": CONTENT_SHA,
    }
    cleansed = {
        "id": CLEANSED_ID,
        "staging_id": RAW_ID,
        "institution_id": INSTITUTION_ID,
        "url": URL,
        "status": "pending",
        "clean_name": "Synthetic course",
        "clean_description": "synthetic",
        "modality": cleaned_value,
        "metadata": {"modality_evidence": marker} if cleaned_value else {},
    }

    class FixtureDB:
        def __init__(self):
            self.writes = []

        def select_pipeline_raise(self, table, **_kwargs):
            if table == "cleansed_programs":
                return [{**cleansed, "clean_name": "Synthetic course", "clean_description": "synthetic"}]
            if table == "staging_raw":
                return [raw]
            return []

        def select_service_raise(self, _table, **_kwargs):
            return []

        def rpc_raise(self, function, params):
            self.writes.append((function, params))
            return [{"success": True}]

    provider_result = {
        "official_name": "Synthetic course",
        "duration_text": "6 meses",
        "duration_months": 6,
        "total_cost_est": None,
        "requirements": [],
        "graduate_profile": None,
        "target_audience": None,
        "objectives": None,
        "benefits": None,
        "certification": None,
        "curriculum_summary": {"pilares": []},
        "modality": provider_value,
        "primary_campus": None,
        "degree_type": "Curso",
        "start_date": None,
        "categories": ["Data"],
        "difficulty_level": None,
        "ai_summary": None,
    }
    worker = enrichment_worker.EnrichmentWorker.__new__(enrichment_worker.EnrichmentWorker)
    worker.db = FixtureDB()
    worker.profiles = []
    worker.require_real_provider = True
    provider_pre_extracted = []
    worker._fetch_sr_enrichment_data = lambda *_args: (
        {}, {}, {"mode": "Híbrido", "modality": "Híbrido", "category_hint": "Data"}
    )
    def call_provider(*_args, **kwargs):
        provider_pre_extracted.append(kwargs.get("pre_extracted"))
        return dict(provider_result), "OpenAI"

    worker._call_llm_for_pillars = call_provider
    worker._ensure_canary_enriched_metadata = lambda *_args: None
    worker._verify_canary_enriched_row = lambda *_args: None
    monkeypatch.setattr(enrichment_worker, "_mark_canary_metadata", lambda metadata: metadata)

    assert worker.enrich_record(cleansed) is True
    data = worker.db.writes[0][1]["p_enriched_data"][0]
    assert data["modality"] == expected
    assert data["metadata"]["field_provenance"]["modality"]["source"] == source
    assert data["is_mock_data"] is False
    assert provider_pre_extracted == [{"category_hint": "Data"}]


def test_enrichment_does_not_use_profile_mode_defaults_as_modality_evidence() -> None:
    from scripts.core.enrichment_worker import EnrichmentWorker

    worker = EnrichmentWorker.__new__(EnrichmentWorker)
    profile = {
        "field_defaults": {"mode": "Presencial", "duration_months": 12},
        "url_type_rules": [{"pattern": "/curso/", "defaults": {"modality": "Remoto"}}],
    }

    config = worker._effective_extraction_config(profile, "https://example.test/curso/demo")

    assert "mode" not in config["field_defaults"]
    assert "modality" not in config["field_defaults"]
    assert "duration_months" in config["field_defaults"]


def test_enrichment_passes_only_course_scoped_visible_facts_to_provider_prompt() -> None:
    from scripts.core.enrichment_worker import EnrichmentWorker

    course_url = "https://synthetic.example/maestrias/ciencia-de-datos"
    raw_html = """<!doctype html><html><body>
      <script>Modalidad: Remoto; Duración: 99 meses</script>
      <nav><p>Modalidad: Remoto</p></nav>
      <article>
        <h1>Maestría en Ciencia de Datos</h1>
        <div class="course-facts">
          <p><span>Duración:</span> 24 meses</p>
          <p><span>Modalidad:</span> Semipresencial</p>
          <p hidden>Modalidad: Virtual</p>
          <p aria-hidden="true">Duración: 48 meses</p>
        </div>
      </article>
      <section><h1>Diplomado en Finanzas</h1>
        <p>Duración: 12 meses</p><p>Modalidad: Presencial</p>
      </section>
    </body></html>"""
    source_content_sha256 = hashlib.sha256(raw_html.encode("utf-8")).hexdigest()

    class FixtureDB:
        def select_pipeline_raise(self, table, **_kwargs):
            assert table == "staging_raw"
            return [{
                "metadata": "{}", "raw_html": raw_html, "url": course_url,
                "content_hash": source_content_sha256,
            }]

    worker = EnrichmentWorker.__new__(EnrichmentWorker)
    worker.db = FixtureDB()
    worker.profiles = []
    sections, woo_data, pre_extracted = worker._fetch_sr_enrichment_data(
        RAW_ID, course_url=course_url
    )

    assert sections == {}
    assert pre_extracted == {}
    assert woo_data["visible_labeled_facts"] == {
        "duration": "24 meses",
        "modality": "Semipresencial",
    }
    assert woo_data["duration_text_raw"] == "24 meses"
    visible_trace = {
        item["field"]: item for item in woo_data["extraction_trace"]
        if item.get("source") == "visible_course_label"
    }
    assert set(visible_trace) == {"duration", "modality"}
    assert all(item["source_content_sha256"] == source_content_sha256 for item in visible_trace.values())
    assert all(item["staging_id"] == RAW_ID for item in visible_trace.values())
    assert all(item["source_url_sha256"] == url_sha256(course_url) for item in visible_trace.values())
    assert all(item["cleansed_url_sha256"] == url_sha256(course_url) for item in visible_trace.values())

    class CaptureOrchestrator:
        prompt = None

        def call_with_fallback(self, prompt, *_args, **_kwargs):
            self.prompt = prompt
            return {"modality": "Híbrido"}, "OpenAI"

    worker._mock_only = False
    worker.require_real_provider = True
    worker.orchestrator = CaptureOrchestrator()
    worker._call_llm_for_pillars(
        "Maestría en Ciencia de Datos",
        "Descripción sintética",
        woocommerce_data=woo_data,
    )
    prompt = worker.orchestrator.prompt
    assert '"duration": "24 meses"' in prompt
    assert '"modality": "Semipresencial"' in prompt
    assert "99 meses" not in prompt
    assert "48 meses" not in prompt
    assert "Modalidad: Virtual" not in prompt
    assert "Diplomado en Finanzas" not in prompt
    assert "no la infieras de horarios" in prompt


def test_enrichment_does_not_use_schedule_or_ambiguous_course_labels_as_facts() -> None:
    from scripts.core.enrichment_worker import EnrichmentWorker

    course_url = "https://synthetic.example/programas/ciencia-de-datos"
    raw_html = """<html><body>
      <article><h1>Ciencia de Datos</h1>
        <p>Horario virtual los lunes y sesión presencial mensual.</p>
        <p>Modalidad: Remoto</p><p>Modalidad: Presencial</p>
      </article>
    </body></html>"""

    class FixtureDB:
        def select_pipeline_raise(self, table, **_kwargs):
            assert table == "staging_raw"
            return [{"metadata": "{}", "raw_html": raw_html, "url": course_url}]

    worker = EnrichmentWorker.__new__(EnrichmentWorker)
    worker.db = FixtureDB()
    worker.profiles = []
    _, woo_data, _ = worker._fetch_sr_enrichment_data(RAW_ID, course_url=course_url)

    assert "visible_labeled_facts" not in woo_data
    assert "duration_text_raw" not in woo_data


def test_enrichment_does_not_borrow_visible_facts_from_a_neighbor_section() -> None:
    from scripts.core.enrichment_worker import _extract_visible_labeled_course_facts

    raw_html = """<html><body><main>
      <section><h1>Ciencia de Datos</h1><p>Detalles del curso sin duración ni modalidad.</p></section>
      <section><h1>Finanzas</h1><p>Duración: 12 meses</p><p>Modalidad: Presencial</p></section>
    </main></body></html>"""

    assert _extract_visible_labeled_course_facts(
        raw_html,
        "https://synthetic.example/programas/ciencia-de-datos",
    ) == {}


def test_profile_duration_regex_is_consumed_with_explicit_precedence_and_lineage() -> None:
    from scripts.core.enrichment_worker import EnrichmentWorker

    course_url = "https://synthetic.example/programas/ciencia-de-datos"
    raw_html = """<html><body><article>
      <h1>Ciencia de Datos</h1>
      <p>Duración: 12 meses</p>
      <p>Tiempo lectivo: <em>24 semanas</em></p>
    </article></body></html>"""
    source_hash = hashlib.sha256(raw_html.encode()).hexdigest()

    class FixtureDB:
        def select_pipeline_raise(self, table, **_kwargs):
            assert table == "staging_raw"
            return [{
                "metadata": "{}", "raw_html": raw_html, "url": course_url,
                "content_hash": source_hash,
            }]

    worker = EnrichmentWorker.__new__(EnrichmentWorker)
    worker.db = FixtureDB()
    worker.profiles = [{
        "institution_id": INSTITUTION_ID,
        "duration_regex": r"Tiempo lectivo:\s*<em>([^<]+)</em>",
    }]
    _, woo_data, _ = worker._fetch_sr_enrichment_data(
        RAW_ID, inst_id=INSTITUTION_ID, course_url=course_url
    )

    assert woo_data["profile_duration_text_raw"] == "24 semanas"
    assert woo_data["duration_text_raw"] == "12 meses"
    assert woo_data["duration_source"] == "visible_course_label"
    profile_trace = next(
        item for item in woo_data["extraction_trace"]
        if item.get("source") == "profile_duration_regex"
    )
    assert profile_trace["source_content_sha256"] == source_hash
    assert profile_trace["source_url_sha256"] == url_sha256(course_url)


def test_profile_duration_regex_overrides_provider_but_legacy_regex_only_fills_blank() -> None:
    from scripts.core.enrichment_worker import _apply_extracted_duration

    provider_value = {
        "duration_text": "12 meses",
        "duration_months": 12,
        "duration_hours": 1920,
    }
    profile_override = _apply_extracted_duration(
        provider_value,
        {"duration_text_raw": "24 meses", "duration_source": "profile_duration_regex"},
    )
    assert profile_override == {
        "duration_text": "24 meses",
        "duration_months": 24,
        "duration_hours": 3840,
    }

    visible_value = {
        "duration_text": "12 meses",
        "duration_months": 12,
        "duration_hours": 1920,
    }
    visible_override = _apply_extracted_duration(
        visible_value,
        {"duration_text_raw": "18 meses", "duration_source": "visible_course_label"},
    )
    assert visible_override == {
        "duration_text": "18 meses",
        "duration_months": 18,
        "duration_hours": 2880,
    }

    unsupported_override = _apply_extracted_duration(
        {"duration_text": "6 meses", "duration_months": 6, "duration_hours": 960},
        {"duration_text_raw": "24 semanas", "duration_source": "visible_course_label"},
    )
    assert unsupported_override == {
        "duration_text": "24 semanas",
        "duration_months": None,
        "duration_hours": None,
    }

    provider_kept = {
        "duration_text": "12 meses",
        "duration_months": 12,
        "duration_hours": 1920,
    }
    provider_kept_result = _apply_extracted_duration(
        provider_kept,
        {"duration_text_raw": "24 semanas", "duration_source": "legacy_duration_regex"},
    )
    assert provider_kept_result == provider_kept

    blank_filled = {"duration_text": None, "duration_months": 6, "duration_hours": 960}
    legacy_fallback = _apply_extracted_duration(
        blank_filled,
        {"duration_text_raw": "24 meses", "duration_source": "legacy_duration_regex"},
    )
    assert legacy_fallback == {
        "duration_text": "24 meses",
        "duration_months": 24,
        "duration_hours": 3840,
    }

    unsupported_legacy_fallback = _apply_extracted_duration(
        {"duration_text": None, "duration_months": 6, "duration_hours": 960},
        {"duration_text_raw": "24 semanas", "duration_source": "legacy_duration_regex"},
    )
    assert unsupported_legacy_fallback == {
        "duration_text": "24 semanas",
        "duration_months": None,
        "duration_hours": None,
    }


def test_duration_month_conversion_is_exact_and_rejects_unrepresentable_units() -> None:
    from scripts.core.enrichment_worker import EnrichmentWorker

    worker = EnrichmentWorker.__new__(EnrichmentWorker)
    assert worker._duration_months_from_text("1,5 años") == 18
    assert worker._duration_months_from_text("2 años (24 meses)") == 24
    assert worker._duration_months_from_text("1,5 meses") is None
    assert worker._duration_months_from_text("24 semanas") is None


def test_unconvertible_authoritative_duration_blocks_date_range_from_restoring_provider_months() -> None:
    from scripts.core.enrichment_worker import (
        _apply_date_range_duration_fallback,
        _apply_extracted_duration,
        _should_apply_extracted_duration,
    )

    extracted = {
        "duration_text": "6 meses",
        "duration_months": 6,
        "duration_hours": 960,
    }
    woo_data = {
        "duration_text_raw": "24 semanas",
        "duration_source": "visible_course_label",
        "date_range_start": "01/01/2026",
        "date_range_end": "01/01/2027",
    }
    authoritative_applied = _should_apply_extracted_duration(extracted, woo_data)
    _apply_extracted_duration(extracted, woo_data)
    assert authoritative_applied is True
    assert _apply_date_range_duration_fallback(
        extracted, woo_data, extracted_duration_applied=authoritative_applied
    ) == {
        "duration_text": "24 semanas",
        "duration_months": None,
        "duration_hours": None,
    }


def test_enrichment_rejects_unsafe_profile_duration_regex_before_provider() -> None:
    from scripts.core.enrichment_worker import EnrichmentWorker

    class FixtureDB:
        def select_pipeline_raise(self, table, **_kwargs):
            assert table == "staging_raw"
            return [{"metadata": "{}", "raw_html": "<p>duration</p>", "url": URL}]

    worker = EnrichmentWorker.__new__(EnrichmentWorker)
    worker.db = FixtureDB()
    worker.profiles = [{
        "institution_id": INSTITUTION_ID,
        "duration_regex": "(?=private)duration",
    }]
    with pytest.raises(InvalidControlledRun, match="duration_regex"):
        worker._fetch_sr_enrichment_data(RAW_ID, inst_id=INSTITUTION_ID, course_url=URL)


def test_worker_gate_helpers_do_not_promote_legacy_pipeline_ready_to_discovery_or_publication() -> None:
    from scripts.core import universal_harvester

    legacy_profile = {"pipeline_ready": True}
    for worker_class in (CleansingWorker, EnrichmentWorker, SyncVectorWorker):
        assert worker_class._gate_enabled(legacy_profile, "pipeline_enabled") is True
        assert worker_class._gate_enabled(legacy_profile, "discovery_enabled") is False
        assert worker_class._gate_enabled(legacy_profile, "production_enabled") is False
    harvester = object.__new__(universal_harvester.UniversalHarvester)
    harvester.profile = legacy_profile
    assert harvester._gate_enabled("pipeline_enabled") is True
    assert harvester._gate_enabled("discovery_enabled") is False
    assert harvester._gate_enabled("production_enabled") is False


def test_section_course_type_map_precedes_provider_type_and_uses_longest_path_match() -> None:
    mapping = {
        "/maestrias/": "Maestría",
        "/maestrias/analytics/": "Analytics",
    }
    assert SyncVectorWorker._resolve_profile_course_type(
        {"section_course_type_map": mapping},
        "HTTPS://SYNTHETIC.EXAMPLE/en/maestrias/analytics/programa/?utm_source=fixture#curso",
        "Curso",
    ) == "Analytics"
    assert SyncVectorWorker._resolve_profile_course_type(
        {"section_course_type_map": mapping},
        "https://synthetic.example/cursos/programa",
        "Curso",
    ) == "Curso"
    with pytest.raises(InvalidControlledRun, match="section_course_type_map"):
        SyncVectorWorker._resolve_profile_course_type(
            {"section_course_type_map": {"/maestrias/": None}},
            "https://synthetic.example/maestrias/programa",
            "Curso",
        )


def test_enrichment_does_not_reuse_cleansing_modality_across_wrong_identity(monkeypatch) -> None:
    from scripts.core import enrichment_worker

    raw = raw_row()
    marker = {
        "version": 1,
        "source": "cleansing_text",
        "value": "Presencial",
        "staging_id": RAW_ID,
        "institution_id": "00000000-0000-0000-0000-000000000099",
        "source_url_sha256": url_sha256(URL),
        "cleansed_url_sha256": url_sha256(URL),
        "source_content_sha256": CONTENT_SHA,
    }
    cleansed = {
        "id": CLEANSED_ID,
        "staging_id": RAW_ID,
        "institution_id": INSTITUTION_ID,
        "url": URL,
        "status": "pending",
        "modality": "Presencial",
        "clean_name": "Synthetic course",
        "clean_description": "synthetic",
        "metadata": {"modality_evidence": marker},
    }

    class FixtureDB:
        writes = []

        def select_pipeline_raise(self, table, **_kwargs):
            return [{**cleansed, "clean_name": "Synthetic course", "clean_description": "synthetic"}] if table == "cleansed_programs" else [raw]

        def rpc_raise(self, function, params):
            self.writes.append((function, params))
            return [{"success": True}]

    worker = enrichment_worker.EnrichmentWorker.__new__(enrichment_worker.EnrichmentWorker)
    worker.db = FixtureDB()
    worker.profiles = []
    worker.require_real_provider = True
    worker._fetch_sr_enrichment_data = lambda *_args: ({}, {}, {})
    worker._call_llm_for_pillars = lambda *_args, **_kwargs: (
        {"modality": None}, "OpenAI"
    )
    worker._merge_pre_extracted = lambda result, _pre_extracted: result
    monkeypatch.setattr(enrichment_worker, "_mark_canary_metadata", lambda metadata: metadata)

    with pytest.raises(InvalidControlledRun, match="modality provenance"):
        worker.enrich_record(cleansed)
    assert worker.db.writes == []


def test_scheduled_legacy_modality_without_evidence_stays_unverified(monkeypatch) -> None:
    """A scheduled cohort URL hash is not provenance for a legacy mode value."""
    from scripts.core import enrichment_worker

    raw = {**raw_row(), "status": "processed"}
    cleansed = {
        "id": CLEANSED_ID,
        "staging_id": RAW_ID,
        "institution_id": INSTITUTION_ID,
        "url": URL,
        "status": "pending",
        "clean_name": "Synthetic scheduled course",
        "clean_description": "synthetic",
        "modality": "Presencial",
        "metadata": {},
    }

    class FixtureDB:
        def __init__(self):
            self.writes = []

        def select_all_pipeline(self, table, **_kwargs):
            assert table == "cleansed_programs"
            return [dict(cleansed)]

        def select_pipeline_raise(self, table, **_kwargs):
            if table == "cleansed_programs":
                return [dict(cleansed)]
            if table == "staging_raw":
                return [dict(raw)]
            return []

        def select_service_raise(self, _table, **_kwargs):
            if _table == "courses":
                return [{
                    "id": "70000000-0000-0000-0000-000000000001",
                    "institution_id": INSTITUTION_ID,
                    "url": URL,
                }]
            return []

        def rpc_raise(self, function, params):
            self.writes.append((function, params))
            return [{"success": True}]

    worker = enrichment_worker.EnrichmentWorker.__new__(enrichment_worker.EnrichmentWorker)
    worker.db = FixtureDB()
    worker.profiles = []
    worker.ready_inst_ids = {INSTITUTION_ID}
    worker.require_real_provider = True
    worker._fetch_sr_enrichment_data = lambda *_args: ({}, {}, {})
    worker._call_llm_for_pillars = lambda *_args, **_kwargs: (
        {"official_name": "Synthetic scheduled course", "modality": None, "categories": []},
        "OpenAI",
    )
    worker._merge_pre_extracted = lambda result, _pre_extracted: result
    worker._ensure_canary_enriched_metadata = lambda *_args: None
    worker._verify_canary_enriched_row = lambda *_args: None
    monkeypatch.setattr(enrichment_worker, "_mark_canary_metadata", lambda metadata: metadata)

    scheduled_row = worker.get_pending_cleansed(cohort_manifest=cohort_manifest())
    assert len(scheduled_row) == 1
    assert scheduled_row[0]["_fg2_expected_url_sha256"] == url_sha256(URL)
    assert "_fg2_authorized_modality_snapshot" not in scheduled_row[0]

    assert worker.enrich_record(scheduled_row[0]) is True
    data = worker.db.writes[0][1]["p_enriched_data"][0]
    modality_provenance = data["metadata"]["field_provenance"]["modality"]
    assert data["modality"] is None
    # The SQL RPC sets the pending row state; this RPC-input test asserts the
    # NULL value/provenance that Sync consumes.
    assert modality_provenance["source"] == "unverified_cleansing_source"
    assert modality_provenance["value"] is None
    assert modality_provenance["evidence"] is None


@pytest.mark.parametrize("drift_field", ["institution_id", "url"])
def test_recovery_rejects_course_identity_drift_even_with_valid_provider_modality(
    monkeypatch, drift_field
) -> None:
    """Recovery must recheck the approved course binding before any write."""
    from scripts.core import enrichment_worker

    raw = {**raw_row(), "status": "processed"}
    course_id = "70000000-0000-0000-0000-000000000001"
    cleansed = {
        "id": CLEANSED_ID,
        "staging_id": RAW_ID,
        "institution_id": INSTITUTION_ID,
        "url": URL,
        "status": "pending",
        "clean_name": "Synthetic recovery course",
        "clean_description": "synthetic",
        "modality": None,
        "metadata": {},
        "_fg2_expected_url_sha256": url_sha256(URL),
        "_fg2_expected_raw_url_sha256": url_sha256(URL),
        "_fg2_manifest_staging_id": RAW_ID,
        "_fg2_manifest_content_sha256": CONTENT_SHA,
        "_fg2_manifest_course_id": course_id,
    }

    class FixtureDB:
        def __init__(self):
            self.writes = []
            self.current_course = {
                "id": course_id,
                "institution_id": INSTITUTION_ID,
                "url": URL,
            }

        def select_pipeline_raise(self, table, **_kwargs):
            if table == "cleansed_programs":
                return [dict(cleansed)]
            if table == "staging_raw":
                return [dict(raw)]
            return []

        def select_service_raise(self, table, **_kwargs):
            if table == "courses":
                return [dict(self.current_course)]
            return []

        def rpc_raise(self, function, params):
            self.writes.append((function, params))
            return [{"success": True}]

    worker = enrichment_worker.EnrichmentWorker.__new__(enrichment_worker.EnrichmentWorker)
    worker.db = FixtureDB()
    worker.profiles = []
    worker.require_real_provider = True
    worker._fetch_sr_enrichment_data = lambda *_args: ({}, {}, {})
    provider_calls = []

    def provider_returns_valid_modality(*_args, **_kwargs):
        provider_calls.append(True)
        # Simulate identity drift after the initial check/provider call but
        # before the mandatory pre-write revalidation.
        if drift_field == "institution_id":
            worker.db.current_course["institution_id"] = (
                "80000000-0000-0000-0000-000000000002"
            )
        else:
            worker.db.current_course["url"] = f"{URL}/different-course"
        return (
            {"official_name": "Synthetic recovery course", "modality": "Presencial", "categories": []},
            "OpenAI",
        )

    worker._call_llm_for_pillars = provider_returns_valid_modality
    worker._merge_pre_extracted = lambda result, _pre_extracted: result
    worker._ensure_canary_enriched_metadata = lambda *_args: None
    worker._verify_canary_enriched_row = lambda *_args: None
    monkeypatch.setattr(enrichment_worker, "_mark_canary_metadata", lambda metadata: metadata)

    with pytest.raises(InvalidControlledRun, match="identity changed before write"):
        worker.enrich_record(dict(cleansed))
    assert provider_calls == [True]
    assert worker.db.writes == []


@pytest.mark.parametrize("selected_source", ["canonical_url", "effective_url", "url"])
@pytest.mark.parametrize(
    "drift_field", [None, "canonical_url", "effective_url", "url", "content_hash", "institution_id"]
)
def test_enrichment_modality_revalidates_current_cleansing_identity(selected_source, drift_field):
    from scripts.shared.utils import normalize_url

    raw = {
        **raw_row(),
        "status": "processed",
        "canonical_url": "https://canonical.synthetic.example/program/final/"
        if selected_source == "canonical_url" else None,
        "effective_url": "https://redirect.synthetic.example/program/effective/"
        if selected_source != "url" else None,
    }
    selected_url = normalize_url(raw.get("canonical_url") or raw.get("effective_url") or raw["url"])
    evidence = {
        "version": 1,
        "source": "cleansing_text",
        "value": "Presencial",
        "staging_id": RAW_ID,
        "institution_id": INSTITUTION_ID,
        "source_url_sha256": url_sha256(raw["url"]),
        "cleansed_url_sha256": url_sha256(selected_url),
        "source_content_sha256": CONTENT_SHA,
    }
    cleansed = {
        "id": CLEANSED_ID,
        "staging_id": RAW_ID,
        "institution_id": INSTITUTION_ID,
        "url": selected_url,
        "status": "pending",
        "modality": "Presencial",
        "metadata": {"modality_evidence": evidence},
    }
    if drift_field:
        raw[drift_field] = {
            "canonical_url": "https://foreign.synthetic.example/program/changed",
            "effective_url": "https://redirect.synthetic.example/program/changed",
            "url": "https://synthetic.example/program/changed-original",
            "content_hash": "d" * 64,
            "institution_id": "00000000-0000-0000-0000-000000000099",
        }[drift_field]

    class FixtureDB:
        def select_pipeline_raise(self, table, **kwargs):
            row = cleansed if table == "cleansed_programs" else raw
            return [{key: row.get(key) for key in kwargs["columns"].split(",")}]

    worker = EnrichmentWorker.__new__(EnrichmentWorker)
    worker.db = FixtureDB()
    # A changed effective URL is irrelevant when a canonical URL still wins.
    should_reject = drift_field is not None and not (
        drift_field == "effective_url" and selected_source == "canonical_url"
    )
    if should_reject:
        with pytest.raises(InvalidControlledRun, match="provenance changed before write"):
            worker._resolve_modality(cleansed, None)
    else:
        assert worker._resolve_modality(cleansed, None) == (
            "Presencial", "cleansed_programs", evidence
        )


def test_enrichment_uses_reviewed_approved_lot_modality_snapshot_for_legacy_row(monkeypatch) -> None:
    from scripts.core import enrichment_worker
    from scripts.shared.utils import course_modality_sha256

    raw = {**raw_row(), "status": "processed"}
    course_id = "70000000-0000-0000-0000-000000000001"
    approved_lot_reference = "synthetic-approved-lot"
    approved_lot_sha256 = "a" * 64
    authorized_snapshot = {
        "version": 1,
        "authorization_basis": "approved_lot_exact_digest",
        "approved_lot_reference": approved_lot_reference,
        "approved_lot_sha256": approved_lot_sha256,
        "course_id": course_id,
        "staging_id": RAW_ID,
        "cleansed_id": CLEANSED_ID,
        "institution_id": INSTITUTION_ID,
        "cleansed_url_sha256": url_sha256(URL),
        "value": "Online",
        "value_sha256": course_modality_sha256("Online"),
    }
    cleansed = {
        "id": CLEANSED_ID,
        "staging_id": RAW_ID,
        "institution_id": INSTITUTION_ID,
        "url": URL,
        "status": "pending",
        "clean_name": "Synthetic course",
        "clean_description": "synthetic",
        "modality": "Online",
        "metadata": {},
        "_fg2_expected_url_sha256": url_sha256(URL),
        "_fg2_expected_raw_url_sha256": url_sha256(URL),
        "_fg2_manifest_staging_id": RAW_ID,
        "_fg2_manifest_content_sha256": CONTENT_SHA,
        "_fg2_expected_cleansed_modality_sha256": course_modality_sha256("Online"),
        "_fg2_manifest_course_id": course_id,
        "_fg2_expected_approved_lot_reference": approved_lot_reference,
        "_fg2_expected_approved_lot_sha256": approved_lot_sha256,
        "_fg2_authorized_modality_snapshot": authorized_snapshot,
    }

    class FixtureDB:
        def __init__(self):
            self.writes = []

        def select_pipeline_raise(self, table, **_kwargs):
            if table == "cleansed_programs":
                return [cleansed]
            if table == "staging_raw":
                return [raw]
            return []

        def select_service_raise(self, table, **_kwargs):
            if table == "courses":
                return [{
                    "id": course_id,
                    "institution_id": INSTITUTION_ID,
                    "url": URL,
                }]
            return []

        def rpc_raise(self, function, params):
            self.writes.append((function, params))
            return [{"success": True}]

    provider_result = {
        "official_name": "Synthetic course",
        "duration_text": "6 meses",
        "duration_months": 6,
        "total_cost_est": None,
        "requirements": [],
        "graduate_profile": None,
        "target_audience": None,
        "objectives": None,
        "benefits": None,
        "certification": None,
        "curriculum_summary": {"pilares": []},
        "modality": None,
        "primary_campus": None,
        "degree_type": "Curso",
        "start_date": None,
        "categories": ["Data"],
        "difficulty_level": None,
        "ai_summary": None,
    }
    worker = enrichment_worker.EnrichmentWorker.__new__(enrichment_worker.EnrichmentWorker)
    worker.db = FixtureDB()
    worker.profiles = []
    worker.require_real_provider = True
    worker._fetch_sr_enrichment_data = lambda *_args: ({}, {}, {})
    worker._call_llm_for_pillars = lambda *_args, **_kwargs: (dict(provider_result), "OpenAI")
    worker._merge_pre_extracted = lambda result, _pre_extracted: result
    worker._ensure_canary_enriched_metadata = lambda *_args: None
    worker._verify_canary_enriched_row = lambda *_args: None
    monkeypatch.setattr(enrichment_worker, "_mark_canary_metadata", lambda metadata: metadata)

    assert worker.enrich_record(cleansed) is True
    data = worker.db.writes[0][1]["p_enriched_data"][0]
    provenance = data["metadata"]["field_provenance"]["modality"]
    assert data["modality"] == "Remoto"
    assert provenance["source"] == "cleansed_programs"
    assert provenance["evidence"]["source"] == "approved_lot_snapshot"
    assert provenance["evidence"]["authorization_basis"] == "approved_lot_exact_digest"
    assert provenance["evidence"]["approved_lot_sha256"] == approved_lot_sha256
    assert provenance["evidence"]["cleansed_modality_sha256"] == course_modality_sha256("Online")


def test_enrichment_rejects_cleansed_modality_drift_from_recovery_lot(monkeypatch) -> None:
    from scripts.core import enrichment_worker
    from scripts.shared.utils import course_modality_sha256

    raw = {**raw_row(), "status": "processed"}
    course_id = "70000000-0000-0000-0000-000000000001"
    approved_lot_reference = "synthetic-approved-lot"
    approved_lot_sha256 = "a" * 64
    authorized_snapshot = {
        "version": 1,
        "authorization_basis": "approved_lot_exact_digest",
        "approved_lot_reference": approved_lot_reference,
        "approved_lot_sha256": approved_lot_sha256,
        "course_id": course_id,
        "staging_id": RAW_ID,
        "cleansed_id": CLEANSED_ID,
        "institution_id": INSTITUTION_ID,
        "cleansed_url_sha256": url_sha256(URL),
        "value": "Remoto",
        "value_sha256": course_modality_sha256("Remoto"),
    }
    cleansed = {
        "id": CLEANSED_ID,
        "staging_id": RAW_ID,
        "institution_id": INSTITUTION_ID,
        "url": URL,
        "status": "pending",
        "clean_name": "Synthetic course",
        "clean_description": "synthetic",
        "modality": "Remoto",
        "metadata": {},
        "_fg2_expected_url_sha256": url_sha256(URL),
        "_fg2_expected_raw_url_sha256": url_sha256(URL),
        "_fg2_manifest_staging_id": RAW_ID,
        "_fg2_manifest_content_sha256": CONTENT_SHA,
        "_fg2_expected_cleansed_modality_sha256": course_modality_sha256("Remoto"),
        "_fg2_manifest_course_id": course_id,
        "_fg2_expected_approved_lot_reference": approved_lot_reference,
        "_fg2_expected_approved_lot_sha256": approved_lot_sha256,
        "_fg2_authorized_modality_snapshot": authorized_snapshot,
    }

    class FixtureDB:
        def __init__(self):
            self.writes = []

        def select_pipeline_raise(self, table, **_kwargs):
            if table == "cleansed_programs":
                return [{**cleansed, "modality": "Presencial"}]
            return [raw]

        def select_service_raise(self, table, **_kwargs):
            if table == "courses":
                return [{
                    "id": course_id,
                    "institution_id": INSTITUTION_ID,
                    "url": URL,
                }]
            return []

        def rpc_raise(self, function, params):
            self.writes.append((function, params))
            return [{"success": True}]

    worker = enrichment_worker.EnrichmentWorker.__new__(enrichment_worker.EnrichmentWorker)
    worker.db = FixtureDB()
    worker.profiles = []
    worker.require_real_provider = True
    worker._fetch_sr_enrichment_data = lambda *_args: ({}, {}, {})
    worker._call_llm_for_pillars = lambda *_args, **_kwargs: (
        {"official_name": "Synthetic course", "modality": None, "categories": []},
        "OpenAI",
    )
    worker._merge_pre_extracted = lambda result, _pre_extracted: result
    monkeypatch.setattr(enrichment_worker, "_mark_canary_metadata", lambda metadata: metadata)

    with pytest.raises(InvalidControlledRun, match="identity changed before write"):
        worker.enrich_record(cleansed)
    assert worker.db.writes == []


def test_enrichment_rejects_authorized_modality_snapshot_for_foreign_identity() -> None:
    from scripts.core import enrichment_worker
    from scripts.shared.utils import course_modality_sha256

    worker = EnrichmentWorker.__new__(EnrichmentWorker)
    cleansed = {
        "id": CLEANSED_ID,
        "staging_id": RAW_ID,
        "institution_id": INSTITUTION_ID,
        "url": URL,
        "modality": "Presencial",
        "metadata": {},
        "_fg2_expected_url_sha256": url_sha256(URL),
        "_fg2_manifest_staging_id": RAW_ID,
        "_fg2_manifest_course_id": "70000000-0000-0000-0000-000000000001",
        "_fg2_expected_approved_lot_reference": "synthetic-approved-lot",
        "_fg2_expected_approved_lot_sha256": "a" * 64,
        "_fg2_expected_cleansed_modality_sha256": course_modality_sha256("Presencial"),
        "_fg2_authorized_modality_snapshot": {
            "version": 1,
            "authorization_basis": "approved_lot_exact_digest",
            "approved_lot_reference": "synthetic-approved-lot",
            "approved_lot_sha256": "a" * 64,
            "course_id": "70000000-0000-0000-0000-000000000099",
            "staging_id": RAW_ID,
            "cleansed_id": CLEANSED_ID,
            "institution_id": INSTITUTION_ID,
            "cleansed_url_sha256": url_sha256(URL),
            "value": "Presencial",
            "value_sha256": course_modality_sha256("Presencial"),
        },
    }

    with pytest.raises(InvalidControlledRun, match="authorized modality snapshot"):
        worker._resolve_modality(cleansed, None)


def test_sync_accepts_openai_provenance_and_preserves_nonpublic_new_course(monkeypatch) -> None:
    from scripts.core import sync_vector_worker

    class FixtureDB:
        def __init__(self):
            self.writes = []

        def select_service_raise(self, table, **_kwargs):
            return []

        def select_all_service(self, _table, **_kwargs):
            return []

        def upsert(self, table, data, **_kwargs):
            self.writes.append(("upsert", table, dict(data)))
            return [{"id": "70000000-0000-0000-0000-000000000001", "url": data["url"], **data}]

        def rpc_raise(self, function, params):
            self.writes.append(("rpc", function, params))
            return [{"success": True}]

        def patch_exact_one_raise(self, table, filters, data, expected_id):
            self.writes.append(("patch", table, dict(data)))
            return {"id": expected_id, **data}

    database = FixtureDB()
    worker = SyncVectorWorker.__new__(SyncVectorWorker)
    worker.db = database
    worker.profiles = [{
        "institution_id": INSTITUTION_ID,
        "pipeline_enabled": True,
        "pipeline_ready": True,
        "noise_patterns": [],
        "field_defaults": {"mode": "Presencial"},
        "section_course_type_map": {"/program/": "Programa configurado"},
    }]
    worker.ready_inst_ids = {INSTITUTION_ID}
    worker.default_noise_patterns = []
    worker._fg2_course_inventory = None
    monkeypatch.setattr(sync_vector_worker, "is_safe_public_url", lambda _url: True)
    mapped_url = "HTTPS://SYNTHETIC.EXAMPLE/en/program/analytics/course/?utm_source=fixture#details"

    assert worker.sync_to_production({
        "id": ENRICHED_ID,
        "institution_id": INSTITUTION_ID,
        "url": mapped_url,
        "status": "pending",
        "official_name": "Synthetic OpenAI course",
        "provider_used": "OpenAI",
        "is_mock_data": False,
        "degree_type": "Curso",
        "duration_months": 6,
        "categories": ["Data"],
    }) is True

    course_write = next(payload for operation, table, payload in database.writes if operation == "upsert" and table == "courses")
    assert course_write["provider_used"] == "OpenAI"
    assert course_write["is_mock_data"] is False
    assert course_write["is_active"] is False
    assert course_write["mode"] == "Presencial"  # legacy rows retain configured fallback
    assert course_write["course_type"] == "Programa configurado"
    assert course_write["url"] == mapped_url  # normalize only for map matching; preserve source identity


@pytest.mark.parametrize("modality_source", ["unavailable", "unverified_cleansing_source", "unrecognized_source"])
def test_sync_keeps_unresolved_modality_pending_despite_profile_defaults(monkeypatch, modality_source) -> None:
    from scripts.core import sync_vector_worker

    class FixtureDB:
        def __init__(self):
            self.writes = []

        def select_service_raise(self, _table, **_kwargs):
            return []

        def select_all_service(self, _table, **_kwargs):
            return []

        def upsert(self, table, data, **_kwargs):
            self.writes.append(("upsert", table, dict(data)))
            return [{"id": "70000000-0000-0000-0000-000000000002", "url": data["url"], **data}]

        def rpc_raise(self, function, params):
            self.writes.append(("rpc", function, params))
            return [{"success": True}]

        def patch_exact_one_raise(self, table, filters, data, expected_id):
            self.writes.append(("patch", table, dict(data)))
            return {"id": expected_id, **data}

    database = FixtureDB()
    worker = SyncVectorWorker.__new__(SyncVectorWorker)
    worker.db = database
    worker.profiles = [{
        "institution_id": INSTITUTION_ID,
        "pipeline_enabled": True,
        "production_enabled": False,
        "noise_patterns": [],
        "field_defaults": {"mode": "Presencial"},
        "section_mode_map": {"/": "Híbrido"},
    }]
    worker.ready_inst_ids = {INSTITUTION_ID}
    worker.default_noise_patterns = []
    worker._fg2_course_inventory = None
    worker._verify_canary_course_marker = lambda _url: None
    monkeypatch.setattr(sync_vector_worker, "is_safe_public_url", lambda _url: True)

    assert worker.sync_to_production({
        "id": ENRICHED_ID,
        "institution_id": INSTITUTION_ID,
        "url": URL,
        "status": "pending",
        "official_name": "Synthetic course",
        "provider_used": "OpenAI",
        "is_mock_data": False,
        "degree_type": "Curso",
        "duration_text": "6 meses",
        "duration_months": 6,
        "categories": ["Data"],
        "modality": None,
        "metadata": {"field_provenance": {"modality": {"source": modality_source, "value": None}}},
    }) is True

    course_write = next(
        payload for operation, table, payload in database.writes
        if operation == "upsert" and table == "courses"
    )
    assert course_write["mode"] is None
    quality_call = next(
        params for operation, function, params in database.writes
        if operation == "rpc" and function == "h2_update_course_quality"
    )
    assert "mode" in quality_call["p_missing_fields"]


def test_controlled_enrichment_rejects_mock_provider_name() -> None:
    worker = EnrichmentWorker.__new__(EnrichmentWorker)
    worker._mock_only = False
    worker.require_real_provider = True

    class MockNamedProvider:
        @staticmethod
        def call_with_fallback(_prompt, _clean_fn, validate_fn=None):
            return ({"official_name": "Synthetic program"}, "smart-mock")

    worker.orchestrator = MockNamedProvider()

    with pytest.raises(ControlledEnrichmentUnavailable):
        worker._call_llm_for_pillars("Synthetic program", "Synthetic description")


@pytest.mark.parametrize(
    "cloudflare_payload",
    ["{}", "[]", '{"official_name":"X","duration_months":"six"}',
     '{"official_name":"X","unexpected":"field"}'],
)
def test_invalid_provider_schema_aborts_controlled_enrichment_before_writes(
    cloudflare_payload: str,
) -> None:
    import logging

    from scripts.core import enrichment_worker

    class FixtureDB:
        def __init__(self):
            self.writes = []

        def rpc_raise(self, function, _params):
            self.writes.append(function)
            return [{"success": True}]

    worker = EnrichmentWorker.__new__(EnrichmentWorker)
    worker.db = FixtureDB()
    worker.require_real_provider = True
    worker._mock_only = False
    worker.profiles = []
    worker._fetch_sr_enrichment_data = lambda *_args: ({}, {}, {})
    providers = [
        enrichment_worker.LLMProvider("OpenAI", lambda _prompt: "{}", lambda: True),
        enrichment_worker.LLMProvider(
            "Cloudflare", lambda _prompt: cloudflare_payload, lambda: True
        ),
    ]
    worker.orchestrator = enrichment_worker.ProviderOrchestrator(
        providers, logging.getLogger("fg2-invalid-provider-schema-test")
    )
    worker.orchestrator.run_health_checks()

    with pytest.raises(ControlledEnrichmentUnavailable):
        worker.enrich_record({
            "id": CLEANSED_ID,
            "staging_id": None,
            "institution_id": INSTITUTION_ID,
            "url": URL,
            "clean_name": "Synthetic course",
            "clean_description": "Synthetic description",
        })

    assert worker.db.writes == []


@pytest.mark.parametrize('defect', [
    None, 'missing_reason', 'unknown_reason', 'reason_mismatch', 'content_drift',
    'owner_drift', 'url_drift', 'historical_discarded',
])
def test_sync_accepts_only_current_exact_terminal_cleansing_rejection_without_course(defect):
    raw={**raw_row(),'status':'discarded','discard_reason':'name_too_short',
         'metadata':{'discard_reason':'name_too_short'}}
    if defect=='missing_reason':
        raw['metadata']={}
        raw['discard_reason']=None
    elif defect=='unknown_reason':
        raw['discard_reason']='discarded_by_operator'
        raw['metadata']={'discard_reason':'discarded_by_operator'}
    elif defect=='reason_mismatch':
        raw['metadata']={'discard_reason':'soft_404_detected'}
    elif defect=='content_drift':
        raw['content_hash']='f'*64
    elif defect=='owner_drift':
        raw['institution_id']='00000000-0000-0000-0000-000000000002'
    elif defect=='url_drift':
        raw['url']=URL+'/changed'
    database=SelectAdapter({'staging_raw':[raw], 'cleansed_programs':[], 'enriched_programs':[]})
    worker=SyncVectorWorker.__new__(SyncVectorWorker);worker.db=database;worker.ready_inst_ids={INSTITUTION_ID}
    payload=cohort_manifest().payload
    entry=payload['entries'][0]
    entry.update(kind='new_discovery',course_id=None)
    payload['discovery_rows']=[{
        'institution_id':INSTITUTION_ID,'staging_id':RAW_ID,'url_sha256':url_sha256(URL),
        'initial_status':'discovered','kind':'new_discovery','course_id':None,
    }]
    if defect=='historical_discarded':
        payload['discovery_rows']=[]
    manifest=FG2CohortManifest.from_payload(payload)
    if defect:
        with pytest.raises(InvalidControlledRun,match='terminal cleansing rejection'):
            worker.get_pending_enriched(cohort_manifest=manifest)
    else:
        assert worker.get_pending_enriched(cohort_manifest=manifest)==[]
        assert not any(table=='courses' for table,_ in database.calls)
    assert database.writes==[]
    assert not any(table=='enriched_programs' for table,_ in database.calls)


@pytest.mark.parametrize('non_temporal',[
    'Capacitación recomendada: Excel 2019 Básico – Intermedio.',
    'Interpretación estándar ISO/IEC 27001:2022',
    'Requisitos técnicos: Ms Office 2016 o superior',
])
def test_course_validity_does_not_join_classes_to_distant_product_year(non_temporal):
    from datetime import date
    from scripts.core.cleansing_worker import aggressive_html_clean,detect_obsolete_dates
    markup='<main><h2>Clases virtuales en vivo</h2><p>Fecha de inicio:</p><p>11 de Diciembre, 2026</p><h2>Requisitos</h2><p>'+non_temporal+'</p></main>'
    assert detect_obsolete_dates(aggressive_html_clean(markup),today=date(2026,12,4)) is None


@pytest.mark.parametrize('text,url,name',[
    ('Inicio de clases: 15 de mayo de 2024','',''),
    ('Fecha de inicio:\n2024-05-15','',''),
    ('Admisión: 2024','',''),
    ('','','Curso — Edición 2024'),
    ('','https://course.example/edicion-2024/programa',''),
    ('','https://course.example/inicio-2024-05-15/programa',''),
])
def test_course_validity_keeps_explicit_expired_offerings_rejected(text,url,name):
    from datetime import date
    from scripts.core.cleansing_worker import detect_obsolete_dates
    assert detect_obsolete_dates(text,url,name,today=date(2026,12,4)) is not None


@pytest.mark.parametrize('text,url,name',[
    ('Fecha de inicio:\n11 de Diciembre, 2026','',''),
    ('Inicio de clases\n30 DE MARZO DE 2027','',''),
    ('Inicio: 15 de noviembre de 2026','',''),
    ('Inicio de clases: 2027\nProfesor premiado en 2004 y 2019','',''),
    ('Clases virtuales\nRequisitos: Office 2016','',''),
    ('Contenido: ISO/IEC 27001:2022','https://course.example/iso-27001-2022','ISO 27001:2022'),
    ('Requisitos: Excel 2019','https://course.example/excel-2019','Excel 2019'),
    ('Inicio:\nInformación pendiente\nRequisitos técnicos\n2016','',''),
    ('Edición 2024\nInicio de clases: agosto de 2027','',''),
    ('Biografía: inició su carrera en 2004. Copyright 2019','',''),
])
def test_course_validity_requires_temporal_evidence_and_accepts_current_offer(text,url,name):
    from datetime import date
    from scripts.core.cleansing_worker import detect_obsolete_dates
    assert detect_obsolete_dates(text,url,name,today=date(2026,12,4)) is None


def test_explicit_start_year_is_not_rolled_to_future_and_clock_is_injected():
    from datetime import date
    from scripts.shared.utils import parse_start_date
    from scripts.core.cleansing_worker import detect_expired_start_date
    assert parse_start_date('15 de mayo de 2024',today=date(2026,12,4)) == (date(2024,5,15),True)
    assert parse_start_date('15 de mayo',today=date(2026,12,4)) == (date(2027,5,15),False)
    assert detect_expired_start_date('Fecha de inicio: 15 de mayo de 2024',today=date(2026,12,4))[1] is not None
    assert detect_expired_start_date('Fecha de inicio: 11 de Diciembre, 2026',today=date(2026,12,4)) == ('11 de Diciembre, 2026',None)


@pytest.mark.parametrize('date_text,expected',[
    ('2026-08-01',True),('2026-09-05',False),('2026-12-04',False),
    ('15/05/2024',True),('30 de marzo de 2027',False),('Abril 2024',True),
])
def test_course_temporal_dates_preserve_ninety_day_grace(date_text,expected):
    from datetime import date
    from scripts.shared.utils import parse_start_date
    from scripts.core.cleansing_worker import detect_obsolete_dates
    parsed,expired=parse_start_date(date_text,today=date(2026,12,4))
    assert parsed is not None and expired==expected
    assert bool(detect_obsolete_dates('Inicio: '+date_text,today=date(2026,12,4)))==expected


@pytest.mark.parametrize('markup',[
    '<footer>Inicio: enero 2004</footer><main><p>Inicio de clases</p><p>Agosto de 2027</p></main>',
    '<main><h2>Requisitos</h2><p>Office 2016 o superior</p><dl><dt>Inicio de clases:</dt><dd>30 de marzo de 2027</dd></dl></main>',
    '<main><h2>Docentes</h2><p>Premio Nacional 2004; trayectoria desde 2005.</p><h2>Inicio de clases</h2><p>Agosto de 2027</p></main>',
    '<main><p>Clases en vivo</p><section><h2>Requisitos</h2><p>2016</p></section></main>',
])
def test_course_temporal_labels_respect_html_boundaries_and_non_temporal_sections(markup):
    from datetime import date
    from scripts.core.cleansing_worker import aggressive_html_clean,detect_obsolete_dates
    assert detect_obsolete_dates(aggressive_html_clean(markup),today=date(2026,12,4)) is None


def test_course_url_explicit_past_date_in_current_year_remains_expired():
    from datetime import date
    from scripts.core.cleansing_worker import detect_obsolete_dates
    assert detect_obsolete_dates('',url='https://course.example/inicio-2026-01-01/program',today=date(2026,12,4))


@pytest.mark.parametrize("label", ["Edición", "Vencimiento", "Semestre", "Cohorte", "Admisión", "Convocatoria", "Ciclo"])
def test_offer_temporal_context_is_not_persisted_as_course_start_date(label):
    from datetime import date
    from scripts.core.cleansing_worker import detect_expired_start_date, detect_obsolete_dates
    text = label + ": agosto de 2027"
    assert detect_obsolete_dates(text, today=date(2026, 12, 4)) is None
    assert detect_expired_start_date(text, today=date(2026, 12, 4)) == (None, None)
    assert detect_expired_start_date(text + "\nInicio de clases: 11 de diciembre de 2026", today=date(2026, 12, 4)) == ("11 de diciembre de 2026", None)


@pytest.mark.parametrize('own_date,related_date,expected,discarded', [
    ('15 de mayo de 2024', 'agosto de 2027', None, True),
    ('agosto de 2027', '15 de mayo de 2024', 'agosto de 2027', False),
    (None, 'agosto de 2027', None, False),
])
def test_current_course_temporal_metadata_never_uses_related_card(monkeypatch, own_date, related_date, expected, discarded):
    from datetime import datetime
    from scripts.core import cleansing_worker

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 4, 12)

    monkeypatch.setattr(cleansing_worker, 'datetime', Clock)
    own = '<p>Inicio: ' + own_date + '</p>' if own_date else '<p>Consultar disponibilidad</p>'
    markup = ('<main><article><h1>Curso principal de datos</h1>' + own + '</article>'
              '<section class="related-courses"><h2>Otros cursos</h2><article>'
              '<h3>Curso distinto de redes</h3><p>Inicio: ' + related_date + '</p></article></section></main>')
    database = SelectAdapter({})
    worker = CleansingWorker(db_client=database)
    worker.is_invalid_course = lambda *_args, **_kwargs: None
    worker.is_hub_page = lambda *_args: False
    result = worker.process_batch([{**raw_row(), 'raw_html': markup, 'raw_name': 'Curso principal de datos'}])
    if discarded:
        assert result == 0 and database.rpc_calls == []
        assert database.writes[0][2]['status'] == 'discarded'
        assert '2024' in database.writes[0][2]['metadata']['discard_reason']
    else:
        assert result == 1
        item = database.rpc_calls[0][1]['p_cleansed_data'][0]
        assert item['metadata']['regex_start_date'] == expected
        assert 'Curso distinto de redes' in item['clean_description']  # educational channel unchanged


@pytest.mark.parametrize('markup,name,url,expected,discarded,scope', [
    ('<main><section><article><h3>Curso ajeno</h3><p>Inicio: agosto de 2027</p></article></section><article><h1>Curso principal de datos</h1><p>Inicio: mayo de 2024</p></article></main>', 'Curso principal de datos', URL, None, True, None),
    ('<main><h1>Curso principal de datos</h1><section><h2>Cohorte anterior</h2><p>Inicio: mayo de 2024</p></section><section><h2>Cohorte nueva</h2><dl><dt>Inicio de clases</dt><dd>agosto de 2027</dd></dl></section><article><h3>Curso ajeno</h3><p>Inicio: agosto de 2029</p></article></main>', 'Curso principal de datos', URL, 'agosto de 2027', False, 'current_course_outline'),
    ('<main><article><h1>Curso principal de datos</h1></article><section><h2>Inicio de clases</h2><p>Inicio:</p><p>11 de diciembre de 2026</p></section><article><h3>Curso ajeno</h3><p>Inicio: agosto de 2029</p></article></main>', 'Curso principal de datos', URL, '11 de diciembre de 2026', False, 'current_course_outline'),
    ('<main><h1>Curso principal de datos</h1><p>Inicio: mayo de 2024</p><div><a href="/program/other">Curso ajeno</a><p>Inicio: agosto de 2029</p></div></main>', 'Curso principal de datos', URL, None, True, None),
    ('<main><div><a href="/program/other">Curso ajeno</a><p>Inicio: agosto de 2029</p></div><h1>Curso principal de datos</h1><p>Inicio: agosto de 2027</p></main>', 'Curso principal de datos', URL, 'agosto de 2027', False, 'current_course_outline'),
    ('<main><h1>Curso principal de datos</h1><div><a href="/brochure.pdf">Curso ajeno: folleto comparativo</a><p>Inicio: agosto de 2027</p></div></main>', 'Curso principal de datos', URL, 'agosto de 2027', False, 'current_course_outline'),
    ('<main><h1>Curso principal de datos</h1><div><a download href="/brochure">Curso ajeno: folleto comparativo</a><p>Inicio: agosto de 2027</p></div></main>', 'Curso principal de datos', URL, 'agosto de 2027', False, 'current_course_outline'),
    ('<main><h1>Curso principal de datos</h1><div><a href="/download-form">Download Form</a><p>Inicio: mayo de 2024</p></div></main>', 'Curso principal de datos', URL, None, True, None),
    ('<main><h1>Curso principal de datos</h1><div><a href="/course/alias">Curso principal de datos</a><p>Inicio: mayo de 2024</p></div></main>', 'Curso principal de datos', URL, None, True, None),
    ('<main><h1>Curso principal de datos</h1><div><a href="/course/alias">Curso principal de datos</a><p>Inicio: agosto de 2027</p></div><article><h3>Curso ajeno</h3><p>Inicio: agosto de 2029</p></article></main>', 'Curso principal de datos', URL, 'agosto de 2027', False, 'current_course_outline'),
    ('<main><h1>Curso principal de datos</h1><div><a href="/admissions">Postula aquí</a><p>Inicio: mayo de 2024</p></div></main>', 'Curso principal de datos', URL, None, True, None),
    ('<main><h1>Curso principal de datos</h1><div><a href="/contact">Solicita información</a><p>Inicio: mayo de 2024</p></div></main>', 'Curso principal de datos', URL, None, True, None),
    ('<main><h1>Curso principal de datos</h1><div><a href="/download?id=brochure">Descargar folleto</a><p>Curso ajeno: solo comparación</p><p>Inicio: agosto de 2027</p></div></main>', 'Curso principal de datos', URL, 'agosto de 2027', False, 'current_course_outline'),
    ('<main><h1>Curso principal de datos</h1><div><a href="/course/data-science">Data Science</a><p>Inicio: agosto de 2029</p></div><p>Curso ajeno excluido</p><p>Inicio: agosto de 2027</p></main>', 'Curso principal de datos', URL, 'agosto de 2027', False, 'current_course_outline'),
    ('<main><h1>Curso principal de datos</h1><p>Inicio: mayo de 2024</p><div><h3>Curso ajeno</h3><h4>Inicio de clases</h4><p>agosto de 2029</p></div></main>', 'Curso principal de datos', URL, None, True, None),
    ('<main><div><h3>Curso ajeno</h3><h4>Inicio de clases</h4><p>agosto de 2029</p></div><h1>Curso principal de datos</h1><p>Inicio: mayo de 2024</p></main>', 'Curso principal de datos', URL, None, True, None),
    ('<main><h1>Curso principal de datos</h1><p>Inicio: agosto de 2027</p><div><h3>Curso ajeno</h3><h4>Inicio de clases</h4><p>agosto de 2029</p></div></main>', 'Curso principal de datos', URL, 'agosto de 2027', False, 'current_course_outline'),
    ('<main><h1>Curso principal de datos</h1><article><h3>MODALIDAD: VIRTUAL</h3><p>Inicio: agosto de 2027</p><div><h4>Curso ajeno</h4><h5>Inicio de clases</h5><p>agosto de 2029</p></div></article></main>', 'Curso principal de datos', URL, 'agosto de 2027', False, 'current_course_outline'),
    ('<main><h1>Curso principal de datos</h1><p>Inicio: mayo de 2024</p><div><h3>Curso ajeno</h3><p>Inicio: agosto de 2029</p></div></main>', 'Curso principal de datos', URL, None, True, None),
    ('<main><h1>Curso principal de datos</h1><p>Inicio: agosto de 2027</p><div><h3>Curso ajeno</h3><p>Inicio: agosto de 2029</p></div></main>', 'Curso principal de datos', URL, 'agosto de 2027', False, 'current_course_outline'),
    ('<main><h1>Curso principal de datos</h1><p>Inicio: agosto de 2027</p><div><h3><a href="/program/other">Curso ajeno</a></h3><p>Inicio: agosto de 2029</p></div></main>', 'Curso principal de datos', URL, 'agosto de 2027', False, 'current_course_outline'),
    ('<main><h1>Curso principal de datos</h1><p>Inicio: mayo de 2024</p><div><h3><a href="/program/other">Curso ajeno</a></h3><p>Inicio: agosto de 2029</p></div></main>', 'Curso principal de datos', URL, None, True, None),
    ('<main><h1>Curso principal de datos</h1><p>Inicio: 15 de noviembre de 2026</p><article><h3>Curso ajeno</h3><p>Inicio: mayo de 2024</p></article></main>', 'Curso principal de datos', URL, '15 de noviembre de 2026', False, 'current_course_outline'),
    ('<main><section><h2>Otros cursos</h2><article><h3>Curso ajeno</h3><p>Inicio: agosto de 2027</p></article></section></main>', 'Curso de datos Edición 2024', 'https://synthetic.example/edicion-2024', None, True, None),
    ('<main><article><h1>Curso ajeno uno</h1><p>Inicio: agosto de 2027</p></article><article><h1>Curso ajeno dos</h1><p>Inicio: agosto de 2029</p></article></main>', 'Curso principal de datos', URL, None, False, 'ambiguous_course_identity'),
    ('<main><article><h1>Curso principal de datos</h1><p>Sin fecha acreditada</p></article><article><h1>Curso ajeno</h1><p>Inicio: agosto de 2027</p></article></main>', 'Curso principal de datos', URL, None, False, 'current_course_outline'),
])
def test_course_outline_binds_dates_before_metadata_persistence(monkeypatch, markup, name, url, expected, discarded, scope):
    from datetime import datetime
    from scripts.core import cleansing_worker

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 4, 12)

    monkeypatch.setattr(cleansing_worker, 'datetime', Clock)
    database = SelectAdapter({})
    worker = CleansingWorker(db_client=database)
    worker.is_invalid_course = lambda *_args, **_kwargs: None
    worker.is_hub_page = lambda *_args: False
    result = worker.process_batch([{**raw_row(), 'url': url, 'raw_html': markup, 'raw_name': name}])
    if discarded:
        assert result == 0 and database.rpc_calls == []
        assert database.writes[0][2]['status'] == 'discarded'
        assert '2024' in database.writes[0][2]['metadata']['discard_reason']
    else:
        assert result == 1
        item = database.rpc_calls[0][1]['p_cleansed_data'][0]
        assert item['metadata']['regex_start_date'] == expected
        assert item['metadata']['temporal_scope'] == [scope]
        assert 'Curso ajeno' in item['clean_description']


@pytest.mark.parametrize('own_date,foreign_first', [('mayo de 2024',False),('mayo de 2024',True),('agosto de 2027',False)])
def test_unlinked_div_h1_is_a_separate_course_not_a_date_fallback(own_date,foreign_first):
    from datetime import date
    from scripts.core.cleansing_worker import course_temporal_context,detect_expired_start_date,detect_obsolete_dates
    own='<article><h1>Curso principal de datos</h1><p>Inicio: '+own_date+'</p></article>'
    foreign='<div><h1>Curso distinto de redes</h1><p>Inicio: agosto de 2029</p></div>'
    markup='<main>'+((foreign+own) if foreign_first else (own+foreign))+'</main>'
    text,scope=course_temporal_context(markup,url=URL,name='Curso principal de datos')
    assert scope=='current_course_outline' and '2029' not in text
    expired=own_date=='mayo de 2024'
    assert bool(detect_obsolete_dates(text,today=date(2026,12,4)))==expired
    start,error=detect_expired_start_date(text,today=date(2026,12,4))
    assert (start is None and error) if expired else (start=='agosto de 2027' and error is None)


def test_course_article_inherits_only_unambiguous_current_main_outline():
    from scripts.core.cleansing_worker import course_temporal_context
    own='<article><h3>MODALIDAD: SEMIPRESENCIAL</h3><p>Inicio de clases: agosto de 2027</p></article>'
    h1='<h1>Curso principal de datos</h1>'
    text,scope=course_temporal_context('<main>'+h1+own+'</main>',url=URL,name='Curso principal de datos')
    assert 'agosto de 2027' in text and scope=='current_course_outline'
    other='<article><h3>PRECIO: consultar</h3><p>Inicio: agosto de 2029</p></article>'
    text,scope=course_temporal_context('<main>'+h1+own+other+'</main>',url=URL,name='Curso principal de datos')
    assert '2027' not in text and '2029' not in text
    assert scope=='ambiguous_course_blocks_excluded'
    text,_=course_temporal_context('<main>'+h1+'<section><h2>Otros cursos</h2>'+own+'</section></main>',url=URL,name='Curso principal de datos')
    assert '2027' not in text


def test_unique_h1_conflicting_with_staging_name_does_not_supply_start_date():
    from scripts.core.cleansing_worker import course_temporal_context
    text,scope=course_temporal_context('<main><h1>Curso distinto de redes</h1><p>Inicio: agosto de 2027</p></main>',url=URL,name='Curso principal de datos')
    assert text=='' and scope=='ambiguous_course_identity'


@pytest.mark.parametrize(
    "case",
    ["valid", "preserved", "missing", "duplicate", "duplicate_old", "extra_old", "old_last", "foreign", "unknown", "pending_old"],
)
def test_sync_selects_only_manifest_canonical_descendant(case):
    canonical = "https://synthetic.example/program/canonical/"
    payload = dict(cohort_manifest().payload)
    payload["entries"] = [dict(payload["entries"][0], cleansed_url_sha256=url_sha256(canonical))]
    manifest = FG2CohortManifest.from_payload(payload)
    history = {
        "id": "90000000-0000-0000-0000-000000000001",
        "staging_id": RAW_ID, "institution_id": INSTITUTION_ID,
        "url": URL, "status": "enriched",
    }
    current = {**history, "id": CLEANSED_ID, "url": canonical}
    rows = [current] if case in {"valid", "duplicate"} else [history, current]
    if case == "preserved":
        rows = [{**history, "id": CLEANSED_ID, "canonical_url": canonical}]
    elif case == "old_last":
        rows.reverse()
    if case == "missing":
        rows.pop()
    elif case == "duplicate":
        rows.append({**current, "id": "90000000-0000-0000-0000-000000000002"})
    elif case == "duplicate_old":
        rows.append({**history, "id": "90000000-0000-0000-0000-000000000002"})
    elif case == "foreign":
        history["institution_id"] = "90000000-0000-0000-0000-000000000003"
    elif case == "unknown":
        history["url"] = "https://synthetic.example/unbound/"
    elif case == "pending_old":
        history["status"] = "pending"
    database = SelectAdapter({
        "cleansed_programs": rows,
        "enriched_programs": [{
            "id": ENRICHED_ID, "cleansed_id": CLEANSED_ID,
            "institution_id": INSTITUTION_ID, "url": URL if case == "preserved" else canonical, "status": "pending",
        }],
    })
    worker = SyncVectorWorker.__new__(SyncVectorWorker)
    worker.db = database
    worker.ready_inst_ids = {INSTITUTION_ID}
    if case in {"valid", "preserved"}:
        selected = worker.get_pending_enriched(cohort_manifest=manifest)
        assert [row["cleansed_id"] for row in selected] == [CLEANSED_ID]
        assert all(history["id"] not in filters for table, filters in database.calls
                   if table == "enriched_programs")
    else:
        with pytest.raises(InvalidControlledRun):
            worker.get_pending_enriched(cohort_manifest=manifest)
    assert database.writes == []


@pytest.mark.parametrize("stage", ["enrichment", "sync"])
@pytest.mark.parametrize("changed", ["url", "canonical_url"])
def test_recovery_literal_url_keeps_exact_and_semantic_guards(stage, changed):
    payload = dict(cohort_manifest().payload)
    entry = dict(payload["entries"][0], cleansed_url_sha256=url_sha256(URL))
    manifest = FG2CohortManifest.from_payload(dict(payload, entries=[entry]))
    base = {"institution_id": INSTITUTION_ID, "url": URL}
    clean = dict(base, id=CLEANSED_ID, staging_id=RAW_ID, canonical_url=URL,
                 status="pending" if stage == "enrichment" else "enriched")
    db = SelectAdapter({
        "staging_raw": [dict(base, id=RAW_ID, status="processed", content_hash=CONTENT_SHA)],
        "cleansed_programs": [clean],
        "enriched_programs": [dict(base, id=ENRICHED_ID, cleansed_id=CLEANSED_ID, status="pending")],
        "courses": [dict(base, id=entry["course_id"])],
    })
    cls = EnrichmentWorker if stage == "enrichment" else SyncVectorWorker
    worker = cls.__new__(cls)
    worker.db = db
    worker.ready_inst_ids = {INSTITUTION_ID}
    select = worker.get_pending_cleansed if stage == "enrichment" else worker.get_pending_enriched
    record, = select(cohort_manifest=manifest)
    worker._verify_fg2_manifest_url_identity(record)
    clean[changed] = URL + ("/" if changed == "url" else "-foreign")
    with pytest.raises(InvalidControlledRun, match="URL identity changed"):
        worker._verify_fg2_manifest_url_identity(record)
    assert not db.writes and not db.rpc_calls
