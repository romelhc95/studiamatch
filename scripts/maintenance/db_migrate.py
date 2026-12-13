"""
db_migrate.py — Aplicador universal de migrations SQL para StudIAMatch.

Uso:
  python3 scripts/maintenance/db_migrate.py --env free [--dry-run]
  python3 scripts/maintenance/db_migrate.py --env pro --manifest <name> [--dry-run]

Flujo:
  1. Lee archivos db/migrations/*.sql ordenados por nombre
  2. Consulta supabase_migrations para saber cuáles ya están aplicadas
  3. Para cada archivo NO aplicado:
     a. Lee contenido SQL
     b. Ejecuta via RPC exec_sql()
     c. Si éxito → registra en supabase_migrations
     d. Si falla → aborta (no aplicar parcial)
  4. Reporta resumen

Requisito: La BD debe tener el RPC exec_sql(text) creado (Fase 95).
"""

import os
import sys
import json
import glob
import re
import hashlib
import argparse
import time
import requests
from datetime import datetime
from dotenv import load_dotenv
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from shared.db_client import get_db_client, _request_with_retry, DNS_RETRY_DELAYS
from shared.supabase_credentials import get_secret_key
from maintenance.pro_h3_migration_manifest import (
    PRO_MIGRATION_MANIFESTS,
    H3_PRO_MANIFEST_NAME,
    H3_PRO_MIGRATIONS,
    FG2_MODALITY_PROVENANCE_MANIFEST_NAME,
    FG2_FILL_ONLY_RECOVERY_MANIFEST_NAME,
    FG2_SITEMAP_CONTINUATION_MANIFEST_NAME,
    FG2_PROFILE_ONBOARDING_MANIFEST_NAME,
    H2_EXPAND_BASELINE_MIGRATIONS,
    H2_CURRENT_OBSERVATION_MIGRATION,
    validate_fg2_modality_provenance_manifest_tree,
    validate_fg2_fill_only_recovery_manifest_tree,
    validate_fg2_sitemap_continuation_manifest_tree,
    validate_fg2_profile_onboarding_manifest_tree,
    validate_h3_manifest_tree,
    validate_h2_cohort_inputs,
    validate_h2_current_observation_manifest_tree,
    validate_h2_verification_result,
)


MIGRATIONS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "db", "migrations"
)
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

SUPABASE_MIGRATIONS_TABLE = "supabase_migrations"
PRO_PROJECT_REF = "xwhtiqmboljkshrtviyw"


def load_environment(target):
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


def assert_environment(target):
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
        if parsed.scheme != "https" or parsed.hostname != expected_host or parsed.username or parsed.password or parsed.port not in (None, 443):
            raise RuntimeError(f"Pro target must be pinned to {expected_host}")
    get_secret_key()


def get_applied_migrations(db):
    """Retorna set de nombres de migrations ya aplicadas via PostgREST service key."""
    try:
        result = db._select_api(
            SUPABASE_MIGRATIONS_TABLE,
            filters=None,
            columns="name",
            limit=1000,
            order=None,
            use_service_role=True,
        )
        if isinstance(result, list):
            return {row.get("name") for row in result if row.get("name")}
    except Exception as e:
        raise RuntimeError(f"No se pudo leer supabase_migrations: {e}") from e

    raise RuntimeError("No se pudo leer supabase_migrations: respuesta vacia o invalida")


def extract_name(filepath):
    """Extrae nombre de migration del path: 20260510_descripcion"""
    basename = os.path.basename(filepath)
    return os.path.splitext(basename)[0]


