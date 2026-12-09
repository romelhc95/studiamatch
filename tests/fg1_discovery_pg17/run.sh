#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
FIXTURE="$ROOT/tests/fg1_discovery_pg17"
readonly ROOT FIXTURE
readonly PG_IMAGE='postgres:17'
readonly PGRST_IMAGE='postgrest/postgrest:v13.0.7'
readonly APP_IMAGE='studiamatch-h3req1:20261009-v3'
readonly PG_IMAGE_ID='sha256:d74eeac9a635390a49bc21bd49fccd973de707e2a53a76ac49b552b8712ec46f'
readonly PGRST_IMAGE_ID='sha256:0a46780309a604cdc8b56c776c6e5e15788ce58174d709e40459ab5a2d44d228'
readonly APP_IMAGE_ID='sha256:5a1c95a749ec56d332265bc161c3d0b9da497d31349911d4f19abfeacc12ca63'
readonly DATABASE='fg1_discovery_fixture'

suffix="$(od -An -N4 -tx1 /dev/urandom | tr -d ' \n')"
net="fg1-discovery-${suffix}-net"
pg="fg1-discovery-${suffix}-pg17"
pgrst="fg1-discovery-${suffix}-postgrest"
out="$(mktemp -d /tmp/fg1-discovery-pg17.XXXXXX)"
run_dir="$out/run"
mkdir -p "$run_dir/concurrency"
chmod 711 "$out"
chmod 777 "$run_dir" "$run_dir/concurrency"
jwt_secret="$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')"
pg_password="$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')"
fixture_service_key="sb_secret_${jwt_secret}"
export NEXT_SUPABASE_SECRET_KEY="$fixture_service_key"

net_id=''
pg_id=''
pgrst_id=''

fail() {
  printf 'phase=%s|result=FAIL|code=%s\n' "$1" "$2" >&2
  exit 2
}

cleanup() {
  local status=$?
  trap - EXIT
  local containers=()
  [[ -n "$pgrst_id" ]] && containers+=("$pgrst_id")
  [[ -n "$pg_id" ]] && containers+=("$pg_id")
  if ((${#containers[@]})); then docker rm -f "${containers[@]}" >/dev/null 2>&1 || true; fi
  [[ -n "$net_id" ]] && docker network rm "$net_id" >/dev/null 2>&1 || true
  if (( status == 0 )); then
    rm -rf "$out"
  else
    printf 'phase=fixture_diagnostics|result=RETAINED|path=%s\n' "$out" >&2
  fi
  exit "$status"
}
trap cleanup EXIT

for image in "$PG_IMAGE" "$PGRST_IMAGE" "$APP_IMAGE"; do
  actual="$(docker image inspect --format '{{.Id}}' "$image" 2>/dev/null)" || fail preflight PINNED_IMAGE_NOT_AVAILABLE
  case "$image" in
    "$PG_IMAGE") expected="$PG_IMAGE_ID" ;;
    "$PGRST_IMAGE") expected="$PGRST_IMAGE_ID" ;;
    *) expected="$APP_IMAGE_ID" ;;
  esac
  [[ "$actual" == "$expected" ]] || fail preflight PINNED_IMAGE_MISMATCH
done
for name in "$net" "$pg" "$pgrst"; do
  if docker network inspect "$name" >/dev/null 2>&1 || docker container inspect "$name" >/dev/null 2>&1; then
    fail preflight RANDOM_RESOURCE_COLLISION
  fi
done

net_id="$(docker network create --internal --driver bridge "$net")"
pg_id="$(docker run --pull=never --detach --name "$pg" --network "$net" --network-alias pg \
  --cpus 2 --memory 2g --tmpfs /var/lib/postgresql/data:rw,noexec,nosuid,size=1g \
  --env POSTGRES_DB="$DATABASE" --env POSTGRES_USER=postgres --env POSTGRES_PASSWORD="$pg_password" \
  --mount "type=bind,src=$FIXTURE/fixture_schema.sql,dst=/fixture/schema.sql,readonly" \
  --mount "type=bind,src=$FIXTURE/seed_pro_snapshot.sql,dst=/fixture/seed.sql,readonly" \
  --mount "type=bind,src=$FIXTURE/seed_selector_cases.sql,dst=/fixture/selector.sql,readonly" \
  "$PG_IMAGE")"
