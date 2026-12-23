"""Checkpoint methods (CONTINUITY-SDK-1; CORE-PLAN-NEXT-LOOP-1 contract and frozen cases E1, E3, E4, E6, E11).

Two tiers. The HTTP tier runs everywhere: a real ``httpx`` client over a mock transport checks each method's request
and each status and error code's typed exception. The stack tier runs the frozen cases against a real service on
throwaway stores: ``CHECKPOINT_STACK_FILE`` names a JSON file the run's driver writes,
``{"url", "owner": {"token", "workspace"}, "other": {...}, "kestrel": {...}, "fresh": {...}}``. Without it those
cases are skipped with that reason. Made-up people only.
"""

import json
import os

import httpx
import pytest

from smartmemory_client import SmartMemoryClient
from smartmemory_client.client import SmartMemoryClientError
from smartmemory_client.errors import (
    CheckpointInvalidError,
    CheckpointNotFoundError,
    CheckpointsOffError,
    NextActionNotReadyError,
    PlanNotFoundError,
    SmartMemoryNotFoundError,
    SmartMemoryPermissionError,
    SmartMemoryServerError,
    SmartMemoryValidationError,
    WriteOutcomeUnknown,
)

CKPT = "ckpt_0123456789ab"
RECEIPT = {"kind": "stored", "checkpoint_id": CKPT}
ACTION = {"text": "Ask Dana", "action_kind": "ask"}
CALLS = {
    "save": lambda c: c.save_checkpoint("Half done", ACTION),
    "latest": lambda c: c.get_latest_checkpoint(),
    "list": lambda c: c.list_checkpoints(),
    "get": lambda c: c.get_checkpoint(CKPT),
}


def mocked(status, payload, seen=None):
    def handle(request):
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, json=payload)

    client = SmartMemoryClient(
        base_url="http://checkpoints.invalid", token="t", workspace_id="w"
    )
    client._client = httpx.Client(transport=httpx.MockTransport(handle))
    return client


@pytest.mark.parametrize("name", CALLS)
def test_happy_path_returns_the_body(name):
    body = {**RECEIPT, "ok": name}
    assert CALLS[name](mocked(200, body)) == body


@pytest.mark.parametrize(
    "status,exc",
    [
        (400, SmartMemoryValidationError),
        (403, SmartMemoryPermissionError),
        (404, SmartMemoryNotFoundError),
        (500, SmartMemoryServerError),
    ],
)
def test_plain_http_failures_raise_typed_errors_for_every_method(status, exc):
    for call in CALLS.values():
        with pytest.raises(exc) as raised:
            call(mocked(status, {"detail": "nope"}))
        assert raised.value.status_code == status


@pytest.mark.parametrize(
    "status,code,exc",
    [
        (400, "checkpoint_invalid", CheckpointInvalidError),
        (404, "checkpoint_not_found", CheckpointNotFoundError),
        (404, "plan_not_found", PlanNotFoundError),
        (404, "checkpoints_off", CheckpointsOffError),
        (409, "next_action_not_ready", NextActionNotReadyError),
    ],
)
def test_each_contract_code_has_its_exception(status, code, exc):
    body = {
        "detail": {
            "code": code,
            "message": "m",
            "field": "progress",
            "unmet_dependencies": ["a"],
        }
    }
    with pytest.raises(exc) as raised:
        CALLS["save"](mocked(status, body))
    assert raised.value.error_code == code
    if exc is CheckpointInvalidError:
        assert raised.value.field == "progress"
    if exc is NextActionNotReadyError:
        assert raised.value.unmet_dependencies == ["a"]


def test_request_shapes():
    seen = []
    client = mocked(200, RECEIPT, seen)
    client.save_checkpoint("Half done", ACTION)
    client.get_latest_checkpoint()
    client.get_latest_checkpoint(thread="a/b", plan_id="p1")
    client.list_checkpoints()
    client.get_checkpoint(CKPT)
    assert json.loads(seen[0].content) == {
        "progress": "Half done",
        "next_action": ACTION,
    }
    assert str(seen[1].url).endswith("/memory/checkpoints/latest")
    assert str(seen[2].url).endswith(
        "/memory/checkpoints/latest?thread=a%2Fb&plan_id=p1"
    )
    assert str(seen[3].url).endswith("/memory/checkpoints?thread=default&limit=10")
    assert str(seen[4].url).endswith(f"/memory/checkpoints/{CKPT}")


