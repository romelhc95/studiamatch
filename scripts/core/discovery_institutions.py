import json
import os
import pathlib
import re
import sys
import unicodedata
from urllib.parse import urlparse

from dotenv import load_dotenv

# Add the parent directory to sys.path for shared imports.
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shared.db_client import (  # noqa: E402
    DatabaseAPIError,
    DatabaseWriteOutcomeUnknown,
    get_db_client,
)

load_dotenv()

db = get_db_client()
_HOST_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
PENDING_PROFILE = {
    "profile_status": "pending_review",
    "site_type": None,
    "discovery_mode": None,
    "seed_urls": [],
    "discovery_enabled": False,
    "pipeline_enabled": False,
    "production_enabled": False,
}
PROFILE_CATALOG_COLUMNS = (
    "institution_id,profile_status,site_type,discovery_mode,seed_urls,"
    "discovery_enabled,pipeline_enabled,production_enabled"
)


def _is_f10_production_canary():
    return bool(os.getenv("F10_PRODUCTION_CANARY_RUN_ID", "").strip())


def _source_label(value=None):
    return "source=redacted" if _is_f10_production_canary() else str(value)


def source_slug(name):
    """Return the stable ASCII slug shared by config filtering and new rows."""
    normalized = unicodedata.normalize("NFKD", str(name or ""))
    ascii_name = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")


def _canonical_hostname(value):
    """Return exact host identity; only one leading www label is an alias."""
    raw = str(value or "").strip()
    if not raw or any(ch.isspace() for ch in raw):
        return None
    candidate = raw if "://" in raw else f"//{raw}"
    try:
        parsed = urlparse(candidate)
        if "://" in raw and parsed.scheme.lower() not in {"http", "https"}:
            return None
        if parsed.username is not None or parsed.password is not None:
            return None
        # Accessing .port validates its syntax and range. Ports do not identify
        # a different institution host for catalog matching.
        _ = parsed.port
        hostname = parsed.hostname
    except ValueError:
        return None
    if not hostname:
        return None
    if hostname.endswith(".."):
        return None
    if hostname.endswith("."):
        hostname = hostname[:-1]
    try:
        ascii_host = hostname.encode("idna").decode("ascii").lower()
    except (UnicodeError, UnicodeEncodeError):
        return None
    if not ascii_host or len(ascii_host) > 253:
        return None
    labels = ascii_host.split(".")
    if any(not _HOST_LABEL_RE.fullmatch(label) for label in labels):
        return None
    if ascii_host.startswith("www."):
        ascii_host = ascii_host[4:]
    return ascii_host or None


def _validated_sources(raw_sources):
    if not isinstance(raw_sources, list) or not raw_sources:
        raise RuntimeError("config/institution_sources.json must be a non-empty list")
    sources = []
    seen_slugs = set()
    seen_hosts = set()
    for index, raw_source in enumerate(raw_sources, start=1):
        if not isinstance(raw_source, dict):
            raise RuntimeError(f"institution source #{index} must be an object")
        name_value = raw_source.get("name")
        url_value = raw_source.get("url")
        if not isinstance(name_value, str) or not isinstance(url_value, str):
            raise RuntimeError(f"institution source #{index} must include a valid name and public http(s) host")
        name = name_value.strip()
        url = url_value.strip()
        try:
            parsed = urlparse(url)
        except ValueError as exc:
            raise RuntimeError(
                f"institution source #{index} must include a valid name and public http(s) host"
            ) from exc
        slug = source_slug(name)
        hostname = _canonical_hostname(url)
        if (
            not name
            or parsed.scheme.lower() not in {"http", "https"}
            or not parsed.netloc
            or hostname is None
            or not _SLUG_RE.fullmatch(slug)
            or len(slug) > 255
        ):
            raise RuntimeError(f"institution source #{index} must include a valid name and public http(s) host")
        if slug in seen_slugs:
            raise RuntimeError(f"duplicate institution source slug: {slug}")
        if hostname in seen_hosts:
            raise RuntimeError(f"duplicate canonical host in institution sources: {hostname}")
        seen_slugs.add(slug)
        seen_hosts.add(hostname)
        sources.append(
            {
                **raw_source,
                "name": name,
                "url": url,
                "_source_slug": slug,
                "_canonical_host": hostname,
            }
        )
    return sources


