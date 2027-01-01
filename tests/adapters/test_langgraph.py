"""DIST-ADAPTER-LANGGRAPH-1: the frozen expectations G1 to G4 and C3, and the contract of a LangGraph store.

C1 and C2 need a real model and are run by hand. Their result is in the unit's report.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import pickle
import re
import socket
from dataclasses import replace
from typing import Any, TypedDict

import pytest

pytest.importorskip("langgraph")

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode
from langgraph.runtime import get_runtime
from langgraph.store.base import (
    GetOp,
    InvalidNamespaceError,
    ListNamespacesOp,
    MatchCondition,
    PutOp,
    SearchOp,
)
from langgraph.store.memory import InMemoryStore

from smartmemory_client.integrations import (
    InvalidNoteError,
    Memories,
    MemoriesError,
    MemoryUnavailableError,
    NoPersonError,
    SharedWorkspaceError,
)
from smartmemory_client.integrations._tools import FORGET, NO_MATCH, NOTHING_SAVED, RECALL, REMEMBER  # fmt: skip
from smartmemory_client.integrations.langgraph import SmartMemoryStore, memory_tools
from tests.adapters import expectations as ex
from tests.adapters.test_shared import _save_outside

KEY = "sk_secret"
SUBJECTS = {way: f"{__name__}:{way}_subject" for way in ("invoke", "ainvoke")}
ALICE, BOB = ("memories", "alice"), ("memories", "bob")


# --- G1: E1 to E9 through a compiled graph ---


class _Call(TypedDict):
    do: dict[str, Any]
    got: list[Any]


def _home(do: dict[str, Any]) -> tuple[str, str]:
    return ("memories", do["user"])


def _node(state: _Call) -> dict[str, Any]:
    store, do = get_runtime().store, state["do"]
    if do["name"] == "save":
        store.put(_home(do), do["key"], {"text": do["text"]})
    elif do["name"] == "forget":
        store.delete(_home(do), do["key"])
    elif do["name"] == "read":
        item = store.get(_home(do), do["key"])
        return {"got": [item and item.value["text"]]}
    else:
        hits = store.search(_home(do), query=do.get("query"), limit=do["limit"])
        return {"got": [hit.value["text"] for hit in hits]}
    return {"got": []}


async def _anode(state: _Call) -> dict[str, Any]:
    store, do = get_runtime().store, state["do"]
    if do["name"] == "save":
        await store.aput(_home(do), do["key"], {"text": do["text"]})
    elif do["name"] == "forget":
        await store.adelete(_home(do), do["key"])
    elif do["name"] == "read":
        item = await store.aget(_home(do), do["key"])
        return {"got": [item and item.value["text"]]}
    else:
        hits = await store.asearch(_home(do), query=do.get("query"), limit=do["limit"])
        return {"got": [hit.value["text"] for hit in hits]}
    return {"got": []}


class GraphSubject:
    """The store, used only from inside a node of a graph."""

    def __init__(self, target: ex.Target, node: Any) -> None:
        self.memories = ex.open_memories(target)
        self.by_ainvoke = node is _anode
        store = SmartMemoryStore(self.memories, user_label=1)
        graph = StateGraph(_Call).add_node("node", node).add_edge(START, "node")
        self.graph = graph.compile(store=store)

    def _run(self, name: str, user: str, **do: Any) -> list[Any]:
        state = {"do": {"name": name, "user": user, **do}, "got": []}
        if self.by_ainvoke:
            return asyncio.run(self.graph.ainvoke(state))["got"]
        return self.graph.invoke(state)["got"]

    def save(self, user: str, key: str, text: str) -> None:
        self._run("save", user, key=key, text=text)

    def forget(self, user: str, key: str) -> None:
        self._run("forget", user, key=key)

    def recall(self, user: str, question: str, limit: int) -> list[str]:
        return self._run("search", user, query=question, limit=limit)

    def texts(self, user: str) -> list[str]:
        return self._run("search", user, limit=1000)

    def read(self, user: str, key: str) -> str | None:
        return self._run("read", user, key=key)[0]

    def close(self) -> None:
        self.memories.close()


def invoke_subject(target: ex.Target) -> GraphSubject:
    return GraphSubject(target, _node)


def ainvoke_subject(target: ex.Target) -> GraphSubject:
    return GraphSubject(target, _anode)


@pytest.fixture(params=list(SUBJECTS))
def way(request: pytest.FixtureRequest) -> str:
    return SUBJECTS[request.param]


def _run(way: str, target: ex.Target, step: str, **options: str) -> dict[str, Any]:
    """Run a step in a new process and check E9 on everything it logged."""
    ran = ex.run_step(way, target, step, **options)
    assert ex.leaks(ran.log, os.getenv("SMARTMEMORY_API_KEY", "")) == []
    return ran.result


def _failed(way: str, target: ex.Target, *words: str, **options: str) -> None:
    result = _run(way, target, "failures", **options)
    assert ex.wrong_failures(result, *words) == []
    told = "".join(got["message"] + got["printed"] for got in result.values())
    assert ex.leaks(told, os.getenv("SMARTMEMORY_API_KEY", "")) == []


def test_g1_questions_replaced_and_deleted_in_new_processes(way, target) -> None:
    """E1, E2, E3, E9, Q1 to Q8."""
    assert ex.wrong_look(_run(way, target, "save")) == []
    if target.mode == "hosted":
        _save_outside(target, ex.ALICE, ex.LOCKER)
    asked = _run(way, target, "ask")
    assert ex.wrong_answers(asked) == [] and ex.wrong_look(asked) == []
    print(f"{target.mode}: {ex.KNOWN_GAP} -> {asked['known_gap']}")
    again = _run(way, target, "delete_again")
    assert again["read"] == "The door is painted blue."
    assert again["recall"][:1] == ["The door is painted blue."]
    assert not any("4417" in text for text in again["recall"])


def test_g1_two_people_at_the_same_time(way, target) -> None:
    """E4."""
    assert ex.wrong_people(_run(way, target, "two_people")) == []


def test_g1_killed_right_after_a_save(way, target) -> None:
    """E6, and E8 before it."""
    assert _run(way, target, "empty") == {"recall": [], "texts": []}
    ex.save_and_kill(way, target)
    assert _run(way, target, "empty")["texts"] == [ex.LISBON]


def test_g1_lite_folder_that_cannot_be_opened(way, lite) -> None:
    """E7."""
    with open(lite.folder, "w"):
        pass
    _failed(way, lite, "could not be reached")


def test_g1_lite_without_the_language_file(way, lite) -> None:
    """E7."""
    _failed(way, lite, "smartmemory-core install-models", without="en_core_web_sm")


def test_g1_hosted_closed_port(way, monkeypatch) -> None:
    """E7. Needs no service."""
    monkeypatch.setenv("SMARTMEMORY_API_KEY", KEY)
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        address = f"http://127.0.0.1:{free.getsockname()[1]}"
    target = ex.Target("hosted", base_url=address, workspaces={ex.ALICE: "ws"})
    _failed(way, target, "could not be reached")


def test_g1_hosted_refused(way, hosted, monkeypatch) -> None:
    """E5 and E7: an unknown workspace, Bob in Alice's workspace, and a wrong key."""
    nobody = replace(hosted, workspaces={ex.ALICE: "ws_nobody_has_this"})
    _failed(way, nobody, "workspace is unknown", "403")
    _run(way, hosted, "save")
    swapped = replace(hosted, workspaces={ex.ALICE: hosted.workspaces[ex.BOB]})
    _failed(way, swapped, "another person")
    monkeypatch.setenv("SMARTMEMORY_API_KEY", "sk_this_key_is_not_known")
    _failed(way, hosted, "refused the key", "401")


