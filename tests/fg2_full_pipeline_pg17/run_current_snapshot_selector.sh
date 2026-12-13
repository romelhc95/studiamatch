#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
readonly ROOT
readonly PG_IMAGE='postgres:17'
readonly PGRST_IMAGE='postgrest/postgrest:v13.0.7'
readonly APP_IMAGE="${FG2_FIXTURE_APP_IMAGE:-studiamatch-h3req1:20261009-v3}"
GIT_COMMON_DIR="$(git -C "$ROOT" rev-parse --path-format=absolute --git-common-dir)"
readonly GIT_COMMON_DIR
GIT_WORKTREE_NAME="$(basename "$(git -C "$ROOT" rev-parse --git-dir)")"
readonly GIT_WORKTREE_NAME
readonly PG_IMAGE_ID='sha256:d74eeac9a635390a49bc21bd49fccd973de707e2a53a76ac49b552b8712ec46f'
readonly PGRST_IMAGE_ID='sha256:0a46780309a604cdc8b56c776c6e5e15788ce58174d709e40459ab5a2d44d228'
readonly APP_IMAGE_ID="${FG2_FIXTURE_APP_IMAGE_ID:-sha256:5a1c95a749ec56d332265bc161c3d0b9da497d31349911d4f19abfeacc12ca63}"
readonly RETAINED_CAPTURE_MAP_SHA256='6cb6fe1bb1bee0b963200776b54ddc2a613032c550d610be070e07947f2e0ef2'
readonly RETAINED_CERTUS_SUPPLEMENT_MANIFEST_SHA256='0d92b0dd0cd7ea79971249f571d1c2dba06af28f2c952379721ef89be98c0c1e'
readonly RETAINED_ALIAS_DECISION_MANIFEST_SHA256='6ba361762ab92005f8651f5862d7a5d453e311b9707802b64a3e48144a255bf9'
readonly MARKETING_FIXTURE_ALIAS_DECISION_MANIFEST_SHA256='42001563d4b39e7d3508797ee94e567b5d5dc05081c0e1da4726f0af62edf0a0'
OFFLINE_ALIAS_DECISION_SHA256=''
fail() { printf 'phase=%s|result=FAIL|code=%s\n' "$1" "$2" >&2; exit 2; }
assert_sitemap_migration_pin() {
  local migration="$1" expected="$2" actual
  actual="$(sha256sum "$ROOT/db/migrations/${migration}.sql" | awk '{print $1}')"
  [[ "$actual" == "$expected" ]] || fail sitemap_migration_pin "${migration}_sha256_mismatch"
}
assert_sitemap_migration_pin '20261208_fg2_sitemap_window' '9218d9ebf351c4150d532111399e3264179101635d38cc6ff45e4a781f1c2530'
assert_sitemap_migration_pin '20261208_fg2_sitemap_pending_receipt' '169b3a4e0132bdd83c902db4f8746a4b0fe4df341812106497d138dbeeda339f'
if [[ "${FG2_OFFLINE_REUSE_RETAINED_6A2_SEED:-0}" == '1' ]]; then
  [[ "${FG2_OFFLINE_FULL_REHEARSAL:-0}" == '1' \
     && "${FG2_LOCAL_FIXTURE_PROFILE_ONLY:-0}" == '1' \
     && "${FG2_REAL_SERVICE_REHEARSAL:-0}" != '1' \
     && "${FG2_OFFLINE_REQUIRE_RETAINED_CAPTURE_REPLAY:-0}" == '1' \
     && "${FG2_OFFLINE_CAPTURED_RESPONSE_MAP_SHA256:-}" == "$RETAINED_CAPTURE_MAP_SHA256" \
     && "${FG2_OFFLINE_CAPTURED_CERTUS_SUPPLEMENT_MANIFEST_SHA256:-}" == "$RETAINED_CERTUS_SUPPLEMENT_MANIFEST_SHA256" ]] \
    || fail mode RETAINED_6A2_SEED_REQUIRES_BOUND_OFFLINE_CAPTURE
  readonly SNAPSHOT='/tmp/fg2-snapshot-selector.RojuQL/run/pass1-snapshot.json'
  readonly SNAPSHOT_SHA256='3d978cd70e9927d5ec4d25fafd4ee2607ee7716a385cc711bd8c1538a19ef219'
  readonly RETAINED_SEED_SQL='/tmp/fg2-snapshot-selector.6A2CNK/run/current_snapshot.sql'
  readonly RETAINED_SEED_SQL_SHA256='873226dee244231eb200d41c34eddfc1b6d3d1b80124887f9926582bb02e6d55'
  readonly RETAINED_SEED_LOG='/tmp/fg2-snapshot-selector.6A2CNK/run/seed.log'
  readonly RETAINED_SEED_LOG_SHA256='bf3959a0cefae732a802434cf2b8654f7aa00788f69fd4a062d464266275c36d'
  readonly RETAINED_SEED_PROVENANCE='/tmp/fg2-snapshot-selector.6A2CNK/run/profile-fixture-provenance.json'
  readonly RETAINED_SEED_PROVENANCE_SHA256='494da90cffe3a85894fa534c1a83e9b36587abaadbb23ab980ca405f2e4000bc'
  readonly RETAINED_SEED_SCHEMA='/tmp/fg2-snapshot-selector.6A2CNK/run/profile-fixture-schema.json'
  readonly RETAINED_SEED_SCHEMA_SHA256='f54d7b55b433d3f4b48f77bfe053d4ddfb23d7641fe4fa50f54138acb07fc891'
  readonly RETAINED_FIXTURE_SCHEMA_TSV_SHA256='d94dd2efa76c878f338f65de68b7a4079b26dd388b3839b1c5fd3600e441fa8d'
  readonly EXPECTED_SEED_COUNTS='profiles=28|staging=1865|cleansed=83|enriched=83|courses=83|editorial=83|public=81'
  readonly EXPECTED_PROFILE_FIXTURE_FIELDS='0'
  readonly EXPECTED_PROFILE_FIXTURE_FIELDS_JSON='[]'
else
  readonly SNAPSHOT='/tmp/fg2-291-pro-inputs-20261203/current-combined-snapshot.json'
  readonly SNAPSHOT_SHA256='3ac7b3f2cff1c58d5093d924eb10b7da4dd208efa326cc4cebbeee6895d5a159'
  readonly EXPECTED_SEED_COUNTS='profiles=28|staging=1865|cleansed=27|enriched=27|courses=27|editorial=27|public=25'
  readonly EXPECTED_PROFILE_FIXTURE_FIELDS='7'
  readonly EXPECTED_PROFILE_FIXTURE_FIELDS_JSON='["created_at","diagnostic_observed","diagnostic_provenance","diagnostic_status","diagnostic_suggested","notes","updated_at"]'
fi
readonly SNAPSHOT_MAIN_SHA='c0bf60cb66cae83718c4e8463dae12e90d82cf56'
SNAPSHOT_SELECTOR_SHA256=''
readonly PRO_SCHEMA='/tmp/fg2-291-pro-inputs-20261203/current-schema.json'
readonly PRO_SCHEMA_SHA256='0801cf90e6b677c2485ffb8732755486e7cb12492c8123765f8c5be37de9d09a'
readonly EVIDENCE_DIR='/tmp/fg2-291-pro-inputs-20261203/current-selector-evidence'
readonly DATABASE='fg2_current_snapshot_selector'

if [[ "${FG2_OFFLINE_FULL_REHEARSAL:-0}" == '1' && "${FG2_REAL_SERVICE_REHEARSAL:-0}" == '1' ]]; then
  fail mode OFFLINE_AND_REAL_SERVICE_REHEARSALS_CANNOT_COMBINE
fi
if [[ "${FG2_LOCAL_PROCESSING_REPAIR:-0}" == '1' \
      && "${FG2_OFFLINE_FULL_REHEARSAL:-0}" != '1' \
      && "${FG2_REAL_SCHEDULE_PREFLIGHT:-0}" != '1' \
      && "${FG2_REAL_SERVICE_REHEARSAL:-0}" != '1' ]]; then
  fail mode LOCAL_PROCESSING_REPAIR_REQUIRES_LOCAL_REHEARSAL
