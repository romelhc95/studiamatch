#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
FIXTURE="$ROOT/tests/fg2_full_pipeline_pg17"
readonly ROOT FIXTURE
readonly PG_IMAGE='postgres:17'
readonly PGRST_IMAGE='postgrest/postgrest:v13.0.7'
readonly APP_IMAGE="${FG2_FIXTURE_APP_IMAGE:-studiamatch-h3req1:20261009-v3}"
readonly PG_IMAGE_ID='sha256:d74eeac9a635390a49bc21bd49fccd973de707e2a53a76ac49b552b8712ec46f'
readonly PGRST_IMAGE_ID='sha256:0a46780309a604cdc8b56c776c6e5e15788ce58174d709e40459ab5a2d44d228'
readonly APP_IMAGE_ID="${FG2_FIXTURE_APP_IMAGE_ID:-sha256:5a1c95a749ec56d332265bc161c3d0b9da497d31349911d4f19abfeacc12ca63}"
readonly DATABASE='fg2_full_pipeline_fixture'

suffix="$(od -An -N4 -tx1 /dev/urandom | tr -d ' \n')"
net="fg2-full-${suffix}-net"
pg="fg2-full-${suffix}-pg17"
pgrst="fg2-full-${suffix}-postgrest"
out="$(mktemp -d /tmp/fg2-full-pg17.XXXXXX)"
run_dir="$out/run"
mkdir "$run_dir"
chmod 711 "$out"
chmod 1777 "$run_dir"
jwt_secret="$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')"
pg_password="$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')"
fixture_publishable_key="sb_publishable_$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')"
fixture_secret_key="sb_secret_$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')"
source_sha="${FG2_FIXTURE_SOURCE_SHA:-467406edcb1ea70ada36036c73d024110ed4a5a5}"
if [[ ! "$source_sha" =~ ^[0-9a-f]{40}$ ]]; then
  printf 'phase=fixture_configuration|result=FAIL|code=invalid_source_sha\n' >&2
  exit 2
fi
manifest="$run_dir/fg2-cohort-manifest.json"
events="$run_dir/fg2-http-events.jsonl"
touch "$manifest" "$events"
chmod 666 "$manifest" "$events"
alias_config_dir="$run_dir/config"
mkdir -m 755 "$alias_config_dir"
cp -- "$ROOT/config/fg2_scheduled_alias_decisions.json" \
  "$alias_config_dir/fg2_scheduled_alias_decisions.json"
chmod 644 "$alias_config_dir/fg2_scheduled_alias_decisions.json"

net_id=''
pg_id=''
pgrst_id=''

fail() {
  printf 'phase=%s|result=FAIL|code=%s\n' "$1" "$2"
  exit 2
}

assert_sitemap_migration_pin() {
  local migration="$1" expected="$2" actual
  actual="$(sha256sum "$ROOT/db/migrations/${migration}.sql" | awk '{print $1}')"
  [[ "$actual" == "$expected" ]] || fail sitemap_migration_pin "${migration}_sha256_mismatch"
}
assert_sitemap_migration_pin '20261208_fg2_sitemap_window' '9218d9ebf351c4150d532111399e3264179101635d38cc6ff45e4a781f1c2530'
assert_sitemap_migration_pin '20261208_fg2_sitemap_pending_receipt' '169b3a4e0132bdd83c902db4f8746a4b0fe4df341812106497d138dbeeda339f'

cleanup_fixture_output() {
  local out="$1" run_dir="$2" original_status="$3" app_image="$4" expected_image_id="$5"
  local real_out budget_dir actual_image_id app_user

  if (( original_status != 0 )); then
    printf 'phase=fixture_diagnostics|result=RETAINED|path=%s\n' "$out"
    return 0
  fi

  if [[ "$out" != /tmp/fg2-full-pg17.* || "$run_dir" != "$out/run" || -L "$out" || ! -d "$out" || -L "$run_dir" || ! -d "$run_dir" ]]; then
    printf 'phase=fixture_cleanup|result=FAIL|code=unsafe_output_path\n' >&2
    return 1
  fi
  if ! real_out="$(realpath -e -- "$out")" || [[ "$real_out" != "$out" ]]; then
    printf 'phase=fixture_cleanup|result=FAIL|code=output_path_not_canonical\n' >&2
    return 1
  fi

  budget_dir="$run_dir/fg2-provider-budget"
  if [[ -L "$budget_dir" ]]; then
    printf 'phase=fixture_cleanup|result=FAIL|code=provider_budget_symlink_rejected\n' >&2
    return 1
  fi
  if [[ -e "$budget_dir" ]]; then
    if [[ ! -d "$budget_dir" ]]; then
      printf 'phase=fixture_cleanup|result=FAIL|code=provider_budget_not_directory\n' >&2
      return 1
    fi
    if ! actual_image_id="$(docker image inspect --format '{{.Id}}' "$app_image" 2>/dev/null)" \
      || [[ "$actual_image_id" != "$expected_image_id" ]]; then
      printf 'phase=fixture_cleanup|result=FAIL|code=app_image_pin_mismatch\n' >&2
      return 1
    fi
    if ! app_user="$(docker image inspect --format '{{.Config.User}}' "$app_image" 2>/dev/null)" \
      || [[ "$app_user" != '1000:1000' ]]; then
      printf 'phase=fixture_cleanup|result=FAIL|code=app_cleanup_uid_mismatch\n' >&2
      return 1
    fi
    if ! docker run --pull=never --rm --network none --read-only --user "$app_user" \
      --mount "type=bind,src=$run_dir,dst=/cleanup" "$app_image" /bin/sh -ceu \
      'test "$(id -u):$(id -g)" = "1000:1000"; test -d /cleanup/fg2-provider-budget; test ! -L /cleanup/fg2-provider-budget; rm -rf -- /cleanup/fg2-provider-budget; test ! -e /cleanup/fg2-provider-budget; test ! -L /cleanup/fg2-provider-budget'; then
      printf 'phase=fixture_cleanup|result=FAIL|code=provider_budget_cleanup_failed\n' >&2
      return 1
    fi
    if [[ -e "$budget_dir" || -L "$budget_dir" ]]; then
      printf 'phase=fixture_cleanup|result=FAIL|code=provider_budget_remains\n' >&2
      return 1
    fi
  fi

  if ! rm -rf -- "$out" || [[ -e "$out" || -L "$out" ]]; then
    printf 'phase=fixture_cleanup|result=FAIL|code=output_cleanup_failed\n' >&2
    return 1
  fi
  printf 'phase=fixture_cleanup|result=PASS|budget=removed_as_uid_1000|output=removed|scope=/tmp/fg2-full-pg17\n'
}

cleanup_and_exit() {
  local status="$1" out="$2" run_dir="$3" app_image="$4" app_image_id="$5" cleanup_status=0
  cleanup_fixture_output "$out" "$run_dir" "$status" "$app_image" "$app_image_id" || cleanup_status=$?
  if (( status == 0 && cleanup_status != 0 )); then
    status="$cleanup_status"
  fi
  if (( status != 0 )) && [[ -e "$out" || -L "$out" ]]; then
    printf 'phase=fixture_diagnostics|result=RETAINED|path=%s\n' "$out"
  fi
  exit "$status"
}

run_cleanup_trap_case() {
  local out="$1" run_dir="$2" requested_status="$3" app_image="$4" app_image_id="$5" result=0
  (
    local test_out="$out" test_run_dir="$run_dir" test_app_image="$app_image" test_app_image_id="$app_image_id"
    trap 'status=$?; trap - EXIT; cleanup_and_exit "$status" "$test_out" "$test_run_dir" "$test_app_image" "$test_app_image_id"' EXIT
    exit "$requested_status"
  ) || result=$?
  return "$result"
}

test_cleanup_ownership_and_traps() {
  local control_dir success_out success_run failure_out failure_run symlink_out symlink_run target
  local suffix app_image_id actual_image_id app_user result nonowner_log
  control_dir="$(mktemp -d /tmp/fg2-cleanup-control.XXXXXX)"
  suffix="${control_dir##*.}"
  success_out="$(mktemp -d /tmp/fg2-full-pg17.cleanup-success.XXXXXX)"
  success_run="$success_out/run"
  failure_out="$(mktemp -d /tmp/fg2-full-pg17.cleanup-failure.XXXXXX)"
  failure_run="$failure_out/run"
  symlink_out="$(mktemp -d /tmp/fg2-full-pg17.cleanup-symlink.XXXXXX)"
  symlink_run="$symlink_out/run"
  target="$control_dir/external-target"
  nonowner_log="$control_dir/nonowner.log"
  printf 'keep-%s\n' "$suffix" >"$control_dir/sentinel"
  mkdir "$success_run" "$failure_run" "$symlink_run" "$target"
  chmod 711 "$success_out" "$failure_out" "$symlink_out"
  chmod 1777 "$success_run" "$failure_run" "$symlink_run"
  printf 'diagnostic evidence\n' >"$failure_out/evidence.txt"
  printf 'outside sentinel\n' >"$target/preserve.txt"

  actual_image_id="$(docker image inspect --format '{{.Id}}' "$APP_IMAGE")"
  app_image_id="$APP_IMAGE_ID"
  app_user="$(docker image inspect --format '{{.Config.User}}' "$APP_IMAGE")"
  [[ "$actual_image_id" == "$app_image_id" && "$app_user" == '1000:1000' ]] || return 1

  docker run --pull=never --rm --network none --read-only --user 1000:1000 \
    --mount "type=bind,src=$success_run,dst=/runner" "$APP_IMAGE" /bin/sh -ceu \
    'mkdir -m700 /runner/fg2-provider-budget; printf state >/runner/fg2-provider-budget/state'
  if docker run --pull=never --rm --network none --read-only --user 1001:1001 \
    --mount "type=bind,src=$success_run,dst=/runner" "$APP_IMAGE" /bin/sh -ceu \
    'rm -rf -- /runner/fg2-provider-budget' >"$nonowner_log" 2>&1; then
    printf 'phase=fixture_cleanup_regression|result=FAIL|code=nonowner_unexpectedly_removed_budget\n' >&2
    return 1
  fi
  [[ -d "$success_run/fg2-provider-budget" ]] || return 1
  run_cleanup_trap_case "$success_out" "$success_run" 0 "$APP_IMAGE" "$APP_IMAGE_ID" || return 1
  [[ ! -e "$success_out" && ! -L "$success_out" ]] || return 1

  docker run --pull=never --rm --network none --read-only --user 1000:1000 \
    --mount "type=bind,src=$failure_run,dst=/runner" "$APP_IMAGE" /bin/sh -ceu \
    'mkdir -m700 /runner/fg2-provider-budget; printf state >/runner/fg2-provider-budget/state'
  result=0
  run_cleanup_trap_case "$failure_out" "$failure_run" 23 "$APP_IMAGE" "$APP_IMAGE_ID" || result=$?
  [[ "$result" == 23 && -f "$failure_out/evidence.txt" ]] || return 1
  docker run --pull=never --rm --network none --read-only --user 1000:1000 \
    --mount "type=bind,src=$failure_run,dst=/runner,readonly" "$APP_IMAGE" /bin/sh -ceu \
    'test "$(cat /runner/fg2-provider-budget/state)" = state'
  cleanup_fixture_output "$failure_out" "$failure_run" 0 "$APP_IMAGE" "$APP_IMAGE_ID" >/dev/null || return 1

  ln -s "$target" "$symlink_run/fg2-provider-budget"
  result=0
  run_cleanup_trap_case "$symlink_out" "$symlink_run" 0 "$APP_IMAGE" "$APP_IMAGE_ID" || result=$?
  [[ "$result" == 1 && -f "$target/preserve.txt" && -L "$symlink_run/fg2-provider-budget" ]] || return 1
  rm -f -- "$symlink_run/fg2-provider-budget"
  rm -rf -- "$symlink_out"
  [[ -f "$control_dir/sentinel" && "$(cat "$control_dir/sentinel")" == "keep-$suffix" ]] || return 1
  rm -rf -- "$control_dir"
  printf 'phase=fixture_cleanup_regression|result=PASS|success_trap=removed|failure_trap=preserved_exit_23|nonowner=denied|symlink_target=preserved|external_sentinel=preserved\n'
}

artifact_sha256() {
  local output digest
  if ! output="$(sha256sum -- "$1" 2>/dev/null)"; then return 1; fi
  digest="${output%% *}"
  [[ "$digest" =~ ^[0-9a-f]{64}$ ]] || return 1
  printf '%s' "$digest"
}

artifact_base64() {
  local encoded
  if ! encoded="$(base64 -w0 -- "$1" 2>/dev/null)"; then return 1; fi
  [[ -n "$encoded" && "$encoded" =~ ^[A-Za-z0-9+/]+={0,2}$ ]] || return 1
  printf '%s' "$encoded"
}

noop_manifest_digest_from_log() {
  local digest
  digest="$(sed -nE 's/^phase=approved_refresh_manifest_read\|result=PASS\|cohort_entries=0\|processed_discovery=1\|manifest_mode=0600\|manifest_sha256=([0-9a-f]{64})$/\1/p' "$1")"
  [[ "$digest" =~ ^[0-9a-f]{64}$ ]] || return 1
  printf '%s' "$digest"
}

noop_manifest_validator="$out/verify_noop_manifest.py"
cat >"$noop_manifest_validator" <<'PY'
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

def reject(code):
    print(f"phase=approved_refresh_manifest_read|result=FAIL|code={code}", file=sys.stderr)
    raise SystemExit(2)

try:
    cohort_path = Path(sys.argv[1])
    raw = cohort_path.read_bytes()
    mode = stat.S_IMODE(cohort_path.stat().st_mode)
except OSError as exc:
    reject(f"manifest_unreadable_errno_{exc.errno}")
try:
    manifest = json.loads(raw)
except (UnicodeDecodeError, json.JSONDecodeError):
    reject("manifest_invalid_json")
digest = hashlib.sha256(raw).hexdigest()
if not re.fullmatch(r"[0-9a-f]{64}", digest):
    reject("manifest_invalid_sha256")
rows = manifest.get("discovery_rows") if isinstance(manifest, dict) else None
if (
    not isinstance(manifest, dict)
    or manifest.get("schema_version") != 1
    or manifest.get("run_id") != os.environ["FG2_EXPECTED_MANIFEST_RUN_ID"]
    or manifest.get("source_sha") != os.environ["FG2_EXPECTED_MANIFEST_SOURCE_SHA"]
    or manifest.get("entries") != []
    or not isinstance(rows, list)
    or len(rows) != 1
    or not isinstance(rows[0], dict)
    or rows[0].get("initial_status") != "processed"
    or rows[0].get("kind") != "refresh_existing"
    or mode != 0o600
):
    reject("empty_cohort_contract_mismatch")
print(f"phase=approved_refresh_manifest_read|result=PASS|cohort_entries=0|processed_discovery=1|manifest_mode=0600|manifest_sha256={digest}")
PY
chmod 0644 "$noop_manifest_validator"
noop_invalid_digest_log="$out/noop_invalid_digest.log"
printf '%s\n' 'phase=approved_refresh_manifest_read|result=PASS|cohort_entries=0|processed_discovery=1|manifest_mode=0600|manifest_sha256=invalid' >"$noop_invalid_digest_log"
if noop_manifest_digest_from_log "$noop_invalid_digest_log" >/dev/null; then
  fail approved_refresh_manifest_digest INVALID_DIGEST_ACCEPTED
fi
: >"$noop_invalid_digest_log"
if noop_manifest_digest_from_log "$noop_invalid_digest_log" >/dev/null; then
  fail approved_refresh_manifest_digest EMPTY_DIGEST_ACCEPTED
fi
printf 'phase=approved_refresh_manifest_digest|result=PASS|invalid=fail_closed|empty=fail_closed\n'

