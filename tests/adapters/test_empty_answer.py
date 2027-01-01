"""DIST-ADAPTER-EMPTY-ANSWER-1: "no notes are saved" is said only when the person has no note in any space.

The LangGraph store and tools keep notes under ("memories",), the LlamaIndex and Claude tools, block and hook read ().
"""

from __future__ import annotations

import pytest

pytest.importorskip("langgraph")
pytest.importorskip("llama_index.core")
pytest.importorskip("claude_agent_sdk")

import anyio  # noqa: E402

from smartmemory_client.integrations import Memories, MemoryTools  # noqa: E402
from smartmemory_client.integrations import claude_agent  # noqa: E402
from smartmemory_client.integrations._tools import (
    NO_MATCH,
    NOTHING_SAVED,
    NOTES_ELSEWHERE,
)  # noqa: E402
from smartmemory_client.integrations.langgraph import SmartMemoryStore  # noqa: E402
from smartmemory_client.integrations.llama_index import memory_tools  # noqa: E402
from tests.adapters import expectations as ex  # noqa: E402
from tests.adapters import test_claude_agent as claude  # noqa: E402
from tests.adapters import test_langgraph as graph  # noqa: E402
from tests.adapters import test_llama_index as llama  # noqa: E402

QUESTION = "Where do I live?"


@pytest.fixture(params=["lite", "fake"])
def memories(request: pytest.FixtureRequest):
    if request.param == "lite":
        with ex.open_memories(request.getfixturevalue("lite")) as made:
            yield made
        return
    request.getfixturevalue("service")
    workspaces = {ex.ALICE: "ws-a", ex.BOB: "ws-b"}
    with Memories.hosted(workspace_for=workspaces.get, api_key=claude.KEY) as made:
        yield made


def _root_answers(notes) -> dict[str, str]:
    """What each place that reads the space () tells the model. "" means that it adds nothing."""
    server = claude_agent.memory_server(notes)
    recalled, failed = anyio.run(claude._call, server, "recall", {"query": QUESTION})
    assert not failed
    tool = memory_tools(notes)[1].call(query=QUESTION)
    assert not tool.is_error
    block = llama._recalled(llama._memory(notes), QUESTION)
    return {
        "shared tool": MemoryTools(notes).recall(QUESTION).text,
        "claude tool": recalled,
        "claude hook": anyio.run(
            claude._hook, claude_agent.recall_hook(notes), QUESTION
        ),
        "llama tool": tool.content,
        "llama block": block,
    }


def _assert_told_elsewhere(answers: dict[str, str]) -> None:
    block = answers.pop("llama block")
    assert NOTES_ELSEWHERE in block and ex.LISBON not in block and "(id:" not in block
    assert answers == dict.fromkeys(answers, NOTES_ELSEWHERE)


def _assert_nothing_at_all(answers: dict[str, str]) -> None:
    assert answers.pop("claude hook") == ""
    assert "<smartmemory>" not in answers.pop("llama block")
    assert answers == dict.fromkeys(answers, NOTHING_SAVED)


def test_the_sentence_says_what_it_must() -> None:
    for words in (
        "Nothing is saved here",
        "another part of the app",
        "do not say that nothing is known",
    ):
        assert words in NOTES_ELSEWHERE
    assert NOTES_ELSEWHERE.count(".") == 1


def test_a_person_with_nothing_at_all(memories) -> None:
    _assert_nothing_at_all(_root_answers(memories.for_user(ex.ALICE)))
    store = SmartMemoryStore(memories, user_label=1)
    assert (
        graph._call(store, ex.ALICE, "recall", {"query": QUESTION}).content
        == NOTHING_SAVED
    )


def test_a_note_saved_by_langgraph_is_not_told_as_nothing(memories) -> None:
    store = SmartMemoryStore(memories, user_label=1)
    graph._call(store, ex.ALICE, "remember", {"text": ex.LISBON})
    notes = memories.for_user(ex.ALICE)
    _assert_told_elsewhere(_root_answers(notes))
    # Somebody else is not told about Alice's notes.
    _assert_nothing_at_all(_root_answers(memories.for_user(ex.BOB)))
    # A deleted note does not count.
    [note] = notes.list()
    assert notes.delete(note.key, space=note.space)
    _assert_nothing_at_all(_root_answers(notes))


def test_a_note_saved_by_the_other_adapters_is_not_told_as_nothing_by_langgraph(
    memories,
) -> None:
    saved = MemoryTools(memories.for_user(ex.ALICE)).remember(ex.LISBON)
    store = SmartMemoryStore(memories, user_label=1)
    told = graph._call(store, ex.ALICE, "recall", {"query": QUESTION})
    assert told.content == NOTES_ELSEWHERE and told.status == "success"
    assert ex.LISBON not in told.content and saved.note_id not in told.content
    assert (
        graph._call(store, ex.BOB, "recall", {"query": QUESTION}).content
        == NOTHING_SAVED
    )


def test_notes_here_that_do_not_match_are_still_told_as_no_match(memories) -> None:
    notes = memories.for_user(ex.ALICE)
    notes.put("food", ex.PEANUTS)
    notes.put("home", ex.LISBON, space=("memories",))
    assert MemoryTools(notes).recall("Unrelated zebra").text == NO_MATCH
