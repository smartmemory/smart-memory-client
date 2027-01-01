"""DIST-ADAPTER-CLAUDE-1: A1, A4 and A5 without a model, through the in-process server and the hook.

A2 and A3 need a real Claude session and are not here.
"""

from __future__ import annotations

import logging
import os
import socket
import time
from typing import Any

import anyio
import pytest

pytest.importorskip("claude_agent_sdk")

from mcp import Client  # noqa: E402

from smartmemory_client import SmartMemoryClient  # noqa: E402
from smartmemory_client.integrations import Memories, MemoryUnavailableError  # noqa: E402
from smartmemory_client.integrations import claude_agent  # noqa: E402
from smartmemory_client.integrations._tools import (
    FORGET,
    NO_MATCH,
    NOTHING_SAVED,
    RECALL,
    REMEMBER,
)  # noqa: E402
from tests.adapters import expectations as ex  # noqa: E402

TOOLS = "tests.adapters.test_claude_agent:tool_subject"
HOOK = "tests.adapters.test_claude_agent:hook_subject"
KEY = "sk_live_adapter_secret"
UNRELATED = "Which dish should stay off my plate?"  # no word of any saved note


async def _call(server: Any, name: str, arguments: dict[str, Any]) -> tuple[str, bool]:
    async with Client(server["instance"]) as client:
        result = await client.call_tool(name, arguments)
    return "".join(block.text for block in result.content), bool(result.is_error)


async def _hook(matcher: Any, prompt: str) -> str:
    """What the hook adds to the turn, "" for nothing."""
    answer = await matcher.hooks[0]({"prompt": prompt}, None, {"signal": None})
    return answer["hookSpecificOutput"]["additionalContext"] if answer else ""


def _found(text: str) -> list[str]:
    return [
        line[2:].rsplit(" (id: ", 1)[0]
        for line in text.splitlines()
        if line.startswith("- ")
    ]


class ToolSubject:
    """The three tools through the in-process server. They have no list and no read, so those ask the core."""

    def __init__(self, target: ex.Target) -> None:
        self.memories = ex.open_memories(target)

    def _tool(self, user: str, name: str, **arguments: str) -> str:
        server = claude_agent.memory_server(self.memories.for_user(user))
        text, failed = anyio.run(_call, server, name, arguments)
        if failed:
            raise MemoryUnavailableError(text)
        return text

    def save(self, user: str, key: str, text: str) -> None:
        self._tool(user, "remember", text=text, note_id=key)

    def forget(self, user: str, key: str) -> None:
        self._tool(user, "forget", note_id=key)

    def recall(self, user: str, question: str, limit: int) -> list[str]:
        return _found(self._tool(user, "recall", query=question))[:limit]

    def texts(self, user: str) -> list[str]:
        return [note.text for note in self.memories.for_user(user).list()]

    def read(self, user: str, key: str) -> str | None:
        note = self.memories.for_user(user).get(key)
        return note.text if note else None

    def close(self) -> None:
        self.memories.close()


class HookSubject(ToolSubject):
    """The same, with recall by the hook. It is set to stop the turn, so a failure is an error here."""

    def recall(self, user: str, question: str, limit: int) -> list[str]:
        matcher = claude_agent.recall_hook(
            self.memories.for_user(user), on_error="block"
        )
        return _found(anyio.run(_hook, matcher, question))[:limit]


tool_subject = ToolSubject
hook_subject = HookSubject


def _run(subject: str, target: ex.Target, step: str, **options: str) -> dict:
    """Run a step in a new process and check E9 on everything it logged."""
    ran = ex.run_step(subject, target, step, **options)
    assert ex.leaks(ran.log, os.getenv("SMARTMEMORY_API_KEY", "")) == []
    return ran.result


# --- A1: the expectations, in Lite and hosted ---


