# A new source must be onboarded through profile/catalog configuration and then
# selected by the ordinary scheduled rotation. This fixture has no decision,
# approved-lot manifest, slug selector, or prior operational history.
docker exec -i "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 <<'SQL' >/dev/null
TRUNCATE TABLE public.institution_site_profiles, public.institutions CASCADE;
INSERT INTO public.institutions (id, name, slug, website_url)
VALUES (
  '26000000-0000-0000-0000-000000000001',
  'Fresh Config Fixture Institute',
  'fresh-config-only',
  'https://synthetic-alias.example'
);
INSERT INTO public.institution_site_profiles (
  institution_id, pipeline_ready, pipeline_enabled, discovery_enabled,
  production_enabled, website_url, site_type, discovery_mode, seed_urls,
  allowed_url_patterns, exclusion_patterns, allowed_resource_origins,
  catalog_url_patterns, catalog_max_pages, catalog_scroll_iterations,
  catalog_link_selector, field_defaults, section_keywords, profile_status,
  diagnostic_status, auto_generated, requires_stealth,
  requires_cloudflare_bypass, detail_wait_ms, max_courses_per_run
)
VALUES (
  '26000000-0000-0000-0000-000000000001', true, true, true,
  false, 'https://synthetic-alias.example', 'traditional_ssr', 'sitemap_bfs',
  '["https://synthetic-alias.example/sitemap.xml"]'::jsonb,
  '["re:^/programas/"]'::jsonb, '[]'::jsonb, '[]'::jsonb,
  '[]'::jsonb, 1, 0, NULL,
  '{"price_status":"publicado"}'::jsonb,
  '{"Requisitos":"requirements","Objetivos":"objectives"}'::jsonb,
  'active', 'verified', false, false, false, 0, 10
);
SQL
source_counts="$(docker exec "$pg" psql -X -U postgres -d "$DATABASE" -At -v ON_ERROR_STOP=1 \
  -c "SELECT (SELECT count(*) FROM public.institutions)::text || '|' || (SELECT count(*) FROM public.institution_site_profiles)::text")"
[[ "$source_counts" == '1|1' ]] || fail config_only_schedule unexpected_fixture_catalog_size

config_check_log="$out/config_only_empty_alias_decisions.log"
docker run --pull=never --rm --network none --read-only --user 1000:1000 \
  --mount "type=bind,src=$alias_config_dir,dst=/workspace/config,readonly" \
  --entrypoint /opt/venv/bin/python "$APP_IMAGE" -c \
  'import json,pathlib; p=json.loads(pathlib.Path("/workspace/config/fg2_scheduled_alias_decisions.json").read_text()); assert p=={"schema_version":4,"decisions":[]}; print("phase=config_only_schedule_setup|result=PASS|config_only=true|decisions=0|prior_history=0")' \
  >"$config_check_log" 2>&1 || { cat "$config_check_log"; fail config_only_schedule EMPTY_CONFIG_ASSERTION; }
cat "$config_check_log"

run_natural_config_schedule() {
  local phase="$1" run_id="$2"
  local log="$out/${phase}.log"
  rm -f -- "$manifest"
  if ! docker run "${common_docker_args[@]}" \
      --env GITHUB_RUN_ID="$run_id" \
      --env FG2_FIXTURE_RESPONSE_FILE=/workspace/tests/fg2_full_pipeline_pg17/responses_config_only_natural_schedule.json \
      --env FG2_PROFILE_DIAGNOSTICS_ENABLED=false \
      --env FG2_LOCAL_SCHEDULE_EXPORT_MANIFEST=/run/fg2-cohort-manifest.json \
      "$APP_IMAGE" /opt/venv/bin/python /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
      /workspace/scripts/core/master_orchestrator.py --limit 10 --max-urls 10 --skip-cleansing \
      --scheduled-cohort --cohort-manifest /run/fg2-cohort-manifest.json >"$log" 2>&1; then
    printf 'phase=%s|result=FAIL|diagnostic_log=%s\n' "$phase" "$log"
    tail -n 100 "$log"
    exit 2
  fi
  grep -F 'FG2_SELECTION mode=rotation_prefix outcome=accepted approved_institutions=0 approved_urls=0 selected_institutions=1' "$log" \
    >/dev/null || {
      grep -E 'FG2_SELECTION|rotation_prefix' "$log" | tail -n 20 >&2 || true
      fail "$phase" NATURAL_ROTATION_SELECTION_NOT_REPORTED
    }
  printf 'phase=%s|result=PASS|selector=scheduled_rotation_prefix|slug_filter=false|reviewed_exact=false\n' "$phase"
}

