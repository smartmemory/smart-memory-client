"""Unit tests for OKF bundle portability client methods."""

from datetime import date
from unittest.mock import MagicMock, patch

import httpx
import pytest

from smartmemory_client import SmartMemoryClient, SmartMemoryValidationError
from smartmemory_client.okf_filters import okf_filter_params


BASE_URL = "http://localhost:9001"
ARCHIVE = b"\x1f\x8bOKF bundle bytes"


def _client() -> SmartMemoryClient:
    return SmartMemoryClient(
        base_url=BASE_URL,
        token="test-token",
        workspace_id="workspace-1",
    )


def _response(*, content: bytes = b"", payload: dict | None = None) -> MagicMock:
    response = MagicMock()
    response.status_code = 200
    response.content = content
    response.json.return_value = payload or {}
    response.raise_for_status.return_value = None
    return response


@patch("httpx.Client.request")
def test_export_okf_returns_archive_bytes_with_workspace_auth(mock_request):
    mock_request.return_value = _response(content=ARCHIVE)

    client = _client()
    try:
        assert client.export_okf() == ARCHIVE

        method, url = mock_request.call_args.args
        assert method == "GET"
        assert url == f"{BASE_URL}/memory/okf/export"
        assert mock_request.call_args.kwargs["headers"] == {
            "Authorization": "Bearer test-token",
            "X-Workspace-Id": "workspace-1",
        }
    finally:
        client.close()


@patch("httpx.Client.request")
def test_import_okf_uploads_archive_as_multipart_with_workspace_auth(mock_request):
    result = {"imported": 3, "failed": 1, "workspace_id": "workspace-1"}
    mock_request.return_value = _response(payload=result)

    client = _client()
    try:
        assert client.import_okf(ARCHIVE) == result

        method, url = mock_request.call_args.args
        assert method == "POST"
        assert url == f"{BASE_URL}/memory/okf/import"
        assert mock_request.call_args.kwargs["headers"] == {
            "Authorization": "Bearer test-token",
            "X-Workspace-Id": "workspace-1",
        }
        assert mock_request.call_args.kwargs["files"] == {
            "file": (
                "smartmemory-okf-import.tar.gz",
                ARCHIVE,
                "application/gzip",
            )
        }
    finally:
        client.close()


@patch("httpx.Client.request")
def test_export_okf_without_vectors_sends_the_flag(mock_request):
    """BUG-OKF-IMPORT-SLOW-1: vectors=False asks for the smaller file; the default sends no flag."""
    mock_request.return_value = _response(content=ARCHIVE)

    client = _client()
    try:
        client.export_okf(vectors=False)
        assert mock_request.call_args.kwargs["params"] == {"vectors": "false"}
        client.export_okf()
        assert mock_request.call_args.kwargs["params"] is None
    finally:
        client.close()


@patch("httpx.Client.request")
def test_background_import_and_job_status(mock_request):
    """BUG-OKF-IMPORT-SLOW-1: background=True sends the flag; okf_import_job reads the run."""
    started = {
        "run_id": "okf-import-1",
        "status": "queued",
        "total": 240,
        "deadline_at": 1.0,
    }
    mock_request.return_value = _response(payload=started)

    client = _client()
    try:
        assert client.import_okf(ARCHIVE, background=True) == started
        assert mock_request.call_args.kwargs["params"] == {"background": "true"}

        state = {
            "run_id": "okf-import-1",
            "status": "completed",
            "done": 240,
            "total": 240,
            "result": {},
        }
        mock_request.return_value = _response(payload=state)
        assert client.okf_import_job("okf-import-1") == state
        method, url = mock_request.call_args.args
        assert (method, url) == ("GET", f"{BASE_URL}/memory/okf/jobs/okf-import-1")
    finally:
        client.close()


