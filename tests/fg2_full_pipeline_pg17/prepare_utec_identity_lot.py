"""Build reviewed_exact lots from one of the two snapshotted UTEC identities."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.core.fg2_bounded_run import (  # noqa: E402
    FG2_LIMITS,
    FG2ApprovedLotManifest,
    approved_url_alias_filter,
    course_url_alias_filter,
    stable_json_sha256,
    url_sha256,
    validate_controlled_profile,
)
from scripts.shared.db_client import get_db_client  # noqa: E402


INSTITUTION_ID = "50d8779c-54fd-437e-b941-e817e202e60c"
SOURCE_ID = "792b1600-9939-4cf3-95fd-5056d8f5d99c"
SOURCE_URL = "https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-inteligencia-artificial"
SOURCE_HASH = "f05f5beb61a19d62b65c25530d4eda59ddfce2b8e8ba26c593203fd5a8d963ce"
CANONICAL_ID = "a1d10e6a-0058-4798-82ba-9cf86e0b5077"
CANONICAL_URL = "https://posgrado.utec.edu.pe/maestrias/ciencia-de-datos-e-inteligencia-artificial"
CANONICAL_HASH = "4ffc587dc49a2789acde46fdba984b698508f82ef49b49ba4580b75bd984427c"


def require_current_source_sha() -> str:
    source_sha = os.environ.get("GITHUB_SHA", "")
    if not re.fullmatch(r"[0-9a-f]{40}", source_sha):
        raise SystemExit("phase=utec_identity_lot|result=FAIL|code=invalid_source_sha")
    return source_sha


def select(client, table: str, filters: str, columns: str, *, pipeline: bool):
    method = client.select_pipeline_raise if pipeline else client.select_service_raise
    rows = method(table, filters=filters, columns=columns, order="id.asc", limit=2)
    if not isinstance(rows, list):
        raise SystemExit(f"phase=utec_identity_lot|result=FAIL|code=malformed_{table}")
    return rows


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in {"original", "canonical"}:
        raise SystemExit("phase=utec_identity_lot|result=FAIL|code=invalid_identity_selector")
    source_sha = require_current_source_sha()

    target_name = sys.argv[1]
    target_url, target_id, target_hash, expected_status = (
        (SOURCE_URL, SOURCE_ID, SOURCE_HASH, "discovered")
        if target_name == "original"
        else (CANONICAL_URL, CANONICAL_ID, CANONICAL_HASH, "discovered")
    )
    reference = f"fixture-utec-two-identity-{target_name}"
    target = Path(f"/run/fg2-utec-two-identity-{target_name}.json")
    client = get_db_client()

    institutions = select(client, "institutions", f"id=eq.{INSTITUTION_ID}", "id,slug,website_url", pipeline=False)
    profiles = select(client, "institution_site_profiles", f"institution_id=eq.{INSTITUTION_ID}", "*", pipeline=True)
    if len(institutions) != 1 or len(profiles) != 1:
        raise SystemExit("phase=utec_identity_lot|result=FAIL|code=institution_profile_not_unique")
    institution, profile = institutions[0], profiles[0]
    seed_urls = profile.get("seed_urls")
    if isinstance(seed_urls, str):
        seed_urls = json.loads(seed_urls)
    preflight = validate_controlled_profile(institution, profile, selected_seed_urls=seed_urls)

    staging_rows = select(
        client,
        "staging_raw",
        f"institution_id=eq.{INSTITUTION_ID}&{approved_url_alias_filter([target_url])}",
        "id,institution_id,url,status,content_hash,effective_url,canonical_url",
        pipeline=True,
    )
    if (
        len(staging_rows) != 1
        or str(staging_rows[0].get("id", "")).lower() != target_id
        or staging_rows[0].get("status") != expected_status
        or staging_rows[0].get("content_hash") != target_hash
    ):
        raise SystemExit("phase=utec_identity_lot|result=FAIL|code=target_staging_snapshot_mismatch")
    expected_identity = SOURCE_URL if target_name == "original" else CANONICAL_URL
    if (
        staging_rows[0].get("url") != expected_identity
        or staging_rows[0].get("effective_url") != expected_identity
        or staging_rows[0].get("canonical_url") != expected_identity
    ):
        raise SystemExit("phase=utec_identity_lot|result=FAIL|code=target_url_binding_mismatch")

    course_rows = select(
        client,
        "courses",
        f"institution_id=eq.{INSTITUTION_ID}&{course_url_alias_filter([target_url])}",
        "id,institution_id,url,is_active,is_verified,last_404_at",
        pipeline=False,
    )
    cleansed_rows = select(
        client,
        "cleansed_programs",
        f"staging_id=in.({target_id})",
        "id,staging_id,institution_id,url,status,modality",
        pipeline=True,
    )
    enriched_rows = select(
        client,
        "enriched_programs",
        f"institution_id=eq.{INSTITUTION_ID}&{approved_url_alias_filter([target_url])}",
        "id,cleansed_id,institution_id,url,status",
        pipeline=True,
    )
    if course_rows or cleansed_rows or enriched_rows:
        raise SystemExit("phase=utec_identity_lot|result=FAIL|code=unexpected_downstream_rows")

    payload = {
        "schema_version": 1,
        "reference": reference,
        "source_sha": source_sha,
        "selection_mode": "reviewed_exact",
        "limits": dict(FG2_LIMITS),
        "institutions": [{
            "institution_id": INSTITUTION_ID,
            "institution_sha256": stable_json_sha256({
                "id": str(institution["id"]).lower(),
                "slug": institution.get("slug"),
                "website_url": institution.get("website_url"),
            }),
            "profile_sha256": preflight["profile_sha256"],
            "seed_sha256": preflight["seed_sha256"],
            "seed_urls": preflight["seed_urls"],
        }],
        "scope": [{
            "institution_id": INSTITUTION_ID,
            "url": target_url,
            "url_sha256": url_sha256(target_url),
            "kind": "new_discovery",
            "snapshot": {
                "staging_rows": staging_rows,
                "course_rows": course_rows,
                "cleansed_rows": cleansed_rows,
                "enriched_rows": enriched_rows,
            },
        }],
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()
    FG2ApprovedLotManifest.from_bytes(
        raw,
        payload,
        expected_sha256=digest,
        expected_reference=reference,
        expected_source_sha=source_sha,
        expected_selection_mode="reviewed_exact",
    )
    target.write_bytes(raw)
    target.chmod(0o644)
    print(
        f"phase=utec_identity_lot|result=PASS|identity={target_name}|selection=reviewed_exact|"
        f"staging_id={target_id}|state={expected_status}|sha256={digest}|scope=1|url_bindings=original,effective,canonical"
    )


if __name__ == "__main__":
    main()
