set -Eeuo pipefail

snapshot=/replay/product-snapshot.json
cohort=/replay/cohort.json
snapshot_sha=4ca8e01f24fc804a50f7ae23116813d278a2f8b8ab3f7e8dc567f88012ed0169
cohort_sha=10bb63e3f306c81fba31059e04184c0012886d23eb28975ca870787a12e9e248
snapshot_actual="$(sha256sum "$FG2_291_REPLAY_EVIDENCE_DIR/product-snapshot.json")"
snapshot_actual="${snapshot_actual%% *}"
cohort_actual="$(sha256sum "$FG2_291_REPLAY_EVIDENCE_DIR/cohort.json")"
cohort_actual="${cohort_actual%% *}"
[[ "$snapshot_actual" == "$snapshot_sha" ]] || fail fg2_291_replay SNAPSHOT_SHA_MISMATCH
[[ "$cohort_actual" == "$cohort_sha" ]] || fail fg2_291_replay_COHORT_SHA_MISMATCH
[[ "$FG2_291_SNAPSHOT_SHA256" == "$snapshot_sha" ]] || fail fg2_291_replay REQUESTED_SNAPSHOT_SHA_MISMATCH
[[ "$FG2_291_EXPECT_FAILURE" == 0 || "$FG2_291_EXPECT_FAILURE" == 1 ]] || fail fg2_291_replay INVALID_EXPECT_FAILURE

seed_sql="$run_dir/fg2-291-snapshot-seed.sql"
seed_log="$out/fg2-291-snapshot-seed.log"
if ! docker run "${common_docker_args[@]}" \
    --env FG2_FIXTURE_CAPTURE_STARTUP_DIAGNOSTICS=1 \
    --entrypoint /opt/venv/bin/python "$APP_IMAGE" \
    /workspace/tests/fg2_full_pipeline_pg17/seed_fg2_291_snapshot.py \
    "$snapshot" "$cohort" >"$seed_sql" 2>"$seed_log"; then
  printf 'phase=fg2_291_snapshot_seed|result=FAIL|diagnostic_log=%s\n' "$seed_log"
  tail -n 20 "$seed_log"
  exit 2
fi
if ! docker exec -i "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 <"$seed_sql" >"$seed_log" 2>&1; then
  printf 'phase=fg2_291_snapshot_seed|result=FAIL|diagnostic_log=%s\n' "$seed_log"
  tail -n 20 "$seed_log"
  exit 2
fi
grep -F 'phase=fg2_291_snapshot_seed|result=PASS|' "$seed_log" | sed -E 's/^ +//'

response_file="$run_dir/fg2-291-responses-baseline.json"
if ! python3 "$FIXTURE/build_fg2_291_responses.py" \
    "$FG2_291_REPLAY_EVIDENCE_DIR/product-snapshot.json" "$response_file" baseline; then
  fail fg2_291_response_fixture BUILD_FAILED
fi

trace="$run_dir/fg2-291-failure-trace.log"
log="$out/fg2-291-scheduled-cohort.log"
rm -f -- "$trace" "$manifest"
run_status=0
if ! docker run "${common_docker_args[@]}" \
    --env GITHUB_RUN_ID=2910001 \
    --env FG2_FIXTURE_RESPONSE_FILE=/run/fg2-291-responses-baseline.json \
    --env FG2_FIXTURE_TRACE_FAILURE_FILE=/run/fg2-291-failure-trace.log \
    --env FG2_LOCAL_SCHEDULE_EXPORT_MANIFEST=/run/fg2-cohort-manifest.json \
    "$APP_IMAGE" /opt/venv/bin/python /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
    /workspace/scripts/core/master_orchestrator.py --limit 10 --max-urls 10 --skip-cleansing \
    --scheduled-cohort --cohort-manifest /run/fg2-cohort-manifest.json >"$log" 2>&1; then
  run_status=1
fi