fi
if [[ "${FG2_REAL_SCHEDULE_PREFLIGHT:-0}" == '1' \
      && ( "${FG2_LOCAL_PROCESSING_REPAIR:-0}" != '1' \
           || "${FG2_OFFLINE_FULL_REHEARSAL:-0}" == '1' \
           || "${FG2_REAL_SERVICE_REHEARSAL:-0}" == '1' ) ]]; then
  fail mode REAL_SCHEDULE_PREFLIGHT_REQUIRES_ISOLATED_REPAIR_ONLY
fi
if [[ "${FG2_REAL_SERVICE_REHEARSAL:-0}" == '1' \
      && "${FG2_LOCAL_PROCESSING_REPAIR:-0}" != '1' ]]; then
  fail mode REAL_SERVICE_REHEARSAL_REQUIRES_LOCAL_PROCESSING_REPAIR
fi
capture_map_config="${FG2_OFFLINE_CAPTURED_RESPONSE_MAP:-}${FG2_OFFLINE_CAPTURED_RESPONSE_MAP_SHA256:-}${FG2_OFFLINE_CAPTURED_CERTUS_SUPPLEMENT_MANIFEST:-}${FG2_OFFLINE_CAPTURED_CERTUS_SUPPLEMENT_MANIFEST_SHA256:-}"
capture_replay_required="${FG2_OFFLINE_REQUIRE_RETAINED_CAPTURE_REPLAY:-0}"
[[ -z "${FG2_OFFLINE_CAPTURED_CERTUS_OCCURRENCES:-}${FG2_OFFLINE_CAPTURED_CERTUS_OCCURRENCES_SHA256:-}" ]] \
  || fail capture RETAINED_CAPTURE_STANDALONE_OCCURRENCES_NOT_USED
if [[ "$capture_replay_required" == '1' || -n "$capture_map_config" ]]; then
  [[ "$capture_replay_required" == '1' ]] || fail mode RETAINED_CAPTURE_REPLAY_MUST_BE_EXPLICITLY_REQUIRED
  [[ "${FG2_OFFLINE_FULL_REHEARSAL:-0}" == '1' ]] || fail mode RETAINED_CAPTURE_MAP_REQUIRES_OFFLINE_REHEARSAL
  [[ -n "${FG2_OFFLINE_CAPTURED_RESPONSE_MAP:-}" \
     && -n "${FG2_OFFLINE_CAPTURED_RESPONSE_MAP_SHA256:-}" \
     && -n "${FG2_OFFLINE_CAPTURED_CERTUS_SUPPLEMENT_MANIFEST:-}" \
     && -n "${FG2_OFFLINE_CAPTURED_CERTUS_SUPPLEMENT_MANIFEST_SHA256:-}" ]] \
    || fail mode RETAINED_CAPTURE_CONFIGURATION_INCOMPLETE
  [[ "${FG2_OFFLINE_CAPTURED_RESPONSE_MAP_SHA256}" == "$RETAINED_CAPTURE_MAP_SHA256" \
     && "${FG2_OFFLINE_CAPTURED_CERTUS_SUPPLEMENT_MANIFEST_SHA256}" == "$RETAINED_CERTUS_SUPPLEMENT_MANIFEST_SHA256" ]] \
    || fail capture RETAINED_CAPTURE_ARTIFACT_IDENTITY_NOT_PINNED
  [[ -f "$FG2_OFFLINE_CAPTURED_RESPONSE_MAP" && ! -L "$FG2_OFFLINE_CAPTURED_RESPONSE_MAP" ]] \
    || fail capture RETAINED_CAPTURE_RESPONSE_MAP_FILE_INVALID
  [[ -f "$FG2_OFFLINE_CAPTURED_CERTUS_SUPPLEMENT_MANIFEST" && ! -L "$FG2_OFFLINE_CAPTURED_CERTUS_SUPPLEMENT_MANIFEST" ]] \
    || fail capture RETAINED_CAPTURE_CERTUS_SUPPLEMENT_MANIFEST_FILE_INVALID
  [[ "${FG2_OFFLINE_DIAGNOSTIC_CONTINUE_AFTER_BUDGET_DEFER:-0}" == '1' ]] \
    || fail capture RETAINED_CAPTURE_REQUIRES_TWO_WINDOW_DIAGNOSTIC_MODE
  alias_config_dir="${FG2_ALIAS_CONFIG_DIR:-$ROOT/config}"
  alias_decision_file="$alias_config_dir/fg2_scheduled_alias_decisions.json"
  [[ -d "$alias_config_dir" && -f "$alias_decision_file" && ! -L "$alias_decision_file" ]] \
    || fail capture RETAINED_CAPTURE_ALIAS_DECISION_FILE_INVALID
  OFFLINE_ALIAS_DECISION_SHA256="$(sha256sum "$alias_decision_file" | cut -d' ' -f1)"
  [[ "$OFFLINE_ALIAS_DECISION_SHA256" == "$RETAINED_ALIAS_DECISION_MANIFEST_SHA256" \
     || "$OFFLINE_ALIAS_DECISION_SHA256" == "$MARKETING_FIXTURE_ALIAS_DECISION_MANIFEST_SHA256" ]] \
    || fail capture RETAINED_ALIAS_DECISION_MANIFEST_NOT_PINNED
else
  alias_config_dir="${FG2_ALIAS_CONFIG_DIR:-$ROOT/config}"
fi
if [[ "${FG2_OFFLINE_DIAGNOSTIC_CONTINUE_AFTER_BUDGET_DEFER:-0}" == '1' \
      && ( -z "$capture_map_config" || "$capture_replay_required" != '1' ) ]]; then
  fail capture DIAGNOSTIC_CONTINUATION_REQUIRES_RETAINED_CAPTURE_MAP
fi
if [[ "${FG2_LOCAL_FIXTURE_PROFILE_ONLY:-0}" == '1' \
      && ( "${FG2_OFFLINE_FULL_REHEARSAL:-0}" != '1' \
           || "${FG2_REAL_SERVICE_REHEARSAL:-0}" == '1' \
           || "${FG2_REAL_SCHEDULE_PREFLIGHT:-0}" == '1' ) ]]; then
  fail mode FIXTURE_PROFILE_MODE_REQUIRES_OFFLINE_REHEARSAL_ONLY
fi
for path in "$PG_IMAGE" "$PGRST_IMAGE" "$APP_IMAGE"; do
  if ! docker image inspect --format '{{.Id}}' "$path" >/tmp/fg2-image-check.$$ 2>/dev/null; then
    rm -f /tmp/fg2-image-check.$$
    fail image IMAGE_PIN_NOT_AVAILABLE
  fi
