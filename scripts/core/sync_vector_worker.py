import os
import json
import logging
import sys
import re
import requests
from datetime import datetime, timezone
from typing import List
from urllib.parse import quote, urlparse
from uuid import uuid4
from dotenv import load_dotenv

try:
    import regex as safe_regex
except ImportError:
    safe_regex = None

# Add the parent directory to sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from shared.utils import (
    slugify,
    setup_lima_logging,
    TimeGuard,
    parse_start_date,
    normalize_url,
    normalize_course_modality,
)
from shared.db_client import get_db_client
from scripts.core.fg2_bounded_run import (
    FG2CohortManifest,
    InvalidControlledRun,
    profile_gate_enabled,
    course_identity_url,
    cleansed_url_sha256_for_record,
    require_manifest_sha256,
    reviewed_exact_progress_missing,
    scheduled_alias_course_binding,
    scheduled_alias_content_sha256,
    scheduled_alias_editorial_transition_hashes,
    build_scheduled_alias_transition_receipt,
    _SCHEDULED_ALIAS_CONTENT_FIELDS,
    stable_json_sha256,
    verified_current_terminal_cleansing_exclusion,
    url_sha256,
    uuid_in_filter,
)
from shared.editorial_contract import CONTRACT_VERSION, canonical_quality_hash, compute_editorial_state
from shared.enrichment_values import curriculum_summary_to_text
from integrity_ping import is_safe_public_url
from shared.roi_engine import (
    compute_roi,
    duration_months_to_hours,
    infer_seniority,
    lookup_market_salary_service as lookup_market_salary,
)

# Setup logging
load_dotenv()
logger = setup_lima_logging("SyncVectorWorker")
CANARY_PROVIDER_MARKERS = (
    ("F10_PRODUCTION_CANARY_RUN_ID", "f10-production-canary"),
    ("F99_CERTIFICATION_CANARY_RUN_ID", "f99-certification-canary"),
)
REAL_ENRICHMENT_PROVIDERS = frozenset({"deepseek", "cloudflare", "openai"})
_SCHEDULED_ALIAS_TRANSITION_FAILURE_CODES = {
    "sync scheduled alias pre-lineage is missing": "pre_lineage_missing",
    "sync scheduled alias pre-lineage is ambiguous": "pre_lineage_ambiguous",
    "sync scheduled alias Cleansed lineage is ambiguous": "cleansed_lineage_ambiguous",
    "sync scheduled alias Enriched lineage is ambiguous": "enriched_lineage_ambiguous",
    "sync scheduled alias owner or lineage changed": "owner_or_lineage_changed",
    "sync scheduled alias downstream identity changed": "downstream_identity_changed",
    "sync scheduled alias continuation state is malformed": "continuation_state_malformed",
    "sync scheduled alias continuation run binding changed": "continuation_run_binding_changed",
    "sync scheduled alias transition state is malformed": "transition_state_malformed",
    "sync scheduled alias transition already differs": "transition_receipt_conflict",
    "sync scheduled alias continuation token is missing": "continuation_token_missing",
    "sync scheduled alias transition CAS did not persist": "transition_cas_failed",
    "scheduled alias transition source resolution is invalid": "source_resolution_invalid",
    "scheduled alias transition source binding is malformed": "source_binding_malformed",
    "scheduled alias transition pre-lineage digest changed": "pre_lineage_digest_changed",
    "scheduled alias transition decision binding is malformed": "decision_binding_malformed",
    "scheduled alias transition lineage is malformed": "lineage_malformed",
    "scheduled alias transition lineage fields are malformed": "lineage_fields_malformed",
    "scheduled alias transition lineage identity is invalid": "lineage_identity_invalid",
    "scheduled alias transition staging inventory changed": "staging_inventory_changed",
    "scheduled alias transition owner, URL, or lineage changed": "owner_url_or_lineage_changed",
    "scheduled alias ignored lineage changed": "ignored_lineage_changed",
    "scheduled alias transition selected course changed": "selected_course_changed",
    "scheduled alias transition protected editorial state changed": "protected_editorial_state_changed",
    "scheduled alias transition is not terminal through Sync": "not_terminal_through_sync",
}


def _active_canary_provider_marker():
    for variable_name, marker_prefix in CANARY_PROVIDER_MARKERS:
        run_id = os.getenv(variable_name, "").strip()
        if run_id:
            return marker_prefix, run_id
    return None, None


def _mark_canary_provider(provider_used):
    marker_prefix, run_id = _active_canary_provider_marker()
    if not marker_prefix or not run_id:
        return provider_used
    return f"{provider_used}|{marker_prefix}:{run_id}"

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

# Supabase credentials are now handled by db_client