def load_sources(only_source_slug=None, config_path=None):
    """Load and validate the full versioned source list before any DB access."""
    path = pathlib.Path(config_path) if config_path else (
        pathlib.Path(__file__).parent.parent.parent / "config" / "institution_sources.json"
    )
    if not path.exists():
        raise RuntimeError("config/institution_sources.json is required")
    try:
        raw_sources = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RuntimeError("config/institution_sources.json is unreadable or invalid JSON") from exc
    sources = _validated_sources(raw_sources)
    if only_source_slug:
        selected_slug = source_slug(only_source_slug)
        sources = [source for source in sources if source["_source_slug"] == selected_slug]
        if not sources:
            message = "source_slug not found in config/institution_sources.json"
            if not _is_f10_production_canary():
                message += f": {only_source_slug}"
            raise RuntimeError(message)
    print(f"INFO: Loaded {len(sources)} institutions from config/institution_sources.json")
    return sources


def _read_catalog():
    institutions = db.select_all_service_raise(
        "institutions",
        columns="id,name,slug,website_url,status,type",
        order="id.asc",
    )
    profiles = db.select_all_pipeline_raise(
        "institution_site_profiles",
        columns=PROFILE_CATALOG_COLUMNS,
        order="institution_id.asc",
    )
    if not isinstance(institutions, list) or not isinstance(profiles, list):
        raise DatabaseAPIError("FG1 catalog read returned invalid rows")
    return institutions, profiles


def _index_catalog(institutions, profiles):
    by_host = {}
    by_slug = {}
    institution_by_id = {}
    for institution in institutions:
        if not isinstance(institution, dict) or not institution.get("id") or not institution.get("slug"):
            raise DatabaseAPIError("FG1 institution inventory contains an invalid row", table="institutions")
        institution_id = str(institution["id"])
        if institution_id in institution_by_id:
            raise DatabaseAPIError(
                "FG1 institution inventory contains duplicate ids",
                table="institutions",
            )
        slug = str(institution["slug"])
        institution_by_id[institution_id] = institution
        by_slug.setdefault(slug, []).append(institution)
        host = _canonical_hostname(institution.get("website_url"))
        if host:
            by_host.setdefault(host, []).append(institution)
    profile_by_institution = {}
    for profile in profiles:
        if not isinstance(profile, dict) or not profile.get("institution_id"):
            raise DatabaseAPIError(
                "FG1 profile inventory contains an invalid row",
                table="institution_site_profiles",
            )
        key = str(profile["institution_id"])
        if key in profile_by_institution:
            raise DatabaseAPIError(
                "FG1 profile inventory contains duplicate institution rows",
                table="institution_site_profiles",
            )
        profile_by_institution[key] = profile
    return by_host, by_slug, institution_by_id, profile_by_institution


def _pending_profile(institution_id):
    return {"institution_id": str(institution_id), **PENDING_PROFILE}


def _is_closed_pending_profile(profile, institution_id):
    return (
        str(profile.get("institution_id")) == str(institution_id)
        and profile.get("profile_status") == "pending_review"
        and profile.get("site_type") is None
        and profile.get("discovery_mode") is None
        and profile.get("seed_urls") == []
        and profile.get("discovery_enabled") is False
        and profile.get("pipeline_enabled") is False
        and profile.get("production_enabled") is False
    )


def _refresh_catalog():
    return _index_catalog(*_read_catalog())


