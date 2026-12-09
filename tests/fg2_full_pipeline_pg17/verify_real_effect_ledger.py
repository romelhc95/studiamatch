"""Validate sanitized effect counts for one exact real-service rehearsal phase."""
from __future__ import annotations

from collections import Counter
import hashlib
import fcntl
import json
import os
from pathlib import Path
import stat
import sys

sys.path.insert(0, str(Path(__file__).parents[1] / "fg2_local_auth_adapter"))
from fg2_real_external_policy import (
    SCHEDULED_FIRST_PASS_PROVIDER_BUDGET,
    SCHEDULED_FIRST_PASS_LOCAL_DATABASE_WRITE_BUDGET,
    SCHEDULED_FIRST_PASS_WEB_BUDGET,
    SCHEDULED_SECOND_PASS_PROVIDER_BUDGET,
    SCHEDULED_SECOND_PASS_WEB_BUDGET,
)

CAPS = {
    "scheduled_harvest_first_pass": (*SCHEDULED_FIRST_PASS_WEB_BUDGET, 0, 0, 100, "allowed"),
    "scheduled_enrichment_first_pass": (0, 0, *SCHEDULED_FIRST_PASS_PROVIDER_BUDGET, 100, "allowed"),
    "scheduled_local_workers_first_pass": (0, 0, 0, 0, SCHEDULED_FIRST_PASS_LOCAL_DATABASE_WRITE_BUDGET, "allowed"),
    "scheduled_second_pass_no_provider": (*SCHEDULED_SECOND_PASS_WEB_BUDGET, 0, 0, 100, "allowed"),
    "scheduled_second_pass_enrichment": (0, 0, *SCHEDULED_SECOND_PASS_PROVIDER_BUDGET, 100, "allowed"),
    "second_pass_no_provider_no_writes_harvest": (*SCHEDULED_SECOND_PASS_WEB_BUDGET, 0, 0, 0, "blocked"),
    "second_pass_no_provider_no_writes_workers": (0, 0, 0, 0, 0, "blocked"),
    "cloudflare_fallback_probe": (0, 0, 0, 1, 0, "blocked"),
}
WEB_HOSTS = {
    "educacioncontinua.cibertec.edu.pe",
    "www.newhorizons.edu.pe",
    "www.ulima.edu.pe",
    "posgrado.utec.edu.pe",
    "www.certus.edu.pe",
}
SHARED_BUDGET_CAPS = {
    phase: CAPS[phase]
    for phase in (
        "scheduled_harvest_first_pass",
        "scheduled_enrichment_first_pass",
        "scheduled_local_workers_first_pass",
        "scheduled_second_pass_no_provider",
        "scheduled_second_pass_enrichment",
        "cloudflare_fallback_probe",
    )
}


def verify_shared_budget(phase: str, path: Path, approved_effects_sha256: str) -> int:
    if phase not in SHARED_BUDGET_CAPS:
        return fail("expected_known_shared_budget_phase")
    try:
        sys.path.insert(0, str(Path(__file__).parents[1] / "fg2_local_auth_adapter"))
        from fg2_real_external_policy import (
            ExternalEffectRejected,
            _open_reservation_lock,
            _read_reservation_state,
            _validate_reservation_state,
        )

        web_cap, host_cap, openai_cap, cloudflare_cap, write_cap, _ = SHARED_BUDGET_CAPS[phase]
        expected_limits = {
            "web_requests": web_cap,
            "web_requests_per_host": host_cap,
            "web_hosts": sorted(WEB_HOSTS),
            "openai_calls": openai_cap,
            "cloudflare_calls": cloudflare_cap,
            "local_database_writes": write_cap,
        }
        path_info = path.lstat()
        if not stat.S_ISREG(path_info.st_mode) or stat.S_IMODE(path_info.st_mode) != 0o600:
            return fail("shared_budget_file_permissions_invalid")
        lock_fd = _open_reservation_lock(path)
        state_fd = -1
        try:
            state_fd = os.open(
                path,
                os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
            )
            state = _read_reservation_state(state_fd, path)
            _validate_reservation_state(
                state,
                approved_effects_sha256=approved_effects_sha256,
                effect_phase=phase,
                limits=expected_limits,
            )
            os.lseek(state_fd, 0, os.SEEK_SET)
            digest = hashlib.sha256(os.read(state_fd, 65_537)).hexdigest()
        finally:
            if state_fd >= 0:
                os.close(state_fd)
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
            os.close(lock_fd)
    except (OSError, ExternalEffectRejected, ValueError) as exc:
        return fail("shared_budget_state_invalid:" + (str(exc) if isinstance(exc, ExternalEffectRejected) else "read_error"))
    counts = state["counts"]
    print(
        "phase=shared_effect_budget_postflight|result=PASS|effect_phase=" + phase
        + "|web_requests=" + str(counts["web_requests"])
        + "|web_hosts=" + str(len(counts["web_by_host"]))
        + "|openai_calls=" + str(counts["openai_calls"])
        + "|cloudflare_calls=" + str(counts["cloudflare_calls"])
        + "|local_fixture_writes=" + str(counts["local_database_writes"])
        + "|state_sha256=" + digest
    )
    return 0


