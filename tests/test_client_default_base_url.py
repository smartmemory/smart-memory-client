"""CLIENT-PY-DEFAULT-HOSTED-URL-1: no base_url means the hosted service."""

import pytest

from smartmemory_client import SmartMemoryClient

ENV = ("SMARTMEMORY_CLIENT_HOST", "SMARTMEMORY_SERVER_HOST", "SMARTMEMORY_SERVER_PORT")


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for name in ENV:
        monkeypatch.delenv(name, raising=False)


def test_default_is_hosted_service():
    assert SmartMemoryClient().base_url == "https://api.smartmemory.ai"


def test_explicit_base_url_wins(monkeypatch, recwarn):
    monkeypatch.setenv("SMARTMEMORY_CLIENT_HOST", "other")
    assert (
        SmartMemoryClient(base_url="http://localhost:9001").base_url
        == "http://localhost:9001"
    )
    assert len(recwarn) == 0


def test_client_host_env_keeps_self_hosting(monkeypatch):
    monkeypatch.setenv("SMARTMEMORY_CLIENT_HOST", "localhost")
    assert SmartMemoryClient().base_url == "http://localhost:9001"
    monkeypatch.setenv("SMARTMEMORY_SERVER_PORT", "9001")
    assert SmartMemoryClient().base_url == "http://localhost:9001"


def test_server_host_env_and_wildcard(monkeypatch):
    monkeypatch.setenv("SMARTMEMORY_SERVER_HOST", "0.0.0.0")
    assert SmartMemoryClient().base_url == "http://localhost:9001"


def test_port_only_keeps_localhost_fallback(monkeypatch):
    monkeypatch.setenv("SMARTMEMORY_SERVER_PORT", "9555")
    assert SmartMemoryClient().base_url == "http://localhost:9555"


def test_bad_port_falls_back_to_9001(monkeypatch):
    monkeypatch.setenv("SMARTMEMORY_SERVER_PORT", "abc")
    assert SmartMemoryClient().base_url == "http://localhost:9001"