ready=0
for _ in $(seq 1 45); do
  if docker exec "$pg" psql -X -U postgres -d "$DATABASE" -Atqc 'SELECT 1' >/dev/null 2>&1; then ready=1; break; fi
  sleep 1
done
(( ready == 1 )) || fail pg17 PG17_READINESS_TIMEOUT
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/schema.sql >/dev/null
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/seed.sql >/dev/null
printf 'phase=pg17_seed|result=PASS|postgres=17|configured_snapshot_rows=10|profile_rows=10|production=untouched\n'

pgrst_id="$(docker run --pull=never --detach --name "$pgrst" --network "$net" --network-alias postgrest \
  --cpus 1 --memory 768m --read-only --tmpfs /tmp:rw,noexec,nosuid,size=64m \
  --env PGRST_DB_URI="postgres://postgres:${pg_password}@pg:5432/${DATABASE}" \
  --env PGRST_DB_SCHEMAS=public --env PGRST_DB_ANON_ROLE=anon \
  --env PGRST_JWT_SECRET="$jwt_secret" --env PGRST_LOG_LEVEL=error \
  "$PGRST_IMAGE")"

if ! docker run --pull=never --rm --network "$net" --read-only --user 1000:1000 \
    --env PYTHONDONTWRITEBYTECODE=1 "$APP_IMAGE" python -c '
import time
import urllib.error
import urllib.request

deadline = time.monotonic() + 45
while time.monotonic() < deadline:
    try:
        urllib.request.urlopen("http://postgrest:3000/institutions?select=id&limit=1", timeout=2).read()
        print("http_response=true")
        break
    except urllib.error.HTTPError as exc:
        # No API key is intentional; any HTTP status proves the server is up.
        print(f"http_response=true status={exc.code}")
        break
    except (urllib.error.URLError, TimeoutError, OSError):
        time.sleep(0.5)
else:
    raise SystemExit("postgrest_http_readiness_timeout")
' >"$run_dir/postgrest_readiness.log" 2>&1; then
  cat "$run_dir/postgrest_readiness.log" >&2
  fail postgrest POSTGREST_READINESS_TIMEOUT
fi
printf 'phase=postgrest|result=PASS|version=v13.0.7|network=internal_only\n'

common_args=(
  --pull=never --rm --network "$net" --cpus 2 --memory 2g --read-only
  --tmpfs /tmp:rw,noexec,nosuid,size=64m --user 1000:1000 --workdir /workspace
  --env PYTHONDONTWRITEBYTECODE=1 --env PYTHON_DOTENV_DISABLED=1
  --env PYTHONPATH=/fixture-adapter:/workspace/scripts
  --env PYTHONUNBUFFERED=1 --env SUPABASE_URL=http://postgrest:3000
  --env NEXT_PUBLIC_SUPABASE_URL=http://postgrest:3000
  --env NEXT_SUPABASE_SECRET_KEY
  --env FG1_FIXTURE_JWT_SECRET="$jwt_secret"
  --env FG1_FIXTURE_DB_ROLE=service_role
  --env HTTP_PROXY= --env HTTPS_PROXY= --env ALL_PROXY= --env http_proxy= --env https_proxy= --env all_proxy=
  --env NO_PROXY='*' --env no_proxy='*'
  --mount "type=bind,src=$ROOT,dst=/workspace,readonly"
  --mount "type=bind,src=$FIXTURE,dst=/fixture-adapter,readonly"
)

