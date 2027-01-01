"""Chat kept as notes: every message once, and never again after its note was deleted.

Before a message is saved, a record says that it was handled. The record stays when the note is deleted, by whatever
tool, so replaying the chat does not bring the note back. A record holds one-way digests and no text. It is not a note:
it carries no adapter mark, so it is never listed, counted, searched or shown as one.

Chat messages have no id, so a message is known by its session, its words and what stands around it: the user's message
before it, the answer to it and the user's message after it. Two messages with the same words are different when one of
these is known for both and differs. When nothing tells them apart they count as the same message, because a deleted
note that returns is worse than a repeated sentence that is not kept a second time.
"""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from collections.abc import Sequence
from dataclasses import astuple, dataclass, field
from functools import partial

from smartmemory_client.integrations._errors import (
    MemoriesError,
    MemoryUnavailableError,
)
from smartmemory_client.integrations._notes import Notes, _OwnPlace

logger = logging.getLogger(__name__)

_PER_RECORD = 400


@dataclass(frozen=True)
class Said:
    """One message: who said it, and the text to keep."""

    by_user: bool
    text: str = field(repr=False)


@dataclass(frozen=True)
class Seen:
    """A handled message, as digests. An empty one means that the neighbour was not known."""

    words: str
    before: str = ""
    answer: str = ""
    after: str = ""

    def may_be(self, other: Seen) -> bool:
        """False only when something known about both differs."""
        return self.words == other.words and all(
            mine == theirs or not mine or not theirs
            for mine, theirs in zip(astuple(self), astuple(other), strict=True)
        )

    def covers(self, other: Seen) -> bool:
        """True when ``other`` adds nothing to this one."""
        return all(
            not theirs or mine == theirs
            for mine, theirs in zip(astuple(self), astuple(other), strict=True)
        )


def keep_chat(notes: Notes, session: str, messages: Sequence[Said]) -> None:
    """Save each message that was not handled before as a note of its own."""
    if not messages:
        return
    chat = _digest("chat", notes._owner, session)
    done = 0
    try:
        known = _read(notes, chat)
        seen = _look_around(notes._owner, session, messages)
        # A record serves every later view of a message only when it knows no more than this view does. So a message that
        # a fuller record may mean, or may not, is recorded as seen too.
        told = [one for one in seen if not any(one.covers(old) for old in known)]
        new = {
            one: said.text
            for one, said in zip(seen, messages, strict=True)
            if not any(old.may_be(one) for old in known)
        }
        done = len(messages) - len(new)
        if told:
            # Before the notes: a crash in between loses a message, the other order could bring a deleted one back.
            record_write = _write(notes, chat, list(dict.fromkeys(told)), len(new))
        for place, (one, text) in enumerate(new.items()):
            key = _key(session, one)
            try:
                if notes.get(key) is None:
                    notes.put(key, text)
            except MemoriesError:
                _reopen(notes, chat, record_write, told, list(new)[place:], key)
                raise
            done += 1
    except MemoriesError:
        # The framework has already taken these out of the chat and does not offer them again.
        logger.warning(
            "%d flushed chat message(s) were not kept in SmartMemory.",
            len(messages) - done,
        )
        raise


def _reopen(
    notes: Notes,
    chat: str,
    record_write: str,
    told: list[Seen],
    unsaved: list[Seen],
    key: str,
) -> None:
    """Take back the record of messages that were not saved, so that a later replay can still save them."""
    try:
        # The save that failed may have arrived all the same. Then the message stays handled.
        arrived = notes.get(key) is not None
        still_open = set(unsaved[1:] if arrived else unsaved)
        rest = [one for one in dict.fromkeys(told) if one not in still_open]
        if rest:
            _write(notes, chat, rest, 0)
        _take_back(notes, record_write)
    except MemoriesError as error:
        _tell_marked(len(unsaved), error)


def _take_back(notes: Notes, record_write: str) -> None:
    drop = partial(_OwnPlace.drop_chat_records, record_write=record_write)
    notes._use("take back a chat record", drop)


def _tell_marked(unsaved: int, error: MemoriesError) -> None:
    logger.warning(
        "Up to %d chat message(s) that were not saved stay marked as handled (%s). Replaying the chat will not "
        "save them.",
        unsaved,
        type(error).__name__,
    )


# --- records ---


def _read(notes: Notes, chat: str) -> list[Seen]:
    docs = notes._use("read the chat records", lambda place: place.chat_records(chat))
    try:
        return [Seen(*one) for doc in docs for one in json.loads(doc)]
    except (TypeError, ValueError):
        pass
    raise MemoryUnavailableError(
        "The record of handled chat could not be read, so no chat was saved."
    )


def _write(notes: Notes, chat: str, seen: list[Seen], unsaved: int) -> str:
    """Record ``seen``, all of it or nothing, and return the name under which this write can be taken back.

    A record that raised may have arrived all the same, so taking back goes by that name and not by the ids returned.
    ``unsaved`` is how many messages stay without a note if a part that arrived cannot be taken back.
    """
    record_write = uuid.uuid4().hex
    try:
        for start in range(0, len(seen), _PER_RECORD):
            doc = json.dumps(
                [astuple(one) for one in seen[start : start + _PER_RECORD]]
            )
            add = partial(
                _OwnPlace.add_chat_record,
                chat=chat,
                doc=doc,
                record_write=record_write,
            )
            notes._use("record the chat", add)
    except MemoriesError:
        try:
            _take_back(notes, record_write)
        except MemoriesError as error:
            if unsaved:
                _tell_marked(unsaved, error)
        raise
    return record_write


# --- helpers ---


def _digest(*parts: str) -> str:
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:32]


def _key(session: str, one: Seen) -> str:
    return "chat-" + _digest(session, *astuple(one))


def _look_around(owner: str, session: str, messages: Sequence[Said]) -> list[Seen]:
    """Each message with what is known around it. Only user messages and first answers count: a replay may lack others."""
    words = [_digest(owner, session, said.text) for said in messages]
    users = [place for place, said in enumerate(messages) if said.by_user]
    seen = []
    for place, said in enumerate(messages):
        before = [words[user] for user in users if user < place]
        after = [user for user in users if user > place]
        end = after[0] if after else len(messages)
        answers = words[place + 1 : end] if said.by_user else []
        seen.append(
            Seen(
                words[place],
                before[-1] if before else "",
                answers[0] if answers else "",
                words[after[0]] if after else "",
            )
        )
    return seen