def fail(code: str, status: int = 2) -> int:
    print(f"phase=real_effect_ledger|result=FAIL|code={code}", file=sys.stderr)
    return status


def main() -> int:
    if len(sys.argv) == 5 and sys.argv[1] == "--shared-budget":
        return verify_shared_budget(sys.argv[2], Path(sys.argv[3]), sys.argv[4])
    if len(sys.argv) != 3 or sys.argv[1] not in CAPS:
        return fail("expected_known_phase_and_ledger")
    phase = sys.argv[1]
    ledger_path = Path(sys.argv[2])
    try:
        rows = [json.loads(line) for line in ledger_path.read_text(encoding="utf-8").splitlines() if line]
    except (OSError, ValueError):
        return fail("ledger_unreadable_or_invalid")
    if any(not isinstance(row, dict) or not isinstance(row.get("event"), str) for row in rows):
        return fail("ledger_event_shape_invalid")
    web_cap, host_cap, openai_cap, cloudflare_cap, write_cap, write_mode = CAPS[phase]
    web = [row for row in rows if row["event"] == "public_web_request_started"]
    openai = [row for row in rows if row["event"] == "openai_request_started"]
    cloudflare = [row for row in rows if row["event"] == "cloudflare_request_started"]
    writes = [row for row in rows if row["event"] == "local_database_write_blocked"]
    local_writes = [row for row in rows if row["event"] == "local_database_write_started"]
    per_host = Counter(str(row.get("host")) for row in web)
    if len(web) > web_cap or any(count > host_cap for count in per_host.values()):
        return fail("web_effect_cap_exceeded")
    if len(openai) > openai_cap or len(cloudflare) > cloudflare_cap:
        return fail("provider_effect_cap_exceeded")
    if len(local_writes) > write_cap:
        return fail("local_database_write_cap_exceeded")
    if write_mode == "blocked" and local_writes:
        return fail("blocked_phase_recorded_successful_database_write", 3)
    if len(writes) > 0 and write_mode != "blocked":
        return fail("unexpected_blocked_database_write")
    if phase == "cloudflare_fallback_probe" and (len(cloudflare) != 1 or web or openai or writes or local_writes):
        return fail("fallback_probe_effects_not_exact")
    if phase in {"scheduled_second_pass_no_provider", "second_pass_no_provider_no_writes_harvest"} and (openai or cloudflare or writes):
        return fail("second_pass_provider_or_write_effect_seen", 3)
    if phase == "second_pass_no_provider_no_writes_workers" and (web or openai or cloudflare or writes):
        return fail("second_pass_provider_or_write_effect_seen", 3)
    print(
        f"phase=real_effect_ledger|result=PASS|name={phase}|web_requests={len(web)}"
        f"|openai_calls={len(openai)}|cloudflare_calls={len(cloudflare)}"
        f"|local_fixture_writes={len(local_writes)}|blocked_write_attempts={len(writes)}"
        f"|hosts={len(per_host)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