@pytest.mark.parametrize("bad", ["latest", "../plans", "", None])
def test_an_id_that_is_not_a_checkpoint_id_is_never_sent(bad):
    seen = []
    with pytest.raises(ValueError):
        mocked(200, {}, seen).get_checkpoint(bad)
    assert seen == []


@pytest.mark.parametrize(
    "call,field",
    [
        (lambda c: c.save_checkpoint("Half done", ACTION, thread=""), "thread"),
        (lambda c: c.save_checkpoint("Half done", ACTION, plan_id=""), "plan_id"),
        (lambda c: c.get_latest_checkpoint(thread=""), "thread"),
        (lambda c: c.get_latest_checkpoint(plan_id=""), "plan_id"),
        (lambda c: c.list_checkpoints(thread=""), "thread"),
    ],
)
def test_an_empty_thread_or_plan_id_is_refused_and_never_sent(call, field):
    seen = []
    with pytest.raises(CheckpointInvalidError) as raised:
        call(mocked(200, RECEIPT, seen))
    assert raised.value.field == field
    assert seen == []


@pytest.mark.parametrize(
    "status,content",
    [
        (200, b"{}"),
        (204, b""),
        (200, b""),
        (200, b"not json Half done"),
        (200, b"[]"),
        (201, b'{"kind": "stored", "checkpoint_id": null}'),
        (200, b'{"kind": "derived", "checkpoint_id": "ckpt_0123456789ab"}'),
        (200, b'{"kind": "stored", "checkpoint_id": "Half done"}'),
    ],
)
def test_a_save_without_a_stored_receipt_is_never_reported_as_saved(status, content):
    seen = []

    def handle(request):
        seen.append(request)
        return httpx.Response(status, content=content)

    client = mocked(200, {})
    client._client = httpx.Client(transport=httpx.MockTransport(handle))
    with pytest.raises(WriteOutcomeUnknown) as raised:
        client.save_checkpoint("Half done", ACTION)
    assert "look at the thread before saving again" in str(raised.value)
    assert "Half done" not in str(raised.value) + raised.value.detail
    assert len(seen) == 1


# --- Frozen cases against a real service ---------------------------------------------------------------------------

STACK_FILE = os.environ.get("CHECKPOINT_STACK_FILE")


def _client(stack, who):
    return SmartMemoryClient(
        base_url=stack["url"],
        token=stack[who]["token"],
        workspace_id=stack[who]["workspace"],
    )


