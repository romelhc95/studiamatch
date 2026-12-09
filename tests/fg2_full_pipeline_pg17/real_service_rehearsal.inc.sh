set -Eeuo pipefail

real_effects_json="$run_dir/real-effect-freeze.json"
real_evidence="$out/real-evidence"
mkdir -m 700 "$real_evidence"
PHASE_DOCKER_ENV=()
[[ -s "${trial_readiness_snapshot:-}" ]] || fail real_effects LOCAL_TRIAL_READINESS_SNAPSHOT_MISSING
[[ "${trial_readiness_sha256:-}" =~ ^[0-9a-f]{64}$ ]] || fail real_effects LOCAL_TRIAL_STATE_SHA_MISSING
active_snapshot_path="$trial_readiness_snapshot"
active_selector_path="$EVIDENCE_DIR/selector.json"

[[ "${FG2_REAL_EGRESS_APPROVED:-}" == "1" ]] || fail real_effects HUMAN_EFFECT_APPROVAL_BINDING_REQUIRED
[[ "${FG2_REAL_PRIVATE_BINDING_DIR:-}" == "/tmp/fg2-private-provider-20261130" ]] || fail real_effects PRIVATE_BINDING_DIR_MISMATCH
for variable in \
  FG2_REAL_CANDIDATE_TREE FG2_REAL_DIFF_SHA256 \
  FG2_REAL_EGRESS_SELECTOR_SHA256 \
  FG2_REAL_EGRESS_LOCAL_TRIAL_STATE_SHA256 \
  FG2_REAL_HARVEST_EFFECTS_SHA256 FG2_REAL_ENRICHMENT_EFFECTS_SHA256 \
  FG2_REAL_LOCAL_WORKERS_EFFECTS_SHA256 FG2_REAL_SECOND_HARVEST_EFFECTS_SHA256 \
  FG2_REAL_SECOND_WORKERS_EFFECTS_SHA256 FG2_REAL_SECOND_ENRICHMENT_EFFECTS_SHA256; do
  [[ -n "${!variable:-}" ]] || fail real_effects "MISSING_${variable}"
done

private_dir="$FG2_REAL_PRIVATE_BINDING_DIR"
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
  --local-trial-state-sha256 "$trial_readiness_sha256" --json >"$real_effects_json"
chmod 600 "$real_effects_json"
python3 - "$real_effects_json" <<'PY'
import json
import os
import sys

data = json.load(open(sys.argv[1], encoding="utf-8"))
expected = {
    "candidate_tree": os.environ["FG2_REAL_CANDIDATE_TREE"],
    "diff_sha256": os.environ["FG2_REAL_DIFF_SHA256"],
    "selector_sha256": os.environ["FG2_REAL_EGRESS_SELECTOR_SHA256"],
    "local_trial_state_sha256": os.environ["FG2_REAL_EGRESS_LOCAL_TRIAL_STATE_SHA256"],
    "effect_digests": {
        "scheduled_harvest_first_pass": os.environ["FG2_REAL_HARVEST_EFFECTS_SHA256"],
        "scheduled_enrichment_first_pass": os.environ["FG2_REAL_ENRICHMENT_EFFECTS_SHA256"],
        "scheduled_local_workers_first_pass": os.environ["FG2_REAL_LOCAL_WORKERS_EFFECTS_SHA256"],
        "scheduled_second_pass_harvest": os.environ["FG2_REAL_SECOND_HARVEST_EFFECTS_SHA256"],
        "scheduled_second_pass_workers": os.environ["FG2_REAL_SECOND_WORKERS_EFFECTS_SHA256"],
        "scheduled_second_pass_enrichment": os.environ["FG2_REAL_SECOND_ENRICHMENT_EFFECTS_SHA256"],
    },
}
for key in ("candidate_tree", "diff_sha256", "selector_sha256", "local_trial_state_sha256"):
    if data.get(key) != expected[key]:
        raise SystemExit(f"phase=real_effect_freeze|result=FAIL|code={key}_drift")
for phase, digest in expected["effect_digests"].items():
    if data.get("effect_digests", {}).get(phase) != digest:
        raise SystemExit(f"phase=real_effect_freeze|result=FAIL|code={phase}_digest_drift")
print(
    "phase=real_effect_freeze|result=PASS|base_sha=" + data["base_sha"]
    + "|candidate_tree=" + data["candidate_tree"]
    + "|diff_sha256=" + data["diff_sha256"]
    + "|snapshot_sha256=" + data["snapshot_sha256"]
    + "|local_trial_state_sha256=" + data["local_trial_state_sha256"]
    + "|selector_sha256=" + data["selector_sha256"]
    + "|selected_sources=" + ",".join(data["selected_sources"])
    + "|selected_web_hosts=" + ",".join(data["selected_web_hosts"])
    + "|complete_cohort=not_asserted_by_safe_to_attempt"
)
PY

frozen_phase_budget() {
  python3 - "$real_effects_json" "$1" "$2" <<'PY'
import json
import sys

path, phase, field = sys.argv[1:]
try:
    value = json.load(open(path, encoding="utf-8"))["phase_budgets"][phase][field]
except (OSError, KeyError, TypeError, ValueError):
    raise SystemExit("phase=real_effect_freeze|result=FAIL|code=phase_budget_missing")
if isinstance(value, bool) or not isinstance(value, int) or value < 0:
    raise SystemExit("phase=real_effect_freeze|result=FAIL|code=phase_budget_invalid")
print(value)
PY
}

# Run-scoped budget retained under this evidence package across restarts.
openai_capacity_dir="$EVIDENCE_DIR/provider-run-budget"
export FG2_PROVIDER_BUDGET_ROOT="$openai_capacity_dir"
export FG2_PROVIDER_RUN_ID="${FG2_REAL_AUTHORIZATION_ID:?unique_effect_authorization_id_required}"
openai_planned_calls="$(frozen_phase_budget scheduled_enrichment_first_pass max_openai_calls)"
openai_planned_calls=$((openai_planned_calls + $(frozen_phase_budget scheduled_second_pass_enrichment max_openai_calls)))
export FG2_OPENAI_MAX_CALLS="$openai_planned_calls"
PYTHONPATH="$ROOT" python3 -B -c 'from scripts.shared.openai_capacity import capacity_contract; capacity_contract()' \
  || fail openai_capacity RUN_BUDGET_INVALID

