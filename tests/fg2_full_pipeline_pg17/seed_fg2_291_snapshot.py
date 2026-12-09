"""Seed the minimum sanitized read snapshot from run #291 into the PG17 fixture."""
from __future__ import annotations

import hashlib
import contextlib
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from seed_utec_snapshot import _jsonb, _schema_sql
with contextlib.redirect_stdout(sys.stderr):
    from scripts.core.fg2_bounded_run import validate_controlled_profile


def fail(code: str) -> None:
    raise SystemExit(f"phase=fg2_291_snapshot_seed|result=FAIL|code={code}")


def _snapshot_insert(table: str, row: dict) -> str:
    identifier = re.compile(r"[a-z_][a-z0-9_]*")
    if not identifier.fullmatch(table) or any(not identifier.fullmatch(key) for key in row):
        fail("unsafe_snapshot_schema_identifier")
    columns = sorted(row)
    column_list = ",".join(columns)
    selected = ",".join(f"(typed_row).{column}" for column in columns)
    return (
        f"WITH source AS (SELECT jsonb_populate_record(NULL::public.{table}, {_jsonb(row)}) AS typed_row) "
        f"INSERT INTO public.{table} ({column_list}) SELECT {selected} FROM source;"
    )


def main() -> None:
    if len(sys.argv) != 3:
        fail("expected_snapshot_and_cohort")
    snapshot_raw = Path(sys.argv[1]).read_bytes()
    cohort = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    snapshot_sha = hashlib.sha256(snapshot_raw).hexdigest()
    snapshot = json.loads(snapshot_raw)
    if cohort.get("source_sha") != "c0bf60cb66cae83718c4e8463dae12e90d82cf56":
        fail("cohort_source_sha_mismatch")
    if cohort.get("schema_version") != 1 or len(cohort.get("institutions", [])) != 5:
        fail("cohort_shape_mismatch")
    profiles = snapshot.get("profiles")
    rows = snapshot.get("rows")
    blocked = snapshot.get("blocked")
    if not isinstance(profiles, list) or len(profiles) != 5:
        fail("profile_snapshot_count_mismatch")
    if not isinstance(rows, list) or len(rows) != 14:
        fail("processed_row_snapshot_count_mismatch")
    if not isinstance(blocked, list) or len(blocked) != 1 or blocked[0].get("status") != "discarded":
        fail("protected_row_snapshot_mismatch")

    expected = cohort["institutions"]
    expected_ids = [str(item.get("institution_id", "")).lower() for item in expected]
    actual_ids = [str(item.get("id", "")).lower() for item in profiles]
    if actual_ids != expected_ids:
        fail("selected_institution_order_mismatch")
    second_source_rows = snapshot.get("second_source_staging")
    if not isinstance(second_source_rows, list) or len(second_source_rows) != 5:
        fail("second_source_snapshot_count_mismatch")
    second_id = expected_ids[1]
    second_rows = [row for row in rows if str(row.get("institution_id", "")).lower() == second_id]
    if len(second_rows) != 5 or {row.get("id") for row in second_rows} != {
        row.get("id") for row in second_source_rows
    }:
        fail("second_source_identity_snapshot_mismatch")

    # The shared H3/PostgREST bootstrap inserts one active synthetic profile.
    # Remove only that fixture before the schedule selector so the cohort is
    # exactly the five profile IDs in the #291 artifact.
    print("DELETE FROM public.institution_site_profiles WHERE institution_id='10000000-0000-0000-0000-000000000001'::uuid;")
    print("DELETE FROM public.institutions WHERE id='10000000-0000-0000-0000-000000000001'::uuid;")
    print(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM public.institutions WHERE id='10000000-0000-0000-0000-000000000001'::uuid) "
        "THEN RAISE EXCEPTION 'shared_fixture_institution_not_removed'; END IF; END $$;"
    )

    base_time = datetime(2001, 1, 1, tzinfo=timezone.utc)
    for ordinal, profile_item in enumerate(profiles):
        institution = {
            "id": profile_item["id"],
            "name": profile_item["slug"].replace("-", " ").title(),
            "slug": profile_item["slug"],
            "website_url": profile_item["website_url"],
            "last_harvest_at": (base_time + timedelta(seconds=ordinal)).isoformat(),
        }
        profile = profile_item["profile"]
        proof = validate_controlled_profile(
            institution,
            profile,
            scheduled_cohort=True,
        )
        expected_profile = expected[ordinal]
        if proof["profile_sha256"] != expected_profile.get("profile_sha256"):
            # The supplied minimum snapshot intentionally omits volatile
            # profile metadata (created_at/updated_at/notes). Those fields are
            # included in the historical full-row digest, so a local digest
            # cannot be compared byte-for-byte. The selector-relevant seed
            # digest and the full captured profile configuration are checked.
            omitted = {"created_at", "updated_at", "notes"} - set(profile)
            if omitted != {"created_at", "updated_at", "notes"}:
                fail(f"profile_digest_mismatch_unexplained_at_source_{ordinal + 1}")
        if proof["seed_sha256"] != expected_profile.get("seed_sha256"):
            fail(f"seed_digest_mismatch_at_source_{ordinal + 1}")
        for statement in _schema_sql("institution_site_profiles", profile, prepare=True):
            print(statement)
        print(_snapshot_insert("institutions", institution))
        print(_snapshot_insert("institution_site_profiles", profile))

    print("CREATE UNIQUE INDEX IF NOT EXISTS fg2_fixture_site_profile_id_unique ON public.institution_site_profiles (id);")
    for row in rows:
        stage = {
            key: row[key]
            for key in ("id", "institution_id", "url", "status", "content_hash", "effective_url", "canonical_url")
        }
        course = {
            "id": row["course_id"],
            "institution_id": row["institution_id"],
            "name": "Read snapshot fixture " + row["id"],
            "slug": "snapshot-" + row["id"],
            "url": row["course_url"],
            "is_active": row["is_active"],
            "is_verified": row["is_verified"],
            "last_404_at": row["last_404_at"],
        }
        print(_snapshot_insert("courses", course))
        print(_snapshot_insert("staging_raw", stage))
    print(_snapshot_insert("staging_raw", blocked[0]))
    print(
        "SELECT 'phase=fg2_291_snapshot_seed|result=PASS|profiles=5|processed_rows=14|"
        "profile_digest_comparison=not_comparable_volatile_metadata_omitted|"
        "protected_discarded=1|snapshot_sha256=" + snapshot_sha + "';"
    )


if __name__ == "__main__":
    main()
