#!/usr/bin/env bash
set -euo pipefail
umask 077
test "$(id -u)" -ne 0
bin="${PG17_BIN:-/usr/lib/postgresql/17/bin}"
[[ "$("$bin/postgres" --version)" == 'postgres (PostgreSQL) 17.'* ]]
cd "$(dirname "$0")"
root="$(mktemp -d /tmp/h2.XXXXXXXX)"
data="$root/data"
PGUSER="$(id -un)"
export PGHOST="$root" PGPORT=55417 PGDATABASE=postgres PGUSER
export LC_ALL=C TZ=UTC
"$bin/initdb" -D "$data" --auth-local=peer --auth-host=reject --encoding=UTF8 --locale=C --no-sync --no-instructions
stop() {
  "$bin/pg_ctl" -D "$data" -w -m fast stop
  test ! -e "$data/postmaster.pid"
  test ! -S "$root/.s.PGSQL.55417"
}
"$bin/pg_ctl" -D "$data" -l "$root/postgres.log" -w start \
  -o "-c listen_addresses='' -k $root -p 55417 -c unix_socket_permissions=0700 -c shared_buffers=32MB -c jit=off"
trap stop EXIT
"$bin/psql" -X -v ON_ERROR_STOP=1 -f test.sql
node ./migraciones.mjs
echo "H2 PG17 confirmado"
bash ./free-nueva.sh
bash ./free-nueva.sh --pro