done
[[ "$(cat /tmp/fg2-image-check.$$ 2>/dev/null || true)" != '' ]] || fail image IMAGE_INSPECT_EMPTY
rm -f /tmp/fg2-image-check.$$
[[ "$(docker image inspect --format '{{.Id}}' "$PG_IMAGE")" == "$PG_IMAGE_ID" ]] || fail image PG17_PIN_MISMATCH
[[ "$(docker image inspect --format '{{.Id}}' "$PGRST_IMAGE")" == "$PGRST_IMAGE_ID" ]] || fail image POSTGREST_PIN_MISMATCH
[[ "$(docker image inspect --format '{{.Id}}' "$APP_IMAGE")" == "$APP_IMAGE_ID" ]] || fail image APP_PIN_MISMATCH
[[ "$(sha256sum "$SNAPSHOT" | cut -d' ' -f1)" == "$SNAPSHOT_SHA256" ]] || fail snapshot SNAPSHOT_SHA256_MISMATCH
[[ "$(sha256sum "$PRO_SCHEMA" | cut -d' ' -f1)" == "$PRO_SCHEMA_SHA256" ]] || fail schema PRO_SCHEMA_SHA256_MISMATCH
if [[ "${FG2_OFFLINE_REUSE_RETAINED_6A2_SEED:-0}" == '1' ]]; then
  for retained_file in "$RETAINED_SEED_SQL" "$RETAINED_SEED_LOG" "$RETAINED_SEED_PROVENANCE" "$RETAINED_SEED_SCHEMA"; do
    [[ -f "$retained_file" && ! -L "$retained_file" ]] || fail seed RETAINED_6A2_SEED_ARTIFACT_MISSING
  done
  [[ "$(sha256sum "$RETAINED_SEED_SQL" | cut -d' ' -f1)" == "$RETAINED_SEED_SQL_SHA256" ]] \
    || fail seed RETAINED_6A2_SEED_SQL_DRIFT
  [[ "$(sha256sum "$RETAINED_SEED_LOG" | cut -d' ' -f1)" == "$RETAINED_SEED_LOG_SHA256" ]] \
    || fail seed RETAINED_6A2_SEED_LOG_DRIFT
  [[ "$(sha256sum "$RETAINED_SEED_PROVENANCE" | cut -d' ' -f1)" == "$RETAINED_SEED_PROVENANCE_SHA256" ]] \
    || fail seed RETAINED_6A2_SEED_PROVENANCE_DRIFT
  [[ "$(sha256sum "$RETAINED_SEED_SCHEMA" | cut -d' ' -f1)" == "$RETAINED_SEED_SCHEMA_SHA256" ]] \
    || fail seed RETAINED_6A2_SEED_SCHEMA_DRIFT
  grep -Fq "phase=fg2_current_snapshot_seed|result=PASS|$EXPECTED_SEED_COUNTS|snapshot_sha256=$SNAPSHOT_SHA256|profile_fixture_metadata_fields=0|fixture_values=retained_snapshot" "$RETAINED_SEED_LOG" \
    || fail seed RETAINED_6A2_SEED_LOG_BINDING_MISMATCH
  grep -Fq "\"source_snapshot_sha256\":\"$SNAPSHOT_SHA256\"" "$RETAINED_SEED_PROVENANCE" \
    || fail seed RETAINED_6A2_PROVENANCE_SNAPSHOT_MISMATCH
  grep -Fq "\"source_schema_sha256\":\"$RETAINED_SEED_SCHEMA_SHA256\"" "$RETAINED_SEED_PROVENANCE" \
    || fail seed RETAINED_6A2_PROVENANCE_SCHEMA_MISMATCH
fi
if [[ -n "$capture_map_config" ]]; then
  if ! capture_map_preflight_log="$(docker run --pull=never --rm --network none --cpus 1 --memory 1g --read-only --user 1000:1000 \
    --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace \
    --env PYTHONDONTWRITEBYTECODE=1 --env PYTHONUNBUFFERED=1 --env PYTHON_DOTENV_DISABLED=1 \
    --mount "type=bind,src=$ROOT/tests/fg2_full_pipeline_pg17/validate_offline_captured_response_map.py,dst=/workspace/validate.py,readonly" \
    --mount "type=bind,src=$FG2_OFFLINE_CAPTURED_RESPONSE_MAP,dst=/input/response-map.json,readonly" \
    --mount "type=bind,src=$FG2_OFFLINE_CAPTURED_CERTUS_SUPPLEMENT_MANIFEST,dst=/input/certus-supplement-v4-manifest.json,readonly" \
    --entrypoint /opt/venv/bin/python "$APP_IMAGE" \
    /workspace/validate.py preflight /input/response-map.json "$FG2_OFFLINE_CAPTURED_RESPONSE_MAP_SHA256" \
    /input/certus-supplement-v4-manifest.json "$FG2_OFFLINE_CAPTURED_CERTUS_SUPPLEMENT_MANIFEST_SHA256")"; then
    printf '%s\n' "$capture_map_preflight_log" >&2
    fail capture RETAINED_CAPTURE_PREFLIGHT_REJECTED
  fi
  printf '%s\n' "$capture_map_preflight_log"
  if ! alias_preflight_log="$(docker run --pull=never --rm --network none --cpus 1 --memory 1g --read-only --user 1000:1000 \
    --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace \
    --env PYTHONDONTWRITEBYTECODE=1 --env PYTHONUNBUFFERED=1 --env PYTHON_DOTENV_DISABLED=1 --env PYTHONPATH=/workspace \
    --mount "type=bind,src=$ROOT/scripts,dst=/workspace/scripts,readonly" \
    --mount "type=bind,src=$ROOT/tests/fg2_full_pipeline_pg17/validate_offline_captured_response_map.py,dst=/workspace/validate.py,readonly" \
    --mount "type=bind,src=$alias_decision_file,dst=/input/fg2_scheduled_alias_decisions.json,readonly" \
    --entrypoint /opt/venv/bin/python "$APP_IMAGE" \
    /workspace/validate.py alias-preflight /input/fg2_scheduled_alias_decisions.json \
    "$OFFLINE_ALIAS_DECISION_SHA256")"; then
    printf '%s\n' "$alias_preflight_log" >&2
    fail capture RETAINED_ALIAS_DECISION_PREFLIGHT_REJECTED
  fi
  printf '%s\n' "$alias_preflight_log"
fi
mkdir -p "$EVIDENCE_DIR"
chmod 700 "$EVIDENCE_DIR"

suffix="$(od -An -N4 -tx1 /dev/urandom | tr -d ' \n')"
net="fg2-snapshot-${suffix}-net"
pg="fg2-snapshot-${suffix}-pg17"
pgrst="fg2-snapshot-${suffix}-postgrest"
out="$(mktemp -d /tmp/fg2-snapshot-selector.XXXXXX)"
chmod 711 "$out"
run_dir="$out/run"
mkdir "$run_dir"
chmod 700 "$run_dir"
jwt_secret="$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')"
pg_password="$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')"
fixture_publishable_key="sb_publishable_$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')"
fixture_secret_key="sb_secret_$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')"
net_id=''
pg_id=''
pgrst_id=''
egress_net_id=''

cleanup() {
  local status=$?
  trap - EXIT
  if (( status != 0 )) && [[ -n "$pg_id" ]]; then
    # Retain local identity/state evidence before deleting the disposable DB;
    # omit raw page/provider payloads and never print rows to the console.
    docker exec "$pg_id" psql -X -U postgres -d "$DATABASE" -At -c \
      "SELECT json_build_object('staging',(SELECT json_agg(x) FROM (SELECT id,institution_id,url,status,content_hash,effective_url,canonical_url FROM staging_raw) x),'cleansed',(SELECT json_agg(x) FROM (SELECT id,staging_id,institution_id,url,status FROM cleansed_programs) x),'enriched',(SELECT json_agg(x) FROM (SELECT id,cleansed_id,institution_id,url,status FROM enriched_programs) x),'courses',(SELECT json_agg(x) FROM (SELECT id,institution_id,url FROM courses) x));" \
      >"$run_dir/failure-identity-state.json" 2>"$run_dir/failure-identity-state.stderr" || true
    chmod 600 "$run_dir/failure-identity-state.json" "$run_dir/failure-identity-state.stderr"
  fi
  [[ -n "$pgrst_id" ]] && docker rm -f "$pgrst_id" >/dev/null 2>&1 || true
  [[ -n "$pg_id" ]] && docker rm -f "$pg_id" >/dev/null 2>&1 || true
  [[ -n "$egress_net_id" ]] && docker network rm "$egress_net_id" >/dev/null 2>&1 || true
  [[ -n "$net_id" ]] && docker network rm "$net_id" >/dev/null 2>&1 || true
  if (( status == 0 )); then rm -rf "$out"; else printf 'phase=fixture_diagnostics|result=RETAINED|path=%s\n' "$out"; fi
  exit "$status"
}
trap cleanup EXIT

