"""BUG-CLIENT-PY-ERROR-ECHOES-NOTE-TEXT-1: a printable HTTP error never carries the submitted note text."""

import json

import httpx
import pytest

from smartmemory_client import SmartMemoryClient
from smartmemory_client.client import (
    SmartMemoryClientError,
    SmartMemoryRateLimitError,
    SmartMemoryValidationError,
)

SENTINEL = "NOTE-SENTINEL-7f3a9c-private-note-text"


def _client(body, status=422, headers=None):
    def handler(request: httpx.Request) -> httpx.Response:
        content = body if isinstance(body, (bytes, str)) else json.dumps(body)
        return httpx.Response(status, content=content, headers=headers or {})

    client = SmartMemoryClient(base_url="http://localhost:9001", api_key="test-key")
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    return client


def _echo_body():
    return {
        "detail": [
            {
                "type": "string_too_short",
                "loc": ["body", "content", SENTINEL],
                "msg": f"String should have at least 3 characters: {SENTINEL}",
                "input": SENTINEL,
                "ctx": {"min_length": 3, "echo": SENTINEL},
            },
            {
                "type": "missing",
                "loc": ["body", "memory_type"],
                "msg": "Field required",
                "input": {"content": SENTINEL},
            },
        ]
    }


BODIES = {
    "echo": json.dumps(_echo_body()),
    "string_detail": json.dumps({"detail": f"bad note {SENTINEL}"}),
    "unknown_type": json.dumps(
        {"detail": [{"type": f"odd_{SENTINEL}", "msg": SENTINEL, "input": SENTINEL}]}
    ),
    "malformed_json": f'{{"detail": [{{"input": "{SENTINEL}"',
    "plain_text": f"unprocessable {SENTINEL}",
    "not_a_list": json.dumps({"detail": {"input": SENTINEL, "ctx": {"x": SENTINEL}}}),
}


def _assert_clean(exc):
    assert SENTINEL not in str(exc)
    assert SENTINEL not in repr(exc)
    assert SENTINEL not in " ".join(str(a) for a in exc.args)


def _via_request(client):
    client._request("POST", "/memory/add", json_body={"content": SENTINEL})


def _via_search(client):
    client.search("anything")


def _via_stream(client):
    list(client.ask_stream("anything"))


PATHS = {"request": _via_request, "search": _via_search, "stream": _via_stream}


@pytest.mark.parametrize("path", sorted(PATHS))
@pytest.mark.parametrize("name", sorted(BODIES))
def test_422_message_has_no_note_text(path, name):
    client = _client(BODIES[name])
    with pytest.raises(SmartMemoryValidationError) as caught:
        PATHS[path](client)
    _assert_clean(caught.value)
    assert caught.value.status_code == 422
    assert "422" in str(caught.value) or "Request failed" in str(caught.value)


@pytest.mark.parametrize("path", sorted(PATHS))
def test_422_keeps_safe_guidance(path):
    client = _client(BODIES["echo"])
    with pytest.raises(SmartMemoryValidationError) as caught:
        PATHS[path](client)
    assert "field required" in str(caught.value)
    _assert_clean(caught.value)


@pytest.mark.parametrize("path", sorted(PATHS))
def test_raw_detail_kept_for_programmatic_use(path):
    client = _client(BODIES["echo"])
    with pytest.raises(SmartMemoryValidationError) as caught:
        PATHS[path](client)
    assert SENTINEL in caught.value.detail
    assert caught.value.status_code == 422


@pytest.mark.parametrize("path", sorted(PATHS))
def test_retry_metadata_and_class_kept(path):
    client = _client(BODIES["echo"], status=429, headers={"Retry-After": "7"})
    with pytest.raises(SmartMemoryRateLimitError) as caught:
        PATHS[path](client)
    assert caught.value.status_code == 429
    if path != "search":
        assert caught.value.retry_after_s == 7.0


def test_stream_error_event_has_no_note_text():
    sse = (
        "event: error\ndata: "
        + json.dumps({"status": 422, "body": _echo_body()})
        + "\n\n"
    )
    client = _client(sse, status=200, headers={"content-type": "text/event-stream"})
    with pytest.raises(SmartMemoryClientError) as caught:
        list(client.ask_stream("anything"))
    _assert_clean(caught.value)
    assert caught.value.status_code == 422


@pytest.mark.parametrize("status", [400, 409])
@pytest.mark.parametrize("path", sorted(PATHS))
@pytest.mark.parametrize("name", ["string_detail", "plain_text", "echo"])
def test_400_409_message_has_no_note_text(path, name, status):
    client = _client(BODIES[name], status=status)
    with pytest.raises(SmartMemoryValidationError) as caught:
        PATHS[path](client)
    _assert_clean(caught.value)
    assert caught.value.status_code == status
    assert SENTINEL in caught.value.detail


@pytest.mark.parametrize("status", [400, 404, 422, 500])
def test_query_parameter_url_not_in_message(status):
    client = _client(
        json.dumps({"detail": [{"type": "less_than_equal"}]}), status=status
    )
    with pytest.raises(SmartMemoryClientError) as caught:
        client.list_memories(limit=2001, q=SENTINEL)
    _assert_clean(caught.value)
    assert caught.value.status_code == status
