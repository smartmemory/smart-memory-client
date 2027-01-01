"""Places to run the expectations on.

Lite runs in a temporary folder and is skipped when the ``lite`` extra is not installed. Hosted runs only when asked
for, on a service of this computer, in workspaces made for the run and removed by id afterwards:

    SMARTMEMORY_ADAPTER_HOSTED=http://localhost:9001 SMARTMEMORY_ADAPTER_KEY=... SMARTMEMORY_ADAPTER_TOKEN=... \
        pytest tests/adapters

The key needs read:memories, write:memories and delete:memories. The token is a session of the same person. It makes
and removes the workspaces, because an API key may not remove one.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import threading
import uuid
from collections.abc import Callable, Iterator
from urllib.parse import urlsplit

import httpx
import pytest

from smartmemory_client import SmartMemoryClient
from tests.adapters.expectations import ALICE, BOB, Target

HOSTED, HOSTED_KEY = "SMARTMEMORY_ADAPTER_HOSTED", "SMARTMEMORY_ADAPTER_KEY"
HOSTED_TOKEN = "SMARTMEMORY_ADAPTER_TOKEN"


@pytest.fixture(autouse=True)
def no_key_from_outside(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "API_KEY",
        "TOKEN",
        "WORKSPACE_ID",
        "TEAM_ID",
        "CLIENT_HOST",
        "SERVER_HOST",
        "SERVER_PORT",
    ):
        monkeypatch.delenv(f"SMARTMEMORY_{name}", raising=False)


def _lite_target(folder: str) -> Target:
    for package in ("smartmemory", "en_core_web_sm"):
        if importlib.util.find_spec(package) is None:
            pytest.skip(f"Lite is not installed here ({package})")
    return Target("lite", folder=folder)


@pytest.fixture
def lite(tmp_path) -> Target:
    return _lite_target(str(tmp_path / "memory"))


@pytest.fixture
def new_workspace(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[[], str]]:
    """Makes workspaces on the local service, and removes each one by id at the end."""
    base_url, key, token = (
        os.getenv(name) for name in (HOSTED, HOSTED_KEY, HOSTED_TOKEN)
    )
    if not base_url or not key or not token:
        pytest.skip(f"hosted runs only with {HOSTED}, {HOSTED_KEY} and {HOSTED_TOKEN}")
    if urlsplit(base_url).hostname not in ("localhost", "127.0.0.1"):
        pytest.fail("the hosted run is for a service on this computer only")
    monkeypatch.setenv("SMARTMEMORY_API_KEY", key)
    client, made = SmartMemoryClient(base_url=base_url, token=token), []

    def make() -> str:
        made.append(
            client.create_workspace(f"adapter test {uuid.uuid4().hex[:8]}")[
                "workspace_id"
            ]
        )
        return made[-1]

    yield make
    for workspace in made:
        client.delete_workspace(workspace)
    client.close()


@pytest.fixture
def hosted(new_workspace: Callable[[], str]) -> Target:
    return Target(
        "hosted",
        base_url=os.environ[HOSTED],
        workspaces={ALICE: new_workspace(), BOB: new_workspace()},
    )


@pytest.fixture(params=["lite", "hosted"])
def target(request: pytest.FixtureRequest) -> Target:
    """Each test with this runs twice: in Lite and, when asked for, in hosted."""
    return request.getfixturevalue(request.param)


class FakeService:
    """The few routes the adapters use, kept in memory. It searches by shared words."""

    def __init__(self) -> None:
        self.items: dict[str, dict] = {}
        self.calls: list[str] = []
        self.coverage: dict = {}
        self.held = False
        self.status = 0
        self.skipped: dict[str, int] = {}
        self.after_add: Callable[[dict], None] | None = None
        self._lock = threading.Lock()

    def put(self, workspace: str, text: str, **metadata: str) -> str:
        """Store an item directly, as another program would."""
        item_id = uuid.uuid4().hex
        self.items[item_id] = {
            "item_id": item_id,
            "content": text,
            "metadata": metadata,
            "workspace": workspace,
        }
        return item_id

    def handle(self, request: httpx.Request) -> httpx.Response:
        with self._lock:
            self.calls.append(f"{request.method} {request.url.path}")
            if self.status:
                return httpx.Response(
                    self.status, json={"detail": "I live in Oslo. sk_secret"}
                )
            workspace = request.headers.get("X-Workspace-Id", "")
            own = [
                item for item in self.items.values() if item["workspace"] == workspace
            ]
            body = json.loads(request.content or b"{}")
            return self._route(request, workspace, own, body)

    def _route(
        self, request: httpx.Request, workspace: str, own: list[dict], body: dict
    ) -> httpx.Response:
        path = request.url.path
        if path == "/memory/add":
            item_id = self.put(workspace, body["content"], **body["metadata"])
            if self.after_add:
                self.after_add(self.items[item_id])
            return httpx.Response(200, json={"id": item_id, "status": "created"})
        if path == "/memory/list":
            return self._list(request.url.params, own)
        if path == "/memory/search":
            words = set(re.findall(r"\w+", body["query"].lower()))
            found = [
                i for i in own if words & set(re.findall(r"\w+", i["content"].lower()))
            ][: body["top_k"]]
            return httpx.Response(
                200, json={"results": found, "coverage": self.coverage}
            )
        item = next((i for i in own if i["item_id"] == path.rsplit("/", 1)[-1]), None)
        if item is None:
            return httpx.Response(404, json={"detail": "not found"})
        return self._one(request.method, item, body)

    def _list(self, params: httpx.QueryParams, own: list[dict]) -> httpx.Response:
        rows = [
            i
            for i in own
            if i["metadata"].get(params["metadata_key"]) == params["metadata_value"]
        ]
        start = int(params["offset"])
        page = {"items": rows[start : start + int(params["limit"])], "total": len(rows)}
        counts = {"skipped_rows": 0, "unattributable_skipped_rows": 0, **self.skipped}
        return httpx.Response(200, json={**page, **counts})

    def _one(self, method: str, item: dict, body: dict) -> httpx.Response:
        if method == "DELETE":
            del self.items[item["item_id"]]
        elif method == "PATCH" and self.held:
            return httpx.Response(
                200,
                json={
                    "status": "held_for_review",
                    "review_id": "r",
                    "item_id": item["item_id"],
                },
            )
        elif method == "PATCH":
            item["content"] = body["content"]
            item["metadata"].update(body["metadata"])
        return httpx.Response(200, json=item)


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> FakeService:
    """A fake hosted service. Every client made in the test talks to it and to nothing else."""
    fake, start = FakeService(), SmartMemoryClient.__init__

    def init(self: SmartMemoryClient, *args: object, **kwargs: object) -> None:
        start(self, *args, **kwargs)
        hooks = self._client.event_hooks
        self._client.close()
        self._client = httpx.Client(
            transport=httpx.MockTransport(fake.handle), event_hooks=hooks
        )

    monkeypatch.setattr(SmartMemoryClient, "__init__", init)
    return fake
