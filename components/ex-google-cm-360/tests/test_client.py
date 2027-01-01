"""Regression tests for the transient-error retry added to GoogleCM360Client.run_report.

Guards the defensive fix for the CM360 Reporting API returning HTTP 500 ("Unknown
Error") on ``reports().run()``: a transient server-side error must be retried, while the
success path and non-transient failures must behave exactly as before.
"""

import json
import unittest
from unittest import mock

import httplib2
from googleapiclient.errors import HttpError
from keboola.component.exceptions import UserException

from google_cm360.client import GoogleCM360Client


def _http_error(status: int) -> HttpError:
    resp = httplib2.Response({"status": status})
    resp.reason = "Server Error"
    return HttpError(resp, b'{"error": {"message": "Unknown Error"}}')


class TestRunReportRetry(unittest.TestCase):
    def _make_client(self) -> GoogleCM360Client:
        # Bypass __init__ (which builds a real OAuth-backed Google service) and inject a mock.
        client = GoogleCM360Client.__new__(GoogleCM360Client)
        client.service = mock.MagicMock()
        return client

    @staticmethod
    def _execute_mock(client: GoogleCM360Client):
        return client.service.reports.return_value.run.return_value.execute

    @mock.patch("google_cm360.client.time.sleep", return_value=None)
    def test_success_executes_once_and_returns_result(self, mock_sleep):
        client = self._make_client()
        execute = self._execute_mock(client)
        execute.return_value = {"id": "file-xyz"}

        result = client.run_report(report_id="r1", profile_id="p1")

        self.assertEqual(result, {"id": "file-xyz"})
        self.assertEqual(execute.call_count, 1)
        mock_sleep.assert_not_called()

    @mock.patch("google_cm360.client.time.sleep", return_value=None)
    def test_retries_transient_500_then_succeeds(self, mock_sleep):
        client = self._make_client()
        execute = self._execute_mock(client)
        execute.side_effect = [_http_error(500), _http_error(500), {"id": "file-123"}]

        result = client.run_report(report_id="r1", profile_id="p1")

        self.assertEqual(result, {"id": "file-123"})
        self.assertEqual(execute.call_count, 3)
        self.assertEqual(mock_sleep.call_count, 2)

    @mock.patch("google_cm360.client.time.sleep", return_value=None)
    def test_reraises_after_exhausting_retries(self, mock_sleep):
        client = self._make_client()
        execute = self._execute_mock(client)
        execute.side_effect = _http_error(503)

        with self.assertRaises(HttpError):
            client.run_report(report_id="r1", profile_id="p1")

        self.assertEqual(execute.call_count, 5)

    @mock.patch("google_cm360.client.time.sleep", return_value=None)
    def test_non_transient_error_is_not_retried(self, mock_sleep):
        client = self._make_client()
        execute = self._execute_mock(client)
        execute.side_effect = _http_error(404)

        with self.assertRaises(HttpError):
            client.run_report(report_id="r1", profile_id="p1")

        self.assertEqual(execute.call_count, 1)
        mock_sleep.assert_not_called()


REFUSED = "You cannot save or run a report for a date over 2 years in the past."


def _bad_request(message: str) -> HttpError:
    resp = httplib2.Response({"status": 400})
    resp.reason = "Bad Request"
    return HttpError(resp, json.dumps({"error": {"code": 400, "message": message}}).encode())


class TestRefusedReportSettings(unittest.TestCase):
    def _make_client(self) -> GoogleCM360Client:
        client = GoogleCM360Client.__new__(GoogleCM360Client)
        client.service = mock.MagicMock()
        return client

    def _calls(self, client):
        reports = client.service.reports.return_value
        return {
            "insert": (reports.insert.return_value.execute, lambda: client.create_report({}, "p1")),
            "update": (reports.update.return_value.execute, lambda: client.update_report({}, "r1", "p1")),
            "run": (reports.run.return_value.execute, lambda: client.run_report("r1", "p1")),
        }

    def test_400_refusal_is_user_error_with_google_reason(self):
        for name in ("insert", "update", "run"):
            with self.subTest(method=name):
                client = self._make_client()
                execute, call = self._calls(client)[name]
                execute.side_effect = _bad_request(REFUSED)
                with self.assertRaises(UserException) as cm:
                    call()
                self.assertIn(REFUSED, str(cm.exception))

    def test_400_malformed_request_stays_http_error(self):
        for name in ("insert", "update", "run"):
            with self.subTest(method=name):
                client = self._make_client()
                execute, call = self._calls(client)[name]
                execute.side_effect = _bad_request("Invalid JSON payload received. Unknown name 'x'")
                with self.assertRaises(HttpError):
                    call()

    def test_other_status_stays_http_error(self):
        client = self._make_client()
        execute, call = self._calls(client)["insert"]
        execute.side_effect = _http_error(404)
        with self.assertRaises(HttpError):
            call()


if __name__ == "__main__":
    unittest.main()