def resolve_requested_migrations(args, parser):
    if args.env != "pro":
        if args.manifest:
            parser.error("--manifest solo esta permitido con --env pro")
        return tuple(args.only)

    if args.only:
        parser.error("--only no esta permitido con --env pro; usa --manifest")
    if not args.manifest:
        parser.error("--manifest es obligatorio para Pro")
    if args.manifest not in PRO_MIGRATION_MANIFESTS:
        allowed = ", ".join(sorted(PRO_MIGRATION_MANIFESTS))
        parser.error(f"manifest Pro no permitido: {args.manifest}. Permitidos: {allowed}")

    if args.manifest == H3_PRO_MANIFEST_NAME:
        try:
            validate_h3_manifest_tree(MIGRATIONS_DIR)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    if args.manifest == "h2-expand-compat":
        try:
            validate_h2_current_observation_manifest_tree(MIGRATIONS_DIR)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    if args.manifest == FG2_PROFILE_ONBOARDING_MANIFEST_NAME:
        try:
            validate_fg2_profile_onboarding_manifest_tree(MIGRATIONS_DIR)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    if args.manifest == FG2_MODALITY_PROVENANCE_MANIFEST_NAME:
        try:
            validate_fg2_modality_provenance_manifest_tree(MIGRATIONS_DIR)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    if args.manifest == FG2_FILL_ONLY_RECOVERY_MANIFEST_NAME:
        try:
            validate_fg2_fill_only_recovery_manifest_tree(MIGRATIONS_DIR)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    if args.manifest == FG2_SITEMAP_CONTINUATION_MANIFEST_NAME:
        try:
            validate_fg2_sitemap_continuation_manifest_tree(MIGRATIONS_DIR)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))

    return PRO_MIGRATION_MANIFESTS[args.manifest]


def _exec_sql_with_retry(db, sql, max_retries=2):
    """Ejecuta SQL via RPC exec_sql con reintento."""
    for attempt in range(1, max_retries + 1):
        try:
            result = db.rpc_raise("exec_sql", {"sql_text": sql})
            return result
        except Exception as e:
            estr = str(e)
            if 'PGRST202' in estr:
                if attempt < max_retries:
                    print(f"  ⏳ Schema cache no actualizado (PGRST202). Reintento {attempt}/{max_retries}...")
                    time.sleep(3)
                    continue
            print(f"  ❌ ERROR: {e}")
            break

    print("  ❌ No se pudo ejecutar SQL via exec_sql. No se registra la migration.")
    return None


def _ensure_migration_table(db):
    """Crea supabase_migrations si no existe usando exec_sql."""
    for attempt in range(2):
        try:
            db.rpc_raise("exec_sql", {
                "sql_text": f"CREATE TABLE IF NOT EXISTS public.{SUPABASE_MIGRATIONS_TABLE} (version BIGINT NOT NULL, name TEXT PRIMARY KEY, statements TEXT DEFAULT '', applied_at TIMESTAMPTZ DEFAULT now());"
            })
            return
        except Exception:
            if attempt == 0:
                time.sleep(3)


def _try_register_migration(db, name):
    """Registra migration como aplicada en supabase_migrations.
    Si PostgREST falla, se reporta y la siguiente corrida la volvera a listar."""
    now = datetime.utcnow().isoformat()
    try:
        _ensure_migration_table(db)
        try:
            db.insert(SUPABASE_MIGRATIONS_TABLE, [{
                "version": 0, "name": name, "statements": "", "applied_at": now
            }])
            return True
        except Exception as e:
            raise RuntimeError(f"No se pudo registrar migration {name}: {e}") from e
    except Exception as e:
        raise RuntimeError(f"No se pudo asegurar supabase_migrations: {e}") from e


def _sql_literal(value):
    return "'" + str(value).replace("'", "''") + "'"


def render_migration_sql(name, sql):
    replacements = {
        "__H2_EXPECTED_ELIGIBLE_COUNT__": os.environ.get("H2_EXPECTED_ELIGIBLE_COUNT", ""),
        "__H2_EXPECTED_COHORT_DIGEST__": os.environ.get("H2_EXPECTED_COHORT_DIGEST", ""),
        "__H2_PAYLOAD_SHA__": os.environ.get("H2_PAYLOAD_SHA", "unknown"),
        "__H2_AUTHORIZATION_ID__": os.environ.get("H2_AUTHORIZATION_ID", os.environ.get("DDL_AUTHORIZATION_ID", "unknown")),
    }
    rendered = sql
    for token, value in replacements.items():
        if token in rendered:
            if not value:
                raise RuntimeError(f"{token} requerido para aplicar {name}")
            rendered = rendered.replace(token, str(value))
    return rendered


