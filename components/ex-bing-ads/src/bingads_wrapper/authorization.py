from dataclasses import dataclass, field
import logging
from typing import Callable, Literal, Optional
import webbrowser

# msads raises its own OAuthTokenRequestException from bingads.authorization;
# the class in bingads.exceptions is a different one and never matches.
from bingads.authorization import (AuthorizationData, OAuthTokenRequestException, OAuthTokens,
                                   OAuthWithAuthorizationCode, OAuthDesktopMobileAuthCodeGrant,
                                   GoogleOAuthWebAuthCodeGrant)

from keboola.component.dao import OauthCredentials

# User config params:
KEY_DEVELOPER_TOKEN = "#developer_token"
KEY_ENVIRONMENT = "environment"

# Google sign-in parameters (parameters.google_auth)
KEY_GOOGLE_CLIENT_ID = "client_id"
KEY_GOOGLE_CLIENT_SECRET = "#client_secret"
KEY_GOOGLE_REFRESH_TOKEN = "#refresh_token"

GOOGLE_CLIENT_ID_SUFFIX = ".apps.googleusercontent.com"


class GoogleOAuthAuthentication(GoogleOAuthWebAuthCodeGrant):
    """
    Google sign-in for users whose Microsoft Advertising login is a Google account.

    Microsoft Advertising accepts a Google access token only together with the IdentityProvider header
    (https://learn.microsoft.com/en-us/advertising/guides/authentication-oauth?view=bingads-13); the SDK does not
    send it.
    """

    def enrich_headers(self, headers):
        super().enrich_headers(headers)
        headers["IdentityProvider"] = "Google"


def request_user_consent(authentication: OAuthWithAuthorizationCode):
    webbrowser.open(authentication.get_authorization_endpoint(), new=1)
    response_uri = input(
        "You need to provide consent for the application to access your Microsoft Advertising accounts."
        " After you have granted consent in the web browser for the application"
        " to access your Microsoft Advertising accounts,"
        " please enter the response URI that includes the authorization 'code' parameter: \n")
    # Request access and refresh tokens using the URI that you provided manually during program execution.
    authentication.request_oauth_tokens_by_response_uri(response_uri=response_uri)


@dataclass(slots=True)
class Authorization:
    """
    Class to represent data needed to perform authorization with the API and performing it.
    """

    config_dict: dict
    oauth_credentials: Optional[OauthCredentials]
    save_refresh_token_function: Callable[[str], None]
    refresh_token_from_state: Optional[str]
    account_id: Optional[int]
    customer_id: Optional[int]
    tenant_id: Optional[str] = field(default="common")
    google_auth: Optional[dict] = field(default=None)

    authorization_data: AuthorizationData = field(init=False)
    developer_token: str = field(init=False)
    client_id: str = field(init=False)
    client_secret: Optional[str] = field(init=False)
    environment: Literal["sandbox", "production"] = field(init=False)
    refresh_token: str = field(init=False)
    uses_google: bool = field(init=False)
    state_refresh_token: Optional[str] = field(init=False)

    def __post_init__(self):
        self.environment: str = self.config_dict.get(KEY_ENVIRONMENT, "production")
        self.developer_token: str = self.config_dict.get(KEY_DEVELOPER_TOKEN)
        if not self.developer_token:
            raise ValueError("Developer token is not available.")

        if self.google_auth and any(self.google_auth.get(key) for key in
                                    (KEY_GOOGLE_CLIENT_ID, KEY_GOOGLE_CLIENT_SECRET, KEY_GOOGLE_REFRESH_TOKEN)):
            self._authorize_with_google_auth_parameters()
        elif self.oauth_credentials:
            self.client_id = self.oauth_credentials.appKey
            self.client_secret = self.oauth_credentials.appSecret
            self.refresh_token = self.oauth_credentials.data.get("refresh_token")
            self.uses_google = self.client_id.endswith(GOOGLE_CLIENT_ID_SUFFIX)
        else:
            raise ValueError("The configuration is not authorized. Authorize the account first.")

        if self.uses_google:
            self._authorize_google()
        else:
            self._authorize_microsoft()

    def _authorize_with_google_auth_parameters(self) -> None:
        self.uses_google = True
        self.client_id = self.google_auth.get(KEY_GOOGLE_CLIENT_ID)
        self.client_secret = self.google_auth.get(KEY_GOOGLE_CLIENT_SECRET)
        self.refresh_token = self.google_auth.get(KEY_GOOGLE_REFRESH_TOKEN)
        if not self.client_id:
            raise ValueError("Google sign-in: the client ID is missing.")
        if not self.client_secret:
            raise ValueError("Google sign-in: the client secret is missing.")
        if not self.refresh_token:
            raise ValueError("Google sign-in: the refresh token is missing.")

    def _authorize_google(self) -> None:
        # Google does not rotate refresh tokens, so the configured token stays valid. The state keeps the Microsoft
        # refresh token, so that the configuration still works with Microsoft once the Google sign-in is removed.
        logging.info("Authorizing with a Google account")
        self.state_refresh_token = self.refresh_token_from_state
        authentication = GoogleOAuthAuthentication(client_id=self.client_id, client_secret=self.client_secret,
                                                   redirect_url="", env=self.environment)
        authentication.request_oauth_tokens_by_refresh_token(self.refresh_token)
        logging.info("Refresh token authentication successful")
        self._set_authorization_data(authentication)

    def _authorize_microsoft(self) -> None:
        self.refresh_token = self.refresh_token or self.refresh_token_from_state
        self.state_refresh_token = self.refresh_token

        if self.tenant_id != "common":
            logging.info(f"The component will attempt to use custom tenant_id for authority_url: {self.tenant_id}")

        if self.refresh_token:
            authentication = OAuthWithAuthorizationCode(client_id=self.client_id,
                                                        client_secret=self.client_secret,
                                                        env=self.environment,
                                                        redirection_uri="",
                                                        token_refreshed_callback=self.save_refresh_token,
                                                        tenant=self.tenant_id)
        else:
            authentication = OAuthDesktopMobileAuthCodeGrant(client_id=self.client_id, env=self.environment,
                                                             tenant=self.tenant_id)
            authentication.token_refreshed_callback = self.save_refresh_token
            request_user_consent(authentication)
            logging.info("User consent acquired successfully")

        try:
            authentication.request_oauth_tokens_by_refresh_token(self.refresh_token)
        except OAuthTokenRequestException:
            self.refresh_token = self.refresh_token_from_state
            authentication.request_oauth_tokens_by_refresh_token(self.refresh_token)
        logging.info("Refresh token authentication successful")
        self._set_authorization_data(authentication)

    def _set_authorization_data(self, authentication: OAuthWithAuthorizationCode) -> None:
        self.authorization_data = AuthorizationData(
            account_id=self.account_id,
            customer_id=self.customer_id,
            developer_token=self.developer_token,
            authentication=authentication,
        )

    def save_refresh_token(self, oauth_tokens: OAuthTokens) -> None:
        """
        Save the refresh token in the state file.
        """
        self.refresh_token = oauth_tokens.refresh_token
        self.state_refresh_token = self.refresh_token
        self.save_refresh_token_function(self.refresh_token)
        logging.info("Refresh token saved successfully")
