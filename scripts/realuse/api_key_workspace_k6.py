"""SVC-API-KEY-WORKSPACE-1, note K6 (Python half): one ``create_api_key`` call makes a workspace-bound key and
``list_api_keys`` reads the workspace back.

Frozen notes: ``smart-memory-ops/units/SVC-API-KEY-WORKSPACE-1/real-use-notes.md``. ``KEY_REALUSE_FILE`` names a JSON file
the run's driver writes: ``{"url", "workspace", "token"}`` for a signed-in person on a local service with throwaway
stores (never the shared 9010/9012/9013). Without it the check skips with a visible reason. It is a real-use check run by that driver by path (pytest scripts/realuse/api_key_workspace_k6.py), not part of the collected suite.
"""

import json
import os
import uuid

import pytest

from smartmemory_client import SmartMemoryClient

FILE = os.environ.get("KEY_REALUSE_FILE")

pytestmark = pytest.mark.skipif(
    not FILE, reason="API key workspace note K6 skipped: KEY_REALUSE_FILE is not set"
)


def test_one_call_binds_the_key_and_the_list_reads_it_back():
    with open(FILE) as handle:
        fx = json.load(handle)
    client = SmartMemoryClient(
        base_url=fx["url"], token=fx["token"], workspace_id=fx["workspace"]
    )
    name = f"Research ingest {uuid.uuid4().hex[:8]}"
    made = client.create_api_key(name, ["read:memories"], workspace_id=fx["workspace"])
    assert made["key"].startswith("sm_")
    plain_id = None
    try:
        row = next(r for r in client.list_api_keys() if r["key_id"] == made["key_id"])
        assert row["workspace_id"] == fx["workspace"]
        assert "key" not in row
        plain = client.create_api_key(f"{name} unbound", ["read:memories"])
        plain_id = plain["key_id"]
        plain_row = next(r for r in client.list_api_keys() if r["key_id"] == plain_id)
        assert plain_row["workspace_id"] is None
    finally:
        client.revoke_api_key(made["key_id"])
        if plain_id:
            client.revoke_api_key(plain_id)