run_cli() {
  local label="$1" config_path="$2" log_path="$3"
  shift 3
  local mounts=()
  if [[ -n "$config_path" ]]; then
    mounts+=(--mount "type=bind,src=$config_path,dst=/workspace/config/institution_sources.json,readonly")
  fi
  if docker run "${common_args[@]}" "${mounts[@]}" "$APP_IMAGE" \
      python scripts/core/discovery_institutions.py "$@" >"$log_path" 2>&1; then
    return 0
  else
    local status=$?
  fi
  printf 'phase=%s|result=COMMAND_EXIT|status=%s\n' "$label" "$status" >>"$log_path"
  return "$status"
}

sql() {
  docker exec "$pg" psql -X -U postgres -d "$DATABASE" -Atqc "$1"
}

base_log="$run_dir/workflow_inventory.log"
if ! run_cli workflow_inventory "" "$base_log"; then cat "$base_log" >&2; fail workflow_inventory COMMAND_FAILED; fi
rg -q 'SUMMARY: new_institutions=0 pending_profiles=0 skipped=10 errors=0' "$base_log" || fail workflow_inventory NOT_A_TEN_SOURCE_NOOP
[[ "$(sql 'SELECT count(*) FROM public.institutions')" == 10 ]] || fail workflow_inventory INSTITUTION_COUNT_CHANGED
[[ "$(sql 'SELECT count(*) FROM public.institution_site_profiles')" == 10 ]] || fail workflow_inventory PROFILE_COUNT_CHANGED
printf 'phase=workflow_inventory|result=PASS|command=python_scripts_core_discovery_institutions_py|sources=10|writes=0\n'

unknown_slug_log="$run_dir/canary_unknown_slug.log"
if run_cli unknown_source_slug "" "$unknown_slug_log" --source-slug fg1-source-not-in-versioned-config; then
  fail unknown_source_slug UNEXPECTED_SUCCESS
fi
rg -q 'source_slug not found in config/institution_sources.json: fg1-source-not-in-versioned-config' "$unknown_slug_log" || fail unknown_source_slug WRONG_FAILURE
[[ "$(sql 'SELECT count(*) FROM public.institutions')" == 10 ]] || fail unknown_source_slug MUTATED_INSTITUTIONS
[[ "$(sql 'SELECT count(*) FROM public.institution_site_profiles')" == 10 ]] || fail unknown_source_slug MUTATED_PROFILES
printf 'phase=unknown_source_slug|result=PASS|failure_before_database_access=true|rows_unchanged=true\n'

canary_log="$run_dir/canary_no_insert.log"
if ! docker run --env F10_PRODUCTION_CANARY_RUN_ID=fg1-local-canary "${common_args[@]}" "$APP_IMAGE" \
    python scripts/core/discovery_institutions.py --source-slug universidad-del-pacifico --no-insert \
    >"$canary_log" 2>&1; then cat "$canary_log" >&2; fail canary_no_insert COMMAND_FAILED; fi
rg -q 'SKIP: source=redacted already exists with a profile' "$canary_log" || fail canary_no_insert NOT_REDACTED_OR_NOT_SKIPPED
[[ "$(sql 'SELECT count(*) FROM public.institutions')" == 10 ]] || fail canary_no_insert MUTATED_INSTITUTIONS
printf 'phase=canary_no_insert|result=PASS|source_slug_filter=true|no_writes=true|redacted=true\n'

extra_log="$run_dir/new_institution.log"
if ! run_cli new_institution "$FIXTURE/extra_sources.json" "$extra_log"; then cat "$extra_log" >&2; fail new_institution COMMAND_FAILED; fi
rg -q 'SUMMARY: new_institutions=1 pending_profiles=1 skipped=10 errors=0' "$extra_log" || fail new_institution SUMMARY_MISMATCH
[[ "$(sql "SELECT count(*) FROM public.institutions WHERE slug='universidad-nueva-de-prueba'")" == 1 ]] || fail new_institution INSTITUTION_READBACK_MISSING
[[ "$(sql "SELECT count(*) FROM public.institution_site_profiles p JOIN public.institutions i ON i.id=p.institution_id WHERE i.slug='universidad-nueva-de-prueba' AND p.profile_status='pending_review' AND p.site_type IS NULL AND p.discovery_mode IS NULL AND p.seed_urls='[]'::jsonb AND NOT p.discovery_enabled AND NOT p.pipeline_enabled AND NOT p.production_enabled")" == 1 ]] || fail new_institution PROFILE_NOT_CLOSED
printf 'phase=new_institution|result=PASS|slug=universidad-nueva-de-prueba|profile=pending_review|gates=false|seeds=empty\n'

