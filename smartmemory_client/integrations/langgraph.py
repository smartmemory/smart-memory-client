"""SmartMemory as a LangGraph store, and the three memory tools for LangGraph and LangChain agents.

    store = SmartMemoryStore(memories, user_label=1)      # ("memories", "alice"): the label at 1 is the person
    store = SmartMemoryStore(memories.for_user("alice"))  # an app for one person: no label is a person

    graph = builder.compile(store=store)
    agent = create_agent(model, tools=memory_tools(), store=store, system_prompt="...")
    agent.invoke(question, {"configurable": {"user_id": "alice"}})

An agent recalls only when its model calls the tool. The README has a line of system text that tells it when.

The person decides whose place is opened. The other labels sort items inside that place and protect nothing. An
operation that names no person is refused. So take the person from your own sign-in, never from what a user typed.

It behaves like LangGraph's ``InMemoryStore``, with these differences:

- A search with a query leaves out items that do not match well enough, so it can return fewer than ``limit``.
- Values are JSON: a tuple comes back as a list, and what JSON cannot hold is refused.
- ``created_at`` stays when an item is replaced, and a namespace without items is not listed.
- A listing that leaves items out because of its limit logs a WARNING.
- Printing an item does not show its value.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from functools import partial
from typing import Annotated, Any

try:
    # langchain-core is a dependency of langgraph itself. LangChain is not needed.
    from langchain_core.tools import BaseTool, StructuredTool, ToolException
    from langgraph.prebuilt import ToolRuntime
    from langgraph.store.base import (
        BaseStore,
        GetOp,
        InvalidNamespaceError,
        Item,
        ListNamespacesOp,
        MatchCondition,
        Op,
        PutOp,
        Result,
        SearchItem,
        SearchOp,
        get_text_at_path,
        tokenize_path,
        validate_op_namespace,
    )
except ImportError as error:
    raise ImportError(
        'The LangGraph adapter needs langgraph. Run: pip install "smartmemory-client[langgraph]"'
    ) from error

from smartmemory_client.integrations import Memories
from smartmemory_client.integrations import _tools as shared
from smartmemory_client.integrations._errors import InvalidNoteError, MemoriesError
from smartmemory_client.integrations._errors import NoPersonError
from smartmemory_client.integrations._notes import MAX_RESULTS, Note, NoteList, Notes
from smartmemory_client.integrations._notes import owner_hash

__all__ = ["SmartMemoryStore", "memory_tools"]

logger = logging.getLogger(__name__)

# The text of an item saved with index=False, or without any text in the indexed fields. Never given out as a match.
NOT_SEARCHABLE = "(LangGraph item without searchable text)"
# Fields whose text stands for itself. Every other text is saved with the name of its field in front.
_PLAIN_FIELDS = frozenset({"text", "content", "memory"})

_Read = Callable[["_Listings"], Result]


class SmartMemoryStore(BaseStore):
    """A LangGraph store that keeps each person's items in a place of their own.

    ``user_label`` is the position of the person in every namespace. Choose it once: items saved with another position
    are not found again under the same namespace.
    """

    def __init__(
        self, memories: Memories | Notes, *, user_label: int | None = None
    ) -> None:
        if isinstance(memories, Notes):
            if user_label is not None:
                raise ValueError("Leave user_label out: these notes are one person's")
        elif not isinstance(memories, Memories):
            raise TypeError("SmartMemoryStore takes Memories, or one person's Notes")
        elif type(user_label) is not int or user_label < 0:
            raise ValueError(
                "user_label is missing: the position of the user's id in the namespace, counted from 0. "
                'It is 1 for ("memories", user_id)'
            )
        self._source = memories
        self._label = user_label

    def __repr__(self) -> str:
        return f"<SmartMemoryStore: {self._source!r}, user_label={self._label}>"

    def batch(self, ops: Iterable[Op]) -> list[Result]:
        """Run the operations. Every one is checked before the first one runs.

        Reads answer from before the writes, and the last write to an item wins. Writes are saved one after the other:
        when one fails, the ones before it stay saved.
        """
        reads: dict[int, _Read] = {}
        writes: dict[tuple[tuple[str, ...], str], Callable[[], Any]] = {}
        count = 0
        for count, op in enumerate(ops, start=1):
            _check_labels(op)
            if isinstance(op, PutOp):
                writes[(tuple(op.namespace), op.key)] = self._write(op)
            else:
                reads[count - 1] = self._read(op)
        results: list[Result] = [None] * count
        listings = _Listings()
        for position, read in reads.items():
            results[position] = read(listings)
        _run_writes(list(writes.values()))
        return results

    async def abatch(self, ops: Iterable[Op]) -> list[Result]:
        """The same as ``batch``, in a thread. A cancelled call may still finish its writes."""
        return await asyncio.to_thread(self.batch, list(ops))

    # --- one operation ---

    def _address(self, namespace: Sequence[str]) -> _Address:
        """Whose place a namespace, or the start of one, leads to. Refused when it does not reach the person."""
        labels = tuple(namespace)
        if isinstance(self._source, Notes):
            return _Address(None, self._source, labels)
        at = self._position()
        if len(labels) <= at:
            raise NoPersonError(
                f"The namespace has {len(labels)} label(s) and the user's id is expected at position {at}, counted "
                "from 0. It names no person, so nothing was opened."
            )
        person = _check_person(labels[at])
        space = labels[:at] + labels[at + 1 :]
        return _Address(person, self._source.for_user(person), space)

    def _position(self) -> int:
        return self._label or 0

    def _namespace(self, person: str | None, space: tuple[str, ...]) -> tuple[str, ...]:
        if person is None:
            return space
        at = self._position()
        return (*space[:at], person, *space[at:])

    def _write(self, op: PutOp) -> Callable[[], Any]:
        home = self._address(op.namespace)
        _check_key(op.key)
        if op.ttl is not None:
            raise NotImplementedError("SmartMemoryStore does not support ttl.")
        if op.value is None:
            return partial(home.notes.delete, op.key, space=home.space)
        value = _json_value(op.value)
        text = _searched_text(value, op.index)
        data = {"value": value, "searchable": bool(text)}
        put = partial(home.notes.put, space=home.space, data=data)
        return partial(put, op.key, text or NOT_SEARCHABLE)

    def _read(self, op: Op) -> _Read:
        if isinstance(op, GetOp):
            _check_key(op.key)
            return partial(self._get, self._address(op.namespace), op.key)
        if isinstance(op, SearchOp):
            _check_window(op)
            return partial(self._search, self._address(op.namespace_prefix), op)
        if isinstance(op, ListNamespacesOp):
            _check_window(op)
            home = self._address(self._named_prefix(op))
            return partial(self._list_namespaces, home, op)
        raise ValueError(f"Unknown operation type: {type(op)}")

    def _named_prefix(self, op: ListNamespacesOp) -> Sequence[str]:
        """The prefix that reaches the person. Without one, the answer would be a list of people."""
        conditions = op.match_conditions or ()
        prefixes = [c.path for c in conditions if c.match_type == "prefix"]
        return max(prefixes, key=len, default=())

    def _get(self, home: _Address, key: str, listings: _Listings) -> Item | None:
        note = home.notes.get(key, space=home.space)
        return None if note is None else _QuietItem(**self._fields(home, note))

    def _search(self, home: _Address, op: SearchOp, listings: _Listings) -> Result:
        keep = _Filter(home.space, op.filter)
        query = (op.query or "").strip()
        end = op.offset + op.limit
        if query and op.limit:
            notes = _ranked(home, query, end, keep, listings)
        else:
            notes = [note for note in listings.of(home) if keep(note)]
            _tell_cut(len(notes), end)
        keep.check()
        return [
            _QuietSearchItem(**self._fields(home, note), score=note.score)
            for note in notes[op.offset : end]
        ]

    def _list_namespaces(
        self, home: _Address, op: ListNamespacesOp, listings: _Listings
    ) -> Result:
        found = {
            self._namespace(home.person, note.space)
            for note in listings.of(home)
            if home.person is None or len(note.space) >= self._position()
        }
        for condition in op.match_conditions or ():
            found = {labels for labels in found if _fits(condition, labels)}
        if op.max_depth is not None:
            found = {labels[: op.max_depth] for labels in found}
        end = op.offset + op.limit
        _tell_cut(len(found), end)
        return sorted(found)[op.offset : end]

    def _fields(self, home: _Address, note: Note) -> dict[str, Any]:
        return {
            "namespace": self._namespace(home.person, note.space),
            "key": note.key,
            "value": _value_of(note),
            "created_at": note.created_at,
            "updated_at": note.updated_at,
        }

    # --- for the tools ---

    def _tools(
        self, user_id: object, space: tuple[str, ...], recall_limit: int
    ) -> shared.MemoryTools:
        """The three tools for the person of this run."""
        if isinstance(self._source, Notes):
            if user_id is not None and owner_hash(str(user_id)) != self._source._owner:
                raise NoPersonError(
                    "This store holds the notes of one person, and the user_id of this run is somebody else. "
                    "Nothing was opened."
                )
            notes = self._source
        else:
            if not isinstance(user_id, str) or not user_id.strip():
                raise NoPersonError(
                    "This run has no user, so no notes were opened. Pass the user's id as text: "
                    'config={"configurable": {"user_id": ...}}'
                )
            if len(space) < self._position():
                raise ValueError(
                    f"memory_tools(space=...) needs at least {self._position()} label(s), the ones in front of the "
                    "user's id in the store's namespaces"
                )
            notes = self._source.for_user(_check_person(user_id))
        searchable = _SearchableNotes(notes._people, notes._user)
        return shared.MemoryTools(searchable, space=space, recall_limit=recall_limit)


# --- the tools ---


def memory_tools(
    *, space: Sequence[str] = ("memories",), recall_limit: int = 5
) -> list[BaseTool]:
    """Remember, recall and forget, for ``create_agent(..., tools=memory_tools(), store=SmartMemoryStore(...))``.

    The person is ``configurable.user_id`` of the run. No tool has an argument for it, so the model cannot choose.

    ``space`` is the namespace the tools use, without the person: with ``user_label=1`` the default is
    ``("memories", user_id)``. A note saved by a tool has the value ``{"text": ...}``. Correcting an item replaces its
    whole value, so give the tools a space of their own when the app keeps other fields.
    """
    labels = tuple(space)
    _check_labels(GetOp(space, "space"))  # type: ignore[arg-type]

    def tools(runtime: ToolRuntime) -> shared.MemoryTools:
        store = runtime.store
        if not isinstance(store, SmartMemoryStore):
            raise MemoriesError(
                "The memory tools need a SmartMemoryStore. Pass store=SmartMemoryStore(...) to create_agent or compile."
            )
        user_id = (runtime.config.get("configurable") or {}).get("user_id")
        return store._tools(user_id, labels, recall_limit)

    def remember(
        text: Annotated[str, _about(shared.REMEMBER, "text")],
        runtime: ToolRuntime,
        note_id: Annotated[str | None, _about(shared.REMEMBER, "note_id")] = None,
    ) -> str:
        return _answer(tools(runtime).remember(text, note_id))

    def recall(
        query: Annotated[str, _about(shared.RECALL, "query")], runtime: ToolRuntime
    ) -> str:
        return _answer(tools(runtime).recall(query))

    def forget(
        note_id: Annotated[str, _about(shared.FORGET, "note_id")], runtime: ToolRuntime
    ) -> str:
        return _answer(tools(runtime).forget(note_id))

    return [
        _tool(shared.REMEMBER, remember),
        _tool(shared.RECALL, recall),
        _tool(shared.FORGET, forget),
    ]


def _about(spec: shared.ToolSpec, argument: str) -> str:
    return str(spec.parameters["properties"][argument]["description"])


def _tool(spec: shared.ToolSpec, run: Callable[..., str]) -> BaseTool:
    return StructuredTool.from_function(
        run, name=spec.name, description=spec.description, handle_tool_error=True
    )


def _answer(result: shared.ToolResult) -> str:
    """The words for the model. ``handle_tool_error`` turns the exception into a message with the status "error"."""
    if result.is_error:
        raise ToolException(result.text)
    return result.text


# --- helpers ---


@dataclass(frozen=True)
class _Address:
    """One person's notes and the labels inside them. ``person`` is None in an app for one person."""

    person: str | None = field(repr=False)
    notes: Notes
    space: tuple[str, ...]