restore_snapshot_fixture_before_offline_replay() {
  local restore_log="$run_dir/snapshot-fixture-restore.log"
  local restored_protected="$run_dir/protected-staging-baseline-restored.json"
  chmod 600 "$snapshot_sql"
  {
    printf 'phase=fg2_fixture_restore|result=BEGIN|scope=disposable_pg17_only|snapshot_sha256=%s\n' "$SNAPSHOT_SHA256"
    docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 \
      -c 'TRUNCATE TABLE public.institutions, public.categories CASCADE;'
    docker exec -i "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 \
      <"$snapshot_sql"
  } >"$restore_log" 2>&1 || fail fixture_restore snapshot_restore_failed
  chmod 600 "$restore_log"
  grep -q "phase=fg2_current_snapshot_seed|result=PASS|$EXPECTED_SEED_COUNTS|snapshot_sha256=$SNAPSHOT_SHA256" "$restore_log" \
    || fail fixture_restore restored_snapshot_assertion_failed

  docker run --pull=never --rm --network "$net" --cpus 1 --memory 1g --read-only --user 1000:1000 \
    --tmpfs /tmp:rw,noexec,nosuid,size=64m --workdir /workspace \
    --env PYTHONDONTWRITEBYTECODE=1 --env PYTHON_DOTENV_DISABLED=1 --env PYTHONUNBUFFERED=1 \
    --env PYTHONPATH=/workspace/tests/fg2_local_auth_adapter:/workspace \
    --env SUPABASE_URL=http://postgrest:3000 --env NEXT_PUBLIC_SUPABASE_URL=http://postgrest:3000 \
    --env FG2_FIXTURE_JWT_SECRET="$jwt_secret" --env FG2_FIXTURE_PUBLISHABLE_API_KEY="$fixture_publishable_key" \
    --env FG2_FIXTURE_SECRET_API_KEY="$fixture_secret_key" \
    --mount "type=bind,src=$ROOT/scripts,dst=/workspace/scripts,readonly" \
    --mount "type=bind,src=$ROOT/tests/fg2_full_pipeline_pg17,dst=/workspace/tests/fg2_full_pipeline_pg17,readonly" \
    --mount "type=bind,src=$ROOT/tests/fg2_local_auth_adapter,dst=/workspace/tests/fg2_local_auth_adapter,readonly" \
    --mount "type=bind,src=$SNAPSHOT,dst=/run/current-combined-snapshot.json,readonly" \
    --mount "type=bind,src=$EVIDENCE_DIR/selector.json,dst=/run/selector.json,readonly" \
    --mount "type=bind,src=$run_dir,dst=/run-output" \
    --entrypoint /opt/venv/bin/python "$APP_IMAGE" \
    /workspace/tests/fg2_full_pipeline_pg17/verify_current_snapshot_staging_identity.py \
    /run/current-combined-snapshot.json /run/selector.json /run-output/protected-staging-baseline-restored.json \
    >"$run_dir/snapshot-fixture-identity-restore.log" 2>&1 \
    || fail fixture_restore restored_staging_identity_failed
  chmod 600 "$run_dir/snapshot-fixture-identity-restore.log" "$restored_protected"
  cmp -s "$run_dir/protected-staging-baseline.json" "$restored_protected" \
    || fail fixture_restore protected_staging_baseline_changed
  printf 'phase=fg2_fixture_restore|result=PASS|scope=disposable_pg17_only|%s|protected_bindings=7|snapshot_sha256=%s|reset=exact_snapshot_reload\n' "$EXPECTED_SEED_COUNTS" "$SNAPSHOT_SHA256"
}

net_id="$(docker network create --internal --driver bridge "$net")"
pg_id="$(docker run --pull=never --detach --name "$pg" --network "$net" --network-alias pg \
  --cpus 2 --memory 4g --tmpfs /var/lib/postgresql/data:rw,noexec,nosuid,size=2g \
  --env POSTGRES_DB="$DATABASE" --env POSTGRES_USER=postgres --env POSTGRES_PASSWORD="$pg_password" \
  --mount "type=bind,src=$ROOT/tests/sql/h3req1_pipeline_postgrest_pg17_setup_r1.sql,dst=/fixture/setup.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260430_intermediate_tables_ddl.sql,dst=/fixture/20260430_intermediate_tables_ddl.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260505_add_provider_tracking.sql,dst=/fixture/20260505_add_provider_tracking.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260808_fase10_8_atomic_cleansing_provenance.sql,dst=/fixture/20260808_fase10_8_atomic_cleansing_provenance.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260525_fase113_pro_rls_and_rpc_sync.sql,dst=/fixture/20260525_fase113_pro_rls_and_rpc_sync.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260825_h2_editorial_layer.sql,dst=/fixture/20260825_h2_editorial_layer.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260825_h2_editorial_layer_grants_fix.sql,dst=/fixture/20260825_h2_editorial_layer_grants_fix.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260825_h2_editorial_layer_start_date_view_fix.sql,dst=/fixture/20260825_h2_editorial_layer_start_date_view_fix.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260825_h2_editorial_layer_allowlist_fix.sql,dst=/fixture/20260825_h2_editorial_layer_allowlist_fix.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260826_h2_editorial_layer_forward_fix.sql,dst=/fixture/20260826_h2_editorial_layer_forward_fix.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260826_h2_security_advisor_remediation.sql,dst=/fixture/20260826_h2_security_advisor_remediation.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260826_h2_seed_editorial_field_definitions.sql,dst=/fixture/20260826_h2_seed_editorial_field_definitions.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260826_h2_public_effective_view_public_fields_fix.sql,dst=/fixture/20260826_h2_public_effective_view_public_fields_fix.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260827_h2_pro_expand_schema_compat.sql,dst=/fixture/20260827_h2_pro_expand_schema_compat.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20261125152449_fg2_enrichment_modality_provenance.sql,dst=/fixture/20261125152449_fg2_enrichment_modality_provenance.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20261120120000_fg2_profile_onboarding_state.sql,dst=/fixture/20261120120000_fg2_profile_onboarding_state.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20261208_fg2_sitemap_pending_receipt.sql,dst=/fixture/20261208_fg2_sitemap_pending_receipt.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20261208_fg2_sitemap_window.sql,dst=/fixture/20261208_fg2_sitemap_window.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260828_h3_admin_auth.sql,dst=/fixture/20260828_h3_admin_auth.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260830_h3_expanded_contract.sql,dst=/fixture/20260830_h3_expanded_contract.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260828_h3_admin_course_queue_view.sql,dst=/fixture/20260828_h3_admin_course_queue_view.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260828_h3_admin_queue_rpc.sql,dst=/fixture/20260828_h3_admin_queue_rpc.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260927_h3_admin_queue_facets_filter.sql,dst=/fixture/20260927_h3_admin_queue_facets_filter.sql,readonly" \
  --mount "type=bind,src=$ROOT/tests/fg2_full_pipeline_pg17/fixture_schema.sql,dst=/fixture/fixture_schema.sql,readonly" \
  --mount "type=bind,src=$ROOT/tests/fg2_full_pipeline_pg17/seed_admin.sql,dst=/fixture/seed_admin.sql,readonly" \
  "$PG_IMAGE")"

ready=0
for _ in $(seq 1 45); do
  if docker exec "$pg" psql -X -U postgres -d "$DATABASE" -Atqc 'SELECT 1' >/dev/null 2>&1; then ready=1; break; fi
  sleep 1
done
(( ready == 1 )) || fail pg17 PG17_READINESS_TIMEOUT
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/setup.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/20261125152449_fg2_enrichment_modality_provenance.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/fixture_schema.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/20261120120000_fg2_profile_onboarding_state.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/20261208_fg2_sitemap_pending_receipt.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/20261208_fg2_sitemap_window.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -c \
  "INSERT INTO auth.users (id, email) VALUES ('30000000-0000-0000-0000-000000000001', 'fixture-admin@fg2.invalid') ON CONFLICT (id) DO NOTHING" >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/20260828_h3_admin_auth.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/20260830_h3_expanded_contract.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/20260828_h3_admin_course_queue_view.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/20260828_h3_admin_queue_rpc.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/20260927_h3_admin_queue_facets_filter.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/seed_admin.sql >/dev/null

