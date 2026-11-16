import hashlib
import logging
import warnings

import msal
from keboola.component.base import ComponentBase
from keboola.component.exceptions import UserException

from configuration import CONNECTION_METHOD_GRAPH, CONNECTION_METHOD_IMAP, Configuration
from graph_client import GraphEmailFetcher
from imap_client import ImapEmailFetcher

# Result columns for email output
RESULT_COLUMNS = [
    "pk",
    "uid",
    "mail_box",
    "date",
    "from",
    "to",
    "subject",
    "body",
    "body_html",
    "headers",
    "number_of_attachments",
    "size",
    "attachment_names",
]

# State keys (not config parameters)
KEY_STATE_REFRESH_TOKEN = "#refresh_token"
KEY_STATE_AUTHORIZATION_ID = "authorization_id"

# Microsoft OAuth scopes
MS_IMAP_SCOPE = ["https://outlook.office.com/IMAP.AccessAsUser.All"]

REQUIRED_IMAGE_PARS = []


class Component(ComponentBase):
    def __init__(self):
        super().__init__()
        # temp suppress pytz warning
        warnings.filterwarnings(
            "ignore",
            message="The localize method is no longer necessary, as this time zone supports the fold attribute",
        )

    @property
    def use_oauth_login(self):
        return self.environment_variables.component_id == "kds-team.ex-ms-outlook-email-content"

    @property
    def connection_method(self):
        # Access the raw parameters for this property check
        return self.configuration.parameters.get("connection_method", CONNECTION_METHOD_IMAP)

    @property
    def _use_graph_api(self):
        return self.use_oauth_login and self.connection_method == CONNECTION_METHOD_GRAPH

    def run(self):
        """
        Main execution code
        """
        # Parse and validate configuration
        config = Configuration(**self.configuration.parameters)

        if self.use_oauth_login and not self.configuration.oauth_credentials:
            raise UserException("Component is not authorized. Please authorize the component in Keboola.")

        output_table = self.create_out_table_definition("emails.csv", primary_key=["pk"], incremental=True)

        if self._use_graph_api:
            fetcher = GraphEmailFetcher(self, config)
            results = fetcher.fetch(
                output_table, config.download_content, config.download_attachments, config.mark_seen
            )
            fetcher.close()
        else:
            fetcher = ImapEmailFetcher(self, config)
            results = fetcher.fetch(
                output_table, config.download_content, config.download_attachments, config.mark_seen
            )
            fetcher.close()

        self.write_manifests(results)
        logging.info("Extraction finished.")

    def get_access_token(self, scopes=None):
        """
        Acquire an OAuth access token using MSAL.

        Microsoft rotates the refresh token on every use, so the newest one is kept in the state together with
        a fingerprint of the authorization it came from. When the user re-authorizes the configuration, the
        fingerprint no longer matches and the new authorization wins over the token cached in the state.

        Args:
            scopes: List of OAuth scopes (defaults to MS_IMAP_SCOPE)

        Returns:
            Access token string
        """
        scopes = scopes or MS_IMAP_SCOPE
        authority = self.configuration.image_parameters.get("authority") or "https://login.microsoftonline.com/common"
        app = msal.ConfidentialClientApplication(
            self.configuration.oauth_credentials.appKey,
            authority=authority,
            client_credential=self.configuration.oauth_credentials.appSecret,
        )

        authorized_token = self.configuration.oauth_credentials.data.get("refresh_token")
        authorization_id = _fingerprint(authorized_token)
        state = self.get_state_file() or {}
        cached_token = state.get(KEY_STATE_REFRESH_TOKEN)
        cached_authorization_id = state.get(KEY_STATE_AUTHORIZATION_ID)

        if cached_token and cached_authorization_id == authorization_id:
            result = app.acquire_token_by_refresh_token(cached_token, scopes)
        else:
            if cached_token and cached_authorization_id:
                logging.info("The configuration was re-authorized since the last run, using the new authorization.")
            result = app.acquire_token_by_refresh_token(authorized_token, scopes) if authorized_token else {}
            if "access_token" not in result and cached_token and not cached_authorization_id:
                # State written before the fingerprint existed: the authorized token may have expired long ago.
                logging.warning("The configuration's authorization was refused, using the token saved in the state.")
                result = app.acquire_token_by_refresh_token(cached_token, scopes)

        if "access_token" not in result:
            raise UserException(
                f"Failed to login with oAuth. "
                f"Try to clear state and reauthorize the application.\n"
                f"Got error {result.get('error')}. "
                f"Error description : {result.get('error_description')}. "
                f"Correlation ID : {result.get('correlation_id')}"
            )

        self.write_state_file(
            {KEY_STATE_REFRESH_TOKEN: result["refresh_token"], KEY_STATE_AUTHORIZATION_ID: authorization_id}
        )
        return result["access_token"]


def _fingerprint(refresh_token):
    return hashlib.sha256((refresh_token or "").encode()).hexdigest()


"""
        Main entrypoint
"""
if __name__ == "__main__":
    try:
        comp = Component()
        comp.run()
    except UserException as exc:
        logging.exception(exc)
        exit(1)
    except Exception as exc:
        logging.exception(exc)
        exit(2)
