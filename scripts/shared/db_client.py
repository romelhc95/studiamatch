import os
import requests
import json
import time
from dotenv import load_dotenv
import re
import urllib.parse

from .supabase_credentials import (
    PUBLISHABLE_KEY_PREFIX,
    SECRET_KEY_PREFIX,
    SupabaseCredentialError,
    build_supabase_headers,
    get_publishable_key,
    get_secret_key,
    validate_api_key,
)

DNS_RETRY_DELAYS = [5, 10, 20]
DNS_RETRY_MAX = 3


class DatabaseAPIError(RuntimeError):
    """Raised when the Data API returns an unexpected response."""

    def __init__(self, message, *, table=None, status_code=None):
        super().__init__(message)
        self.table = table
        self.status_code = status_code


class DatabaseWriteOutcomeUnknown(DatabaseAPIError):
    """A single-attempt write may have committed but its result was lost."""


def _request_with_retry(method, url, **kwargs):
    """
    Executes an HTTP request with exponential backoff retry for DNS/connection errors.
    Non-transient errors (4xx, 5xx) are NOT retried — only network-level failures.
    """
    last_err = None
    for attempt in range(1, DNS_RETRY_MAX + 1):
        try:
            return method(url, **kwargs)
        except (requests.exceptions.ConnectionError,
                getattr(requests.exceptions, 'DNSResolutionError', requests.exceptions.ConnectionError),
                requests.exceptions.Timeout) as e:
            last_err = e
            if attempt < DNS_RETRY_MAX:
                delay = DNS_RETRY_DELAYS[attempt - 1]
                print(f"DB_CLIENT_RETRY: Attempt {attempt}/{DNS_RETRY_MAX} failed ({type(e).__name__}). Retrying in {delay}s...")
                time.sleep(delay)
            else:
                print(
                    f"DB_CLIENT_RETRY: All {DNS_RETRY_MAX} attempts failed "
                    f"({type(e).__name__})."
                )
    raise last_err

# Try to load env files from the root of the project (3 levels up from this script: scripts/shared/db_client.py)
root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
env_local = os.path.join(root_dir, '.env.local')
env_std = os.path.join(root_dir, '.env')

if os.path.exists(env_local):
    print(f"DB_CLIENT: Loading env from {env_local}")
    load_dotenv(env_local)
elif os.path.exists(env_std):
    print(f"DB_CLIENT: Loading env from {env_std}")
    load_dotenv(env_std)
else:
    print("DB_CLIENT: Falling back to standard dotenv search")
    load_dotenv() # Fallback to standard search

