#!/usr/bin/env bash
set -Eeuo pipefail
# This file is sourced only from run.sh, which initializes the shared Docker,
# PostgreSQL, manifest, event-log, and temporary-output variables.

: "${FG2_UTEC_SNAPSHOT_FILE:?set FG2_UTEC_SNAPSHOT_FILE to the verified read-only snapshot}"
if [[ "${FG2_UTEC_SCHEMA_COMPARE_ONLY:-0}" != "1" ]]; then
  : "${FG2_UTEC_CAPTURE_FILE:?set FG2_UTEC_CAPTURE_FILE to the existing captured HTML}"
  : "${FG2_UTEC_OPENAI_RESPONSE_FILE:?set FG2_UTEC_OPENAI_RESPONSE_FILE to the stored response JSON}"
fi

readonly UTEC_SOURCE_ID='792b1600-9939-4cf3-95fd-5056d8f5d99c'
readonly INSTITUTION_ID='50d8779c-54fd-437e-b941-e817e202e60c'
readonly UTEC_SOURCE_URL='https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-inteligencia-artificial'
readonly UTEC_SOURCE_HASH='f05f5beb61a19d62b65c25530d4eda59ddfce2b8e8ba26c593203fd5a8d963ce'
readonly UTEC_CANONICAL_ID='a1d10e6a-0058-4798-82ba-9cf86e0b5077'
readonly UTEC_CANONICAL_URL='https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-e-inteligencia-artificial'
readonly UTEC_CANONICAL_HASH='4ffc587dc49a2789acde46fdba984b698508f82ef49b49ba4580b75bd984427c'
readonly UTEC_CAPTURE_HASH='cc4efcd1b904fe01c4ee351a619fa22c2037183aed405724de7930d389d7d937'
readonly UTEC_PROVIDER_RESPONSE_HASH='3cc942314e9c43326e0855060e53e2c6fdd2acf503b3814eecd2ec9c3b2d6830'
readonly UTEC_REAL_SOURCE_RESPONSES='/run/utec-real-source-responses.json'
readonly UTEC_REAL_301_SOURCE_RESPONSES='/run/utec-real-301-source-responses.json'
readonly UTEC_REAL_OPENAI_RESPONSE='/run/utec-real-openai-response.json'

snapshot_sha="$(artifact_sha256 "$FG2_UTEC_SNAPSHOT_FILE")" || fail utec_snapshot SNAPSHOT_NOT_READABLE
[[ "$snapshot_sha" == 'a879b117a4e851ee3f961aea934a582835d018feb3bcb28845168e5b055baf53' ]] \
  || fail utec_snapshot SNAPSHOT_DIGEST_MISMATCH
# shellcheck disable=SC2154
python3 "$FIXTURE/seed_utec_snapshot.py" "$FG2_UTEC_SNAPSHOT_FILE" \
  | docker exec -i "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 \
      >"$out/utec_real_snapshot_seed.log"
cat "$out/utec_real_snapshot_seed.log"

actual_rows="$(docker exec "$pg" psql -X -U postgres -d "$DATABASE" -AtF '|' -c \
  "SELECT id,status,url,effective_url,canonical_url,content_hash FROM public.staging_raw WHERE id IN ('$UTEC_SOURCE_ID'::uuid,'$UTEC_CANONICAL_ID'::uuid) ORDER BY id")"
expected_rows="$(printf '%s\n%s' \
  "$UTEC_SOURCE_ID|discovered|$UTEC_SOURCE_URL|$UTEC_SOURCE_URL|$UTEC_SOURCE_URL|$UTEC_SOURCE_HASH" \
  "$UTEC_CANONICAL_ID|discarded|$UTEC_CANONICAL_URL|$UTEC_CANONICAL_URL|$UTEC_CANONICAL_URL|$UTEC_CANONICAL_HASH")"
if [[ "$actual_rows" != "$expected_rows" ]]; then
  printf 'phase=utec_snapshot|result=FAIL|code=TWO_IDENTITY_SNAPSHOT_MISMATCH|actual=%q|expected=%q\n' \
    "$actual_rows" "$expected_rows" >&2
  fail utec_snapshot TWO_IDENTITY_SNAPSHOT_MISMATCH
fi
printf 'phase=utec_real_two_identity_snapshot|result=PASS|snapshot_sha256=%s|rows=2|original=%s:discovered|canonical=%s:discarded|url_fields=preserved\n' \
  "$snapshot_sha" "$UTEC_SOURCE_ID" "$UTEC_CANONICAL_ID"