class SyncVectorWorker:
    def __init__(self):
        self.db = get_db_client()
        self._fg2_course_inventory = None
        self.profiles = self._load_profiles()
        # Fase 100: pipeline_enabled supersedes pipeline_ready, with temporary fallback.
        self.ready_inst_ids = {
            str(p['institution_id']) for p in self.profiles
            if isinstance(p, dict) and self._gate_enabled(p, 'pipeline_enabled')
        }
        # Fase 79C: Noise patterns cargados desde DB con fallback hardcodeado.
        # NOTA: Ya no se cargan globalmente — se obtienen por institución vía
        # _get_noise_patterns_for_inst() para que patrones de una institución
        # no afecten a otras.
        self.default_noise_patterns = [
            re.compile(r'agradecimiento', re.IGNORECASE),
            re.compile(r'thank.?\s*you', re.IGNORECASE),
            re.compile(r'^https?://[^/]+/?$'),
            re.compile(r'/facultad-de-[^/]+/?$'),
            re.compile(r'matr[ií]cul', re.IGNORECASE),
            re.compile(r'inscr[ií]b', re.IGNORECASE),
        ]

    def _verify_canary_course_marker(self, validated_url):
        marker_prefix, run_id = _active_canary_provider_marker()
        if not marker_prefix or not run_id:
            return
        rows = self.db.select_service_raise(
            'courses',
            filters=f"url=eq.{quote(str(validated_url), safe='')}",
            columns='id,provider_used',
            limit=2,
        )
        marker = f"{marker_prefix}:{run_id}"
        if len(rows) != 1 or marker not in str(rows[0].get('provider_used') or '').split('|'):
            raise RuntimeError("canary provenance marker missing from courses")

    def _load_profiles(self):
        try:
            return self.db.select_pipeline_raise('institution_site_profiles') or []
        except Exception as e:
            logger.error(f"Error loading site profiles: {e}")
            raise

    def _capture_scheduled_alias_post_lineage(self, resolution):
        """Read complete post-Sync lineage for one exact reviewed alias cluster."""
        pre_lineage = resolution.get("reviewed_lineage")
        if not isinstance(pre_lineage, list) or len(pre_lineage) not in {2, 3}:
            raise InvalidControlledRun("sync scheduled alias pre-lineage is missing")
        owner_id = str(resolution.get("institution_id") or "").lower()
        staging_ids = sorted({str(row.get("staging_id") or "").lower() for row in pre_lineage})
        course_ids = sorted({str(row.get("course_id") or "").lower() for row in pre_lineage if row.get("course_id")})
        if len(staging_ids) != len(pre_lineage) or not owner_id:
            raise InvalidControlledRun("sync scheduled alias pre-lineage is ambiguous")
        staging_rows = self.db.select_pipeline_raise(
            "staging_raw",
            filters=uuid_in_filter("id", staging_ids),
            columns=",".join(_SCHEDULED_ALIAS_CONTENT_FIELDS["staging_raw"]),
            order="id.asc",
            limit=4,
        )
        clean_rows = self.db.select_pipeline_raise(
            "cleansed_programs",
            filters=uuid_in_filter("staging_id", staging_ids),
            columns=",".join(_SCHEDULED_ALIAS_CONTENT_FIELDS["cleansed_programs"]),
            order="id.asc",
            limit=4,
        )
        clean_ids = sorted({str(row.get("id") or "").lower() for row in clean_rows})
        if len(clean_ids) != len(clean_rows):
            raise InvalidControlledRun("sync scheduled alias Cleansed lineage is ambiguous")
        enriched_rows = self.db.select_pipeline_raise(
            "enriched_programs",
            filters=uuid_in_filter("cleansed_id", clean_ids),
            columns=",".join(_SCHEDULED_ALIAS_CONTENT_FIELDS["enriched_programs"]),
            order="id.asc",
            limit=4,
        ) if clean_ids else []
        if len({str(row.get("cleansed_id") or "").lower() for row in enriched_rows}) != len(enriched_rows):
            raise InvalidControlledRun("sync scheduled alias Enriched lineage is ambiguous")
        course_rows = self.db.select_service_raise(
            "courses",
            filters=uuid_in_filter("id", course_ids),
            columns=",".join(_SCHEDULED_ALIAS_CONTENT_FIELDS["courses"]),
            order="id.asc",
            limit=4,
        ) if course_ids else []
        editorial_rows = self.db.select_service_raise(
            "course_editorial_state",
            filters=uuid_in_filter("course_id", course_ids),
            columns=",".join(_SCHEDULED_ALIAS_CONTENT_FIELDS["course_editorial_state"]),
            order="course_id.asc",
            limit=4,
        ) if course_ids else []
        stages_by_id = {str(row.get("id") or "").lower(): row for row in staging_rows}
        clean_by_staging = {str(row.get("staging_id") or "").lower(): row for row in clean_rows}
        enriched_by_clean = {str(row.get("cleansed_id") or "").lower(): row for row in enriched_rows}
        course_by_id = {str(row.get("id") or "").lower(): row for row in course_rows}
        editorial_by_course = {str(row.get("course_id") or "").lower(): row for row in editorial_rows}
        if (
            set(stages_by_id) != set(staging_ids)
            or len(clean_by_staging) != len(clean_rows)
            or len(course_by_id) != len(course_rows)
            or len(editorial_by_course) != len(editorial_rows)
            or any(str(row.get("institution_id") or "").lower() != owner_id for row in staging_rows)
            or any(str(row.get("institution_id") or "").lower() != owner_id for row in clean_rows)
            or any(str(row.get("institution_id") or "").lower() != owner_id for row in enriched_rows)
            or any(str(row.get("institution_id") or "").lower() != owner_id for row in course_rows)
        ):
            raise InvalidControlledRun("sync scheduled alias owner or lineage changed")
        post_lineage = []
        for prior in pre_lineage:
            staging_id = str(prior["staging_id"]).lower()
            stage = stages_by_id[staging_id]
            clean = clean_by_staging.get(staging_id)
            enriched = enriched_by_clean.get(str(clean.get("id") or "").lower()) if clean else None
            course_id = str(prior.get("course_id") or "").lower() or None
            course = course_by_id.get(course_id) if course_id else None
            editorial = editorial_by_course.get(course_id) if course_id else None
            row = {
                "staging_id": staging_id,
                "staging_content_sha256": scheduled_alias_content_sha256("staging_raw", stage),
                "cleansed_id": str(clean.get("id") or "").lower() if clean else None,
                "cleansed_content_sha256": scheduled_alias_content_sha256("cleansed_programs", clean),
                "enriched_id": str(enriched.get("id") or "").lower() if enriched else None,
                "enriched_content_sha256": scheduled_alias_content_sha256("enriched_programs", enriched),
                "course_id": course_id,
                "course_content_sha256": scheduled_alias_content_sha256("courses", course),
                "editorial_state_sha256": scheduled_alias_content_sha256(
                    "course_editorial_state", editorial,
                    absent_identity=course_id if course_id and editorial is None else None,
                ) if course_id else None,
                **(
                    scheduled_alias_editorial_transition_hashes(
                        editorial,
                        absent_identity=(course_id or staging_id) if editorial is None else None,
                    )
                    if course_id or staging_id else {"editorial_protected_state_sha256": None}
                ),
                "institution_id": owner_id,
                "staging_url_sha256": url_sha256(stage.get("url") or ""),
                "staging_identity_url_sha256": url_sha256(normalize_url(stage["url"]))
                if stage.get("url") else None,
                "staging_effective_url_sha256": url_sha256(stage["effective_url"])
                if stage.get("effective_url") else None,
                "staging_effective_identity_url_sha256": url_sha256(normalize_url(stage["effective_url"]))
                if stage.get("effective_url") else None,
                "staging_canonical_url_sha256": url_sha256(stage["canonical_url"])
                if stage.get("canonical_url") else None,
                "staging_canonical_identity_url_sha256": url_sha256(normalize_url(stage["canonical_url"]))
                if stage.get("canonical_url") else None,
                "staging_status": stage.get("status"),
                "cleansed_url_sha256": url_sha256(clean.get("url") or "") if clean else None,
                "cleansed_effective_url_sha256": url_sha256(clean["effective_url"])
                if clean and clean.get("effective_url") else None,
                "cleansed_effective_identity_url_sha256": url_sha256(normalize_url(clean["effective_url"]))
                if clean and clean.get("effective_url") else None,
                "cleansed_canonical_url_sha256": url_sha256(clean["canonical_url"])
                if clean and clean.get("canonical_url") else None,
                "cleansed_canonical_identity_url_sha256": url_sha256(normalize_url(clean["canonical_url"]))
                if clean and clean.get("canonical_url") else None,
                "cleansed_status": clean.get("status") if clean else None,
                "enriched_url_sha256": url_sha256(enriched.get("url") or "") if enriched else None,
                "enriched_status": enriched.get("status") if enriched else None,
                "course_url_sha256": url_sha256(course.get("url") or "") if course else None,
            }
            if (
                row["cleansed_id"] != prior.get("cleansed_id")
                or row["enriched_id"] != prior.get("enriched_id")
            ):
                raise InvalidControlledRun("sync scheduled alias downstream identity changed")
            post_lineage.append(row)
        return post_lineage

    def _persist_scheduled_alias_transition(self, cohort_manifest, resolution, synced_enriched_ids):
        selected_enriched_id = str(resolution.get("enriched_id") or "").lower()
        if selected_enriched_id not in synced_enriched_ids:
            return False
        owner_id = str(resolution.get("institution_id") or "").lower()
        rows = self.db.select_service_raise(
            "fg2_sitemap_windows",
            filters=f"id=eq.{quote(owner_id, safe='')}",
            columns="id,state",
            limit=2,
        )
        if not rows:
            return False
        if len(rows) != 1 or rows[0].get("id") != owner_id or not isinstance(rows[0].get("state"), dict):
            raise InvalidControlledRun("sync scheduled alias continuation state is malformed")
        state = rows[0]["state"]
        payload = cohort_manifest.payload
        aliases = sorted(
            [
                item for item in payload.get("resolved_staging_aliases", [])
                if isinstance(item, dict)
                and item.get("institution_id") == owner_id
                and item.get("basis") == "versioned_owner_decision"
            ],
            key=lambda item: (item.get("url_sha256", ""), item.get("decision_id", "")),
        )
        expected_window_run = {
            "run_id": str(payload.get("run_id") or ""),
            "run_attempt": payload.get("run_attempt"),
            "source_sha": payload.get("source_sha"),
            "alias_resolution_sha256": stable_json_sha256(aliases),
        }
        selected_staging_id = str(resolution.get("selected_staging_id") or "").lower()
        completed = state.get("completed")
        if (
            state.get("version") != 1
            or not isinstance(state.get("binding"), str)
            or state.get("window_run") != expected_window_run
            or state.get("claimed_until") is not None
            or not isinstance(completed, dict)
            or not any(
                proof.get("staging_id") == selected_staging_id
                for proof in completed.values() if isinstance(proof, dict)
            )
        ):
            raise InvalidControlledRun("sync scheduled alias continuation run binding changed")
        post_lineage = self._capture_scheduled_alias_post_lineage(resolution)
        receipt = build_scheduled_alias_transition_receipt(
            resolution,
            post_lineage,
            window_binding_sha256=state["binding"],
            run_id=expected_window_run["run_id"],
            run_attempt=expected_window_run["run_attempt"],
            source_sha=expected_window_run["source_sha"],
            window_alias_resolution_sha256=expected_window_run["alias_resolution_sha256"],
        )
        transitions = state.get("alias_transitions", {})
        if not isinstance(transitions, dict):
            raise InvalidControlledRun("sync scheduled alias transition state is malformed")
        transition_key = str(resolution.get("decision_sha256") or "")
        existing = transitions.get(transition_key)
        if existing is not None:
            if existing != receipt:
                raise InvalidControlledRun("sync scheduled alias transition already differs")
            return True
        next_state = json.loads(json.dumps(state))
        next_state.setdefault("alias_transitions", {})[transition_key] = receipt
        prior_token = state.get("token")
        if not isinstance(prior_token, str) or not prior_token:
            raise InvalidControlledRun("sync scheduled alias continuation token is missing")
        next_state["token"] = uuid4().hex
        filters = (
            f"id=eq.{quote(owner_id, safe='')}"
            f"&state->>token=eq.{quote(prior_token, safe='')}"
            "&state->>claimed_until=is.null"
        )
        persisted = self.db.patch_exact_one_raise(
            "fg2_sitemap_windows",
            filters=filters,
            data={"state": next_state},
            expected_id=owner_id,
        )
        if persisted.get("id") != owner_id or persisted.get("state") != next_state:
            raise InvalidControlledRun("sync scheduled alias transition CAS did not persist")
        logger.info(
            "FG2_SITEMAP_ALIAS_TRANSITION result=PASS institution=%s decision=%s receipt=%s",
            owner_id,
            resolution.get("decision_id"),
            receipt["receipt_sha256"],
        )
        return True

    def _load_fg2_course_inventory(self):
        """Read the alias-check inventory once for this run-scoped worker."""
        if self._fg2_course_inventory is None:
            rows = self.db.select_all_service(
                'courses',
                columns='id,institution_id,url,is_active,is_verified,last_404_at',
                order='id.asc',
            )
            if not isinstance(rows, list):
                raise InvalidControlledRun("approved FG2 course inventory is malformed at sync")
            self._fg2_course_inventory = rows
        return self._fg2_course_inventory

    def _remember_fg2_course(self, row):
        """Keep same-run alias checks aware of courses written by this worker."""
        if self._fg2_course_inventory is None or not isinstance(row, dict):
            return
        course_id = row.get('id')
        course_url = row.get('url')
        if not course_id or not course_url:
            return
        for index, existing in enumerate(self._fg2_course_inventory):
            if isinstance(existing, dict) and str(existing.get('id')) == str(course_id):
                self._fg2_course_inventory[index] = row
                return
        self._fg2_course_inventory.append(row)

    def _get_profile(self, institution_id):
        for p in self.profiles:
            if str(p.get('institution_id')) == str(institution_id):
                return p
        return {}

    @staticmethod
    def _gate_enabled(profile, gate_name):
        return profile_gate_enabled(profile, gate_name)

    @staticmethod
    def _resolve_profile_course_type(profile, course_url, provider_degree_type):
        """Use the longest matching configured section before provider type."""
        mapping = profile.get('section_course_type_map') if isinstance(profile, dict) else None
        if mapping is None:
            mapping = {}
        elif isinstance(mapping, str):
            try:
                mapping = json.loads(mapping)
            except json.JSONDecodeError as exc:
                raise InvalidControlledRun("section_course_type_map is not valid JSON") from exc
        if not isinstance(mapping, dict):
            raise InvalidControlledRun("section_course_type_map must be an object")
        for path_key, course_type in mapping.items():
            if (
                not isinstance(path_key, str) or not path_key.strip()
                or not isinstance(course_type, str) or not course_type.strip()
            ):
                raise InvalidControlledRun("section_course_type_map contains an invalid entry")
        normalized_url = normalize_url(str(course_url or ""))
        path = urlparse(normalized_url).path.casefold()
        matches = [
            (path_key, course_type)
            for path_key, course_type in mapping.items()
            if path_key.casefold() in path
        ]
        if not matches:
            return provider_degree_type
        matches.sort(key=lambda item: (-len(item[0]), item[0].casefold()))
        return matches[0][1]

    @staticmethod
    def _is_safe_profile_regex(pattern):
        if not isinstance(pattern, str) or len(pattern) > 200:
            return False
        unsafe = [r'(\([^)]*[*+][^)]*\))+[*+]', r'\\[1-9]', r'\(\?([=!<])']
        return not any(re.search(expr, pattern) for expr in unsafe)

    @staticmethod
    def _safe_profile_search(pattern, text):
        text = str(text or '')[:2000]
        if safe_regex:
            try:
                return safe_regex.search(pattern, text, safe_regex.IGNORECASE, timeout=0.05)
            except TimeoutError:
                logger.warning(f"Profile regex timed out and was rejected: {pattern}")
                return None
            except Exception as e:
                logger.warning(f"Profile regex rejected: {pattern} ({e})")
                return None
        logger.warning("Profile regex rejected because safe regex engine is unavailable")
        return None

    def _get_noise_patterns_for_inst(self, inst_id) -> List[re.Pattern]:
        """
        Retorna noise patterns COMPILADOS de la institución específica.
        Si la institución no tiene patrones, usa fallback hardcodeado.
        Esto evita que patrones de una institución afecten a otras.
        Genérico: funciona para cualquier institución.
        """
        profile = self._get_profile(inst_id) if inst_id else {}
        patterns = profile.get('noise_patterns', []) if isinstance(profile, dict) else []
        if isinstance(patterns, list) and len(patterns) > 0:
            validated = []
            for pat in patterns:
                if not isinstance(pat, str):
                    continue
                if not self._is_safe_profile_regex(pat):
                    logger.warning(f"ReDoS-risk noise pattern rejected: {pat}")
                    continue
                try:
                    validated.append(pat)
                except re.error as e:
                    logger.warning(f"Invalid noise regex '{pat}': {e}")
                    continue
            if validated:
                return validated
        return list(self.default_noise_patterns)

    @staticmethod
    def _curriculum_to_text(curriculum_summary):
        """Convert enrichment JSON into plain text accepted by courses.syllabus."""
        return curriculum_summary_to_text(curriculum_summary)

    def get_pending_enriched(self, limit=500, institution_id=None, cohort_manifest=None):
        if cohort_manifest is not None:
            raw_ids = cohort_manifest.staging_ids
            if not raw_ids:
                return []
            cleansed_rows = self.db.select_all_pipeline(
                "cleansed_programs",
                filters=uuid_in_filter("staging_id", raw_ids),
                order="id.asc",
            )
            cohort_manifest.assert_related_stage_records(
                cleansed_rows,
                foreign_key="staging_id",
                allowed_ids=raw_ids,
                stage="sync cleansed lookup",
            )
            raw_institution = {
                entry["staging_id"].lower(): entry["institution_id"].lower()
                for entry in cohort_manifest.payload["entries"]
            }
            entry_by_staging = {
                entry["staging_id"].lower(): entry
                for entry in cohort_manifest.payload["entries"]
            }
            discovery_by_staging = {
                row["staging_id"].lower(): row
                for row in cohort_manifest.payload.get("discovery_rows", [])
            }
            alias_resolution_by_staging = {
                str(resolution.get("selected_staging_id") or "").lower(): resolution
                for resolution in cohort_manifest.payload.get("resolved_staging_aliases", [])
                if isinstance(resolution, dict)
                and resolution.get("basis") == "versioned_owner_decision"
            }
            # Cleansing can reject a refreshed source while leaving its prior
            # synced/pending descendants intact. Those historical descendants
            # are not work for this run and must never reach the sync writer.
            rejected = set()
            terminal_rows = self.db.select_pipeline_raise(
                "staging_raw", filters=f"status=eq.discarded&{uuid_in_filter('id', raw_ids)}",
                columns="id,institution_id,url,status,content_hash,metadata,discard_reason",
                limit=len(raw_ids),
            )
            for raw in terminal_rows:
                if raw.get("status") != "discarded":
                    continue
                entry = entry_by_staging.get(str(raw.get("id", "")).lower())
                discovery = discovery_by_staging.get(str(raw.get("id", "")).lower())
                terminal_evidence = (
                    verified_current_terminal_cleansing_exclusion(
                        raw, entry=entry, discovery=discovery
                    )
                    if entry is not None and discovery is not None
                    else None
                )
                if terminal_evidence is None:
                    raise InvalidControlledRun("sync terminal cleansing rejection has no exact evidence")
                rejected.add(raw["id"].lower())
            approved_course_by_staging = {}
            for entry in cohort_manifest.payload["entries"]:
                if "course_id" not in entry:
                    raise InvalidControlledRun("sync cohort entry has no approved course identity")
                approved_course_by_staging[entry["staging_id"].lower()] = entry["course_id"]
            current_cleansed_by_staging = {}
            for row in cleansed_rows:
                raw_id = row["staging_id"].lower()
                if raw_id in rejected:
                    continue
                entry = entry_by_staging[raw_id]
                if str(row.get("institution_id", "")).lower() != raw_institution[raw_id]:
                    raise InvalidControlledRun("sync cleansed cohort institution changed")
                expected_cleaned_url_sha = entry.get(
                    "cleansed_url_sha256", entry["url_sha256"]
                )
                actual_url_sha = url_sha256(row.get("url", ""))
                cleansed_identity_matches = actual_url_sha == expected_cleaned_url_sha
                if actual_url_sha != expected_cleaned_url_sha:
                    preserved_refresh_key = (
                        entry.get("kind") == "refresh_existing"
                        and entry.get("course_id")
                        and actual_url_sha == entry["url_sha256"]
                        and cleansed_url_sha256_for_record(
                            str(row.get("url") or ""),
                            effective_url=row.get("effective_url"),
                            canonical_url=row.get("canonical_url"),
                        ) == expected_cleaned_url_sha
                    )
                    cleansed_identity_matches = preserved_refresh_key
                if not cleansed_identity_matches:
                    # A refresh manifest can select a newly cleansed canonical
                    # descendant while the same staging row still has a prior
                    # enriched/synced row under its original requested URL.
                    # Ignore only that exact manifest-bound predecessor; an
                    # unbound URL, active pending row, owner drift or missing
                    # canonical child remains a closed failure.
                    known_refresh_predecessor = (
                        entry.get("kind") == "refresh_existing"
                        and entry.get("course_id")
                        and expected_cleaned_url_sha != entry["url_sha256"]
                        and actual_url_sha == entry["url_sha256"]
                        and row.get("status") in {"enriched", "synced"}
                    )
                    if not known_refresh_predecessor:
                        raise InvalidControlledRun("sync cleansed cohort URL identity changed")
                    continue
                if raw_id in current_cleansed_by_staging:
                    raise InvalidControlledRun("sync cleansed cohort identity is ambiguous")
                current_cleansed_by_staging[raw_id] = row
            if set(current_cleansed_by_staging) != set(entry_by_staging) - rejected:
                raise InvalidControlledRun("sync cleansed cohort current identity missing")
            eligible_cleansed = [
                row for row in current_cleansed_by_staging.values()
                if row.get("status") == "enriched"
            ]
            cleansed_ids = [row["id"] for row in eligible_cleansed]
            if not cleansed_ids:
                return []
            filters = f"status=eq.pending&{uuid_in_filter('cleansed_id', cleansed_ids)}"
            records = self.db.select_all_pipeline("enriched_programs", filters=filters, order="id.asc")
            cohort_manifest.assert_related_stage_records(
                records,
                foreign_key="cleansed_id",
                allowed_ids=cleansed_ids,
                stage="sync",
            )
            institution_by_cleansed_id = {
                row["id"].lower(): str(row["institution_id"]).lower()
                for row in eligible_cleansed
            }
            approved_course_by_cleansed = {
                row["id"].lower(): approved_course_by_staging[row["staging_id"].lower()]
                for row in eligible_cleansed
            }
            expected_url_by_cleansed = {
                row["id"].lower(): url_sha256(str(row.get("url") or ""))
                for row in eligible_cleansed
            }
            expected_semantic_url_by_cleansed = {
                row["id"].lower(): entry_by_staging[row["staging_id"].lower()].get(
                    "cleansed_url_sha256",
                    entry_by_staging[row["staging_id"].lower()]["url_sha256"],
                )
                for row in eligible_cleansed
            }
            expected_raw_url_by_cleansed = {
                row["id"].lower(): entry_by_staging[row["staging_id"].lower()]["url_sha256"]
                for row in eligible_cleansed
            }
            staging_by_cleansed = {
                row["id"].lower(): row["staging_id"]
                for row in eligible_cleansed
            }
            content_by_cleansed = {
                row["id"].lower(): entry_by_staging[row["staging_id"].lower()]["content_sha256"]
                for row in eligible_cleansed
            }
            for row in records:
                cleansed_id = row["cleansed_id"].lower()
                if str(row.get("institution_id", "")).lower() != institution_by_cleansed_id[cleansed_id]:
                    raise InvalidControlledRun("sync enriched cohort institution changed")
                if row.get("status") != "pending":
                    raise InvalidControlledRun("sync cohort row is not pending")
                if str(row.get("institution_id")) not in self.ready_inst_ids:
                    raise InvalidControlledRun("sync cohort institution is no longer enabled")
                expected_url_sha = expected_url_by_cleansed[cleansed_id]
                if url_sha256(row.get("url", "")) != expected_url_sha:
                    raise InvalidControlledRun("sync enriched cohort URL identity changed")
                row["_fg2_approved_course_id"] = approved_course_by_cleansed[cleansed_id]
                row["_fg2_expected_semantic_url_sha256"] = expected_semantic_url_by_cleansed[cleansed_id]
                row["_fg2_expected_url_sha256"] = expected_url_sha
                row["_fg2_expected_raw_url_sha256"] = expected_raw_url_by_cleansed[cleansed_id]
                row["_fg2_manifest_staging_id"] = staging_by_cleansed[cleansed_id]
                row["_fg2_manifest_cleansed_id"] = row["cleansed_id"]
                row["_fg2_manifest_content_sha256"] = content_by_cleansed[cleansed_id]
                alias_resolution = alias_resolution_by_staging.get(
                    str(staging_by_cleansed[cleansed_id]).lower()
                )
                if alias_resolution is not None:
                    if str(alias_resolution.get("course_id") or "").lower() != str(
                        approved_course_by_cleansed[cleansed_id] or ""
                    ).lower():
                        raise InvalidControlledRun("sync scheduled alias course binding changed")
                    row["_fg2_scheduled_alias_resolution"] = alias_resolution
                identity_by_id = getattr(self, "_fg2_manifest_identity_by_enriched_id", None)
                if identity_by_id is None:
                    identity_by_id = self._fg2_manifest_identity_by_enriched_id = {}
                identity_by_id[str(row["id"])] = {
                    key: row[key]
                    for key in (
                        "id",
                        "institution_id",
                        "_fg2_expected_url_sha256",
                        "_fg2_expected_semantic_url_sha256",
                        "_fg2_expected_raw_url_sha256",
                        "_fg2_manifest_staging_id",
                        "_fg2_manifest_cleansed_id",
                        "_fg2_manifest_content_sha256",
                        "_fg2_scheduled_alias_resolution",
                    )
                    if key in row
                }
            return records[:limit] if limit is not None else records
        if not self.ready_inst_ids:
            logger.info("No pipeline-enabled institutions available for sync.")
            return []
        if institution_id:
            if str(institution_id) not in self.ready_inst_ids:
                logger.warning(f"Institution {institution_id} is not pipeline-enabled for sync.")
                return []
            filters = f"status=eq.pending&institution_id=eq.{quote(str(institution_id), safe='')}"
        else:
            ready_ids = ",".join(quote(str(inst_id), safe='') for inst_id in sorted(self.ready_inst_ids))
            filters = f"status=eq.pending&institution_id=in.({ready_ids})"
        if limit is None:
            return self.db.select_all_pipeline('enriched_programs', filters=filters, order="id.asc")
        return self.db.select_pipeline_raise('enriched_programs', filters=filters, limit=limit, order="id.asc")

    def _verify_fg2_manifest_url_identity(self, enriched):
        """Recheck raw→cleansed→enriched URL identity before any FG2 writer."""
        expected_url_sha = enriched.get("_fg2_expected_url_sha256")
        if expected_url_sha is None:
            return None
        enriched_id = str(enriched.get("id") or "")
        cleansed_id = str(enriched.get("_fg2_manifest_cleansed_id") or enriched.get("cleansed_id") or "")
        staging_id = str(enriched.get("_fg2_manifest_staging_id") or "")
        institution_id = str(enriched.get("institution_id") or "").lower()
        try:
            current_enriched = self.db.select_pipeline_raise(
                "enriched_programs",
                filters=f"id=eq.{quote(enriched_id, safe='')}",
                columns="id,cleansed_id,institution_id,url,status",
                limit=2,
            )
            current_cleansed = self.db.select_pipeline_raise(
                "cleansed_programs",
                filters=f"id=eq.{quote(cleansed_id, safe='')}",
                columns="id,staging_id,institution_id,url,effective_url,canonical_url,status",
                limit=2,
            )
            current_raw = self.db.select_pipeline_raise(
                "staging_raw",
                filters=f"id=eq.{quote(staging_id, safe='')}",
                columns="id,institution_id,url,status,content_hash",
                limit=2,
            )
        except Exception as exc:
            raise InvalidControlledRun("failed to revalidate sync URL identity") from exc
        if any(not isinstance(rows, list) or len(rows) != 1 for rows in (
            current_enriched, current_cleansed, current_raw
        )):
            raise InvalidControlledRun("sync URL identity is missing or duplicated")
        enriched_row = current_enriched[0]
        cleansed_row = current_cleansed[0]
        raw_row = current_raw[0]
        if (
            str(enriched_row.get("id")) != enriched_id
            or str(enriched_row.get("cleansed_id")) != cleansed_id
            or str(enriched_row.get("institution_id", "")).lower() != institution_id
            or enriched_row.get("status") != "pending"
            or url_sha256(enriched_row.get("url", "")) != expected_url_sha
            or str(cleansed_row.get("id")) != cleansed_id
            or str(cleansed_row.get("staging_id")) != staging_id
            or str(cleansed_row.get("institution_id", "")).lower() != institution_id
            or cleansed_row.get("status") != "enriched"
            or url_sha256(cleansed_row.get("url", "")) != expected_url_sha
            or (
                enriched.get("_fg2_expected_semantic_url_sha256") is not None
                and cleansed_url_sha256_for_record(
                    str(cleansed_row.get("url") or ""),
                    effective_url=cleansed_row.get("effective_url"),
                    canonical_url=cleansed_row.get("canonical_url"),
                ) != enriched.get("_fg2_expected_semantic_url_sha256")
            )
            or str(raw_row.get("id")) != staging_id
            or str(raw_row.get("institution_id", "")).lower() != institution_id
            or raw_row.get("status") != "processed"
            or url_sha256(raw_row.get("url", "")) != enriched.get(
                "_fg2_expected_raw_url_sha256", expected_url_sha
            )
            or raw_row.get("content_hash") != enriched.get("_fg2_manifest_content_sha256")
        ):
            raise InvalidControlledRun("sync cohort URL identity changed before write")
        return raw_row.get("url")

    def sync_to_production(self, enriched):
        manifest_raw_url = self._verify_fg2_manifest_url_identity(enriched)
        production_run_requires_real_provider = os.getenv(
            "FG2_REQUIRE_REAL_PROVIDER", ""
        ).strip().lower() in {"1", "true", "yes"}
        controlled_cohort = "_fg2_manifest_staging_id" in enriched
        provider_used = enriched.get("provider_used")
        provider_name = provider_used.strip().casefold() if isinstance(provider_used, str) else ""
        mock_provider = "mock" in provider_name
        unknown_provider = provider_name not in REAL_ENRICHMENT_PROVIDERS
        fixture_provider_allowed = (
            not production_run_requires_real_provider
            and bool(getattr(self, "_fg2_fixture_provider_allowed", False))
            and bool(provider_name)
            and not mock_provider
        )
        invalid_provider_result = (
            enriched.get("is_mock_data") is not False
            or mock_provider
            or (unknown_provider and not fixture_provider_allowed)
        )
        if invalid_provider_result:
            if enriched.get("is_mock_data") is not False or mock_provider:
                if production_run_requires_real_provider:
                    category = "production_mock_enrichment"
                elif controlled_cohort:
                    category = "controlled_mock_enrichment"
                else:
                    category = "mock_enrichment_rejected"
            else:
                category = (
                    "production_provider_provenance_invalid"
                    if production_run_requires_real_provider
                    else "provider_provenance_invalid"
                )
            logger.error(
                "FG2_SYNC_ABORT stage=sync category=%s", category
            )
            return False
        e_id = enriched['id']
        raw_name = enriched.get('official_name')
        url = enriched['url']
        if not isinstance(url, str) or url.strip().lower() in {'', 'none', 'null'}:
            logger.error(f"Invalid enriched URL for {e_id}")
            self.update_enriched_status(
                e_id,
                "error",
                error_msg="invalid_enriched_url",
                existing_metadata=enriched.get('metadata'),
            )
            return False
        url = url.strip()
        if not is_safe_public_url(url):
            logger.error(f"Unsafe enriched URL for {e_id}: {url}")
            self.update_enriched_status(
                e_id,
                "error",
                error_msg="invalid_enriched_url",
                existing_metadata=enriched.get('metadata'),
            )
            return False
        validated_url = url

        # Fase 100: skip si la institucion no tiene pipeline habilitado
        inst_id = enriched.get('institution_id')
        if inst_id and str(inst_id) not in self.ready_inst_ids:
            logger.warning(f"⏭️ SKIP enriched {e_id}: institution {inst_id} pipeline_gate=false")
            return False

        # Fase 75: Post-sync noise validation (per-institution, no global)
        noise_patterns = self._get_noise_patterns_for_inst(inst_id)
        for pat in noise_patterns:
            try:
                if isinstance(pat, re.Pattern):
                    matched = pat.search(str(url or '')[:2000]) or pat.search(str(raw_name or '')[:2000])
                    pat_label = pat.pattern
                else:
                    matched = self._safe_profile_search(pat, str(url or '')) or self._safe_profile_search(pat, str(raw_name or ''))
                    pat_label = pat
                if matched:
                    logger.warning(f"⏭️ SKIP enriched {e_id}: noise pattern '{pat_label}' matched on '{raw_name}'")
                    self.update_enriched_status(
                        e_id,
                        "error",
                        error_msg=f"noise_pattern:{pat_label}",
                        existing_metadata=enriched.get('metadata'),
                    )
                    return False
            except re.error:
                continue

        # Validate name: reject None, "None", empty, or too-short names
        if not raw_name or str(raw_name).strip().lower() in ('none', 'null', 'nan', '') or len(str(raw_name).strip()) < 3:
            logger.warning(f"Skipping record {e_id}: invalid official_name '{raw_name}'")
            self.update_enriched_status(
                e_id,
                "error",
                error_msg="invalid_name",
                existing_metadata=enriched.get('metadata'),
            )
            return False

        name = str(raw_name).strip()
        logger.info(f"Syncing to Production: {name}")

        # Map Enriched Pillars to Courses Schema with robust list handling
        def list_to_str(val):
            if isinstance(val, list):
                return ", ".join([str(v) for v in val if v])
            return str(val) if val else ""

        # Generate unique slug (include location and short ID if needed)
        base_slug = slugify(name)

        # Fallback: if slugify returns empty (non-ASCII names), use last URL segment
        if not base_slug:
            last_segment = urlparse(validated_url).path.strip('/').split('/')[-1]
            base_slug = slugify(last_segment)
            logger.warning(f"Empty name slug for '{name}', using URL fallback: '{last_segment}' -> '{base_slug}'")
            if not base_slug:
                base_slug = 'curso'
                logger.warning(f"All slug methods failed for '{name}', using default 'curso'")

        location = enriched.get('location', 'Nacional')

        # Add location if specific
        if location and location not in ["Nacional", "Nacional/No especificado"]:
            base_slug = f"{base_slug}-{slugify(location)}"

        # Add a short unique identifier from the original ID to guarantee uniqueness
        # while keeping the URL readable
        short_id = str(e_id).split('-')[0]
        full_slug = f"{base_slug}-{short_id}"
        # Ensure slug never starts with dash
        full_slug = full_slug.lstrip('-')

        # Robust category extraction
        raw_categories = enriched.get('categories')
        main_category = None
        if isinstance(raw_categories, list) and raw_categories:
            main_category = raw_categories[0]
        elif isinstance(raw_categories, str) and raw_categories:
            main_category = raw_categories.split(',')[0].strip()

        # Fase 73: Parse start_date and determine expiration
        start_date_text = enriched.get('start_date')
        parsed_date, is_expired = parse_start_date(start_date_text)

        # Determine is_active: False if expired (90d grace already in parse_start_date)
        course_is_active = not is_expired
        if is_expired:
            logger.info(f"⏰ [EXPIRED] {name} — start_date='{start_date_text}' parsed as {parsed_date}, marking inactive")

        # Fase 63: Load profile defaults for this institution
        profile = self._get_profile(enriched.get('institution_id'))
        try:
            resolved_course_type = self._resolve_profile_course_type(
                profile, validated_url, enriched.get('degree_type')
            )
        except InvalidControlledRun as exc:
            logger.error("FG2_SYNC_ABORT stage=sync category=invalid_section_course_type_map")
            return False
        production_enabled = self._gate_enabled(profile, 'production_enabled') if profile else False
        is_real_enrichment = enriched.get('is_mock_data') is False
        course_is_active = course_is_active and production_enabled and is_real_enrichment
        if not production_enabled:
            logger.info(f"🚧 [NOT PUBLIC] {name} — production_enabled=false, syncing inactive")
        elif not is_real_enrichment:
            logger.info(f"🚧 [NOT PUBLIC] {name} — mock enrichment, syncing inactive")
        defaults = profile.get('field_defaults', {}) if profile else {}
        section_mode_map = profile.get('section_mode_map', {}) if profile else {}
        enrichment_metadata = enriched.get('metadata') if isinstance(enriched.get('metadata'), dict) else {}
        field_provenance = enrichment_metadata.get('field_provenance')
        modality_resolution_recorded = (
            isinstance(field_provenance, dict)
            and 'modality' in field_provenance
        )

        # Apply section_mode_map: derive mode from URL path
        resolved_mode = normalize_course_modality(enriched.get('modality'))
        if not resolved_mode and not modality_resolution_recorded:
            resolved_mode = normalize_course_modality(defaults.get('mode'))
        if not resolved_mode and not modality_resolution_recorded and section_mode_map:
            course_url = validated_url
            for path_key, mode_val in section_mode_map.items():
                if path_key in course_url:
                    resolved_mode = normalize_course_modality(mode_val)
                    break

        # Normalize mode to match DB check constraint (e.g. Híbrido → Hibrido)
        if resolved_mode == "Híbrido":
            resolved_mode = "Hibrido"

        duration_hours = enriched.get('duration_hours') or duration_months_to_hours(enriched.get('duration_months'))
        seniority_level = infer_seniority(enriched.get('degree_type'), duration_hours)

        def enriched_field(*keys):
            for key in keys:
                value = enriched.get(key)
                if value not in (None, ''):
                    return value
                value = enrichment_metadata.get(key)
                if value not in (None, ''):
                    return value
            return None

        course_data = {
            "institution_id": enriched['institution_id'],
            "name": name,
            "slug": full_slug,
            "url": validated_url,
            "price_pen": enriched.get('total_cost_est'),
            "price_status": defaults.get('price_status', 'publicado') if not enriched.get('total_cost_est') else 'publicado',
            "mode": resolved_mode,
            "duration": enriched.get('duration_text') or enriched.get('duration'),
            "start_date_text": start_date_text,
            "start_date": parsed_date.isoformat() if parsed_date else None,
            "description_long": enriched.get('ai_summary'),
            "requirements": list_to_str(enriched.get('requirements')),
            "objectives": enriched_field('objectives', 'learning_objectives'),
            "target_audience": enriched_field('target_audience') or enriched.get('graduate_profile'),
            "syllabus": self._curriculum_to_text(enriched.get('curriculum_summary')),
            "brochure_url": enriched.get('brochure_url'),
            "certification": enriched_field('certification', 'certifications'),
            "benefits": enriched_field('benefits', 'benefit_summary'),
            "seniority_level": seniority_level,
            "course_type": resolved_course_type,
            "category": main_category,
            "is_active": course_is_active,
            "is_verified": is_real_enrichment,
            "last_scraped_at": datetime.now(timezone.utc).isoformat(),
            "provider_used": _mark_canary_provider(enriched.get('provider_used', 'mock')),
            "is_mock_data": not is_real_enrichment,
        }

        # Generate Embedding (Placeholder for OpenAI call)
        # course_data["embedding"] = self._generate_embedding(course_data["description_long"])

        # Check if course was manually deactivated (don't reactivate)
        approved_course_bound = "_fg2_approved_course_id" in enriched
        approved_course_id = enriched.get("_fg2_approved_course_id")
        if approved_course_bound and approved_course_id is not None:
            if not isinstance(approved_course_id, str) or not re.fullmatch(
                r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}",
                approved_course_id,
            ):
                raise InvalidControlledRun("approved FG2 course ID is malformed")
            course_inventory = self._load_fg2_course_inventory()
            # A manifest-approved course is bound to the exact selected raw
            # URL. Cleansing can promote a legitimate canonical/effective URL
            # that differs from the stored course URL, so validate the ID
            # against the raw chain first. Still reject a canonical alias that
            # already resolves to another or multiple course rows.
            source_url = manifest_raw_url or validated_url
            source_aliases = [
                row for row in course_inventory
                if isinstance(row, dict)
                and course_identity_url(row.get('url') or '') == course_identity_url(source_url)
            ]
            alias_resolution = enriched.get("_fg2_scheduled_alias_resolution")
            if alias_resolution is not None:
                ignored_course_ids = alias_resolution.get("ignored_course_ids")
                selected_course_id = str(alias_resolution.get("course_id") or "").lower()
                if (
                    alias_resolution.get("basis") != "versioned_owner_decision"
                    or selected_course_id != approved_course_id.lower()
                    or str(alias_resolution.get("selected_staging_id") or "").lower()
                    != str(enriched.get("_fg2_manifest_staging_id") or "").lower()
                    or str(alias_resolution.get("cleansed_id") or "").lower()
                    != str(enriched.get("cleansed_id") or "").lower()
                    or str(alias_resolution.get("enriched_id") or "").lower()
                    != str(enriched.get("id") or "").lower()
                    or not re.fullmatch(
                        r"[0-9a-f]{64}",
                        str(alias_resolution.get("reviewed_lineage_sha256") or ""),
                    )
                    or not isinstance(ignored_course_ids, list)
                    or any(not isinstance(value, str) for value in ignored_course_ids)
                    or selected_course_id in {value.lower() for value in ignored_course_ids}
                    or len({value.lower() for value in ignored_course_ids}) != len(ignored_course_ids)
                ):
                    raise InvalidControlledRun("scheduled alias course decision is malformed at sync")
                expected_course_ids = {
                    selected_course_id,
                    *(value.lower() for value in ignored_course_ids),
                }
                expected_course_rows = [
                    row for row in course_inventory
                    if isinstance(row, dict)
                    and str(row.get("id") or "").lower() in expected_course_ids
                ]
                try:
                    expected_course_bindings = sorted(
                        [scheduled_alias_course_binding(row) for row in expected_course_rows],
                        key=lambda item: item["course_id"],
                    )
                except InvalidControlledRun as exc:
                    raise InvalidControlledRun("scheduled alias course inventory is malformed at sync") from exc
                expected_course_row_ids = [item["course_id"] for item in expected_course_bindings]
                current_course_sha = stable_json_sha256(expected_course_bindings)
                if (
                    len(expected_course_bindings) != len(expected_course_ids)
                    or set(expected_course_row_ids) != expected_course_ids
                    or any(item["institution_id"] != str(inst_id).lower() for item in expected_course_bindings)
                    or current_course_sha != alias_resolution.get("observed_course_inventory_sha256")
                    or alias_resolution.get("course_inventory_sha256") != current_course_sha
                ):
                    raise InvalidControlledRun("scheduled alias course inventory drifted at sync")
                # The reviewed alias cluster can span several distinct URL
                # identities. Re-read the union of those identities, then
                # compare the complete cluster to the owner decision. Looking
                # only at source_aliases (the selected URL) falsely reports
                # drift when the decision also pins ignored alias rows.
                reviewed_course_identities = {
                    course_identity_url(str(row.get("url") or ""))
                    for row in expected_course_rows
                }
                current_alias_rows = [
                    row for row in course_inventory
                    if isinstance(row, dict)
                    and course_identity_url(str(row.get("url") or "")) in reviewed_course_identities
                ]
                try:
                    current_course_bindings = sorted(
                        [scheduled_alias_course_binding(row) for row in current_alias_rows],
                        key=lambda item: item["course_id"],
                    )
                except InvalidControlledRun as exc:
                    raise InvalidControlledRun("scheduled alias course inventory is malformed at sync") from exc
                current_course_ids = [item["course_id"] for item in current_course_bindings]
                if (
                    len(current_course_bindings) != len(expected_course_ids)
                    or set(current_course_ids) != expected_course_ids
                    or stable_json_sha256(current_course_bindings) != current_course_sha
                ):
                    raise InvalidControlledRun("scheduled alias course inventory drifted at sync")
                selected_aliases = [
                    row for row in source_aliases
                    if str(row.get("id") or "").lower() == selected_course_id
                ]
                if len(selected_aliases) != 1 or any(
                    str(row.get("id") or "").lower() not in expected_course_ids
                    for row in source_aliases
                ):
                    raise InvalidControlledRun("scheduled alias selected course is missing at sync")
            elif (
                len(source_aliases) != 1
                or str(source_aliases[0].get('id', '')).lower() != approved_course_id.lower()
            ):
                raise InvalidControlledRun("canonical course URL is ambiguous at sync")
            canonical_aliases = [
                row for row in course_inventory
                if isinstance(row, dict)
                and course_identity_url(row.get('url') or '') == course_identity_url(validated_url)
            ]
            if alias_resolution is not None:
                canonical_alias_ids = {
                    str(row.get("id") or "").lower()
                    for row in canonical_aliases
                    if isinstance(row, dict)
                }
                if not canonical_alias_ids.issubset(expected_course_ids):
                    raise InvalidControlledRun("canonical scheduled alias course inventory drifted at sync")
            elif canonical_aliases and (
                len(canonical_aliases) != 1
                or str(canonical_aliases[0].get('id', '')).lower() != approved_course_id.lower()
            ):
                raise InvalidControlledRun("canonical course URL is ambiguous at sync")
            existing = self.db.select_service_raise(
                'courses',
                filters=f"id=eq.{quote(approved_course_id, safe='')}",
                columns='id,institution_id,url,is_active,last_404_at',
                limit=2,
            )
            if len(existing) != 1:
                raise InvalidControlledRun("approved FG2 course ID is missing or ambiguous at sync")
            if (
                str(existing[0].get('institution_id')) != str(inst_id)
                or course_identity_url(existing[0].get('url') or '') != course_identity_url(source_url)
            ):
                raise InvalidControlledRun("approved FG2 course ID no longer matches its institution and URL")
        elif approved_course_bound:
            course_inventory = self._load_fg2_course_inventory()
            aliases = [
                row for row in course_inventory
                if isinstance(row, dict)
                and course_identity_url(row.get('url') or '') == course_identity_url(validated_url)
            ]
            if aliases:
                raise InvalidControlledRun("approved FG2 new-discovery URL now resolves to a course")
            # An empty approved course ID means this cohort item is a genuine
            # discovery. The inventory is only a collision check; never use its
            # first unrelated row as the upsert target.
            existing = []
        else:
            url_encoded = quote(str(url), safe='')
            existing = self.db.select_service_raise(
                'courses',
                filters=f"url=eq.{url_encoded}",
                columns='id,institution_id,is_active,last_404_at',
            )
        existing_course = existing[0] if existing else {}
        existing_inst_id = existing_course.get('institution_id')
        if (
            existing_course
            and str(existing_inst_id) != str(enriched['institution_id'])
        ):
            logger.error(f"Cross-institution URL collision for {url}")
            self.update_enriched_status(
                e_id,
                "error",
                error_msg="cross_institution_url_collision",
                existing_metadata=enriched.get('metadata'),
            )
            return False
        if approved_course_bound and existing_course:
            # Keep the database's exact URL spelling so the upsert targets the
            # approved row even when the incoming URL is a canonical alias.
            course_data['url'] = existing_course['url']
        manually_disabled = existing_course.get('last_404_at') is not None
        if manually_disabled:
            logger.info(f"⏭️ [SKIP] {name} — manually deactivated, skipping sync")
            self.update_enriched_status(
                e_id, "synced", existing_metadata=enriched.get('metadata')
            )
            return True

        existing_state = {}
        if existing_course.get('id'):
            existing_state_rows = self.db.select_service_raise(
                'course_editorial_state',
                filters=f"course_id=eq.{quote(str(existing_course['id']), safe='')}",
                columns='manual_overrides,field_sources,field_timestamps,manual_updated_at,editorial_status',
                limit=1,
            )
            existing_state = existing_state_rows[0] if existing_state_rows else {}
            if existing_state.get('editorial_status') == 'archived':
                logger.info(f"⏭️ [SKIP] {name} — archived editorial state, skipping course sync")
                self.update_enriched_status(
                    e_id, "synced", existing_metadata=enriched.get('metadata')
                )
                return True

        if (
            not is_real_enrichment
            and existing_course
        ):
            logger.info(
                f"⏭️ [SKIP] {name} — mock enrichment cannot overwrite a published course"
            )
            self.update_enriched_status(
                e_id, "synced", existing_metadata=enriched.get('metadata')
            )
            return True

        # Upsert to production courses
        self._verify_fg2_manifest_url_identity(enriched)
        res = self.db.upsert('courses', course_data, on_conflict="url")

        if res:
            synced_course = res[0] if isinstance(res, list) and res else res
            if isinstance(synced_course, dict):
                if approved_course_bound:
                    self._remember_fg2_course(synced_course)
                salary_base = lookup_market_salary(self.db, synced_course.get('category_id'), seniority_level)
                expected_salary, roi_months = compute_roi(
                    enriched.get('total_cost_est'),
                    salary_base,
                    enriched.get('degree_type'),
                )
                roi_payload = {"seniority_level": seniority_level}
                if expected_salary is not None:
                    roi_payload["expected_monthly_salary"] = expected_salary
                    roi_payload["roi_months"] = roi_months
                course_id = synced_course.get('id')
                if course_id:
                    if not existing_state:
                        existing_state_rows = self.db.select_service_raise(
                            'course_editorial_state',
                            filters=f"course_id=eq.{quote(str(course_id), safe='')}",
                            columns='manual_overrides,field_sources,field_timestamps,manual_updated_at,editorial_status',
                            limit=1,
                        )
                        existing_state = existing_state_rows[0] if existing_state_rows else {}
                    editorial_state = compute_editorial_state(
                        {**course_data, **synced_course},
                        manual_overrides=existing_state.get('manual_overrides') or {},
                        pipeline_timestamp=course_data["last_scraped_at"],
                        manual_timestamp=existing_state.get('manual_updated_at'),
                    )
                    field_timestamps = dict(editorial_state.field_timestamps)
                    existing_sources = existing_state.get('field_sources') or {}
                    existing_timestamps = existing_state.get('field_timestamps') or {}
                    if isinstance(existing_sources, dict) and isinstance(existing_timestamps, dict):
                        for field, source in editorial_state.field_sources.items():
                            if source == 'manual_override' and existing_sources.get(field, 'manual_override') == 'manual_override':
                                existing_timestamp = existing_timestamps.get(field)
                                if existing_timestamp:
                                    field_timestamps[field] = existing_timestamp
                    quality_payload = {
                        "quality_status": editorial_state.quality_status,
                        "missing_fields": editorial_state.missing_fields,
                        "field_sources": editorial_state.field_sources,
                        "field_timestamps": field_timestamps,
                    }
                    payload_hash = canonical_quality_hash(quality_payload)
                    self.db.rpc_raise('h2_update_course_quality', {
                        "p_course_id": str(course_id),
                        "p_missing_fields": quality_payload["missing_fields"],
                        "p_field_sources": quality_payload["field_sources"],
                        "p_field_timestamps": quality_payload["field_timestamps"],
                        "p_request_id": f"sync-vector:{CONTRACT_VERSION}:{e_id}:{payload_hash}",
                        "p_payload_hash": payload_hash,
                    })
                    try:
                        self.db.patch_exact_one_raise(
                            'courses',
                            filters=f"id=eq.{quote(str(course_id), safe='')}",
                            data=roi_payload,
                            expected_id=course_id,
                        )
                    except Exception:
                        logger.error(f"Error updating ROI fields for course {course_id}")
                        self.update_enriched_status(
                            e_id,
                            "error",
                            error_msg="roi_patch_failed",
                            existing_metadata=enriched.get('metadata'),
                        )
                        return False
            try:
                self._verify_canary_course_marker(course_data['url'])
            except Exception:
                logger.error(f"Canary provenance marker missing for course URL: {validated_url}")
                self.update_enriched_status(
                    e_id,
                    "error",
                    error_msg="canary_course_marker_missing",
                    existing_metadata=enriched.get('metadata'),
                )
                return False
            logger.info(f"Successfully synced to production courses: {name}")
            self.update_enriched_status(e_id, "synced")
            return True
        else:
            logger.error(f"Error syncing to production")
            self.update_enriched_status(
                e_id,
                "error",
                error_msg="DB Error",
                existing_metadata=enriched.get('metadata'),
            )
            return False

    def update_enriched_status(
        self, e_id, status, error_msg=None, existing_metadata=None
    ):
        identity = getattr(self, "_fg2_manifest_identity_by_enriched_id", {}).get(str(e_id))
        if identity is not None:
            self._verify_fg2_manifest_url_identity(identity)
        payload = {"status": status}
        if error_msg:
            metadata = dict(existing_metadata or {})
            metadata["error"] = error_msg
            payload["metadata"] = metadata
        self.db.patch_exact_one_raise(
            'enriched_programs',
            filters=f"id=eq.{quote(str(e_id), safe='')}",
            data=payload,
            expected_id=e_id,
        )

