"""One person's notes, and the pool that keeps people's places open.

A *place* is where one person's notes live: a folder in Lite, a workspace in hosted. Every note carries the adapter's
mark and a hash of the person, and every note is checked for both before it is shown, replaced or deleted.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
from collections import OrderedDict
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Protocol

from smartmemory_client.integrations._errors import (
    InvalidNoteError,
    MemoriesError,
    MemoryUnavailableError,
    NoPersonError,
    SharedWorkspaceError,
    explain,
)

logger = logging.getLogger(__name__)

MARK = "sm_adapter"
MARK_VALUE = "1"
KEY = "sm_adapter_key"
OWNER = "sm_adapter_owner"
DOC = "sm_adapter_doc"

MAX_RESULTS = 500
_FIRST_LOOK = 50


@dataclass(frozen=True)
class Note:
    """A saved note. Its text and data are left out of the printed form."""

    key: str
    text: str = field(repr=False)
    space: tuple[str, ...] = ()
    data: dict[str, Any] = field(default_factory=dict, repr=False)
    created_at: datetime | None = None
    updated_at: datetime | None = None
    score: float | None = None


NoteList = list[Note]  # ``Notes`` has a method called ``list``.


@dataclass(frozen=True)
class Row:
    """A stored item as a place returns it."""

    id: str
    text: str = field(repr=False)
    props: dict[str, Any] = field(repr=False)


@dataclass(frozen=True)
class Hits:
    """Ids found by a search, best first. ``incomplete`` says that the search may have missed notes."""

    found: list[tuple[str, float | None]]
    incomplete: bool = False


class Place(Protocol):
    """Where one person's notes live."""

    def lock(self, key_hash: str) -> AbstractContextManager[Any]: ...

    def find(self, key_hash: str) -> list[Row]: ...

    def read(self, row_id: str) -> Row | None: ...

    def save(
        self, key_hash: str, current: Row | None, text: str, props: dict[str, str]
    ) -> None: ...

    def remove(self, row: Row) -> None: ...

    def rows(self) -> Iterable[Row]: ...

    def search(self, query: str, size: int) -> Hits: ...

    def chat_records(self, chat: str) -> list[str]:
        """What ``add_chat_record`` stored for this chat. Records are not notes: no other method returns them."""

    def add_chat_record(self, chat: str, doc: str, record_write: str) -> None:
        """Store a record of handled chat, as part of the write named ``record_write``."""

    def drop_chat_records(self, record_write: str) -> None:
        """Delete every record of one write."""

    def check_readable(self) -> None:
        """Raise when the place says that it holds notes it cannot read."""

    def close(self) -> None: ...


class People(Protocol):
    """Hands out the place of a person for the length of one operation."""

    def lease(self, user: str) -> AbstractContextManager[Place]: ...

    def close(self) -> None: ...


def owner_hash(user: str) -> str:
    """The name a person has inside the store. The user id itself is never saved."""
    return hashlib.sha256(f"smartmemory-adapter:person:{user}".encode()).hexdigest()


def check_user(user: object) -> str:
    """Refuse a missing, blank or non-text user."""
    if not isinstance(user, str) or not user.strip():
        raise NoPersonError(
            "No user was given, so no notes were opened. Pass the user's id as text."
        )
    return user


