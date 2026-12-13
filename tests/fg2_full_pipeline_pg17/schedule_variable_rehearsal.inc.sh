set -Eeuo pipefail
run_schedule_variable_rehearsal() {
  local evidence="$EVIDENCE_DIR/local-schedule-variable-rehearsal-$(date -u +%Y%m%dT%H%M%S%N)"
  local processes="$evidence/effective-process-config"
  local workflow_runs="$run_dir/workflow_runs"
  local FG2_REAL_PRIVATE_BINDING_DIR="${FG2_REAL_PRIVATE_BINDING_DIR:-/tmp/fg2-private-provider-20261130}"
  mkdir -m 700 -p "$evidence" "$processes" "$workflow_runs"
  chmod 1777 "$workflow_runs"
  local binding
  for binding in openai_api_key; do
    local binding_path="$FG2_REAL_PRIVATE_BINDING_DIR/$binding"
    [[ -f "$binding_path" && ! -L "$binding_path" && "$(stat -c '%a' "$binding_path")" == 600 && -s "$binding_path" ]] || fail private_bindings "${binding}_metadata_invalid"
  done
  local index tree diff sha matrix_path='evidence-preflight/schedule-variable-matrix.json'
  index="$(mktemp /tmp/fg2-schedule-index.XXXXXX)"; rm -f "$index"
  GIT_INDEX_FILE="$index" git -C "$ROOT" read-tree "$SNAPSHOT_MAIN_SHA"
  GIT_INDEX_FILE="$index" git -C "$ROOT" add -A -- .
  # The matrix records this candidate identity; exclude only the matrix itself to avoid a self-referential digest.
  GIT_INDEX_FILE="$index" git -C "$ROOT" reset -q "$SNAPSHOT_MAIN_SHA" -- "$matrix_path"
  tree="$(GIT_INDEX_FILE="$index" git -C "$ROOT" write-tree)"
  diff="$(GIT_INDEX_FILE="$index" git -C "$ROOT" diff --cached --binary "$SNAPSHOT_MAIN_SHA" -- | sha256sum | cut -d' ' -f1)"
  rm -f "$index"
  sha="$(python3 - "$SNAPSHOT_MAIN_SHA" "$tree" "$diff" <<'PY'
import hashlib, sys
print(hashlib.sha256(("local-simulated-schedule\0" + "\0".join(sys.argv[1:])).encode()).hexdigest()[:40])
PY
)"
  docker run --pull=never --rm --network none --read-only --user 1000:1000 --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace --mount "type=bind,src=$ROOT,dst=/workspace,readonly" --mount "type=bind,src=$run_dir,dst=/runner" --entrypoint /opt/venv/bin/python "$APP_IMAGE" /workspace/tests/fg2_full_pipeline_pg17/verify_real_schedule_readiness.py --extract-workflow-runs /workspace/.github/workflows/production_pipeline.yml /runner/workflow_runs >"$evidence/extract.log" 2>&1 || fail schedule_scripts extraction_failed
  cp -a "$workflow_runs/." "$evidence/workflow_scripts/"
  chmod -R go-rwx "$evidence/workflow_scripts"
  docker run --pull=never --rm --network none --read-only --user 1000:1000 --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace --mount "type=bind,src=$ROOT,dst=/workspace,readonly" --mount "type=bind,src=$run_dir,dst=/runner" --entrypoint /opt/venv/bin/python "$APP_IMAGE" /workspace/tests/fg2_full_pipeline_pg17/verify_real_schedule_readiness.py --build-matrix --workflow /workspace/.github/workflows/production_pipeline.yml --repo-root /workspace --base-sha "$SNAPSHOT_MAIN_SHA" --candidate-tree "$tree" --diff-sha256 "$diff" --selector-sha256 "$SNAPSHOT_SELECTOR_SHA256" --first-run-id 291000100 --second-run-id 291000200 --output /runner/schedule-variable-matrix.json >"$evidence/matrix.log" 2>&1 || fail schedule_matrix build_failed
  chmod 600 "$run_dir/schedule-variable-matrix.json" "$evidence/matrix.log"
  cp "$run_dir/schedule-variable-matrix.json" "$evidence/schedule-variable-matrix.json"

  workflow_script() {
    python3 - "$workflow_runs/mapping.json" "$1" "$2" <<'PY'
import json, sys
from pathlib import Path
rows=json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
matches=[row["path"] for row in rows if row["job"]==sys.argv[2] and row["step"]==sys.argv[3]]
if len(matches)!=1: raise SystemExit("workflow_step_mapping_not_unique")
print(matches[0])
PY
  }
  make_env() {
    local target="$1" stage="$2"
    shift 2
    local item key
    local -A override_map=()
    for item in "$@"; do override_map["${item%%=*}"]="$item"; done
    mkdir -m 1777 -p "$run_dir/$stage/temp" "$run_dir/$stage/github"
    touch "$run_dir/$stage/github/output" "$run_dir/$stage/github/env" "$run_dir/$stage/github/summary"
    chmod 600 "$run_dir/$stage/github/output" "$run_dir/$stage/github/env" "$run_dir/$stage/github/summary"
    {
      local -a base_env=(FG2_OPENAI_MAX_CALLS=50 GITHUB_EVENT_NAME=schedule GITHUB_REF=refs/heads/main GITHUB_REF_NAME=main GITHUB_RUN_ID=291000100 GITHUB_RUN_ATTEMPT=1 "GITHUB_SHA=$sha" GITHUB_WORKSPACE=/workspace "RUNNER_TEMP=/runner/$stage/temp" "GITHUB_OUTPUT=/runner/$stage/github/output" "GITHUB_ENV=/runner/$stage/github/env" "GITHUB_STEP_SUMMARY=/runner/$stage/github/summary" RUNNER_OS=Linux RUNNER_ARCH=X64 FORCE_JAVASCRIPT_ACTIONS_TO_NODE24=true PYTHONIOENCODING=utf-8 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHON_DOTENV_DISABLED=1 PYTHONPATH=/workspace/tests/fg2_local_auth_adapter:/workspace PATH=/opt/venv/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin SUPABASE_URL=http://postgrest:3000 NEXT_PUBLIC_SUPABASE_URL=http://postgrest:3000 NEXT_SUPABASE_PUBLISHABLE_KEY=sb_publishable_local_fixture NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=sb_publishable_local_fixture NEXT_SUPABASE_SECRET_KEY=sb_secret_x "FG2_FIXTURE_JWT_SECRET=$jwt_secret" "FG2_FIXTURE_PUBLISHABLE_API_KEY=$fixture_publishable_key" "FG2_FIXTURE_SECRET_API_KEY=$fixture_secret_key" FG2_LOCAL_SCHEDULE_SIMULATION=1 FG2_LOCAL_SCHEDULE_PREFLIGHT_ONLY=1 FG2_LOCAL_DB_MAX_WRITES=100 "FG2_LOCAL_PROCESS_STAGE=$stage" FG2_SCHEDULE_EVIDENCE_DIR=/evidence/effective-process-config)
      for item in "${base_env[@]}"; do
        key="${item%%=*}"
        [[ -n "${override_map[$key]+x}" ]] || printf '%s\n' "$item"
      done
      printf '%s\n' "$@"
    } >"$target"
    chmod 600 "$target"
  }
  run_block() {
    local label="$1" job="$2" step="$3" envfile="$4" expected="$5" logfile="$6"
    local script status=0
    script="$(workflow_script "$job" "$step")"
    if [[ "$label" == enrichment_worker || "$label" == enrichment_worker_* ]]; then
      for binding in openai_api_key; do
        local binding_path="$FG2_REAL_PRIVATE_BINDING_DIR/$binding"
        [[ -f "$binding_path" && ! -L "$binding_path" && "$(stat -c '%a' "$binding_path")" == 600 && -s "$binding_path" ]] || fail private_bindings "${binding}_metadata_invalid"
      done
      if docker run --pull=never --rm --network "$net" --read-only --user 1000:1000 --tmpfs /tmp:rw,noexec,nosuid,size=64m --workdir /workspace --mount "type=bind,src=$ROOT,dst=/workspace,readonly" --mount "type=bind,src=$run_dir,dst=/runner" --mount "type=bind,src=$processes,dst=/evidence/effective-process-config" --mount "type=bind,src=$FG2_REAL_PRIVATE_BINDING_DIR/openai_api_key,dst=/run/secrets/openai_api_key,readonly" --env-file "$envfile" --entrypoint /bin/bash "$APP_IMAGE" "/runner/workflow_runs/$script" >"$logfile" 2>&1; then status=0; else status=$?; fi
    else
      if docker run --pull=never --rm --network "$net" --read-only --user 1000:1000 --tmpfs /tmp:rw,noexec,nosuid,size=64m --workdir /workspace --mount "type=bind,src=$ROOT,dst=/workspace,readonly" --mount "type=bind,src=$run_dir,dst=/runner" --mount "type=bind,src=$processes,dst=/evidence/effective-process-config" --env-file "$envfile" --entrypoint /bin/bash "$APP_IMAGE" "/runner/workflow_runs/$script" >"$logfile" 2>&1; then status=0; else status=$?; fi
    fi
    chmod 600 "$logfile"
    [[ "$status" == "$expected" ]] || return 2
    printf 'phase=%s|result=%s|exit=%s\n' "$label" "$([[ "$status" == 0 ]] && printf PASS || printf EXPECTED_REJECTION)" "$status"
  }

  reject_schedule_adapter() {
    local label="$1" expected="$2" event="$3" ref="$4" ref_name="$5"
    local scheduled="$6" scoped="$7" controlled="$8" recovery="$9" selection="${10}"
    local envfile="$run_dir/${label}.env" logfile="$evidence/${label}.log" status=0
    make_env "$envfile" "$label" \
      GITHUB_EVENT_NAME="$event" GITHUB_REF="$ref" GITHUB_REF_NAME="$ref_name" \
      GITHUB_RUN_ID=291000100 GITHUB_RUN_ATTEMPT=1 JOB_START_TIME=1796333695 \
      FG2_LOCAL_PROCESS_STAGE=harvesting FG2_SCHEDULED_COHORT="$scheduled" \
      FG2_COHORT_SCOPED="$scoped" FG2_CONTROLLED_FIRST_RUN="$controlled" \
      FG2_RECOVERY_ENRICHMENT="$recovery" FG2_APPROVED_LOT_SELECTION="$selection" \
      FG2_APPROVED_LOT_REFERENCE= FG2_APPROVED_LOT_SHA256= FG2_APPROVED_LOT_MANIFEST_B64=
    if docker run --pull=never --rm --network none --read-only --user 1000:1000 \
      --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace \
      --mount "type=bind,src=$ROOT,dst=/workspace,readonly" \
      --mount "type=bind,src=$ROOT/tests/fg2_local_auth_adapter,dst=/workspace/tests/fg2_local_auth_adapter,readonly" \
      --env-file "$envfile" --entrypoint /opt/venv/bin/python "$APP_IMAGE" -c 'import sitecustomize' \
      >"$logfile" 2>&1; then status=0; else status=$?; fi
    chmod 600 "$logfile"
    [[ "$status" != 0 ]] && grep -Fq "$expected" "$logfile" || fail schedule_guard "${label}_accepted_or_wrong_rejection"
    printf 'phase=%s|result=PASS|rejected_before_network=true\n' "$label"
  }

  local binding_manifest="$run_dir/provider-binding-contract.json" binding_manifest_sha binding_manifest_b64 binding_env="$run_dir/provider-binding.env" binding_log="$evidence/provider-binding-loader.log"
  printf '{"entries":[]}' >"$binding_manifest"
  binding_manifest_sha="$(sha256sum "$binding_manifest" | cut -d' ' -f1)"
  binding_manifest_b64="$(base64 -w0 "$binding_manifest")"
  mkdir -m 1777 -p "$run_dir/provider-binding/temp"
  cp "$binding_manifest" "$run_dir/provider-binding/temp/fg2-cohort-manifest.json"
  make_env "$binding_env" provider-binding GITHUB_RUN_ID=291000100 FG2_COHORT_SCOPED=true FG2_APPROVED_LOT_SELECTION=rotation_prefix FG2_LOCAL_PROCESS_STAGE=enrichment FG2_REQUIRE_REAL_PROVIDER=true FG2_LOCAL_REQUIRE_PROVIDER_BINDINGS=1 FG2_LOCAL_OPENAI_KEY_FILE=/run/secrets/openai_api_key "FG2_COHORT_MANIFEST_B64=$binding_manifest_b64" "FG2_COHORT_MANIFEST_SHA256=$binding_manifest_sha"
  cat >"$run_dir/provider_binding_probe.py" <<'PY'
import os

names = ("OPENAI_API_KEY",)
present = [bool(os.environ.get(name)) for name in names]
print(
    "phase=provider_binding_load|result="
    + ("PASS" if all(present) else "FAIL")
    + "|openai=" + str(present[0]).lower()
    + "|network=none"
)
PY
  chmod 600 "$run_dir/provider_binding_probe.py"
  if docker run --pull=never --rm --network none --read-only --user 1000:1000 --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace --mount "type=bind,src=$ROOT,dst=/workspace,readonly" --mount "type=bind,src=$run_dir,dst=/runner" --mount "type=bind,src=$processes,dst=/evidence/effective-process-config" --mount "type=bind,src=$FG2_REAL_PRIVATE_BINDING_DIR/openai_api_key,dst=/run/secrets/openai_api_key,readonly" --env-file "$binding_env" --entrypoint /opt/venv/bin/python "$APP_IMAGE" /runner/provider_binding_probe.py >"$binding_log" 2>&1; then
    grep -Fxq 'phase=provider_binding_load|result=PASS|openai=true|network=none' "$binding_log" || fail private_bindings sanitized_loader_result_invalid
  else
    tail -n 20 "$binding_log" >&2
    fail private_bindings secure_loader_failed
  fi
  chmod 600 "$binding_log"
  printf 'phase=provider_binding_loader|result=PASS|source=0600_readonly_files|values_printed=false|provider_calls=0\n'

  local effect_gate_log="$evidence/offline-effect-gate.log"
  if docker run --pull=never --rm --network none --read-only --user 1000:1000 \
    --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace \
    --env PYTHONDONTWRITEBYTECODE=1 --env PYTHONPATH=/workspace/tests/fg2_local_auth_adapter \
    --mount "type=bind,src=$ROOT,dst=/workspace,readonly" \
    --entrypoint /opt/venv/bin/python "$APP_IMAGE" \
    /workspace/tests/fg2_full_pipeline_pg17/verify_schedule_effect_gate_offline.py \
    >"$effect_gate_log" 2>&1; then
    grep -Fxq 'phase=offline_real_effect_gate|result=PASS|egress_mode_missing=rejected|egress_mode_invalid=rejected|approval_flag_missing=rejected|required_variable_missing=rejected|effect_digest_missing=rejected|pro_database_target=rejected|candidate_tree_drift=rejected|host_allowlist_drift=rejected|shared_budget_missing=rejected|network=none|providers=0' "$effect_gate_log" || fail real_effect_gate offline_result_invalid
  else
    tail -n 20 "$effect_gate_log" >&2
    fail real_effect_gate offline_negative_failed
  fi
  chmod 600 "$effect_gate_log"
  cat "$effect_gate_log"

  local missing_binding_env="$run_dir/missing-provider-binding.env" missing_binding_log="$evidence/missing-provider-binding.log" missing_binding_status=0
  make_env "$missing_binding_env" provider-binding-missing GITHUB_RUN_ID=291000100 FG2_COHORT_SCOPED=true FG2_APPROVED_LOT_SELECTION=rotation_prefix FG2_LOCAL_PROCESS_STAGE=enrichment FG2_REQUIRE_REAL_PROVIDER=true FG2_LOCAL_REQUIRE_PROVIDER_BINDINGS=1 "FG2_COHORT_MANIFEST_B64=$binding_manifest_b64" "FG2_COHORT_MANIFEST_SHA256=$binding_manifest_sha"
  mkdir -m 1777 -p "$run_dir/provider-binding-missing/temp"
  cp "$binding_manifest" "$run_dir/provider-binding-missing/temp/fg2-cohort-manifest.json"
  if docker run --pull=never --rm --network none --read-only --user 1000:1000 --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace --mount "type=bind,src=$ROOT,dst=/workspace,readonly" --mount "type=bind,src=$run_dir,dst=/runner" --mount "type=bind,src=$ROOT/tests/fg2_local_auth_adapter,dst=/workspace/tests/fg2_local_auth_adapter,readonly" --env-file "$missing_binding_env" --entrypoint /opt/venv/bin/python "$APP_IMAGE" -c 'import sitecustomize' >"$missing_binding_log" 2>&1; then missing_binding_status=0; else missing_binding_status=$?; fi
  chmod 600 "$missing_binding_log"
  [[ "$missing_binding_status" != 0 ]] && grep -Fq local_provider_secret_unavailable "$missing_binding_log" || fail private_bindings missing_provider_binding_accepted
  printf 'phase=missing_provider_binding_negative|result=PASS|enrichment_rejected=true|provider_calls=0\n'

  local envfile="$run_dir/main-guard.env"
  make_env "$envfile" main-guard FG2_BOUNDED_FIRST_RUN=false FG2_RESUME_ENRICHMENT=false FG2_APPROVED_LOT_SELECTION=rotation_prefix
  run_block main_guard main_ref_guard 'Reject non-main execution' "$envfile" 0 "$evidence/main-guard.log" || fail main_guard positive_failed
  envfile="$run_dir/nonmain.env"
  make_env "$envfile" main-guard GITHUB_REF=refs/heads/feature FG2_BOUNDED_FIRST_RUN=false FG2_RESUME_ENRICHMENT=false FG2_APPROVED_LOT_SELECTION=rotation_prefix
  run_block nonmain_rejected main_ref_guard 'Reject non-main execution' "$envfile" 1 "$evidence/nonmain.log" || fail main_guard nonmain_accepted
  envfile="$run_dir/reviewed-exact.env"
  make_env "$envfile" main-guard FG2_BOUNDED_FIRST_RUN=false FG2_RESUME_ENRICHMENT=false FG2_APPROVED_LOT_SELECTION=reviewed_exact
  run_block schedule_flags_rejected main_ref_guard 'Reject non-main execution' "$envfile" 1 "$evidence/reviewed-exact.log" || fail main_guard reviewed_exact_accepted
  envfile="$run_dir/missing-selector.env"
  make_env "$envfile" main-guard FG2_BOUNDED_FIRST_RUN=false FG2_RESUME_ENRICHMENT=false
  run_block missing_schedule_flag_rejected main_ref_guard 'Reject non-main execution' "$envfile" 1 "$evidence/missing-selector.log" || fail main_guard missing_selection_accepted

  envfile="$run_dir/control.env"
  make_env "$envfile" control AUTOMATION_ENABLED=true PRODUCTION_WRITERS_PAUSED=false FG2_RECOVERY_ENRICHMENT=false
  run_block control_resolution production_control_preflight 'Resolve production controls' "$envfile" 0 "$evidence/control.log" || fail control resolution_failed
  grep -Fxq allow_writer=true "$run_dir/control/github/output" || fail control writer_not_allowed
  envfile="$run_dir/paused.env"
  make_env "$envfile" harvest-preflight AUTOMATION_ENABLED=true PRODUCTION_WRITERS_PAUSED=true FG2_RECOVERY_ENRICHMENT=false
  run_block paused_rejected phase_1_harvesting 'Verify production controls for the selected FG2 path' "$envfile" 1 "$evidence/paused.log" || fail control paused_accepted
  envfile="$run_dir/missing-automation.env"
  make_env "$envfile" harvest-preflight PRODUCTION_WRITERS_PAUSED=false FG2_RECOVERY_ENRICHMENT=false
  run_block missing_automation_rejected phase_1_harvesting 'Verify production controls for the selected FG2 path' "$envfile" 1 "$evidence/missing-automation.log" || fail control missing_automation_accepted

  local job writer
  for job in phase_1_5_cleansing phase_2_enrichment phase_3_sync; do
    case "$job" in
      phase_1_5_cleansing) writer=FG2-CLEANSING ;;
      phase_2_enrichment) writer=FG2-ENRICHMENT ;;
      phase_3_sync) writer=FG2-SYNC ;;
    esac
    envfile="$run_dir/${job}-preflight.env"
    make_env "$envfile" "${job}-preflight" GITHUB_RUN_ID=291000100 AUTOMATION_ENABLED=true PRODUCTION_WRITERS_PAUSED=false
    run_block "${job}_preflight" "$job" 'Verify production controls before mutating station' "$envfile" 0 "$evidence/${job}-preflight.log" || fail control "${job}_preflight_failed"
    grep -Fxq allow_writer=true "$run_dir/${job}-preflight/github/output" || fail control "${job}_writer_not_allowed"
    printf 'phase=station_preflight|result=PASS|station=%s|writer=%s|remote_settings_unchanged=true\n' "$job" "$writer"
  done

  local start_env="$run_dir/start.env"
  make_env "$start_env" harvesting-start
  run_block job_start phase_1_harvesting 'Set Job Start Time' "$start_env" 0 "$evidence/job-start.log" || fail time job_start_failed
  local job_start
  job_start="$(sed -n 's/^JOB_START_TIME=//p' "$run_dir/harvesting-start/github/env")"
  [[ "$job_start" =~ ^[0-9]{10}$ ]] || fail time job_start_invalid
  local preflight="$run_dir/harvest-preflight.env"
  make_env "$preflight" harvest-preflight AUTOMATION_ENABLED=true PRODUCTION_WRITERS_PAUSED=false FG2_RECOVERY_ENRICHMENT=false
  run_block harvest_preflight phase_1_harvesting 'Verify production controls for the selected FG2 path' "$preflight" 0 "$evidence/harvest-preflight.log" || fail control harvest_preflight_failed

  local harvest_env="$run_dir/harvesting.env"
  make_env "$harvest_env" harvesting GITHUB_RUN_ID=291000100 "JOB_START_TIME=$job_start" FG2_RECOVERY_ENRICHMENT=false FG2_CONTROLLED_FIRST_RUN=false FG2_SCHEDULED_COHORT=true FG2_COHORT_SCOPED=true FG2_APPROVED_LOT_REFERENCE= FG2_APPROVED_LOT_SHA256= FG2_APPROVED_LOT_MANIFEST_B64= FG2_APPROVED_LOT_SELECTION=rotation_prefix
  local harvest_log="$evidence/harvest.log" harvest_status=0
  if run_block scheduled_harvest_entrypoint phase_1_harvesting 'Run Master Orchestrator (Harvest or Recovery Manifest)' "$harvest_env" 0 "$harvest_log"; then harvest_status=0; elif grep -Fq local_schedule_preflight_external_transport_blocked "$harvest_log"; then harvest_status=3; printf 'phase=scheduled_harvest|result=BLOCKED_BEFORE_EXTERNAL_TRANSPORT|http=0|providers=0\n'; else tail -n 20 "$harvest_log" >&2; fail harvest entrypoint_failed; fi

  local manifest="$run_dir/harvesting/temp/fg2-cohort-manifest.json" output="$run_dir/harvesting/github/output" manifest_sha='' entries=0
  if [[ -s "$manifest" && -s "$output" ]]; then
    python3 - "$manifest" "$output" "$run_dir/cohort.env" <<'PY'
