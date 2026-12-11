"""DECISION-CREATE-CONFLICT-CHECK-ALL-PATHS-1: ``create_decision`` surfaces the server's 409 and sends the choices.

A real loopback HTTP server answers with the contract's 409 body
(``smart-memory-docs`` ``DECISION-CREATE-CONFLICT-CHECK-ALL-PATHS-1/decision-create-conflict-contract.json``) on the
first call and accepts the second call only when the request body carries the choices. The client is the real one.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from smartmemory_client import (
    DecisionConflictError,
    SmartMemoryClient,
    SmartMemoryValidationError,
)

RULE = {
    "id": "dec_monthly",
    "content": "Invoices are sent monthly.",
    "kind": "replaces",
}
CONFLICT_409 = {
    "detail": {
        "error_code": "decision_conflict",
        "message": "Not recorded: this contradicts 1 rule in force.",
        "conflicts": [RULE],
        "choices": ["replace", "keep_both", "cancel"],
    }
}
OTHER_409 = {"detail": {"error": "something_else"}}

SEEN: list = []


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # silence
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        SEEN.append(body)
        choices = body.get("conflict_choices")
        if body.get("content") == "other":
            status, out = 409, OTHER_409
        elif choices is None:
            status, out = 409, CONFLICT_409
        else:
            status, out = 200, {"decision_id": "dec_new", "replaced": list(choices)}
        data = json.dumps(out).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture
def client(monkeypatch):
    for key in (
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "http_proxy",
        "https_proxy",
        "ALL_PROXY",
        "all_proxy",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    SEEN.clear()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    c = SmartMemoryClient(
        base_url=f"http://127.0.0.1:{srv.server_port}", team_id="t", api_key="k"
    )
    c._client.close()
    c._client = httpx.Client(trust_env=False)
    yield c
    srv.shutdown()


@pytest.mark.integration
def test_a_contradicting_create_raises_with_the_rules_and_choices(client):
    with pytest.raises(DecisionConflictError) as err:
        client.create_decision("Invoices are sent weekly.")
    assert err.value.status_code == 409
    assert err.value.conflicts == [RULE]
    assert err.value.choices == ["replace", "keep_both", "cancel"]
    assert "Not recorded" in err.value.message
    assert "conflict_choices" not in SEEN[0]


@pytest.mark.integration
def test_a_string_choice_is_sent_as_an_object_and_the_second_call_succeeds(client):
    out = client.create_decision(
        "Invoices are sent weekly.", conflict_choices={"dec_monthly": "replace"}
    )
    assert out["decision_id"] == "dec_new"
    assert SEEN[0]["conflict_choices"] == {"dec_monthly": {"choice": "replace"}}


@pytest.mark.integration
def test_keep_both_scope_is_passed_through(client):
    client.create_decision(
        "Invoices are sent weekly.",
        conflict_choices={
            "dec_monthly": {"choice": "keep_both", "scope": "EU customers"}
        },
    )
    assert SEEN[0]["conflict_choices"] == {
        "dec_monthly": {"choice": "keep_both", "scope": "EU customers"}
    }


@pytest.mark.integration
def test_another_409_stays_a_plain_validation_error(client):
    with pytest.raises(SmartMemoryValidationError) as err:
        client.create_decision("other")
    assert not isinstance(err.value, DecisionConflictError)