docker exec "$pg" psql -X -U postgres -d "$DATABASE" -qAt -F $'\t' -c \
  "SELECT table_name, column_name, data_type, udt_name, is_nullable, coalesce(column_default, chr(92) || 'N') FROM information_schema.columns WHERE table_schema='public' ORDER BY table_name, ordinal_position" \
  >"$run_dir/fixture-schema.tsv"
if [[ "${FG2_OFFLINE_REUSE_RETAINED_6A2_SEED:-0}" == '1' ]]; then
  [[ "$(sha256sum "$run_dir/fixture-schema.tsv" | cut -d' ' -f1)" == "$RETAINED_FIXTURE_SCHEMA_TSV_SHA256" ]] \
    || fail schema RETAINED_6A2_FIXTURE_SCHEMA_DRIFT
  printf 'phase=fg2_snapshot_schema_fixture|result=PASS|fixture_schema_tsv_sha256=%s|source_schema_kind=disposable_pg17_fixture\n' \
    "$RETAINED_FIXTURE_SCHEMA_TSV_SHA256"
fi
schema_preflight_log="$run_dir/pro-schema-preflight.log"
if python3 "$ROOT/tests/fg2_full_pipeline_pg17/verify_current_snapshot_schema.py" \
  "$SNAPSHOT" "$PRO_SCHEMA" "$run_dir/fixture-schema.tsv" "$SNAPSHOT_SHA256" "$PRO_SCHEMA_SHA256" \
  >"$schema_preflight_log" 2>&1; then
  cat "$schema_preflight_log"
elif [[ "${FG2_OFFLINE_REUSE_RETAINED_6A2_SEED:-0}" == '1' ]]; then
  expected_schema_issues="$(printf '%s\n' \
    'phase=fg2_snapshot_schema|result=FAIL|issue=missing_pro_contract:institution_site_profiles.noise_name_patterns' \
    'phase=fg2_snapshot_schema|result=FAIL|issue=missing_pro_contract:institution_site_profiles.sitemap_url' \
    'phase=fg2_snapshot_schema|result=FAIL|issue=missing_pro_contract:institution_site_profiles.website_url' | sort)"
  actual_schema_issues="$(grep '^phase=fg2_snapshot_schema|result=FAIL|issue=' "$schema_preflight_log" | sort)"
  cat "$schema_preflight_log"
  [[ "$actual_schema_issues" == "$expected_schema_issues" ]] \
    || fail schema RETAINED_SOURCE_SCHEMA_MISMATCH_EXCEEDED_REVIEWED_FIELDS
  docker run --pull=never --rm --network none --cpus 1 --memory 1g --read-only --user 1000:1000 \
    --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace \
    --env PYTHONDONTWRITEBYTECODE=1 --env PYTHONUNBUFFERED=1 --env PYTHON_DOTENV_DISABLED=1 \
    --mount "type=bind,src=$ROOT/tests/fg2_full_pipeline_pg17,dst=/workspace/tests/fg2_full_pipeline_pg17,readonly" \
    --mount "type=bind,src=$SNAPSHOT,dst=/input/snapshot.json,readonly" \
    --mount "type=bind,src=$run_dir/fixture-schema.tsv,dst=/input/fixture-schema.tsv,readonly" \
    --entrypoint /opt/venv/bin/python "$APP_IMAGE" \
    /workspace/tests/fg2_full_pipeline_pg17/verify_current_snapshot_schema.py \
    --fixture-only /input/snapshot.json /input/fixture-schema.tsv "$SNAPSHOT_SHA256" \
    || fail schema RETAINED_SNAPSHOT_NOT_REPRESENTABLE_IN_LOCAL_FIXTURE
  printf 'phase=fg2_snapshot_schema_source|result=NOT_PROVEN|reason=retained_pro_schema_artifact_predates_snapshot|missing_fields=3|external_schema_read=0\n'
else
  cat "$schema_preflight_log" >&2
  fail schema SNAPSHOT_SCHEMA_CONTRACT_FAILED
fi

pgrst_id="$(docker run --pull=never --detach --name "$pgrst" --network "$net" --network-alias postgrest \
  --cpus 1 --memory 1g --read-only --tmpfs /tmp:rw,noexec,nosuid,size=64m \
  --env PGRST_DB_URI="postgres://postgres:${pg_password}@pg:5432/${DATABASE}" \
  --env PGRST_DB_SCHEMAS=public --env PGRST_DB_ANON_ROLE=anon \
  --env PGRST_DB_EXTRA_SEARCH_PATH=public,extensions \
  --env PGRST_JWT_SECRET="$jwt_secret" --env PGRST_LOG_LEVEL=error \
  "$PGRST_IMAGE")"
sleep 2

snapshot_sql="$run_dir/current_snapshot.sql"
if [[ "${FG2_OFFLINE_REUSE_RETAINED_6A2_SEED:-0}" == '1' ]]; then
  cp -- "$RETAINED_SEED_SQL" "$snapshot_sql"
  cp -- "$RETAINED_SEED_PROVENANCE" "$run_dir/profile-fixture-provenance.json"
  printf 'phase=fg2_current_snapshot_seed_adapter|result=REUSED|source_run=6A2CNK|snapshot_sha256=%s|seed_sql_sha256=%s|source_schema=disposable_pg17_fixture|pro_parity=NOT_PROVEN\n' \
    "$SNAPSHOT_SHA256" "$RETAINED_SEED_SQL_SHA256" >"$run_dir/seed-generator.stderr"
else
  docker run --pull=never --rm --network none --read-only --user 1000:1000 \
    --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace \
    --mount "type=bind,src=$ROOT/tests/fg2_full_pipeline_pg17,dst=/workspace/tests/fg2_full_pipeline_pg17,readonly" \
    --mount "type=bind,src=$SNAPSHOT,dst=/input/current-combined-snapshot.json,readonly" \
    --mount "type=bind,src=$PRO_SCHEMA,dst=/input/current-schema.json,readonly" \
    --mount "type=bind,src=$run_dir,dst=/run-output" \
    --entrypoint /opt/venv/bin/python "$APP_IMAGE" \
    /workspace/tests/fg2_full_pipeline_pg17/seed_current_snapshot.py \
    /input/current-combined-snapshot.json "$SNAPSHOT_SHA256" \
    /input/current-schema.json "$PRO_SCHEMA_SHA256" \
    /run-output/profile-fixture-provenance.json \
    >"$snapshot_sql" 2>"$run_dir/seed-generator.stderr"
fi
chmod 600 "$snapshot_sql" "$run_dir/seed-generator.stderr"
docker exec -i "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 <"$snapshot_sql" >"$run_dir/seed.log"
if [[ "${FG2_OFFLINE_REUSE_RETAINED_6A2_SEED:-0}" == '1' ]]; then
  grep -Fq "phase=fg2_current_snapshot_seed|result=PASS|$EXPECTED_SEED_COUNTS|snapshot_sha256=$SNAPSHOT_SHA256|profile_fixture_metadata_fields=0|fixture_values=retained_snapshot" "$run_dir/seed.log" \
    || fail seed SNAPSHOT_SEED_ASSERTION
else
  grep -q "phase=fg2_current_snapshot_seed|result=PASS|$EXPECTED_SEED_COUNTS|snapshot_sha256=$SNAPSHOT_SHA256|profile_fixture_metadata_fields=$EXPECTED_PROFILE_FIXTURE_FIELDS|fixture_timestamp=2000-01-01T00:00:00+00:00" "$run_dir/seed.log" \
    || fail seed SNAPSHOT_SEED_ASSERTION
