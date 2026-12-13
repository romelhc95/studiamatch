from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import pytest


ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "tests/fg2_full_pipeline_pg17/build_current_snapshot_responses.py"
MAIN = "c0bf60cb66cae83718c4e8463dae12e90d82cf56"
INSTITUTION = "10000000-0000-0000-0000-000000000001"


def _input_files(tmp_path: Path) -> tuple[Path, Path, Path, str]:
    canonical_only = "https://catalog.example/programs/canonical-only"
    canonical_target = "https://catalog.example/programs/canonical-target"
    requested_redirect = "https://catalog.example/programs/redirect"
    effective_target = "https://catalog.example/programs/effective-target"
    profile = {
        "institution_id": INSTITUTION,
        "profile_status": "active",
        "discovery_enabled": True,
        "pipeline_enabled": True,
    }
    snapshot = {
        "main_sha": MAIN,
        "institutions": [{"id": INSTITUTION, "slug": "sample", "profile": profile}],
        "staging": [
            {
                "id": "20000000-0000-0000-0000-000000000001",
                "institution_id": INSTITUTION,
                "url": canonical_only,
                "status": "processed",
                "effective_url": canonical_only,
                "canonical_url": canonical_target,
            },
            {
                "id": "20000000-0000-0000-0000-000000000002",
                "institution_id": INSTITUTION,
                "url": requested_redirect,
                "status": "processed",
                "effective_url": effective_target,
                "canonical_url": canonical_target,
            },
        ],
    }
    selector_without_binding = {
        "main_sha": MAIN,
        "selected": [{
            "institution_id": INSTITUTION,
            "slug": "sample",
            "seed_urls": [canonical_only, requested_redirect],
        }],
    }
    snapshot_bytes = json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode()
    snapshot_path = tmp_path / "snapshot.json"
    snapshot_path.write_bytes(snapshot_bytes)
    snapshot_path.chmod(0o600)
    selector_path = tmp_path / "selector.json"
    selector = {**selector_without_binding, "snapshot_sha256": hashlib.sha256(snapshot_bytes).hexdigest()}
    selector_path.write_text(json.dumps(selector, sort_keys=True), encoding="utf-8")
    selector_path.chmod(0o600)
    output_path = tmp_path / "responses.json"
    return snapshot_path, selector_path, output_path, hashlib.sha256(snapshot_bytes).hexdigest()


def _run_builder(snapshot: Path, selector: Path, output: Path, snapshot_sha: str, revision: str):
    return subprocess.run(
        [sys.executable, str(BUILDER), str(snapshot), str(selector), snapshot_sha, revision, str(output)],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PYTHONDONTWRITEBYTECODE": "1"},
    )


def test_current_snapshot_fixture_distinguishes_canonical_html_from_301(tmp_path):
    snapshot, selector, output, snapshot_sha = _input_files(tmp_path)
    result = _run_builder(snapshot, selector, output, snapshot_sha, "revision-one")
    assert result.returncode == 0, result.stderr
    assert "|pages=2|redirects=1|" in result.stdout
    assert "|external_http=0|" in result.stdout
    assert output.stat().st_mode & 0o777 == 0o600
    responses = json.loads(output.read_text(encoding="utf-8"))

    canonical_only = "https://catalog.example/programs/canonical-only"
    canonical_target = "https://catalog.example/programs/canonical-target"
    requested_redirect = "https://catalog.example/programs/redirect"
    effective_target = "https://catalog.example/programs/effective-target"
    assert responses[canonical_only]["status"] == 200
    assert 'href="https://catalog.example/programs/canonical-target"' in responses[canonical_only]["body"]
    assert responses[requested_redirect]["status"] == 301
    assert responses[requested_redirect]["headers"]["location"] == effective_target
    assert responses[effective_target]["status"] == 200
    assert 'href="https://catalog.example/programs/canonical-target"' in responses[effective_target]["body"]


def test_current_snapshot_fixture_content_revision_is_deterministic_and_bound(tmp_path):
    snapshot, selector, output_one, snapshot_sha = _input_files(tmp_path)
    result_one = _run_builder(snapshot, selector, output_one, snapshot_sha, "revision-one")
    assert result_one.returncode == 0, result_one.stderr
    first = json.loads(output_one.read_text(encoding="utf-8"))
    output_two = tmp_path / "responses-second.json"
    result_two = _run_builder(snapshot, selector, output_two, snapshot_sha, "revision-two")
    assert result_two.returncode == 0, result_two.stderr
    second = json.loads(output_two.read_text(encoding="utf-8"))
    url = "https://catalog.example/programs/canonical-only"
    assert first[url]["body"] != second[url]["body"]

    tampered_selector = json.loads(selector.read_text(encoding="utf-8"))
    tampered_selector["snapshot_sha256"] = "0" * 64
    selector.write_text(json.dumps(tampered_selector), encoding="utf-8")
    rejected = _run_builder(snapshot, selector, tmp_path / "rejected.json", snapshot_sha, "bad-binding")
    assert rejected.returncode != 0
    assert "selector_snapshot_binding_mismatch" in rejected.stderr


@pytest.mark.parametrize('defect',[None,'body_digest','body_missing','redirect_digest','unknown_request'])
def test_capture_replay_binds_body_digest_and_exact_301(tmp_path,defect):
    import importlib.util
    spec=importlib.util.spec_from_file_location('capture_builder',BUILDER)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    source='https://catalog.example/programs/old'
    target='https://catalog.example/programs/current'
    body=('<html><link rel="canonical" href="'+target+'"><h1>Public educational page</h1></html>').encode()
    phase=tmp_path/'real-evidence/scheduled_harvest_first_pass';captures=phase/'provider-responses';captures.mkdir(parents=True)
    (captures/'body.bin').write_bytes(body)
    sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
    ledger=[{'event':'public_web_request_started','correlation_id':'r1','host':'catalog.example','url_sha256':sha(source)},
        {'event':'public_web_response_headers','correlation_id':'r1','status_code':301,'location_sha256':sha('/programs/current')},
        {'event':'public_web_request_started','correlation_id':'r2','host':'catalog.example','url_sha256':sha(target)},
        {'event':'public_web_response_headers','correlation_id':'r2','status_code':200},
        {'event':'public_web_response_captured','correlation_id':'r2','path':'body.bin','response_bytes':len(body),'response_sha256':hashlib.sha256(body).hexdigest()}]
    if defect=='body_digest':(captures/'body.bin').write_bytes(body+b'changed')
    elif defect=='body_missing':ledger.pop()
    elif defect=='redirect_digest':ledger[1]['location_sha256']='0'*64
    elif defect=='unknown_request':ledger[0]['url_sha256']='0'*64
    (phase/'egress-ledger.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in ledger))
    snapshot={'staging':[{'url':target}]};selector={'selected':[{'seed_urls':[source]}]}
    if defect:
        with pytest.raises(ValueError):module.captured_routes(tmp_path,snapshot,selector)
    else:
        routes=module.captured_routes(tmp_path,snapshot,selector)
        assert routes[source]['status']==301 and routes[source]['headers']['location']=='/programs/current'
        assert routes[target]['body'].encode()==body
        assert routes[target]['status']==200
