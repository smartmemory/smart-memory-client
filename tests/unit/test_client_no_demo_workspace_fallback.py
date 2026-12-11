"""Wire-level workspace selection regressions for BUG-CLIENT-PY-DEFAULT-DEMO-WORKSPACE-1."""

import httpx
import pytest

from smartmemory_client import SmartMemoryClient


@pytest.mark.parametrize(
    "options,environment,expected",
    [
        ({}, {}, None),
        ({"workspace_id": "ws_a"}, {}, "ws_a"),
        ({}, {"SMARTMEMORY_WORKSPACE_ID": "ws_env"}, "ws_env"),
        ({}, {"SMARTMEMORY_TEAM_ID": "ws_legacy_env"}, "ws_legacy_env"),
        ({"team_id": "ws_legacy"}, {}, "ws_legacy"),
        (
            {"workspace_id": "ws_a", "team_id": "ws_legacy"},
            {"SMARTMEMORY_WORKSPACE_ID": "ws_env", "SMARTMEMORY_TEAM_ID": "ws_old"},
            "ws_a",
        ),
    ],
)
def test_scoped_requests_use_only_caller_workspace(
    monkeypatch, options, environment, expected
):
    """Removing omission handling or changing selection precedence breaks wire assertions."""
    for name in (
        "SMARTMEMORY_WORKSPACE_ID",
        "SMARTMEMORY_TEAM_ID",
        "SMARTMEMORY_TOKEN",
    ):
        monkeypatch.delenv(name, raising=False)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    requests = []

    def respond(request):
        requests.append(request)
        assert request.headers.get("X-Workspace-Id") == expected
        assert request.headers["Authorization"] == "Bearer sm_test_workspace_regression"
        if request.url.path.endswith("/ask/stream"):
            return httpx.Response(200, text='event: done\ndata: {"answer": "ok"}\n\n')
        if request.url.path.endswith("/search"):
            return httpx.Response(200, json={"results": [], "group_roots": {}})
        return httpx.Response(
            200, json={"id": "test_workspace_item", "status": "created"}
        )

    with SmartMemoryClient(
        "https://workspace-routing.invalid",
        api_key="sm_test_workspace_regression",
        **options,
    ) as client:
        client._client.close()
        client._client = httpx.Client(transport=httpx.MockTransport(respond))
        assert client.headers.get("X-Workspace-Id") == expected
        # Frozen notes 1 and 2: scoped read, plus write/search/stream paths.
        client.list_memories()
        client.add("test_workspace_note")
        assert client.search("test_workspace_query") == []
        assert list(client.ask_stream("test_workspace_question")) == [
            ("done", {"answer": "ok"})
        ]
        assert len(requests) == 4
        # Callers may clear an explicit selection and return to service-default routing.
        client.workspace_id = None
        expected = None
        assert "X-Workspace-Id" not in client.headers
        client.list_memories()
