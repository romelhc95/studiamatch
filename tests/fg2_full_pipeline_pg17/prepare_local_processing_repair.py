"""Prepare the reviewed status-only repair for a disposable PG17 replay.

This helper never opens a database connection. The caller feeds its SQL only
to the named local Docker PG17 container in run_current_snapshot_selector.sh.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path


EXPECTED_SQL_SHA256 = "789f175fa330c193f7af137e86cf837da474e62aa75effb8bf2d706923ddc5c6"
EXPECTED_SOURCE_SNAPSHOT_SHA256 = "3ac7b3f2cff1c58d5093d924eb10b7da4dd208efa326cc4cebbeee6895d5a159"
PROCESSING_IDS = {
    "0abf1760-418e-470a-9c82-819b6e8d8e5f",
    "1267f399-30d2-4163-9868-6d43fab6cd9f",
    "9ed44374-bfe3-45d3-a5d0-e5ea9e2af8a5",
    "d1292660-9d84-46ac-8d3c-00d4d7f69b0b",
    "ec7441d5-a85d-4173-acdc-6b760e87236b",
}
IGNORED_ALIAS_ID = "da8b22a4-78c2-479f-8438-e7a7651e583f"


def fail(code: str) -> None:
    raise SystemExit(f"phase=fg2_local_processing_repair|result=FAIL|code={code}")


def _read_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        fail("baseline_invalid")
    if not isinstance(value, dict):
        fail("baseline_shape_invalid")
    return value


def _proposal_sql(proposal: Path) -> tuple[str, str]:
    try:
        text = proposal.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        fail("approved_local_proposal_missing")
    match = re.search(r"## SQL exacto propuesto\s*\n\s*```sql\n(.*?)\n```", text, re.S)
    if not match:
        fail("proposal_sql_block_missing")
    sql = match.group(1) + "\n"
    digest = hashlib.sha256(sql.encode("utf-8")).hexdigest()
    if digest != EXPECTED_SQL_SHA256:
        fail("proposal_sql_digest_drift")
    return sql, digest


def _write_private_new(path: Path, payload: dict) -> None:
    encoded = (json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n").encode()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        fail("output_already_exists")
    with os.fdopen(fd, "wb") as handle:
        handle.write(encoded)
        handle.flush()
        os.fsync(handle.fileno())


def prepare(proposal: Path, baseline_path: Path, sql_out: Path) -> None:
    sql_text, digest = _proposal_sql(proposal)
    sql = sql_text.encode("utf-8")
    if "LOCK TABLE public.staging_raw IN SHARE ROW EXCLUSIVE MODE" not in sql_text:
        fail("proposal_lock_missing")
    if "SET status = 'discovered'" not in sql_text or "status = 'processing'" not in sql_text:
        fail("proposal_is_not_processing_to_discovered")
    if "row_image - 'status'" not in sql_text or "changed_rows" not in sql_text:
        fail("proposal_acceptance_guards_missing")
    if re.search(r"https?://|SUPABASE_URL|service_role|Authorization\s*[:=]", sql_text, re.I):
        fail("remote_target_or_credential_marker_in_sql")

    baseline = _read_json(baseline_path)
    rows = baseline.get("protected_staging_rows")
    if baseline.get("schema_version") != 1 or not isinstance(rows, list):
        fail("protected_baseline_invalid")
    indexed = {str(row.get("id", "")).lower(): row for row in rows if isinstance(row, dict)}
    if len(indexed) != len(rows) or set(indexed) != PROCESSING_IDS | {IGNORED_ALIAS_ID}:
        fail("protected_baseline_identity_drift")
    if baseline.get("expected_count") != 6:
        fail("protected_baseline_count_drift")
    if any(indexed[staging_id].get("status") != "processing" for staging_id in PROCESSING_IDS):
        fail("processing_row_precondition_drift")
    try:
        fd = os.open(sql_out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        fail("sql_output_already_exists")
    with os.fdopen(fd, "wb") as handle:
        handle.write(sql)
        handle.flush()
        os.fsync(handle.fileno())
    print(f"phase=fg2_local_processing_repair|result=PREPARED|scope=disposable_pg17_only|rows=5|sql_sha256={digest}|baseline_rows=6")


def prepare_trial_readiness_snapshot(proposal: Path, source_path: Path, output_path: Path) -> None:
    """Model only the reviewed status transition on a copied snapshot.

    This is an offline preflight input, not a write to Pro or to the source
    snapshot. It accepts only the exact five reviewed rows and changes only
    their status in the derived PG17 trial state.
    """
    sql, sql_digest = _proposal_sql(proposal)
    values = re.search(
        r"INSERT INTO fg2_processing_expected VALUES\s*(.*?);",
        sql,
        re.S,
    )
    if not values:
        fail("proposal_expected_rows_missing")
    expected_rows = re.findall(
        r"\('([0-9a-f-]{36})','([0-9a-f-]{36})','([0-9a-f]{64})',(\d+),'([0-9a-f]{32})'\)",
        values.group(1),
    )
    if len(expected_rows) != 5 or {row[0] for row in expected_rows} != PROCESSING_IDS:
        fail("proposal_expected_rows_drift")

    source_bytes = source_path.read_bytes()
    if hashlib.sha256(source_bytes).hexdigest() != EXPECTED_SOURCE_SNAPSHOT_SHA256:
        fail("readiness_snapshot_sha256_mismatch")
    source = _read_json(source_path)
    if source.get("main_sha") != "c0bf60cb66cae83718c4e8463dae12e90d82cf56":
        fail("readiness_snapshot_main_mismatch")
    staging = source.get("staging")
    cleansed = source.get("cleansed")
    if not isinstance(staging, list) or not isinstance(cleansed, list):
        fail("readiness_snapshot_staging_shape_invalid")
    by_id = {str(row.get("id", "")).lower(): row for row in staging if isinstance(row, dict)}
    if len(by_id) != len(staging) or not PROCESSING_IDS.issubset(by_id):
        fail("readiness_processing_identity_drift")

    original_rows = json.loads(json.dumps(by_id, sort_keys=True))
    for staging_id, institution_id, content_hash, url_len, url_md5 in expected_rows:
        row = by_id[staging_id]
        effective = row.get("effective_url")
        if (
            str(row.get("institution_id", "")).lower() != institution_id
            or row.get("status") != "processing"
            or row.get("content_hash") != content_hash
            or not isinstance(row.get("url"), str)
            or len(row["url"]) != int(url_len)
            or hashlib.md5(row["url"].encode("utf-8")).hexdigest() != url_md5
            or row.get("canonical_url") not in (None, "")
            or not isinstance(effective, str)
            or hashlib.md5(effective.encode("utf-8")).hexdigest() != url_md5
            or any(str(child.get("staging_id", "")).lower() == staging_id for child in cleansed if isinstance(child, dict))
        ):
            fail("readiness_processing_row_drift")
        row["status"] = "discovered"

    for staging_id in PROCESSING_IDS:
        before = original_rows[staging_id]
        after = by_id[staging_id]
        if before.get("status") != "processing" or after.get("status") != "discovered":
            fail("readiness_status_transition_invalid")
        if {key: value for key, value in before.items() if key != "status"} != {
            key: value for key, value in after.items() if key != "status"
        }:
            fail("readiness_non_status_field_changed")

    source["local_trial_status_repair"] = {
        "scope": "disposable_pg17_only",
        "sql_sha256": sql_digest,
        "changed_columns": ["status"],
        "rows": sorted(PROCESSING_IDS),
    }
    # Keep the selector bound to the immutable source snapshot while making
    # the locally repaired trial state independently hashable.
    source["source_snapshot_sha256"] = hashlib.sha256(source_bytes).hexdigest()
    encoded = (json.dumps(source, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
    try:
        fd = os.open(output_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        fail("readiness_snapshot_output_already_exists")
    with os.fdopen(fd, "wb") as handle:
        handle.write(encoded)
        handle.flush()
        os.fsync(handle.fileno())
    print(
        "phase=fg2_processing_readiness_snapshot|result=PASS|scope=disposable_pg17_only"
        f"|rows=5|changed_columns=status|sql_sha256={sql_digest}"
        f"|snapshot_sha256={hashlib.sha256(encoded).hexdigest()}"
    )


def prepare_redacted_payload_fixture(path: Path) -> None:
    ids = ",\n    ".join("'" + value + "'::uuid" for value in sorted(PROCESSING_IDS))
    sql = f"""BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '20s';
