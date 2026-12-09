"""Read-only, manifest-bound postflight for current-snapshot scheduled harvests."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

from scripts.shared.db_client import get_db_client
from fg2_291_lineage import validate_harvest_transition, validate_protected_staging_bindings


STAGING_COLUMNS = (
    "id,institution_id,url,status,content_hash,canonical_url,effective_url,last_harvested_at"
)


def fail(code: str) -> None:
    raise SystemExit(f"phase=fg2_current_staging_postflight|result=FAIL|code={code}")


def _read_json(path: str) -> dict:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        fail("input_json_invalid")
    if not isinstance(value, dict):
        fail("input_json_shape_invalid")
    return value


def _write_private_json(path: str, payload: dict) -> str:
    destination = Path(path)
    encoded = (json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        fail("baseline_output_already_exists")
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        try:
            destination.unlink()
        except FileNotFoundError:
            pass
        raise
    return hashlib.sha256(encoded).hexdigest()


def _current_staging_rows() -> list[dict]:
    try:
        rows = get_db_client().select_all_pipeline_raise(
            "staging_raw", columns=STAGING_COLUMNS, batch_size=500, order="id.asc"
        )
    except Exception:
        fail("complete_staging_read_failed")
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        fail("complete_staging_read_shape_invalid")
    return rows


def main() -> int:
    if len(sys.argv) < 3:
        fail("expected_mode_and_arguments")
    mode = sys.argv[1]
    if mode == "capture" and len(sys.argv) == 3:
        rows = _current_staging_rows()
        if len({str(row.get("id", "")).lower() for row in rows}) != len(rows):
            fail("staging_baseline_identity_duplicate_or_missing")
        digest = _write_private_json(sys.argv[2], {"schema_version": 1, "staging_rows": rows})
        print(
            "phase=fg2_current_staging_postflight|result=PASS|mode=capture"
            + f"|rows={len(rows)}|sha256={digest}|read_only=true"
        )
        return 0

    if mode == "verify-harvest" and len(sys.argv) == 5:
        baseline = _read_json(sys.argv[2])
        protected = _read_json(sys.argv[3])
        manifest = _read_json(sys.argv[4])
        baseline_rows = baseline.get("staging_rows")
        protected_rows = protected.get("protected_staging_rows")
        protected_count = protected.get("expected_count")
        if (
            baseline.get("schema_version") != 1
            or not isinstance(baseline_rows, list)
            or not isinstance(protected_rows, list)
            or isinstance(protected_count, bool)
            or not isinstance(protected_count, int)
            or protected_count != len(protected_rows)
        ):
            fail("staging_baseline_shape_invalid")
        current_rows = _current_staging_rows()
        errors = validate_harvest_transition(
            baseline_rows, current_rows, manifest, protected_rows
        )
        if errors:
            fail(errors[0])
        processed_refreshes = sum(
            1 for row in manifest.get("entries", [])
            if isinstance(row, dict) and row.get("kind") == "refresh_existing"
        )
        print(
            "phase=fg2_current_staging_postflight|result=PASS|mode=harvest"
            + f"|baseline_rows={len(baseline_rows)}|current_rows={len(current_rows)}"
            + f"|manifest_entries={len(manifest.get('entries', []))}"
            + f"|protected_rows={len(protected_rows)}|refresh_entries={processed_refreshes}"
            + "|protected_bindings_unchanged=true|read_only=true"
        )
        return 0

    if mode == "verify-protected" and len(sys.argv) == 3:
        baseline = _read_json(sys.argv[2])
        protected = baseline.get("protected_staging_rows")
        protected_count = baseline.get("expected_count")
        if not isinstance(protected, list):
            fail("protected_baseline_shape_invalid")
        if (
            isinstance(protected_count, bool)
            or not isinstance(protected_count, int)
            or protected_count != len(protected)
        ):
            fail("protected_baseline_count_invalid")
        current_rows = _current_staging_rows()
        errors = validate_protected_staging_bindings(
            protected, current_rows, expected_count=protected_count
        )
        if errors:
            fail(errors[0])
        print(
            "phase=fg2_current_staging_postflight|result=PASS|mode=protected"
            + f"|protected_rows={len(protected)}|unchanged=true|read_only=true"
        )
        return 0

    fail("mode_or_argument_count_invalid")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