def main():
    import argparse
    parser = argparse.ArgumentParser(description="Run sync vector worker")
    parser.add_argument("--institution-id", help="Optional exact institution UUID for a cohort-limited run")
    parser.add_argument("--limit", type=int, default=None, help="Maximum enriched records to sync")
    parser.add_argument("--cohort-manifest", help="Exact controlled-run manifest; disables global queue selection")
    parser.add_argument("--cohort-manifest-sha256", help="Expected manifest digest from the harvesting job")
    args = parser.parse_args()

    try:
        args.cohort_manifest_sha256 = require_manifest_sha256(
            args.cohort_manifest, args.cohort_manifest_sha256
        )
    except InvalidControlledRun as exc:
        parser.error(str(exc))

    cohort_manifest = None
    if args.cohort_manifest:
        cohort_manifest = FG2CohortManifest.load(
            args.cohort_manifest,
            expected_sha256=args.cohort_manifest_sha256,
            expected_run_id=os.getenv("GITHUB_RUN_ID", ""),
            expected_run_attempt=int(os.getenv("GITHUB_RUN_ATTEMPT", "")),
            expected_source_sha=os.getenv("GITHUB_SHA", ""),
            expected_approved_lot_selection=os.getenv("FG2_APPROVED_LOT_SELECTION", "").strip() or None,
            allow_empty=True,
        )

    # StudIAMatch-Docs: .context/componentes/pipeline.md#recuperacion-fg2-acotada-enrichment-y-sync-2026-11-24
    recovery_mode = bool(
        cohort_manifest is not None
        and cohort_manifest.payload.get("recovery_source", {}).get("mode") == "enrichment_sync_only"
    )

    worker = SyncVectorWorker()
    guard = TimeGuard(max_seconds=1800, logger=logger)
    pending = worker.get_pending_enriched(
        limit=args.limit,
        institution_id=args.institution_id,
        cohort_manifest=cohort_manifest,
    )
    if recovery_mode:
        expected_ids = set(cohort_manifest.staging_ids)
        actual_id_list = [
            str(record.get("_fg2_manifest_staging_id", "")).lower()
            for record in pending if isinstance(record, dict)
        ]
        actual_ids = set(actual_id_list)
        if len(pending) != len(expected_ids) or len(actual_id_list) != len(actual_ids) or actual_ids != expected_ids:
            logger.error("FG2_SYNC_ABORT stage=recovery_scope category=cohort_state_drift")
            sys.exit(1)
    logger.info(f"Found {len(pending)} pending enriched records.")
    synced = 0
    failed = 0
    partial = False
    synced_enriched_ids = set()
    for record in pending:
        if guard.should_exit:
            logger.warning(f"⚠️ [TIME_GUARD] Shutdown durante sync. Synced: {synced}/{len(pending)}")
            partial = True
            break
        if worker.sync_to_production(record):
            synced += 1
            synced_enriched_ids.add(str(record.get("id") or "").lower())
        else:
            failed += 1
        guard.tick(every=50)
    logger.info(f"Sync batch complete. Synced: {synced}/{len(pending)} | Failed: {failed} | Time: {guard.elapsed_hours:.2f}h")
    if reviewed_exact_progress_missing(cohort_manifest, synced):
        logger.error("FG2_REVIEWED_EXACT_PROGRESS stage=sync result=FAIL category=zero_effective_syncs")
        sys.exit(1)
    if not failed and not partial and cohort_manifest is not None:
        try:
            for resolution in cohort_manifest.payload.get("resolved_staging_aliases", []):
                if isinstance(resolution, dict) and resolution.get("basis") == "versioned_owner_decision":
                    worker._persist_scheduled_alias_transition(
                        cohort_manifest,
                        resolution,
                        synced_enriched_ids,
                    )
        except Exception as exc:
            reason_code = (
                _SCHEDULED_ALIAS_TRANSITION_FAILURE_CODES.get(str(exc), "invalid_controlled_run")
                if isinstance(exc, InvalidControlledRun)
                else type(exc).__name__
            )
            logger.error(
                "FG2_SYNC_ABORT stage=scheduled_alias_transition category=%s reason=%s",
                type(exc).__name__, reason_code,
            )
            sys.exit(1)
    sys.exit(1 if failed or partial else 0)


if __name__ == "__main__":
    main()