if [[ "${FG2_UTEC_SCHEMA_COMPARE_ONLY:-0}" == "1" ]]; then
  printf 'phase=utec_snapshot_fixture_schema_compare_only|result=PASS|rows=2|dml=none|providers=0\n'
  exit 0
fi

capture_owner="$(stat -c '%u' -- "$FG2_UTEC_CAPTURE_FILE")"
response_owner="$(stat -c '%u' -- "$FG2_UTEC_OPENAI_RESPONSE_FILE")"
[[ "$capture_owner" == "$(id -u)" && "$response_owner" == "$(id -u)" ]] \
  || fail utec_replay INPUT_OWNER_NOT_READABLE_BY_FIXTURE_UID
# shellcheck disable=SC2154
python3 - "$FG2_UTEC_CAPTURE_FILE" "$run_dir/utec-real-source-responses.json" <<'PY'
import hashlib
import json
import sys
from pathlib import Path

source = Path(sys.argv[1]).read_bytes()
digest = hashlib.sha256(source).hexdigest()
if digest != "cc4efcd1b904fe01c4ee351a619fa22c2037183aed405724de7930d389d7d937":
    raise SystemExit("phase=utec_capture_replay|result=FAIL|code=capture_digest_mismatch")
body = source.decode("utf-8")
if body.encode("utf-8") != source:
    raise SystemExit("phase=utec_capture_replay|result=FAIL|code=capture_encoding_changed")
responses = {}
for url in (
    "https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-inteligencia-artificial",
    "https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-e-inteligencia-artificial",
):
    responses[url] = {
        "status": 200,
        "content_type": "text/html; charset=utf-8",
        "final_url": url,
        "body": body,
    }
target = Path(sys.argv[2])
target.write_text(json.dumps(responses, ensure_ascii=False, sort_keys=True), encoding="utf-8")
target.chmod(0o644)
print(f"phase=utec_capture_replay|result=PASS|bytes={len(source)}|sha256={digest}|identities=2|network=fixture_only")
PY
python3 - "$run_dir/utec-real-source-responses.json" "$run_dir/utec-real-301-source-responses.json" <<'PY'
import json
import sys
from pathlib import Path

responses = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
source_url = "https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-inteligencia-artificial"
canonical_url = "https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-e-inteligencia-artificial"
responses[source_url] = {
    "status": 301,
    "content_type": "text/html",
    "final_url": source_url,
    "headers": {"Location": canonical_url},
    "body": "",
}
target = Path(sys.argv[2])
target.write_text(json.dumps(responses, sort_keys=True, separators=(",", ":")), encoding="utf-8")
target.chmod(0o644)
print(f"phase=utec_301_fixture|result=PASS|status=301|location={canonical_url}|network=fixture_only")
PY
cp -- "$FG2_UTEC_OPENAI_RESPONSE_FILE" "$run_dir/utec-real-openai-response.json"
chmod 0600 "$run_dir/utec-real-openai-response.json"
provider_response_sha="$(artifact_sha256 "$run_dir/utec-real-openai-response.json")" \
  || fail utec_provider_response RESPONSE_NOT_READABLE
[[ "$provider_response_sha" == "$UTEC_PROVIDER_RESPONSE_HASH" ]] \
  || fail utec_provider_response RESPONSE_DIGEST_MISMATCH
[[ "$(stat -c '%u' "$run_dir/utec-real-openai-response.json")" == '1000' ]] \
  || fail utec_provider_response FIXTURE_UID_CANNOT_READ_PRIVATE_REPLAY
printf 'phase=utec_openai_response_replay|result=PASS|sha256=%s|api_calls=0|source=stored_real_response\n' "$provider_response_sha"

build_identity_lot() {
  local identity="$1" run_id="$2" log
  log="$out/utec_lot_${identity}.log"
  # shellcheck disable=SC2154
  if ! docker run "${common_docker_args[@]}" \
      --env GITHUB_RUN_ID="$run_id" \
      --env FG2_FIXTURE_RESPONSE_FILE="$UTEC_REAL_SOURCE_RESPONSES" \
      "$APP_IMAGE" /opt/venv/bin/python /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
      /workspace/tests/fg2_full_pipeline_pg17/prepare_utec_identity_lot.py "$identity" >"$log" 2>&1; then
    cat "$log"
    fail "utec_lot_${identity}" LOT_BUILD_FAILED
  fi
  grep '^phase=utec_identity_lot|' "$log"
}

