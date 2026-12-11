"""Authentication diagnostics expose credential kinds, never credential values."""

import logging
import socket

import httpx
import pytest

from smartmemory_client import SmartMemoryClient


@pytest.mark.parametrize(
    "source,credential,kind",
    [
        ("api_key", "sm_live_ABCDEFGHIJ", "live key"),
        ("api_key", "sm_test_KLMNOPQRST", "test key"),
        ("api_key", "UVWXYZ0123456789", "other key"),
        ("api_key", "eyJABCDEFGHIJKLMN", "other key"),
        ("token", "ZYXWVUTSRQPONMLK", "token"),
        ("SMARTMEMORY_API_KEY", "sm_live_ABCDEFGHIJ", "live key"),
        ("SMARTMEMORY_API_KEY", "sm_test_KLMNOPQRST", "test key"),
        ("SMARTMEMORY_TOKEN", "ZYXWVUTSRQPONMLK", "token"),
    ],
)
def test_client_logs_only_credential_kind(
    source, credential, kind, caplog, monkeypatch
):
    """Reintroducing a credential slice or token length breaks this regression."""
    monkeypatch.delenv("SMARTMEMORY_API_KEY", raising=False)
    monkeypatch.delenv("SMARTMEMORY_TOKEN", raising=False)

    def refuse_network(*args, **kwargs):
        pytest.fail("Client construction must not connect to any service")

    monkeypatch.setattr(socket.socket, "connect", refuse_network)
    kwargs = {}
    if source.isupper():
        monkeypatch.setenv(source, credential)
    else:
        kwargs[source] = credential

    with caplog.at_level(logging.INFO if source.isupper() else logging.DEBUG):
        with SmartMemoryClient(base_url="http://localhost.invalid", **kwargs) as client:
            assert client.is_authenticated
            assert client.headers["Authorization"] == f"Bearer {credential}"

    messages = [record.getMessage() for record in caplog.records]
    # The original prefixed-key leak is TWO payload characters, so the required
    # 3+ character check below also needs this positive kind-only assertion.
    assert f"Using {kind}" in messages
    payload = credential.removeprefix("sm_live_").removeprefix("sm_test_")
    for record in caplog.records:
        captured = record.getMessage() + repr(record.args)
        assert credential not in captured
        for start in range(len(payload) - 2):
            assert payload[start : start + 3] not in captured
    assert [message for message in messages if message.startswith("Using ")] == [
        f"Using {kind}"
    ]


@pytest.mark.parametrize(
    "base_url,safe_url,host",
    [
        (
            "https://review-user:REVIEW_ONLY_PASSWORD@localhost.invalid:8443",
            "https://localhost.invalid:8443",
            "localhost.invalid",
        ),
        (
            "https://review-user@localhost.invalid/api?token=REVIEW_ONLY_QUERY&key=SECOND_SECRET",
            "https://localhost.invalid/api",
            "localhost.invalid",
        ),
        (
            "https://review%40user:ENCODED%3APASSWORD@[::1]:8443/api?token=REVIEW_ONLY_QUERY#FRAGMENT_SECRET",
            "https://[::1]:8443/api",
            "::1",
        ),
        (
            "https://localhost.invalid/api?token=REVIEW_ONLY_QUERY",
            "https://localhost.invalid/api",
            "localhost.invalid",
        ),
        (
            "http://localhost.invalid:8123/api",
            "http://localhost.invalid:8123/api",
            "localhost.invalid",
        ),
    ],
)
def test_client_url_logs_hide_credentials_without_changing_requests(
    base_url, safe_url, host, caplog, monkeypatch
):
    """Raw URL logging leaks secrets; sanitizing the request breaks routing."""

    def refuse_network(*args, **kwargs):
        pytest.fail("URL logging regression must not connect to any service")

    for name in ("connect", "connect_ex", "bind"):
        monkeypatch.setattr(socket.socket, name, refuse_network)
    monkeypatch.setattr(socket, "getaddrinfo", refuse_network)
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(200, json={"ok": True})

    with caplog.at_level(logging.DEBUG, logger="smartmemory_client.client"):
        with SmartMemoryClient(
            base_url=base_url, api_key="sm_test_REVIEW_ONLY_KEY"
        ) as client:
            assert client.base_url == base_url
            assert client.headers["Authorization"] == "Bearer sm_test_REVIEW_ONLY_KEY"
            client._client.close()
            client._client = httpx.Client(transport=httpx.MockTransport(respond))
            assert client._request("GET", "/health") == {"ok": True}

    assert len(requests) == 1
    assert requests[0].url.host == host
    assert requests[0].url == httpx.URL(base_url + "/health")
    captured = "\n".join(
        record.getMessage() + repr(record.args) for record in caplog.records
    )
    assert safe_url in captured
    for secret in (
        "review-user",
        "review%40user",
        "REVIEW_ONLY_PASSWORD",
        "ENCODED%3APASSWORD",
        "REVIEW_ONLY_QUERY",
        "SECOND_SECRET",
        "FRAGMENT_SECRET",
        "sm_test_REVIEW_ONLY_KEY",
    ):
        assert secret not in captured


@pytest.mark.parametrize(
    "base_url",
    [
        "https://review-user:REVIEW_ONLY_PASSWORD@[invalid",
        "review-user:REVIEW_ONLY_PASSWORD@localhost.invalid?token=REVIEW_ONLY_QUERY",
    ],
)
def test_client_invalid_url_logs_fail_closed(base_url, caplog):
    """A parse failure must never fall back to logging the raw URL."""
    with caplog.at_level(logging.INFO, logger="smartmemory_client.client"):
        with SmartMemoryClient(base_url=base_url, api_key="sm_test_REVIEW_ONLY_KEY"):
            pass
    assert "[invalid URL]" in caplog.text
    assert base_url not in caplog.text
    assert "REVIEW_ONLY_PASSWORD" not in caplog.text
    assert "REVIEW_ONLY_QUERY" not in caplog.text
