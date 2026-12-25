"""Tests for ontology curation queue client SDK methods (ONTO-HITL-CURATE-1)."""

import json
from unittest.mock import MagicMock, patch
from urllib.parse import unquote

import httpx
import pytest

from smartmemory_client import (
    SmartMemoryClientError,
    SmartMemoryNotFoundError,
    SmartMemoryPermissionError,
    SmartMemoryServerError,
    SmartMemoryValidationError,
    WriteOutcomeUnknown,
)
from smartmemory_client.client import SmartMemoryClient


@pytest.fixture
def client():
    return SmartMemoryClient(base_url="http://localhost:9001", api_key="test-token")


@pytest.fixture
def mock_response():
    def _make(json_data, status_code=200):
        resp = MagicMock()
        resp.status_code = status_code
        resp.json.return_value = json_data
        resp.raise_for_status.return_value = None
        return resp

    return _make


def _error_response(status_code, text="error"):
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = text
    resp.raise_for_status.side_effect = httpx.HTTPStatusError(
        str(status_code), request=MagicMock(), response=resp
    )
    return resp


def _assert_post(mock_req, path, body):
    call = mock_req.call_args
    assert call[0][0] == "POST"
    assert call[0][1] == f"http://localhost:9001{path}"
    assert call[1]["json"] == body


class TestListOntologyReviewQueue:
    @patch("httpx.Client.request")
    def test_list_defaults(self, mock_req, client, mock_response):
        mock_req.return_value = mock_response(
            {"items": [{"id": "Candidate", "status": "open"}], "next_cursor": None}
        )
        result = client.list_ontology_review_queue()

        assert result["items"][0]["id"] == "Candidate"
        call = mock_req.call_args
        assert call[0][0] == "GET"
        assert call[0][1] == "http://localhost:9001/memory/ontology/queue"
        assert call[1]["params"] == {"limit": 100}

    @patch("httpx.Client.request")
    def test_list_with_all_filters(self, mock_req, client, mock_response):
        mock_req.return_value = mock_response({"items": [], "next_cursor": "next-1"})
        client.list_ontology_review_queue(
            tier="working",
            assignee="alice",
            source="llm",
            limit=25,
            cursor="cursor-1",
        )

        call = mock_req.call_args
        assert call[0][1] == "http://localhost:9001/memory/ontology/queue"
        assert call[1]["params"] == {
            "limit": 25,
            "tier": "working",
            "assignee": "alice",
            "source": "llm",
            "cursor": "cursor-1",
        }


class TestOntologyReviewActions:
    @patch("httpx.Client.request")
    def test_approve_with_expected_tier(self, mock_req, client, mock_response):
        mock_req.return_value = mock_response({"ok": True})
        result = client.approve_ontology_type("Needs/Review", expected_tier="working")

        assert result == {"ok": True}
        _assert_post(
            mock_req,
            "/memory/ontology/queue/Needs%2FReview/approve",
            {"expected_tier": "working"},
        )

    @patch("httpx.Client.request")
    def test_reject_omits_expected_tier(self, mock_req, client, mock_response):
        mock_req.return_value = mock_response({"ok": True})
        client.reject_ontology_type("Needs Review")

        _assert_post(mock_req, "/memory/ontology/queue/Needs%20Review/reject", {})

    @patch("httpx.Client.request")
    def test_merge_with_expected_tier(self, mock_req, client, mock_response):
        mock_req.return_value = mock_response({"ok": True})
        client.merge_ontology_review_type(
            "Candidate",
            "Canonical",
            expected_tier="proposed",
        )

        _assert_post(
            mock_req,
            "/memory/ontology/queue/Candidate/merge",
            {"into_id": "Canonical", "expected_tier": "proposed"},
        )

    @patch("httpx.Client.request")
    def test_edit_promote_omits_expected_tier(self, mock_req, client, mock_response):
        mock_req.return_value = mock_response({"ok": True})
        client.edit_promote_ontology_type("Candidate", {"name": "Canonical"})

        _assert_post(
            mock_req,
            "/memory/ontology/queue/Candidate/edit-promote",
            {"edits": {"name": "Canonical"}},
        )

    @patch("httpx.Client.request")
    def test_assign_reviewer_allows_clear(self, mock_req, client, mock_response):
        mock_req.return_value = mock_response({"ok": True})
        client.assign_ontology_review("Candidate", None)

        _assert_post(
            mock_req,
            "/memory/ontology/queue/Candidate/assign",
            {"assignee": None},
        )

    @patch("httpx.Client.request")
    def test_retire_confirmed_type(self, mock_req, client, mock_response):
        mock_req.return_value = mock_response({"ok": True})
        result = client.retire_ontology_type("confirmed/private", "superseded")

        assert result == {"ok": True}
        _assert_post(
            mock_req,
            "/memory/ontology/types/confirmed%2Fprivate/retire",
            {"reason": "superseded"},
        )