# Read-only binding check in a network-none container, using the same loader.
binding_preflight="$real_evidence/private-binding-preflight.log"
docker run --pull=never --rm --network none --read-only --user 1000:1000 \
  --tmpfs /tmp:rw,noexec,nosuid,size=16m --workdir /workspace \
  --env PYTHONDONTWRITEBYTECODE=1 \
  --env PYTHONPATH=/workspace/tests/fg2_local_auth_adapter \
  --env FG2_LOCAL_OPENAI_KEY_FILE=/run/secrets/openai_api_key \
  --mount "type=bind,src=$ROOT/tests/fg2_local_auth_adapter,dst=/workspace/tests/fg2_local_auth_adapter,readonly" \
  --mount "type=bind,src=$FG2_REAL_PRIVATE_BINDING_DIR/openai_api_key,dst=/run/secrets/openai_api_key,readonly" \
  --entrypoint /opt/venv/bin/python "$APP_IMAGE" \
  /workspace/tests/fg2_local_auth_adapter/verify_private_bindings.py >"$binding_preflight" 2>&1 \
  || { tail -n 20 "$binding_preflight" >&2; fail private_bindings SECURE_BINDING_LOAD_FAILED; }
chmod 600 "$binding_preflight"
grep -Fxq 'phase=private_provider_bindings|result=PASS|openai=loaded|cloudflare=disabled|network=none' "$binding_preflight" \
  || fail private_bindings SANITIZED_BINDING_EVIDENCE_INVALID
cat "$binding_preflight"

real_evidence_dir="$real_evidence"