class _Listings:
    """Each person's notes, read at most once per batch, so its reads see one state."""

    def __init__(self) -> None:
        self._notes: dict[str | None, NoteList] = {}

    def of(self, home: _Address) -> NoteList:
        """Oldest first, grouped by namespace, which is the order of ``InMemoryStore``."""
        if home.person not in self._notes:
            notes = home.notes.list()
            spaces = list(dict.fromkeys(note.space for note in notes))
            order = {space: n for n, space in enumerate(spaces)}
            notes = sorted(notes, key=lambda note: order[note.space])
            self._notes[home.person] = notes
        return self._notes[home.person]


class _SearchableNotes(Notes):
    """Notes whose search leaves out the items that were saved without searchable text."""

    def search(self, query: str, **options: Any) -> NoteList:
        return super().search(query, where=_is_searchable, **options)


class _Filter:
    """Keeps the notes of a space whose value fits the filter. ``check`` raises when the filter could not be applied."""

    def __init__(
        self, space: tuple[str, ...], wanted: Mapping[str, Any] | None
    ) -> None:
        self._space = space
        self._wanted = dict(wanted or {})
        self._failed = False

    def __call__(self, note: Note) -> bool:
        if note.space[: len(self._space)] != self._space:
            return False
        value = _value_of(note)
        try:
            pairs = self._wanted.items()
            return all(_equals(value.get(name), want) for name, want in pairs)
        except (TypeError, ValueError, OverflowError):
            # The error itself can carry a value, so it is not passed on.
            self._failed = True
            return False

    def check(self) -> None:
        if self._failed:
            raise InvalidNoteError(
                "The filter could not be applied. It has an unknown operator, or it compares a field that is no number "
                "in one of the items. Known: $eq, $ne, $gt, $gte, $lt, $lte."
            )


