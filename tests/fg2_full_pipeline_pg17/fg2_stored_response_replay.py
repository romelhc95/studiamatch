"""Fail-closed, opt-in adapter for replaying captured OpenAI responses offline."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from typing import Mapping


_FORMAT = "fg2-stored-openai-response-map-v1"
_HEX = re.compile(r"^[0-9a-f]+$")
_FILENAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\.json$")
_REPLAY_ENV_KEYS = (
    "FG2_REPLAY_OPENAI_MAP",
    "FG2_REPLAY_OPENAI_MAP_SHA256",
    "FG2_REPLAY_OPENAI_RESPONSES_DIR",
    "FG2_REPLAY_EXPECTED_BASE_SHA",
    "FG2_REPLAY_EXPECTED_TREE",
    "FG2_REPLAY_EXPECTED_DIFF_SHA256",
)


class ReplayError(ValueError):
    """A sanitized, stable replay validation failure."""


@dataclass(frozen=True)
class ReplayEntry:
    prompt_sha256: str
    response_sha256: str
    filename: str
    response: dict


@dataclass(frozen=True)
class StoredResponseReplay:
    entries: Mapping[str, ReplayEntry]
    base_sha: str
    candidate_tree: str
    diff_sha256: str
    map_sha256: str

    @property
    def prompt_hashes(self) -> frozenset[str]:
        return frozenset(self.entries)

    @property
    def response_hashes(self) -> frozenset[str]:
        return frozenset(entry.response_sha256 for entry in self.entries.values())

    def response_for_prompt(self, prompt: str) -> ReplayEntry:
        if not isinstance(prompt, str):
            raise ReplayError("prompt_invalid")
        prompt_sha = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
        entry = self.entries.get(prompt_sha)
        if entry is None:
            raise ReplayError("prompt_sha256_unmapped")
        return entry


def _fail(code: str) -> None:
    raise ReplayError(code)


def _sha(value: object, length: int, code: str) -> str:
    if not isinstance(value, str) or len(value) != length or not _HEX.fullmatch(value):
        _fail(code)
    return value


def _json_no_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            _fail("json_duplicate_key")
        result[key] = value
    return result


def _read_regular_file(path_value: str | Path, code: str) -> tuple[Path, bytes]:
    try:
        if any(char in str(path_value) for char in (",", "\n", "\r")):
            _fail(code)
        original = Path(path_value)
        if not original.is_absolute() or ".." in original.parts or original.is_symlink():
            _fail(code)
        resolved = original.resolve(strict=True)
        if original != resolved or not resolved.is_file():
            _fail(code)
        return resolved, resolved.read_bytes()
    except (OSError, RuntimeError, TypeError):
        _fail(code)


def _response_directory(path_value: str | Path) -> Path:
    try:
        if any(char in str(path_value) for char in (",", "\n", "\r")):
            _fail("response_directory_invalid")
        original = Path(path_value)
        if not original.is_absolute() or ".." in original.parts or original.is_symlink():
            _fail("response_directory_invalid")
        resolved = original.resolve(strict=True)
        if original != resolved or not resolved.is_dir():
            _fail("response_directory_invalid")
        return resolved
    except (OSError, RuntimeError, TypeError):
        _fail("response_directory_invalid")


def _response_filename(value: object) -> str:
    if (
        not isinstance(value, str)
        or not _FILENAME.fullmatch(value)
        or ".." in value
        or "/" in value
        or "\\" in value
    ):
        _fail("response_filename_invalid")
    return value


def _load_source_records(raw: bytes, response_dir: str | Path) -> dict[str, tuple[str, str, dict]]:
    try:
        mapping = json.loads(raw, object_pairs_hook=_json_no_duplicate_keys)
    except (UnicodeDecodeError, json.JSONDecodeError):
        _fail("source_map_json_invalid")
    if not isinstance(mapping, dict) or not mapping:
        _fail("source_map_shape_invalid")
    directory = _response_directory(response_dir)
    records: dict[str, tuple[str, str, dict]] = {}
    for prompt_value, record in mapping.items():
        prompt_sha = _sha(prompt_value, 64, "prompt_sha256_invalid")
        if not isinstance(record, dict) or set(record) != {"file", "sha256"}:
            _fail("source_map_record_invalid")
        filename = _response_filename(record.get("file"))
        expected_response_sha = _sha(record.get("sha256"), 64, "response_sha256_invalid")
        candidate = directory / filename
        if candidate.is_symlink():
            _fail("response_path_invalid")
        try:
            resolved = candidate.resolve(strict=True)
            if resolved.parent != directory or not resolved.is_file():
                _fail("response_path_invalid")
            response_bytes = resolved.read_bytes()
        except (OSError, RuntimeError):
            _fail("response_path_invalid")
        actual_response_sha = hashlib.sha256(response_bytes).hexdigest()
        if actual_response_sha != expected_response_sha:
            _fail("response_sha256_mismatch")
        try:
            response = json.loads(response_bytes, object_pairs_hook=_json_no_duplicate_keys)
        except (UnicodeDecodeError, json.JSONDecodeError):
            _fail("response_json_invalid")
        if (
            not isinstance(response, dict)
            or response.get("status") != "completed"
            or not isinstance(response.get("output"), list)
        ):
            _fail("response_shape_invalid")
        records[prompt_sha] = (filename, actual_response_sha, response)
    return records


def bind_replay_map(
    source_map_path: str | Path,
    response_dir: str | Path,
    base_sha: str,
    candidate_tree: str,
    diff_sha256: str,
) -> bytes:
    """Create canonical candidate-bound metadata after validating source bytes."""
    base = _sha(base_sha, 40, "candidate_base_sha_invalid")
    tree = _sha(candidate_tree, 40, "candidate_tree_invalid")
    diff = _sha(diff_sha256, 64, "candidate_diff_sha256_invalid")
    _, raw = _read_regular_file(source_map_path, "source_map_path_invalid")
    records = _load_source_records(raw, response_dir)
    envelope = {
        "format": _FORMAT,
        "source_map_sha256": hashlib.sha256(raw).hexdigest(),
        "binding": {
            "base_sha": base,
            "candidate_tree": tree,
            "diff_sha256": diff,
        },
        "responses": {
            prompt_sha: {"file": filename, "sha256": response_sha}
            for prompt_sha, (filename, response_sha, _response) in sorted(records.items())
        },
    }
    return (json.dumps(envelope, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def load_replay_map_bytes(
    raw: bytes,
    expected_map_sha256: str,
    response_dir: str | Path,
    expected_base_sha: str,
    expected_tree: str,
    expected_diff_sha256: str,
    *,
    map_path: str | Path | None = None,
) -> StoredResponseReplay:
    expected_map_sha = _sha(expected_map_sha256, 64, "map_sha256_invalid")
    actual_map_sha = hashlib.sha256(raw).hexdigest()
    if actual_map_sha != expected_map_sha:
        _fail("map_sha256_mismatch")
    if map_path is not None:
        _, path_raw = _read_regular_file(map_path, "map_path_invalid")
        if path_raw != raw:
            _fail("map_path_bytes_mismatch")
    try:
        envelope = json.loads(raw, object_pairs_hook=_json_no_duplicate_keys)
    except (UnicodeDecodeError, json.JSONDecodeError):
        _fail("map_json_invalid")
    if not isinstance(envelope, dict) or set(envelope) != {
        "format", "source_map_sha256", "binding", "responses"
    } or envelope.get("format") != _FORMAT:
        _fail("map_format_invalid")
    binding = envelope.get("binding")
    if not isinstance(binding, dict) or set(binding) != {
        "base_sha", "candidate_tree", "diff_sha256"
    }:
        _fail("candidate_binding_invalid")
    bound_base = _sha(binding.get("base_sha"), 40, "candidate_binding_invalid")
    bound_tree = _sha(binding.get("candidate_tree"), 40, "candidate_binding_invalid")
    bound_diff = _sha(binding.get("diff_sha256"), 64, "candidate_binding_invalid")
    expected_base = _sha(expected_base_sha, 40, "candidate_base_sha_invalid")
    expected_candidate_tree = _sha(expected_tree, 40, "candidate_tree_invalid")
    expected_diff = _sha(expected_diff_sha256, 64, "candidate_diff_sha256_invalid")
    if (bound_base, bound_tree, bound_diff) != (
        expected_base, expected_candidate_tree, expected_diff
    ):
        _fail("candidate_binding_mismatch")
    _sha(envelope.get("source_map_sha256"), 64, "source_map_sha256_invalid")
    records = envelope.get("responses")
    if not isinstance(records, dict) or not records:
        _fail("map_responses_invalid")
    raw_records = json.dumps(records, sort_keys=True, separators=(",", ":")).encode("utf-8")
    parsed = _load_source_records(raw_records, response_dir)
    entries = {
        prompt_sha: ReplayEntry(prompt_sha, response_sha, filename, response)
        for prompt_sha, (filename, response_sha, response) in parsed.items()
    }
    return StoredResponseReplay(entries, bound_base, bound_tree, bound_diff, actual_map_sha)


def load_replay_from_environment(env: Mapping[str, str] = os.environ) -> StoredResponseReplay | None:
    mode = env.get("FG2_STORED_RESPONSE_REPLAY", "0")
    if mode not in {"0", "1"}:
        _fail("replay_mode_invalid")
    configured = [key for key in _REPLAY_ENV_KEYS if env.get(key)]
    if mode == "0":
        if configured:
            _fail("replay_config_without_opt_in")
        return None
    values = {key: env.get(key, "") for key in _REPLAY_ENV_KEYS}
    missing = [key for key, value in values.items() if not value]
    if missing:
        _fail("replay_setting_missing")
    map_path, map_raw = _read_regular_file(values["FG2_REPLAY_OPENAI_MAP"], "map_path_invalid")
    return load_replay_map_bytes(
        map_raw,
        values["FG2_REPLAY_OPENAI_MAP_SHA256"],
        values["FG2_REPLAY_OPENAI_RESPONSES_DIR"],
        values["FG2_REPLAY_EXPECTED_BASE_SHA"],
        values["FG2_REPLAY_EXPECTED_TREE"],
        values["FG2_REPLAY_EXPECTED_DIFF_SHA256"],
        map_path=map_path,
    )


def validate_host_inputs(
    map_path: str,
    map_sha256: str,
    response_dir: str,
    base_sha: str,
    candidate_tree: str,
    diff_sha256: str,
) -> StoredResponseReplay:
    resolved_map, raw = _read_regular_file(map_path, "map_path_invalid")
    return load_replay_map_bytes(
        raw,
        map_sha256,
        response_dir,
        base_sha,
        candidate_tree,
        diff_sha256,
        map_path=resolved_map,
    )


def _write_private_new_file(path_value: str, content: bytes) -> None:
    path = Path(path_value)
    if (
        not path.is_absolute()
        or ".." in path.parts
        or any(char in str(path) for char in (",", "\n", "\r"))
        or path.exists()
        or path.is_symlink()
    ):
        _fail("output_path_invalid_or_exists")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    descriptor = os.open(path, flags, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
    except Exception:
        try:
            path.unlink()
        except OSError:
            pass
        raise


def audit_replay_events(
    events: list[object], replay: StoredResponseReplay
) -> dict[str, int]:
    """Verify every loopback provider event against the stored replay boundary."""
    provider_events = [
        row for row in events
        if isinstance(row, dict) and row.get("boundary") == "provider_loopback"
    ]
    if any(row.get("provider") not in {"OpenAI", "Cloudflare"} for row in provider_events):
        _fail("audit_unexpected_provider")

    cloudflare_events = [row for row in provider_events if row.get("provider") == "Cloudflare"]
    if any(
        row.get("status") != 200 or row.get("valid_schema_request") is not True
        for row in cloudflare_events
    ):
        _fail("audit_cloudflare_response_invalid")

    openai_events = [row for row in provider_events if row.get("provider") == "OpenAI"]
    if not openai_events:
        _fail("audit_no_openai_replay_calls")
    observed_prompts: set[str] = set()
    for row in openai_events:
        prompt_sha = row.get("replay_prompt_sha256")
        response_sha = row.get("replay_response_sha256")
        if not isinstance(prompt_sha, str) or len(prompt_sha) != 64 or not _HEX.fullmatch(prompt_sha):
            _fail("audit_provider_prompt_invalid")
        entry = replay.entries.get(prompt_sha)
        if entry is None:
            _fail("audit_replay_prompt_unmapped")
        if row.get("replay_error_code") == "prompt_sha256_unmapped":
            _fail("audit_replay_prompt_unmapped")
        if (
            row.get("status") != 200
            or row.get("valid_schema_request") is not True
            or response_sha != entry.response_sha256
        ):
            _fail("audit_provider_response_invalid")
        observed_prompts.add(prompt_sha)

    return {
        "entries": len(replay.entries),
        "matched_prompts": len(observed_prompts),
        "openai_calls": len(openai_events),
        "unused_captures": len(replay.entries) - len(observed_prompts),
    }


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) == 7 and args[0] == "bind":
        bound = bind_replay_map(*args[1:6])
        _write_private_new_file(args[6], bound)
        print(
            "phase=fg2_stored_response_bind|result=PASS|entries="
            + str(len(json.loads(bound)["responses"]))
            + "|map_sha256=" + hashlib.sha256(bound).hexdigest()
        )
        return 0
    if len(args) == 7 and args[0] == "validate":
        replay = validate_host_inputs(*args[1:])
        print(
            "phase=fg2_stored_response_validate|result=PASS|entries="
            + str(len(replay.entries))
            + "|map_sha256=" + replay.map_sha256
            + "|base_sha=" + replay.base_sha
            + "|candidate_tree=" + replay.candidate_tree
            + "|diff_sha256=" + replay.diff_sha256
        )
        return 0
    if len(args) == 8 and args[0] == "audit":
        replay = validate_host_inputs(*args[1:7])
        event_directory = Path(args[7])
        if not event_directory.is_absolute() or not event_directory.is_dir():
            _fail("audit_event_directory_invalid")
        events = []
        for label in ("first", "second"):
            paths = sorted(event_directory.glob(f"{label}-*-events.jsonl"))
            for event_path in paths:
                if event_path.is_symlink() or not event_path.is_file():
                    _fail("audit_event_path_invalid")
                for line in event_path.read_text(encoding="utf-8").splitlines():
                    if line:
                        try:
                            events.append(json.loads(line, object_pairs_hook=_json_no_duplicate_keys))
                        except (UnicodeDecodeError, json.JSONDecodeError):
                            _fail("audit_event_json_invalid")
        summary = audit_replay_events(events, replay)
        print(
            "phase=fg2_stored_response_audit|result=PASS|entries="
            + str(summary["entries"])
            + "|matched_prompts=" + str(summary["matched_prompts"])
            + "|openai_calls=" + str(summary["openai_calls"])
            + "|unused_captures=" + str(summary["unused_captures"])
            + "|external_calls=0"
        )
        return 0
    print("usage: fg2_stored_response_replay.py bind MAP RESPONSE_DIR BASE TREE DIFF OUT | validate MAP MAP_SHA RESPONSE_DIR BASE TREE DIFF | audit MAP MAP_SHA RESPONSE_DIR BASE TREE DIFF EVENT_DIR", file=sys.stderr)
    return 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ReplayError as exc:
        print(f"phase=fg2_stored_response_replay|result=FAIL|code={exc}", file=sys.stderr)
        raise SystemExit(2)