run_identity_master() {
  local phase="$1" run_id="$2" lot_host="$3" expected_result="$4" expected_error="${5:-}"
  local source_response_file="${6:-$UTEC_REAL_SOURCE_RESPONSES}"
  local lot_sha lot_b64 log="$out/${phase}.log"
  local lot_path
  lot_path="/run/$(basename "$lot_host")"
  lot_sha="$(artifact_sha256 "$lot_host")" || fail "$phase" LOT_NOT_READABLE
  lot_b64="$(artifact_base64 "$lot_host")" || fail "$phase" LOT_NOT_ENCODABLE
  # shellcheck disable=SC2154
  rm -f -- "$manifest"
  # shellcheck disable=SC2154
  if docker run "${approved_docker_args[@]}" \
      --env GITHUB_RUN_ID="$run_id" \
      --env FG2_APPROVED_LOT_SELECTION=reviewed_exact \
      --env FG2_APPROVED_LOT_MANIFEST_B64="$lot_b64" \
      --env FG2_FIXTURE_RESPONSE_FILE="$source_response_file" \
      --env FG2_FIXTURE_EXPORT_MANIFEST=/run/fg2-cohort-manifest.json \
      "$APP_IMAGE" /opt/venv/bin/python /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
      /workspace/scripts/core/master_orchestrator.py --limit 10 --max-urls 10 --skip-cleansing \
      --controlled-first-run --cohort-manifest /run/fg2-cohort-manifest.json \
      --approved-lot-manifest "$lot_path" \
      --approved-lot-reference "fixture-utec-two-identity-$(basename "$lot_host" | sed -E 's/^fg2-utec-two-identity-([a-z]+)\.json$/\1/')" \
      --approved-lot-sha256 "$lot_sha" \
      --approved-lot-selection reviewed_exact >"$log" 2>&1; then
    if [[ "$expected_result" == failure ]]; then
      cat "$log"
      fail "$phase" FAILURE_EXPECTED_BUT_MASTER_SUCCEEDED
    fi
  else
    if [[ "$expected_result" != failure ]]; then
      cat "$log"
      fail "$phase" MASTER_FAILED_UNEXPECTEDLY
    fi
    if [[ -n "$expected_error" ]] && ! grep -Fq "$expected_error" "$log"; then
      cat "$log"
      fail "$phase" EXPECTED_FAILURE_CAUSE_NOT_FOUND
    fi
    printf 'phase=%s|result=PASS|expected=controlled_failure|reason=%s\n' "$phase" "$expected_error"
    return 1
  fi
  local exported_sha
  exported_sha="$(artifact_sha256 "$manifest")" || fail "$phase" MANIFEST_EXPORT_NOT_READABLE
  printf 'phase=%s|result=PASS|manifest_sha256=%s|lot_sha256=%s\n' "$phase" "$exported_sha" "$lot_sha"
}

assert_run_boundary() {
  local run_id="$1" expected_source_requests="$2" label="$3" expected_status="${4:-200}" expected_db_writes="${5:-0}"
  # shellcheck disable=SC2154
  python3 - "$events" "$run_id" "$expected_source_requests" "$label" "$expected_status" "$expected_db_writes" <<'PY'
import json
import sys
from pathlib import Path

events = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines() if line]
run_id = sys.argv[2]
expected_sources = int(sys.argv[3])
label = sys.argv[4]
expected_status = int(sys.argv[5])
expected_writes = int(sys.argv[6])
current = [event for event in events if event.get("run_id") == run_id]
source = [event for event in current if event.get("boundary") == "harvester_budget"]
writes = [event for event in current if event.get("boundary") == "postgrest_api" and event.get("method") in {"POST", "PATCH", "DELETE"}]
providers = [event for event in current if event.get("boundary") == "provider_loopback"]
if len(source) != expected_sources or len(writes) != expected_writes or providers:
    raise SystemExit(f"phase={label}|result=FAIL|source={len(source)}|writes={len(writes)}|providers={len(providers)}")
if source and any(event.get("status") != expected_status or event.get("pinned") is not True for event in source):
    raise SystemExit(f"phase={label}|result=FAIL|code=source_fixture_not_successfully_pinned")
print(f"phase={label}|result=PASS|source_requests={len(source)}|db_writes={len(writes)}|provider_calls={len(providers)}")
PY
}

build_identity_lot original 9100001
original_lot="$run_dir/fg2-utec-two-identity-original.json"
run_identity_master utec_original_redirect_collision 9100002 "$original_lot" failure \
  'failure_class=harvester_rejected' || true