# --- G2: the same operations on LangGraph's own store ---


@pytest.fixture
def both(target):
    """Our store on a real place, and the one it has to behave like."""
    with ex.open_memories(target) as memories:
        yield SmartMemoryStore(memories, user_label=1), InMemoryStore()


@pytest.fixture
def memories(service):
    people = {"alice": "ws-a", "bob": "ws-b"}
    with Memories.hosted(workspace_for=people.get, api_key=KEY) as made:
        yield made


@pytest.fixture
def store(memories) -> SmartMemoryStore:
    """Our store on the fake service."""
    return SmartMemoryStore(memories, user_label=1)


TEAM = (*ALICE, "team")
VALUES: list[tuple[tuple[str, ...], str, dict[str, Any] | None]] = [
    (ALICE, "one", {"n": 1, "color": "red", "at": {"city": "Oslo", "zip": 150}}),
    (ALICE, "two", {"n": 2, "color": "blue", "tags": ["a", "b"], "none": None}),
    (TEAM, "one", {"n": 3, "color": "red", "text": 'Ærø "quoted"\n\x00 end'}),
    (ALICE, "three", {"n": 2.5, "color": "red", "on": True}),
    (BOB, "one", {"n": 9, "color": "red"}),
    (ALICE, "gone", {"n": 7}),
    (ALICE, "one", {"n": 1, "color": "green", "at": {"city": "Lisbon", "zip": 150}}),
    (ALICE, "gone", None),
    (ALICE, "never", None),
    ((*ALICE, "a", "b"), "deep", {"n": 4, "nested": [{"x": [1, 2.0, None]}], "e": {}}),
    (ALICE, "empty", {"n": 0}),
]
FILTERS: list[dict[str, Any] | None] = [
    None,
    {},
    {"color": "red"},
    {"n": {"$eq": 2}},
    {"n": {"$ne": 2}},
    {"n": {"$gt": 2}},
    {"n": {"$gte": 2}},
    {"n": {"$lt": 2.5}},
    {"n": {"$lte": 2.5}},
    {"n": {"$gt": 0, "$lt": 3}, "color": "red"},
    {"at": {"zip": 150}},
    {"at": {"zip": {"$gt": 100}, "city": "Lisbon"}},
    {"tags": ["a", "b"]},
    {"tags": ("a", {"$ne": "a"})},
    {"tags": ["a"]},
    {"missing": None},
    {"missing": {"$ne": 1}},
]


