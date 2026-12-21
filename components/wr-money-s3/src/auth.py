import logging
import re
import time
from urllib.parse import quote, quote_plus

import requests
from keboola.component.exceptions import UserException

# The token URL carries the AppId in its query string. In debug mode urllib3 logs every request line with that URL,
# so its DEBUG records are dropped. A filter, not a level: a level on this logger would bypass the root level that
# mutes logging in sync actions.
logging.getLogger("urllib3.connectionpool").addFilter(lambda record: record.levelno > logging.DEBUG)

# Money S3's OAuth2 client-credentials flow only issues tokens for this fixed scope; it is not a
# user-tunable setting, so it lives here as a constant rather than in the configuration.
OAUTH_SCOPE = "s3api"


class TokenManager:
    def __init__(self, base_url, app_id, client_id, client_secret, session=None):
        self.base_url = base_url.rstrip("/")
        self.app_id = app_id
        self.client_id = client_id
        self.client_secret = client_secret
        self.session = session or requests.Session()
        self._token = None
        self._expires_at = 0.0

    def get_token(self) -> str:
        if self._token and time.time() < self._expires_at - 30:
            return self._token
        url = f"{self.base_url}/connect/token"
        try:
            resp = self.session.post(
                url,
                params={"AppId": self.app_id},
                data={
                    "grant_type": "client_credentials",
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "scope": OAUTH_SCOPE,
                },
                timeout=30,
            )
        except requests.RequestException as e:
            # The exception text holds the full URL with the AppId; neither it nor its traceback may reach the log.
            raise UserException(
                f"Cannot reach the Money S3 token endpoint on {_host(self.base_url)} ({type(e).__name__})."
            ) from None
        if resp.status_code != 200:
            raise UserException(
                f"Money S3 authentication failed ({resp.status_code}): {self._without_app_id(resp.text)[:300]}"
            )
        body = resp.json()
        self._token = body["access_token"]
        self._expires_at = time.time() + int(body.get("expires_in") or 3600)
        return self._token

    def _without_app_id(self, text: str) -> str:
        # Servers may echo the AppId URL-encoded, with lowercase hex digits (.NET does).
        forms = {self.app_id, quote(self.app_id, safe=""), quote_plus(self.app_id)}
        return re.sub("|".join(re.escape(f) for f in forms), "***", text, flags=re.IGNORECASE)


def _host(url: str) -> str:
    # host[:port] without scheme, path or user:password@. Plain slicing, because the URL may be malformed (that is often
    # why the request failed) and a URL parser would raise on it.
    authority = url.split("://", 1)[-1].lstrip("/")
    for sep in "/?#":
        authority = authority.split(sep, 1)[0]
    return authority.rpartition("@")[2] or "(no host in the server URL)"
