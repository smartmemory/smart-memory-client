"""AUDIT-LOG-SDK-1: list and export audit events through the Python client against a running service.

Real back ends only: the service at ``SMARTMEMORY_SERVICE_URL`` runs on throwaway Postgres, Redis, Mongo and FalkorDB
with the audit log's hooks and loops started (the hosted Postgres spine), the way the service's own real-use notes do.
The plan of the test user's tenant is set on the tenant document, as the service's notes do (Clerk is never called).

Made-up world: Nora (admin of her own workspace) records two memories; Ben is a plain member of it.
"""

import time
import uuid

import pytest

from smartmemory_client import (
    SmartMemoryClient,
    SmartMemoryClientError,
    SmartMemoryNotFoundError,
    SmartMemoryPermissionError,
    SmartMemoryValidationError,
)
from smartmemory_client.audit_log import audit_error_code

WAIT_S = 30.0


def _set_plan(tenant_id: str, tier: str) -> None:
    from service_common.repositories.factories import create_auth_repository

    assert create_auth_repository().update_tenant(
        tenant_id, {"subscription_tier": tier}, billing_write=True
    )


def _wait_events(client, ws: str, count: int, **kw) -> dict:
    deadline = time.monotonic() + WAIT_S
    while True:
        page = client.list_audit_events(ws, **kw)
        if len(page["events"]) >= count or time.monotonic() > deadline:
            return page
        time.sleep(0.5)


@pytest.fixture(scope="class")
def nora(service_url, test_user):
    with SmartMemoryClient(
        base_url=service_url,
        token=test_user["access_token"],
        workspace_id=test_user["workspace_id"],
    ) as client:
        yield client


@pytest.fixture(scope="class")
def ben(service_url, test_user):
    """A member (not an admin) of Nora's workspace, written the way the workflow notes write members."""
    from service_common.auth.jwt_singleton import get_jwt_manager
    from service_common.repositories.clients.mongodb import get_mongo_db
    from service_common.testing.agent_key_ceiling_rows import _membership, user_document

    db = get_mongo_db()
    tenant, ws = test_user["tenant_id"], test_user["workspace_id"]
    uid = f"audit_ben_{uuid.uuid4().hex[:8]}"
    try:
        db.users.insert_one(user_document(uid, tenant, "human"))
        _membership(db, ws, tenant, uid, role="member", permissions=["read", "write"])
        token = get_jwt_manager().create_access_token(
            user_id=uid, tenant_id=tenant, roles=["user"]
        )
        with SmartMemoryClient(
            base_url=service_url, token=token, workspace_id=ws
        ) as client:
            yield client
    finally:
        db.users.delete_many({"_id": uid})
        db.team_memberships.delete_many({"user_id": uid})
        db.client.close()


@pytest.fixture(scope="class")
def world(nora, test_user):
    """Team plan, two memories recorded, delivered to the log."""
    _set_plan(test_user["tenant_id"], "team")
    ids = [
        nora.add(
            f"Nora's audit note {n} {uuid.uuid4().hex[:6]}",
            use_pipeline=False,
            embed=False,
        ).item_id
        for n in (1, 2)
    ]
    page = _wait_events(nora, test_user["workspace_id"], 2)
    assert len(page["events"]) >= 2, page
    yield {
        "ids": ids,
        "ws": test_user["workspace_id"],
        "tenant": test_user["tenant_id"],
    }
    for item_id in ids:
        try:
            nora.delete(item_id)
        except SmartMemoryNotFoundError:
            pass


