"""Tests for SmartMemory Client"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import MagicMock, patch

import pytest
from smartmemory_client import (
    SmartMemoryClient,
    SmartMemoryClientError,
    SmartMemoryPermissionError,
)


def _mock_search_response():
    """A minimal SearchResponse envelope (CORE-RECALL-LINEAGE-1) for body-assertion tests."""
    resp = MagicMock()
    resp.headers.get.return_value = None
    resp.json.return_value = {"results": [], "group_roots": {}}
    resp.raise_for_status.return_value = None
    return resp


class TestSearchConsolidationParams:
    """NEURO-1d / CORE-CONSOLIDATE-1: the SDK serializes consolidation params into the POST body.

    The consolidation_first *behavior* is proven by the core integration test; the SDK's
    responsibility is body serialization, which is what these assert."""

    @patch("httpx.Client.request")
    def test_consolidation_first_serialized(self, mock_req):
        mock_req.return_value = _mock_search_response()
        client = SmartMemoryClient("http://localhost:9001", api_key="t")
        client.search("what is known about X", consolidation_first=True)
        body = mock_req.call_args[1]["json"]
        assert body["consolidation_first"] is True

    @patch("httpx.Client.request")
    def test_include_consolidated_serialized(self, mock_req):
        mock_req.return_value = _mock_search_response()
        client = SmartMemoryClient("http://localhost:9001", api_key="t")
        client.search("X", include_consolidated=True)
        body = mock_req.call_args[1]["json"]
        assert body["include_consolidated"] is True

    @patch("httpx.Client.request")
    def test_consolidation_params_omitted_by_default(self, mock_req):
        """Default off → keys absent from the body (matches the route's default-off contract)."""
        mock_req.return_value = _mock_search_response()
        client = SmartMemoryClient("http://localhost:9001", api_key="t")
        client.search("X")
        body = mock_req.call_args[1]["json"]
        assert "consolidation_first" not in body
        assert "include_consolidated" not in body


def test_client_initialization():
    """Test client can be initialized"""
    client = SmartMemoryClient("http://localhost:9001")
    assert client.base_url == "http://localhost:9001"
    assert client.api_key is None


def test_client_initialization_with_api_key():
    """Test client can be initialized with API key"""
    client = SmartMemoryClient("http://localhost:9001", api_key="test_token")
    assert client.base_url == "http://localhost:9001"
    assert client.api_key == "test_token"
    assert client.is_authenticated


def test_client_initialization_with_jwt_token():
    """Test client can be initialized with JWT token"""
    client = SmartMemoryClient("http://localhost:9001", token="eyJtest.jwt.token")
    assert client.base_url == "http://localhost:9001"
    assert (
        client.api_key == "eyJtest.jwt.token"
    )  # api_key property returns token if set
    assert client.is_authenticated
    assert client._token == "eyJtest.jwt.token"
    assert client._api_key is None


def test_client_token_takes_precedence_over_api_key():
    """Test that token parameter takes precedence over api_key"""
    # When both are provided, token should win
    client = SmartMemoryClient(
        "http://localhost:9001", api_key="sk_api_key", token="eyJjwt.token"
    )
    assert client._token == "eyJjwt.token"
    assert client._api_key is None  # Not stored when token is provided
    assert client.api_key == "eyJjwt.token"  # Property returns token


def test_client_repr():
    """Test client string representation"""
    client = SmartMemoryClient("http://localhost:9001")
    assert "SmartMemoryClient" in repr(client)
    assert "unauthenticated" in repr(client)

    client_with_auth = SmartMemoryClient("http://localhost:9001", api_key="token")
    assert "authenticated" in repr(client_with_auth)


def test_client_context_manager():
    """Test client can be used as context manager"""
    with SmartMemoryClient("http://localhost:9001") as client:
        assert client is not None


def test_smartmemory_client_error():
    """Test SmartMemoryClientError exception"""
    with pytest.raises(SmartMemoryClientError):
        raise SmartMemoryClientError("Test error")


# Real loopback HTTP server (TEST-MCP-CLIENT-BOARD-TRIAGE-1). These three ran only against a
# live service on localhost:9001 and were skipped everywhere else; the server answers like the
# service does for a caller with no credentials: /health is public, every other route is 401.
# They check the SDK side only (typed error, no credentials sent). The service-side property, that
# the real app refuses add and search without credentials, is smart-memory-service
# tests/security/test_sdk_requires_auth_route.py (fix r1, review r1 M1).
class _NoAuthServiceHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    health_status = 200

    def _reply(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        self.server.seen.append(
            (self.command, self.path, self.headers.get("Authorization"))
        )
        if self.path == "/health":
            status, body = self.server.health_status, {"status": "ok"}
        else:
            status, body = 401, {"detail": "Not authenticated"}
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = _reply

    def log_message(self, *args):
        pass


@pytest.fixture()
def no_auth_service(monkeypatch):
    for name in (
        "SMARTMEMORY_API_KEY",
        "SMARTMEMORY_TOKEN",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
    ):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.lower(), raising=False)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _NoAuthServiceHandler)
    srv.daemon_threads = True
    srv.seen = []
    srv.health_status = 200
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield srv
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=5)


def _url(srv):
    host, port = srv.server_address
    return f"http://{host}:{port}"


@pytest.mark.integration
def test_health_check(no_auth_service):
    """A 200 from /health is healthy; a 503 raises instead of reading as healthy."""
    with SmartMemoryClient(_url(no_auth_service)) as client:
        assert client.health_check() == {"status": "healthy"}
        no_auth_service.health_status = 503
        with pytest.raises(SmartMemoryClientError, match="Health check failed"):
            client.health_check()
    assert [p for _, p, _ in no_auth_service.seen] == ["/health", "/health"]


@pytest.mark.integration
def test_add_memory_requires_auth(no_auth_service):
    """add() with no credentials reaches the service and its 401 is the typed permission error."""
    with SmartMemoryClient(_url(no_auth_service)) as client:
        with pytest.raises(SmartMemoryPermissionError) as exc:
            client.add("Test memory")
    assert exc.value.status_code == 401
    assert no_auth_service.seen and all(
        auth is None for _, _, auth in no_auth_service.seen
    )
    assert {m for m, _, _ in no_auth_service.seen} == {"POST"}


@pytest.mark.integration
def test_search_requires_auth(no_auth_service):
    """search() with no credentials reaches the service and its 401 is the typed permission error."""
    with SmartMemoryClient(_url(no_auth_service)) as client:
        with pytest.raises(SmartMemoryPermissionError) as exc:
            client.search("test")
    assert exc.value.status_code == 401
    assert no_auth_service.seen and all(
        auth is None for _, _, auth in no_auth_service.seen
    )