fi
grep '^ phase=fg2_current_snapshot_seed|result=PASS|' "$run_dir/seed.log" | sed 's/^ //'
docker run --pull=never --rm --network none --cpus 1 --memory 1g --read-only --user 1000:1000 \
  --tmpfs /tmp:rw,noexec,nosuid,size=32m \
  --mount "type=bind,src=$run_dir,dst=/run-output,readonly" \
  --entrypoint /opt/venv/bin/python "$APP_IMAGE" - \
  /run-output/profile-fixture-provenance.json "$SNAPSHOT_SHA256" \
  "${RETAINED_SEED_SCHEMA_SHA256:-$PRO_SCHEMA_SHA256}" "$EXPECTED_PROFILE_FIXTURE_FIELDS_JSON" \
  "${FG2_OFFLINE_REUSE_RETAINED_6A2_SEED:-0}" <<'PY' || fail seed PROFILE_FIXTURE_PROVENANCE_INVALID
import json
import sys
from pathlib import Path

path = Path(sys.argv[1])
doc = json.loads(path.read_text(encoding="utf-8"))
expected_fields = sorted(json.loads(sys.argv[4]))
retained_seed = sys.argv[5] == "1"
expected_source_kind = "disposable_pg17_fixture" if retained_seed else None
if (
    doc.get("fixture_only") is not True
    or (retained_seed and doc.get("pro_parity") != "NOT_PROVEN")
    or (retained_seed and doc.get("source_schema_kind") != expected_source_kind)
    or doc.get("source_snapshot_sha256") != sys.argv[2]
    or doc.get("source_schema_sha256") != sys.argv[3]
    or len(doc.get("profile_rows", [])) != 28
    or any(
        row.get("fixture_only") is not True
        or row.get("fixture_added_fields") != expected_fields
        for row in doc.get("profile_rows", [])
    )
    or path.stat().st_mode & 0o777 != 0o600
):
    raise SystemExit("invalid_fixture_provenance")
print("phase=fg2_profile_fixture_provenance|result=PASS|profiles=28|fixture_added_fields=" + str(len(expected_fields)) + "|private_values=omitted")
PY

selector_as_of="$(date -u +%Y-%m-%dT%H:%M:%S+00:00)"
if [[ "${FG2_REUSE_SELECTOR_ARTIFACT:-0}" == '1' ]]; then
  selector_as_of="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["selector_as_of"])' "$EVIDENCE_DIR/selector.json")"
  python3 - "$EVIDENCE_DIR/selector.json" "$SNAPSHOT_SHA256" "$SNAPSHOT_MAIN_SHA" <<'PY'
import json
import sys
from pathlib import Path
artifact = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
if artifact.get('snapshot_sha256') != sys.argv[2] or artifact.get('main_sha') != sys.argv[3]:
    raise SystemExit('reused selector artifact is not bound to this snapshot and main')
print('phase=fg2_current_selector|result=REUSED|mode=real_rotation_prefix|selected=%d|excluded=%d|snapshot_sha256=%s' % (len(artifact.get('selected', [])), len(artifact.get('exclusions', [])), sys.argv[2]))
PY
else
  docker run --pull=never --rm --network "$net" --cpus 2 --memory 2g --read-only --user 1000:1000 \
    --tmpfs /tmp:rw,noexec,nosuid,size=64m --workdir /workspace \
    --env PYTHONDONTWRITEBYTECODE=1 --env PYTHON_DOTENV_DISABLED=1 --env PYTHONUNBUFFERED=1 \
    --env PYTHONPATH=/workspace/tests/fg2_local_auth_adapter:/workspace \
    --env SUPABASE_URL=http://postgrest:3000 --env NEXT_PUBLIC_SUPABASE_URL=http://postgrest:3000 \
    --env FG2_FIXTURE_JWT_SECRET="$jwt_secret" --env FG2_FIXTURE_PUBLISHABLE_API_KEY="$fixture_publishable_key" \
    --env FG2_FIXTURE_SECRET_API_KEY="$fixture_secret_key" \
    --mount "type=bind,src=$ROOT/scripts,dst=/workspace/scripts,readonly" \
    --mount "type=bind,src=$ROOT/tests/fg2_full_pipeline_pg17,dst=/workspace/tests/fg2_full_pipeline_pg17,readonly" \
    --mount "type=bind,src=$ROOT/tests/fg2_local_auth_adapter,dst=/workspace/tests/fg2_local_auth_adapter,readonly" \
    --mount "type=bind,src=$SNAPSHOT,dst=/run/current-combined-snapshot.json,readonly" \
    --mount "type=bind,src=$EVIDENCE_DIR,dst=/evidence" \
    --entrypoint /opt/venv/bin/python "$APP_IMAGE" -c \
    'import sys; sys.path.insert(0,"/workspace/tests/fg2_full_pipeline_pg17"); import verify_current_snapshot_selector as m; m.main()' \
    /run/current-combined-snapshot.json /evidence/selector.json "$selector_as_of" | tee "$EVIDENCE_DIR/selector.log"
fi
SNAPSHOT_SELECTOR_SHA256="$(sha256sum "$EVIDENCE_DIR/selector.json" | cut -d' ' -f1)"
[[ "$SNAPSHOT_SELECTOR_SHA256" =~ ^[0-9a-f]{64}$ ]] || fail selector SELECTOR_SHA_INVALID
export SNAPSHOT_SELECTOR_SHA256

docker run --pull=never --rm --network "$net" --cpus 1 --memory 1g --read-only --user 1000:1000 \
  --tmpfs /tmp:rw,noexec,nosuid,size=64m --workdir /workspace \
  --env PYTHONDONTWRITEBYTECODE=1 --env PYTHON_DOTENV_DISABLED=1 --env PYTHONUNBUFFERED=1 \
  --env PYTHONPATH=/workspace/tests/fg2_local_auth_adapter:/workspace \
  --env SUPABASE_URL=http://postgrest:3000 --env NEXT_PUBLIC_SUPABASE_URL=http://postgrest:3000 \
  --env FG2_FIXTURE_JWT_SECRET="$jwt_secret" --env FG2_FIXTURE_PUBLISHABLE_API_KEY="$fixture_publishable_key" \
  --env FG2_FIXTURE_SECRET_API_KEY="$fixture_secret_key" \
  --mount "type=bind,src=$ROOT/scripts,dst=/workspace/scripts,readonly" \
  --mount "type=bind,src=$ROOT/tests/fg2_full_pipeline_pg17,dst=/workspace/tests/fg2_full_pipeline_pg17,readonly" \
  --mount "type=bind,src=$ROOT/tests/fg2_local_auth_adapter,dst=/workspace/tests/fg2_local_auth_adapter,readonly" \
  --mount "type=bind,src=$SNAPSHOT,dst=/run/current-combined-snapshot.json,readonly" \
  --mount "type=bind,src=$EVIDENCE_DIR/selector.json,dst=/run/selector.json,readonly" \
  --mount "type=bind,src=$run_dir,dst=/run-output" \
  --entrypoint /opt/venv/bin/python "$APP_IMAGE" \
  /workspace/tests/fg2_full_pipeline_pg17/verify_current_snapshot_staging_identity.py \
  /run/current-combined-snapshot.json /run/selector.json /run-output/protected-staging-baseline.json

