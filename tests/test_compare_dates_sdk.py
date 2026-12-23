"""DECISION-COMPARE-DATES-1: `compare_decision_dates`, what changed in the rules between two dates.

RECORDED responses, not a live service: the body follows the contract (`smart-memory-docs`
`docs/features/DECISION-COMPARE-DATES-1/compare-contract.json`) and the frozen note N5. The real-service run is
`smart-memory-service` `tests/security/test_decision_compare_dates_notes.py` (`test_sdk_client_returns_the_route_answer`).
"""

from datetime import datetime, timedelta, timezone

import httpx
import pytest

from smartmemory_client import (
    SmartMemoryClient,
    SmartMemoryServerError,
    SmartMemoryValidationError,
)

N5 = {
    "from": "2026-06-01T23:59:59.999999+00:00",
    "to": "2026-08-01T23:59:59.999999+00:00",
    "site": "03",
    "changes": [
        {
            "kind": "replaced",
            "site": "03",
            "took_effect": "2026-08-01T00:00:00+00:00",
            "recorded_by": "human:alex",
            "reason": "weight-based dosing",
            "before": {
                "decision_id": "d",
                "content": "TRX-401 dose is 50 mg once daily.",
                "in_force_from": "2026-02-01T00:00:00+00:00",
            },
            "after": {
                "decision_id": "d2",
                "content": "TRX-401 dose is 75 mg once daily for participants over 60 kg; 50 mg otherwise.",
                "in_force_from": "2026-08-01T00:00:00+00:00",
            },
        }
    ],
    "counts": {
        "added": 0,
        "replaced": 1,
        "retracted": 0,
        "restored": 0,
        "ended": 0,
        "unchanged": 2,
    },
    "undated": 0,
}


def _client(status, body):
    calls = []
    client = SmartMemoryClient(base_url="https://sdk-test.invalid", api_key="synthetic")
    client._client.close()

    def answer(request):
        calls.append(request)
        return httpx.Response(status, json=body)

    client._client = httpx.Client(transport=httpx.MockTransport(answer))
    return client, calls


def test_one_call_sends_both_dates_and_the_site_only_when_set():
    client, calls = _client(200, N5)
    assert client.compare_decision_dates("2026-06-01", "2026-08-01", site="03") == N5
    assert calls[0].method == "GET" and calls[0].url.path == "/memory/decisions/compare"
    assert dict(calls[0].url.params) == {
        "from": "2026-06-01",
        "to": "2026-08-01",
        "site": "03",
    }
    client.compare_decision_dates(
        "2026-06-01", datetime(2026, 8, 1, 8, tzinfo=timezone(timedelta(hours=8)))
    )
    assert dict(calls[1].url.params) == {
        "from": "2026-06-01",
        "to": "2026-08-01T00:00:00+00:00",
    }


def test_an_id_spelled_compare_never_reaches_this_route():
    client, calls = _client(200, N5)
    with pytest.raises(ValueError):
        client.get_decision_history("compare")
    assert calls == []


@pytest.mark.parametrize("code", ["invalid_date", "reversed_dates", "invalid_site"])
def test_named_400_refusals_are_validation_errors_with_the_code(code):
    client, _ = _client(400, {"detail": {"code": code, "message": "bad"}})
    with pytest.raises(SmartMemoryValidationError) as caught:
        client.compare_decision_dates("2026-10-15", "2026-06-01")
    assert caught.value.error_code == code


def test_scan_cap_is_a_server_error():
    client, _ = _client(
        503, {"detail": {"code": "decision_scan_cap", "message": "too many"}}
    )
    with pytest.raises(SmartMemoryServerError):
        client.compare_decision_dates("2026-06-01", "2026-08-01")
