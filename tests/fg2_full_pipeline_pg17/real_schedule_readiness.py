"""Read-only gate for real-web FG2 rehearsal readiness from a Pro snapshot."""
from __future__ import annotations

import ast
import hashlib
import os
from pathlib import Path
import re
import subprocess
from typing import Any
from urllib.parse import urljoin

from scripts.core.fg2_bounded_run import course_identity_url
from scripts.shared.utils import normalize_url


ACTIONABLE_STAGING_STATUSES = frozenset({"discovered", "processed"})
PROTECTED_STAGING_STATUSES = frozenset({"pending", "processing", "discarded", "skipped", "error"})
FRESHNESS_EXCLUSION = "freshness_guard_recent_harvest_gt_50_rows"
LOCAL_TRIAL_SOURCE_SNAPSHOT_SHA256 = "3ac7b3f2cff1c58d5093d924eb10b7da4dd208efa326cc4cebbeee6895d5a159"
LOCAL_TRIAL_MAIN_SHA = "c0bf60cb66cae83718c4e8463dae12e90d82cf56"
LOCAL_TRIAL_REPAIR_SQL_SHA256 = "789f175fa330c193f7af137e86cf837da474e62aa75effb8bf2d706923ddc5c6"
LOCAL_TRIAL_REPAIR_IDS = frozenset({
    "0abf1760-418e-470a-9c82-819b6e8d8e5f",
    "1267f399-30d2-4163-9868-6d43fab6cd9f",
    "9ed44374-bfe3-45d3-a5d0-e5ea9e2af8a5",
    "d1292660-9d84-46ac-8d3c-00d4d7f69b0b",
    "ec7441d5-a85d-4173-acdc-6b760e87236b",
})


def selector_snapshot_binding_matches(
    snapshot: dict[str, Any], selector: dict[str, Any], snapshot_file_sha256: str
) -> bool:
    """Bind normal selector inputs or the one reviewed status-only PG17 trial.

    The derived trial may carry a selector from its exact original Pro snapshot,
    but only with the known local-only repair marker and source digest.
    """
    if selector.get("main_sha") != snapshot.get("main_sha"):
        return False
    if selector.get("snapshot_sha256") == snapshot_file_sha256:
        return True
    repair = snapshot.get("local_trial_status_repair")
    rows = repair.get("rows") if isinstance(repair, dict) else None
    valid_rows = (
        isinstance(rows, list)
        and all(isinstance(row, str) for row in rows)
        and len(rows) == len(LOCAL_TRIAL_REPAIR_IDS)
        and set(rows) == LOCAL_TRIAL_REPAIR_IDS
    )
    return (
        snapshot.get("main_sha") == LOCAL_TRIAL_MAIN_SHA
        and snapshot.get("source_snapshot_sha256") == LOCAL_TRIAL_SOURCE_SNAPSHOT_SHA256
        and selector.get("snapshot_sha256") == LOCAL_TRIAL_SOURCE_SNAPSHOT_SHA256
        and isinstance(repair, dict)
        and repair.get("scope") == "disposable_pg17_only"
        and repair.get("sql_sha256") == LOCAL_TRIAL_REPAIR_SQL_SHA256
        and repair.get("changed_columns") == ["status"]
        and valid_rows
    )


def _unique_complete_alias_lineage(
    snapshot: dict[str, Any], rows: list[dict[str, Any]], owner_id: str, seed_identity: str
) -> dict[str, str] | None:
    """Mirror the production harvester's narrow, read-only alias resolution."""
    if len(rows) != 2:
        return None
    try:
        normalized_identity = course_identity_url(seed_identity)
    except (TypeError, ValueError):
        return None
    if not normalized_identity:
        return None

    def safe_course_identity(value: Any) -> str | None:
        try:
            return course_identity_url(str(value or ""))
        except (TypeError, ValueError):
            return None
    for row in rows:
        row_identity = normalize_url(
            row.get("canonical_url") or row.get("effective_url") or row.get("url") or ""
        )
        if (
            not isinstance(row.get("id"), str)
            or str(row.get("institution_id") or "").lower() != owner_id
            or row.get("status") != "processed"
            or not re.fullmatch(r"[0-9a-f]{64}", str(row.get("content_hash") or ""))
            or row_identity != seed_identity
        ):
            return None

    cleansed_rows = snapshot.get("cleansed")
    enriched_rows = snapshot.get("enriched")
    courses = snapshot.get("courses")
    if not all(isinstance(value, list) for value in (cleansed_rows, enriched_rows, courses)):
        return None
    cleansed_by_staging = {
        str(row.get("id") or "").lower(): []
        for row in rows
        if isinstance(row.get("id"), str) and row["id"]
    }
    if len(cleansed_by_staging) != len(rows):
        return None
    for child in cleansed_rows:
        if isinstance(child, dict) and str(child.get("staging_id") or "").lower() in cleansed_by_staging:
            cleansed_by_staging[str(child["staging_id"]).lower()].append(child)
    winners = [staging_id for staging_id, children in cleansed_by_staging.items() if len(children) == 1]
    if len(winners) != 1 or any(len(children) > 1 for children in cleansed_by_staging.values()):
        return None
    selected_id = winners[0]
    clean = cleansed_by_staging[selected_id][0]
    clean_id = str(clean.get("id") or "").lower()
    if (
        not clean_id
        or str(clean.get("institution_id") or "").lower() != owner_id
        or clean.get("status") != "enriched"
        or safe_course_identity(clean.get("url")) != normalized_identity
    ):
        return None
    enriched = [
        row for row in enriched_rows
        if isinstance(row, dict) and str(row.get("cleansed_id") or "").lower() == clean_id
    ]
    if len(enriched) != 1:
        return None
    enriched_id = str(enriched[0].get("id") or "").lower()
    if (
        not enriched_id
        or str(enriched[0].get("institution_id") or "").lower() != owner_id
        or enriched[0].get("status") != "synced"
        or safe_course_identity(enriched[0].get("url")) != normalized_identity
    ):
        return None
    matching_courses = [
        row for row in courses
        if isinstance(row, dict)
        and str(row.get("institution_id") or "").lower() == owner_id
        and safe_course_identity(row.get("url")) == normalized_identity
    ]
    if len(matching_courses) != 1:
        return None
    course_id = str(matching_courses[0].get("id") or "").lower()
    if not course_id:
        return None
    ignored_ids = [str(row["id"]).lower() for row in rows if str(row["id"]).lower() != selected_id]
    if len(ignored_ids) != 1:
        return None
    return {
        "selected_staging_id": selected_id,
        "ignored_staging_id": ignored_ids[0],
        "cleansed_id": clean_id,
        "enriched_id": enriched_id,
        "course_id": course_id,
    }


