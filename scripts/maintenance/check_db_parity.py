"""
check_db_parity.py - Configuration-oriented parity check Free vs target.

Exit codes:
  0 = OK
  1 = non-blocking warnings
  2 = blocking parity error

Fase 103: operational FG2 tables are allowed to diverge between Free and Pro.
This script blocks on schema/configuration drift, not on ETL row counts.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any
from urllib.parse import urlparse
from pathlib import Path

import requests
from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from shared.db_client import DatabaseClient
from shared.supabase_credentials import (
    get_environment_credentials,
    get_secret_key,
    require_distinct_environments,
)
from maintenance.pro_h3_migration_manifest import (
    FG2_FILL_ONLY_RECOVERY_MANIFEST_NAME,
    FG2_FILL_ONLY_RECOVERY_MIGRATIONS,
    FG2_MODALITY_PROVENANCE_MANIFEST_NAME,
    FG2_MODALITY_PROVENANCE_MIGRATIONS,
    FG2_PROFILE_ONBOARDING_MANIFEST_NAME,
    FG2_PROFILE_ONBOARDING_MIGRATIONS,
    FG2_SITEMAP_CONTINUATION_MANIFEST_NAME,
    FG2_SITEMAP_CONTINUATION_MIGRATIONS,
    H3_PRO_MANIFEST_NAME,
    H3_PRO_MIGRATIONS,
    H2_EXPAND_MIGRATIONS,
    validate_h2_cohort_inputs,
    validate_h2_verification_result,
)


CONFIG_COLUMNS = {
    "institution_site_profiles": {
        "pipeline_ready",
        "allowed_url_patterns",
        "noise_patterns",
        "max_consecutive_errors",
        "circuit_open",
        "circuit_opened_at",
        "discovery_enabled",
        "pipeline_enabled",
        "production_enabled",
    },
    "courses": {"start_date"},
}

CONFIG_TABLES = {
    "institutions",
    "institution_site_profiles",
    "categories",
    "category_rules",
    "market_salaries",
}

REQUIRED_MIGRATIONS = {
    "fase112_pro_fk_courses_category",
    "fase113_pro_rls_and_rpc_sync",
    "fase114_security_contract_hardening",
    "fase115_authenticated_profile_hardening",
    "fase116_public_grant_defense_in_depth",
}

H2_MANIFEST_MIGRATIONS = {
    "f10-8-atomic-cleansing-provenance": set(),
    "h2-expand-compat": set(H2_EXPAND_MIGRATIONS),
    "h2-contract-public-reader": {
        "20260827_h2_pro_contract_public_reader",
    },
    "h2-contract-legacy-cohort": {
        "20260827_h2_pro_contract_legacy_cohort",
    },
    "h2-rollback-public-reader-contract": {
        "20260827_h2_pro_rollback_public_reader_contract",
    },
}

H2_MANIFEST_REQUIRED_LINEAGE = {
    "h2-expand-compat": H2_MANIFEST_MIGRATIONS["h2-expand-compat"],
    "h2-contract-public-reader": (
        H2_MANIFEST_MIGRATIONS["h2-expand-compat"]
        | H2_MANIFEST_MIGRATIONS["h2-contract-public-reader"]
    ),
    "h2-contract-legacy-cohort": (
        H2_MANIFEST_MIGRATIONS["h2-expand-compat"]
        | H2_MANIFEST_MIGRATIONS["h2-contract-public-reader"]
        | H2_MANIFEST_MIGRATIONS["h2-contract-legacy-cohort"]
    ),
    "h2-rollback-public-reader-contract": (
        H2_MANIFEST_MIGRATIONS["h2-expand-compat"]
        | H2_MANIFEST_MIGRATIONS["h2-contract-public-reader"]
        | H2_MANIFEST_MIGRATIONS["h2-rollback-public-reader-contract"]
    ),
}

OPERATIONAL_TABLES = {
    "staging_raw",
    "cleansed_programs",
    "enriched_programs",
    "courses",
}

FG2_PROFILE_ONBOARDING_COLUMNS = {
    "profile_status": ("text", "NO", "'active'::text"),
    "diagnostic_status": ("text", "NO", "'not_requested'::text"),
    "diagnostic_observed": ("jsonb", "NO", "'{}'::jsonb"),
    "diagnostic_suggested": ("jsonb", "NO", "'{}'::jsonb"),
    "diagnostic_provenance": ("jsonb", "NO", "'{}'::jsonb"),
    "allowed_resource_origins": ("jsonb", "NO", "'[]'::jsonb"),
}

FG2_PROFILE_ONBOARDING_CONSTRAINTS = {
    "institution_site_profiles_profile_status_check": (
        "check (profile_status = any (array['active'::text, 'pending_review'::text]))"
    ),
    "institution_site_profiles_diagnostic_status_check": (
        "check (diagnostic_status = any (array['not_requested'::text, 'verified'::text, 'review_required'::text, 'blocked'::text]))"
    ),
    "institution_site_profiles_resource_origins_array": (
        "check (jsonb_typeof(allowed_resource_origins) = 'array'::text)"
    ),
    "institution_site_profiles_active_requires_effective_mode": (
        "check (profile_status <> 'active'::text or site_type is not null and discovery_mode is not null)"
    ),
}

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PRO_PROJECT_REF = "xwhtiqmboljkshrtviyw"


def migration_is_applied(applied: set[str], required_name: str) -> bool:
    """Accept exact migration names or versioned filenames like 20260525_<name>."""
    versioned_pattern = re.compile(rf"^\d{{8,14}}_{re.escape(required_name)}$")
    return required_name in applied or any(versioned_pattern.match(name) for name in applied)


def load_environment(target: str) -> None:
    env_file = ".env.gitprod" if target == "pro" else ".env.local"
    load_dotenv(os.path.join(ROOT_DIR, env_file), override=True)

    prefix = "PRO" if target == "pro" else "FREE"
    mappings = {
        "SUPABASE_URL": [f"{prefix}_SUPABASE_URL"],
        "NEXT_PUBLIC_SUPABASE_URL": [f"{prefix}_NEXT_PUBLIC_SUPABASE_URL", f"{prefix}_SUPABASE_URL"],
        "NEXT_SUPABASE_SECRET_KEY": [f"{prefix}_NEXT_SUPABASE_SECRET_KEY"],
        "NEXT_SUPABASE_PUBLISHABLE_KEY": [f"{prefix}_NEXT_SUPABASE_PUBLISHABLE_KEY", f"{prefix}_NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY"],
        "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY": [f"{prefix}_NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY", f"{prefix}_NEXT_SUPABASE_PUBLISHABLE_KEY"],
    }
    for canonical, candidates in mappings.items():
        for candidate in candidates:
            value = os.environ.get(candidate)
            if value:
                os.environ[canonical] = value
                break

    if os.environ.get("NEXT_PUBLIC_SUPABASE_URL"):
        os.environ["SUPABASE_URL"] = os.environ["NEXT_PUBLIC_SUPABASE_URL"]

    os.environ["SUPABASE_ENV"] = target


def assert_environment(target: str) -> None:
    required = ["NEXT_SUPABASE_SECRET_KEY"]
    missing = [name for name in required if not os.environ.get(name)]
    if not (os.environ.get("SUPABASE_URL") or os.environ.get("NEXT_PUBLIC_SUPABASE_URL")):
        missing.append("SUPABASE_URL/NEXT_PUBLIC_SUPABASE_URL")
    if missing:
        raise RuntimeError(f"Faltan credenciales para {target}: {', '.join(missing)}")
    if target == "pro":
        active_url = os.environ.get("SUPABASE_URL") or os.environ.get("NEXT_PUBLIC_SUPABASE_URL", "")
        expected_host = f"{PRO_PROJECT_REF}.supabase.co"
        parsed = urlparse(active_url)
        if (
            parsed.scheme != "https"
            or parsed.hostname != expected_host
            or parsed.username
            or parsed.password
            or parsed.port not in (None, 443)
        ):
            raise RuntimeError(f"Pro target must be pinned to {expected_host}")
    get_secret_key()


def try_rpc(db: DatabaseClient, sql: str) -> list[dict[str, Any]] | None:
    try:
        result = db.rpc("exec_sql", {"sql_text": sql})
        return result if isinstance(result, list) else None
    except Exception:
        return None


def service_select(db: DatabaseClient, table: str, columns: str, limit: int = 1000):
    url = f"{db.supabase_url}/rest/v1/{table}?select={columns}&limit={limit}"
    res = requests.get(
        url,
        headers=db._get_headers(use_service_role=True),
        timeout=30,
        allow_redirects=False,
    )
    if res.status_code == 200:
        return res.json()
    raise RuntimeError(f"REST select failed for {table}.{columns}: {res.status_code} {(res.text or '')[:160]}")


def public_get(db: DatabaseClient, path: str) -> requests.Response:
    return requests.get(
        f"{db.supabase_url}/rest/v1/{path}",
        headers=db._get_headers(use_service_role=False),
        timeout=30,
        allow_redirects=False,
    )


def service_get(db: DatabaseClient, path: str) -> requests.Response:
    return requests.get(
        f"{db.supabase_url}/rest/v1/{path}",
        headers=db._get_headers(use_service_role=True),
        timeout=30,
        allow_redirects=False,
    )


def rest_select_all(db: DatabaseClient, table: str, columns: str, *, use_service_role: bool) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    offset = 0
    limit = 1000
    while True:
        res = requests.get(
            f"{db.supabase_url}/rest/v1/{table}?select={columns}&limit={limit}&offset={offset}",
            headers=db._get_headers(use_service_role=use_service_role),
            timeout=30,
            allow_redirects=False,
        )
        if res.status_code != 200:
            raise RuntimeError(f"REST select failed for {table}.{columns}: {res.status_code} {(res.text or '')[:160]}")
        page = res.json() if res.content else []
        rows.extend(page)
        if len(page) < limit:
            return rows
        offset += limit


def ordered_ids_digest(ids: list[str]) -> str:
    import hashlib

    return "sha256:" + hashlib.sha256(",".join(sorted(ids)).encode("utf-8")).hexdigest()


def service_post_rpc(db: DatabaseClient, function_name: str, payload: dict[str, Any]) -> requests.Response:
    return requests.post(
        f"{db.supabase_url}/rest/v1/rpc/{function_name}",
        headers=db._get_headers(use_service_role=True),
        json=payload,
        timeout=30,
        allow_redirects=False,
    )


def _select_all(db: DatabaseClient, table: str, columns: str) -> list[dict[str, Any]]:
    return db.select_service(table, columns=columns, limit=1000) or []


def compare_migrations(db_free: DatabaseClient, db_target: DatabaseClient):
    print("\n[CHECK 1] Migraciones aplicadas")
    try:
        free = service_select(db_free, "supabase_migrations", "name") or []
        target = service_select(db_target, "supabase_migrations", "name") or []
    except Exception as e:
        return "WARN", [f"No se pudo leer supabase_migrations: {e}"]

    free_set = {r["name"] for r in free if r.get("name")}
    target_set = {r["name"] for r in target if r.get("name")}
    only_free = sorted(free_set - target_set)
    only_target = sorted(target_set - free_set)

    if only_free:
        return "ERROR", [f"Migraciones en Free pero NO en target: {only_free}"]
    if only_target:
        return "WARN", [f"Migraciones en target pero NO en Free: {only_target}"]

    print(f"  OK: {len(free_set)} migraciones en ambos ambientes")
    return "OK", []


def check_column_exists(db: DatabaseClient, table: str, column: str) -> bool:
    if table not in CONFIG_COLUMNS or column not in CONFIG_COLUMNS[table]:
        raise ValueError(f"Tabla/columna no permitida: {table}.{column}")
    url = f"{db.supabase_url}/rest/v1/{table}?select={column}&limit=1"
    res = requests.get(url, headers=db._get_headers(use_service_role=True), timeout=30)
    if res.status_code == 200:
        return True
    if res.status_code in (400, 404):
        return False
    raise RuntimeError(f"No se pudo verificar columna {table}.{column}: {res.status_code}")


def compare_columns(db_free: DatabaseClient, db_target: DatabaseClient):
    print("\n[CHECK 2] Columnas criticas de configuracion/schema")
    errors: list[str] = []
    for table, columns in sorted(CONFIG_COLUMNS.items()):
        for column in sorted(columns):
            in_free = check_column_exists(db_free, table, column)
            in_target = check_column_exists(db_target, table, column)
            if in_free and not in_target:
                errors.append(f"{table}.{column}")
                print(f"  ERROR: falta {table}.{column} en target")
    if errors:
        return "ERROR", errors
    print("  OK: columnas criticas presentes")
    return "OK", []


def check_target_columns(db_target: DatabaseClient):
    print("\n[CHECK 1] Columnas criticas de configuracion/schema en target")
    errors: list[str] = []
    for table, columns in sorted(CONFIG_COLUMNS.items()):
        for column in sorted(columns):
            if not check_column_exists(db_target, table, column):
                errors.append(f"{table}.{column}")
                print(f"  ERROR: falta {table}.{column} en target")
    if errors:
        return "ERROR", errors
    print("  OK: columnas criticas presentes en target")
    return "OK", []


def check_schema_contracts(db_target: DatabaseClient, *, check_public: bool = True):
    print("\n[CHECK 3] Schema contracts requeridos por PostgREST/pipeline")
    errors: list[str] = []

    try:
        target_migrations = service_select(db_target, "supabase_migrations", "name") or []
        applied = {row.get("name") for row in target_migrations if row.get("name")}
        missing_migrations = sorted(
            required_name
            for required_name in REQUIRED_MIGRATIONS
            if not migration_is_applied(applied, required_name)
        )
        if missing_migrations:
            errors.append(f"Migraciones contractuales faltantes en target: {missing_migrations}")
    except Exception as e:
        errors.append(f"No se pudo verificar supabase_migrations: {e}")

    embedded_url = (
        f"{db_target.supabase_url}/rest/v1/courses"
        "?is_active=eq.true&is_verified=eq.true"
        "&select=id,categories(name),institutions(name,slug)&limit=1"
    )
    service_res = requests.get(
        embedded_url,
        headers=db_target._get_headers(use_service_role=True),
        timeout=30,
        allow_redirects=False,
    )
    if service_res.status_code != 200:
        errors.append(
            "PostgREST embedded query falla con service role. "
            f"Esto suele indicar FK faltante courses->categories/institutions: {service_res.status_code} {(service_res.text or '')[:200]}"
        )

    if check_public:
        service_has_active_courses = (
            service_res.status_code == 200 and bool(service_res.json())
        )
        public_headers = db_target._get_headers(use_service_role=False)
        public_res = requests.get(
            embedded_url,
            headers=public_headers,
            timeout=30,
            allow_redirects=False,
        )
        if public_res.status_code != 200:
            errors.append(
                "PostgREST embedded query falla con publishable key. "
                f"Esto bloquea el frontend: {public_res.status_code} {(public_res.text or '')[:200]}"
            )
        elif service_has_active_courses and not public_res.json():
            errors.append(
                "La API publica devuelve 0 cursos aunque existen cursos activos/verificados. "
                "Revisar RLS de courses/institution_site_profiles y production_enabled."
            )

        public_profile_sensitive_url = (
            f"{db_target.supabase_url}/rest/v1/institution_site_profiles"
            "?select=exclusion_patterns&limit=1"
        )
        sensitive_profile_res = requests.get(
            public_profile_sensitive_url,
            headers=public_headers,
            timeout=30,
            allow_redirects=False,
        )
        if sensitive_profile_res.status_code == 200:
            errors.append(
                "institution_site_profiles.exclusion_patterns esta expuesto publicamente"
            )

        rpc_checks = [
            (
                "atomic_enrichment_promote",
                {
                    "p_enriched_data": [],
                    "p_cleansed_id": "00000000-0000-0000-0000-000000000000",
                },
            ),
            ("exec_sql", {"sql_text": "select 1"}),
        ]
        for function_name, payload in rpc_checks:
            rpc_url = f"{db_target.supabase_url}/rest/v1/rpc/{function_name}"
            rpc_res = requests.post(
                rpc_url,
                headers=public_headers,
                json=payload,
                timeout=30,
                allow_redirects=False,
            )
            if rpc_res.status_code in (200, 201, 204):
                errors.append(
                    f"RPC {function_name} es ejecutable con publishable key; "
                    "debe estar restringida a service_role"
                )

    if errors:
        return "ERROR", errors
    print("  OK: schema contracts requeridos presentes")
    return "OK", []


def check_h2_manifest_contract(db_target: DatabaseClient, manifest: str | None):
    if not manifest or manifest == "f10-8-atomic-cleansing-provenance":
        return "OK", []

    print(f"\n[CHECK H2] Production H2 manifest contract: {manifest}")
    errors: list[str] = []

    if manifest not in H2_MANIFEST_MIGRATIONS:
        return "ERROR", [f"Manifest H2 no permitido: {manifest}"]

    expected_count_raw = os.environ.get("H2_EXPECTED_ELIGIBLE_COUNT", "224")
    expected_digest = os.environ.get("H2_EXPECTED_COHORT_DIGEST")
    try:
        expected_count = int(expected_count_raw)
    except ValueError:
        return "ERROR", [f"H2_EXPECTED_ELIGIBLE_COUNT invalido: {expected_count_raw}"]

    try:
        target_migrations = service_select(db_target, "supabase_migrations", "name") or []
        applied = {row.get("name") for row in target_migrations if row.get("name")}
        missing = sorted(H2_MANIFEST_REQUIRED_LINEAGE.get(manifest, set()) - applied)
        if missing:
            errors.append(f"Migraciones H2 Pro faltantes para {manifest}: {missing}")
    except Exception as e:
        errors.append(f"No se pudo verificar supabase_migrations para H2: {e}")

    public_view = public_get(
        db_target,
        "courses_public_effective?select=id,slug,name,url,price_pen,price_status,mode,duration,start_date_text&limit=1",
    )
    if public_view.status_code != 200:
        errors.append(
            "courses_public_effective no esta disponible publicamente: "
            f"{public_view.status_code} {(public_view.text or '')[:200]}"
        )

    if not expected_digest:
        errors.append(f"H2_EXPECTED_COHORT_DIGEST es obligatorio para verificar {manifest}")
    elif not re.fullmatch(r"sha256:[0-9a-f]{64}", expected_digest):
        errors.append("H2_EXPECTED_COHORT_DIGEST debe tener formato sha256:<64 hex chars>")
    else:
        view_ids: list[str] | None = None
        view_digest: str | None = None
        try:
            view_ids = [row["id"] for row in rest_select_all(db_target, "courses_public_effective", "id", use_service_role=False) if row.get("id")]
            view_digest = ordered_ids_digest(view_ids)
            if manifest != "h2-expand-compat" and len(view_ids) < expected_count:
                errors.append(f"courses_public_effective contiene menos filas que el baseline: {len(view_ids)} < {expected_count}")
            if manifest in ("h2-contract-public-reader", "h2-contract-legacy-cohort", "h2-rollback-public-reader-contract") and view_digest != expected_digest:
                errors.append(f"courses_public_effective digest mismatch: expected {expected_digest}, got {view_digest}")
        except Exception as e:
            errors.append(f"No se pudo verificar identidad publica H2: {e}")

        if manifest == "h2-expand-compat":
            verify_res = service_post_rpc(
                db_target,
                "h2_verify_expand_compat",
                {
                    "p_expected_count": expected_count,
                    "p_expected_cohort_digest": expected_digest,
                },
            )
            if verify_res.status_code not in (200, 201):
                errors.append(
                    "h2_verify_expand_compat fallo: "
                    f"{verify_res.status_code} {(verify_res.text or '')[:240]}"
                )
            else:
                try:
                    verify_result = verify_res.json() if verify_res.content else None
                except ValueError:
                    verify_result = None
                contract_errors = validate_h2_verification_result(
                    verify_result,
                    expected_count,
                    expected_digest,
                    expected_direct_courses_public=True,
                )
                errors.extend(f"h2_verify_expand_compat: {error}" for error in contract_errors)
                if not contract_errors and (
                    view_ids is None
                    or view_digest is None
                    or len(view_ids) != verify_result.get("effective_count")
                    or view_digest != verify_result.get("effective_digest")
                ):
                    errors.append(
                        "courses_public_effective public ID set differs from the verified current effective set"
                    )

    for field in ("editorial_status", "quality_status", "manual_overrides", "missing_fields"):
        private_field = public_get(
            db_target,
            f"courses_public_effective?select={field}&limit=1",
        )
        if private_field.status_code == 200:
            errors.append(f"courses_public_effective expone campo editorial privado: {field}")

    service_view = service_get(db_target, "courses_public_effective?select=id&limit=1")
    if service_view.status_code != 200:
        errors.append(
            "courses_public_effective falla con service role: "
            f"{service_view.status_code} {(service_view.text or '')[:200]}"
        )

    public_courses = public_get(db_target, "courses?select=id&limit=1")
    if manifest in ("h2-expand-compat", "h2-rollback-public-reader-contract"):
        if public_courses.status_code != 200:
            errors.append(
                f"{manifest} debe preservar lectura publica legacy de courses: "
                f"{public_courses.status_code} {(public_courses.text or '')[:200]}"
            )
    else:
        if public_courses.status_code == 200:
            errors.append("h2 contract debe retirar lectura publica directa de courses")

    sensitive_profile = public_get(db_target, "institution_site_profiles?select=exclusion_patterns&limit=1")
    if sensitive_profile.status_code == 200:
        errors.append("institution_site_profiles.exclusion_patterns esta expuesto publicamente")

    public_headers = db_target._get_headers(use_service_role=False)
    rpc_checks = [
        (
            "atomic_enrichment_promote",
            {
                "p_enriched_data": [],
                "p_cleansed_id": "00000000-0000-0000-0000-000000000000",
            },
        ),
        ("exec_sql", {"sql_text": "select 1"}),
        (
            "h2_update_course_quality",
            {
                "p_course_id": "00000000-0000-0000-0000-000000000000",
                "p_missing_fields": [],
                "p_field_sources": {},
                "p_field_timestamps": {},
                "p_request_id": "public-deny-check",
                "p_payload_hash": "public-deny-check",
            },
        ),
        ("h2_update_course_quality_batch", {"p_items": []}),
    ]
    for function_name, payload in rpc_checks:
        rpc_res = requests.post(
            f"{db_target.supabase_url}/rest/v1/rpc/{function_name}",
            headers=public_headers,
            json=payload,
            timeout=30,
        )
        if rpc_res.status_code not in (401, 403, 404):
            errors.append(
                f"RPC {function_name} no fue denegada con publishable key: "
                f"{rpc_res.status_code} {(rpc_res.text or '')[:160]}"
            )

    if errors:
        return "ERROR", errors
    print("  OK: contrato H2 Pro verificado")
    return "OK", []


def check_h3_manifest_contract(db_target: DatabaseClient, manifest: str | None):
    if manifest is None:
        return "OK", []
    if manifest != H3_PRO_MANIFEST_NAME:
        return "ERROR", [f"Manifest H3 Pro no permitido: {manifest}"]

    print(f"\n[CHECK H3] Production H3 manifest contract: {manifest}")
    errors: list[str] = []
    try:
        target_migrations = service_select(db_target, "supabase_migrations", "name") or []
        applied = {row.get("name") for row in target_migrations if row.get("name")}
        missing = sorted(set(H3_PRO_MIGRATIONS) - applied)
        if missing:
            errors.append(f"Migraciones H3 Pro faltantes: {missing}")
    except Exception as exc:
        errors.append(f"No se pudo verificar supabase_migrations para H3: {exc}")

    try:
        expected_count, expected_digest = validate_h2_cohort_inputs(
            os.environ.get("H2_EXPECTED_ELIGIBLE_COUNT", ""),
            os.environ.get("H2_EXPECTED_COHORT_DIGEST", ""),
        )
    except ValueError as exc:
        return "ERROR", errors + [f"H3 requiere preflight agregado H2 válido: {exc}"]

    verify_res = service_post_rpc(
        db_target,
        "h2_verify_expand_compat",
        {
            "p_expected_count": expected_count,
            "p_expected_cohort_digest": expected_digest,
        },
    )
    if verify_res.status_code not in (200, 201):
        errors.append(
            "h2_verify_expand_compat no acreditó el prerrequisito H2: "
            f"HTTP {verify_res.status_code}"
        )
    else:
        result = verify_res.json() if verify_res.content else None
        contract_errors = validate_h2_verification_result(
            result,
            expected_count,
            expected_digest,
            expected_direct_courses_public=True,
        )
        if contract_errors:
            errors.extend(f"h2_verify_expand_compat: {error}" for error in contract_errors)
        else:
            try:
                public_ids = [
                    row["id"]
                    for row in rest_select_all(
                        db_target,
                        "courses_public_effective",
                        "id",
                        use_service_role=False,
                    )
                    if row.get("id")
                ]
                if (
                    len(public_ids) != result.get("effective_count")
                    or ordered_ids_digest(public_ids) != result.get("effective_digest")
                ):
                    errors.append(
                        "H2 public effective ID set differs from current verification RPC output"
                    )
            except Exception as exc:
                errors.append(f"No se pudo verificar identidad publica H2 actual: {exc}")

    state_res = service_get(
        db_target,
        "course_editorial_state?select=published_manual_overrides,published_manual_start_date,published_editorial_values&limit=0",
    )
    if state_res.status_code != 200:
        errors.append(
            "course_editorial_state no expone el snapshot H3 esperado al service role: "
            f"HTTP {state_res.status_code}"
        )

    audit_res = service_get(
        db_target,
        "course_editorial_audit?select=id,course_id,action,created_at&limit=0",
    )
    if audit_res.status_code != 200:
        errors.append(
            "course_editorial_audit no está disponible al service role: "
            f"HTTP {audit_res.status_code}"
        )

    public_view = public_get(
        db_target,
        "courses_public_effective?select=id,name,slug,url,benefits,mode,price_pen,start_date_text&limit=0",
    )
    if public_view.status_code != 200:
        errors.append(
            "courses_public_effective no satisface la proyección pública H3: "
            f"HTTP {public_view.status_code}"
        )
    for private_field in ("editorial_status", "manual_overrides", "published_editorial_values"):
        exposure = public_get(
            db_target,
            f"courses_public_effective?select={private_field}&limit=0",
        )
        if exposure.status_code == 200:
            errors.append(f"courses_public_effective expone un campo editorial privado: {private_field}")
        elif exposure.status_code not in (400, 401, 403):
            errors.append(
                "La comprobación de campo editorial privado quedó inconclusa: "
                f"{private_field} HTTP {exposure.status_code}"
            )

    service_view = service_get(
        db_target,
        "courses_public_effective?select=id,name,slug,url,benefits,mode,price_pen,start_date_text&limit=0",
    )
    if service_view.status_code != 200:
        errors.append("courses_public_effective no está disponible al service role")

    if errors:
        return "ERROR", errors
    print("  OK: contrato H3 Pro verificado; H2 sigue en compatibilidad")
    return "OK", []


def check_fg2_profile_onboarding_manifest_contract(db_target: DatabaseClient, manifest: str | None):
    if manifest is None:
        return "OK", []
    if manifest != FG2_PROFILE_ONBOARDING_MANIFEST_NAME:
        return "ERROR", [f"Manifest FG2 Pro no permitido: {manifest}"]

    print(f"\n[CHECK FG2] Production profile onboarding manifest contract: {manifest}")
    errors: list[str] = []
    migration_name = FG2_PROFILE_ONBOARDING_MIGRATIONS[0]
    try:
        target_migrations = service_select(db_target, "supabase_migrations", "name") or []
        applied = {row.get("name") for row in target_migrations if row.get("name")}
        if migration_name not in applied:
            errors.append(f"Migración FG2 Pro faltante: {migration_name}")
    except Exception as exc:
        errors.append(f"No se pudo verificar supabase_migrations para FG2: {exc}")

    schema_res = service_get(db_target, "rpc/fg2_profile_onboarding_schema_contract")
    if schema_res.status_code != 200:
        errors.append(
            "fg2_profile_onboarding_schema_contract no está disponible al service role: "
            f"HTTP {schema_res.status_code}"
        )
        contract = None
    else:
        try:
            contract = schema_res.json()
        except (TypeError, ValueError):
            contract = None
            errors.append("El contrato FG2 de schema no devolvió JSON válido")

    if isinstance(contract, dict):
        if contract.get("schema_version") != 1 or contract.get("table_exists") is not True:
            errors.append("La versión o tabla del contrato de perfil FG2 no coincide")
        if contract.get("effective_modes_nullable") is not True:
            errors.append("site_type/discovery_mode no permiten la fila FG2 pending_review")

        actual_columns = contract.get("columns")
        if not isinstance(actual_columns, dict):
            errors.append("El contrato FG2 no devolvió el inventario de columnas")
        else:
            for name, expected in FG2_PROFILE_ONBOARDING_COLUMNS.items():
                actual = actual_columns.get(name)
                expected_value = {
                    "data_type": expected[0],
                    "is_nullable": expected[1],
                    "column_default": expected[2],
                }
                if not isinstance(actual, dict) or any(
                    actual.get(key) != value for key, value in expected_value.items()
                ):
                    errors.append(f"Columna FG2 ausente o con contrato distinto: {name}")

        actual_constraints = contract.get("constraints")
        if not isinstance(actual_constraints, dict):
            errors.append("El contrato FG2 no devolvió restricciones")
        else:
            for name, expected_definition in FG2_PROFILE_ONBOARDING_CONSTRAINTS.items():
                actual = actual_constraints.get(name)
                if not isinstance(actual, dict) or actual.get("validated") is not True:
                    errors.append(f"Restricción FG2 ausente o no validada: {name}")
                    continue
                definition = re.sub(r"\s+", " ", str(actual.get("definition", "")).lower()).strip()
                expected_normalized = re.sub(r"\s+", " ", expected_definition.lower()).strip()
                if definition != expected_normalized:
                    errors.append(f"Definición de restricción FG2 distinta: {name}")

        function_contract = contract.get("function")
        if not isinstance(function_contract, dict) or any(
            function_contract.get(key) != value
            for key, value in {
                "identity_arguments": "",
                "return_type": "jsonb",
                "volatility": "s",
                "security_definer": False,
                "search_path": ["search_path=pg_catalog"],
                "anon_can_execute": False,
                "authenticated_can_execute": False,
                "service_role_can_execute": True,
            }.items()
        ):
            errors.append("La firma, search_path o ACL del verificador FG2 no cumple el contrato")

    public_res = public_get(db_target, "rpc/fg2_profile_onboarding_schema_contract")
    if public_res.status_code not in (401, 403, 404):
        errors.append(
            "El contrato FG2 no está restringido a service_role: "
            f"HTTP {public_res.status_code}"
        )

    if errors:
        return "ERROR", errors
    print("  OK: migration, seis columnas, cuatro constraints y RPC de verificación FG2")
    return "OK", []


def _expected_fg2_modality_function_source() -> str:
    migration = (
        Path(__file__).resolve().parents[2]
        / "db"
        / "migrations"
        / f"{FG2_MODALITY_PROVENANCE_MIGRATIONS[0]}.sql"
    ).read_text(encoding="utf-8")
    match = re.search(
        r"CREATE OR REPLACE FUNCTION public\.atomic_enrichment_promote\(.*?\)"
        r"\s+RETURNS.*?\bAS\s+\$\$(.*?)\$\$;",
        migration,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if not match:
        raise ValueError("No se pudo localizar el cuerpo fijado de atomic_enrichment_promote")
    return match.group(1).strip()


def check_fg2_modality_provenance_manifest_contract(db_target: DatabaseClient, manifest: str | None):
    if manifest is None:
        return "OK", []
    if manifest != FG2_MODALITY_PROVENANCE_MANIFEST_NAME:
        return "ERROR", [f"Manifest FG2 de modalidad no permitido: {manifest}"]

    print(f"\n[CHECK FG2] Modality provenance manifest contract: {manifest}")
    errors: list[str] = []
    migration_name = FG2_MODALITY_PROVENANCE_MIGRATIONS[0]
    try:
        target_migrations = service_select(db_target, "supabase_migrations", "name") or []
        applied = {row.get("name") for row in target_migrations if row.get("name")}
        if migration_name not in applied:
            errors.append(f"Migración FG2 de modalidad faltante: {migration_name}")
    except Exception as exc:
        errors.append(f"No se pudo verificar supabase_migrations para modalidad FG2: {exc}")

    schema_res = service_get(db_target, "rpc/fg2_modality_provenance_schema_contract")
    if schema_res.status_code != 200:
        errors.append(
            "fg2_modality_provenance_schema_contract no está disponible al service role: "
            f"HTTP {schema_res.status_code}"
        )
        contract = None
    else:
        try:
            contract = schema_res.json()
        except (TypeError, ValueError):
            contract = None
            errors.append("El contrato de modalidad FG2 no devolvió JSON válido")

    if isinstance(contract, dict):
        if contract.get("schema_version") != 1 or contract.get("function_count") != 1:
            errors.append("La versión o firma de atomic_enrichment_promote no coincide")
        function_contract = contract.get("function")
        if not isinstance(function_contract, dict):
            errors.append("El contrato FG2 no devolvió metadata de atomic_enrichment_promote")
        else:
            expected_function = {
                "identity_arguments": "p_enriched_data jsonb, p_cleansed_id uuid",
                "language": "plpgsql",
                "volatility": "v",
                "returns_set": True,
                "security_definer": True,
                "search_path": ["search_path=pg_catalog, public"],
                "anon_can_execute": False,
                "authenticated_can_execute": False,
                "service_role_can_execute": True,
            }
            if any(function_contract.get(key) != value for key, value in expected_function.items()):
                errors.append("La firma, seguridad, search_path o ACL de atomic_enrichment_promote difiere")
            return_type = str(function_contract.get("return_type", "")).rsplit(" ", 1)[-1].split(".")[-1]
            if return_type != "enriched_programs":
                errors.append("atomic_enrichment_promote no retorna enriched_programs")
            try:
                expected_source = _expected_fg2_modality_function_source()
            except (OSError, ValueError) as exc:
                expected_source = None
                errors.append(f"No se pudo validar el cuerpo esperado de la migración FG2: {exc}")
            if expected_source is not None and function_contract.get("source", "").strip() != expected_source:
                errors.append("El cuerpo desplegado de atomic_enrichment_promote difiere de la migración fijada")

        expected_contract_acl = {
            "contract_anon_can_execute": False,
            "contract_authenticated_can_execute": False,
            "contract_service_role_can_execute": True,
        }
        if any(contract.get(key) != value for key, value in expected_contract_acl.items()):
            errors.append("El RPC de verificación de modalidad no conserva ACL exclusiva de service_role")

    public_res = public_get(db_target, "rpc/fg2_modality_provenance_schema_contract")
    if public_res.status_code not in (401, 403, 404):
        errors.append(
            "El contrato de modalidad FG2 no está restringido a service_role: "
            f"HTTP {public_res.status_code}"
        )

    if errors:
        return "ERROR", errors
    print("  OK: migration, RPC de promoción, definición y ACL de verificación FG2")
    return "OK", []


def _expected_fg2_fill_only_function_source(function_name: str) -> str:
    if function_name not in {
        "fg2_claim_fill_only_recovery",
        "fg2_apply_fill_only_recovery",
        "fg2_fail_fill_only_recovery",
        "fg2_read_fill_only_recovery",
    }:
        raise ValueError("FG2 fill-only function is outside its fixed contract")
    migration = (
        Path(__file__).resolve().parents[2]
        / "db"
        / "migrations"
        / f"{FG2_FILL_ONLY_RECOVERY_MIGRATIONS[0]}.sql"
    ).read_text(encoding="utf-8")
    match = re.search(
        rf"CREATE OR REPLACE FUNCTION public\.{function_name}\(.*?\)"
        rf"\s+RETURNS.*?\bAS\s+\$\$(.*?)\$\$;",
        migration,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if not match:
        raise ValueError(f"No se pudo localizar el cuerpo fijado de {function_name}")
    return match.group(1).strip()


def check_fg2_fill_only_recovery_manifest_contract(db_target: DatabaseClient, manifest: str | None):
    if manifest is None:
        return "OK", []
    if manifest != FG2_FILL_ONLY_RECOVERY_MANIFEST_NAME:
        return "ERROR", [f"Manifest FG2 de recuperación fill-only no permitido: {manifest}"]

    print(f"\n[CHECK FG2] Fill-only recovery manifest contract: {manifest}")
    errors: list[str] = []
    migration_name = FG2_FILL_ONLY_RECOVERY_MIGRATIONS[0]
    try:
        target_migrations = service_select(db_target, "supabase_migrations", "name") or []
        applied = {row.get("name") for row in target_migrations if row.get("name")}
        if migration_name not in applied:
            errors.append(f"Migración FG2 fill-only faltante: {migration_name}")
    except Exception as exc:
        errors.append(f"No se pudo verificar supabase_migrations para FG2 fill-only: {exc}")

    schema_res = service_get(db_target, "rpc/fg2_fill_only_recovery_schema_contract")
    if schema_res.status_code != 200:
        errors.append(
            "fg2_fill_only_recovery_schema_contract no está disponible al service role: "
            f"HTTP {schema_res.status_code}"
        )
        contract = None
    else:
        try:
            contract = schema_res.json()
        except (TypeError, ValueError):
            contract = None
            errors.append("El contrato FG2 fill-only no devolvió JSON válido")

    if isinstance(contract, dict):
        required_true = (
            "table_exists", "table_rls_enabled", "table_has_no_policies",
            "table_no_direct_role_access", "claim_service_role_only",
            "apply_service_role_only", "fail_service_role_only", "read_service_role_only",
            "schema_contract_service_role_only", "helper_service_role_denied",
            "quality_dependencies_present",
        )
        if contract.get("schema_version") != 1 or contract.get("function_count") != 4:
            errors.append("La versión o cantidad de RPC del contrato FG2 fill-only difiere")
        for key in required_true:
            if contract.get(key) is not True:
                errors.append(f"El contrato FG2 fill-only incumple {key}")
        functions = contract.get("functions")
        signatures = {
            "fg2_claim_fill_only_recovery": "p_entry jsonb, p_manifest_sha256 text, p_candidate_sha text",
            "fg2_apply_fill_only_recovery": "p_request_id text, p_manifest_sha256 text, p_provider_used text, p_course_fields jsonb, p_enriched_fields jsonb, p_modality_provenance jsonb, p_result_sha256 text",
            "fg2_fail_fill_only_recovery": "p_request_id text, p_manifest_sha256 text, p_failure_code text",
            "fg2_read_fill_only_recovery": "p_request_id text, p_manifest_sha256 text",
        }
        if not isinstance(functions, dict) or set(functions) != set(signatures):
            errors.append("El contrato FG2 fill-only no devolvió las tres RPC esperadas")
        else:
            for name, expected_arguments in signatures.items():
                actual = functions.get(name)
                if not isinstance(actual, dict):
                    errors.append(f"Falta metadata de {name}")
                    continue
                if any(actual.get(key) != value for key, value in {
                    "identity_arguments": expected_arguments,
                    "return_type": "jsonb",
                    "language": "plpgsql",
                    "volatility": "v",
                    "security_definer": True,
                    "search_path": ["search_path=pg_catalog"],
                    "anon_can_execute": False,
                    "authenticated_can_execute": False,
                    "service_role_can_execute": True,
                }.items()):
                    errors.append(f"Firma, seguridad, search_path o ACL distintos en {name}")
                try:
                    expected_source = _expected_fg2_fill_only_function_source(name)
                except (OSError, ValueError) as exc:
                    errors.append(f"No se pudo validar el cuerpo esperado de {name}: {exc}")
                else:
                    if str(actual.get("source", "")).strip() != expected_source:
                        errors.append(f"El cuerpo desplegado de {name} difiere del manifest SQL fijado")

    public_res = public_get(db_target, "rpc/fg2_fill_only_recovery_schema_contract")
    if public_res.status_code not in (401, 403, 404):
        errors.append("El contrato FG2 fill-only no está restringido a service_role")
    if errors:
        return "ERROR", errors
    print("  OK: migration, tabla RLS sin acceso directo, tres mutation RPC y una lectura exacta service_role")
    return "OK", []


def _expected_fg2_sitemap_schema_contract_source() -> str:
    migration = (
        Path(__file__).resolve().parents[2]
        / "db"
        / "migrations"
        / f"{FG2_SITEMAP_CONTINUATION_MIGRATIONS[-1]}.sql"
    ).read_text(encoding="utf-8")
    match = re.search(
        r"CREATE OR REPLACE FUNCTION public\.fg2_sitemap_continuation_schema_contract\(\)"
        r"\s+RETURNS\s+jsonb.*?\bAS\s+\$function\$(.*?)\$function\$;",
        migration,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if not match:
        raise ValueError("No se pudo localizar el cuerpo fijado del contrato de sitemap FG2")
    return match.group(1).strip()


def check_fg2_sitemap_continuation_manifest_contract(db_target: DatabaseClient, manifest: str | None):
    if manifest is None:
        return "OK", []
    if manifest != FG2_SITEMAP_CONTINUATION_MANIFEST_NAME:
        return "ERROR", [f"Manifest FG2 sitemap no permitido: {manifest}"]

    print(f"\n[CHECK FG2] Scheduled sitemap continuation manifest contract: {manifest}")
    errors: list[str] = []
    try:
        target_migrations = service_select(db_target, "supabase_migrations", "name") or []
        applied = {row.get("name") for row in target_migrations if row.get("name")}
        missing = sorted(set(FG2_SITEMAP_CONTINUATION_MIGRATIONS) - applied)
        if missing:
            errors.append(f"Migraciones FG2 sitemap Pro faltantes: {missing}")
    except Exception as exc:
        errors.append(f"No se pudo verificar supabase_migrations para FG2 sitemap: {exc}")

    schema_res = service_get(db_target, "rpc/fg2_sitemap_continuation_schema_contract")
    if schema_res.status_code != 200:
        errors.append(
            "fg2_sitemap_continuation_schema_contract no está disponible al service role: "
            f"HTTP {schema_res.status_code}"
        )
        contract = None
    else:
        try:
            contract = schema_res.json()
        except (TypeError, ValueError):
            contract = None
            errors.append("El contrato FG2 sitemap no devolvió JSON válido")
        else:
            if not isinstance(contract, dict):
                errors.append("El contrato FG2 sitemap debe devolver un objeto JSON")

    if isinstance(contract, dict):
        required_true = (
            "windows_table_exists",
            "windows_state_nullable_jsonb",
            "windows_id_primary_key",
            "windows_id_institution_fk_cascade",
            "windows_rls_enabled",
            "windows_service_policy_exact",
            "windows_service_role_select",
            "windows_service_role_insert",
            "windows_service_role_update",
            "windows_anon_no_table_access",
            "windows_authenticated_no_table_access",
            "receipt_nullable_jsonb",
            "receipt_object_check_validated",
        )
        if contract.get("schema_version") != 1:
            errors.append("La versión del contrato de esquema FG2 sitemap difiere")
        for key in required_true:
            if contract.get(key) is not True:
                errors.append(f"El contrato FG2 sitemap incumple {key}")
        if contract.get("windows_service_role_delete") is not False:
            errors.append("fg2_sitemap_windows concede DELETE al service_role")

        function = contract.get("function")
        expected_function = {
            "identity_arguments": "",
            "return_type": "jsonb",
            "language": "sql",
            "volatility": "s",
            "security_definer": True,
            "search_path": ["search_path=pg_catalog"],
            "anon_can_execute": False,
            "authenticated_can_execute": False,
            "service_role_can_execute": True,
        }
        if not isinstance(function, dict) or any(
            function.get(key) != value for key, value in expected_function.items()
        ):
            errors.append("La firma, seguridad, search_path o ACL del verificador FG2 sitemap difiere")
        else:
            try:
                expected_source = _expected_fg2_sitemap_schema_contract_source()
            except (OSError, ValueError) as exc:
                errors.append(f"No se pudo verificar el source fijado del verificador FG2 sitemap: {exc}")
            else:
                if str(function.get("source", "")).strip() != expected_source:
                    errors.append("El cuerpo desplegado del verificador FG2 sitemap difiere del SQL fijado")

    public_res = public_get(db_target, "rpc/fg2_sitemap_continuation_schema_contract")
    if public_res.status_code not in (401, 403, 404):
        errors.append("El contrato FG2 sitemap no está restringido a service_role")
    if errors:
        return "ERROR", errors
    print("  OK: dos migraciones, checkpoint RLS/service-role y recibo JSON validado")
    return "OK", []


def compare_institutions(db_free: DatabaseClient, db_target: DatabaseClient):
    print("\n[CHECK 3] Catalogo institutions por slug")
    free_rows = _select_all(db_free, "institutions", "slug,name,website_url")
    target_rows = _select_all(db_target, "institutions", "slug,name,website_url")
    free = {r.get("slug"): r for r in free_rows if r.get("slug")}
    target = {r.get("slug"): r for r in target_rows if r.get("slug")}

    missing = sorted(set(free) - set(target))
    if missing:
        return "ERROR", [f"Institutions faltantes en target: {missing}"]
    extra = sorted(set(target) - set(free))
    if extra:
        print(f"  WARN: institutions extra en target: {extra}")
        return "WARN", [f"Institutions extra en target: {extra}"]
    print(f"  OK: {len(free)} institutions en paridad por slug")
    return "OK", []


def compare_profiles(db_free: DatabaseClient, db_target: DatabaseClient):
    print("\n[CHECK 4] Perfiles por institution slug")
    free_insts = {r.get("id"): r.get("slug") for r in service_select(db_free, "institutions", "id,slug") if r.get("id") and r.get("slug")}
    target_insts = {r.get("id"): r.get("slug") for r in service_select(db_target, "institutions", "id,slug") if r.get("id") and r.get("slug")}
    free_profile_ids = {r.get("institution_id") for r in service_select(db_free, "institution_site_profiles", "institution_id") if r.get("institution_id")}
    target_profile_ids = {r.get("institution_id") for r in service_select(db_target, "institution_site_profiles", "institution_id") if r.get("institution_id")}

    free = {free_insts[iid] for iid in free_profile_ids if iid in free_insts}
    target = {target_insts[iid] for iid in target_profile_ids if iid in target_insts}
    missing = sorted(free - target)
    if missing:
        return "ERROR", [f"Perfiles faltantes en target: {missing}"]
    extra = sorted(target - free)
    if extra:
        return "WARN", [f"Perfiles extra en target: {extra}"]
    print(f"  OK: {len(free)} perfiles en paridad por slug")
    return "OK", []


def normalize_value(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, ensure_ascii=False)
    return value


def normalize_row(row: dict[str, Any], exclude: set[str]) -> dict[str, Any]:
    return {
        key: normalize_value(value)
        for key, value in sorted(row.items())
        if key not in exclude and not key.endswith("_id")
    }


def compare_catalog_values(db_free: DatabaseClient, db_target: DatabaseClient):
    print("\n[CHECK 5] Valores de catalogos/configuracion")
    checks = [
        ("institutions", "slug", {"id", "created_at", "updated_at", "last_harvest_at", "last_harvest_duration_sec"}),
        ("categories", "slug", {"id", "created_at", "updated_at"}),
        ("market_salaries", "category", {"id", "created_at", "updated_at"}),
        ("category_rules", "keyword", {"id", "created_at", "updated_at"}),
    ]
    errors: list[str] = []
    warnings: list[str] = []

    for table, preferred_key, exclude in checks:
        try:
            free_rows = service_select(db_free, table, "*")
            target_rows = service_select(db_target, table, "*")
        except Exception as e:
            warnings.append(f"{table}: no se pudo comparar valores ({e})")
            continue

        def key_for(row: dict[str, Any]) -> str:
            for candidate in (preferred_key, "slug", "name", "keyword"):
                if row.get(candidate):
                    return str(row[candidate])
            return json.dumps(normalize_row(row, exclude), sort_keys=True, ensure_ascii=False)

        free = {key_for(row): normalize_row(row, exclude) for row in free_rows}
        target = {key_for(row): normalize_row(row, exclude) for row in target_rows}
        missing = sorted(set(free) - set(target))
        extra = sorted(set(target) - set(free))
        changed = sorted(key for key in set(free) & set(target) if free[key] != target[key])
        if missing or changed:
            errors.append(f"{table}: missing={missing}, changed={changed[:20]}")
        if extra:
            warnings.append(f"{table}: extra en target={extra}")

    profile_errors = compare_profile_values(db_free, db_target)
    errors.extend(profile_errors)

    if errors:
        return "ERROR", errors + warnings
    if warnings:
        return "WARN", warnings
    print("  OK: catalogos/configuracion sin drift material")
    return "OK", []


def compare_profile_values(db_free: DatabaseClient, db_target: DatabaseClient) -> list[str]:
    profile_fields = [
        "pipeline_ready",
        "discovery_enabled",
        "pipeline_enabled",
        "production_enabled",
        "site_type",
        "discovery_mode",
        "requires_stealth",
        "requires_cloudflare_bypass",
        "warmup_url",
        "detail_wait_ms",
        "catalog_max_pages",
        "catalog_scroll_iterations",
        "catalog_link_selector",
        "catalog_url_patterns",
        "allowed_url_patterns",
        "exclusion_patterns",
        "noise_patterns",
        "seed_urls",
        "popup_close_selectors",
        "title_prefix_removals",
        "title_split_separators",
        "price_regex",
        "field_defaults",
        "section_keywords",
        "section_mode_map",
        "section_course_type_map",
        "max_consecutive_errors",
        "circuit_open",
        "circuit_opened_at",
    ]
    columns = "institution_id," + ",".join(profile_fields)
    free_insts = {r.get("id"): r.get("slug") for r in service_select(db_free, "institutions", "id,slug") if r.get("id") and r.get("slug")}
    target_insts = {r.get("id"): r.get("slug") for r in service_select(db_target, "institutions", "id,slug") if r.get("id") and r.get("slug")}
    try:
        free_rows = service_select(db_free, "institution_site_profiles", columns)
        target_rows = service_select(db_target, "institution_site_profiles", columns)
    except Exception as e:
        return [f"institution_site_profiles: no se pudieron comparar valores ({e})"]
    free = {free_insts.get(r.get("institution_id")): normalize_row(r, {"institution_id"}) for r in free_rows if free_insts.get(r.get("institution_id"))}
    target = {target_insts.get(r.get("institution_id")): normalize_row(r, {"institution_id"}) for r in target_rows if target_insts.get(r.get("institution_id"))}
    changed = sorted(slug for slug in set(free) & set(target) if free[slug] != target[slug])
    missing = sorted(set(free) - set(target))
    errors = []
    if missing or changed:
        errors.append(f"institution_site_profiles: missing={missing}, changed={changed[:20]}")
    return errors


def report_operational_counts(db_free: DatabaseClient, db_target: DatabaseClient):
    print("\n[CHECK 6] Conteos operativos (informativo, no bloqueante)")
    messages: list[str] = []
    for table in sorted(OPERATIONAL_TABLES):
        try:
            free_count = db_free.count_service(table)
            target_count = db_target.count_service(table)
            msg = f"{table}: Free={free_count}, target={target_count}"
            print(f"  INFO: {msg}")
            messages.append(msg)
        except Exception as e:
            msg = f"{table}: no se pudo contar ({e})"
            print(f"  WARN: {msg}")
            messages.append(msg)
    return "OK", messages


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env", choices=["free", "pro"], default="pro")
    parser.add_argument("--strict", action="store_true")
    parser.add_argument(
        "--target-only",
        action="store_true",
        help="Valida solo el target con las credenciales del environment actual. Uso CI cuando GitHub no expone secrets de dos environments en un job.",
    )
    parser.add_argument(
        "--h2-manifest",
        choices=sorted(H2_MANIFEST_MIGRATIONS),
        help="Ajusta la verificacion target-only al manifiesto Pro aplicado.",
    )
    parser.add_argument(
        "--h3-manifest",
        choices=[H3_PRO_MANIFEST_NAME],
        help="Valida el contrato H3 Pro aplicado y su prerrequisito H2 expand/compat.",
    )
    parser.add_argument(
        "--fg2-manifest",
        choices=[FG2_PROFILE_ONBOARDING_MANIFEST_NAME],
        help="Valida solo el contrato de onboarding FG2; no implica prerrequisitos H2/H3.",
    )
    parser.add_argument(
        "--fg2-modality-manifest",
        choices=[FG2_MODALITY_PROVENANCE_MANIFEST_NAME],
        help="Valida la RPC de procedencia de modalidad FG2 y sus ACL; no implica prerrequisitos H2/H3.",
    )
    parser.add_argument(
        "--fg2-fill-only-manifest",
        choices=[FG2_FILL_ONLY_RECOVERY_MANIFEST_NAME],
        help="Valida el contrato de recuperación fill-only FG2 y sus RPC/ACL; no implica prerrequisitos H2/H3.",
    )
    parser.add_argument(
        "--fg2-sitemap-manifest",
        choices=[FG2_SITEMAP_CONTINUATION_MANIFEST_NAME],
        help="Valida las migraciones y el contrato de checkpoint/recibo del sitemap programado FG2.",
    )
    args = parser.parse_args()

    selected_manifests = [args.h2_manifest, args.h3_manifest, args.fg2_manifest, args.fg2_modality_manifest, args.fg2_fill_only_manifest, args.fg2_sitemap_manifest]
    if sum(value is not None for value in selected_manifests) > 1:
        parser.error("Los manifests H2, H3 y FG2 son mutuamente excluyentes")

    if args.target_only:
        load_environment(args.env)
        assert_environment(args.env)
        db_target = DatabaseClient()
        legacy_public_required = (
            False
            if args.fg2_manifest or args.fg2_modality_manifest or args.fg2_fill_only_manifest or args.fg2_sitemap_manifest
            else args.h2_manifest in (None, "f10-8-atomic-cleansing-provenance", "h2-expand-compat")
        )
        results = [
            ("target_columns", check_target_columns(db_target)),
            ("schema_contracts", check_schema_contracts(db_target, check_public=legacy_public_required)),
            ("h2_manifest_contract", check_h2_manifest_contract(db_target, args.h2_manifest)),
            ("h3_manifest_contract", check_h3_manifest_contract(db_target, args.h3_manifest)),
            (
                "fg2_profile_onboarding_manifest_contract",
                check_fg2_profile_onboarding_manifest_contract(db_target, args.fg2_manifest),
            ),
            (
                "fg2_modality_provenance_manifest_contract",
                check_fg2_modality_provenance_manifest_contract(db_target, args.fg2_modality_manifest),
            ),
            (
                "fg2_fill_only_recovery_manifest_contract",
                check_fg2_fill_only_recovery_manifest_contract(db_target, args.fg2_fill_only_manifest),
            ),
            (
                "fg2_sitemap_continuation_manifest_contract",
                check_fg2_sitemap_continuation_manifest_contract(db_target, args.fg2_sitemap_manifest),
            ),
        ]
        has_error = any(status == "ERROR" for _, (status, _) in results)
        print(f"\n{'=' * 60}")
        print("  TARGET CONFIG CHECK REPORT")
        print(f"{'=' * 60}")
        for name, (status, details) in results:
            print(f"  [{status}] {name}")
            for detail in details:
                print(f"    - {detail}")
        if has_error:
            print("  ERROR: schema/configuracion target incompleta")
            sys.exit(2)
        print("  OK: schema/configuracion target minima completa")
        sys.exit(0)

    if args.env != "pro":
        raise RuntimeError("El modo cross-environment requiere --env pro")
    free = get_environment_credentials("FREE")
    pro = get_environment_credentials("PRO")
    require_distinct_environments(free, pro)
    db_free = DatabaseClient(free.url, free.secret_key)
    db_target = DatabaseClient(pro.url, pro.secret_key)

    results = [
        ("migrations", compare_migrations(db_free, db_target)),
        ("columns", compare_columns(db_free, db_target)),
        ("schema_contracts", check_schema_contracts(db_target, check_public=False)),
        ("institutions", compare_institutions(db_free, db_target)),
        ("profiles", compare_profiles(db_free, db_target)),
        ("catalog_values", compare_catalog_values(db_free, db_target)),
        ("operational_counts", report_operational_counts(db_free, db_target)),
    ]

    has_error = any(status == "ERROR" for _, (status, _) in results)
    has_warning = any(status == "WARN" for _, (status, _) in results)

    print(f"\n{'=' * 60}")
    print("  PARITY CHECK REPORT")
    print(f"{'=' * 60}")
    for name, (status, details) in results:
        icon = {"OK": "OK", "WARN": "WARN", "ERROR": "ERROR"}[status]
        print(f"  [{icon}] {name}")
        for detail in details:
            if detail:
                print(f"    - {detail}")

    if has_error:
        print("  ERROR: paridad de configuracion/schema incompleta")
        sys.exit(2)
    if has_warning and args.strict:
        print("  ERROR: warnings en strict mode")
        sys.exit(2)
    if has_warning:
        print("  WARN: warnings no bloqueantes")
        sys.exit(1)
    print("  OK: paridad de configuracion/schema completa")
    sys.exit(0)


if __name__ == "__main__":
    main()