assert_run_boundary 9100002 1 utec_original_redirect_collision_boundary
after_collision="$(docker exec "$pg" psql -X -U postgres -d "$DATABASE" -AtF '|' -c \
  "SELECT id||'|'||status||'|'||url||'|'||coalesce(effective_url,'')||'|'||coalesce(canonical_url,'')||'|'||content_hash FROM public.staging_raw WHERE id IN ('$UTEC_SOURCE_ID'::uuid,'$UTEC_CANONICAL_ID'::uuid) ORDER BY id")"
[[ "$after_collision" == "$expected_rows" ]] || fail utec_original_redirect_collision COLLISION_CHANGED_SNAPSHOT
printf 'phase=utec_original_redirect_collision|result=PASS|ids=%s,%s|rows_unchanged=true|providers=0\n' "$UTEC_SOURCE_ID" "$UTEC_CANONICAL_ID"

# The stored capture has a canonical link but was returned as HTTP 200. Keep
# that case separate from the real 301: redirect policy must reject the
# canonical target because it is outside this exact original-URL lot.
run_identity_master utec_real_301_target_outside_lot 9100007 "$original_lot" failure \
  'Controlled first run produced no cohort rows' "$UTEC_REAL_301_SOURCE_RESPONSES" || true
assert_run_boundary 9100007 1 utec_real_301_target_outside_lot_boundary 301
after_301="$(docker exec "$pg" psql -X -U postgres -d "$DATABASE" -AtF '|' -c \
  "SELECT id||'|'||status||'|'||url||'|'||coalesce(effective_url,'')||'|'||coalesce(canonical_url,'')||'|'||content_hash FROM public.staging_raw WHERE id IN ('$UTEC_SOURCE_ID'::uuid,'$UTEC_CANONICAL_ID'::uuid) ORDER BY id")"
[[ "$after_301" == "$expected_rows" ]] || fail utec_real_301_target_outside_lot REDIRECT_CHANGED_SNAPSHOT
printf 'phase=utec_real_301_target_outside_lot|result=PASS|status=301|redirect_requests=1|target_contacted=false|rows_unchanged=true|writes=0|providers=0\n'

docker exec -i "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 >"$out/utec_recovery_preflight.log" <<SQL
DO \$\$
DECLARE original_row public.staging_raw%ROWTYPE; canonical_row public.staging_raw%ROWTYPE;
BEGIN
  SELECT * INTO STRICT original_row FROM public.staging_raw WHERE id='$UTEC_SOURCE_ID'::uuid;
  SELECT * INTO STRICT canonical_row FROM public.staging_raw WHERE id='$UTEC_CANONICAL_ID'::uuid;
  IF original_row.status <> 'discovered' OR original_row.url <> '$UTEC_SOURCE_URL'
     OR original_row.effective_url <> '$UTEC_SOURCE_URL' OR original_row.canonical_url <> '$UTEC_SOURCE_URL'
     OR original_row.content_hash <> '$UTEC_SOURCE_HASH' THEN RAISE EXCEPTION 'original_snapshot_drift'; END IF;
  IF canonical_row.status <> 'discarded' OR canonical_row.url <> '$UTEC_CANONICAL_URL'
     OR canonical_row.effective_url <> '$UTEC_CANONICAL_URL' OR canonical_row.canonical_url <> '$UTEC_CANONICAL_URL'
     OR canonical_row.content_hash <> '$UTEC_CANONICAL_HASH' THEN RAISE EXCEPTION 'canonical_snapshot_drift'; END IF;
  IF (SELECT count(*) FROM public.staging_raw s WHERE s.institution_id='$INSTITUTION_ID'::uuid
      AND lower(rtrim(split_part(coalesce(s.canonical_url,s.effective_url,s.url),'?',1),'/'))
          = lower(rtrim(split_part('$UTEC_CANONICAL_URL','?',1),'/'))) <> 1 THEN
    RAISE EXCEPTION 'canonical_identity_not_unique';
  END IF;
  IF EXISTS (SELECT 1 FROM public.cleansed_programs c WHERE c.staging_id=canonical_row.id
      OR (c.institution_id='$INSTITUTION_ID'::uuid AND lower(rtrim(split_part(coalesce(c.canonical_url,c.effective_url,c.url),'?',1),'/'))=lower(rtrim('$UTEC_CANONICAL_URL','/'))))
     OR EXISTS (SELECT 1 FROM public.enriched_programs e WHERE e.institution_id='$INSTITUTION_ID'::uuid AND lower(rtrim(split_part(e.url,'?',1),'/'))=lower(rtrim('$UTEC_CANONICAL_URL','/')))
     OR EXISTS (SELECT 1 FROM public.courses c WHERE c.institution_id='$INSTITUTION_ID'::uuid AND lower(rtrim(split_part(c.url,'?',1),'/'))=lower(rtrim('$UTEC_CANONICAL_URL','/'))) THEN
    RAISE EXCEPTION 'canonical_identity_has_downstream_rows';
  END IF;
