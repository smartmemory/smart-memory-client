"""Tests for the conflict review queue and supersession policy SDK methods (OUTREACH-MARIUS-HITL-SURFACE-1)."""

from unittest.mock import MagicMock, patch

import httpx
import pytest

from smartmemory_client import (
    SmartMemoryNotFoundError,
    SmartMemoryPermissionError,
    SmartMemoryServerError,
    SmartMemoryValidationError,
)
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


def _error(status_code):
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = "error"
    resp.raise_for_status.side_effect = httpx.HTTPStatusError(
        str(status_code), request=MagicMock(), response=resp
    )
    return resp


SETTINGS = {
    "scope": "workspace",
    "scope_id": "ws1",
    "version": 3,
    "stated": {"review": {"supersession": "retire"}},
    "effective": {"review": {"supersession": "retire"}},
    "source": {"review": {"supersession": "workspace"}},
    "read_only": {},
}


class TestListConflictReviews:
    @patch("httpx.Client.request")
    def test_list_hits_the_route_with_paging(self, mock_req, client):
        mock_req.return_value = _ok(
            {
                "items": [{"id": "conflict_a"}],
                "status": "open",
                "limit": 50,
                "offset": 0,
            }
        )
        assert client.list_conflict_reviews()["items"][0]["id"] == "conflict_a"
        method, url = mock_req.call_args[0]
        assert (method, url) == ("GET", f"{BASE}/memory/reasoning/reviews")
        assert mock_req.call_args[1]["params"] == {
            "status": "open",
            "limit": 50,
            "offset": 0,
        }
        client.list_conflict_reviews(status="resolved", limit=10, offset=20)
        assert mock_req.call_args[1]["params"] == {
            "status": "resolved",
            "limit": 10,
            "offset": 20,
        }

    @pytest.mark.parametrize(
        ("status", "error"),
        [
            (403, SmartMemoryPermissionError),
            (422, SmartMemoryValidationError),
            (400, SmartMemoryValidationError),
            (500, SmartMemoryServerError),
        ],
    )
    @patch("httpx.Client.request")
    def test_list_errors_are_typed(self, mock_req, client, status, error):
        mock_req.return_value = _error(status)
        with pytest.raises(error):
            client.list_conflict_reviews()


class TestGetConflictReview:
    @patch("httpx.Client.request")
    def test_get_reads_one_row_and_quotes_the_id(self, mock_req, client):
        mock_req.return_value = _ok({"id": "conflict_a", "status": "open"})
        assert client.get_conflict_review("conflict_a")["status"] == "open"
        assert mock_req.call_args[0] == (
            "GET",
            f"{BASE}/memory/reasoning/reviews/conflict_a",
        )
        client.get_conflict_review("../../workspaces/x")
        assert mock_req.call_args[0][1] == (
            f"{BASE}/memory/reasoning/reviews/..%2F..%2Fworkspaces%2Fx"
        )

    @pytest.mark.parametrize(
        ("status", "error"),
        [
            (404, SmartMemoryNotFoundError),
            (403, SmartMemoryPermissionError),
            (422, SmartMemoryValidationError),
            (500, SmartMemoryServerError),
        ],
    )
    @patch("httpx.Client.request")
    def test_get_errors_are_typed(self, mock_req, client, status, error):
        mock_req.return_value = _error(status)
        with pytest.raises(error):
            client.get_conflict_review("conflict_a")


class TestSettleConflictReview:
    @patch("httpx.Client.request")
    def test_settle_posts_action_and_reason_only(self, mock_req, client):
        mock_req.return_value = _ok(
            {"id": "conflict_a", "status": "resolved", "resolved_by": "api_key:u1"}
        )
        row = client.settle_conflict_review("conflict_a", "keep_b", "Checked the sheet")
        assert row["resolved_by"] == "api_key:u1"
        method, url = mock_req.call_args[0]
        assert (method, url) == (
            "POST",
            f"{BASE}/memory/reasoning/reviews/conflict_a/settle",
        )
        # The SDK never sends an actor: the server records the authenticated caller.
        assert mock_req.call_args[1]["json"] == {
            "action": "keep_b",
            "reason": "Checked the sheet",
        }

    @pytest.mark.parametrize("tag", ["unanswered", "0" * 32, ""])
    @patch("httpx.Client.request")
    def test_settle_sends_the_tag_it_is_given(self, mock_req, client, tag):
        """An empty tag is sent too: the service refuses it, the SDK does not drop the check."""
        mock_req.return_value = _ok({"id": "conflict_a", "answer_tag": "1" * 32})
        client.settle_conflict_review(
            "conflict_a", "keep_a", "r", expected_answer_tag=tag
        )
        assert mock_req.call_args[1]["json"] == {
            "action": "keep_a",
            "reason": "r",
            "expected_answer_tag": tag,
        }

    @patch("httpx.Client.request")
    def test_settle_quotes_the_review_id(self, mock_req, client):
        mock_req.return_value = _ok({})
        client.settle_conflict_review("../../workspaces/x", "keep_a", "r")
        assert mock_req.call_args[0][1] == (
            f"{BASE}/memory/reasoning/reviews/..%2F..%2Fworkspaces%2Fx/settle"
        )

    @pytest.mark.parametrize(
        ("status", "error"),
        [
            (404, SmartMemoryNotFoundError),
            (409, SmartMemoryValidationError),
            (422, SmartMemoryValidationError),
            (403, SmartMemoryPermissionError),
            (500, SmartMemoryServerError),
        ],
    )
    @patch("httpx.Client.request")
    def test_settle_errors_are_typed(self, mock_req, client, status, error):
        mock_req.return_value = _error(status)
        with pytest.raises(error) as exc:
            client.settle_conflict_review("conflict_a", "keep_a", "r")
        assert exc.value.status_code == status