verify_natural_manifest() {
  local state="$1" run_id="$2"
  local log="$out/config_only_manifest_${state}.log"
  docker run --pull=never --rm --network none --read-only --user 1000:1000 \
    --mount "type=bind,src=$manifest,dst=/run/fg2-cohort-manifest.json,readonly" \
    --mount "type=bind,src=$FIXTURE/verify_config_only_natural_schedule_manifest.py,dst=/workspace/verify.py,readonly" \
    "$APP_IMAGE" /opt/venv/bin/python /workspace/verify.py \
    /run/fg2-cohort-manifest.json "$run_id" "$state" \
    "$(sha256sum "$alias_config_dir/fg2_scheduled_alias_decisions.json" | cut -d' ' -f1)" \
    >"$log" 2>&1 || { cat "$log"; fail config_only_manifest "${state}_binding_invalid"; }
  cat "$log"
}

run_natural_config_schedule config_only_schedule_window_1 9000201
cp -- "$manifest" "$run_dir/config_only_manifest_window_1.json"
verify_natural_manifest initial 9000201
run_worker config_only_schedule_window_1_cleansing cleansing_worker.py 9000201
assert_counts 1 1 0 0
run_worker config_only_schedule_window_1_enrichment enrichment_worker.py 9000201
assert_counts 1 1 1 0
run_worker config_only_schedule_window_1_sync sync_vector_worker.py 9000201 success false rotation_prefix https://synthetic-alias.example
assert_counts 1 1 1 1
docker run "${common_docker_args[@]}" --env GITHUB_RUN_ID=9000201 "$APP_IMAGE" \
  /opt/venv/bin/python /workspace/tests/fg2_full_pipeline_pg17/verify_config_only_natural_schedule_admin.py initial \
  >"$out/config_only_admin_window_1.log" 2>&1 \
  || { cat "$out/config_only_admin_window_1.log"; fail config_only_admin_window_1 ADMIN_QUEUE_ASSERTION; }
cat "$out/config_only_admin_window_1.log"

snapshot_config_only_state() {
  docker exec "$pg" psql -X -U postgres -d "$DATABASE" -At -v ON_ERROR_STOP=1 -c \
    "SELECT jsonb_build_object('staging',(SELECT jsonb_agg(jsonb_build_object('id',id,'institution_id',institution_id,'url',url,'status',status,'content_hash',content_hash) ORDER BY id) FROM public.staging_raw),'cleansed',(SELECT jsonb_agg(jsonb_build_object('id',id,'staging_id',staging_id,'institution_id',institution_id,'url',url,'status',status) ORDER BY id) FROM public.cleansed_programs),'enriched',(SELECT jsonb_agg(jsonb_build_object('id',id,'cleansed_id',cleansed_id,'institution_id',institution_id,'url',url,'status',status,'provider_used',provider_used) ORDER BY id) FROM public.enriched_programs),'courses',(SELECT jsonb_agg(jsonb_build_object('id',id,'institution_id',institution_id,'url',url,'is_active',is_active,'is_verified',is_verified) ORDER BY id) FROM public.courses),'editorial',(SELECT jsonb_agg(jsonb_build_object('course_id',course_id,'editorial_status',editorial_status,'manual_overrides',manual_overrides) ORDER BY course_id) FROM public.course_editorial_state),'public',(SELECT count(*) FROM public.courses_public_effective));"
}
snapshot_config_only_state >"$run_dir/config_only_state_after_window_1.json"

