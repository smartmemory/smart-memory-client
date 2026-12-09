"""INGEST-BG-SDK-1: the Python client against a real service with the background save default (frozen note B8).

Frozen notes: ops ``units/INGEST-HOSTED-BACKGROUND-DEFAULT-1/real-use-notes.md`` (B8: the same text through the
client ``ingest(..., wait="extracted")``, and ``add`` then ``await_receipt``; both reach the extracted stage, no
timeout, no 404).

Needs a local stack (service plus extract reader) on throwaway containers, never a shared or production host:

    INGEST_BG_SDK_BASE=http://127.0.0.1:<port> INGEST_BG_SDK_USER=<user> INGEST_BG_SDK_WORKSPACE=<workspace> \
        pytest tests/test_ingest_bg_client.py

The dev bypass token ``dev-bypass-<user>`` needs the user, tenant and workspace rows to exist on the stack. With
``INGEST_BG_SDK_BASE`` unset the real-stack tests skip; the validation tests (no request is sent) always run.
"""

import os
import time
import uuid
from urllib.parse import urlparse

import pytest

from smartmemory_client import SmartMemoryClient
from smartmemory_client.errors import (
    SmartMemoryNotFoundError,
    SmartMemoryValidationError,
)

BASE = os.getenv("INGEST_BG_SDK_BASE")
USER = os.getenv("INGEST_BG_SDK_USER")
WORKSPACE = os.getenv("INGEST_BG_SDK_WORKSPACE")

#: B7/B8 text, made unique per run so the extraction cache never answers it.
DECISION = (
    "We decided to keep invoices in Postgres and drop the Redis cache for them, because the cache served "
    "stale totals twice. Ref {ref}."
)

requires_stack = pytest.mark.skipif(
    not (BASE and USER and WORKSPACE),
    reason="INGEST_BG_SDK_BASE, INGEST_BG_SDK_USER and INGEST_BG_SDK_WORKSPACE name the local stack",
)


def _local(base):
    host = urlparse(base).hostname
    assert host in ("127.0.0.1", "localhost"), f"local stack only, got {base}"


@pytest.fixture
def client():
    _local(BASE)
    with SmartMemoryClient(
        base_url=BASE, token=f"dev-bypass-{USER}", workspace_id=WORKSPACE
    ) as c:
        yield c


@pytest.fixture
def saved(client):
    ids = []
    yield ids
    for item_id in ids:
        try:
            client.delete(item_id)
        except Exception:  # noqa: BLE001 - cleanup must not hide the test's own failure
            pass


def _text():
    return DECISION.format(ref=uuid.uuid4().hex[:8])


# ── validation: refused before any request ──────────────────────────────────────────────────────────────────


def test_wait_value_is_checked_before_a_request():
    c = SmartMemoryClient(base_url="http://127.0.0.1:1", token="x")
    for call in (
        lambda: c.add("a note", wait="done"),
        lambda: c.ingest("a note", wait="done"),
    ):
        with pytest.raises(
            SmartMemoryValidationError, match="wait must be 'stored' or 'extracted'"
        ):
            call()


def test_wait_extracted_without_analysis_is_refused_before_a_request():
    """G98: a save that skips analysis has no model read to wait for."""
    c = SmartMemoryClient(base_url="http://127.0.0.1:1", token="x")
    with pytest.raises(SmartMemoryValidationError, match="use_pipeline"):
        c.add("a note", use_pipeline=False, wait="extracted")


# ── B8 on the real stack ───────────────────────────────────────────────────────────────────────────────────


@requires_stack
def test_add_default_returns_stored_and_await_reaches_extracted(client, saved):
    receipt = client.add(_text())
    saved.append(receipt.item_id)
    assert receipt.processing_stage == "stored" and not receipt.terminal
    assert receipt.status_url and receipt.run_id

    done = client.await_receipt(receipt, timeout=120, target="extracted")
    assert not done.client_timed_out
    assert done.processing_stage == "extracted" and done.terminal


@requires_stack
def test_ingest_wait_extracted_returns_the_extracted_stage(client, saved):
    receipt = client.ingest(_text(), wait="extracted")
    saved.append(receipt.item_id)
    assert receipt.processing_stage == "extracted" and receipt.terminal
    # awaiting an already finished receipt returns at once and does not 404
    start = time.monotonic()
    again = client.await_receipt(receipt, timeout=30)
    assert again.processing_stage == "extracted" and time.monotonic() - start < 5


@requires_stack
def test_add_wait_extracted_holds_until_the_reader_is_done(client, saved):
    receipt = client.add(_text(), wait="extracted")
    saved.append(receipt.item_id)
    assert receipt.processing_stage == "extracted" and receipt.terminal


@requires_stack
def test_ingest_default_then_await_reaches_extracted(client, saved):
    receipt = client.ingest(_text())
    saved.append(receipt.item_id)
    assert receipt.processing_stage in ("stored", "extracted")
    done = client.await_receipt(receipt, timeout=120, target="extracted")
    assert not done.client_timed_out and done.processing_stage == "extracted"


@requires_stack
def test_explicit_wait_stored_returns_without_the_model_read(client, saved):
    receipt = client.add(_text(), wait="stored")
    saved.append(receipt.item_id)
    assert receipt.processing_stage == "stored"
    done = client.await_receipt(receipt, timeout=120, target="extracted")
    assert done.processing_stage == "extracted"


@requires_stack
def test_unknown_run_id_is_a_404_not_a_hang(client):
    """B12 shape for the client: a status handle that is not this caller's own answers 404, and the read raises it."""
    with pytest.raises(SmartMemoryNotFoundError):
        client._request("GET", f"/memory/status/run_{uuid.uuid4().hex}", params={})