LOCK TABLE public.staging_raw IN SHARE ROW EXCLUSIVE MODE;
DO $$
DECLARE changed_rows integer;
BEGIN
  IF (SELECT count(*) FROM public.staging_raw s
      WHERE s.id IN ({ids}) AND s.status = 'processing'
        AND coalesce(char_length(s.raw_html), 0) = 0
        AND coalesce(char_length(s.raw_name), 0) = 0
        AND NOT EXISTS (SELECT 1 FROM public.cleansed_programs c WHERE c.staging_id = s.id)
     ) <> 5 THEN
    RAISE EXCEPTION 'fixture payload placeholder precondition mismatch';
  END IF;
  UPDATE public.staging_raw s
  SET raw_html = repeat('R', 50000),
      raw_name = '[redacted fixture: observed nonempty in read-only Pro metadata]'
  WHERE s.id IN ({ids}) AND s.status = 'processing'
    AND coalesce(char_length(s.raw_html), 0) = 0
    AND coalesce(char_length(s.raw_name), 0) = 0
    AND NOT EXISTS (SELECT 1 FROM public.cleansed_programs c WHERE c.staging_id = s.id);
  GET DIAGNOSTICS changed_rows = ROW_COUNT;
  IF changed_rows <> 5 THEN
    RAISE EXCEPTION 'fixture payload placeholder row count mismatch';
  END IF;