class _OwnPlace:
    """A place seen by its person only: every row is checked before it is shown, replaced or deleted."""

    def __init__(self, place: Place, owner: str) -> None:
        self._place = place
        self._owner = owner

    def put(self, key_hash: str, text: str, doc: dict[str, Any]) -> Note:
        with self._place.lock(key_hash):
            current = self.find(key_hash)
            now = datetime.now(timezone.utc).isoformat()
            created = (_stamp(current[0], "created") if current else "") or now
            stored = _to_json({**doc, "created": created, "updated": now})
            props = {MARK: MARK_VALUE, KEY: key_hash, OWNER: self._owner, DOC: stored}
            self._place.save(key_hash, current[0] if current else None, text, props)
            after = self.find(key_hash)
            if not after or (current and after[0].props[DOC] == current[0].props[DOC]):
                raise MemoryUnavailableError(
                    "The save could not be confirmed, so the note may not have been saved."
                )
            self._remove_doubles(after[1:])
            return _to_note(after[0])

    def _remove_doubles(self, doubles: list[Row]) -> None:
        if not doubles:
            return
        logger.warning(
            "Two writers saved the same note at once. The newest stays, %d older one(s) are deleted.",
            len(doubles),
        )
        for row in doubles:
            self._place.remove(row)

    def delete(self, key_hash: str) -> bool:
        with self._place.lock(key_hash):
            rows = self.find(key_hash)
            for row in rows:
                self._place.remove(row)
            if rows and self.find(key_hash):
                raise MemoryUnavailableError(
                    "The note is still there after the delete. Try again."
                )
            return bool(rows)

    def all(self) -> NoteList:
        newest: dict[str, Row] = {}
        for row in self._own(self._place.rows()):
            held = newest.get(row.props[KEY])
            if held is None or _age(row) > _age(held):
                newest[row.props[KEY]] = row
        notes = [_to_note(row) for row in newest.values()]
        return sorted(
            notes, key=lambda note: (_text_time(note.created_at), note.space, note.key)
        )

    def search(self, query: str, limit: int, keep: Callable[[Note], bool]) -> NoteList:
        notes = self._search(query, limit, keep)
        if not notes:
            self._place.check_readable()  # A search does not say that a note was unreadable, only a listing does.
        return notes

    def _search(self, query: str, limit: int, keep: Callable[[Note], bool]) -> NoteList:
        size = min(max(limit * 4, _FIRST_LOOK), MAX_RESULTS)
        while True:
            hits = self._place.search(query, size)
            notes = self._read_hits(hits, limit, keep)
            more = hits.incomplete or len(hits.found) >= size
            if len(notes) >= limit or not more:
                return notes
            if size == MAX_RESULTS:
                logger.warning(
                    "The search was incomplete: %d notes were checked, more may match and were not checked.",
                    len(hits.found),
                )
                return notes
            size = MAX_RESULTS

    def _read_hits(
        self, hits: Hits, limit: int, keep: Callable[[Note], bool]
    ) -> NoteList:
        """Read every hit again by id, so a deleted or replaced text in a late index never comes back."""
        notes: dict[str, Note] = {}
        for row_id, score in hits.found:
            row = self._place.read(row_id)
            for own in self._own([row] if row else []):
                note = _to_note(own, score)
                if own.props[KEY] not in notes and keep(note):
                    notes[own.props[KEY]] = note
            if len(notes) >= limit:
                break
        return list(notes.values())

    def find(self, key_hash: str) -> list[Row]:
        """This person's rows on a key, newest first. More than one only after two writers met."""
        return sorted(self._own(self._place.find(key_hash)), key=_age, reverse=True)

    def chat_records(self, chat: str) -> list[str]:
        """``chat`` is a hash made with this person's own, so nobody else's record has it."""
        return self._place.chat_records(chat)

    def add_chat_record(self, chat: str, doc: str, record_write: str) -> None:
        self._place.add_chat_record(chat, doc, record_write)
        if doc not in self._place.chat_records(chat):
            raise MemoryUnavailableError("The chat record could not be confirmed.")

    def drop_chat_records(self, record_write: str) -> None:
        self._place.drop_chat_records(record_write)

    def _own(self, rows: Iterable[Row]) -> Iterator[Row]:
        """Only notes the adapter saved for this person. Somebody else's note is an error, not a gap."""
        for row in rows:
            if row.props.get(MARK) != MARK_VALUE:
                continue
            if row.props.get(OWNER) != self._owner:
                raise SharedWorkspaceError
            yield row


