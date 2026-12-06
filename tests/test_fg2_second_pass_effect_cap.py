from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "fg2_local_auth_adapter"))
from fg2_real_external_policy import ExternalEffectRejected, RealExternalPolicy


def test_second_pass_policy_counts_and_caps_local_fixture_writes(tmp_path):
    ledger = tmp_path / "second-pass-ledger.jsonl"
    policy = RealExternalPolicy(
        web_hosts={"www.example.edu"},
        max_openai_calls=0,
        max_cloudflare_calls=0,
        max_web_requests=0,
        max_web_requests_per_host=0,
        max_local_database_writes=1,
        ledger_path=ledger,
        response_dir=tmp_path / "responses",
    )

    policy.authorize_local_database_write("POST")
    with pytest.raises(ExternalEffectRejected, match="local_database_write_budget_exhausted"):
        policy.authorize_local_database_write("PATCH")

    events = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()]
    assert events == [{
        "event": "local_database_write_started",
        "request_number": 1,
        "method": "POST",
        "target": "snapshot_seeded_pg17_postgrest",
    }]
