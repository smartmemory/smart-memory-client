"""SITE-RULES-ON-DATE-1: `get_site_rules`, every rule in force at one site on one date in one call.

RECORDED responses, not a live service: the body follows the contract (`smart-memory-docs`
`docs/features/SITE-RULES-ON-DATE-1/site-rules-contract.json`) and the frozen note S2 (site 07 on 2026-09-30).
The real-service run is `smart-memory-service` `tests/security/test_site_rules_on_date_notes.py`
(`test_sdk_client_returns_the_route_rows`), which drives this method against the real app.
"""

from datetime import datetime, timedelta, timezone

import httpx
import pytest

from smartmemory_client import (
    SmartMemoryClient,
    SmartMemoryServerError,
    SmartMemoryValidationError,
)

S2 = {
    "scope": {"site": "07"},
    "at": "2026-09-30T00:00:00+00:00",
    "as_of": None,
    "count": 2,
    "in_force": [
        {
            "decision_id": "r1",
            "content": "Screening visits need two staff present.",
            "decision_type": "policy",
            "domain": None,
            "from": "2026-06-01T00:00:00+00:00",
            "recorded_at": "2026-05-01T09:00:00+00:00",
            "recorded_by": "human:alice",
            "decided_by": None,
            "replaced": None,
            "next": None,
        },
        {
            "decision_id": "r2",
            "content": "Each site may enroll at most 15 participants.",
            "decision_type": "policy",
            "domain": None,
            "from": "2026-09-01T00:00:00+00:00",
            "recorded_at": "2026-05-02T09:00:00+00:00",
            "recorded_by": "human:alice",
            "decided_by": None,
            "replaced": None,
            "next": {
                "decision_id": "r2b",
                "visible": True,
                "content": "Each site may enroll at most 20 participants.",
                "from": "2026-10-01T00:00:00+00:00",
            },
        },
    ],
    "starts_later": [],
    "undated": [],
    "unplaced": [],
}


def _client(responder):
    calls = []
    client = SmartMemoryClient(base_url="https://sdk-test.invalid", api_key="synthetic")
    client._client.close()

    def answer(request):
        calls.append(request)
        return responder(request)

    client._client = httpx.Client(transport=httpx.MockTransport(answer))
    return client, calls


def test_one_call_sends_the_site_as_one_json_scope_and_only_set_dates():
    client, calls = _client(lambda request: httpx.Response(200, json=S2))
    answer = client.get_site_rules({"site": "07"}, at="2026-09-30")
    assert len(calls) == 1
    assert (
        calls[0].method == "GET" and calls[0].url.path == "/memory/decisions/site-rules"
    )
    assert dict(calls[0].url.params) == {"scope": '{"site":"07"}', "at": "2026-09-30"}
    assert answer == S2
    assert [r["decision_id"] for r in answer["in_force"]] == ["r1", "r2"]
    assert answer["in_force"][1]["next"]["from"] == "2026-10-01T00:00:00+00:00"


def test_as_of_and_datetimes_are_sent_in_utc_and_unset_is_omitted():
    client, calls = _client(lambda request: httpx.Response(200, json=S2))
    client.get_site_rules({"site": "07"})
    assert dict(calls[0].url.params) == {"scope": '{"site":"07"}'}
    client.get_site_rules(
        {"site": "07"},
        at=datetime(2026, 8, 15, 8, tzinfo=timezone(timedelta(hours=8))),
        as_of="2026-07-01T00:00:00Z",
    )
    assert dict(calls[1].url.params) == {
        "scope": '{"site":"07"}',
        "at": "2026-08-15T00:00:00+00:00",
        "as_of": "2026-07-01T00:00:00Z",
    }


def test_an_id_spelled_site_rules_never_reaches_this_route():
    client, calls = _client(lambda request: httpx.Response(200, json=S2))
    with pytest.raises(ValueError):
        client.get_decision_history("site-rules")
    assert calls == []


@pytest.mark.parametrize("code", ["invalid_scope", "invalid_at_or_scope"])
def test_named_400_refusals_are_validation_errors_with_the_code(code):
    body = {"detail": {"code": code, "message": "bad"}}
    client, _ = _client(lambda request: httpx.Response(400, json=body))
    with pytest.raises(SmartMemoryValidationError) as caught:
        client.get_site_rules({"site": "07"}, at="soon")
    assert caught.value.error_code == code


def test_scan_cap_is_a_server_error():
    body = {"detail": {"code": "decision_scan_cap", "message": "too many"}}
    client, _ = _client(lambda request: httpx.Response(503, json=body))
    with pytest.raises(SmartMemoryServerError):
        client.get_site_rules({"site": "07"})