@pytest.mark.parametrize("subject", [TOOLS, HOOK])
def test_questions_replaced_and_deleted_in_new_processes(
    subject: str, target: ex.Target
) -> None:
    """E1, E2, E3, E9, Q1 to Q8."""
    assert ex.wrong_look(_run(subject, target, "save")) == []
    if (
        target.mode == "hosted"
    ):  # Q8: a note in Alice's own workspace, saved outside the adapter.
        with SmartMemoryClient(
            base_url=target.base_url, workspace_id=target.workspaces[ex.ALICE]
        ) as outside:
            outside.add(ex.LOCKER, use_pipeline=False, embed=True)
    asked = _run(subject, target, "ask")
    assert ex.wrong_answers(asked) == []
    assert ex.wrong_look(asked) == []
    print(f"{target.mode} {subject}: {ex.KNOWN_GAP} -> {asked['known_gap']}")
    again = _run(subject, target, "delete_again")
    assert again["read"] == "The door is painted blue."
    assert "The door is painted blue." in again["recall"]
    assert not any("4417" in text for text in again["recall"])


def test_two_people_at_the_same_time(target: ex.Target) -> None:
    """E4."""
    assert ex.wrong_people(_run(TOOLS, target, "two_people")) == []


def test_killed_right_after_a_save(target: ex.Target) -> None:
    """E6."""
    ex.save_and_kill(TOOLS, target)
    assert _run(TOOLS, target, "empty")["texts"] == [ex.LISBON]


def test_the_model_is_given_the_declared_words(notes) -> None:
    async def listed() -> dict[str, str]:
        async with Client(claude_agent.memory_server(notes)["instance"]) as client:
            return {t.name: t.description for t in (await client.list_tools()).tools}

    declared = {s.name: s.description for s in (REMEMBER, RECALL, FORGET)}
    assert anyio.run(listed) == declared


@pytest.mark.parametrize("subject", [TOOLS, HOOK])
def test_a_new_person_gets_an_empty_answer(subject: str, target: ex.Target) -> None:
    """E8."""
    assert _run(subject, target, "empty") == {"recall": [], "texts": []}


# --- A5: two sessions in one app at the same time ---


def test_two_sessions_in_one_app_stay_apart(target: ex.Target) -> None:
    async def session(notes: Any, home: str) -> tuple[str, str, str]:
        server = claude_agent.memory_server(notes)
        await _call(server, "remember", {"text": home, "note_id": "home"})
        recalled, _ = await _call(server, "recall", {"query": "Where do I live?"})
        added = await _hook(claude_agent.recall_hook(notes), "Where do I live?")
        return home, recalled, added

    async def both(memories: Memories) -> list[tuple[str, str, str]]:
        done: list[tuple[str, str, str]] = []

        async def keep(user: str, home: str) -> None:
            done.append(await session(memories.for_user(user), home))

        async with anyio.create_task_group() as group:
            group.start_soon(keep, ex.ALICE, ex.LISBON)
            group.start_soon(keep, ex.BOB, ex.KYOTO)
        return done

    with ex.open_memories(target) as memories:
        done = anyio.run(both, memories)
    assert len(done) == 2
    for home, recalled, added in done:
        assert _found(recalled) == [home] and _found(added) == [home]


# --- A4: a memory that cannot be read ---


@pytest.fixture
def notes(service):
    with Memories.hosted(workspace_for={"alice": "ws-a"}.get, api_key=KEY) as memories:
        yield memories.for_user("alice")


def _assert_unreachable(
    notes: Any, caplog: pytest.LogCaptureFixture, words: str
) -> None:
    server = claude_agent.memory_server(notes)
    for name, arguments in (
        ("recall", {"query": "Where do I live?"}),
        ("remember", {"text": ex.LISBON}),
        ("forget", {"note_id": "home"}),
    ):
        text, failed = anyio.run(_call, server, name, arguments)
        assert failed and words in text, (name, text)
        assert NOTHING_SAVED not in text and ex.leaks(text, KEY) == []

    caplog.clear()
    assert (
        anyio.run(_hook, claude_agent.recall_hook(notes), "Where do I live?")
        == claude_agent.NOT_REACHED
    )
    assert [
        r
        for r in caplog.records
        if r.name == claude_agent.__name__ and r.levelno == logging.WARNING
    ]

    stops = claude_agent.recall_hook(notes, on_error="block")
    assert stops.on_failure == "block"
    with pytest.raises(MemoryUnavailableError, match=words) as caught:
        anyio.run(_hook, stops, "Where do I live?")
    assert caught.value.__context__ is None and caught.value.__cause__ is None
    assert ex.leaks(str(caught.value) + caplog.text, KEY) == []


