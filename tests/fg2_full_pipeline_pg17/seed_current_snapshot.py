"""Emit SQL to load a sanitized, read-only Pro snapshot into an isolated PG17 fixture."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from collections import Counter
from pathlib import Path

from seed_utec_snapshot import _insert


PROFILE_FIXTURE_TIMESTAMP = "2000-01-01T00:00:00+00:00"
PROFILE_FIXTURE_METADATA = {
    "created_at": {
        "data_type": "timestamp with time zone",
        "is_nullable": "YES",
        "column_default": "now()",
    },
    "updated_at": {
        "data_type": "timestamp with time zone",
        "is_nullable": "YES",
        "column_default": "now()",
    },
    "notes": {"data_type": "text", "is_nullable": "YES", "column_default": None},
    "diagnostic_status": {
        "data_type": "text",
        "is_nullable": "NO",
        "column_default": "'not_requested'::text",
    },
    "diagnostic_observed": {
        "data_type": "jsonb",
        "is_nullable": "NO",
        "column_default": "'{}'::jsonb",
    },
    "diagnostic_suggested": {
        "data_type": "jsonb",
        "is_nullable": "NO",
        "column_default": "'{}'::jsonb",
    },
    "diagnostic_provenance": {
        "data_type": "jsonb",
        "is_nullable": "NO",
        "column_default": "'{}'::jsonb",
    },
}
PROFILE_FIXTURE_VALUES = {
    "created_at": PROFILE_FIXTURE_TIMESTAMP,
    "updated_at": PROFILE_FIXTURE_TIMESTAMP,
    "notes": None,
    "diagnostic_status": "not_requested",
    "diagnostic_observed": {},
    "diagnostic_suggested": {},
    "diagnostic_provenance": {},
}


def fail(code: str) -> None:
    print(f"phase=fg2_current_snapshot_seed|result=FAIL|code={code}", file=sys.stderr)
    raise SystemExit(2)


def build_profile_fixture(
    profile: dict,
    schema_columns: dict[str, dict],
) -> tuple[dict, dict]:
    """Fill only the seven snapshot-omitted profile fields as explicit local fixture values.

    The production profile has 49 columns while the sanitized source snapshot
    captures 42. This helper rejects any schema change or partial capture rather
    than silently relying on PostgreSQL defaults (notably volatile ``now()``).
    """
    if not isinstance(profile, dict) or not isinstance(schema_columns, dict):
        raise ValueError("profile_or_schema_shape_invalid")
    profile_fields = set(profile)
    schema_fields = set(schema_columns)
    if not profile_fields or profile_fields - schema_fields:
        raise ValueError("unknown_or_unclassified_snapshot_profile_column")
    missing = schema_fields - profile_fields
    fixture_fields = set(PROFILE_FIXTURE_METADATA)
    if missing != fixture_fields:
        raise ValueError("partial_or_unclassified_fixture_profile_metadata")

    for name, expected in PROFILE_FIXTURE_METADATA.items():
        descriptor = schema_columns.get(name)
        if not isinstance(descriptor, dict) or any(
            key not in descriptor for key in ("data_type", "is_nullable", "column_default")
        ):
            raise ValueError("incomplete_profile_schema_metadata")
        if any(descriptor[key] != value for key, value in expected.items()):
            raise ValueError("fixture_profile_schema_contract_drift")
    for name in profile_fields:
        descriptor = schema_columns[name]
        if not isinstance(descriptor, dict) or any(
            key not in descriptor for key in ("data_type", "is_nullable", "column_default")
        ):
            raise ValueError("incomplete_profile_schema_metadata")

    fixture = dict(profile)
    fixture.update(PROFILE_FIXTURE_VALUES)
    provenance = {
        "source": "sanitized_read_only_snapshot_plus_explicit_local_fixture_metadata",
        "fixture_only": True,
        "captured_snapshot_fields": sorted(profile_fields),
        "fixture_added_fields": sorted(fixture_fields),
        "fixture_values": dict(PROFILE_FIXTURE_VALUES),
    }
    return fixture, provenance


def _profile_schema_columns(schema: dict) -> dict[str, dict]:
    if schema.get("project_ref") != "xwhtiqmboljkshrtviyw":
        raise ValueError("profile_schema_project_mismatch")
    rows = [
        row for row in schema.get("tables", [])
        if isinstance(row, dict) and row.get("table_name") == "institution_site_profiles"
    ]
    columns: dict[str, dict] = {}
    for row in rows:
        name = row.get("column_name")
        if not isinstance(name, str) or not name or name in columns:
            raise ValueError("profile_schema_column_identity_invalid")
        columns[name] = row
    if len(columns) != 49:
        raise ValueError("profile_schema_column_count_drift")
    return columns


def _write_provenance(path: Path, *, snapshot_sha: str, schema_sha: str, rows: list[dict]) -> None:
    document = {
        "schema_version": 1,
        "fixture_only": True,
        "source_snapshot_sha256": snapshot_sha,
        "source_schema_sha256": schema_sha,
        "profile_rows": rows,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)


def main() -> None:
    if len(sys.argv) != 6:
        fail("expected_snapshot_sha_schema_sha_and_provenance_path")
    path = Path(sys.argv[1])
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != sys.argv[2].lower():
        fail("snapshot_sha256_mismatch")
    snapshot = json.loads(raw)
    schema_path = Path(sys.argv[3])
    schema_raw = schema_path.read_bytes()
    schema_digest = hashlib.sha256(schema_raw).hexdigest()
    if schema_digest != sys.argv[4].lower():
        fail("profile_schema_sha256_mismatch")
    try:
        schema = json.loads(schema_raw)
        schema_columns = _profile_schema_columns(schema)
    except (ValueError, json.JSONDecodeError) as exc:
        fail(str(exc))
    if (
        snapshot.get("project_ref") != "xwhtiqmboljkshrtviyw"
        or snapshot.get("main_sha") != "c0bf60cb66cae83718c4e8463dae12e90d82cf56"
        or len(snapshot.get("institutions", [])) != 28
        or len(snapshot.get("staging", [])) != 1865
    ):
        fail("snapshot_scope_or_main_mismatch")

    profiles = snapshot["institutions"]
    staging = snapshot["staging"]
    profile_ids = [str(row.get("id", "")).lower() for row in profiles]
    stage_ids = [str(row.get("id", "")).lower() for row in staging]
    if not all(profile_ids) or len(set(profile_ids)) != len(profile_ids):
        fail("institution_identity_duplicate_or_missing")
    if not all(stage_ids) or len(set(stage_ids)) != len(stage_ids):
        fail("staging_identity_duplicate_or_missing")
    if any(str(row.get("institution_id", "")).lower() not in set(profile_ids) for row in staging):
        fail("staging_owner_outside_snapshot")
    stage_counts = Counter(str(row["institution_id"]).lower() for row in staging)
    if any(int(profile.get("staging_row_count", -1)) != stage_counts.get(profile["id"].lower(), 0) for profile in profiles):
        fail("staging_count_drift_from_profile_snapshot")
    if any(not isinstance(row.get("url"), str) or not row["url"] for row in staging):
        fail("staging_url_missing")

    course_ids = {str(row.get("id", "")).lower() for row in snapshot.get("courses", [])}
    clean_by_id = {str(row.get("id", "")).lower(): row for row in snapshot.get("cleansed", [])}
    enriched_by_clean = {str(row.get("cleansed_id", "")).lower(): row for row in snapshot.get("enriched", [])}
    if len(course_ids) != len(snapshot.get("courses", [])):
        fail("course_identity_duplicate_or_missing")
    if len(snapshot.get("editorial", [])) != len(course_ids):
        fail("editorial_course_row_count_mismatch")
    stage_by_id = {str(row.get("id", "")).lower(): row for row in staging}
    for clean in snapshot.get("cleansed", []):
        stage = stage_by_id.get(str(clean.get("staging_id", "")).lower())
        if not stage or str(stage.get("institution_id", "")).lower() != str(clean.get("institution_id", "")).lower():
            fail("cleansed_stage_owner_or_identity_mismatch")
        enriched = enriched_by_clean.get(str(clean.get("id", "")).lower())
        if not enriched or str(enriched.get("institution_id", "")).lower() != str(clean.get("institution_id", "")).lower():
            fail("enriched_clean_owner_or_identity_mismatch")
    if len(clean_by_id) != len(snapshot.get("cleansed", [])) or len(enriched_by_clean) != len(snapshot.get("enriched", [])):
        fail("pipeline_station_identity_duplicate_or_missing")

    # The fixture bootstrap contains one synthetic institution. Remove it, then
    # seed only the captured profile and staging universe; no rows are fabricated.
    print("DELETE FROM public.institutions WHERE slug='h3-synthetic';")
    for category in snapshot.get("categories", []):
        print(_insert("categories", category))
    fixture_profile_provenance = []
    for profile in profiles:
        institution = {
            key: profile[key]
            for key in ("id", "name", "slug", "website_url", "last_harvest_at")
        }
        site_profile = profile.get("profile")
        if not isinstance(site_profile, dict) or str(site_profile.get("institution_id", "")).lower() != profile["id"].lower():
            fail("site_profile_binding_mismatch")
        try:
            fixture_profile, provenance = build_profile_fixture(site_profile, schema_columns)
        except ValueError as exc:
            fail(str(exc))
        fixture_profile_provenance.append({
            "institution_id": profile["id"].lower(),
            "captured_snapshot_fields": provenance["captured_snapshot_fields"],
            "fixture_added_fields": provenance["fixture_added_fields"],
            "fixture_only": True,
        })
        print(_insert("institutions", institution))
        print(_insert("institution_site_profiles", fixture_profile))

    for row in staging:
        selected = {key: row[key] for key in (
            "id", "institution_id", "url", "status", "content_hash",
            "canonical_url", "effective_url", "last_harvested_at",
        ) if key in row}
        print(_insert("staging_raw", selected))
    for row in snapshot.get("cleansed", []):
        print(_insert("cleansed_programs", row))
    for row in snapshot.get("enriched", []):
        print(_insert("enriched_programs", row))
    for row in snapshot.get("courses", []):
        print(_insert("courses", row))
    for row in snapshot.get("editorial", []):
        print(_insert("course_editorial_state", row))

    expected_public = sorted(str(value).lower() for value in snapshot.get("public_course_ids", []))
    expected_public_sql = "ARRAY[" + ",".join("'" + value.replace("'", "''") + "'::uuid" for value in expected_public) + "]::uuid[]"
    if expected_public:
        cohort_values = ",".join(
            "('" + value.replace("'", "''") + "'::uuid, 'captured public membership from the read-only Pro snapshot')"
            for value in expected_public
        )
        print(
            "INSERT INTO private.h2_legacy_public_course_cohort(course_id, reason) VALUES "
            + cohort_values
            + " ON CONFLICT (course_id) DO NOTHING;"
        )
    print(
        "DO $$ DECLARE actual_ids uuid[]; missing_ids uuid[]; extra_ids uuid[]; expected_ids uuid[] := " + expected_public_sql + "; BEGIN "
        "SELECT coalesce(array_agg(id ORDER BY id), ARRAY[]::uuid[]) INTO actual_ids "
        "FROM public.courses_public_effective; "
        "SELECT coalesce(array_agg(value ORDER BY value), ARRAY[]::uuid[]) INTO missing_ids "
        "FROM unnest(expected_ids) AS value WHERE value <> ALL(actual_ids); "
        "SELECT coalesce(array_agg(value ORDER BY value), ARRAY[]::uuid[]) INTO extra_ids "
        "FROM unnest(actual_ids) AS value WHERE value <> ALL(expected_ids); "
        "IF cardinality(missing_ids) > 0 OR cardinality(extra_ids) > 0 THEN "
        "RAISE EXCEPTION 'snapshot_public_view_mismatch|missing=%|extra=%', missing_ids, extra_ids; "
        "END IF; END $$;"
    )
    print(
        "SELECT 'phase=fg2_current_snapshot_seed|result=PASS|profiles=" + str(len(profiles))
        + "|staging=" + str(len(staging)) + "|cleansed=" + str(len(snapshot.get('cleansed', [])))
        + "|enriched=" + str(len(snapshot.get('enriched', []))) + "|courses=" + str(len(course_ids))
        + "|editorial=" + str(len(snapshot.get('editorial', []))) + "|public=" + str(len(expected_public))
        + "|snapshot_sha256=" + digest + "|profile_fixture_metadata_fields=7|fixture_timestamp=2000-01-01T00:00:00+00:00';"
    )
    _write_provenance(
        Path(sys.argv[5]),
        snapshot_sha=digest,
        schema_sha=schema_digest,
        rows=fixture_profile_provenance,
    )


if __name__ == "__main__":
    main()
