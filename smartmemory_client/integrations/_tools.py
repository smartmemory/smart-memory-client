"""Remember, recall and forget, free of any framework. Each adapter wraps these three for its own tools.

No tool takes a user: the person is bound when the tools are made, so a model cannot choose somebody else.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from smartmemory_client.integrations._errors import InvalidNoteError, MemoriesError
from smartmemory_client.integrations._notes import Notes

logger = logging.getLogger(__name__)

NOTHING_SAVED = "No notes are saved yet."
NO_MATCH = (
    "No saved note matched this question well enough. There are saved notes, so other words may find one. "
    "Do not say that nothing is saved."
)
NOTES_ELSEWHERE = (
    "Nothing is saved here, but this person has notes kept by another part of the app, so do not say that nothing "
    "is known about them."
)


@dataclass(frozen=True)
class ToolSpec:
    """The name, description and arguments of a tool, as a model sees them."""

    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class ToolResult:
    """What a tool tells the model. ``is_error`` is set when memory did not do what was asked."""

    text: str = field(repr=False)
    is_error: bool = False
    note_id: str | None = None


def _arguments(required: list[str], **properties: str) -> dict[str, Any]:
    fields = {
        name: {"type": "string", "description": text}
        for name, text in properties.items()
    }
    return {
        "type": "object",
        "properties": fields,
        "required": required,
        "additionalProperties": False,
    }


# A search finds a note far better when both are worded alike: "Where do I live?" misses "The user lives in Lisbon."
# The LlamaIndex block and the Claude hook search with the user's own prompt, so notes and questions are in the first
# person.
REMEMBER = ToolSpec(
    "remember",
    "Save one fact about the user for later conversations. Call this when the user asks you to remember or correct "
    "something, and before you say that you will remember it. To correct a saved note, pass its id, and the new text "
    "replaces the old one. Returns the id of the note.",
    _arguments(
        ["text"],
        text="The fact as one full sentence in the user's own words, in the first person and present tense where it "
        'fits, for example "I have two cats." Never "The user has two cats."',
        note_id="Only to replace a saved note: its id, as recall or remember returned it.",
    ),
)
RECALL = ToolSpec(
    "recall",
    "Look up what was saved about the user in earlier conversations. Call this before you answer anything about the "
    "user, their plans, their preferences or an earlier conversation, and before you say that you do not know "
    "something, unless the answer is already in this chat. Returns the best matching notes with their ids.",
    _arguments(
        ["query"],
        query="What you want to know, as one short question in the user's own words, in the first person, for example "
        '"Which pets do I have?" Never "Which pets does the user have?"',
    ),
)
FORGET = ToolSpec(
    "forget",
    "Delete one saved note for good. Call this when the user asks you to forget something, and before you say that it "
    "is forgotten. Use recall first to find its id.",
    _arguments(
        ["note_id"], note_id="The id of the note, as recall or remember returned it."
    ),
)


class MemoryTools:
    """The three tools for one person's notes. They see only the notes of their own ``space``."""

    def __init__(
        self, notes: Notes, *, space: Sequence[str] = (), recall_limit: int = 5
    ) -> None:
        self._notes = notes
        self._space = tuple(space)
        self._recall_limit = recall_limit

    def remember(self, text: str, note_id: str | None = None) -> ToolResult:
        """Save a fact, or replace the note ``note_id``."""
        key = note_id or uuid.uuid4().hex
        try:
            self._notes.put(key, text, space=self._space)
        except MemoriesError as error:
            return _failed("remember", "The note was not confirmed as saved.", error)
        return ToolResult(f"Saved. The id of the note is {key}.", note_id=key)

    def recall(self, query: str) -> ToolResult:
        """The notes that answer ``query``, or why there are none."""
        try:
            found = self._notes.search(
                query, limit=self._recall_limit, space=self._space, exact=True
            )
            if not found:
                return ToolResult(empty_answer(self._notes, self._space))
        except MemoriesError as error:
            return _failed(
                "recall",
                "Saved notes could not be looked up. This does not mean there are none.",
                error,
            )
        return ToolResult(
            "\n".join(f"- {note.text} (id: {note.key})" for note in found)
        )

    def forget(self, note_id: str) -> ToolResult:
        """Delete the note ``note_id``."""
        try:
            deleted = self._notes.delete(note_id, space=self._space)
        except MemoriesError as error:
            return _failed("forget", "The note was not confirmed as deleted.", error)
        if not deleted:
            return ToolResult(
                "There is no note with this id, so nothing was deleted. Use recall to find the id."
            )
        return ToolResult("The note is deleted.", note_id=note_id)


def empty_answer(notes: Notes, space: tuple[str, ...]) -> str:
    """What to say when a search in ``space`` found nothing. It shows no text and no key of any note.

    One listing of all the person's notes answers it: a listing of one space reads them all anyway. A listing that
    fails raises, so it is never told as nothing saved.
    """
    saved = notes.list()
    if any(note.space == space for note in saved):
        return NO_MATCH
    return NOTES_ELSEWHERE if saved else NOTHING_SAVED


def _failed(tool: str, lost: str, error: MemoriesError) -> ToolResult:
    """An error result. The adapter's own errors carry no key and no note text, so their words can be passed on."""
    if not isinstance(error, InvalidNoteError):
        logger.warning(
            "The memory tool %s failed (%s). %s", tool, type(error).__name__, lost
        )
    return ToolResult(f"{lost} {error}", is_error=True)
