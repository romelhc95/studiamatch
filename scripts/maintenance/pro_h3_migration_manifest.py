"""Pinned, closed H3 Pro migration selection used by the existing DB Sync flow.

StudIAMatch-Docs: .context/componentes/database_migrations.md#h3-pro-promotion-manifest
"""

from __future__ import annotations

import hashlib
from pathlib import Path


H3_PRO_MANIFEST_NAME = "h3-editorial-expand"

H3_PRO_MIGRATIONS = (
    "20260828_h3_admin_auth",
    "20260828_h3_admin_course_queue_view",
    "20260828_h3_admin_editorial_reader_rpc",
    "20260828_h3_admin_editorial_rpc",
    "20260828_h3_admin_queue_rpc",
    "20260829_h3_rbac_users",
    "20260830_h3_expanded_contract",
    "20260902_h3_pr_contract",
    "20260903_h3_rbac_contract_fix",
    "20260918_h3_invitation_flow_persistence",
    "20260919_h3_invitation_auth_token_delta",
    "20260920_h3_invitation_edge_runtime",
    "20260921_h3_invitation_onboarding_rpc",
    "20260924_h3_onboarding_rbac_hardening",
    "20260924_h3_onboarding_rbac_hardening_fix",
    "20260925_h3_admin_members_onboarding_reader",
    "20260925_h3_legacy_member_creation_guard",
    "20260927_h3_admin_queue_facets_filter",
    "20260927_h3_publication_visibility_contract",
    "20260928_h3_invitation_accept_email_regex_fix",
    "20261001_h3_course_editorial_audit_availability",
    "20261001_h3_invitation_reservation_compensation",
    "20261002_h3_admin_quota_expand",
    "20261002_h3_admin_quotas",
    "20261004_h3_admin_queue_first_null_guard",
    "20261004_h3_admin_rpc_signed_gateway_expand",
    "20261004_h3_admin_rpc_signed_gateway_payload_bound_wrapper",
    "20261010_h3_admin_members_service_select",
    "20261025_h3_admin_members_onboarding_forbidden_status",
    "20261028_h3_editorial_publication_snapshot",
    "20261028_h3_public_price_projection_empty_price_guard",
    "20261102_h3_legacy_public_withdrawal_guard",
    "20261105_h3_first_admin_auth_bootstrap",
)

