from pathlib import Path
import ast
import importlib.util
import os
import re
import subprocess
import sys
from unittest.mock import Mock

import pytest

from scripts.shared import db_client as db_client_module
from scripts.maintenance import migrate_data_to_pro as migration_module
from scripts.shared.db_client import (
    DatabaseAPIError,
    DatabaseClient,
    DatabaseWriteOutcomeUnknown,
)
from scripts.shared.supabase_credentials import (
    SupabaseCredentialError,
    build_supabase_headers,
    get_environment_credentials,
    get_publishable_key,
    get_secret_key,
    require_distinct_environments,
    validate_api_key,
)


ROOT = Path(__file__).resolve().parents[1]
THIS_FILE = Path(__file__).resolve()
SOURCE_PATTERNS = (
    "scripts/**/*.py",
    "scripts/**/*.sh",
    "tests/**/*.py",
    "web/functions/**/*.ts",
    "web/src/**/*.ts",
    "web/src/**/*.tsx",
    "supabase/functions/**/*.ts",
    ".github/workflows/*.yml",
    ".github/workflows/*.yaml",
    ".github/scripts/*.sh",
    ".githooks/*",
    "db/migrations/*.py",
    "*.py",
    "*.sh",
    "web/*.js",
    "web/*.ts",
)
SOURCE_FILES = tuple(
    sorted(
        {
            path.resolve()
            for pattern in SOURCE_PATTERNS
            for path in ROOT.glob(pattern)
            if path.is_file() and path.resolve() != THIS_FILE
        }
    )
)

FORBIDDEN_LEGACY_KEY_NAMES = {
    "NEXT_PUBLIC_SUPABASE_" + "ANON_KEY",
    "SUPABASE_" + "ANON_KEY",
    "SUPABASE_" + "KEY",
    "SUPABASE_PRO_" + "PUBLISHABLE_KEY",
    "SUPABASE_PRO_" + "SECRET_KEY",
    "SUPABASE_" + "SERVICE_ROLE_KEY",
}

BEARER_IDENTITY_PATTERN = re.compile(
    r"Bearer\s+(?:\$\{(?P<template>[A-Za-z_][A-Za-z0-9_.]*)\}"
    r"|\{(?P<braced>[A-Za-z_][A-Za-z0-9_.]*)\}"
    r"|(?P<literal>[A-Za-z0-9_-]+))"
    r"|Bearer\s*[\"']\s*\+\s*(?P<concat>[A-Za-z_][A-Za-z0-9_.]*)",
    re.IGNORECASE,
)

# Bearer is denied unless path, runtime identity, provider and source variable
# all match this closed inventory.
APPROVED_BEARERS = {
    ".github/workflows/db-sync-to-pro.yml": {
        "identities": {"SUPABASE_ACCESS_TOKEN"},
        "provider": "supabase-management-api",
        "provider_marker": "api.supabase.com",
        "provider_env": "SUPABASE_ACCESS_TOKEN",
        "derivation_marker": "SUPABASE_ACCESS_TOKEN: ${{ secrets.SUPABASE_ACCESS_TOKEN }}",
    },
    ".github/workflows/security-audit.yml": {
        "identities": {"GITHUB_TOKEN"},
        "provider": "github-actions-api",
        "provider_marker": "api.github.com",
        "provider_env": "GITHUB_TOKEN",
        "derivation_marker": "GITHUB_TOKEN: ${{ github.token }}",
    },
    "scripts/security/fetch_h2_v1_job_log_markers.py": {
        "identities": {"token"},
        "provider": "github-actions-api",
        "provider_marker": 'API_ORIGIN = "https://api.github.com"',
        "provider_env": "GITHUB_TOKEN",
        "derivation_marker": 'os.environ.get("GITHUB_TOKEN", "")',
        "required_markers": (
            'api_url = f"{API_ORIGIN}/repos/{repository}/actions/jobs/{job_id}/logs"',
            '"Authorization": f"Bearer {token}"',
            'download_request = Request(download_url, headers={"Accept": "text/plain"})',
        ),
    },
    ".github/workflows/fg2-fill-only-recovery.yml": {
        "identities": {"token"},
        "provider": "github-actions-api",
        "provider_marker": "api.github.com",
        "provider_env": "GH_TOKEN",
        "derivation_marker": 'token = os.environ["GH_TOKEN"]',
    },
    "scripts/core/enrichment_worker.py": {
        "identities": {"CF_API_TOKEN", "OPENAI_API_KEY"},
        "providers": {
            "CF_API_TOKEN": {
                "provider": "cloudflare-workers-ai",
                "provider_marker": "api.cloudflare.com",
                "provider_env": "CF_API_TOKEN",
                "derivation_marker": 'CF_API_TOKEN = os.getenv("CF_API_TOKEN")',
            },
            "OPENAI_API_KEY": {
                "provider": "openai-api",
                "provider_marker": "api.openai.com",
                "provider_env": "OPENAI_API_KEY",
                "derivation_marker": 'OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")',
            },
        },
    },
    "tests/fg2_local_auth_adapter/fg2_real_external_policy.py": {
        "identities": {"self.cloudflare_api_token"},
        "provider": "cloudflare-workers-ai",
        "provider_marker": "api.cloudflare.com",
        "provider_env": "CF_API_TOKEN",
        "derivation_marker": "cloudflare_api_token=(os.environ.get(\"CF_API_TOKEN\") or None) if max_cloudflare_calls else None",
    },
    "scripts/maintenance/diag_schema_diff.py": {
        "identities": {"MGMT_TOKEN"},
        "provider": "supabase-management-api",
        "provider_marker": "api.supabase.com",
        "provider_env": "SUPABASE_MGMT_TOKEN",
        "derivation_marker": "MGMT_TOKEN = os.environ.get('SUPABASE_MGMT_TOKEN', '')",
    },
    "scripts/maintenance/migrate_data_to_pro.py": {
        "identities": {"MGMT_TOKEN"},
        "provider": "supabase-management-api",
        "provider_marker": "api.supabase.com",
        "provider_env": "SUPABASE_MGMT_TOKEN",
        "derivation_marker": "MGMT_TOKEN = os.environ.get('SUPABASE_MGMT_TOKEN', '')",
    },
    "scripts/maintenance/migrate_rpcs_to_pro.py": {
        "identities": {"supabase_management_token"},
        "provider": "supabase-management-api",
        "provider_marker": "api.supabase.com",
        "provider_env": "SUPABASE_MGMT_TOKEN",
        "derivation_marker": "supabase_management_token = os.environ.get('SUPABASE_MGMT_TOKEN', '')",
    },
    "scripts/maintenance/verify_pro_schema.py": {
        "identities": {"supabase_management_token"},
        "provider": "supabase-management-api",
        "provider_marker": "api.supabase.com",
        "provider_env": "SUPABASE_MGMT_TOKEN",
        "derivation_marker": "supabase_management_token = os.environ.get('SUPABASE_MGMT_TOKEN', '')",
    },
    "scripts/deprecated/fase32b_migrate_free_to_pro.py": {
        "identities": {"MGMT_TOKEN"},
        "provider": "supabase-management-api",
        "provider_marker": "api.supabase.com",
        "provider_env": "SUPABASE_MGMT_TOKEN",
        "derivation_marker": "MGMT_TOKEN = os.environ.get('SUPABASE_MGMT_TOKEN', '')",
    },
    "db/migrations/apply_cleansing_fix_pro.py": {
        "identities": {"MGMT_TOKEN"},
        "provider": "supabase-management-api",
        "provider_marker": "api.supabase.com",
        "provider_env": "SUPABASE_MGMT_TOKEN",
        "derivation_marker": "MGMT_TOKEN = os.environ.get('SUPABASE_MGMT_TOKEN', '')",
    },
    "supabase/functions/send-lead-emails/index.ts": {
        "identities": {"RESEND_API_KEY"},
        "provider": "resend-api",
        "provider_marker": "api.resend.com",
        "provider_env": "RESEND_API_KEY",
        "derivation_marker": 'RESEND_API_KEY = Deno.env.get("RESEND_API_KEY")',
    },
}

APPROVED_BEARER_TEST_LITERALS = {
    "tests/test_frontend_public_surfaces_playwright.py": {"blocked"},
    "tests/test_h2_v1_job_log_fetcher.py": {"github-app-token-never-returned"},
    # This generated JWT exists only for the isolated PG17/PostgREST harness;
    # its single construction and local proxy path are pinned below.
    "tests/h3req1_pipeline_postgrest_pg17_integration.py": {"token"},
    "tests/fg2_full_pipeline_pg17/sitecustomize.py": {"SERVICE_JWT"},
    "tests/fg2_full_pipeline_pg17/sitemap_windows_fixture.py": {"SERVICE_JWT"},
    "tests/fg2_full_pipeline_pg17/verify_fg2_291_admin.py": {"SERVICE_JWT", "ADMIN_JWT"},
    "tests/fg2_full_pipeline_pg17/verify_scheduled_alias_admin.py": {"SERVICE_JWT"},
    "tests/fg2_full_pipeline_pg17/verify_config_only_natural_schedule_admin.py": {"SERVICE_JWT"},
    "tests/fg2_full_pipeline_pg17/verify_scheduled_alias_second_window_admin.py": {"SERVICE_JWT"},
    "tests/fg2_full_pipeline_pg17/verify_admin_queue.py": {"token", "SERVICE_JWT"},
    "tests/fg2_local_auth_adapter/sitecustomize.py": {"service_jwt"},
    "tests/fg1_discovery_pg17/sitecustomize.py": {"fixture_token"},
    "tests/test_fg2_bounded_orchestration.py": {"sb_secret_outer", "sb_secret_inner"},
    "tests/test_fg2_real_external_policy.py": {"token", "wrong"},
}