run_natural_config_schedule config_only_schedule_window_2 9000202
cp -- "$manifest" "$run_dir/config_only_manifest_window_2.json"
verify_natural_manifest repeat 9000202
docker run "${common_docker_args[@]}" --env GITHUB_RUN_ID=9000202 "$APP_IMAGE" \
  /opt/venv/bin/python /workspace/tests/fg2_full_pipeline_pg17/verify_config_only_natural_schedule_admin.py repeat \
  >"$out/config_only_admin_window_2.log" 2>&1 \
  || { cat "$out/config_only_admin_window_2.log"; fail config_only_admin_window_2 ADMIN_QUEUE_ASSERTION; }
cat "$out/config_only_admin_window_2.log"
snapshot_config_only_state >"$run_dir/config_only_state_after_window_2.json"
cmp -s "$run_dir/config_only_state_after_window_1.json" "$run_dir/config_only_state_after_window_2.json" \
  || fail config_only_schedule state_or_identity_changed_on_repeat

docker run --pull=never --rm --network none --read-only --user 1000:1000 -i \
  --mount "type=bind,src=$events,dst=/run/events.jsonl,readonly" \
  --entrypoint /opt/venv/bin/python "$APP_IMAGE" - <<'PY' >"$out/config_only_effect_ledger.log" 2>&1
import json
from pathlib import Path

rows=[json.loads(line) for line in Path('/run/events.jsonl').read_text().splitlines() if line]
expected={'9000201':2,'9000202':2}
for run_id,count in expected.items():
    requests=[row for row in rows if row.get('run_id')==run_id and row.get('boundary')=='harvester_budget']
    if len(requests)!=count or any(row.get('pinned') is not True or row.get('status')!=200 for row in requests):
        raise SystemExit(f'phase=config_only_schedule_effects|result=FAIL|run_id={run_id}|request_binding')
    paths={row.get('path') for row in requests}
    if paths!={'/sitemap.xml','/programas/analitica-operativa/'}:
        raise SystemExit(f'phase=config_only_schedule_effects|result=FAIL|run_id={run_id}|unexpected_transport_paths')
print('phase=config_only_schedule_effects|result=PASS|runs=2|web_starts=4|per_run=2|provider_real=0|cloudflare=0|pro=0|public=0')
PY
cat "$out/config_only_effect_ledger.log"

printf 'phase=config_only_natural_schedule_two_runs|result=PASS|runs=9000201,9000202|same_pg17=true|institutions=1|staging=1|cleansed=1|enriched=1|courses=1|duplicate_rows=0|admin_pending=1|public_effective=0|decisions=empty|selection=natural_rotation_prefix\n'

proof_dir="$(mktemp -d /tmp/fg2-config-only-natural-schedule.XXXXXX)"
chmod 700 "$proof_dir"
cp -- "$run_dir/config_only_manifest_window_1.json" "$proof_dir/manifest-window-1.json"
cp -- "$run_dir/config_only_manifest_window_2.json" "$proof_dir/manifest-window-2.json"
cp -- "$run_dir/config_only_state_after_window_1.json" "$proof_dir/state-window-1.json"
cp -- "$run_dir/config_only_state_after_window_2.json" "$proof_dir/state-window-2.json"
cp -- "$out/config_only_admin_window_1.log" "$proof_dir/admin-window-1.log"
cp -- "$out/config_only_admin_window_2.log" "$proof_dir/admin-window-2.log"
cp -- "$out/config_only_effect_ledger.log" "$proof_dir/effects.log"
cp -- "$events" "$proof_dir/http-events.jsonl"
cp -- "$out/config_only_schedule_window_1.log" "$proof_dir/schedule-window-1.log"
cp -- "$out/config_only_schedule_window_2.log" "$proof_dir/schedule-window-2.log"
cp -- "$out/config_only_manifest_initial.log" "$proof_dir/manifest-check-window-1.log"
cp -- "$out/config_only_manifest_repeat.log" "$proof_dir/manifest-check-window-2.log"
cp -- "$out/config_only_schedule_window_1_cleansing.log" "$proof_dir/cleansing-window-1.log"
cp -- "$out/config_only_schedule_window_1_enrichment.log" "$proof_dir/enrichment-window-1.log"
cp -- "$out/config_only_schedule_window_1_sync.log" "$proof_dir/sync-window-1.log"
chmod 600 "$proof_dir"/*
printf 'phase=config_only_natural_schedule_evidence|result=RETAINED|path=%s\n' "$proof_dir"
