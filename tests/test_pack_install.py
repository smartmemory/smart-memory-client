"""ONTO-PACKS-INSTALL-1: Python client binding for the hosted pack install and list routes.

Contract: smart-memory-docs/docs/features/ONTO-PACKS-INSTALL-1/install-contract.json.
"""

import json
from unittest.mock import MagicMock, patch

import httpx
import pytest

from smartmemory_client.client import (
    SmartMemoryClient,
    SmartMemoryNotFoundError,
    SmartMemoryPermissionError,
    SmartMemoryServerError,
    SmartMemoryValidationError,
)

BASE_URL = "http://localhost:9001"
PACK = {
    "format": "smartmemory-pack/1",
    "pack_id": "trial-logistics",
    "pack_version": "1.0.0",
}
INSTALLED = {
    "status": "installed",
    "pack_id": "trial-logistics",
    "pack_version": "1.0.0",
    "fingerprint": "sha256:abc",
    "types": ["Site", "SiteVisit"],
    "relations": ["HOSTS", "HOSTED_AT"],
    "kit": {"state": "off", "skills": [], "prompts": [], "views": []},
    "message": "installed",
}


@pytest.fixture
def client() -> SmartMemoryClient:
    return SmartMemoryClient(
        base_url=BASE_URL, api_key="test-token", workspace_id="ws-acme"
    )


def _response(status: int, json_data=None) -> MagicMock:
    r = MagicMock(spec=httpx.Response)
    r.status_code = status
    r.text = json.dumps(json_data) if json_data is not None else ""
    if status >= 400:
        r.raise_for_status.side_effect = httpx.HTTPStatusError(
            message=f"{status} Error", request=MagicMock(spec=httpx.Request), response=r
        )
    else:
        r.raise_for_status.return_value = None
    r.json.return_value = json_data if json_data is not None else {}
    return r


@patch("httpx.Client.request")
def test_install_sends_pack_and_dry_run_only_by_default(mock_request, client):
    mock_request.return_value = _response(200, INSTALLED)
    assert client.install_pack(PACK) == INSTALLED
    assert mock_request.call_args.args == (
        "POST",
        f"{BASE_URL}/memory/ontology/packs/install",
    )
    assert mock_request.call_args.kwargs["json"] == {"pack": PACK, "dry_run": False}
    assert mock_request.call_args.kwargs["headers"]["X-Workspace-Id"] == "ws-acme"


@patch("httpx.Client.request")
def test_preview_and_expected_pair_are_sent(mock_request, client):
    mock_request.return_value = _response(200, {**INSTALLED, "status": "dry_run"})
    out = client.install_pack(
        PACK,
        dry_run=True,
        expected_pack_id="trial-logistics",
        expected_pack_version="1.0.0",
    )
    assert out["status"] == "dry_run"
    assert mock_request.call_args.kwargs["json"] == {
        "pack": PACK,
        "dry_run": True,
        "expected_pack_id": "trial-logistics",
        "expected_pack_version": "1.0.0",
    }


@patch("httpx.Client.request")
def test_packs_beneath_and_previewed_plan_are_sent_only_when_given(
    mock_request, client
):
    """PACKS-BUILDS-ON-1."""
    mock_request.return_value = _response(200, INSTALLED)
    work, plan = {**PACK, "pack_id": "work"}, "sha256:" + "a" * 64
    client.install_pack(PACK, bundle=[work], expected_plan=plan)
    assert mock_request.call_args.kwargs["json"] == {
        "pack": PACK,
        "dry_run": False,
        "bundle": [work],
        "expected_plan": plan,
    }
    client.install_pack(PACK, bundle=[])
    assert mock_request.call_args.kwargs["json"] == {
        "pack": PACK,
        "dry_run": False,
        "bundle": [],
    }


@patch("httpx.Client.request")
def test_half_pair_is_passed_through_for_the_service_to_refuse(mock_request, client):
    body = {"detail": {"code": "partial_expected", "reasons": ["give both or neither"]}}
    mock_request.return_value = _response(400, body)
    with pytest.raises(SmartMemoryValidationError) as err:
        client.install_pack(PACK, expected_pack_id="trial-logistics")
    assert mock_request.call_args.kwargs["json"] == {
        "pack": PACK,
        "dry_run": False,
        "expected_pack_id": "trial-logistics",
    }
    assert json.loads(err.value.detail)["detail"]["code"] == "partial_expected"


@pytest.mark.parametrize(
    "status,code,exc",
    [
        (403, "not_admin", SmartMemoryPermissionError),
        (409, "version_conflict", SmartMemoryValidationError),
        (400, "seed_not_installable", SmartMemoryValidationError),
        (404, None, SmartMemoryNotFoundError),
    ],
)
@patch("httpx.Client.request")
def test_refusals_raise_typed_errors_with_the_code(
    mock_request, status, code, exc, client
):
    body = (
        {"detail": {"code": code, "reasons": ["r"]}}
        if code
        else {"detail": "Not Found"}
    )
    mock_request.return_value = _response(status, body)
    with pytest.raises(exc) as err:
        client.install_pack(PACK)
    assert err.value.status_code == status
    if code:
        assert json.loads(err.value.detail)["detail"]["code"] == code


@patch("httpx.Client.request")
def test_list_installed_packs(mock_request, client):
    listing = {
        "items": [
            {
                "pack_id": "trial-logistics",
                "pack_version": "1.0.0",
                "fingerprint": "sha256:abc",
                "installed_by": "u1",
                "installed_at": "2026-12-15T00:00:00Z",
                "kit": None,
            }
        ]
    }
    mock_request.return_value = _response(200, listing)
    assert client.list_installed_packs() == listing
    assert mock_request.call_args.args == ("GET", f"{BASE_URL}/memory/ontology/packs")


@patch("httpx.Client.request")
def test_view_only_caller_gets_the_early_plain_403(mock_request, client):
    """A view-only caller is refused by the workspace permission check before the installer (fix r1, L3)."""
    early = {"detail": "Access denied: insufficient workspace permissions"}
    mock_request.return_value = _response(403, early)
    with pytest.raises(SmartMemoryPermissionError) as err:
        client.install_pack(PACK, dry_run=True)
    assert err.value.status_code == 403
    assert json.loads(err.value.detail)["detail"] == early["detail"]


@patch("httpx.Client.request")
def test_legacy_listing_with_null_installed_by_and_at(mock_request, client):
    listing = {
        "items": [
            {
                "pack_id": "old",
                "pack_version": "0.1.0",
                "fingerprint": None,
                "installed_by": None,
                "installed_at": None,
                "kit": None,
            }
        ]
    }
    mock_request.return_value = _response(200, listing)
    assert client.list_installed_packs() == listing


@patch("httpx.Client.request")
def test_install_server_error(mock_request, client):
    mock_request.return_value = _response(500, {"detail": "boom"})
    with pytest.raises(SmartMemoryServerError):
        client.install_pack(PACK)
