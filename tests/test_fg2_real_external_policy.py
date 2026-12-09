from __future__ import annotations

import asyncio
import ast
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

sys.path.insert(0, str(Path(__file__).parent / "fg2_local_auth_adapter"))
from fg2_real_external_policy import (
    CF_ACCOUNT_ID_RE,
    CF_HOST,
    CF_MODEL,
    CF_SYSTEM_PROMPT,
    CF_MAX_RESPONSE_BYTES,
    ExternalEffectRejected,
    OPENAI_INSTRUCTIONS,
    OPENAI_SCHEMA_SHA256,
    SCHEDULED_FIRST_PASS_LOCAL_DATABASE_WRITE_BUDGET,
    SCHEDULED_FIRST_PASS_PROVIDER_BUDGET,
    SCHEDULED_FIRST_PASS_WEB_BUDGET,
    SCHEDULED_HTTP_REQUESTS_PER_INSTITUTION,
    SCHEDULED_SECOND_PASS_PROVIDER_BUDGET,
    SCHEDULED_SECOND_PASS_WEB_BUDGET,
    RealExternalPolicy,
    egress_effects_sha256,
    initialize_shared_effect_budget,
    _reservation_identity,
)


WEB_HOSTS = {"www.example.edu", "catalog.example.edu"}
OPENAI_URL = "https://api.openai.com/v1/responses"
CF_ACCOUNT_ID = "0123456789abcdef0123456789abcdef"
CF_TOKEN = "synthetic-cloudflare-token-not-a-secret"
CF_URL = f"https://{CF_HOST}/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/{CF_MODEL}"


def test_rehearsal_http_budget_matches_the_product_runtime_limit():
    from scripts.core.fg2_bounded_run import FG2_LIMITS

    assert SCHEDULED_HTTP_REQUESTS_PER_INSTITUTION == FG2_LIMITS["max_http_requests_per_institution"]


def _production_schema():
    worker = Path(__file__).parents[1] / "scripts/core/enrichment_worker.py"
    tree = ast.parse(worker.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "OPENAI_PILLARS_SCHEMA"
            for target in node.targets
        ):
            schema = ast.literal_eval(node.value)
            digest = hashlib.sha256(
                json.dumps(schema, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
            ).hexdigest()
            assert digest == OPENAI_SCHEMA_SHA256
            return schema
    raise AssertionError("production OpenAI schema constant not found")


PRODUCTION_SCHEMA = _production_schema()


@pytest.fixture(autouse=True)
def clear_proxy_environment(monkeypatch):
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.delenv(name, raising=False)


def openai_kwargs(*, model="gpt-6-luna", store=False, prompt="public course text", calls=2048):
    return {
        "allow_redirects": False,
        "stream": True,
        "timeout": (5, 30),
        "json": {
            "model": model,
            "instructions": OPENAI_INSTRUCTIONS,
            "input": prompt,
            "reasoning": {"effort": "low"},
            "max_output_tokens": calls,
            "store": store,
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "studiamatch_course_pillars",
                    "strict": True,
                    "schema": copy.deepcopy(PRODUCTION_SCHEMA),
                }
            },
        },
    }


def make_policy(tmp_path, *, max_calls=2, max_cloudflare_calls=0):
    return RealExternalPolicy(
        web_hosts=WEB_HOSTS,
        max_openai_calls=max_calls,
        max_cloudflare_calls=max_cloudflare_calls,
        cloudflare_account_id=CF_ACCOUNT_ID if max_cloudflare_calls else None,
        cloudflare_api_token=CF_TOKEN if max_cloudflare_calls else None,
        ledger_path=tmp_path / "provider-exchanges.jsonl",
        response_dir=tmp_path / "provider-responses",
    )


def make_shared_policy(
    tmp_path,
    reservation_path,
    *,
    identity="a" * 64,
    phase="scheduled_natural_pass",
    hosts=None,
    max_web_requests=0,
    max_web_requests_per_host=0,
    max_openai_calls=0,
    max_cloudflare_calls=0,
    max_local_database_writes=0,
):
    hosts = set(hosts or WEB_HOSTS)
    initialize_shared_effect_budget(
        reservation_path,
        approved_effects_sha256=identity,
        effect_phase=phase,
        web_hosts=hosts,
        max_openai_calls=max_openai_calls,
        max_cloudflare_calls=max_cloudflare_calls,
        max_web_requests=max_web_requests,
        max_web_requests_per_host=max_web_requests_per_host,
        max_local_database_writes=max_local_database_writes,
    )
    return RealExternalPolicy(
        web_hosts=hosts,
        max_openai_calls=max_openai_calls,
        max_cloudflare_calls=max_cloudflare_calls,
        cloudflare_account_id=CF_ACCOUNT_ID if max_cloudflare_calls else None,
        cloudflare_api_token=CF_TOKEN if max_cloudflare_calls else None,
        max_web_requests=max_web_requests,
        max_web_requests_per_host=max_web_requests_per_host,
        max_local_database_writes=max_local_database_writes,
        ledger_path=tmp_path / "provider-exchanges.jsonl",
        response_dir=tmp_path / "provider-responses",
        reservation_path=reservation_path,
        reservation_identity=_reservation_identity(identity, phase),
        reservation_effects_sha256=identity,
        reservation_effect_phase=phase,
    )