@pytest.mark.skipif(
    not STACK_FILE, reason="CHECKPOINT_STACK_FILE is not set (no local service run)"
)
def test_frozen_cases_e1_e3_e4_e6_e11():
    with open(STACK_FILE) as handle:
        stack = json.load(handle)
    priya = _client(stack, "owner")
    titles = [
        "Write the export query",
        "Add the CSV writer",
        "Run the export on the March data",
        "Send the file to Dana in finance",
    ]
    tasks = [
        {"content": t, **({"depends_on": [i - 1]} if i else {})}
        for i, t in enumerate(titles)
    ]
    made = priya._request(
        "POST",
        "/memory/plans/create",
        json_body={"title": "Ship the invoice export", "tasks": tasks},
    )
    plan, ids = made["plan_id"], made["task_ids"]
    priya.update_plan_task(plan, ids[0], "complete")
    priya.update_plan_task(plan, ids[1], "in_progress")
    note = priya._request(
        "POST",
        "/memory/add",
        json_body={
            "content": "The March data has 41 duplicate rows from the old importer",
            "use_pipeline": False,
        },
    )
    n1 = note.get("id") or note.get("item_id")

    # E1
    e1 = priya.save_checkpoint(
        "Export query done and tested. CSV writer written for header and body, quoting of commas not done.",
        {
            "text": "Finish comma quoting in the CSV writer",
            "action_kind": "task",
            "task_id": ids[1],
        },
        plan_id=plan,
        sources=[{"ref_type": "item", "ref": n1, "field": "progress"}],
    )
    assert e1["checkpoint_id"].startswith("ckpt_") and e1["kind"] == "stored"
    assert (e1["thread"], e1["visibility"], e1["supersedes"]) == (
        plan,
        "workspace",
        None,
    )
    assert (e1["next_action"]["ready"], e1["next_action"]["ready_reason"]) == (
        True,
        "dependencies_complete",
    )
    assert e1["origin"] == "agent:checkpoint"
    assert e1["rendered"].startswith("## Where the work stands")

    # E3: a typed error, and nothing stored
    with pytest.raises(NextActionNotReadyError) as refused:
        priya.save_checkpoint(
            "x",
            {"text": "Send the file to Dana", "action_kind": "task", "task_id": ids[3]},
            plan_id=plan,
        )
    assert sorted(refused.value.unmet_dependencies) == sorted([ids[1], ids[2]])
    assert [
        c["checkpoint_id"] for c in priya.list_checkpoints(thread=plan)["checkpoints"]
    ] == [e1["checkpoint_id"]]

    # E4
    e4 = priya.save_checkpoint(
        "CSV writer done. Export run failed on 41 duplicate rows.",
        {
            "text": "Ask Dana whether the 41 duplicate March rows are dropped or kept",
            "action_kind": "ask",
        },
        plan_id=plan,
        blocker={
            "text": "Duplicates must be removed or kept, Dana has to decide",
            "waiting_on": "owner",
        },
        sources=[{"ref_type": "item", "ref": n1, "field": "blocker"}],
    )
    assert e4["supersedes"] == e1["checkpoint_id"]
    assert e4["next_action"]["ready_reason"] == "no_task"
    assert (
        "Blocker: Duplicates must be removed or kept, Dana has to decide (waiting on owner)"
        in e4["rendered"]
    )
    latest = priya.get_latest_checkpoint()
    assert (
        latest["state"] == "found"
        and latest["checkpoint"]["checkpoint_id"] == e4["checkpoint_id"]
    )
    assert priya.get_checkpoint(e4["checkpoint_id"])["progress"] == e4["progress"]
    history = priya.list_checkpoints(thread=plan)["checkpoints"]
    assert [c["checkpoint_id"] for c in history] == [
        e4["checkpoint_id"],
        e1["checkpoint_id"],
    ]

    # E6: another person, and Priya in her second workspace
    other = _client(stack, "other")
    assert other.get_latest_checkpoint() == {"state": "none", "checkpoint": None}
    with pytest.raises(CheckpointNotFoundError):
        other.get_checkpoint(e4["checkpoint_id"])
    assert _client(stack, "kestrel").get_latest_checkpoint() == {
        "state": "none",
        "checkpoint": None,
    }

    # E11
    assert _client(stack, "fresh").get_latest_checkpoint() == {
        "state": "none",
        "checkpoint": None,
    }

    # Errors from the real service keep their fields
    with pytest.raises(CheckpointInvalidError) as invalid:
        priya.list_checkpoints(limit=99)
    assert invalid.value.field == "limit"
    with pytest.raises(PlanNotFoundError):
        priya.save_checkpoint("x", ACTION, plan_id="plan_does_not_exist")
    assert issubclass(PlanNotFoundError, SmartMemoryClientError)


def test_checkpoint_errors_are_exported_from_the_package_root():
    import smartmemory_client
    from smartmemory_client import errors

    for name in (
        "CheckpointInvalidError",
        "CheckpointNotFoundError",
        "CheckpointsOffError",
        "NextActionNotReadyError",
        "PlanNotFoundError",
    ):
        assert getattr(smartmemory_client, name) is getattr(errors, name)
        assert name in smartmemory_client.__all__
