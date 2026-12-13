#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
readonly APP_IMAGE="${FG2_FIXTURE_APP_IMAGE:-studiamatch-h3req1:20261009-v3}"
readonly APP_IMAGE_ID="${FG2_FIXTURE_APP_IMAGE_ID:-sha256:5a1c95a749ec56d332265bc161c3d0b9da497d31349911d4f19abfeacc12ca63}"
readonly SNAPSHOT='/tmp/fg2-291-pro-inputs-20261203/current-combined-snapshot.json'
readonly SNAPSHOT_SHA256='3ac7b3f2cff1c58d5093d924eb10b7da4dd208efa326cc4cebbeee6895d5a159'
readonly SELECTOR='/tmp/fg2-291-pro-inputs-20261203/current-selector-evidence/selector.json'
SELECTOR_SHA256=''

fail() {
  printf 'phase=fg2_real_schedule_readiness_runner|result=FAIL|code=%s\n' "$1" >&2
  exit 2
}

[[ "$(docker image inspect --format '{{.Id}}' "$APP_IMAGE")" == "$APP_IMAGE_ID" ]] || fail APP_IMAGE_PIN_MISMATCH
[[ "$(sha256sum "$SNAPSHOT" | cut -d' ' -f1)" == "$SNAPSHOT_SHA256" ]] || fail SNAPSHOT_SHA256_MISMATCH
SELECTOR_SHA256="$(sha256sum "$SELECTOR" | cut -d' ' -f1)"

set +e
docker run --pull=never --rm --network none --cpus 1 --memory 512m --read-only --user 1000:1000 \
  --tmpfs /tmp:rw,noexec,nosuid,size=32m --workdir /workspace \
  --env PYTHONDONTWRITEBYTECODE=1 --env PYTHONUNBUFFERED=1 --env PYTHONPATH=/workspace \
  --mount "type=bind,src=$ROOT/scripts,dst=/workspace/scripts,readonly" \
  --mount "type=bind,src=$ROOT/tests/fg2_full_pipeline_pg17,dst=/workspace/tests/fg2_full_pipeline_pg17,readonly" \
  --mount "type=bind,src=$SNAPSHOT,dst=/input/current-combined-snapshot.json,readonly" \
  --mount "type=bind,src=$SELECTOR,dst=/input/selector.json,readonly" \
  --entrypoint /opt/venv/bin/python "$APP_IMAGE" \
  /workspace/tests/fg2_full_pipeline_pg17/verify_real_schedule_readiness.py \
  /input/current-combined-snapshot.json /input/selector.json
status=$?
set -e

case "$status" in
  0)
    printf 'phase=fg2_real_schedule_readiness_runner|result=SAFE_TO_ATTEMPT|complete_cohort_is_separate|network=none|external_http=0|provider_calls=0|snapshot_sha256=%s|selector_sha256=%s\n' "$SNAPSHOT_SHA256" "$SELECTOR_SHA256"
    ;;
  3)
    printf 'phase=fg2_real_schedule_readiness_runner|result=BLOCKED|network=none|external_http=0|provider_calls=0|snapshot_sha256=%s|selector_sha256=%s\n' "$SNAPSHOT_SHA256" "$SELECTOR_SHA256"
    ;;
  *) fail READINESS_RUNNER_EXIT_$status ;;
esac