_OPERATORS: dict[str, Callable[[Any, Any], bool]] = {
    "$eq": lambda value, other: bool(value == other),
    "$ne": lambda value, other: bool(value != other),
    "$gt": lambda value, other: float(value) > float(other),
    "$gte": lambda value, other: float(value) >= float(other),
    "$lt": lambda value, other: float(value) < float(other),
    "$lte": lambda value, other: float(value) <= float(other),
}


def _equals(value: Any, wanted: Any) -> bool:
    """Compare as ``InMemoryStore`` does: operators, nested fields, lists item by item."""
    if isinstance(wanted, Mapping):
        if any(str(name).startswith("$") for name in wanted):
            if not wanted.keys() <= _OPERATORS.keys():
                raise ValueError("unknown operator")
            return all(_OPERATORS[name](value, other) for name, other in wanted.items())
        return isinstance(value, dict) and all(
            _equals(value.get(name), other) for name, other in wanted.items()
        )
    if isinstance(wanted, (list, tuple)):
        return (
            isinstance(value, list)
            and len(value) == len(wanted)
            and all(map(_equals, value, wanted))
        )
    return bool(value == wanted)


def _ranked(
    home: _Address, query: str, end: int, keep: _Filter, listings: _Listings
) -> NoteList:
    """The best matches, then the items without searchable text when there is room, as ``InMemoryStore`` does."""
    size = min(end, MAX_RESULTS)
    search = partial(home.notes.search, query, limit=size, space=home.space)
    found = search(where=lambda note: _is_searchable(note) and keep(note))
    if len(found) < size:
        rest = [n for n in listings.of(home) if not _is_searchable(n) and keep(n)]
        return found + rest
    if end > size:
        logger.warning(
            "A search was cut: it ranks the best %d items, and more may match.", size
        )
    return found


