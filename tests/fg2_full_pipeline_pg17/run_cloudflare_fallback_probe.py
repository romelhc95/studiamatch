"""Retired FG2 probe: retained entrypoint rejects before any external effect."""


def main() -> int:
    raise SystemExit("phase=fg2_provider_policy|result=REJECTED|code=cloudflare_disabled")


if __name__ == "__main__":
    main()