class TestBulkOntologyReviewAction:
    @patch("httpx.Client.request")
    def test_bulk_returns_mixed_report(self, mock_req, client, mock_response):
        mock_req.return_value = mock_response(
            {
                "results": [
                    {"id": "Candidate", "ok": True, "error": None},
                    {"id": "Missing", "ok": False, "error": "not found"},
                ]
            }
        )
        result = client.bulk_ontology_review_action(
            "merge",
            ["Candidate", "Missing"],
            params={"into_id": "Canonical"},
            expected_tier="working",
        )

        assert result["results"][0]["ok"] is True
        assert result["results"][1]["error"] == "not found"
        _assert_post(
            mock_req,
            "/memory/ontology/queue/bulk",
            {
                "action": "merge",
                "ids": ["Candidate", "Missing"],
                "params": {"into_id": "Canonical"},
                "expected_tier": "working",
            },
        )


class TestOntologyReviewErrors:
    @patch("httpx.Client.request")
    def test_approve_not_found_404(self, mock_req, client):
        mock_req.return_value = _error_response(404, "not found")
        with pytest.raises(SmartMemoryNotFoundError) as exc:
            client.approve_ontology_type("Missing")
        assert exc.value.status_code == 404

    @patch("httpx.Client.request")
    def test_reject_tier_mismatch_409(self, mock_req, client):
        mock_req.return_value = _error_response(409, "expected_tier mismatch")
        with pytest.raises(SmartMemoryValidationError) as exc:
            client.reject_ontology_type("Candidate", expected_tier="working")
        assert exc.value.status_code == 409

    @patch("httpx.Client.request")
    def test_edit_promote_invalid_edits_400(self, mock_req, client):
        mock_req.return_value = _error_response(400, "invalid edits")
        with pytest.raises(SmartMemoryValidationError) as exc:
            client.edit_promote_ontology_type("Candidate", {"tier": "invalid"})
        assert exc.value.status_code == 400


# --- WEB-ONTOLOGY-REVIEW-PAGE-1 (ontology-review-contract.json). Real httpx up to the socket (MockTransport), RECORDED
# shapes from the contract, not a live service. ---

TYPE_ID = "ot_3f2a"
DECISION = {
    "id": "aud_2",
    "action": "reject",
    "by": {"name": "Jon", "kind": "person"},
    "at": "2026-12-25T09:00:00+00:00",
    "tier_before": "working",
    "tier_after": "retired",
    "undoes": None,
    "undoable": True,
}