class DatabaseClient:
    """
    Universal Database Client for StudIAMatch.
    Uses Publishable key for frontend reads (respects RLS, public API)
    and Secret key (service_role) for pipeline writes+reads (bypasses RLS).
    
    Key hierarchy:
    - Publishable key (sb_publishable_...): Frontend-facing reads, respects RLS.
      Used by `select()` for public tables (courses with is_active=true).
    - Secret key (sb_secret_...): Server-side pipeline operations, bypasses RLS.
      Used by all writes and by `select_pipeline()` for pipeline table reads.
    
    Legacy anon keys are not used; Supabase recommends Publishable keys as
    the modern replacement.
    """
    PIPELINE_TABLES = frozenset([
        'staging_raw', 'cleansed_programs', 'enriched_programs',
        'institution_site_profiles',
    ])

    def __init__(self, supabase_url=None, supabase_key=None):
        self.supabase_url = supabase_url if supabase_url is not None else (os.getenv("SUPABASE_URL") or os.getenv("NEXT_PUBLIC_SUPABASE_URL"))
        if supabase_key is None:
            self._publishable_key = get_publishable_key(required=False)
            self._service_key = get_secret_key(required=False)
        else:
            # An explicitly injected identity must not inherit a key from a
            # different environment through the process-level configuration.
            self._publishable_key = None
            self._service_key = None
            if not isinstance(supabase_key, str):
                raise SupabaseCredentialError(
                    "supabase_key must be a modern Supabase API key string"
                )
            if supabase_key.startswith(PUBLISHABLE_KEY_PREFIX):
                self._publishable_key = validate_api_key(
                    supabase_key,
                    kind="publishable",
                    variable_name="supabase_key",
                )
            elif supabase_key.startswith(SECRET_KEY_PREFIX):
                self._service_key = validate_api_key(
                    supabase_key,
                    kind="secret",
                    variable_name="supabase_key",
                )
            else:
                raise SupabaseCredentialError(
                    "supabase_key must use a modern Supabase API key prefix"
                )
        self.supabase_key = self._service_key or self._publishable_key

    def _get_headers(self, use_service_role=None):
        if use_service_role is True:
            if not self._service_key:
                raise SupabaseCredentialError(
                    "Service operations require a configured Supabase secret key"
                )
            return build_supabase_headers(self._service_key, kind="secret")
        if use_service_role is False:
            if not self._publishable_key:
                raise SupabaseCredentialError(
                    "Public operations require a configured Supabase publishable key"
                )
            return build_supabase_headers(self._publishable_key, kind="publishable")
        if self._service_key:
            return build_supabase_headers(self._service_key, kind="secret")
        if self._publishable_key:
            return build_supabase_headers(self._publishable_key, kind="publishable")
        raise SupabaseCredentialError("No modern Supabase API key is configured")

    def _select_api(
        self,
        table,
        filters,
        columns,
        limit,
        order,
        use_service_role=False,
        raise_on_error=False,
    ):
        if columns == "count":
            url = f"{self.supabase_url}/rest/v1/{table}?select=count"
        else:
            url = f"{self.supabase_url}/rest/v1/{table}?select={columns}"
            
        if filters:
            url += f"&{filters}"
        if order:
            url += f"&order={order}"
        if limit:
            url += f"&limit={limit}"
            
        res = _request_with_retry(requests.get, url, headers=self._get_headers(use_service_role=use_service_role))
        if res.status_code == 200:
            data = res.json()
            if columns == "count":
                return data
            return data
        if raise_on_error:
            raise DatabaseAPIError(
                f"DB select failed for {table}: HTTP {res.status_code}",
                table=table,
                status_code=res.status_code,
            )
        return []

    def _insert_api(self, table, data):
        url = f"{self.supabase_url}/rest/v1/{table}"
        res = _request_with_retry(requests.post, url, headers=self._get_headers(use_service_role=True), json=data)
        if res.status_code in [200, 201, 204]:
            return res.json() if res.content else {"status": "success"}
        print(f"DB_CLIENT_API_ERROR (Insert): {res.status_code} - {(res.text or '')[:200]}")
        return None

    def _patch_api(self, table, filters, data, raise_on_error=False, return_representation=False):
        url = f"{self.supabase_url}/rest/v1/{table}?{filters}"
        headers = self._get_headers(True)
        if return_representation:
            headers["Prefer"] = "return=representation"
        res = _request_with_retry(requests.patch, url, headers=headers, json=data)
        if return_representation:
            if res.status_code not in (200, 201):
                raise DatabaseAPIError(
                    f"DB patch representation failed for {table}: HTTP {res.status_code}"
                )
            try:
                payload = res.json()
            except ValueError as exc:
                raise DatabaseAPIError(
                    f"DB patch representation invalid JSON for {table}"
                ) from exc
            if not isinstance(payload, list):
                raise DatabaseAPIError(
                    f"DB patch representation invalid payload for {table}"
                )
            return payload
        if res.status_code in [200, 204]:
            return {"status": "success"}
        if raise_on_error:
            raise RuntimeError(
                f"DB patch failed for {table}: HTTP {res.status_code}"
            )
        print(f"DB_CLIENT_API_ERROR (Patch): {res.status_code} - {(res.text or '')[:200]}")
        return {"status": "error"}

    def _delete_api(self, table, filters):
        url = f"{self.supabase_url}/rest/v1/{table}?{filters}"
        res = _request_with_retry(requests.delete, url, headers=self._get_headers(use_service_role=True))
        if res.status_code in [200, 201, 204]:
            return res.json() if res.content else {"status": "success"}
        print(f"DB_CLIENT_API_ERROR (Delete {table}): {res.status_code} - {(res.text or '')[:200]}")
        return None

    def _upsert_api(self, table, data, on_conflict):
        url = f"{self.supabase_url}/rest/v1/{table}"
        if on_conflict:
            url += f"?on_conflict={on_conflict}"
        headers = self._get_headers(use_service_role=True)
        headers["Prefer"] = "resolution=merge-duplicates,return=representation"
        is_batch = isinstance(data, list)
        res = _request_with_retry(requests.post, url, headers=headers, json=data)
        if res.status_code in [200, 201, 204]:
            return res.json() if res.content else {"status": "success"}
        print(f"DB_CLIENT_API_ERROR (Upsert {table}): {res.status_code} - {(res.text or '')[:200]}")
        return None

    # --- Public API methods (Cloud-Only) ---

    def select(self, table, filters=None, columns="*", limit=None, order=None):
        """Select records with Publishable key (respects RLS). For public tables only."""
        return self._select_api(table, filters, columns, limit, order, use_service_role=False)

    def select_service(self, table, filters=None, columns="*", limit=None, order=None):
        """Select with the configured secret key for explicit backend tooling."""
        return self._select_api(table, filters, columns, limit, order, use_service_role=True)

    def select_service_raise(
        self, table, filters=None, columns="*", limit=None, order=None
    ):
        """Select privileged data and raise when the Data API request fails."""
        return self._select_api(
            table,
            filters,
            columns,
            limit,
            order,
            use_service_role=True,
            raise_on_error=True,
        )

    def select_raise(self, table, filters=None, columns="*", limit=None, order=None):
        """Select public data and raise when the Data API request fails."""
        return self._select_api(
            table,
            filters,
            columns,
            limit,
            order,
            use_service_role=False,
            raise_on_error=True,
        )

    def select_pipeline(self, table, filters=None, columns="*", limit=None, order=None):
        """
        Select records with Secret key (bypasses RLS). For pipeline tables only.
        Required because pipeline tables (staging_raw, cleansed_programs, enriched_programs,
        institution_site_profiles) have RLS policies that block public access.
        Generic: works for any institution, not DMC-specific.
        
        Raises ValueError if called on a non-pipeline table (defense-in-depth).
        """
        if table not in self.PIPELINE_TABLES:
            raise ValueError(
                f"select_pipeline() called on non-pipeline table '{table}'. "
                f"Allowed: {sorted(self.PIPELINE_TABLES)}"
            )
        return self._select_api(table, filters, columns, limit, order, use_service_role=True)

    def select_pipeline_raise(
        self, table, filters=None, columns="*", limit=None, order=None
    ):
        """Select pipeline data and raise instead of returning a false empty queue."""
        if table not in self.PIPELINE_TABLES:
            raise ValueError(
                f"select_pipeline_raise() called on non-pipeline table '{table}'. "
                f"Allowed: {sorted(self.PIPELINE_TABLES)}"
            )
        return self._select_api(
            table,
            filters,
            columns,
            limit,
            order,
            use_service_role=True,
            raise_on_error=True,
        )

    def count_pipeline(self, table, filters=None):
        """
        Returns exact count of rows for pipeline tables using Secret key (bypasses RLS).
        Analogous to select_pipeline() but returns count.
        """
        if table not in self.PIPELINE_TABLES:
            raise ValueError(
                f"count_pipeline() called on non-pipeline table '{table}'. "
                f"Allowed: {sorted(self.PIPELINE_TABLES)}"
            )
        url = f"{self.supabase_url}/rest/v1/{table}?select=id&limit=0"
        if filters:
            url += f"&{filters}"
        headers = self._get_headers(use_service_role=True)
        headers["Prefer"] = "count=exact"
        res = _request_with_retry(requests.get, url, headers=headers)
        if res.status_code in (200, 206):
            content_range = res.headers.get("Content-Range", "")
            if content_range:
                parts = content_range.split("/")
                if len(parts) == 2:
                    try:
                        return int(parts[1])
                    except ValueError:
                        pass
        return 0

    def count_pipeline_raise(self, table, filters=None):
        """Return a pipeline count and raise when the Data API cannot prove it."""
        if table not in self.PIPELINE_TABLES:
            raise ValueError(
                f"count_pipeline_raise() called on non-pipeline table '{table}'. "
                f"Allowed: {sorted(self.PIPELINE_TABLES)}"
            )
        url = f"{self.supabase_url}/rest/v1/{table}?select=id&limit=0"
        if filters:
            url += f"&{filters}"
        headers = self._get_headers(use_service_role=True)
        headers["Prefer"] = "count=exact"
        res = _request_with_retry(requests.get, url, headers=headers)
        if res.status_code not in (200, 206):
            raise RuntimeError(
                f"DB count failed for {table}: HTTP {res.status_code}"
            )
        content_range = res.headers.get("Content-Range", "")
        if "/" not in content_range:
            raise RuntimeError(f"DB count missing Content-Range for {table}")
        try:
            return int(content_range.split("/", 1)[1])
        except ValueError as exc:
            raise RuntimeError(f"DB count invalid for {table}") from exc

    def insert(self, table, data):
        """Insert a record via Supabase REST API."""
        if isinstance(data, list):
            return self._upsert_api(table, data, on_conflict=None)
        return self._insert_api(table, data)

    def insert_once_raise(self, table, data):
        """Perform one insert attempt; reconcile uncertain outcomes at the caller."""
        url = f"{self.supabase_url}/rest/v1/{table}"
        headers = self._get_headers(use_service_role=True)
        headers["Prefer"] = "return=representation"
        try:
            res = requests.post(
                url,
                headers=headers,
                json=data,
                timeout=30,
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise DatabaseWriteOutcomeUnknown(
                f"DB insert outcome unknown for {table}; no retry was made",
                table=table,
            ) from exc
        if res.status_code in (200, 201):
            try:
                payload = res.json()
            except ValueError as exc:
                raise DatabaseWriteOutcomeUnknown(
                    f"DB insert response unreadable for {table}; no retry was made",
                    table=table,
                    status_code=res.status_code,
                ) from exc
            if (
                not isinstance(payload, list)
                or len(payload) != 1
                or not isinstance(payload[0], dict)
            ):
                raise DatabaseWriteOutcomeUnknown(
                    f"DB insert representation ambiguous for {table}; no retry was made",
                    table=table,
                    status_code=res.status_code,
                )
            return payload
        if 300 <= res.status_code < 400 or res.status_code >= 500 or res.status_code in (202, 204):
            raise DatabaseWriteOutcomeUnknown(
                f"DB insert outcome unknown for {table}: HTTP {res.status_code}; no retry was made",
                table=table,
                status_code=res.status_code,
            )
        raise DatabaseAPIError(
            f"DB insert rejected for {table}: HTTP {res.status_code}",
            table=table,
            status_code=res.status_code,
        )

    def patch(self, table, filters, data):
        """Update records via Supabase REST API."""
        return self._patch_api(table, filters, data)

    def patch_raise(self, table, filters, data):
        """Update privileged data and raise when persistence is not proven."""
        return self._patch_api(table, filters, data, raise_on_error=True)

    def patch_exact_one_raise(self, table, filters, data, expected_id):
        """Patch and prove exactly one returned row matches the intended id."""
        rows = self._patch_api(
            table,
            filters,
            data,
            raise_on_error=True,
            return_representation=True,
        )
        if len(rows) != 1:
            raise DatabaseAPIError(
                f"DB patch expected exactly one row for {table}, got {len(rows)}"
            )
        returned_id = rows[0].get("id") if isinstance(rows[0], dict) else None
        if returned_id != expected_id:
            raise DatabaseAPIError(
                f"DB patch returned unexpected id for {table}: {returned_id}"
            )
        return rows[0]

    def upsert(self, table, data, on_conflict=None):
        """Upsert records via Supabase REST API."""
        return self._upsert_api(table, data, on_conflict)

    def select_all(self, table, filters=None, columns="*", batch_size=1000, order=None):
        """
        Paginated select with Publishable key (respects RLS). For public tables only.
        Supabase API limits results to 1000 by default, so this handles pagination transparently.
        """
        all_results = []
        offset = 0
        while True:
            limit = min(batch_size, 1000)
            url = f"{self.supabase_url}/rest/v1/{table}?select={columns}"
            if filters:
                url += f"&{filters}"
            if order:
                url += f"&order={order}"
            url += f"&limit={limit}&offset={offset}"
            headers = self._get_headers(use_service_role=False)
            headers["Range"] = f"{offset}-{offset + limit - 1}"
            headers["Prefer"] = "count=exact"
            res = _request_with_retry(requests.get, url, headers=headers)
            if res.status_code == 200:
                batch = res.json()
                if not batch:
                    break
                all_results.extend(batch)
                offset += len(batch)
                if len(batch) < limit:
                    break
            else:
                print(f"DB_CLIENT_API_ERROR (SelectAll {table}): {res.status_code} - {(res.text or '')[:200]}")
                break
        return all_results

    def select_all_service(self, table, filters=None, columns="*", batch_size=1000, order=None):
        """Paginated select with the configured secret key for backend tooling."""
        all_results = []
        offset = 0
        while True:
            limit = min(batch_size, 1000)
            url = f"{self.supabase_url}/rest/v1/{table}?select={columns}"
            if filters:
                url += f"&{filters}"
            if order:
                url += f"&order={order}"
            url += f"&limit={limit}&offset={offset}"
            headers = self._get_headers(use_service_role=True)
            headers["Range"] = f"{offset}-{offset + limit - 1}"
            headers["Prefer"] = "count=exact"
            res = _request_with_retry(requests.get, url, headers=headers)
            if res.status_code not in (200, 206):
                raise DatabaseAPIError(
                    f"SelectAllService failed for {table}: "
                    f"unexpected HTTP status {res.status_code}"
                )
            batch = res.json()
            if not batch:
                break
            all_results.extend(batch)
            offset += len(batch)
            if len(batch) < limit:
                break
        return all_results

    def _select_all_raise(self, table, filters=None, columns="*", batch_size=1000, order=None):
        """Read every row or fail when PostgREST cannot prove pagination is complete."""
        if batch_size < 1:
            raise ValueError("batch_size must be positive")
        all_results = []
        offset = 0
        total = None
        limit = min(batch_size, 1000)
        while total is None or offset < total:
            url = f"{self.supabase_url}/rest/v1/{table}?select={columns}"
            if filters:
                url += f"&{filters}"
            if order:
                url += f"&order={order}"
            url += f"&limit={limit}&offset={offset}"
            headers = self._get_headers(use_service_role=True)
            headers["Range"] = f"{offset}-{offset + limit - 1}"
            headers["Prefer"] = "count=exact"
            try:
                res = _request_with_retry(
                    requests.get, url, headers=headers, timeout=30
                )
            except requests.RequestException as exc:
                raise DatabaseAPIError(
                    f"DB select-all transport failed for {table}", table=table
                ) from exc
            if res.status_code not in (200, 206):
                raise DatabaseAPIError(
                    f"DB select-all failed for {table}: HTTP {res.status_code}",
                    table=table,
                    status_code=res.status_code,
                )
            try:
                batch = res.json()
            except ValueError as exc:
                raise DatabaseAPIError(
                    f"DB select-all returned invalid JSON for {table}", table=table
                ) from exc
            if not isinstance(batch, list):
                raise DatabaseAPIError(
                    f"DB select-all returned invalid rows for {table}", table=table
                )
            content_range = res.headers.get("Content-Range", "")
            match = re.fullmatch(
                r"(\d+)-(\d+|\*)/(\d+|\*)|\*/(\d+)", content_range
            )
            if not match:
                raise DatabaseAPIError(
                    f"DB select-all missing or invalid Content-Range for {table}",
                    table=table,
                )
            if match.group(4) is not None:
                start, end, page_total = None, None, int(match.group(4))
            else:
                start = int(match.group(1))
                end = None if match.group(2) == "*" else int(match.group(2))
                page_total = None if match.group(3) == "*" else int(match.group(3))
            if page_total is None:
                raise DatabaseAPIError(
                    f"DB select-all missing exact total for {table}", table=table
                )
            if total is None:
                total = page_total
            elif page_total != total:
                raise DatabaseAPIError(
                    f"DB select-all total changed during pagination for {table}",
                    table=table,
                )
            if total == 0:
                if batch:
                    raise DatabaseAPIError(
                        f"DB select-all returned rows with zero total for {table}",
                        table=table,
                    )
                break
            if not batch or start != offset or len(batch) > limit:
                raise DatabaseAPIError(
                    f"DB select-all returned an incomplete page for {table}",
                    table=table,
                )
            expected_end = offset + len(batch) - 1
            if end != expected_end or expected_end >= total:
                raise DatabaseAPIError(
                    f"DB select-all range mismatch for {table}", table=table
                )
            all_results.extend(batch)
            offset += len(batch)
        if total is None or len(all_results) != total:
            raise DatabaseAPIError(
                f"DB select-all could not prove complete results for {table}",
                table=table,
            )
        return all_results

    def select_all_service_raise(self, table, filters=None, columns="*", batch_size=1000, order=None):
        """Paginate service-role reads and reject incomplete or ambiguous results."""
        return self._select_all_raise(table, filters, columns, batch_size, order)

    def select_all_pipeline_raise(self, table, filters=None, columns="*", batch_size=1000, order=None):
        """Paginate RLS-protected pipeline reads and require a complete result."""
        if table not in self.PIPELINE_TABLES:
            raise ValueError(
                f"select_all_pipeline_raise() called on non-pipeline table '{table}'. "
                f"Allowed: {sorted(self.PIPELINE_TABLES)}"
            )
        return self._select_all_raise(table, filters, columns, batch_size, order)

    def select_all_pipeline(self, table, filters=None, columns="*", batch_size=1000, order=None):
        """
        Paginated select with Secret key (bypasses RLS). For pipeline tables only.
        Required because pipeline tables have RLS policies blocking public access.
        """
        if table not in self.PIPELINE_TABLES:
            raise ValueError(
                f"select_all_pipeline() called on non-pipeline table '{table}'. "
                f"Allowed: {sorted(self.PIPELINE_TABLES)}"
            )
        all_results = []
        offset = 0
        while True:
            limit = min(batch_size, 1000)
            url = f"{self.supabase_url}/rest/v1/{table}?select={columns}"
            if filters:
                url += f"&{filters}"
            if order:
                url += f"&order={order}"
            url += f"&limit={limit}&offset={offset}"
            headers = self._get_headers(use_service_role=True)
            headers["Range"] = f"{offset}-{offset + limit - 1}"
            headers["Prefer"] = "count=exact"
            res = _request_with_retry(requests.get, url, headers=headers)
            if res.status_code not in (200, 206):
                raise DatabaseAPIError(
                    f"SelectAllPipeline failed for {table}: "
                    f"unexpected HTTP status {res.status_code}"
                )
            batch = res.json()
            if not batch:
                break
            all_results.extend(batch)
            offset += len(batch)
            if len(batch) < limit:
                break
        return all_results

    def count(self, table, filters=None):
        """
        Returns the exact count of rows matching the filters using PostgREST's Prefer: count=exact header.
        Sends a minimal query (limit=0) for optimal performance.
        """
        url = f"{self.supabase_url}/rest/v1/{table}?select=id&limit=0"
        if filters:
            url += f"&{filters}"
        headers = self._get_headers(use_service_role=False)
        headers["Prefer"] = "count=exact"
        res = _request_with_retry(requests.get, url, headers=headers)
        if res.status_code in (200, 206):
            content_range = res.headers.get("Content-Range", "")
            if content_range:
                parts = content_range.split("/")
                if len(parts) == 2:
                    try:
                        return int(parts[1])
                    except ValueError:
                        pass
        return 0

    def count_service(self, table, filters=None):
        """Return an exact count using the configured secret key."""
        url = f"{self.supabase_url}/rest/v1/{table}?select=id&limit=0"
        if filters:
            url += f"&{filters}"
        headers = self._get_headers(use_service_role=True)
        headers["Prefer"] = "count=exact"
        res = _request_with_retry(requests.get, url, headers=headers)
        if res.status_code in (200, 206):
            content_range = res.headers.get("Content-Range", "")
            if "/" in content_range:
                try:
                    return int(content_range.split("/", 1)[1])
                except ValueError:
                    pass
        return 0

    def count_service_raise(self, table, filters=None):
        """Return an exact service count or raise when it cannot be proven."""
        url = f"{self.supabase_url}/rest/v1/{table}?select=id&limit=0"
        if filters:
            url += f"&{filters}"
        headers = self._get_headers(use_service_role=True)
        headers["Prefer"] = "count=exact"
        res = _request_with_retry(requests.get, url, headers=headers)
        if res.status_code not in (200, 206):
            raise DatabaseAPIError(
                f"DB service count failed for {table}: HTTP {res.status_code}"
            )
        content_range = res.headers.get("Content-Range", "")
        parts = content_range.split("/")
        if len(parts) != 2 or not parts[1]:
            raise DatabaseAPIError(
                f"DB service count missing Content-Range for {table}"
            )
        try:
            count = int(parts[1])
        except ValueError as exc:
            raise DatabaseAPIError(
                f"DB service count invalid for {table}"
            ) from exc
        if count < 0:
            raise DatabaseAPIError(f"DB service count invalid for {table}")
        return count

    def delete(self, table, filters):
        """Delete records via Supabase REST API."""
        return self._delete_api(table, filters)

    def rpc(self, function_name, params=None):
        """
        Calls a Supabase RPC function.
        Uses service_role key (pipeline RPCs require bypass of RLS).
        Returns None on error (legacy behavior, safe for callers that check `if result:`).
        For error details, check stdout logs (DB_CLIENT_API_ERROR).
        """
        url = f"{self.supabase_url}/rest/v1/rpc/{function_name}"
        headers = self._get_headers(use_service_role=True)
        headers["Prefer"] = "return=representation"
        res = _request_with_retry(requests.post, url, headers=headers, json=params or {})
        if res.status_code in [200, 201, 204]:
            return res.json() if res.content else {"status": "success"}
        print(f"DB_CLIENT_API_ERROR (RPC {function_name}): {res.status_code} - {(res.text or '')[:200]}")
        return None

    def rpc_raise(self, function_name, params=None):
        """
        Like rpc() but raises RuntimeError with the API response text on error.
        Use this when the caller needs to detect specific errors like PGRST202.
        """
        url = f"{self.supabase_url}/rest/v1/rpc/{function_name}"
        headers = self._get_headers(use_service_role=True)
        headers["Prefer"] = "return=representation"
        res = _request_with_retry(requests.post, url, headers=headers, json=params or {})
        if res.status_code in [200, 201, 204]:
            return res.json() if res.content else {"status": "success"}
        err_msg = f"DB_CLIENT_API_ERROR (RPC {function_name}): {res.status_code} - {(res.text or '')[:200]}"
        print(err_msg)
        raise RuntimeError(err_msg)

    def rpc_once_raise(self, function_name, params=None):
        """Call one write RPC exactly once; never retry an ambiguous transaction."""
        url = f"{self.supabase_url}/rest/v1/rpc/{function_name}"
        headers = self._get_headers(use_service_role=True)
        headers["Prefer"] = "return=representation"
        try:
            res = requests.post(
                url,
                headers=headers,
                json=params or {},
                timeout=30,
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise DatabaseWriteOutcomeUnknown(
                f"DB write RPC {function_name} transport outcome is unknown; no retry was made"
            ) from exc

        if res.status_code in (200, 201):
            try:
                return res.json()
            except ValueError as exc:
                raise DatabaseWriteOutcomeUnknown(
                    f"DB write RPC {function_name} returned an unreadable result; no retry was made"
                ) from exc
        if 300 <= res.status_code < 400:
            raise DatabaseWriteOutcomeUnknown(
                f"DB write RPC {function_name} HTTP {res.status_code}; no retry was made"
            )
        if res.status_code == 204 or res.status_code >= 500 or 200 <= res.status_code < 300:
            raise DatabaseWriteOutcomeUnknown(
                f"DB write RPC {function_name} HTTP {res.status_code}; no retry was made"
            )
        raise DatabaseAPIError(
            f"DB write RPC {function_name} rejected with HTTP {res.status_code}"
        )

def get_db_client():
    return DatabaseClient()
