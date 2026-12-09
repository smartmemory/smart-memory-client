"""Each prepared public wait still deferred to its owner unit runs against the public helpers.

Kept from the retired save-then-read census (TEST-MCP-CLIENT-BOARD-TRIAGE-1 fix r1, review r1 M2): the census
tooling is gone, but the prepared expressions it held are still the planned waits for the deferred units, so each
one keeps its check. Body unchanged from ``tests/test_save_then_read_census.py``
``test_each_prepared_wait_refuses_a_readable_row_until_the_sdk_carries_its_status``; the rows now live in
``tests/data/prepared_waits.json``.
"""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.public_wait import (
    PublicWaitStatusUnobservable,
    await_public,
    observe_get,
    observe_search,
)

FIXTURE = Path(__file__).resolve().parent / "data" / "prepared_waits.json"


def test_the_deferred_rows_are_present():
    rows = json.loads(FIXTURE.read_text())["deferred"]
    assert rows and all(
        r["key"] and r["owner"] and r["where"] and r["prepared"] for r in rows
    )


def test_each_prepared_wait_refuses_a_readable_row_until_the_sdk_carries_its_status():
    """C49-SDK-STATUS-1: the SDK drops read_status, so a readable row is status_unobservable, never reached."""
    item = SimpleNamespace(item_id="m-1")
    client = SimpleNamespace(
        get=lambda item_id: item, search=lambda query, **kwargs: [item]
    )
    names = {
        "client": client,
        "item_id": "m-1",
        "semantic_id": "m-1",
        "unique_id": "q",
        "tag": "t",
    }
    names |= {"self": SimpleNamespace(target_id="m-1", note2_id="m-1")}
    names |= {
        "await_public": await_public,
        "observe_get": observe_get,
        "observe_search": observe_search,
    }
    for item_row in json.loads(FIXTURE.read_text())["deferred"]:
        with pytest.raises(PublicWaitStatusUnobservable, match="C49-SDK-STATUS-1"):
            eval(
                item_row["prepared"], dict(names)
            )  # the prepared text is data we authored, run it once