H3_PRO_MIGRATION_SHA256 = {
    "20260828_h3_admin_auth": "9a962d01cb3969f6442cac44e3947e7591e93015c4383d245fb3d1f9a1beb314",
    "20260828_h3_admin_course_queue_view": "96f2ffffdbae1ea3f85ff32ade1a2987821c9e837dd771e1a188165cf377caf9",
    "20260828_h3_admin_editorial_reader_rpc": "2783ad358c035db03456b8934e2fa598a4af8272d3715404a8d3c00189e3b63b",
    "20260828_h3_admin_editorial_rpc": "ee8d5b1458da1291ec8b1e4f943728af82cd3cef42a5aee36d490ef8cbda9726",
    "20260828_h3_admin_queue_rpc": "e4fd2ff6733667520916d136eb5d657778c27e5f291e74613a02a595c4bbfb0c",
    "20260829_h3_rbac_users": "b1f96c366f506d52ce11fcf6ef64759ba543af63304da124af0dc10b21fd24c7",
    "20260830_h3_expanded_contract": "387c6247976e92dcbaeff3b53ffa59a9f3f989dd8a50ded1ff61df4721769e27",
    "20260902_h3_pr_contract": "6c22319a66c10e323a6fa4ed1fdbd612a609f8057c6e952a8601cb17c46a4e74",
    "20260903_h3_rbac_contract_fix": "4274e114882fae1deb3039036c612bdc682d59921833c297ed691e87c0440797",
    "20260918_h3_invitation_flow_persistence": "0837d448d8552feb62bb3ab63701123e2449a00ffdcc84dc776849e879030f77",
    "20260919_h3_invitation_auth_token_delta": "701f5c74ff923765fb39efa1605600cb58c93c8caa820b7d49a17fba73e8275d",
    "20260920_h3_invitation_edge_runtime": "46f7d24ac9c8af033ebd84b9ede44c27241382b9cba3fe179ec745b9a25f9188",
    "20260921_h3_invitation_onboarding_rpc": "138e2d3690ec880c51f3834e42fa33ebce0080c6ad9e08b5fe34b8df76de84f2",
    "20260924_h3_onboarding_rbac_hardening": "e466bf1f7968d71ce715724779cc4bd37818f6462021724d01ad48a9bfb1a857",
    "20260924_h3_onboarding_rbac_hardening_fix": "9a5c5d46bca6b4dec438bc6ae63036641423fee95b73e188237ef8ba230b2978",
    "20260925_h3_admin_members_onboarding_reader": "0a9a0b5b694b9caef66da5f6e0d5a45d77bff9029e31b0ede54a5026c14a9d0d",
    "20260925_h3_legacy_member_creation_guard": "bf7b240d76452105753883523428f6cfa4448bdb96c880b2f4aca467db0fe678",
    "20260927_h3_admin_queue_facets_filter": "efabbb35e5fc8b9dc28ce3159ed3ed2328f20c74e4d8e02d2a1a222e8351600b",
    "20260927_h3_publication_visibility_contract": "2b02df3f9ab5736da292d5b8653ca567111cd82705ada182b5baa8085b21e1aa",
    "20260928_h3_invitation_accept_email_regex_fix": "a1b9eaa799d7cc760c84e1df2f66b362ebf1b0556a9f446222f2f9cbea99cd44",
    "20261001_h3_course_editorial_audit_availability": "14e47f4ab4a50382bbea8453b84295bcb2f707e760c8c0a9ae5da4c1f71c3097",
    "20261001_h3_invitation_reservation_compensation": "1001c059b951eaa907016e31be08bef9f3e0a7835f30ea2cac5227a123927270",
    "20261002_h3_admin_quota_expand": "68016d250bfc9ab6fc83cd2c2123a4fcefbbad87732eb1807364b5129facbfad",
    "20261002_h3_admin_quotas": "99cf11b5cac339f5382a5c49d4fd2a5d0439700938a4d78308f57a1a8f8f523e",
    "20261004_h3_admin_queue_first_null_guard": "912b28d476b8bef3246c88c895ed275b85477f57ba15efa47b435c344c778175",
    "20261004_h3_admin_rpc_signed_gateway_expand": "0d20f15140014dd9fe887b95003d4e00b153abad044d5823ec212e24d83ea16e",
    "20261004_h3_admin_rpc_signed_gateway_payload_bound_wrapper": "d708e9de4c3c9c53a72b3f3c189aded683ba3013cb1f63dc6564a7fa6e19f8cc",
    "20261010_h3_admin_members_service_select": "6a4d4476e5143537b51390becfe995ca5cb9340ed891c1232e7af2cb1cb9e49c",
    "20261025_h3_admin_members_onboarding_forbidden_status": "37c14b6d5bc2ca39bbc0487c9c34fca794ab34e5ee024a94df5236e70bd70a7e",
    "20261028_h3_editorial_publication_snapshot": "2c2bd2238f03a1b5bec2d47fb4bc8a9f0fe1650501378a8ff2dde8746b2a0fef",
    "20261028_h3_public_price_projection_empty_price_guard": "82b8eb0655779f0e82b979cb65a051f2b244b5c4bffb199c5e13c9473132987b",
    "20261102_h3_legacy_public_withdrawal_guard": "a719310811dd9b5a992f4a0002931b4a6c9f6a84aac2f84cdd217daead97a7b6",
    "20261105_h3_first_admin_auth_bootstrap": "67045f02b2eb2c846295207b249b5b9014fe50610e162fe7fac4b40c8b7d62d6",
}

# Explicit non-lexical dependencies. The complete ordered list is also pinned above.
H3_PRO_MIGRATION_PRECEDENCE = (
    ("20260828_h3_admin_auth", "20260829_h3_rbac_users"),
    ("20260829_h3_rbac_users", "20260830_h3_expanded_contract"),
    ("20261002_h3_admin_quota_expand", "20261002_h3_admin_quotas"),
    (
        "20261004_h3_admin_rpc_signed_gateway_expand",
        "20261004_h3_admin_rpc_signed_gateway_payload_bound_wrapper",
    ),
    (
        "20261028_h3_editorial_publication_snapshot",
        "20261028_h3_public_price_projection_empty_price_guard",
    ),
    (
        "20261028_h3_public_price_projection_empty_price_guard",
        "20261102_h3_legacy_public_withdrawal_guard",
    ),
    (
        "20261001_h3_invitation_reservation_compensation",
        "20261105_h3_first_admin_auth_bootstrap",
    ),
)

H3_PRO_EXTERNAL_PREREQUISITE = (
    "H2 expand/compatibility reader independently verified against the exact Pro cohort; "
    "H2 migrations are intentionally not included in this manifest."
)

