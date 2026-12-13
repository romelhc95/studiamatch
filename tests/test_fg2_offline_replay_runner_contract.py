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


def test_retained_exact_capture_miss_fails_before_generic_harvest_exit(tmp_path: Path) -> None:
    repo = Path(__file__).parent.parent
    include = repo / "tests/fg2_full_pipeline_pg17/offline_current_snapshot_rehearsal.inc.sh"
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    captured_args = tmp_path / "docker-args.bin"
    script = f"""
set -Eeuo pipefail
ROOT={shlex.quote(str(repo))}
SNAPSHOT_MAIN_SHA=c0bf60cb66cae83718c4e8463dae12e90d82cf56
run_dir={shlex.quote(str(run_dir))}
net=internal-only-test
jwt_secret=test-jwt
fixture_publishable_key=test-publishable
fixture_secret_key=test-secret
APP_IMAGE=unused-image
FG2_OFFLINE_REQUIRE_RETAINED_CAPTURE_REPLAY=1
export FG2_CAPTURE_DOCKER_ARGS={shlex.quote(str(captured_args))}
docker() {{
  printf '%s\\0' "$@" > "$FG2_CAPTURE_DOCKER_ARGS"
  printf '%s\\n' '{{"boundary":"captured_web_exact_url_miss","status":599}}' > "$run_dir/missing-events.jsonl"
  return 1
}}
fail() {{ printf 'phase=%s|result=FAIL|code=%s\\n' "$1" "$2" >&2; exit 2; }}
source {shlex.quote(str(include))}
offline_run_app missing 1 /input/snapshot.json /input/selector.json /input/responses.json -- /bin/true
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

    assert result.returncode == 2, result.stderr
    assert "code=missing_exact_captured_url_missing" in result.stderr
    assert "code=missing_exit_1" not in result.stderr
    args = captured_args.read_bytes().decode().split("\0")
    assert "FG2_REPLAY_REQUIRE_EXACT_WEB_CAPTURE=1" in args


def test_c6dd_capture_overlay_is_bound_applied_and_reported_as_effective_map() -> None:
    repo = Path(__file__).parent.parent
    include = (repo / "tests/fg2_full_pipeline_pg17/offline_current_snapshot_rehearsal.inc.sh").read_text(
        encoding="utf-8"
    )
    prepare = include.split("offline_prepare_response_map() {", 1)[1].split(
        "\noffline_manifest_count()", 1
    )[0]

    assert "FG2_OFFLINE_CAPTURE_OVERLAY_MAP_SHA256" in prepare
    assert "8235f331b8d1dd77dd2a8bfda2ab0e95950e0d8f6c3e047fdd793748957f387c" in prepare
    assert "4c34477dd98057c103a434f270d0b6c309842baf94c3115ff58d258be34cdb6c" in prepare
    assert "apply_capture_overlay.py" in prepare
    assert '[[ -f "$ROOT/tests/fg2_full_pipeline_pg17/apply_capture_overlay.py"' in prepare
    assert "response-map-v8.json" in prepare
    assert prepare.index('sha256sum "$overlay_output"') < prepare.index('mv -- "$overlay_output" "$response"')
    assert "response_source='retained_capture_v7_plus_validated_c6dd_v8_overlay'" in prepare
    assert '"$pass" "$response_source" "$response_map_sha" "$capture_map_sha"' in prepare


def test_authorized_marketing_capture_is_applied_only_after_v8_and_bound_to_one_route() -> None:
    repo = Path(__file__).parent.parent
    include = (repo / "tests/fg2_full_pipeline_pg17/offline_current_snapshot_rehearsal.inc.sh").read_text(
        encoding="utf-8"
    )
    prepare = include.split("offline_prepare_response_map() {", 1)[1].split(
        "\noffline_manifest_count()", 1
    )[0]

    assert "FG2_OFFLINE_CAPTURE_OVERLAY_MAP_SHA256" in prepare
    assert "8235f331b8d1dd77dd2a8bfda2ab0e95950e0d8f6c3e047fdd793748957f387c" in prepare
    assert "FG2_OFFLINE_MARKETING_CAPTURE_MAP_SHA256" in prepare
    assert "db0203d32a8aa9bfb5858ec3961cdd10bf8fecadc8dfe59b163bcc111b3ea086" in prepare
    assert "19d32a41333ed218fd568a467e631287f7f87cf61ea60aead00e8dc6a7ca74f7" in prepare
    assert '[[ -f "$ROOT/tests/fg2_full_pipeline_pg17/apply_marketing_capture_overlay.py"' in prepare
    assert "--network none" in prepare
    assert 'mv -- "$marketing_output" "$response"' in prepare
    assert "response_source='retained_capture_v7_plus_validated_c6dd_v8_plus_authorized_marketing_v9'" in prepare
    assert prepare.index("apply_capture_overlay.py") < prepare.index("apply_marketing_capture_overlay.py")
    assert prepare.index("response-map-v8.json") < prepare.index("response-map-v9.json")


def test_marketing_alias_fixture_uses_an_exact_pinned_decision_manifest() -> None:
    repo = Path(__file__).parent.parent
    runner = (repo / "tests/fg2_full_pipeline_pg17/run_current_snapshot_selector.sh").read_text(
        encoding="utf-8"
    )
    validator = (repo / "tests/fg2_full_pipeline_pg17/validate_offline_captured_response_map.py").read_text(
        encoding="utf-8"
    )

    assert "MARKETING_FIXTURE_ALIAS_DECISION_MANIFEST_SHA256='42001563d4b39e7d3508797ee94e567b5d5dc05081c0e1da4726f0af62edf0a0'" in runner
    assert 'OFFLINE_ALIAS_DECISION_SHA256="$(sha256sum "$alias_decision_file" | cut -d\' \' -f1)"' in runner
    assert '"$OFFLINE_ALIAS_DECISION_SHA256")"' in runner
    assert 'expected_sha256 not in {' in validator
    assert 'actual_sha256 != expected_sha256' in validator
    assert 'fixture-marketing-canonical-holder-v1' in validator
    assert 'marketing_fixture_alias_decision_binding_mismatch' in validator
    assert "production_approval=false" in validator


def test_continuation_audit_consumes_pre_egress_selector_receipt() -> None:
    repo = Path(__file__).parent.parent
    include = (repo / "tests/fg2_full_pipeline_pg17/offline_current_snapshot_rehearsal.inc.sh").read_text(
        encoding="utf-8"
    )
    harvest = include.split("offline_run_harvest() {", 1)[1].split(
        "\nrun_current_snapshot_offline_rehearsal()", 1
    )[0]
    audit_invocation = include.split("audit_offline_budget_continuation.py", 1)[1].split(
        "\n  fi", 1
    )[0]

    assert 'selector_evidence_file="${pass}-selection-pre-egress.json"' in harvest
    assert 'selector_evidence_env=("FG2_FIXTURE_SELECTOR_EVIDENCE_PATH=/run/$selector_evidence_file")' in harvest
    assert '[[ -s "$run_dir/$selector_evidence_file"' in harvest
    assert "/run/second-selection-pre-egress.json" in audit_invocation


def test_third_diagnostic_window_captures_post_second_window_state_before_natural_selection() -> None:
    repo = Path(__file__).parent.parent
    include = (repo / "tests/fg2_full_pipeline_pg17/offline_current_snapshot_rehearsal.inc.sh").read_text(
        encoding="utf-8"
    )
    third = include.split('if [[ "${FG2_OFFLINE_DIAGNOSTIC_THIRD_WINDOW:-0}" == \'1\' ]]; then', 1)[1].split(
        "  fi\n\n  if [[ \"${FG2_OFFLINE_DIAGNOSTIC_CONTINUE_AFTER_BUDGET_DEFER:-0}\" == \'1\' ]]; then",
        1,
    )[0]
    assert "second-window-checkpoint.json" in third
    assert "pass2-selector.json" in third
    assert "pass3-snapshot.json" in third
    assert "FG2_FIXTURE_EXPECTED_PRIOR_WINDOW=second" in third
    assert "offline_run_harvest third" in third
    assert "FG2_OFFLINE_REQUIRE_COMPLETE_COVERAGE=1" in include
    assert "windows_1_2_complete_cohort=%s|third_window_strict_admin=%s" in include


def test_third_window_runs_noncoverage_diagnostic_only_after_strict_coverage_failure() -> None:
    repo = Path(__file__).parent.parent
    include = (repo / "tests/fg2_full_pipeline_pg17/offline_current_snapshot_rehearsal.inc.sh").read_text(
        encoding="utf-8"
    )
    summary = include.split(
        'python3 - "$pass1_responses" "$pass2_responses" "$run_dir" <<\'PY\' >"$route_summary"\n',
        1,
    )[1].split("\nPY\n", 1)[0]
    compile(summary, "route-and-provider-summary.py", "exec")

    third = include.split("elif [[ \"${FG2_OFFLINE_DIAGNOSTIC_CONTINUE_AFTER_BUDGET_DEFER:-0}\" == '1' && \"$pass\" == 'third' ]]; then", 1)[1].split(
        "  else\n    offline_run_app", 1
    )[0]
    assert "grep -Fxq 'phase=fg2_291_admin|result=FAIL|code=offline_manifest_coverage_source_did_not_complete' \"$admin_strict_log\"" in third
    assert "elif grep -Fq 'phase=fg2_291_admin|result=PASS' \"$admin_strict_log\"" in third
    assert "THIRD_WINDOW_ADMIN_TERMINAL_RESULT_UNRECOGNIZED" in third