END $$;
SELECT count(*) FROM public.staging_raw
WHERE id IN ({ids}) AND status = 'processing'
  AND char_length(raw_html) = 50000
  AND raw_name = '[redacted fixture: observed nonempty in read-only Pro metadata]';
COMMIT;
""".encode("utf-8")
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        fail("payload_fixture_sql_already_exists")
    with os.fdopen(fd, "wb") as handle:
        handle.write(sql)
        handle.flush()
        os.fsync(handle.fileno())
    print("phase=fg2_local_payload_fixture|result=PREPARED|scope=disposable_pg17_only|rows=5|raw_html_length=50000|raw_name=redacted_presence_marker")


def finalize(baseline_path: Path, result_path: Path, output_path: Path) -> None:
    try:
        result_text = result_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        fail("local_dml_result_missing")
    if "5|5" not in result_text.splitlines():
        fail("local_dml_changed_rows_not_five")
    baseline = _read_json(baseline_path)
    rows = baseline.get("protected_staging_rows")
    if not isinstance(rows, list):
        fail("protected_baseline_invalid")
    indexed = {str(row.get("id", "")).lower(): row for row in rows if isinstance(row, dict)}
    if len(indexed) != len(rows) or set(indexed) != PROCESSING_IDS | {IGNORED_ALIAS_ID}:
        fail("protected_baseline_identity_drift_after_dml")
    if any(indexed[staging_id].get("status") != "processing" for staging_id in PROCESSING_IDS):
        fail("pre_dml_protected_baseline_changed")
    remaining = [row for row in rows if str(row.get("id", "")).lower() not in PROCESSING_IDS]
    if len(remaining) != 1 or str(remaining[0].get("id", "")).lower() != IGNORED_ALIAS_ID:
        fail("unexpected_protected_rows_remain")
    output = {"schema_version": 1, "expected_count": 1, "protected_staging_rows": remaining}
    _write_private_new(output_path, output)
    print("phase=fg2_local_processing_repair|result=PASS|scope=disposable_pg17_only|changed_rows=5|verified_discovered_rows=5|other_columns_unchanged=true|descendants=0|ignored_alias_still_protected=1")


def verify_retry(result_path: Path) -> None:
    try:
        rows = result_path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        fail("local_dml_retry_result_missing")
    if "0|5" not in rows:
        fail("local_dml_retry_was_not_idempotent")
    print("phase=fg2_local_processing_repair_retry|result=PASS|scope=disposable_pg17_only|changed_rows=0|verified_discovered_rows=5")


def main() -> int:
    if len(sys.argv) == 5 and sys.argv[1] == "prepare-trial-readiness":
        prepare_trial_readiness_snapshot(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
        return 0
    if len(sys.argv) == 6 and sys.argv[1] == "prepare":
        prepare(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
        prepare_redacted_payload_fixture(Path(sys.argv[5]))
        return 0
    if len(sys.argv) == 5 and sys.argv[1] == "finalize":
        finalize(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
        return 0
    if len(sys.argv) == 3 and sys.argv[1] == "verify-retry":
        verify_retry(Path(sys.argv[2]))
        return 0
    fail("usage_invalid")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
