"""Shared OpenAI pacing and per-run attempt budget; no global quota claim."""

from __future__ import annotations

from datetime import datetime, timezone
import fcntl
import json
import math
import os
from pathlib import Path
import stat
import time


RPM = 10
TPM = 60_000
RPD = 50


class CapacityRejected(RuntimeError):
    pass


def _integer(value: object, low: int, high: int) -> bool:
    return type(value) is int and low <= value <= high


def _private_fd(path: Path, *, create: bool = False) -> int:
    if not path.is_absolute() or path.is_symlink():
        raise CapacityRejected("openai_capacity_path_invalid")
    flags = os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC
    if create:
        flags |= os.O_CREAT
    try:
        fd = os.open(path, flags, 0o600)
        info = os.fstat(fd)
        on_disk = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600
                or info.st_uid != os.geteuid() or info.st_nlink != 1
                or (info.st_dev, info.st_ino) != (on_disk.st_dev, on_disk.st_ino)):
            raise CapacityRejected("openai_capacity_file_invalid")
        return fd
    except (OSError, CapacityRejected):
        if "fd" in locals():
            os.close(fd)
        raise CapacityRejected("openai_capacity_file_invalid") from None


def _read(fd: int) -> dict:
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate key")
            result[key] = value
        return result

    try:
        os.lseek(fd, 0, os.SEEK_SET)
        raw = os.read(fd, 65_537)
        if not raw or len(raw) > 65_536:
            raise ValueError("invalid length")
        value = json.loads(raw, object_pairs_hook=unique)
    except (OSError, ValueError, UnicodeError):
        raise CapacityRejected("openai_capacity_state_invalid") from None
    if not isinstance(value, dict):
        raise CapacityRejected("openai_capacity_state_invalid")
    return value


def _write(fd: int, value: dict) -> None:
    encoded = (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()
    try:
        os.lseek(fd, 0, os.SEEK_SET)
        os.ftruncate(fd, 0)
        while encoded:
            written = os.write(fd, encoded)
            if written <= 0:
                raise OSError("short write")
            encoded = encoded[written:]
        os.fsync(fd)
    except OSError:
        raise CapacityRejected("openai_capacity_write_failed") from None


def _validate(value: dict, day: str, observed: int, planned: int) -> list[dict]:
    if (set(value) != {"version", "day", "observed", "planned", "calls"}
            or value["version"] != 1 or type(value["version"]) is not int
            or value["day"] != day or value["observed"] != observed
            or value["planned"] != planned or not isinstance(value["calls"], list)
            or len(value["calls"]) > planned):
        raise CapacityRejected("openai_capacity_state_invalid")
    previous = float("-inf")
    for call in value["calls"]:
        if (not isinstance(call, dict) or set(call) != {"at", "tokens"}
                or type(call["at"]) not in (int, float)
                or not math.isfinite(call["at"])
                or not _integer(call["tokens"], 1, TPM)
                or call["at"] < previous):
            raise CapacityRejected("openai_capacity_state_invalid")
        previous = call["at"]
    return value["calls"]


def _day(now: float) -> str:
    return datetime.fromtimestamp(now, timezone.utc).date().isoformat()


def initialize(path: str | Path, *, day: str, observed: int, planned: int,
               now: float | None = None) -> None:
    """Reject insufficient daily headroom before any external request."""
    now = time.time() if now is None else now
    if (day != _day(now) or not _integer(observed, 0, RPD)
            or not _integer(planned, 0, RPD) or observed + planned > RPD):
        raise CapacityRejected("openai_daily_capacity_insufficient")
    target = Path(path)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    parent = target.parent.stat()
    if stat.S_IMODE(parent.st_mode) != 0o700 or parent.st_uid != os.geteuid():
        raise CapacityRejected("openai_capacity_directory_invalid")
    lock = _private_fd(target.with_name(target.name + ".lock"), create=True)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        exists = target.exists()
        fd = _private_fd(target, create=not exists)
        try:
            if exists:
                _validate(_read(fd), day, observed, planned)
            else:
                _write(fd, {"version": 1, "day": day, "observed": observed,
                            "planned": planned, "calls": []})
        finally:
            os.close(fd)
    finally:
        fcntl.flock(lock, fcntl.LOCK_UN)
        os.close(lock)


def reserve(path: str | Path, *, day: str, observed: int, planned: int,
            tokens: int, clock=time.time, sleeper=time.sleep) -> None:
    """Reserve one call and its upper-bound tokens, waiting for rolling windows."""
    if not _integer(tokens, 1, TPM):
        raise CapacityRejected("openai_request_tokens_exceed_tpm")
    target = Path(path)
    while True:
        now = clock()
        if _day(now) != day:
            raise CapacityRejected("openai_capacity_day_changed")
        lock = _private_fd(target.with_name(target.name + ".lock"))
        try:
            fcntl.flock(lock, fcntl.LOCK_EX)
            fd = _private_fd(target)
            try:
                state = _read(fd)
                calls = _validate(state, day, observed, planned)
                if len(calls) >= planned or observed + len(calls) >= RPD:
                    raise CapacityRejected("openai_daily_capacity_exhausted")
                if any(call["at"] > now for call in calls):
                    raise CapacityRejected("openai_capacity_clock_rollback")
                recent = [call for call in calls if now - call["at"] < 60]
                if len(recent) < RPM and sum(call["tokens"] for call in recent) + tokens <= TPM:
                    calls.append({"at": now, "tokens": tokens})
                    _write(fd, state)
                    return
                delay = max(0.001, recent[0]["at"] + 60 - now)
            finally:
                os.close(fd)
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)
            os.close(lock)
        sleeper(delay)


def capacity_contract(environ=None, *, now=None, preflight=True):
    """Per-run budget on hosted runners; never a global daily quota ledger."""
    import hashlib
    env = os.environ if environ is None else environ
    now = time.time() if now is None else now
    try:
        identity = env.get("FG2_PROVIDER_RUN_ID") or env["GITHUB_RUN_ID"]
        if not identity or not isinstance(identity, str):
            raise ValueError()
        planned = int(env.get("FG2_OPENAI_MAX_CALLS", "50"))
        if not _integer(planned, 1, RPD):
            raise ValueError()
        root = Path(env.get("FG2_PROVIDER_BUDGET_ROOT") or (env["RUNNER_TEMP"] + "/fg2-provider-budget"))
        if not root.is_absolute() or root.is_symlink():
            raise ValueError()
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        scope = dict(run=identity, provider="OpenAI", model="gpt-6-luna")
        key = hashlib.sha256(json.dumps(scope, sort_keys=True).encode()).hexdigest()
        path = root / (key + ".json")
        day = _day(now)
        initialize(path, day=day, observed=0, planned=planned, now=now)
        return path, {"day": day, "used": 0}, planned
    except (KeyError, ValueError, TypeError, OSError):
        raise CapacityRejected("openai_run_budget_configuration_invalid") from None


def reserve_payload(payload, *, environ=None, clock=time.time, sleeper=time.sleep):
    path, observation, planned = capacity_contract(environ, now=clock())
    tokens = len(json.dumps(payload, sort_keys=True, ensure_ascii=True).encode()) + payload["max_output_tokens"] + 1024
    reserve(path, day=observation["day"], observed=0, planned=planned,
            tokens=tokens, clock=clock, sleeper=sleeper)