class TestSupersessionPolicy:
    @patch("httpx.Client.request")
    def test_get_reads_the_settings_knob(self, mock_req, client):
        mock_req.return_value = _ok(SETTINGS)
        assert client.get_supersession_policy() == {
            "workspace_id": "ws1",
            "policy": "retire",
            "source": "workspace",
            "stated": "retire",
            "version": 3,
        }
        method, url = mock_req.call_args[0]
        assert (method, url) == ("GET", f"{BASE}/memory/workspaces/ws1/settings")

    @pytest.mark.parametrize("policy", ["retire", "propose", None])
    @patch("httpx.Client.request")
    def test_set_patches_the_knob(self, mock_req, client, policy):
        mock_req.return_value = _ok(SETTINGS)
        client.set_supersession_policy(policy, workspace_id="ws9", if_match=3)
        method, url = mock_req.call_args[0]
        assert (method, url) == ("PATCH", f"{BASE}/memory/workspaces/ws9/settings")
        assert mock_req.call_args[1]["json"] == {
            "stated": {"review": {"supersession": policy}}
        }
        assert mock_req.call_args[1]["headers"]["If-Match"] == "3"

    @patch("httpx.Client.request")
    def test_set_rejects_an_unknown_policy_before_any_request(self, mock_req, client):
        with pytest.raises(ValueError):
            client.set_supersession_policy("delete")
        mock_req.assert_not_called()

    @pytest.mark.parametrize(
        ("status", "error"),
        [
            (403, SmartMemoryPermissionError),
            (400, SmartMemoryValidationError),
            (409, SmartMemoryValidationError),
            (404, SmartMemoryNotFoundError),
            (503, SmartMemoryServerError),
        ],
    )
    @patch("httpx.Client.request")
    def test_policy_errors_are_typed(self, mock_req, client, status, error):
        mock_req.return_value = _error(status)
        with pytest.raises(error):
            client.set_supersession_policy("propose")
        with pytest.raises(error):
            client.get_supersession_policy()


# -- Part 7 (2.0.2): who may approve, the 403 sentence as is, total --------------------------------

APPROVAL_SETTINGS = {
    **SETTINGS,
    "stated": {"review": {"approval": None}},
    "effective": {"review": {"approval": "person_only"}},
    "source": {"review": {"approval": "default"}},
}
SENTENCE = (
    "Only a person can approve reviews in this workspace (review approval is person_only); "
    "this caller is an API key. The review is still open."
)


def _refused(detail_json: str):
    resp = _error(403)
    resp.text = detail_json
    return resp


class TestReviewApproval:
    @patch("httpx.Client.request")
    def test_get_reads_the_approval_knob(self, mock_req, client):
        mock_req.return_value = _ok(APPROVAL_SETTINGS)
        assert client.get_review_approval() == {
            "workspace_id": "ws1",
            "policy": "person_only",
            "source": "default",
            "stated": None,
            "version": 3,
        }
        assert mock_req.call_args.args[:2] == (
            "GET",
            f"{BASE}/memory/workspaces/ws1/settings",
        )

    @pytest.mark.parametrize(
        "approval", ["person_only", "person_or_key", "anyone", None]
    )
    @patch("httpx.Client.request")
    def test_set_patches_the_approval_knob(self, mock_req, client, approval):
        mock_req.return_value = _ok(APPROVAL_SETTINGS)
        client.set_review_approval(approval)
        assert mock_req.call_args.args[0] == "PATCH"
        assert mock_req.call_args.kwargs["json"] == {
            "stated": {"review": {"approval": approval}}
        }

    @patch("httpx.Client.request")
    def test_set_rejects_an_unknown_value_before_any_request(self, mock_req, client):
        with pytest.raises(ValueError, match="approval must be"):
            client.set_review_approval("nobody")
        mock_req.assert_not_called()

    @patch("httpx.Client.request")
    def test_a_refused_settle_carries_the_service_sentence_unchanged(
        self, mock_req, client
    ):
        import json

        mock_req.return_value = _refused(json.dumps({"detail": SENTENCE}))
        with pytest.raises(SmartMemoryPermissionError) as info:
            client.settle_conflict_review("conflict_a", "keep_b", "approved")
        assert str(info.value) == SENTENCE
        assert info.value.status_code == 403

    @patch("httpx.Client.request")
    def test_the_list_returns_total(self, mock_req, client):
        mock_req.return_value = _ok(
            {"items": [], "total": 55, "status": "open", "limit": 50, "offset": 0}
        )
        assert client.list_conflict_reviews()["total"] == 55