if [[ "${FG2_LOCAL_PROCESSING_REPAIR:-0}" == '1' ]]; then
  proposal="${FG2_LOCAL_PROCESSING_REPAIR_PROPOSAL:-/tmp/fg2-291-processing-repair-proposal-20261204.md}"
  repair_sql="$run_dir/local-processing-repair.sql"
  repair_log="$run_dir/local-processing-repair.log"
  retry_log="$run_dir/local-processing-repair-retry.log"
  before_baseline="$run_dir/protected-staging-baseline-before-local-repair.json"
  after_baseline="$run_dir/protected-staging-baseline-after-local-repair.json"
  payload_sql="$run_dir/local-redacted-payload-fixture.sql"
  payload_log="$run_dir/local-redacted-payload-fixture.log"
  cp -- "$run_dir/protected-staging-baseline.json" "$before_baseline"
  chmod 600 "$before_baseline"
  python3 "$ROOT/tests/fg2_full_pipeline_pg17/prepare_local_processing_repair.py" \
    prepare "$proposal" "$before_baseline" "$repair_sql" "$payload_sql"
  chmod 600 "$repair_sql" "$payload_sql"
  docker exec -i "$pg" psql -X -U postgres -d "$DATABASE" -qAt -v ON_ERROR_STOP=1 \
    <"$payload_sql" >"$payload_log" 2>&1 || fail local_processing_repair PG17_REDACTED_PAYLOAD_FIXTURE_FAILED
  chmod 600 "$payload_log"
  grep -qx '5' "$payload_log" || fail local_processing_repair PG17_REDACTED_PAYLOAD_FIXTURE_COUNT_MISMATCH
  docker exec -i "$pg" psql -X -U postgres -d "$DATABASE" -qAt -F '|' -v ON_ERROR_STOP=1 \
    <"$repair_sql" >"$repair_log" 2>&1 || fail local_processing_repair PG17_STATUS_ONLY_REPAIR_FAILED
  chmod 600 "$repair_log"
  python3 "$ROOT/tests/fg2_full_pipeline_pg17/prepare_local_processing_repair.py" \
    finalize "$before_baseline" "$repair_log" "$after_baseline"
  docker exec -i "$pg" psql -X -U postgres -d "$DATABASE" -qAt -F '|' -v ON_ERROR_STOP=1 \
    <"$repair_sql" >"$retry_log" 2>&1 || fail local_processing_repair PG17_STATUS_ONLY_RETRY_FAILED
  chmod 600 "$retry_log"
  python3 "$ROOT/tests/fg2_full_pipeline_pg17/prepare_local_processing_repair.py" \
    verify-retry "$retry_log"
  mv -- "$after_baseline" "$run_dir/protected-staging-baseline.json"
  chmod 600 "$run_dir/protected-staging-baseline.json"
fi

if [[ "${FG2_REAL_SCHEDULE_PREFLIGHT:-0}" == '1' ]]; then
  [[ "${FG2_REUSE_SELECTOR_ARTIFACT:-0}" != '1' ]] \
    || fail selector REPAIR_PREFLIGHT_REQUIRES_LIVE_SELECTOR
  selector_before_repair="$run_dir/selector-before-local-repair.json"
  selector_after_repair="$run_dir/selector-after-local-repair.json"
  cp -- "$EVIDENCE_DIR/selector.json" "$selector_before_repair"
  chmod 600 "$selector_before_repair"
  docker run --pull=never --rm --network "$net" --cpus 2 --memory 2g --read-only --user 1000:1000 \
    --tmpfs /tmp:rw,noexec,nosuid,size=64m --workdir /workspace \
    --env PYTHONDONTWRITEBYTECODE=1 --env PYTHON_DOTENV_DISABLED=1 --env PYTHONUNBUFFERED=1 \
    --env PYTHONPATH=/workspace/tests/fg2_local_auth_adapter:/workspace \
    --env SUPABASE_URL=http://postgrest:3000 --env NEXT_PUBLIC_SUPABASE_URL=http://postgrest:3000 \
    --env FG2_FIXTURE_JWT_SECRET="$jwt_secret" --env FG2_FIXTURE_PUBLISHABLE_API_KEY="$fixture_publishable_key" \
    --env FG2_FIXTURE_SECRET_API_KEY="$fixture_secret_key" \
    --mount "type=bind,src=$ROOT/scripts,dst=/workspace/scripts,readonly" \
    --mount "type=bind,src=$ROOT/tests/fg2_full_pipeline_pg17,dst=/workspace/tests/fg2_full_pipeline_pg17,readonly" \
    --mount "type=bind,src=$ROOT/tests/fg2_local_auth_adapter,dst=/workspace/tests/fg2_local_auth_adapter,readonly" \
    --mount "type=bind,src=$SNAPSHOT,dst=/run/current-combined-snapshot.json,readonly" \
    --mount "type=bind,src=$run_dir,dst=/run-output" \
    --entrypoint /opt/venv/bin/python "$APP_IMAGE" \
    /workspace/tests/fg2_full_pipeline_pg17/verify_current_snapshot_selector.py \
    /run/current-combined-snapshot.json /run-output/selector-after-local-repair.json "$selector_as_of" \
    >"$run_dir/selector-after-local-repair.log" 2>&1 \
    || fail selector POST_REPAIR_SELECTOR_FAILED
  chmod 600 "$selector_after_repair" "$run_dir/selector-after-local-repair.log"
  cmp -s "$selector_before_repair" "$selector_after_repair" \
    || fail selector LOCAL_STATUS_REPAIR_CHANGED_SELECTOR_BINDING
  cp -- "$selector_after_repair" "$EVIDENCE_DIR/selector.json"
  SNAPSHOT_SELECTOR_SHA256="$(sha256sum "$EVIDENCE_DIR/selector.json" | cut -d' ' -f1)"
  [[ "$SNAPSHOT_SELECTOR_SHA256" =~ ^[0-9a-f]{64}$ ]] \
    || fail selector POST_REPAIR_SELECTOR_SHA_INVALID
  export SNAPSHOT_SELECTOR_SHA256
  printf 'phase=fg2_selector_after_local_repair|result=PASS|selector_unchanged=true|selector_sha256=%s|profiles_metadata_fixture_only=true\n' \
    "$SNAPSHOT_SELECTOR_SHA256"
fi

trial_readiness_snapshot=''
trial_readiness_sha256=''
if [[ "${FG2_REAL_SCHEDULE_PREFLIGHT:-0}" == '1' || "${FG2_REAL_SERVICE_REHEARSAL:-0}" == '1' ]]; then
  proposal="${FG2_LOCAL_PROCESSING_REPAIR_PROPOSAL:-/tmp/fg2-291-processing-repair-proposal-20261204.md}"
  trial_readiness_snapshot="$run_dir/trial-readiness-snapshot.json"
  trial_prepare_log="$run_dir/trial-readiness-prepare.log"
  python3 "$ROOT/tests/fg2_full_pipeline_pg17/prepare_local_processing_repair.py" \
    prepare-trial-readiness "$proposal" "$SNAPSHOT" "$trial_readiness_snapshot" \
    >"$trial_prepare_log" 2>&1 || {
      tail -n 20 "$trial_prepare_log" >&2
      fail local_trial_readiness DERIVED_SNAPSHOT_REJECTED
    }
  chmod 600 "$trial_readiness_snapshot" "$trial_prepare_log"
  trial_readiness_sha256="$(sha256sum "$trial_readiness_snapshot" | cut -d' ' -f1)"
  [[ "$(stat -c '%a' "$trial_readiness_snapshot")" == '600' ]] \
    || fail local_trial_readiness DERIVED_SNAPSHOT_PERMISSIONS_INVALID
fi