# FG2 onboarding and modality provenance are separate, single-migration Pro
# manifests. Neither is part of the pinned H3 inventory or needs an H2 cohort.
FG2_PROFILE_ONBOARDING_MANIFEST_NAME = "fg2-profile-onboarding"
FG2_PROFILE_ONBOARDING_MIGRATION = "20261120120000_fg2_profile_onboarding_state"
FG2_PROFILE_ONBOARDING_MIGRATIONS = (FG2_PROFILE_ONBOARDING_MIGRATION,)
FG2_PROFILE_ONBOARDING_MIGRATION_SHA256 = (
    "12de04d082169043f21500ec907940b125ab0821cbd98296a7ef5a506f90ecad"
)

# Modality provenance is deployed independently from the already-installed
# profile-onboarding schema. A separate closed manifest gives its DDL a fresh
# authorization and avoids reusing the consumed onboarding authorization.
FG2_MODALITY_PROVENANCE_MANIFEST_NAME = "fg2-modality-provenance"
FG2_MODALITY_PROVENANCE_MIGRATION = "20261125152449_fg2_enrichment_modality_provenance"
FG2_MODALITY_PROVENANCE_MIGRATIONS = (FG2_MODALITY_PROVENANCE_MIGRATION,)
FG2_MODALITY_PROVENANCE_MIGRATION_SHA256 = (
    "66061202f44ecb429caf93b41303215adb02ded0c04e7bbcae2c4a27fb0d1db2"
)

# One-shot FG2 recovery DDL is a separate Pro manifest. It is never included in
# FG2 profile/modality installation and needs its own DDL authorization.
FG2_FILL_ONLY_RECOVERY_MANIFEST_NAME = "fg2-fill-only-recovery"
FG2_FILL_ONLY_RECOVERY_MIGRATION = "20261128000100_fg2_fill_only_recovery"
FG2_FILL_ONLY_RECOVERY_MIGRATIONS = (FG2_FILL_ONLY_RECOVERY_MIGRATION,)
FG2_FILL_ONLY_RECOVERY_MIGRATION_SHA256 = "7a997ed025a16674033716198b593b35479d6bb1f6787ca1ea98bfcc2739bad1"

# Scheduled sitemap continuity state is additive schema and stays separate from
# the existing FG2 recovery manifests so it receives an independent JIT record.
FG2_SITEMAP_CONTINUATION_MANIFEST_NAME = "fg2-sitemap-continuation"
FG2_SITEMAP_CONTINUATION_MIGRATIONS = (
    "20261208_fg2_sitemap_window",
    "20261208_fg2_sitemap_pending_receipt",
)
FG2_SITEMAP_CONTINUATION_MIGRATION_SHA256 = {
    "20261208_fg2_sitemap_window": "9218d9ebf351c4150d532111399e3264179101635d38cc6ff45e4a781f1c2530",
    "20261208_fg2_sitemap_pending_receipt": "169b3a4e0132bdd83c902db4f8746a4b0fe4df341812106497d138dbeeda339f",
}

# The original H2 expansion remains an immutable five-migration cohort capture.
# This additive verifier is installed only after that baseline is already present.
H2_EXPAND_BASELINE_MIGRATIONS = (
    "20260827_h2_pro_expand_schema_compat",
    "20260827_h2_pro_seed_editorial_field_definitions",
    "20260827_h2_pro_backfill_editorial_state",
    "20260827_h2_pro_capture_legacy_cohort",
    "20260827_h2_pro_enable_legacy_cohort_rls",
)
H2_CURRENT_OBSERVATION_MIGRATION = "20261206_h2_pro_verify_current_observation"
H2_CURRENT_OBSERVATION_MIGRATION_SHA256 = "f75e96570633fa2da69bbbf7c97ea0085019b2844277009a12531c94bbd2da70"
H2_EXPAND_MIGRATIONS = (*H2_EXPAND_BASELINE_MIGRATIONS, H2_CURRENT_OBSERVATION_MIGRATION)


def validate_h2_current_observation_manifest_tree(migrations_dir: str | Path) -> str:
    """Fail closed unless the additive H2 verifier SQL matches its closed manifest pin."""
    root = Path(migrations_dir)
    path = root / f"{H2_CURRENT_OBSERVATION_MIGRATION}.sql"
    if not path.is_file():
        raise ValueError("H2 current-observation migration is missing from its pinned manifest")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if H2_CURRENT_OBSERVATION_MIGRATION_SHA256 == "TO_BE_PINNED_AFTER_SQL_VALIDATION":
        raise ValueError("H2 current-observation migration hash has not been pinned")
    if digest != H2_CURRENT_OBSERVATION_MIGRATION_SHA256:
        raise ValueError("H2 current-observation migration hash differs from its pinned manifest")
    return digest