END \$\$;
SELECT 'phase=utec_recovery_preflight|result=PASS|target_id=$UTEC_CANONICAL_ID|status=discarded|identity=unique|downstream=0';
SQL
cat "$out/utec_recovery_preflight.log"

# Exercise the one-column transition inside a transaction, roll it back, then
# apply the exact same guarded status change once in the disposable database.
docker exec -i "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 >"$out/utec_recovery_rollback.log" <<SQL
BEGIN;
UPDATE public.staging_raw SET status='discovered'
WHERE id='$UTEC_CANONICAL_ID'::uuid AND institution_id='$INSTITUTION_ID'::uuid
  AND url='$UTEC_CANONICAL_URL' AND effective_url='$UTEC_CANONICAL_URL' AND canonical_url='$UTEC_CANONICAL_URL'
  AND status='discarded' AND content_hash='$UTEC_CANONICAL_HASH'
  AND (SELECT count(*) FROM public.staging_raw s WHERE s.institution_id='$INSTITUTION_ID'::uuid
       AND lower(rtrim(split_part(coalesce(s.canonical_url,s.effective_url,s.url),'?',1),'/'))=lower(rtrim('$UTEC_CANONICAL_URL','/'))) = 1
  AND NOT EXISTS (SELECT 1 FROM public.cleansed_programs c WHERE c.staging_id='$UTEC_CANONICAL_ID'::uuid
       OR (c.institution_id='$INSTITUTION_ID'::uuid AND lower(rtrim(split_part(coalesce(c.canonical_url,c.effective_url,c.url),'?',1),'/'))=lower(rtrim('$UTEC_CANONICAL_URL','/'))))
  AND NOT EXISTS (SELECT 1 FROM public.enriched_programs e WHERE e.institution_id='$INSTITUTION_ID'::uuid AND lower(rtrim(split_part(e.url,'?',1),'/'))=lower(rtrim('$UTEC_CANONICAL_URL','/')))
  AND NOT EXISTS (SELECT 1 FROM public.courses c WHERE c.institution_id='$INSTITUTION_ID'::uuid AND lower(rtrim(split_part(c.url,'?',1),'/'))=lower(rtrim('$UTEC_CANONICAL_URL','/')));
DO \$\$ BEGIN IF (SELECT status FROM public.staging_raw WHERE id='$UTEC_CANONICAL_ID'::uuid) <> 'discovered' THEN RAISE EXCEPTION 'rollback_probe_transition_missing'; END IF; END \$\$;
ROLLBACK;
SELECT 'phase=utec_recovery_rollback|result=PASS|updated_column=status|canonical_preserved=true|rollback=restored';
SQL
cat "$out/utec_recovery_rollback.log"
[[ "$(docker exec "$pg" psql -X -U postgres -d "$DATABASE" -Atqc "SELECT status FROM public.staging_raw WHERE id='$UTEC_CANONICAL_ID'::uuid")" == discarded ]] \
  || fail utec_recovery_rollback ROLLBACK_DID_NOT_RESTORE

