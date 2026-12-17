"""WEB-MGMT-ACCESS-REASONS-1: ``get_workspace_people`` reads ``GET /memory/workspaces/{id}/people``.

Real ``_request``, only ``httpx.Client.request`` is mocked. Body fields are the contract's
(smart-memory-docs ``docs/features/WEB-MEMBERSHIP-UX-1/workspace-people-contract.json``).
"""

from unittest.mock import MagicMock, patch

import httpx
import pytest

from smartmemory_client.client import (
    SmartMemoryClient,
    SmartMemoryClientError,
    SmartMemoryNotFoundError,
    SmartMemoryPermissionError,
    SmartMemoryServerError,
    SmartMemoryValidationError,
)

PEOPLE_BODY = {
    "workspace_id": "ws_research",
    "names_visibility": "everyone_with_access",
    "names_setting": "default",
    "access_reason": {
        "via": "team",
        "level": "edit",
        "team_id": "team_ops",
        "team_name": "Ops",
        "others": [],
    },
    "teams": [
        {
            "team_id": "team_ops",
            "name": "Ops",
            "permission": "edit",
            "people_count": 2,
            "team_exists": True,
        }
    ],
    "people": [
        {
            "user_id": "user_1",
            "display_name": "Kim",
            "status": "active",
            "access_reason": {
                "via": "direct",
                "level": "admin",
                "team_id": None,
                "team_name": None,
                "others": [],
            },
        }
    ],
    "people_count": 3,
    "withheld_people_count": 2,
}

ERROR_ROWS = [
    (400, SmartMemoryValidationError),
    (401, SmartMemoryPermissionError),
    (403, SmartMemoryPermissionError),
    (404, SmartMemoryNotFoundError),
    (500, SmartMemoryServerError),
]


@pytest.fixture
def client() -> SmartMemoryClient:
    return SmartMemoryClient(base_url="http://localhost:9001", api_key="sk_test_people")


def _response(status: int, body=None) -> MagicMock:
    resp = MagicMock(spec=httpx.Response)
    resp.status_code = status
    resp.text = f"status {status}"
    if status < 400:
        resp.raise_for_status.return_value = None
        resp.json.return_value = body
    else:
        resp.raise_for_status.side_effect = httpx.HTTPStatusError(
            message=f"{status} Error",
            request=MagicMock(spec=httpx.Request),
            response=resp,
        )
    return resp


@patch("httpx.Client.request")
def test_get_workspace_people_returns_the_service_body(mock_request, client):
    mock_request.return_value = _response(200, PEOPLE_BODY)

    assert client.get_workspace_people("ws_research") == PEOPLE_BODY
    method, url = mock_request.call_args.args[:2]
    assert method == "GET"
    assert str(url).endswith("/memory/workspaces/ws_research/people")


@pytest.mark.parametrize(
    ("status", "exception"), ERROR_ROWS, ids=[str(s) for s, _ in ERROR_ROWS]
)
@patch("httpx.Client.request")
def test_get_workspace_people_raises_typed_errors(
    mock_request, client, status, exception
):
    mock_request.return_value = _response(status)
    with pytest.raises(exception) as exc:
        client.get_workspace_people("ws_research")
    assert exc.value.status_code == status
    assert isinstance(exc.value, SmartMemoryClientError)
