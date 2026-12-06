import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "fg2_full_pipeline_pg17"))
from seed_current_snapshot import PROFILE_FIXTURE_METADATA
from verify_current_snapshot_schema import compare_schema_contract, required_snapshot_columns


def _snapshot():
    return {
        "institutions": [{"id": "1", "profile": {"institution_id": "1", "seed_urls": []}, "staging_row_count": 0}],
        "staging": [{"id": "2", "institution_id": "1", "url": "https://example.test", "status": "discovered", "has_terminal_reason": False}],
        "cleansed": [], "enriched": [], "courses": [], "editorial": [], "categories": [],
    }


def _schema(rows):
    selected = [dict(row) for row in rows]
    present = {(row.get("table_name"), row.get("column_name")) for row in selected}
    udt_by_type = {
        "timestamp with time zone": "timestamptz",
        "text": "text",
        "jsonb": "jsonb",
    }
    for name, descriptor in PROFILE_FIXTURE_METADATA.items():
        key = ("institution_site_profiles", name)
        if key not in present:
            selected.append({
                "table_name": key[0],
                "column_name": name,
                "udt_name": udt_by_type[descriptor["data_type"]],
                **descriptor,
            })
    return {"tables": selected}


def test_snapshot_contract_excludes_derived_and_wrapper_fields():
    required = required_snapshot_columns(_snapshot())
    assert "profile" not in required["institutions"]
    assert "staging_row_count" not in required["institutions"]
    assert "has_terminal_reason" not in required["staging_raw"]
    assert required["institution_site_profiles"] == {"institution_id", "seed_urls"}


def test_snapshot_schema_requires_matching_columns_and_types():
    snapshot = _snapshot()
    columns = []
    for table, names in required_snapshot_columns(snapshot).items():
        for name in names:
            columns.append({
                "table_name": table, "column_name": name, "data_type": "text",
                "udt_name": "text", "is_nullable": "YES", "column_default": None,
            })
    assert compare_schema_contract(snapshot, _schema(columns), _schema(columns)) == []


def test_snapshot_schema_reports_missing_and_type_drift():
    snapshot = _snapshot()
    columns = []
    for table, names in required_snapshot_columns(snapshot).items():
        for name in names:
            columns.append({
                "table_name": table, "column_name": name, "data_type": "text",
                "udt_name": "text", "is_nullable": "YES",
            })
    fixture = [row.copy() for row in columns if (row["table_name"], row["column_name"]) != ("staging_raw", "status")]
    fixture.append({
        "table_name": "institutions", "column_name": "name", "data_type": "character varying",
        "udt_name": "varchar", "is_nullable": "YES", "column_default": None,
    })
    issues = compare_schema_contract(snapshot, _schema(columns), _schema(fixture))
    assert "missing_fixture:staging_raw.status" in issues
    assert any(issue.startswith("data_type_drift:institutions.name:") for issue in issues)


def test_snapshot_schema_rejects_profile_fixture_metadata_default_drift():
    snapshot = _snapshot()
    columns = []
    for table, names in required_snapshot_columns(snapshot).items():
        for name in names:
            columns.append({
                "table_name": table, "column_name": name, "data_type": "text",
                "udt_name": "text", "is_nullable": "YES", "column_default": None,
            })
    pro = _schema(columns)
    fixture = _schema(columns)
    diagnostic = next(
        row for row in fixture["tables"]
        if row["table_name"] == "institution_site_profiles" and row["column_name"] == "diagnostic_status"
    )
    diagnostic["column_default"] = "'active'::text"

    issues = compare_schema_contract(snapshot, pro, fixture)

    assert any(issue.startswith("default_drift:institution_site_profiles.diagnostic_status:") for issue in issues)
