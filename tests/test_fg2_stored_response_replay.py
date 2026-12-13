from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest


sys.path.insert(0, str(Path(__file__).parent / "fg2_full_pipeline_pg17"))
from fg2_stored_response_replay import (  # noqa: E402
    ReplayError,
    audit_replay_events,
    bind_replay_map,
    load_replay_map_bytes,
    load_replay_from_environment,
)


BASE = "c0bf60cb66cae83718c4e8463dae12e90d82cf56"
TREE = "8d85647de34e880338cc0e64bbddc81db7ec46af"
DIFF = "a054c9c3c04ce81a9eddb73d3c4163c2b321060d1e08245784d4a45785c5f891"
PROMPT = "prompt captured for the isolated FG2 replay"
RESPONSE = {
    "status": "completed",
    "output": [{"type": "message", "content": [{"type": "output_text", "text": "{}"}]}],
}


def _fixture(tmp_path: Path) -> tuple[Path, Path, bytes, str]:
    response_dir = tmp_path / "responses"
    response_dir.mkdir()
    response_raw = json.dumps(RESPONSE, separators=(",", ":")).encode()
    (response_dir / "captured.json").write_bytes(response_raw)
    prompt_sha = hashlib.sha256(PROMPT.encode()).hexdigest()
    source_map = tmp_path / "source-map.json"
    source_map.write_text(
        json.dumps({prompt_sha: {"file": "captured.json", "sha256": hashlib.sha256(response_raw).hexdigest()}}),
        encoding="utf-8",
    )
    bound = bind_replay_map(source_map, response_dir, BASE, TREE, DIFF)
    return source_map, response_dir, bound, prompt_sha


def _load(bound: bytes, tmp_path: Path, response_dir: Path, *, tree: str = TREE):
    map_path = tmp_path / "bound-map.json"
    map_path.write_bytes(bound)
    return load_replay_map_bytes(
        bound,
        hashlib.sha256(bound).hexdigest(),
        response_dir,
        BASE,
        tree,
        DIFF,
        map_path=map_path,
    )


def test_offline_mode_does_not_require_stored_replay_files() -> None:
    assert load_replay_from_environment({"FG2_STORED_RESPONSE_REPLAY": "0"}) is None
    assert load_replay_from_environment({}) is None


def test_bound_map_replays_only_the_exact_prompt_and_verified_response(tmp_path: Path) -> None:
    _, response_dir, bound, prompt_sha = _fixture(tmp_path)

    replay = _load(bound, tmp_path, response_dir)
    entry = replay.response_for_prompt(PROMPT)

    assert entry.prompt_sha256 == prompt_sha
    assert entry.response["status"] == "completed"
    assert entry.response_sha256 == hashlib.sha256(
        (response_dir / "captured.json").read_bytes()
    ).hexdigest()


def test_replay_mode_requires_all_paths_hashes_and_candidate_binding(tmp_path: Path) -> None:
    with pytest.raises(ReplayError, match="replay_setting_missing"):
        load_replay_from_environment({"FG2_STORED_RESPONSE_REPLAY": "1"})

    _, response_dir, bound, _ = _fixture(tmp_path)
    with pytest.raises(ReplayError, match="candidate_binding_mismatch"):
        _load(bound, tmp_path, response_dir, tree="f" * 40)


def test_environment_mode_loads_parametrized_bound_map_and_directory(tmp_path: Path) -> None:
    _, response_dir, bound, _ = _fixture(tmp_path)
    map_path = tmp_path / "parameterized-map.json"
    map_path.write_bytes(bound)
    environment = {
        "FG2_STORED_RESPONSE_REPLAY": "1",
        "FG2_REPLAY_OPENAI_MAP": str(map_path),
        "FG2_REPLAY_OPENAI_MAP_SHA256": hashlib.sha256(bound).hexdigest(),
        "FG2_REPLAY_OPENAI_RESPONSES_DIR": str(response_dir),
        "FG2_REPLAY_EXPECTED_BASE_SHA": BASE,
        "FG2_REPLAY_EXPECTED_TREE": TREE,
        "FG2_REPLAY_EXPECTED_DIFF_SHA256": DIFF,
    }

    replay = load_replay_from_environment(environment)

    assert replay is not None
    assert replay.response_for_prompt(PROMPT).response["status"] == "completed"


