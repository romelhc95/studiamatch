from __future__ import annotations

import io
import json
import unittest
from urllib.error import HTTPError

import scripts.security.fetch_h2_v1_job_log_markers as log_fetcher
from scripts.security.fetch_h2_v1_job_log_markers import API_ORIGIN, fetch_h2_v1_job_log_markers


class _Response:
    def __init__(self, status: int, headers: dict[str, str], body: bytes):
        self.status = status
        self.headers = headers
        self._body = io.BytesIO(body)
        self.closed = False

    def getcode(self):
        return self.status

    def getheader(self, name: str):
        return self.headers.get(name)

    def read(self, size: int = -1):
        return self._body.read(size)

    def close(self):
        self.closed = True


class _Opener:
    def __init__(self, responses: list[_Response]):
        self.responses = iter(responses)
        self.requests = []

    def open(self, request, timeout: int):
        self.requests.append((request, timeout))
        response = next(self.responses)
        if response.status >= 300:
            raise HTTPError(request.full_url, response.status, "redirect", response.headers, None)
        return response


class H2V1JobLogFetcherTests(unittest.TestCase):
    def test_redirect_auth_is_not_forwarded_and_only_fixed_markers_are_returned(self):
        secret = b"SECRET-ONLY-IN-JOB-LOG"
        apply = (
            b"Confirm verify no-op\n"
            b"operation=verify with no pending migrations; apply job is a no-op and succeeds.\n"
            + secret
        )
        verify = b"Target schema check PASSED\n" + secret
        opener = _Opener([
            _Response(302, {"Location": "https://signed.example.test/report?signature=do-not-log"}, b""),
            _Response(200, {}, "No hay migrations pendientes. Todo al día.\n".encode()),
            _Response(302, {"Location": "https://signed.example.test/apply?signature=do-not-log"}, b""),
            _Response(200, {"Content-Length": str(len(apply))}, apply),
            _Response(302, {"Location": "https://signed.example.test/verify?signature=do-not-log"}, b""),
            _Response(200, {"Content-Length": str(len(verify))}, verify),
        ])

        markers = fetch_h2_v1_job_log_markers(
            "romelhc95/studiamatch", 111, 123, 456, "github-app-token-never-returned", opener=opener
        )
        self.assertEqual(API_ORIGIN, "https://api.github.com")

        self.assertEqual(markers, {
            "Report pending migrations": "No hay migrations pendientes. Todo al día.",
            "Apply pending migrations": "operation=verify with no pending migrations; apply job is a no-op and succeeds.",
            "Verify target schema": "Target schema check PASSED",
        })
        self.assertNotIn("SECRET", json.dumps(markers))
        self.assertEqual(len(opener.requests), 6)
        for request, timeout in opener.requests:
            self.assertEqual(timeout, 30)
        for request, job_id in zip(
            (opener.requests[0][0], opener.requests[2][0], opener.requests[4][0]),
            (111, 123, 456),
        ):
            self.assertEqual(
                request.full_url,
                f"https://api.github.com/repos/romelhc95/studiamatch/actions/jobs/{job_id}/logs",
            )
            self.assertTrue(request.full_url.startswith("https://api.github.com/repos/"))
            self.assertEqual(request.get_header("Authorization"), "Bearer github-app-token-never-returned")
        for request, _timeout in (opener.requests[1], opener.requests[3], opener.requests[5]):
            self.assertTrue(request.full_url.startswith("https://signed.example.test/"))
            self.assertIsNone(request.get_header("Authorization"))

    def test_non_https_redirect_is_rejected_without_second_request(self):
        opener = _Opener([
            _Response(302, {"Location": "http://signed.example.test/log"}, b""),
        ])
        with self.assertRaisesRegex(ValueError, "HTTPS download URL"):
            fetch_h2_v1_job_log_markers("romelhc95/studiamatch", 111, 123, 456, "token", opener=opener)
        self.assertEqual(len(opener.requests), 1)

    def test_oversized_log_is_rejected_before_the_body_is_read(self):
        opener = _Opener([
            _Response(302, {"Location": "https://signed.example.test/log"}, b""),
            _Response(200, {"Content-Length": str(8 * 1024 * 1024 + 1)}, b""),
        ])
        with self.assertRaisesRegex(ValueError, "exceeds the size limit"):
            fetch_h2_v1_job_log_markers("romelhc95/studiamatch", 111, 123, 456, "token", opener=opener)
        self.assertEqual(len(opener.requests), 2)

    def test_redirect_requires_exact_github_job_logs_api_origin_and_positive_ids(self):
        opener = _Opener([])
        with self.assertRaisesRegex(ValueError, "repository identity"):
            fetch_h2_v1_job_log_markers("romelhc95/studiamatch/extra", 111, 123, 456, "token", opener=opener)
        with self.assertRaisesRegex(ValueError, "job ids"):
            fetch_h2_v1_job_log_markers("romelhc95/studiamatch", 0, 123, 456, "token", opener=opener)
        with self.assertRaisesRegex(ValueError, "must be distinct"):
            fetch_h2_v1_job_log_markers("romelhc95/studiamatch", 123, 123, 456, "token", opener=opener)
        with self.assertRaisesRegex(ValueError, "token is unavailable"):
            fetch_h2_v1_job_log_markers("romelhc95/studiamatch", 111, 123, 456, "", opener=opener)
        self.assertEqual(opener.requests, [])

    def test_wrong_api_origin_is_rejected_before_sending_bearer(self):
        opener = _Opener([])
        original = log_fetcher.API_ORIGIN
        try:
            log_fetcher.API_ORIGIN = "https://egress.invalid"
            with self.assertRaisesRegex(ValueError, "origin is not approved"):
                fetch_h2_v1_job_log_markers("romelhc95/studiamatch", 111, 123, 456, "token", opener=opener)
        finally:
            log_fetcher.API_ORIGIN = original
        self.assertEqual(opener.requests, [])

    def test_report_log_with_pending_or_offline_fallback_is_rejected_before_other_job_logs(self):
        for body in (
            b"Migrations pendientes: 1\ncurso PENDIENTE (dry-run, no se ejecuta)\n",
            "Dry-run offline: no se pudo consultar ledger remoto\nNo hay migrations pendientes. Todo al día.\n".encode(),
        ):
            with self.subTest(body=body):
                opener = _Opener([
                    _Response(302, {"Location": "https://signed.example.test/report?sig=x"}, b""),
                    _Response(200, {}, body),
                ])
                with self.assertRaisesRegex(ValueError, "Report pending migrations"):
                    fetch_h2_v1_job_log_markers("romelhc95/studiamatch", 111, 123, 456, "token", opener=opener)
                self.assertEqual(len(opener.requests), 2)


if __name__ == "__main__":
    unittest.main()