def _tell_cut(count: int, end: int) -> None:
    if count > end:
        logger.warning(
            "A listing was cut at its limit: %d more item(s) fit and were not returned. Use offset or a higher limit.",
            count - end,
        )


def _run_writes(writes: list[Callable[[], Any]]) -> None:
    done = 0
    try:
        for write in writes:
            write()
            done += 1
    finally:
        if 0 < done < len(writes):
            logger.warning(
                "A batch stopped at a failed write: %d of %d writes were done and stay.",
                done,
                len(writes),
            )


def _check_labels(op: Op) -> None:
    """LangGraph's own check. It reads a plain text as a row of one-letter labels, so that is refused first."""
    paths = [getattr(op, "namespace", ()), getattr(op, "namespace_prefix", ())]
    paths += [c.path for c in getattr(op, "match_conditions", None) or ()]
    if any(isinstance(path, str) for path in paths):
        raise InvalidNamespaceError("A namespace is a tuple of labels, not one text.")
    validate_op_namespace(op)


def _check_person(person: str) -> str:
    if person == "*":
        raise NoPersonError('"*" names no person, so nothing was opened.')
    return person


def _check_key(key: object) -> None:
    if not isinstance(key, str) or not key.strip():
        raise InvalidNoteError("An item needs a key that is not empty.")


