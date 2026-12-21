import logging
import socket
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from keboola.component.exceptions import UserException

from auth import TokenProvider


class _Resp:
    def __init__(self, status, payload):
        self.status_code = status
        self._payload = payload
        self.text = str(payload)

    def json(self):
        return self._payload


def test_fetches_and_caches_token(mocker):
    post = mocker.patch(
        "auth.requests.post",
        return_value=_Resp(200, {"access_token": "TOK", "expires_in": 3600}),
    )
    tp = TokenProvider("http://h:28085", "APPID", "cid", "sec")
    assert tp.get_token() == "TOK"
    assert tp.get_token() == "TOK"  # cached
    post.assert_called_once()
    _, kwargs = post.call_args
    assert kwargs["params"] == {"AppId": "APPID"}
    assert kwargs["data"]["grant_type"] == "client_credentials"
    assert kwargs["data"]["client_secret"] == "sec"
    assert kwargs["data"]["scope"] == "s3api"  # constant


def test_refetches_when_expired(mocker):
    mocker.patch("auth.requests.post", return_value=_Resp(200, {"access_token": "T2", "expires_in": 1}))
    tp = TokenProvider("http://h", "A", "c", "s")
    tp.get_token()
    tp._expires_at = time.time() - 1  # force expiry
    assert tp.get_token() == "T2"
    assert tp._fetch_count == 2


def test_error_raises_userexception(mocker):
    mocker.patch("auth.requests.post", return_value=_Resp(400, {"error": "invalid_client"}))
    with pytest.raises(UserException, match="token"):
        TokenProvider("http://h", "A", "c", "s").get_token()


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
    with pytest.raises(UserException) as exc_info:
        TokenProvider(f"http://127.0.0.1:{port}", APP_ID, "cid", "sec").get_token()
    message = str(exc_info.value)
    assert f"127.0.0.1:{port}" in message
    assert "ConnectionError" in message
    # The job log prints the whole traceback, chained exceptions included.
    assert APP_ID not in "".join(traceback.format_exception(exc_info.value))


def test_rejected_token_request_keeps_app_id_out_of_error_and_debug_log(echo_server, caplog):
    caplog.set_level(logging.DEBUG)
    with pytest.raises(UserException) as exc_info:
        TokenProvider(echo_server, APP_ID, "cid", "sec").get_token()
    assert "401" in str(exc_info.value)
    assert "invalid_client for /connect/token?AppId=***" in str(exc_info.value)
    assert APP_ID not in "".join(traceback.format_exception(exc_info.value))
    assert APP_ID not in caplog.text


@pytest.mark.parametrize(
    "echo", ["AB/CD+ef==", "AB%2FCD%2Bef%3D%3D", "AB%2fCD%2bef%3d%3d", "AB%2FCD%2Bef%3D%3D".lower()]
)
def test_rejected_token_request_masks_encoded_app_id(mocker, echo):
    mocker.patch("auth.requests.post", return_value=_Resp(401, f"invalid_client for /connect/token?AppId={echo}"))
    with pytest.raises(UserException, match=r"AppId=\*\*\*$"):
        TokenProvider("http://h", "AB/CD+ef==", "c", "s").get_token()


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
        TokenProvider(base_url, APP_ID, "c", "s").get_token()
    assert f"on {host} (" in str(exc_info.value)
    assert APP_ID not in "".join(traceback.format_exception(exc_info.value))
