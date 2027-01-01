"""DIST-ADAPTER-LLAMAINDEX-1: the expectations through the LlamaIndex tools and ``memory.aget()``, L1 to L5.

L2 needs a real model and runs only with ``GROQ_API_KEY`` set and ``llama-index-llms-openai-like`` installed.
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import os
import re
import socket
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("llama_index.core", reason="the llama-index extra is not installed")

from llama_index.core.agent.workflow import FunctionAgent  # noqa: E402
from llama_index.core.base.llms.types import ToolCallBlock  # noqa: E402
from llama_index.core.llms import ChatMessage, MockFunctionCallingLLM  # noqa: E402
from llama_index.core.memory import Memory  # noqa: E402
from llama_index.core.storage.chat_store.base_db import MessageStatus  # noqa: E402

from smartmemory_client.integrations import Memories, MemoryUnavailableError  # noqa: E402
from smartmemory_client.integrations import _chat as _chat_module  # noqa: E402
from smartmemory_client.integrations._notes import _OwnPlace  # noqa: E402
from smartmemory_client.integrations._tools import FORGET, NO_MATCH, RECALL, REMEMBER  # noqa: E402
from smartmemory_client.integrations.llama_index import SmartMemoryBlock, memory_tools  # noqa: E402
from tests.adapters import expectations as ex  # noqa: E402

SUBJECT = "tests.adapters.test_llama_index:llama_subject"
MODULE = "tests.adapters.test_llama_index"
KEY = "sk_llama_index_test"
MODEL = "openai/gpt-oss-120b"
_NOTE_LINE = re.compile(r"^- (.*) \(id: [^)]*\)$", re.MULTILINE)


def _memory(notes, *, limit: int = 5, save_messages: bool = False, **options) -> Memory:
    block = SmartMemoryBlock(notes, recall_limit=limit, save_messages=save_messages)
    return Memory.from_defaults(memory_blocks=[block], **options)


def _recalled(memory: Memory, question: str | None) -> str:
    """Everything ``memory.aget()`` puts in front of the model, as one text."""
    return "\n".join(
        message.content or "" for message in asyncio.run(memory.aget(question))
    )


class LlamaSubject:
    """Saves and forgets with the tools, recalls through ``memory.aget()``. Lists and reads with the notes."""

    def __init__(self, target: ex.Target) -> None:
        self.memories = ex.open_memories(target)

    def _tool(self, user: str, name: str, **arguments: str) -> None:
        tools = {
            tool.metadata.name: tool
            for tool in memory_tools(self.memories.for_user(user))
        }
        output = tools[name].call(**arguments)
        if output.is_error:
            raise MemoryUnavailableError(output.content)

    def save(self, user: str, key: str, text: str) -> None:
        self._tool(user, "remember", text=text, note_id=key)

    def forget(self, user: str, key: str) -> None:
        self._tool(user, "forget", note_id=key)

    def recall(self, user: str, question: str, limit: int) -> list[str]:
        return _NOTE_LINE.findall(
            _recalled(_memory(self.memories.for_user(user), limit=limit), question)
        )

    def texts(self, user: str) -> list[str]:
        return [note.text for note in self.memories.for_user(user).list()]

    def read(self, user: str, key: str) -> str | None:
        note = self.memories.for_user(user).get(key)
        return note.text if note else None

    def close(self) -> None:
        self.memories.close()


llama_subject = LlamaSubject


def _run(target: ex.Target, step: str, **options: str) -> dict:
    ran = ex.run_step(SUBJECT, target, step, **options)
    assert ex.leaks(ran.log, os.getenv("SMARTMEMORY_API_KEY", "")) == []
    return ran.result


# --- L1: E1 to E9, in Lite and hosted, each step in its own process ---


def test_questions_replaced_and_deleted_in_new_processes(target: ex.Target) -> None:
    assert ex.wrong_look(_run(target, "save")) == []
    if target.mode == "hosted":
        _save_outside(target, ex.LOCKER)
    asked = _run(target, "ask")
    assert ex.wrong_answers(asked) == []
    assert ex.wrong_look(asked) == []
    print(
        f"{target.mode}: first notes {[q['answers']['5'][:1] for q in asked['questions']]}"
    )
    print(f"{target.mode}: {ex.KNOWN_GAP} -> {asked['known_gap']}")
    again = _run(target, "delete_again")
    assert again["read"] == "The door is painted blue."
    assert "The door is painted blue." in again["recall"]
    assert not any("4417" in text for text in again["recall"])


def _save_outside(target: ex.Target, text: str) -> None:
    """A note in Alice's own workspace that the adapter did not save."""
    from smartmemory_client import SmartMemoryClient

    client = SmartMemoryClient(
        base_url=target.base_url,
        token=os.environ["SMARTMEMORY_API_KEY"],
        workspace_id=target.workspaces[ex.ALICE],
    )
    client.add(text, use_pipeline=False, embed=True)
    client.close()