docker exec -i "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 >"$out/utec_recovery_apply.log" <<SQL
DO \$\$
DECLARE before_row jsonb; after_row jsonb; changed integer;
BEGIN
  SELECT to_jsonb(s) INTO STRICT before_row FROM public.staging_raw s WHERE s.id='$UTEC_CANONICAL_ID'::uuid;
  UPDATE public.staging_raw s SET status='discovered'
  WHERE s.id='$UTEC_CANONICAL_ID'::uuid AND s.institution_id='$INSTITUTION_ID'::uuid
    AND s.url='$UTEC_CANONICAL_URL' AND s.effective_url='$UTEC_CANONICAL_URL' AND s.canonical_url='$UTEC_CANONICAL_URL'
    AND s.status='discarded' AND s.content_hash='$UTEC_CANONICAL_HASH'
    AND (SELECT count(*) FROM public.staging_raw alias_row WHERE alias_row.institution_id='$INSTITUTION_ID'::uuid
         AND lower(rtrim(split_part(coalesce(alias_row.canonical_url,alias_row.effective_url,alias_row.url),'?',1),'/'))=lower(rtrim('$UTEC_CANONICAL_URL','/'))) = 1
    AND NOT EXISTS (SELECT 1 FROM public.cleansed_programs c WHERE c.staging_id=s.id
         OR (c.institution_id='$INSTITUTION_ID'::uuid AND lower(rtrim(split_part(coalesce(c.canonical_url,c.effective_url,c.url),'?',1),'/'))=lower(rtrim('$UTEC_CANONICAL_URL','/'))))
    AND NOT EXISTS (SELECT 1 FROM public.enriched_programs e WHERE e.institution_id='$INSTITUTION_ID'::uuid AND lower(rtrim(split_part(e.url,'?',1),'/'))=lower(rtrim('$UTEC_CANONICAL_URL','/')))
    AND NOT EXISTS (SELECT 1 FROM public.courses c WHERE c.institution_id='$INSTITUTION_ID'::uuid AND lower(rtrim(split_part(c.url,'?',1),'/'))=lower(rtrim('$UTEC_CANONICAL_URL','/')));
  GET DIAGNOSTICS changed = ROW_COUNT;
  IF changed <> 1 THEN RAISE EXCEPTION 'guarded_recovery_row_count_%', changed; END IF;
  SELECT to_jsonb(s) INTO STRICT after_row FROM public.staging_raw s WHERE s.id='$UTEC_CANONICAL_ID'::uuid;
  IF after_row->>'status' <> 'discovered' OR (after_row - 'status') IS DISTINCT FROM (before_row - 'status') THEN
    RAISE EXCEPTION 'recovery_changed_non_status_fields';
  END IF;
END \$\$;
DO \$\$
DECLARE before_row jsonb; after_row jsonb; changed integer;
BEGIN
  SELECT to_jsonb(s) INTO STRICT before_row FROM public.staging_raw s WHERE s.id='$UTEC_CANONICAL_ID'::uuid;
  UPDATE public.staging_raw s SET status='discovered'
  WHERE s.id='$UTEC_CANONICAL_ID'::uuid AND s.institution_id='$INSTITUTION_ID'::uuid
    AND s.url='$UTEC_CANONICAL_URL' AND s.effective_url='$UTEC_CANONICAL_URL' AND s.canonical_url='$UTEC_CANONICAL_URL'
    AND s.status='discarded' AND s.content_hash='$UTEC_CANONICAL_HASH';
  GET DIAGNOSTICS changed = ROW_COUNT;
  SELECT to_jsonb(s) INTO STRICT after_row FROM public.staging_raw s WHERE s.id='$UTEC_CANONICAL_ID'::uuid;
  IF changed <> 0 OR after_row IS DISTINCT FROM before_row THEN RAISE EXCEPTION 'recovery_replay_not_idempotent'; END IF;
END \$\$;
SELECT 'phase=utec_recovery_apply|result=PASS|target_id=$UTEC_CANONICAL_ID|changed_fields=status|other_fields=preserved|replay=zero_rows';
SQL
cat "$out/utec_recovery_apply.log"

build_identity_lot canonical 9100003
canonical_lot="$run_dir/fg2-utec-two-identity-canonical.json"

# A bound canonical_url drift rejects the exact lot before source contact.
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -c \
  "UPDATE public.staging_raw SET canonical_url='$UTEC_SOURCE_URL' WHERE id='$UTEC_CANONICAL_ID'::uuid AND status='discovered'" >/dev/null
run_identity_master utec_canonical_drift_rejected 9100004 "$canonical_lot" failure \
  'snapshot_mismatch: InvalidControlledRun' || true
assert_run_boundary 9100004 0 utec_canonical_drift_boundary
docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 -c \
  "UPDATE public.staging_raw SET canonical_url='$UTEC_CANONICAL_URL' WHERE id='$UTEC_CANONICAL_ID'::uuid AND status='discovered'" >/dev/null
[[ "$(docker exec "$pg" psql -X -U postgres -d "$DATABASE" -Atqc "SELECT canonical_url FROM public.staging_raw WHERE id='$UTEC_CANONICAL_ID'::uuid")" == "$UTEC_CANONICAL_URL" ]] \
  || fail utec_canonical_drift_rejected DRIFT_RESTORE_FAILED
printf 'phase=utec_canonical_drift_recovery|result=PASS|field=canonical_url|manifest_snapshot_restored=true\n'

run_identity_master utec_canonical_harvesting 9100005 "$canonical_lot" success
harvest_state="$(docker exec "$pg" psql -X -U postgres -d "$DATABASE" -AtF '|' -c \
  "SELECT id,status,content_hash,effective_url,canonical_url FROM public.staging_raw WHERE id='$UTEC_CANONICAL_ID'::uuid")"