def _prefix(*path: str) -> MatchCondition:
    return MatchCondition("prefix", path)


READS = [
    *(GetOp(where, key) for where, key, _ in VALUES),
    GetOp(ALICE, "missing"),
    *(SearchOp(ALICE, filter=wanted, limit=50) for wanted in FILTERS),
    *(SearchOp(where, limit=50) for where in (BOB, TEAM, (*ALICE, "a"), (*ALICE, "x"))),
    *(SearchOp(ALICE, limit=n, offset=at) for n in (0, 1, 3, 50) for at in (0, 2, 50)),
    SearchOp(ALICE, filter={"color": {"$ne": "red"}}, limit=1, offset=1),
    *(ListNamespacesOp((_prefix(*ALICE),), depth, 50) for depth in (None, 1, 2, 3)),
    ListNamespacesOp((_prefix(*ALICE),), None, 1, 1),
    ListNamespacesOp((_prefix("*", "alice"), MatchCondition("suffix", ("b",))), None),
    ListNamespacesOp((_prefix(*ALICE), MatchCondition("suffix", ("*", "b"))), None),
    ListNamespacesOp((_prefix(*ALICE, "*", "b"),), None),
    ListNamespacesOp((_prefix(*BOB),), None),
]


def _plain(result: Any) -> Any:
    """Namespace, key and value. The times differ between two stores."""
    if isinstance(result, list):
        return [_plain(part) for part in result]
    if result is None or isinstance(result, tuple):
        return result
    return result.namespace, result.key, result.value