def test_two_people_at_the_same_time(target: ex.Target) -> None:
    assert ex.wrong_people(_run(target, "two_people")) == []


def test_killed_right_after_a_save(target: ex.Target) -> None:
    ex.save_and_kill(SUBJECT, target)
    assert _run(target, "empty")["texts"] == [ex.LISBON]


def test_a_new_person_gets_an_empty_answer(target: ex.Target) -> None:
    assert _run(target, "empty") == {"recall": [], "texts": []}


def _failed(target: ex.Target, *words: str, **options: str) -> None:
    result = _run(target, "failures", **options)
    assert ex.wrong_failures(result, *words) == []
    for got in result.values():
        assert (
            ex.leaks(
                got["message"] + got["printed"], os.getenv("SMARTMEMORY_API_KEY", "")
            )
            == []
        )


def test_lite_folder_that_cannot_be_opened(lite: ex.Target) -> None:
    Path(lite.folder).touch()
    _failed(lite, "could not be reached")


def test_lite_without_the_language_file(lite: ex.Target) -> None:
    _failed(lite, "smartmemory-core install-models", without="en_core_web_sm")


def test_hosted_wrong_key(hosted: ex.Target, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SMARTMEMORY_API_KEY", "sk_this_key_is_not_known")
    _failed(hosted, "refused the key", "401")


def test_hosted_unknown_workspace(hosted: ex.Target) -> None:
    _failed(
        ex.Target(
            "hosted",
            base_url=hosted.base_url,
            workspaces={ex.ALICE: "ws_nobody_has_this"},
        ),
        "403",
    )


def test_hosted_two_people_on_one_workspace(hosted: ex.Target) -> None:
    _run(hosted, "save")
    swapped = {ex.ALICE: hosted.workspaces[ex.BOB]}
    _failed(
        ex.Target("hosted", base_url=hosted.base_url, workspaces=swapped),
        "another person",
    )


# --- the block and the tools themselves ---


@pytest.fixture
def notes(target: ex.Target):
    """Alice's notes, in Lite and in hosted."""
    with ex.open_memories(target) as memories:
        yield memories.for_user(ex.ALICE)


@pytest.fixture
def hosted_notes(service):
    """Alice's notes on the fake service."""
    with Memories.hosted(workspace_for={"alice": "ws-a"}.get, api_key=KEY) as memories:
        yield memories.for_user("alice")


def test_the_block_is_never_shortened_and_never_cuts_a_note(hosted_notes) -> None:
    block = SmartMemoryBlock(hosted_notes)
    assert block.priority == 0
    assert asyncio.run(block.atruncate("- a whole note (id: x)", 3)) is None


def test_no_match_is_not_told_as_nothing_saved(hosted_notes) -> None:
    memory = _memory(hosted_notes)
    assert "<smartmemory>" not in _recalled(memory, "Where do I live?")
    hosted_notes.put("home", ex.LISBON)
    assert NO_MATCH in _recalled(memory, "Unrelated zebra")


def test_recall_asks_about_the_last_user_message(hosted_notes) -> None:
    hosted_notes.put("home", ex.LISBON)
    hosted_notes.put("food", ex.PEANUTS)
    history = [
        ChatMessage(role="user", content="allergic"),
        ChatMessage(role="assistant", content="allergic"),
        ChatMessage(role="user", content="live"),
        ChatMessage(role="assistant", content="allergic"),
    ]
    told = asyncio.run(SmartMemoryBlock(hosted_notes).aget(history))
    assert _NOTE_LINE.findall(told) == [ex.LISBON]


def test_the_tools_take_no_person_and_report_failure(hosted_notes, service) -> None:
    tools = memory_tools(hosted_notes)
    assert {
        t.metadata.name: sorted(t.metadata.get_parameters_dict()["properties"])
        for t in tools
    } == {
        "remember": ["note_id", "text"],
        "recall": ["query"],
        "forget": ["note_id"],
    }
    service.status = 503
    for tool, arguments in zip(
        tools, ({"text": ex.OSLO}, {"query": "live"}, {"note_id": "home"}), strict=True
    ):
        for output in (tool.call(**arguments), asyncio.run(tool.acall(**arguments))):
            assert output.is_error and "HTTP 503" in output.content
            assert ex.leaks(output.content, KEY) == []


def test_nothing_secret_in_a_printed_object(hosted_notes) -> None:
    hosted_notes.put("home", ex.LISBON)
    memory = _memory(hosted_notes)
    _recalled(memory, "live")
    printed = (
        repr(memory)
        + repr(memory.memory_blocks)
        + str(memory.memory_blocks)
        + repr(memory_tools(hosted_notes))
    )
    assert ex.leaks(printed, KEY) == []


# --- L3 and L4: chat that is flushed ---


def _small(notes, session: str, **options) -> Memory:
    """A memory whose window holds only a few sentences, so that older ones are flushed to the block."""
    return _memory(
        notes,
        session_id=session,
        token_limit=200,
        chat_history_token_ratio=0.3,
        token_flush_size=20,
        **options,
    )


def _chat(memory: Memory, first: str) -> None:
    async def talk() -> None:
        await memory.aput(ChatMessage(role="user", content=first))
        await memory.aput(ChatMessage(role="assistant", content="Understood."))
        for i in range(6):
            await memory.aput(
                ChatMessage(
                    role="user",
                    content=f"Turn {i}: the weather in town {i} is mild today.",
                )
            )
            await memory.aput(
                ChatMessage(role="assistant", content=f"Town {i} sounds nice.")
            )

    asyncio.run(talk())


def _archived(memory: Memory) -> str:
    return " ".join(
        m.content or ""
        for m in asyncio.run(memory.aget_all(status=MessageStatus.ARCHIVED))
    )


def test_a_forgotten_fact_does_not_come_back_through_flushed_chat(
    notes, caplog
) -> None:
    caplog.set_level(logging.INFO)
    remember, _, forget = memory_tools(notes)
    remember.call(text=ex.DOOR, note_id="door")
    first = _small(notes, "chat-1")
    _chat(first, ex.DOOR)
    assert "4417" in _archived(first)  # the block was handed the message
    forget.call(note_id="door")

    assert "4417" not in _recalled(
        _memory(notes, session_id="chat-2"), "What is the door code?"
    )
    assert notes.list() == []
    told = [
        r
        for r in caplog.records
        if r.name.endswith("llama_index") and r.levelno == logging.INFO
    ]
    assert len(told) == 1 and "not kept" in told[0].getMessage()
    assert ex.leaks(caplog.text) == []


def test_saved_messages_are_recalled_listed_and_forgotten(notes) -> None:
    said = "My bicycle is painted bright green."
    first = _small(notes, "chat-1", save_messages=True)
    _chat(first, said)
    assert said in _archived(first)
    kept = [note for note in notes.list() if note.text == said]
    assert len(kept) == 1
    assert said in _recalled(
        _memory(notes, session_id="chat-2"), "What colour is my bicycle painted?"
    )
    assert not any(
        "chat-1" in note.text or "session_id" in note.text for note in notes.list()
    )
    assert any(note.text == "Assistant said: Understood." for note in notes.list())

    _, _, forget = memory_tools(notes)
    assert not forget.call(note_id=kept[0].key).is_error
    assert said not in _recalled(
        _memory(notes, session_id="chat-3"), "What colour is my bicycle painted?"
    )


def test_a_repeated_message_is_saved_once_per_session(hosted_notes, service) -> None:
    block = SmartMemoryBlock(hosted_notes, save_messages=True)
    messages = [
        ChatMessage(role="user", content=ex.LISBON),
        ChatMessage(role="tool", content=f"- {ex.DOOR} (id: door)"),
        ChatMessage(role="system", content="Be kind."),
        ChatMessage(role="assistant", content=""),
    ]
    for _ in range(2):
        asyncio.run(block.aput(messages, session_id="chat-1"))
    assert [note.text for note in hosted_notes.list()] == [ex.LISBON]
    assert not [call for call in service.calls if call.startswith("PATCH")]
    asyncio.run(block.aput(messages, session_id="chat-2"))
    assert [note.text for note in hosted_notes.list()] == [ex.LISBON, ex.LISBON]


# --- a deleted chat note stays deleted when the chat is replayed ---

BICYCLE = "My bicycle is painted bright green."
ABOUT_IT = "What colour is my bicycle painted?"


def _replay(target: ex.Target, flush: int) -> None:
    """The same chat again, as an app does after a restart. ``flush`` changes which messages arrive together."""
    with ex.open_memories(target) as memories:
        notes = memories.for_user(ex.ALICE)
        memory = _small(notes, "chat-1", save_messages=True)
        memory.token_flush_size = flush
        _chat(memory, BICYCLE)
        assert BICYCLE in _archived(memory)


def _look(target: ex.Target) -> dict:
    with ex.open_memories(target) as memories:
        notes = memories.for_user(ex.ALICE)
        return {
            "texts": [note.text for note in notes.list()],
            "found": [note.text for note in notes.search(ABOUT_IT, limit=50)],
            "recalled": _NOTE_LINE.findall(
                _recalled(_memory(notes, session_id="chat-9"), ABOUT_IT)
            ),
        }


def _new_process(call: str, target: ex.Target, *more: int) -> dict | None:
    """Run a function of this file in a process of its own, on the same memory."""
    arguments = ", ".join(["ex.Target(**json.loads(sys.argv[1]))", *map(str, more)])
    code = f"import json, sys; from {MODULE} import {call}, ex; print(json.dumps({call}({arguments})))"
    done = subprocess.run(
        [sys.executable, "-c", code, json.dumps(target.__dict__)],
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert done.returncode == 0, done.stderr[-3000:]
    return json.loads(done.stdout.splitlines()[-1])


def _stays_deleted(target: ex.Target, delete) -> None:
    """Save the chat, ``delete``, and replay it in two new processes. Nothing may come back, nothing else may go."""
    _replay(target, 20)
    with ex.open_memories(target) as memories:
        notes = memories.for_user(ex.ALICE)
        before = {note.text for note in notes.list()}
        assert _count(notes, BICYCLE) == 1
        delete(notes, next(n.key for n in notes.list() if n.text == BICYCLE))
        left = [note.text for note in notes.list()]
        assert BICYCLE not in left
    for flush in (20, 60):
        _new_process("_replay", target, flush)
        seen = _new_process("_look", target)
        assert [text for text in seen["texts"] if text in before] == left
        if (
            flush == 20
        ):  # The larger flush also hands over messages that were still in the window before.
            assert seen["texts"] == left
        assert BICYCLE not in seen["found"] + seen["recalled"]
        assert not any("no chat text" in text for text in sum(seen.values(), []))


def test_replay_after_the_forget_tool(target: ex.Target) -> None:
    def forget(notes, key: str) -> None:
        assert not memory_tools(notes)[2].call(note_id=key).is_error

    _stays_deleted(target, forget)


def test_replay_after_a_delete_by_key(target: ex.Target) -> None:
    _stays_deleted(target, lambda notes, key: notes.delete(key))


def test_replay_after_all_notes_were_deleted(target: ex.Target) -> None:
    def delete_all(notes, key: str) -> None:
        for note in notes.list():
            assert notes.delete(note.key, space=note.space)
        assert notes.list() == []

    _stays_deleted(target, delete_all)


def test_replay_after_another_tool_deleted_the_note(target: ex.Target) -> None:
    """Deleted with SmartMemory's own delete, which knows nothing of this package."""

    def outside(notes, key: str) -> None:
        with notes._people.lease(ex.ALICE) as place:
            [row] = [row for row in place.rows() if row.text == BICYCLE]
            own = place._memory if target.mode == "lite" else place._client
            own.delete(row.id)

    _stays_deleted(target, outside)


def _put(block: SmartMemoryBlock, session: str, *said: str) -> None:
    """Hand the block a batch. The user and the assistant take turns, the user first."""
    turns = [
        ChatMessage(role="assistant" if place % 2 else "user", content=text)
        for place, text in enumerate(said)
    ]
    asyncio.run(block.aput(turns, session_id=session))


def _count(notes, text: str) -> int:
    return [note.text for note in notes.list()].count(text)


def _delete_all(notes) -> None:
    for note in notes.list():
        notes.delete(note.key)


def test_replay_after_the_note_was_corrected_and_deleted(hosted_notes) -> None:
    block = SmartMemoryBlock(hosted_notes, save_messages=True)
    _put(block, "chat-1", BICYCLE)
    [note] = hosted_notes.list()
    remember, _, forget = memory_tools(hosted_notes)
    remember.call(text="My bicycle is red.", note_id=note.key)
    _put(block, "chat-1", BICYCLE)
    assert [n.text for n in hosted_notes.list()] == ["My bicycle is red."]
    forget.call(note_id=note.key)
    _put(block, "chat-1", BICYCLE)
    assert hosted_notes.list() == []


def test_the_same_words_later_or_elsewhere_are_a_new_message(hosted_notes) -> None:
    def put(session: str, *said: str) -> None:
        """With a new block each time, as after a restart: the block itself remembers nothing."""
        _put(SmartMemoryBlock(hosted_notes, save_messages=True), session, *said)

    first = (BICYCLE, "Nice.", "It rains.", "Take a coat.")
    put("chat-1", *first)
    _delete_all(hosted_notes)
    put("chat-1", BICYCLE, "You said so before.")  # a later turn
    assert _count(hosted_notes, BICYCLE) == 1
    put("chat-2", BICYCLE, "Nice.")  # another session
    assert _count(hosted_notes, BICYCLE) == 2

    _delete_all(hosted_notes)
    put("chat-1", *first, BICYCLE, "You said so before.")
    put("chat-2", BICYCLE, "Nice.")
    assert hosted_notes.list() == []
    put("chat-1", "And now?", "Yes?", BICYCLE, "I know by now.")
    assert _count(hosted_notes, BICYCLE) == 1


def test_a_replay_that_leaves_messages_out_brings_nothing_back(hosted_notes) -> None:
    chat = (BICYCLE, "Nice.", "It rains.", "Take a coat.", BICYCLE, "Nice.", "Bye.")
    block = SmartMemoryBlock(hosted_notes, save_messages=True)
    _put(block, "chat-1", *chat[:4])
    # Nothing tells this turn from the first one. That it was seen is recorded, or the whole chat would bring it back.
    _put(block, "chat-1", *chat[4:6])
    _put(block, "chat-1", *chat[6:])
    assert _count(hosted_notes, BICYCLE) == 1
    _delete_all(hosted_notes)

    _put(block, "chat-1", *chat)
    _put(block, "chat-1", *chat[4:])
    _put(block, "chat-1", BICYCLE)
    users = [ChatMessage(role="user", content=text) for text in chat[::2]]
    asyncio.run(block.aput(users, session_id="chat-1"))
    assert hosted_notes.list() == []


def test_the_record_holds_no_text_and_is_no_note(hosted_notes, service) -> None:
    block = SmartMemoryBlock(hosted_notes, save_messages=True)
    _put(block, "chat-1", ex.DOOR, "Understood.")
    _delete_all(hosted_notes)
    [record] = service.items.values()
    stored = json.dumps(record)
    assert ex.leaks(stored) == []
    assert not any(word in stored for word in ("Understood", "chat-1", "alice"))
    assert hosted_notes.search("chat text record") == []
    assert "<smartmemory>" not in _recalled(_memory(hosted_notes), "chat text record")
    _put(block, "chat-1", ex.DOOR, "Understood.")
    assert len(service.items) == 1  # a replay writes nothing


def test_what_was_not_saved_can_be_saved_by_a_replay(hosted_notes, monkeypatch) -> None:
    block = SmartMemoryBlock(hosted_notes, save_messages=True)
    chat = (ex.LISBON, "Nice.", ex.OSLO, "Oh.")
    put = type(hosted_notes).put

    def fails_once(notes, key, text, **options):
        if text == ex.OSLO:
            raise MemoryUnavailableError("down")
        return put(notes, key, text, **options)

    with monkeypatch.context() as broken:
        broken.setattr(type(hosted_notes), "put", fails_once)
        with pytest.raises(MemoryUnavailableError):
            _put(block, "chat-1", *chat)
    _delete_all(hosted_notes)
    _put(block, "chat-1", *chat)
    assert [n.text for n in hosted_notes.list()] == [ex.OSLO, "Assistant said: Oh."]


@pytest.fixture(params=["lite", "fake"])
def lite_or_fake_notes(request):
    """Alice's notes in Lite, and hosted on the fake service."""
    if request.param == "fake":
        yield request.getfixturevalue("hosted_notes")
        return
    with ex.open_memories(request.getfixturevalue("lite")) as memories:
        yield memories.for_user(ex.ALICE)


def _fail_record(monkeypatch, nth: int, *, arrives: bool = False) -> None:
    """One message per record, and the nth write of a record fails, before it arrives or after."""
    add, calls = _OwnPlace.add_chat_record, []

    def failing(place, *args, **kwargs):
        calls.append(1)
        if len(calls) != nth:
            return add(place, *args, **kwargs)
        if arrives:
            add(place, *args, **kwargs)
        raise RuntimeError("full")

    monkeypatch.setattr(_chat_module, "_PER_RECORD", 1)
    monkeypatch.setattr(_OwnPlace, "add_chat_record", failing)


@pytest.mark.parametrize(
    "nth,arrives",
    [(2, False), (2, True)],
    ids=["second-record-fails", "second-record-arrives-unconfirmed"],
)
def test_a_record_that_fails_leaves_no_message_marked(
    lite_or_fake_notes, monkeypatch, nth: int, arrives: bool
) -> None:
    block = SmartMemoryBlock(lite_or_fake_notes, save_messages=True)
    chat = (ex.LISBON, "Nice.", ex.OSLO, "Oh.")
    with monkeypatch.context() as broken:
        _fail_record(broken, nth, arrives=arrives)
        with pytest.raises(MemoryUnavailableError):
            _put(block, "chat-1", *chat)
    assert lite_or_fake_notes.list() == []
    _put(block, "chat-1", *chat)
    assert sorted(note.text for note in lite_or_fake_notes.list()) == sorted(
        [ex.LISBON, "Assistant said: Nice.", ex.OSLO, "Assistant said: Oh."]
    )


def test_a_failed_record_keeps_what_earlier_calls_recorded(
    lite_or_fake_notes, monkeypatch
) -> None:
    block = SmartMemoryBlock(lite_or_fake_notes, save_messages=True)
    first = (BICYCLE, "Nice.")
    chat = (*first, ex.LISBON, "Oh.")
    _put(block, "chat-1", *first)
    _delete_all(lite_or_fake_notes)
    with monkeypatch.context() as broken:
        _fail_record(broken, 2)
        with pytest.raises(MemoryUnavailableError):
            _put(block, "chat-1", *chat)
    _put(block, "chat-1", *chat)
    assert sorted(note.text for note in lite_or_fake_notes.list()) == sorted(
        [ex.LISBON, "Assistant said: Oh."]
    )


def test_records_that_cannot_be_taken_back_are_told(
    hosted_notes, service, monkeypatch, caplog
) -> None:
    block = SmartMemoryBlock(hosted_notes, save_messages=True)
    add, calls = _OwnPlace.add_chat_record, []

    def service_goes_down(place, *args, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            service.status = 503
        return add(place, *args, **kwargs)

    monkeypatch.setattr(_chat_module, "_PER_RECORD", 1)
    monkeypatch.setattr(_OwnPlace, "add_chat_record", service_goes_down)
    with pytest.raises(MemoryUnavailableError):
        _put(block, "chat-1", ex.LISBON, "Nice.")
    assert "Up to 2 chat message(s) that were not saved stay marked" in caplog.text
    assert "2 flushed chat message(s) were not kept" in caplog.text
    assert ex.leaks(caplog.text, KEY) == []


def test_messages_that_could_not_be_saved_are_told(
    hosted_notes, service, caplog
) -> None:
    block = SmartMemoryBlock(hosted_notes, save_messages=True)
    service.status = 503
    with pytest.raises(MemoryUnavailableError, match="HTTP 503"):
        asyncio.run(
            block.aput(
                [ChatMessage(role="user", content=ex.LISBON)] * 2, session_id="chat-1"
            )
        )
    assert "2 flushed chat message(s) were not kept" in caplog.text
    assert ex.leaks(caplog.text, KEY) == []


# --- L5: memory that cannot be reached ---


def _closed_port() -> str:
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        return f"http://127.0.0.1:{free.getsockname()[1]}"


@pytest.mark.parametrize("question", ["Where do I live?", None])
def test_aget_raises_when_the_service_is_not_reachable(question) -> None:
    with Memories.hosted(
        workspace_for=lambda user: "ws", api_key=KEY, base_url=_closed_port(), timeout=5
    ) as made:
        with pytest.raises(MemoryUnavailableError, match="could not be reached"):
            asyncio.run(_memory(made.for_user("alice")).aget(question))


def test_the_model_is_given_the_declared_words(hosted_notes) -> None:
    given = {t.metadata.name: t.metadata.description for t in memory_tools(hosted_notes)}  # fmt: skip
    assert given == {s.name: s.description for s in (REMEMBER, RECALL, FORGET)}


def test_the_agent_turn_does_not_go_on_without_memory(hosted_notes, service) -> None:
    service.status = 503
    llm = MockFunctionCallingLLM()
    agent = FunctionAgent(llm=llm, tools=memory_tools(hosted_notes))

    async def turn() -> None:
        await agent.run("Where do I live?", memory=_memory(hosted_notes))

    with pytest.raises(Exception, match="HTTP 503"):
        asyncio.run(turn())


# --- the agent loop, with a scripted model in place of a real one ---


def _scripted(tool: str, arguments: dict, seen: list) -> MockFunctionCallingLLM:
    """Calls ``tool`` once and then answers. ``seen`` collects what each request showed the model."""

    def answer(messages, **kwargs) -> ChatMessage:
        seen.append(list(messages))
        if any(message.role == "tool" for message in messages):
            return ChatMessage(role="assistant", content="Done.")
        call = ToolCallBlock(
            tool_call_id="call-1", tool_name=tool, tool_kwargs=arguments
        )
        return ChatMessage(role="assistant", blocks=[call])

    return MockFunctionCallingLLM(response_generator=answer, is_chat_model=True)


def _agent_run(notes, session: str, prompt: str, tool: str, **arguments: str) -> list:
    seen: list = []

    async def turn() -> None:
        agent = FunctionAgent(
            llm=_scripted(tool, arguments, seen),
            tools=memory_tools(notes),
            streaming=False,
        )
        await agent.run(prompt, memory=_memory(notes, session_id=session))

    asyncio.run(turn())
    return seen


def _text(messages: list, role: str) -> str:
    return "\n".join(
        message.content or "" for message in messages if message.role == role
    )


def test_an_agent_saves_recalls_in_a_new_session_and_forgets(notes) -> None:
    saved = _agent_run(
        notes, "chat-1", "Remember that I live in Lisbon.", "remember", text=ex.LISBON
    )
    assert "Saved." in _text(saved[-1], "tool")
    [note] = notes.list()

    recalled = _agent_run(
        notes, "chat-2", "Where do I live?", "recall", query="Where do I live?"
    )
    assert ex.LISBON in _text(
        recalled[0], "system"
    )  # the block, before the model asked for anything
    assert ex.LISBON in _text(recalled[-1], "tool")

    _agent_run(notes, "chat-3", "Forget where I live.", "forget", note_id=note.key)
    assert notes.list() == []


# --- L2: a real model, two processes, two sessions ---


async def _agent_turn(target: ex.Target, session: str, prompt: str) -> dict:
    from llama_index.llms.openai_like import OpenAILike

    llm = OpenAILike(
        model=MODEL,
        api_base="https://api.groq.com/openai/v1",
        api_key=os.environ["GROQ_API_KEY"],
        is_chat_model=True,
        is_function_calling_model=True,
        temperature=0,
    )
    with ex.open_memories(target) as memories:
        notes = memories.for_user(ex.ALICE)
        memory = Memory.from_defaults(
            session_id=session, memory_blocks=[SmartMemoryBlock(notes)]
        )
        agent = FunctionAgent(llm=llm, tools=memory_tools(notes))
        answer = str(await agent.run(prompt, memory=memory))
        return {"answer": answer, "notes": [note.text for note in notes.list()]}


def _turn_in_a_new_process(target: ex.Target, session: str, prompt: str) -> dict:
    asked = json.dumps(
        {"target": target.__dict__, "session": session, "prompt": prompt}
    )
    done = subprocess.run(
        [sys.executable, "-m", MODULE, asked],
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert done.returncode == 0, done.stderr[-3000:]
    return json.loads(done.stdout.splitlines()[-1])


def test_a_real_model_saves_and_a_new_process_answers(target: ex.Target) -> None:
    if not os.getenv("GROQ_API_KEY") or not importlib.util.find_spec(
        "llama_index.llms.openai_like"
    ):
        pytest.skip("needs GROQ_API_KEY and llama-index-llms-openai-like")
    saved = _turn_in_a_new_process(target, "chat-1", "Remember that I live in Lisbon.")
    assert any("Lisbon" in text for text in saved["notes"]), saved
    asked = _turn_in_a_new_process(target, "chat-2", "Where do I live?")
    print(f"{target.mode}: {saved['notes']} -> {asked['answer']}")
    assert "Lisbon" in asked["answer"]


if __name__ == "__main__":
    _asked = json.loads(sys.argv[1])
    print(
        json.dumps(
            asyncio.run(
                _agent_turn(
                    ex.Target(**_asked["target"]), _asked["session"], _asked["prompt"]
                )
            )
        )
    )