def build_atomic_migration_sql(name, sql):
    settings = []
    setting_map = {
        "app.h2_expected_eligible_count": os.environ.get("H2_EXPECTED_ELIGIBLE_COUNT"),
        "app.h2_expected_cohort_digest": os.environ.get("H2_EXPECTED_COHORT_DIGEST"),
        "app.h2_payload_sha": os.environ.get("H2_PAYLOAD_SHA", "unknown"),
        "app.h2_authorization_id": os.environ.get("H2_AUTHORIZATION_ID", os.environ.get("DDL_AUTHORIZATION_ID", "unknown")),
    }
    if name.startswith("20260827_h2_pro_"):
        for key, value in setting_map.items():
            if value:
                settings.append(f"SELECT set_config({_sql_literal(key)}, {_sql_literal(value)}, true);")
    return "\n".join([
        f"CREATE TABLE IF NOT EXISTS public.{SUPABASE_MIGRATIONS_TABLE} (version BIGINT NOT NULL, name TEXT PRIMARY KEY, statements TEXT DEFAULT '', applied_at TIMESTAMPTZ DEFAULT now());",
        *settings,
        sql,
        (
            f"INSERT INTO public.{SUPABASE_MIGRATIONS_TABLE} (version, name, statements, applied_at) "
            f"VALUES (0, {_sql_literal(name)}, '', now()) "
            "ON CONFLICT (name) DO NOTHING;"
        ),
    ])


def is_h2_additive_verifier_transition(applied_migrations, pending_migrations):
    """Return true only for the exact five-installed/one-pending H2 refresh."""
    applied_h2 = {
        name for name in applied_migrations
        if isinstance(name, str) and "_h2_pro_" in name
    }
    return (
        applied_h2 == set(H2_EXPAND_BASELINE_MIGRATIONS)
        and set(pending_migrations) == {H2_CURRENT_OBSERVATION_MIGRATION}
    )


def validate_h2_additive_apply_inputs():
    """Validate historical snapshot and Report-time current-cohort bindings."""
    try:
        historical_count, historical_digest = validate_h2_cohort_inputs(
            os.environ.get("H2_EXPECTED_ELIGIBLE_COUNT", ""),
            os.environ.get("H2_EXPECTED_COHORT_DIGEST", ""),
        )
        current_count, current_digest = validate_h2_cohort_inputs(
            os.environ.get("H2_EXPECTED_CURRENT_ELIGIBLE_COUNT", ""),
            os.environ.get("H2_EXPECTED_CURRENT_ELIGIBLE_DIGEST", ""),
        )
    except ValueError as exc:
        raise RuntimeError(f"H2 additive apply inputs are invalid: {exc}") from exc
    return historical_count, historical_digest, current_count, current_digest