class Notes:
    """The notes of one person. Made by ``Memories.for_user``.

    ``space`` is a tuple of labels that sorts notes inside this person's place. It protects nothing. ``get``, ``put``
    and ``delete`` take the exact space. ``list`` and ``search`` take it as a prefix, or exactly with ``exact=True``.
    """

    def __init__(self, people: People, user: str) -> None:
        self._people = people
        self._user = check_user(user)
        self._owner = owner_hash(self._user)

    def __repr__(self) -> str:
        return f"<Notes of person {self._owner[:8]}>"

    # --- write ---

    def put(
        self,
        key: str,
        text: str,
        *,
        space: Sequence[str] = (),
        data: dict[str, Any] | None = None,
    ) -> Note:
        """Save a note. Saving again on the same key replaces its text and data."""
        labels = _check_space(space)
        key_hash = _key_hash(labels, _check_key(key))
        if not isinstance(text, str) or not text.strip():
            raise InvalidNoteError("A note needs a text.")
        doc = {"key": key, "space": list(labels), "data": data or {}}
        _to_json(doc)
        return self._use("save the note", lambda place: place.put(key_hash, text, doc))

    def delete(self, key: str, *, space: Sequence[str] = ()) -> bool:
        """Delete a note. True when there was one, False when there was nothing to delete."""
        key_hash = _key_hash(_check_space(space), _check_key(key))
        return self._use("delete the note", lambda place: place.delete(key_hash))

    # --- read ---

    def get(self, key: str, *, space: Sequence[str] = ()) -> Note | None:
        """The note on this key, or None when there is none."""
        key_hash = _key_hash(_check_space(space), _check_key(key))

        def work(place: _OwnPlace) -> Note | None:
            rows = place.find(key_hash)
            return _to_note(rows[0]) if rows else None

        return self._use("read the note", work)

    def list(
        self,
        *,
        space: Sequence[str] = (),
        exact: bool = False,
        where: Callable[[Note], bool] | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> NoteList:
        """Notes in the order they were first saved. ``where`` is a test that must not raise."""
        keep = _filter(_check_space(space), exact, where)
        notes = [
            note for note in self._use("list the notes", _OwnPlace.all) if keep(note)
        ]
        return notes[offset:] if limit is None else notes[offset : offset + limit]

    def search(
        self,
        query: str,
        *,
        limit: int = 10,
        space: Sequence[str] = (),
        exact: bool = False,
        where: Callable[[Note], bool] | None = None,
    ) -> NoteList:
        """Notes that answer ``query``, best first. An empty list means that no note matched well enough."""
        if not isinstance(query, str) or not query.strip():
            raise InvalidNoteError("A search needs a question.")
        if not 1 <= limit <= MAX_RESULTS:
            raise InvalidNoteError(
                f"A search returns between 1 and {MAX_RESULTS} notes."
            )
        keep = _filter(_check_space(space), exact, where)
        return self._use(
            "search the notes", lambda place: place.search(query, limit, keep)
        )

    def _use(self, action: str, work: Callable[[_OwnPlace], Any]) -> Any:
        """Run ``work`` on this person's place. The error is raised outside ``except``, free of its origin."""
        try:
            with self._people.lease(self._user) as place:
                return work(_OwnPlace(place, self._owner))
        except Exception as error:
            problem: MemoriesError = explain(action, error)
        raise problem


# --- helpers ---


def _check_key(key: object) -> str:
    if not isinstance(key, str) or not key.strip():
        raise InvalidNoteError("A note needs a key.")
    return key


def _check_space(space: Sequence[str]) -> tuple[str, ...]:
    if isinstance(space, str) or not all(
        isinstance(label, str) and label for label in space
    ):
        raise InvalidNoteError(
            "The space of a note is a tuple of labels, each a text that is not empty."
        )
    return tuple(space)


def _key_hash(space: tuple[str, ...], key: str) -> str:
    return hashlib.sha256(json.dumps([list(space), key]).encode()).hexdigest()


def _to_json(doc: dict[str, Any]) -> str:
    try:
        return json.dumps(doc, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError, RecursionError):
        pass
    raise InvalidNoteError("The data of a note must be plain JSON values.")


def _read_doc(row: Row) -> dict[str, Any]:
    try:
        doc = json.loads(row.props[DOC])
        if (
            isinstance(doc, dict)
            and isinstance(doc["key"], str)
            and isinstance(doc["space"], list)
        ):
            return doc
    except (KeyError, TypeError, ValueError):
        pass
    raise MemoryUnavailableError(
        "A saved note could not be read: something outside the adapter changed it."
    )


def _age(row: Row) -> tuple[str, str]:
    return _stamp(row, "updated"), row.id


def _stamp(row: Row, name: str) -> str:
    """A saved time, or "" for a damaged note, which can still be replaced and deleted."""
    try:
        return str(_read_doc(row).get(name) or "")
    except MemoryUnavailableError:
        return ""


def _text_time(moment: datetime | None) -> str:
    return moment.isoformat() if moment else ""


def _to_note(row: Row, score: float | None = None) -> Note:
    doc = _read_doc(row)
    return Note(
        key=doc["key"],
        text=row.text,
        space=tuple(doc["space"]),
        data=doc.get("data") or {},
        created_at=_time(doc.get("created")),
        updated_at=_time(doc.get("updated")),
        score=score,
    )


def _time(text: object) -> datetime | None:
    try:
        return datetime.fromisoformat(text) if isinstance(text, str) else None
    except ValueError:
        return None


def _filter(
    space: tuple[str, ...], exact: bool, where: Callable[[Note], bool] | None
) -> Callable[[Note], bool]:
    def keep(note: Note) -> bool:
        inside = note.space == space if exact else note.space[: len(space)] == space
        return inside and (where is None or where(note))

    return keep


# --- open places ---


class _Entry:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.users = 0
        self.place: Place | None = None


class PlacePool:
    """Keeps up to ``max_open`` places open. It closes the one idle longest, and never one in use."""

    def __init__(self, max_open: int) -> None:
        if max_open < 1:
            raise ValueError("max_open must be at least 1")
        self._max_open = max_open
        self._entries: OrderedDict[str, _Entry] = OrderedDict()
        self._lock = threading.Lock()
        self._closed = False

    @property
    def open_count(self) -> int:
        """How many places are open now."""
        with self._lock:
            return sum(entry.place is not None for entry in self._entries.values())

    @contextmanager
    def lease(self, name: str, open_place: Callable[[], Place]) -> Iterator[Place]:
        """The open place called ``name``. It stays open at least until the block ends."""
        with self._lock:
            if self._closed:
                raise MemoryUnavailableError("This memory was closed. Make a new one.")
            entry = self._entries.setdefault(name, _Entry())
            entry.users += 1
            self._entries.move_to_end(name)
        try:
            with entry.lock:
                if entry.place is None:
                    entry.place = open_place()
                place = entry.place
            yield place
        finally:
            self._release(name, entry)

    def _release(self, name: str, entry: _Entry) -> None:
        with self._lock:
            entry.users -= 1
            if entry.users == 0 and entry.place is None:
                self._entries.pop(name, None)
            idle = self._claim_idle(0 if self._closed else self._max_open)
        self._shut(idle)

    def close(self) -> None:
        """Close what is idle now, and what is in use as soon as its operation ends."""
        with self._lock:
            self._closed = True
            idle = self._claim_idle(0)
        self._shut(idle)

    def _claim_idle(self, keep: int) -> list[tuple[str, _Entry]]:
        """Pick idle places over the limit, oldest first, and count ourselves as their user until ``_shut`` is done."""
        extra = len(self._entries) - keep
        idle = [
            (name, entry) for name, entry in self._entries.items() if entry.users == 0
        ][: max(extra, 0)]
        for _, entry in idle:
            entry.users += 1
        return idle

    def _shut(self, idle: list[tuple[str, _Entry]]) -> None:
        for name, entry in idle:
            with entry.lock:
                with self._lock:
                    if (
                        entry.users > 1
                    ):  # Leased since it was picked. The end of that lease looks for idle ones again.
                        entry.users -= 1
                        continue
                    # From here on a new lease waits for entry.lock, finds no place and opens a fresh one.
                    place, entry.place = entry.place, None
                try:
                    if place is not None:
                        place.close()
                except Exception as error:
                    logger.warning(
                        "A person's memory did not close cleanly (%s).",
                        type(error).__name__,
                    )
            with self._lock:
                entry.users -= 1
                if (
                    entry.users == 0
                    and entry.place is None
                    and self._entries.get(name) is entry
                ):
                    del self._entries[name]