source_starts="$(grep -c '### Processing Institution: canary_cohort=redacted' "$log" || true)"
if [[ "$FG2_291_EXPECT_FAILURE" == 1 ]]; then
  [[ "$run_status" == 1 ]] || fail fg2_291_initial_repro EXPECTED_FAILURE_NOT_REPRODUCED
  [[ -s "$trace" ]] || fail fg2_291_initial_repro SANITIZED_EXCEPTION_TRACE_MISSING
  [[ "$source_starts" == 2 ]] || fail fg2_291_initial_repro FAILURE_WAS_NOT_IN_SECOND_SOURCE
  grep -q '^staging_write|' "$trace" || fail fg2_291_initial_repro FAILURE_PHASE_MISMATCH
  sanitized_trace="$(sed -E 's/[0-9a-fA-F-]{36}/[id-redacted]/g; s/[0-9a-fA-F]{64}/[hash-redacted]/g' "$trace" | tail -n 1)"
  printf 'phase=fg2_291_initial_repro|result=REPRODUCED_FAILURE|source_position=2|phase=staging_write|trace=%s\n' "$sanitized_trace"
  FG2_291_REPLAY_RESULT=REPRODUCED_FAILURE
  return 0
fi

[[ "$run_status" == 0 ]] || {
  printf 'phase=fg2_291_scheduled_cohort|result=FAIL|diagnostic_log=%s\n' "$log"
  tail -n 50 "$log"
  fail fg2_291_scheduled_cohort MASTER_ORCHESTRATOR_FAILED
}
[[ "$source_starts" == 5 ]] || fail fg2_291_scheduled_cohort SELECTED_SOURCE_COUNT_MISMATCH
[[ -s "$manifest" ]] || fail fg2_291_scheduled_cohort MANIFEST_NOT_EXPORTED
if ! python3 "$FIXTURE/verify_fg2_291_manifest.py" \
    "$FG2_291_REPLAY_EVIDENCE_DIR/product-snapshot.json" \
    "$FG2_291_REPLAY_EVIDENCE_DIR/cohort.json" "$manifest"; then
  fail fg2_291_scheduled_cohort MANIFEST_RESULT_OR_BUDGET_MISMATCH
fi

run_worker fg2_291_cleansing cleansing_worker.py 2910001
run_worker fg2_291_enrichment enrichment_worker.py 2910001
run_worker fg2_291_sync sync_vector_worker.py 2910001

if ! docker run "${common_docker_args[@]}" \
    --env FG2_291_SNAPSHOT=/replay/product-snapshot.json \
    --env FG2_291_MANIFEST=/run/fg2-cohort-manifest.json \
    "$APP_IMAGE" /opt/venv/bin/python /workspace/tests/fg2_full_pipeline_pg17/verify_fg2_291_admin.py; then
  fail fg2_291_downstream ADMIN_OR_EDITORIAL_POSTFLIGHT_FAILED
fi

docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -At -F '|' -c \
  "SELECT i.slug, count(DISTINCT s.id) FILTER (WHERE s.status <> 'discarded'), count(DISTINCT s.id) FILTER (WHERE s.status = 'processed'), count(DISTINCT cp.id), count(DISTINCT ep.id) FILTER (WHERE ep.status = 'synced') FROM public.institutions i JOIN public.institution_site_profiles isp ON isp.institution_id=i.id LEFT JOIN public.staging_raw s ON s.institution_id=i.id LEFT JOIN public.cleansed_programs cp ON cp.staging_id=s.id LEFT JOIN public.enriched_programs ep ON ep.cleansed_id=cp.id GROUP BY i.slug ORDER BY i.slug"

FG2_291_REPLAY_RESULT=PASS
printf 'phase=fg2_291_scheduled_cohort|result=PASS|selected_sources=5|harvesting=PASS|cleansing=PASS|enrichment=synthetic_PASS|sync=PASS|admin=PASS|provider=synthetic|http=offline\n'