APPROVED_TEST_BEARER_TRANSPORTS = {
    "tests/test_h2_v1_job_log_fetcher.py": {
        "identity": "github-app-token-never-returned",
        "expected_occurrences": 1,
        "required_markers": (
            'API_ORIGIN, fetch_h2_v1_job_log_markers',
            'f"https://api.github.com/repos/romelhc95/studiamatch/actions/jobs/{job_id}/logs"',
            'self.assertEqual(request.get_header("Authorization"), "Bearer github-app-token-never-returned")',
            'for request, _timeout in (opener.requests[1], opener.requests[3], opener.requests[5]):',
            'self.assertIsNone(request.get_header("Authorization"))',
            'request.full_url.startswith("https://signed.example.test/")',
            'request.full_url.startswith("https://api.github.com/repos/")',
        ),
    },
    "tests/h3req1_pipeline_postgrest_pg17_integration.py": {
        "identity": "token",
        "expected_occurrences": 1,
        "required_markers": (
            'token = service_token()',
            'supabase_key="sb_publishable_fixture"',
            '"Authorization": f"Bearer {token}"',
            'proxy_url = f"http://127.0.0.1:{proxy.server_address[1]}"',
            'f"http://postgrest:3000{route}"',
            'ThreadingHTTPServer(("127.0.0.1", 0), PrefixProxyHandler)',
        ),
    },
    "tests/fg2_full_pipeline_pg17/sitecustomize.py": {
        "identity": "SERVICE_JWT",
        "expected_occurrences": 1,
        "required_markers": (
            'secret = os.environ["FG2_FIXTURE_JWT_SECRET"].encode("utf-8")',
            'SERVICE_JWT = _jwt()',
            '"Authorization": f"Bearer {SERVICE_JWT}"',
            '"apikey": os.environ["FG2_FIXTURE_SECRET_API_KEY"]',
            'parsed.netloc == "postgrest:3000"',
        ),
    },
    "tests/fg2_full_pipeline_pg17/verify_fg2_291_admin.py": {
        "identities": {"SERVICE_JWT", "ADMIN_JWT"},
        "expected_occurrences": 2,
        "required_markers": (
            'JWT_SECRET = os.environ["FG2_FIXTURE_JWT_SECRET"].encode("utf-8")',
            'SERVICE_JWT = _jwt("service_role")',
            'ADMIN_JWT = _jwt("authenticated", ADMIN_SUBJECT)',
            '"Authorization": f"Bearer {SERVICE_JWT}"',
            '"Authorization": f"Bearer {ADMIN_JWT}"',
            'if not is_local_postgrest_target(SUPABASE_URL):',
            'parsed.hostname == "postgrest"',
            'port == 3000',
        ),
    },
    "tests/fg2_full_pipeline_pg17/verify_scheduled_alias_admin.py": {
        "identity": "SERVICE_JWT",
        "expected_occurrences": 1,
        "required_markers": (
            "from sitecustomize import SERVICE_JWT, _jwt",
            "from verify_admin_queue import ADMIN_ID, BASE_URL, call",
            "from verify_fg2_291_admin import SUPABASE_URL, is_local_postgrest_target",
            "if not is_local_postgrest_target(SUPABASE_URL):",
            '"Authorization": f"Bearer {SERVICE_JWT}"',
            'f"{BASE_URL}/rest/v1/course_editorial_state"',
            'os.environ["FG2_FIXTURE_SECRET_API_KEY"]',
        ),
    },
    "tests/fg2_full_pipeline_pg17/verify_config_only_natural_schedule_admin.py": {
        "identity": "SERVICE_JWT",
        "expected_occurrences": 1,
        "required_markers": (
            "from verify_fg2_291_admin import SUPABASE_URL, is_local_postgrest_target",
            "if not is_local_postgrest_target(SUPABASE_URL):",
            '"Authorization": f"Bearer {SERVICE_JWT}"',
            '"apikey": __import__("os").environ["FG2_FIXTURE_SECRET_API_KEY"]',
        ),
    },
    "tests/fg2_full_pipeline_pg17/verify_scheduled_alias_second_window_admin.py": {
        "identity": "SERVICE_JWT",
        "expected_occurrences": 1,
        "required_markers": (
            "from verify_fg2_291_admin import BASE_URL, SUPABASE_URL, is_local_postgrest_target",
            "if not is_local_postgrest_target(SUPABASE_URL):",
            '"Authorization": f"Bearer {SERVICE_JWT}"',
            '"apikey": os.environ["FG2_FIXTURE_SECRET_API_KEY"]',
        ),
    },
    "tests/fg2_full_pipeline_pg17/verify_admin_queue.py": {
        "identities": {"token", "SERVICE_JWT"},
        "expected_occurrences": 5,
        "required_markers": (
            'BASE_URL = os.environ["SUPABASE_URL"].rstrip("/")',
            'user_token = _jwt(role="authenticated", sub=ADMIN_ID)',
            '"Authorization": f"Bearer {token}"',
            '"Authorization": f"Bearer {SERVICE_JWT}"',
            '"apikey": os.environ["FG2_FIXTURE_PUBLISHABLE_API_KEY"]',
            '"apikey": os.environ["FG2_FIXTURE_SECRET_API_KEY"]',
            '"select": "id,duration,seniority_level,mode"',
            '"select": "id,course_type"',
        ),
    },
    "tests/fg2_full_pipeline_pg17/sitemap_windows_fixture.py": {
        "identity": "SERVICE_JWT",
        "expected_occurrences": 1,
        "required_markers": (
            "from sitecustomize import SERVICE_JWT",
            "from verify_admin_queue import BASE_URL",
            'parsed.scheme != "http"',
            'parsed.hostname != "postgrest"',
            "port != 3000",
            "parsed.username is not None",
            "parsed.password is not None",
            'parsed.path not in ("", "/")',
            "parsed.query",
            "parsed.fragment",
            'f"{BASE_URL}/rest/v1/{table}"',
            '"apikey": os.environ["FG2_FIXTURE_SECRET_API_KEY"]',
            '"Authorization": f"Bearer {SERVICE_JWT}"',
            "timeout=10",
        ),
    },
    "tests/fg1_discovery_pg17/sitecustomize.py": {
        "identity": "fixture_token",
        "expected_occurrences": 1,
        "required_markers": (
            'secret = os.environ["FG1_FIXTURE_JWT_SECRET"].encode("utf-8")',
            'fixture_token = _jwt(role)',
            '"Authorization": f"Bearer {fixture_token}"',
            '"apikey": os.environ["NEXT_SUPABASE_SECRET_KEY"]',
            'parsed.netloc == "postgrest:3000"',
        ),
    },
    "tests/fg2_local_auth_adapter/sitecustomize.py": {
        "identity": "service_jwt",
        "expected_occurrences": 1,
        "required_markers": (
            'service_jwt = _jwt("service_role")',
            '"Authorization": f"Bearer {service_jwt}"',
            '_db_client.DatabaseClient._get_headers = _headers',
            '_db_parts.hostname != "postgrest"',
            '_db_parts.port != 3000',
            '"apikey": os.environ["FG2_FIXTURE_SECRET_API_KEY"]',
        ),
    },
    "tests/test_fg2_bounded_orchestration.py": {
        "identities": {"sb_secret_outer", "sb_secret_inner"},
        "expected_occurrences": 2,
        "required_markers": (
            'HarvesterRunError(',
            'Authorization: Bearer sb_secret_outer',
            'Authorization: Bearer sb_secret_inner',
            '"Authorization"',
            '"sanitized-failure.trace"',
        ),
    },
    "tests/test_fg2_real_external_policy.py": {
        "identities": {"token", "wrong"},
        "expected_occurrences": 3,
        "required_markers": (
            'from fg2_real_external_policy import (',
            '    CF_HOST,',
            'CF_URL = f"https://{CF_HOST}/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/{CF_MODEL}"',
            '"headers": {"Authorization": f"Bearer {token}"}',
            "token = os.environ['CF_API_TOKEN']",
            "'headers': {{'Authorization': 'Bearer ' + token}}",
            '"Authorization": "Bearer wrong"',
            '"cloudflare_auth_binding_mismatch"',
            "assert ticket.provider == 'Cloudflare'",
        ),
    },
}

APPROVED_BFF_USER_JWT_RPC_TRANSPORTS = {
    "web/functions/_lib/admin-bff.ts": {
        "provider": "supabase-data-api-user-jwt-bff",
        "approval_marker": "BFF_USER_SESSION_JWT_RPC_ALLOWLIST_EXCEPTION",
        "required_markers": (
        "createServerClient",
        "createApiKeyOnlyFetch",
        "cookieOptions:",
            "httpOnly: true",
            "ADMIN_RPC_ALLOWLIST.has(functionName)",
            "client.rpc(functionName, params",
            "projectOrigin: supabaseUrl.origin",
            "rpcAllowlist: ADMIN_RPC_ALLOWLIST",
        ),
    },
}

# Closed inventory of the human-approved 2026-10-02 session exception. Auth and
# Edge are separate providers/destinations, not a wildcard extension of Data API.
APPROVED_SESSION_BEARER_INVENTORY = {
    "web/functions/_lib/admin-bff.ts": {
        "identity_source": "HttpOnly __Host-studiamatch-admin-auth cookie via createServerClient",
        "project_source": "SUPABASE_URL or NEXT_PUBLIC_SUPABASE_URL (validated origin)",
        "api_key_source": "NEXT_SUPABASE_PUBLISHABLE_KEY in apikey only",
        "transport": "web/src/lib/supabase-transport.ts",
        "destinations": {
            "supabase-data-api": {"/rest/v1/rpc/admin_signed_rpc (target in signed allowlist payload)": {"POST"}},
            "supabase-auth": {
                "/auth/v1/user": {"GET", "PUT"},
                "/auth/v1/factors": {"POST"},
                "/auth/v1/factors/<uuid>/challenge": {"POST"},
                "/auth/v1/factors/<uuid>/verify": {"POST"},
                "/auth/v1/factors/<uuid>": {"DELETE"},
            },
            "supabase-edge": {"/functions/v1/admin-invite": {"POST"}},
        },
    },
    "supabase/functions/admin-invite/index.ts": {
        "identity_source": "request Authorization session JWT validated by admin.auth.getUser(accessToken)",
        "project_source": "SUPABASE_URL (validated origin)",
        "api_key_source": "NEXT_SUPABASE_SECRET_KEY in apikey only, never user identity",
        "transport": "supabase/functions/admin-invite/index.ts",
        "destinations": {"supabase-auth": {"/auth/v1/user": {"GET"}}},
    },
}