if [[ "${FG2_REAL_SCHEDULE_PREFLIGHT:-0}" == '1' ]]; then
  readiness_log="$run_dir/trial-readiness.log"
  docker run --pull=never --rm --network none --cpus 1 --memory 1g --read-only --user 1000:1000 \
    --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace \
    --env PYTHONDONTWRITEBYTECODE=1 --env PYTHONUNBUFFERED=1 --env PYTHONPATH=/workspace \
    --mount "type=bind,src=$ROOT/scripts,dst=/workspace/scripts,readonly" \
    --mount "type=bind,src=$ROOT/tests/fg2_full_pipeline_pg17,dst=/workspace/tests/fg2_full_pipeline_pg17,readonly" \
    --mount "type=bind,src=$trial_readiness_snapshot,dst=/input/trial-snapshot.json,readonly" \
    --mount "type=bind,src=$EVIDENCE_DIR/selector.json,dst=/input/selector.json,readonly" \
    --entrypoint /opt/venv/bin/python "$APP_IMAGE" \
    /workspace/tests/fg2_full_pipeline_pg17/verify_real_schedule_readiness.py \
    /input/trial-snapshot.json /input/selector.json --require-complete \
    >"$readiness_log" 2>&1 || {
      tail -n 40 "$readiness_log" >&2
      fail local_trial_readiness COMPLETE_NATURAL_COHORT_NOT_PROVEN
    }
  chmod 600 "$readiness_log"
  freeze_log="$run_dir/local-trial-effect-freeze.json"
  private_dir="${FG2_REAL_PRIVATE_BINDING_DIR:-/tmp/fg2-private-provider-20261130}"
  docker run --pull=never --rm --network none --cpus 1 --memory 1g --read-only --user 1000:1000 \
    --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace \
    --env PYTHONDONTWRITEBYTECODE=1 --env PYTHONPATH=/workspace \
    --env GIT_DIR="/git/worktrees/$GIT_WORKTREE_NAME" --env GIT_WORK_TREE=/workspace --env GIT_COMMON_DIR=/git \
    --mount "type=bind,src=$ROOT,dst=/workspace,readonly" \
    --mount "type=bind,src=$GIT_COMMON_DIR,dst=/git" \
    --mount "type=bind,src=/tmp/fg2-291-pro-inputs-20261203,dst=/tmp/fg2-291-pro-inputs-20261203,readonly" \
    --mount "type=bind,src=$private_dir,dst=/private-provider,readonly" \
    --entrypoint /opt/venv/bin/python "$APP_IMAGE" \
    /workspace/tests/fg2_full_pipeline_pg17/freeze_real_service_effects.py \
    --private-dir /private-provider --selector-sha256 "$SNAPSHOT_SELECTOR_SHA256" \
    --local-trial-state-sha256 "$trial_readiness_sha256" --json \
    >"$freeze_log" 2>"$run_dir/local-trial-effect-freeze.stderr" || {
      cat "$run_dir/local-trial-effect-freeze.stderr" >&2
      fail local_trial_effects EFFECT_FREEZE_FAILED
    }
  python3 - "$freeze_log" <<'PY' || fail local_trial_effects EFFECT_FREEZE_JSON_OR_BUDGET_INVALID
import json
import sys

data = json.load(open(sys.argv[1], encoding="utf-8"))
expected = {
    "scheduled_harvest_first_pass": (100, 20, 0, 0),
    "scheduled_enrichment_first_pass": (0, 0, 35, 0),
    "scheduled_second_pass_harvest": (60, 20, 0, 0),
    "scheduled_second_pass_enrichment": (0, 0, 15, 0),
}
if data.get("spend_cap_usd") is not None:
    raise SystemExit("phase=effect_freeze|result=FAIL|code=unexpected_hard_spend_cap")
for phase, caps in expected.items():
    spec = data.get("phase_budgets", {}).get(phase, {})
    actual = (
        spec.get("max_web_requests"),
        spec.get("max_web_requests_per_host"),
        spec.get("max_openai_calls"),
        spec.get("max_cloudflare_calls"),
    )
    if actual != caps:
        raise SystemExit(f"phase=effect_freeze|result=FAIL|code={phase}_budget_mismatch")
print(
    "phase=local_trial_effect_freeze|result=PASS|stdout=json|"
    "budget=first_web_100_20_openai_35_second_web_60_20_openai_15|"
    "cloudflare_calls=0|hard_spend_cap=none"
)
PY
  chmod 600 "$freeze_log" "$run_dir/local-trial-effect-freeze.stderr"
  evidence_stamp="$(date -u +%Y%m%dT%H%M%SZ)-$suffix"
  cp -- "$trial_prepare_log" "$EVIDENCE_DIR/trial-readiness-prepare-$evidence_stamp.log"
  cp -- "$readiness_log" "$EVIDENCE_DIR/trial-readiness-$evidence_stamp.log"
  cp -- "$freeze_log" "$EVIDENCE_DIR/trial-effect-freeze-$evidence_stamp.json"
  cp -- "$EVIDENCE_DIR/selector.json" "$EVIDENCE_DIR/trial-selector-$evidence_stamp.json"
  cp -- "$run_dir/selector-before-local-repair.json" "$EVIDENCE_DIR/selector-before-local-repair-$evidence_stamp.json"
  cp -- "$run_dir/selector-after-local-repair.json" "$EVIDENCE_DIR/selector-after-local-repair-$evidence_stamp.json"
  cp -- "$run_dir/profile-fixture-provenance.json" "$EVIDENCE_DIR/profile-fixture-provenance-$evidence_stamp.json"
  cp -- "$run_dir/seed.log" "$EVIDENCE_DIR/snapshot-seed-$evidence_stamp.log"
  chmod 600 "$EVIDENCE_DIR/trial-readiness-prepare-$evidence_stamp.log" \
    "$EVIDENCE_DIR/trial-readiness-$evidence_stamp.log" \
    "$EVIDENCE_DIR/trial-effect-freeze-$evidence_stamp.json" \
    "$EVIDENCE_DIR/trial-selector-$evidence_stamp.json" \
    "$EVIDENCE_DIR/selector-before-local-repair-$evidence_stamp.json" \
    "$EVIDENCE_DIR/selector-after-local-repair-$evidence_stamp.json" \
    "$EVIDENCE_DIR/profile-fixture-provenance-$evidence_stamp.json" \
    "$EVIDENCE_DIR/snapshot-seed-$evidence_stamp.log"
  cat "$readiness_log"
  cat "$freeze_log"
  printf 'phase=fg2_real_schedule_preflight|result=COMPLETE_COHORT_READY_FOR_NEW_AUTHORIZATION|external_http=0|provider_calls=0|pro_writes=0|local_pg17_status_only_repair=true|trial_state_sha256=%s|selector_sha256=%s|evidence=%s/trial-readiness-%s.log\n' \
    "$trial_readiness_sha256" "$SNAPSHOT_SELECTOR_SHA256" "$EVIDENCE_DIR" "$evidence_stamp"
  exit 0
fi

printf 'phase=fg2_current_snapshot_selector_runner|result=PASS|network=internal_only|external_http=0|provider_calls=0|snapshot_sha256=%s|selector_artifact=%s/selector.json\n' "$SNAPSHOT_SHA256" "$EVIDENCE_DIR"

if [[ "${FG2_SCHEDULE_VARIABLE_PREFLIGHT:-0}" == '1' ]]; then
  # shellcheck source=schedule_variable_rehearsal.inc.sh
  source "$ROOT/tests/fg2_full_pipeline_pg17/schedule_variable_rehearsal.inc.sh"
  run_schedule_variable_rehearsal
fi

if [[ "${FG2_OFFLINE_FULL_REHEARSAL:-0}" == '1' ]]; then
  if [[ "${FG2_SCHEDULE_VARIABLE_PREFLIGHT:-0}" == '1' ]]; then
    # The real schedule entrypoint records last_harvest_at for a blocked
    # scheduled attempt. Restore the disposable fixture from the exact source
    # snapshot before the independent two-pass replay; do not force selector
    # fields or carry test-phase writes between scenarios.
    restore_snapshot_fixture_before_offline_replay
  fi
  # All application processes run inside the existing --internal PG17 network.
  # Web and provider boundaries are synthetic, explicitly loopback-only, and
  # cannot reach Pro or public providers.
  # shellcheck source=offline_current_snapshot_rehearsal.inc.sh
  source "$ROOT/tests/fg2_full_pipeline_pg17/offline_current_snapshot_rehearsal.inc.sh"
  run_current_snapshot_offline_rehearsal
fi

if [[ "${FG2_REAL_SERVICE_REHEARSAL:-0}" == '1' ]]; then
  # The opt-in path checks the exact approved effect digests before it creates
  # a bridge egress network. Default selection and staging probes remain
  # internal-only and perform no public HTTP or provider calls.
  # shellcheck source=real_service_rehearsal.inc.sh
  source "$ROOT/tests/fg2_full_pipeline_pg17/real_service_rehearsal.inc.sh"
  run_real_service_rehearsal
fi