state_before="$(sql "SELECT md5((SELECT string_agg(concat_ws('|', id, slug, website_url, status, type), E'\\n' ORDER BY id) FROM public.institutions) || (SELECT string_agg(concat_ws('|', institution_id, profile_status, site_type, discovery_mode, discovery_enabled, pipeline_enabled, production_enabled, seed_urls), E'\\n' ORDER BY institution_id) FROM public.institution_site_profiles))")"
repeat_log="$run_dir/repeat.log"
if ! run_cli second_pass "$FIXTURE/extra_sources.json" "$repeat_log"; then cat "$repeat_log" >&2; fail second_pass COMMAND_FAILED; fi
rg -q 'SUMMARY: new_institutions=0 pending_profiles=0 skipped=11 errors=0' "$repeat_log" || fail second_pass NOT_IDEMPOTENT_NOOP
state_after="$(sql "SELECT md5((SELECT string_agg(concat_ws('|', id, slug, website_url, status, type), E'\\n' ORDER BY id) FROM public.institutions) || (SELECT string_agg(concat_ws('|', institution_id, profile_status, site_type, discovery_mode, discovery_enabled, pipeline_enabled, production_enabled, seed_urls), E'\\n' ORDER BY institution_id) FROM public.institution_site_profiles))")"
[[ "$state_before" == "$state_after" ]] || fail second_pass EXISTING_DATA_CHANGED
printf 'phase=second_pass|result=PASS|sources=11|writes=0|state_digest_stable=true\n'

docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -f /fixture/selector.sql >/dev/null
selector_log="$run_dir/selector.log"
if ! docker run "${common_args[@]}" "$APP_IMAGE" python -c '
from scripts.core.master_orchestrator import get_institutions
slugs = {row.get("slug") for row in get_institutions(limit=100, controlled=True)}
required = {"reviewed-fixture"}
forbidden = {"universidad-nueva-de-prueba", "disabled-fixture", "invalid-fixture", "circuit-fixture"}
if not required.issubset(slugs) or slugs.intersection(forbidden):
    raise SystemExit("fg2_selector_contract_failed")
print("phase=fg2_selector|result=PASS|reviewed_included=true|pending_disabled_invalid_circuit_excluded=true")
' >"$selector_log" 2>&1; then cat "$selector_log" >&2; fail fg2_selector COMMAND_FAILED; fi
rg -q 'pending_disabled_invalid_circuit_excluded=true' "$selector_log" || fail fg2_selector CONTRACT_MISMATCH

# A read-only role can see the complete snapshot but has no INSERT privilege.
readonly_log="$run_dir/read_only_insert_denied.log"
readonly_status=0
docker run "${common_args[@]}" --env FG1_FIXTURE_DB_ROLE=fg1_readonly \
  --mount "type=bind,src=$FIXTURE/one_source.json,dst=/workspace/config/institution_sources.json,readonly" \
  "$APP_IMAGE" python scripts/core/discovery_institutions.py >"$readonly_log" 2>&1 || readonly_status=$?
(( readonly_status != 0 )) || fail readonly_insert_denied UNAUTHORIZED_INSERT_ACCEPTED
rg -q 'http=403' "$readonly_log" || fail readonly_insert_denied ERROR_NOT_REPORTED
[[ "$(sql "SELECT count(*) FROM public.institutions WHERE slug='universidad-denegada'")" == 0 ]] || fail readonly_insert_denied ROW_WAS_WRITTEN
printf 'phase=readonly_insert_denied|result=PASS|exit_nonzero=true|rows_written=0\n'

