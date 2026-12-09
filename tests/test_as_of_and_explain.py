"""PLAT-AUDITABLE-MEMORY-1 — Python SDK as-of search params + explain().

Contract tests against explain-contract.json: field names in the search body
must match the SearchRequest contract exactly; the explain response shape is
asserted against the contract's required top-level blocks.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from smartmemory_client import SmartMemoryClient
from smartmemory_client.client import SmartMemoryNotFoundError

CONTRACT_PATH = (
    Path(__file__).resolve().parents[2]
    / "smart-memory-docs"
    / "docs"
    / "features"
    / "PLAT-AUDITABLE-MEMORY-1"
    / "explain-contract.json"
)


def _mock_response(json_payload, status: int = 200):
    resp = MagicMock()
    resp.status_code = status
    resp.json.return_value = json_payload
    resp.headers = {}
    resp.raise_for_status = MagicMock()
    return resp


def _client():
    return SmartMemoryClient(
        base_url="http://localhost:9001", team_id="team-test", api_key="key-test"
    )


class TestSearchAsOfParams:
    def _search_body(self, **kwargs):
        client = _client()
        captured = {}

        def fake_request(method, url, json=None, headers=None, timeout=None, **kw):
            captured["body"] = json
            return _mock_response([])

        with patch("httpx.Client.request", side_effect=fake_request):
            client.search("q", **kwargs)
        return captured["body"]

    def test_defaults_omit_both(self):
        body = self._search_body()
        assert "as_of_date" not in body
        assert "include_superseded" not in body

    def test_iso_string_forwarded_verbatim(self):
        body = self._search_body(as_of_date="2026-01-01T00:00:00+00:00")
        assert body["as_of_date"] == "2026-01-01T00:00:00+00:00"

    def test_datetime_serialized_to_iso(self):
        dt = datetime(2026, 1, 1, tzinfo=timezone.utc)
        body = self._search_body(as_of_date=dt)
        assert body["as_of_date"] == "2026-01-01T00:00:00+00:00"

    def test_include_superseded_forwarded(self):
        body = self._search_body(include_superseded=True)
        assert body["include_superseded"] is True

    def test_lifecycle_flags_are_omitted_when_false(self):
        """Send-only-when-true keeps the body minimal AND keeps an older server
        (one that predates a flag) from 422-ing on an unknown field."""
        body = self._search_body()
        assert "include_retracted" not in body
        assert "include_archived" not in body
        assert "exclude_speculative" not in body

    def test_include_retracted_forwarded(self):
        body = self._search_body(include_retracted=True)
        assert body["include_retracted"] is True

    def test_include_archived_forwarded(self):
        """CORE-ARCHIVED-RECALL-1. The default changed behaviour rather than
        preserving it, so a dropped flag here is silent: the caller keeps getting
        the filtered view they explicitly opted out of."""
        body = self._search_body(include_archived=True)
        assert body["include_archived"] is True

    def test_exclude_speculative_forwarded(self):
        body = self._search_body(exclude_speculative=True)
        assert body["exclude_speculative"] is True


class TestExplain:
    def test_explain_hits_explain_route(self):
        client = _client()
        payload = {
            "item": {"id": "m1"},
            "versions": [],
            "supersession": [],
            "lineage_roots": ["m1"],
            "decision_provenance": {"self": None, "citing_decisions": []},
            "status_flags": {"has_version_chain": False, "resolution_errors": []},
            "chain_verified": None,
        }
        with patch.object(client, "_request", return_value=payload) as req:
            result = client.explain("m1")
        req.assert_called_once_with("GET", "/memory/m1/explain")
        assert result["item"]["id"] == "m1"

    def _status_response(self, status: int, text: str = "err"):
        import httpx

        resp = MagicMock()
        resp.status_code = status
        resp.text = text
        resp.raise_for_status.side_effect = httpx.HTTPStatusError(
            str(status), request=MagicMock(), response=resp
        )
        return resp

    def test_explain_404_raises_not_found(self):
        client = _client()
        with patch("httpx.Client.request", return_value=self._status_response(404)):
            with pytest.raises(SmartMemoryNotFoundError) as exc_info:
                client.explain("missing")
        assert exc_info.value.status_code == 404

    def test_explain_400_raises_validation(self):
        from smartmemory_client import SmartMemoryValidationError

        client = _client()
        with patch("httpx.Client.request", return_value=self._status_response(400)):
            with pytest.raises(SmartMemoryValidationError):
                client.explain("bad id")

    def test_explain_500_raises_server_error(self):
        from smartmemory_client import SmartMemoryServerError

        client = _client()
        with patch("httpx.Client.request", return_value=self._status_response(500)):
            with pytest.raises(SmartMemoryServerError):
                client.explain("m1")

    def test_explain_none_response_raises_not_found(self):
        client = _client()
        with patch.object(client, "_request", return_value=None):
            with pytest.raises(SmartMemoryNotFoundError):
                client.explain("missing")

    @pytest.mark.skipif(
        not CONTRACT_PATH.exists(), reason="explain-contract.json not checked out"
    )
    def test_contract_top_level_blocks_covered(self):
        """Every required top-level ExplainResponse field appears in the shape
        this SDK returns verbatim (the SDK passes the body through — this
        pins the contract fields so a server-side rename fails here)."""
        contract = json.loads(CONTRACT_PATH.read_text())
        required = [k for k in contract["ExplainResponse"] if not k.startswith("_")]
        payload = {
            "item": {},
            "versions": [],
            "supersession": [],
            "lineage_roots": ["x"],
            "decision_provenance": {"self": None, "citing_decisions": []},
            "status_flags": {},
            "chain_verified": None,
        }
        assert sorted(required) == sorted(payload.keys())


class TestExplainHashWithheld:
    """BUG-DV-UNAVAILABLE-FINGERPRINT-1 case 22: an SDK that predates the
    served hash policy parses every answer and reports no verification of its
    own. explain returns the body unchanged, hash_withheld rows included, and
    chain_verified exactly as served."""

    def _payload(self, chain_verified):
        return {
            "item": {"id": "m1"},
            "versions": [
                {"version": 1, "content_hash": "a" * 64, "chain_hash": "b" * 64},
                {
                    "version": 2,
                    "content_hash": None,
                    "chain_hash": None,
                    "hash_withheld": True,
                },
            ],
            "supersession": [],
            "lineage_roots": ["m1"],
            "decision_provenance": {"self": None, "citing_decisions": []},
            "status_flags": {"has_version_chain": True, "resolution_errors": []},
            "chain_verified": chain_verified,
        }

    def test_withheld_rows_pass_through_unchanged(self):
        client = _client()
        payload = self._payload(True)
        expected = json.loads(json.dumps(payload))
        with patch.object(client, "_request", return_value=payload):
            result = client.explain("m1")
        assert result == expected
        assert result["versions"][1]["hash_withheld"] is True
        assert result["versions"][1]["chain_hash"] is None
        assert result["chain_verified"] is True

    def test_chain_verified_false_passes_through(self):
        client = _client()
        payload = self._payload(False)
        with patch.object(client, "_request", return_value=payload):
            result = client.explain("m1")
        assert result["chain_verified"] is False
        assert result["versions"] == payload["versions"]