#: Every write route of the contract, as one call each.
WRITES = {
    "approve": lambda c: c.approve_ontology_type(TYPE_ID),
    "reject": lambda c: c.reject_ontology_type(TYPE_ID),
    "undo": lambda c: c.undo_ontology_decision(TYPE_ID, "aud_2"),
    "merge": lambda c: c.merge_ontology_review_type(TYPE_ID, "ot_other"),
    "edit_promote": lambda c: c.edit_promote_ontology_type(TYPE_ID, {"name": "Assay"}),
    "assign": lambda c: c.assign_ontology_review(TYPE_ID, None),
    "bulk": lambda c: c.bulk_ontology_review_action("approve", [TYPE_ID]),
    "add_pattern": lambda c: c.add_ontology_pattern("centrifuge", "Instrument"),
    "change_pattern": lambda c: c.update_ontology_pattern(
        "centrifuge", "Instrument", new_entity_type="Reagent"
    ),
    "delete_pattern": lambda c: c.delete_ontology_pattern("centrifuge", "Reagent"),
}
READS = {
    "queue": lambda c: c.list_ontology_review_queue(),
    "reviewed": lambda c: c.list_reviewed_types(),
    "history": lambda c: c.get_ontology_decisions(TYPE_ID),
    "type_notes": lambda c: c.get_type_notes(TYPE_ID),
    "review_patterns": lambda c: c.list_review_patterns(),
    "patterns": lambda c: c.list_ontology_patterns(),
    "pattern_notes": lambda c: c.get_pattern_notes("centrifuge", "Instrument"),
}


def _wire(answer=lambda: httpx.Response(200, json={"ok": True})):
    """A client whose requests end in ``answer()``; returns it with the list of sent requests."""
    sent = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return answer()

    client = SmartMemoryClient(base_url="http://localhost:9001", api_key="test-token")
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    return client, sent


def _path(request):
    return request.url.raw_path.decode().split("?")[0]


def _lost():
    raise httpx.ReadTimeout("timed out")


class TestReviewRoutes:
    @pytest.mark.parametrize(
        "call, method, path, query, body",
        [
            (
                WRITES["undo"],
                "POST",
                f"queue/{TYPE_ID}/undo",
                {},
                {"decision_id": "aud_2"},
            ),
            (READS["reviewed"], "GET", "reviewed", {"limit": "50"}, None),
            (
                lambda c: c.list_reviewed_types(limit=10, cursor="c 1"),
                "GET",
                "reviewed",
                {"limit": "10", "cursor": "c 1"},
                None,
            ),
            (READS["history"], "GET", "queue/history", {"type_id": TYPE_ID}, None),
            (READS["type_notes"], "GET", "queue/notes", {"type_id": TYPE_ID}, None),
            (
                READS["pattern_notes"],
                "GET",
                "patterns/notes",
                {"name": "centrifuge", "entity_type": "Instrument"},
                None,
            ),
            (READS["review_patterns"], "GET", "patterns/review", {}, None),
            (READS["patterns"], "GET", "patterns", {}, None),
            (
                WRITES["add_pattern"],
                "POST",
                "patterns",
                {},
                {
                    "name": "centrifuge",
                    "entity_type": "Instrument",
                    "confidence": 0.9,
                    "is_global": False,
                },
            ),
            (
                WRITES["change_pattern"],
                "PATCH",
                "patterns",
                {},
                {
                    "name": "centrifuge",
                    "entity_type": "Instrument",
                    "new_entity_type": "Reagent",
                },
            ),
            (
                lambda c: c.update_ontology_pattern("r/d", "Room", new_name="r&d"),
                "PATCH",
                "patterns",
                {},
                {"name": "r/d", "entity_type": "Room", "new_name": "r&d"},
            ),
            (
                WRITES["delete_pattern"],
                "DELETE",
                "patterns/centrifuge",
                {"entity_type": "Reagent"},
                None,
            ),
        ],
    )
    def test_request(self, call, method, path, query, body):
        client, sent = _wire(lambda: httpx.Response(200, json={"marker": 1}))
        assert call(client) == {"marker": 1}
        (request,) = sent
        assert (request.method, _path(request)) == (method, f"/memory/ontology/{path}")
        assert dict(request.url.params) == query
        assert (json.loads(request.content) if request.content else None) == body

    # H1 to H3, plus names that look encoded already or like a path.
    @pytest.mark.parametrize(
        "name",
        [
            "R/D Site",
            "r/d",
            "100% Test",
            "Q&A?",
            "Größe",
            "A#1",
            "50%20x",
            "a/../b",
            "https://schema.org/Person",
        ],
    )
    def test_a_name_reaches_exactly_its_own_type_and_pattern(self, name):
        client, sent = _wire()
        in_path = {
            "queue/{}/approve": lambda: client.approve_ontology_type(name),
            "queue/{}/reject": lambda: client.reject_ontology_type(name),
            "queue/{}/undo": lambda: client.undo_ontology_decision(name, "aud_2"),
            "queue/{}/merge": lambda: client.merge_ontology_review_type(name, name),
            "queue/{}/edit-promote": lambda: client.edit_promote_ontology_type(
                name, {}
            ),
            "queue/{}/assign": lambda: client.assign_ontology_review(name, None),
            "patterns/{}": lambda: client.delete_ontology_pattern(name, name),
            "types/{}": lambda: client.get_ontology_type(name),
            "types/{}/audit": lambda: client.get_ontology_type_audit(name),
            "types/{}/migrate-to/b": lambda: client.migrate_ontology_type_instances(
                name, "b", reason="r"
            ),
            "types/a/migrate-to/{}": lambda: client.migrate_ontology_type_instances(
                "a", name, reason="r"
            ),
        }
        for template, call in in_path.items():
            call()
            wanted = [part.format(name) for part in template.split("/")]
            got = [unquote(part) for part in _path(sent[-1]).split("/")[3:]]
            assert got == wanted
        in_query = {
            "history": (lambda: client.get_ontology_decisions(name), {"type_id": name}),
            "notes": (lambda: client.get_type_notes(name), {"type_id": name}),
            "pattern notes": (
                lambda: client.get_pattern_notes(name, name),
                {"name": name, "entity_type": name},
            ),
            "delete": (
                lambda: client.delete_ontology_pattern(name, name),
                {"entity_type": name},
            ),
        }
        for call, query in in_query.values():
            call()
            assert dict(sent[-1].url.params) == query

    @pytest.mark.parametrize("name", ["", ".", "..", None])
    def test_a_name_that_is_no_path_segment_is_refused_before_sending(self, name):
        client, sent = _wire()
        with pytest.raises(ValueError):
            client.approve_ontology_type(name)
        with pytest.raises(ValueError):
            client.delete_ontology_pattern(name, "Room")
        assert sent == []


