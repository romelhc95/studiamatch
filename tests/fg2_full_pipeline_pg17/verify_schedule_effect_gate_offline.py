"""Prove that absent approval and any frozen-hash drift fail before egress."""
from __future__ import annotations

import os
import sys

from fg2_real_external_policy import ExternalEffectRejected, egress_effects_sha256, policy_from_environment


BASE = {
    "base_sha": "c0bf60cb66cae83718c4e8463dae12e90d82cf56",
    "candidate_tree": "1" * 40,
    "diff_sha256": "2" * 64,
    "snapshot_sha256": "3" * 64,
    "local_trial_state_sha256": "7" * 64,
    "selector_sha256": "4" * 64,
    "workflow_sha256": "5" * 64,
    "pro_schema_sha256": "6" * 64,
    "web_hosts": {
        "educacioncontinua.cibertec.edu.pe",
        "www.newhorizons.edu.pe",
        "www.ulima.edu.pe",
        "posgrado.utec.edu.pe",
    },
    "max_openai_calls": 0,
    "max_cloudflare_calls": 0,
    "max_web_requests": 0,
    "max_web_requests_per_host": 0,
    "max_local_database_writes": 0,
    "effect_phase": "scheduled_natural_pass",
    "db_target": "snapshot_seeded_pg17_postgrest",
    "db_write_mode": "blocked",
}


def reject_expected(expected: str) -> None:
    try:
        policy_from_environment()
    except ExternalEffectRejected as exc:
        if str(exc) != expected:
            raise SystemExit(f"offline_effect_gate_wrong_rejection|expected={expected}|actual={exc}") from None
        return
    raise SystemExit("offline_effect_gate_accepted_invalid_binding")


def main() -> int:
    os.environ.clear()
    os.environ.update({
        "FG2_REAL_EGRESS_MODE": "1",
        "FG2_REAL_EGRESS_APPROVED": "1",
        "FG2_REAL_EGRESS_BASE_SHA": BASE["base_sha"],
        "FG2_REAL_EGRESS_CANDIDATE_TREE": BASE["candidate_tree"],
        "FG2_REAL_EGRESS_DIFF_SHA256": BASE["diff_sha256"],
        "FG2_REAL_EGRESS_SNAPSHOT_SHA256": BASE["snapshot_sha256"],
        "FG2_REAL_EGRESS_LOCAL_TRIAL_STATE_SHA256": BASE["local_trial_state_sha256"],
        "FG2_REAL_EGRESS_SELECTOR_SHA256": BASE["selector_sha256"],
        "FG2_REAL_EGRESS_WORKFLOW_SHA256": BASE["workflow_sha256"],
        "FG2_REAL_EGRESS_PRO_SCHEMA_SHA256": BASE["pro_schema_sha256"],
        "FG2_REAL_WEB_HOSTS": ",".join(sorted(BASE["web_hosts"])),
        "FG2_REAL_OPENAI_MAX_CALLS": "0",
        "FG2_REAL_CLOUDFLARE_MAX_CALLS": "0",
        "FG2_REAL_WEB_MAX_REQUESTS": "0",
        "FG2_REAL_WEB_MAX_REQUESTS_PER_HOST": "0",
        "FG2_REAL_LOCAL_DB_MAX_WRITES": "0",
        "FG2_REAL_EFFECT_PHASE": BASE["effect_phase"],
        "FG2_REAL_DB_TARGET": BASE["db_target"],
        "FG2_REAL_DB_WRITE_MODE": BASE["db_write_mode"],
    })
    expected_digest = egress_effects_sha256(**BASE)

    os.environ.pop("FG2_REAL_EGRESS_MODE", None)
    reject_expected("egress_mode_binding_missing")

    os.environ["FG2_REAL_EGRESS_MODE"] = "0"
    reject_expected("egress_mode_binding_invalid")
    os.environ["FG2_REAL_EGRESS_MODE"] = "1"

    os.environ.pop("FG2_REAL_EGRESS_APPROVED", None)
    reject_expected("human_effect_approval_binding_missing")

    os.environ["FG2_REAL_EGRESS_APPROVED"] = "1"
    os.environ.pop("FG2_REAL_EGRESS_LOCAL_TRIAL_STATE_SHA256", None)
    reject_expected("local_trial_state_binding_invalid")
    os.environ["FG2_REAL_EGRESS_LOCAL_TRIAL_STATE_SHA256"] = BASE["local_trial_state_sha256"]
    os.environ.pop("FG2_REAL_EGRESS_APPROVED_EFFECTS_SHA256", None)
    reject_expected("human_effect_approval_digest_mismatch")

    os.environ["FG2_REAL_EGRESS_APPROVED_EFFECTS_SHA256"] = expected_digest
    os.environ.pop("FG2_REAL_EGRESS_SNAPSHOT_SHA256", None)
    reject_expected("effect_binding_identity_invalid")

    os.environ["FG2_REAL_EGRESS_SNAPSHOT_SHA256"] = BASE["snapshot_sha256"]
    os.environ["FG2_REAL_DB_TARGET"] = "https://xwhtiqmboljkshrtviyw.supabase.co"
    reject_expected("database_target_binding_invalid")

    os.environ["FG2_REAL_DB_TARGET"] = BASE["db_target"]
    os.environ["FG2_REAL_EGRESS_CANDIDATE_TREE"] = "7" * 40
    reject_expected("human_effect_approval_digest_mismatch")

    os.environ["FG2_REAL_EGRESS_CANDIDATE_TREE"] = BASE["candidate_tree"]
    os.environ["FG2_REAL_WEB_HOSTS"] = ",".join(sorted(BASE["web_hosts"] - {"www.newhorizons.edu.pe"}))
    reject_expected("human_effect_approval_digest_mismatch")

    os.environ["FG2_REAL_WEB_HOSTS"] = ",".join(sorted(BASE["web_hosts"]))
    os.environ.pop("FG2_REAL_EGRESS_RESERVATION_PATH", None)
    reject_expected("shared_budget_reservation_required")

    print(
        "phase=offline_real_effect_gate|result=PASS|egress_mode_missing=rejected|egress_mode_invalid=rejected|"
        "approval_flag_missing=rejected|required_variable_missing=rejected|effect_digest_missing=rejected|"
        "pro_database_target=rejected|candidate_tree_drift=rejected|host_allowlist_drift=rejected|"
        "shared_budget_missing=rejected|network=none|providers=0"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