@patch("httpx.Client.request")
def test_import_okf_carry_loosened_settings_sends_the_flag(mock_request):
    """IMPORT-CARRY-LOOSENED-SETTINGS-1: the flag is sent only when asked, alongside background."""
    mock_request.return_value = _response(payload={"imported": 0})

    client = _client()
    try:
        client.import_okf(ARCHIVE, carry_loosened_settings=True)
        assert mock_request.call_args.kwargs["params"] == {
            "carry_loosened_settings": "true"
        }
        client.import_okf(ARCHIVE, background=True, carry_loosened_settings=True)
        assert mock_request.call_args.kwargs["params"] == {
            "background": "true",
            "carry_loosened_settings": "true",
        }
        client.import_okf(ARCHIVE)
        assert mock_request.call_args.kwargs["params"] is None
    finally:
        client.close()


@patch("httpx.Client.request")
def test_import_okf_restore_deleted_sends_the_flag(mock_request):
    """BUG-SERVICE-IMPORT-BRINGS-BACK-DELETED-1: deleted notes come back only when asked."""
    mock_request.return_value = _response(payload={"imported": 0})

    client = _client()
    try:
        client.import_okf(ARCHIVE, restore_deleted=True)
        assert mock_request.call_args.kwargs["params"] == {"restore_deleted": "true"}
        client.import_okf(ARCHIVE, background=True, restore_deleted=True)
        assert mock_request.call_args.kwargs["params"] == {
            "background": "true",
            "restore_deleted": "true",
        }
        client.import_okf(ARCHIVE, restore_deleted=False)
        assert mock_request.call_args.kwargs["params"] is None
    finally:
        client.close()


FILTERS = {
    "kinds": ["decision", "semantic"],
    "from_date": date(2026, 11, 1),
    "to_date": "2026-11-30",
    "tags": "red",
    "leave_out": ["graph", "ontology"],
}
FILTER_PARAMS = {
    "kinds": ["decision", "semantic"],
    "from_date": "2026-11-01",
    "to_date": "2026-11-30",
    "tags": "red",
    "leave_out": "graph,ontology",
}


@patch("httpx.Client.request")
def test_export_and_import_send_the_same_filters(mock_request):
    """EXPORT-IMPORT-FILTERS-1: one filter object for both directions, beside each call's own options."""
    mock_request.return_value = _response(content=ARCHIVE, payload={"imported": 1})

    client = _client()
    try:
        client.export_okf(vectors=False, filters=FILTERS)
        sent = mock_request.call_args.kwargs["params"]
        assert sent == {**FILTER_PARAMS, "vectors": "false"}
        client.import_okf(ARCHIVE, background=True, filters=FILTERS)
        sent = mock_request.call_args.kwargs["params"]
        assert sent == {**FILTER_PARAMS, "background": "true"}
        client.export_okf(filters={"tags": None})
        assert mock_request.call_args.kwargs["params"] is None
    finally:
        client.close()


def test_a_list_goes_out_as_a_repeated_parameter():
    params = okf_filter_params({"tags": ["a,b", "c"]})
    assert str(httpx.QueryParams(params)) == "tags=a%2Cb&tags=c"


@patch("httpx.Client.request")
def test_an_empty_filter_list_is_refused_not_sent_as_the_full_copy(mock_request):
    client = _client()
    try:
        with pytest.raises(ValueError, match="tags"):
            client.export_okf(filters={"tags": []})
        with pytest.raises(ValueError, match="note_ids"):
            client.import_okf(ARCHIVE, filters={"note_ids": []})
    finally:
        client.close()
    mock_request.assert_not_called()


@patch("httpx.Client.request")
def test_an_unknown_filter_name_reaches_the_server_and_its_422_is_raised(mock_request):
    request = httpx.Request("GET", f"{BASE_URL}/memory/okf/export")
    detail = {"error_type": "unknown_option", "unknown": ["kindz"]}
    mock_request.return_value = httpx.Response(
        422, json={"detail": detail}, request=request
    )

    client = _client()
    try:
        with pytest.raises(SmartMemoryValidationError):
            client.export_okf(filters={"kindz": "decision"})
    finally:
        client.close()
    assert mock_request.call_args.kwargs["params"] == {"kindz": "decision"}