def _same(both, ops: list[Any]) -> list[Any]:
    """Run the operations as one batch on both stores. They must answer the same."""
    ours, theirs = (_plain(store.batch(ops)) for store in both)
    for op, our, their in zip(ops, ours, theirs, strict=True):
        assert our == their, op
    return ours


def test_g2_the_same_operations_give_the_same_answers(both) -> None:
    for where, key, value in VALUES:
        _same(both, [PutOp(where, key, value)])
    answers = _same(both, READS)
    assert answers[0] == (ALICE, "one", VALUES[6][2])
    found = {json.dumps(op.filter): len(a) for op, a in zip(READS, answers, strict=True) if isinstance(op, SearchOp)}  # fmt: skip
    assert found['{"color": "red"}'] == 2 and found['{"n": {"$gt": 2}}'] == 3


def test_g2_reads_and_writes_in_one_batch(both) -> None:
    """Reads answer from before the writes, and the last write to an item wins."""
    _same(both, [PutOp(ALICE, "kept", {"n": 0}), PutOp(ALICE, "old", {"n": 1})])
    look = [GetOp(ALICE, "old"), GetOp(ALICE, "new"), SearchOp(ALICE, limit=50)]
    mixed = [
        PutOp(ALICE, "old", {"n": 2}),
        *look,
        PutOp(ALICE, "new", {"n": 3}),
        PutOp(BOB, "new", {"n": 4}),
        PutOp(ALICE, "old", None),
        PutOp(ALICE, "new", {"n": 5}),
        PutOp(ALICE, "back", None),
        PutOp(ALICE, "back", {"n": 6}),
        *look,
        SearchOp(BOB),
    ]
    before = _same(both, mixed)
    assert before[1] == before[10] == (ALICE, "old", {"n": 1})
    after = _same(both, [*look, SearchOp(BOB)])
    assert after[0] is None and after[1] == (ALICE, "new", {"n": 5})
    ours, theirs = (asyncio.run(store.abatch(mixed)) for store in both)
    assert _plain(ours) == _plain(theirs)


def _letters(texts: list[str]) -> list[list[float]]:
    """A toy embedding: one place per word."""
    words = ["lisbon", "kyoto", "rex", "secret"]
    return [[float(w in t.lower()) for w in words] + [0.01] for t in texts]


def test_g2_index_decides_what_a_search_looks_at(target) -> None:
    """``index=False`` and fields that hold nothing: no score, and only after the matches, as in InMemoryStore."""
    index = {"dims": 5, "embed": _letters, "fields": ["$"]}
    with ex.open_memories(target) as memories:
        stores = (SmartMemoryStore(memories, user_label=1), InMemoryStore(index=index))
        for store in stores:
            store.put(ALICE, "home", {"text": "I live in Lisbon."})
            store.put(ALICE, "hidden", {"text": "I live in Lisbon."}, index=False)
            both = {"title": "My dog is called Rex.", "body": "I live in Lisbon."}
            store.put(ALICE, "dog", both, index=["title"])
            store.put(ALICE, "nothing", both, index=["missing"])
            hits = store.search(ALICE, query="Who lives in Lisbon?", limit=10)
            assert hits[0].key == "home" and hits[0].score > 0
            assert [h.key for h in hits if h.score is None] == ["hidden", "nothing"]
            assert [h.value for h in hits if h.key == "nothing"] == [both]
            hits = store.search(ALICE, query="Who lives in Lisbon?", limit=1)
            assert [hit.key for hit in hits] == ["home"]
            hits = store.search(ALICE, query="What is my dog called? Rex?", limit=1)
            assert [hit.key for hit in hits] == ["dog"]
        ours = stores[0].search(ALICE, query="Who lives in Lisbon?", limit=10)
        assert "dog" not in [hit.key for hit in ours], "its body is not searched"
        ours = stores[0].search(ALICE, query="LangGraph item without searchable text")
        hidden = [hit.score for hit in ours if hit.key in ("hidden", "nothing")]
        assert hidden == [None, None]