# Direct Supabase consumers are classified by their actual role. The UTEC lot
# builder is a read-only operator preflight; the other test entries model the
# isolated fixture clients.
DIRECT_SUPABASE_CONSUMERS = {
    "tests/test_admin_invite_edge_contract.py": "supabase-pattern-test-only",
    "tests/test_fg1_discovery_integrity.py": "supabase-data-api-test",
    "tests/fg1_discovery_pg17/sitecustomize.py": "supabase-data-api-test",
    "tests/fg2_full_pipeline_pg17/sitecustomize.py": "supabase-data-api-test",
    "tests/fg2_full_pipeline_pg17/sitemap_windows_fixture.py": "supabase-data-api-test",
    "tests/fg2_full_pipeline_pg17/verify_admin_queue.py": "supabase-data-api-test",
    "tests/fg2_full_pipeline_pg17/prepare_approved_lot.py": "supabase-data-api-test",
    "tests/fg2_full_pipeline_pg17/prepare_post272_recovery.py": "supabase-data-api-test",
    "tests/fg2_full_pipeline_pg17/prepare_utec_identity_lot.py": "supabase-data-api-read-only-preflight",
    "tests/fg2_full_pipeline_pg17/capture_current_rotation_state.py": "supabase-data-api-read-only-preflight",
    "tests/fg2_full_pipeline_pg17/real_schedule_readiness.py": "supabase-config-audit-only",
    "tests/fg2_full_pipeline_pg17/verify_current_snapshot_staging_identity.py": "supabase-data-api-test",
    "tests/fg2_full_pipeline_pg17/verify_current_snapshot_staging_postflight.py": "supabase-data-api-test",
    "tests/fg2_full_pipeline_pg17/verify_fg2_291_admin.py": "supabase-data-api-test",
    "tests/fg2_full_pipeline_pg17/build_scheduled_alias_decision.py": "supabase-data-api-test",
    "tests/fg2_full_pipeline_pg17/verify_scheduled_alias_admin.py": "supabase-data-api-test",
    "tests/fg2_full_pipeline_pg17/verify_config_only_natural_schedule_admin.py": "supabase-data-api-test",
    "tests/fg2_full_pipeline_pg17/verify_scheduled_alias_transition_state.py": "supabase-data-api-test",
    "tests/fg2_full_pipeline_pg17/capture_sitemap_window_state.py": "supabase-data-api-test",
    "tests/fg2_full_pipeline_pg17/verify_scheduled_alias_second_window_admin.py": "supabase-data-api-test",
    "tests/test_fg2_291_admin_verifier.py": "supabase-data-api-test",
    "tests/fg2_local_auth_adapter/sitecustomize.py": "supabase-data-api-test",
    "tests/test_fg2_bounded_orchestration.py": "supabase-data-api-test",
    "tests/test_fg2_real_external_policy.py": "supabase-data-api-test",
    "tests/test_fg2_bounded_workflow.py": "supabase-data-api-test",
    "tests/test_fase10_production_canary.py": "supabase-data-api-test",
    "tests/test_harvester.py": "supabase-data-api-test",
    "tests/test_integrity_ping_retirement_contract.py": "supabase-data-api-test",
    "scripts/core/cleansing_worker.py": "supabase-data-api",
    "scripts/core/certification_canary_manifest.py": "supabase-data-api",
    "scripts/core/certification_canary_state.py": "supabase-data-api",
    "scripts/core/discovery_institutions.py": "supabase-data-api",
    "scripts/core/enrichment_worker.py": "supabase-data-api",
    "scripts/core/fg2_bounded_run.py": "supabase-data-api",
    "scripts/core/integrity_ping.py": "supabase-data-api",
    "scripts/core/master_orchestrator.py": "supabase-data-api",
    "scripts/core/profile_onboarding.py": "supabase-data-api",
    "scripts/core/production_canary_manifest.py": "supabase-data-api",
    "scripts/core/production_canary_source_preflight.py": "supabase-data-api",
    "scripts/core/production_canary_state.py": "supabase-data-api",
    "scripts/core/sync_vector_worker.py": "supabase-data-api",
    "scripts/core/universal_harvester.py": "supabase-data-api",
    "scripts/shared/supabase_credentials.py": "supabase-data-api",
    "scripts/shared/db_client.py": "supabase-data-api",
    "scripts/shared/test_db_compatibility.py": "supabase-data-api",
    "scripts/shared/utils.py": "supabase-data-api",
    "scripts/maintenance/apply_noise_exclusions.py": "supabase-data-api",
    "scripts/maintenance/audit_url_slugs.py": "supabase-data-api",
    "scripts/maintenance/batch_enrich_courses.py": "supabase-data-api",
    "scripts/maintenance/category_audit_report.py": "supabase-data-api",
    "scripts/maintenance/category_coverage_audit.py": "supabase-data-api",
    "scripts/maintenance/check_db_parity.py": "supabase-data-api",
    "scripts/maintenance/check_pro_data.py": "supabase-data-api",
    "scripts/maintenance/db_migrate.py": "supabase-data-api",
    "scripts/maintenance/dedup_integrity_audit.py": "supabase-data-api",
    "scripts/maintenance/diag_pro.py": "supabase-data-api",
    "scripts/maintenance/diag_schema_diff.py": "supabase-data-and-management-api",
    "scripts/maintenance/diagnose_pro_db.py": "supabase-data-api",
    "scripts/maintenance/fase62_update_profiles.py": "supabase-data-api",
    "scripts/maintenance/fase62b_create_pucp_and_sync_pro.py": "supabase-data-api",
    "scripts/maintenance/fase74_seed_pro.py": "supabase-data-api",
    "scripts/maintenance/fix_taxonomy_roi.py": "supabase-data-api",
    "scripts/maintenance/force_harvest_up.py": "supabase-data-api",
    "scripts/maintenance/generate_sitemap.py": "supabase-data-api",
    "scripts/maintenance/h2_backfill_editorial_state.py": "supabase-data-api-h2-jit-backfill",
    "scripts/maintenance/h2_pro_preflight_report.py": "supabase-data-api",
    "scripts/maintenance/lightweight_ping.py": "supabase-data-api",
    "scripts/maintenance/merge_exclusions_to_profiles.py": "supabase-data-api",
    "scripts/maintenance/metadata_quality_report.py": "supabase-data-api",
    "scripts/maintenance/migrate_data_to_pro.py": "supabase-data-and-management-api",
    "scripts/maintenance/migrate_rpcs_to_pro.py": "supabase-management-api",
    "scripts/maintenance/noise_discovery_engine.py": "supabase-data-api",
    "scripts/maintenance/preventive_cleanup.py": "supabase-data-api",
    "scripts/maintenance/pucp_sync_to_pro.py": "supabase-data-api",
    "scripts/maintenance/quality_assurance_audit.py": "supabase-data-api",
    "scripts/maintenance/review_autogen_profiles.py": "supabase-data-api",
    "scripts/maintenance/seed_institutions.py": "supabase-data-api",
    "scripts/maintenance/seed_pro_profiles.py": "supabase-data-api",
    "scripts/maintenance/seed_site_profiles.py": "supabase-data-api",
    "scripts/maintenance/sync_pro_to_free.py": "supabase-data-api",
    "scripts/maintenance/taxonomy_roi_audit.py": "supabase-data-api",
    "scripts/maintenance/test_inst_insert.py": "supabase-data-api",
    "scripts/maintenance/validate_dmc_pro_coverage.py": "supabase-data-api",
    "scripts/maintenance/validate_profile_extraction_config.py": "supabase-data-api",
    "scripts/maintenance/verify_pro_schema.py": "supabase-management-api",
    "scripts/security/h2_web_mock_smoke.sh": "supabase-pattern-test-only",
    "scripts/deprecated/add_exclusion.py": "supabase-data-api",
    "scripts/deprecated/fase32b_migrate_free_to_pro.py": "supabase-data-and-management-api",
    "scripts/deprecated/seed_crawler_exclusions.py": "supabase-data-api",
    "tests/test_h2_development_legacy_compat.py": "supabase-pattern-test-only",
    "tests/test_h2_pro_migration_controls.py": "supabase-pattern-test-only",
    "tests/test_h2_pro_preflight_report.py": "supabase-pattern-test-only",
    "tests/test_h2_writer_scan.py": "supabase-pattern-test-only",
    "scripts/deprecated/harvesters/continental_harvester.py": "supabase-data-api",
    "scripts/deprecated/harvesters/idat_harvester.py": "supabase-data-api",
    "scripts/deprecated/harvesters/nacional_harvester.py": "supabase-data-api",
    "scripts/deprecated/harvesters/new-horizons-peru_harvester.py": "supabase-data-api",
    "scripts/deprecated/harvesters/pucp_harvester.py": "supabase-data-api",
    "scripts/deprecated/harvesters/senati_harvester.py": "supabase-data-api",
    "scripts/deprecated/harvesters/smartdata_harvester.py": "supabase-data-api",
    "scripts/deprecated/harvesters/ulima_harvester.py": "supabase-data-api",
    "scripts/deprecated/harvesters/upc_harvester.py": "supabase-data-api",
    "scripts/deprecated/harvesters/usil_harvester.py": "supabase-data-api",
    "scripts/deprecated/harvesters/utp_harvester.py": "supabase-data-api",
    "web/src/lib/supabase.ts": "supabase-data-api",
    "web/functions/_lib/admin-bff.ts": "supabase-data-api-user-jwt-bff",
    "web/src/app/HomeContent.tsx": "supabase-data-api",
    "web/src/app/page.tsx": "supabase-data-api",
    "web/src/app/compare/CompareContent.tsx": "supabase-data-api",
    "web/src/app/courses/[institution]/[slug]/CourseDetailClient.tsx": "supabase-data-api",
    "web/src/app/courses/[institution]/[slug]/page.tsx": "supabase-data-api",
    "supabase/functions/admin-invite/index.ts": "supabase-edge-function",
    "tests/test_h3_invitation_callback_contract.py": "supabase-pattern-test-only",
    "tests/test_h3req1_local_pipeline_walk.py": "supabase-pattern-test-only",
    "tests/h3req1_pipeline_postgrest_pg17_integration.py": "supabase-data-api-test",
    "supabase/functions/send-lead-emails/index.ts": "supabase-edge-function",
    ".github/workflows/production_canary.yml": "supabase-ci",
    ".github/workflows/production_pipeline.yml": "supabase-ci",
    ".github/workflows/fg1_inventory.yml": "supabase-ci",
    ".github/workflows/fg3_integrity.yml": "supabase-ci",
    ".github/workflows/db-sync-to-pro.yml": "supabase-ci",
    ".github/workflows/fg2-fill-only-recovery.yml": "supabase-ci",
    "db/migrations/apply_cleansing_fix_pro.py": "supabase-management-api",
    "scripts/core/fg2_fill_only_recovery.py": "supabase-data-api",
}

SUPABASE_CONSUMER_MARKERS = (
    "NEXT_SUPABASE_PUBLISHABLE_KEY",
    "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY",
    "NEXT_SUPABASE_SECRET_KEY",
    "get_publishable_key",
    "get_secret_key",
    "validate_api_key",
    "build_supabase_headers",
    "get_db_client",
    "DatabaseClient",
    "shared.db_client",
    "/rest/v1",
    '"apikey"',
    "'apikey'",
    "api.supabase.com",
)