cleanup() {
  local status=$?
  trap - EXIT
  local containers=()
  [[ -n "$pgrst_id" ]] && containers+=("$pgrst_id")
  [[ -n "$pg_id" ]] && containers+=("$pg_id")
  if ((${#containers[@]})); then docker rm -f "${containers[@]}" >/dev/null 2>&1 || true; fi
  [[ -n "$net_id" ]] && docker network rm "$net_id" >/dev/null 2>&1 || true
  cleanup_and_exit "$status" "$out" "$run_dir" "$APP_IMAGE" "$APP_IMAGE_ID"
}
trap cleanup EXIT

images=("$PG_IMAGE" "$PGRST_IMAGE" "$APP_IMAGE")
expected_image_ids=("$PG_IMAGE_ID" "$PGRST_IMAGE_ID" "$APP_IMAGE_ID")
for index in 0 1 2; do
  image="${images[$index]}"
  expected="${expected_image_ids[$index]}"
  if ! inspect_output="$(docker image inspect --format '{{.Id}}' "$image" 2>&1)"; then
    inspect_error="$(printf '%s' "$inspect_output" | tr '[:upper:]' '[:lower:]')"
    if [[ "$inspect_error" == *'no such image'* || "$inspect_error" == *'image not found'* ]]; then
      fail preflight IMAGE_PIN_NOT_AVAILABLE
    elif [[ "$inspect_error" == *'permission denied'* || "$inspect_error" == *'cannot connect to the docker daemon'* ]]; then
      fail preflight DOCKER_SOCKET_ACCESS_DENIED
    else
      fail preflight DOCKER_IMAGE_INSPECT_FAILED
    fi
  fi
  actual="$inspect_output"
  [[ "$actual" == "$expected" ]] || fail preflight IMAGE_PIN_MISMATCH
done
test_cleanup_ownership_and_traps || fail fixture_cleanup_regression CLEANUP_CONTRACT_FAILED
for name in "$net" "$pg" "$pgrst"; do
  if docker network inspect "$name" >/dev/null 2>&1 || docker container inspect "$name" >/dev/null 2>&1; then
    fail preflight RANDOM_RESOURCE_COLLISION
  fi
done

net_id="$(docker network create --internal --driver bridge "$net")"
pg_id="$(docker run --pull=never --detach --name "$pg" --network "$net" --network-alias pg \
  --cpus 2 --memory 4g --tmpfs /var/lib/postgresql/data:rw,noexec,nosuid,size=2g \
  --env POSTGRES_DB="$DATABASE" --env POSTGRES_USER=postgres --env POSTGRES_PASSWORD="$pg_password" \
  --mount "type=bind,src=$ROOT/tests/sql/h3req1_pipeline_postgrest_pg17_setup_r1.sql,dst=/fixture/setup.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260430_intermediate_tables_ddl.sql,dst=/fixture/20260430_intermediate_tables_ddl.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260505_add_provider_tracking.sql,dst=/fixture/20260505_add_provider_tracking.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260808_fase10_8_atomic_cleansing_provenance.sql,dst=/fixture/20260808_fase10_8_atomic_cleansing_provenance.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260525_fase113_pro_rls_and_rpc_sync.sql,dst=/fixture/20260525_fase113_pro_rls_and_rpc_sync.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20261125152449_fg2_enrichment_modality_provenance.sql,dst=/fixture/20261125152449_fg2_enrichment_modality_provenance.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260825_h2_editorial_layer.sql,dst=/fixture/20260825_h2_editorial_layer.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260825_h2_editorial_layer_grants_fix.sql,dst=/fixture/20260825_h2_editorial_layer_grants_fix.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260825_h2_editorial_layer_start_date_view_fix.sql,dst=/fixture/20260825_h2_editorial_layer_start_date_view_fix.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260825_h2_editorial_layer_allowlist_fix.sql,dst=/fixture/20260825_h2_editorial_layer_allowlist_fix.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260826_h2_editorial_layer_forward_fix.sql,dst=/fixture/20260826_h2_editorial_layer_forward_fix.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260826_h2_security_advisor_remediation.sql,dst=/fixture/20260826_h2_security_advisor_remediation.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260826_h2_seed_editorial_field_definitions.sql,dst=/fixture/20260826_h2_seed_editorial_field_definitions.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260826_h2_public_effective_view_public_fields_fix.sql,dst=/fixture/20260826_h2_public_effective_view_public_fields_fix.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260827_h2_pro_expand_schema_compat.sql,dst=/fixture/20260827_h2_pro_expand_schema_compat.sql,readonly" \
  --mount "type=bind,src=$FIXTURE/fixture_schema.sql,dst=/fixture/fixture_schema.sql,readonly" \
  --mount "type=bind,src=$FIXTURE/seed_profiles.sql,dst=/fixture/seed_profiles.sql,readonly" \
  --mount "type=bind,src=$FIXTURE/seed_admin.sql,dst=/fixture/seed_admin.sql,readonly" \
  --mount "type=bind,src=$FIXTURE/assert_state.sql,dst=/fixture/assert_state.sql,readonly" \
  --mount "type=bind,src=$FIXTURE/prepare_refresh.sql,dst=/fixture/prepare_refresh.sql,readonly" \
  --mount "type=bind,src=$FIXTURE/prepare_post272_recovery.sql,dst=/fixture/prepare_post272_recovery.sql,readonly" \
  --mount "type=bind,src=$FIXTURE/seed_scheduled_alias_decision.sql,dst=/fixture/seed_scheduled_alias_decision.sql,readonly" \
  --mount "type=bind,src=$FIXTURE/assert_scheduled_alias_postflight.sql,dst=/fixture/assert_scheduled_alias_postflight.sql,readonly" \
  --mount "type=bind,src=$FIXTURE/assert_scheduled_alias_continuation_postflight.sql,dst=/fixture/assert_scheduled_alias_continuation_postflight.sql,readonly" \
  --mount "type=bind,src=$FIXTURE/assert_scheduled_alias_counts.sql,dst=/fixture/assert_scheduled_alias_counts.sql,readonly" \
  --mount "type=bind,src=$FIXTURE/assert_post272_recovery.sql,dst=/fixture/assert_post272_recovery.sql,readonly" \
  --mount "type=bind,src=$FIXTURE/assert_fill_only_recovery.sql,dst=/fixture/assert_fill_only_recovery.sql,readonly" \
  --mount "type=bind,src=$FIXTURE/inject_one_cleansing_failure.sql,dst=/fixture/inject_one_cleansing_failure.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260531_fase121_auto_generated.sql,dst=/fixture/20260531_fase121_auto_generated.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20261120120000_fg2_profile_onboarding_state.sql,dst=/fixture/20261120120000_fg2_profile_onboarding_state.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20261208_fg2_sitemap_pending_receipt.sql,dst=/fixture/20261208_fg2_sitemap_pending_receipt.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20261208_fg2_sitemap_window.sql,dst=/fixture/20261208_fg2_sitemap_window.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20261128000100_fg2_fill_only_recovery.sql,dst=/fixture/20261128000100_fg2_fill_only_recovery.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260828_h3_admin_auth.sql,dst=/fixture/20260828_h3_admin_auth.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260830_h3_expanded_contract.sql,dst=/fixture/20260830_h3_expanded_contract.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260828_h3_admin_course_queue_view.sql,dst=/fixture/20260828_h3_admin_course_queue_view.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260828_h3_admin_queue_rpc.sql,dst=/fixture/20260828_h3_admin_queue_rpc.sql,readonly" \
  --mount "type=bind,src=$ROOT/db/migrations/20260927_h3_admin_queue_facets_filter.sql,dst=/fixture/20260927_h3_admin_queue_facets_filter.sql,readonly" \
  "$PG_IMAGE")"

ready=0
for _ in $(seq 1 45); do
  # pg_isready can accept the temporary initialization server before
  # POSTGRES_DB has been created. Require a successful query on the target DB.
  if docker exec "$pg" psql -X -U postgres -d "$DATABASE" -Atqc 'SELECT 1' >/dev/null 2>&1; then ready=1; break; fi
  sleep 1
done
(( ready == 1 )) || fail pg17 PG17_READINESS_TIMEOUT
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/setup.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/20261125152449_fg2_enrichment_modality_provenance.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/fixture_schema.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/20260531_fase121_auto_generated.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/20261120120000_fg2_profile_onboarding_state.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/20261208_fg2_sitemap_pending_receipt.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/20261208_fg2_sitemap_window.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/20261128000100_fg2_fill_only_recovery.sql >/dev/null
if [[ "${FG2_291_SCHEDULED_REPLAY:-0}" != "1" ]]; then
  docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/seed_profiles.sql >/dev/null
else
  docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -c \
    "INSERT INTO auth.users (id, email) VALUES ('30000000-0000-0000-0000-000000000001', 'fixture-admin@fg2.invalid')" >/dev/null
fi
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/20260828_h3_admin_auth.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/20260830_h3_expanded_contract.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/20260828_h3_admin_course_queue_view.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/20260828_h3_admin_queue_rpc.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/20260927_h3_admin_queue_facets_filter.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/seed_admin.sql >/dev/null
printf 'phase=pg17_migrations_and_seed|result=PASS|postgres=17|admin_rpc=versioned\n'

pgrst_id="$(docker run --pull=never --detach --name "$pgrst" --network "$net" --network-alias postgrest \
  --cpus 1 --memory 1g --read-only --tmpfs /tmp:rw,noexec,nosuid,size=64m \
  --env PGRST_DB_URI="postgres://postgres:${pg_password}@pg:5432/${DATABASE}" \
  --env PGRST_DB_SCHEMAS=public --env PGRST_DB_ANON_ROLE=anon \
  --env PGRST_DB_EXTRA_SEARCH_PATH=public,extensions \
  --env PGRST_JWT_SECRET="$jwt_secret" --env PGRST_LOG_LEVEL=error \
  "$PGRST_IMAGE")"

common_docker_args=(
  --pull=never --rm --network "$net" --cpus 2 --memory 4g --shm-size 512m
  --read-only --tmpfs "/tmp:rw,noexec,nosuid,size=256m" --user 1000:1000 --workdir /workspace
  --env PYTHONDONTWRITEBYTECODE=1 --env PYTHON_DOTENV_DISABLED=1
  --env PYTHONPATH=/workspace/tests/fg2_full_pipeline_pg17:/workspace/scripts:/workspace
  --env PYTHONUNBUFFERED=1 --env SUPABASE_URL=http://postgrest:3000
  --env NEXT_PUBLIC_SUPABASE_URL=http://postgrest:3000
  --env FG2_FIXTURE_JWT_SECRET="$jwt_secret"
  --env FG2_FIXTURE_PUBLISHABLE_API_KEY="$fixture_publishable_key"
  --env FG2_FIXTURE_SECRET_API_KEY="$fixture_secret_key"
  --env FG2_FIXTURE_PROVIDER_ADAPTER=1
  --env FG2_FIXTURE_RESPONSE_FILE=/workspace/tests/fg2_full_pipeline_pg17/responses_initial.json
  --env FG2_FIXTURE_EVENT_LOG=/run/fg2-http-events.jsonl
  --env RUNNER_TEMP=/run
  --env GITHUB_EVENT_NAME=schedule --env GITHUB_REF=refs/heads/main
  --env GITHUB_SHA="$source_sha" --env GITHUB_RUN_ATTEMPT=1
  --env AUTOMATION_ENABLED=true --env PRODUCTION_WRITERS_PAUSED=false
  --env HTTP_PROXY= --env HTTPS_PROXY= --env ALL_PROXY= --env http_proxy= --env https_proxy= --env all_proxy=
  --env NO_PROXY='*' --env no_proxy='*'
  --mount "type=bind,src=$ROOT/scripts,dst=/workspace/scripts,readonly"
  --mount "type=bind,src=$ROOT/db,dst=/workspace/db,readonly"
  --mount "type=bind,src=$ROOT/tests,dst=/workspace/tests,readonly"
  --mount "type=bind,src=$ROOT/.github,dst=/workspace/.github,readonly"
  --mount "type=bind,src=$alias_config_dir,dst=/workspace/config,readonly"
  --mount "type=bind,src=$run_dir,dst=/run"
)
if [[ "${FG2_291_SCHEDULED_REPLAY:-0}" == "1" ]]; then
  : "${FG2_291_REPLAY_EVIDENCE_DIR:?set the read-only run #291 evidence directory}"
  [[ -d "$FG2_291_REPLAY_EVIDENCE_DIR" ]] || fail fg2_291_replay EVIDENCE_DIRECTORY_MISSING
  common_docker_args+=(--mount "type=bind,src=$FG2_291_REPLAY_EVIDENCE_DIR,dst=/replay,readonly")
fi
approved_docker_args=("${common_docker_args[@]}")
for index in "${!approved_docker_args[@]}"; do
  case "${approved_docker_args[$index]}" in
    GITHUB_EVENT_NAME=schedule) approved_docker_args[index]='GITHUB_EVENT_NAME=workflow_dispatch' ;;
    AUTOMATION_ENABLED=true) approved_docker_args[index]='AUTOMATION_ENABLED=false' ;;
  esac
done

# Reproduce the atomic-manifest UID boundary with the real writer. A different
# non-root consumer must be denied at 0600 and succeed only after the synthetic
# fixture artifact is explicitly exported as 0644, without changing its bytes.
manifest_uid_probe="$run_dir/fg2-manifest-uid-probe.json"
uid_producer_log="$out/manifest_uid_producer.log"
if ! docker run --pull=never --rm --interactive --network none --read-only --user 1000:1000 \
    --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace --env PYTHONPATH=/workspace \
    --mount "type=bind,src=$ROOT/scripts,dst=/workspace/scripts,readonly" \
    --mount "type=bind,src=$run_dir,dst=/case" \
    "$APP_IMAGE" /opt/venv/bin/python - >"$uid_producer_log" 2>&1 <<'PY'
import hashlib
import os
from pathlib import Path
from scripts.core.fg2_bounded_run import write_manifest_atomic

target = Path("/case/fg2-manifest-uid-probe.json")
first = {"fixture": "uid-transfer", "entries": []}
final = {"fixture": "uid-transfer", "entries": [{"id": "synthetic"}]}
write_manifest_atomic(target, first)
first_mode = target.stat().st_mode & 0o777
first_sha = hashlib.sha256(target.read_bytes()).hexdigest()
write_manifest_atomic(target, final)
final_mode = target.stat().st_mode & 0o777
final_sha = hashlib.sha256(target.read_bytes()).hexdigest()
if os.getuid() != 1000 or first_mode != 0o600 or final_mode != 0o600 or first_sha == final_sha:
    raise SystemExit("phase=manifest_uid_probe_producer|result=FAIL|code=unexpected_atomic_file_state")
print(f"phase=manifest_uid_probe_producer|result=PASS|uid=1000|first_mode=0600|final_mode=0600|first_sha256={first_sha}|final_sha256={final_sha}")
PY
then
  cat "$uid_producer_log"
  fail manifest_uid_probe PRODUCER_FAILED
fi
cat "$uid_producer_log"
uid_probe_sha="$(sed -nE 's/^phase=manifest_uid_probe_producer\|result=PASS\|uid=1000\|first_mode=0600\|final_mode=0600\|first_sha256=[0-9a-f]{64}\|final_sha256=([0-9a-f]{64})$/\1/p' "$uid_producer_log")"
[[ "$uid_probe_sha" =~ ^[0-9a-f]{64}$ ]] || fail manifest_uid_probe PRODUCER_DIGEST_MISSING
uid_denied_log="$out/manifest_uid_pre_export_denial.log"
if ! docker run --pull=never --rm --interactive --network none --read-only --user 1001:1001 \
    --mount "type=bind,src=$run_dir,dst=/case,readonly" \
    "$APP_IMAGE" /opt/venv/bin/python - >"$uid_denied_log" 2>&1 <<'PY'
from pathlib import Path

try:
    Path("/case/fg2-manifest-uid-probe.json").read_bytes()
except PermissionError:
    print("phase=manifest_uid_probe_pre_export|result=PASS|uid=1001|read=denied")
else:
    raise SystemExit("phase=manifest_uid_probe_pre_export|result=FAIL|code=private_file_readable")
PY
then
  cat "$uid_denied_log"
  fail manifest_uid_probe PRE_EXPORT_DENIAL_NOT_DEMONSTRATED
fi
grep -qx 'phase=manifest_uid_probe_pre_export|result=PASS|uid=1001|read=denied' "$uid_denied_log" \
  || { cat "$uid_denied_log"; fail manifest_uid_probe PRE_EXPORT_DENIAL_ASSERTION; }
cat "$uid_denied_log"
uid_export_log="$out/manifest_uid_export.log"
if ! docker run --pull=never --rm --interactive --network none --read-only --user 1000:1000 \
    --mount "type=bind,src=$run_dir,dst=/case" \
    "$APP_IMAGE" /opt/venv/bin/python - >"$uid_export_log" 2>&1 <<'PY'
import hashlib
import os
from pathlib import Path

target = Path("/case/fg2-manifest-uid-probe.json")
before = hashlib.sha256(target.read_bytes()).hexdigest()
target.chmod(0o644)
after = hashlib.sha256(target.read_bytes()).hexdigest()
if before != after or (target.stat().st_mode & 0o777) != 0o644:
    raise SystemExit("phase=manifest_uid_probe_export|result=FAIL|code=digest_or_mode_mismatch")
print(f"phase=manifest_uid_probe_export|result=PASS|uid={os.getuid()}|mode=0644|digest_preserved=true|sha256={after}")
PY
then
  cat "$uid_export_log"
  fail manifest_uid_probe EXPORT_FAILED
fi
grep -qx "phase=manifest_uid_probe_export|result=PASS|uid=1000|mode=0644|digest_preserved=true|sha256=$uid_probe_sha" "$uid_export_log" \
  || { cat "$uid_export_log"; fail manifest_uid_probe EXPORT_ASSERTION; }
cat "$uid_export_log"
uid_read_log="$out/manifest_uid_post_export_read.log"
if ! docker run --pull=never --rm --interactive --network none --read-only --user 1001:1001 \
    --mount "type=bind,src=$run_dir,dst=/case,readonly" --env FG2_EXPECTED_UID_PROBE_SHA256="$uid_probe_sha" \
    "$APP_IMAGE" /opt/venv/bin/python - >"$uid_read_log" 2>&1 <<'PY'
import hashlib
import os
from pathlib import Path
import stat

target = Path("/case/fg2-manifest-uid-probe.json")
raw = target.read_bytes()
digest = hashlib.sha256(raw).hexdigest()
if os.getuid() != 1001 or stat.S_IMODE(target.stat().st_mode) != 0o644 or digest != os.environ["FG2_EXPECTED_UID_PROBE_SHA256"]:
    raise SystemExit("phase=manifest_uid_probe_post_export|result=FAIL|code=reader_or_digest_mismatch")
print(f"phase=manifest_uid_probe_post_export|result=PASS|uid=1001|read=allowed|mode=0644|sha256={digest}")
PY
then
  cat "$uid_read_log"
  fail manifest_uid_probe POST_EXPORT_READ_FAILED
fi
grep -qx "phase=manifest_uid_probe_post_export|result=PASS|uid=1001|read=allowed|mode=0644|sha256=$uid_probe_sha" "$uid_read_log" \
  || { cat "$uid_read_log"; fail manifest_uid_probe POST_EXPORT_READ_ASSERTION; }
cat "$uid_read_log"
rm -f -- "$manifest_uid_probe"

# Exercise the versioned production control gate separately from the local
# synthetic writer run. No remote environment or flags are touched.
blocked_control_log="$out/production_control_paused.log"
docker run --pull=never --rm --network none --read-only \
  --tmpfs /tmp:rw,noexec,nosuid,size=32m \
  --mount "type=bind,src=$ROOT/.github,dst=/workspace/.github,readonly" \
  --env GITHUB_EVENT_NAME=schedule --env GITHUB_REF=refs/heads/main --env GITHUB_REF_NAME=main \
  --env AUTOMATION_ENABLED=false --env PRODUCTION_WRITERS_PAUSED=true \
  "$APP_IMAGE" /bin/bash -lc 'bash /workspace/.github/scripts/production_control_preflight.sh FG2-HARVEST' \
  >"$blocked_control_log" 2>&1 || fail production_control BLOCKED_SCHEDULE_PROBE_FAILED
grep -q 'allow_writer=false reason=automation_disabled' "$blocked_control_log" \
  || fail production_control PAUSED_SCHEDULE_NOT_BLOCKED
printf 'phase=production_control_paused_schedule|result=PASS|writer=blocked\n'

enabled_control_log="$out/production_control_enabled.log"
docker run --pull=never --rm --network none --read-only \
  --tmpfs /tmp:rw,noexec,nosuid,size=32m \
  --mount "type=bind,src=$ROOT/.github,dst=/workspace/.github,readonly" \
  --env GITHUB_EVENT_NAME=schedule --env GITHUB_REF=refs/heads/main --env GITHUB_REF_NAME=main \
  --env AUTOMATION_ENABLED=true --env PRODUCTION_WRITERS_PAUSED=false \
  "$APP_IMAGE" /bin/bash -lc 'for writer in FG2-HARVEST FG2-CLEANSING FG2-ENRICHMENT FG2-SYNC; do bash /workspace/.github/scripts/production_control_preflight.sh "$writer" --enforce || exit; done' \
  >"$enabled_control_log" 2>&1 || { tail -n 30 "$enabled_control_log"; fail production_control ENABLED_SCHEDULE_WRITERS_REJECTED; }
if grep -E 'allow_writer=false|blocked' "$enabled_control_log" >/dev/null; then
  fail production_control ENABLED_SCHEDULE_WRITER_BLOCKED
fi
printf 'phase=production_control_enabled_schedule|result=PASS|writers=4\n'

non_main_log="$out/production_control_non_main.log"
if docker run --pull=never --rm --network none --read-only \
    --tmpfs /tmp:rw,noexec,nosuid,size=32m \
    --mount "type=bind,src=$ROOT/.github,dst=/workspace/.github,readonly" \
    --env GITHUB_EVENT_NAME=schedule --env GITHUB_REF=refs/heads/certificacion --env GITHUB_REF_NAME=certificacion \
    --env AUTOMATION_ENABLED=true --env PRODUCTION_WRITERS_PAUSED=false \
    "$APP_IMAGE" /bin/bash -lc 'bash /workspace/.github/scripts/production_control_preflight.sh FG2-HARVEST --enforce' \
    >"$non_main_log" 2>&1; then
  fail production_control NON_MAIN_REF_WAS_ALLOWED
fi
grep -q 'reason=non_main_production_ref_blocked' "$non_main_log" \
  || fail production_control NON_MAIN_REF_REASON_MISMATCH
printf 'phase=production_control_non_main|result=PASS|writer=blocked\n'

run_cli() {
  local phase="$1" response_file="$2" run_id="$3"
  shift 3
  local log="$out/${phase}.log"
  if ! docker run "${common_docker_args[@]}" \
      --env GITHUB_RUN_ID="$run_id" \
      --env FG2_FIXTURE_RESPONSE_FILE="/workspace/tests/fg2_full_pipeline_pg17/$response_file" \
      "$APP_IMAGE" /opt/venv/bin/python /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py "$@" >"$log" 2>&1; then
    printf 'phase=%s|result=FAIL|diagnostic_log=%s\n' "$phase" "$log"
    tail -n 80 "$log"
    exit 2
  fi
  printf 'phase=%s|result=PASS\n' "$phase"
  if grep -E '^phase=(manifest_restore|admin_queue_rpc)\|' "$log"; then :; fi
}

run_master() {
  local phase="$1" response_file="$2" run_id="$3"
  local manifest_sha log="$out/${phase}.log"
  local crash_after_patch="${4:-0}" window_clock="${5:-current}"
  local institution_slug="${6:-}"
  local diagnostics_enabled="${7:-true}"
  local diagnostic_slugs="${8:-fg2-ssr-onboard,fg2-ambiguous}"
  local institution_args=()
  local fixture_trace_args=()
  local response_path="/workspace/tests/fg2_full_pipeline_pg17/$response_file"
  if [[ -n "$institution_slug" ]]; then
    institution_args+=(--institution-slug "$institution_slug")
    fixture_trace_args+=(--env FG2_FIXTURE_TRACE_FAILURE_FILE=/run/scheduled_alias_failure_diagnostics.jsonl)
    diagnostics_enabled=false
  fi
  if [[ "$phase" == "scheduled_alias_window_1" ]]; then
    fixture_trace_args+=(--env FG2_FIXTURE_TRACE_FAILURE_FILE=/run/scheduled_alias_window_1_failure_diagnostics.jsonl)
  fi
  if [[ "$response_file" == 'sitemap-windows-responses.json' ]]; then
    response_path="/run/$response_file"
  fi
  # A prior container exports this file as UID 1000 and mode 0644. The host
  # runner may have a different UID, so replace the directory entry instead
  # of trying to truncate a file it does not own. The sticky bit lets the
  # directory owner reset it without allowing unrelated users to unlink it.
  rm -f -- "$manifest"
  if ! docker run "${common_docker_args[@]}" \
      --env GITHUB_RUN_ID="$run_id" \
      --env FG2_FIXTURE_CRASH_AFTER_SITEMAP_PATCH="$crash_after_patch" \
      --env FG2_FIXTURE_SITEMAP_WINDOW_CLOCK="$window_clock" \
      --env FG2_FIXTURE_RESPONSE_FILE="$response_path" \
      --env FG2_PROFILE_DIAGNOSTICS_ENABLED="$diagnostics_enabled" \
      --env FG2_PROFILE_DIAGNOSTIC_SLUGS="$diagnostic_slugs" \
      --env FG2_PROFILE_DIAGNOSTIC_PERSIST_ENABLED=true \
      --env FG2_PROFILE_AUTO_ACTIVATE_VERIFIED=true \
      --env FG2_LOCAL_SCHEDULE_EXPORT_MANIFEST=/run/fg2-cohort-manifest.json \
      "${fixture_trace_args[@]}" \
      "$APP_IMAGE" /opt/venv/bin/python /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
      /workspace/scripts/core/master_orchestrator.py --limit 10 --max-urls 10 --skip-cleansing \
      --scheduled-cohort "${institution_args[@]}" \
      --cohort-manifest /run/fg2-cohort-manifest.json >"$log" 2>&1; then
    if [[ "$crash_after_patch" == "1" ]] && grep -q 'stage=harvester .*exit_code=79 ' "$log"; then
      printf 'phase=%s|result=PASS|expected=process_exit_after_patch\n' "$phase"
      return 0
    fi
    printf 'phase=%s|result=FAIL|diagnostic_log=%s\n' "$phase" "$log"
    tail -n 100 "$log"
    grep -E '"boundary":"postgrest_api"' "$events" | tail -n 20 || true
    if [[ -s "$run_dir/scheduled_alias_window_1_failure_diagnostics.jsonl" ]]; then
      cp -- "$run_dir/scheduled_alias_window_1_failure_diagnostics.jsonl" \
        "$out/scheduled_alias_window_1_failure_diagnostics.jsonl"
      cat "$run_dir/scheduled_alias_window_1_failure_diagnostics.jsonl"
    fi
    exit 2
  fi
  if [[ "$crash_after_patch" == "1" ]]; then
    fail "$phase" CRASH_DID_NOT_PROPAGATE
  fi
  if ! manifest_sha="$(artifact_sha256 "$manifest")"; then
    fail "$phase" MANIFEST_EXPORT_NOT_READABLE
  fi
  printf 'phase=%s|result=PASS|manifest_sha256=%s\n' "$phase" "$manifest_sha"
  grep -E '^phase=fg2_diagnostic\|' "$log" || true
}