def validate_h2_verification_result(
    result: object,
    expected_count: int,
    expected_digest: str,
    *,
    expected_direct_courses_public: bool,
) -> list[str]:
    """Validate frozen history and live view identity without equating their counts."""
    import re

    if not isinstance(result, dict):
        return ["H2 verification result must be an object"]

    errors: list[str] = []
    integer_fields = (
        "historical_cohort_count",
        "cohort_count",
        "cohort_metadata_mismatch_count",
        "current_eligible_count",
        "eligible_count",
        "expected_effective_count",
        "effective_count",
        "missing_count",
        "unexpected_count",
        "new_eligible_not_strict_public_count",
        "inactive_frozen_legacy_count",
        "public_column_count",
        "private_column_count",
        "rls_tables_count",
    )
    for field in integer_fields:
        value = result.get(field)
        if type(value) is not int or value < 0:
            errors.append(f"H2 verification result has invalid {field}")

    if result.get("historical_cohort_count") != expected_count or result.get("cohort_count") != expected_count:
        errors.append("H2 frozen historical cohort count differs from the approved snapshot")
    if result.get("cohort_digest") != expected_digest:
        errors.append("H2 frozen historical cohort digest differs from the approved snapshot")
    if result.get("cohort_metadata_mismatch_count") != 0:
        errors.append("H2 frozen cohort metadata is inconsistent")
    if result.get("eligible_count") != result.get("current_eligible_count"):
        errors.append("H2 current eligible count aliases disagree")

    digest_fields = (
        "cohort_digest",
        "current_eligible_digest",
        "expected_effective_digest",
        "effective_digest",
    )
    for field in digest_fields:
        value = result.get(field)
        if not isinstance(value, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", value):
            errors.append(f"H2 verification result has invalid {field}")

    if result.get("effective_count") != result.get("expected_effective_count"):
        errors.append("H2 effective view count differs from current expected visibility")
    if result.get("effective_digest") != result.get("expected_effective_digest"):
        errors.append("H2 effective view digest differs from current expected visibility")
    if result.get("missing_count") != 0 or result.get("unexpected_count") != 0:
        errors.append("H2 effective view identity has missing or unexpected course IDs")

    if result.get("public_column_count") != 28 or result.get("private_column_count") != 0:
        errors.append("H2 public view column contract differs")
    if result.get("security_invoker") is not True or result.get("rls_tables_count") != 3:
        errors.append("H2 public view security contract differs")
    if result.get("direct_courses_public") is not expected_direct_courses_public:
        errors.append("H2 direct public courses privilege differs from the requested stage")
    return errors


# Shared by the runtime migrator and the dependency-free workflow preflight.
# Importing this registry never loads database clients, environment files or keys.
PRO_MIGRATION_MANIFESTS = {
    "f10-8-atomic-cleansing-provenance": (
        "20260808_fase10_8_atomic_cleansing_provenance",
    ),
    "h2-expand-compat": H2_EXPAND_MIGRATIONS,
    "h2-contract-public-reader": (
        "20260827_h2_pro_contract_public_reader",
    ),
    "h2-contract-legacy-cohort": (
        "20260827_h2_pro_contract_legacy_cohort",
    ),
    "h2-rollback-public-reader-contract": (
        "20260827_h2_pro_rollback_public_reader_contract",
    ),
    H3_PRO_MANIFEST_NAME: H3_PRO_MIGRATIONS,
    FG2_PROFILE_ONBOARDING_MANIFEST_NAME: FG2_PROFILE_ONBOARDING_MIGRATIONS,
    FG2_MODALITY_PROVENANCE_MANIFEST_NAME: FG2_MODALITY_PROVENANCE_MIGRATIONS,
    FG2_FILL_ONLY_RECOVERY_MANIFEST_NAME: FG2_FILL_ONLY_RECOVERY_MIGRATIONS,
    FG2_SITEMAP_CONTINUATION_MANIFEST_NAME: FG2_SITEMAP_CONTINUATION_MIGRATIONS,
}


def validate_fg2_profile_onboarding_manifest_tree(migrations_dir: str | Path) -> str:
    """Fail closed unless the separate FG2 onboarding SQL is byte-identical."""
    root = Path(migrations_dir)
    path = root / f"{FG2_PROFILE_ONBOARDING_MIGRATION}.sql"
    if not path.is_file():
        raise ValueError("FG2 onboarding migration is missing from its pinned manifest")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != FG2_PROFILE_ONBOARDING_MIGRATION_SHA256:
        raise ValueError("FG2 onboarding migration hash differs from its pinned manifest")
    return digest


def validate_fg2_modality_provenance_manifest_tree(migrations_dir: str | Path) -> str:
    """Fail closed unless the FG2 modality RPC migration is byte-identical."""
    root = Path(migrations_dir)
    path = root / f"{FG2_MODALITY_PROVENANCE_MIGRATION}.sql"
    if not path.is_file():
        raise ValueError("FG2 modality provenance migration is missing from its pinned manifest")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != FG2_MODALITY_PROVENANCE_MIGRATION_SHA256:
        raise ValueError("FG2 modality provenance migration hash differs from its pinned manifest")
    return digest


def validate_fg2_fill_only_recovery_manifest_tree(migrations_dir: str | Path) -> str:
    """Fail closed unless the separate FG2 fill-only recovery SQL is pinned."""
    root = Path(migrations_dir)
    path = root / f"{FG2_FILL_ONLY_RECOVERY_MIGRATION}.sql"
    if not path.is_file():
        raise ValueError("FG2 fill-only recovery migration is missing from its pinned manifest")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != FG2_FILL_ONLY_RECOVERY_MIGRATION_SHA256:
        raise ValueError("FG2 fill-only recovery migration hash differs from its pinned manifest")
    return digest


def validate_fg2_sitemap_continuation_manifest_tree(migrations_dir: str | Path) -> dict[str, str]:
    """Fail closed unless both scheduled-sitemap migrations match their pins."""
    root = Path(migrations_dir)
    if tuple(FG2_SITEMAP_CONTINUATION_MIGRATION_SHA256) != FG2_SITEMAP_CONTINUATION_MIGRATIONS:
        raise ValueError("FG2 sitemap migration pin order differs from its closed manifest")
    actual: dict[str, str] = {}
    for name in FG2_SITEMAP_CONTINUATION_MIGRATIONS:
        path = root / f"{name}.sql"
        if not path.is_file():
            raise ValueError(f"FG2 sitemap migration is missing from its pinned manifest: {name}")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != FG2_SITEMAP_CONTINUATION_MIGRATION_SHA256[name]:
            raise ValueError(f"FG2 sitemap migration hash differs from its pin: {name}")
        actual[name] = digest
    return actual


def validate_h3_manifest_names(names: tuple[str, ...] | list[str]) -> None:
    selected = tuple(names)
    if selected != H3_PRO_MIGRATIONS:
        raise ValueError("H3 Pro manifest selection differs from its pinned ordered inventory")
    if set(H3_PRO_MIGRATION_SHA256) != set(H3_PRO_MIGRATIONS):
        raise ValueError("H3 Pro migration SHA inventory does not match the manifest")
    positions = {name: index for index, name in enumerate(selected)}
    for prerequisite, dependent in H3_PRO_MIGRATION_PRECEDENCE:
        if prerequisite not in positions or dependent not in positions:
            raise ValueError("H3 Pro migration dependency is outside the pinned manifest")
        if positions[prerequisite] >= positions[dependent]:
            raise ValueError(f"H3 Pro migration dependency order invalid: {prerequisite} before {dependent}")


def validate_h3_manifest_tree(migrations_dir: str | Path) -> dict[str, str]:
    """Fail closed unless every pinned SQL file exists byte-identically."""
    validate_h3_manifest_names(H3_PRO_MIGRATIONS)
    root = Path(migrations_dir)
    actual: dict[str, str] = {}
    for name in H3_PRO_MIGRATIONS:
        path = root / f"{name}.sql"
        if not path.is_file():
            raise ValueError(f"H3 Pro migration missing from pinned manifest: {name}")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != H3_PRO_MIGRATION_SHA256[name]:
            raise ValueError(f"H3 Pro migration hash mismatch: {name}")
        actual[name] = digest
    return actual


def validate_h2_cohort_inputs(expected_count: str, expected_digest: str) -> tuple[int, str]:
    """Validate aggregate-only H2 compatibility inputs consumed by H3 preflight."""
    import re

    if not expected_count.isdigit() or int(expected_count) <= 0:
        raise ValueError("H2 expected cohort count must be a positive integer")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", expected_digest):
        raise ValueError("H2 expected cohort digest must use sha256:<64 lowercase hex chars>")
    return int(expected_count), expected_digest
