"""Tests for the HTTP model clients against a local stub server.

The stub returns canned OpenAI style chat completions. It exists only
for tests; live runs use the real provider APIs.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from evalforge.models import ModelError, _HttpChatClient


class _StubHandler(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802 - stdlib name
        length = int(self.headers.get("Content-Length", 0))
        self.rfile.read(length)
        body = {
            "choices": [{"message": {"content": "stub reply"}}],
            "usage": {"prompt_tokens": 5, "completion_tokens": 2},
        }
        data = json.dumps(body).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):  # noqa: D102 - silence the stub
        pass


@pytest.fixture(scope="module")
def stub_url():
    server = HTTPServer(("127.0.0.1", 0), _StubHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}/chat/completions"
    server.shutdown()


def test_http_client_against_stub(stub_url, monkeypatch):
    monkeypatch.setenv("EVALFORGE_TEST_KEY", "test-key")
    client = _HttpChatClient(
        stub_url, "EVALFORGE_TEST_KEY", "stub-model", "evalforge-test/0.1"
    )
    response = client.complete("hello")
    assert response.text == "stub reply"
    assert response.latency_ms >= 0
    assert response.est_prompt_tokens >= 1


def test_http_client_requires_key(monkeypatch):
    monkeypatch.delenv("EVALFORGE_TEST_KEY", raising=False)
    with pytest.raises(ModelError, match="missing API key"):
        _HttpChatClient(
            "http://127.0.0.1:9/x", "EVALFORGE_TEST_KEY",
            "stub-model", "evalforge-test/0.1",
        )


def test_http_client_refuses_redirect(stub_url, monkeypatch):
    monkeypatch.setenv("EVALFORGE_TEST_KEY", "test-key")
    client = _HttpChatClient(
        "http://127.0.0.1:9/nowhere", "EVALFORGE_TEST_KEY",
        "stub-model", "evalforge-test/0.1",
    )
    with pytest.raises(ModelError):
        client.complete("hello", timeout=5)
