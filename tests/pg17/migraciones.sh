# Only in the private PG17 instance created by run.sh.
psql=("$bin/psql" -X -q -v ON_ERROR_STOP=1)
"${psql[@]}" -c 'CREATE TABLE public.lab_versions(version text PRIMARY KEY, up_sha text, down_sha text)'
apply() {
  local version="$1" up="$2" down="$3" file="$4"
  "${psql[@]}" -v version="$version" -v up="$up" -v down="$down" -v migration="$file" <<'SQL'
BEGIN;
LOCK TABLE public.lab_versions IN EXCLUSIVE MODE;
SELECT NOT EXISTS (SELECT FROM public.lab_versions WHERE version=:'version') AS fresh,
       NOT EXISTS (SELECT FROM public.lab_versions WHERE version=:'version'
          AND (up_sha<>:'up' OR down_sha<>:'down')) AS compatible \gset
\if :compatible
\else
  SELECT 1/0;
\endif
\if :fresh
  \i :migration
  INSERT INTO public.lab_versions VALUES (:'version', :'up', :'down');
\endif
COMMIT;
SQL
}
printf 'CREATE TABLE public.lab_partial(id int);\nSELECT 1/0;\n' > "$root/failure.sql"
if apply partial a b "$root/failure.sql" 2>"$root/expected-error"; then exit 1; fi
grep -q 'division by zero' "$root/expected-error"
test "$("${psql[@]}" -Atc "SELECT to_regclass('public.lab_partial') IS NULL AND NOT EXISTS (SELECT FROM public.lab_versions)")" = t
printf 'CREATE TABLE public.lab_once(id int);\n' > "$root/once.sql"
apply once a b "$root/once.sql"
apply once a b "$root/once.sql"
if apply once c b "$root/once.sql" 2>"$root/expected-error"; then exit 1; fi
grep -q 'division by zero' "$root/expected-error"
test "$("${psql[@]}" -Atc "SELECT count(*) FROM public.lab_versions WHERE version='once' AND up_sha='a'")" = 1
"${psql[@]}" -c "DROP TABLE public.lab_once; DELETE FROM public.lab_versions WHERE version='once'"
echo 'PG17: fallo revertido, replay sin DDL y deriva rechazada'

# The CI gate validates the ordered manifest before this isolated simulation.
shopt -s nullglob
files=(../../db/migrations/[0-9]*_*.sql)
versions=()
schema() {
  "$bin/pg_dump" --schema-only --no-comments | sed '/^\\restrict /d; /^\\unrestrict /d' | sha256sum
}
initial="$(schema)"
for file in "${files[@]}"; do
  [[ "$file" != *.down.sql ]] || continue
  version="$(basename "$file" .sql)"
  up="$(sha256sum "$file" | cut -d' ' -f1)"
  down="$(sha256sum "${file%.sql}.down.sql" | cut -d' ' -f1)"
  apply "$version" "$up" "$down" "$file"
  apply "$version" "$up" "$down" "$file"
  versions+=("$version")
done
test "$("${psql[@]}" -Atc 'SELECT count(*) FROM public.lab_versions')" = "${#versions[@]}"
for ((i=${#versions[@]}-1; i>=0; i--)); do
  version="${versions[i]}"
  "${psql[@]}" -v version="$version" -v migration="../../db/migrations/$version.down.sql" <<'SQL'
BEGIN;
\i :migration
DELETE FROM public.lab_versions WHERE version=:'version';
COMMIT;
SQL
done
test "$("${psql[@]}" -Atc 'SELECT count(*) FROM public.lab_versions')" = 0
test "$(schema)" = "$initial"
echo "PG17: versiones simuladas y revertidas ${#versions[@]}"