prepare_approved_lot() {
  local phase="$1" run_id="$2" log
  log="$out/${phase}.log"
  rm -f -- "$run_dir/fg2-approved-lot.json"
  if ! docker run "${common_docker_args[@]}" \
      --env GITHUB_RUN_ID="$run_id" \
      --env FG2_FIXTURE_RESPONSE_FILE=/workspace/tests/fg2_full_pipeline_pg17/responses_refresh.json \
      "$APP_IMAGE" /opt/venv/bin/python /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
      /workspace/tests/fg2_full_pipeline_pg17/prepare_approved_lot.py >"$log" 2>&1; then
    printf 'phase=%s|result=FAIL|diagnostic_log=%s\n' "$phase" "$log"
    tail -n 60 "$log"
    exit 2
  fi
  grep -E '^phase=approved_lot_fixture\|' "$log"
}

run_approved_master() {
  local phase="$1" run_id="$2" expect_noop="${3:-false}"
  local response_file="${4:-responses_refresh.json}"
  local selection_mode="${5:-rotation_prefix}"
  local approved_reference="${6:-fixture-processed-refresh-existing-course}"
  local lot_file="${7:-$run_dir/fg2-approved-lot.json}"
  local lot_path
  local log="$out/${phase}.log"
  local cohort_path=/run/fg2-cohort-manifest.json
  local source_response_path
  if [[ "$response_file" == /run/* ]]; then
    source_response_path="$response_file"
  else
    source_response_path="/workspace/tests/fg2_full_pipeline_pg17/$response_file"
  fi
  lot_path="/run/$(basename "$lot_file")"
  local manifest_sha lot_sha lot_b64
  if ! lot_sha="$(artifact_sha256 "$lot_file")"; then
    fail "$phase" APPROVED_LOT_NOT_READABLE
  fi
  if ! lot_b64="$(artifact_base64 "$lot_file")"; then
    fail "$phase" APPROVED_LOT_NOT_ENCODABLE
  fi
  rm -f -- "$manifest"
  if docker run "${approved_docker_args[@]}" \
      --env GITHUB_RUN_ID="$run_id" \
      --env FG2_FIXTURE_RESPONSE_FILE="$source_response_path" \
      --env FG2_APPROVED_LOT_SELECTION="$selection_mode" \
      --env FG2_APPROVED_LOT_MANIFEST_B64="$lot_b64" \
      --env FG2_FIXTURE_EXPORT_MANIFEST=/run/fg2-cohort-manifest.json \
      "$APP_IMAGE" /opt/venv/bin/python /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
      /workspace/scripts/core/master_orchestrator.py --limit 10 --max-urls 10 --skip-cleansing \
      --controlled-first-run --cohort-manifest "$cohort_path" \
      --approved-lot-manifest "$lot_path" \
      --approved-lot-reference "$approved_reference" \
      --approved-lot-sha256 "$lot_sha" \
      --approved-lot-selection "$selection_mode" >"$log" 2>&1; then
    if [[ "$expect_noop" == true ]]; then
      fail "$phase" IDENTICAL_REFRESH_UNEXPECTEDLY_PRODUCED_A_COHORT
    fi
  else
    if [[ "$expect_noop" != true ]]; then
      printf 'phase=%s|result=FAIL|diagnostic_log=%s\n' "$phase" "$log"
      tail -n 100 "$log"
      grep -E '"boundary":"postgrest_api"' "$events" | tail -n 20 || true
      exit 2
    fi
    if ! grep -q 'Controlled first run produced no cohort rows; no downstream stage may run' "$log"; then
      printf 'phase=%s|result=FAIL|diagnostic_log=%s\n' "$phase" "$log"
      tail -n 80 "$log"
      fail "$phase" NOOP_DID_NOT_STOP_AT_EMPTY_COHORT_GUARD
    fi
  fi
  if [[ "$expect_noop" == true ]]; then
    local noop_manifest_log="$out/${phase}_manifest_read.log"
    if ! docker run --pull=never --rm --network none --read-only --user 1000:1000 \
        --mount "type=bind,src=$manifest,dst=/run/cohort.json,readonly" \
        --mount "type=bind,src=$noop_manifest_validator,dst=/workspace/verify_noop_manifest.py,readonly" \
        --env FG2_EXPECTED_MANIFEST_RUN_ID="$run_id" --env FG2_EXPECTED_MANIFEST_SOURCE_SHA="$source_sha" \
        "$APP_IMAGE" /opt/venv/bin/python /workspace/verify_noop_manifest.py /run/cohort.json \
        >"$noop_manifest_log" 2>&1
    then
      cat "$noop_manifest_log"
      fail "$phase" NOOP_MANIFEST_READ_OR_CONTRACT_FAILED
    fi
    if ! manifest_sha="$(noop_manifest_digest_from_log "$noop_manifest_log")"; then
      cat "$noop_manifest_log"
      fail "$phase" NOOP_MANIFEST_DIGEST_MISSING_OR_INVALID
    fi
    cat "$noop_manifest_log"
    printf 'phase=%s|result=PASS|expected=empty_cohort_guard|manifest_sha256=%s\n' "$phase" "$manifest_sha"

    local unreadable_manifest_log="$out/${phase}_manifest_unreadable.log"
    if docker run --pull=never --rm --network none --read-only --user 1001:1001 \
        --mount "type=bind,src=$manifest,dst=/run/cohort.json,readonly" \
        --mount "type=bind,src=$noop_manifest_validator,dst=/workspace/verify_noop_manifest.py,readonly" \
        --env FG2_EXPECTED_MANIFEST_RUN_ID="$run_id" --env FG2_EXPECTED_MANIFEST_SOURCE_SHA="$source_sha" \
        "$APP_IMAGE" /opt/venv/bin/python /workspace/verify_noop_manifest.py /run/cohort.json \
        >"$unreadable_manifest_log" 2>&1; then
      cat "$unreadable_manifest_log"
      fail "$phase" UNREADABLE_MANIFEST_WAS_ACCEPTED
    fi
    grep -qx 'phase=approved_refresh_manifest_read|result=FAIL|code=manifest_unreadable_errno_13' "$unreadable_manifest_log" \
      || { cat "$unreadable_manifest_log"; fail "$phase" UNREADABLE_MANIFEST_NOT_EXPLICIT; }
    printf 'phase=approved_refresh_manifest_negative|result=PASS|case=unreadable|code=manifest_unreadable_errno_13\n'

    local missing_manifest_log="$out/${phase}_manifest_missing.log"
    local missing_manifest_dir="$out/${phase}_missing_mount"
    mkdir -p "$missing_manifest_dir"
    chmod 0755 "$missing_manifest_dir"
    if docker run --pull=never --rm --network none --read-only --user 1000:1000 \
        --mount "type=bind,src=$missing_manifest_dir,dst=/run,readonly" \
        --mount "type=bind,src=$noop_manifest_validator,dst=/workspace/verify_noop_manifest.py,readonly" \
        --env FG2_EXPECTED_MANIFEST_RUN_ID="$run_id" --env FG2_EXPECTED_MANIFEST_SOURCE_SHA="$source_sha" \
        "$APP_IMAGE" /opt/venv/bin/python /workspace/verify_noop_manifest.py /run/cohort.json \
        >"$missing_manifest_log" 2>&1; then
      cat "$missing_manifest_log"
      fail "$phase" MISSING_MANIFEST_WAS_ACCEPTED
    fi
    grep -qx 'phase=approved_refresh_manifest_read|result=FAIL|code=manifest_unreadable_errno_2' "$missing_manifest_log" \
      || { cat "$missing_manifest_log"; fail "$phase" MISSING_MANIFEST_NOT_EXPLICIT; }
    printf 'phase=approved_refresh_manifest_negative|result=PASS|case=missing|code=manifest_unreadable_errno_2\n'
  else
    if ! manifest_sha="$(artifact_sha256 "$manifest")"; then
      fail "$phase" MANIFEST_EXPORT_NOT_READABLE
    fi
    printf 'phase=%s|result=PASS|manifest_sha256=%s\n' "$phase" "$manifest_sha"
  fi
}

run_worker() {
  local phase="$1" script="$2" run_id="$3" expected_result="${4:-success}" recovery_source="${5:-false}"
  local selection_mode="${6:-rotation_prefix}"
  local fixture_safe_public_origin="${7:-}"
  local manifest_sha manifest_b64 log
  local recovery_args=()
  local fixture_dns_args=()
  local worker_docker_args=("${common_docker_args[@]}")
  if [[ "${FG2_291_SCHEDULED_REPLAY:-0}" == "1" ]]; then
    for index in "${!worker_docker_args[@]}"; do
      if [[ "${worker_docker_args[$index]}" == "FG2_FIXTURE_RESPONSE_FILE="* ]]; then
        worker_docker_args[$index]='FG2_FIXTURE_RESPONSE_FILE=/run/fg2-291-responses-baseline.json'
      fi
    done
  fi
  if [[ "$recovery_source" == "true" ]]; then
    recovery_args+=(--env FG2_FIXTURE_RECOVERY_SOURCE=1)
  fi
  if [[ -n "$fixture_safe_public_origin" ]]; then
    fixture_dns_args+=(--env FG2_FIXTURE_SAFE_PUBLIC_ORIGIN="$fixture_safe_public_origin")
  fi
  if ! manifest_sha="$(artifact_sha256 "$manifest")"; then
    fail "$phase" MANIFEST_INPUT_NOT_READABLE
  fi
  if ! manifest_b64="$(artifact_base64 "$manifest")"; then
    fail "$phase" MANIFEST_INPUT_NOT_ENCODABLE
  fi
  log="$out/${phase}.log"
  if docker run "${worker_docker_args[@]}" \
      "${recovery_args[@]}" \
      "${fixture_dns_args[@]}" \
      --env GITHUB_RUN_ID="$run_id" \
      --env FG2_APPROVED_LOT_SELECTION="$selection_mode" \
      --env FG2_FIXTURE_MANIFEST_B64="$manifest_b64" \
      --env FG2_FIXTURE_MANIFEST_SHA256="$manifest_sha" \
      "$APP_IMAGE" /opt/venv/bin/python /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
      "/workspace/scripts/core/$script" --cohort-manifest /tmp/fg2-cohort-manifest.json \
      --cohort-manifest-sha256 "$manifest_sha" >"$log" 2>&1; then
    if [[ "$expected_result" == "failure" ]]; then
      fail "$phase" EXPECTED_FAILURE_RETURNED_SUCCESS
    fi
  else
    if [[ "$expected_result" != "failure" ]]; then
      printf 'phase=%s|result=FAIL|diagnostic_log=%s\n' "$phase" "$log"
      tail -n 100 "$log"
      exit 2
    fi
    printf 'phase=%s|result=PASS|expected=controlled_failure\n' "$phase"
    return 0
  fi
  if [[ "$expected_result" != "success" ]]; then
    fail "$phase" EXPECTED_FAILURE_DID_NOT_OCCUR
  fi
  printf 'phase=%s|result=PASS|manifest_sha256=%s\n' "$phase" "$manifest_sha"
  grep -E '^phase=manifest_restore\|' "$log" || true
}

run_worker_with_openai_http_fixture() {
  local phase="$1" script="$2" run_id="$3" provider_mode="${4:-success}" expected_result="${5:-success}" recovery_source="${6:-false}" provider_modality_mode="${7:-valid}"
  local selection_mode="${8:-rotation_prefix}"
  local replay_response_file="${9:-}"
  local provider_duration_mode="${10:-default}"
  local manifest_sha manifest_b64 log
  local provider_http_args=("${approved_docker_args[@]}")
  if [[ "$recovery_source" == "true" ]]; then
    provider_http_args+=(--env FG2_FIXTURE_RECOVERY_SOURCE=1)
  fi
  if [[ -n "$replay_response_file" ]]; then
    provider_http_args+=(--env FG2_FIXTURE_OPENAI_RESPONSE_FILE="$replay_response_file")
  fi
  if [[ "$provider_duration_mode" != "default" ]]; then
    provider_http_args+=(--env FG2_FIXTURE_PROVIDER_DURATION_MODE="$provider_duration_mode")
  fi
  if ! manifest_sha="$(artifact_sha256 "$manifest")"; then
    fail "$phase" MANIFEST_INPUT_NOT_READABLE
  fi
  if ! manifest_b64="$(artifact_base64 "$manifest")"; then
    fail "$phase" MANIFEST_INPUT_NOT_ENCODABLE
  fi
  log="$out/${phase}.log"
  for index in "${!provider_http_args[@]}"; do
    if [[ "${provider_http_args[index]}" == "FG2_FIXTURE_PROVIDER_ADAPTER=1" ]]; then
      provider_http_args[index]='FG2_FIXTURE_PROVIDER_ADAPTER=0'
    fi
  done
  if docker run "${provider_http_args[@]}" \
      --env GITHUB_RUN_ID="$run_id" \
      --env FG2_APPROVED_LOT_SELECTION="$selection_mode" \
      --env FG2_FIXTURE_PROVIDER_HTTP=1 \
      --env FG2_FIXTURE_PROVIDER_MODE="$provider_mode" \
      --env FG2_FIXTURE_PROVIDER_MODALITY_MODE="$provider_modality_mode" \
      --env FG2_REQUIRE_REAL_PROVIDER=true \
      --env OPENAI_API_KEY=synthetic-openai-key \
      --env CF_API_TOKEN=fixture-cf \
      --env CF_ACCOUNT_ID=synthetic-cloudflare-account \
      --env FG2_FIXTURE_MANIFEST_B64="$manifest_b64" \
      --env FG2_FIXTURE_MANIFEST_SHA256="$manifest_sha" \
      "$APP_IMAGE" /opt/venv/bin/python /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
      "/workspace/scripts/core/$script" --cohort-manifest /tmp/fg2-cohort-manifest.json \
      --cohort-manifest-sha256 "$manifest_sha" >"$log" 2>&1; then
    if [[ "$expected_result" == "failure" ]]; then
      fail "$phase" EXPECTED_FAILURE_RETURNED_SUCCESS
    fi
  else
    if [[ "$expected_result" != "failure" ]]; then
      printf 'phase=%s|result=FAIL|diagnostic_log=%s\n' "$phase" "$log"
      tail -n 100 "$log"
      exit 2
    fi
    printf 'phase=%s|result=PASS|expected=controlled_failure\n' "$phase"
    if grep -Eq 'synthetic-openai-key|fixture-cf|synthetic-cloudflare-account' "$log"; then
      fail "$phase" SYNTHETIC_PROVIDER_CREDENTIAL_LEAKED
    fi
    return 0
  fi
  if [[ "$expected_result" != "success" ]]; then
    fail "$phase" EXPECTED_FAILURE_DID_NOT_OCCUR
  fi
  printf 'phase=%s|result=PASS|manifest_sha256=%s\n' "$phase" "$manifest_sha"
  grep -E '^phase=manifest_restore\|' "$log" || true
}

assert_counts() {
  local staging="$1" cleansed="$2" enriched="$3" courses="$4"
  docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 \
    -c "SELECT set_config('fg2.fixture_expected_staging','$staging',false), set_config('fg2.fixture_expected_cleansed','$cleansed',false), set_config('fg2.fixture_expected_enriched','$enriched',false), set_config('fg2.fixture_expected_courses','$courses',false)" \
    -f /fixture/assert_state.sql >/dev/null
}

assert_scheduled_alias_counts() {
  local staging="$1" cleansed="$2" enriched="$3" courses="$4"
  docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 \
    -c "SELECT set_config('fg2.fixture_expected_staging','$staging',false), set_config('fg2.fixture_expected_cleansed','$cleansed',false), set_config('fg2.fixture_expected_enriched','$enriched',false), set_config('fg2.fixture_expected_courses','$courses',false)" \
    -f /fixture/assert_scheduled_alias_counts.sql >/dev/null
}

if [[ "${FG2_291_SCHEDULED_REPLAY:-0}" == "1" ]]; then
  # Reproduce the pinned schedule selection with a read-only product snapshot,
  # PG17/PostgREST, synthetic HTML, and the local-only sanitized exception trace.
  # shellcheck source=tests/fg2_full_pipeline_pg17/fg2_291_scheduled_replay.inc.sh
  source "$FIXTURE/fg2_291_scheduled_replay.inc.sh"
  printf 'phase=fg2_291_scheduled_replay|result=%s|network=internal_no_egress|pro_writes=0\n' "$FG2_291_REPLAY_RESULT"
  exit 0
fi

if [[ "${FG2_UTEC_REAL_IDENTITY_E2E:-0}" == "1" ]]; then
  # This opt-in replay binds the exact read-only snapshot and previously
  # captured public HTML/provider response supplied by the local operator.
  # It runs after the same PG17/PostgREST bootstrap as the normal suite.
  # shellcheck source=tests/fg2_full_pipeline_pg17/utec_real_identity_recovery.inc.sh
  source "$FIXTURE/utec_real_identity_recovery.inc.sh"
  printf 'phase=utec_real_identity_runner|result=PASS|network=internal_no_egress|pro=0\n'
  exit 0
fi

docker run --pull=never --rm --network "$net" --read-only --tmpfs /tmp:rw,noexec,nosuid,size=64m \
  --env SUPABASE_URL=http://postgrest:3000 --env FG2_FIXTURE_JWT_SECRET="$jwt_secret" \
  --env PYTHON_DOTENV_DISABLED=1 --env PYTHONDONTWRITEBYTECODE=1 \
  --mount "type=bind,src=$ROOT/tests,dst=/workspace/tests,readonly" \
  "$APP_IMAGE" /opt/venv/bin/python -c 'import requests,sys; r=requests.get("http://postgrest:3000/",timeout=3); sys.exit(0 if r.status_code == 200 else 1)' \
  >/dev/null 2>&1 || fail postgrest POSTGREST_NOT_READY
printf 'phase=postgrest_readiness|result=PASS|network=internal_no_egress\n'

if [[ "${FG2_SCHEDULED_ALIAS_DECISION_E2E:-0}" == "1" ]]; then
  if [[ "${FG2_291_SCHEDULED_REPLAY:-0}" == "1" \
     || "${FG2_UTEC_REAL_IDENTITY_E2E:-0}" == "1" \
     || "${FG2_CONFIG_ONLY_NATURAL_SCHEDULE_E2E:-0}" == "1" ]]; then
    fail scheduled_alias_decision mode_conflict
  fi

  # The negative uses the real schedule CLI with the v4 config empty. It must
  # reject the redirect before any row or downstream lineage changes.
  docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 \
    -f /fixture/seed_scheduled_alias_decision.sql >/dev/null
  docker run --pull=never --rm --network none --read-only --user 1000:1000 \
    --mount "type=bind,src=$alias_config_dir,dst=/workspace/config,readonly" \
    --entrypoint /opt/venv/bin/python "$APP_IMAGE" -c \
    'import json,pathlib; p=json.loads(pathlib.Path("/workspace/config/fg2_scheduled_alias_decisions.json").read_text()); assert p=={"schema_version":4,"decisions":[]}; print("phase=scheduled_alias_no_decision_setup|result=PASS|decisions=0")' \
    >"$out/scheduled_alias_no_decision_config.log" 2>&1 \
    || { cat "$out/scheduled_alias_no_decision_config.log"; fail scheduled_alias_no_decision CONFIG_NOT_EMPTY; }
  cat "$out/scheduled_alias_no_decision_config.log"

  alias_state_snapshot() {
    docker exec "$pg" psql -X -U postgres -d "$DATABASE" -At -v ON_ERROR_STOP=1 -c \
      "SELECT jsonb_build_object(
        'staging',(SELECT COALESCE(jsonb_agg(to_jsonb(s) ORDER BY s.id),'[]'::jsonb) FROM public.staging_raw s WHERE institution_id='25000000-0000-0000-0000-000000000001'),
        'cleansed',(SELECT COALESCE(jsonb_agg(to_jsonb(c) ORDER BY c.id),'[]'::jsonb) FROM public.cleansed_programs c WHERE institution_id='25000000-0000-0000-0000-000000000001'),
        'enriched',(SELECT COALESCE(jsonb_agg(to_jsonb(e) ORDER BY e.id),'[]'::jsonb) FROM public.enriched_programs e WHERE institution_id='25000000-0000-0000-0000-000000000001'),
        'courses',(SELECT COALESCE(jsonb_agg(to_jsonb(c) ORDER BY c.id),'[]'::jsonb) FROM public.courses c WHERE institution_id='25000000-0000-0000-0000-000000000001'),
        'editorial',(SELECT COALESCE(jsonb_agg(to_jsonb(e) ORDER BY e.course_id),'[]'::jsonb) FROM public.course_editorial_state e WHERE e.course_id IN ('75000000-0000-0000-0000-000000000001','75000000-0000-0000-0000-000000000002'))
      )::text"
  }
  alias_before_no_decision="$(alias_state_snapshot)"
  rm -f -- "$manifest"
  no_decision_trace="$run_dir/scheduled_alias_failure_diagnostics.jsonl"
  rm -f -- "$no_decision_trace"
  no_decision_log="$out/scheduled_alias_without_decision.log"
  if docker run "${common_docker_args[@]}" \
      --env GITHUB_RUN_ID=9000100 \
      --env FG2_FIXTURE_RESPONSE_FILE=/workspace/tests/fg2_full_pipeline_pg17/responses_scheduled_alias_no_decision.json \
      --env FG2_PROFILE_DIAGNOSTICS_ENABLED=false \
      --env FG2_FIXTURE_TRACE_FAILURE_FILE=/run/scheduled_alias_failure_diagnostics.jsonl \
      --env FG2_LOCAL_SCHEDULE_EXPORT_MANIFEST=/run/fg2-cohort-manifest.json \
      "$APP_IMAGE" /opt/venv/bin/python /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
      /workspace/scripts/core/master_orchestrator.py --limit 10 --max-urls 10 --skip-cleansing \
      --scheduled-cohort --cohort-manifest /run/fg2-cohort-manifest.json \
      >"$no_decision_log" 2>&1; then
    fail scheduled_alias_no_decision UNREVIEWED_REDIRECT_WAS_ACCEPTED
  fi
  if [[ ! -s "$no_decision_trace" ]] \
     || [[ "$(wc -l < "$no_decision_trace" | tr -d ' ')" != 1 ]] \
     || ! grep -Fxq 'staging_write|harvester_rejected|harvester_run_error|reason_code=unclassified_error_sha256_bbfcde9ce5face9c|cause_type=other|cause_table=unknown|cause_http=unknown' "$no_decision_trace"; then
    cat "$no_decision_trace" 2>/dev/null || true
    tail -n 80 "$no_decision_log"
    fail scheduled_alias_no_decision WRONG_FAIL_CLOSED_REASON
  fi
  cp -- "$no_decision_trace" "$out/scheduled_alias_failure_diagnostics.jsonl"
  cat "$no_decision_trace"
  alias_after_no_decision="$(alias_state_snapshot)"
  [[ "$alias_before_no_decision" == "$alias_after_no_decision" ]] \
    || fail scheduled_alias_no_decision DATABASE_STATE_CHANGED
  grep -F 'phase=fg2_selection' "$no_decision_log" >/dev/null \
    || grep -F 'FG2_SELECTION mode=rotation_prefix outcome=accepted' "$no_decision_log" >/dev/null \
    || fail scheduled_alias_no_decision NATURAL_SELECTOR_NOT_USED
  printf 'phase=scheduled_alias_no_decision|result=PASS|selector=scheduled_rotation|redirect=blocked|pipeline_rows_changed=0|public=0\n'

  # Construct a hypothetical, fixture-only v4 decision from the current
  # two-chain PG17 snapshot. This is never copied to product config or Pro.
  if ! docker run "${common_docker_args[@]}" --env GITHUB_RUN_ID=9000100 \
      "$APP_IMAGE" /opt/venv/bin/python \
      /workspace/tests/fg2_full_pipeline_pg17/build_scheduled_alias_decision.py \
      >"$out/scheduled_alias_decision_build.log" 2>&1; then
    tail -n 80 "$out/scheduled_alias_decision_build.log"
    fail scheduled_alias_decision decision_build_failed
  fi
  grep -F 'phase=scheduled_alias_decision|result=PASS' "$out/scheduled_alias_decision_build.log"
  cp -- "$run_dir/fg2_scheduled_alias_decisions.json" \
    "$alias_config_dir/fg2_scheduled_alias_decisions.json"
  chmod 644 "$alias_config_dir/fg2_scheduled_alias_decisions.json"

  # The failed no-decision attempt updates last_harvest_at. Move only the
  # fixture selector's as-of clock forward so ordinary schedule eligibility
  # is restored without filtering by institution slug or forcing selection.
  run_master scheduled_alias_window_1 responses_scheduled_alias.json 9000101 0 later '' false ''
  cp -- "$manifest" "$run_dir/scheduled_alias_manifest_window_1.json"
  docker run "${common_docker_args[@]}" --env GITHUB_RUN_ID=9000101 \
    "$APP_IMAGE" /opt/venv/bin/python \
    /workspace/tests/fg2_full_pipeline_pg17/verify_scheduled_alias_manifest.py \
    /run/scheduled_alias_manifest_window_1.json 9000101 \
    >"$out/scheduled_alias_manifest_window_1.log" 2>&1 \
    || { cat "$out/scheduled_alias_manifest_window_1.log"; fail scheduled_alias_window_1 manifest_invalid; }
  cat "$out/scheduled_alias_manifest_window_1.log"
  run_worker scheduled_alias_window_1_cleansing cleansing_worker.py 9000101
  assert_scheduled_alias_counts 11 9 2 2
  run_worker scheduled_alias_window_1_enrichment enrichment_worker.py 9000101
  assert_scheduled_alias_counts 11 9 9 2
  run_worker scheduled_alias_window_1_sync sync_vector_worker.py 9000101 success false rotation_prefix https://synthetic-alias.example
  assert_scheduled_alias_counts 11 9 9 9
  if ! docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 \
      -f /fixture/assert_scheduled_alias_postflight.sql \
      >"$out/scheduled_alias_window_1_postflight.log" 2>&1; then
    cat "$out/scheduled_alias_window_1_postflight.log"
    fail scheduled_alias_window_1 postflight_failed
  fi
  cat "$out/scheduled_alias_window_1_postflight.log"
  docker run "${common_docker_args[@]}" --env GITHUB_RUN_ID=9000101 \
    "$APP_IMAGE" /opt/venv/bin/python \
    /workspace/tests/fg2_full_pipeline_pg17/verify_scheduled_alias_admin.py \
    >"$out/scheduled_alias_window_1_admin.log" 2>&1 \
    || { cat "$out/scheduled_alias_window_1_admin.log"; fail scheduled_alias_window_1 admin_postflight_failed; }
  cat "$out/scheduled_alias_window_1_admin.log"

  # Sync must persist a post-Sync transition receipt while the second sitemap
  # detail remains in the same identity-bound window. The next natural run uses
  # a fresh run_id and validates the completed holder before resuming the other
  # detail on the same PG17 database.
  state_json="$run_dir/scheduled_alias_window_state_after_sync.json"
  if ! docker exec "$pg" psql -X -U postgres -d "$DATABASE" -At -v ON_ERROR_STOP=1 \
      -c "SELECT jsonb_build_object('id',id,'state',state)::text FROM public.fg2_sitemap_windows WHERE id='25000000-0000-0000-0000-000000000001'" \
      >"$state_json"; then
    fail scheduled_alias_transition state_read_failed
  fi
  if [[ ! -s "$state_json" ]]; then
    fail scheduled_alias_transition state_missing
  fi
  if ! docker run "${common_docker_args[@]}" --env GITHUB_RUN_ID=9000102 \
      "$APP_IMAGE" /opt/venv/bin/python \
      /workspace/tests/fg2_full_pipeline_pg17/verify_scheduled_alias_transition_state.py \
      /run/scheduled_alias_manifest_window_1.json /run/scheduled_alias_window_state_after_sync.json \
      >"$out/scheduled_alias_transition_state.log" 2>&1; then
    cat "$out/scheduled_alias_transition_state.log"
    fail scheduled_alias_transition state_invalid
  fi
  cat "$out/scheduled_alias_transition_state.log"

  run_master scheduled_alias_window_2 responses_scheduled_alias.json 9000102 0 later '' false '' 10
  cp -- "$manifest" "$run_dir/scheduled_alias_manifest_window_2.json"
  if ! grep -Fq 'FG2_SELECTION mode=rotation_prefix outcome=accepted' "$out/scheduled_alias_window_2.log"; then
    tail -n 80 "$out/scheduled_alias_window_2.log"
    fail scheduled_alias_window_2 NATURAL_SELECTOR_NOT_USED
  fi
  if ! docker run "${common_docker_args[@]}" --env GITHUB_RUN_ID=9000102 \
      "$APP_IMAGE" /opt/venv/bin/python \
      /workspace/tests/fg2_full_pipeline_pg17/verify_scheduled_alias_second_window_manifest.py \
      /run/scheduled_alias_manifest_window_2.json; then
    fail scheduled_alias_window_2 manifest_invalid
  fi
  run_worker scheduled_alias_window_2_cleansing cleansing_worker.py 9000102
  assert_scheduled_alias_counts 11 11 9 9
  run_worker scheduled_alias_window_2_enrichment enrichment_worker.py 9000102
  assert_scheduled_alias_counts 11 11 11 9
  run_worker scheduled_alias_window_2_sync sync_vector_worker.py 9000102 success false rotation_prefix https://synthetic-alias.example
  assert_scheduled_alias_counts 11 11 11 11
  if ! docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 \
      -f /fixture/assert_scheduled_alias_continuation_postflight.sql \
      >"$out/scheduled_alias_window_2_postflight.log" 2>&1; then
    cat "$out/scheduled_alias_window_2_postflight.log"
    fail scheduled_alias_window_2 postflight_failed
  fi
  cat "$out/scheduled_alias_window_2_postflight.log"
  if ! docker run "${common_docker_args[@]}" --env GITHUB_RUN_ID=9000102 \
      "$APP_IMAGE" /opt/venv/bin/python \
      /workspace/tests/fg2_full_pipeline_pg17/verify_scheduled_alias_second_window_admin.py \
      >"$out/scheduled_alias_window_2_admin.log" 2>&1; then
    cat "$out/scheduled_alias_window_2_admin.log"
    fail scheduled_alias_window_2 admin_postflight_failed
  fi
  cat "$out/scheduled_alias_window_2_admin.log"

  fixture_provider_calls="$(( \
    $(grep -Fc 'Provider fixture-provider success (0ms)' "$out/scheduled_alias_window_1_enrichment.log" || true) + \
    $(grep -Fc 'Provider fixture-provider success (0ms)' "$out/scheduled_alias_window_2_enrichment.log" || true) \
  ))"
  docker run --pull=never --rm --network none --read-only --user 1000:1000 -i \
    --mount "type=bind,src=$events,dst=/run/events.jsonl,readonly" \
    --entrypoint /opt/venv/bin/python "$APP_IMAGE" - "$fixture_provider_calls" \
    <<'PY' >"$out/scheduled_alias_effect_ledger.log" 2>&1
import json
import sys
from pathlib import Path

rows = [json.loads(line) for line in Path('/run/events.jsonl').read_text().splitlines() if line]
expected = {
    "9000100": {"/sitemap.xml": 200, "/programas/oferta-legacy/": 301, "/programas/oferta/": 200},
    "9000101": {
        "/sitemap.xml": 200,
        "/programas/oferta-legacy/": 301,
        "/programas/oferta/": 200,
        "/programas/segunda-oferta/": 200,
        "/programas/extra-01/": 200,
        "/programas/extra-02/": 200,
        "/programas/extra-03/": 200,
        "/programas/extra-04/": 200,
        "/programas/extra-05/": 200,
        "/programas/extra-06/": 200,
    },
    "9000102": {
        "/sitemap.xml": 200,
        "/programas/extra-07/": 200,
        "/programas/extra-08/": 200,
    },
}
for run_id, routes in expected.items():
    events = [row for row in rows if row.get("run_id") == run_id and row.get("boundary") == "harvester_budget"]
    if len(events) != len(routes) or {row.get("path"): row.get("status") for row in events} != routes:
        raise SystemExit(f"phase=scheduled_alias_effects|result=FAIL|run_id={run_id}|transport_ledger")
providers = [row for row in rows if row.get("boundary") in {"provider_loopback", "provider_fixture"}]
if providers:
    raise SystemExit("phase=scheduled_alias_effects|result=FAIL|unexpected_provider_network_boundary")
try:
    fixture_calls = int(sys.argv[1])
except (IndexError, ValueError):
    raise SystemExit("phase=scheduled_alias_effects|result=FAIL|fixture_provider_call_count") from None
if fixture_calls != 10:
    raise SystemExit("phase=scheduled_alias_effects|result=FAIL|fixture_provider_call_count")
print("phase=scheduled_alias_effects|result=PASS|runs=3|positive_windows=2|http_starts=16|redirects=2|provider_calls=10|provider=openai_in_process_fixture|provider_network=0|cloudflare=0|pro=0")
PY
  cat "$out/scheduled_alias_effect_ledger.log"

  proof_dir="$(mktemp -d /tmp/fg2-scheduled-alias-two-chain.XXXXXX)"
  chmod 700 "$proof_dir"
  cp -- "$run_dir/scheduled_alias_manifest_window_1.json" "$proof_dir/manifest.json"
  cp -- "$run_dir/fg2_scheduled_alias_decisions.json" "$proof_dir/hypothetical-decision.json"
  cp -- "$no_decision_log" "$proof_dir/no-decision.log"
  cp -- "$out/scheduled_alias_window_1.log" "$proof_dir/harvest.log"
  cp -- "$out/scheduled_alias_window_1_cleansing.log" "$proof_dir/cleansing.log"
  cp -- "$out/scheduled_alias_window_1_enrichment.log" "$proof_dir/enrichment.log"
  cp -- "$out/scheduled_alias_window_1_sync.log" "$proof_dir/sync.log"
  cp -- "$out/scheduled_alias_window_1_admin.log" "$proof_dir/admin.log"
  cp -- "$out/scheduled_alias_window_2.log" "$proof_dir/second-harvest.log"
  cp -- "$out/scheduled_alias_window_2_cleansing.log" "$proof_dir/second-cleansing.log"
  cp -- "$out/scheduled_alias_window_2_enrichment.log" "$proof_dir/second-enrichment.log"
  cp -- "$out/scheduled_alias_window_2_sync.log" "$proof_dir/second-sync.log"
  cp -- "$out/scheduled_alias_window_2_admin.log" "$proof_dir/second-admin.log"
  cp -- "$run_dir/scheduled_alias_manifest_window_2.json" "$proof_dir/second-manifest.json"
  cp -- "$run_dir/scheduled_alias_window_state_after_sync.json" "$proof_dir/transition-state.json"
  cp -- "$out/scheduled_alias_transition_state.log" "$proof_dir/transition-state-check.log"
  cp -- "$out/scheduled_alias_manifest_window_1.log" "$proof_dir/manifest-check.log"
  cp -- "$out/scheduled_alias_effect_ledger.log" "$proof_dir/effects.log"
  cp -- "$events" "$proof_dir/http-provider-events.jsonl"
  chmod 600 "$proof_dir"/*
  printf 'phase=scheduled_alias_decision_e2e|result=PASS|run_ids=9000101,9000102|staging=11|cleansed=11|enriched=11|courses=11|redirect_coverage=1|transition_receipt=validated|deferred=2|resumed=2|hypothetical_decision=true|external_network=none|provider=fixture|public=0\n'
  printf 'phase=scheduled_alias_decision_evidence|result=RETAINED|path=%s\n' "$proof_dir"
  exit 0
fi

if [[ "${FG2_CONFIG_ONLY_NATURAL_SCHEDULE_E2E:-0}" == "1" ]]; then
  if [[ "${FG2_291_SCHEDULED_REPLAY:-0}" == "1" \
     || "${FG2_UTEC_REAL_IDENTITY_E2E:-0}" == "1" \
     || "${FG2_SCHEDULED_ALIAS_DECISION_E2E:-0}" == "1" ]]; then
    fail config_only_natural_schedule mode_conflict
  fi
  source "$FIXTURE/config_only_natural_schedule.inc.sh"
  exit 0
fi

# Exercise actual onboarding classifier for all supported source types with
# synthetic HTTP fixtures before the database-backed workflow stages.
if [[ "${FG2_CLI_SUBPROCESS_ONLY:-0}" != "1" ]]; then
diagnostic_log="$out/diagnostic_modes.log"
if ! docker run "${common_docker_args[@]}" --env GITHUB_RUN_ID=8999999 \
    "$APP_IMAGE" /opt/venv/bin/python -c 'import json; from scripts.shared.site_diagnostics import diagnose_site; expected={"ssr.fg2.example":("verified","traditional_ssr","sitemap_bfs"),"spa.fg2.example":("verified","spa_js_heavy","catalog_link_extraction"),"ecommerce.fg2.example":("verified","ecommerce","paginated_catalog"),"ambiguous.fg2.example":("review_required","traditional_ssr","hardcoded_urls")}; results=[];
for host,want in expected.items():
 r=diagnose_site("https://"+host+"/"); got=(r.get("status"),r.get("suggested",{}).get("site_type"),r.get("suggested",{}).get("discovery_mode")); v=r.get("verification",{}); results.append((host,got,v.get("verified_detail_count"),v.get("automatic_activation_ready")));
 if got!=want or (want[0]=="verified" and (v.get("verified_detail_count",0)<2 or not v.get("automatic_activation_ready"))) or (want[0]=="review_required" and (v.get("eligible") is not False or v.get("automatic_activation_ready") is not False)): raise SystemExit("diagnostic_fixture_expectation_failed:"+host)
print("phase=diagnostic_modes|result=PASS|modes=traditional_ssr,spa_js_heavy,ecommerce|ambiguous=review_required|verified_details=2_each")' \
    >"$diagnostic_log" 2>&1; then
  tail -n 50 "$diagnostic_log"
  fail diagnostic_modes SOURCE_TYPE_CLASSIFICATION_OR_EVIDENCE_MISMATCH
fi
grep -E '^phase=diagnostic_modes\|' "$diagnostic_log"

# In-memory syntax/import gate precedes any scenario execution.
docker run "${common_docker_args[@]}" --env GITHUB_RUN_ID=0 \
  "$APP_IMAGE" /opt/venv/bin/python -c 'import ast,pathlib; paths=["/workspace/scripts/core/master_orchestrator.py","/workspace/scripts/core/universal_harvester.py","/workspace/scripts/core/cleansing_worker.py","/workspace/scripts/core/enrichment_worker.py","/workspace/scripts/core/sync_vector_worker.py","/workspace/scripts/core/profile_onboarding.py"]; [ast.parse(pathlib.Path(p).read_text(encoding="utf-8"), filename=p) for p in paths]; import scripts.core.universal_harvester, scripts.core.master_orchestrator; print("phase=fg2_syntax_import|result=PASS")' \
  >"$out/syntax.log" 2>&1 || { tail -n 50 "$out/syntax.log"; fail syntax IMPORT_OR_SYNTAX_ERROR; }
grep -E '^phase=fg2_syntax_import\|' "$out/syntax.log"

# The onboarding job diagnoses a previously unprofiled SSR source while
# harvesting only existing runnable profiles; the next schedule consumes the
# newly verified SSR profile without a manual seed edit.
run_master run_1_onboarding_harvest responses_initial.json 9000001
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -c \
  "DO \$\$ BEGIN IF NOT EXISTS (SELECT 1 FROM public.institution_site_profiles WHERE institution_id='20000000-0000-0000-0000-000000000001' AND profile_status='active' AND site_type='traditional_ssr' AND discovery_mode='sitemap_bfs' AND production_enabled=false AND diagnostic_status='verified') THEN RAISE EXCEPTION 'ssr_onboarding_activation_assertion'; END IF; IF NOT EXISTS (SELECT 1 FROM public.institution_site_profiles WHERE institution_id='20000000-0000-0000-0000-000000000005' AND profile_status='pending_review' AND site_type IS NULL AND discovery_enabled=false) THEN RAISE EXCEPTION 'ambiguous_pending_review_assertion'; END IF; END \$\$" >/dev/null
run_worker run_1_cleansing cleansing_worker.py 9000001
assert_counts 4 4 0 0
run_worker run_1_enrichment enrichment_worker.py 9000001
assert_counts 4 4 4 0
run_worker run_1_sync sync_vector_worker.py 9000001
assert_counts 4 4 4 4

# New profile now enters an ordinary schedule. No hardcoded course URL is
# inserted; sitemap discovery must produce two fresh detail identities.
if [[ "${FG2_SITEMAP_TWO_WINDOWS_ONLY:-0}" == "1" ]]; then
  docker run "${common_docker_args[@]}" "$APP_IMAGE" /opt/venv/bin/python \
    /workspace/tests/fg2_full_pipeline_pg17/sitemap_windows_fixture.py generate
  docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -c \
    "INSERT INTO public.staging_raw (institution_id,url,status)
     SELECT '20000000-0000-0000-0000-000000000001', 'https://ssr.fg2.example/archivo/' || i, 'discarded'
       FROM generate_series(1,51) AS g(i)" >/dev/null
  run_master sitemap_window_1 sitemap-windows-responses.json 9000011
  cp -- "$manifest" "$run_dir/sitemap-window-1.json"
  docker run "${common_docker_args[@]}" "$APP_IMAGE" /opt/venv/bin/python \
    /workspace/tests/fg2_full_pipeline_pg17/sitemap_windows_fixture.py first
  run_worker sitemap_window_1_cleansing cleansing_worker.py 9000011
  run_worker sitemap_window_1_enrichment enrichment_worker.py 9000011
  run_worker sitemap_window_1_sync sync_vector_worker.py 9000011
  run_master sitemap_window_2 sitemap-windows-responses.json 9000012 0 later
  docker run "${common_docker_args[@]}" "$APP_IMAGE" /opt/venv/bin/python \
    /workspace/tests/fg2_full_pipeline_pg17/sitemap_windows_fixture.py second
  run_worker sitemap_window_2_cleansing cleansing_worker.py 9000012
  run_worker sitemap_window_2_enrichment enrichment_worker.py 9000012
  run_worker sitemap_window_2_sync sync_vector_worker.py 9000012
  docker run "${common_docker_args[@]}" "$APP_IMAGE" /opt/venv/bin/python \
    /workspace/tests/fg2_full_pipeline_pg17/sitemap_windows_fixture.py admin
  windows_postflight="$(docker exec "$pg" psql -X -U postgres -d "$DATABASE" -Atqc \
    "SELECT NOT EXISTS (SELECT 1 FROM public.courses_public_effective)
      AND NOT EXISTS (SELECT 1 FROM public.fg2_sitemap_windows WHERE state IS NOT NULL)
      AND NOT has_table_privilege('anon','public.fg2_sitemap_windows','SELECT')
      AND NOT has_table_privilege('authenticated','public.fg2_sitemap_windows','SELECT')")"
  [[ "$windows_postflight" == "t" ]] || fail sitemap_windows_postflight PUBLICATION_OR_CHECKPOINT_DRIFT
  printf 'phase=sitemap_windows_postflight|result=PASS|public=0|checkpoint=closed|acl=private\n'
  exit 0
fi

if [[ "${FG2_SITEMAP_RECEIPT_CRASH_ONLY:-0}" == "1" ]]; then
  run_master run_2_ssr_crash responses_initial.json 9000002 1
  crash_staging_id="$(docker exec "$pg" psql -X -U postgres -d "$DATABASE" -Atqc \
    "SELECT id FROM public.staging_raw WHERE status='pending' AND fg2_sitemap_pending_receipt->'context'->>'run_id'='9000002'")"
  [[ "$crash_staging_id" =~ ^[0-9a-f-]{36}$ ]] || fail sitemap_receipt_crash PENDING_RECEIPT_NOT_UNIQUE
  docker run "${common_docker_args[@]}" --env FG2_CRASH_STAGING_ID="$crash_staging_id" \
    "$APP_IMAGE" /opt/venv/bin/python -c 'import json,os; p=json.load(open("/run/fg2-cohort-manifest.json")); assert not any(e["staging_id"] == os.environ["FG2_CRASH_STAGING_ID"] for e in p["entries"])'
fi
run_master run_2_ssr_harvest responses_initial.json 9000002
if [[ "${FG2_SITEMAP_RECEIPT_CRASH_ONLY:-0}" == "1" ]]; then
  docker run "${common_docker_args[@]}" --env FG2_CRASH_STAGING_ID="$crash_staging_id" \
    "$APP_IMAGE" /opt/venv/bin/python -c 'import json,os; p=json.load(open("/run/fg2-cohort-manifest.json")); assert sum(e["staging_id"] == os.environ["FG2_CRASH_STAGING_ID"] for e in p["entries"]) == 1'
fi
run_worker run_2_cleansing cleansing_worker.py 9000002
assert_counts 6 6 4 4
run_worker run_2_enrichment enrichment_worker.py 9000002
assert_counts 6 6 6 4
run_worker run_2_sync sync_vector_worker.py 9000002
assert_counts 6 6 6 6

if [[ "${FG2_SITEMAP_RECEIPT_CRASH_ONLY:-0}" == "1" ]]; then
  crash_assertion="$(docker exec "$pg" psql -X -U postgres -d "$DATABASE" -Atqc \
    "SELECT (SELECT count(*) FROM public.staging_raw WHERE id='$crash_staging_id' AND status='processed')=1
         AND (SELECT count(*) FROM public.cleansed_programs WHERE staging_id='$crash_staging_id' AND status='enriched')=1
         AND (SELECT count(*) FROM public.courses_public_effective)=0")"
  [[ "$crash_assertion" == "t" ]] || fail sitemap_receipt_crash DOWNSTREAM_ASSERTION_FAILED
  printf 'phase=scheduled_sitemap_receipt_crash|result=PASS|restored_entry=1|downstream=sync|public=0\n'
  exit 0
fi

# Create one local synthetic editorial publication with a manual override to
# prove the refresh writer preserves existing editorial ownership.
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -At -c \
  "SELECT 'fixture_course|path=' || regexp_replace(url, '^https?://[^/]+', '') FROM public.courses WHERE institution_id='20000000-0000-0000-0000-000000000001' ORDER BY url" \
  >"$out/ssr_course_paths.log"
cat "$out/ssr_course_paths.log"
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/prepare_refresh.sql >/dev/null

# The unchanged-content case runs first against the same fresh synthetic
# rotation snapshot. A completed content-changing harvest advances
# last_harvest_at and can legitimately move this institution out of the
# rotation prefix for a subsequent, separately approved dispatch.
prepare_approved_lot run_4_identical_refresh_manifest 9000004
noop_event_start="$(wc -l <"$events")"
noop_staging_before="$(docker exec "$pg" psql -X -U postgres -d "$DATABASE" -At -c \
  "SELECT status || '|' || content_hash FROM public.staging_raw WHERE rtrim(url, '/')='https://ssr.fg2.example/programas/analitica-aplicada'")"
run_approved_master run_4_identical_refresh 9000004 true responses_initial.json
noop_staging_after="$(docker exec "$pg" psql -X -U postgres -d "$DATABASE" -At -c \
  "SELECT status || '|' || content_hash FROM public.staging_raw WHERE rtrim(url, '/')='https://ssr.fg2.example/programas/analitica-aplicada'")"
[[ "$noop_staging_before" == "$noop_staging_after" ]] || fail run_4_identical_refresh STAGING_CHANGED_DURING_NOOP
docker run --pull=never --rm --network none --read-only --tmpfs /tmp:rw,noexec,nosuid,size=32m \
  --mount "type=bind,src=$events,dst=/run/events.jsonl,readonly" \
  --env FG2_EVENT_OFFSET="$noop_event_start" \
  "$APP_IMAGE" /opt/venv/bin/python -c 'import json,os,pathlib,sys; lines=pathlib.Path("/run/events.jsonl").read_text().splitlines()[int(os.environ["FG2_EVENT_OFFSET"]):]; events=[json.loads(line) for line in lines if line]; writes=[event for event in events if event.get("boundary")=="postgrest_api" and event.get("method") in {"POST","PATCH","DELETE"}]; providers=[event for event in events if event.get("boundary")=="provider_loopback"]; (not writes and not providers) or sys.exit("phase=approved_refresh_identical_noop|result=FAIL|code=unexpected_write_or_provider"); print("phase=approved_refresh_identical_noop|result=PASS|database_writes=0|provider_events=0|downstream_jobs=not_started")' \
  >"$out/identical_refresh_audit.log" 2>&1 || { cat "$out/identical_refresh_audit.log"; fail run_4_identical_refresh DATABASE_WRITE_DURING_NOOP; }
cat "$out/identical_refresh_audit.log"
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -c \
  "DO \$\$ BEGIN IF (SELECT count(*) FROM public.staging_raw WHERE status='processed') <> 6 THEN RAISE EXCEPTION 'no_op_stage_status_changed'; END IF; IF NOT EXISTS (SELECT 1 FROM public.staging_raw WHERE url='https://ssr.fg2.example/programas/outside-approved-cohort' AND status='pending') THEN RAISE EXCEPTION 'out_of_cohort_sentinel_changed'; END IF; IF (SELECT count(*) FROM public.enriched_programs WHERE status='synced') <> 6 THEN RAISE EXCEPTION 'no_op_enrichment_changed'; END IF; IF (SELECT count(*) FROM public.courses_public_effective) <> 0 THEN RAISE EXCEPTION 'no_op_publication_changed'; END IF; END \$\$" >/dev/null
printf 'phase=approved_refresh_identical_noop|result=PASS|staging=unchanged|providers=not_invoked|cohort_entries=0\n'

docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/inject_one_cleansing_failure.sql >/dev/null

prepare_approved_lot run_3_processed_refresh_manifest 9000003
run_approved_master run_3_processed_refresh 9000003
if ! manifest_sha="$(artifact_sha256 "$manifest")"; then
  fail refresh_recovery MANIFEST_INPUT_NOT_READABLE
fi
if ! manifest_b64="$(artifact_base64 "$manifest")"; then
  fail refresh_recovery MANIFEST_INPUT_NOT_ENCODABLE
fi
fault_log="$out/refresh_expected_failure.log"
if docker run "${common_docker_args[@]}" --env GITHUB_RUN_ID=9000003 \
    --env FG2_FIXTURE_MANIFEST_B64="$manifest_b64" --env FG2_FIXTURE_MANIFEST_SHA256="$manifest_sha" \
    "$APP_IMAGE" /opt/venv/bin/python /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
    /workspace/scripts/core/cleansing_worker.py --cohort-manifest /tmp/fg2-cohort-manifest.json \
    --cohort-manifest-sha256 "$manifest_sha" >"$fault_log" 2>&1; then
  fail refresh_recovery INJECTED_RPC_FAILURE_WAS_NOT_PROPAGATED
fi
printf 'phase=refresh_rpc_failure|result=PASS|expected=cleansing_nonzero\n'
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -c \
  "DO \$\$ BEGIN IF NOT EXISTS (SELECT 1 FROM public.staging_raw WHERE rtrim(url, '/')='https://ssr.fg2.example/programas/analitica-aplicada' AND status='pending') THEN RAISE EXCEPTION 'refresh_pending_rollback_assertion'; END IF; IF NOT EXISTS (SELECT 1 FROM public.staging_raw WHERE rtrim(url, '/')='https://ssr.fg2.example/programas/outside-approved-cohort' AND status='pending') THEN RAISE EXCEPTION 'out_of_cohort_sentinel_changed_after_failure'; END IF; IF (SELECT count(*) FROM public.cleansed_programs) <> 6 THEN RAISE EXCEPTION 'refresh_no_partial_cleansing_assertion'; END IF; END \$\$" >/dev/null
run_worker run_3_cleansing_recovery cleansing_worker.py 9000003
assert_counts 7 6 6 6
run_worker_with_openai_http_fixture run_3_enrichment enrichment_worker.py 9000003
assert_counts 7 6 6 6
run_worker run_3_sync sync_vector_worker.py 9000003
assert_counts 7 6 6 6

docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -c \
  "DO \$\$ BEGIN IF (SELECT count(*) FROM public.staging_raw WHERE status='processed') <> 6 THEN RAISE EXCEPTION 'staging_processed_count_assertion'; END IF; IF (SELECT count(*) FROM public.cleansed_programs WHERE status='enriched') <> 6 THEN RAISE EXCEPTION 'cleansed_enriched_count_assertion'; END IF; IF (SELECT count(*) FROM public.enriched_programs WHERE status='synced') <> 6 THEN RAISE EXCEPTION 'enriched_synced_count_assertion'; END IF; IF (SELECT count(*) FROM public.enriched_programs WHERE status='synced' AND is_mock_data IS FALSE) <> 6 THEN RAISE EXCEPTION 'synthetic_provider_boundary_contract_assertion'; END IF; IF (SELECT count(*) FROM public.enriched_programs WHERE rtrim(url, '/')='https://ssr.fg2.example/programas/analitica-aplicada' AND provider_used='OpenAI') <> 1 THEN RAISE EXCEPTION 'openai_http_provider_not_persisted'; END IF; IF (SELECT count(*) FROM public.enriched_programs WHERE rtrim(url, '/')<>'https://ssr.fg2.example/programas/analitica-aplicada' AND provider_used='fixture-provider') <> 5 THEN RAISE EXCEPTION 'synthetic_provider_fixture_rows_changed'; END IF; IF (SELECT count(*) FROM public.course_editorial_state WHERE editorial_status='pending_review') <> 5 THEN RAISE EXCEPTION 'pending_editorial_count_assertion'; END IF; IF (SELECT count(*) FROM public.courses_public_effective) <> 0 THEN RAISE EXCEPTION 'public_effective_must_be_empty_assertion'; END IF; IF EXISTS (SELECT 1 FROM public.staging_raw WHERE institution_id='20000000-0000-0000-0000-000000000004') THEN RAISE EXCEPTION 'blocked_source_must_not_create_staging'; END IF; IF NOT EXISTS (SELECT 1 FROM public.institution_site_profiles WHERE institution_id='20000000-0000-0000-0000-000000000005' AND profile_status='pending_review') THEN RAISE EXCEPTION 'ambiguous_profile_must_remain_pending'; END IF; IF NOT EXISTS (SELECT 1 FROM public.course_editorial_state es JOIN public.courses c ON c.id=es.course_id WHERE rtrim(c.url, '/')='https://ssr.fg2.example/programas/analitica-aplicada' AND es.editorial_status='published' AND es.manual_overrides->>'name'='Título manual sintético preservado') THEN RAISE EXCEPTION 'editorial_override_was_not_preserved'; END IF; IF EXISTS (SELECT 1 FROM public.course_editorial_state es JOIN public.courses c ON c.id=es.course_id WHERE es.editorial_status='pending_review' AND c.is_active IS TRUE) THEN RAISE EXCEPTION 'pending_new_course_active_assertion'; END IF; END \$\$" >/dev/null

# The refresh above used the real Requests/OpenAI caller through a synthetic
# loopback endpoint; PostgREST and the persistence RPC remained real.
assert_openai_http_boundary() {
  local phase="$1" event_file="$2" expected="$3" run_id="${4:-9000003}" expected_count="${5:-1}" event_offset="${6:-0}" log="$out/${1}.log"
  local result=0
  docker run --pull=never --rm --interactive --network none --read-only \
  --tmpfs "/tmp:rw,noexec,nosuid,size=32m" \
  --mount "type=bind,src=$event_file,dst=/run/fg2-provider-events.jsonl,readonly" \
  --env FG2_PROVIDER_RUN_ID="$run_id" \
  --env FG2_PROVIDER_EVENT_OFFSET="$event_offset" \
  --env FG2_PROVIDER_EXPECTED_COUNT="$expected_count" \
  --env FG2_PROVIDER_EXPECTATION="$expected" \
  "$APP_IMAGE" /opt/venv/bin/python - /run/fg2-provider-events.jsonl >"$log" 2>&1 <<'PY' || result=$?
import json, os, pathlib, sys
events = [json.loads(line) for line in pathlib.Path(sys.argv[1]).read_text().splitlines() if line]
events = events[int(os.environ["FG2_PROVIDER_EVENT_OFFSET"]):]
run_id = os.environ["FG2_PROVIDER_RUN_ID"]
provider_events = [event for event in events if event.get("boundary") == "provider_loopback" and event.get("run_id") == run_id]
expected = os.environ["FG2_PROVIDER_EXPECTATION"]
expected_count = int(os.environ["FG2_PROVIDER_EXPECTED_COUNT"])
valid = len(provider_events) == expected_count and all(
    event.get("provider") == "OpenAI"
    and event.get("status") == 200
    and event.get("valid_schema_request") is True
    for event in provider_events
)
if expected == "accept" and (len(provider_events) != expected_count or not valid):
    raise SystemExit("phase=pg17_openai_http_boundary|result=FAIL|code=provider_caller_contract_mismatch")
if expected == "reject" and valid:
    raise SystemExit("phase=pg17_openai_http_boundary|result=FAIL|code=invalid_fixture_was_accepted")
print("phase=pg17_openai_http_boundary|result=PASS|expectation=" + expected + "|requests=" + str(len(provider_events)) + "|assertions_executed=true")
PY

  if [[ "$expected" == "accept" ]]; then
    if ((result != 0)) || ! grep -q "^phase=pg17_openai_http_boundary|result=PASS|expectation=accept|requests=${expected_count}|assertions_executed=true$" "$log"; then
      cat "$log"
      fail "$phase" OPENAI_HTTP_BOUNDARY_ASSERTION_NOT_EXECUTED_OR_FAILED
    fi
    printf 'phase=%s|result=PASS|assertions=executed\n' "$phase"
  else
    if ((result != 0)) || ! grep -Eq '^phase=pg17_openai_http_boundary\|result=PASS\|expectation=reject\|requests=[01]\|assertions_executed=true$' "$log"; then
      cat "$log"
      fail "$phase" OPENAI_HTTP_BOUNDARY_NEGATIVE_FIXTURE_NOT_REJECTED
    fi
    printf 'phase=%s|result=PASS|negative_fixture=rejected|assertions=executed\n' "$phase"
  fi
}

assert_recovery_provider_failure() {
  local phase="$1" run_id="$2" log="$out/${1}.log"
  if ! docker run --pull=never --rm --interactive --network none --read-only \
    --tmpfs "/tmp:rw,noexec,nosuid,size=32m" \
    --mount "type=bind,src=$events,dst=/run/fg2-provider-events.jsonl,readonly" \
    --env FG2_PROVIDER_RUN_ID="$run_id" "$APP_IMAGE" /opt/venv/bin/python - \
    /run/fg2-provider-events.jsonl >"$log" 2>&1 <<'PY'
import json, os, pathlib, sys
events = [json.loads(line) for line in pathlib.Path(sys.argv[1]).read_text().splitlines() if line]
run_id = os.environ["FG2_PROVIDER_RUN_ID"]
requests = [event for event in events if event.get("boundary") == "provider_loopback" and event.get("run_id") == run_id]
providers = {event.get("provider") for event in requests}
if providers != {"OpenAI"} or len(requests) != 1:
    raise SystemExit("phase=post272_provider_failure|result=FAIL|code=openai_only_failure_path_mismatch")
if requests[0].get("status") != 503 or requests[0].get("valid_schema_request") is not True:
    raise SystemExit("phase=post272_provider_failure|result=FAIL|code=provider_failure_fixture_mismatch")
print(f"phase=post272_provider_failure|result=PASS|providers=OpenAI|requests={len(requests)}|cloudflare_requests=0|mock_rejected=true")
PY
  then
    cat "$log"
    fail "$phase" PROVIDER_FAILURE_ASSERTION_FAILED
  fi
  cat "$log"
}

assert_no_successful_db_writes_since() {
  local phase="$1" offset="$2" expected="${3:-none}" log="$out/${1}.log"
  if ! docker run --pull=never --rm --interactive --network none --read-only \
    --tmpfs "/tmp:rw,noexec,nosuid,size=32m" \
    --mount "type=bind,src=$events,dst=/run/fg2-http-events.jsonl,readonly" \
    --env FG2_EVENT_OFFSET="$offset" --env FG2_EXPECTED_WRITE_REQUESTS="$expected" "$APP_IMAGE" /opt/venv/bin/python - \
    /run/fg2-http-events.jsonl >"$log" 2>&1 <<'PY'
import json, os, pathlib, sys
events = [json.loads(line) for line in pathlib.Path(sys.argv[1]).read_text().splitlines() if line]
events = events[int(os.environ["FG2_EVENT_OFFSET"]):]
writes = [event for event in events if event.get("boundary") == "postgrest_api" and event.get("method") in {"POST", "PATCH", "DELETE"}]
successful = [event for event in writes if 200 <= int(event.get("status", 0)) < 300]
if successful:
    raise SystemExit("phase=post272_write_audit|result=FAIL|code=successful_db_write_observed")
expected = os.environ["FG2_EXPECTED_WRITE_REQUESTS"]
if expected == "none" and writes:
    raise SystemExit("phase=post272_write_audit|result=FAIL|code=unexpected_write_request")
if expected == "failed" and (not writes or any(200 <= int(event.get("status", 0)) < 300 for event in writes)):
    raise SystemExit("phase=post272_write_audit|result=FAIL|code=failed_write_not_observed")
print(f"phase=post272_write_audit|result=PASS|write_requests={len(writes)}|successful_writes=0")
PY
  then
    cat "$log"
    fail "$phase" DB_WRITE_AUDIT_FAILED
  fi
  cat "$log"
}

assert_single_staging_discard_since() {
  local phase="$1" offset="$2" log="$out/${1}.log"
  if ! docker run --pull=never --rm --interactive --network none --read-only \
    --tmpfs "/tmp:rw,noexec,nosuid,size=32m" \
    --mount "type=bind,src=$events,dst=/run/fg2-http-events.jsonl,readonly" \
    --env FG2_EVENT_OFFSET="$offset" "$APP_IMAGE" /opt/venv/bin/python - \
    /run/fg2-http-events.jsonl >"$log" 2>&1 <<'PY'
import json, os, pathlib, sys
events = [json.loads(line) for line in pathlib.Path(sys.argv[1]).read_text().splitlines() if line]
events = events[int(os.environ["FG2_EVENT_OFFSET"]):]
writes = [event for event in events if event.get("boundary") == "postgrest_api" and event.get("method") in {"POST", "PATCH", "DELETE"}]
successful = [event for event in writes if 200 <= int(event.get("status", 0)) < 300]
resources = [str(event.get("resource", "")).split("?", 1)[0].strip("/") for event in successful]
providers = [event for event in events if event.get("boundary") == "provider_loopback"]
if len(writes) != 1 or len(successful) != 1 or writes[0].get("method") != "PATCH" or resources != ["staging_raw"] or providers:
    raise SystemExit("phase=reviewed_exact_zero_cleansing|result=FAIL|code=unexpected_effects")
print("phase=reviewed_exact_zero_cleansing|result=PASS|worker_result=FAIL|writes=1|target=staging_raw|providers=0|sync=not_started")
PY
  then
    cat "$log"
    fail "$phase" ZERO_PROGRESS_EFFECT_AUDIT_FAILED
  fi
  cat "$log"
}

openai_missing_events="$run_dir/provider-events-missing.jsonl"
openai_invalid_events="$run_dir/provider-events-invalid.jsonl"
: >"$openai_missing_events"
printf '%s\n' '{"boundary":"provider_loopback","run_id":"9000003","provider":"OpenAI","status":200,"valid_schema_request":false}' >"$openai_invalid_events"
assert_openai_http_boundary pg17_openai_http_boundary "$events" accept
assert_openai_http_boundary pg17_openai_http_boundary_missing "$openai_missing_events" reject
assert_openai_http_boundary pg17_openai_http_boundary_invalid "$openai_invalid_events" reject

# The same HTTP route and budget serve HTTP, browser navigation and scripts.
# A 429 response is recorded once per blocked cohort run; no request is retried.
docker run "${common_docker_args[@]}" --env GITHUB_RUN_ID=9000003 \
  "$APP_IMAGE" /opt/venv/bin/python /workspace/tests/fg2_full_pipeline_pg17/verify_admin_queue.py \
  >"$out/admin.log" 2>&1 || { cat "$out/admin.log"; fail admin_queue ADMIN_RPC_OR_PUBLIC_VIEW_ASSERTION; }
grep -E '^phase=(fg2_profile_schema_contract|admin_queue_rpc)\|' "$out/admin.log"

http_audit_log="$out/synthetic_http_audit.log"
if ! docker run --pull=never --rm --interactive --network none --read-only \
  --tmpfs "/tmp:rw,noexec,nosuid,size=32m" \
  --mount "type=bind,src=$events,dst=/run/fg2-http-events.jsonl,readonly" \
  "$APP_IMAGE" /opt/venv/bin/python - /run/fg2-http-events.jsonl >"$http_audit_log" 2>&1 <<'PY'
import json, pathlib, sys
from collections import Counter
events=[json.loads(line) for line in pathlib.Path(sys.argv[1]).read_text().splitlines() if line]
http_events=[event for event in events if event.get("boundary") in {"harvester_budget", "site_diagnostics"}]
if not http_events:
    raise SystemExit("phase=synthetic_http_audit|result=FAIL|code=no_requests")
if any(event.get("status") == 599 or not event.get("pinned") for event in http_events):
    raise SystemExit("phase=synthetic_http_audit|result=FAIL|code=unmapped_or_unpinned")
blocked=[event for event in http_events if event.get("host") == "blocked.fg2.example" and event.get("status") == 429]
blocked_per_run=Counter(event.get("run_id") for event in blocked)
if blocked_per_run != Counter({"9000001": 1, "9000002": 1}):
    raise SystemExit("phase=synthetic_http_audit|result=FAIL|code=blocked_retry_or_selection_count")
if any(event.get("host") != "ssr.fg2.example" for event in http_events if event.get("run_id") in {"9000003", "9000004"}):
    raise SystemExit("phase=synthetic_http_audit|result=FAIL|code=approved_refresh_contacted_out_of_cohort_source")
noop_requests=[event for event in http_events if event.get("run_id")=="9000004" and event.get("boundary")=="harvester_budget"]
if len(noop_requests) != 1 or noop_requests[0].get("path") != "/programas/analitica-aplicada":
    raise SystemExit("phase=synthetic_http_audit|result=FAIL|code=identical_refresh_request_scope_mismatch")
spa_script=[event for event in http_events if event.get("host") == "spa.fg2.example" and event.get("path") == "/assets/catalogo.js"]
catalog_pages=[event for event in http_events if event.get("host") == "ecommerce.fg2.example" and event.get("path") == "/catalogo/"]
if not spa_script or not any(event.get("query") == "page=1" for event in catalog_pages) or not any(event.get("query") == "page=2" for event in catalog_pages):
    raise SystemExit("phase=synthetic_http_audit|result=FAIL|code=browser_or_pagination_missing")
print(f"phase=synthetic_http_audit|result=PASS|attempts={len(http_events)}|blocked_429={len(blocked)}|blocked_runs={len(blocked_per_run)}|spa_js=observed|ecommerce_pages=2|pinned_config=checked")
PY
then
  cat "$http_audit_log"
  fail synthetic_http_audit HTTP_AUDIT_ASSERTION_FAILED
fi
grep -q '^phase=synthetic_http_audit|result=PASS|' "$http_audit_log" \
  || { cat "$http_audit_log"; fail synthetic_http_audit HTTP_AUDIT_ASSERTION_NOT_EXECUTED; }
cat "$http_audit_log"

# Recovery case uses the immutable #272 artifact only as source evidence.
# The new run manifest binds five exact identities; the ambiguous sixth and
# two unchanged rows remain outside scope. No harvesting or cleansing runs.
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 \
  -f /fixture/prepare_post272_recovery.sql >"$out/post272_fixture.log"
cat "$out/post272_fixture.log"
recovery_manifest_log="$out/post272_manifest.log"
if ! docker run "${common_docker_args[@]}" --env GITHUB_RUN_ID=9000005 \
    --env FG2_FIXTURE_EXPORT_MANIFEST=/run/fg2-cohort-manifest.json \
    "$APP_IMAGE" /opt/venv/bin/python /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
    /workspace/tests/fg2_full_pipeline_pg17/prepare_post272_recovery.py \
    >"$recovery_manifest_log" 2>&1; then
  cat "$recovery_manifest_log"
  fail post272_recovery_manifest MANIFEST_BUILD_OR_POSTHARVEST_STATE_MISMATCH
fi
  grep -Eq '^phase=post272_recovery_manifest\|result=PASS\|mode=enrichment_sync_only\|entries=5\|authorized_modality_snapshots=5\|out_of_scope_excluded=1\|discovery_only_excluded=2\|source_run=9000004\|current_run=9000005\|current_sha=[0-9a-f]{40}\|artifact_digest_checked=true\|lot_digest_checked=true\|manifest_sha256=[0-9a-f]{64}\|source_result=deferred\|source_http_requests=7\|source_unique_urls=7\|source_entries=6\|source_discovery_rows=8\|prior_hashes_distinct=6\|url_alias_hashes_differ=6\|new_run_discovery_rows=0\|invalid_bindings_rejected=12\|hash_semantics=source_discovery_prior_vs_entry_stored_vs_current_snapshot$' "$recovery_manifest_log" \
  || { cat "$recovery_manifest_log"; fail post272_recovery_manifest ASSERTION_NOT_EXECUTED; }
cat "$recovery_manifest_log"

assert_post272_failure_state() {
  local phase="$1"
  docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -c \
    "DO \$\$ BEGIN
      IF (SELECT count(*) FROM public.staging_raw WHERE id::text LIKE '52000000-0000-0000-0000-%' AND status='processed') <> 8
         OR (SELECT count(*) FROM public.cleansed_programs WHERE id::text LIKE '54000000-0000-0000-0000-%' AND status='pending') <> 6
         OR (SELECT count(*) FROM public.cleansed_programs WHERE id::text LIKE '54000000-0000-0000-0000-%' AND status='synced') <> 2
         OR (SELECT count(*) FROM public.enriched_programs WHERE id::text LIKE '55000000-0000-0000-0000-%' AND status='synced' AND provider_used='prior-fixture') <> 8
         OR (SELECT count(*) FROM public.courses WHERE split_part(id::text, '-', 1)='53000000' AND provider_used='prior-fixture') <> 8
         OR (SELECT count(*) FROM public.course_editorial_state WHERE course_id::text LIKE '53000000-0000-0000-0000-%' AND editorial_status='pending_review') <> 8
         OR (SELECT count(*) FROM public.courses_public_effective) <> 0 THEN
        RAISE EXCEPTION 'post272_failed_recovery_state_mutated';
      END IF;
      IF (SELECT manual_overrides->>'name' FROM public.course_editorial_state WHERE course_id='53000000-0000-0000-0000-000000000001') <> 'Manual recovery title preserved' THEN
        RAISE EXCEPTION 'post272_failed_recovery_editorial_override_changed';
      END IF;
    END \$\$" >/dev/null
  printf 'phase=%s|result=PASS|persisted_effects=0|editorial_preserved=true|public_effective=0\n' "$phase"
}

provider_failure_offset="$(wc -l <"$events")"
run_worker_with_openai_http_fixture run_5_provider_failure enrichment_worker.py 9000005 fail_all failure true
grep -q 'FG2_ENRICHMENT_ABORT stage=provider_fallback category=real_provider_result_missing' "$out/run_5_provider_failure.log" \
  || fail post272_provider_failure SANITIZED_ABORT_CATEGORY_MISSING
assert_recovery_provider_failure post272_provider_failure 9000005
assert_no_successful_db_writes_since post272_provider_failure "$provider_failure_offset"
assert_post272_failure_state post272_provider_failure

# The fixture transaction fails at the real atomic enrichment RPC boundary.
# Postgres rolls the entire call back; the test inspects that state before a
# separately controlled local retry.
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -c \
  "UPDATE public.fg2_recovery_fault_switch SET fail_next_enrichment=true WHERE singleton=true" >/dev/null
write_failure_offset="$(wc -l <"$events")"
run_worker_with_openai_http_fixture run_5_write_failure enrichment_worker.py 9000005 success failure true
grep -q 'synthetic_recovery_enrichment_write_failure' "$out/run_5_write_failure.log" \
  || fail post272_write_failure INJECTED_WRITE_FAILURE_NOT_OBSERVED
assert_openai_http_boundary pg17_post272_write_failure "$events" accept 9000005 1 "$write_failure_offset"
assert_no_successful_db_writes_since post272_write_failure "$write_failure_offset" failed
assert_post272_failure_state post272_write_failure
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -c \
  "UPDATE public.fg2_recovery_fault_switch SET fail_next_enrichment=false WHERE singleton=true" >/dev/null

success_enrichment_offset="$(wc -l <"$events")"
run_worker_with_openai_http_fixture run_5_post272_enrichment enrichment_worker.py 9000005 success success true null
assert_openai_http_boundary pg17_post272_openai_http_boundary "$events" accept 9000005 5 "$success_enrichment_offset"

# All-mock enrichment output is rejected by the real Sync worker before any
# course write. The fixture restores only its synthetic rows, then tests Sync
# with the successful OpenAI-boundary results.
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -c \
  "UPDATE public.enriched_programs SET provider_used='mock', is_mock_data=true WHERE cleansed_id IN (SELECT id FROM public.cleansed_programs WHERE staging_id IN ('52000000-0000-0000-0000-000000000001'::uuid,'52000000-0000-0000-0000-000000000002'::uuid,'52000000-0000-0000-0000-000000000003'::uuid,'52000000-0000-0000-0000-000000000004'::uuid,'52000000-0000-0000-0000-000000000005'::uuid))" >/dev/null
mock_sync_offset="$(wc -l <"$events")"
run_worker run_5_mock_sync_rejected sync_vector_worker.py 9000005 failure true
grep -q 'FG2_SYNC_ABORT stage=sync category=controlled_mock_enrichment' "$out/run_5_mock_sync_rejected.log" \
  || fail post272_mock_rejection MOCK_RESULT_WAS_NOT_REJECTED
assert_no_successful_db_writes_since post272_mock_rejection "$mock_sync_offset"
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -c \
  "DO \$\$
  BEGIN
    IF (SELECT count(*) FROM public.courses
        WHERE id IN (
          '53000000-0000-0000-0000-000000000001'::uuid,
          '53000000-0000-0000-0000-000000000002'::uuid,
          '53000000-0000-0000-0000-000000000003'::uuid,
          '53000000-0000-0000-0000-000000000004'::uuid,
          '53000000-0000-0000-0000-000000000005'::uuid
        ) AND provider_used='prior-fixture') <> 5
       OR (SELECT count(*) FROM public.enriched_programs
           WHERE cleansed_id IN (
             SELECT id FROM public.cleansed_programs
             WHERE staging_id IN (
               '52000000-0000-0000-0000-000000000001'::uuid,
               '52000000-0000-0000-0000-000000000002'::uuid,
               '52000000-0000-0000-0000-000000000003'::uuid,
               '52000000-0000-0000-0000-000000000004'::uuid,
               '52000000-0000-0000-0000-000000000005'::uuid
             ) AND status='enriched'
           ) AND is_mock_data=true) <> 5 THEN
      RAISE EXCEPTION 'post272_mock_sync_mutated_course_state';
    END IF;
  END;
  \$\$" >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -c \
  "UPDATE public.enriched_programs SET provider_used='OpenAI', is_mock_data=false WHERE cleansed_id IN (SELECT id FROM public.cleansed_programs WHERE staging_id IN ('52000000-0000-0000-0000-000000000001'::uuid,'52000000-0000-0000-0000-000000000002'::uuid,'52000000-0000-0000-0000-000000000003'::uuid,'52000000-0000-0000-0000-000000000004'::uuid,'52000000-0000-0000-0000-000000000005'::uuid))" >/dev/null

run_worker run_5_post272_sync sync_vector_worker.py 9000005 success true

# Replaying the same manifest after both stages finish fails closed before a
# provider call or successful write; no scraping or cleansing is repeated.
enrichment_replay_offset="$(wc -l <"$events")"
run_worker run_5_enrichment_replay_rejected enrichment_worker.py 9000005 failure true
grep -q 'FG2_ENRICHMENT_ABORT stage=recovery_scope category=cohort_state_drift' "$out/run_5_enrichment_replay_rejected.log" \
  || fail post272_replay_enrichment IDEMPOTENCY_GUARD_MISSING
sync_replay_offset="$(wc -l <"$events")"
run_worker run_5_sync_replay_rejected sync_vector_worker.py 9000005 failure true
grep -q 'FG2_SYNC_ABORT stage=recovery_scope category=cohort_state_drift' "$out/run_5_sync_replay_rejected.log" \
  || fail post272_replay_sync IDEMPOTENCY_GUARD_MISSING
assert_no_successful_db_writes_since post272_replay "$enrichment_replay_offset"
assert_no_successful_db_writes_since post272_replay "$sync_replay_offset"

docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 \
  -f /fixture/assert_post272_recovery.sql >"$out/post272_postflight.log"
cat "$out/post272_postflight.log"

# Reproduce the production mismatch in disposable PG17: ten eligible
# institutions precede the UTEC snapshot, so the unchanged default selector
# rejects it. Then run the same one-URL identity only with reviewed_exact.
docker exec -i "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 \
  <<'SQL' >/dev/null
INSERT INTO public.institutions (id, name, slug, website_url, last_harvest_at)
VALUES (
  '50d8779c-54fd-437e-b941-e817e202e60c',
  'UTEC synthetic fixture',
  'utec',
  'https://posgrado.utec.edu.pe/',
  '2026-07-17T07:18:57.38649+00:00'
);
INSERT INTO public.institutions (id, name, slug, website_url, last_harvest_at)
VALUES (
  'a4fd99a6-d161-4854-bdc8-6b5f1bd8163e',
  'Universidad del Pacífico synthetic fixture',
  'universidad-del-pacifico',
  'https://posgrado.pacifico.edu.pe/',
  NULL
);
INSERT INTO public.institution_site_profiles (
  institution_id, pipeline_ready, pipeline_enabled, discovery_enabled,
  production_enabled, website_url, site_type, discovery_mode, seed_urls,
  allowed_url_patterns, exclusion_patterns, allowed_resource_origins,
  catalog_url_patterns, catalog_max_pages, catalog_scroll_iterations,
  catalog_link_selector, field_defaults, section_keywords, duration_regex,
  profile_status, diagnostic_status, auto_generated, requires_stealth,
  requires_cloudflare_bypass, detail_wait_ms
)
VALUES (
  '50d8779c-54fd-437e-b941-e817e202e60c', true, true, true,
  true, 'https://posgrado.utec.edu.pe/', 'traditional_ssr', 'hardcoded_urls',
  '[
    "https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-inteligencia-artificial",
    "https://posgrado.utec.edu.pe/maestrias/management-analytics-e-inteligencia-artificial",
    "https://posgrado.utec.edu.pe/cursos/data-science-fundamentals",
    "https://posgrado.utec.edu.pe/cursos/big-data",
    "https://posgrado.utec.edu.pe/programas/programa-en-arquitectura-de-datos"
  ]'::jsonb,
  '["re:^(/maestrias/|/cursos/|/programas/)"]'::jsonb,
  '[".pdf","/noticias/","/utec-only/"]'::jsonb, '[]'::jsonb, '[]'::jsonb, 1, 0, NULL,
  '{}'::jsonb, '{}'::jsonb,
  $regex$Duraci[oó]n\s*:\s*(\d+\s*mes(?:es)?)$regex$,
  'active', 'verified', false, false, false, 0
);
INSERT INTO public.institution_site_profiles (
  institution_id, pipeline_ready, pipeline_enabled, discovery_enabled,
  production_enabled, website_url, site_type, discovery_mode, seed_urls,
  allowed_url_patterns, exclusion_patterns, allowed_resource_origins,
  catalog_url_patterns, catalog_max_pages, catalog_scroll_iterations,
  catalog_link_selector, field_defaults, section_keywords, profile_status,
  diagnostic_status, auto_generated, requires_stealth, requires_cloudflare_bypass,
  detail_wait_ms
)
VALUES (
  'a4fd99a6-d161-4854-bdc8-6b5f1bd8163e', true, true, true,
  true, 'https://posgrado.pacifico.edu.pe/', 'traditional_ssr', 'hardcoded_urls',
  '["https://posgrado.pacifico.edu.pe/maestrias/programa-sintetico"]'::jsonb,
  '["re:^/maestrias/"]'::jsonb,
  '[".pdf","/maestrias/"]'::jsonb, '[]'::jsonb, '[]'::jsonb, 1, 0, NULL,
  '{}'::jsonb, '{}'::jsonb, 'active', 'verified', false, false, false, 0
);
WITH predecessors AS (
  SELECT
    ('60000000-0000-0000-0000-' || lpad(n::text, 12, '0'))::uuid AS id,
    'rotation-predecessor-' || lpad(n::text, 2, '0') AS slug,
    'https://rotation-' || lpad(n::text, 2, '0') || '.fg2.example' AS website_url
  FROM generate_series(1, 10) AS n
)
INSERT INTO public.institutions (id, name, slug, website_url, last_harvest_at)
SELECT id, 'Synthetic rotation predecessor ' || slug, slug, website_url, NULL
FROM predecessors;
WITH predecessors AS (
  SELECT
    ('60000000-0000-0000-0000-' || lpad(n::text, 12, '0'))::uuid AS institution_id,
    'https://rotation-' || lpad(n::text, 2, '0') || '.fg2.example' AS website_url
  FROM generate_series(1, 10) AS n
)
INSERT INTO public.institution_site_profiles (
  institution_id, pipeline_ready, pipeline_enabled, discovery_enabled,
  production_enabled, website_url, site_type, discovery_mode, seed_urls,
  allowed_url_patterns, exclusion_patterns, allowed_resource_origins,
  catalog_url_patterns, catalog_max_pages, catalog_scroll_iterations,
  catalog_link_selector, field_defaults, section_keywords, profile_status,
  diagnostic_status, auto_generated, requires_stealth, requires_cloudflare_bypass,
  detail_wait_ms
)
SELECT
  institution_id, true, true, true, true, website_url,
  'traditional_ssr', 'hardcoded_urls',
  jsonb_build_array(website_url || '/programas/synthetic'),
  '["re:^/programas/"]'::jsonb, '[]'::jsonb, '[]'::jsonb,
  '[]'::jsonb, 1, 0, NULL, '{}'::jsonb, '{}'::jsonb,
  'active', 'verified', false, false, false, 0
FROM predecessors;
INSERT INTO public.staging_raw (
  id, institution_id, url, raw_name, raw_description, raw_html, status,
  content_hash, effective_url, canonical_url, metadata
)
VALUES (
  'a1d10e6a-0058-4798-82ba-9cf86e0b5077',
  '50d8779c-54fd-437e-b941-e817e202e60c',
  'https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-inteligencia-artificial',
  'Synthetic prior UTEC discovery',
  'Synthetic preflight-only placeholder.',
  '<html><body>preflight-only placeholder</body></html>',
  'discarded',
  '4ffc587dc49a2789acde46fdba984b698508f82ef49b49ba4580b75bd984427c',
  'https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-inteligencia-artificial',
  'https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-inteligencia-artificial',
  '{"fixture_case":"utec_discarded_recovery","discard_reason":"hard_db_exclusion:/maestrias/"}'::jsonb
);
SQL
docker exec -i "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 <<'SQL' >"$out/utec_discarded_recovery_preflight.log"
DO $$
DECLARE target public.staging_raw%ROWTYPE;
BEGIN
  SELECT * INTO STRICT target FROM public.staging_raw
  WHERE id='a1d10e6a-0058-4798-82ba-9cf86e0b5077'::uuid;
  IF target.institution_id <> '50d8779c-54fd-437e-b941-e817e202e60c'::uuid
     OR target.url <> 'https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-inteligencia-artificial'
     OR target.canonical_url <> target.url OR target.effective_url <> target.url
     OR target.status <> 'discarded'
     OR target.content_hash <> '4ffc587dc49a2789acde46fdba984b698508f82ef49b49ba4580b75bd984427c'
     OR target.metadata->>'discard_reason' <> 'hard_db_exclusion:/maestrias/' THEN
    RAISE EXCEPTION 'fixture_recovery_snapshot_mismatch';
  END IF;
  IF EXISTS (SELECT 1 FROM public.cleansed_programs WHERE staging_id=target.id)
     OR EXISTS (SELECT 1 FROM public.cleansed_programs WHERE institution_id=target.institution_id AND lower(rtrim(split_part(url,'?',1),'/'))=lower(rtrim(split_part(target.url,'?',1),'/')))
     OR EXISTS (SELECT 1 FROM public.enriched_programs e JOIN public.cleansed_programs c ON c.id=e.cleansed_id WHERE c.staging_id=target.id)
     OR EXISTS (SELECT 1 FROM public.courses WHERE institution_id=target.institution_id AND lower(rtrim(split_part(url,'?',1),'/'))=lower(rtrim(split_part(target.url,'?',1),'/'))) THEN
    RAISE EXCEPTION 'fixture_recovery_has_downstream_identity';
  END IF;
  IF (SELECT count(*) FROM public.staging_raw alias_row
      WHERE alias_row.institution_id=target.institution_id
        AND lower(rtrim(split_part(coalesce(alias_row.canonical_url,alias_row.effective_url,alias_row.url),'?',1),'/'))
            = lower(rtrim(split_part(target.url,'?',1),'/'))) <> 1 THEN
    RAISE EXCEPTION 'fixture_recovery_alias_is_ambiguous';
  END IF;
END $$;
SELECT 'phase=utec_discarded_recovery_preflight|result=PASS|snapshot=exact|reason=matched|aliases=checked|downstream=0|mode=read_only';
SQL
cat "$out/utec_discarded_recovery_preflight.log"

# Rehearse the exact one-row repair inside a transaction and roll it back.
docker exec -i "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 <<'SQL' >"$out/utec_discarded_recovery_rollback.log"
BEGIN;
UPDATE public.staging_raw SET status='discovered'
WHERE id='a1d10e6a-0058-4798-82ba-9cf86e0b5077'::uuid
  AND institution_id='50d8779c-54fd-437e-b941-e817e202e60c'::uuid
  AND url='https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-inteligencia-artificial'
  AND canonical_url=url AND effective_url=url
  AND status='discarded'
  AND content_hash='4ffc587dc49a2789acde46fdba984b698508f82ef49b49ba4580b75bd984427c'
  AND metadata->>'discard_reason'='hard_db_exclusion:/maestrias/'
  AND (SELECT count(*) FROM public.staging_raw alias_row
       WHERE alias_row.institution_id='50d8779c-54fd-437e-b941-e817e202e60c'::uuid
         AND lower(rtrim(split_part(coalesce(alias_row.canonical_url,alias_row.effective_url,alias_row.url),'?',1),'/'))
             = 'https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-inteligencia-artificial') = 1
  AND NOT EXISTS (SELECT 1 FROM public.cleansed_programs c
                  WHERE c.staging_id='a1d10e6a-0058-4798-82ba-9cf86e0b5077'::uuid
                     OR (c.institution_id='50d8779c-54fd-437e-b941-e817e202e60c'::uuid
                         AND lower(rtrim(split_part(c.url,'?',1),'/'))
                             = 'https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-inteligencia-artificial'))
  AND NOT EXISTS (SELECT 1 FROM public.enriched_programs e
                  WHERE e.institution_id='50d8779c-54fd-437e-b941-e817e202e60c'::uuid
                    AND lower(rtrim(split_part(e.url,'?',1),'/'))
                        = 'https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-inteligencia-artificial')
  AND NOT EXISTS (SELECT 1 FROM public.courses WHERE institution_id='50d8779c-54fd-437e-b941-e817e202e60c'::uuid AND lower(rtrim(split_part(url,'?',1),'/'))='https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-inteligencia-artificial');
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM public.staging_raw
    WHERE id='a1d10e6a-0058-4798-82ba-9cf86e0b5077'::uuid
      AND status='discovered'
      AND content_hash='4ffc587dc49a2789acde46fdba984b698508f82ef49b49ba4580b75bd984427c'
      AND metadata->>'discard_reason'='hard_db_exclusion:/maestrias/'
  ) THEN RAISE EXCEPTION 'fixture_repair_transition_mismatch'; END IF;
END $$;
ROLLBACK;
SELECT 'phase=utec_discarded_recovery_rollback|result=PASS|transition=discovered|hash_metadata_preserved=true|database_restored=true';
SQL
cat "$out/utec_discarded_recovery_rollback.log"
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -Atqc \
  "SELECT status || '|' || content_hash || '|' || (metadata->>'discard_reason') || '|' || (metadata = '{\"fixture_case\":\"utec_discarded_recovery\",\"discard_reason\":\"hard_db_exclusion:/maestrias/\"}'::jsonb) FROM public.staging_raw WHERE id='a1d10e6a-0058-4798-82ba-9cf86e0b5077'::uuid" \
  | grep -qx 'discarded|4ffc587dc49a2789acde46fdba984b698508f82ef49b49ba4580b75bd984427c|hard_db_exclusion:/maestrias/|true' \
  || fail utec_discarded_recovery ROLLBACK_DID_NOT_RESTORE_SNAPSHOT

# The next state change is confined to the disposable fixture; Pro remains untouched.
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -c \
  "UPDATE public.staging_raw SET status='discovered' WHERE id='a1d10e6a-0058-4798-82ba-9cf86e0b5077'::uuid AND institution_id='50d8779c-54fd-437e-b941-e817e202e60c'::uuid AND status='discarded' AND content_hash='4ffc587dc49a2789acde46fdba984b698508f82ef49b49ba4580b75bd984427c' AND metadata->>'discard_reason'='hard_db_exclusion:/maestrias/' AND NOT EXISTS (SELECT 1 FROM public.cleansed_programs WHERE staging_id='a1d10e6a-0058-4798-82ba-9cf86e0b5077'::uuid) AND NOT EXISTS (SELECT 1 FROM public.courses WHERE institution_id='50d8779c-54fd-437e-b941-e817e202e60c'::uuid AND lower(rtrim(split_part(url,'?',1),'/'))='https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-inteligencia-artificial')" >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -Atqc \
  "SELECT status || '|' || content_hash || '|' || (metadata->>'discard_reason') FROM public.staging_raw WHERE id='a1d10e6a-0058-4798-82ba-9cf86e0b5077'::uuid" \
  | grep -qx 'discovered|4ffc587dc49a2789acde46fdba984b698508f82ef49b49ba4580b75bd984427c|hard_db_exclusion:/maestrias/' \
  || fail utec_discarded_recovery FIXTURE_TRANSITION_NOT_APPLIED
printf 'phase=utec_discarded_recovery|result=PASS|scope=ephemeral_pg17_fixture_only|row_count=1|status=discarded_to_discovered|hash_metadata_preserved=true|pro_write=0\n'

# Both profiles are loaded in the same worker; each institution keeps its own rule set.
docker run "${common_docker_args[@]}" --env GITHUB_RUN_ID=9000006 \
  "$APP_IMAGE" /opt/venv/bin/python -c 'from scripts.core.cleansing_worker import CleansingWorker; u="50d8779c-54fd-437e-b941-e817e202e60c"; p="a4fd99a6-d161-4854-bdc8-6b5f1bd8163e"; w=CleansingWorker(); checks=[w.is_invalid_course("Programa de maestría","","https://posgrado.utec.edu.pe/maestrias/programa",institution_id=u) is None,w.is_invalid_course("Programa de maestría","","https://posgrado.pacifico.edu.pe/maestrias/programa",institution_id=p)=="hard_db_exclusion:/maestrias/",w.is_invalid_course("Programa","","https://posgrado.utec.edu.pe/utec-only/programa",institution_id=u)=="hard_db_exclusion:/utec-only/",w.is_invalid_course("Programa","","https://posgrado.pacifico.edu.pe/utec-only/programa",institution_id=p) is None]; all(checks) or __import__("sys").exit("phase=cleansing_profile_isolation|result=FAIL|code=profile_scope_mismatch"); print("phase=cleansing_profile_isolation|result=PASS|utec_maestrias=allowed|pacifico_maestrias=blocked|utec_own_rule=blocked|cross_profile_leak=0")' \
  >"$out/cleansing_profile_isolation.log" 2>&1 \
  || { cat "$out/cleansing_profile_isolation.log"; fail cleansing_profile_isolation PROFILE_SCOPE_ASSERTION; }
cat "$out/cleansing_profile_isolation.log"

utec_snapshot_counts="$(docker exec "$pg" psql -X -U postgres -d "$DATABASE" -Atqc \
  "SELECT (SELECT count(*) FROM public.institutions WHERE id='50d8779c-54fd-437e-b941-e817e202e60c') || '|' || (SELECT count(*) FROM public.institution_site_profiles WHERE institution_id='50d8779c-54fd-437e-b941-e817e202e60c') || '|' || (SELECT count(*) FROM public.staging_raw WHERE id='a1d10e6a-0058-4798-82ba-9cf86e0b5077')")"
[[ "$utec_snapshot_counts" == "1|1|1" ]] || fail utec_pg17_snapshot FIXTURE_ROWS_MISSING
printf 'phase=utec_pg17_snapshot|result=PASS|institution=1|profile=1|staging=1\n'
utec_lot_log="$out/utec_reviewed_exact_manifest.log"
if ! docker run "${common_docker_args[@]}" --env GITHUB_RUN_ID=9000006 \
    "$APP_IMAGE" /opt/venv/bin/python /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
    /workspace/tests/fg2_full_pipeline_pg17/prepare_approved_lot.py --utec-reviewed-exact \
    >"$utec_lot_log" 2>&1; then
  cat "$utec_lot_log"
  fail utec_reviewed_exact_manifest SNAPSHOT_OR_PROFILE_MISMATCH
fi
cat "$utec_lot_log"

rotation_probe_log="$out/utec_default_rotation_rejected.log"
if docker run "${approved_docker_args[@]}" --env GITHUB_RUN_ID=9000007 \
    --env FG2_APPROVED_LOT_SELECTION=rotation_prefix \
    "$APP_IMAGE" /opt/venv/bin/python /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
    /workspace/tests/fg2_full_pipeline_pg17/prepare_approved_lot.py --verify-utec-rotation-rejected \
    >"$rotation_probe_log" 2>&1; then
  grep -q '^phase=utec_default_rotation|result=PASS|utec=rejected|reason=outside_eligible_rotation_prefix$' \
    "$rotation_probe_log" || { cat "$rotation_probe_log"; fail utec_default_rotation EXPECTED_REJECTION_NOT_DEMONSTRATED; }
else
  cat "$rotation_probe_log"
  fail utec_default_rotation SELECTOR_PROBE_FAILED
fi
grep -q '^phase=utec_default_rotation|result=PASS|utec=rejected|reason=outside_eligible_rotation_prefix$' \
  "$rotation_probe_log" || { cat "$rotation_probe_log"; fail utec_default_rotation EXPECTED_REJECTION_NOT_DEMONSTRATED; }
cat "$rotation_probe_log"

run_approved_master \
  utec_reviewed_exact_harvest 9000006 false responses_initial.json reviewed_exact \
  fixture-utec-reviewed-exact-new-discovery "$run_dir/fg2-approved-lot.json"
printf 'phase=utec_duration_conflict_fixture|result=SET|profile_regex=18_months|provider=1_month_maestria|source=captured_html_plus_local_openai_http\n'
docker run --pull=never --rm --network none --read-only --tmpfs /tmp:rw,noexec,nosuid,size=32m \
  --mount "type=bind,src=$events,dst=/run/events.jsonl,readonly" \
  "$APP_IMAGE" /opt/venv/bin/python -c 'import json,pathlib,sys; rows=[json.loads(x) for x in pathlib.Path("/run/events.jsonl").read_text().splitlines() if x]; picked=[x for x in rows if x.get("run_id")=="9000006" and x.get("boundary")=="harvester_budget"]; ok=len(picked)==1 and picked[0].get("host")=="posgrado.utec.edu.pe" and picked[0].get("path")=="/maestrias/ciencia-de-datos-inteligencia-artificial" and picked[0].get("status")==200 and picked[0].get("pinned") is True and not [x for x in picked if x.get("host") in {"certus.edu.pe","www.certus.edu.pe"}]; ok or sys.exit("phase=utec_reviewed_exact_http_scope|result=FAIL|code=unexpected_source_request_set"); print("phase=utec_reviewed_exact_http_scope|result=PASS|requests=1|target=approved_utec_detail|pinned=true|certus=0|robots=0|sitemaps=0")' \
  >"$out/utec_reviewed_exact_http_scope.log" 2>&1 \
  || { cat "$out/utec_reviewed_exact_http_scope.log"; fail utec_reviewed_exact_http_scope SOURCE_SCOPE_ASSERTION; }
cat "$out/utec_reviewed_exact_http_scope.log"

run_worker utec_reviewed_exact_cleansing cleansing_worker.py 9000006 success false reviewed_exact
run_worker_with_openai_http_fixture \
  utec_reviewed_exact_enrichment enrichment_worker.py 9000006 success success false valid reviewed_exact "" one_month_masters
run_worker utec_reviewed_exact_sync sync_vector_worker.py 9000006 success false reviewed_exact
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 \
  -c "SELECT set_config('fg2.fixture_expected_staging',(SELECT count(*)::text FROM public.staging_raw),false), set_config('fg2.fixture_expected_cleansed',(SELECT count(*)::text FROM public.cleansed_programs),false), set_config('fg2.fixture_expected_enriched',(SELECT count(*)::text FROM public.enriched_programs),false), set_config('fg2.fixture_expected_courses',(SELECT count(*)::text FROM public.courses),false)" \
  -f /fixture/assert_state.sql >"$out/utec_reviewed_exact_postflight.log"
cat "$out/utec_reviewed_exact_postflight.log"
docker run "${common_docker_args[@]}" --env GITHUB_RUN_ID=9000006 \
  "$APP_IMAGE" /opt/venv/bin/python /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
  /workspace/tests/fg2_full_pipeline_pg17/verify_admin_queue.py --utec-reviewed-exact \
  >"$out/utec_reviewed_exact_admin.log" 2>&1 \
  || { cat "$out/utec_reviewed_exact_admin.log"; fail utec_reviewed_exact_admin_queue ADMIN_RPC_ASSERTION; }
cat "$out/utec_reviewed_exact_admin.log"

# Replaying completed non-empty exact scopes must fail at zero effective work.
# The cleansing case below uses a fresh pending identity so protected processed
# or discarded rows are never reopened to manufacture the regression.
enrichment_zero_offset="$(wc -l <"$events")"
run_worker utec_reviewed_exact_enrichment_zero_rejected enrichment_worker.py 9000006 failure false reviewed_exact
grep -q 'FG2_REVIEWED_EXACT_PROGRESS stage=enrichment result=FAIL category=zero_effective_enrichments' \
  "$out/utec_reviewed_exact_enrichment_zero_rejected.log" \
  || fail utec_reviewed_exact_enrichment_zero_rejected PROGRESS_FAILURE_NOT_REPORTED
assert_no_successful_db_writes_since utec_reviewed_exact_enrichment_zero_rejected "$enrichment_zero_offset"

sync_zero_offset="$(wc -l <"$events")"
run_worker utec_reviewed_exact_sync_zero_rejected sync_vector_worker.py 9000006 failure false reviewed_exact
grep -q 'FG2_REVIEWED_EXACT_PROGRESS stage=sync result=FAIL category=zero_effective_syncs' \
  "$out/utec_reviewed_exact_sync_zero_rejected.log" \
  || fail utec_reviewed_exact_sync_zero_rejected PROGRESS_FAILURE_NOT_REPORTED
assert_no_successful_db_writes_since utec_reviewed_exact_sync_zero_rejected "$sync_zero_offset"

docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -c \
  "INSERT INTO public.staging_raw (id,institution_id,url,raw_name,raw_description,raw_html,status,content_hash,effective_url,canonical_url,metadata) VALUES ('a1d10e6a-0058-4798-82ba-9cf86e0b5088','50d8779c-54fd-437e-b941-e817e202e60c','https://posgrado.utec.edu.pe/utec-only/zero-progress','Programa sintético excluido por regla propia UTEC','Fixture sintético de progreso cero','<html><body>UTEC zero progress fixture</body></html>','discovered','5932ff8e8c9f5710b12a885f404ec13f147e122a6e4e1d0409a0cbc6e807b004','https://posgrado.utec.edu.pe/utec-only/zero-progress','https://posgrado.utec.edu.pe/utec-only/zero-progress','{\"fixture_case\":\"reviewed_exact_zero_progress\"}'::jsonb)" \
  >/dev/null
zero_manifest_log="$out/utec_zero_progress_manifest.log"
docker run "${common_docker_args[@]}" --env GITHUB_RUN_ID=9000007 \
  "$APP_IMAGE" /opt/venv/bin/python /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
  /workspace/tests/fg2_full_pipeline_pg17/prepare_approved_lot.py --utec-zero-progress \
  >"$zero_manifest_log" 2>&1 \
  || { cat "$zero_manifest_log"; fail utec_zero_progress_manifest LOT_OR_COHORT_BINDING_FAILED; }
cat "$zero_manifest_log"
zero_transition="$(docker exec "$pg" psql -X -U postgres -d "$DATABASE" -Atqc \
  "UPDATE public.staging_raw SET status='pending' WHERE id='a1d10e6a-0058-4798-82ba-9cf86e0b5088'::uuid AND institution_id='50d8779c-54fd-437e-b941-e817e202e60c'::uuid AND url='https://posgrado.utec.edu.pe/utec-only/zero-progress' AND status='discovered' AND content_hash='5932ff8e8c9f5710b12a885f404ec13f147e122a6e4e1d0409a0cbc6e807b004' RETURNING status || '|' || content_hash")"
[[ "$zero_transition" == "pending|5932ff8e8c9f5710b12a885f404ec13f147e122a6e4e1d0409a0cbc6e807b004" ]] \
  || fail utec_zero_progress_manifest DISCOVERY_TO_PENDING_FIXTURE_TRANSITION_FAILED
zero_cohort_sha="$(sed -nE 's/^phase=utec_zero_progress_manifest\|result=PASS\|selection=reviewed_exact\|lot_sha256=[0-9a-f]{64}\|cohort_sha256=([0-9a-f]{64})\|scope=1\|stage=pending_after_discovery\|provider=not_started\|export_mode=0644\|digest_preserved=true$/\1/p' "$zero_manifest_log")"
[[ "$zero_cohort_sha" =~ ^[0-9a-f]{64}$ ]] || fail utec_zero_progress_manifest EXPORTED_DIGEST_MISSING
zero_manifest_source="$run_dir/fg2-zero-progress-cohort.json"
if ! manifest_sha="$(artifact_sha256 "$zero_manifest_source")" || [[ "$manifest_sha" != "$zero_cohort_sha" ]]; then
  fail utec_zero_progress_manifest EXPORTED_COHORT_DIGEST_MISMATCH
fi
# The exported file is already readable and this is the final worker case.
# Consume it directly: replacing a container-owned file in the sticky shared
# run directory is denied to a different host UID even though the file is 0644.
manifest="$zero_manifest_source"
printf 'phase=utec_zero_progress_manifest_transfer|result=PASS|mode=0644|sha256=%s|digest_preserved=true|copy=not_required\n' "$manifest_sha"
cleansing_zero_offset="$(wc -l <"$events")"
run_worker utec_reviewed_exact_cleansing_zero_rejected cleansing_worker.py 9000007 failure false reviewed_exact
grep -q 'FG2_REVIEWED_EXACT_PROGRESS stage=cleansing result=FAIL category=zero_cleansed_promotions' \
  "$out/utec_reviewed_exact_cleansing_zero_rejected.log" \
  || fail utec_reviewed_exact_cleansing_zero_rejected PROGRESS_FAILURE_NOT_REPORTED
assert_single_staging_discard_since utec_reviewed_exact_cleansing_zero_rejected "$cleansing_zero_offset"
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 <<'SQL' >"$out/utec_reviewed_exact_cleansing_zero_postflight.log"
DO $$
DECLARE target public.staging_raw%ROWTYPE;
BEGIN
  SELECT * INTO STRICT target FROM public.staging_raw
  WHERE id='a1d10e6a-0058-4798-82ba-9cf86e0b5088'::uuid;
  IF target.status <> 'discarded'
     OR target.content_hash <> '5932ff8e8c9f5710b12a885f404ec13f147e122a6e4e1d0409a0cbc6e807b004'
     OR target.metadata->>'discard_reason' <> 'hard_db_exclusion:/utec-only/'
     OR EXISTS (SELECT 1 FROM public.cleansed_programs WHERE staging_id=target.id)
     OR EXISTS (SELECT 1 FROM public.enriched_programs e JOIN public.cleansed_programs c ON c.id=e.cleansed_id WHERE c.staging_id=target.id)
     OR EXISTS (SELECT 1 FROM public.courses WHERE institution_id=target.institution_id AND lower(rtrim(split_part(url,'?',1),'/'))=lower(rtrim(split_part(target.url,'?',1),'/'))) THEN
    RAISE EXCEPTION 'reviewed_exact_zero_progress_side_effect_assertion';
  END IF;
END $$;
SELECT 'phase=utec_reviewed_exact_cleansing_zero_postflight|result=PASS|worker=FAIL|row=discarded_by_own_rule|downstream=0|provider=0|sync=not_started';
SQL
cat "$out/utec_reviewed_exact_cleansing_zero_postflight.log"

docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 \
  -f /fixture/assert_fill_only_recovery.sql >"$out/fg2_fill_only_recovery.log"
cat "$out/fg2_fill_only_recovery.log"
fi

# Exercise the exact workflow CLI as fresh module subprocesses. The child env
# clears inherited PYTHONPATH and sets only controlled fixture/bootstrap paths
# for the synthetic PostgREST/provider boundary. Commands still run via `-m`
# from the repository root, matching the workflow's module invocation.
cli_course_id='76000000-0000-0000-0000-000000000001'
cli_staging_id='76000000-0000-0000-0000-000000000002'
cli_cleansed_id='76000000-0000-0000-0000-000000000003'
cli_enriched_id='76000000-0000-0000-0000-000000000004'
cli_url='https://analytics.fg2.example/programa/cli-mode'
docker exec -i "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 <<SQL >/dev/null
INSERT INTO public.staging_raw (
  id,institution_id,url,canonical_url,effective_url,raw_name,raw_description,
  raw_html,status,content_hash,metadata
) VALUES (
  '$cli_staging_id','20000000-0000-0000-0000-000000000001','$cli_url','$cli_url','$cli_url',
  'Synthetic CLI mode course','Synthetic CLI source description',
  '<html><body>synthetic CLI mode source</body></html>','processed',
  encode(sha256(convert_to('<html><body>synthetic CLI mode source</body></html>','UTF8')),'hex'),
  '{"fixture_case":"fg2_fill_only_cli_subprocess"}'::jsonb
);
INSERT INTO public.cleansed_programs (
  id,staging_id,institution_id,url,canonical_url,effective_url,
  clean_name,clean_description,modality,status,metadata
) VALUES (
  '$cli_cleansed_id','$cli_staging_id','20000000-0000-0000-0000-000000000001',
  '$cli_url','$cli_url','$cli_url','Synthetic CLI mode course',
  'Synthetic CLI source description',NULL,'enriched',
  '{"fixture_case":"fg2_fill_only_cli_subprocess"}'::jsonb
);
INSERT INTO public.enriched_programs (
  id,cleansed_id,institution_id,url,official_name,duration_text,
  curriculum_summary,modality,status,metadata,provider_used,is_mock_data
) VALUES (
  '$cli_enriched_id','$cli_cleansed_id','20000000-0000-0000-0000-000000000001',
  '$cli_url','Synthetic CLI mode course',NULL,NULL,NULL,'synced',
  '{"field_provenance":{}}'::jsonb,'OpenAI',false
);
INSERT INTO public.courses (
  id,institution_id,name,slug,url,mode,duration,is_active,is_verified,
  last_404_at,provider_used,is_mock_data
) VALUES (
  '$cli_course_id','20000000-0000-0000-0000-000000000001',
  'Synthetic CLI mode course','synthetic-cli-mode-course','$cli_url',
  NULL,NULL,true,true,NULL,'OpenAI',false
);
INSERT INTO public.course_editorial_state (
  course_id,editorial_status,quality_status,manual_overrides,missing_fields,
  field_sources,field_timestamps,version
) VALUES (
  '$cli_course_id','pending_review','pending','{}'::jsonb,
  ARRAY['category','mode','duration'],'{}'::jsonb,'{}'::jsonb,1
);
SQL
cli_seed_count="$(docker exec "$pg" psql -X -U postgres -d "$DATABASE" -Atqc \
  "SELECT count(*) FROM public.staging_raw WHERE id='$cli_staging_id'::uuid AND status='processed'")"
[[ "$cli_seed_count" == "1" ]] || fail fg2_fill_only_cli_seed PG17_ROW_NOT_COMMITTED
printf 'phase=fg2_fill_only_cli_seed|result=PASS|pg_rows=1|status=processed\n'

cli_docker_args=()
for ((index = 0; index < ${#common_docker_args[@]}; index++)); do
  argument="${common_docker_args[$index]}"
  if [[ "$argument" == '--env' ]]; then
    ((index += 1))
    value="${common_docker_args[$index]}"
    case "$value" in
      PYTHONPATH=*) value='PYTHONPATH=/workspace/tests/fg2_full_pipeline_pg17:/workspace/scripts:/workspace' ;;
      FG2_FIXTURE_PROVIDER_ADAPTER=1) value='FG2_FIXTURE_PROVIDER_HTTP=1' ;;
      GITHUB_EVENT_NAME=schedule) value='GITHUB_EVENT_NAME=workflow_dispatch' ;;
      AUTOMATION_ENABLED=true) value='AUTOMATION_ENABLED=false' ;;
    esac
    cli_docker_args+=(--env "$value")
  else
    cli_docker_args+=("$argument")
  fi
done
cli_docker_args+=(--mount "type=bind,src=$run_dir,dst=/workspace/.context/operaciones/fg2_fill_only/manifests")
cli_docker_args+=(--env FG2_FIXTURE_CAPTURE_STARTUP_DIAGNOSTICS=1)
cli_stdout="$run_dir/fg2_fill_only_cli_subprocess.stdout"
cli_stderr="$run_dir/fg2_fill_only_cli_subprocess.stderr"
if ! docker run --interactive "${cli_docker_args[@]}" \
    --env GITHUB_RUN_ID=9000008 --env OPENAI_API_KEY=synthetic-offline-provider-key \
    --env CF_API_TOKEN=unused --env CF_ACCOUNT_ID=synthetic-unused-account \
    --env FG2_FIXTURE_PROVIDER_HTTP=1 --env FG2_FIXTURE_PROVIDER_ADAPTER=0 \
    --env FG2_FIXTURE_CAPTURE_STARTUP_DIAGNOSTICS=1 \
    --env FG2_FIXTURE_RESPONSE_FILE=/workspace/tests/fg2_full_pipeline_pg17/responses_initial.json \
    "$APP_IMAGE" /opt/venv/bin/python - >"$cli_stdout" 2>"$cli_stderr" <<'PY'
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

root = Path.cwd()
if root != Path('/workspace'):
    raise SystemExit(f"cli_fixture_root_mismatch:{root}")
source_sha = os.environ['GITHUB_SHA']
manifest_path = '.context/operaciones/fg2_fill_only/manifests/FG2-FILL-CLI-PG17-SUBPROCESS.json'
request_path = Path('/run/fg2-fill-only-cli-request-set.json')
request_path.write_text(json.dumps({
    'requests': [{
        'request_id': 'FG2-CLI-PG17-SUBPROCESS-000001',
        'course_id': '76000000-0000-0000-0000-000000000001',
        'staging_id': '76000000-0000-0000-0000-000000000002',
        'cleansed_id': '76000000-0000-0000-0000-000000000003',
        'enriched_id': '76000000-0000-0000-0000-000000000004',
        'allowed_fields': ['mode'],
    }],
    'limits': {
        'max_entries': 1,
        'max_enrichment_requests': 1,
        'max_provider_attempts': 1,
        'max_http_requests': 0,
    },
}, separators=(',', ':')), encoding='utf-8')

child_env = os.environ.copy()
child_env.pop('PYTHONPATH', None)
# These explicit paths load the fixture boundary and imports; none is inherited
# from the caller. The subprocess cwd remains the repository root.
child_env['PYTHONPATH'] = '/workspace/tests/fg2_full_pipeline_pg17:/workspace/scripts:/workspace'
if child_env['PYTHONPATH'].split(os.pathsep) != [
    '/workspace/tests/fg2_full_pipeline_pg17', '/workspace/scripts', '/workspace',
]:
    raise SystemExit('cli_fixture_pythonpath_is_not_isolated')
child_env['FG2_FIXTURE_PROVIDER_HTTP'] = '1'
child_env['FG2_FIXTURE_PROVIDER_ADAPTER'] = '0'
child_env['FG2_FIXTURE_CAPTURE_STARTUP_DIAGNOSTICS'] = '1'
child_env['GITHUB_RUN_ID'] = '9000008'
python = '/opt/venv/bin/python'
module = 'scripts.core.fg2_fill_only_recovery'
base = [python, '-m', module, '--manifest', manifest_path]
events_path = Path('/run/fg2-http-events.jsonl')

from scripts.shared.db_client import get_db_client
staging_probe = get_db_client().select_pipeline_raise(
    'staging_raw',
    filters='id=eq.76000000-0000-0000-0000-000000000002',
    columns='id,institution_id,url,status,raw_name,raw_html,content_hash',
    limit=2,
)
if not isinstance(staging_probe, list) or len(staging_probe) != 1:
    raise SystemExit(f'CLI fixture staging seed is not visible through PostgREST: rows={staging_probe!r}')
print('phase=fg2_fill_only_cli_seed_readback|result=PASS|rows=1|source=postgrest')

def events():
    rows = []
    if events_path.exists():
        for line in events_path.read_text(encoding='utf-8').splitlines():
            if line.strip():
                row = json.loads(line)
                if row.get('run_id') == '9000008':
                    rows.append(row)
    return rows

def run_cli(label, args, env, expected_code):
    result = subprocess.run(
        args, cwd=root, env=env, text=True, encoding='utf-8',
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    # Keep diagnostics byte-for-byte visible on the harness stderr. Nothing is
    # filtered or rewritten, and the CLI stdout is validated independently.
    if result.stderr:
        sys.stderr.write(result.stderr)
        sys.stderr.flush()
    if result.returncode != expected_code:
        sys.stderr.write(f'CLI {label} exit={result.returncode}, expected={expected_code}\n')
        sys.stderr.write(f'CLI {label} stdout:\n{result.stdout}\n')
        raise SystemExit(2)
    return result

def parse_json_stdout(label, result):
    if not result.stdout.endswith('\n') or result.stdout.count('\n') != 1:
        sys.stderr.write(f'CLI {label} stdout is not exactly one JSON line:\n{result.stdout}\n')
        raise SystemExit(2)
    try:
        value = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        sys.stderr.write(f'CLI {label} stdout is not parseable JSON: {exc}\n{result.stdout}\n')
        raise SystemExit(2)
    if not isinstance(value, dict):
        raise SystemExit(f'CLI {label} JSON root is not an object')
    return value

builder = run_cli('builder', [
    python, '-m', module, '--build-from-requests', str(request_path),
    '--candidate-sha', source_sha, '--manifest-id', 'FG2-FILL-CLI-PG17-SUBPROCESS',
    '--manifest-output', manifest_path,
], child_env, 0)
builder_json = parse_json_stdout('builder', builder)
manifest_file = root / manifest_path
manifest_raw = manifest_file.read_bytes()
digest = hashlib.sha256(manifest_raw).hexdigest()
if builder_json.get('manifest_sha256') != digest or builder_json.get('entry_count') != 1:
    raise SystemExit('CLI builder JSON digest/count differs from actual manifest bytes')
print(f"phase=fg2_fill_only_cli_builder|result=PASS|entries=1|manifest_sha256={digest}")

workflow_args = base + ['--manifest-sha256', digest, '--candidate-sha', source_sha]
workflow_env = child_env.copy()
workflow_env.update({
    'MANIFEST_PATH': manifest_path,
    'MANIFEST_SHA256': digest,
    'PAYLOAD_SHA': source_sha,
    'SUPABASE_URL': 'http://postgrest:3000',
    'NEXT_PUBLIC_SUPABASE_URL': 'http://postgrest:3000',
    'NEXT_SUPABASE_PUBLISHABLE_KEY': os.environ['FG2_FIXTURE_PUBLISHABLE_API_KEY'],
    'NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY': os.environ['FG2_FIXTURE_PUBLISHABLE_API_KEY'],
    'NEXT_SUPABASE_SECRET_KEY': os.environ['FG2_FIXTURE_SECRET_API_KEY'],
    'OPENAI_API_KEY': 'synthetic-offline-provider-key',
    'CF_API_TOKEN': 'unused',
    'CF_ACCOUNT_ID': 'synthetic-unused-account',
    'GITHUB_EVENT_NAME': 'workflow_dispatch',
    'GITHUB_REF': 'refs/heads/main',
    'GITHUB_SHA': source_sha,
    'FG2_FILL_ONLY_EXECUTION_SHA': source_sha,
    'FG2_FILL_ONLY_APPLY_AUTHORIZED': 'true',
    'FG2_FILL_ONLY_AUTHORIZATION_ID': 'FG2-FILL-DML-PG17-CLI-000001',
    'FG2_FILL_ONLY_AUTHORIZED_MANIFEST_SHA256': digest,
    'FG2_FILL_ONLY_AUTHORIZED_PAYLOAD_SHA': source_sha,
    'AUTOMATION_ENABLED': 'false',
    'PRODUCTION_WRITERS_PAUSED': 'false',
})

before_negative = events()
bad_digest_args = base + [
    '--manifest-sha256', '0' * 64, '--candidate-sha', source_sha, '--preflight',
]
bad_digest = run_cli('negative_digest', bad_digest_args, child_env, 1)
if bad_digest.stdout or 'fill-only manifest digest mismatch' not in bad_digest.stderr:
    raise SystemExit('CLI bad-digest negative did not fail closed on stderr with empty stdout')
if events() != before_negative:
    raise SystemExit('CLI bad-digest negative caused a database/provider event')
print('phase=fg2_fill_only_cli_negative_digest|result=PASS|exit=1|stdout=empty|effects=0')

before_negative = events()
unauthorized_env = workflow_env.copy()
unauthorized_env['FG2_FILL_ONLY_APPLY_AUTHORIZED'] = 'false'
unauthorized = run_cli('negative_apply_gate', workflow_args + ['--apply'], unauthorized_env, 1)
if unauthorized.stdout or 'fill-only apply authorization gate is false' not in unauthorized.stderr:
    raise SystemExit('CLI unauthorized Apply did not fail closed on stderr with empty stdout')
if events() != before_negative:
    raise SystemExit('CLI unauthorized Apply caused a database/provider event')
print('phase=fg2_fill_only_cli_negative_apply|result=PASS|exit=1|stdout=empty|effects=0')

preflight = run_cli('preflight', workflow_args + ['--preflight'], workflow_env, 0)
preflight_json = parse_json_stdout('preflight', preflight)
if not preflight_json.get('read_only') or preflight_json.get('enrichment_requests_required') != 1:
    raise SystemExit('CLI preflight did not identify exactly one provider-backed request')
if 'DB_CLIENT: Falling back to standard dotenv search' not in preflight.stderr:
    raise SystemExit('CLI preflight DB diagnostic was not preserved on stderr')
print('phase=fg2_fill_only_cli_workflow_preflight|result=PASS|exit=0|json=valid|provider_requests=1|stderr_diagnostic=visible')

apply = run_cli('apply', workflow_args + ['--apply'], workflow_env, 0)
apply_json = parse_json_stdout('apply', apply)
outcomes = apply_json.get('outcomes')
if not isinstance(outcomes, list) or len(outcomes) != 1:
    raise SystemExit('CLI Apply returned an unexpected result shape')
outcome = outcomes[0]
if (
    outcome.get('result') != 'applied'
    or outcome.get('provider_attempts') != 1
    or not isinstance(outcome.get('writes'), int)
    or outcome['writes'] < 1
):
    raise SystemExit(f'CLI Apply did not perform the exact synthetic fill: {outcome}')
provider_events = [
    row for row in events()
    if row.get('boundary') == 'provider_loopback' and row.get('provider') == 'OpenAI'
]
if len(provider_events) != 1 or provider_events[0].get('status') != 200 or not provider_events[0].get('valid_schema_request'):
    raise SystemExit(f'CLI Apply did not use one valid synthetic provider call: {provider_events}')
if 'DB_CLIENT: Falling back to standard dotenv search' not in apply.stderr:
    raise SystemExit('CLI Apply DB diagnostic was not preserved on stderr')
print(
    'phase=fg2_fill_only_cli_workflow_apply|result=PASS|exit=0|json=valid|'
    f'provider=synthetic_openai|attempts=1|logical_write_rows={outcome["writes"]}'
)

verify = run_cli('verify', workflow_args + ['--verify'], workflow_env, 0)
verify_json = parse_json_stdout('verify', verify)
verified = verify_json.get('outcomes')
if not verify_json.get('read_only') or not isinstance(verified, list) or len(verified) != 1:
    raise SystemExit('CLI Verify returned an unexpected result shape')
if verified[0].get('status') != 'applied' or verified[0].get('applied_fields') != ['mode']:
    raise SystemExit(f'CLI Verify did not confirm exact mode-only ledger result: {verified}')
if any(verified[0].get(key) != 'PASS' for key in (
    'course_preserved_snapshot', 'enriched_preserved_snapshot',
    'editorial_status_and_overrides', 'h2_quality_v2',
)):
    raise SystemExit(f'CLI Verify did not confirm preservation/quality: {verified[0]}')
if 'DB_CLIENT: Falling back to standard dotenv search' not in verify.stderr:
    raise SystemExit('CLI Verify DB diagnostic was not preserved on stderr')
print('phase=fg2_fill_only_cli_workflow_verify|result=PASS|exit=0|json=valid|status=applied|fields=mode|read_only=true')
print('phase=fg2_fill_only_cli_subprocess|result=PASS|cwd=repo_root|module_invocation=true|inherited_pythonpath=cleared|provider=synthetic|database=ephemeral_pg17')
PY
then
  cat "$cli_stderr" >&2
  cat "$cli_stdout"
  fail fg2_fill_only_cli_subprocess VALIDATION_FAILED
fi
cat "$cli_stderr" >&2
cat "$cli_stdout"
docker exec -i "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 <<SQL >"$out/fg2_fill_only_cli_postflight.log"
DO \$\$
DECLARE
  course_row public.courses%ROWTYPE;
  enriched_row public.enriched_programs%ROWTYPE;
  editorial_row public.course_editorial_state%ROWTYPE;
  ledger_row public.fg2_fill_only_recovery_requests%ROWTYPE;
BEGIN
  SELECT * INTO STRICT course_row FROM public.courses WHERE id='$cli_course_id'::uuid;
  SELECT * INTO STRICT enriched_row FROM public.enriched_programs WHERE id='$cli_enriched_id'::uuid;
  SELECT * INTO STRICT editorial_row FROM public.course_editorial_state WHERE course_id='$cli_course_id'::uuid;
  SELECT * INTO STRICT ledger_row FROM public.fg2_fill_only_recovery_requests
    WHERE request_id='FG2-CLI-PG17-SUBPROCESS-000001';
  IF course_row.mode IS DISTINCT FROM 'Remoto'
     OR enriched_row.modality IS DISTINCT FROM 'Remoto'
     OR enriched_row.metadata->'field_provenance'->'modality'->>'source' IS DISTINCT FROM 'provider'
     OR enriched_row.metadata->'field_provenance'->'modality'->>'cleansed_id' IS DISTINCT FROM '$cli_cleansed_id'
     OR enriched_row.metadata->'field_provenance'->'modality'->>'staging_id' IS DISTINCT FROM '$cli_staging_id'
     OR enriched_row.metadata->'field_provenance'->'modality'->>'institution_id' IS DISTINCT FROM '20000000-0000-0000-0000-000000000001'
     OR editorial_row.editorial_status IS DISTINCT FROM 'pending_review'
     OR editorial_row.manual_overrides IS DISTINCT FROM '{}'::jsonb
     OR ledger_row.state IS DISTINCT FROM 'applied'
     OR ledger_row.applied_fields IS DISTINCT FROM ARRAY['mode']::text[]
     OR EXISTS (SELECT 1 FROM public.courses_public_effective WHERE id='$cli_course_id'::uuid) THEN
    RAISE EXCEPTION 'fg2_fill_only_cli_postflight_assertion_failed';
  END IF;
END \$\$;
SELECT 'phase=fg2_fill_only_cli_postflight|result=PASS|field=mode|lineage=exact|editorial=pending_review|public=0|ledger=applied';
SQL
cat "$out/fg2_fill_only_cli_postflight.log"

if [[ "${FG2_CLI_SUBPROCESS_ONLY:-0}" == "1" ]]; then
  printf 'phase=fg2_fill_only_cli_pg17|result=PASS|database=ephemeral_pg17|production=untouched\n'
else
  printf 'phase=fg2_full_pipeline_pg17|result=PASS|initial_courses=6|post272_recovery_stations=Enrichment+Sync|post272_refresh_synced=5|out_of_scope_excluded=1|discovery_only_unchanged=2|utec_reviewed_exact=Harvest+Cleansing+Enrichment+Sync+Admin|public_effective=0|provider_boundary=synthetic_loopback_openai|harvest_cleansing_replayed=false\n'
fi
printf 'phase=limits|result=LOCAL_EVIDENCE_ONLY|network=internal_no_egress|db=ephemeral_pg17|production=untouched\n'
