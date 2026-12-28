#!/bin/bash
# No default execution, network adapter, target or environment fallback.
set -euo pipefail
cd "$(dirname "$0")/../.."
case "${1:-}" in FG1|FG2|FG3) station=$1 ;; *) echo blocked; exit 64 ;; esac
if (( $# == 1 )); then echo "$station paused"; exit 75; fi
if (( $# != 2 )); then echo blocked; exit 64; fi
case "$2" in
  --preflight-only|--synthetic) ;;
  *) echo blocked; exit 64 ;;
esac
exec 9<scripts/h1
flock -n 9 || { echo "$station busy"; exit 75; }
# h1.sh owns its PG17 process and refuses existing installations.
exec /usr/bin/env -i PATH=/usr/bin:/bin LANG=C.UTF-8 HOME=/nonexistent \
  /bin/bash tests/pg17/h1.sh station "$station" "$2"
