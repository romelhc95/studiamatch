"""Emit SQL to seed only the UTEC rows captured in the approved read snapshot."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import sys
from pathlib import Path


SNAPSHOT_SHA256 = "a879b117a4e851ee3f961aea934a582835d018feb3bcb28845168e5b055baf53"
SOURCE_SHA = "2ddcfe13830e6d16252e35a03a8866587944e65e"
INSTITUTION_ID = "50d8779c-54fd-437e-b941-e817e202e60c"
PROFILE_ID = "e9fceda5-9a87-46f5-afb7-c63cf9d4b2b8"
ROWS = {
    "792b1600-9939-4cf3-95fd-5056d8f5d99c": {
        "status": "discovered",
        "url": "https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-inteligencia-artificial",
        "content_hash": "f05f5beb61a19d62b65c25530d4eda59ddfce2b8e8ba26c593203fd5a8d963ce",
        "effective_url": "https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-inteligencia-artificial",
        "canonical_url": "https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-inteligencia-artificial",
    },
    "a1d10e6a-0058-4798-82ba-9cf86e0b5077": {
        "status": "discarded",
        "url": "https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-e-inteligencia-artificial",
        "content_hash": "4ffc587dc49a2789acde46fdba984b698508f82ef49b49ba4580b75bd984427c",
        "effective_url": "https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-e-inteligencia-artificial",
        "canonical_url": "https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-e-inteligencia-artificial",
    },
}


def _jsonb(value: dict) -> str:
    encoded = base64.b64encode(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).decode("ascii")
    return f"convert_from(decode('{encoded}','base64'),'UTF8')::jsonb"


def _insert(table: str, row: dict) -> str:
    identifier = r"[a-z][a-z0-9_]{0,62}"
    if not re.fullmatch(identifier, table) or any(not re.fullmatch(identifier, key) for key in row):
        raise SystemExit("phase=utec_snapshot_seed|result=FAIL|code=unsafe_schema_identifier")
    columns = sorted(row)
    selected = ",".join(f"(typed_row).{column}" for column in columns)
    column_list = ",".join(columns)
    return (
        f"WITH source AS (SELECT jsonb_populate_record(NULL::public.{table}, {_jsonb(row)}) AS typed_row) "
        f"INSERT INTO public.{table} ({column_list}) SELECT {selected} FROM source;"
    )


def _profile_column_type(name: str, value: object) -> str:
    """Map the captured production profile shape onto the reduced PG fixture."""
    if name in {"id", "institution_id"}:
        return "uuid"
    if name.endswith("_at"):
        return "timestamptz"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, (dict, list)):
        return "jsonb"
    if isinstance(value, str):
        return "text"
    null_types = {
        "catalog_link_selector": "text",
        "duration_regex": "text",
        "price_regex": "text",
        "warmup_url": "text",
        "sitemap_url": "text",
    }
    if value is None and name in null_types:
        return null_types[name]
    raise SystemExit(f"phase=utec_snapshot_seed|result=FAIL|code=unknown_profile_column_type:{name}")


def _schema_sql(table: str, row: dict, *, prepare: bool) -> list[str]:
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", table):
        raise SystemExit("phase=utec_snapshot_seed|result=FAIL|code=unsafe_schema_identifier")
    typed = [(name, _profile_column_type(name, value)) for name, value in sorted(row.items())]
    values = ",".join(
        f"('{name}','{'timestamp with time zone' if kind == 'timestamptz' else kind}')"
        for name, kind in typed
    )
    report = [
        "SELECT 'phase=utec_snapshot_fixture_schema|table=" + table + "|missing_before=' || "
        "coalesce(string_agg(expected.column_name, ',' ORDER BY expected.column_name), 'none') "
        "FROM (VALUES " + values + ") AS expected(column_name, expected_type) "
        "LEFT JOIN information_schema.columns actual ON actual.table_schema='public' "
        "AND actual.table_name='" + table + "' AND actual.column_name=expected.column_name "
        "WHERE actual.column_name IS NULL;",
        "SELECT 'phase=utec_snapshot_fixture_schema|table=" + table + "|wrong_type_before=' || "
        "coalesce(string_agg(expected.column_name || ':' || expected.expected_type || '!=' || actual.data_type, ',' ORDER BY expected.column_name), 'none') "
        "FROM (VALUES " + values + ") AS expected(column_name, expected_type) "
        "JOIN information_schema.columns actual ON actual.table_schema='public' "
        "AND actual.table_name='" + table + "' AND actual.column_name=expected.column_name "
        "WHERE actual.data_type <> expected.expected_type;",
    ]
    if prepare:
        report.extend(
            "ALTER TABLE public." + table + f" ADD COLUMN IF NOT EXISTS {name} {kind};"
            for name, kind in typed
        )
    report.extend([
        "DO $$ DECLARE missing_count integer; mismatch_count integer; BEGIN "
        "SELECT count(*) INTO missing_count FROM (VALUES " + values + ") AS expected(column_name, expected_type) "
        "LEFT JOIN information_schema.columns actual ON actual.table_schema='public' "
        "AND actual.table_name='" + table + "' AND actual.column_name=expected.column_name "
        "WHERE actual.column_name IS NULL; "
        "SELECT count(*) INTO mismatch_count FROM (VALUES " + values + ") AS expected(column_name, expected_type) "
        "JOIN information_schema.columns actual ON actual.table_schema='public' "
        "AND actual.table_name='" + table + "' AND actual.column_name=expected.column_name "
        "WHERE actual.data_type <> expected.expected_type; "
        "IF missing_count <> 0 OR mismatch_count <> 0 THEN "
        "RAISE EXCEPTION 'snapshot_fixture_schema_mismatch_table_%_missing_%_wrong_type_%', '" + table + "', missing_count, mismatch_count; "
        "END IF; END $$;",
        "SELECT 'phase=utec_snapshot_fixture_schema|table=" + table + "|result=PASS|snapshot_fields=" + str(len(typed)) + "|types=exact';",
    ])
    return report


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("phase=utec_snapshot_seed|result=FAIL|code=missing_snapshot")
    path = Path(sys.argv[1])
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != SNAPSHOT_SHA256:
        raise SystemExit("phase=utec_snapshot_seed|result=FAIL|code=snapshot_digest_mismatch")
    snapshot = json.loads(raw)
    if snapshot.get("source_sha") != SOURCE_SHA or snapshot.get("read_only") is not True:
        raise SystemExit("phase=utec_snapshot_seed|result=FAIL|code=snapshot_binding_mismatch")

    institutions = [row for row in snapshot["institutions"] if row.get("id") == INSTITUTION_ID]
    profiles = [row for row in snapshot["profiles"] if row.get("institution_id") == INSTITUTION_ID]
    staging = [row for row in snapshot["staging_selected_institutions"] if row.get("id") in ROWS]
    if len(institutions) != 1 or len(profiles) != 1 or len(staging) != 2:
        raise SystemExit("phase=utec_snapshot_seed|result=FAIL|code=snapshot_row_count_mismatch")
    if profiles[0].get("id") != PROFILE_ID:
        raise SystemExit("phase=utec_snapshot_seed|result=FAIL|code=profile_id_mismatch")
    for row in staging:
        expected = ROWS[row["id"]]
        if row.get("institution_id") != INSTITUTION_ID or any(row.get(key) != value for key, value in expected.items()):
            raise SystemExit("phase=utec_snapshot_seed|result=FAIL|code=staging_identity_mismatch")

    # Compare the complete snapshot projection with the live PG fixture schema
    # before any INSERT. Missing fields are declared with snapshot-derived
    # types, then every column/type is asserted before jsonb record projection.
    for statement in _schema_sql("institutions", institutions[0], prepare=True):
        print(statement)
    for statement in _schema_sql("institution_site_profiles", profiles[0], prepare=True):
        print(statement)
    for row in sorted(staging, key=lambda value: value["id"]):
        for statement in _schema_sql("staging_raw", row, prepare=True):
            print(statement)
    print(
        "CREATE UNIQUE INDEX IF NOT EXISTS fg2_fixture_site_profile_id_unique "
        "ON public.institution_site_profiles (id);"
    )
    print("DO $$ BEGIN IF EXISTS (SELECT 1 FROM public.institutions WHERE id='" + INSTITUTION_ID + "'::uuid) THEN RAISE EXCEPTION 'utec_fixture_already_seeded'; END IF; END $$;")
    institution = institutions[0]
    print(_insert("institutions", institution))
    print(_insert("institution_site_profiles", profiles[0]))
    for row in sorted(staging, key=lambda value: value["id"]):
        print(_insert("staging_raw", row))
    print("SELECT 'phase=utec_snapshot_seed|result=PASS|source=read_snapshot|rows=2|snapshot_sha256=" + digest + "';")


if __name__ == "__main__":
    main()