def test_environment_mode_fails_closed_if_map_path_is_missing(tmp_path: Path) -> None:
    _, response_dir, bound, _ = _fixture(tmp_path)
    environment = {
        "FG2_STORED_RESPONSE_REPLAY": "1",
        "FG2_REPLAY_OPENAI_MAP": str(tmp_path / "absent.json"),
        "FG2_REPLAY_OPENAI_MAP_SHA256": hashlib.sha256(bound).hexdigest(),
        "FG2_REPLAY_OPENAI_RESPONSES_DIR": str(response_dir),
        "FG2_REPLAY_EXPECTED_BASE_SHA": BASE,
        "FG2_REPLAY_EXPECTED_TREE": TREE,
        "FG2_REPLAY_EXPECTED_DIFF_SHA256": DIFF,
    }

    with pytest.raises(ReplayError, match="map_path_invalid"):
        load_replay_from_environment(environment)


def test_replay_rejects_map_digest_drift(tmp_path: Path) -> None:
    _, response_dir, bound, _ = _fixture(tmp_path)
    tampered = bound + b" "
    with pytest.raises(ReplayError, match="map_sha256_mismatch"):
        load_replay_map_bytes(
            tampered,
            hashlib.sha256(bound).hexdigest(),
            response_dir,
            BASE,
            TREE,
            DIFF,
            map_path=tmp_path / "unused-map.json",
        )


def test_replay_rejects_response_digest_drift(tmp_path: Path) -> None:
    _, response_dir, bound, _ = _fixture(tmp_path)
    (response_dir / "captured.json").write_text('{"status":"tampered"}', encoding="utf-8")
    with pytest.raises(ReplayError, match="response_sha256_mismatch"):
        _load(bound, tmp_path, response_dir)


def test_replay_rejects_unmapped_prompt_and_path_traversal(tmp_path: Path) -> None:
    _, response_dir, bound, _ = _fixture(tmp_path)
    replay = _load(bound, tmp_path, response_dir)
    with pytest.raises(ReplayError, match="prompt_sha256_unmapped"):
        replay.response_for_prompt("different prompt")

    source_map = tmp_path / "traversal-map.json"
    digest = hashlib.sha256(PROMPT.encode()).hexdigest()
    source_map.write_text(
        json.dumps({digest: {"file": "../captured.json", "sha256": "0" * 64}}),
        encoding="utf-8",
    )
    with pytest.raises(ReplayError, match="response_filename_invalid"):
        bind_replay_map(source_map, response_dir, BASE, TREE, DIFF)


def test_disabled_mode_rejects_orphaned_replay_configuration() -> None:
    with pytest.raises(ReplayError, match="replay_config_without_opt_in"):
        load_replay_from_environment(
            {"FG2_REPLAY_OPENAI_MAP": "/replay/map.json"}
        )


def test_audit_accepts_mapped_openai_calls_and_separate_cloudflare_fallback(tmp_path: Path) -> None:
    _, response_dir, bound, prompt_sha = _fixture(tmp_path)
    replay = _load(bound, tmp_path, response_dir)
    response_sha = replay.entries[prompt_sha].response_sha256

    summary = audit_replay_events(
        [
            {
                "boundary": "provider_loopback",
                "provider": "OpenAI",
                "status": 200,
                "valid_schema_request": True,
                "replay_prompt_sha256": prompt_sha,
                "replay_response_sha256": response_sha,
            },
            {
                "boundary": "provider_loopback",
                "provider": "Cloudflare",
                "status": 200,
                "valid_schema_request": True,
            },
        ],
        replay,
    )

    assert summary == {
        "entries": 1,
        "matched_prompts": 1,
        "openai_calls": 1,
        "unused_captures": 0,
    }


def test_audit_rejects_unmapped_or_failed_openai_replay(tmp_path: Path) -> None:
    _, response_dir, bound, _ = _fixture(tmp_path)
    replay = _load(bound, tmp_path, response_dir)

    with pytest.raises(ReplayError, match="audit_replay_prompt_unmapped"):
        audit_replay_events(
            [
                {
                    "boundary": "provider_loopback",
                    "provider": "OpenAI",
                    "status": 400,
                    "valid_schema_request": False,
                    "replay_prompt_sha256": "f" * 64,
                    "replay_error_code": "prompt_sha256_unmapped",
                }
            ],
            replay,
        )


def test_audit_rejects_unexpected_provider_and_invalid_cloudflare(tmp_path: Path) -> None:
    _, response_dir, bound, _ = _fixture(tmp_path)
    replay = _load(bound, tmp_path, response_dir)

    for event, code in (
        ({"boundary": "provider_loopback", "provider": "Other", "status": 200}, "audit_unexpected_provider"),
        ({"boundary": "provider_loopback", "provider": "Cloudflare", "status": 503}, "audit_cloudflare_response_invalid"),
    ):
        with pytest.raises(ReplayError, match=code):
            audit_replay_events([event], replay)