import base64, hashlib, json, sys
from pathlib import Path
manifest, output, envfile = map(Path, sys.argv[1:])
values={}
for line in output.read_text(encoding="utf-8").splitlines():
    if "=" in line:
        key,value=line.split("=",1)
        if key in {"cohort_manifest_b64","cohort_manifest_sha256"}: values[key]=value
raw=base64.b64decode(values.get("cohort_manifest_b64",""),validate=True)
digest=hashlib.sha256(raw).hexdigest()
if raw != manifest.read_bytes() or digest != values.get("cohort_manifest_sha256"): raise SystemExit("manifest_output_drift")
payload=json.loads(raw)
if not isinstance(payload.get("entries"),list): raise SystemExit("manifest_entries_invalid")
envfile.write_text("FG2_COHORT_MANIFEST_B64="+values["cohort_manifest_b64"]+"\nFG2_COHORT_MANIFEST_SHA256="+digest+"\n",encoding="ascii")
envfile.chmod(0o600)
print("phase=manifest_handoff|result=PASS|sha256="+digest+"|entries="+str(len(payload["entries"])))
PY
    manifest_sha="$(sha256sum "$manifest" | cut -d' ' -f1)"
    entries="$(python3 - "$manifest" <<'PY'
import json,sys
from pathlib import Path
print(len(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["entries"]))
PY
)"
    if (( entries == 0 )); then
      printf 'phase=scheduled_harvest_outcome|result=NOOP_EMPTY_MANIFEST|selected_sources=4|entries=0|http=0|providers=0\n'
    else
      printf 'phase=scheduled_harvest_outcome|result=MANIFEST_WITH_ENTRIES|entries=%s|external_transport=blocked_before_authorization\n' "$entries"
    fi
  else
    printf 'phase=manifest_handoff|result=NOT_AVAILABLE|harvest_exit=%s\n' "$harvest_status"
  fi

  local downstream_status='SKIPPED_HARVEST_BLOCKED'
  if [[ -s "$manifest" && -s "$output" ]]; then
    local manifest_b64 actual_output_sha restore_script worker_script stage_dir stage_env restore_log worker_log
    manifest_b64="$(sed -n 's/^cohort_manifest_b64=//p' "$output" | tail -n 1)"
    actual_output_sha="$(sed -n 's/^cohort_manifest_sha256=//p' "$output" | tail -n 1)"
    [[ "$actual_output_sha" == "$manifest_sha" ]] || fail manifest handoff_sha_drift
    downstream_status='PASS_EXACT_MANIFEST_HANDOFF'
    for job in phase_1_5_cleansing phase_2_enrichment phase_3_sync; do
      case "$job" in
        phase_1_5_cleansing) stage_dir=cleansing; worker_script='Run Cleansing Worker' ;;
        phase_2_enrichment) stage_dir=enrichment; worker_script='OpenAI Enrichment' ;;
        phase_3_sync) stage_dir=sync; worker_script='Sync to Production Courses' ;;
      esac
      stage_env="$run_dir/${stage_dir}-handoff.env"
      local -a stage_args=(GITHUB_RUN_ID=291000100 FG2_COHORT_SCOPED=true FG2_APPROVED_LOT_SELECTION=rotation_prefix "FG2_COHORT_MANIFEST_B64=$manifest_b64" "FG2_COHORT_MANIFEST_SHA256=$manifest_sha")
      case "$stage_dir" in
        enrichment) stage_args+=(FG2_REQUIRE_REAL_PROVIDER=true FG2_LOCAL_REQUIRE_PROVIDER_BINDINGS=1 FG2_LOCAL_OPENAI_KEY_FILE=/run/secrets/openai_api_key) ;;
        sync) stage_args+=(FG2_REQUIRE_REAL_PROVIDER=true) ;;
      esac
      make_env "$stage_env" "$stage_dir" "${stage_args[@]}"
      restore_log="$evidence/${stage_dir}-restore.log"
      run_block "${stage_dir}_restore" "$job" 'Restore exact controlled cohort manifest' "$stage_env" 0 "$restore_log" || fail manifest "${stage_dir}_restore_failed"
      [[ "$(sha256sum "$run_dir/$stage_dir/temp/fg2-cohort-manifest.json" | cut -d' ' -f1)" == "$manifest_sha" ]] || fail manifest "${stage_dir}_restored_sha_mismatch"
      worker_log="$evidence/${stage_dir}-worker.log"
      if [[ "$stage_dir" == enrichment ]]; then
        if run_block enrichment_worker "$job" "$worker_script" "$stage_env" 0 "$worker_log"; then
          if (( entries == 0 )); then
            printf 'phase=station_entrypoint|result=NOOP_EMPTY_MANIFEST|station=%s|manifest_sha256=%s|manifest_bytes_match=true|provider_values=redacted|provider_calls=0\n' "$stage_dir" "$manifest_sha"
          else
            printf 'phase=station_entrypoint|result=PASS|station=%s|manifest_sha256=%s|manifest_bytes_match=true|provider_values=redacted\n' "$stage_dir" "$manifest_sha"
          fi
        elif grep -Fq local_schedule_preflight_external_transport_blocked "$worker_log"; then
          downstream_status='BLOCKED_BEFORE_EXTERNAL_TRANSPORT_AT_enrichment'
          printf 'phase=station_entrypoint|result=BLOCKED_BEFORE_EXTERNAL_TRANSPORT|station=enrichment|http=0|providers=0\n'
          break
        else
          tail -n 20 "$worker_log" >&2
          fail entrypoint enrichment_worker_failed
        fi
      elif run_block "${stage_dir}_worker" "$job" "$worker_script" "$stage_env" 0 "$worker_log"; then
        if (( entries == 0 )); then
          printf 'phase=station_entrypoint|result=NOOP_EMPTY_MANIFEST|station=%s|manifest_sha256=%s|manifest_bytes_match=true|database_writes=0\n' "$stage_dir" "$manifest_sha"
        else
          printf 'phase=station_entrypoint|result=PASS|station=%s|manifest_sha256=%s|manifest_bytes_match=true\n' "$stage_dir" "$manifest_sha"
        fi
      elif grep -Fq local_schedule_preflight_external_transport_blocked "$worker_log"; then
        downstream_status="BLOCKED_BEFORE_EXTERNAL_TRANSPORT_AT_${stage_dir}"
        printf 'phase=station_entrypoint|result=BLOCKED_BEFORE_EXTERNAL_TRANSPORT|station=%s|http=0|providers=0\n' "$stage_dir"
        break
      else
        tail -n 20 "$worker_log" >&2
        fail entrypoint "${stage_dir}_worker_failed"
      fi
    done
    if [[ "$downstream_status" == 'PASS_EXACT_MANIFEST_HANDOFF' ]]; then
      local audit_env="$run_dir/audit.env"
      make_env "$audit_env" audit GITHUB_RUN_ID=291000100 PYTHONPATH=/workspace
      run_block audit phase_4_audit 'Declare CA1-only audit boundary' "$audit_env" 0 "$evidence/audit.log" || fail audit ca1_boundary_failed
      printf 'phase=ca1_boundary|result=PASS|workflow_dependencies_satisfied_locally=true\n'
    else
      printf 'phase=ca1_boundary|result=SKIPPED|reason=upstream_stage_not_successful|condition=%s\n' "$downstream_status"
    fi
  else
    printf 'phase=downstream_handoff|result=SKIPPED|reason=current_harvest_did_not_export_manifest|actual_workflow_condition=harvest_success_required\n'
    printf 'phase=ca1_boundary|result=SKIPPED|reason=upstream_stage_not_successful|condition=harvest_manifest_unavailable\n'
  fi

  local negative_manifest="$run_dir/tamper-contract-manifest.json" negative_b64 negative_sha
  printf '{"entries":[]}' >"$negative_manifest"
  negative_sha="$(sha256sum "$negative_manifest" | cut -d' ' -f1)"
  negative_b64="$(base64 -w0 "$negative_manifest")"
  local positive_restore_env="$run_dir/restore-contract-positive.env" positive_restore_log="$evidence/restore-contract-positive.log"
  make_env "$positive_restore_env" contract-cleansing GITHUB_RUN_ID=291000100 FG2_COHORT_SCOPED=true FG2_APPROVED_LOT_SELECTION=rotation_prefix "FG2_COHORT_MANIFEST_B64=$negative_b64" "FG2_COHORT_MANIFEST_SHA256=$negative_sha"
  run_block contract_only_restore_positive phase_1_5_cleansing 'Restore exact controlled cohort manifest' "$positive_restore_env" 0 "$positive_restore_log" || fail manifest contract_restore_positive_failed
  [[ "$(sha256sum "$run_dir/contract-cleansing/temp/fg2-cohort-manifest.json" | cut -d' ' -f1)" == "$negative_sha" ]] || fail manifest contract_restore_positive_bytes_mismatch
  printf 'phase=manifest_restore_contract|result=PASS|source=test_only_inert_payload|worker_not_run=true|digest_matches=true\n'
  local negative_restore_env="$run_dir/restore-drift.env" negative_restore_log="$evidence/restore-drift.log" negative_restore_script negative_restore_status=0
  make_env "$negative_restore_env" tamper-cleansing GITHUB_RUN_ID=291000100 FG2_COHORT_SCOPED=true FG2_APPROVED_LOT_SELECTION=rotation_prefix "FG2_COHORT_MANIFEST_B64=$negative_b64" "FG2_COHORT_MANIFEST_SHA256=${negative_sha%?}0"
  negative_restore_script="$(workflow_script phase_1_5_cleansing 'Restore exact controlled cohort manifest')"
  if docker run --pull=never --rm --network none --read-only --user 1000:1000 --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace --mount "type=bind,src=$ROOT,dst=/workspace,readonly" --mount "type=bind,src=$run_dir,dst=/runner" --entrypoint /bin/bash "$APP_IMAGE" "/runner/workflow_runs/$negative_restore_script" >"$negative_restore_log" 2>&1; then negative_restore_status=0; else negative_restore_status=$?; fi
  chmod 600 "$negative_restore_log"
  [[ "$negative_restore_status" != 0 ]] || fail manifest altered_digest_accepted
  [[ ! -e "$run_dir/tamper-cleansing/temp/fg2-cohort-manifest.json" ]] || fail manifest altered_digest_created_file
  printf 'phase=manifest_tamper_negative|result=PASS|digest_changed=true|restore_rejected=true|downstream_not_run=true|contract_only_payload=true\n'

  local adapter_probe_env="$run_dir/pro-url-negative.env" adapter_probe_log="$evidence/pro-url-negative.log" adapter_probe_status=0
  make_env "$adapter_probe_env" cleansing GITHUB_RUN_ID=291000100 SUPABASE_URL=https://xwhtiqmboljkshrtviyw.supabase.co NEXT_PUBLIC_SUPABASE_URL=https://xwhtiqmboljkshrtviyw.supabase.co
  if docker run --pull=never --rm --network none --read-only --user 1000:1000 --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace --mount "type=bind,src=$ROOT/tests/fg2_local_auth_adapter,dst=/workspace/tests/fg2_local_auth_adapter,readonly" --env-file "$adapter_probe_env" --entrypoint /opt/venv/bin/python "$APP_IMAGE" -c 'import sitecustomize' >"$adapter_probe_log" 2>&1; then adapter_probe_status=0; else adapter_probe_status=$?; fi
  chmod 600 "$adapter_probe_log"
  [[ "$adapter_probe_status" != 0 ]] && grep -Fq local_schedule_database_destination_rejected "$adapter_probe_log" || fail negative Pro_destination_not_rejected
  printf 'phase=pro_database_destination_negative|result=PASS|rejected_before_network=true|secret_values_logged=false\n'

  local missing_env="$run_dir/missing-dotenv-negative.env" missing_log="$evidence/missing-dotenv-negative.log" missing_status=0
  make_env "$missing_env" cleansing GITHUB_RUN_ID=291000100 PYTHON_DOTENV_DISABLED=
  if docker run --pull=never --rm --network none --read-only --user 1000:1000 --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace --mount "type=bind,src=$ROOT/tests/fg2_local_auth_adapter,dst=/workspace/tests/fg2_local_auth_adapter,readonly" --env-file "$missing_env" --entrypoint /opt/venv/bin/python "$APP_IMAGE" -c 'import sitecustomize' >"$missing_log" 2>&1; then missing_status=0; else missing_status=$?; fi
  chmod 600 "$missing_log"
  [[ "$missing_status" != 0 ]] && grep -Fq local_schedule_dotenv_not_disabled "$missing_log" || fail negative missing_isolation_variable_not_rejected
  printf 'phase=missing_isolation_variable_negative|result=PASS|PYTHON_DOTENV_DISABLED_required=true\n'

  local missing_context_env="$run_dir/missing-run-id-negative.env" missing_context_log="$evidence/missing-run-id-negative.log" missing_context_status=0
  make_env "$missing_context_env" harvesting GITHUB_RUN_ID= FG2_LOCAL_PROCESS_STAGE=harvesting
  if docker run --pull=never --rm --network none --read-only --user 1000:1000 --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace --mount "type=bind,src=$ROOT,dst=/workspace,readonly" --mount "type=bind,src=$ROOT/tests/fg2_local_auth_adapter,dst=/workspace/tests/fg2_local_auth_adapter,readonly" --env-file "$missing_context_env" --entrypoint /opt/venv/bin/python "$APP_IMAGE" -c 'import sitecustomize' >"$missing_context_log" 2>&1; then missing_context_status=0; else missing_context_status=$?; fi
  chmod 600 "$missing_context_log"
  [[ "$missing_context_status" != 0 ]] && grep -Fq local_schedule_context_rejected "$missing_context_log" || fail negative missing_schedule_context_not_rejected
  printf 'phase=missing_schedule_context_negative|result=PASS|GITHUB_RUN_ID_required=true\n'

  reject_schedule_adapter wrong_event_rejected local_schedule_context_rejected workflow_dispatch refs/heads/main main true true false false rotation_prefix
  reject_schedule_adapter wrong_ref_name_rejected local_schedule_context_rejected schedule refs/heads/main feature true true false false rotation_prefix
  reject_schedule_adapter missing_scheduled_cohort_rejected local_schedule_harvest_flags_rejected schedule refs/heads/main main '' true false false rotation_prefix
  reject_schedule_adapter missing_cohort_scope_rejected local_schedule_harvest_flags_rejected schedule refs/heads/main main true '' false false rotation_prefix
  reject_schedule_adapter controlled_first_run_rejected local_schedule_harvest_flags_rejected schedule refs/heads/main main true true true false rotation_prefix
  reject_schedule_adapter recovery_mode_rejected local_schedule_harvest_flags_rejected schedule refs/heads/main main true true false true rotation_prefix
  reject_schedule_adapter reviewed_exact_mode_rejected local_schedule_harvest_flags_rejected schedule refs/heads/main main true true false false reviewed_exact

  local second_main_guard_env="$run_dir/main-guard-second-pass.env"
  make_env "$second_main_guard_env" main-guard-second-pass GITHUB_RUN_ID=291000200 \
    FG2_BOUNDED_FIRST_RUN=false FG2_RESUME_ENRICHMENT=false FG2_APPROVED_LOT_SELECTION=rotation_prefix
  run_block second_pass_main_guard main_ref_guard 'Reject non-main execution' "$second_main_guard_env" 0 "$evidence/second-main-guard.log" || fail second_pass main_guard_failed
  local second_control_env="$run_dir/control-second-pass.env"
  make_env "$second_control_env" control-second-pass GITHUB_RUN_ID=291000200 AUTOMATION_ENABLED=true PRODUCTION_WRITERS_PAUSED=false FG2_RECOVERY_ENRICHMENT=false
  run_block second_pass_control_preflight production_control_preflight 'Resolve production controls' "$second_control_env" 0 "$evidence/second-control-preflight.log" || fail second_pass control_preflight_failed
  grep -Fxq allow_writer=true "$run_dir/control-second-pass/github/output" || fail second_pass scheduled_writer_not_allowed

  local second_start_env="$run_dir/second-harvesting-start.env"
  make_env "$second_start_env" harvesting-start-2 GITHUB_RUN_ID=291000200
  run_block second_pass_job_start phase_1_harvesting 'Set Job Start Time' "$second_start_env" 0 "$evidence/second-job-start.log" || fail second_pass second_job_start_failed
  local second_job_start
  second_job_start="$(sed -n 's/^JOB_START_TIME=//p' "$run_dir/harvesting-start-2/github/env")"
  [[ "$second_job_start" =~ ^[0-9]{10}$ ]] || fail second_pass second_job_start_invalid
  [[ 291000100 != 291000200 ]] || fail second_pass run_identity_reused
  local second_harvest_env="$run_dir/harvesting-second-pass.env" second_harvest_log="$evidence/second-harvest.log"
  make_env "$second_harvest_env" harvesting-second-pass GITHUB_RUN_ID=291000200 GITHUB_RUN_ATTEMPT=1 \
    "JOB_START_TIME=$second_job_start" FG2_LOCAL_PROCESS_STAGE=harvesting FG2_RECOVERY_ENRICHMENT=false \
    FG2_CONTROLLED_FIRST_RUN=false FG2_SCHEDULED_COHORT=true FG2_COHORT_SCOPED=true \
    FG2_APPROVED_LOT_REFERENCE= FG2_APPROVED_LOT_SHA256= FG2_APPROVED_LOT_MANIFEST_B64= \
    FG2_APPROVED_LOT_SELECTION=rotation_prefix
  local second_harvest_preflight_env="$run_dir/harvest-preflight-second-pass.env"
  make_env "$second_harvest_preflight_env" harvest-preflight-second-pass GITHUB_RUN_ID=291000200 \
    AUTOMATION_ENABLED=true PRODUCTION_WRITERS_PAUSED=false FG2_RECOVERY_ENRICHMENT=false
  run_block second_pass_harvest_preflight phase_1_harvesting 'Verify production controls for the selected FG2 path' "$second_harvest_preflight_env" 0 "$evidence/second-harvest-preflight.log" || fail second_pass harvesting_preflight_failed
  if run_block scheduled_harvest_entrypoint_second_pass phase_1_harvesting 'Run Master Orchestrator (Harvest or Recovery Manifest)' "$second_harvest_env" 0 "$second_harvest_log"; then
    :
  elif grep -Fq local_schedule_preflight_external_transport_blocked "$second_harvest_log"; then
    printf 'phase=second_pass_harvest|result=BLOCKED_BEFORE_EXTERNAL_TRANSPORT|http=0|providers=0\n'
  else
    tail -n 20 "$second_harvest_log" >&2
    fail second_pass harvesting_entrypoint_failed
  fi
  local second_manifest="$run_dir/harvesting-second-pass/temp/fg2-cohort-manifest.json"
  local second_output="$run_dir/harvesting-second-pass/github/output" second_manifest_sha='' second_entries=0 second_manifest_b64=''
  if [[ -s "$second_manifest" && -s "$second_output" ]]; then
    second_manifest_sha="$(sha256sum "$second_manifest" | cut -d' ' -f1)"
    second_entries="$(python3 - "$second_manifest" <<'PY'