def test_values_come_back_whole_and_exact(both) -> None:
    value = {
        "text": "  spaces stay  ",
        "deep": {
            "a": [[], {}, [None, True, 1, 1.0, -0.5, 10**30, "€ 👩‍🚀 \u2028 \x00"]]
        },
        "searchable": False,
        "value": {"value": 1},
        "": "an empty name",
    }
    for store in both:
        store.put(ALICE, "v", value)
        value["deep"]["a"].append("changed after the save")
        got = store.get(ALICE, "v").value
        if store is both[0]:
            assert repr(got["deep"]["a"][2]) == repr(value["deep"]["a"][2])
            assert len(got["deep"]["a"]) == 3
        value["deep"]["a"].pop()
        store.put(ALICE, "v", {})
        assert store.get(ALICE, "v").value == {}


# --- G3 and G4 ---


@pytest.mark.parametrize(
    "call",
    [
        lambda s: s.search(("memories",), query="Where do I live?"),
        lambda s: s.search((), limit=5),
        lambda s: s.list_namespaces(),
        lambda s: s.list_namespaces(prefix=("memories",)),
        lambda s: s.list_namespaces(prefix=("memories", "*")),
        lambda s: s.list_namespaces(suffix=("alice",)),
        lambda s: s.search(("memories", "*")),
        lambda s: s.search(("memories", " ")),
        lambda s: s.get(("memories",), "home"),
        lambda s: s.put(("memories",), "home", {"text": ex.LISBON}),
        lambda s: s.delete(("memories",), "home"),
        lambda s: s.batch([PutOp(ALICE, "new", {"n": 1}), SearchOp(("memories",))]),
    ],
)
def test_g3_without_a_person_everything_is_refused(store, service, call) -> None:
    store.put(ALICE, "home", {"text": ex.LISBON})
    service.calls.clear()
    with pytest.raises(NoPersonError):
        call(store)
    assert service.calls == []


def test_g3_by_ainvoke_and_in_abatch(store) -> None:
    for call in (store.asearch(("memories",), query="live"), store.alist_namespaces()):
        with pytest.raises(NoPersonError):
            asyncio.run(call)


def test_g4_the_same_text_under_two_namespaces_is_two_notes(both) -> None:
    store, _ = both
    work = (*ALICE, "work")
    for where in (ALICE, work):
        store.put(where, "home", {"text": ex.LISBON})
    hits = store.search(ALICE, query="Where do I live?")
    assert sorted(hit.namespace for hit in hits) == [ALICE, work]
    store.delete(ALICE, "home")
    assert store.get(ALICE, "home") is None
    hits = store.search(ALICE, query="Where do I live?")
    assert [(hit.namespace, hit.value["text"]) for hit in hits] == [(work, ex.LISBON)]


# --- what LangGraph checks only in put and search ---


@pytest.mark.parametrize("labels", [("memories", "alice", "a.b"), (*ALICE, ""), (*ALICE, 7), "memories"])  # fmt: skip
def test_every_operation_of_a_batch_is_checked_before_the_first_runs(
    store, service, labels
) -> None:
    for op in (
        GetOp(labels, "k"),
        PutOp(labels, "k", {"n": 1}),
        PutOp(labels, "k", None),
        SearchOp(labels),
        ListNamespacesOp((_prefix(*ALICE), MatchCondition("prefix", labels))),
    ):
        with pytest.raises(InvalidNamespaceError):
            store.batch([PutOp(ALICE, "first", {"n": 1}), op])
    assert service.calls == []