SCHEDULE_ENV_READERS = {
    "main_ref_guard": (".github/workflows/production_pipeline.yml",),
    "production_control_preflight": (".github/scripts/production_control_preflight.sh",),
    "harvesting": (
        "scripts/core/master_orchestrator.py",
        "scripts/core/fg2_bounded_run.py",
        "scripts/core/universal_harvester.py",
        "scripts/core/profile_onboarding.py",
        "scripts/shared/db_client.py",
        "scripts/shared/utils.py",
        "tests/fg2_full_pipeline_pg17/run_entrypoint.py",
        "tests/fg2_local_auth_adapter/sitecustomize.py",
        "tests/fg2_local_auth_adapter/fg2_real_external_policy.py",
    ),
    "cleansing": (
        "scripts/core/cleansing_worker.py",
        "scripts/core/fg2_bounded_run.py",
        "scripts/shared/db_client.py",
        "scripts/shared/utils.py",
        "tests/fg2_full_pipeline_pg17/run_entrypoint.py",
        "tests/fg2_local_auth_adapter/sitecustomize.py",
        "tests/fg2_local_auth_adapter/fg2_real_external_policy.py",
    ),
    "enrichment": (
        "scripts/core/enrichment_worker.py",
        "scripts/core/fg2_bounded_run.py",
        "scripts/shared/db_client.py",
        "scripts/shared/utils.py",
        "scripts/shared/openai_capacity.py",
        "tests/fg2_full_pipeline_pg17/run_entrypoint.py",
        "tests/fg2_local_auth_adapter/sitecustomize.py",
        "tests/fg2_local_auth_adapter/fg2_real_external_policy.py",
    ),
    "sync": (
        "scripts/core/sync_vector_worker.py",
        "scripts/core/fg2_bounded_run.py",
        "scripts/shared/db_client.py",
        "scripts/shared/utils.py",
        "tests/fg2_full_pipeline_pg17/run_entrypoint.py",
        "tests/fg2_local_auth_adapter/sitecustomize.py",
        "tests/fg2_local_auth_adapter/fg2_real_external_policy.py",
    ),
    "audit": (),
}

_SECRET_BINDINGS = {
    "SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_URL", "NEXT_SUPABASE_PUBLISHABLE_KEY",
    "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY", "NEXT_SUPABASE_SECRET_KEY",
    "OPENAI_API_KEY", "CF_API_TOKEN", "CF_ACCOUNT_ID", "GH_TOKEN",
}
_PROVIDER_BINDINGS = {"OPENAI_API_KEY"}
_PROXY_NAMES = {"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"}
_PROFILE_DIAGNOSTIC_NAMES = {
    "FG2_PROFILE_DIAGNOSTICS_ENABLED", "FG2_PROFILE_DIAGNOSTIC_SLUGS",
    "FG2_PROFILE_DIAGNOSTIC_PERSIST_ENABLED", "FG2_PROFILE_AUTO_ACTIVATE_VERIFIED",
}
_WORKFLOW_EXPR_VALUES = {
    "FG2_BOUNDED_FIRST_RUN": "false",
    "FG2_RESUME_ENRICHMENT": "false",
    "FG2_RECOVERY_ENRICHMENT": "false",
    "FG2_CONTROLLED_FIRST_RUN": "false",
    "FG2_SCHEDULED_COHORT": "true",
    "FG2_COHORT_SCOPED": "true",
    "FG2_REQUIRE_REAL_PROVIDER": "true",
    "FG2_APPROVED_LOT_SELECTION": "rotation_prefix",
    "FG2_APPROVED_LOT_REFERENCE": "",
    "FG2_APPROVED_LOT_SHA256": "",
    "FG2_APPROVED_LOT_MANIFEST_B64": "",
}

# These are harness controls, not production-workflow inputs. Keep the exact
# names explicit: the matrix must not treat every FG2_* variable as approved.
_HARNESS_MODE_ENV_NAMES = (
    "FG2_LOCAL_FIXTURE_PROFILE_ONLY",
    "FG2_OFFLINE_FULL_REHEARSAL",
    "FG2_OFFLINE_REQUIRE_RETAINED_CAPTURE_REPLAY",
    "FG2_REAL_SERVICE_REHEARSAL",
)
_HARNESS_MODE_ENVIRONMENT = {
    "offline_retained_capture_replay": {
        "values": {
            "FG2_LOCAL_FIXTURE_PROFILE_ONLY": "1 only in explicit-clock selector subprocesses",
            "FG2_OFFLINE_FULL_REHEARSAL": "1 to select offline runner; also 1 in explicit-clock selector subprocesses",
            "FG2_OFFLINE_REQUIRE_RETAINED_CAPTURE_REPLAY": "1 only in explicit-clock selector subprocesses",
            "FG2_REAL_SERVICE_REHEARSAL": "unset (effective default 0)",
        },
        "scope": "local harness only; the three selector flags are passed for the bound second/third window, not production worker YAML",
        "source_paths": [
            "tests/fg2_full_pipeline_pg17/offline_current_snapshot_rehearsal.inc.sh",
            "tests/fg2_full_pipeline_pg17/run_entrypoint.py",
            "tests/fg2_full_pipeline_pg17/run_current_snapshot_selector.sh",
        ],
    },
    "real_service_rehearsal": {
        "values": {
            "FG2_LOCAL_FIXTURE_PROFILE_ONLY": "unset (effective default 0)",
            "FG2_OFFLINE_FULL_REHEARSAL": "unset (effective default 0)",
            "FG2_OFFLINE_REQUIRE_RETAINED_CAPTURE_REPLAY": "unset (effective default 0)",
            "FG2_REAL_SERVICE_REHEARSAL": "1 (explicit runner opt-in)",
        },
        "scope": "local real-service harness selector; not a production workflow variable or worker-process binding",
        "source_paths": [
            "tests/fg2_full_pipeline_pg17/run_current_snapshot_selector.sh",
            "tests/fg2_full_pipeline_pg17/real_service_rehearsal.inc.sh",
        ],
    },
}
_HARNESS_MODE_LOCAL_BINDING_SOURCES = {
    "FG2_LOCAL_FIXTURE_PROFILE_ONLY": "mode-scoped local harness control; see harness_mode_environment; absent from production workflow",
    "FG2_OFFLINE_FULL_REHEARSAL": "mode-scoped local harness control; see harness_mode_environment; absent from production workflow",
    "FG2_OFFLINE_REQUIRE_RETAINED_CAPTURE_REPLAY": "mode-scoped local harness control; see harness_mode_environment; absent from production workflow",
    "FG2_REAL_SERVICE_REHEARSAL": "mode-scoped local harness control; see harness_mode_environment; absent from production workflow",
}


def _yaml_scalar(raw: str) -> str:
    value = raw.strip()
    if not value:
        return ""
    if value[:1] in {"'", '"'}:
        quote = value[0]
        end = value.find(quote, 1)
        if end >= 0:
            return value[1:end]
    return re.split(r"\s+#", value, maxsplit=1)[0].strip()


