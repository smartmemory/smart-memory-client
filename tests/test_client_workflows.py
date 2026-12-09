"""SM-WORKFLOW-CLIENTS-1: workflow and placement methods on the wire.

An ``httpx.MockTransport`` stands in for the service, so every call runs the client's real ``_request`` (headers,
params, status-classed errors). Routes: SM-WORKFLOW-SERVICE-1 as landed. The real-service run (notes B6, P1) is
``tests/integration/test_workflows_roundtrip.py``.
"""

import json

import httpx
import pytest

from smartmemory_client import (
    SmartMemoryClient,
    SmartMemoryNotFoundError,
    SmartMemoryPermissionError,
    SmartMemoryServerError,
    SmartMemoryValidationError,
    workflow_error_code,
)

SEEN: list[httpx.Request] = []


def _client(status: int = 200, body=None) -> SmartMemoryClient:
    SEEN.clear()

    def handler(request: httpx.Request) -> httpx.Response:
        SEEN.append(request)
        return httpx.Response(status, json=body if body is not None else {})

    client = SmartMemoryClient(
        base_url="http://svc.test", api_key="[masked:keyed]", workspace_id="ws-wf-demo"
    )
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    return client


def _sent() -> tuple[str, str, dict, dict]:
    req = SEEN[-1]
    body = json.loads(req.content) if req.content else {}
    return (
        req.method,
        req.url.path,
        dict(req.url.params),
        {"body": body, "headers": req.headers},
    )


# One row per method: (call, method, path, params, body).
ROWS = [
    (
        lambda c: c.workflows_list(status="active", owner="kyle", limit=10, offset=5),
        "GET",
        "/memory/workflows",
        {"status": "active", "owner": "kyle", "limit": "10", "offset": "5"},
        {},
    ),
    (
        lambda c: c.workflows_create({"name": "Kyle's Outreach"}),
        "POST",
        "/memory/workflows",
        {},
        {"name": "Kyle's Outreach"},
    ),
    (lambda c: c.workflows_get("wf 1"), "GET", "/memory/workflows/wf 1", {}, {}),
    (
        lambda c: c.workflows_update("wf-1", name="New"),
        "PATCH",
        "/memory/workflows/wf-1",
        {},
        {"name": "New"},
    ),
    (
        lambda c: c.workflows_list_versions("wf-1", limit=2),
        "GET",
        "/memory/workflows/wf-1/versions",
        {"limit": "2"},
        {},
    ),
    (
        lambda c: c.workflows_propose_change(
            "wf-1", {"name": "x"}, base_version=3, proposed_by="rina"
        ),
        "POST",
        "/memory/workflows/wf-1/versions",
        {},
        {"after": {"name": "x"}, "base_version": 3, "proposed_by": "rina"},
    ),
    (
        lambda c: c.workflows_accept("wf-1", expected_version=4),
        "POST",
        "/memory/workflows/wf-1/accept",
        {},
        {"expected_version": 4},
    ),
    (
        lambda c: c.workflows_dismiss("wf-1"),
        "POST",
        "/memory/workflows/wf-1/dismiss",
        {},
        {},
    ),
    (
        lambda c: c.workflows_archive("wf-1"),
        "POST",
        "/memory/workflows/wf-1/archive",
        {},
        {},
    ),
    (
        lambda c: c.placements_create(
            "wf-1", {"kind": "person", "id": "p-1"}, stage="Found"
        ),
        "POST",
        "/memory/workflows/wf-1/placements",
        {},
        {"item_ref": {"kind": "person", "id": "p-1"}, "stage": "Found"},
    ),
    (
        lambda c: c.placements_list("wf-1", stage="Found"),
        "GET",
        "/memory/workflows/wf-1/placements",
        {"stage": "Found"},
        {},
    ),
    (lambda c: c.placements_get("pl-1"), "GET", "/memory/placements/pl-1", {}, {}),
    (
        lambda c: c.placements_delete("pl-1", reason="done"),
        "DELETE",
        "/memory/placements/pl-1",
        {"reason": "done"},
        {},
    ),
    (
        lambda c: c.placements_append_move(
            "pl-1", to="Checked", by="kyle", via="ensemble", idempotency_key="k1"
        ),
        "POST",
        "/memory/placements/pl-1/moves",
        {},
        {"to": "Checked", "by": "kyle", "via": "ensemble", "idempotency_key": "k1"},
    ),
    (
        lambda c: c.placements_list_moves("pl-1", limit=5),
        "GET",
        "/memory/placements/pl-1/moves",
        {"limit": "5"},
        {},
    ),
    (
        lambda c: c.placements_for_item(
            {"kind": "post_idea", "id": "i-1"}, include_moves=True
        ),
        "GET",
        "/memory/items/placements",
        {"kind": "post_idea", "id": "i-1", "include_moves": "true"},
        {},
    ),
]