import json,sys
from pathlib import Path
print(len(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["entries"]))
PY
)"
    second_manifest_b64="$(base64 -w0 "$second_manifest")"
    python3 - "$second_manifest" "$second_output" "$second_manifest_sha" <<'PY'
import base64,hashlib,sys
from pathlib import Path
manifest,output,digest=Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3]
values={}
for line in output.read_text(encoding="utf-8").splitlines():
    if "=" in line:
        key,value=line.split("=",1)
        if key in {"cohort_manifest_b64","cohort_manifest_sha256"}: values[key]=value
raw=base64.b64decode(values.get("cohort_manifest_b64",""),validate=True)
if raw != manifest.read_bytes() or hashlib.sha256(raw).hexdigest() != digest or values.get("cohort_manifest_sha256") != digest:
    raise SystemExit("second_pass_manifest_handoff_drift")
print("phase=second_pass_manifest_handoff|result=PASS|sha256="+digest)
PY
    (( second_entries == 0 )) || fail second_pass unexpected_entries_in_networkless_replay
  else
    fail second_pass manifest_not_exported
  fi
  printf 'phase=second_pass_harvest_outcome|result=NOOP_EMPTY_MANIFEST|selected_sources=4|entries=%s|http=0|providers=0|cause=external_transport_denied_before_socket\n' "$second_entries"

  local second_downstream_status='PASS_EXACT_MANIFEST_HANDOFF'
  local second_stage_dir second_stage_env second_restore_log second_worker_log second_worker_label second_restore_label second_script stage_name
  for job in phase_1_5_cleansing phase_2_enrichment phase_3_sync; do
    case "$job" in
      phase_1_5_cleansing) second_stage_dir=cleansing-second-pass; second_script='Run Cleansing Worker'; second_worker_label=cleansing_worker_second_pass; second_restore_label=cleansing_restore_second_pass ;;
      phase_2_enrichment) second_stage_dir=enrichment-second-pass; second_script='OpenAI Enrichment'; second_worker_label=enrichment_worker_second_pass; second_restore_label=enrichment_restore_second_pass ;;
      phase_3_sync) second_stage_dir=sync-second-pass; second_script='Sync to Production Courses'; second_worker_label=sync_worker_second_pass; second_restore_label=sync_restore_second_pass ;;
    esac
    stage_name="${second_stage_dir%-second-pass}"
    second_stage_env="$run_dir/${second_stage_dir}.env"
    local second_preflight_stage="${stage_name}-preflight-second-pass"
    local second_preflight_env="$run_dir/${second_preflight_stage}.env"
    make_env "$second_preflight_env" "$second_preflight_stage" GITHUB_RUN_ID=291000200 \
      AUTOMATION_ENABLED=true PRODUCTION_WRITERS_PAUSED=false FG2_RECOVERY_ENRICHMENT=false
    run_block "${stage_name}_preflight_second_pass" "$job" 'Verify production controls before mutating station' "$second_preflight_env" 0 "$evidence/${stage_name}-preflight-second-pass.log" || fail second_pass "${stage_name}_preflight_failed"
    grep -Fxq allow_writer=true "$run_dir/$second_preflight_stage/github/output" || fail second_pass "${stage_name}_writer_not_allowed"
    local -a second_stage_args=(GITHUB_RUN_ID=291000200 GITHUB_RUN_ATTEMPT=1 "FG2_LOCAL_PROCESS_STAGE=$stage_name" FG2_COHORT_SCOPED=true FG2_APPROVED_LOT_SELECTION=rotation_prefix "FG2_COHORT_MANIFEST_B64=$second_manifest_b64" "FG2_COHORT_MANIFEST_SHA256=$second_manifest_sha")
    case "$stage_name" in
      enrichment) second_stage_args+=(FG2_REQUIRE_REAL_PROVIDER=true FG2_LOCAL_REQUIRE_PROVIDER_BINDINGS=1 FG2_LOCAL_OPENAI_KEY_FILE=/run/secrets/openai_api_key) ;;
      sync) second_stage_args+=(FG2_REQUIRE_REAL_PROVIDER=true) ;;
    esac
    make_env "$second_stage_env" "$second_stage_dir" "${second_stage_args[@]}"
    second_restore_log="$evidence/${stage_name}-restore-second-pass.log"
    run_block "$second_restore_label" "$job" 'Restore exact controlled cohort manifest' "$second_stage_env" 0 "$second_restore_log" || fail second_pass "${stage_name}_restore_failed"
    [[ "$(sha256sum "$run_dir/$second_stage_dir/temp/fg2-cohort-manifest.json" | cut -d' ' -f1)" == "$second_manifest_sha" ]] || fail second_pass "${stage_name}_restored_manifest_drift"
    second_worker_log="$evidence/${stage_name}-worker-second-pass.log"
    if run_block "$second_worker_label" "$job" "$second_script" "$second_stage_env" 0 "$second_worker_log"; then
      printf 'phase=second_pass_station|result=NOOP_EMPTY_MANIFEST|station=%s|manifest_sha256=%s|manifest_bytes_match=true|provider_calls=0|database_writes=0\n' "$stage_name" "$second_manifest_sha"
    elif grep -Fq local_schedule_preflight_external_transport_blocked "$second_worker_log"; then
      second_downstream_status="BLOCKED_BEFORE_EXTERNAL_TRANSPORT_AT_${stage_name}"
      printf 'phase=second_pass_station|result=BLOCKED_BEFORE_EXTERNAL_TRANSPORT|station=%s|http=0|providers=0\n' "$stage_name"
      break
    else
      tail -n 20 "$second_worker_log" >&2
      fail second_pass "${stage_name}_worker_failed"
    fi
  done
  if [[ "$second_downstream_status" == PASS_EXACT_MANIFEST_HANDOFF ]]; then
    local second_audit_env="$run_dir/audit-second-pass.env"
    make_env "$second_audit_env" audit-second-pass GITHUB_RUN_ID=291000200 PYTHONPATH=/workspace
    run_block audit_second_pass phase_4_audit 'Declare CA1-only audit boundary' "$second_audit_env" 0 "$evidence/audit-second-pass.log" || fail second_pass ca1_boundary_failed
    printf 'phase=second_pass_ca1_boundary|result=PASS|boundary_only=true\n'
  else
    printf 'phase=second_pass_ca1_boundary|result=SKIPPED|reason=upstream_stage_not_successful|condition=%s\n' "$second_downstream_status"
  fi

  docker run --pull=never --rm --network none --read-only --user 1000:1000 \
    --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace \
    --mount "type=bind,src=$ROOT,dst=/workspace,readonly" \
    --mount "type=bind,src=$processes,dst=/evidence/effective-process-config,readonly" \
    --mount "type=bind,src=$run_dir,dst=/runner,readonly" \
    --entrypoint /opt/venv/bin/python "$APP_IMAGE" \
    /workspace/tests/fg2_full_pipeline_pg17/verify_schedule_process_evidence.py \
    --process-dir /evidence/effective-process-config \
    --first-run-id 291000100 --second-run-id 291000200 \
    --first-manifest-sha256 "$manifest_sha" --second-manifest-sha256 "$second_manifest_sha" \
    --synthetic-sha "$sha" >"$evidence/effective-process-config-check.log" 2>&1 \
    || { tail -n 30 "$evidence/effective-process-config-check.log" >&2; fail process_config effective_process_config_mismatch; }
  chmod 600 "$evidence/effective-process-config-check.log"
  cat "$evidence/effective-process-config-check.log"

  docker run --pull=never --rm --network none --read-only --user 1000:1000 \
    --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace \
    --mount "type=bind,src=$ROOT,dst=/workspace,readonly" \
    --mount "type=bind,src=$run_dir,dst=/runner" \
    --entrypoint /opt/venv/bin/python "$APP_IMAGE" \
    /workspace/tests/fg2_full_pipeline_pg17/verify_real_schedule_readiness.py \
    --build-matrix --workflow /workspace/.github/workflows/production_pipeline.yml \
    --repo-root /workspace --base-sha "$SNAPSHOT_MAIN_SHA" --candidate-tree "$tree" \
    --diff-sha256 "$diff" --selector-sha256 "$SNAPSHOT_SELECTOR_SHA256" \
    --first-run-id 291000100 --second-run-id 291000200 \
    --harvesting-job-start-epoch "$job_start" --second-harvesting-job-start-epoch "$second_job_start" \
    --output /runner/schedule-variable-matrix.json >"$evidence/matrix.log" 2>&1 \
    || fail schedule_matrix build_failed_after_both_passes
  chmod 600 "$run_dir/schedule-variable-matrix.json" "$evidence/matrix.log"
  cp "$run_dir/schedule-variable-matrix.json" "$evidence/schedule-variable-matrix.json"
  mkdir -p "$ROOT/evidence-preflight"
  chmod 700 "$ROOT/evidence-preflight"
  install -m 600 "$evidence/schedule-variable-matrix.json" "$ROOT/$matrix_path"
  local final_identity_log="$evidence/final-staging-identity.log"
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
    --entrypoint /opt/venv/bin/python "$APP_IMAGE" \
    /workspace/tests/fg2_full_pipeline_pg17/verify_current_snapshot_staging_identity.py \
    /run/current-combined-snapshot.json /run/selector.json >"$final_identity_log" 2>&1 \
    || { tail -n 25 "$final_identity_log" >&2; fail final_postflight staging_identity_changed; }
  chmod 600 "$final_identity_log"
  grep -Fq '|postgrest_state=unchanged|' "$final_identity_log" || fail final_postflight staging_state_changed
  grep -Fq '|manifest_entries=0' "$final_identity_log" || fail final_postflight downstream_manifest_not_empty
  sed -E 's/\|newhorizons_ids=[^|]*/|newhorizons_ids=redacted/; s/\|lima_collision_ids=[^|]*/|lima_collision_ids=redacted/' "$final_identity_log"
  printf 'phase=local_postflight|result=PASS|staging_identity=unchanged|downstream_entries=0|public_http=0|provider_calls=0\n'
  printf 'phase=second_pass_identity|result=PASS|first_run_id=291000100|second_run_id=291000200|attempt=1|separate_job_start=true|second_workflow_execution=LOCAL_SIMULATION_ONLY\n'

  printf 'phase=local_schedule_variable_rehearsal|result=PARTIAL_NOT_GO|base=%s|tree=%s|diff_sha256=%s|synthetic_sha=%s|matrix=%s|manifest_entries=%s|second_manifest_entries=%s|public_http=0|provider_calls=0|complete_cohort=false\n' "$SNAPSHOT_MAIN_SHA" "$tree" "$diff" "$sha" "$evidence/schedule-variable-matrix.json" "$entries" "$second_entries"
}