def extract_workflow_env_entries(workflow_path: Path) -> list[dict[str, str]]:
    """Read literal YAML env maps without importing a YAML package.

    The production workflow only uses flat env maps. Block scalars are skipped
    so shell/Python text inside ``run: |`` cannot be misread as YAML keys.
    """
    lines = workflow_path.read_text(encoding="utf-8").splitlines()
    entries: list[dict[str, str]] = []
    in_jobs = False
    current_job = "workflow"
    current_step = "job"
    index = 0
    while index < len(lines):
        line = lines[index]
        if line == "jobs:":
            in_jobs = True
        if in_jobs:
            job_match = re.match(r"^  ([A-Za-z0-9_-]+):\s*(?:#.*)?$", line)
            if job_match and job_match.group(1) not in {"jobs"}:
                current_job = job_match.group(1)
                current_step = "job"
            step_match = re.match(r"^      - name:\s*(.+?)\s*$", line)
            if step_match:
                current_step = _yaml_scalar(step_match.group(1))
        block_match = re.match(r"^(\s*)env:\s*(?:#.*)?$", line)
        if in_jobs and block_match:
            indent = len(block_match.group(1))
            cursor = index + 1
            while cursor < len(lines):
                candidate = lines[cursor]
                if candidate.strip() and len(candidate) - len(candidate.lstrip(" ")) <= indent:
                    break
                candidate_indent = len(candidate) - len(candidate.lstrip(" "))
                value_match = (
                    re.match(r"^([A-Za-z_][A-Za-z0-9_]*):\s*(.*?)\s*$", candidate[indent + 2 :])
                    if candidate_indent == indent + 2 else None
                )
                if value_match:
                    entries.append({
                        "job": current_job,
                        "step": current_step,
                        "variable": value_match.group(1),
                        "expression": _yaml_scalar(value_match.group(2)),
                    })
                cursor += 1
            index = cursor
            continue
        # Ignore nested text in multiline shell/Python blocks.
        run_match = re.match(r"^(\s*)run:\s*[|>]", line)
        if run_match:
            indent = len(run_match.group(1))
            cursor = index + 1
            while cursor < len(lines):
                candidate = lines[cursor]
                if candidate.strip() and len(candidate) - len(candidate.lstrip(" ")) <= indent:
                    break
                cursor += 1
            index = cursor
            continue
        index += 1
    return entries


def extract_workflow_run_blocks(workflow_path: Path) -> list[dict[str, str]]:
    """Extract literal ``run: |`` scripts for exact offline subprocess checks."""
    lines = workflow_path.read_text(encoding="utf-8").splitlines()
    blocks: list[dict[str, str]] = []
    in_jobs = False
    current_job = "workflow"
    current_step = "job"
    index = 0
    while index < len(lines):
        line = lines[index]
        if line == "jobs:":
            in_jobs = True
        if in_jobs:
            job_match = re.match(r"^  ([A-Za-z0-9_-]+):\s*(?:#.*)?$", line)
            if job_match:
                current_job = job_match.group(1)
                current_step = "job"
            step_match = re.match(r"^      - name:\s*(.+?)\s*$", line)
            if step_match:
                current_step = _yaml_scalar(step_match.group(1))
        run_match = re.match(r"^(\s*)run:\s*[|>]\s*(?:#.*)?$", line)
        if in_jobs and run_match:
            indent = len(run_match.group(1))
            cursor = index + 1
            body: list[str] = []
            while cursor < len(lines):
                candidate = lines[cursor]
                if candidate.strip() and len(candidate) - len(candidate.lstrip(" ")) <= indent:
                    break
                body.append(candidate)
                cursor += 1
            nonempty = [len(row) - len(row.lstrip(" ")) for row in body if row.strip()]
            strip_indent = min(nonempty) if nonempty else indent + 2
            blocks.append({
                "job": current_job,
                "step": current_step,
                "script": "\n".join(row[strip_indent:] if row.strip() else "" for row in body).rstrip() + "\n",
            })
            index = cursor
            continue
        inline_run_match = re.match(r"^(\s*)run:\s+([^|>].*?)\s*$", line)
        if in_jobs and inline_run_match:
            command = inline_run_match.group(2).strip()
            if command:
                blocks.append({
                    "job": current_job,
                    "step": current_step,
                    "script": command + "\n",
                })
        index += 1
    return blocks


def extract_workflow_job_conditions(workflow_path: Path) -> dict[str, str]:
    lines = workflow_path.read_text(encoding="utf-8").splitlines()
    conditions: dict[str, str] = {}
    in_jobs = False
    current_job: str | None = None
    index = 0
    while index < len(lines):
        line = lines[index]
        if line == "jobs:":
            in_jobs = True
        if in_jobs:
            job_match = re.match(r"^  ([A-Za-z0-9_-]+):\s*(?:#.*)?$", line)
            if job_match:
                current_job = job_match.group(1)
            if current_job and re.match(r"^    if:\s*(?:[|>][-+]?)?\s*(.*?)\s*$", line):
                match = re.match(r"^    if:\s*(?:[|>][-+]?)?\s*(.*?)\s*$", line)
                assert match is not None
                value = match.group(1)
                if value:
                    conditions[current_job] = value
                else:
                    collected: list[str] = []
                    cursor = index + 1
                    while cursor < len(lines):
                        candidate = lines[cursor]
                        if candidate.strip() and len(candidate) - len(candidate.lstrip(" ")) <= 4:
                            break
                        if candidate.strip():
                            collected.append(candidate.strip())
                        cursor += 1
                    conditions[current_job] = " ".join(collected)
                    index = cursor
                    continue
        index += 1
    return conditions


def extract_workflow_job_needs(workflow_path: Path) -> dict[str, list[str]]:
    """Capture the workflow dependency graph without a YAML dependency."""
    lines = workflow_path.read_text(encoding="utf-8").splitlines()
    result: dict[str, list[str]] = {}
    in_jobs = False
    current_job: str | None = None
    for line in lines:
        if line == "jobs:":
            in_jobs = True
            continue
        if not in_jobs:
            continue
        job_match = re.match(r"^  ([A-Za-z0-9_-]+):\s*(?:#.*)?$", line)
        if job_match:
            current_job = job_match.group(1)
            continue
        needs_match = re.match(r"^    needs:\s*(.*?)\s*$", line)
        if not current_job or not needs_match:
            continue
        value = needs_match.group(1)
        if value.startswith("[") and value.endswith("]"):
            dependencies = [item.strip() for item in value[1:-1].split(",") if item.strip()]
        elif value:
            dependencies = [value]
        else:
            dependencies = []
        result[current_job] = dependencies
    return result


def _literal_environment_names(path: Path) -> set[str]:
    text = path.read_text(encoding="utf-8")
    names = set(re.findall(r"os\.getenv\(\s*['\"]([A-Z][A-Z0-9_]*)", text))
    names.update(re.findall(r"os\.environ\.get\(\s*['\"]([A-Z][A-Z0-9_]*)", text))
    names.update(re.findall(r"os\.environ\[\s*['\"]([A-Z][A-Z0-9_]*)", text))
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return names
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant):
            if isinstance(node.args[0].value, str) and re.fullmatch(r"[A-Z][A-Z0-9_]*", node.args[0].value):
                func = node.func
                if isinstance(func, ast.Attribute) and func.attr == "getenv":
                    names.add(node.args[0].value)
                elif isinstance(func, ast.Attribute) and func.attr == "get" and isinstance(func.value, ast.Name) and func.value.id == "env":
                    names.add(node.args[0].value)
                elif isinstance(func, ast.Attribute) and func.attr == "get" and isinstance(func.value, ast.Attribute):
                    if isinstance(func.value.value, ast.Name) and func.value.value.id == "os" and func.value.attr == "environ":
                        names.add(node.args[0].value)
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute):
            if isinstance(node.value.value, ast.Name) and node.value.value.id == "os" and node.value.attr == "environ":
                key = node.slice
                if isinstance(key, ast.Constant) and isinstance(key.value, str) and re.fullmatch(r"[A-Z][A-Z0-9_]*", key.value):
                    names.add(key.value)
    return names