def build_h2_additive_apply_guard_sql():
    """Build a transaction-local guard for ledger, frozen history, and Report identity."""
    historical_count, historical_digest, current_count, current_digest = validate_h2_additive_apply_inputs()
    baseline_names = ", ".join(_sql_literal(name) for name in sorted(H2_EXPAND_BASELINE_MIGRATIONS))
    expected_names = f"ARRAY[{baseline_names}]::TEXT[]"
    return f"""
DO $h2_additive_apply_guard$
DECLARE
    _h2_ledger_names TEXT[];
    _historical_count INTEGER;
    _historical_expected_count INTEGER;
    _historical_digest TEXT;
    _historical_metadata_count INTEGER;
    _historical_metadata_digest INTEGER;
    _historical_ids_digest TEXT;
    _current_eligible_count INTEGER;
    _current_eligible_digest TEXT;
BEGIN
    LOCK TABLE public.supabase_migrations IN SHARE ROW EXCLUSIVE MODE;
    LOCK TABLE public.courses IN SHARE MODE;
    LOCK TABLE public.institution_site_profiles IN SHARE MODE;
    LOCK TABLE private.h2_legacy_public_course_cohort IN SHARE MODE;

    SELECT COALESCE(array_agg(name ORDER BY name), ARRAY[]::TEXT[])
      INTO _h2_ledger_names
      FROM public.supabase_migrations
     WHERE name ~ '_h2_pro_';
    IF _h2_ledger_names IS DISTINCT FROM {expected_names} THEN
        RAISE EXCEPTION 'H2 additive apply requires exactly five historical migrations and the sixth as the sole pending migration';
    END IF;

    IF to_regclass('private.h2_legacy_public_course_cohort') IS NULL THEN
        RAISE EXCEPTION 'H2 additive apply requires the frozen historical cohort';
    END IF;
    SELECT count(*)::INTEGER,
           min(snapshot_expected_count),
           min(snapshot_ids_sha256),
           count(DISTINCT snapshot_expected_count),
           count(DISTINCT snapshot_ids_sha256),
           'sha256:' || encode(
               sha256(convert_to(COALESCE(string_agg(course_id::TEXT, ',' ORDER BY course_id::TEXT), ''), 'UTF8')),
               'hex'
           )
      INTO _historical_count, _historical_expected_count, _historical_digest,
           _historical_metadata_count, _historical_metadata_digest, _historical_ids_digest
      FROM private.h2_legacy_public_course_cohort;
    IF _historical_count <> {historical_count}
       OR _historical_expected_count IS DISTINCT FROM {historical_count}
       OR _historical_digest IS DISTINCT FROM {_sql_literal(historical_digest)}
       OR _historical_metadata_count <> 1
       OR _historical_metadata_digest <> 1
       OR _historical_ids_digest IS DISTINCT FROM {_sql_literal(historical_digest)} THEN
        RAISE EXCEPTION 'H2 additive apply frozen snapshot changed after Report';
    END IF;

    WITH production_institutions AS (
        SELECT institution_id
          FROM public.institution_site_profiles
         WHERE production_enabled IS TRUE
           AND COALESCE(notes, '') <> 'DB_AS_CODE_RELEASE_CANARY'
    ), current_eligible AS (
        SELECT c.id::TEXT AS id
          FROM public.courses c
          JOIN production_institutions p ON p.institution_id = c.institution_id
         WHERE c.is_active IS TRUE
           AND c.is_verified IS TRUE
           AND (c.url IS NULL OR c.url NOT LIKE 'https://canary.invalid/%')
    )
    SELECT count(*)::INTEGER,
           'sha256:' || encode(
               sha256(convert_to(COALESCE(string_agg(id, ',' ORDER BY id), ''), 'UTF8')),
               'hex'
           )
      INTO _current_eligible_count, _current_eligible_digest
      FROM current_eligible;
    IF _current_eligible_count <> {current_count}
       OR _current_eligible_digest IS DISTINCT FROM {_sql_literal(current_digest)} THEN
        RAISE EXCEPTION 'H2 additive apply current eligible cohort changed after Report';
    END IF;
END;
$h2_additive_apply_guard$;
""".strip()


def assert_h2_additive_preapply_guard(db, pending_migrations):
    """Re-read ledger, pins, and Report-bound eligibility before the SQL CAS guard."""
    applied = get_applied_migrations(db)
    if not is_h2_additive_verifier_transition(applied, pending_migrations):
        raise RuntimeError(
            "H2 additive apply stopped: ledger is no longer exactly five historical migrations "
            "with the current-observation migration as the sole pending item"
        )
    validate_h2_additive_apply_inputs()
    try:
        validate_h2_current_observation_manifest_tree(MIGRATIONS_DIR)
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"H2 additive apply stopped: pinned migration changed: {exc}") from exc

    _historical_count, _historical_digest, expected_current_count, expected_current_digest = (
        validate_h2_additive_apply_inputs()
    )
    courses = _select_service_all(db, "courses", "id,institution_id,is_active,is_verified,url")
    profiles = _select_service_all(db, "institution_site_profiles", "institution_id,production_enabled,notes")
    production_institutions = {
        row.get("institution_id")
        for row in profiles
        if row.get("institution_id")
        and row.get("production_enabled") is True
        and (row.get("notes") or "") != "DB_AS_CODE_RELEASE_CANARY"
    }
    eligible_ids = sorted(
        row["id"]
        for row in courses
        if row.get("id")
        and row.get("institution_id") in production_institutions
        and row.get("is_active") is True
        and row.get("is_verified") is True
        and not (row.get("url") or "").startswith("https://canary.invalid/")
    )
    actual_current_digest = "sha256:" + hashlib.sha256(",".join(eligible_ids).encode("utf-8")).hexdigest()
    if len(eligible_ids) != expected_current_count or actual_current_digest != expected_current_digest:
        raise RuntimeError("H2 additive apply current eligible cohort changed after Report")