[[ "$harvest_state" == "$UTEC_CANONICAL_ID|pending|$UTEC_CAPTURE_HASH|$UTEC_CANONICAL_URL|$UTEC_CANONICAL_URL" ]] \
  || fail utec_canonical_harvesting HARVEST_DID_NOT_PROMOTE_REAL_CAPTURE
[[ "$(docker exec "$pg" psql -X -U postgres -d "$DATABASE" -Atqc "SELECT status||'|'||content_hash||'|'||effective_url||'|'||canonical_url FROM public.staging_raw WHERE id='$UTEC_SOURCE_ID'::uuid")" == "discovered|$UTEC_SOURCE_HASH|$UTEC_SOURCE_URL|$UTEC_SOURCE_URL" ]] \
  || fail utec_canonical_harvesting ORIGINAL_IDENTITY_CHANGED
assert_run_boundary 9100005 1 utec_canonical_harvesting_boundary 200 2
printf 'phase=utec_canonical_harvesting|result=PASS|id=%s|state=pending_from_real_harvest|content_sha256=%s|canonical_preserved=true\n' \
  "$UTEC_CANONICAL_ID" "$UTEC_CAPTURE_HASH"

run_worker utec_identity_cleansing cleansing_worker.py 9100005 success false reviewed_exact
run_worker_with_openai_http_fixture \
  utec_identity_enrichment enrichment_worker.py 9100005 success success false valid reviewed_exact "$UTEC_REAL_OPENAI_RESPONSE"
provider_replay_count="$(python3 - "$events" <<PY
import json,sys
rows=[json.loads(line) for line in open(sys.argv[1],encoding='utf-8') if line.strip()]
matched=[row for row in rows if row.get('run_id')=='9100005' and row.get('boundary')=='provider_loopback']
expected={'provider':'OpenAI','status':200,'valid_schema_request':True,'replay_response_sha256':'$UTEC_PROVIDER_RESPONSE_HASH'}
if len(matched)!=1 or any(matched[0].get(k)!=v for k,v in expected.items()):
    raise SystemExit('phase=utec_real_openai_replay|result=FAIL|code=stored_response_not_used_once')
print(len(matched))
PY
)" || fail utec_real_openai_replay PROVIDER_EVENT_ASSERTION_FAILED
[[ "$provider_replay_count" == 1 ]] || fail utec_real_openai_replay PROVIDER_CALL_COUNT_MISMATCH
printf 'phase=utec_real_openai_replay|result=PASS|calls=1|response_sha256=%s|external_api=0\n' "$UTEC_PROVIDER_RESPONSE_HASH"
run_worker utec_identity_sync sync_vector_worker.py 9100005 success false reviewed_exact

docker exec "$pg" psql -X -U postgres -d "$DATABASE" -v ON_ERROR_STOP=1 <<SQL >"$out/utec_real_identity_postflight.log"
DO \$\$
DECLARE original_row public.staging_raw%ROWTYPE; target public.staging_raw%ROWTYPE;
        cleaned public.cleansed_programs%ROWTYPE; enriched public.enriched_programs%ROWTYPE;
        course public.courses%ROWTYPE; editorial public.course_editorial_state%ROWTYPE;