@pytest.mark.parametrize(
    ("op", "error"),
    [
        (PutOp(ALICE, "k", {"n": float("nan")}), InvalidNoteError),
        (PutOp(ALICE, "k", {"n": {1: "a"}}), InvalidNoteError),
        (PutOp(ALICE, "k", {"n": object()}), InvalidNoteError),
        (PutOp(ALICE, "k", {"n": "\ud800"}), InvalidNoteError),
        (PutOp(ALICE, "k", ["n"]), InvalidNoteError),
        (PutOp(ALICE, "k", {"n": 1}, index="n"), InvalidNoteError),
        (PutOp(ALICE, "k", {"n": 1}, ttl=5), NotImplementedError),
        (PutOp(ALICE, "", {"n": 1}), InvalidNoteError),
        (GetOp(ALICE, None), InvalidNoteError),
        (SearchOp(ALICE, limit=-1), InvalidNoteError),
        (SearchOp(ALICE, query="live", offset=500), InvalidNoteError),
        ("no operation", ValueError),
    ],
)
def test_what_cannot_be_kept_or_answered_is_refused(store, service, op, error) -> None:
    with pytest.raises(error):
        store.batch([PutOp(ALICE, "first", {"n": 1}), op])
    assert service.calls == []


@pytest.mark.parametrize("wanted", [{"text": {"$gt": 1}}, {"missing": {"$lt": 1}}, {"text": {"$like": "a"}}])  # fmt: skip
@pytest.mark.parametrize("query", [None, "live"])
def test_a_filter_that_cannot_be_applied_is_an_error_without_the_value(
    store, wanted, query
) -> None:
    other = InMemoryStore()
    for each in (store, other):
        each.put(ALICE, "home", {"text": ex.OSLO})
    with pytest.raises((TypeError, ValueError)):
        other.search(ALICE, filter=wanted)
    with pytest.raises(InvalidNoteError) as caught:
        store.search(ALICE, filter=wanted, query=query)
    assert caught.value.__context__ is None and "Oslo" not in str(caught.value)


def test_a_cut_listing_says_so(store, caplog) -> None:
    for n in range(3):
        store.put((*ALICE, f"s{n}"), "k", {"n": n})
    assert len(store.search(ALICE, limit=3)) == 3
    assert len(store.list_namespaces(prefix=ALICE)) == 3 and caplog.text == ""
    assert len(store.search(ALICE, limit=1, offset=1)) == 1
    assert "cut at its limit: 1 more item(s)" in caplog.text
    caplog.clear()
    assert len(store.list_namespaces(prefix=ALICE, limit=1)) == 1
    assert "cut at its limit: 2 more item(s)" in caplog.text


def test_a_failing_service_is_never_an_empty_answer(store, service, caplog) -> None:
    store.put(ALICE, "home", {"text": ex.OSLO})
    service.status = 503
    for call in (
        lambda: store.search(ALICE, query="live"),
        lambda: store.search(ALICE),
        lambda: store.get(ALICE, "home"),
        lambda: store.list_namespaces(prefix=ALICE),
        lambda: store.put(ALICE, "home", {"text": ex.LISBON}),
        lambda: store.delete(ALICE, "home"),
    ):
        with pytest.raises(MemoryUnavailableError, match="503") as caught:
            call()
        assert ex.leaks(str(caught.value), KEY) == []
    assert ex.leaks(caplog.text, KEY) == []


def test_a_batch_that_stops_halfway_says_how_far_it_came(
    store, service, caplog
) -> None:
    store.get(ALICE, "warm up")
    service.after_add = lambda item: setattr(
        service, "status", 503 if "two" in item["content"] else 0
    )
    writes = [PutOp(ALICE, text, {"text": text}) for text in ("one", "two", "three")]
    with pytest.raises(MemoryUnavailableError):
        store.batch(writes)
    assert "1 of 3 writes were done" in caplog.text


def test_two_people_on_one_workspace(service) -> None:
    """E5 in one process."""
    memories = Memories.hosted(workspace_for=lambda user: "ws", api_key=KEY)
    store = SmartMemoryStore(memories, user_label=1)
    store.put(ALICE, "home", {"text": ex.LISBON})
    for where in (BOB, ALICE):
        with pytest.raises(SharedWorkspaceError):
            store.search(where, query="live")