def apply_migration(db, filepath, dry_run=False, *, h2_additive_guard=False):
    """Aplica un archivo SQL como migration. Retorna True si éxito."""
    name = extract_name(filepath)

    if h2_additive_guard:
        if name != H2_CURRENT_OBSERVATION_MIGRATION:
            raise RuntimeError("H2 additive apply guard may only be used for the pinned verifier migration")
        try:
            validate_h2_current_observation_manifest_tree(MIGRATIONS_DIR)
        except (OSError, ValueError) as exc:
            raise RuntimeError(f"H2 additive apply stopped: pinned migration changed: {exc}") from exc
        validate_h2_additive_apply_inputs()

    with open(filepath, "r", encoding="utf-8") as f:
        sql = f.read()

    if not sql.strip():
        print(f"  ⚠️  {name} — archivo vacío, se salta")
        return False

    if dry_run:
        print(f"  ⏳ {name} — PENDIENTE (dry-run, no se ejecuta)")
        return True

    print(f"  ⏳ {name} — aplicando...")

    sql = render_migration_sql(name, sql)
    atomic_sql = build_atomic_migration_sql(name, sql)
    if h2_additive_guard:
        atomic_sql = build_h2_additive_apply_guard_sql() + "\n" + atomic_sql
    result = _exec_sql_with_retry(db, atomic_sql)
    if result is None:
        return False

    try:
        db.rpc("exec_sql", {"sql_text": "NOTIFY pgrst, 'reload schema';"})
    except Exception:
        pass

    return True


def resolve_migration_files(requested_migrations):
    if not requested_migrations:
        return sorted(glob.glob(os.path.join(MIGRATIONS_DIR, "*.sql")))

    migration_files = []
    missing = []
    for name in requested_migrations:
        filepath = os.path.join(MIGRATIONS_DIR, f"{name}.sql")
        if os.path.exists(filepath):
            migration_files.append(filepath)
        else:
            missing.append(name)
    if missing:
        print(f"  🛑 Migrations solicitadas no existen: {missing}")
        sys.exit(1)
    return migration_files


def _select_all_with_role(db, table, columns, *, use_service_role):
    rows = []
    offset = 0
    limit = 1000
    while True:
        url = f"{db.supabase_url}/rest/v1/{table}?select={columns}&limit={limit}&offset={offset}"
        res = _request_with_retry(
            requests.get,
            url,
            headers=db._get_headers(use_service_role=use_service_role),
            timeout=30,
        )
        if res.status_code != 200:
            raise RuntimeError(
                f"No se pudo leer {table} para preflight H2: {res.status_code} {(res.text or '')[:200]}"
            )
        page = res.json() if res.content else []
        rows.extend(page)
        if len(page) < limit:
            return rows
        offset += limit


def _select_service_all(db, table, columns):
    return _select_all_with_role(db, table, columns, use_service_role=True)


def _select_public_all(db, table, columns):
    return _select_all_with_role(db, table, columns, use_service_role=False)