BEGIN
  SELECT * INTO STRICT original_row FROM public.staging_raw WHERE id='$UTEC_SOURCE_ID'::uuid;
  SELECT * INTO STRICT target FROM public.staging_raw WHERE id='$UTEC_CANONICAL_ID'::uuid;
  IF original_row.status <> 'discovered' OR original_row.content_hash <> '$UTEC_SOURCE_HASH'
     OR original_row.url <> '$UTEC_SOURCE_URL' OR original_row.effective_url <> '$UTEC_SOURCE_URL'
     OR original_row.canonical_url <> '$UTEC_SOURCE_URL' THEN RAISE EXCEPTION 'original_identity_not_preserved'; END IF;
  IF target.status <> 'processed' OR target.content_hash <> '$UTEC_CAPTURE_HASH'
     OR target.url <> '$UTEC_CANONICAL_URL' OR target.effective_url <> '$UTEC_CANONICAL_URL'
     OR target.canonical_url <> '$UTEC_CANONICAL_URL' THEN RAISE EXCEPTION 'canonical_harvest_identity_mismatch'; END IF;
  SELECT * INTO STRICT cleaned FROM public.cleansed_programs WHERE staging_id=target.id;
  IF cleaned.status <> 'enriched' OR cleaned.institution_id <> target.institution_id
     OR cleaned.url <> '$UTEC_CANONICAL_URL' OR cleaned.modality IS DISTINCT FROM 'Híbrido'
     OR cleaned.metadata #>> '{modality_evidence,source}' IS DISTINCT FROM 'cleansing_text'
     OR cleaned.metadata #>> '{modality_evidence,value}' IS DISTINCT FROM 'Híbrido'
     OR cleaned.metadata #>> '{modality_evidence,staging_id}' IS DISTINCT FROM target.id::text
     OR cleaned.metadata #>> '{modality_evidence,institution_id}' IS DISTINCT FROM target.institution_id::text
     OR cleaned.metadata #>> '{modality_evidence,source_content_sha256}' IS DISTINCT FROM target.content_hash THEN
    RAISE EXCEPTION 'cleansing_modality_provenance_mismatch';
  END IF;
  SELECT * INTO STRICT enriched FROM public.enriched_programs WHERE cleansed_id=cleaned.id;
  IF enriched.status <> 'synced' OR enriched.provider_used <> 'OpenAI' OR enriched.is_mock_data IS TRUE
     OR enriched.official_name <> 'Maestría en Ciencia de Datos e Inteligencia Artificial'
     OR enriched.duration_text <> '24 meses' OR enriched.duration_months <> 24
     OR enriched.modality IS DISTINCT FROM 'Híbrido'
     OR enriched.metadata #>> '{field_provenance,modality,source}' IS DISTINCT FROM 'cleansed_programs'
     OR enriched.metadata #>> '{field_provenance,modality,value}' IS DISTINCT FROM 'Híbrido'
     OR enriched.metadata #>> '{field_provenance,modality,cleansed_id}' IS DISTINCT FROM cleaned.id::text
     OR enriched.metadata #>> '{field_provenance,modality,staging_id}' IS DISTINCT FROM target.id::text
     OR enriched.metadata #>> '{field_provenance,modality,institution_id}' IS DISTINCT FROM target.institution_id::text THEN
    RAISE EXCEPTION 'enrichment_real_response_or_modality_provenance_mismatch';
  END IF;
  SELECT * INTO STRICT course FROM public.courses WHERE institution_id=target.institution_id AND url='$UTEC_CANONICAL_URL';
  SELECT * INTO STRICT editorial FROM public.course_editorial_state WHERE course_id=course.id;
  IF course.mode IS DISTINCT FROM 'Hibrido' OR course.provider_used <> 'OpenAI'
     OR course.is_mock_data IS TRUE OR course.is_active IS TRUE
     OR editorial.editorial_status <> 'pending_review'
     OR EXISTS (SELECT 1 FROM public.courses_public_effective WHERE id=course.id) THEN
    RAISE EXCEPTION 'sync_admin_editorial_or_publication_gate_mismatch';
  END IF;
END \$\$;
SELECT 'phase=utec_real_identity_postflight|result=PASS|harvest=processed|cleansing=Hibrido_with_content_evidence|enrichment=stored_OpenAI_response_with_cleansing_fallback|sync=course_pending_review|public_effective=0|original_identity=unchanged';
SQL
cat "$out/utec_real_identity_postflight.log"
docker run "${common_docker_args[@]}" --env GITHUB_RUN_ID=9100005 \
  "$APP_IMAGE" /opt/venv/bin/python /workspace/tests/fg2_full_pipeline_pg17/run_entrypoint.py \
  /workspace/tests/fg2_full_pipeline_pg17/verify_admin_queue.py --utec-canonical-recovery \
  >"$out/utec_real_identity_admin.log" 2>&1 \
  || { cat "$out/utec_real_identity_admin.log"; fail utec_real_identity_admin ADMIN_QUEUE_ASSERTION; }
cat "$out/utec_real_identity_admin.log"

# Replaying the original reviewed_exact snapshot after completion fails at
# state verification before a second source/provider/database write.
run_identity_master utec_completed_lot_replay_rejected 9100006 "$canonical_lot" failure \
  'snapshot_mismatch: InvalidControlledRun' || true
assert_run_boundary 9100006 0 utec_completed_lot_replay_boundary
printf 'phase=utec_completed_lot_replay|result=PASS|second_harvest=0|second_provider=0|second_write=0\n'

printf 'phase=utec_real_identity_recovery_e2e|result=PASS|snapshot=%s|capture=%s|provider_response=%s|steps=collision,recovery,harvest,cleansing,enrichment,sync,admin,drift,idempotence|network=internal_no_egress|pro=0\n' \
  "$snapshot_sha" "$UTEC_CAPTURE_HASH" "$UTEC_PROVIDER_RESPONSE_HASH"