def test_nothing_prints_a_value_or_the_key(store) -> None:
    """E9. An item in a checkpoint or a pickle is still LangGraph's own."""
    store.put(ALICE, "home", {"text": ex.LISBON})
    got, hit = store.get(ALICE, "home"), store.search(ALICE, query="live")[0]
    for shown in (got, hit, [hit], store):
        assert ex.leaks(repr(shown) + str(shown), KEY) == []
    assert "'home'" in repr(got) and "user_label=1" in repr(store)
    for item in (got, hit):
        assert pickle.loads(pickle.dumps(item)) == item
    strict = JsonPlusSerializer(allowed_msgpack_modules=None)
    assert strict.loads_typed(strict.dumps_typed(got)) == got


def test_the_person_can_be_first_or_last(memories) -> None:
    first = SmartMemoryStore(memories, user_label=0)
    first.put(("alice", "notes", "x"), "k", {"n": 1})
    assert first.search(("alice",))[0].namespace == ("alice", "notes", "x")
    assert first.list_namespaces(prefix=("alice",)) == [("alice", "notes", "x")]
    last = SmartMemoryStore(memories, user_label=2)
    last.put(("app", "notes", "alice"), "k", {"n": 2})
    assert last.get(("app", "notes", "alice"), "k").value == {"n": 2}
    with pytest.raises(NoPersonError):
        last.search(("app", "notes"))


def test_a_store_for_one_person(memories) -> None:
    store = SmartMemoryStore(memories.for_user("alice"))
    store.put(("anything",), "home", {"text": ex.LISBON})
    assert [hit.namespace for hit in store.search(())] == [("anything",)]
    assert store.list_namespaces() == [("anything",)]
    assert memories.for_user("bob").list() == []


def test_a_store_needs_to_know_where_the_person_is(memories) -> None:
    for wrong in (
        lambda: SmartMemoryStore(memories),
        lambda: SmartMemoryStore(memories, user_label=-1),
        lambda: SmartMemoryStore(memories, user_label=True),
        lambda: SmartMemoryStore(memories.for_user("alice"), user_label=1),
    ):
        with pytest.raises(ValueError, match="user_label"):
            wrong()
    with pytest.raises(TypeError):
        SmartMemoryStore("./data", user_label=1)


# --- the tools, called as a model calls them ---


def _agent(store: Any, **options: Any) -> Any:
    graph = StateGraph(MessagesState).add_node("t", ToolNode(memory_tools(**options)))
    return graph.add_edge(START, "t").compile(store=store)


def _call(
    store: Any, user: Any, tool: str, args: dict[str, Any], **options: Any
) -> ToolMessage:
    call = {"name": tool, "args": args, "id": "1"}
    config = {"configurable": {} if user is None else {"user_id": user}}
    state = {"messages": [AIMessage("", tool_calls=[call])]}
    return _agent(store, **options).invoke(state, config)["messages"][-1]


def test_tools_remember_recall_replace_and_forget(target) -> None:
    with ex.open_memories(target) as memories:
        store = SmartMemoryStore(memories, user_label=1)
        question = {"query": "Where do I live?"}
        assert _call(store, "alice", "recall", question).content == NOTHING_SAVED
        saved = _call(store, "alice", "remember", {"text": ex.OSLO}).content
        note_id = re.search(r"is (\w+)\.$", saved)[1]
        _call(store, "alice", "remember", {"text": ex.LISBON, "note_id": note_id})
        told = _call(store, "alice", "recall", question).content
        assert ex.LISBON in told and note_id in told and "Oslo" not in told
        hits = store.search(ALICE, query="Where do I live?")
        assert [hit.value for hit in hits] == [{"text": ex.LISBON}]
        assert _call(store, "alice", "recall", {"query": "zebra?"}).content == NO_MATCH
        _call(store, "alice", "forget", {"note_id": note_id})
        assert _call(store, "alice", "recall", question).content == NOTHING_SAVED
        assert store.search(ALICE) == []