def assert_h2_expand_preapply_guard(db):
    expected_count_raw = os.environ.get("H2_EXPECTED_ELIGIBLE_COUNT")
    expected_digest = os.environ.get("H2_EXPECTED_COHORT_DIGEST")
    if not expected_count_raw or not expected_digest:
        raise RuntimeError(
            "H2_EXPECTED_ELIGIBLE_COUNT y H2_EXPECTED_COHORT_DIGEST son obligatorios "
            "antes de aplicar h2-expand-compat"
        )
    try:
        expected_count = int(expected_count_raw)
    except ValueError as exc:
        raise RuntimeError(f"H2_EXPECTED_ELIGIBLE_COUNT invalido: {expected_count_raw}") from exc
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", expected_digest):
        raise RuntimeError("H2_EXPECTED_COHORT_DIGEST debe tener formato sha256:<64 hex chars>")

    public_ids = sorted(row["id"] for row in _select_public_all(db, "courses", "id") if row.get("id"))
    courses = _select_service_all(db, "courses", "id,institution_id,is_active,is_verified,url")
    profiles = _select_service_all(db, "institution_site_profiles", "institution_id,production_enabled,notes")
    production_institutions = {
        row.get("institution_id")
        for row in profiles
        if row.get("institution_id")
        and row.get("production_enabled") is True
        and (row.get("notes") or "") != "DB_AS_CODE_RELEASE_CANARY"
    }
    eligible_ids = sorted(
        row["id"]
        for row in courses
        if row.get("id")
        and row.get("institution_id") in production_institutions
        and row.get("is_active") is True
        and row.get("is_verified") is True
        and not (row.get("url") or "").startswith("https://canary.invalid/")
    )
    if public_ids != eligible_ids:
        raise RuntimeError(
            "H2 Pro pre-apply public visibility drift: "
            f"public={len(public_ids)} eligible={len(eligible_ids)}"
        )
    actual_digest = "sha256:" + hashlib.sha256(",".join(public_ids).encode("utf-8")).hexdigest()
    if len(public_ids) != expected_count or actual_digest != expected_digest:
        raise RuntimeError(
            "H2 Pro pre-apply cohort drift: "
            f"expected count/digest {expected_count}/{expected_digest}, "
            f"got {len(public_ids)}/{actual_digest}"
        )


def assert_h3_expand_preapply_guard(db):
    """Verify H2 expand compatibility before any H3 Pro migration is applied."""
    try:
        expected_count, expected_digest = validate_h2_cohort_inputs(
            os.environ.get("H2_EXPECTED_ELIGIBLE_COUNT", ""),
            os.environ.get("H2_EXPECTED_COHORT_DIGEST", ""),
        )
    except ValueError as exc:
        raise RuntimeError(f"H3 expand precondition: {exc}") from exc

    url = f"{db.supabase_url}/rest/v1/rpc/h2_verify_expand_compat"
    response = requests.post(
        url,
        headers=db._get_headers(use_service_role=True),
        json={
            "p_expected_count": expected_count,
            "p_expected_cohort_digest": expected_digest,
        },
        timeout=30,
        allow_redirects=False,
    )
    if response.status_code not in (200, 201):
        raise RuntimeError(
            "H3 expand precondition failed: h2_verify_expand_compat did not pass "
            f"(HTTP {response.status_code}); no H3 migration was applied"
        )

    result = response.json() if response.content else None
    contract_errors = validate_h2_verification_result(
        result,
        expected_count,
        expected_digest,
        expected_direct_courses_public=True,
    )
    if contract_errors:
        raise RuntimeError(
            "H3 expand precondition failed: H2 frozen-history/current-visibility contract differs; "
            f"{contract_errors}; "
            "no H3 migration was applied"
        )


def requires_h2_expand_baseline_guard(applied_migrations, pending_migrations) -> bool:
    """Keep the original guard unless this is the exact additive verifier transition."""
    pending = set(pending_migrations)
    if not pending:
        return False
    return not is_h2_additive_verifier_transition(applied_migrations, pending)


