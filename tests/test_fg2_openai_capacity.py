from datetime import datetime, timezone
import json
from multiprocessing import Process, Queue
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).parent / "fg2_local_auth_adapter"))
from fg2_openai_capacity import CapacityRejected, initialize, reserve


DAY = "2026-12-05"
START = datetime(2026, 12, 5, 0, 0, tzinfo=timezone.utc).timestamp()


def test_daily_preflight_rejects_before_state_or_request(tmp_path):
    path = tmp_path / "budget.json"
    with pytest.raises(CapacityRejected, match="daily_capacity_insufficient"):
        initialize(path, day=DAY, observed=46, planned=40, now=START)
    assert not path.exists()


def test_rpm_waits_and_tpm_waits_without_network(tmp_path):
    path = tmp_path / "budget.json"
    initialize(path, day=DAY, observed=0, planned=12, now=START)
    now = [START]
    waits = []
    def sleep(seconds):
        waits.append(seconds)
        now[0] += seconds
    for _ in range(10):
        reserve(path, day=DAY, observed=0, planned=12, tokens=100,
                clock=lambda: now[0], sleeper=sleep)
    reserve(path, day=DAY, observed=0, planned=12, tokens=100,
            clock=lambda: now[0], sleeper=sleep)
    assert waits == [60]
    assert len(json.loads(path.read_text())["calls"]) == 11

    other = tmp_path / "tpm.json"
    initialize(other, day=DAY, observed=0, planned=2, now=START)
    now[0] = START
    waits.clear()
    reserve(other, day=DAY, observed=0, planned=2, tokens=40_000,
            clock=lambda: now[0], sleeper=sleep)
    reserve(other, day=DAY, observed=0, planned=2, tokens=30_000,
            clock=lambda: now[0], sleeper=sleep)
    assert waits == [60]


def _worker(path, queue):
    try:
        reserve(path, day=DAY, observed=48, planned=2, tokens=100,
                clock=lambda: START, sleeper=lambda _: None)
        queue.put("ok")
    except CapacityRejected as exc:
        queue.put(str(exc))


def test_two_processes_share_daily_reservation(tmp_path):
    path = tmp_path / "budget.json"
    initialize(path, day=DAY, observed=48, planned=2, now=START)
    queue = Queue()
    workers = [Process(target=_worker, args=(path, queue)) for _ in range(3)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(5)
        assert worker.exitcode == 0
    assert sorted(queue.get() for _ in workers) == [
        "ok", "ok", "openai_daily_capacity_exhausted"]
    assert len(json.loads(path.read_text())["calls"]) == 2


def test_day_drift_and_tamper_rejected(tmp_path):
    path = tmp_path / "budget.json"
    initialize(path, day=DAY, observed=0, planned=1, now=START)
    with pytest.raises(CapacityRejected, match="day_changed"):
        reserve(path, day=DAY, observed=0, planned=1, tokens=1,
                clock=lambda: START + 86400)
    path.write_text('{"version":1,"version":1}')
    with pytest.raises(CapacityRejected, match="state_invalid"):
        reserve(path, day=DAY, observed=0, planned=1, tokens=1,
                clock=lambda: START)


def _contract(tmp_path, used=0, planned=2):
    return {"FG2_PROVIDER_BUDGET_ROOT": str(tmp_path),
            "FG2_PROVIDER_RUN_ID": "one-authorized-trial",
            "FG2_OPENAI_MAX_CALLS": str(planned)}


def test_candidates_and_restarts_share_run_budget(tmp_path):
    from scripts.shared.openai_capacity import reserve_payload
    tmp_path.chmod(0o700)
    env = _contract(tmp_path)
    payload = {"max_output_tokens": 2048, "input": "public course"}
    for candidate in ("one", "two"):
        env["GITHUB_SHA"] = candidate
        reserve_payload(payload, environ=env, clock=lambda: START)
    with pytest.raises(CapacityRejected, match="exhausted"):
        reserve_payload(payload, environ=env, clock=lambda: START)
    assert len(list(tmp_path.glob('*.json'))) == 1


def test_production_reserves_before_post_and_unknown_never_posts(tmp_path, monkeypatch):
    import scripts.core.enrichment_worker as worker
    import scripts.shared.openai_capacity as capacity
    tmp_path.chmod(0o700)
    env = _contract(tmp_path)
    monkeypatch.setattr(worker, "OPENAI_API_KEY", "synthetic-key")
    monkeypatch.setattr(worker, "_validate_provider_prompt", lambda *args: True)
    def reserve_real(payload):
        capacity.reserve_payload(payload, environ=env, clock=lambda: START)
    monkeypatch.setattr(worker, "reserve_payload", reserve_real)
    calls = []
    def post(*args, **kwargs):
        state = json.loads(next(tmp_path.glob('*.json')).read_text())
        assert len(state['calls']) == 1
        calls.append(1)
        class Response:
            status_code = 429
            def close(self): pass
        return Response()
    monkeypatch.setattr(worker.requests, "post", post)
    instance = worker.EnrichmentWorker.__new__(worker.EnrichmentWorker)
    assert instance._call_openai("public course") is None
    assert calls == [1]
    env.clear()
    with pytest.raises(CapacityRejected):
        instance._call_openai("public course")
    assert calls == [1]


def test_orchestrator_does_not_fallback_after_capacity_rejection():
    from scripts.shared.utils import LLMProvider, ProviderOrchestrator
    calls = []
    def blocked(prompt):
        raise CapacityRejected("openai_capacity_observation_expired")
    providers = [LLMProvider("OpenAI", blocked),
                 LLMProvider("Cloudflare", lambda prompt: calls.append(prompt))]
    orchestrator = ProviderOrchestrator(providers)
    with pytest.raises(CapacityRejected):
        orchestrator.call_with_fallback("public", lambda text: text)
    assert calls == []


def test_hosted_runner_needs_no_observation_or_mount(tmp_path):
    from scripts.shared.openai_capacity import capacity_contract
    path, _, planned = capacity_contract(dict(RUNNER_TEMP=str(tmp_path), GITHUB_RUN_ID="123"), now=START)
    assert path.is_file() and planned == 50
    with pytest.raises(CapacityRejected):
        capacity_contract({}, now=START)
