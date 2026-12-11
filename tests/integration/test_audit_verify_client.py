"""PLAT-AUDIT-VERIFY-MCP-1: `verify_audit_chain` through the Python client.

Request-shape tests run with no service (a recording transport). The real-use notes (V3, V5) run against a running
service on throwaway stores when ``SMARTMEMORY_SERVICE_URL`` is up and the test user's tenant is set to Enterprise,
the way ``test_audit_log_client.py`` sets plans. Made-up world: Nora, admin of her own workspace.
"""

import uuid

import httpx
import pytest

from smartmemory_client import SmartMemoryClient, SmartMemoryClientError
from smartmemory_client.audit_log import audit_error_code


def _client(handler):
    client = SmartMemoryClient(
        base_url="http://audit.invalid", token="k", workspace_id="ws-own"
    )
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    return client


def test_sends_item_mode_with_the_clients_workspace_and_nothing_wider():
    seen = []

    def handler(req):
        seen.append(req)
        return httpx.Response(
            200, json={"mode": "item", "item_id": "n1", "chain_verified": None}
        )

    body = _client(handler).verify_audit_chain("n1")
    req = seen[0]
    assert req.url.path == "/memory/audit/verify"
    assert dict(req.url.params) == {
        "item_id": "n1",
        "item_limit": "100",
        "item_offset": "0",
    }
    assert req.headers["X-Workspace-Id"] == "ws-own"
    assert body == {"mode": "item", "item_id": "n1", "chain_verified": None}


def test_workspace_mode_names_the_workspace_on_that_call_and_pages():
    seen = []

    def handler(req):
        seen.append(req)
        return httpx.Response(
            200,
            json={
                "mode": "workspace",
                "state": "stale",
                "items_checked": 5,
                "items_total": 9,
            },
        )

    client = _client(handler)
    body = client.verify_audit_chain(
        item_limit=5, item_offset=5, workspace_id="ws-named"
    )
    assert "item_id" not in seen[0].url.params
    assert seen[0].url.params["item_offset"] == "5"
    assert seen[0].headers["X-Workspace-Id"] == "ws-named"
    assert client.workspace_id == "ws-own"
    assert body["state"] == "stale"  # rendered as given, never recomputed


@pytest.mark.parametrize("blank", ["", "   "])
def test_a_blank_workspace_is_refused_before_any_request(blank):
    seen = []

    def handler(req):
        seen.append(req)
        return httpx.Response(200, json={"mode": "workspace", "state": "verified"})

    with pytest.raises(ValueError):
        _client(handler).verify_audit_chain(workspace_id=blank)
    assert seen == []


@pytest.mark.parametrize(
    "status,code",
    [(402, "enterprise_required"), (503, "chain_verification_unavailable")],
)
def test_a_refusal_raises_and_never_becomes_a_result(status, code):
    def handler(req):
        return httpx.Response(
            status,
            json={"detail": {"error": code, "upgrade_url": "https://x.invalid/up"}},
        )

    with pytest.raises(SmartMemoryClientError) as err:
        _client(handler).verify_audit_chain()
    assert err.value.status_code == status and audit_error_code(err.value) == code
    assert "upgrade_url" in str(err.value.detail) or status == 503


def test_real_use_v3_v5_workspace_and_item_against_the_service(service_url, test_user):
    """V3 equals the REST body; V5 `chain_verified` equals `explain()`. Skips visibly unless Enterprise."""
    from service_common.repositories.factories import create_auth_repository

    create_auth_repository().update_tenant(
        test_user["tenant_id"], {"subscription_tier": "enterprise"}, billing_write=True
    )
    with SmartMemoryClient(
        base_url=service_url,
        token=test_user["access_token"],
        workspace_id=test_user["workspace_id"],
    ) as c:
        item = c.add(
            f"Nora's verify note {uuid.uuid4().hex[:6]}",
            use_pipeline=False,
            embed=False,
        ).item_id
        try:
            via_sdk = c.verify_audit_chain()
            raw = c._request(
                "GET",
                "/memory/audit/verify",
                params={"item_limit": 100, "item_offset": 0},
            )
            assert via_sdk == raw  # the whole body: trust, counts and window included
            one = c.verify_audit_chain(item)
            explained = c.explain(item)
            assert one["chain_verified"] == explained["chain_verified"]
        finally:
            c.delete(item)
