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

_EXPIRY_SKEW_SECONDS = 60
_SCOPE = "s3api"


class TokenProvider:
    """Obtains and caches an OAuth2 client-credentials Bearer token."""

    def __init__(self, base_url: str, app_id: str, client_id: str, client_secret: str):
        self._token_url = f"{base_url.rstrip('/')}/connect/token"
        self._server = _host(base_url)
        self._app_id = app_id
        self._client_id = client_id
        self._client_secret = client_secret
        self._token: str | None = None
        self._expires_at: float = 0.0
        self._fetch_count = 0

    def get_token(self) -> str:
        if self._token and time.time() < self._expires_at - _EXPIRY_SKEW_SECONDS:
            return self._token
        self._fetch()
        return self._token  # type: ignore[return-value]

    def _fetch(self) -> None:
        try:
            resp = requests.post(
                self._token_url,
                params={"AppId": self._app_id},
                data={
                    "grant_type": "client_credentials",
                    "client_id": self._client_id,
                    "client_secret": self._client_secret,
                    "scope": _SCOPE,
                },
                timeout=30,
            )
        except requests.RequestException as e:
            # The exception text holds the full URL with the AppId; neither it nor its traceback may reach the log.
            raise UserException(
                f"Cannot reach the Money S3 token endpoint on {self._server} ({type(e).__name__})."
            ) from None
        self._fetch_count += 1
        if resp.status_code != 200:
            raise UserException(
                f"Failed to obtain access token ({resp.status_code}): {self._without_app_id(resp.text)}"
            )
        body = resp.json()
        self._token = body["access_token"]
        self._expires_at = time.time() + float(body.get("expires_in", 3600))

    def _without_app_id(self, text: str) -> str:
        # Servers may echo the AppId URL-encoded, with lowercase hex digits (.NET does).
        forms = {self._app_id, quote(self._app_id, safe=""), quote_plus(self._app_id)}
        return re.sub("|".join(re.escape(f) for f in forms), "***", text, flags=re.IGNORECASE)


def _host(url: str) -> str:
    # host[:port] without scheme, path or user:password@. Plain slicing, because the URL may be malformed (that is often
    # why the request failed) and a URL parser would raise on it.
    authority = url.split("://", 1)[-1].lstrip("/")
    for sep in "/?#":
        authority = authority.split(sep, 1)[0]
    return authority.rpartition("@")[2] or "(no host in the server URL)"