def _shell_environment_names(path: Path) -> set[str]:
    """Collect shell parameter and direct variable reads for the matrix."""
    text = path.read_text(encoding="utf-8")
    names = set(re.findall(r"\$\{([A-Z][A-Z0-9_]*)(?=[:}?\[])|\$([A-Z][A-Z0-9_]*)", text))
    flattened: set[str] = set()
    for pair in names:
        flattened.update(item for item in pair if item)
    return flattened


def build_schedule_variable_matrix(
    repo_root: Path,
    workflow_path: Path,
    *,
    base_sha: str,
    candidate_tree: str,
    diff_sha256: str,
    selector_sha256: str,
    simulated_sha: str,
    run_ids: dict[str, str],
    job_start_epochs: dict[str, int],
    paths_by_stage: dict[str, dict[str, str]],
) -> dict[str, Any]:
    """Build a per-job matrix from workflow YAML and direct env readers."""
    workflow_env = extract_workflow_env_entries(workflow_path)
    yaml_by_scope: dict[tuple[str, str], dict[str, str]] = {}
    for item in workflow_env:
        yaml_by_scope.setdefault((item["job"], item["step"]), {})[item["variable"]] = item["expression"]
    stage_specs = {
        "main_ref_guard": ("main_ref_guard", "Reject non-main execution", ()),
        "second_pass_main_ref_guard": ("main_ref_guard", "Reject non-main execution", ()),
        "production_control_preflight": ("production_control_preflight", "Resolve production controls", ()),
        "second_pass_production_control_preflight": ("production_control_preflight", "Resolve production controls", ()),
        "harvesting_job_start": ("phase_1_harvesting", "Set Job Start Time", ()),
        "second_pass_harvesting_job_start": ("phase_1_harvesting", "Set Job Start Time", ()),
        "harvesting_preflight": ("phase_1_harvesting", "Verify production controls for the selected FG2 path", ()),
        "second_pass_harvesting_preflight": ("phase_1_harvesting", "Verify production controls for the selected FG2 path", ()),
        "harvesting": ("phase_1_harvesting", "Run Master Orchestrator (Harvest or Recovery Manifest)", SCHEDULE_ENV_READERS["harvesting"]),
        "second_pass_harvesting": ("phase_1_harvesting", "Run Master Orchestrator (Harvest or Recovery Manifest)", SCHEDULE_ENV_READERS["harvesting"]),
        "cleansing_preflight": ("phase_1_5_cleansing", "Verify production controls before mutating station", ()),
        "second_pass_cleansing_preflight": ("phase_1_5_cleansing", "Verify production controls before mutating station", ()),
        "cleansing_restore": ("phase_1_5_cleansing", "Restore exact controlled cohort manifest", ()),
        "second_pass_cleansing_restore": ("phase_1_5_cleansing", "Restore exact controlled cohort manifest", ()),
        "cleansing": ("phase_1_5_cleansing", "Run Cleansing Worker", SCHEDULE_ENV_READERS["cleansing"]),
        "second_pass_cleansing": ("phase_1_5_cleansing", "Run Cleansing Worker", SCHEDULE_ENV_READERS["cleansing"]),
        "enrichment_preflight": ("phase_2_enrichment", "Verify production controls before mutating station", ()),
        "second_pass_enrichment_preflight": ("phase_2_enrichment", "Verify production controls before mutating station", ()),
        "enrichment_restore": ("phase_2_enrichment", "Restore exact controlled cohort manifest", ()),
        "second_pass_enrichment_restore": ("phase_2_enrichment", "Restore exact controlled cohort manifest", ()),
        "enrichment": ("phase_2_enrichment", "OpenAI Enrichment", SCHEDULE_ENV_READERS["enrichment"]),
        "second_pass_enrichment": ("phase_2_enrichment", "OpenAI Enrichment", SCHEDULE_ENV_READERS["enrichment"]),
        "sync_preflight": ("phase_3_sync", "Verify production controls before mutating station", ()),
        "second_pass_sync_preflight": ("phase_3_sync", "Verify production controls before mutating station", ()),
        "sync_restore": ("phase_3_sync", "Restore exact controlled cohort manifest", ()),
        "second_pass_sync_restore": ("phase_3_sync", "Restore exact controlled cohort manifest", ()),
        "sync": ("phase_3_sync", "Sync to Production Courses", SCHEDULE_ENV_READERS["sync"]),
        "second_pass_sync": ("phase_3_sync", "Sync to Production Courses", SCHEDULE_ENV_READERS["sync"]),
        "audit": ("phase_4_audit", "Declare CA1-only audit boundary", SCHEDULE_ENV_READERS["audit"]),
        "second_pass_audit": ("phase_4_audit", "Declare CA1-only audit boundary", SCHEDULE_ENV_READERS["audit"]),
    }
    context = {
        "GITHUB_EVENT_NAME": ("schedule", "local simulated schedule metadata; not a GitHub event"),
        "GITHUB_REF": ("refs/heads/main", "local simulated schedule metadata; not a remote ref"),
        "GITHUB_REF_NAME": ("main", "local simulated schedule metadata; not a remote ref"),
        "GITHUB_RUN_ATTEMPT": ("1", "local numeric fixture metadata"),
        "GITHUB_SHA": (simulated_sha, "synthetic fixture identity bound to base/tree/diff; not GitHub SHA"),
        "GITHUB_WORKSPACE": ("/workspace", "read-only checkout bind"),
        "RUNNER_OS": ("Linux container", "hosted Actions runner not asserted"),
        "RUNNER_ARCH": ("x64 container", "hosted Actions runner not asserted"),
    }
    local_only = {
        "PYTHONIOENCODING": ("utf-8", "workflow job env"),
        "PYTHONDONTWRITEBYTECODE": ("1", "local-only bytecode/cache isolation; absent from workflow"),
        "PYTHON_DOTENV_DISABLED": ("1", "local secret-isolation control; absent from workflow"),
        "PYTHONPATH": ("/workspace/tests/fg2_local_auth_adapter:/workspace", "local auth/deny-egress adapter plus checkout; workflow workers do not set this"),
        "SUPABASE_URL": ("http://postgrest:3000", "local PostgREST only; Pro URL is never copied"),
        "NEXT_PUBLIC_SUPABASE_URL": ("http://postgrest:3000", "local PostgREST only; Pro URL is never copied"),
        "NEXT_SUPABASE_PUBLISHABLE_KEY": ("fixture-only value redacted", "local JWT adapter; not Pro gateway auth"),
        "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY": ("fixture-only value redacted", "local JWT adapter; not Pro gateway auth"),
        "NEXT_SUPABASE_SECRET_KEY": ("fixture-only service role redacted", "local JWT adapter; not Pro gateway auth"),
        "FG2_FIXTURE_JWT_SECRET": ("random fixture-only signing key redacted", "local PostgREST JWT bridge"),
        "FG2_FIXTURE_PUBLISHABLE_API_KEY": ("fixture-only key redacted", "local PostgREST adapter"),
        "FG2_FIXTURE_SECRET_API_KEY": ("fixture-only key redacted", "local PostgREST adapter"),
        "FG2_LOCAL_SCHEDULE_SIMULATION": ("1", "local-only evidence marker"),
        "FG2_LOCAL_SCHEDULE_PREFLIGHT_ONLY": ("1", "hard-deny public transport before socket; no fake response"),
        "FG2_LOCAL_DB_MAX_WRITES": ("100 per process", "local adapter bound; writes can reach only isolated PG17"),
        "FG2_LOCAL_PROCESS_STAGE": ("stage-specific", "local evidence marker"),
        "FG2_SCHEDULE_EVIDENCE_DIR": ("/runner/evidence", "isolated local evidence mount"),
        "FG2_LOCAL_REQUIRE_PROVIDER_BINDINGS": ("1 in Enrichment only", "private binding check; no provider call"),
        "FG2_LOCAL_FIXTURE_PROFILE_ONLY": ("mode-scoped; see harness_mode_environment", _HARNESS_MODE_LOCAL_BINDING_SOURCES["FG2_LOCAL_FIXTURE_PROFILE_ONLY"]),
        "FG2_OFFLINE_FULL_REHEARSAL": ("mode-scoped; see harness_mode_environment", _HARNESS_MODE_LOCAL_BINDING_SOURCES["FG2_OFFLINE_FULL_REHEARSAL"]),
        "FG2_OFFLINE_REQUIRE_RETAINED_CAPTURE_REPLAY": ("mode-scoped; see harness_mode_environment", _HARNESS_MODE_LOCAL_BINDING_SOURCES["FG2_OFFLINE_REQUIRE_RETAINED_CAPTURE_REPLAY"]),
        "FG2_REAL_SERVICE_REHEARSAL": ("mode-scoped; see harness_mode_environment", _HARNESS_MODE_LOCAL_BINDING_SOURCES["FG2_REAL_SERVICE_REHEARSAL"]),
        "FORCE_JAVASCRIPT_ACTIONS_TO_NODE24": ("true", "Actions metadata only; local container does not execute hosted Node"),
        "F10_PRODUCTION_CANARY_RUN_ID": ("unset", "not a canary path"),
        "F99_CERTIFICATION_CANARY_RUN_ID": ("unset", "not a certification path"),
        "GH_TOKEN": ("unset", "recovery-only GitHub API path skipped for schedule"),
        "TIME_GUARD_SECONDS": ("unset; shared default=20400 seconds", "scripts/shared/utils.py"),
        "FG2_FIXTURE_TRACE_FAILURE_FILE": ("unset", "synthetic response route disabled"),
    }
    n_a_names = {
        "FG2_REAL_EGRESS_MODE", "FG2_REAL_EGRESS_APPROVED", "FG2_REAL_EGRESS_APPROVED_EFFECTS_SHA256",
        "FG2_REAL_EFFECT_PHASE", "FG2_REAL_DB_TARGET", "FG2_REAL_DB_WRITE_MODE",
        "FG2_REAL_WEB_HOSTS", "FG2_REAL_OPENAI_MAX_CALLS", "FG2_REAL_CLOUDFLARE_MAX_CALLS",
        "FG2_REAL_WEB_MAX_REQUESTS", "FG2_REAL_WEB_MAX_REQUESTS_PER_HOST", "FG2_REAL_LOCAL_DB_MAX_WRITES",
        "FG2_REAL_EGRESS_BASE_SHA", "FG2_REAL_EGRESS_CANDIDATE_TREE", "FG2_REAL_EGRESS_DIFF_SHA256",
        "FG2_REAL_EGRESS_SNAPSHOT_SHA256", "FG2_REAL_EGRESS_LOCAL_TRIAL_STATE_SHA256",
        "FG2_REAL_EGRESS_SELECTOR_SHA256",
        "FG2_REAL_EGRESS_PRO_SCHEMA_SHA256", "FG2_REAL_EGRESS_WORKFLOW_SHA256",
        "FG2_REAL_SECOND_ENRICHMENT_EFFECTS_SHA256",
        "FG2_REAL_EGRESS_LEDGER", "FG2_REAL_EGRESS_RESERVATION_PATH",
        "FG2_REAL_RESPONSE_DIR", "FG2_LOCAL_OPENAI_KEY_FILE",
        "FG2_LOCAL_CLOUDFLARE_ACCOUNT_ID_FILE", "FG2_LOCAL_CLOUDFLARE_API_TOKEN_FILE",
        "FG2_LOCAL_SCHEDULE_EXPORT_MANIFEST",
    }
    rows: list[dict[str, Any]] = []
    unresolved: set[str] = set()
    for stage, (job, step, readers) in stage_specs.items():
        yaml_values = dict(yaml_by_scope.get((job, "job"), {}))
        yaml_values.update(yaml_by_scope.get((job, step), {}))
        names = set(yaml_values)
        for relative in readers:
            path = repo_root / relative
            if path.suffix == ".py":
                names.update(_literal_environment_names(path))
            elif path.suffix == ".sh":
                names.update(_shell_environment_names(path))
            elif path.suffix in {".yml", ".yaml"}:
                # A YAML guard's readers are its own exact run-block env and
                # step-level expressions, already represented by yaml_values.
                pass
        names.update({
            "GITHUB_EVENT_NAME", "GITHUB_REF", "GITHUB_REF_NAME", "GITHUB_RUN_ID",
            "GITHUB_RUN_ATTEMPT", "GITHUB_SHA", "RUNNER_TEMP", "GITHUB_OUTPUT",
            "GITHUB_ENV", "GITHUB_STEP_SUMMARY", "RUNNER_OS", "RUNNER_ARCH",
            "AUTOMATION_ENABLED", "PRODUCTION_WRITERS_PAUSED",
        })
        worker_stage = stage in {
            "harvesting", "second_pass_harvesting", "cleansing", "enrichment", "sync",
            "second_pass_cleansing", "second_pass_enrichment", "second_pass_sync",
            "second_pass_cleansing_restore", "second_pass_enrichment_restore", "second_pass_sync_restore",
            "cleansing_restore", "enrichment_restore", "sync_restore",
        }
        if worker_stage:
            names.update({"PYTHONPATH", "PYTHON_DOTENV_DISABLED", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"})
            names.update({"FG2_LOCAL_SCHEDULE_SIMULATION", "FG2_LOCAL_SCHEDULE_PREFLIGHT_ONLY", "FG2_LOCAL_DB_MAX_WRITES", "FG2_LOCAL_PROCESS_STAGE", "FG2_SCHEDULE_EVIDENCE_DIR"})
            names.update(_HARNESS_MODE_ENV_NAMES)
        if stage in {"enrichment", "second_pass_enrichment"}:
            names.add("FG2_LOCAL_REQUIRE_PROVIDER_BINDINGS")
        if stage == "second_pass_enrichment":
            names.add("FG2_REAL_SECOND_ENRICHMENT_EFFECTS_SHA256")
        if stage in {"harvesting_job_start", "second_pass_harvesting_job_start"}:
            names.add("JOB_START_TIME")
        for name in sorted(names):
            expression = yaml_values.get(name, "<implicit Actions context or shared-module read>")
            paths = paths_by_stage.get(stage, {})
            if name == "GITHUB_RUN_ID":
                pass_name = "second_pass" if stage.startswith("second_pass_") else "first_pass"
                local_value = run_ids.get(pass_name, "291000200" if pass_name == "second_pass" else "291000100")
                source = "local simulated schedule fixture; numeric and unique per pass"
            elif name in {"RUNNER_TEMP", "GITHUB_OUTPUT", "GITHUB_ENV", "GITHUB_STEP_SUMMARY"}:
                local_value = paths.get(name, "unset")
                source = "isolated stage-specific file inside mounted RUNNER_TEMP"
            elif name == "FG2_291_SELECTOR":
                local_value, source = "/input/selector.json", "read-only active pass selector; runtime selection checked before source effects"
            elif name == "JOB_START_TIME":
                if stage in {"harvesting", "harvesting_job_start", "second_pass_harvesting", "second_pass_harvesting_job_start"}:
                    epoch_key = "second_pass_harvesting" if stage.startswith("second_pass_") else stage
                    local_value = str(job_start_epochs.get(epoch_key, job_start_epochs.get("harvesting", 0)))
                    source = "real epoch written by the exact Set Job Start Time workflow step for this pass"
                else:
                    local_value = "unset outside the harvesting job"
                    source = "GITHUB_ENV is job-scoped; downstream jobs do not inherit it"
            elif name == "FG2_COHORT_MANIFEST_B64":
                local_value = "exact harvesting GITHUB_OUTPUT value; redacted" if stage in {"cleansing_restore", "cleansing", "enrichment_restore", "enrichment", "sync_restore", "sync", "second_pass_cleansing_restore", "second_pass_cleansing", "second_pass_enrichment_restore", "second_pass_enrichment", "second_pass_sync_restore", "second_pass_sync"} else "unset/not consumed in this step"
                source = "workflow needs.phase_1_harvesting.outputs.cohort_manifest_b64"
            elif name == "FG2_COHORT_MANIFEST_SHA256":
                local_value = "SHA-256 of the exact harvesting output bytes" if stage in {"cleansing_restore", "cleansing", "enrichment_restore", "enrichment", "sync_restore", "sync", "second_pass_cleansing_restore", "second_pass_cleansing", "second_pass_enrichment_restore", "second_pass_enrichment", "second_pass_sync_restore", "second_pass_sync"} else "unset/not consumed in this step"
                source = "workflow needs.phase_1_harvesting.outputs.cohort_manifest_sha256"
            elif name == "FG2_OPENAI_MAX_CALLS":
                local_value, source = "50", "per-run attempt cap; no global daily reservation"
            elif name == "FG2_PROVIDER_RUN_ID":
                local_value, source = "unset; defaults to GITHUB_RUN_ID", "run budget shared within this job"
            elif name == "FG2_PROVIDER_BUDGET_ROOT":
                local_value, source = "unset; defaults to RUNNER_TEMP/fg2-provider-budget", "ephemeral job budget; no global quota claim"
            elif name in context:
                local_value, source = context[name]
            elif name in _PROFILE_DIAGNOSTIC_NAMES:
                local_value, source = "unset; remote Scheduled-FG2 value=NO_DEMOSTRADO", "not read remotely; profile diagnostics/onboarding not enabled"
            elif name in _PROXY_NAMES:
                local_value, source = "unset", "proxy variables cleared before container start"
            elif name == "FG2_LOCAL_REQUIRE_PROVIDER_BINDINGS":
                local_value, source = ("1", "local-only binding-presence guard in Enrichment") if stage in {"enrichment", "second_pass_enrichment"} else ("unset", "local-only Enrichment guard not active in this station")
            elif name in {"FG2_LOCAL_OPENAI_KEY_FILE", "FG2_LOCAL_CLOUDFLARE_ACCOUNT_ID_FILE", "FG2_LOCAL_CLOUDFLARE_API_TOKEN_FILE"}:
                local_value, source = ("private file path mounted in Enrichment only", "provider secret path redacted") if stage in {"enrichment", "second_pass_enrichment"} else ("unset", "not mounted outside Enrichment")
            elif name in {"FG2_APPROVED_LOT_REFERENCE", "FG2_APPROVED_LOT_SHA256", "FG2_APPROVED_LOT_MANIFEST_B64"} and name not in yaml_values:
                local_value, source = "unset outside harvest step", "workflow has these inputs only in the harvest step; schedule expressions are empty"
            elif name == "FG2_LOCAL_SCHEDULE_EXPORT_MANIFEST":
                local_value, source = "unset in exact workflow command", "test harness export bridge only; not a production workflow binding"
            elif name == "FG2_REAL_EGRESS_RESERVATION_PATH":
                local_value, source = (
                    "unset in offline rehearsal; /budget/<effect-phase>-<effects-sha>.json in the separate real-provider harness",
                    "local-only shared reservation file; one phase/candidate/digest counter shared by worker processes and retained across restarts",
                )
            elif name in _SECRET_BINDINGS:
                if name in {"SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_URL"}:
                    local_value, source = local_only[name]
                elif name in {"NEXT_SUPABASE_PUBLISHABLE_KEY", "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY", "NEXT_SUPABASE_SECRET_KEY"}:
                    local_value, source = local_only[name]
                elif name in _PROVIDER_BINDINGS and stage in {"enrichment", "second_pass_enrichment"}:
                    local_value, source = "private provider file loaded to process environment; value redacted", "0600 read-only provider binding; egress blocked offline"
                elif name in _PROVIDER_BINDINGS:
                    local_value, source = "unset outside Enrichment", "workflow maps these only to the Enrichment step"
                else:
                    local_value, source = "unset/N/A", "not present in this schedule path"
            elif name in yaml_values:
                if name in {"AUTOMATION_ENABLED", "PRODUCTION_WRITERS_PAUSED"}:
                    local_value = "true" if name == "AUTOMATION_ENABLED" else "false"
                    source = "simulated Scheduled-FG2 environment values; GitHub settings remain unchanged"
                elif name == "JOB_START_TIME":
                    local_value, source = str(job_start_epochs.get(stage, 0)), "real epoch from the local Set Job Start Time step"
                elif name in _PROFILE_DIAGNOSTIC_NAMES:
                    local_value, source = "unset; remote Scheduled-FG2 value=NO_DEMOSTRADO", "profile diagnostics remain disabled locally"
                elif name in _WORKFLOW_EXPR_VALUES:
                    local_value, source = _WORKFLOW_EXPR_VALUES[name], "schedule/ref/main evaluation with workflow_dispatch inputs absent"
                elif name == "PYTHONIOENCODING":
                    local_value, source = "utf-8", "literal job-level YAML environment"
                elif name == "FORCE_JAVASCRIPT_ACTIONS_TO_NODE24":
                    local_value, source = "true", "Actions runner metadata; local container Node runtime is not asserted"
                elif name == "PYTHONPATH" and expression == ".":
                    local_value, source = "/workspace", "audit-only YAML value mapped to the checkout root"
                elif name == "GH_TOKEN":
                    local_value, source = "unset", "recovery-only step skipped for schedule"
                else:
                    unresolved.add(name)
                    local_value, source = "UNRESOLVED", "workflow expression not evaluated by matrix"
            elif name in local_only and worker_stage:
                local_value, source = local_only[name]
            elif name in {"AUTOMATION_ENABLED", "PRODUCTION_WRITERS_PAUSED"}:
                local_value, source = "unset/not consumed in this step", "workflow reads these only in the control-preflight shell steps"
            elif name in {"FG2_SCHEDULED_COHORT", "FG2_CONTROLLED_FIRST_RUN", "FG2_RECOVERY_ENRICHMENT"}:
                local_value, source = "unset outside harvest/preflight; workers use cohort manifest and CLI flags", "matches workflow scope"
            elif name == "FG2_APPROVED_LOT_SELECTION":
                local_value, source = "rotation_prefix", "schedule branch falls back to this selector"
            elif name == "FG2_REQUIRE_REAL_PROVIDER":
                local_value, source = "unset outside Enrichment/Sync", "workflow sets it only on those jobs"
            elif name in n_a_names or name.startswith("FG2_FIXTURE_"):
                if name in local_only and worker_stage:
                    local_value, source = local_only[name]
                else:
                    local_value, source = "unset/N/A; no synthetic provider/response route", "real-response mode remains disabled offline"
            elif name in local_only:
                local_value, source = local_only[name]
            elif name in {"F10_PRODUCTION_CANARY_RUN_ID", "F99_CERTIFICATION_CANARY_RUN_ID"}:
                local_value, source = "unset", "not a canary run"
            elif name == "TIME_GUARD_SECONDS":
                local_value, source = "unset; shared default=20400 seconds", "scripts/shared/utils.py"
            elif name == "FORCE_JAVASCRIPT_ACTIONS_TO_NODE24":
                local_value, source = "true in workflow job; local container does not execute hosted Node", "workflow runtime metadata"
            elif name == "FG2_APPROVED_LOT_SELECTION":
                local_value, source = "rotation_prefix", "workflow schedule fallback"
            elif name == "GITHUB_RUN_ID":
                local_value, source = run_ids.get("first_pass", "291000100"), "local simulated schedule fixture"
            elif name == "JOB_START_TIME":
                local_value, source = "unset outside harvesting job", "workflow sets job start only in phase_1_harvesting"
            elif name == "RUNNER_TEMP" or name == "GITHUB_OUTPUT" or name == "GITHUB_ENV" or name == "GITHUB_STEP_SUMMARY":
                local_value, source = paths.get(name, "unset"), "isolated stage-specific runner file"
            elif name == "PYTHONPATH" and stage == "audit":
                local_value, source = ". (workflow value, mapped to /workspace in container)", "audit-only job YAML"
            else:
                unresolved.add(name)
                local_value, source = "UNRESOLVED", "not mapped by workflow or local process contract"
            rows.append({
                "workflow": str(workflow_path),
                "stage": stage,
                "job": job,
                "step": step,
                "variable": name,
                "workflow_expression": expression,
                "effective_local_value": local_value,
                "binding_origin": source,
                "secret_value_exposed": False,
                "difference": source,
            })
    conditions = extract_workflow_job_conditions(workflow_path)
    job_needs = extract_workflow_job_needs(workflow_path)
    return {
        "evidence_kind": "local_rehearsal",
        "local_simulated_schedule": True,
        "base_sha": base_sha,
        "candidate_tree": candidate_tree,
        "diff_sha256": diff_sha256,
        "synthetic_github_sha": simulated_sha,
        "snapshot_sha256": "3ac7b3f2cff1c58d5093d924eb10b7da4dd208efa326cc4cebbeee6895d5a159",
        "selector_sha256": selector_sha256,
        "workflow_sha256": hashlib.sha256(workflow_path.read_bytes()).hexdigest(),
        "run_ids": run_ids,
        "job_start_epochs": job_start_epochs,
        "workflow_environment_entries": workflow_env,
        "harness_mode_environment": _HARNESS_MODE_ENVIRONMENT,
        "workflow_conditions": conditions,
        "workflow_job_needs": job_needs,
        "rows": rows,
        "unresolved_variables": sorted(unresolved),
        "remote_profile_diagnostics": {name: "NO_DEMOSTRADO" for name in sorted(_PROFILE_DIAGNOSTIC_NAMES)},
        "non_equivalences": [
            "GitHub environment approvals are not simulated",
            "GitHub secret values are not copied; local DB auth uses a fixture JWT adapter",
            "FORCE_JAVASCRIPT_ACTIONS_TO_NODE24 does not run Actions-hosted Node 24 in the container",
            "remote Scheduled-FG2 profile diagnostics variables were not read",
            "Python PYTHONPATH and PYTHON_DOTENV_DISABLED are local containment controls absent from workflow YAML",
            "provider private files are bound only to Enrichment and remain redacted",
        ],
    }


def assess_real_schedule_readiness(
    snapshot: dict[str, Any],
    selector_artifact: dict[str, Any],
    *,
    expected_source_count: int | None = None,
) -> dict[str, Any]:
    """Separate a safe partial attempt from per-source work blocked by live state.

    The selector's current natural output is authoritative. A fixed historical
    cohort size is not: freshness can legitimately exclude a source. Protected
    rows and same-owner alias collisions remain explicit blockers, never NOOPs.
    """
    selected = selector_artifact.get("selected")
    profiles = snapshot.get("institutions")
    staging = snapshot.get("staging")
    exclusions = selector_artifact.get("exclusions")
    if (
        not isinstance(selected, list)
        or not isinstance(profiles, list)
        or not isinstance(staging, list)
        or not isinstance(exclusions, list)
    ):
        return {
            "safe_to_attempt": False,
            "complete_cohort": False,
            "reasons": ["snapshot_or_selector_shape_invalid"],
            "sources": [],
            "exclusions": [],
        }

    profile_by_id = {
        str(row.get("id", "")).lower(): row
        for row in profiles if isinstance(row, dict)
    }
    selected_ids = [str(row.get("institution_id", "")).lower() for row in selected if isinstance(row, dict)]
    reasons: list[str] = []
    if len(selected_ids) != len(selected) or not all(selected_ids) or len(set(selected_ids)) != len(selected_ids):
        reasons.append("selected_source_identity_invalid")
    if expected_source_count is not None and (
        isinstance(expected_source_count, bool)
        or not isinstance(expected_source_count, int)
        or expected_source_count < 1
        or len(selected) != expected_source_count
    ):
        reasons.append("selected_source_count_mismatch")
    if any(not isinstance(row, dict) for row in staging):
        reasons.append("staging_snapshot_row_invalid")

    source_results: list[dict[str, Any]] = []
    for selection in selected:
        if not isinstance(selection, dict):
            continue
        institution_id = str(selection.get("institution_id", "")).lower()
        profile_row = profile_by_id.get(institution_id)
        profile = profile_row.get("profile") if profile_row else None
        slug = str(selection.get("slug", "unknown"))
        seeds = selection.get("seed_urls")
        unsafe_reasons: list[str] = []
        seed_reasons: list[str] = []
        if not isinstance(profile, dict) or not profile_row:
            unsafe_reasons.append("selected_profile_missing")
            profile = {}
        if profile.get("site_type") != "traditional_ssr":
            unsafe_reasons.append("profile_transport_not_in_rehearsed_ssr_scope")
        if not isinstance(seeds, list) or not seeds:
            unsafe_reasons.append("selected_seed_list_missing")
            seeds = []
        else:
            configured_seeds = profile.get("seed_urls")
            if profile.get("discovery_mode") == "sitemap_bfs":
                configured_seeds = [urljoin(profile_row["website_url"], "/sitemap.xml")]
            if not isinstance(configured_seeds, list) or not configured_seeds:
                unsafe_reasons.append("profile_seed_snapshot_missing")
            else:
                try:
                    configured_identities = {
                        normalize_url(seed) for seed in configured_seeds
                        if isinstance(seed, str) and seed
                    }
                    selected_identities = [normalize_url(seed) for seed in seeds]
                except (TypeError, ValueError):
                    configured_identities = set()
                    selected_identities = []
                if (
                    len(selected_identities) != len(seeds)
                    or not all(selected_identities)
                    or len(set(selected_identities)) != len(selected_identities)
                    or not set(selected_identities).issubset(configured_identities)
                ):
                    unsafe_reasons.append("selected_seed_snapshot_mismatch")

        actionable = protected = ambiguous = foreign_owner = 0
        seed_evidence: list[dict[str, Any]] = []
        for seed_index, seed in enumerate(seeds, start=1):
            if not isinstance(seed, str) or not seed:
                unsafe_reasons.append("selected_seed_invalid")
                continue
            seed_identity = normalize_url(seed)
            matches = [
                row for row in staging
                if any(
                    isinstance(row.get(field), str)
                    and normalize_url(row[field]) == seed_identity
                    for field in ("url", "effective_url", "canonical_url")
                )
            ]
            matches_by_id: dict[str, dict[str, Any]] = {}
            duplicate_id_conflict = False
            for row in matches:
                row_id = str(row.get("id") or "").lower()
                if not row_id:
                    duplicate_id_conflict = True
                    continue
                prior = matches_by_id.get(row_id)
                if prior is None:
                    matches_by_id[row_id] = row
                    continue
                fields = (
                    "institution_id", "status", "content_hash",
                    "url", "effective_url", "canonical_url",
                )
                if any(prior.get(field) != row.get(field) for field in fields):
                    duplicate_id_conflict = True
            matches = [matches_by_id[key] for key in sorted(matches_by_id)]
            match_evidence = []
            for row in matches:
                matching_fields = sorted(
                    field for field in ("url", "effective_url", "canonical_url")
                    if isinstance(row.get(field), str)
                    and normalize_url(row[field]) == seed_identity
                )
                match_evidence.append({
                    "staging_id": str(row.get("id", "")),
                    "institution_id": str(row.get("institution_id", "")).lower(),
                    "status": str(row.get("status", "")).lower(),
                    "matching_fields": matching_fields,
                })
            unique_ids = {str(row.get("id", "")).lower() for row in matches}
            owners = {str(row.get("institution_id", "")).lower() for row in matches}
            seed_result: dict[str, Any] = {
                "seed_index": seed_index,
                "seed_sha256": hashlib.sha256(seed_identity.encode("utf-8")).hexdigest(),
                "matching_rows": sorted(match_evidence, key=lambda item: item["staging_id"]),
            }
            if duplicate_id_conflict:
                unsafe_reasons.append("selected_seed_snapshot_identity_inconsistent")
                seed_result["result"] = "unsafe_snapshot_identity_conflict"
            elif len(unique_ids) > 1:
                if owners == {institution_id} and all(
                    str(row.get("status", "")).lower()
                    in ACTIONABLE_STAGING_STATUSES | PROTECTED_STAGING_STATUSES
                    for row in matches
                ):
                    resolution = _unique_complete_alias_lineage(
                        snapshot, matches, institution_id, seed_identity
                    )
                    if resolution is not None:
                        actionable += 1
                        seed_result["result"] = "resolved_unique_complete_lineage"
                        seed_result.update(resolution)
                    else:
                        ambiguous += 1
                        seed_reasons.append("selected_seed_identity_ambiguous")
                        seed_result["result"] = "ambiguous_blocked_per_seed"
                else:
                    unsafe_reasons.append("selected_seed_identity_conflict_not_safe_to_skip")
                    seed_result["result"] = "unsafe_identity_conflict"
            elif matches and str(matches[0].get("institution_id", "")).lower() != institution_id:
                foreign_owner += 1
                unsafe_reasons.append("selected_seed_owner_mismatch")
                seed_result["result"] = "foreign_owner"
            elif unsafe_reasons:
                seed_result["result"] = "invalid"
            elif not matches or str(matches[0].get("status", "")).lower() in ACTIONABLE_STAGING_STATUSES:
                actionable += 1
                seed_result["result"] = "actionable"
            elif str(matches[0].get("status", "")).lower() in PROTECTED_STAGING_STATUSES:
                protected += 1
                seed_reasons.append("selected_seed_state_protected")
                seed_result["result"] = "protected_blocked"
            else:
                unsafe_reasons.append("selected_seed_has_unsupported_staging_state")
                seed_result["result"] = "unsupported_state"
            seed_evidence.append(seed_result)

        blocked_count = protected + ambiguous + foreign_owner
        if unsafe_reasons:
            disposition = "invalid"
        elif actionable:
            disposition = "partial_blocked" if blocked_count else "actionable"
        elif blocked_count:
            disposition = "blocked_no_actionable_work"
        elif unsafe_reasons:
            disposition = "invalid"
        else:
            disposition = "no_work_unproven"
            unsafe_reasons.append("selected_source_has_no_proven_work")
        source_results.append({
            "slug": slug,
            "selected_seed_count": len(seeds),
            "actionable_seed_count": actionable,
            "protected_only_seed_count": protected,
            "ambiguous_seed_count": ambiguous,
            "blocked_seed_count": blocked_count,
            "disposition": disposition,
            "safe_to_attempt": bool(actionable) and not unsafe_reasons,
            "seed_evidence": seed_evidence,
            "reasons": sorted(set(unsafe_reasons + seed_reasons)),
        })

    if len(source_results) != len(selected):
        reasons.append("selected_source_result_count_mismatch")
    if any(row["disposition"] == "invalid" for row in source_results):
        reasons.append("one_or_more_selected_profiles_are_invalid")
    safe_sources = sum(bool(row["safe_to_attempt"]) for row in source_results)
    if safe_sources == 0:
        reasons.append("no_selected_source_has_safe_actionable_work")

    excluded_results = []
    for item in exclusions:
        if not isinstance(item, dict) or not isinstance(item.get("slug"), str) or not isinstance(item.get("reason"), str):
            reasons.append("selector_exclusion_malformed")
            continue
        reason = item["reason"]
        excluded_results.append({
            "slug": item["slug"],
            "reason": reason,
            "disposition": "justified_freshness_exclusion" if reason == FRESHNESS_EXCLUSION else "excluded_by_profile_contract",
        })

    safe_to_attempt = not reasons and safe_sources > 0
    complete_cohort = safe_to_attempt and all(row["disposition"] == "actionable" for row in source_results)
    return {
        "safe_to_attempt": safe_to_attempt,
        "complete_cohort": complete_cohort,
        "selected_source_count": len(selected),
        "expected_source_count": expected_source_count,
        "safe_actionable_source_count": safe_sources,
        "blocked_source_count": sum(row["disposition"] == "blocked_no_actionable_work" for row in source_results),
        "partial_source_count": sum(row["disposition"] == "partial_blocked" for row in source_results),
        "reasons": sorted(set(reasons)),
        "sources": source_results,
        "exclusions": sorted(excluded_results, key=lambda row: row["slug"]),
    }