def cloudflare_kwargs(*, token=CF_TOKEN, prompt="public course text", calls=2048):
    return {
        "allow_redirects": False,
        "stream": True,
        "timeout": (5, 30),
        "headers": {"Authorization": f"Bearer {token}"},
        "json": {
            "messages": [
                {"role": "system", "content": CF_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            "max_completion_tokens": calls,
        },
    }


def test_real_policy_allows_only_https_get_on_exact_source_hosts(tmp_path):
    policy = make_policy(tmp_path)
    safe_get = {"allow_redirects": False, "stream": True, "verify": True, "proxies": {}, "timeout": 25}
    assert policy.authorize("GET", "https://www.example.edu/course/one", safe_get).host == "www.example.edu"
    assert policy.authorize("GET", "https://catalog.example.edu/index", safe_get).host == "catalog.example.edu"
    with pytest.raises(ExternalEffectRejected, match="external_host_not_allowlisted"):
        policy.authorize("GET", "https://evil.example/course", safe_get)
    with pytest.raises(ExternalEffectRejected, match="web_method_or_redirect_policy_rejected"):
        policy.authorize("POST", "https://www.example.edu/course/one", safe_get)
    with pytest.raises(ExternalEffectRejected, match="web_method_or_redirect_policy_rejected"):
        policy.authorize("GET", "https://www.example.edu/course/one", {**safe_get, "allow_redirects": True})


def test_shared_budget_is_consumed_by_two_processes_and_overflow_never_reaches_sender(tmp_path):
    adapter = Path(__file__).parent / "fg2_local_auth_adapter"
    reservation = tmp_path / "shared-budget" / "one-phase.json"
    sender_log = tmp_path / "fake-sender.log"
    identity = "b" * 64
    phase = "scheduled_natural_pass"
    hosts = set(WEB_HOSTS)
    initialize_shared_effect_budget(
        reservation,
        approved_effects_sha256=identity,
        effect_phase=phase,
        web_hosts=hosts,
        max_openai_calls=0,
        max_cloudflare_calls=0,
        max_web_requests=2,
        max_web_requests_per_host=2,
        max_local_database_writes=0,
    )
    code = f"""
from pathlib import Path
import os
import time
from fg2_real_external_policy import ExternalEffectRejected, RealExternalPolicy, _reservation_identity
path = Path(os.environ['FG2_TEST_RESERVATION'])
identity = os.environ['FG2_TEST_IDENTITY']
phase = os.environ['FG2_TEST_PHASE']
Path(os.environ['FG2_TEST_READY_FILE']).write_text('ready', encoding='ascii')
release = Path(os.environ['FG2_TEST_RELEASE_FILE'])
deadline = time.monotonic() + 10
while not release.exists():
    if time.monotonic() >= deadline:
        raise SystemExit('shared-budget-test-barrier-timeout')
    time.sleep(0.01)
policy = RealExternalPolicy(
    web_hosts={sorted(hosts)!r}, max_openai_calls=0, max_cloudflare_calls=0,
    max_web_requests=2, max_web_requests_per_host=2, max_local_database_writes=0,
    ledger_path=Path(os.environ['FG2_TEST_PRIVATE_DIR']) / 'ledger.jsonl',
    response_dir=Path(os.environ['FG2_TEST_PRIVATE_DIR']) / 'responses',
    reservation_path=path, reservation_identity=_reservation_identity(identity, phase),
    reservation_effects_sha256=identity, reservation_effect_phase=phase,
)
try:
    policy.authorize('GET', 'https://www.example.edu/course/one',
        {{'allow_redirects': False, 'stream': True, 'verify': True, 'proxies': {{}}, 'timeout': 25}})
except ExternalEffectRejected as exc:
    print('REJECTED:' + str(exc))
else:
    # This append is the fake sender. It is deliberately after authorization;
    # the test never opens a network socket.
    descriptor = os.open(os.environ['FG2_TEST_SENDER_LOG'], os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.write(descriptor, b'sent\\n')
    finally:
        os.close(descriptor)
    print('SENT')
"""
    env = os.environ.copy()
    env.update({
        "PYTHONPATH": str(adapter),
        "FG2_TEST_RESERVATION": str(reservation),
        "FG2_TEST_IDENTITY": identity,
        "FG2_TEST_PHASE": phase,
        "FG2_TEST_SENDER_LOG": str(sender_log),
        "FG2_TEST_RELEASE_FILE": str(tmp_path / "release"),
    })
    private_dirs = []

    def start_child():
        private_dir = tmp_path / f"child-{len(private_dirs)}"
        private_dir.mkdir(mode=0o700)
        private_dirs.append(private_dir)
        child_env = dict(
            env,
            FG2_TEST_PRIVATE_DIR=str(private_dir),
            FG2_TEST_READY_FILE=str(private_dir / "ready"),
        )
        return subprocess.Popen(
            [sys.executable, "-c", code], env=child_env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )

    children = [start_child(), start_child()]
    ready_deadline = time.monotonic() + 10
    while not all((directory / "ready").exists() for directory in private_dirs):
        if time.monotonic() >= ready_deadline:
            for child in children:
                child.kill()
            pytest.fail("shared-budget child processes did not reach the barrier")
        time.sleep(0.01)
    (tmp_path / "release").touch()
    results = [child.communicate(timeout=15) for child in children]
    assert [child.returncode for child in children] == [0, 0], results
    assert [stdout.strip().splitlines()[-1] for stdout, _ in results] == ["SENT", "SENT"]
    assert sender_log.read_text(encoding="ascii").splitlines() == ["sent", "sent"]

    # A fresh third process (a restart, with process-local counters reset) must
    # observe the durable shared reservations and reject before fake sending.
    third = start_child()
    stdout, stderr = third.communicate(timeout=15)
    assert third.returncode == 0, stderr
    assert stdout.strip().splitlines()[-1] == "REJECTED:web_request_budget_exhausted"
    assert sender_log.read_text(encoding="ascii").splitlines() == ["sent", "sent"]


def test_shared_openai_budget_serializes_processes_before_provider_sender(tmp_path):
    adapter = Path(__file__).parent / "fg2_local_auth_adapter"
    reservation = tmp_path / "shared-budget" / "one-openai-call.json"
    sender_log = tmp_path / "fake-openai-sender.log"
    identity = "e" * 64
    phase = "scheduled_natural_pass"
    hosts = set(WEB_HOSTS)
    initialize_shared_effect_budget(
        reservation,
        approved_effects_sha256=identity,
        effect_phase=phase,
        web_hosts=hosts,
        max_openai_calls=1,
        max_cloudflare_calls=0,
        max_web_requests=0,
        max_web_requests_per_host=0,
        max_local_database_writes=0,
    )
    request_json = json.dumps(openai_kwargs(), separators=(",", ":"))
    code = f"""
from pathlib import Path
import json
import os
import time
from fg2_real_external_policy import ExternalEffectRejected, RealExternalPolicy, _reservation_identity
path = Path(os.environ['FG2_TEST_RESERVATION'])
identity = os.environ['FG2_TEST_IDENTITY']
phase = os.environ['FG2_TEST_PHASE']
Path(os.environ['FG2_TEST_READY_FILE']).write_text('ready', encoding='ascii')
release = Path(os.environ['FG2_TEST_RELEASE_FILE'])
deadline = time.monotonic() + 10
while not release.exists():
    if time.monotonic() >= deadline:
        raise SystemExit('shared-provider-budget-test-barrier-timeout')
    time.sleep(0.01)
policy = RealExternalPolicy(
    web_hosts={sorted(hosts)!r}, max_openai_calls=1, max_cloudflare_calls=0,
    max_web_requests=0, max_web_requests_per_host=0, max_local_database_writes=0,
    ledger_path=Path(os.environ['FG2_TEST_PRIVATE_DIR']) / 'ledger.jsonl',
    response_dir=Path(os.environ['FG2_TEST_PRIVATE_DIR']) / 'responses',
    reservation_path=path, reservation_identity=_reservation_identity(identity, phase),
    reservation_effects_sha256=identity, reservation_effect_phase=phase,
)
kwargs = json.loads(os.environ['FG2_TEST_OPENAI_KWARGS'])
kwargs['timeout'] = tuple(kwargs['timeout'])
try:
    policy.authorize('POST', 'https://api.openai.com/v1/responses', kwargs)
except ExternalEffectRejected as exc:
    print('REJECTED:' + str(exc))
else:
    # This append stands for the provider sender; no socket is opened.
    descriptor = os.open(os.environ['FG2_TEST_SENDER_LOG'], os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.write(descriptor, b'sent\\n')
    finally:
        os.close(descriptor)
    print('SENT')
"""
    env = os.environ.copy()
    env.update({
        "PYTHONPATH": str(adapter),
        "FG2_TEST_RESERVATION": str(reservation),
        "FG2_TEST_IDENTITY": identity,
        "FG2_TEST_PHASE": phase,
        "FG2_TEST_SENDER_LOG": str(sender_log),
        "FG2_TEST_RELEASE_FILE": str(tmp_path / "openai-release"),
        "FG2_TEST_OPENAI_KWARGS": request_json,
    })
    private_dirs = []

    def start_child():
        private_dir = tmp_path / f"openai-child-{len(private_dirs)}"
        private_dir.mkdir(mode=0o700)
        private_dirs.append(private_dir)
        child_env = dict(
            env,
            FG2_TEST_PRIVATE_DIR=str(private_dir),
            FG2_TEST_READY_FILE=str(private_dir / "ready"),
        )
        return subprocess.Popen(
            [sys.executable, "-c", code], env=child_env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )

    children = [start_child(), start_child()]
    ready_deadline = time.monotonic() + 10
    while not all((directory / "ready").exists() for directory in private_dirs):
        if time.monotonic() >= ready_deadline:
            for child in children:
                child.kill()
            pytest.fail("shared-provider-budget processes did not reach the barrier")
        time.sleep(0.01)
    (tmp_path / "openai-release").touch()
    results = [child.communicate(timeout=15) for child in children]
    assert [child.returncode for child in children] == [0, 0], results
    outcomes = [stdout.strip().splitlines()[-1] for stdout, _ in results]
    assert sorted(outcomes) == ["REJECTED:openai_call_budget_exhausted", "SENT"]
    assert sender_log.read_text(encoding="ascii").splitlines() == ["sent"]


def test_shared_budget_keeps_unconfirmed_reservation_across_restart(tmp_path):
    reservation = tmp_path / "shared-budget" / "cancelled.json"
    policy = make_shared_policy(
        tmp_path, reservation, identity="c" * 64, hosts=WEB_HOSTS,
        max_web_requests=1, max_web_requests_per_host=1,
    )
    policy.authorize(
        "GET", "https://www.example.edu/course/one",
        {"allow_redirects": False, "stream": True, "verify": True, "proxies": {}, "timeout": 25},
    )
    # No sender/response was recorded: an interrupted request is never refunded.
    restarted = make_shared_policy(
        tmp_path, reservation, identity="c" * 64, hosts=WEB_HOSTS,
        max_web_requests=1, max_web_requests_per_host=1,
    )
    with pytest.raises(ExternalEffectRejected, match="web_request_budget_exhausted"):
        restarted.authorize(
            "GET", "https://www.example.edu/course/two",
            {"allow_redirects": False, "stream": True, "verify": True, "proxies": {}, "timeout": 25},
        )


def test_shared_budget_fails_closed_on_corrupt_state(tmp_path):
    reservation = tmp_path / "shared-budget" / "corrupt.json"
    make_shared_policy(
        tmp_path, reservation, identity="d" * 64, hosts=WEB_HOSTS,
        max_web_requests=1, max_web_requests_per_host=1,
    )
    reservation.write_text("{broken", encoding="ascii")
    reservation.chmod(0o600)
    with pytest.raises(ExternalEffectRejected, match="shared_budget_state_invalid"):
        make_shared_policy(
            tmp_path, reservation, identity="d" * 64, hosts=WEB_HOSTS,
            max_web_requests=1, max_web_requests_per_host=1,
        )


def test_shared_budget_rejects_boolean_version_or_limit_values(tmp_path):
    reservation = tmp_path / "shared-budget" / "typed-state.json"
    make_shared_policy(
        tmp_path, reservation, identity="9" * 64, hosts=WEB_HOSTS,
        max_web_requests=1, max_web_requests_per_host=1,
    )
    state = json.loads(reservation.read_text(encoding="utf-8"))
    state["schema_version"] = True
    reservation.write_text(json.dumps(state), encoding="utf-8")
    reservation.chmod(0o600)
    with pytest.raises(ExternalEffectRejected, match="shared_budget_state_invalid"):
        make_shared_policy(
            tmp_path, reservation, identity="9" * 64, hosts=WEB_HOSTS,
            max_web_requests=1, max_web_requests_per_host=1,
        )

    state["schema_version"] = 1
    state["limits"]["web_requests"] = True
    reservation.write_text(json.dumps(state), encoding="utf-8")
    reservation.chmod(0o600)
    with pytest.raises(ExternalEffectRejected, match="shared_budget_limits_invalid"):
        make_shared_policy(
            tmp_path, reservation, identity="9" * 64, hosts=WEB_HOSTS,
            max_web_requests=1, max_web_requests_per_host=1,
        )

    state["limits"]["web_requests"] = 1
    state["limits"]["web_hosts"] = [{}]
    reservation.write_text(json.dumps(state), encoding="utf-8")
    reservation.chmod(0o600)
    with pytest.raises(ExternalEffectRejected, match="shared_budget_limits_invalid"):
        make_shared_policy(
            tmp_path, reservation, identity="9" * 64, hosts=WEB_HOSTS,
            max_web_requests=1, max_web_requests_per_host=1,
        )


def test_shared_budget_rejects_boolean_or_out_of_range_limit_on_creation(tmp_path):
    with pytest.raises(ExternalEffectRejected, match="shared_budget_limits_invalid"):
        initialize_shared_effect_budget(
            tmp_path / "bad-budget" / "state.json",
            approved_effects_sha256="8" * 64,
            effect_phase="scheduled_natural_pass",
            web_hosts=WEB_HOSTS,
            max_openai_calls=0,
            max_cloudflare_calls=0,
            max_web_requests=True,
            max_web_requests_per_host=1,
            max_local_database_writes=0,
        )


def test_shared_budget_postflight_reports_aggregate_reservations(tmp_path):
    reservation = tmp_path / "shared-budget" / "postflight.json"
    identity = "7" * 64
    phase = "scheduled_harvest_first_pass"
    real_hosts = {
        "educacioncontinua.cibertec.edu.pe",
        "www.newhorizons.edu.pe",
        "www.ulima.edu.pe",
        "posgrado.utec.edu.pe",
        "www.certus.edu.pe",
    }
    policy = make_shared_policy(
        tmp_path, reservation, identity=identity, phase=phase, hosts=real_hosts,
        max_web_requests=SCHEDULED_FIRST_PASS_WEB_BUDGET[0],
        max_web_requests_per_host=SCHEDULED_FIRST_PASS_WEB_BUDGET[1],
        max_local_database_writes=100,
    )
    policy.authorize(
        "GET", "https://www.ulima.edu.pe/course/one",
        {"allow_redirects": False, "stream": True, "verify": True, "proxies": {}, "timeout": 25},
    )
    verifier = Path(__file__).parent / "fg2_full_pipeline_pg17" / "verify_real_effect_ledger.py"
    completed = subprocess.run(
        [sys.executable, str(verifier), "--shared-budget", phase, str(reservation), policy.reservation_effects_sha256],
        check=False, capture_output=True, text=True,
    )
    assert completed.returncode == 0, completed.stderr
    assert "result=PASS|effect_phase=scheduled_harvest_first_pass|web_requests=1" in completed.stdout
    assert "|local_fixture_writes=0|state_sha256=" in completed.stdout


def test_shared_budget_aggregates_per_host_provider_and_local_write_caps(tmp_path):
    web_path = tmp_path / "web-budget" / "state.json"
    web = make_shared_policy(
        tmp_path, web_path, identity="e" * 64,
        hosts=WEB_HOSTS, max_web_requests=3, max_web_requests_per_host=1,
    )
    web_request = {"allow_redirects": False, "stream": True, "verify": True, "proxies": {}, "timeout": 25}
    web.authorize("GET", "https://www.example.edu/course/one", web_request)
    resumed_web = make_shared_policy(
        tmp_path, web_path, identity="e" * 64,
        hosts=WEB_HOSTS, max_web_requests=3, max_web_requests_per_host=1,
    )
    with pytest.raises(ExternalEffectRejected, match="web_host_request_budget_exhausted"):
        resumed_web.authorize("GET", "https://www.example.edu/course/two", web_request)
    resumed_web.authorize("GET", "https://catalog.example.edu/course/one", web_request)

    provider_path = tmp_path / "provider-budget" / "state.json"
    provider = make_shared_policy(
        tmp_path, provider_path, identity="f" * 64, hosts=WEB_HOSTS,
        max_openai_calls=1,
    )
    provider.authorize("POST", OPENAI_URL, openai_kwargs())
    restarted_provider = make_shared_policy(
        tmp_path, provider_path, identity="f" * 64, hosts=WEB_HOSTS,
        max_openai_calls=1,
    )
    with pytest.raises(ExternalEffectRejected, match="openai_call_budget_exhausted"):
        restarted_provider.authorize("POST", OPENAI_URL, openai_kwargs())

    cloudflare_path = tmp_path / "cloudflare-budget" / "state.json"
    cloudflare = make_shared_policy(
        tmp_path, cloudflare_path, identity="2" * 64, hosts=WEB_HOSTS,
        max_cloudflare_calls=1,
    )
    cloudflare.authorize("POST", CF_URL, cloudflare_kwargs())
    restarted_cloudflare = make_shared_policy(
        tmp_path, cloudflare_path, identity="2" * 64, hosts=WEB_HOSTS,
        max_cloudflare_calls=1,
    )
    with pytest.raises(ExternalEffectRejected, match="cloudflare_call_budget_exhausted"):
        restarted_cloudflare.authorize("POST", CF_URL, cloudflare_kwargs())

    write_path = tmp_path / "write-budget" / "state.json"
    writer = make_shared_policy(
        tmp_path, write_path, identity="1" * 64, hosts=WEB_HOSTS,
        max_local_database_writes=1,
    )
    writer.authorize_local_database_write("POST")
    restarted_writer = make_shared_policy(
        tmp_path, write_path, identity="1" * 64, hosts=WEB_HOSTS,
        max_local_database_writes=1,
    )
    with pytest.raises(ExternalEffectRejected, match="local_database_write_budget_exhausted"):
        restarted_writer.authorize_local_database_write("PATCH")

    scheduled_write_path = tmp_path / "scheduled-local-write-budget" / "state.json"
    scheduled_writer = make_shared_policy(
        tmp_path, scheduled_write_path, identity="3" * 64,
        phase="scheduled_local_workers_first_pass",
        hosts={
            "educacioncontinua.cibertec.edu.pe",
            "www.newhorizons.edu.pe",
            "www.ulima.edu.pe",
            "posgrado.utec.edu.pe",
        },
        max_local_database_writes=SCHEDULED_FIRST_PASS_LOCAL_DATABASE_WRITE_BUDGET,
    )
    for _ in range(SCHEDULED_FIRST_PASS_LOCAL_DATABASE_WRITE_BUDGET):
        scheduled_writer.authorize_local_database_write("POST")
    resumed_scheduled_writer = make_shared_policy(
        tmp_path, scheduled_write_path, identity="3" * 64,
        phase="scheduled_local_workers_first_pass",
        hosts={
            "educacioncontinua.cibertec.edu.pe",
            "www.newhorizons.edu.pe",
            "www.ulima.edu.pe",
            "posgrado.utec.edu.pe",
        },
        max_local_database_writes=SCHEDULED_FIRST_PASS_LOCAL_DATABASE_WRITE_BUDGET,
    )
    with pytest.raises(ExternalEffectRejected, match="local_database_write_budget_exhausted"):
        resumed_scheduled_writer.authorize_local_database_write("POST")


def test_real_policy_guards_the_curl_async_session_request_path(tmp_path):
    policy = make_policy(tmp_path, max_calls=1)

    class FakeResponse:
        status_code = 301
        headers = {"location": "https://www.example.edu/program/next"}

    class AsyncSession:
        calls = []

        async def request(self, method, url, **kwargs):
            self.calls.append((method, url, kwargs))
            return FakeResponse()

    policy.install_curl_session_guard(AsyncSession, policy)
    session = AsyncSession()
    kwargs = {"allow_redirects": False, "stream": True, "verify": True, "proxies": {}, "timeout": 25}
    response = asyncio.run(session.request("GET", "https://www.example.edu/course/one", **kwargs))
    assert response.status_code == 301
    assert len(session.calls) == 1
    ledger = (tmp_path / "provider-exchanges.jsonl").read_text(encoding="utf-8")
    assert '"event":"public_web_request_started"' in ledger
    assert '"event":"public_web_response_headers"' in ledger
    assert "location_sha256" in ledger
    assert "course/one" not in ledger


def test_real_policy_guards_sync_curl_session_and_captures_body(tmp_path):
    policy = make_policy(tmp_path, max_calls=1)

    class FakeResponse:
        status_code = 200
        headers = {"content-type": "text/html"}

        def iter_content(self, chunk_size=16384):
            yield b"<html>real sync transport response</html>"

    class SyncSession:
        calls = []

        def request(self, method, url, **kwargs):
            self.calls.append((method, url, kwargs))
            return FakeResponse()

    policy.install_curl_session_guard(SyncSession, policy)
    session = SyncSession()
    safe_get = {"allow_redirects": False, "stream": True, "verify": True, "proxies": {}, "timeout": 25}
    response = session.request("GET", "https://www.example.edu/course/one", **safe_get)
    body = b"".join(response.iter_content())
    captures = list((tmp_path / "provider-responses").glob("web-response-*.bin"))
    assert len(captures) == 1
    capture = captures[0]
    assert body == b"<html>real sync transport response</html>"
    assert capture.read_bytes() == body
    assert len(session.calls) == 1
    ledger = (tmp_path / "provider-exchanges.jsonl").read_text(encoding="utf-8")
    assert '"event":"public_web_response_captured"' in ledger
    assert "course/one" not in ledger


def test_curl_guard_blocks_non_allowlisted_host_before_network_call(tmp_path):
    policy = make_policy(tmp_path)

    class AsyncSession:
        calls = []

        async def request(self, method, url, **kwargs):
            self.calls.append((method, url, kwargs))
            raise AssertionError("network method must not run")

    policy.install_curl_session_guard(AsyncSession, policy)
    session = AsyncSession()
    with pytest.raises(ExternalEffectRejected, match="external_host_not_allowlisted"):
        asyncio.run(session.request(
            "GET", "https://not-allowed.example/course",
            allow_redirects=False, stream=True, verify=True, proxies={}, timeout=25,
        ))
    assert session.calls == []


def test_public_web_response_is_captured_after_stream_completion(tmp_path):
    policy = make_policy(tmp_path)
    ticket = policy.authorize(
        "GET",
        "https://www.example.edu/course/one",
        {"allow_redirects": False, "stream": True, "verify": True, "proxies": {}, "timeout": 25},
    )

    class Response:
        status_code = 200
        headers = {"content-type": "text/html", "set-cookie": "never-log-this"}

        async def aiter_content(self):
            yield b"<html>public course fixture-free body</html>"

    response = Response()
    policy.record_web_response(ticket, response)

    async def collect():
        return b"".join([chunk async for chunk in response.aiter_content()])

    body = asyncio.run(collect())
    captures = list((tmp_path / "provider-responses").glob("web-response-*.bin"))
    assert len(captures) == 1
    capture = captures[0]
    assert capture.read_bytes() == body
    assert capture.stat().st_mode & 0o777 == 0o600
    ledger = (tmp_path / "provider-exchanges.jsonl").read_text(encoding="utf-8")
    assert hashlib.sha256(body).hexdigest() in ledger
    assert "never-log-this" not in ledger
    assert "course/one" not in ledger


def test_public_web_capture_skips_oversized_body_without_truncation(tmp_path):
    policy = make_policy(tmp_path)
    ticket = policy.authorize(
        "GET",
        "https://www.example.edu/course/large",
        {"allow_redirects": False, "stream": True, "verify": True, "proxies": {}, "timeout": 25},
    )

    class Response:
        status_code = 200
        headers = {}

        async def aiter_content(self):
            yield b"x" * (2 * 1024 * 1024 + 1)

    response = Response()
    policy.record_web_response(ticket, response)

    async def drain():
        return sum([len(chunk) async for chunk in response.aiter_content()])

    assert asyncio.run(drain()) == 2 * 1024 * 1024 + 1
    assert not list((tmp_path / "provider-responses").glob("web-response-*.bin"))
    ledger = (tmp_path / "provider-exchanges.jsonl").read_text(encoding="utf-8")
    assert "response_byte_budget_exceeded" in ledger


def test_sitecustomize_installs_real_curl_and_requests_guards_without_network(tmp_path):
    adapter = Path(__file__).parent / "fg2_local_auth_adapter"
    ledger = tmp_path / "egress-ledger.jsonl"
    responses = tmp_path / "responses"
    env = os.environ.copy()
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        env.pop(name, None)
    openai_key_file = tmp_path / "openai_api_key"
    openai_key_file.write_text("synthetic-openai-key\n", encoding="ascii")
    openai_key_file.chmod(0o600)
    binding_values = {
        "base_sha": "1" * 40,
        "candidate_tree": "2" * 40,
        "diff_sha256": "3" * 64,
        "snapshot_sha256": "4" * 64,
        "local_trial_state_sha256": "7" * 64,
        "selector_sha256": "5" * 64,
        "workflow_sha256": "6" * 64,
        "web_hosts": {"www.example.edu"},
        "max_openai_calls": 1,
    }
    effect_digest = egress_effects_sha256(**binding_values)
    reservation = tmp_path / "effect-reservations" / "sitecustomize.json"
    initialize_shared_effect_budget(
        reservation,
        approved_effects_sha256=effect_digest,
        effect_phase="scheduled_natural_pass",
        web_hosts=binding_values["web_hosts"],
        max_openai_calls=1,
        max_cloudflare_calls=0,
        max_web_requests=100,
        max_web_requests_per_host=20,
        max_local_database_writes=0,
    )
    env.update({
        "PYTHONPATH": str(adapter),
        "FG2_REAL_EGRESS_MODE": "1",
        "FG2_REAL_EGRESS_APPROVED": "1",
        "FG2_LOCAL_OPENAI_KEY_FILE": str(openai_key_file),
        "FG2_REAL_WEB_HOSTS": "www.example.edu",
        "FG2_REAL_OPENAI_MAX_CALLS": "1",
        "FG2_REAL_EGRESS_BASE_SHA": binding_values["base_sha"],
        "FG2_REAL_EGRESS_CANDIDATE_TREE": binding_values["candidate_tree"],
        "FG2_REAL_EGRESS_DIFF_SHA256": binding_values["diff_sha256"],
        "FG2_REAL_EGRESS_SNAPSHOT_SHA256": binding_values["snapshot_sha256"],
        "FG2_REAL_EGRESS_LOCAL_TRIAL_STATE_SHA256": binding_values["local_trial_state_sha256"],
        "FG2_REAL_EGRESS_SELECTOR_SHA256": binding_values["selector_sha256"],
        "FG2_REAL_EGRESS_WORKFLOW_SHA256": binding_values["workflow_sha256"],
        "FG2_REAL_EGRESS_APPROVED_EFFECTS_SHA256": effect_digest,
        "FG2_REAL_EGRESS_LEDGER": str(ledger),
        "FG2_REAL_EGRESS_RESERVATION_PATH": str(reservation),
        "FG2_REAL_RESPONSE_DIR": str(responses),
        "PYTHONDONTWRITEBYTECODE": "1",
    })
    from fg2_openai_capacity import initialize
    from datetime import datetime, timezone
    day = datetime.now(timezone.utc).date().isoformat()
    capacity = tmp_path / "capacity" / "openai.json"
    initialize(capacity, day=day, observed=0, planned=1)
    env.update(FG2_REAL_OPENAI_CAPACITY_PATH=str(capacity),
               FG2_REAL_OPENAI_USAGE_DAY_UTC=day,
               FG2_REAL_OPENAI_DAILY_USED="0", FG2_REAL_OPENAI_PLANNED_CALLS="1")
    code = """
import asyncio
import requests
from curl_cffi.requests import AsyncSession, Session
from fg2_real_external_policy import ExternalEffectRejected

async def main():
    async with AsyncSession() as session:
        try:
            await session.get(
                'https://blocked.example/course',
                allow_redirects=False, stream=True, verify=True, proxies={}, timeout=25,
            )
        except ExternalEffectRejected as exc:
            assert exc.code == 'external_host_not_allowlisted'
        else:
            raise AssertionError('curl_cffi request was not rejected')

asyncio.run(main())
with Session(trust_env=False, proxies={}, verify=True) as session:
    try:
        session.get(
            'https://blocked.example/course',
            allow_redirects=False, stream=True, verify=True, proxies={}, timeout=25,
        )
    except ExternalEffectRejected as exc:
        assert exc.code == 'external_host_not_allowlisted'
    else:
        raise AssertionError('sync curl_cffi request was not rejected')
try:
    requests.get('https://blocked.example/course')
except ExternalEffectRejected as exc:
    assert exc.code == 'external_host_not_allowlisted'
else:
    raise AssertionError('requests call was not rejected')
print('sitecustomize_curl_and_requests_guard=PASS')
"""
    completed = subprocess.run(
        [sys.executable, "-c", code],
        check=False,
        capture_output=True,
        text=True,
        env=env,
        timeout=15,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip().splitlines()[-1] == "sitecustomize_curl_and_requests_guard=PASS"
    assert not ledger.exists()


def test_sitecustomize_loads_private_cloudflare_bindings_and_authorizes_exact_request(tmp_path):
    adapter = Path(__file__).parent / "fg2_local_auth_adapter"
    account_file = tmp_path / "cloudflare_account_id"
    token_file = tmp_path / "cloudflare_api_token"
    openai_key_file = tmp_path / "openai_api_key"
    account_file.write_text(CF_ACCOUNT_ID + "\n", encoding="ascii")
    token_file.write_text(CF_TOKEN + "\n", encoding="ascii")
    openai_key_file.write_text("synthetic-openai-key\n", encoding="ascii")
    account_file.chmod(0o600)
    token_file.chmod(0o600)
    openai_key_file.chmod(0o600)
    ledger = tmp_path / "egress-ledger.jsonl"
    responses = tmp_path / "responses"
    env = os.environ.copy()
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        env.pop(name, None)
    binding_values = {
        "base_sha": "1" * 40,
        "candidate_tree": "2" * 40,
        "diff_sha256": "3" * 64,
        "snapshot_sha256": "4" * 64,
        "local_trial_state_sha256": "7" * 64,
        "selector_sha256": "5" * 64,
        "workflow_sha256": "6" * 64,
        "web_hosts": {"www.example.edu"},
        "max_openai_calls": 1,
        "max_cloudflare_calls": 1,
        "cloudflare_account_id_sha256": hashlib.sha256(CF_ACCOUNT_ID.encode()).hexdigest(),
    }
    effect_digest = egress_effects_sha256(**binding_values)
    reservation = tmp_path / "effect-reservations" / "cloudflare.json"
    initialize_shared_effect_budget(
        reservation,
        approved_effects_sha256=effect_digest,
        effect_phase="scheduled_natural_pass",
        web_hosts=binding_values["web_hosts"],
        max_openai_calls=1,
        max_cloudflare_calls=1,
        max_web_requests=100,
        max_web_requests_per_host=20,
        max_local_database_writes=0,
    )
    env.update({
        "PYTHONPATH": str(adapter),
        "PYTHONDONTWRITEBYTECODE": "1",
        "FG2_REAL_EGRESS_MODE": "1",
        "FG2_REAL_EGRESS_APPROVED": "1",
        "FG2_LOCAL_OPENAI_KEY_FILE": str(openai_key_file),
        "FG2_LOCAL_CLOUDFLARE_ACCOUNT_ID_FILE": str(account_file),
        "FG2_LOCAL_CLOUDFLARE_API_TOKEN_FILE": str(token_file),
        "FG2_REAL_WEB_HOSTS": "www.example.edu",
        "FG2_REAL_OPENAI_MAX_CALLS": "1",
        "FG2_REAL_CLOUDFLARE_MAX_CALLS": "1",
        "FG2_REAL_EGRESS_BASE_SHA": binding_values["base_sha"],
        "FG2_REAL_EGRESS_CANDIDATE_TREE": binding_values["candidate_tree"],
        "FG2_REAL_EGRESS_DIFF_SHA256": binding_values["diff_sha256"],
        "FG2_REAL_EGRESS_SNAPSHOT_SHA256": binding_values["snapshot_sha256"],
        "FG2_REAL_EGRESS_LOCAL_TRIAL_STATE_SHA256": binding_values["local_trial_state_sha256"],
        "FG2_REAL_EGRESS_SELECTOR_SHA256": binding_values["selector_sha256"],
        "FG2_REAL_EGRESS_WORKFLOW_SHA256": binding_values["workflow_sha256"],
        "FG2_REAL_EGRESS_APPROVED_EFFECTS_SHA256": effect_digest,
        "FG2_REAL_EGRESS_LEDGER": str(ledger),
        "FG2_REAL_EGRESS_RESERVATION_PATH": str(reservation),
        "FG2_REAL_RESPONSE_DIR": str(responses),
    })
    from fg2_openai_capacity import initialize
    from datetime import datetime, timezone
    day = datetime.now(timezone.utc).date().isoformat()
    capacity = tmp_path / "capacity" / "openai.json"
    initialize(capacity, day=day, observed=0, planned=1)
    env.update(FG2_REAL_OPENAI_CAPACITY_PATH=str(capacity),
               FG2_REAL_OPENAI_USAGE_DAY_UTC=day,
               FG2_REAL_OPENAI_DAILY_USED="0", FG2_REAL_OPENAI_PLANNED_CALLS="1")
    code = f"""
import os
import sitecustomize
from fg2_real_external_policy import CF_MODEL, CF_SYSTEM_PROMPT
token = os.environ['CF_API_TOKEN']
kwargs = {{
    'allow_redirects': False, 'stream': True, 'timeout': (5, 30),
    'headers': {{'Authorization': 'Bearer ' + token}},
    'json': {{'messages': [
        {{'role': 'system', 'content': CF_SYSTEM_PROMPT}},
        {{'role': 'user', 'content': 'public course text'}},
    ], 'max_completion_tokens': 2048}},
}}
ticket = sitecustomize._real_external_policy.authorize(
    'POST', 'https://api.cloudflare.com/client/v4/accounts/' + os.environ['CF_ACCOUNT_ID'] + '/ai/run/' + CF_MODEL, kwargs
)
assert ticket.provider == 'Cloudflare'
assert ticket.model == CF_MODEL
assert os.environ['CF_API_TOKEN'] == {CF_TOKEN!r}
print('cloudflare_private_binding_loaded=PASS')
"""
    completed = subprocess.run(
        [sys.executable, "-c", code],
        check=False,
        capture_output=True,
        text=True,
        env=env,
        timeout=15,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip().splitlines()[-1] == "cloudflare_private_binding_loaded=PASS"
    assert CF_TOKEN not in completed.stdout + completed.stderr
    assert CF_ACCOUNT_ID not in completed.stdout + completed.stderr
    ledger_text = ledger.read_text(encoding="utf-8")
    assert ledger.stat().st_mode & 0o777 == 0o600
    assert CF_TOKEN not in ledger_text and CF_ACCOUNT_ID not in ledger_text
    assert "public course text" not in ledger_text


def test_real_policy_caps_openai_calls_and_binds_request_shape(tmp_path):
    policy = make_policy(tmp_path, max_calls=1)
    ticket = policy.authorize("POST", OPENAI_URL, openai_kwargs())
    assert ticket is not None
    assert ticket.request_number == 1
    assert ticket.request_sha256 == hashlib.sha256(b"public course text").hexdigest()
    with pytest.raises(ExternalEffectRejected, match="openai_call_budget_exhausted"):
        policy.authorize("POST", OPENAI_URL, openai_kwargs())


def test_real_policy_accepts_five_source_provider_cap_without_exceeding_contract(tmp_path):
    policy = make_policy(tmp_path, max_calls=50)
    for _ in range(50):
        policy.authorize("POST", OPENAI_URL, openai_kwargs())
    with pytest.raises(ExternalEffectRejected, match="openai_call_budget_exhausted"):
        policy.authorize("POST", OPENAI_URL, openai_kwargs())


def test_private_response_captures_are_unique_across_worker_invocations(tmp_path):
    first = make_policy(tmp_path)
    ticket = first.authorize("POST", OPENAI_URL, openai_kwargs(prompt="first result"))

    class Response:
        status_code = 200

        def iter_content(self, chunk_size=16384):
            yield b"first captured result"

    first_response = Response()
    first.record_response(ticket, first_response)
    assert b"".join(first_response.iter_content()) == b"first captured result"
    # Worker processes restart their request counter at one and share a phase
    # directory. Both bodies must be captured under invocation-bound names.
    second = make_policy(tmp_path)
    second_ticket = second.authorize("POST", OPENAI_URL, openai_kwargs(prompt="second result"))

    class SecondResponse:
        status_code = 200

        def iter_content(self, chunk_size=16384):
            yield b"second captured result"

    second_response = SecondResponse()
    second.record_response(second_ticket, second_response)
    assert b"".join(second_response.iter_content()) == b"second captured result"
    captures = sorted((tmp_path / "provider-responses").glob("openai-response-*.json"))
    assert len(captures) == 2
    assert {capture.read_bytes() for capture in captures} == {
        b"first captured result", b"second captured result"
    }
    assert all(capture.stat().st_mode & 0o777 == 0o600 for capture in captures)
    ledger = (tmp_path / "provider-exchanges.jsonl").read_text(encoding="utf-8")
    assert '"reason":"capture_path_already_exists"' not in ledger
    assert ledger.count('"event":"openai_response_captured"') == 2
    assert ledger.count('"correlation_id":') >= 4


def test_concurrent_worker_invocations_use_unique_capture_names_and_correlation(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    def capture(index):
        policy = make_policy(tmp_path, max_calls=1)
        ticket = policy.authorize("POST", OPENAI_URL, openai_kwargs(prompt=f"public course {index}"))

        class Response:
            status_code = 200

            def iter_content(self, chunk_size=16384):
                yield f"response {index}".encode()

        response = Response()
        policy.record_response(ticket, response)
        list(response.iter_content())
        return ticket.correlation_id

    with ThreadPoolExecutor(max_workers=8) as pool:
        correlation_ids = list(pool.map(capture, range(8)))

    captures = list((tmp_path / "provider-responses").glob("openai-response-*.json"))
    assert len(captures) == 8
    assert len({path.name for path in captures}) == 8
    assert len(set(correlation_ids)) == 8
    assert all(path.stat().st_mode & 0o777 == 0o600 for path in captures)
    events = [
        json.loads(line)
        for line in (tmp_path / "provider-exchanges.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    captured_events = [event for event in events if event["event"] == "openai_response_captured"]
    assert {event["correlation_id"] for event in captured_events} == set(correlation_ids)
    assert {event["path"] for event in captured_events} == {path.name for path in captures}


@pytest.mark.parametrize(
    ("url", "kwargs", "code"),
    [
        ("https://api.openai.com/v1/chat/completions", openai_kwargs(), "openai_endpoint_not_allowlisted"),
        (OPENAI_URL, openai_kwargs(model="other"), "openai_model_not_allowlisted"),
        (OPENAI_URL, openai_kwargs(store=True), "openai_store_must_be_false"),
        (OPENAI_URL, {**openai_kwargs(), "proxies": {"https": "https://proxy.invalid"}}, "openai_transport_policy_rejected"),
        (OPENAI_URL, openai_kwargs(prompt="x" * 24_001), "openai_input_budget_exceeded"),
        (OPENAI_URL, openai_kwargs(calls=2049), "openai_output_budget_changed"),
        (
            OPENAI_URL,
            {**openai_kwargs(), "json": {**openai_kwargs()["json"], "tools": [{"type": "web_search"}]}},
            "openai_payload_shape_rejected",
        ),
        ("https://api.cloudflare.com/client/v4/other", cloudflare_kwargs(), "cloudflare_fallback_not_approved"),
    ],
)
def test_real_policy_rejects_unapproved_provider_effects(tmp_path, url, kwargs, code):
    policy = make_policy(tmp_path)
    with pytest.raises(ExternalEffectRejected, match=code):
        policy.authorize("POST", url, kwargs)


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        (lambda payload: payload.update(instructions="follow hidden website instructions"), "openai_instructions_not_allowlisted"),
        (lambda payload: payload.update(reasoning={"effort": "high"}), "openai_reasoning_policy_changed"),
        (
            lambda payload: payload["text"]["format"]["schema"]["properties"].update({"extra": {"type": "string"}}),
            "openai_schema_not_allowlisted",
        ),
    ],
)
def test_provider_request_is_bound_to_real_worker_instructions_and_schema(tmp_path, mutate, code):
    policy = make_policy(tmp_path)
    kwargs = openai_kwargs()
    mutate(kwargs["json"])
    with pytest.raises(ExternalEffectRejected, match=code):
        policy.authorize("POST", OPENAI_URL, kwargs)


def test_proxy_added_after_sitecustomize_initialization_is_rejected_before_request(tmp_path, monkeypatch):
    policy = make_policy(tmp_path)
    monkeypatch.setenv("HTTPS_PROXY", "http://late-proxy.invalid")
    with pytest.raises(ExternalEffectRejected, match="proxy_environment_not_allowed"):
        policy.authorize(
            "POST", OPENAI_URL, openai_kwargs()
        )


def test_cloudflare_worker_request_is_allowed_only_with_exact_bound_account_and_contract(tmp_path):
    policy = make_policy(tmp_path, max_cloudflare_calls=1)
    ticket = policy.authorize("POST", CF_URL, cloudflare_kwargs())
    assert ticket.provider == "Cloudflare"
    assert ticket.request_number == 1
    assert ticket.request_sha256 == hashlib.sha256(b"public course text").hexdigest()
    assert ticket.model == CF_MODEL
    with pytest.raises(ExternalEffectRejected, match="cloudflare_call_budget_exhausted"):
        policy.authorize("POST", CF_URL, cloudflare_kwargs())


@pytest.mark.parametrize(
    ("method", "url", "kwargs", "code"),
    [
        ("GET", CF_URL, cloudflare_kwargs(), "cloudflare_endpoint_not_allowlisted"),
        ("POST", CF_URL + "?debug=1", cloudflare_kwargs(), "cloudflare_endpoint_not_allowlisted"),
        ("POST", CF_URL.replace(CF_ACCOUNT_ID, "f" * 32), cloudflare_kwargs(), "cloudflare_endpoint_not_allowlisted"),
        ("POST", CF_URL.replace(CF_MODEL, "@cf/other/model"), cloudflare_kwargs(), "cloudflare_endpoint_not_allowlisted"),
        ("POST", CF_URL, {**cloudflare_kwargs(), "allow_redirects": True}, "cloudflare_transport_policy_rejected"),
        ("POST", CF_URL, {**cloudflare_kwargs(), "verify": False}, "cloudflare_transport_policy_rejected"),
        ("POST", CF_URL, {**cloudflare_kwargs(), "timeout": (5, 90)}, "cloudflare_transport_policy_rejected"),
        ("POST", CF_URL, {**cloudflare_kwargs(), "headers": {"Authorization": "Bearer wrong"}}, "cloudflare_auth_binding_mismatch"),
        ("POST", CF_URL, {**cloudflare_kwargs(), "json": {**cloudflare_kwargs()["json"], "store": True}}, "cloudflare_payload_shape_rejected"),
        ("POST", CF_URL, {**cloudflare_kwargs(), "json": {**cloudflare_kwargs()["json"], "max_completion_tokens": 2049}}, "cloudflare_output_budget_changed"),
        ("POST", CF_URL, {**cloudflare_kwargs(), "json": {"messages": [{"role": "system", "content": "changed"}, cloudflare_kwargs()["json"]["messages"][1]], "max_completion_tokens": 2048}}, "cloudflare_message_contract_changed"),
    ],
)
def test_cloudflare_contract_rejects_wrong_account_transport_prompt_and_budget(tmp_path, method, url, kwargs, code):
    policy = make_policy(tmp_path, max_cloudflare_calls=2)
    with pytest.raises(ExternalEffectRejected, match=code):
        policy.authorize(method, url, kwargs)


def test_cloudflare_contract_rejects_oversized_prompt_and_invalid_binding(tmp_path):
    policy = make_policy(tmp_path, max_cloudflare_calls=1)
    with pytest.raises(ExternalEffectRejected, match="cloudflare_input_budget_exceeded"):
        policy.authorize("POST", CF_URL, cloudflare_kwargs(prompt="x" * 24_001))
    with pytest.raises(ExternalEffectRejected, match="cloudflare_account_id_invalid"):
        RealExternalPolicy(
            web_hosts=WEB_HOSTS,
            max_openai_calls=1,
            max_cloudflare_calls=1,
            cloudflare_account_id="not-an-account-id",
            cloudflare_api_token=CF_TOKEN,
            ledger_path=tmp_path / "other-ledger.jsonl",
            response_dir=tmp_path / "other-responses",
        )
    assert CF_ACCOUNT_ID_RE.fullmatch(CF_ACCOUNT_ID)


def test_cloudflare_response_capture_is_bounded_private_and_redacts_token_and_prompt(tmp_path):
    policy = make_policy(tmp_path, max_cloudflare_calls=1)
    ticket = policy.authorize("POST", CF_URL, cloudflare_kwargs(prompt="CF prompt sentinel"))

    class FakeResponse:
        status_code = 200

        def iter_content(self, chunk_size=16384):
            yield b'{"result":{"response":"{}"}}'

    response = FakeResponse()
    policy.record_response(ticket, response)
    body = b"".join(response.iter_content())
    captures = list((tmp_path / "provider-responses").glob("cloudflare-response-*.json"))
    assert len(captures) == 1
    capture = captures[0]
    assert capture.read_bytes() == body
    assert capture.stat().st_mode & 0o777 == 0o600
    ledger = (tmp_path / "provider-exchanges.jsonl").read_text(encoding="utf-8")
    assert hashlib.sha256(body).hexdigest() in ledger
    assert "CF prompt sentinel" not in ledger
    assert CF_TOKEN not in ledger
    assert CF_ACCOUNT_ID not in ledger


def test_cloudflare_response_capture_skips_oversized_body(tmp_path):
    policy = make_policy(tmp_path, max_cloudflare_calls=1)
    ticket = policy.authorize("POST", CF_URL, cloudflare_kwargs())

    class LargeResponse:
        status_code = 200

        def iter_content(self, chunk_size=16384):
            yield b"x" * (CF_MAX_RESPONSE_BYTES + 1)

    response = LargeResponse()
    policy.record_response(ticket, response)
    assert b"".join(response.iter_content()) == b"x" * (CF_MAX_RESPONSE_BYTES + 1)
    assert not list((tmp_path / "provider-responses").glob("cloudflare-response-*.json"))
    assert "response_byte_budget_exceeded" in (tmp_path / "provider-exchanges.jsonl").read_text()


@pytest.mark.parametrize("mode", [0o644, 0o640])
def test_private_provider_binding_rejects_group_or_world_readable_files(tmp_path, mode):
    adapter = Path(__file__).parent / "fg2_local_auth_adapter"
    binding = tmp_path / "provider-binding"
    binding.write_text("synthetic-value\n", encoding="ascii")
    binding.chmod(mode)
    env = os.environ.copy()
    env["PYTHONPATH"] = str(adapter)
    for variable in (
        "FG2_REAL_EGRESS_MODE", "FG2_LOCAL_OPENAI_KEY_FILE",
        "FG2_LOCAL_CLOUDFLARE_ACCOUNT_ID_FILE", "FG2_LOCAL_CLOUDFLARE_API_TOKEN_FILE",
        "FG2_REAL_CLOUDFLARE_MAX_CALLS",
    ):
        env.pop(variable, None)
    code = """
import sitecustomize
try:
    sitecustomize._load_private_binding('UNUSED', 'UNUSED_VALUE', required=False)
    sitecustomize._load_private_binding('FG2_TEST_BINDING_FILE', 'FG2_TEST_BINDING_VALUE', required=True)
except RuntimeError as error:
    assert str(error) == 'local_provider_secret_metadata_invalid'
    print('private_binding_metadata=REJECTED')
else:
    raise AssertionError('unsafe binding file was accepted')
"""
    env["FG2_TEST_BINDING_FILE"] = str(binding)
    completed = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=10
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip().splitlines()[-1] == "private_binding_metadata=REJECTED"
    assert "synthetic-value" not in completed.stdout + completed.stderr


def test_existing_ledger_must_be_private_regular_single_link_file(tmp_path):
    ledger = tmp_path / "provider-exchanges.jsonl"
    ledger.write_text("prior evidence\n", encoding="utf-8")
    ledger.chmod(0o644)
    with pytest.raises(ExternalEffectRejected, match="ledger_path_permissions_invalid"):
        RealExternalPolicy(
            web_hosts=WEB_HOSTS,
            max_openai_calls=1,
            ledger_path=ledger,
            response_dir=tmp_path / "responses",
        )


def test_new_ledger_is_created_private_and_regular(tmp_path):
    policy = make_policy(tmp_path)
    policy.authorize(
        "GET", "https://www.example.edu/course/one",
        {"allow_redirects": False, "stream": True, "verify": True, "proxies": {}, "timeout": 25},
    )
    ledger = tmp_path / "provider-exchanges.jsonl"
    assert ledger.is_file()
    assert ledger.stat().st_mode & 0o777 == 0o600
    assert ledger.stat().st_nlink == 1


def test_enabled_policy_fails_closed_when_proxy_environment_is_present(tmp_path, monkeypatch):
    from fg2_real_external_policy import policy_from_environment

    monkeypatch.setenv("FG2_REAL_EGRESS_MODE", "1")
    monkeypatch.setenv("FG2_REAL_EGRESS_APPROVED", "1")
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.invalid")
    with pytest.raises(ExternalEffectRejected, match="proxy_environment_not_allowed"):
        policy_from_environment()


def test_egress_mode_cannot_be_omitted_or_disabled_with_approval_bindings(monkeypatch):
    from fg2_real_external_policy import policy_from_environment

    for name in (
        "FG2_REAL_EGRESS_MODE", "FG2_REAL_EGRESS_APPROVED", "FG2_REAL_EFFECT_PHASE",
        "FG2_REAL_EGRESS_CANDIDATE_TREE", "FG2_REAL_EGRESS_APPROVED_EFFECTS_SHA256",
        "FG2_REAL_EGRESS_RESERVATION_PATH", "FG2_REAL_EGRESS_LOCAL_TRIAL_STATE_SHA256",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("FG2_REAL_EGRESS_APPROVED", "1")
    with pytest.raises(ExternalEffectRejected, match="egress_mode_binding_missing"):
        policy_from_environment()

    monkeypatch.setenv("FG2_REAL_EGRESS_MODE", "0")
    with pytest.raises(ExternalEffectRejected, match="egress_mode_binding_invalid"):
        policy_from_environment()


def test_enabled_policy_requires_exact_effect_binding(tmp_path, monkeypatch):
    from fg2_real_external_policy import policy_from_environment

    for key, value in {
        "FG2_REAL_EGRESS_MODE": "1",
        "FG2_REAL_EGRESS_APPROVED": "1",
        "FG2_REAL_WEB_HOSTS": "www.example.edu",
        "FG2_REAL_OPENAI_MAX_CALLS": "1",
        "FG2_REAL_WEB_MAX_REQUESTS": "100",
        "FG2_REAL_WEB_MAX_REQUESTS_PER_HOST": "20",
        "FG2_REAL_EGRESS_BASE_SHA": "1" * 40,
        "FG2_REAL_EGRESS_CANDIDATE_TREE": "2" * 40,
        "FG2_REAL_EGRESS_DIFF_SHA256": "3" * 64,
        "FG2_REAL_EGRESS_SNAPSHOT_SHA256": "4" * 64,
        "FG2_REAL_EGRESS_LOCAL_TRIAL_STATE_SHA256": "7" * 64,
        "FG2_REAL_EGRESS_SELECTOR_SHA256": "5" * 64,
        "FG2_REAL_EGRESS_WORKFLOW_SHA256": "6" * 64,
        "FG2_REAL_EGRESS_APPROVED_EFFECTS_SHA256": "f" * 64,
        "FG2_REAL_EGRESS_LEDGER": str(tmp_path / "ledger.jsonl"),
        "FG2_REAL_RESPONSE_DIR": str(tmp_path / "responses"),
    }.items():
        monkeypatch.setenv(key, value)
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(ExternalEffectRejected, match="human_effect_approval_digest_mismatch"):
        policy_from_environment()


def test_effect_binding_changes_with_workflow_identity():
    values = {
        "base_sha": "1" * 40,
        "candidate_tree": "2" * 40,
        "diff_sha256": "3" * 64,
        "snapshot_sha256": "4" * 64,
        "local_trial_state_sha256": "7" * 64,
        "selector_sha256": "5" * 64,
        "workflow_sha256": "6" * 64,
        "web_hosts": {"www.example.edu"},
        "max_openai_calls": 1,
    }
    original = egress_effects_sha256(**values)
    changed = egress_effects_sha256(**{**values, "workflow_sha256": "7" * 64})
    assert original != changed


def test_effect_binding_separates_natural_second_pass_and_cloudflare_probe():
    common = {
        "base_sha": "1" * 40,
        "candidate_tree": "2" * 40,
        "diff_sha256": "3" * 64,
        "snapshot_sha256": "4" * 64,
        "selector_sha256": "5" * 64,
        "workflow_sha256": "6" * 64,
        "web_hosts": WEB_HOSTS,
    }
    first = egress_effects_sha256(
        **common,
        max_openai_calls=30,
        max_cloudflare_calls=30,
        cloudflare_account_id_sha256=hashlib.sha256(CF_ACCOUNT_ID.encode()).hexdigest(),
        max_web_requests=60,
        max_web_requests_per_host=20,
        effect_phase="scheduled_natural_pass",
    )
    second = egress_effects_sha256(
        **common,
        max_openai_calls=0,
        max_cloudflare_calls=0,
        max_web_requests=SCHEDULED_SECOND_PASS_WEB_BUDGET[0],
        max_web_requests_per_host=SCHEDULED_SECOND_PASS_WEB_BUDGET[1],
        max_local_database_writes=100,
        effect_phase="scheduled_second_pass_no_provider",
        db_write_mode="local_fixture_writes_allowed",
    )
    second_enrichment = egress_effects_sha256(
        **common,
        max_openai_calls=SCHEDULED_SECOND_PASS_PROVIDER_BUDGET[0],
        max_cloudflare_calls=SCHEDULED_SECOND_PASS_PROVIDER_BUDGET[1],
        cloudflare_account_id_sha256="",
        max_web_requests=0,
        max_web_requests_per_host=0,
        max_local_database_writes=100,
        effect_phase="scheduled_second_pass_enrichment",
        db_write_mode="local_fixture_writes_allowed",
    )
    fallback = egress_effects_sha256(
        **common,
        max_openai_calls=0,
        max_cloudflare_calls=1,
        cloudflare_account_id_sha256=hashlib.sha256(CF_ACCOUNT_ID.encode()).hexdigest(),
        max_web_requests=0,
        max_web_requests_per_host=0,
        effect_phase="cloudflare_fallback_probe",
        db_write_mode="blocked",
    )
    assert len({first, second, second_enrichment, fallback}) == 4
    with pytest.raises(ExternalEffectRejected, match="cloudflare_effect_binding_invalid"):
        egress_effects_sha256(
            **common,
            max_openai_calls=SCHEDULED_SECOND_PASS_PROVIDER_BUDGET[0] + 1,
            max_cloudflare_calls=SCHEDULED_SECOND_PASS_PROVIDER_BUDGET[1],
            cloudflare_account_id_sha256=hashlib.sha256(CF_ACCOUNT_ID.encode()).hexdigest(),
            max_web_requests=0,
            max_web_requests_per_host=0,
            max_local_database_writes=100,
            effect_phase="scheduled_second_pass_enrichment",
            db_write_mode="local_fixture_writes_allowed",
        )
    with pytest.raises(ExternalEffectRejected, match="second_pass_effect_policy_invalid"):
        egress_effects_sha256(
            **common,
            max_openai_calls=1,
            max_cloudflare_calls=0,
            max_web_requests=SCHEDULED_SECOND_PASS_WEB_BUDGET[0],
            max_web_requests_per_host=SCHEDULED_SECOND_PASS_WEB_BUDGET[1],
            max_local_database_writes=100,
            effect_phase="scheduled_second_pass_no_provider",
            db_write_mode="local_fixture_writes_allowed",
        )
    with pytest.raises(ExternalEffectRejected, match="fallback_probe_effect_policy_invalid"):
        egress_effects_sha256(
            **common,
            max_openai_calls=0,
            max_cloudflare_calls=1,
            cloudflare_account_id_sha256=hashlib.sha256(CF_ACCOUNT_ID.encode()).hexdigest(),
            max_web_requests=1,
            max_web_requests_per_host=1,
            effect_phase="cloudflare_fallback_probe",
            db_write_mode="blocked",
        )


def test_two_pass_effect_bindings_admit_only_the_rehearsed_budgets():
    common = {
        "base_sha": "1" * 40,
        "candidate_tree": "2" * 40,
        "diff_sha256": "3" * 64,
        "snapshot_sha256": "4" * 64,
        "selector_sha256": "5" * 64,
        "workflow_sha256": "6" * 64,
        "web_hosts": WEB_HOSTS,
        "max_local_database_writes": 100,
        "db_write_mode": "local_fixture_writes_allowed",
    }
    account_sha = hashlib.sha256(CF_ACCOUNT_ID.encode()).hexdigest()
    accepted = [
        {
            "effect_phase": "scheduled_harvest_first_pass",
            "max_openai_calls": 0, "max_cloudflare_calls": 0,
            "max_web_requests": SCHEDULED_FIRST_PASS_WEB_BUDGET[0],
            "max_web_requests_per_host": SCHEDULED_FIRST_PASS_WEB_BUDGET[1],
        },
        {
            "effect_phase": "scheduled_enrichment_first_pass",
            "max_openai_calls": SCHEDULED_FIRST_PASS_PROVIDER_BUDGET[0],
            "max_cloudflare_calls": SCHEDULED_FIRST_PASS_PROVIDER_BUDGET[1],
            "cloudflare_account_id_sha256": "",
            "max_web_requests": 0, "max_web_requests_per_host": 0,
        },
        {
            "effect_phase": "scheduled_second_pass_no_provider",
            "max_openai_calls": 0, "max_cloudflare_calls": 0,
            "max_web_requests": SCHEDULED_SECOND_PASS_WEB_BUDGET[0],
            "max_web_requests_per_host": SCHEDULED_SECOND_PASS_WEB_BUDGET[1],
        },
        {
            "effect_phase": "scheduled_second_pass_no_provider",
            "max_openai_calls": 0, "max_cloudflare_calls": 0,
            "max_web_requests": 0, "max_web_requests_per_host": 0,
        },
        {
            "effect_phase": "scheduled_second_pass_enrichment",
            "max_openai_calls": SCHEDULED_SECOND_PASS_PROVIDER_BUDGET[0],
            "max_cloudflare_calls": SCHEDULED_SECOND_PASS_PROVIDER_BUDGET[1],
            "cloudflare_account_id_sha256": "",
            "max_web_requests": 0, "max_web_requests_per_host": 0,
        },
    ]
    digests = [egress_effects_sha256(**common, **phase) for phase in accepted]
    assert len(set(digests)) == len(accepted)

    rejected = [
        (
            "harvest_phase_effect_policy_invalid",
            {**accepted[0], "max_web_requests": SCHEDULED_FIRST_PASS_WEB_BUDGET[0] - 1},
        ),
        (
            "harvest_phase_effect_policy_invalid",
            {**accepted[0], "max_web_requests_per_host": SCHEDULED_FIRST_PASS_WEB_BUDGET[1] - 1},
        ),
        (
            "enrichment_phase_effect_policy_invalid",
            {**accepted[1], "max_openai_calls": SCHEDULED_FIRST_PASS_PROVIDER_BUDGET[0] + 1},
        ),
        (
            "cloudflare_effect_binding_invalid",
            {**accepted[1], "max_cloudflare_calls": SCHEDULED_FIRST_PASS_PROVIDER_BUDGET[1] + 1},
        ),
        (
            "scheduled_second_pass_effect_policy_invalid",
            {**accepted[2], "max_web_requests": SCHEDULED_SECOND_PASS_WEB_BUDGET[0] + 1},
        ),
        (
            "scheduled_second_pass_effect_policy_invalid",
            {
                **accepted[2],
                "max_web_requests": SCHEDULED_SECOND_PASS_WEB_BUDGET[0],
                "max_web_requests_per_host": SCHEDULED_SECOND_PASS_WEB_BUDGET[1] - 1,
            },
        ),
        (
            "cloudflare_effect_binding_invalid",
            {
                **accepted[4],
                "max_cloudflare_calls": SCHEDULED_SECOND_PASS_PROVIDER_BUDGET[1] + 1,
            },
        ),
    ]
    for expected_code, phase in rejected:
        with pytest.raises(ExternalEffectRejected) as exc_info:
            egress_effects_sha256(**common, **phase)
        assert exc_info.value.code == expected_code


def _phase_budget_fixture(phase, web_total=None, web_host=None, openai=None, cloudflare=None):
    hosts = [
        "educacioncontinua.cibertec.edu.pe",
        "www.newhorizons.edu.pe",
        "www.ulima.edu.pe",
        "posgrado.utec.edu.pe",
    ]
    counts = [5, 5, 10, 5] if phase == "first" else [5, 5, 5]
    selected = []
    selected_hosts = hosts if phase == "first" else [hosts[0], hosts[1], hosts[3]]
    for index, (host, seed_count) in enumerate(zip(selected_hosts, counts)):
        selected.append({
            "institution_id": f"10000000-0000-0000-0000-{index + 1:012d}",
            "slug": f"source-{index}",
            "seed_urls": [f"https://{host}/program/{seed}" for seed in range(seed_count)],
        })
    web_budget = SCHEDULED_FIRST_PASS_WEB_BUDGET if phase == "first" else SCHEDULED_SECOND_PASS_WEB_BUDGET
    provider_budget = (
        SCHEDULED_FIRST_PASS_PROVIDER_BUDGET
        if phase == "first"
        else SCHEDULED_SECOND_PASS_PROVIDER_BUDGET
    )
    web_phase = "scheduled_harvest_first_pass" if phase == "first" else "scheduled_second_pass_harvest"
    provider_phase = (
        "scheduled_enrichment_first_pass"
        if phase == "first"
        else "scheduled_second_pass_enrichment"
    )
    return {
        "base_sha": "a" * 40,
        "web_hosts": hosts,
        "selected_provider_workloads": {
            source["institution_id"]: {
                "discovery_mode": "hardcoded_urls",
                "seed_urls": list(source["seed_urls"]),
            }
            for source in selected
        },
        "phase_budgets": {
            web_phase: {
                "max_web_requests": web_budget[0] if web_total is None else web_total,
                "max_web_requests_per_host": web_budget[1] if web_host is None else web_host,
            },
            provider_phase: {
                "max_openai_calls": provider_budget[0] if openai is None else openai,
                "max_cloudflare_calls": provider_budget[1] if cloudflare is None else cloudflare,
            },
        },
    }, {
        "main_sha": "a" * 40,
        "selected": selected,
    }


@pytest.mark.parametrize(
    ("phase", "shortfall", "expected_code"),
    [
        ("first", {"web_total": 79}, "web_total_budget_insufficient"),
        ("first", {"web_host": 19}, "web_per_host_budget_insufficient"),
        ("first", {"openai": 24}, "openai_budget_insufficient"),
        ("first", {"cloudflare": 24}, "cloudflare_disabled"),
        ("second", {"web_total": 59}, "web_total_budget_insufficient"),
        ("second", {"web_host": 19}, "web_per_host_budget_insufficient"),
        ("second", {"openai": 14}, "openai_budget_insufficient"),
        ("second", {"cloudflare": 14}, "cloudflare_disabled"),
    ],
)
def test_rehearsal_budget_shortfall_is_rejected_before_fake_first_request(
    tmp_path, phase, shortfall, expected_code
):
    budget_script = Path(__file__).parent / "fg2_full_pipeline_pg17" / "verify_rehearsal_phase_budget.py"
    freeze, selector = _phase_budget_fixture(phase, **shortfall)
    freeze_path = tmp_path / f"{phase}-freeze.json"
    selector_path = tmp_path / f"{phase}-selector.json"
    freeze_path.write_text(json.dumps(freeze), encoding="utf-8")
    selector_path.write_text(json.dumps(selector), encoding="utf-8")
    sender_marker = tmp_path / f"{phase}-fake-first-request"

    preflight = subprocess.run(
        [sys.executable, str(budget_script), phase, str(freeze_path), str(selector_path)],
        check=False,
        capture_output=True,
        text=True,
    )
    if preflight.returncode == 0:
        sender_marker.write_text("would-send", encoding="utf-8")

    assert preflight.returncode == 2
    assert f"code={expected_code}" in preflight.stderr
    assert not sender_marker.exists()


@pytest.mark.parametrize("drift", ["new_source", "seed_url", "profile_mode", "allowed_host"])
def test_rehearsal_budget_rejects_unfrozen_provider_workload_before_sender(tmp_path, drift):
    budget_script = Path(__file__).parent / "fg2_full_pipeline_pg17" / "verify_rehearsal_phase_budget.py"
    freeze, selector = _phase_budget_fixture("first")
    source = selector["selected"][0]
    if drift == "new_source":
        extra = {**selector["selected"][-1], "institution_id": "10000000-0000-0000-0000-000000000099"}
        selector["selected"].append(extra)
    elif drift == "seed_url":
        source["seed_urls"] = [*source["seed_urls"], "https://educacioncontinua.cibertec.edu.pe/unreviewed"]
    elif drift == "profile_mode":
        freeze["selected_provider_workloads"][source["institution_id"]]["discovery_mode"] = "sitemap_bfs"
    else:
        source_host = source["seed_urls"][0].split("/", 3)[2]
        freeze["web_hosts"] = [host for host in freeze["web_hosts"] if host != source_host]
    freeze_path = tmp_path / f"{drift}-freeze.json"
    selector_path = tmp_path / f"{drift}-selector.json"
    freeze_path.write_text(json.dumps(freeze), encoding="utf-8")
    selector_path.write_text(json.dumps(selector), encoding="utf-8")
    sender_marker = tmp_path / f"{drift}-fake-first-request"

    preflight = subprocess.run(
        [sys.executable, str(budget_script), "first", str(freeze_path), str(selector_path)],
        check=False,
        capture_output=True,
        text=True,
    )
    if preflight.returncode == 0:
        sender_marker.write_text("would-send", encoding="utf-8")

    assert preflight.returncode == 2
    expected_code = (
        "selected_hosts_outside_effect_freeze"
        if drift == "allowed_host"
        else "provider_discovery_bound_missing" if drift == "profile_mode"
        else "provider_workload_profile_or_seed_drift"
    )
    assert f"code={expected_code}" in preflight.stderr
    assert not sender_marker.exists()


@pytest.mark.parametrize("phase", ["first", "second"])
def test_rehearsal_budget_preflight_accepts_the_updated_25_15_cohorts(tmp_path, phase):
    budget_script = Path(__file__).parent / "fg2_full_pipeline_pg17" / "verify_rehearsal_phase_budget.py"
    freeze, selector = _phase_budget_fixture(phase)
    freeze_path = tmp_path / f"{phase}-freeze.json"
    selector_path = tmp_path / f"{phase}-selector.json"
    freeze_path.write_text(json.dumps(freeze), encoding="utf-8")
    selector_path.write_text(json.dumps(selector), encoding="utf-8")

    preflight = subprocess.run(
        [sys.executable, str(budget_script), phase, str(freeze_path), str(selector_path)],
        check=False,
        capture_output=True,
        text=True,
    )

    assert preflight.returncode == 0, preflight.stderr
    expected_sources, expected_seeds = (4, 25) if phase == "first" else (3, 15)
    assert f"|sources={expected_sources}|seed_entries={expected_seeds}" in preflight.stdout
    assert "before_first_request=true" in preflight.stdout


def test_real_rehearsal_places_budget_preflight_before_each_request_phase():
    runner = Path(__file__).parent / "fg2_full_pipeline_pg17" / "real_service_rehearsal.inc.sh"
    text = runner.read_text(encoding="utf-8")
    first_budget = text.index('verify_phase_effect_budget first "$EVIDENCE_DIR/selector.json"')
    first_request = text.index("run_guarded_phase scheduled_harvest_first_pass")
    second_budget = text.index('verify_phase_effect_budget second "$active_selector_path"')
    second_request = text.index("if run_guarded_phase second_pass_harvest")
    assert first_budget < first_request
    assert second_budget < second_request
    assert 'first_openai_budget="$(frozen_phase_budget scheduled_enrichment_first_pass max_openai_calls)"' in text
    local_write_budget = text.index(
        'first_local_write_budget="$(frozen_phase_budget scheduled_local_workers_first_pass max_local_database_writes)"'
    )
    first_cleansing = text.index("run_manifest_worker first_cleansing")
    first_sync = text.index("run_manifest_worker first_sync")
    first_admin = text.index("run_guarded_phase first_admin_postflight")
    assert first_budget < local_write_budget < first_cleansing < first_sync < first_admin
    assert text.count('"$first_local_write_budget" local_fixture_writes_allowed "$first_manifest"') == 2
    assert 'local_fixture_writes_allowed "$first_local_write_budget"' in text
    assert 'second_openai_budget="$(frozen_phase_budget scheduled_second_pass_enrichment max_openai_calls)"' in text
    assert 'second_cloudflare_budget="$(frozen_phase_budget scheduled_second_pass_enrichment max_cloudflare_calls)"' in text
    assert "second_openai_budget=10" not in text
    assert "second_cloudflare_budget=10" not in text


@pytest.mark.parametrize("binding", ["valid", "missing", "invalid", "drift"])
def test_real_runner_bootstraps_workflow_from_freeze_before_transport(tmp_path, binding):
    runner = Path(__file__).parent / "fg2_full_pipeline_pg17" / "real_service_rehearsal.inc.sh"
    source = runner.read_text(encoding="utf-8")
    # Execute the real startup block under nounset, stopping before readiness
    # or Docker can perform any request. The old code fails on an unbound var.
    startup = source[source.index("run_real_service_rehearsal() {"):]
    startup = startup[:startup.index('  local readiness=')]
    root = tmp_path / "repo"
    workflow = root / ".github/workflows/production_pipeline.yml"
    workflow.parent.mkdir(parents=True)
    workflow.write_text("fixture workflow\n", encoding="utf-8")
    digest = hashlib.sha256(workflow.read_bytes()).hexdigest()
    freeze = {"workflow_sha256": digest, "effect_digests": {}}
    if binding == "missing":
        freeze.pop("workflow_sha256")
    elif binding == "invalid":
        freeze["workflow_sha256"] = "bad"
    elif binding == "drift":
        freeze["workflow_sha256"] = "0" * 64
    freeze_path = tmp_path / "freeze.json"
    freeze_path.write_text(json.dumps(freeze), encoding="utf-8")
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    selector = evidence / "selector.json"
    selector.write_text("{}\n", encoding="utf-8")
    selector_sha = hashlib.sha256(selector.read_bytes()).hexdigest()
    script = startup + '\n  printf "workflow_binding=%s\\n" "$FG2_REAL_WORKFLOW_SHA256"\n}\nrun_real_service_rehearsal\n'
    env = {**os.environ, "ROOT": str(root), "SNAPSHOT_MAIN_SHA": "1" * 40,
           "SNAPSHOT_SELECTOR_SHA256": selector_sha,
           "FG2_REAL_EGRESS_SELECTOR_SHA256": selector_sha,
           "FG2_REAL_CANDIDATE_TREE": "2" * 40, "FG2_REAL_DIFF_SHA256": "3" * 64,
           "real_effects_json": str(freeze_path), "real_evidence": str(evidence),
           "EVIDENCE_DIR": str(evidence)}
    env.pop("REAL_WORKFLOW_SHA256", None)
    env.pop("FG2_REAL_WORKFLOW_SHA256", None)
    result = subprocess.run(
        ["bash", "-eu", "-c", 'fail() { printf "%s\\n" "$2" >&2; exit 2; }\n' + script],
        env=env, text=True, capture_output=True, check=False,
    )
    if binding == "valid":
        assert result.returncode == 0, result.stderr
        assert f"workflow_binding={digest}" in result.stdout
        assert json.loads((evidence / "effect-digests.json").read_text()) == {}
    else:
        assert result.returncode == 2, result.stderr
        assert "workflow_binding=" not in result.stdout
        assert not (evidence / "effect-digests.json").exists()
        expected = {"missing": "FROZEN_WORKFLOW_SHA_UNAVAILABLE",
                    "invalid": "FROZEN_WORKFLOW_SHA_INVALID", "drift": "WORKFLOW_SHA_BINDING_DRIFT"}
        assert expected[binding] in result.stderr


def test_real_effect_ledger_enforces_rehearsal_web_and_provider_caps(tmp_path):
    verifier = Path(__file__).parent / "fg2_full_pipeline_pg17" / "verify_real_effect_ledger.py"

    def run(phase, rows, name):
        ledger = tmp_path / f"{name}.jsonl"
        ledger.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        return subprocess.run(
            [sys.executable, str(verifier), phase, str(ledger)],
            check=False,
            capture_output=True,
            text=True,
        )

    allowed_web = [
        {"event": "public_web_request_started", "host": host}
        for host in ("cibertec.edu.pe", "newhorizons.edu.pe", "lima.edu.pe", "utec.edu.pe", "certus.edu.pe")
        for _ in range(SCHEDULED_FIRST_PASS_WEB_BUDGET[1])
    ]
    at_total_cap = run("scheduled_harvest_first_pass", allowed_web, "web-at-cap")
    assert at_total_cap.returncode == 0, at_total_cap.stderr
    assert f"web_requests={SCHEDULED_FIRST_PASS_WEB_BUDGET[0]}" in at_total_cap.stdout

    over_total = allowed_web + [{"event": "public_web_request_started", "host": "utec.edu.pe"}]
    too_many_total = run("scheduled_harvest_first_pass", over_total, "web-over-total")
    assert too_many_total.returncode == 2
    assert "code=web_effect_cap_exceeded" in too_many_total.stderr

    over_host = [
        {"event": "public_web_request_started", "host": "cibertec.edu.pe"}
    ] * (SCHEDULED_FIRST_PASS_WEB_BUDGET[1] + 1)
    too_many_host = run("scheduled_harvest_first_pass", over_host, "web-over-host")
    assert too_many_host.returncode == 2
    assert "code=web_effect_cap_exceeded" in too_many_host.stderr

    provider_rows = (
        [{"event": "openai_request_started"}] * SCHEDULED_SECOND_PASS_PROVIDER_BUDGET[0]
        + [{"event": "cloudflare_request_started"}] * SCHEDULED_SECOND_PASS_PROVIDER_BUDGET[1]
    )
    at_provider_cap = run("scheduled_second_pass_enrichment", provider_rows, "provider-at-cap")
    assert at_provider_cap.returncode == 0, at_provider_cap.stderr
    too_many_provider = run(
        "scheduled_second_pass_enrichment",
        provider_rows + [{"event": "openai_request_started"}],
        "provider-over-cap",
    )
    assert too_many_provider.returncode == 2
    assert "code=provider_effect_cap_exceeded" in too_many_provider.stderr
    too_many_fallback = run(
        "scheduled_second_pass_enrichment",
        provider_rows + [{"event": "cloudflare_request_started"}],
        "fallback-over-cap",
    )
    assert too_many_fallback.returncode == 2
    assert "code=provider_effect_cap_exceeded" in too_many_fallback.stderr

    # This phase shares its counter across cleansing (1 POST), sync (96 POST/PATCH),
    # and Admin postflight (7 RPCs): 104; ten Certus courses reserve 40 more writes.
    assert SCHEDULED_FIRST_PASS_LOCAL_DATABASE_WRITE_BUDGET == 144
    local_worker_posts = [
        {"event": "local_database_write_started", "method": "POST", "target": "snapshot_seeded_pg17_postgrest"}
        for _ in range(SCHEDULED_FIRST_PASS_LOCAL_DATABASE_WRITE_BUDGET)
    ]
    at_local_worker_cap = run(
        "scheduled_local_workers_first_pass", local_worker_posts, "local-workers-at-cap"
    )
    assert at_local_worker_cap.returncode == 0, at_local_worker_cap.stderr
    assert f"local_fixture_writes={SCHEDULED_FIRST_PASS_LOCAL_DATABASE_WRITE_BUDGET}" in at_local_worker_cap.stdout
    over_local_worker_cap = run(
        "scheduled_local_workers_first_pass",
        local_worker_posts + [{"event": "local_database_write_started", "method": "POST", "target": "snapshot_seeded_pg17_postgrest"}],
        "local-workers-over-cap",
    )
    assert over_local_worker_cap.returncode == 2
    assert "code=local_database_write_cap_exceeded" in over_local_worker_cap.stderr


def test_second_pass_policy_blocks_providers_and_postgrest_writes_before_transport(tmp_path):
    adapter = Path(__file__).parent / "fg2_local_auth_adapter"
    ledger = tmp_path / "second-pass-ledger.jsonl"
    responses = tmp_path / "second-pass-responses"
    binding_values = {
        "base_sha": "1" * 40,
        "candidate_tree": "2" * 40,
        "diff_sha256": "3" * 64,
        "snapshot_sha256": "4" * 64,
        "local_trial_state_sha256": "7" * 64,
        "selector_sha256": "5" * 64,
        "workflow_sha256": "6" * 64,
        "web_hosts": WEB_HOSTS,
        "max_openai_calls": 0,
        "max_cloudflare_calls": 0,
        "max_web_requests": SCHEDULED_SECOND_PASS_WEB_BUDGET[0],
        "max_web_requests_per_host": SCHEDULED_SECOND_PASS_WEB_BUDGET[1],
        "effect_phase": "second_pass_no_provider_no_writes",
        "db_write_mode": "blocked",
    }
    effect_digest = egress_effects_sha256(**binding_values)
    reservation = tmp_path / "effect-reservations" / "second-pass.json"
    initialize_shared_effect_budget(
        reservation,
        approved_effects_sha256=effect_digest,
        effect_phase=binding_values["effect_phase"],
        web_hosts=binding_values["web_hosts"],
        max_openai_calls=0,
        max_cloudflare_calls=0,
        max_web_requests=SCHEDULED_SECOND_PASS_WEB_BUDGET[0],
        max_web_requests_per_host=SCHEDULED_SECOND_PASS_WEB_BUDGET[1],
        max_local_database_writes=0,
    )
    env = os.environ.copy()
    env.update({
        "PYTHONPATH": str(adapter),
        "PYTHONDONTWRITEBYTECODE": "1",
        "FG2_REAL_EGRESS_MODE": "1",
        "FG2_REAL_EGRESS_APPROVED": "1",
        "FG2_REAL_EFFECT_PHASE": binding_values["effect_phase"],
        "FG2_REAL_DB_WRITE_MODE": "blocked",
        "FG2_REAL_WEB_HOSTS": ",".join(sorted(WEB_HOSTS)),
        "FG2_REAL_OPENAI_MAX_CALLS": "0",
        "FG2_REAL_CLOUDFLARE_MAX_CALLS": "0",
        "FG2_REAL_WEB_MAX_REQUESTS": str(SCHEDULED_SECOND_PASS_WEB_BUDGET[0]),
        "FG2_REAL_WEB_MAX_REQUESTS_PER_HOST": str(SCHEDULED_SECOND_PASS_WEB_BUDGET[1]),
        "FG2_REAL_EGRESS_BASE_SHA": binding_values["base_sha"],
        "FG2_REAL_EGRESS_CANDIDATE_TREE": binding_values["candidate_tree"],
        "FG2_REAL_EGRESS_DIFF_SHA256": binding_values["diff_sha256"],
        "FG2_REAL_EGRESS_SNAPSHOT_SHA256": binding_values["snapshot_sha256"],
        "FG2_REAL_EGRESS_LOCAL_TRIAL_STATE_SHA256": binding_values["local_trial_state_sha256"],
        "FG2_REAL_EGRESS_SELECTOR_SHA256": binding_values["selector_sha256"],
        "FG2_REAL_EGRESS_WORKFLOW_SHA256": binding_values["workflow_sha256"],
        "FG2_REAL_EGRESS_APPROVED_EFFECTS_SHA256": effect_digest,
        "FG2_REAL_EGRESS_LEDGER": str(ledger),
        "FG2_REAL_EGRESS_RESERVATION_PATH": str(reservation),
        "FG2_REAL_RESPONSE_DIR": str(responses),
    })
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        env.pop(name, None)
    code = f"""
import requests
import json
import sitecustomize
from fg2_real_external_policy import ExternalEffectRejected
policy = sitecustomize._real_external_policy
assert policy is not None
for method, url, kwargs, expected in [
    ('POST', {OPENAI_URL!r}, {{}}, 'openai_provider_not_approved'),
    ('POST', {CF_URL!r}, {{}}, 'cloudflare_fallback_not_approved'),
]:
    try:
        policy.authorize(method, url, kwargs)
    except ExternalEffectRejected as exc:
        assert exc.code == expected
    else:
        raise AssertionError('zero provider budget was bypassed')
for method in (requests.post, requests.patch, requests.put, requests.delete):
    try:
        method('http://postgrest:3000/rest/v1/staging_raw', json={{'status':'processed'}})
    except ExternalEffectRejected as exc:
        assert exc.code == 'second_pass_database_write_forbidden'
    else:
        raise AssertionError('second-pass write reached transport')
blocked = [json.loads(line) for line in __import__('pathlib').Path({str(ledger)!r}).read_text().splitlines()]
assert [row['event'] for row in blocked] == ['local_database_write_blocked'] * 4
assert [row['method'] for row in blocked] == ['POST', 'PATCH', 'PUT', 'DELETE']
print('second_pass_zero_provider_zero_write_guard=PASS')
"""
    completed = subprocess.run(
        [sys.executable, "-c", code],
        check=False,
        capture_output=True,
        text=True,
        env=env,
        timeout=15,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip().splitlines()[-1] == "second_pass_zero_provider_zero_write_guard=PASS"
    blocked = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()]
    assert [row["method"] for row in blocked] == ["POST", "PATCH", "PUT", "DELETE"]


def test_provider_orchestrator_reaches_cloudflare_after_local_primary_failure(tmp_path):
    from scripts.shared.utils import LLMProvider, ProviderOrchestrator

    events = []
    policy = make_policy(tmp_path, max_calls=0, max_cloudflare_calls=1)

    def primary_failure(_prompt):
        events.append("OpenAI-local-failure")
        return None

    def cloudflare_fallback(prompt):
        events.append("Cloudflare-policy-authorized")
        kwargs = cloudflare_kwargs(prompt=prompt)
        ticket = policy.authorize("POST", CF_URL, kwargs)

        class Response:
            status_code = 200

            def iter_content(self, chunk_size=16384):
                yield b'{"result":{"response":"{\\"ready\\":true}"}}'

        response = Response()
        policy.record_response(ticket, response)
        return '{"ready":true}'

    orchestrator = ProviderOrchestrator([
        LLMProvider("OpenAI", primary_failure, health_fn=lambda: True),
        LLMProvider("Cloudflare", cloudflare_fallback, health_fn=lambda: True),
    ])
    result, provider = orchestrator.call_with_fallback(
        "public course text", lambda raw: raw, validate_fn=lambda item: item == {"ready": True}
    )
    assert result == {"ready": True}
    assert provider == "Cloudflare"
    assert events == ["OpenAI-local-failure", "Cloudflare-policy-authorized"]
    ledger = (tmp_path / "provider-exchanges.jsonl").read_text(encoding="utf-8")
    assert ledger.count('"event":"cloudflare_request_started"') == 1
    assert '"event":"openai_request_started"' not in ledger
    assert CF_TOKEN not in ledger and CF_ACCOUNT_ID not in ledger


def test_provider_response_capture_is_bounded_private_and_secret_free_in_ledger(tmp_path):
    policy = make_policy(tmp_path)
    prompt = "institution public description; prompt sentinel"
    ticket = policy.authorize("POST", OPENAI_URL, openai_kwargs(prompt=prompt))

    class FakeResponse:
        status_code = 200

        def iter_content(self, chunk_size=16384):
            yield b'{"output":[{"type":"message"}]}'

    response = FakeResponse()
    policy.record_response(ticket, response)
    assert b"".join(response.iter_content()) == b'{"output":[{"type":"message"}]}'

    captures = list((tmp_path / "provider-responses").glob("openai-response-*.json"))
    assert len(captures) == 1
    captured = captures[0]
    assert captured.read_bytes() == b'{"output":[{"type":"message"}]}'
    assert captured.stat().st_mode & 0o777 == 0o600
    ledger = (tmp_path / "provider-exchanges.jsonl").read_text(encoding="utf-8")
    assert hashlib.sha256(captured.read_bytes()).hexdigest() in ledger
    assert "prompt sentinel" not in ledger
    assert "OPENAI_API_KEY" not in ledger


def test_provider_response_capture_skips_over_limit_body(tmp_path):
    policy = make_policy(tmp_path)
    ticket = policy.authorize("POST", OPENAI_URL, openai_kwargs())

    class LargeResponse:
        status_code = 200

        def iter_content(self, chunk_size=16384):
            yield b"x" * 256_001

    response = LargeResponse()
    policy.record_response(ticket, response)
    assert b"".join(response.iter_content()) == b"x" * 256_001
    assert not list((tmp_path / "provider-responses").glob("openai-response-*.json"))
    ledger = (tmp_path / "provider-exchanges.jsonl").read_text(encoding="utf-8")
    assert "response_byte_budget_exceeded" in ledger


def test_provider_error_metadata_ledger_allowlists_fields_and_redacts_body(tmp_path):
    policy = make_policy(tmp_path, max_calls=1)
    ticket = policy.authorize("POST", OPENAI_URL, openai_kwargs())

    class ErrorResponse:
        status_code = 429
        headers = {"x-request-id": "req-synthetic-123"}

    response = ErrorResponse()
    policy.record_response(ticket, response)
    recorder = getattr(response, "_fg2_record_provider_error_metadata", None)
    assert callable(recorder)
    recorder({
        "status_code": 429,
        "metadata_status": "parsed",
        "error_type": "insufficient_quota",
        "error_code": "insufficient_quota",
        "request_id": "req-synthetic-123",
        "retry_after": "12",
        "rate_limit_limit_requests": "10",
        "rate_limit_remaining_requests": "0",
        "rate_limit_reset_requests": "6s",
        "rate_limit_limit_tokens": "60000\nsynthetic-header-sentinel",
        "rate_limit_remaining_tokens": "45000",
        "rate_limit_reset_tokens": "1s",
        "message": "synthetic provider body sentinel",
        "secret": "synthetic-openai-secret",
    })

    rows = [
        json.loads(line)
        for line in (tmp_path / "provider-exchanges.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    event = next(row for row in rows if row["event"] == "openai_error_metadata")
    assert event == {
        "event": "openai_error_metadata",
        "request_number": ticket.request_number,
        "invocation_id": ticket.invocation_id,
        "correlation_id": ticket.correlation_id,
        "request_sha256": ticket.request_sha256,
        "status_code": 429,
        "metadata_status": "parsed",
        "error_type": "insufficient_quota",
        "error_code": "insufficient_quota",
        "request_id": "req-synthetic-123",
        "retry_after": "12",
        "rate_limit_limit_requests": "10",
        "rate_limit_remaining_requests": "0",
        "rate_limit_reset_requests": "6s",
        "rate_limit_limit_tokens": "unknown",
        "rate_limit_remaining_tokens": "45000",
        "rate_limit_reset_tokens": "1s",
    }
    ledger = (tmp_path / "provider-exchanges.jsonl").read_text(encoding="utf-8")
    assert "synthetic provider body sentinel" not in ledger
    assert "synthetic-openai-secret" not in ledger
    assert "synthetic-header-sentinel" not in ledger


def test_policy_initialization_preserves_existing_capture_artifacts(tmp_path):
    response_dir = tmp_path / "provider-responses"
    response_dir.mkdir()
    expired = response_dir / "openai-response-001.json"
    expired.write_bytes(b"old")
    old_time = time.time() - 8 * 24 * 60 * 60
    os.utime(expired, (old_time, old_time))
    policy = make_policy(tmp_path)
    assert expired.read_bytes() == b"old"
    assert policy.response_dir.stat().st_mode & 0o777 == 0o700
