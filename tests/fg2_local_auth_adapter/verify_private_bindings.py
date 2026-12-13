"""Sanitized preflight for local private provider bindings; makes no network call."""
from __future__ import annotations

import hashlib
import os
import re
import sys

from fg2_real_external_policy import CF_ACCOUNT_ID_RE


def main() -> int:
    key = os.environ.get("OPENAI_API_KEY", "")
    if not key or re.search(r"[\r\n\x00]", key):
        print("phase=private_provider_bindings|result=FAIL|code=openai_binding_missing", file=sys.stderr)
        return 2
    print("phase=private_provider_bindings|result=PASS|openai=loaded|cloudflare=disabled|network=none")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
