import logging
import socket
import threading
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import MagicMock

import pytest
from keboola.component.exceptions import UserException

from auth import TokenManager


def _resp(status, payload=None, text=""):
    r = MagicMock()
    r.status_code = status
    r.json.return_value = payload or {}
    r.text = text
    return r


def test_fetches_and_caches_token():
    session = MagicMock()
    session.post.return_value = _resp(200, {"access_token": "tok", "expires_in": 3600})
    tm = TokenManager("http://h", "APP", "cid", "secret", session=session)
    assert tm.get_token() == "tok"
    assert tm.get_token() == "tok"
    assert session.post.call_count == 1  # cached
    _, kwargs = session.post.call_args
    assert kwargs["params"] == {"AppId": "APP"}
    assert kwargs["data"]["grant_type"] == "client_credentials"
    assert kwargs["data"]["scope"] == "s3api"


def test_missing_expires_in_defaults_and_does_not_crash():
    session = MagicMock()
    # A response with no/null expires_in must not raise and must still cache the token.
    session.post.return_value = _resp(200, {"access_token": "tok", "expires_in": None})
    tm = TokenManager("http://h", "APP", "cid", "secret", session=session)
    assert tm.get_token() == "tok"
    assert tm.get_token() == "tok"
    assert session.post.call_count == 1  # default TTL applied -> still cached


def test_auth_failure_raises_userexception():
    session = MagicMock()
    session.post.return_value = _resp(401, text="bad creds")
    tm = TokenManager("http://h", "APP", "cid", "secret", session=session)
    with pytest.raises(UserException):
        tm.get_token()


APP_ID = "4f1c-secret-app-id"


class _EchoPathHandler(BaseHTTPRequestHandler):
    """A token endpoint that rejects the request and echoes the request line, query string included."""

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        body = f"invalid_client for {self.path}".encode()
        self.send_response(401)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def echo_server():
    server = HTTPServer(("127.0.0.1", 0), _EchoPathHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def _closed_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_unreachable_endpoint_names_host_and_error_type_without_app_id():
    port = _closed_port()
    tm = TokenManager(f"http://127.0.0.1:{port}", APP_ID, "cid", "secret")
    with pytest.raises(UserException) as exc_info:
        tm.get_token()
    message = str(exc_info.value)
    assert f"127.0.0.1:{port}" in message
    assert "ConnectionError" in message
    # The job log prints the whole traceback, chained exceptions included.
    assert APP_ID not in "".join(traceback.format_exception(exc_info.value))


def test_rejected_token_request_keeps_app_id_out_of_error_and_debug_log(echo_server, caplog):
    caplog.set_level(logging.DEBUG)
    tm = TokenManager(echo_server, APP_ID, "cid", "secret")
    with pytest.raises(UserException) as exc_info:
        tm.get_token()
    assert "401" in str(exc_info.value)
    assert "invalid_client for /connect/token?AppId=***" in str(exc_info.value)
    assert APP_ID not in "".join(traceback.format_exception(exc_info.value))
    assert APP_ID not in caplog.text


@pytest.mark.parametrize(
    "echo", ["AB/CD+ef==", "AB%2FCD%2Bef%3D%3D", "AB%2fCD%2bef%3d%3d", "AB%2FCD%2Bef%3D%3D".lower()]
)
def test_rejected_token_request_masks_encoded_app_id(echo):
    session = MagicMock()
    session.post.return_value = _resp(401, text=f"invalid_client for /connect/token?AppId={echo}")
    tm = TokenManager("http://h", "AB/CD+ef==", "cid", "secret", session=session)
    with pytest.raises(UserException, match=r"AppId=\*\*\*$"):
        tm.get_token()


@pytest.mark.parametrize(
    "base_url, host",
    [
        ("http://money.example.com:280850", "money.example.com:280850"),
        ("https://money.example.com:28085O", "money.example.com:28085O"),
        ("money.example.com", "money.example.com"),
        ("//money.example.com:28085", "money.example.com:28085"),
        ("", "(no host in the server URL)"),
        ("http://[::1", "[::1"),
        ("http://user:pw@money.example.com:28085", "money.example.com:28085"),
    ],
)
def test_malformed_base_url_is_a_user_error_naming_the_host(base_url, host):
    with pytest.raises(UserException) as exc_info:
        TokenManager(base_url, APP_ID, "cid", "secret").get_token()
    assert f"on {host} (" in str(exc_info.value)
    assert APP_ID not in "".join(traceback.format_exception(exc_info.value))