def _bearer_source_findings(relative: str, source: str) -> tuple[list[str], bool]:
    """Check one source against its exact provider or fixture-auth contract."""
    findings = []
    matches = list(BEARER_IDENTITY_PATTERN.finditer(source))
    bearer_count = len(re.findall(r"\bBearer\b", source, flags=re.IGNORECASE))
    if bearer_count != len(matches):
        return [f"{relative}: unparsed Bearer construction"], bool(matches or bearer_count)
    if not matches:
        return findings, False

    approval = APPROVED_BEARERS.get(relative)
    identities = {next(group for group in match.groupdict().values() if group) for match in matches}
    if approval is None:
        approved_test_literals = APPROVED_BEARER_TEST_LITERALS.get(relative, set())
        contexts = [
            source[max(0, match.start() - 240):match.end() + 240]
            for match in matches
        ]
        transport = APPROVED_TEST_BEARER_TRANSPORTS.get(relative)
        if (
            identities <= approved_test_literals
            and all("Authorization" in context for context in contexts)
            and transport is not None
        ):
            if len(matches) != transport["expected_occurrences"]:
                findings.append(f"{relative}: test bearer use count changed")
            expected_identities = transport.get("identities") or {transport["identity"]}
            if identities != set(expected_identities):
                findings.append(f"{relative}: test bearer identity changed")
            findings.extend(
                f"{relative}: test bearer transport marker missing"
                for marker in transport["required_markers"]
                if marker not in source
            )
            return findings, True
        findings.append(f"{relative}: path is not approved for Bearer auth")
        return findings, True

    providers = approval.get("providers") or {
        identity: approval for identity in approval["identities"]
    }
    if set(providers) != set(approval["identities"]):
        findings.append(f"{relative}: provider inventory does not match approved identities")
    for match in matches:
        identity = next(group for group in match.groupdict().values() if group)
        provider_contract = providers.get(identity)
        if provider_contract is None:
            findings.append(f"{relative}: unapproved Bearer identity {identity}")
            continue
        if (
            not provider_contract.get("provider")
            or provider_contract.get("provider_marker") not in source
        ):
            findings.append(f"{relative}: approved provider marker is absent for {identity}")
        findings.extend(
            f"{relative}: approved provider transport marker missing for {identity}"
            for marker in provider_contract.get("required_markers", ())
            if marker not in source
        )
        if (
            not provider_contract.get("provider_env")
            or provider_contract["provider_env"] not in source
            or not provider_contract.get("derivation_marker")
            or provider_contract["derivation_marker"] not in source
        ):
            findings.append(f"{relative}: approved identity has no provider derivation for {identity}")
        context = source[max(0, match.start() - 240):match.end() + 240]
        if "Authorization" not in context:
            findings.append(f"{relative}: Bearer is not bound to Authorization")
    return findings, True

# This file declares credential-name patterns for scanning; it does not call
# Supabase and must not be classified as a runtime/API consumer.
CREDENTIAL_PATTERN_CATALOG_FILES = {"scripts/security/scan_credentials.sh"}

PRO_EXPLICIT_DATA_API_SCRIPTS = {
    "scripts/maintenance/check_pro_data.py",
    "scripts/maintenance/diag_pro.py",
    "scripts/maintenance/diagnose_pro_db.py",
    "scripts/maintenance/fase74_seed_pro.py",
    "scripts/maintenance/validate_dmc_pro_coverage.py",
}

CROSS_ENVIRONMENT_DATA_API_SCRIPTS = {
    "scripts/deprecated/add_exclusion.py",
    "scripts/deprecated/fase32b_migrate_free_to_pro.py",
    "scripts/maintenance/check_db_parity.py",
    "scripts/maintenance/diag_schema_diff.py",
    "scripts/maintenance/fase62b_create_pucp_and_sync_pro.py",
    "scripts/maintenance/migrate_data_to_pro.py",
    "scripts/maintenance/pucp_sync_to_pro.py",
    "scripts/maintenance/seed_pro_profiles.py",
    "scripts/maintenance/sync_pro_to_free.py",
    "scripts/maintenance/test_inst_insert.py",
}


def test_modern_api_key_prefixes_are_required():
    assert validate_api_key(
        "sb_publishable_x", kind="publishable", variable_name="publishable"
    ) == "sb_publishable_x"
    assert validate_api_key(
        "sb_secret_x", kind="secret", variable_name="secret"
    ) == "sb_secret_x"

    with pytest.raises(SupabaseCredentialError, match="sb_publishable_"):
        validate_api_key("legacy-value", kind="publishable", variable_name="publishable")
    with pytest.raises(SupabaseCredentialError, match="sb_secret_"):
        validate_api_key("legacy-value", kind="secret", variable_name="secret")
    with pytest.raises(SupabaseCredentialError, match="sb_publishable_"):
        validate_api_key(
            "sb_publishable_", kind="publishable", variable_name="publishable"
        )


def test_legacy_environment_variables_are_not_consumed():
    legacy_publishable_name = "_".join(
        ("NEXT", "PUBLIC", "SUPABASE", "ANON", "KEY")
    )
    legacy_secret_name = "_".join(("SUPABASE", "SERVICE", "ROLE", "KEY"))
    legacy_env = {
        legacy_publishable_name: "legacy-anon",
        legacy_secret_name: "legacy-service-role",
    }

    with pytest.raises(SupabaseCredentialError, match="NEXT_SUPABASE_PUBLISHABLE_KEY"):
        get_publishable_key(legacy_env)
    with pytest.raises(SupabaseCredentialError, match="NEXT_SUPABASE_SECRET_KEY"):
        get_secret_key(legacy_env)


def test_explicit_environment_credentials_validate_prefix_url_and_identity_separation():
    free = get_environment_credentials(
        "FREE",
        {
            "FREE_SUPABASE_URL": "https://free-ref.supabase.co",
            "FREE_NEXT_SUPABASE_SECRET_KEY": "sb_secret_free",
        },
    )
    pro = get_environment_credentials(
        "PRO",
        {
            "PRO_SUPABASE_URL": "https://pro-ref.supabase.co",
            "PRO_NEXT_SUPABASE_SECRET_KEY": "sb_secret_pro",
        },
    )
    require_distinct_environments(free, pro)
    assert free.url == "https://free-ref.supabase.co"

    with pytest.raises(SupabaseCredentialError, match="sb_secret_"):
        get_environment_credentials(
            "PRO",
            {
                "PRO_SUPABASE_URL": "https://pro-ref.supabase.co",
                "PRO_NEXT_SUPABASE_SECRET_KEY": "legacy-key",
            },
        )
    with pytest.raises(SupabaseCredentialError, match="must differ"):
        require_distinct_environments(
            free,
            get_environment_credentials(
                "PRO",
                {
                    "PRO_SUPABASE_URL": "https://pro-ref.supabase.co",
                    "PRO_NEXT_SUPABASE_SECRET_KEY": "sb_secret_free",
                },
            ),
        )
    with pytest.raises(SupabaseCredentialError, match="SUPABASE_URL.*must differ"):
        require_distinct_environments(
            free,
            get_environment_credentials(
                "PRO",
                {
                    "PRO_SUPABASE_URL": "https://free-ref.supabase.co/",
                    "PRO_NEXT_SUPABASE_SECRET_KEY": "sb_secret_other",
                },
            ),
        )


@pytest.mark.parametrize(
    "url",
    [
        "http://project.supabase.co",
        "https://project.supabase.co/path",
        "https://project.supabase.co?query=value",
        "https://project.supabase.co.evil.example",
        "https://nested.project.supabase.co",
        "https://user@project.supabase.co",
        "https://project.supabase.co:443",
    ],
)
def test_explicit_environment_credentials_reject_noncanonical_urls(url):
    with pytest.raises(SupabaseCredentialError, match="<project-ref>"):
        get_environment_credentials(
            "FREE",
            {
                "FREE_SUPABASE_URL": url,
                "FREE_NEXT_SUPABASE_SECRET_KEY": "sb_secret_free",
            },
        )


@pytest.mark.parametrize(
    ("environ", "missing_name"),
    [
        ({}, "FREE_SUPABASE_URL"),
        (
            {"FREE_SUPABASE_URL": "https://free-ref.supabase.co"},
            "FREE_NEXT_SUPABASE_SECRET_KEY",
        ),
        (
            {"FREE_NEXT_SUPABASE_SECRET_KEY": "sb_secret_free"},
            "FREE_SUPABASE_URL",
        ),
    ],
)
def test_explicit_environment_credentials_reject_partial_pairs(
    environ,
    missing_name,
):
    with pytest.raises(SupabaseCredentialError, match=missing_name):
        get_environment_credentials("FREE", environ)


@pytest.mark.parametrize(
    ("kind", "api_key"),
    [("publishable", "sb_publishable_x"), ("secret", "sb_secret_x")],
)
def test_api_keys_are_sent_only_as_apikey(kind, api_key):
    headers = build_supabase_headers(api_key, kind=kind)

    assert headers["apikey"] == api_key
    assert "Authorization" not in headers


def test_data_api_helper_never_builds_bearer_authorization():
    headers = build_supabase_headers("sb_publishable_x", kind="publishable")

    assert "Authorization" not in headers


def test_database_client_separates_api_keys_from_bearer(monkeypatch):
    monkeypatch.setenv("NEXT_SUPABASE_PUBLISHABLE_KEY", "sb_publishable_x")
    monkeypatch.setenv("NEXT_SUPABASE_SECRET_KEY", "sb_secret_x")

    client = DatabaseClient("https://example.supabase.co")

    assert client._get_headers(use_service_role=False) == {
        "apikey": "sb_publishable_x",
        "Content-Type": "application/json",
    }
    assert client._get_headers(use_service_role=True) == {
        "apikey": "sb_secret_x",
        "Content-Type": "application/json",
    }


def test_database_client_rejects_malformed_configured_key(monkeypatch):
    monkeypatch.setenv("NEXT_SUPABASE_PUBLISHABLE_KEY", "legacy-value")
    monkeypatch.delenv("NEXT_SUPABASE_SECRET_KEY", raising=False)

    with pytest.raises(SupabaseCredentialError, match="sb_publishable_"):
        DatabaseClient("https://example.supabase.co")


def test_database_client_explicit_identity_does_not_inherit_process_keys(monkeypatch):
    monkeypatch.setenv("NEXT_SUPABASE_PUBLISHABLE_KEY", "sb_publishable_process")
    monkeypatch.setenv("NEXT_SUPABASE_SECRET_KEY", "sb_secret_process")

    client = DatabaseClient(
        "https://explicit.supabase.co",
        "sb_secret_explicit",
    )

    assert client._get_headers(use_service_role=True)["apikey"] == "sb_secret_explicit"
    with pytest.raises(SupabaseCredentialError, match="publishable key"):
        client._get_headers(use_service_role=False)