run_guarded_phase() {
  local report_phase="$1" effect_phase="$2" openai_budget="$3" cf_budget="$4" web_budget="$5" host_budget="$6"
  local db_write_mode="$7" local_write_budget="$8" effects_sha="$9" log="${10}"
  shift 10
  local phase_dir="$real_evidence/$report_phase"
  local reservation_dir="$openai_capacity_dir"
  local reservation_file="$reservation_dir/$effect_phase-$effects_sha.json"
  mkdir -m 700 -p "$phase_dir/provider-responses"
  mkdir -m 700 -p "$reservation_dir"
  chmod 700 "$reservation_dir"
  python3 -I - "$ROOT/tests/fg2_local_auth_adapter" \
    "$reservation_file" "$effects_sha" "$effect_phase" "$openai_budget" "$cf_budget" \
    "$web_budget" "$host_budget" "$local_write_budget" <<'PY'
import hashlib
import sys
from pathlib import Path
sys.path.insert(0, sys.argv.pop(1))
from fg2_real_external_policy import initialize_shared_effect_budget

path, effects_sha, effect_phase, openai, cloudflare, web, per_host, writes = sys.argv[1:]
state = initialize_shared_effect_budget(
    path,
    approved_effects_sha256=effects_sha,
    effect_phase=effect_phase,
    web_hosts={
        "educacioncontinua.cibertec.edu.pe",
        "www.newhorizons.edu.pe",
        "www.ulima.edu.pe",
        "posgrado.utec.edu.pe",
        "www.certus.edu.pe",
    },
    max_openai_calls=int(openai),
    max_cloudflare_calls=int(cloudflare),
    max_web_requests=int(web),
    max_web_requests_per_host=int(per_host),
    max_local_database_writes=int(writes),
)
counts = state["counts"]
print(
    "phase=shared_effect_budget|result=READY|effect_phase=" + effect_phase
    + "|web_reserved=" + str(counts["web_requests"])
    + "|openai_reserved=" + str(counts["openai_calls"])
    + "|cloudflare_reserved=" + str(counts["cloudflare_calls"])
    + "|local_writes_reserved=" + str(counts["local_database_writes"])
    + "|state_sha256=" + hashlib.sha256(Path(path).read_bytes()).hexdigest()
)
PY
  local ledger="$phase_dir/egress-ledger.jsonl"
  : >"$ledger"
  chmod 600 "$ledger"
  local docker_args=(
    --pull=never --rm --network "$egress_net" --cpus 2 --memory 3g --read-only --user 1000:1000
    --tmpfs /tmp:rw,noexec,nosuid,size=64m --workdir /workspace
    --env PYTHONDONTWRITEBYTECODE=1 --env PYTHONUNBUFFERED=1 --env PYTHON_DOTENV_DISABLED=1
    --env PYTHONPATH=/workspace/tests/fg2_local_auth_adapter:/workspace
    --env PYTHONIOENCODING=utf-8 --env GITHUB_EVENT_NAME=schedule
    --env GITHUB_REF=refs/heads/main --env GITHUB_REF_NAME=main --env GITHUB_RUN_ATTEMPT=1
    --env "GITHUB_SHA=$FG2_REAL_SYNTHETIC_SHA" --env RUNNER_TEMP=/tmp/fg2-schedule-runner-temp
    --env "FG2_REAL_CANDIDATE_TREE=$FG2_REAL_CANDIDATE_TREE" --env "FG2_REAL_DIFF_SHA256=$FG2_REAL_DIFF_SHA256"
    --env SUPABASE_URL=http://postgrest:3000 --env NEXT_PUBLIC_SUPABASE_URL=http://postgrest:3000
    --env FG2_FIXTURE_JWT_SECRET="$jwt_secret"
    --env FG2_FIXTURE_PUBLISHABLE_API_KEY="$fixture_publishable_key"
    --env FG2_FIXTURE_SECRET_API_KEY="$fixture_secret_key"
    --env FG2_291_SNAPSHOT=/input/current-combined-snapshot.json
    --env FG2_291_SELECTOR=/input/selector.json
    --env FG2_REAL_EGRESS_MODE=1 --env FG2_REAL_EGRESS_APPROVED=1
    --env FG2_REAL_EFFECT_PHASE="$effect_phase" --env FG2_REAL_DB_TARGET=snapshot_seeded_pg17_postgrest
    --env FG2_REAL_DB_WRITE_MODE="$db_write_mode"
    --env FG2_REAL_WEB_HOSTS=educacioncontinua.cibertec.edu.pe,www.newhorizons.edu.pe,www.ulima.edu.pe,posgrado.utec.edu.pe,www.certus.edu.pe
    --env FG2_REAL_OPENAI_MAX_CALLS="$openai_budget"
    --env FG2_PROVIDER_BUDGET_ROOT=/budget
    --env "FG2_PROVIDER_RUN_ID=$FG2_PROVIDER_RUN_ID"
    --env "FG2_OPENAI_MAX_CALLS=$openai_planned_calls"
    --env FG2_REAL_CLOUDFLARE_MAX_CALLS="$cf_budget"
    --env FG2_REAL_WEB_MAX_REQUESTS="$web_budget"
    --env FG2_REAL_WEB_MAX_REQUESTS_PER_HOST="$host_budget"
    --env FG2_REAL_LOCAL_DB_MAX_WRITES="$local_write_budget"
    --env FG2_REAL_EGRESS_BASE_SHA="$SNAPSHOT_MAIN_SHA"
    --env FG2_REAL_EGRESS_CANDIDATE_TREE="$FG2_REAL_CANDIDATE_TREE"
    --env FG2_REAL_EGRESS_DIFF_SHA256="$FG2_REAL_DIFF_SHA256"
    --env FG2_REAL_EGRESS_SNAPSHOT_SHA256="$SNAPSHOT_SHA256"
    --env FG2_REAL_EGRESS_LOCAL_TRIAL_STATE_SHA256="$trial_readiness_sha256"
    --env FG2_REAL_EGRESS_SELECTOR_SHA256="$FG2_REAL_SELECTOR_SHA256"
    --env FG2_REAL_EGRESS_PRO_SCHEMA_SHA256="$PRO_SCHEMA_SHA256"
    --env FG2_REAL_EGRESS_WORKFLOW_SHA256="$FG2_REAL_WORKFLOW_SHA256"
    --env FG2_REAL_EGRESS_APPROVED_EFFECTS_SHA256="$effects_sha"
    --env FG2_REAL_EGRESS_LEDGER="/evidence/$report_phase/egress-ledger.jsonl"
    --env "FG2_REAL_EGRESS_RESERVATION_PATH=/budget/$(basename "$reservation_file")"
    --env FG2_REAL_RESPONSE_DIR="/evidence/$report_phase/provider-responses"
    --mount "type=bind,src=$ROOT/scripts,dst=/workspace/scripts,readonly"
    --mount "type=bind,src=$ROOT/tests/fg2_full_pipeline_pg17,dst=/workspace/tests/fg2_full_pipeline_pg17,readonly"
    --mount "type=bind,src=$ROOT/tests/fg2_local_auth_adapter,dst=/workspace/tests/fg2_local_auth_adapter,readonly"
    --mount "type=bind,src=$active_snapshot_path,dst=/input/current-combined-snapshot.json,readonly"
    --mount "type=bind,src=$active_selector_path,dst=/input/selector.json,readonly"
    --mount "type=bind,src=$run_dir,dst=/run"
    --mount "type=bind,src=$real_evidence_dir,dst=/evidence"
    --mount "type=bind,src=$reservation_dir,dst=/budget"
  )
  if (( ${#PHASE_DOCKER_ENV[@]} )); then
    docker_args+=("${PHASE_DOCKER_ENV[@]}")
  fi
  if (( openai_budget > 0 )); then
    docker_args+=(
      --env FG2_LOCAL_OPENAI_KEY_FILE=/run/secrets/openai_api_key
      --mount "type=bind,src=$FG2_REAL_PRIVATE_BINDING_DIR/openai_api_key,dst=/run/secrets/openai_api_key,readonly"
    )
  fi
  (( cf_budget == 0 )) || fail provider_policy CLOUDFLARE_DISABLED
  if docker run "${docker_args[@]}" --entrypoint /opt/venv/bin/python "$APP_IMAGE" "$@" >"$log" 2>&1; then
    printf 'phase=%s|result=PASS|log=%s\n' "$report_phase" "$log"
    local budget_postflight="$phase_dir/shared-budget-postflight.log"
    if ! PYTHONDONTWRITEBYTECODE=1 python3 "$ROOT/tests/fg2_full_pipeline_pg17/verify_real_effect_ledger.py" \
        --shared-budget "$effect_phase" "$reservation_file" "$effects_sha" >"$budget_postflight" 2>&1; then
      tail -n 20 "$budget_postflight" >&2
      printf 'phase=%s|result=FAIL|code=SHARED_BUDGET_POSTFLIGHT_FAILED|log=%s\n' "$report_phase" "$budget_postflight" >&2
      return 2
    fi
    chmod 600 "$budget_postflight"
    cat "$budget_postflight"
  else
    tail -n 60 "$log" >&2
    printf 'phase=%s|result=FAIL|code=REAL_PHASE_COMMAND_FAILED|log=%s\n' "$report_phase" "$log" >&2
    return 2
  fi
}

run_manifest_worker() {
  local report_phase="$1" effect_phase="$2" script="$3" run_id="$4" digest="$5"
  local openai_budget="$6" cf_budget="$7" web_budget="$8" host_budget="$9"
  local local_write_budget="${10}" db_write_mode="${11}" manifest="${12}"
  local manifest_sha manifest_b64 log
  manifest_sha="$(sha256sum "$manifest" | cut -d' ' -f1)"
  manifest_b64="$(base64 -w0 "$manifest")"
  log="$out/$report_phase.log"
  PHASE_DOCKER_ENV=(
    --env GITHUB_RUN_ID="$run_id"
    --env FG2_COHORT_SCOPED=true
    --env FG2_APPROVED_LOT_SELECTION=rotation_prefix
    --env FG2_COHORT_MANIFEST_B64="$manifest_b64"
    --env FG2_COHORT_MANIFEST_SHA256="$manifest_sha"
  )
  if [[ "$script" == enrichment_worker.py || "$script" == sync_vector_worker.py ]]; then
    PHASE_DOCKER_ENV+=(--env FG2_REQUIRE_REAL_PROVIDER=true)
  fi
  run_guarded_phase "$report_phase" "$effect_phase" "$openai_budget" "$cf_budget" \
    "$web_budget" "$host_budget" "$db_write_mode" "$local_write_budget" "$digest" "$log" \
    /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
    "/workspace/scripts/core/$script" \
    --cohort-manifest /tmp/fg2-schedule-runner-temp/fg2-cohort-manifest.json --cohort-manifest-sha256 "$manifest_sha" \
    || return $?
  PHASE_DOCKER_ENV=()
  return 0
}

real_effect_ledger() {
  local phase="$1" filename="$2"
  run_readonly_rehearsal_helper verify_real_effect_ledger.py \
    "$phase" "$real_evidence/$filename/egress-ledger.jsonl"
}

# Helpers importing shared pipeline modules use the same pinned dependencies
# as the stations. No provider bindings, database transport or socket are mounted.
run_readonly_rehearsal_helper() {
  local script="$1"
  shift
  docker run --pull=never --rm --network none --read-only --user 1000:1000 \
    --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace \
    --env PYTHONDONTWRITEBYTECODE=1 --env PYTHON_DOTENV_DISABLED=1 \
    --mount "type=bind,src=$ROOT,dst=/workspace,readonly" \
    --mount "type=bind,src=$out,dst=$out,readonly" \
    --mount "type=bind,src=$EVIDENCE_DIR,dst=$EVIDENCE_DIR,readonly" \
    --entrypoint /opt/venv/bin/python "$APP_IMAGE" \
    -I "/workspace/tests/fg2_full_pipeline_pg17/$script" "$@"
}

manifest_entry_count() {
  python3 - "$1" <<'PY'
import json
import sys
from pathlib import Path

payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
entries = payload.get("entries")
if not isinstance(entries, list):
    raise SystemExit("phase=real_manifest|result=FAIL|code=entries_shape_invalid")
print(len(entries))
PY
}

run_local_postflight_cli() {
  local phase="$1" log="$2"
  shift 2
  if ! docker run --pull=never --rm --network "$net" --cpus 1 --memory 1g --read-only --user 1000:1000 \
      --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace \
      --env PYTHONDONTWRITEBYTECODE=1 --env PYTHONUNBUFFERED=1 --env PYTHON_DOTENV_DISABLED=1 \
      --env PYTHONPATH=/workspace/tests/fg2_local_auth_adapter:/workspace \
      --env SUPABASE_URL=http://postgrest:3000 --env NEXT_PUBLIC_SUPABASE_URL=http://postgrest:3000 \
      --env FG2_FIXTURE_RESPONSE_FILE=/workspace/tests/fg2_full_pipeline_pg17/responses_initial.json \
      --env FG2_FIXTURE_EVENT_LOG=/run/postflight-events.jsonl \
      --env FG2_FIXTURE_JWT_SECRET="$jwt_secret" \
      --env FG2_FIXTURE_PUBLISHABLE_API_KEY="$fixture_publishable_key" \
      --env FG2_FIXTURE_SECRET_API_KEY="$fixture_secret_key" \
      --mount "type=bind,src=$ROOT/scripts,dst=/workspace/scripts,readonly" \
      --mount "type=bind,src=$ROOT/tests/fg2_full_pipeline_pg17,dst=/workspace/tests/fg2_full_pipeline_pg17,readonly" \
      --mount "type=bind,src=$ROOT/tests/fg2_local_auth_adapter,dst=/workspace/tests/fg2_local_auth_adapter,readonly" \
      --mount "type=bind,src=$run_dir,dst=/run" \
      --entrypoint /opt/venv/bin/python "$APP_IMAGE" \
      /workspace/tests/fg2_full_pipeline_pg17/verify_current_snapshot_staging_postflight.py \
      "$@" >"$log" 2>&1; then
    tail -n 30 "$log" >&2
    return 1
  fi
  grep -q "^phase=fg2_current_staging_postflight|result=PASS|mode=$phase|" "$log" || return 1
  cat "$log"
}

capture_staging_baseline() {
  local label="$1" log="$out/$1-staging-baseline.log"
  local target="/run/$label-staging-baseline.json"
  run_local_postflight_cli capture "$log" capture "$target" || return 1
  [[ -s "$run_dir/$label-staging-baseline.json" ]] || return 1
  [[ "$(stat -c '%a' "$run_dir/$label-staging-baseline.json")" == 600 ]] || return 1
}

verify_harvest_postflight() {
  local label="$1" manifest_name="$2" log="$out/$1-staging-postflight.log"
  run_local_postflight_cli harvest "$log" verify-harvest \
    "/run/$label-staging-baseline.json" \
    /run/protected-staging-baseline.json \
    "/run/$manifest_name" || return 1
}

verify_protected_postflight() {
  local label="$1" log="$out/$1-protected-staging-postflight.log"
  run_local_postflight_cli protected "$log" verify-protected \
    /run/protected-staging-baseline.json || return 1
}

capture_next_pass_state() {
  local log="$real_evidence/second-rotation-capture.log"
  if ! docker run --pull=never --rm --network "$net" --cpus 1 --memory 1g --read-only --user 1000:1000 \
      --tmpfs /tmp:rw,noexec,nosuid,size=48m --workdir /workspace \
      --env PYTHONDONTWRITEBYTECODE=1 --env PYTHONUNBUFFERED=1 --env PYTHON_DOTENV_DISABLED=1 \
      --env PYTHONPATH=/workspace/tests/fg2_local_auth_adapter:/workspace \
      --env SUPABASE_URL=http://postgrest:3000 --env NEXT_PUBLIC_SUPABASE_URL=http://postgrest:3000 \
      --env FG2_FIXTURE_JWT_SECRET="$jwt_secret" \
      --env FG2_FIXTURE_PUBLISHABLE_API_KEY="$fixture_publishable_key" \
      --env FG2_FIXTURE_SECRET_API_KEY="$fixture_secret_key" \
      --env FG2_SCHEDULED_COHORT=true --env FG2_COHORT_SCOPED=true \
      --env FG2_APPROVED_LOT_SELECTION=rotation_prefix \
      --mount "type=bind,src=$ROOT/scripts,dst=/workspace/scripts,readonly" \
      --mount "type=bind,src=$ROOT/tests/fg2_full_pipeline_pg17,dst=/workspace/tests/fg2_full_pipeline_pg17,readonly" \
      --mount "type=bind,src=$ROOT/tests/fg2_local_auth_adapter,dst=/workspace/tests/fg2_local_auth_adapter,readonly" \
      --mount "type=bind,src=$active_snapshot_path,dst=/run/base-snapshot.json,readonly" \
      --mount "type=bind,src=$run_dir,dst=/run-output" \
      --entrypoint /opt/venv/bin/python "$APP_IMAGE" \
      /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
      /workspace/tests/fg2_full_pipeline_pg17/capture_current_rotation_state.py \
      /run/base-snapshot.json /run-output/second-selector.json /run-output/second-current-snapshot.json \
      >"$log" 2>&1; then
    tail -n 40 "$log" >&2
    return 1
  fi
  chmod 600 "$log" "$run_dir/second-selector.json" "$run_dir/second-current-snapshot.json"
  [[ -s "$run_dir/second-selector.json" && -s "$run_dir/second-current-snapshot.json" ]] || return 1
  cat "$log"
}

assert_complete_natural_cohort() {
  local label="$1" snapshot_path="$2" selector_path="$3"
  local log="$real_evidence/$label-readiness.log"
  if ! docker run --pull=never --rm --network none --cpus 1 --memory 1g --read-only --user 1000:1000 \
      --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace \
      --env PYTHONDONTWRITEBYTECODE=1 --env PYTHONUNBUFFERED=1 --env PYTHONPATH=/workspace \
      --mount "type=bind,src=$ROOT/scripts,dst=/workspace/scripts,readonly" \
      --mount "type=bind,src=$ROOT/tests/fg2_full_pipeline_pg17,dst=/workspace/tests/fg2_full_pipeline_pg17,readonly" \
      --mount "type=bind,src=$snapshot_path,dst=/input/snapshot.json,readonly" \
      --mount "type=bind,src=$selector_path,dst=/input/selector.json,readonly" \
      --entrypoint /opt/venv/bin/python "$APP_IMAGE" \
      /workspace/tests/fg2_full_pipeline_pg17/verify_real_schedule_readiness.py \
      /input/snapshot.json /input/selector.json --require-complete >"$log" 2>&1; then
    tail -n 40 "$log" >&2
    return 1
  fi
  chmod 600 "$log"
  grep -q '^phase=fg2_real_schedule_readiness|result=SAFE_TO_ATTEMPT' "$log" || return 1
  grep -q 'complete_cohort=true' "$log" || return 1
  cat "$log"
}

verify_phase_effect_budget() {
  local phase="$1" selector_path="$2"
  local log="$real_evidence/$phase-effect-budget-preflight.log"
  if ! run_readonly_rehearsal_helper verify_rehearsal_phase_budget.py \
      "$phase" "$real_effects_json" "$selector_path" >"$log" 2>&1; then
    tail -n 30 "$log" >&2
    return 1
  fi
  chmod 600 "$log"
  cat "$log"
}

run_real_service_rehearsal() {
  local selector_sha="$SNAPSHOT_SELECTOR_SHA256"
  local workflow_sha
  workflow_sha="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8"))["workflow_sha256"])' "$real_effects_json")" \
    || fail real_inputs FROZEN_WORKFLOW_SHA_UNAVAILABLE
  [[ "$workflow_sha" =~ ^[0-9a-f]{64}$ ]] \
    || fail real_inputs FROZEN_WORKFLOW_SHA_INVALID
  local FG2_REAL_SYNTHETIC_SHA
  FG2_REAL_SYNTHETIC_SHA="$(python3 - "$SNAPSHOT_MAIN_SHA" "$FG2_REAL_CANDIDATE_TREE" "$FG2_REAL_DIFF_SHA256" <<'PY'
import hashlib, sys
print(hashlib.sha256(("local-simulated-schedule\0" + "\0".join(sys.argv[1:])).encode()).hexdigest()[:40])
PY
)"
  export FG2_REAL_SELECTOR_SHA256="$selector_sha"
  export FG2_REAL_WORKFLOW_SHA256="$workflow_sha"
  [[ "$(sha256sum "$EVIDENCE_DIR/selector.json" | cut -d' ' -f1)" == "$selector_sha" ]] || fail real_inputs SELECTOR_SHA_BINDING_DRIFT
  [[ "$FG2_REAL_EGRESS_SELECTOR_SHA256" == "$selector_sha" ]] || fail real_inputs SELECTOR_APPROVAL_BINDING_DRIFT
  [[ "$(sha256sum "$ROOT/.github/workflows/production_pipeline.yml" | cut -d' ' -f1)" == "$workflow_sha" ]] || fail real_inputs WORKFLOW_SHA_BINDING_DRIFT

  local effect_map="$real_evidence/effect-digests.json"
  python3 - "$real_effects_json" >"$effect_map" <<'PY'