@pytest.mark.parametrize("call,method,path,params,body", ROWS)
def test_each_method_sends_its_route(call, method, path, params, body):
    call(_client())
    sent_method, sent_path, sent_params, rest = _sent()
    assert (sent_method, sent_path, sent_params, rest["body"]) == (
        method,
        path,
        params,
        body,
    )
    assert rest["headers"]["x-workspace-id"] == "ws-wf-demo"
    assert "x-workflow-admin-open" not in rest["headers"]


def test_admin_open_is_a_header_only_when_asked():
    _client().workflows_get("wf-1", admin_open="audit")
    assert _sent()[3]["headers"]["x-workflow-admin-open"] == "audit"
    _client().placements_list_moves("pl-1", admin_open="")
    assert _sent()[3]["headers"]["x-workflow-admin-open"] == "admin open"


def test_delete_sends_the_idempotency_key_header():
    _client().placements_delete("pl-1", idempotency_key="rm-1")
    assert _sent()[3]["headers"]["idempotency-key"] == "rm-1"


def test_replayed_move_answer_is_returned_as_is():
    answer = {"move": {"id": "mv-1", "to": "Checked"}, "replayed": True}
    assert (
        _client(200, answer).placements_append_move(
            "pl-1", to="Checked", by="kyle", via="ensemble", idempotency_key="k1"
        )
        == answer
    )


@pytest.mark.parametrize(
    "status,code,exc",
    [
        (404, "workflow_not_found", SmartMemoryNotFoundError),
        (400, "workflow_invalid", SmartMemoryValidationError),
        (409, "version_conflict", SmartMemoryValidationError),
        (422, "workflow_invalid", SmartMemoryValidationError),
        (403, "not_owner", SmartMemoryPermissionError),
        (405, "move_immutable", None),
        (500, None, SmartMemoryServerError),
    ],
)
def test_errors_are_typed_and_carry_the_contract_code(status, code, exc):
    body = (
        {"error": code, "message": "m"}
        if code
        else {"detail": {"code": "internal", "message": "x"}}
    )
    client = _client(status, body)
    with pytest.raises(exc or Exception) as info:
        client.workflows_get("wf-1")
    assert info.value.status_code == status
    assert workflow_error_code(info.value) == (code or "internal")


def test_bad_ids_and_refs_fail_before_any_request():
    client = _client()
    for bad in ("", "..", "a/b"):
        with pytest.raises(ValueError):
            client.workflows_get(bad)
    with pytest.raises(ValueError):
        client.placements_create("wf-1", {"kind": "person"})
    with pytest.raises(ValueError):
        client.placements_append_move(
            "pl-1", to="x", by="k", via="ensemble", idempotency_key=""
        )
    assert SEEN == []


def test_history_reads_every_page_newest_first():
    pages = [
        {
            "placements": [{"moves": [{"id": "a", "at": "2026-12-07T09:00:00Z"}]}],
            "total": 2,
        },
        {
            "placements": [{"moves": [{"id": "b", "at": "2026-12-07T10:00:00Z"}]}],
            "total": 2,
        },
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        offset = int(request.url.params.get("offset", "0"))
        return httpx.Response(200, json=pages[offset])

    client = SmartMemoryClient(
        base_url="http://svc.test", api_key="[masked:keyed]", workspace_id="ws-wf-demo"
    )
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    assert [
        m["id"] for m in client.placements_history({"kind": "post_idea", "id": "i-1"})
    ] == ["b", "a"]


def test_history_stamps_the_workflow_and_reads_truncated_moves():
    placement = {
        "id": "pl-1",
        "workflow_id": "wf-r",
        "workflow_name": "Rina's Posts",
        "moves_truncated": True,
    }
    placement["moves"] = [{"id": "m2", "at": "2026-12-07T10:00:00Z"}]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/memory/items/placements":
            return httpx.Response(200, json={"placements": [placement], "total": 1})
        moves = [
            {"id": "m2", "at": "2026-12-07T10:00:00Z"},
            {"id": "m1", "at": "2026-12-07T09:00:00Z"},
        ]
        return httpx.Response(200, json={"moves": moves, "total": 2})

    client = SmartMemoryClient(
        base_url="http://svc.test", api_key="[masked:keyed]", workspace_id="ws-wf-demo"
    )
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    got = client.placements_history({"kind": "post idea", "id": "i-1"})
    assert [(m["id"], m["workflow_name"], m["workflow_id"]) for m in got] == [
        ("m2", "Rina's Posts", "wf-r"),
        ("m1", "Rina's Posts", "wf-r"),
    ]
