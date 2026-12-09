from __future__ import annotations

import os
from pathlib import Path
import shlex
import subprocess


def test_ordinary_offline_runner_needs_no_replay_artifacts(tmp_path: Path) -> None:
    repo = Path(__file__).parent.parent
    include = repo / "tests/fg2_full_pipeline_pg17/offline_current_snapshot_rehearsal.inc.sh"
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    captured_args = tmp_path / "docker-args.bin"
    snapshot_sha = "c0bf60cb66cae83718c4e8463dae12e90d82cf56"
    script = f"""
set -Eeuo pipefail
ROOT={shlex.quote(str(repo))}
SNAPSHOT_MAIN_SHA={snapshot_sha}
run_dir={shlex.quote(str(run_dir))}
net=internal-only-test
jwt_secret=test-jwt
fixture_publishable_key=test-publishable
fixture_secret_key=test-secret
APP_IMAGE=unused-image
export FG2_CAPTURE_DOCKER_ARGS={shlex.quote(str(captured_args))}
docker() {{ printf '%s\\0' "$@" > "$FG2_CAPTURE_DOCKER_ARGS"; return 0; }}
fail() {{ echo "unexpected_runner_failure:$*" >&2; exit 99; }}
source {shlex.quote(str(include))}
offline_run_app ordinary 1 /input/snapshot.json /input/selector.json /input/responses.json -- /bin/true
"""
    environment = dict(os.environ)
    for key in (
        "FG2_STORED_RESPONSE_REPLAY",
        "FG2_REPLAY_OPENAI_MAP",
        "FG2_REPLAY_OPENAI_MAP_SOURCE",
        "FG2_REPLAY_OPENAI_MAP_SHA256",
        "FG2_REPLAY_OPENAI_RESPONSES_DIR",
        "FG2_REPLAY_OPENAI_RESPONSES_SOURCE",
        "FG2_REPLAY_EXPECTED_BASE_SHA",
        "FG2_REPLAY_EXPECTED_TREE",
        "FG2_REPLAY_EXPECTED_DIFF_SHA256",
        "FG2_REPLAY_TREE",
        "FG2_REPLAY_DIFF",
    ):
        environment.pop(key, None)
    result = subprocess.run(
        ["bash", "-c", script], capture_output=True, text=True, env=environment, check=False
    )

    assert result.returncode == 0, result.stderr
    args = captured_args.read_bytes().decode().split("\0")
    assert "--env" in args
    assert f"GITHUB_SHA={snapshot_sha}" in args
    assert not any("FG2_REPLAY_" in value for value in args)
    assert not any("FG2_STORED_RESPONSE_REPLAY" in value for value in args)
    assert not any("/replay/" in value for value in args)
    assert not any("FG2_REAL_CANDIDATE_TREE" in value for value in args)
