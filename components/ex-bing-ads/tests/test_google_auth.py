"""
Tests for Google sign-in: a Microsoft Advertising user whose login is a Google account.
"""

import json
import os
import tempfile
import unittest
from unittest import mock

from bingads.authorization import OAuthTokens, OAuthWithAuthorizationCode
from keboola.component.dao import OauthCredentials

from bingads_wrapper.authorization import Authorization, GoogleOAuthAuthentication
from component import BingAdsExtractor

GOOGLE_AUTH = {
    "client_id": "123-abc.apps.googleusercontent.com",
    "#client_secret": "dummy-google-secret",
    "#refresh_token": "dummy-google-refresh-token",
}


def _oauth_credentials(app_key: str) -> OauthCredentials:
    return OauthCredentials(id="main", created="", data={"refresh_token": "dummy-oauth-refresh-token"},
                            oauthVersion="2.0", appKey=app_key, appSecret="dummy-app-secret")


def _authorization(oauth_credentials=None, google_auth=None, refresh_token_from_state=None) -> Authorization:
    return Authorization(config_dict={"#developer_token": "dummy-token"}, oauth_credentials=oauth_credentials,
                         save_refresh_token_function=lambda token: None,
                         refresh_token_from_state=refresh_token_from_state,
                         account_id=1, customer_id=2, google_auth=google_auth)


@mock.patch.object(OAuthWithAuthorizationCode, "request_oauth_tokens_by_refresh_token", autospec=True)
class TestAuthorizationProvider(unittest.TestCase):

    def test_google_auth_parameters_use_google(self, refresh_mock):
        authorization = _authorization(oauth_credentials=_oauth_credentials("microsoft-app"),
                                       google_auth=GOOGLE_AUTH)

        authentication, refresh_token = refresh_mock.call_args.args
        self.assertIsInstance(authentication, GoogleOAuthAuthentication)
        self.assertEqual("dummy-google-refresh-token", refresh_token)
        self.assertEqual("123-abc.apps.googleusercontent.com", authentication.client_id)
        self.assertEqual("dummy-google-secret", authentication.client_secret)
        self.assertIs(authentication, authorization.authorization_data.authentication)

    def test_google_oauth_credentials_use_google(self, refresh_mock):
        _authorization(oauth_credentials=_oauth_credentials("123-abc.apps.googleusercontent.com"))

        authentication, refresh_token = refresh_mock.call_args.args
        self.assertIsInstance(authentication, GoogleOAuthAuthentication)
        self.assertEqual("dummy-oauth-refresh-token", refresh_token)

    def test_microsoft_oauth_credentials_keep_microsoft(self, refresh_mock):
        _authorization(oauth_credentials=_oauth_credentials("microsoft-app"), google_auth={"client_id": ""})

        authentication, refresh_token = refresh_mock.call_args.args
        self.assertNotIsInstance(authentication, GoogleOAuthAuthentication)
        self.assertEqual("dummy-oauth-refresh-token", refresh_token)

    def test_google_sign_in_keeps_the_microsoft_token_in_state(self, refresh_mock):
        authorization = _authorization(oauth_credentials=_oauth_credentials("microsoft-app"),
                                       google_auth=GOOGLE_AUTH, refresh_token_from_state="dummy-state-token")

        self.assertEqual("dummy-state-token", authorization.state_refresh_token)

    def test_google_auth_without_client_id_fails(self, refresh_mock):
        with self.assertRaisesRegex(ValueError, "client ID"):
            _authorization(oauth_credentials=_oauth_credentials("microsoft-app"),
                           google_auth={**GOOGLE_AUTH, "client_id": ""})
        refresh_mock.assert_not_called()

    def test_google_auth_without_refresh_token_fails(self, refresh_mock):
        with self.assertRaisesRegex(ValueError, "refresh token"):
            _authorization(google_auth={**GOOGLE_AUTH, "#refresh_token": ""})
        refresh_mock.assert_not_called()

    def test_no_credentials_fails(self, refresh_mock):
        with self.assertRaisesRegex(ValueError, "not authorized"):
            _authorization()


class TestGoogleHeaders(unittest.TestCase):

    def test_google_requests_name_the_identity_provider(self):
        authentication = GoogleOAuthAuthentication(client_id="id", client_secret="secret", redirect_url="")
        authentication._oauth_tokens = OAuthTokens(access_token="dummy-access-token")
        headers = {}

        authentication.enrich_headers(headers)

        self.assertEqual({"Authorization": "Bearer dummy-access-token", "IdentityProvider": "Google"}, headers)


class TestSyncActionsWithGoogleAuth(unittest.TestCase):

    def test_google_auth_counts_as_credentials(self):
        with tempfile.TemporaryDirectory() as datadir:
            os.makedirs(os.path.join(datadir, "in"), exist_ok=True)
            with open(os.path.join(datadir, "config.json"), "w") as config_file:
                json.dump({"parameters": {"google_auth": GOOGLE_AUTH}}, config_file)
            comp = BingAdsExtractor(data_path_override=datadir)

            self.assertTrue(comp._has_credentials())


if __name__ == "__main__":
    unittest.main()
