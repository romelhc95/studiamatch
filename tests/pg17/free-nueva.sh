#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
[[ "${1:-}" == "--pro" ]] || test -s ../compiled/queue.js || { echo "Falta la cola Admin compilada" >&2; exit 1; }
node=$(command -v node)
test "$(id -u)" -ne 0
export PATH=/usr/lib/postgresql/17/bin:/usr/bin:/bin
[[ "$(postgres --version)" == 'postgres (PostgreSQL) 17.'* ]]
dir=$(mktemp -d /tmp/sm-nueva.XXXXXXXX)
cleanup() {
  if test -f "$dir/data/postmaster.pid"; then pg_ctl -D "$dir/data" -s -w -m fast stop || exit 1; fi
  test ! -S "$dir/.s.PGSQL.55391" && test ! -e "$dir/data/postmaster.pid" || exit 1
  [[ "$dir" = /tmp/sm-nueva.???????? ]] && rm -rf -- "$dir"
  echo 'PG17 detenido y directorio temporal retirado'
}
trap cleanup EXIT
# Sin variables de conexión heredadas ni TCP.
localenv() { env -i PATH="$PATH" LANG=C TZ=UTC PGHOST="$dir" PGPORT=55391 PGUSER=supabase_admin PGDATABASE=catalog_lab PGPASSFILE="$dir/sin-claves" "$@"; }
# El bootstrap prepara exclusivamente el clúster local. El instalador abre otra sesión por peer.
localenv initdb -D "$dir/data" -U supabase_admin --auth-local=peer --auth-host=reject --encoding=UTF8 --locale=C --no-sync --no-instructions >/dev/null
printf 'local all all peer map=solo_lab\n' > "$dir/data/pg_hba.conf"
printf 'solo_lab %s supabase_admin\nsolo_lab %s postgres\n' "$(id -un)" "$(id -un)" > "$dir/data/pg_ident.conf"
cluster=sm_lab_$(cat /proc/sys/kernel/random/uuid)
localenv pg_ctl -D "$dir/data" -l "$dir/banco.log" -s -w start -o "-c cluster_name=$cluster -c listen_addresses='' -k $dir -p 55391 -c unix_socket_permissions=0700 -c shared_buffers=16MB -c max_connections=8 -c max_parallel_workers=0 -c jit=off" || { tail -8 "$dir/banco.log";exit 1; }
sql() { localenv psql -X -w -qAt -v ON_ERROR_STOP=1 -v VERBOSITY=verbose "$@"; }
test "$(sql -d postgres -c 'show listen_addresses')" = ''
sql -d postgres -c 'show server_version'
sql -d postgres <<'SETUP'
CREATE ROLE postgres LOGIN CREATEROLE BYPASSRLS NOSUPERUSER;
CREATE ROLE anon NOLOGIN;
CREATE ROLE authenticated NOLOGIN;
CREATE ROLE service_role NOLOGIN BYPASSRLS;
CREATE ROLE authenticator LOGIN NOINHERIT;
CREATE ROLE supabase_storage_admin LOGIN CREATEROLE NOINHERIT;
CREATE ROLE supabase_realtime_admin NOINHERIT;
GRANT anon, authenticated, service_role TO postgres WITH ADMIN TRUE, INHERIT TRUE, SET TRUE;
GRANT authenticator TO postgres WITH ADMIN TRUE, INHERIT TRUE, SET TRUE;
GRANT authenticator TO supabase_storage_admin WITH ADMIN FALSE, INHERIT FALSE, SET TRUE;
GRANT anon, authenticated, service_role TO authenticator, supabase_realtime_admin WITH ADMIN FALSE, INHERIT FALSE, SET TRUE;
SETUP
sql -d postgres -c 'GRANT pg_read_all_data TO postgres WITH ADMIN TRUE, INHERIT TRUE, SET TRUE'
localenv createdb -T template0 -O postgres catalog_lab
sql -U postgres <<'SQL'
CREATE SCHEMA supabase_migrations;
CREATE TABLE supabase_migrations.schema_migrations(version text PRIMARY KEY,name text,statements text[]);
SQL
sql <<'PLATFORM'
CREATE SCHEMA auth;
CREATE TABLE auth.users(id uuid PRIMARY KEY);
GRANT USAGE ON SCHEMA auth TO postgres;
GRANT REFERENCES(id) ON auth.users TO postgres;
CREATE SCHEMA extensions AUTHORIZATION postgres;
GRANT USAGE ON SCHEMA extensions TO anon, authenticated, service_role, authenticator;
CREATE EXTENSION pgcrypto WITH SCHEMA extensions;
PLATFORM
if [[ "${1:-}" == "--pro" ]]; then
  localenv "$node" pro.mjs "$cluster"
else
  localenv "$node" free-nueva.mjs "$cluster"
fi