import json
import sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
print(json.dumps(data["effect_digests"], sort_keys=True, separators=(",", ":")))
PY
  chmod 600 "$effect_map"

  local readiness="$real_evidence/readiness.log"
  local readiness_status=0
  if docker run --pull=never --rm --network none --cpus 1 --memory 1g --read-only --user 1000:1000 \
      --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace \
      --env PYTHONDONTWRITEBYTECODE=1 --env PYTHONUNBUFFERED=1 --env PYTHONPATH=/workspace \
      --mount "type=bind,src=$ROOT/scripts,dst=/workspace/scripts,readonly" \
      --mount "type=bind,src=$ROOT/tests/fg2_full_pipeline_pg17,dst=/workspace/tests/fg2_full_pipeline_pg17,readonly" \
      --mount "type=bind,src=$trial_readiness_snapshot,dst=/input/snapshot.json,readonly" \
      --mount "type=bind,src=$EVIDENCE_DIR/selector.json,dst=/input/selector.json,readonly" \
      --entrypoint /opt/venv/bin/python "$APP_IMAGE" \
      /workspace/tests/fg2_full_pipeline_pg17/verify_real_schedule_readiness.py \
      /input/snapshot.json /input/selector.json --require-complete >"$readiness" 2>&1; then
    readiness_status=0
  else
    readiness_status=$?
  fi
  if [[ "$readiness_status" != 0 ]]; then
    tail -n 30 "$readiness" >&2
    fail readiness SAFE_TO_ATTEMPT_NOT_CONFIRMED
  fi
  grep -q '^phase=fg2_real_schedule_readiness|result=SAFE_TO_ATTEMPT' "$readiness" \
    || fail readiness SAFE_TO_ATTEMPT_NOT_CONFIRMED
  grep -q 'complete_cohort=true' "$readiness" \
    || fail readiness COMPLETE_COHORT_REQUIRED
  cat "$readiness"
  verify_phase_effect_budget first "$EVIDENCE_DIR/selector.json" \
    || fail first_pass_budget EFFECT_BUDGET_SHORTFALL_BEFORE_REQUEST
  local first_local_write_budget
  first_local_write_budget="$(frozen_phase_budget scheduled_local_workers_first_pass max_local_database_writes)" \
    || fail first_pass_budget FROZEN_LOCAL_WRITE_BUDGET_UNAVAILABLE
  (( first_local_write_budget >= 1 )) \
    || fail first_pass_budget FROZEN_LOCAL_WRITE_BUDGET_INVALID

  egress_net="fg2-real-egress-${suffix}-net"
  egress_net_id="$(docker network create --driver bridge "$egress_net")"
  docker network connect --alias postgrest "$egress_net" "$pgrst_id"

  [[ -s "$run_dir/protected-staging-baseline.json" ]] \
    || fail staging_preflight PROTECTED_STAGING_BASELINE_MISSING
  [[ "$(stat -c '%a' "$run_dir/protected-staging-baseline.json")" == 600 ]] \
    || fail staging_preflight PROTECTED_STAGING_BASELINE_PERMISSIONS_INVALID

  local first_manifest="$run_dir/first-cohort-manifest.json"
  local first_manifest_log="$out/first-harvesting.log"
  capture_staging_baseline first || fail first_staging_baseline COMPLETE_READ_FAILED
  PHASE_DOCKER_ENV=(
    --env GITHUB_RUN_ID=291000100
    --env FG2_SCHEDULED_COHORT=true --env FG2_COHORT_SCOPED=true
    --env FG2_CONTROLLED_FIRST_RUN=false --env FG2_RECOVERY_ENRICHMENT=false
    --env FG2_APPROVED_LOT_REFERENCE= --env FG2_APPROVED_LOT_SHA256= --env FG2_APPROVED_LOT_MANIFEST_B64=
    --env FG2_APPROVED_LOT_SELECTION=rotation_prefix
    --env JOB_START_TIME="$(date +%s)"
    --env FG2_LOCAL_SCHEDULE_EXPORT_MANIFEST=/run/fg2-cohort-manifest.json
  )
  local first_web_budget first_host_budget first_openai_budget first_cloudflare_budget
  first_web_budget="$(frozen_phase_budget scheduled_harvest_first_pass max_web_requests)" \
    || fail first_pass_budget FROZEN_WEB_BUDGET_UNAVAILABLE
  first_host_budget="$(frozen_phase_budget scheduled_harvest_first_pass max_web_requests_per_host)" \
    || fail first_pass_budget FROZEN_HOST_BUDGET_UNAVAILABLE
  first_openai_budget="$(frozen_phase_budget scheduled_enrichment_first_pass max_openai_calls)" \
    || fail first_pass_budget FROZEN_OPENAI_BUDGET_UNAVAILABLE
  first_cloudflare_budget="$(frozen_phase_budget scheduled_enrichment_first_pass max_cloudflare_calls)" \
    || fail first_pass_budget FROZEN_CLOUDFLARE_BUDGET_UNAVAILABLE
  run_guarded_phase scheduled_harvest_first_pass scheduled_harvest_first_pass 0 0 "$first_web_budget" "$first_host_budget" local_fixture_writes_allowed 100 \
    "$FG2_REAL_HARVEST_EFFECTS_SHA256" "$first_manifest_log" \
    /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
    /workspace/scripts/core/master_orchestrator.py \
    --limit 10 --max-urls 10 --skip-cleansing --scheduled-cohort \
    --cohort-manifest /run/fg2-cohort-manifest.json \
    || fail first_harvesting SCHEDULED_MASTER_FAILED
  PHASE_DOCKER_ENV=()
  [[ -s "$run_dir/fg2-cohort-manifest.json" ]] || fail first_harvesting MANIFEST_NOT_EXPORTED
  cp -- "$run_dir/fg2-cohort-manifest.json" "$first_manifest"
  chmod 600 "$first_manifest"
  real_effect_ledger scheduled_harvest_first_pass scheduled_harvest_first_pass \
    || fail first_harvesting EFFECT_LEDGER_INVALID
  run_readonly_rehearsal_helper summarize_real_manifest.py \
    "$EVIDENCE_DIR/selector.json" "$first_manifest" >"$real_evidence/first-manifest-summary.log" \
    || fail first_harvesting MANIFEST_SOURCE_SUMMARY_INVALID
  grep -q 'complete_cohort=true$' "$real_evidence/first-manifest-summary.log" \
    || fail first_harvesting FIRST_PASS_SOURCE_COHORT_INCOMPLETE
  verify_harvest_postflight first first-cohort-manifest.json \
    || fail first_pass_identity MANIFEST_BOUND_STAGING_POSTFLIGHT_FAILED

  local first_run_id=291000100 first_entry_count first_admin_result=NOT_PROVEN
  first_entry_count="$(manifest_entry_count "$first_manifest")" \
    || fail first_harvesting MANIFEST_ENTRIES_INVALID
  if (( first_entry_count == 0 )); then
    fail first_harvesting FIRST_PASS_NO_DOWNSTREAM_WORK
  else
    run_manifest_worker first_cleansing scheduled_local_workers_first_pass cleansing_worker.py \
      "$first_run_id" "$FG2_REAL_LOCAL_WORKERS_EFFECTS_SHA256" 0 0 0 0 \
      "$first_local_write_budget" local_fixture_writes_allowed "$first_manifest" \
      || fail first_cleansing CANDIDATE_WORKER_FAILED
    real_effect_ledger scheduled_local_workers_first_pass first_cleansing \
      || fail first_cleansing EFFECT_LEDGER_INVALID
    run_manifest_worker first_enrichment scheduled_enrichment_first_pass enrichment_worker.py \
      "$first_run_id" "$FG2_REAL_ENRICHMENT_EFFECTS_SHA256" "$first_openai_budget" "$first_cloudflare_budget" 0 0 \
      100 local_fixture_writes_allowed "$first_manifest" \
      || fail first_enrichment CANDIDATE_WORKER_FAILED
    real_effect_ledger scheduled_enrichment_first_pass first_enrichment \
      || fail first_enrichment EFFECT_LEDGER_INVALID
    run_manifest_worker first_sync scheduled_local_workers_first_pass sync_vector_worker.py \
      "$first_run_id" "$FG2_REAL_LOCAL_WORKERS_EFFECTS_SHA256" 0 0 0 0 \
      "$first_local_write_budget" local_fixture_writes_allowed "$first_manifest" \
      || fail first_sync CANDIDATE_WORKER_FAILED
    real_effect_ledger scheduled_local_workers_first_pass first_sync \
      || fail first_sync EFFECT_LEDGER_INVALID

    local admin_log="$real_evidence/first-admin-postflight.log"
    PHASE_DOCKER_ENV=(
      --env FG2_291_MANIFEST=/run/first-cohort-manifest.json
      --env FG2_REQUIRE_REAL_SOURCE_COVERAGE=1
      --env FG2_291_PROVIDER_BOUNDARY=real_external
    )
    if run_guarded_phase first_admin_postflight scheduled_local_workers_first_pass 0 0 0 0 local_fixture_writes_allowed "$first_local_write_budget" \
        "$FG2_REAL_LOCAL_WORKERS_EFFECTS_SHA256" "$admin_log" \
        /workspace/tests/fg2_full_pipeline_pg17/verify_fg2_291_admin.py; then
      first_admin_result=PASS
    else
      fail first_admin_postflight ADMIN_LINEAGE_OR_EDITORIAL_ACCEPTANCE_FAILED
    fi
    PHASE_DOCKER_ENV=()
  fi
  verify_protected_postflight first_pipeline \
    || fail first_pass_identity PROTECTED_STAGING_BINDING_CHANGED_AFTER_WORKERS

  capture_next_pass_state || fail second_pass_snapshot SECOND_ROTATION_CAPTURE_FAILED
  active_snapshot_path="$run_dir/second-current-snapshot.json"
  active_selector_path="$run_dir/second-selector.json"
  assert_complete_natural_cohort second_pass \
    "$active_snapshot_path" "$active_selector_path" \
    || fail second_pass_readiness SECOND_PASS_NATURAL_COHORT_INCOMPLETE
  verify_phase_effect_budget second "$active_selector_path" \
    || fail second_pass_budget EFFECT_BUDGET_SHORTFALL_BEFORE_REQUEST

  local second_manifest second_manifest_log second_result=0
  second_manifest="$run_dir/second-cohort-manifest.json"
  second_manifest_log="$out/second-harvesting.log"
  capture_staging_baseline second || fail second_staging_baseline COMPLETE_READ_FAILED
  PHASE_DOCKER_ENV=(
    --env GITHUB_RUN_ID=291000200
    --env FG2_SCHEDULED_COHORT=true --env FG2_COHORT_SCOPED=true
    --env FG2_CONTROLLED_FIRST_RUN=false --env FG2_RECOVERY_ENRICHMENT=false
    --env FG2_APPROVED_LOT_REFERENCE= --env FG2_APPROVED_LOT_SHA256= --env FG2_APPROVED_LOT_MANIFEST_B64=
    --env FG2_APPROVED_LOT_SELECTION=rotation_prefix
    --env JOB_START_TIME="$(date +%s)"
    --env FG2_LOCAL_SCHEDULE_EXPORT_MANIFEST=/run/fg2-cohort-manifest.json
  )
  local second_web_budget second_host_budget
  second_web_budget="$(frozen_phase_budget scheduled_second_pass_harvest max_web_requests)" \
    || fail second_pass_budget FROZEN_WEB_BUDGET_UNAVAILABLE
  second_host_budget="$(frozen_phase_budget scheduled_second_pass_harvest max_web_requests_per_host)" \
    || fail second_pass_budget FROZEN_HOST_BUDGET_UNAVAILABLE
  if run_guarded_phase second_pass_harvest scheduled_second_pass_no_provider 0 0 "$second_web_budget" "$second_host_budget" local_fixture_writes_allowed 100 \
      "$FG2_REAL_SECOND_HARVEST_EFFECTS_SHA256" "$second_manifest_log" \
      /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
      /workspace/scripts/core/master_orchestrator.py \
      --limit 10 --max-urls 10 --skip-cleansing --scheduled-cohort \
      --cohort-manifest /run/fg2-cohort-manifest.json; then
    [[ -s "$run_dir/fg2-cohort-manifest.json" ]] || fail second_harvesting MANIFEST_NOT_EXPORTED
    cp -- "$run_dir/fg2-cohort-manifest.json" "$second_manifest"
    chmod 600 "$second_manifest"
    run_readonly_rehearsal_helper summarize_real_manifest.py \
      "$active_selector_path" "$second_manifest" >"$real_evidence/second-manifest-summary.log" \
      || fail second_harvesting MANIFEST_SOURCE_SUMMARY_INVALID
    grep -q 'complete_cohort=true$' "$real_evidence/second-manifest-summary.log" \
      || fail second_harvesting SECOND_PASS_SOURCE_COHORT_INCOMPLETE
  else
    second_result=1
  fi
  PHASE_DOCKER_ENV=()
  local second_entry_count=0 second_worker_state=NOT_RUN second_admin_result=NOT_RUN
  if [[ "$second_result" == 0 ]]; then
    verify_harvest_postflight second second-cohort-manifest.json \
      || fail second_pass_identity MANIFEST_BOUND_STAGING_POSTFLIGHT_FAILED
    real_effect_ledger scheduled_second_pass_no_provider second_pass_harvest \
      || second_result=1
    second_entry_count="$(manifest_entry_count "$second_manifest")" \
      || second_result=1
    if (( second_result == 0 && second_entry_count > 0 )); then
      local second_manifest_sha second_manifest_b64
      second_manifest_sha="$(sha256sum "$second_manifest" | cut -d' ' -f1)"
      second_manifest_b64="$(base64 -w0 "$second_manifest")"
      local second_effect_phase second_effect_sha second_openai_budget second_cloudflare_budget
      for stage in cleansing_worker.py enrichment_worker.py sync_vector_worker.py; do
        local second_stage_report="second_${stage%.py}"
        second_effect_phase=scheduled_second_pass_no_provider
        second_effect_sha="$FG2_REAL_SECOND_WORKERS_EFFECTS_SHA256"
        second_openai_budget=0
        second_cloudflare_budget=0
        if [[ "$stage" == enrichment_worker.py ]]; then
          second_effect_phase=scheduled_second_pass_enrichment
          second_effect_sha="$FG2_REAL_SECOND_ENRICHMENT_EFFECTS_SHA256"
          second_openai_budget="$(frozen_phase_budget scheduled_second_pass_enrichment max_openai_calls)" \
            || fail second_pass_budget FROZEN_OPENAI_BUDGET_UNAVAILABLE
          second_cloudflare_budget="$(frozen_phase_budget scheduled_second_pass_enrichment max_cloudflare_calls)" \
            || fail second_pass_budget FROZEN_CLOUDFLARE_BUDGET_UNAVAILABLE
        fi
        PHASE_DOCKER_ENV=(
          --env GITHUB_RUN_ID=291000200
          --env FG2_COHORT_SCOPED=true
          --env FG2_APPROVED_LOT_SELECTION=rotation_prefix
          --env FG2_COHORT_MANIFEST_B64="$second_manifest_b64"
          --env FG2_COHORT_MANIFEST_SHA256="$second_manifest_sha"
        )
        if [[ "$stage" == enrichment_worker.py || "$stage" == sync_vector_worker.py ]]; then
          PHASE_DOCKER_ENV+=(--env FG2_REQUIRE_REAL_PROVIDER=true)
        fi
        if ! run_guarded_phase "$second_stage_report" "$second_effect_phase" "$second_openai_budget" "$second_cloudflare_budget" 0 0 local_fixture_writes_allowed 100 \
            "$second_effect_sha" "$out/$second_stage_report.log" \
            /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
            "/workspace/scripts/core/$stage" \
            --cohort-manifest /tmp/fg2-schedule-runner-temp/fg2-cohort-manifest.json --cohort-manifest-sha256 "$second_manifest_sha"; then
          second_result=1
          break
        fi
        PHASE_DOCKER_ENV=()
      done
      real_effect_ledger scheduled_second_pass_no_provider second_cleansing || second_result=1
      real_effect_ledger scheduled_second_pass_enrichment second_enrichment || second_result=1
      real_effect_ledger scheduled_second_pass_no_provider second_sync || second_result=1
      second_worker_state=RUN
    elif (( second_result == 0 )); then
      second_worker_state=NOOP_NO_ENTRIES
      printf 'phase=second_pass_workers|result=NOOP|entries=0|provider_calls=0|reason=manifest_contains_no_downstream_rows\n'
    fi
  else
    printf 'phase=second_pass|result=BLOCKED|reason=write_attempt_or_master_failure\n'
  fi
  if [[ "$second_result" == 0 ]]; then
    verify_protected_postflight second_pipeline \
      || second_result=1
  fi
  if [[ "$second_result" == 0 ]]; then
    local second_admin_log="$real_evidence/second-admin-postflight.log"
    PHASE_DOCKER_ENV=(
      --env FG2_291_SNAPSHOT=/input/current-combined-snapshot.json
      --env FG2_291_SELECTOR=/input/selector.json
      --env FG2_291_MANIFEST=/run/second-cohort-manifest.json
      --env FG2_291_PROVIDER_BOUNDARY=real_external
      --env FG2_REQUIRE_REAL_SOURCE_COVERAGE=1
      --env FG2_ALLOW_JUSTIFIED_NOOP=1
    )
    if run_guarded_phase second_admin_postflight scheduled_second_pass_no_provider 0 0 0 0 \
        local_fixture_writes_allowed 100 "$FG2_REAL_SECOND_WORKERS_EFFECTS_SHA256" "$second_admin_log" \
        /workspace/tests/fg2_full_pipeline_pg17/verify_fg2_291_admin.py; then
      second_admin_result=PASS
    else
      second_result=1
    fi
    PHASE_DOCKER_ENV=()
  fi
  if [[ "$second_result" == 0 ]]; then
    [[ "$second_admin_result" == PASS ]] || fail second_admin_postflight ADMIN_POSTFLIGHT_MISSING
    printf 'phase=second_pass|result=PASS|workers=%s|admin=%s|provider_calls=0|database=snapshot_seeded_pg17_postgrest|local_fixture_writes_bounded=100_per_command|protected_and_ambiguous_rows_preserved=true\n' \
      "$second_worker_state" "$second_admin_result"
  else
    printf 'phase=second_pass|result=NOT_PASS|provider_calls=0_enforced|local_db=snapshot_seeded_pg17_postgrest|identity_or_command_failure=true\n'
  fi

  [[ "$first_admin_result" == PASS ]] || fail first_admin_postflight ADMIN_POSTFLIGHT_MISSING
  [[ "$first_entry_count" -gt 0 ]] || fail first_pass_identity FIRST_PASS_NO_DOWNSTREAM_WORK
  [[ "$second_result" == 0 && "$second_admin_result" == PASS ]] \
    || fail second_pass_identity SECOND_PASS_OR_ADMIN_NOT_COMPLETE
  printf 'phase=real_schedule_equivalent_trial|result=PASS_LOCAL_REAL_SERVICE_TRIAL|first_admin_postflight=%s|first_pass_entries=%s|second_pass=%s|second_entries=%s|second_admin_postflight=%s|provider_policy=openai_only|cloudflare_calls=0|selected_sources=natural_complete_cohort|production_writes=0|local_fixture_only=true\n' \
    "$first_admin_result" "$first_entry_count" "$second_worker_state" \
    "$second_entry_count" "$second_admin_result"
}