# A failed source must not prevent a second source in the same manifest from
# succeeding; the committed first institution is counted despite its profile
# denial, and the second institution/profile are counted exactly once.
partial_log="$run_dir/profile_insert_failure.log"
partial_status=0
docker run "${common_args[@]}" --mount "type=bind,src=$FIXTURE/partial_sources.json,dst=/workspace/config/institution_sources.json,readonly" \
  "$APP_IMAGE" python scripts/core/discovery_institutions.py >"$partial_log" 2>&1 || partial_status=$?
(( partial_status != 0 )) || fail partial_profile_failure ERROR_WAS_HIDDEN
rg -q 'http=403' "$partial_log" || fail partial_profile_failure STATUS_NOT_REPORTED
rg -q 'partial=confirmed_institution_profile_unconfirmed' "$partial_log" || fail partial_profile_failure PARTIAL_COMMIT_NOT_REPORTED
rg -q 'SUMMARY: new_institutions=2 pending_profiles=1 skipped=0 errors=1' "$partial_log" || fail partial_profile_failure SUMMARY_MISMATCH
[[ "$(sql "SELECT count(*) FROM public.institutions WHERE slug='universidad-denegada'")" == 1 ]] || fail partial_profile_failure INSTITUTION_WAS_NOT_COMMITTED
[[ "$(sql "SELECT count(*) FROM public.institution_site_profiles p JOIN public.institutions i ON i.id=p.institution_id WHERE i.slug='universidad-denegada'")" == 0 ]] || fail partial_profile_failure PROFILE_UNEXPECTEDLY_PRESENT
[[ "$(sql "SELECT count(*) FROM public.institution_site_profiles p JOIN public.institutions i ON i.id=p.institution_id WHERE i.slug='universidad-parcial-valida' AND p.profile_status='pending_review' AND NOT p.discovery_enabled AND NOT p.pipeline_enabled AND NOT p.production_enabled")" == 1 ]] || fail partial_profile_failure SECOND_SOURCE_NOT_PROCESSED
printf 'phase=partial_profile_failure|result=PASS|exit_nonzero=true|institution_preserved=true|profile_missing=true\n'

docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -c \
  'DROP TRIGGER fg1_fixture_profile_deny ON public.institution_site_profiles; DROP FUNCTION public.fg1_deny_profile_for_test();' >/dev/null
repair_log="$run_dir/profile_reentry_repair.log"
if ! docker run "${common_args[@]}" --mount "type=bind,src=$FIXTURE/one_source.json,dst=/workspace/config/institution_sources.json,readonly" \
    "$APP_IMAGE" python scripts/core/discovery_institutions.py >"$repair_log" 2>&1; then cat "$repair_log" >&2; fail profile_reentry_repair COMMAND_FAILED; fi
[[ "$(sql "SELECT count(*) FROM public.institution_site_profiles p JOIN public.institutions i ON i.id=p.institution_id WHERE i.slug='universidad-denegada' AND p.profile_status='pending_review' AND NOT p.discovery_enabled AND NOT p.pipeline_enabled AND NOT p.production_enabled")" == 1 ]] || fail profile_reentry_repair PROFILE_NOT_RECOVERED_SAFELY
printf 'phase=profile_reentry_repair|result=PASS|institution_preserved=true|closed_profile_added=true\n'

# Commit succeeds but its response is lost at the client boundary. Reconcile
# by exact identity and create only the closed dependent profile.
lost_log="$run_dir/lost_response.log"
if ! docker run --env FG1_FIXTURE_LOST_RESPONSE_SLUG=universidad-respuesta-perdida "${common_args[@]}" \
    --mount "type=bind,src=$FIXTURE/ambiguous_commit_source.json,dst=/workspace/config/institution_sources.json,readonly" \
    "$APP_IMAGE" python scripts/core/discovery_institutions.py >"$lost_log" 2>&1; then cat "$lost_log" >&2; fail lost_response_reconcile COMMAND_FAILED; fi