def _reconcile_institution(slug, hostname):
    by_host, by_slug, by_id, profiles = _refresh_catalog()
    slug_rows = by_slug.get(slug, [])
    host_rows = by_host.get(hostname, [])
    if len(slug_rows) > 1 or len(host_rows) > 1:
        raise DatabaseAPIError("FG1 catalog identity is ambiguous", table="institutions")
    if host_rows and host_rows[0].get("slug") != slug:
        raise DatabaseAPIError(
            "FG1 canonical host is already assigned to a different institution slug",
            table="institutions",
            status_code=409,
        )
    if slug_rows and (not host_rows or slug_rows[0].get("id") != host_rows[0].get("id")):
        raise DatabaseAPIError("FG1 institution slug is already assigned to another host", table="institutions", status_code=409)
    if not host_rows:
        return None
    return host_rows[0], profiles.get(str(host_rows[0]["id"]))


def _ensure_pending_profile(institution, profile, *, allow_insert):
    if profile is not None:
        return True, False
    institution_id = institution.get("id")
    if not institution_id:
        raise DatabaseAPIError("FG1 institution readback is missing its id", table="institutions")
    if not allow_insert:
        raise DatabaseAPIError("FG1 --no-insert rejected an institution without a profile", table="institution_site_profiles")
    try:
        rows = db.insert_once_raise(
            "institution_site_profiles", _pending_profile(institution_id)
        )
        if len(rows) != 1 or not _is_closed_pending_profile(rows[0], institution_id):
            raise DatabaseWriteOutcomeUnknown(
                "FG1 profile insert representation did not prove the closed pending state",
                table="institution_site_profiles",
            )
        return True, True
    except (DatabaseAPIError, DatabaseWriteOutcomeUnknown) as exc:
        if not (
            isinstance(exc, DatabaseWriteOutcomeUnknown)
            or getattr(exc, "status_code", None) == 409
        ):
            raise
        _, _, _, current_profiles = _refresh_catalog()
        existing = current_profiles.get(str(institution_id))
        if existing and _is_closed_pending_profile(existing, institution_id):
            return True, False
        if existing:
            raise DatabaseAPIError(
                "FG1 concurrent profile is not safely pending; manual review required",
                table="institution_site_profiles",
            ) from exc
        raise DatabaseWriteOutcomeUnknown(
            "FG1 profile write could not be confirmed; no retry was made",
            table="institution_site_profiles",
        ) from exc


def _process_source(source, catalog, *, allow_insert):
    by_host, by_slug, _, profile_by_institution = catalog
    hostname = source["_canonical_host"]
    slug = source["_source_slug"]
    host_rows = by_host.get(hostname, [])
    slug_rows = by_slug.get(slug, [])
    if len(host_rows) > 1 or len(slug_rows) > 1:
        raise DatabaseAPIError("FG1 catalog identity is ambiguous", table="institutions")
    if slug_rows and (not host_rows or slug_rows[0].get("id") != host_rows[0].get("id")):
        raise DatabaseAPIError(
            "FG1 institution slug is already assigned to another host",
            table="institutions",
            status_code=409,
        )

    institution_created = False
    if host_rows:
        institution = host_rows[0]
        if institution.get("slug") != slug:
            raise DatabaseAPIError(
                "FG1 canonical host is already assigned to a different institution slug",
                table="institutions",
                status_code=409,
            )
        profile = profile_by_institution.get(str(institution["id"]))
        _, profile_created = _ensure_pending_profile(
            institution, profile, allow_insert=allow_insert
        )
        return institution_created, profile_created, True

    if not allow_insert:
        raise DatabaseAPIError("FG1 --no-insert rejected a missing institution", table="institutions")

    data = {"name": source["name"], "slug": slug, "website_url": source["url"]}
    try:
        rows = db.insert_once_raise("institutions", data)
        if len(rows) != 1:
            raise DatabaseWriteOutcomeUnknown(
                "FG1 institution insert representation was ambiguous",
                table="institutions",
            )
        institution = rows[0]
        if (
            institution.get("slug") != slug
            or _canonical_hostname(institution.get("website_url")) != hostname
            or not institution.get("id")
        ):
            raise DatabaseWriteOutcomeUnknown(
                "FG1 institution insert representation did not match the requested identity",
                table="institutions",
            )
        institution_created = True
    except (DatabaseAPIError, DatabaseWriteOutcomeUnknown) as exc:
        if not (
            isinstance(exc, DatabaseWriteOutcomeUnknown)
            or getattr(exc, "status_code", None) == 409
        ):
            raise
        reconciled = _reconcile_institution(slug, hostname)
        if reconciled is None:
            raise DatabaseWriteOutcomeUnknown(
                "FG1 institution write could not be confirmed; no retry was made",
                table="institutions",
            ) from exc
        institution, reconciled_profile = reconciled
        institution_created = False
    else:
        reconciled_profile = None

    try:
        profile_ok, profile_created = _ensure_pending_profile(
            institution, reconciled_profile, allow_insert=allow_insert
        )
    except (DatabaseAPIError, DatabaseWriteOutcomeUnknown) as exc:
        if institution_created:
            # This first write is proven even when the dependent profile fails.
            exc.fg1_institution_created = True
        raise
    if not profile_ok:
        raise DatabaseAPIError("FG1 pending profile was not confirmed", table="institution_site_profiles")
    return institution_created, profile_created, not institution_created