@pytest.mark.parametrize(
    ("status", "words"),
    [(503, "HTTP 503"), (401, "refused the key"), (429, "limit of this account")],
)
def test_a_failing_service(notes, service, caplog, status, words) -> None:
    service.status = status
    _assert_unreachable(notes, caplog, words)


def test_a_closed_port(caplog) -> None:
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    with Memories.hosted(
        workspace_for=lambda user: "ws",
        api_key=KEY,
        base_url=f"http://127.0.0.1:{port}",
    ) as memories:
        _assert_unreachable(memories.for_user("alice"), caplog, "could not be reached")


@pytest.mark.parametrize("subject", [TOOLS, HOOK])
def test_lite_folder_that_cannot_be_opened(subject: str, lite: ex.Target) -> None:
    """E7."""
    with open(lite.folder, "w"):
        pass
    assert (
        ex.wrong_failures(_run(subject, lite, "failures"), "could not be reached") == []
    )


@pytest.mark.parametrize("subject", [TOOLS, HOOK])
def test_lite_without_the_language_file(subject: str, lite: ex.Target) -> None:
    """E7."""
    result = _run(subject, lite, "failures", without="en_core_web_sm")
    assert ex.wrong_failures(result, "smartmemory-core install-models") == []


def test_a_recall_that_takes_too_long_is_told(
    notes, service, monkeypatch, caplog
) -> None:
    """Claude Code would drop a hook past its own limit without a word, so ours has to end first."""
    handle = service.handle

    def slow(request):
        time.sleep(0.5)
        return handle(request)

    monkeypatch.setattr(service, "handle", slow)
    monkeypatch.setattr(claude_agent, "_RECALL_SECONDS", 0.1)
    matcher = claude_agent.recall_hook(notes)
    assert matcher.timeout > claude_agent._RECALL_SECONDS
    assert anyio.run(_hook, matcher, "Where do I live?") == claude_agent.NOT_REACHED
    assert "earlier notes are missing" in caplog.text


# --- what reaches the model ---


def test_recalled_notes_are_marked_as_saved_by_the_person(notes) -> None:
    server = claude_agent.memory_server(notes)
    anyio.run(_call, server, "remember", {"text": ex.PEANUTS})
    recalled, _ = anyio.run(_call, server, "recall", {"query": "allergic"})
    added = anyio.run(_hook, claude_agent.recall_hook(notes), "allergic")
    assert recalled == added
    assert added.startswith(claude_agent.SAVED_BY_THE_PERSON) and _found(added) == [
        ex.PEANUTS
    ]


def test_the_hook_tells_no_match_from_nothing_saved(notes) -> None:
    matcher = claude_agent.recall_hook(notes)
    assert anyio.run(_hook, matcher, UNRELATED) == ""
    notes.put("food", ex.PEANUTS)
    assert anyio.run(_hook, matcher, UNRELATED) == NO_MATCH
    assert anyio.run(_hook, matcher, "  ") == ""


def test_the_model_cannot_choose_the_person(notes, service) -> None:
    server = claude_agent.memory_server(notes)

    async def listed() -> dict[str, set[str]]:
        async with Client(server["instance"]) as client:
            return {
                t.name: set(t.input_schema["properties"])
                for t in (await client.list_tools()).tools
            }

    assert anyio.run(listed) == {
        "remember": {"text", "note_id"},
        "recall": {"query"},
        "forget": {"note_id"},
    }
    for name, arguments in (
        ("remember", {"text": ex.LISBON, "user": "bob"}),
        ("recall", {"query": "live", "user_id": "bob"}),
    ):
        assert anyio.run(_call, server, name, arguments)[1]
    assert service.calls == []


def test_the_hook_refuses_an_unknown_setting(notes) -> None:
    with pytest.raises(ValueError, match="on_error"):
        claude_agent.recall_hook(notes, on_error="ignore")
