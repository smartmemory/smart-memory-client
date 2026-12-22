"""DECISION-APPROVAL-RULES-1 slice 1: the approval-rules SDK methods (one per route, plus the settings helper)."""

from unittest.mock import MagicMock, patch

import httpx
import pytest

from smartmemory_client import SmartMemoryNotFoundError, SmartMemoryPermissionError
from smartmemory_client.client import SmartMemoryClient

BASE = "http://localhost:9001"


@pytest.fixture
def client():
    return SmartMemoryClient(base_url=BASE, api_key="test-token", workspace_id="ws1")


def _ok(json_data):
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = json_data
    resp.raise_for_status.return_value = None
    return resp


def _error(status_code, text="error"):
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = text
    resp.raise_for_status.side_effect = httpx.HTTPStatusError(
        str(status_code), request=MagicMock(), response=resp
    )
    return resp


def _sent(mock_req):
    args, kwargs = mock_req.call_args
    return args[0], args[1], kwargs


@patch("httpx.Client.request")
def test_get_approval_rules(mock_req, client):
    mock_req.return_value = _ok({"rules_on": False, "hold_types": "all"})
    assert client.get_approval_rules()["hold_types"] == "all"
    method, url, _ = _sent(mock_req)
    assert method == "GET" and url.endswith("/memory/approval-rules")


@patch("httpx.Client.request")
def test_list_waiting_changes_pages(mock_req, client):
    mock_req.return_value = _ok({"items": [], "total": 0, "limit": 10, "offset": 20})
    client.list_waiting_changes(limit=10, offset=20)
    method, url, kwargs = _sent(mock_req)
    assert method == "GET" and url.endswith("/memory/approval-rules/pending")
    assert kwargs["params"] == {"limit": 10, "offset": 20}


@pytest.mark.parametrize("verb", ["approve", "reject"])
@patch("httpx.Client.request")
def test_settle_waiting_posts_the_reason_and_quotes_the_id(mock_req, client, verb):
    mock_req.return_value = _ok({"id": "r/1", "status": "resolved"})
    getattr(client, f"{verb}_waiting_change")("r/1", "checked")
    method, url, kwargs = _sent(mock_req)
    assert method == "POST" and url.endswith(
        f"/memory/approval-rules/pending/r%2F1/{verb}"
    )
    assert kwargs["json"] == {"reason": "checked"}


@patch("httpx.Client.request")
def test_a_refused_approval_raises_with_the_service_sentence(mock_req, client):
    body = '{"detail": {"code": "approval_proposer_cannot_approve", "message": "The person who proposed this change cannot approve it"}}'
    mock_req.return_value = _error(403, body)
    with pytest.raises(SmartMemoryPermissionError) as exc:
        client.approve_waiting_change("r1", "self")
    assert "cannot approve it" in str(exc.value)


@patch("httpx.Client.request")
def test_an_unknown_id_is_not_found(mock_req, client):
    mock_req.return_value = _error(
        404,
        '{"detail": {"code": "approval_not_found", "message": "No waiting change"}}',
    )
    with pytest.raises(SmartMemoryNotFoundError):
        client.reject_waiting_change("nope", "x")


def test_set_approval_rules_sends_only_given_keys(client):
    client.update_workspace_settings = MagicMock(return_value={"version": 4})
    client.set_approval_rules(hold_types=["policy"], approver_role=None)
    client.update_workspace_settings.assert_called_once_with(
        {"review": {"hold_types": ["policy"], "approver_role": None}},
        workspace_id="ws1",
        if_match=None,
    )
    with pytest.raises(ValueError):
        client.set_approval_rules()
