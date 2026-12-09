set -Eeuo pipefail

offline_fail() {
  printf 'phase=fg2_current_snapshot_offline_rehearsal|result=FAIL|code=%s\n' "$1" >&2
  fail offline_full_rehearsal "$1"
}

offline_run_app() {
  local phase="$1" run_id="$2" snapshot="$3" selector="$4" response_file="$5"
  shift 5
  local -a extra_env=() command=()
  while (( $# )) && [[ "$1" != '--' ]]; do
    extra_env+=(--env "$1")
    shift
  done
  [[ "${1:-}" == '--' ]] || offline_fail APP_COMMAND_SEPARATOR_MISSING
  shift
  command=("$@")
  (( ${#command[@]} > 0 )) || offline_fail APP_COMMAND_MISSING

  local event_file="/run/${phase}-events.jsonl"
  : >"$run_dir/${phase}-events.jsonl"
  chmod 600 "$run_dir/${phase}-events.jsonl"
  local synthetic_sha replay_mode="${FG2_STORED_RESPONSE_REPLAY:-0}"
  local -a identity_env=() replay_mounts=()
  case "$replay_mode" in
    0)
      if [[ -n "${FG2_REPLAY_OPENAI_MAP:-}${FG2_REPLAY_OPENAI_MAP_SOURCE:-}${FG2_REPLAY_OPENAI_MAP_SHA256:-}${FG2_REPLAY_OPENAI_RESPONSES_DIR:-}${FG2_REPLAY_OPENAI_RESPONSES_SOURCE:-}${FG2_REPLAY_EXPECTED_BASE_SHA:-}${FG2_REPLAY_EXPECTED_TREE:-}${FG2_REPLAY_EXPECTED_DIFF_SHA256:-}${FG2_REPLAY_TREE:-}${FG2_REPLAY_DIFF:-}" ]]; then
        offline_fail REPLAY_CONFIGURATION_REQUIRES_OPT_IN
      fi
      # Ordinary offline rehearsals bind their manifests to the fixed local
      # snapshot. They do not need replay paths or a fabricated candidate SHA.
      synthetic_sha="$SNAPSHOT_MAIN_SHA"
      ;;
    1)
      local replay_map="${FG2_REPLAY_OPENAI_MAP_SOURCE:-}"
      local replay_map_sha="${FG2_REPLAY_OPENAI_MAP_SHA256:-}"
      local replay_responses="${FG2_REPLAY_OPENAI_RESPONSES_SOURCE:-}"
      local replay_tree="${FG2_REPLAY_TREE:-}"
      local replay_diff="${FG2_REPLAY_DIFF:-}"
      [[ -n "$replay_map" && -n "$replay_map_sha" && -n "$replay_responses" && -n "$replay_tree" && -n "$replay_diff" ]] \
        || offline_fail REPLAY_CONFIGURATION_INCOMPLETE
      python3 "$ROOT/tests/fg2_full_pipeline_pg17/fg2_stored_response_replay.py" validate \
        "$replay_map" "$replay_map_sha" "$replay_responses" \
        "$SNAPSHOT_MAIN_SHA" "$replay_tree" "$replay_diff" \
        >"$run_dir/${phase}-replay-preflight.log" 2>"$run_dir/${phase}-replay-preflight.stderr" \
        || offline_fail REPLAY_ARTIFACT_VALIDATION_FAILED
      chmod 600 "$run_dir/${phase}-replay-preflight.log" "$run_dir/${phase}-replay-preflight.stderr"
      synthetic_sha="$(python3 -c 'import hashlib,sys; print(hashlib.sha256(("local-simulated-schedule\0"+"\0".join(sys.argv[1:])).encode()).hexdigest()[:40])' "$SNAPSHOT_MAIN_SHA" "$replay_tree" "$replay_diff")"
      identity_env=(
        --env FG2_STORED_RESPONSE_REPLAY=1
        --env FG2_REPLAY_OPENAI_MAP=/replay/map.json
        --env "FG2_REPLAY_OPENAI_MAP_SHA256=$replay_map_sha"
        --env FG2_REPLAY_OPENAI_RESPONSES_DIR=/replay/responses
        --env "FG2_REPLAY_EXPECTED_BASE_SHA=$SNAPSHOT_MAIN_SHA"
        --env "FG2_REPLAY_EXPECTED_TREE=$replay_tree"
        --env "FG2_REPLAY_EXPECTED_DIFF_SHA256=$replay_diff"
        --env FG2_REAL_DB_TARGET=snapshot_seeded_pg17_postgrest
        --env "FG2_REAL_EGRESS_BASE_SHA=$SNAPSHOT_MAIN_SHA"
        --env "FG2_REAL_CANDIDATE_TREE=$replay_tree"
        --env "FG2_REAL_DIFF_SHA256=$replay_diff"
      )
      replay_mounts=(
        --mount "type=bind,src=$replay_map,dst=/replay/map.json,readonly"
        --mount "type=bind,src=$replay_responses,dst=/replay/responses,readonly"
      )
      ;;
    *) offline_fail REPLAY_MODE_INVALID ;;
  esac
  local -a args=(
    --pull=never --rm --network "$net" --cpus 2 --memory 3g --read-only --user 1000:1000
    --tmpfs /tmp:rw,noexec,nosuid,size=96m --workdir /workspace
    --env PYTHONDONTWRITEBYTECODE=1 --env PYTHONUNBUFFERED=1 --env PYTHON_DOTENV_DISABLED=1
    --env PYTHONIOENCODING=utf-8 --env PYTHONPATH=/workspace/tests/fg2_full_pipeline_pg17:/workspace/scripts:/workspace
    --env HTTP_PROXY= --env HTTPS_PROXY= --env ALL_PROXY=
    --env http_proxy= --env https_proxy= --env all_proxy= --env NO_PROXY=*
    --env GITHUB_EVENT_NAME=schedule --env GITHUB_REF=refs/heads/main --env GITHUB_REF_NAME=main
    --env GITHUB_RUN_ATTEMPT=1 --env "GITHUB_RUN_ID=$run_id" --env "GITHUB_SHA=$synthetic_sha"
    --env RUNNER_TEMP=/tmp/fg2-schedule-runner-temp
    --env AUTOMATION_ENABLED=true --env PRODUCTION_WRITERS_PAUSED=false
    --env FG2_SCHEDULED_COHORT=true --env FG2_COHORT_SCOPED=true
    --env FG2_CONTROLLED_FIRST_RUN=false --env FG2_RECOVERY_ENRICHMENT=false
    --env FG2_APPROVED_LOT_SELECTION=rotation_prefix
    --env SUPABASE_URL=http://postgrest:3000 --env NEXT_PUBLIC_SUPABASE_URL=http://postgrest:3000
    --env "FG2_FIXTURE_JWT_SECRET=$jwt_secret"
    --env "FG2_FIXTURE_PUBLISHABLE_API_KEY=$fixture_publishable_key"
    --env "FG2_FIXTURE_SECRET_API_KEY=$fixture_secret_key"
    --env FG2_FIXTURE_RESPONSE_FILE=/input/responses.json
    --env "FG2_FIXTURE_EVENT_LOG=$event_file"
    --mount "type=bind,src=$ROOT/scripts,dst=/workspace/scripts,readonly"
    --mount "type=bind,src=$ROOT/tests/fg2_full_pipeline_pg17,dst=/workspace/tests/fg2_full_pipeline_pg17,readonly"
    --mount "type=bind,src=$snapshot,dst=/input/snapshot.json,readonly"
    --mount "type=bind,src=$selector,dst=/input/selector.json,readonly"
    --mount "type=bind,src=$response_file,dst=/input/responses.json,readonly"
    --mount "type=bind,src=$run_dir,dst=/run"
    "${identity_env[@]}"
    "${replay_mounts[@]}"
    "${extra_env[@]}"
    --entrypoint /opt/venv/bin/python "$APP_IMAGE" "${command[@]}"
  )
  local log="$run_dir/${phase}.log"
  if docker run "${args[@]}" >"$log" 2>&1; then
    chmod 600 "$log"
    printf 'phase=fg2_offline_command|result=PASS|name=%s|log=%s\n' "$phase" "$log"
  else
    local status=$?
    chmod 600 "$log"
    tail -n 60 "$log" >&2 || true
    printf 'phase=fg2_offline_command|result=FAIL|name=%s|exit=%s|log=%s\n' "$phase" "$status" "$log" >&2
    offline_fail "${phase}_exit_${status}"
  fi
}

offline_run_workflow_guards() {
  local label="$1"
  local output="$run_dir/${label}-control-output" summary="$run_dir/${label}-control-summary"
  : >"$output"; : >"$summary"; chmod 600 "$output" "$summary"
  if ! env GITHUB_EVENT_NAME=schedule GITHUB_REF=refs/heads/main GITHUB_REF_NAME=main \
      FG2_BOUNDED_FIRST_RUN=false FG2_RESUME_ENRICHMENT=false FG2_APPROVED_LOT_SELECTION=rotation_prefix \
      GITHUB_OUTPUT="$output" GITHUB_STEP_SUMMARY="$summary" \
      bash -c 'set -euo pipefail; [[ "${GITHUB_REF:-}" == refs/heads/main ]]; [[ "${FG2_BOUNDED_FIRST_RUN:-}" != true || "${FG2_RESUME_ENRICHMENT:-}" != true ]]; [[ "${FG2_APPROVED_LOT_SELECTION:-}" != reviewed_exact || ( "${FG2_BOUNDED_FIRST_RUN:-}" == true && "${FG2_RESUME_ENRICHMENT:-}" != true ) ]]; echo "FG2 production ref guard passed."' \
      >"$run_dir/${label}-main-ref-guard.log" 2>&1; then
    offline_fail "${label}_main_ref_guard_rejected"
  fi
  if ! env GITHUB_EVENT_NAME=schedule GITHUB_REF=refs/heads/main GITHUB_REF_NAME=main \
      AUTOMATION_ENABLED=true PRODUCTION_WRITERS_PAUSED=false \
      GITHUB_OUTPUT="$output" GITHUB_STEP_SUMMARY="$summary" \
      bash "$ROOT/.github/scripts/production_control_preflight.sh" FG2-HARVEST --enforce \
      >>"$run_dir/${label}-control.log" 2>&1; then
    cat "$run_dir/${label}-control.log" >&2
    offline_fail "${label}_harvest_control_preflight_rejected"
  fi
  for writer in FG2-ENRICHMENT FG2-CLEANSING FG2-SYNC; do
    if ! env GITHUB_EVENT_NAME=schedule GITHUB_REF=refs/heads/main GITHUB_REF_NAME=main \
        AUTOMATION_ENABLED=true PRODUCTION_WRITERS_PAUSED=false \
        GITHUB_OUTPUT="$output" GITHUB_STEP_SUMMARY="$summary" \
        bash "$ROOT/.github/scripts/production_control_preflight.sh" "$writer" --enforce \
        >>"$run_dir/${label}-control.log" 2>&1; then
      cat "$run_dir/${label}-control.log" >&2
      offline_fail "${label}_${writer}_control_preflight_rejected"
    fi
  done
  chmod 600 "$run_dir/${label}-main-ref-guard.log" "$run_dir/${label}-control.log"
  grep -q '^allow_writer=true$' "$output" || offline_fail "${label}_control_output_missing_allow_writer"
  printf 'phase=fg2_offline_workflow_guards|result=PASS|pass=%s|event=schedule|ref=main|automation=true|writers_paused=false|all_stations=true|remote_settings_changed=false\n' "$label"
}

offline_manifest_count() {
  python3 - "$1" <<'PY'
import json, sys
from pathlib import Path
value = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
for key in ("entries", "discovery_rows", "institutions"):
    if not isinstance(value.get(key), list):
        raise SystemExit("manifest_shape_invalid:" + key)
if not value["institutions"]:
    raise SystemExit("manifest_selected_sources_empty")
print(len(value["entries"]))
PY
}

offline_summarize_manifest() {
  local pass="$1" selector="$2" manifest="$3"
  python3 - "$pass" "$selector" "$manifest" <<'PY'
import json, os, sys
from pathlib import Path
label, selector_path, manifest_path = sys.argv[1:]
selector = json.loads(Path(selector_path).read_text(encoding="utf-8"))
manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
selected = selector.get("selected")
results = manifest.get("institutions")
entries = manifest.get("entries")
discoveries = manifest.get("discovery_rows")
if not all(isinstance(value, list) for value in (selected, results, entries, discoveries)):
    raise SystemExit("manifest_summary_shape_invalid")
selected_ids = {str(row.get("institution_id") or "").lower() for row in selected}
result_by_id = {str(row.get("institution_id") or row.get("id") or "").lower(): row for row in results}
if selected_ids != set(result_by_id) or len(results) != len(selected_ids):
    raise SystemExit("manifest_selected_source_set_mismatch")
successful_noop_reasons = {
    "successful_fetch_no_new_course_rows",
    "successful_refresh_content_unchanged",
}
complete_cohort = all(
    row.get("result") == "complete"
    or (
        row.get("result") == "no_op"
        and row.get("result_reason") in successful_noop_reasons
        and int(row.get("http_requests") or 0) > 0
        and int(row.get("unique_urls") or 0) > 0
    )
    for row in results
)
slug_by_id = {str(row.get("institution_id") or "").lower(): str(row.get("slug") or "unknown") for row in selected}
entry_counts = {}
for row in entries:
    entry_counts[str(row.get("institution_id") or "").lower()] = entry_counts.get(str(row.get("institution_id") or "").lower(), 0) + 1
discovery_counts = {}
for row in discoveries:
    discovery_counts[str(row.get("institution_id") or "").lower()] = discovery_counts.get(str(row.get("institution_id") or "").lower(), 0) + 1
provider_boundary = "stored_response_replay" if os.environ.get("FG2_STORED_RESPONSE_REPLAY") == "1" else "synthetic_loopback"
print(f"phase=fg2_offline_manifest|result=PASS|pass={label}|sources={len(selected)}|discoveries={len(discoveries)}|entries={len(entries)}|complete_cohort={str(complete_cohort).lower()}|provider_boundary={provider_boundary}")
for institution_id in sorted(selected_ids, key=lambda item: slug_by_id[item]):
    row = result_by_id[institution_id]
    print(
        "phase=fg2_offline_source|result=OBSERVED|pass=" + label
        + "|slug=" + slug_by_id[institution_id]
        + "|outcome=" + str(row.get("result"))
        + "|http_starts=" + str(row.get("http_requests", 0))
        + "|unique_urls=" + str(row.get("unique_urls", 0))
        + "|discoveries=" + str(discovery_counts.get(institution_id, 0))
        + "|entries=" + str(entry_counts.get(institution_id, 0))
        + "|reason_code=" + str(row.get("result_reason") or "none")
        + "|stop=" + str((row.get("stop") or {}).get("reason_code", "none"))
    )
PY
}

offline_run_harvest() {
  local pass="$1" run_id="$2" snapshot="$3" selector="$4" response="$5"
  local baseline="$run_dir/${pass}-staging-baseline.json"
  local manifest="$run_dir/${pass}-manifest.json"
  local safe_trace="$run_dir/${pass}-harvest-failures.trace"
  offline_run_app "${pass}-staging-capture" "$run_id" "$snapshot" "$selector" "$response" -- \
    /workspace/tests/fg2_full_pipeline_pg17/verify_current_snapshot_staging_postflight.py \
    capture "/run/$(basename "$baseline")"
  [[ -s "$baseline" && "$(stat -c '%a' "$baseline")" == 600 ]] || offline_fail "${pass}_staging_baseline_private_missing"
  rm -f "$run_dir/fg2-cohort-manifest.json"
  offline_run_app "${pass}-harvesting" "$run_id" "$snapshot" "$selector" "$response" \
    "JOB_START_TIME=$(date +%s)" FG2_LOCAL_SCHEDULE_EXPORT_MANIFEST=/run/fg2-cohort-manifest.json \
    "FG2_FIXTURE_TRACE_FAILURE_FILE=/run/$(basename "$safe_trace")" -- \
    /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
    /workspace/scripts/core/master_orchestrator.py \
    --limit 10 --max-urls 10 --skip-cleansing --scheduled-cohort \
    --cohort-manifest /run/fg2-cohort-manifest.json
  [[ -s "$run_dir/fg2-cohort-manifest.json" ]] || offline_fail "${pass}_cohort_manifest_not_exported"
  [[ ! -e "$safe_trace" ]] || chmod 600 "$safe_trace"
  mv "$run_dir/fg2-cohort-manifest.json" "$manifest"
  chmod 600 "$manifest"
  local entry_count manifest_sha manifest_b64
  entry_count="$(offline_manifest_count "$manifest")" || offline_fail "${pass}_manifest_invalid"
  manifest_sha="$(sha256sum "$manifest" | cut -d' ' -f1)"
  offline_summarize_manifest "$pass" "$selector" "$manifest"
  offline_run_app "${pass}-harvest-postflight" "$run_id" "$snapshot" "$selector" "$response" -- \
    /workspace/tests/fg2_full_pipeline_pg17/verify_current_snapshot_staging_postflight.py \
    verify-harvest "/run/$(basename "$baseline")" /run/protected-staging-baseline.json "/run/$(basename "$manifest")"
  if (( entry_count == 0 )); then
    printf 'phase=fg2_offline_station_scope|pass=%s|entries=0|blocked_state_preserved=true|acceptance=deferred_to_strict_admin_postflight\n' "$pass"
  fi
  manifest_b64="$(base64 -w0 "$manifest")"
  printf '%s|sha256=%s|entries=%s\n' "$manifest" "$manifest_sha" "$entry_count" >"$run_dir/${pass}-manifest-binding.txt"
  chmod 600 "$run_dir/${pass}-manifest-binding.txt"
  local admin_provider_boundary=synthetic_loopback
  if [[ "${FG2_STORED_RESPONSE_REPLAY:-0}" == '1' ]]; then
    admin_provider_boundary=stored_response_replay
  fi
  offline_run_app "${pass}-cleansing" "$run_id" "$snapshot" "$selector" "$response" \
    "FG2_COHORT_MANIFEST_B64=$manifest_b64" "FG2_COHORT_MANIFEST_SHA256=$manifest_sha" \
    -- /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
    /workspace/scripts/core/cleansing_worker.py \
    --cohort-manifest /tmp/fg2-schedule-runner-temp/fg2-cohort-manifest.json \
    --cohort-manifest-sha256 "$manifest_sha"
  offline_run_app "${pass}-enrichment" "$run_id" "$snapshot" "$selector" "$response" \
    FG2_FIXTURE_PROVIDER_HTTP=1 FG2_FIXTURE_PROVIDER_MODE=success FG2_REQUIRE_REAL_PROVIDER=true \
    OPENAI_API_KEY=offline-synthetic-placeholder CF_API_TOKEN=fixture-cf \
    CF_ACCOUNT_ID=00000000000000000000000000000000 \
    "FG2_COHORT_MANIFEST_B64=$manifest_b64" "FG2_COHORT_MANIFEST_SHA256=$manifest_sha" \
    -- /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
    /workspace/scripts/core/enrichment_worker.py \
    --cohort-manifest /tmp/fg2-schedule-runner-temp/fg2-cohort-manifest.json \
    --cohort-manifest-sha256 "$manifest_sha"
  offline_run_app "${pass}-sync" "$run_id" "$snapshot" "$selector" "$response" \
    FG2_FIXTURE_PROVIDER_HTTP=1 FG2_FIXTURE_PROVIDER_MODE=success FG2_REQUIRE_REAL_PROVIDER=true \
    OPENAI_API_KEY=offline-synthetic-placeholder CF_API_TOKEN=fixture-cf \
    CF_ACCOUNT_ID=00000000000000000000000000000000 \
    "FG2_COHORT_MANIFEST_B64=$manifest_b64" "FG2_COHORT_MANIFEST_SHA256=$manifest_sha" \
    -- /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
    /workspace/scripts/core/sync_vector_worker.py \
    --cohort-manifest /tmp/fg2-schedule-runner-temp/fg2-cohort-manifest.json \
    --cohort-manifest-sha256 "$manifest_sha"
  offline_run_app "${pass}-admin-postflight" "$run_id" "$snapshot" "$selector" "$response" \
    "FG2_291_SNAPSHOT=/input/snapshot.json" "FG2_291_SELECTOR=/input/selector.json" \
    "FG2_291_MANIFEST=/run/$(basename "$manifest")" "FG2_291_PROVIDER_BOUNDARY=$admin_provider_boundary" \
    "FG2_OFFLINE_REQUIRE_COMPLETE_COVERAGE=${FG2_OFFLINE_REQUIRE_COMPLETE_COVERAGE:-0}" FG2_REQUIRE_REAL_SOURCE_COVERAGE=0 FG2_ALLOW_JUSTIFIED_NOOP=1 FG2_ALLOW_VERIFIED_REPLAY_BLOCKERS=1 -- \
    /workspace/tests/fg2_full_pipeline_pg17/verify_fg2_291_admin.py
  offline_run_app "${pass}-protected-postflight" "$run_id" "$snapshot" "$selector" "$response" -- \
    /workspace/tests/fg2_full_pipeline_pg17/verify_current_snapshot_staging_postflight.py \
    verify-protected /run/protected-staging-baseline.json
}

run_current_snapshot_offline_rehearsal() {
  [[ "${FG2_REAL_SERVICE_REHEARSAL:-0}" != '1' ]] || offline_fail OFFLINE_AND_REAL_EGRESS_MODES_CANNOT_COMBINE
  [[ "${FG2_FIXTURE_PROVIDER_HTTP:-0}" != '1' ]] || offline_fail HOST_PROVIDER_FIXTURE_ENV_MUST_NOT_ESCAPE
  [[ "$(docker network inspect --format '{{.Internal}}' "$net")" == true ]] || offline_fail DOCKER_NETWORK_IS_NOT_INTERNAL

  local persistent="$EVIDENCE_DIR/offline-full-current-snapshot-$(date -u +%Y%m%dT%H%M%SZ)-${suffix}"
  mkdir -m 700 -p "$persistent"
  local pass1_snapshot="$run_dir/pass1-snapshot.json"
  local pass1_selector="$run_dir/pass1-selector.json"
  local pass1_responses="$run_dir/pass1-responses.json"
  local pass2_snapshot="$run_dir/pass2-snapshot.json"
  local pass2_selector="$run_dir/pass2-selector.json"
  local pass2_responses="$run_dir/pass2-responses.json"

  offline_run_workflow_guards first
  offline_run_app first-current-state-capture 291123001 "$SNAPSHOT" "$EVIDENCE_DIR/selector.json" \
    "$ROOT/tests/fg2_full_pipeline_pg17/responses_initial.json" -- \
    /workspace/tests/fg2_full_pipeline_pg17/capture_current_rotation_state.py \
    /input/snapshot.json /run/pass1-selector.json /run/pass1-snapshot.json
  [[ -s "$pass1_snapshot" && -s "$pass1_selector" ]] || offline_fail FIRST_PASS_SELECTOR_SNAPSHOT_MISSING
  local pass1_sha
  pass1_sha="$(sha256sum "$pass1_snapshot" | cut -d' ' -f1)"
  python3 "$ROOT/tests/fg2_full_pipeline_pg17/build_current_snapshot_responses.py" \
    "$pass1_snapshot" "$pass1_selector" "$pass1_sha" pass-one "$pass1_responses"
  chmod 600 "$pass1_snapshot" "$pass1_selector" "$pass1_responses"
  offline_run_harvest first 291123001 "$pass1_snapshot" "$pass1_selector" "$pass1_responses"

  # A separate, exact natural rotation read is taken from the post-pass PG17
  # state. No institution, profile, status, alias, or timestamp is forced.
  offline_run_workflow_guards second
  offline_run_app second-current-state-capture 291123002 "$SNAPSHOT" "$EVIDENCE_DIR/selector.json" "$pass1_responses" -- \
    /workspace/tests/fg2_full_pipeline_pg17/capture_current_rotation_state.py \
    /input/snapshot.json /run/pass2-selector.json /run/pass2-snapshot.json
  [[ -s "$pass2_snapshot" && -s "$pass2_selector" ]] || offline_fail SECOND_PASS_SELECTOR_SNAPSHOT_MISSING
  local pass2_sha
  pass2_sha="$(sha256sum "$pass2_snapshot" | cut -d' ' -f1)"
  FG2_CAPTURED_WEB_ORIGINAL_SELECTOR="$pass1_selector" python3 "$ROOT/tests/fg2_full_pipeline_pg17/build_current_snapshot_responses.py" \
    "$pass2_snapshot" "$pass2_selector" "$pass2_sha" pass-two "$pass2_responses"
  chmod 600 "$pass2_snapshot" "$pass2_selector" "$pass2_responses"
  offline_run_harvest second 291123002 "$pass2_snapshot" "$pass2_selector" "$pass2_responses"

  local route_summary="$run_dir/route-and-provider-summary.log"
  python3 - "$pass1_responses" "$pass2_responses" "$run_dir" <<'PY' >"$route_summary"
import json, os, sys
from collections import Counter
from pathlib import Path
run_dir = Path(sys.argv[3])
for label, response_path in (("first", sys.argv[1]), ("second", sys.argv[2])):
    responses = json.loads(Path(response_path).read_text(encoding="utf-8"))
    event_paths = sorted(run_dir.glob(f"{label}-*-events.jsonl"))
    events = [
        json.loads(line)
        for event_path in event_paths
        for line in event_path.read_text(encoding="utf-8").splitlines()
        if line
    ]
    if not event_paths:
        raise SystemExit("phase=fg2_offline_transport_audit|result=FAIL|code=pass_events_missing")
    statuses = Counter(row.get("status") for row in responses.values() if isinstance(row, dict))
    provider = Counter(row.get("provider") for row in events if row.get("boundary") == "provider_loopback")
    web = [row for row in events if row.get("boundary") in {"harvester_budget", "site_diagnostics"}]
    if any(row.get("status") in {598, 599} or row.get("pinned") is False for row in web):
        raise SystemExit("phase=fg2_offline_transport_audit|result=FAIL|code=unmapped_or_unpinned_web_request")
    print("phase=fg2_offline_transport_audit|result=PASS|pass=" + label
          + "|synthetic_route_keys_200=" + str(statuses.get(200, 0))
          + "|synthetic_route_keys_301=" + str(statuses.get(301, 0))
          + "|web_starts=" + str(len(web))
          + "|openai_loopback_calls=" + str(provider.get("OpenAI", 0))
          + "|cloudflare_loopback_calls=" + str(provider.get("Cloudflare", 0))
          + "|provider_boundary=" + ("stored_response_replay" if os.environ.get("FG2_STORED_RESPONSE_REPLAY") == "1" else "synthetic_loopback")
          + "|external_http=0|pro_writes=0")
PY
  chmod 600 "$route_summary"
  cat "$route_summary"

  if [[ "${FG2_STORED_RESPONSE_REPLAY:-0}" == '1' ]]; then
    python3 "$ROOT/tests/fg2_full_pipeline_pg17/fg2_stored_response_replay.py" audit \
      "$FG2_REPLAY_OPENAI_MAP_SOURCE" "$FG2_REPLAY_OPENAI_MAP_SHA256" \
      "$FG2_REPLAY_OPENAI_RESPONSES_SOURCE" "$SNAPSHOT_MAIN_SHA" \
      "$FG2_REPLAY_TREE" "$FG2_REPLAY_DIFF" "$run_dir" \
      >"$run_dir/stored-response-audit.log" 2>"$run_dir/stored-response-audit.stderr" \
      || offline_fail STORED_RESPONSE_REPLAY_AUDIT_FAILED
    chmod 600 "$run_dir/stored-response-audit.log" "$run_dir/stored-response-audit.stderr"
    cat "$run_dir/stored-response-audit.log"
  fi

  cp -a "$run_dir/." "$persistent/"
  chmod 700 "$persistent"
  find "$persistent" -type f -exec chmod 600 {} +
  local persisted_count
  persisted_count="$(find "$persistent" -type f | wc -l | tr -d ' ')"
  local complete_cohort
  if ! complete_cohort="$(python3 \
    "$ROOT/tests/fg2_full_pipeline_pg17/summarize_offline_cohort_completion.py" \
    "$run_dir/pass1-selector.json" "$run_dir/first-manifest.json" \
    "$run_dir/pass2-selector.json" "$run_dir/second-manifest.json")"; then
    fail offline_completion_summary completion_evidence_invalid
  fi
  [[ "$complete_cohort" == 'true' || "$complete_cohort" == 'false' ]] \
    || fail offline_completion_summary completion_result_invalid
  printf 'phase=fg2_current_snapshot_offline_rehearsal|result=PASS_LOCAL_SYNTHETIC_ONLY|passes=2|capture_files=%s|evidence_dir=%s|network=internal_only|external_http=0|real_pro_writes=0|real_provider_calls=0|complete_cohort=%s\n' \
    "$persisted_count" "$persistent" "$complete_cohort"
}
