"""
An expired or revoked QuickBooks sign-in (HTTP 400 ``invalid_grant`` when the token is
refreshed at the start of a run) must fail the job as a user error that asks to authorize
again. Other failures (wrong app credentials, outage) must stay internal errors.
"""

import os
import sys
import unittest
from unittest import mock

import requests

SRC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src")
sys.path.insert(0, SRC_DIR)

import client as client_module  # noqa: E402
from client import QuickbooksClient, QuickBooksClientException  # noqa: E402
from component import Component  # noqa: E402
from keboola.component.exceptions import UserException  # noqa: E402


def make_client():
    return QuickbooksClient(
        company_id="COMPANY",
        access_token="ACCESS",
        refresh_token="REFRESH",
        oauth=mock.Mock(appKey="KEY", appSecret="SECRET"),
        sandbox=False,
    )


def make_response(status, body: bytes):
    response = requests.Response()
    response.status_code = status
    response._content = body
    response.url = "https://oauth.platform.intuit.com/oauth2/v1/tokens/bearer"
    return response


def run(response):
    comp = Component.__new__(Component)
    comp.refresh_token = "R"
    with mock.patch.object(client_module.requests, "post", return_value=response):
        comp.process_oauth_tokens(make_client())


@mock.patch("time.sleep", mock.Mock())
class AuthorizationRejectedTest(unittest.TestCase):
    def test_invalid_grant_is_user_error(self):
        body = b'{"error":"invalid_grant","error_description":"Token invalid"}'
        with self.assertRaises(UserException) as ctx:
            run(make_response(400, body))
        self.assertIn("Authorize", str(ctx.exception))
        self.assertIn("Token invalid", str(ctx.exception))
        self.assertIsInstance(ctx.exception.__cause__, QuickBooksClientException)

    def test_invalid_grant_without_description(self):
        with self.assertRaises(UserException) as ctx:
            run(make_response(400, b'{"error":"invalid_grant"}'))
        self.assertNotIn("(", str(ctx.exception))

    def test_invalid_client_stays_internal(self):
        with self.assertRaises(QuickBooksClientException):
            run(make_response(401, b'{"error":"invalid_client"}'))

    def test_non_json_body_stays_internal(self):
        with self.assertRaises(QuickBooksClientException):
            run(make_response(500, b"<html>Bad gateway</html>"))

    def test_non_object_json_stays_internal(self):
        with self.assertRaises(QuickBooksClientException):
            run(make_response(400, b'["invalid_grant"]'))


if __name__ == "__main__":
    unittest.main()
