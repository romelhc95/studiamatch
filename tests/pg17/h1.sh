#!/bin/bash
set -euo pipefail
umask 077
test "$(id -u)" -ne 0
test "$(awk '/MemAvailable/{print $2}' /proc/meminfo)" -gt 2097152
test "$(stat -f -c %T /tmp)" = tmpfs
test "$(df -B1 /tmp | awk 'END {print $4}')" -gt 1073741824
cd "$(dirname "$0")/../.."
bin=/usr/lib/postgresql/17/bin
"$bin/postgres" --version
root=$(mktemp -d /tmp/ca1.XXXXXXXX)
data=$root/data
PGUSER="$(id -un)"
export LC_ALL=C TZ=UTC PGHOST="$root" PGPORT=55417 PGDATABASE=h1_disposable PGUSER
cleanup() {
  if test -f "$data/postmaster.pid"; then "$bin/pg_ctl" -D "$data" -w -m fast stop; fi
  test ! -e "$data/postmaster.pid"
  test ! -S "$root/.s.PGSQL.$PGPORT"
  [[ "$root" = /tmp/ca1.???????? ]] && rm -rf -- "$root"
  echo "PG17 detenido. Directorio y socket retirados."
}
trap cleanup EXIT
"$bin/initdb" -D "$data" --auth-local=peer --auth-host=reject --encoding=UTF8 --locale=C --no-instructions >/dev/null
"$bin/pg_ctl" -D "$data" -l "$root/log" -w start -o "-c listen_addresses='' -k $root -p $PGPORT -c unix_socket_permissions=0700 -c shared_buffers=16MB -c jit=off -c max_connections=10 -c max_worker_processes=2 -c max_parallel_workers=0 -c statement_timeout=10000"
"$bin/createdb" "$PGDATABASE"
"$bin/psql" -Xq -v ON_ERROR_STOP=1 -f tests/pg17/fixture.sql -f db/h2/editorial.sql -f tests/pg17/h1.sql
python3 -I -B tests/pg17/h1_test.py "$@"
