"""Lite: one folder per person, opened inside the app's own process. No account and no network."""

from __future__ import annotations

import importlib.util
import logging
import os
import sqlite3
import threading
import uuid
from collections.abc import Iterator
from contextlib import AbstractContextManager, closing
from pathlib import Path
from typing import Any

from smartmemory_client.integrations._errors import INSTALL_LITE, MemoryUnavailableError
from smartmemory_client.integrations._notes import (
    MARK,
    MARK_VALUE,
    Hits,
    PlacePool,
    Row,
    owner_hash,
)

logger = logging.getLogger(__name__)

_PAGE = 500
_CHAT_FILE = "adapter-chat.sqlite3"


class LitePeople:
    """Finds each person's folder below one root. The folder's name is a hash of the user id."""

    def __init__(self, folder: str | os.PathLike[str], max_open: int) -> None:
        if importlib.util.find_spec("smartmemory") is None:
            raise MemoryUnavailableError(f"Lite is not installed. Run: {INSTALL_LITE}")
        self._root = Path(folder).expanduser().resolve()
        self._pool = PlacePool(max_open)

    def __repr__(self) -> str:
        return f"Lite, {self._pool.open_count} open"

    def lease(self, user: str) -> AbstractContextManager[Any]:
        owner = owner_hash(user)
        return self._pool.lease(owner, lambda: LitePlace(self._root, owner))

    def close(self) -> None:
        self._pool.close()


class LitePlace:
    """One person's folder."""

    def __init__(self, root: Path, owner: str) -> None:
        from smartmemory.models.memory_item import MemoryItem
        from smartmemory.pipeline.config import PipelineConfig
        from smartmemory.tools.factory import create_lite_memory

        folder = root / "people" / owner
        root.parent.mkdir(parents=True, exist_ok=True)
        for private in (root, folder.parent, folder):
            private.mkdir(mode=0o700, exist_ok=True)
        self._item = MemoryItem
        self._owner = owner
        self._chat_file = folder / _CHAT_FILE
        self._lock = threading.RLock()
        self._memory = create_lite_memory(
            data_dir=str(folder),
            spawn_worker=False,
            pipeline_profile=PipelineConfig.lite(llm_enabled=False),
        )

    def lock(self, key_hash: str) -> AbstractContextManager[Any]:
        return self._lock

    def find(self, key_hash: str) -> list[Row]:
        row = self.read(self._row_id(key_hash))
        return [row] if row else []

    def read(self, row_id: str) -> Row | None:
        with self._lock:
            item = self._memory.get(row_id)
        return None if item is None else _row(item)

    def save(
        self, key_hash: str, current: Row | None, text: str, props: dict[str, str]
    ) -> None:
        item = self._item(
            item_id=self._row_id(key_hash),
            content=text,
            memory_type="semantic",
            metadata=dict(props),
            origin="sdk:add",  # Core's own default. Named here, core does not warn on every save.
        )
        with self._lock:
            self._memory.add(item)

    def remove(self, row: Row) -> None:
        with self._lock:
            self._memory.delete(row.id)

    def rows(self) -> Iterator[Row]:
        cursor = None
        while True:
            with self._lock:
                page = self._memory.search_by_metadata_page(
                    {MARK: MARK_VALUE}, limit=_PAGE, cursor=cursor
                )
            yield from map(_row, page.items)
            if not page.has_more:
                return
            cursor = page.next_cursor

    def chat_records(self, chat: str) -> list[str]:
        rows = self._chat("SELECT doc FROM handled WHERE chat = ? ORDER BY rowid", chat)
        return [doc for (doc,) in rows]

    def add_chat_record(self, chat: str, doc: str, record_write: str) -> None:
        record = f"{record_write}.{uuid.uuid4().hex}"
        self._chat("INSERT INTO handled VALUES (?, ?, ?)", record, chat, doc)

    def drop_chat_records(self, record_write: str) -> None:
        self._chat("DELETE FROM handled WHERE id LIKE ?", f"{record_write}.%")

    def _chat(self, statement: str, *values: str) -> list[Any]:
        """Records have a file of their own: a search in Lite cannot leave items out, so there they would take places."""
        with closing(sqlite3.connect(self._chat_file, timeout=30)) as file, file:
            file.execute(
                "CREATE TABLE IF NOT EXISTS handled (id TEXT PRIMARY KEY, chat TEXT, doc TEXT)"
            )
            return file.execute(statement, values).fetchall()

    def check_readable(self) -> None:
        """Nothing to ask: Lite has no count of rows it left out."""

    def search(self, query: str, size: int) -> Hits:
        with self._lock:
            results = self._memory.search(query, top_k=size)
        items = list(results)
        failed = list(
            getattr(getattr(results, "diagnostics", None), "lanes_failed", None) or ()
        )
        if failed and not items:
            raise MemoryUnavailableError(
                "The search failed, so nothing can be said about the notes."
            )
        if failed:
            logger.warning(
                "%d part(s) of the search failed, so some notes may be missing from the answer.",
                len(failed),
            )
        return Hits([(item.item_id, _score(item)) for item in items])

    def close(self) -> None:
        with self._lock:
            self._memory.close()

    def _row_id(self, key_hash: str) -> str:
        return f"smad_{self._owner[:16]}_{key_hash}"


def _row(item: Any) -> Row:
    return Row(item.item_id, item.content, dict(item.metadata or {}))


def _score(item: Any) -> float | None:
    score = getattr(item, "_relevance_score", None)
    return float(score) if isinstance(score, (int, float)) else None