def run_discovery(source_slug_filter=None, allow_insert=True):
    print("INFO: Iniciando Descubrimiento de Instituciones Nivel 1...")
    sources = load_sources(source_slug_filter)
    try:
        catalog = _index_catalog(*_read_catalog())
    except Exception as exc:
        print(f"ERROR: Catalog read failed ({type(exc).__name__}).")
        return 1

    created_institutions = 0
    created_pending_profiles = 0
    skipped = 0
    failed = 0
    for source in sources:
        try:
            created, profile_created, was_existing = _process_source(
                source, catalog, allow_insert=allow_insert
            )
            created_institutions += int(created)
            created_pending_profiles += int(profile_created)
            skipped += int(was_existing and not profile_created)
            # Refresh local indexes after each confirmed write so later sources
            # in the same invocation cannot bypass duplicate identity checks.
            if created or profile_created:
                catalog = _refresh_catalog()
            if created:
                print(
                    f"NEW: {_source_label(source['name'])} registered; "
                    "profile_status=pending_review gates=false."
                )
            elif profile_created:
                print(
                    f"PENDING: {_source_label(source['name'])} received "
                    "profile_status=pending_review gates=false."
                )
            else:
                print(f"SKIP: {_source_label(source['name'])} already exists with a profile.")
        except Exception as exc:
            failed += 1
            institution_created = bool(getattr(exc, "fg1_institution_created", False))
            created_institutions += int(institution_created)
            detail = type(exc).__name__
            if institution_created:
                detail += " partial=confirmed_institution_profile_unconfirmed"
            if isinstance(exc, DatabaseAPIError):
                detail += f" table={exc.table or 'unknown'}"
                if exc.status_code is not None:
                    detail += f" http={exc.status_code}"
                if not _is_f10_production_canary():
                    detail += f" reason={exc}"
            elif isinstance(exc, KeyError) and exc.args:
                detail += f" missing_field={exc.args[0]}"
            print(f"ERROR: {_source_label(source['name'])} failed ({detail}).")

    print(
        "\nSUMMARY: "
        f"new_institutions={created_institutions} "
        f"pending_profiles={created_pending_profiles} "
        f"skipped={skipped} errors={failed}"
    )
    return 1 if failed else 0


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run FG1 institution discovery")
    parser.add_argument("--source-slug", help="Optional source slug for a one-source canary run")
    parser.add_argument("--no-insert", action="store_true", help="Fail instead of inserting missing institutions or profiles")
    args = parser.parse_args()
    try:
        sys.exit(run_discovery(args.source_slug, allow_insert=not args.no_insert))
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}" if _is_f10_production_canary() else f"ERROR: {exc}")
        sys.exit(1)