@pytest.mark.parametrize("final_status", [200, 206])
def test_select_all_service_accumulates_206_page_and_final_page(
    monkeypatch,
    final_status,
):
    first_page = Mock(status_code=206)
    first_page.json.return_value = [{"id": "one"}, {"id": "two"}]
    final_page = Mock(status_code=final_status)
    final_page.json.return_value = [{"id": "three"}]
    responses = iter([first_page, final_page])
    calls = []

    def fake_request(method, url, **kwargs):
        calls.append((method, url, kwargs["headers"].copy()))
        return next(responses)

    monkeypatch.setattr(db_client_module, "_request_with_retry", fake_request)
    client = DatabaseClient(
        "https://explicit.supabase.co",
        "sb_secret_explicit",
    )

    result = client.select_all_service("courses", batch_size=2)

    assert result == [{"id": "one"}, {"id": "two"}, {"id": "three"}]
    assert [call[0] for call in calls] == [db_client_module.requests.get] * 2
    assert "limit=2&offset=0" in calls[0][1]
    assert "limit=2&offset=2" in calls[1][1]
    assert calls[0][2]["Range"] == "0-1"
    assert calls[1][2]["Range"] == "2-3"


def test_select_all_service_raises_safe_error_on_unexpected_status(
    monkeypatch,
):
    first_page = Mock(status_code=206)
    first_page.json.return_value = [{"id": "one"}, {"id": "two"}]
    failed_page = Mock(status_code=500, text="sensitive-response-body")
    failed_page.json.side_effect = AssertionError("unexpected response must not be parsed")
    responses = iter([first_page, failed_page])
    urls = []

    def fake_request(_method, url, **_kwargs):
        urls.append(url)
        return next(responses)

    monkeypatch.setattr(db_client_module, "_request_with_retry", fake_request)
    client = DatabaseClient(
        "https://explicit.supabase.co",
        "sb_secret_explicit",
    )

    with pytest.raises(DatabaseAPIError) as exc_info:
        client.select_all_service("courses", batch_size=2)

    assert "courses" in str(exc_info.value)
    assert "500" in str(exc_info.value)
    assert "sensitive-response-body" not in str(exc_info.value)
    assert len(urls) == 2
    assert "limit=2&offset=0" in urls[0]
    assert "limit=2&offset=2" in urls[1]


def test_select_service_raise_preserves_safe_table_and_http_status(monkeypatch):
    failed_response = Mock(status_code=400, text="sensitive-response-body")
    failed_response.json.side_effect = AssertionError("unexpected response must not be parsed")
    request = Mock(return_value=failed_response)
    monkeypatch.setattr(db_client_module, "_request_with_retry", request)
    client = DatabaseClient(
        "https://explicit.supabase.co",
        "sb_secret_explicit",
    )

    with pytest.raises(DatabaseAPIError) as exc_info:
        client.select_service_raise(
            "courses",
            filters="url=match.private-course-alias",
            columns="id,url",
            limit=2,
            order="id.asc",
        )

    assert exc_info.value.table == "courses"
    assert exc_info.value.status_code == 400
    assert "courses" in str(exc_info.value)
    assert "400" in str(exc_info.value)
    assert "private-course-alias" not in str(exc_info.value)
    assert "sensitive-response-body" not in str(exc_info.value)


def test_request_retry_terminal_log_omits_url_and_exception_message(monkeypatch, capsys):
    secret_marker = "private-course-alias"
    request_url = f"https://explicit.supabase.co/rest/v1/courses?url=match.{secret_marker}"
    monkeypatch.setattr(db_client_module, "DNS_RETRY_MAX", 1)

    def failed_request(_url, **_kwargs):
        raise db_client_module.requests.exceptions.ConnectionError(
            f"connection failed for {request_url}"
        )

    with pytest.raises(db_client_module.requests.exceptions.ConnectionError):
        db_client_module._request_with_retry(failed_request, request_url)

    output = capsys.readouterr().out
    assert "DB_CLIENT_RETRY" in output
    assert "ConnectionError" in output
    assert request_url not in output
    assert secret_marker not in output


@pytest.mark.parametrize("status_code", [200, 206])
def test_select_all_service_returns_empty_list_for_valid_empty_table(
    monkeypatch,
    status_code,
):
    empty_page = Mock(status_code=status_code)
    empty_page.json.return_value = []
    request = Mock(return_value=empty_page)
    monkeypatch.setattr(db_client_module, "_request_with_retry", request)
    client = DatabaseClient(
        "https://explicit.supabase.co",
        "sb_secret_explicit",
    )

    result = client.select_all_service("courses", batch_size=2)

    assert result == []
    request.assert_called_once()


def test_migration_preflight_failure_makes_zero_pro_calls():
    db = Mock()
    failing_table = migration_module.MIGRATION_ORDER[-2]

    def read_free(table):
        if table == failing_table:
            raise DatabaseAPIError("safe Free read failure")
        return [{"source_table": table}]

    db.select_all_service.side_effect = read_free
    run_mgmt_sql_fn = Mock()
    upsert_pro_fn = Mock()

    with pytest.raises(DatabaseAPIError, match="safe Free read failure"):
        migration_module.execute_migration(
            db,
            run_mgmt_sql_fn=run_mgmt_sql_fn,
            upsert_pro_fn=upsert_pro_fn,
        )

    assert db.select_all_service.call_args_list == [
        ((table,), {}) for table in migration_module.MIGRATION_ORDER[:-1]
    ]
    run_mgmt_sql_fn.assert_not_called()
    upsert_pro_fn.assert_not_called()


def test_migration_uses_completed_snapshot_after_all_free_reads():
    events = []
    snapshots = {
        table: [{"source_table": table}]
        for table in migration_module.MIGRATION_ORDER
    }
    db = Mock()

    def read_free(table):
        events.append(("read", table))
        return snapshots[table]

    def run_mgmt_sql_fn(sql):
        events.append(("pro_sql", sql))
        return Mock(status_code=201)

    upsert_pro_fn = Mock(side_effect=lambda _table, rows: len(rows))
    db.select_all_service.side_effect = read_free

    total = migration_module.execute_migration(
        db,
        run_mgmt_sql_fn=run_mgmt_sql_fn,
        upsert_pro_fn=upsert_pro_fn,
    )

    assert total == len(migration_module.MIGRATION_ORDER)
    assert events[:len(migration_module.MIGRATION_ORDER)] == [
        ("read", table) for table in migration_module.MIGRATION_ORDER
    ]
    assert events[len(migration_module.MIGRATION_ORDER)][0] == "pro_sql"
    assert upsert_pro_fn.call_args_list == [
        ((table, snapshots[table]), {})
        for table in migration_module.MIGRATION_ORDER
    ]


def test_migration_aborts_on_failed_delete_before_any_upsert():
    db = Mock()
    db.select_all_service.return_value = []
    responses = iter([Mock(status_code=201), Mock(status_code=500)])
    run_mgmt_sql_fn = Mock(side_effect=lambda _sql: next(responses))
    upsert_pro_fn = Mock()

    with pytest.raises(RuntimeError, match="Pro DELETE failed.*500"):
        migration_module.execute_migration(
            db,
            run_mgmt_sql_fn=run_mgmt_sql_fn,
            upsert_pro_fn=upsert_pro_fn,
        )

    assert db.select_all_service.call_count == len(migration_module.MIGRATION_ORDER)
    assert run_mgmt_sql_fn.call_count == 2
    upsert_pro_fn.assert_not_called()