class TestAuditLogClient:
    def test_list_returns_the_recorded_creates_newest_first(self, nora, world):
        page = nora.list_audit_events(world["ws"])
        assert page["workspace_id"] == world["ws"]
        creates = [e for e in page["events"] if e["kind"] == "memory.create"]
        assert {i for e in creates for i in e["target_ids"]} >= set(world["ids"])
        stamps = [e["occurred_at"] for e in page["events"]]
        assert stamps == sorted(stamps, reverse=True)
        assert page["retention_days"] and "recording_since" in page

    def test_filters_and_cursor_reach_the_service(self, nora, world):
        only = nora.list_audit_events(world["ws"], kinds=["memory.create"], result="ok")
        assert only["events"] and {e["kind"] for e in only["events"]} == {
            "memory.create"
        }
        assert not nora.list_audit_events(world["ws"], kinds=["decision."])["events"]
        first = nora.list_audit_events(world["ws"], kinds=["memory.create"], limit=1)
        assert len(first["events"]) == 1 and first["next_cursor"]
        second = nora.list_audit_events(
            world["ws"], kinds=["memory.create"], limit=1, cursor=first["next_cursor"]
        )
        assert second["events"][0]["event_id"] != first["events"][0]["event_id"]

    def test_bad_query_is_the_documented_422_not_an_empty_list(self, nora, world):
        with pytest.raises(SmartMemoryValidationError) as err:
            nora.list_audit_events(world["ws"], limit=5000)
        assert (
            err.value.status_code == 422
            and audit_error_code(err.value) == "audit_query_invalid"
        )

    def test_a_workspace_the_caller_is_not_in_is_a_404(self, nora, world):
        with pytest.raises(SmartMemoryNotFoundError) as err:
            nora.list_audit_events("ws-" + uuid.uuid4().hex)
        assert audit_error_code(err.value) == "workspace_not_found"
        assert (
            nora.workspace_id == world["ws"]
        )  # the client's own workspace is untouched

    def test_a_member_who_is_not_an_admin_is_a_403(self, ben, world):
        with pytest.raises(SmartMemoryPermissionError) as err:
            ben.list_audit_events(world["ws"])
        assert (
            err.value.status_code == 403
            and audit_error_code(err.value) == "audit_log_admin_only"
        )

    def test_team_export_is_a_402_and_writes_no_file(self, nora, world, tmp_path):
        dest = tmp_path / "audit.jsonl"
        window = {"since": "2020-01-01T00:00:00Z", "until": "2020-06-01T00:00:00Z"}
        with pytest.raises(SmartMemoryClientError) as err:
            nora.export_audit_events(world["ws"], dest=dest, **window)
        assert err.value.status_code == 402
        assert audit_error_code(err.value) == "audit_export_enterprise_only"
        assert "upgrade_url" in err.value.detail
        assert not dest.exists()

    def test_free_plan_list_is_a_402(self, nora, world):
        _set_plan(world["tenant"], "free")
        try:
            with pytest.raises(SmartMemoryClientError) as err:
                nora.list_audit_events(world["ws"])
            assert err.value.status_code == 402
            assert audit_error_code(err.value) == "audit_log_plan_required"
        finally:
            _set_plan(world["tenant"], "team")

    def test_enterprise_export_equals_the_list_oldest_first(
        self, nora, world, tmp_path
    ):
        import json
        from datetime import datetime, timedelta, timezone

        _set_plan(world["tenant"], "enterprise")
        try:
            now = datetime.now(timezone.utc)
            window = {
                "since": now - timedelta(days=1),
                "until": now + timedelta(minutes=1),
            }
            listed = nora.list_audit_events(world["ws"], **window, limit=200)["events"]
            dest = nora.export_audit_events(
                world["ws"], dest=tmp_path / "a.jsonl", **window
            )
            exported = [json.loads(x) for x in dest.read_text().splitlines()]
            assert [e["event_id"] for e in exported] == [
                e["event_id"] for e in reversed(listed)
            ]
            streamed = list(
                nora.export_audit_events(world["ws"], format="csv", **window)
            )
            assert streamed[0].startswith("event_id") or "event_id" in streamed[0]
            assert len(streamed) == len(listed) + 1  # header plus one line per row
        finally:
            _set_plan(world["tenant"], "team")

    def test_export_window_over_a_year_is_a_422(self, nora, world):
        _set_plan(world["tenant"], "enterprise")
        try:
            with pytest.raises(SmartMemoryValidationError) as err:
                nora.export_audit_events(
                    world["ws"],
                    since="2024-01-01T00:00:00Z",
                    until="2026-01-01T00:00:00Z",
                )
            assert audit_error_code(err.value) == "audit_query_invalid"
        finally:
            _set_plan(world["tenant"], "team")