def test_the_model_is_given_the_declared_words() -> None:
    given = {tool.name: tool.description for tool in memory_tools()}
    assert given == {s.name: s.description for s in (REMEMBER, RECALL, FORGET)}


def test_c3_the_model_cannot_choose_the_person(store, service) -> None:
    store.put(ALICE, "home", {"text": ex.LISBON})
    store.put(BOB, "home", {"text": ex.KYOTO})
    alice = {"configurable": {"user_id": "alice"}}
    tricks = [
        {"user_id": "alice"},
        {"user": "alice", "namespace": list(ALICE), "space": list(ALICE)},
        {"runtime": {"config": alice}},
        {"config": alice},
    ]
    for trick in tricks:
        told = _call(store, "bob", "recall", {"query": "live", **trick}).content
        assert ex.KYOTO in told and "Lisbon" not in told
        _call(store, "bob", "forget", {"note_id": "nothing", **trick})
        _call(store, "bob", "remember", {"text": "x", "note_id": "home", **trick})
        assert store.get(ALICE, "home").value == {"text": ex.LISBON}
        store.put(BOB, "home", {"text": ex.KYOTO})
    for tool in memory_tools():
        arguments = set(tool.tool_call_schema.model_json_schema()["properties"])
        assert arguments <= {"text", "note_id", "query"}


@pytest.mark.parametrize("user", [None, "", " ", 7, "*"])
def test_tools_without_a_person_are_refused(store, service, user) -> None:
    for tool, args in (("recall", {"query": "q"}), ("remember", {"text": "t"}), ("forget", {"note_id": "n"})):  # fmt: skip
        with pytest.raises(NoPersonError):
            _call(store, user, tool, args)
    assert service.calls == []


def test_tools_of_a_store_for_one_person(memories) -> None:
    store = SmartMemoryStore(memories.for_user("alice"))
    _call(store, None, "remember", {"text": ex.LISBON})
    assert ex.LISBON in _call(store, "alice", "recall", {"query": "live"}).content
    with pytest.raises(NoPersonError):
        _call(store, "bob", "recall", {"query": "live"})


def test_tools_need_our_store_and_enough_labels(memories) -> None:
    with pytest.raises(MemoriesError, match="SmartMemoryStore"):
        _call(InMemoryStore(), "alice", "recall", {"query": "live"})
    deep = SmartMemoryStore(memories, user_label=2)
    with pytest.raises(ValueError, match="at least 2"):
        _call(deep, "alice", "recall", {"query": "live"})
    _call(deep, "alice", "remember", {"text": ex.LISBON}, space=("app", "notes"))
    assert len(deep.search(("app", "notes", "alice"))) == 1
    with pytest.raises(InvalidNamespaceError):
        memory_tools(space="memories")


def test_tools_tell_the_model_that_memory_failed(store, service, caplog) -> None:
    caplog.set_level(logging.INFO)
    store.put(ALICE, "home", {"text": ex.OSLO})
    service.status = 503
    for tool, args in (("recall", {"query": "live"}), ("remember", {"text": ex.OSLO}), ("forget", {"note_id": "home"})):  # fmt: skip
        told = _call(store, "alice", tool, args)
        assert told.status == "error" and "503" in told.content
        assert ex.leaks(told.content, KEY) == []
    assert ex.leaks(caplog.text, KEY) == []


def test_recall_leaves_out_what_is_not_indexed(store) -> None:
    store.put(ALICE, "blob", {"text": ex.LISBON}, index=False)
    query = {"query": "LangGraph item without searchable text, Lisbon"}
    assert _call(store, "alice", "recall", query).content == NO_MATCH
