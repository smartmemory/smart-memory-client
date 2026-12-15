"""BUG-DEC-SUPERSEDE-API-1: supersede_decision sends tags/domain and returns the replacement's shape;
get_decision_depends_on reads a decision's links."""

from unittest.mock import MagicMock, patch

import pytest

from smartmemory_client.client import SmartMemoryClient


@pytest.fixture
def client():
    return SmartMemoryClient(base_url="http://localhost:9001", api_key="test-token")


def _response(json_data):
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = json_data
    resp.raise_for_status.return_value = None
    return resp


@patch("httpx.Client.request")
def test_supersede_sends_tags_and_domain_and_returns_the_shape(mock_req, client):
    shape = {
        "old_decision_id": "dec_1",
        "new_decision_id": "dec_2",
        "decision_id": "dec_2",
        "status": "superseded",
        "content": "Use Postgres",
        "domain": "infra",
        "tags": ["db"],
        "new_decision": {"decision_id": "dec_2", "status": "active", "tags": ["db"]},
    }
    mock_req.return_value = _response(shape)

    result = client.supersede_decision(
        "dec_1", "Use Postgres", "scale", domain="infra", tags=["db"]
    )

    sent = mock_req.call_args[1]["json"]
    assert sent["domain"] == "infra" and sent["tags"] == ["db"]
    assert result["decision_id"] == result["new_decision_id"] == "dec_2"
    assert result["new_decision"]["status"] == "active" and result["tags"] == ["db"]


@patch("httpx.Client.request")
def test_supersede_omits_tags_and_domain_when_unset(mock_req, client):
    mock_req.return_value = _response({"status": "superseded"})

    client.supersede_decision("dec_1", "c", "r")

    sent = mock_req.call_args[1]["json"]
    assert "tags" not in sent and "domain" not in sent


@patch("httpx.Client.request")
def test_get_decision_depends_on_reads_both_directions(mock_req, client):
    links = {
        "decision_id": "dec_1",
        "depends_on": ["dec_0"],
        "depended_on_by": ["dec_2"],
        "depends_on_links": [{"id": "dec_0", "suggested": False}],
        "depended_on_by_links": [{"id": "dec_2", "suggested": True}],
    }
    mock_req.return_value = _response(links)

    assert client.get_decision_depends_on("dec_1") == links
    assert mock_req.call_args[0][0] == "GET"
    assert mock_req.call_args[0][1].endswith("/memory/decisions/dec_1/depends-on")


# CORE-DECISION-CURRENT-BY-TIME-1: the replacement named by id (already saved).
@patch("httpx.Client.request")
def test_supersede_onto_a_saved_decision_sends_only_reason_and_id(mock_req, client):
    mock_req.return_value = _response(
        {"old_decision_id": "dec_1", "new_decision_id": "dec_2", "status": "superseded"}
    )

    client.supersede_decision("dec_1", None, "saved first", replacement_id="dec_2")

    assert str(mock_req.call_args).count("/memory/decisions/dec_1/supersede") == 1
    assert mock_req.call_args[1]["json"] == {
        "reason": "saved first",
        "replacement_id": "dec_2",
    }


@pytest.mark.parametrize(
    "extra",
    [
        {"new_content": "x"},
        {"tags": ["a"]},
        {"valid_from": "2026-12-01"},
        {"new_confidence": 0.5},
    ],
)
@patch("httpx.Client.request")
def test_supersede_onto_a_saved_decision_refuses_replacement_fields(
    mock_req, client, extra
):
    args = {"new_content": None, **extra}
    with pytest.raises(TypeError, match="replacement_id names a saved decision"):
        client.supersede_decision("dec_1", reason="r", replacement_id="dec_2", **args)
    mock_req.assert_not_called()


def test_supersede_needs_content_or_replacement(client):
    with pytest.raises(TypeError, match="new_content or replacement_id"):
        client.supersede_decision("dec_1", None, "r")
