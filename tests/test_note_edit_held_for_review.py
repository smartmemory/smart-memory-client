"""WS-NOTE-EDIT-REVIEW-SDK-1: a held note edit (202) comes back as a dict with ``status``; the 503 is typed."""

import json

import pytest

from smartmemory_client import (
    ReviewSettingUnavailableError,
    SmartMemoryClient,
    SmartMemoryServerError,
    is_held_for_review,
)
from smartmemory_client.client import _exception_for_status

HELD = {
    "status": "held_for_review",
    "review_id": "rev-1",
    "item_id": "note-1",
    "user_id": "u1",
}
BODY = json.dumps(
    {
        "error_code": "review_setting_unavailable",
        "setting": "review.note_edits",
        "message": "could not be read",
    }
)


def _client():
    return SmartMemoryClient(base_url="http://test", api_key="k", workspace_id="w")


def test_update_returns_the_held_answer_as_a_dict(monkeypatch):
    client = _client()
    monkeypatch.setattr(client, "_request", lambda method, path, **kw: dict(HELD))
    result = client.update("note-1", content="opens at 9")
    assert result == HELD
    assert is_held_for_review(result)


def test_an_applied_edit_is_not_held(monkeypatch):
    client = _client()
    monkeypatch.setattr(
        client,
        "_request",
        lambda method, path, **kw: {"item_id": "note-1", "status": "updated"},
    )
    result = client.update("note-1", content="opens at 8")
    assert result is None  # unchanged: no receipt, nothing held
    assert not is_held_for_review({"item_id": "note-1"})
    assert not is_held_for_review(None)


def test_503_maps_to_the_typed_error_a_server_error():
    assert _exception_for_status(503, BODY) is ReviewSettingUnavailableError
    assert issubclass(ReviewSettingUnavailableError, SmartMemoryServerError)
    # another 503 stays a plain server error
    assert (
        _exception_for_status(503, json.dumps({"error_code": "other"}))
        is SmartMemoryServerError
    )
    assert _exception_for_status(503, "not json") is SmartMemoryServerError


def test_update_raises_it_with_error_code_and_setting(monkeypatch):
    client = _client()

    def refused(method, path, **kwargs):
        raise _exception_for_status(503, BODY)("refused", status_code=503, detail=BODY)

    monkeypatch.setattr(client, "_request", refused)
    with pytest.raises(ReviewSettingUnavailableError) as caught:
        client.update("note-1", content="x")
    assert caught.value.error_code == "review_setting_unavailable"
    assert caught.value.setting == "review.note_edits"
    assert caught.value.status_code == 503
