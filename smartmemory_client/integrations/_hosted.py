"""Hosted: one workspace per person, found by the app. The adapter never makes a workspace by itself."""

from __future__ import annotations

import hashlib
import os
import threading
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from typing import Any

from smartmemory_client.client import SmartMemoryClient, is_held_for_review
from smartmemory_client.errors import SmartMemoryNotFoundError
from smartmemory_client.integrations._errors import (
    EditHeldError,
    MemoryUnavailableError,
    MissingCredentialsError,
    SharedWorkspaceError,
    UnknownWorkspaceError,
)
from smartmemory_client.integrations._notes import (
    KEY,
    MARK,
    MARK_VALUE,
    OWNER,
    Hits,
    Place,
    PlacePool,
    Row,
    owner_hash,
)

_PAGE = 200
_STRIPES = 64
_CHAT, _CHAT_DOC = "sm_adapter_chat", "sm_adapter_chat_doc"
_CHAT_WRITE = "sm_adapter_chat_write"
_CHAT_TEXT = "SmartMemory keeps this record so that deleted chat is not saved again. It holds no chat text."
# Rows the service left out of a listing: this person's own, and those whose owner it could not read either.
_SKIP_COUNTS = ("skipped_rows", "unattributable_skipped_rows")


def find_credential(api_key: str | None, token: str | None) -> str:
    """The key or token to send. What the app passes wins over the environment."""
    if api_key and token:
        raise MissingCredentialsError("Give api_key or token, not both.")
    found = (
        api_key
        or token
        or os.getenv("SMARTMEMORY_TOKEN")
        or os.getenv("SMARTMEMORY_API_KEY")
    )
    if not found or not found.strip():
        raise MissingCredentialsError(
            "Hosted memory needs a key. Pass api_key= or set SMARTMEMORY_API_KEY. Without an account, use Memories.lite."
        )
    return found


class HostedPeople:
    """Finds each person's workspace by asking the app, and refuses two people on one workspace."""

    def __init__(
        self,
        workspace_for: Callable[[str], str | None],
        credential: str,
        base_url: str | None,
        timeout: float,
        extract: bool,
        max_open: int,
    ) -> None:
        if not callable(workspace_for):
            raise TypeError(
                "workspace_for must be a function that takes a user id and returns a workspace id"
            )
        self._workspace_for = workspace_for
        self._extract = extract
        self._new_client = lambda workspace: SmartMemoryClient(
            # An explicit token is the one argument the client never replaces from the environment.
            base_url=base_url,
            token=credential,
            timeout=timeout,
            workspace_id=workspace,
        )
        self._pool = PlacePool(max_open)
        self._lock = threading.Lock()
        self._people_of: dict[str, set[str]] = {}

    def __repr__(self) -> str:
        return f"hosted, {self._pool.open_count} open"

    @contextmanager
    def lease(self, user: str) -> Iterator[Place]:
        workspace, owner = self._workspace(user), owner_hash(user)
        with self._pool.lease(
            workspace,
            lambda: HostedPlace(self._new_client(workspace), owner, self._extract),
        ) as place:
            # Looked at again here: the other person may have come between the lookup and now.
            self._refuse_shared(workspace)
            yield place

    def _workspace(self, user: str) -> str:
        try:
            workspace, failed = self._workspace_for(user), ""
        except Exception as error:
            workspace, failed = None, type(error).__name__
        if failed:
            raise UnknownWorkspaceError(
                f"The app's workspace_for failed for this person ({failed})."
            )
        if not isinstance(workspace, str) or not workspace.strip():
            raise UnknownWorkspaceError(
                "The app has no workspace for this person. Create one when the person signs up."
            )
        with self._lock:
            self._people_of.setdefault(workspace, set()).add(owner_hash(user))
        self._refuse_shared(workspace)
        return workspace

    def _refuse_shared(self, workspace: str) -> None:
        with self._lock:
            shared = len(self._people_of[workspace]) > 1
        if shared:
            raise SharedWorkspaceError

    def close(self) -> None:
        self._pool.close()


