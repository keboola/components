"""A real HTTP server on localhost that plays the Ministry of Justice and ARES with synthetic answers."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import cast

import pytest

PORT = 8104


class Fake:
    """Routes: `(method, path) -> (status, body bytes, extra headers)`. Unknown paths answer 404."""

    def __init__(self):
        self.routes: dict[tuple[str, str], tuple[int, bytes, dict[str, str]]] = {}
        self.calls: list[tuple[str, str]] = []

    def json(self, method: str, path: str, payload, status: int = 200):
        self.routes[(method, path)] = (status, json.dumps(payload).encode(), {"Content-Type": "application/json"})

    def file(self, path: str, body: bytes, status: int = 200, content_length: int | None = None):
        self.routes[("GET", path)] = (status, body, {"Content-Length": str(content_length or len(body))})

    def reset(self):
        self.routes.clear()
        self.calls.clear()


class FakeServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(self, address):
        super().__init__(address, Handler)
        self.fake = Fake()


class Handler(BaseHTTPRequestHandler):
    def _serve(self, method: str):
        fake = cast(FakeServer, self.server).fake
        fake.calls.append((method, self.path))
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        status, body, headers = fake.routes.get((method, self.path), (404, b"{}", {}))
        self.send_response(status)
        headers = {"Content-Length": str(len(body)), **headers}
        for k, v in headers.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)
        self.wfile.flush()
        self.close_connection = True

    def do_GET(self):
        self._serve("GET")

    def do_POST(self):
        self._serve("POST")

    def log_message(self, format, *args):
        pass


@pytest.fixture(scope="session")
def _server():
    server = FakeServer(("127.0.0.1", PORT))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.shutdown()


@pytest.fixture
def fake(_server) -> Fake:
    _server.fake.reset()
    return _server.fake


@pytest.fixture
def base_url() -> str:
    return f"http://127.0.0.1:{PORT}"
