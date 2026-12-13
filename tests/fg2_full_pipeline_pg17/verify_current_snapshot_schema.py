"""Compare only seeded snapshot columns with captured Pro and PG17 schemas."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from seed_current_snapshot import PROFILE_FIXTURE_METADATA


def required_snapshot_columns(snapshot: dict) -> dict[str, set[str]]:
    profiles = snapshot.get("institutions", [])
    result = {
        "categories": set().union(*(set(row) for row in snapshot.get("categories", []))),
        "institutions": {"id", "name", "slug", "website_url", "last_harvest_at"},
        "institution_site_profiles": set().union(
            *(set(row["profile"]) for row in profiles if isinstance(row.get("profile"), dict))
        ),
        "staging_raw": {
            key
            for row in snapshot.get("staging", [])
            for key in (
                "id", "institution_id", "url", "status", "content_hash",
                "canonical_url", "effective_url", "last_harvested_at",
            )
            if key in row
        },
    }
    for table, key in (
        ("cleansed_programs", "cleansed"),
        ("enriched_programs", "enriched"),
        ("courses", "courses"),
        ("course_editorial_state", "editorial"),
    ):
        result[table] = set().union(*(set(row) for row in snapshot.get(key, [])))
    return result


def _columns(schema: dict) -> dict[tuple[str, str], dict]:
    return {
        (str(row["table_name"]), str(row["column_name"])): row
        for row in schema.get("tables", [])
        if isinstance(row, dict) and row.get("table_name") and row.get("column_name")
    }


def compare_schema_contract(snapshot: dict, pro_schema: dict, fixture_schema: dict) -> list[str]:
    required = required_snapshot_columns(snapshot)
    required["institution_site_profiles"] |= set(PROFILE_FIXTURE_METADATA)
    pro = _columns(pro_schema)
    fixture = _columns(fixture_schema)
    issues: list[str] = []
    for table, columns in sorted(required.items()):
        for column in sorted(columns):
            key = (table, column)
            expected = pro.get(key)
            actual = fixture.get(key)
            if expected is None:
                issues.append(f"missing_pro_contract:{table}.{column}")
                continue
            if actual is None:
                issues.append(f"missing_fixture:{table}.{column}")
                continue
            for field in ("data_type", "udt_name"):
                if expected.get(field) != actual.get(field):
                    issues.append(
                        f"{field}_drift:{table}.{column}:pro={expected.get(field)}:fixture={actual.get(field)}"
                    )
            if expected.get("is_nullable") != actual.get("is_nullable"):
                issues.append(
                    f"nullability_drift:{table}.{column}:pro={expected.get('is_nullable')}:fixture={actual.get('is_nullable')}"
                )
            if table == "institution_site_profiles" and column in PROFILE_FIXTURE_METADATA:
                if expected.get("column_default") != actual.get("column_default"):
                    issues.append(
                        f"default_drift:{table}.{column}:pro={expected.get('column_default')}:fixture={actual.get('column_default')}"
                    )
    return issues


def compare_fixture_presence(snapshot: dict, fixture_schema: dict) -> list[str]:
    """Validate only that the isolated PG17 fixture can represent the retained snapshot."""
    required = required_snapshot_columns(snapshot)
    required["institution_site_profiles"] |= set(PROFILE_FIXTURE_METADATA)
    fixture = _columns(fixture_schema)
    return [
        f"missing_fixture:{table}.{column}"
        for table, columns in sorted(required.items())
        for column in sorted(columns)
        if (table, column) not in fixture
    ]


def _read_json(path: Path, expected_sha256: str) -> dict:
    raw = path.read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    if actual != expected_sha256.lower():
        raise ValueError("sha256_mismatch")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("json_not_object")
    return value


def _read_fixture_tsv(path: Path) -> dict:
    rows = []
    for line in path.read_text().splitlines():
        fields = line.split("\t")
        if len(fields) != 6:
            raise ValueError("invalid_fixture_schema_tsv")
        table, column, data_type, udt_name, is_nullable, column_default = fields
        rows.append({
            "table_name": table,
            "column_name": column,
            "data_type": data_type,
            "udt_name": udt_name,
            "is_nullable": is_nullable,
            "column_default": None if column_default == "\\N" else column_default,
        })
    return {"tables": rows}


def main() -> None:
    if len(sys.argv) == 5 and sys.argv[1] == "--fixture-only":
        snapshot_path, fixture_tsv_path = map(Path, sys.argv[2:4])
        snapshot_sha = sys.argv[4]
        try:
            snapshot = _read_json(snapshot_path, snapshot_sha)
            fixture_schema = _read_fixture_tsv(fixture_tsv_path)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"phase=fg2_snapshot_schema_fixture|result=FAIL|code={type(exc).__name__}:{exc}", file=sys.stderr)
            raise SystemExit(2) from exc
        issues = compare_fixture_presence(snapshot, fixture_schema)
        if issues:
            for issue in issues:
                print(f"phase=fg2_snapshot_schema_fixture|result=FAIL|issue={issue}", file=sys.stderr)
            raise SystemExit(1)
        required = required_snapshot_columns(snapshot)
        print(
            "phase=fg2_snapshot_schema_fixture|result=PASS|scope=isolated_pg17_fixture"
            "|pro_schema_parity=NOT_PROVEN"
            f"|tables={len(required)}|columns={sum(len(columns) for columns in required.values())}"
            f"|snapshot_sha256={snapshot_sha}"
        )
        return
    if len(sys.argv) != 6:
        print("phase=fg2_snapshot_schema|result=FAIL|code=expected_5_arguments", file=sys.stderr)
        raise SystemExit(2)
    snapshot_path, pro_schema_path, fixture_tsv_path = map(Path, sys.argv[1:4])
    snapshot_sha, pro_schema_sha = sys.argv[4:6]
    try:
        snapshot = _read_json(snapshot_path, snapshot_sha)
        pro_schema = _read_json(pro_schema_path, pro_schema_sha)
        fixture_schema = _read_fixture_tsv(fixture_tsv_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"phase=fg2_snapshot_schema|result=FAIL|code={type(exc).__name__}:{exc}", file=sys.stderr)
        raise SystemExit(2) from exc
    issues = compare_schema_contract(snapshot, pro_schema, fixture_schema)
    if issues:
        for issue in issues:
            print(f"phase=fg2_snapshot_schema|result=FAIL|issue={issue}", file=sys.stderr)
        raise SystemExit(1)
    required = required_snapshot_columns(snapshot)
    print(
        "phase=fg2_snapshot_schema|result=PASS"
        f"|tables={len(required)}|columns={sum(len(columns) for columns in required.values())}"
        f"|snapshot_sha256={snapshot_sha}|pro_schema_sha256={pro_schema_sha}"
    )


if __name__ == "__main__":
    main()