def _check_window(op: SearchOp | ListNamespacesOp) -> None:
    if op.limit < 0 or op.offset < 0:
        raise InvalidNoteError("limit and offset cannot be negative.")
    if isinstance(op, SearchOp) and op.query and op.offset >= MAX_RESULTS:
        raise InvalidNoteError(
            f"A search with a query ranks the best {MAX_RESULTS} items, so offset must be lower."
        )


def _fits(condition: MatchCondition, labels: tuple[str, ...]) -> bool:
    path = tuple(condition.path)
    if condition.match_type not in ("prefix", "suffix"):
        raise ValueError(f"Unsupported match type: {condition.match_type}")
    if len(labels) < len(path):
        return False
    start = 0 if condition.match_type == "prefix" else len(labels) - len(path)
    part = labels[start : start + len(path)]
    return all(want in ("*", label) for want, label in zip(path, part, strict=True))


# --- values and their searched text ---


def _json_value(value: Any) -> dict[str, Any]:
    """A copy of the value as it will be read back, or an error when JSON cannot hold it."""
    try:
        if isinstance(value, Mapping):
            text = json.dumps(_json_copy(value), ensure_ascii=False, allow_nan=False)
            copy: dict[str, Any] = json.loads(text.encode())
            return copy
    except (TypeError, ValueError, RecursionError):
        pass
    raise InvalidNoteError("A value must be a dict of plain JSON with text keys.")


def _json_copy(value: Any) -> Any:
    if isinstance(value, Mapping):
        # json.dumps would quietly turn the key 1 into "1".
        if not all(isinstance(name, str) for name in value):
            raise TypeError("a key is not text")
        return {name: _json_copy(part) for name, part in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_copy(part) for part in value]
    return value


def _value_of(note: Note) -> dict[str, Any]:
    """The saved value. A note saved by a tool has none, its text is the value."""
    value = note.data.get("value")
    return value if isinstance(value, dict) else {"text": note.text}


def _is_searchable(note: Note) -> bool:
    return note.data.get("searchable") is not False


def _searched_text(value: dict[str, Any], index: Any) -> str:
    """What a search looks at: the whole value, the fields in ``index``, or nothing for ``False``."""
    if index is False:
        return ""
    if index is None:
        parts = list(_lines(value))
    elif isinstance(index, (list, tuple)) and all(isinstance(p, str) for p in index):
        parts = []
        for path in index:
            if path == "$":
                parts += _lines(value)
            else:
                parts += get_text_at_path(value, tokenize_path(path))
    else:
        raise InvalidNoteError("index must be False or a list of field paths.")
    return "\n".join(parts).replace("\x00", " ").strip()


def _lines(value: Any, name: str = "") -> Iterator[str]:
    """One line per text or number, with the names of its fields, as a question may ask for either."""
    if isinstance(value, dict):
        for key, part in value.items():
            named = name if key in _PLAIN_FIELDS else f"{name} {key}".strip()
            yield from _lines(part, named)
    elif isinstance(value, list):
        for part in value:
            yield from _lines(part, name)
    elif value is not None and str(value).strip():
        yield f"{name}: {value}" if name else str(value)


# --- items that do not print their value ---


def _plain_item(base: type[Item], fields: dict[str, Any]) -> Item:
    return base(**fields)


def _quiet(base: type[Item]) -> Any:
    """LangGraph's item class, printed without the value.

    It keeps the name of its base, because LangGraph saves an item in a checkpoint under the name of its class.
    """

    def show(self: Item) -> str:
        return f"{base.__name__}(namespace={self.namespace!r}, key={self.key!r}, value=<hidden>)"

    def reduce(self: Item) -> tuple[Any, ...]:
        names = ("namespace", "key", "value", "created_at", "updated_at", "score")
        fields = {n: getattr(self, n) for n in names if hasattr(self, n)}
        return _plain_item, (base, fields)

    parts = {
        "__slots__": (),
        "__module__": base.__module__,
        "__repr__": show,
        "__reduce__": reduce,
    }
    return type(base.__name__, (base,), parts)


_QuietItem = _quiet(Item)
_QuietSearchItem = _quiet(SearchItem)