@pytest.mark.parametrize(
    ("pythonpath", "statement"),
    [
        (
            ROOT / "scripts",
            "import shared.db_client; import shared.utils; import shared.supabase_credentials",
        ),
        (
            ROOT,
            "import scripts.shared.db_client; import scripts.shared.utils; "
            "import scripts.shared.supabase_credentials",
        ),
    ],
)
def test_shared_modules_import_under_both_supported_package_names(pythonpath, statement):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(pythonpath)
    result = subprocess.run(
        [sys.executable, "-c", statement],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert result.returncode == 0, result.stderr


def test_all_maintenance_and_deprecated_consumers_bootstrap_before_shared_imports():
    findings = []
    for relative in DIRECT_SUPABASE_CONSUMERS:
        if not relative.startswith(("scripts/maintenance/", "scripts/deprecated/")):
            continue
        source = (ROOT / relative).read_text(encoding="utf-8-sig")
        shared_import_offsets = [
            offset
            for marker in ("from shared.", "from scripts.shared.")
            if (offset := source.find(marker)) >= 0
        ]
        if not shared_import_offsets:
            continue
        prefix = source[:min(shared_import_offsets)]
        if not any(marker in prefix for marker in ("sys.path.insert", "sys.path.append")):
            findings.append(f"{relative}: shared import precedes project path bootstrap")

    assert findings == []


@pytest.mark.parametrize(
    "script_args",
    [
        ["scripts/maintenance/category_audit_report.py"],
        ["scripts/deprecated/add_exclusion.py", "--help"],
        ["scripts/deprecated/harvesters/upc_harvester.py"],
    ],
)
def test_documented_script_execution_from_app_has_no_module_not_found(script_args):
    env = os.environ.copy()
    for name in (
        "NEXT_SUPABASE_PUBLISHABLE_KEY",
        "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY",
        "NEXT_SUPABASE_SECRET_KEY",
        "FREE_NEXT_SUPABASE_SECRET_KEY",
        "PRO_NEXT_SUPABASE_SECRET_KEY",
    ):
        env.pop(name, None)
    result = subprocess.run(
        [sys.executable, *script_args],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    combined = result.stdout + result.stderr
    assert "ModuleNotFoundError" not in combined, combined


def test_dual_environment_tool_requires_distinct_explicit_credentials():
    source = (ROOT / "scripts/deprecated/add_exclusion.py").read_text(encoding="utf-8")
    for variable_name in (
        "FREE_SUPABASE_URL",
        "FREE_NEXT_SUPABASE_SECRET_KEY",
        "PRO_SUPABASE_URL",
        "PRO_NEXT_SUPABASE_SECRET_KEY",
    ):
        assert variable_name in source
    assert "get_secret_key" not in source

    env = os.environ.copy()
    env.update(
        {
            "FREE_SUPABASE_URL": "https://same.supabase.co",
            "PRO_SUPABASE_URL": "https://same.supabase.co",
            "FREE_NEXT_SUPABASE_SECRET_KEY": "sb_secret_same",
            "PRO_NEXT_SUPABASE_SECRET_KEY": "sb_secret_same",
        }
    )
    result = subprocess.run(
        [
            sys.executable,
            "scripts/deprecated/add_exclusion.py",
            "--db",
            "both",
            "--dry-run",
            "--institution",
            "test",
            "--pattern",
            "/test/",
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert result.returncode != 0
    assert "distinct URLs and secret keys" in result.stderr


def test_manual_pro_and_cross_environment_scripts_use_explicit_identities():
    findings = []
    for relative in sorted(PRO_EXPLICIT_DATA_API_SCRIPTS):
        source = (ROOT / relative).read_text(encoding="utf-8-sig")
        has_pro_identity = "'PRO'" in source or '"PRO"' in source
        if "get_environment_credentials" not in source or not has_pro_identity:
            findings.append(f"{relative}: missing explicit PRO identity")
        if "get_secret_key" in source:
            findings.append(f"{relative}: canonical secret fallback remains")

    for relative in sorted(CROSS_ENVIRONMENT_DATA_API_SCRIPTS):
        source = (ROOT / relative).read_text(encoding="utf-8-sig")
        has_free = any(
            marker in source
            for marker in (
                "FREE_NEXT_SUPABASE_SECRET_KEY",
                "get_environment_credentials('FREE')",
                'get_environment_credentials("FREE")',
            )
        )
        has_pro = any(
            marker in source
            for marker in (
                "PRO_NEXT_SUPABASE_SECRET_KEY",
                "get_environment_credentials('PRO')",
                'get_environment_credentials("PRO")',
            )
        )
        rejects_reuse = (
            "require_distinct_environments" in source
            or "FREE_URL == PRO_URL" in source
        )
        if not (has_free and has_pro and rejects_reuse):
            findings.append(f"{relative}: incomplete explicit cross-environment contract")

    assert findings == []


def test_environment_example_uses_only_explicit_pro_data_api_identity():
    source = (ROOT / ".env.example").read_text(encoding="utf-8-sig")
    legacy_pro_url_name = "SUPABASE_PRO_" + "URL="

    assert "PRO_SUPABASE_URL=" in source
    assert "PRO_NEXT_SUPABASE_SECRET_KEY=" in source
    assert legacy_pro_url_name not in source


def _relative(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def test_executable_tree_rejects_legacy_supabase_key_names():
    findings = []
    for path in SOURCE_FILES:
        source = path.read_text(encoding="utf-8-sig")
        for forbidden in FORBIDDEN_LEGACY_KEY_NAMES:
            if forbidden in source:
                findings.append(f"{_relative(path)}: {forbidden}")

    assert findings == []


def test_every_bearer_is_approved_by_path_identity_provider_and_origin():
    findings = []
    observed_paths = set()

    assert all(
        provider["provider"] != "supabase-data-api"
        for approval in APPROVED_BEARERS.values()
        for provider in (
            approval["providers"].values()
            if "providers" in approval
            else [approval]
        )
    )

    for path in SOURCE_FILES:
        source = path.read_text(encoding="utf-8-sig")
        relative = _relative(path)
        path_findings, has_bearer = _bearer_source_findings(relative, source)
        findings.extend(path_findings)
        if has_bearer:
            observed_paths.add(relative)

    stale_approvals = set(APPROVED_BEARERS) - observed_paths
    findings.extend(
        f"{path}: stale Bearer approval" for path in sorted(stale_approvals)
    )
    assert findings == []


def test_bearer_contract_rejects_wrong_provider_host_and_unapproved_identity():
    relative = "tests/fg2_local_auth_adapter/fg2_real_external_policy.py"
    source = (ROOT / relative).read_text(encoding="utf-8-sig")
    baseline_findings, has_bearer = _bearer_source_findings(relative, source)
    assert has_bearer
    assert baseline_findings == []

    wrong_host = source.replace("api.cloudflare.com", "egress.invalid")
    host_findings, _ = _bearer_source_findings(relative, wrong_host)
    assert any("approved provider marker is absent for self.cloudflare_api_token" in item for item in host_findings)

    wrong_provider = source.replace("api.cloudflare.com", "api.openai.com")
    provider_findings, _ = _bearer_source_findings(relative, wrong_provider)
    assert any("approved provider marker is absent for self.cloudflare_api_token" in item for item in provider_findings)

    unauthorized = source + '\nheaders = {"Authorization": f"Bearer UNAPPROVED_TOKEN"}\n'
    identity_findings, _ = _bearer_source_findings(relative, unauthorized)
    assert any("unapproved Bearer identity UNAPPROVED_TOKEN" in item for item in identity_findings)


def test_sitemap_lineage_bearer_is_bound_to_local_postgrest_origin():
    relative = "tests/fg2_full_pipeline_pg17/sitemap_windows_fixture.py"
    source = (ROOT / relative).read_text(encoding="utf-8-sig")
    baseline_findings, has_bearer = _bearer_source_findings(relative, source)
    assert has_bearer
    assert baseline_findings == []

    wrong_host = source.replace('parsed.hostname != "postgrest"', 'parsed.hostname != "egress.invalid"')
    host_findings, _ = _bearer_source_findings(relative, wrong_host)
    assert any("test bearer transport marker missing" in item for item in host_findings)

    wrong_scheme = source.replace('parsed.scheme != "http"', 'parsed.scheme != "https"')
    scheme_findings, _ = _bearer_source_findings(relative, wrong_scheme)
    assert any("test bearer transport marker missing" in item for item in scheme_findings)

    wrong_port = source.replace("port != 3000", "port != 5432")
    port_findings, _ = _bearer_source_findings(relative, wrong_port)
    assert any("test bearer transport marker missing" in item for item in port_findings)

    fixture_path = ROOT / relative
    spec = importlib.util.spec_from_file_location("sitemap_windows_fixture_contract", fixture_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module._require_local_postgrest_origin("http://postgrest:3000") is None
    for origin in (
        "https://postgrest:3000",
        "http://egress.invalid:3000",
        "http://postgrest:5432",
        "http://user:pass@postgrest:3000",
        "http://postgrest:3000/rest/v1",
        "http://postgrest:3000?target=elsewhere",
        "http://postgrest:3000#fragment",
        "http://postgrest:invalid",
    ):
        with pytest.raises(SystemExit, match="unsafe_postgrest_origin"):
            module._require_local_postgrest_origin(origin)


def test_h2_job_log_bearer_is_pinned_to_github_api_and_exact_log_path():
    relative = "scripts/security/fetch_h2_v1_job_log_markers.py"
    source = (ROOT / relative).read_text(encoding="utf-8-sig")
    baseline_findings, has_bearer = _bearer_source_findings(relative, source)
    assert has_bearer
    assert baseline_findings == []

    wrong_host = source.replace('API_ORIGIN = "https://api.github.com"', 'API_ORIGIN = "https://egress.invalid"')
    host_findings, _ = _bearer_source_findings(relative, wrong_host)
    assert any("approved provider marker is absent" in item for item in host_findings)

    wrong_path = source.replace(
        '/repos/{repository}/actions/jobs/{job_id}/logs',
        '/repos/{repository}/contents/{job_id}',
    )
    path_findings, _ = _bearer_source_findings(relative, wrong_path)
    assert any("approved provider transport marker missing" in item for item in path_findings)

    wrong_token = source + '\nheaders = {"Authorization": f"Bearer WRONG_GITHUB_TOKEN"}\n'
    token_findings, _ = _bearer_source_findings(relative, wrong_token)
    assert any("unapproved Bearer identity WRONG_GITHUB_TOKEN" in item for item in token_findings)


def test_h2_job_log_test_fixture_rejects_unapproved_token_identity_and_transport_drift():
    relative = "tests/test_h2_v1_job_log_fetcher.py"
    source = (ROOT / relative).read_text(encoding="utf-8-sig")
    baseline_findings, has_bearer = _bearer_source_findings(relative, source)
    assert has_bearer
    assert baseline_findings == []

    wrong_host_expectation = source.replace(
        'request.full_url.startswith("https://api.github.com/repos/")',
        'request.full_url.startswith("https://egress.invalid/repos/")',
    )
    host_findings, _ = _bearer_source_findings(relative, wrong_host_expectation)
    assert any("test bearer transport marker missing" in item for item in host_findings)

    unauthorized = source + '\nheaders = {"Authorization": "Bearer UNLISTED_FIXTURE_TOKEN"}\n'
    identity_findings, _ = _bearer_source_findings(relative, unauthorized)
    assert any("path is not approved for Bearer auth" in item for item in identity_findings)


def test_bearer_test_transport_rejects_wrong_host_and_new_identity():
    relative = "tests/test_fg2_real_external_policy.py"
    source = (ROOT / relative).read_text(encoding="utf-8-sig")
    baseline_findings, _ = _bearer_source_findings(relative, source)
    assert baseline_findings == []

    wrong_host = source.replace('CF_URL = f"https://{CF_HOST}', 'CF_URL = f"https://egress.invalid')
    host_findings, _ = _bearer_source_findings(relative, wrong_host)
    assert any("test bearer transport marker missing" in item for item in host_findings)

    unauthorized = source + '\nheaders = {"Authorization": "Bearer UNLISTED_TEST_TOKEN"}\n'
    identity_findings, _ = _bearer_source_findings(relative, unauthorized)
    assert any("path is not approved for Bearer auth" in item for item in identity_findings)


def test_pipeline_postgrest_bearer_is_internal_and_synthetic():
    relative = "tests/h3req1_pipeline_postgrest_pg17_integration.py"
    source = (ROOT / relative).read_text(encoding="utf-8-sig")

    assert DIRECT_SUPABASE_CONSUMERS[relative] == "supabase-data-api-test"
    assert "JWT_SECRET = b\"h3req1-pg17-postgrest-local-fixture-secret\"" in source
    assert "token = service_token()" in source
    assert '"Authorization": f"Bearer {token}"' in source
    assert '"http://postgrest:3000/"' in source
    assert 'f"http://postgrest:3000{route}"' in source
    assert 'ThreadingHTTPServer(("127.0.0.1", 0), PrefixProxyHandler)' in source
    assert 'os.environ.get("PYTHON_DOTENV_DISABLED") == "1"' in source
    assert source.count('"Authorization": f"Bearer {token}"') == 1
    assert source.count('supabase_key="sb_publishable_fixture"') == 1
    assert source.count("requests.request(") == 1
    assert "NEXT_SUPABASE_SECRET_KEY" not in source

    tree = ast.parse(source)
    client_constructions = [
        call
        for call in ast.walk(tree)
        if isinstance(call, ast.Call)
        and isinstance(call.func, ast.Name)
        and call.func.id == "DatabaseClient"
    ]
    assert len(client_constructions) == 1
    constructor = client_constructions[0]
    constructor_keywords = {keyword.arg: keyword.value for keyword in constructor.keywords}
    assert isinstance(constructor_keywords.get("supabase_url"), ast.Name)
    assert constructor_keywords["supabase_url"].id == "proxy_url"
    assert isinstance(constructor_keywords.get("supabase_key"), ast.Constant)
    assert constructor_keywords["supabase_key"].value == "sb_publishable_fixture"

    header_calls = [
        call
        for call in ast.walk(tree)
        if isinstance(call, ast.Call)
        and isinstance(call.func, ast.Attribute)
        and call.func.attr == "_get_headers"
    ]
    assert len(header_calls) == 1
    header_call = header_calls[0]
    assert isinstance(header_call.func.value, ast.Name)
    assert header_call.func.value.id == "client"

    local_transport_calls = [
        call
        for call in ast.walk(tree)
        if isinstance(call, ast.Call)
        and isinstance(call.func, ast.Attribute)
        and isinstance(call.func.value, ast.Name)
        and call.func.value.id == "requests"
        and call.func.attr == "get"
        and any(keyword.arg == "headers" and keyword.value is header_call for keyword in call.keywords)
    ]
    assert len(local_transport_calls) == 1
    request_url = local_transport_calls[0].args[0]
    assert isinstance(request_url, ast.JoinedStr)
    assert isinstance(request_url.values[0], ast.FormattedValue)
    assert isinstance(request_url.values[0].value, ast.Name)
    assert request_url.values[0].value.id == "proxy_url"


def test_pipeline_disables_dotenv_before_worker_imports():
    relative = "tests/h3req1_pipeline_postgrest_pg17_integration.py"
    source = (ROOT / relative).read_text(encoding="utf-8-sig")

    dotenv_guard = 'os.environ["PYTHON_DOTENV_DISABLED"] = "1"'
    assert dotenv_guard in source
    assert source.index(dotenv_guard) < source.index("from scripts.core import enrichment_worker")
    assert source.index(dotenv_guard) < source.index("from scripts.shared import db_client")


def test_fg2_pg17_fixture_generates_api_keys_at_runtime_without_persisting_values():
    fixture = ROOT / "tests/fg2_full_pipeline_pg17"
    run_script = (fixture / "run.sh").read_text(encoding="utf-8-sig")
    sitecustomize = (fixture / "sitecustomize.py").read_text(encoding="utf-8-sig")
    admin_probe = (fixture / "verify_admin_queue.py").read_text(encoding="utf-8-sig")

    assert 'fixture_publishable_key="sb_publishable_$(od -An -N24 -tx1 /dev/urandom' in run_script
    assert 'fixture_secret_key="sb_secret_$(od -An -N24 -tx1 /dev/urandom' in run_script
    assert '--env FG2_FIXTURE_PUBLISHABLE_API_KEY="$fixture_publishable_key"' in run_script
    assert '--env FG2_FIXTURE_SECRET_API_KEY="$fixture_secret_key"' in run_script
    assert '"apikey": os.environ["FG2_FIXTURE_SECRET_API_KEY"]' in sitecustomize
    assert '"apikey": os.environ["FG2_FIXTURE_PUBLISHABLE_API_KEY"]' in admin_probe
    assert '"apikey": os.environ["FG2_FIXTURE_SECRET_API_KEY"]' in admin_probe
    assert "synthetic_fixture_identity" not in sitecustomize + admin_probe


def test_direct_supabase_consumer_inventory_is_complete():
    discovered = set()

    for path in SOURCE_FILES:
        relative = _relative(path)
        source = path.read_text(encoding="utf-8-sig")
        if relative in CREDENTIAL_PATTERN_CATALOG_FILES:
            assert not any(
                marker in source for marker in ("api.supabase.com", "/rest/v1", '"apikey"', "'apikey'")
            )
            continue
        if relative.startswith("supabase/functions/") or any(
            marker in source for marker in SUPABASE_CONSUMER_MARKERS
        ):
            discovered.add(relative)

    assert discovered == set(DIRECT_SUPABASE_CONSUMERS)
    assert set(DIRECT_SUPABASE_CONSUMERS.values()) <= {
        "supabase-data-api",
        "supabase-management-api",
        "supabase-data-and-management-api",
        "supabase-edge-function",
        "supabase-ci",
        "supabase-data-api-test",
        "supabase-data-api-h2-jit-backfill",
        "supabase-pattern-test-only",
        "supabase-data-api-user-jwt-bff",
        "supabase-data-api-read-only-preflight",
        "supabase-config-audit-only",
    }


def test_utec_identity_lot_builder_is_read_only_preflight():
    relative = "tests/fg2_full_pipeline_pg17/prepare_utec_identity_lot.py"
    source = (ROOT / relative).read_text(encoding="utf-8-sig")

    assert DIRECT_SUPABASE_CONSUMERS[relative] == "supabase-data-api-read-only-preflight"
    assert "get_db_client()" in source
    assert "client.select_service_raise" in source
    assert "client.select_pipeline_raise" in source
    assert "target.write_bytes(raw)" in source
    assert not re.search(r"\bclient\.(?:insert|update|upsert|delete|rpc)\s*\(", source)
    assert "requests." not in source
    assert "urllib.request" not in source


def test_fg2_readiness_is_a_static_supabase_configuration_audit():
    relative = "tests/fg2_full_pipeline_pg17/real_schedule_readiness.py"
    source = (ROOT / relative).read_text(encoding="utf-8-sig")

    assert DIRECT_SUPABASE_CONSUMERS[relative] == "supabase-config-audit-only"
    assert "get_db_client" not in source
    assert "DatabaseClient" not in source
    assert "requests." not in source
    assert "urllib.request" not in source
    assert "api.supabase.com" not in source
    assert '"SUPABASE_URL"' in source


def test_current_rotation_capture_is_read_only_preflight():
    relative = "tests/fg2_full_pipeline_pg17/capture_current_rotation_state.py"
    source = (ROOT / relative).read_text(encoding="utf-8-sig")

    assert DIRECT_SUPABASE_CONSUMERS[relative] == "supabase-data-api-read-only-preflight"
    assert "get_db_client()" in source
    assert not re.search(r"\b(?:insert|update|upsert|delete|rpc)\s*\(", source)
    assert "requests." not in source
    assert "urllib.request" not in source


def test_utec_identity_lot_builder_binds_manifest_to_current_run_sha(monkeypatch):
    path = ROOT / "tests/fg2_full_pipeline_pg17/prepare_utec_identity_lot.py"
    spec = importlib.util.spec_from_file_location("fg2_utec_identity_lot_builder", path)
    assert spec is not None and spec.loader is not None
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)

    for source_sha in (
        "188854c43d777f4ac605d9c5455b76b2f463d436",
        "a" * 40,
    ):
        monkeypatch.setenv("GITHUB_SHA", source_sha)
        assert builder.require_current_source_sha() == source_sha

    monkeypatch.setenv("GITHUB_SHA", "not-a-commit-sha")
    with pytest.raises(SystemExit, match="invalid_source_sha"):
        builder.require_current_source_sha()


def test_bff_user_session_transport_is_http_only_and_rpc_allowlisted():
    relative, approval = next(iter(APPROVED_BFF_USER_JWT_RPC_TRANSPORTS.items()))
    source = (ROOT / relative).read_text(encoding="utf-8")

    assert approval["provider"] == DIRECT_SUPABASE_CONSUMERS[relative]
    assert approval["approval_marker"] in source
    assert all(marker in source for marker in approval["required_markers"])
    assert "NEXT_SUPABASE_SECRET_KEY" not in source
    assert "service_role" not in source


def test_session_bearer_destinations_are_closed_and_inventoried():
    transport = (ROOT / "web/src/lib/supabase-transport.ts").read_text(encoding="utf-8")
    edge = (ROOT / "supabase/functions/admin-invite/index.ts").read_text(encoding="utf-8")
    for marker in (
        "url.origin !== policy.projectOrigin",
        "policy.rpcAllowlist.has(rpc[1])",
        "'/auth/v1/user'",
        "'/auth/v1/factors'",
        "'/functions/v1/admin-invite'",
        "redirect: 'manual'",
        "response.status >= 300 && response.status < 400",
        "response.type === 'opaqueredirect'",
        "x-studiamatch-admin-rpc-payload-signature",
        "p_signed_payload",
        "url.pathname = url.pathname.replace",
    ):
        assert marker in transport
    assert "path === '/auth/v1/factors') return method === 'POST'" in transport
    assert "path === '/auth/v1/factors') return method === 'GET'" not in transport
    assert 'url.origin !== new URL(SUPABASE_URL).origin' in edge
    assert 'method !== "GET" || url.pathname !== "/auth/v1/user"' in edge
    assert 'redirect: "manual"' in edge
    assert 'response.status >= 300 && response.status < 400' in edge
    assert 'response.type === "opaqueredirect"' in edge
    assert set(APPROVED_SESSION_BEARER_INVENTORY) == {
        "web/functions/_lib/admin-bff.ts", "supabase/functions/admin-invite/index.ts"
    }
    for path, entry in APPROVED_SESSION_BEARER_INVENTORY.items():
        assert (ROOT / path).is_file()
        assert (ROOT / entry["transport"]).is_file()
        assert entry["identity_source"] and entry["project_source"] and entry["api_key_source"]
        assert all(methods <= {"GET", "PUT", "POST", "DELETE"}
                   for destinations in entry["destinations"].values() for methods in destinations.values())
    assert APPROVED_SESSION_BEARER_INVENTORY["supabase/functions/admin-invite/index.ts"]["destinations"] == {
        "supabase-auth": {"/auth/v1/user": {"GET"}}
    }
    # The browser deliberately instantiates no server-session policy.
    browser = (ROOT / "web/src/lib/supabase.ts").read_text(encoding="utf-8")
    assert "createApiKeyOnlyFetch(SUPABASE_PUBLISHABLE_KEY, fetch)" in browser
    assert "rpcAllowlist:" not in browser


def test_admin_rpc_gateway_signs_only_server_side_allowlisted_rpc_calls():
    transport = (ROOT / "web/src/lib/supabase-transport.ts").read_text(encoding="utf-8")
    bff = (ROOT / "web/functions/_lib/admin-bff.ts").read_text(encoding="utf-8")
    browser = (ROOT / "web/src/lib/supabase.ts").read_text(encoding="utf-8")
    quota_worker = (ROOT / "workers/admin-quota/index.ts").read_text(encoding="utf-8")
    migration = (ROOT / "db/migrations/20261004_h3_admin_rpc_signed_gateway_expand.sql").read_text(encoding="utf-8")
    payload_migration = (ROOT / "db/migrations/20261004_h3_admin_rpc_signed_gateway_payload_bound_wrapper.sql").read_text(encoding="utf-8")
    gateway_harness = (ROOT / "tests/sql/h3_admin_rpc_signed_gateway_harness.sql").read_text(encoding="utf-8")
    local_runtime = (ROOT / "tests/h3_local_runtime_server.mjs").read_text(encoding="utf-8")

    for marker in (
        "x-studiamatch-admin-rpc-key-id",
        "x-studiamatch-admin-rpc-actor",
        "x-studiamatch-admin-rpc-issued-at",
        "x-studiamatch-admin-rpc-nonce",
        "x-studiamatch-admin-rpc-signature",
        "x-studiamatch-admin-rpc-payload-signature",
        "studiamatch-admin-rpc-v1",
        "studiamatch-admin-rpc-payload-v1",
        "crypto.subtle.sign('HMAC'",
        "policy.rpcAllowlist.has(rpc[1])",
        "admin_signed_rpc",
        "p_signed_payload: signedPayload",
    ):
        assert marker in transport
    assert "ADMIN_RPC_GATEWAY_HMAC_KEY" in bff
    assert "ADMIN_RPC_GATEWAY_KEY_ID" in bff
    assert "ADMIN_RPC_GATEWAY_HMAC_KEY" in local_runtime
    assert "ADMIN_RPC_GATEWAY_KEY_ID" in local_runtime
    assert "ADMIN_QUOTA_HMAC_KEY" not in transport
    assert "rpcGateway:" not in browser
    assert "'rpc-read': { limit: 120, milliseconds: 60000 }" in quota_worker
    assert "'rpc-write': { limit: 30, milliseconds: 60000 }" in quota_worker
    assert "public.h3_admin_rpc_signed_gateway_pre_request()" in migration
    assert "CREATE OR REPLACE FUNCTION public.admin_signed_rpc(" in payload_migration
    assert "payload_args IS DISTINCT FROM p_args" in payload_migration
    assert "private.h3_admin_rpc_gateway_signature_matches(payload_signature, expected_payload_signature)" in payload_migration
    assert "FROM public.admin_update_course(" in payload_migration
    assert "p_args -> 'p_manual_overrides'" in payload_migration
    assert "rpc_signed_wrapper_required" in payload_migration
    assert "REVOKE ALL ON FUNCTION public.admin_signed_rpc(TEXT, JSONB, TEXT) FROM PUBLIC, anon, service_role" in payload_migration
    assert "GRANT EXECUTE ON FUNCTION public.admin_signed_rpc(TEXT, JSONB, TEXT) TO authenticated" in payload_migration
    assert "CREATE OR REPLACE FUNCTION public.h3_admin_rpc_signed_gateway_pre_request()" in payload_migration
    assert "pg_catalog.regexp_match(request_path" in migration
    assert "pg_catalog.substring(request_path FROM" not in migration
    assert "pg_catalog.date_part('epoch', clock_timestamp())" in gateway_harness
    assert "pg_catalog.extract(epoch FROM" not in gateway_harness
    assert "pg_catalog.to_jsonb(:'gateway_issued_at'::TEXT)" not in gateway_harness
    assert "IF gateway_key_id IS NULL AND actor_text IS NULL AND issued_text IS NULL" in migration
    assert "AND nonce_text IS NULL AND signature IS NULL THEN" in migration
    assert "payload::JSONB->>'code' <> 'rpc_signature_required'" in gateway_harness
    assert "payload::JSONB->>'code' <> 'rpc_signature_invalid'" in gateway_harness
    assert "payload::JSONB->>'code' <> 'rpc_replay_rejected'" in gateway_harness
    assert "payload/argument mismatch was admitted" in gateway_harness
    pgrst_raises = re.findall(r"RAISE SQLSTATE 'PGRST'(.*?);", migration, flags=re.DOTALL)
    assert pgrst_raises, "the signed RPC gateway must preserve its PostgREST error contract"
    for raise_body in pgrst_raises:
        assert re.search(
            r"DETAIL\s*=\s*pg_catalog\.jsonb_build_object\(\s*'status'\s*,\s*\d+\s*,\s*'headers'\s*,",
            raise_body,
        ), f"PGRST errors must include status and headers in DETAIL: {raise_body}"
    assert migration.count(
        "'status',503,'headers',pg_catalog.jsonb_build_object('Retry-After','30')"
    ) == 2, "both gateway-unavailable errors must retain Retry-After"
    assert "admin_get_course_queue" in migration
    assert "admin_invitation_request_admit" in migration
    assert "REVOKE ALL ON TABLE private.h3_admin_rpc_gateway_keys" in migration
    assert "REVOKE ALL ON TABLE private.h3_admin_rpc_gateway_nonces" in migration
    assert "This file intentionally does NOT configure pgrst.db_pre_request" in migration
    assert "ALTER ROLE authenticator" not in migration
    assert "x-studiamatch-admin-rpc-signature" not in bff.replace(
        "../../src/lib/supabase-transport", ""
    )

    migration_dir = ROOT / "db/migrations"
    database_admin_rpcs = set()
    for sql_path in migration_dir.glob("*.sql"):
        database_admin_rpcs.update(
            name.lower()
            for name in re.findall(
                r"CREATE\s+(?:OR\s+REPLACE\s+)?FUNCTION\s+public\.(admin_[a-z0-9_]+)",
                sql_path.read_text(encoding="utf-8", errors="ignore"),
                flags=re.IGNORECASE,
            )
        )
    active_gateway_migration = payload_migration
    gateway_inventory = set(re.findall(
        r"'(admin_[a-z0-9_]+)'",
        active_gateway_migration.split("admin_rpc_names CONSTANT TEXT[] := ARRAY[", 1)[1].split("];", 1)[0],
    ))
    assert database_admin_rpcs <= gateway_inventory, (
        "every versioned public Admin RPC, including legacy names, must be protected; "
        f"missing={sorted(database_admin_rpcs - gateway_inventory)}"
    )

    signed_targets = set(re.findall(
        r"'(admin_[a-z0-9_]+)'",
        payload_migration.split("target_names CONSTANT TEXT[] := ARRAY[", 1)[1].split("];", 1)[0],
    ))
    assert signed_targets == set(re.findall(
        r"'((?:admin_current_user_role|admin_accept_current_invitation|admin_get_onboarding_status|admin_complete_password_setup|admin_get_course_audit|admin_get_course_editorial|admin_update_course|admin_set_course_availability|admin_publish_course|admin_unpublish_course|admin_archive_course|admin_update_quality_status|admin_get_course_queue_facets|admin_get_course_queue_filtered|admin_count_course_queue_filtered|admin_list_members_onboarding|admin_update_member))'",
        bff.split("const ADMIN_RPC_ALLOWLIST = new Set([", 1)[1].split("]);", 1)[0],
    )), "the signed dispatcher must cover exactly the BFF-exposed RPC targets"


def test_credential_scanners_block_real_supabase_publishable_keys():
    scanner = (ROOT / "scripts/security/scan_credentials.sh").read_text(encoding="utf-8")
    workflow = (ROOT / ".github/workflows/security-audit.yml").read_text(encoding="utf-8")

    assert "sb_publishable_[A-Za-z0-9_-]{20,}" in scanner
    assert "sb_secret_[A-Za-z0-9_-]{10,}" in scanner
    assert "sk-(proj-)?[A-Za-z0-9_-]{20,}" in scanner
    assert "opencode_[A-Za-z0-9_-]{20,}" in scanner
    assert "OPENCODE_API_KEY" in scanner
    assert "scripts/security/scan_credentials.sh --tree" in workflow
    assert "scripts/security/scan_credentials.sh --diff" in workflow


def test_atomic_fg3_rpc_uses_service_identity_and_one_http_attempt(monkeypatch):
    client = DatabaseClient("https://explicit.supabase.co", "sb_secret_explicit")
    response = Mock(status_code=200)
    response.json.return_value = [{"outcome": "stale"}]
    post = Mock(return_value=response)
    monkeypatch.setattr(db_client_module.requests, "post", post)

    result = client.rpc_once_raise(
        "fg3_apply_public_course_transition",
        {"p_course_id": "course-1", "p_action": "start_404_grace"},
    )

    assert result == [{"outcome": "stale"}]
    post.assert_called_once_with(
        "https://explicit.supabase.co/rest/v1/rpc/fg3_apply_public_course_transition",
        headers={
            "apikey": "sb_secret_explicit",
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        },
        json={"p_course_id": "course-1", "p_action": "start_404_grace"},
        timeout=30,
        allow_redirects=False,
    )


def test_atomic_fg3_rpc_does_not_retry_unknown_or_ambiguous_writes(monkeypatch):
    client = DatabaseClient("https://explicit.supabase.co", "sb_secret_explicit")
    post = Mock(side_effect=db_client_module.requests.Timeout("local synthetic timeout"))
    monkeypatch.setattr(db_client_module.requests, "post", post)

    with pytest.raises(DatabaseWriteOutcomeUnknown, match="no retry was made"):
        client.rpc_once_raise("fg3_apply_public_course_transition", {"p_course_id": "course-1"})
    post.assert_called_once()

    response = Mock(status_code=503)
    post = Mock(return_value=response)
    monkeypatch.setattr(db_client_module.requests, "post", post)
    with pytest.raises(DatabaseWriteOutcomeUnknown, match="HTTP 503; no retry was made"):
        client.rpc_once_raise("fg3_apply_public_course_transition", {"p_course_id": "course-1"})
    post.assert_called_once()

    response = Mock(status_code=302)
    post = Mock(return_value=response)
    monkeypatch.setattr(db_client_module.requests, "post", post)
    with pytest.raises(DatabaseWriteOutcomeUnknown, match="HTTP 302; no retry was made"):
        client.rpc_once_raise("fg3_apply_public_course_transition", {"p_course_id": "course-1"})
    post.assert_called_once()

    response = Mock(status_code=202)
    post = Mock(return_value=response)
    monkeypatch.setattr(db_client_module.requests, "post", post)
    with pytest.raises(DatabaseWriteOutcomeUnknown, match="HTTP 202; no retry was made"):
        client.rpc_once_raise("fg3_apply_public_course_transition", {"p_course_id": "course-1"})
    post.assert_called_once()
