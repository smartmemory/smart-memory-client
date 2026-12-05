"""SVC-API-KEY-WORKSPACE-1: create_api_key can bind the key to a workspace; old calls send what they always sent."""

from unittest.mock import patch

import pytest

from smartmemory_client.client import SmartMemoryClient


@pytest.fixture
def client():
    return SmartMemoryClient(api_key="test-key", base_url="http://test-url")


@pytest.fixture
def mock_request(client):
    with patch.object(client, "_request") as mock:
        yield mock


def test_workspace_id_is_sent_when_given(client, mock_request):
    client.create_api_key(
        "Research ingest", ["read:memories"], 30, workspace_id="ws_research"
    )
    mock_request.assert_called_once_with(
        "POST",
        "/memory/api-keys",
        json_body={
            "name": "Research ingest",
            "scopes": ["read:memories"],
            "expires_in_days": 30,
            "workspace_id": "ws_research",
        },
    )


@pytest.mark.parametrize("workspace_id", [None, ""])
def test_no_workspace_means_no_workspace_field(client, mock_request, workspace_id):
    client.create_api_key("k", ["read:memories"], workspace_id=workspace_id)
    body = mock_request.call_args.kwargs["json_body"]
    assert body == {"name": "k", "scopes": ["read:memories"], "expires_in_days": None}


def test_old_positional_call_is_unchanged(client, mock_request):
    client.create_api_key("k", ["read:memories"], 7)
    assert mock_request.call_args.kwargs["json_body"] == {
        "name": "k",
        "scopes": ["read:memories"],
        "expires_in_days": 7,
    }


def test_list_returns_the_rows_with_workspace_id(client, mock_request):
    mock_request.return_value = [
        {"key_id": "key_1", "workspace_id": "ws_research"},
        {"key_id": "key_2", "workspace_id": None},
    ]
    rows = client.list_api_keys()
    mock_request.assert_called_once_with("GET", "/memory/api-keys")
    assert [r["workspace_id"] for r in rows] == ["ws_research", None]