def main():
    parser = argparse.ArgumentParser(description="Aplicador de migrations SQL")
    parser.add_argument("--env", choices=["free", "pro"], default="free",
                        help="Ambiente target: free (desarrollo) o pro (producción)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Solo listar migrations pendientes sin ejecutar")
    parser.add_argument("--only", action="append", default=[],
                        help="Aplicar/listar solo migrations cuyo nombre coincida exactamente. Repetible.")
    parser.add_argument("--manifest", choices=sorted(PRO_MIGRATION_MANIFESTS),
                        help="Manifiesto cerrado de migrations Pro. Obligatorio con --env pro.")
    args = parser.parse_args()
    requested_migrations = resolve_requested_migrations(args, parser)

    print(f"\n{'='*60}")
    print(f"  db_migrate.py — Environment: {args.env.upper()}")
    if args.manifest:
        print(f"  Manifest: {args.manifest}")
    if args.dry_run:
        print(f"  Modo: DRY-RUN (solo diagnóstico)")
    print(f"{'='*60}\n")

    migration_files = resolve_migration_files(requested_migrations)
    if not migration_files:
        print("  No se encontraron archivos SQL en db/migrations/")
        sys.exit(0)

    print(f"  Archivos encontrados: {len(migration_files)}")
    print()

    load_environment(args.env)
    db = None
    applied = set()
    try:
        assert_environment(args.env)
        db = get_db_client()
        applied = get_applied_migrations(db)
    except Exception as e:
        if not args.dry_run:
            raise
        if args.env == "pro" and os.environ.get("GITHUB_ACTIONS") == "true":
            raise RuntimeError(f"Dry-run Pro en CI requiere ledger remoto accesible: {e}") from e
        print(f"  ⚠️  Dry-run offline: no se pudo consultar ledger remoto ({e})")
        print("  ⚠️  Se listan todas las migrations solicitadas como pendientes offline")
    print(f"  Migrations ya aplicadas: {len(applied)}")
    print()

    pending = []
    for f in migration_files:
        name = extract_name(f)
        if name not in applied:
            pending.append(f)

    if not pending:
        print("  ✅ No hay migrations pendientes. Todo al día.")
        sys.exit(0)

    pending_names = {extract_name(path) for path in pending}
    h2_additive_apply = (
        args.env == "pro"
        and args.manifest == "h2-expand-compat"
        and not args.dry_run
        and is_h2_additive_verifier_transition(applied, pending_names)
    )
    if h2_additive_apply:
        assert_h2_additive_preapply_guard(db, pending_names)
    elif (
        args.env == "pro"
        and args.manifest == "h2-expand-compat"
        and not args.dry_run
        and requires_h2_expand_baseline_guard(applied, pending_names)
    ):
        assert_h2_expand_preapply_guard(db)
    if args.env == "pro" and args.manifest == H3_PRO_MANIFEST_NAME and not args.dry_run:
        assert_h3_expand_preapply_guard(db)

    print(f"  Migrations pendientes: {len(pending)}")
    print()

    success_count = 0
    fail_count = 0

    for f in pending:
        is_additive_verifier = (
            h2_additive_apply
            and extract_name(f) == H2_CURRENT_OBSERVATION_MIGRATION
        )
        if is_additive_verifier:
            # Repeat the read-only ledger and pin checks immediately before the
            # single RPC; the SQL guard below closes the remaining race in-transaction.
            assert_h2_additive_preapply_guard(db, pending_names)
        ok = apply_migration(db, f, dry_run=args.dry_run, h2_additive_guard=is_additive_verifier)
        if ok:
            success_count += 1
        else:
            fail_count += 1
            if not args.dry_run:
                print(f"\n  🛑 Error aplicando {extract_name(f)}. Abortando.")
                break

    print(f"\n{'='*60}")
    print(f"  RESUMEN:")
    if args.dry_run:
        print(f"    Pendientes listadas: {success_count}/{len(pending)}")
        print(f"    Aplicadas:           0 (dry-run)")
    else:
        print(f"    Aplicadas:  {success_count}/{len(pending)}")
    print(f"    Errores:    {fail_count}")
    print(f"    Previas:    {len(applied)}")
    print(f"{'='*60}\n")

    if fail_count > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