class TestReviewErrorCodes:
    @pytest.mark.parametrize(
        "code, status, kind, decision",
        [
            ("not_signed_in", 401, SmartMemoryPermissionError, None),
            ("workspace_forbidden", 403, SmartMemoryPermissionError, None),
            ("read_only", 403, SmartMemoryPermissionError, None),
            ("shared_pattern", 403, SmartMemoryPermissionError, None),
            ("not_found", 404, SmartMemoryNotFoundError, None),
            ("decided_meanwhile", 409, SmartMemoryValidationError, DECISION),
            ("changed_meanwhile", 409, SmartMemoryValidationError, None),
            ("tier_mismatch", 409, SmartMemoryValidationError, None),
            (
                "already_undone",
                409,
                SmartMemoryValidationError,
                {**DECISION, "action": "undo"},
            ),
            (
                "merged_away",
                409,
                SmartMemoryValidationError,
                {**DECISION, "action": "merge"},
            ),
            ("merged_away", 409, SmartMemoryValidationError, None),
            ("ambiguous_name", 409, SmartMemoryValidationError, None),
            ("not_undoable", 409, SmartMemoryValidationError, None),
            ("pattern_exists", 409, SmartMemoryValidationError, None),
            ("invalid", 400, SmartMemoryValidationError, None),
            ("could_not_save", 503, SmartMemoryServerError, None),
            ("outcome_unknown", 503, WriteOutcomeUnknown, None),
            ("unsupported", 501, SmartMemoryServerError, None),
        ],
    )
    def test_a_refused_write(self, code, status, kind, decision):
        body = {"detail": "A sentence.", "code": code, "decision": decision}
        client, sent = _wire(lambda: httpx.Response(status, json=body))
        for call in WRITES.values():
            with pytest.raises(kind) as exc:
                call(client)
            assert (exc.value.status_code, exc.value.code, exc.value.decision) == (
                status,
                code,
                decision,
            )
        assert len(sent) == len(WRITES)

    @pytest.mark.parametrize(
        "code, status",
        [
            ("not_signed_in", 401),
            ("not_found", 404),
            ("ambiguous_name", 409),
            ("could_not_read", 503),
            ("could_not_check", 503),
            ("unsupported", 501),
        ],
    )
    def test_a_refused_read(self, code, status):
        client, _ = _wire(
            lambda: httpx.Response(status, json={"detail": "A sentence.", "code": code})
        )
        for call in READS.values():
            with pytest.raises(SmartMemoryClientError) as exc:
                call(client)
            assert (exc.value.status_code, exc.value.code, exc.value.decision) == (
                status,
                code,
                None,
            )

    def test_the_schema_error_of_a_merge_keeps_its_violations(self):
        detail = {"message": "Schema refused", "violations": [{"item_id": "i1"}]}
        client, _ = _wire(
            lambda: httpx.Response(400, json={"detail": detail, "code": "invalid"})
        )
        with pytest.raises(SmartMemoryValidationError) as exc:
            WRITES["merge"](client)
        assert exc.value.code == "invalid"
        assert json.loads(exc.value.detail)["detail"] == detail

    LOST = {
        "connection": _lost,
        "error page in between": lambda: httpx.Response(
            502, text="<h1>Bad gateway</h1>"
        ),
        "foreign code in between": lambda: httpx.Response(
            504, json={"code": "gateway_timeout"}
        ),
        "timeout in between": lambda: httpx.Response(408),
        "unreadable success": lambda: httpx.Response(200, text='{"ok": tr'),
    }

    @pytest.mark.parametrize("answer", LOST.values(), ids=LOST.keys())
    def test_a_write_without_an_answer_is_not_confirmed_and_sent_once(self, answer):
        for call in WRITES.values():
            client, sent = _wire(answer)
            with pytest.raises(
                WriteOutcomeUnknown, match="could not confirm whether this was saved"
            ) as exc:
                call(client)
            assert (exc.value.code, exc.value.decision) == ("outcome_unknown", None)
            assert len(sent) == 1

    @pytest.mark.parametrize("answer", LOST.values(), ids=LOST.keys())
    def test_a_read_without_an_answer_never_says_a_save_is_unconfirmed(self, answer):
        client, _ = _wire(answer)
        with pytest.raises(SmartMemoryClientError) as exc:
            READS["queue"](client)
        assert not isinstance(exc.value, WriteOutcomeUnknown)
        assert exc.value.code != "outcome_unknown"

    def test_a_refusal_without_a_code_is_not_an_unconfirmed_save(self):
        client, _ = _wire(
            lambda: httpx.Response(409, json={"detail": "expected_tier mismatch"})
        )
        with pytest.raises(SmartMemoryValidationError) as exc:
            WRITES["approve"](client)
        assert exc.value.code is None

    def test_a_request_that_could_not_be_built_is_not_an_unconfirmed_save(self):
        client, sent = _wire()
        with pytest.raises(SmartMemoryClientError) as exc:
            client.add_ontology_pattern(
                "centrifuge", "Instrument", confidence=float("nan")
            )
        assert not isinstance(exc.value, WriteOutcomeUnknown)
        assert sent == []

    def test_bulk_rows_keep_their_own_code_and_decision(self):
        results = [
            {
                "id": TYPE_ID,
                "ok": False,
                "error": "x",
                "code": "decided_meanwhile",
                "decision": DECISION,
            }
        ]
        client, _ = _wire(lambda: httpx.Response(200, json={"results": results}))
        assert WRITES["bulk"](client) == {"results": results}