class HostedPlace:
    """One person's workspace, with a client of its own."""

    def __init__(
        self, client: SmartMemoryClient, owner: str, extract: bool = False
    ) -> None:
        self._client = client
        self._extract = extract
        self._search_lock = threading.Lock()
        self._key_locks = [threading.Lock() for _ in range(_STRIPES)]
        try:
            self._check_people(owner)
        except BaseException:
            client.close()
            raise

    def _check_people(self, owner: str) -> None:
        """Refuse a workspace that already holds another person's notes, before the first read or write."""
        everyone = self._list(MARK, MARK_VALUE, limit=1)["total"]
        this_person = self._list(OWNER, owner, limit=1)["total"]
        if everyone == this_person:
            return
        # The two counts can differ because a save came between them, so look at the notes themselves.
        if any(row.props.get(OWNER) != owner for row in self.rows()):
            raise SharedWorkspaceError

    def _list(
        self, name: str, value: str, *, limit: int = _PAGE, offset: int = 0
    ) -> dict[str, Any]:
        """One page of the saved notes. Every listing goes through here: a page with rows left out is an error."""
        page = self._client.list_memories(
            limit=limit, offset=offset, metadata_key=name, metadata_value=value
        )
        if any(page.get(count) for count in _SKIP_COUNTS):
            raise MemoryUnavailableError(
                "The service could not read every saved note, so nothing was shown or deleted, and a save is not "
                "confirmed."
            )
        return page

    def check_readable(self) -> None:
        self._list(MARK, MARK_VALUE, limit=1)

    def lock(self, key_hash: str) -> AbstractContextManager[Any]:
        stripe = int(hashlib.sha256(key_hash.encode()).hexdigest(), 16) % _STRIPES
        return self._key_locks[stripe]

    def find(self, key_hash: str) -> list[Row]:
        return [_row(item) for item in self._list(KEY, key_hash)["items"]]

    def read(self, row_id: str) -> Row | None:
        try:
            item = self._client.get(row_id)
        except SmartMemoryNotFoundError:
            return None
        return Row(item.item_id, item.content, dict(item.metadata or {}))

    def save(
        self, key_hash: str, current: Row | None, text: str, props: dict[str, str]
    ) -> None:
        if current is not None:
            if is_held_for_review(
                self._client.update(current.id, content=text, metadata=dict(props))
            ):
                raise EditHeldError
        elif self._extract:
            self._client.add(
                text, metadata=dict(props), use_pipeline=True, wait="stored"
            )
        else:
            self._client.add(text, metadata=dict(props), use_pipeline=False, embed=True)

    def remove(self, row: Row) -> None:
        try:
            self._client.delete(row.id)
        except SmartMemoryNotFoundError:
            return  # Somebody else deleted it first, which is what was asked for.

    def chat_records(self, chat: str) -> list[str]:
        return [row.props[_CHAT_DOC] for row in self._all(_CHAT, chat)]

    def add_chat_record(self, chat: str, doc: str, record_write: str) -> None:
        # Without MARK and OWNER, which make a note, and without an embedding.
        record = self._client.add(
            _CHAT_TEXT,
            metadata={_CHAT: chat, _CHAT_DOC: doc, _CHAT_WRITE: record_write},
            use_pipeline=False,
            embed=False,
        ).item_id
        if not record:
            raise MemoryUnavailableError("The chat record could not be confirmed.")

    def drop_chat_records(self, record_write: str) -> None:
        # Listed first: deleting while paging would step over records.
        for row in list(self._all(_CHAT_WRITE, record_write)):
            self.remove(row)

    def rows(self) -> Iterator[Row]:
        return self._all(MARK, MARK_VALUE)

    def _all(self, name: str, value: str) -> Iterator[Row]:
        offset = 0
        while True:
            page = self._list(name, value, offset=offset)
            yield from map(_row, page["items"])
            offset += _PAGE
            if offset >= page["total"]:
                return

    def search(self, query: str, size: int) -> Hits:
        with (
            self._search_lock
        ):  # The client keeps the coverage of its last search only.
            items = self._client.search(
                query, top_k=size, metadata_filter={MARK: MARK_VALUE}
            )
            coverage = dict(self._client.last_search_coverage or {})
        incomplete = coverage.get("complete") is False or bool(
            coverage.get("metadata_filter_incomplete")
        )
        return Hits([(item.item_id, _score(item)) for item in items], incomplete)

    def close(self) -> None:
        self._client.close()


def _row(item: dict[str, Any]) -> Row:
    return Row(
        str(item["item_id"]),
        item.get("content") or "",
        dict(item.get("metadata") or {}),
    )


def _score(item: Any) -> float | None:
    score = getattr(item, "score", None)
    return float(score) if isinstance(score, (int, float)) else None
