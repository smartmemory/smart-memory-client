"""Authentication diagnostics expose credential kinds, never credential values."""

import logging
import socket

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