rg -q 'SUMMARY: new_institutions=0 pending_profiles=1 skipped=0 errors=0' "$lost_log" || fail lost_response_reconcile SUMMARY_MISMATCH
[[ "$(sql "SELECT count(*) FROM public.institutions WHERE slug='universidad-respuesta-perdida'")" == 1 ]] || fail lost_response_reconcile DUPLICATE_OR_MISSING_INSTITUTION
[[ "$(sql "SELECT count(*) FROM public.institution_site_profiles p JOIN public.institutions i ON i.id=p.institution_id WHERE i.slug='universidad-respuesta-perdida' AND p.profile_status='pending_review' AND NOT p.discovery_enabled AND NOT p.pipeline_enabled AND NOT p.production_enabled")" == 1 ]] || fail lost_response_reconcile PROFILE_NOT_PENDING
printf 'phase=lost_response_reconcile|result=PASS|confirmed_row=1|second_insert=0|closed_profile=true\n'

# Same source submitted by two concurrent real PostgREST writers. Both start
# from an empty identity snapshot and meet immediately before the unique slug insert.
barrier="$run_dir/concurrency"
rm -f "$barrier"/arrived-*
race_log_a="$run_dir/concurrent_a.log"
race_log_b="$run_dir/concurrent_b.log"
run_racer() {
  local worker="$1" log_path="$2"
  docker run "${common_args[@]}" \
    --env FG1_FIXTURE_BARRIER_DIR=/fixture-run/concurrency \
    --env FG1_FIXTURE_WORKER="$worker" \
    --mount "type=bind,src=$FIXTURE/concurrent_source.json,dst=/workspace/config/institution_sources.json,readonly" \
    --mount "type=bind,src=$run_dir,dst=/fixture-run" \
    "$APP_IMAGE" python scripts/core/discovery_institutions.py >"$log_path" 2>&1
}
status_a=0; status_b=0
run_racer a "$race_log_a" & pid_a=$!
run_racer b "$race_log_b" & pid_b=$!
wait "$pid_a" || status_a=$?
wait "$pid_b" || status_b=$?
if (( status_a != 0 || status_b != 0 )); then cat "$race_log_a" "$race_log_b" >&2; fail concurrent_same_source WRITER_FAILED; fi
summary_value() {
  local key="$1" log_path="$2"
  sed -n "s/.*${key}=\\([0-9][0-9]*\\).*/\\1/p" "$log_path" | tail -n 1
}
new_total=$(( $(summary_value new_institutions "$race_log_a") + $(summary_value new_institutions "$race_log_b") ))
pending_total=$(( $(summary_value pending_profiles "$race_log_a") + $(summary_value pending_profiles "$race_log_b") ))
skipped_total=$(( $(summary_value skipped "$race_log_a") + $(summary_value skipped "$race_log_b") ))
error_total=$(( $(summary_value errors "$race_log_a") + $(summary_value errors "$race_log_b") ))
(( new_total == 1 && pending_total == 1 && skipped_total <= 1 && error_total == 0 )) || fail concurrent_same_source SUMMARY_MISMATCH
[[ "$(sql "SELECT count(*) FROM public.institutions WHERE slug='concurrent-test-institution'")" == 1 ]] || fail concurrent_same_source DUPLICATE_INSTITUTION
[[ "$(sql "SELECT count(*) FROM public.institution_site_profiles p JOIN public.institutions i ON i.id=p.institution_id WHERE i.slug='concurrent-test-institution' AND p.profile_status='pending_review' AND NOT p.discovery_enabled AND NOT p.pipeline_enabled AND NOT p.production_enabled")" == 1 ]] || fail concurrent_same_source DUPLICATE_OR_OPEN_PROFILE
printf 'phase=concurrent_same_source|result=PASS|writers=2|institutions=1|profiles=1|pending_review=true\n'

final_institutions="$(sql 'SELECT count(*) FROM public.institutions')"
final_profiles="$(sql 'SELECT count(*) FROM public.institution_site_profiles')"
printf 'phase=fg1_discovery_pg17|result=PASS|final_institutions=%s|final_profiles=%s|external_requests=0|providers=0|production_writes=0\n' "$final_institutions" "$final_profiles"
