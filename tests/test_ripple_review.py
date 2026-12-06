"""DECISION-RIPPLE-ALERT-1 slice 1: ``mark_decision_ripple_reviewed`` on the wire (contract
smart-memory-docs ``docs/features/DECISION-RIPPLE-ALERT-1/ripple-review-contract.json``)."""

import json

import httpx
import pytest

from smartmemory_client import (
    SmartMemoryClient,
    SmartMemoryNotFoundError,
    SmartMemoryPermissionError,
    SmartMemoryServerError,
    SmartMemoryValidationError,
)

REPLY = {
    "decision_id": "dec_b",
    "source_id": "dec_a",
    "change": "3f2a9c1b0d4e5f60718293a4",
    "change_kind": "replaced",
    "reviewed_by": "human:priya",
    "reviewed_at": "2026-12-06T08:00:00+00:00",
    "note": "Price list stays in euros for EU customers.",
}


@pytest.fixture
def transport():
    requests = []
    client = SmartMemoryClient(
        base_url="https://ripple.invalid", api_key="fixture", workspace_id="ripple-test"
    )
    client.close()

    def setup(status, reply):
        def handle(request):
            requests.append(request)
            return httpx.Response(status, json=reply)

        client._client = httpx.Client(transport=httpx.MockTransport(handle))
        return client, requests

    yield setup
    client.close()


def test_mark_sends_one_post_with_the_note(transport):
    client, requests = transport(200, REPLY)
    assert client.mark_decision_ripple_reviewed("dec_b", REPLY["note"]) == REPLY
    (request,) = requests
    assert request.method == "POST"
    assert request.url.raw_path.decode() == "/memory/decisions/dec_b/ripple-review"
    assert json.loads(request.content) == {"note": REPLY["note"]}
    assert request.headers["X-Workspace-Id"] == "ripple-test"


@pytest.mark.parametrize(
    "status,body,error",
    [
        (404, {"detail": "Decision not found"}, SmartMemoryNotFoundError),
        (
            400,
            {
                "detail": {
                    "error_code": "invalid_request",
                    "message": "A note is required",
                }
            },
            SmartMemoryValidationError,
        ),
        (
            409,
            {
                "detail": {
                    "error_code": "nothing_to_review",
                    "message": "nothing to review",
                }
            },
            SmartMemoryValidationError,
        ),
        (
            409,
            {
                "detail": {
                    "error_code": "change_unsettled",
                    "message": "replaced more than 64 times",
                }
            },
            SmartMemoryValidationError,
        ),
        (
            403,
            {
                "detail": {
                    "error_code": "decision_write_refused",
                    "message": "person_only",
                }
            },
            SmartMemoryPermissionError,
        ),
        (
            500,
            {"detail": {"error_code": "decision_effects_failed"}},
            SmartMemoryServerError,
        ),
    ],
)
def test_mark_refusals_are_typed(transport, status, body, error):
    client, _ = transport(status, body)
    with pytest.raises(error) as caught:
        client.mark_decision_ripple_reviewed("dec_b", "still fine")
    assert caught.value.status_code == status


def test_the_id_cannot_leave_the_route(transport):
    client, requests = transport(200, REPLY)
    with pytest.raises(ValueError, match="Invalid id"):
        client.mark_decision_ripple_reviewed("../../admin", "x")
    assert requests == []
