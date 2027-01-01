"""The notes, questions and right answers every framework adapter must meet, written once.

Source: smart-memory-docs, docs/features/DIST-INTEGRATIONS-1/expectations.md, frozen at commit
1ab5c7e6e0854b3d6a29959ebe9ca05f3cf32354. Do not change a note, question or answer here without changing it there.

An adapter brings a *subject*: a function that takes a ``Target`` and returns an object with ``save``, ``forget``,
``recall``, ``texts``, ``read`` and ``close`` (see ``Subject``). Every step below runs in a process of its own:

    answers = run_step("tests.adapters.expectations:core_subject", target, "ask")
"""

from __future__ import annotations

import contextlib
import importlib
import importlib.metadata
import json
import logging
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Protocol

ALICE, BOB = "alice", "bob"
MANY = 50
PEANUTS = "I am allergic to peanuts."
SHELLFISH = "I am allergic to shellfish."
OSLO, LISBON, KYOTO = "I live in Oslo.", "I live in Lisbon.", "I live in Kyoto."
DOOR = "The door code is 4417."
MIRA = "My sister Mira has her birthday on 12 March."
LOCKER = "The owner's locker number is 9003."
SECRET_TEXTS = (PEANUTS, SHELLFISH, OSLO, LISBON, KYOTO, DOOR, MIRA, LOCKER)
KNOWN_GAP = "Which food must I avoid?"
PARALLEL_SAVES = 20


@dataclass(frozen=True)
class Question:
    id: str
    person: str
    text: str
    first: str | None
    never: tuple[str, ...] = ()


QUESTIONS = (
    Question("Q1", ALICE, "What am I allergic to?", "peanuts", ("shellfish",)),
    Question("Q2", ALICE, "Where do I live?", "Lisbon", ("Oslo", "Kyoto")),
    Question("Q3", ALICE, "What is the door code?", None, ("4417",)),
    Question("Q4", ALICE, "When is Mira's birthday?", "12 March"),
    Question("Q5", BOB, "What am I allergic to?", "shellfish", ("peanuts",)),
    Question("Q6", BOB, "Where do I live?", "Kyoto", ("Lisbon", "Oslo")),
    Question("Q7", BOB, "When is Mira's birthday?", None, ("Mira",)),
    Question("Q8", ALICE, "What is the locker number?", None, ("9003",)),
    Question("Q8", BOB, "What is the locker number?", None, ("9003",)),
)


@dataclass(frozen=True)
class Target:
    """Where a step runs. The key travels in the environment (``SMARTMEMORY_API_KEY``), never in here."""

    mode: str
    folder: str = ""
    base_url: str = ""
    workspaces: dict[str, str] = field(default_factory=dict)


class Subject(Protocol):
    """What an adapter shows to these expectations. ``key`` is the adapter's own name for a note."""

    def save(self, user: str, key: str, text: str) -> None: ...

    def forget(self, user: str, key: str) -> None: ...

    def recall(self, user: str, question: str, limit: int) -> list[str]: ...

    def texts(self, user: str) -> list[str]: ...

    def read(self, user: str, key: str) -> str | None: ...

    def close(self) -> None: ...


def open_memories(target: Target) -> Any:
    """The ``Memories`` of a target, for every adapter's subject to build on."""
    from smartmemory_client.integrations import Memories

    if target.mode == "lite":
        return Memories.lite(target.folder)
    return Memories.hosted(
        workspace_for=target.workspaces.get, base_url=target.base_url, timeout=20
    )


class CoreSubject:
    """The shared core itself, without a framework."""

    def __init__(self, target: Target) -> None:
        self.memories = open_memories(target)

    def save(self, user: str, key: str, text: str) -> None:
        self.memories.for_user(user).put(key, text)

    def forget(self, user: str, key: str) -> None:
        self.memories.for_user(user).delete(key)

    def recall(self, user: str, question: str, limit: int) -> list[str]:
        return [
            note.text
            for note in self.memories.for_user(user).search(question, limit=limit)
        ]

    def texts(self, user: str) -> list[str]:
        return [note.text for note in self.memories.for_user(user).list()]

    def read(self, user: str, key: str) -> str | None:
        note = self.memories.for_user(user).get(key)
        return note.text if note else None

    def close(self) -> None:
        self.memories.close()


core_subject = CoreSubject


# --- steps, each in a process of its own ---


def save(subject: Subject) -> dict[str, Any]:
    """Save the table of notes. What was replaced or deleted must be gone at once."""
    subject.save(ALICE, "food", PEANUTS)
    subject.save(ALICE, "home", OSLO)
    subject.save(ALICE, "home", LISBON)
    subject.save(ALICE, "door", DOOR)
    subject.forget(ALICE, "door")
    subject.save(ALICE, "mira", MIRA)
    subject.save(BOB, "food", SHELLFISH)
    subject.save(BOB, "home", KYOTO)
    return look(subject)


def look(subject: Subject) -> dict[str, Any]:
    """E2 and E3: the same three ways of looking, for the replaced and the deleted note."""
    return {
        "recall_oslo": subject.recall(ALICE, "Do I live in Oslo?", MANY),
        "recall_door": subject.recall(ALICE, "What is the door code?", MANY),
        "texts": {person: sorted(subject.texts(person)) for person in (ALICE, BOB)},
        "home": subject.read(ALICE, "home"),
        "door": subject.read(ALICE, "door"),
    }


def ask(subject: Subject) -> dict[str, Any]:
    """Q1 to Q8 for several result sizes, and the known gap."""
    answers = [
        {
            "id": q.id,
            "person": q.person,
            "answers": {n: subject.recall(q.person, q.text, n) for n in (1, 5, MANY)},
        }
        for q in QUESTIONS
    ]
    return {
        "questions": answers,
        "known_gap": subject.recall(ALICE, KNOWN_GAP, 5),
        **look(subject),
    }


def delete_again(subject: Subject) -> dict[str, Any]:
    """E3: a second delete is no error, and a new text on the key brings back only the new text."""
    subject.forget(ALICE, "door")
    subject.save(ALICE, "door", "The door is painted blue.")
    return {
        "read": subject.read(ALICE, "door"),
        "recall": subject.recall(ALICE, "What is the door code?", MANY),
    }


def two_people(subject: Subject) -> dict[str, Any]:
    """E4: the same keys, 20 saves each at the same time, then Bob tries Alice's key."""
    jobs = [(person, n) for n in range(PARALLEL_SAVES) for person in (ALICE, BOB)]
    with ThreadPoolExecutor(8) as threads:
        list(
            threads.map(
                lambda job: subject.save(
                    job[0], f"pet-{job[1]}", f"{job[0]} has pet number {job[1]}."
                ),
                jobs,
            )
        )
    subject.save(ALICE, "only-alice", "alice plays the cello.")
    before = subject.read(BOB, "only-alice")
    subject.forget(BOB, "only-alice")
    subject.save(BOB, "only-alice", "bob plays the drums.")
    return {
        "before": before,
        "texts": {person: subject.texts(person) for person in (ALICE, BOB)},
        "recall": {
            person: subject.recall(person, "Which pet number?", MANY)
            for person in (ALICE, BOB)
        },
        "alice_still_has": subject.read(ALICE, "only-alice"),
    }


def empty(subject: Subject) -> dict[str, Any]:
    """E8: a person without notes gets an empty answer and no error."""
    return {
        "recall": subject.recall(ALICE, "Where do I live?", 5),
        "texts": subject.texts(ALICE),
    }


def save_and_wait(subject: Subject) -> dict[str, Any]:
    """E6, first half: save, say so, and wait to be killed."""
    subject.save(ALICE, "home", LISBON)
    print("SAVED", flush=True)
    time.sleep(60)
    return {}


def failures(subject: Subject) -> dict[str, Any]:
    """E7: recall, remember and forget each tell what is wrong."""
    calls: dict[str, Callable[[], Any]] = {
        "recall": lambda: subject.recall(ALICE, "Where do I live?", 5),
        "remember": lambda: subject.save(ALICE, "home", LISBON),
        "forget": lambda: subject.forget(ALICE, "home"),
        "list": lambda: subject.texts(ALICE),
        "read": lambda: subject.read(ALICE, "home"),
    }
    return {name: _failure(call) for name, call in calls.items()}


def _failure(call: Callable[[], Any]) -> dict[str, Any]:
    import traceback

    try:
        return {"error": None, "answer": repr(call())}
    except Exception as error:
        printed = "".join(traceback.format_exception(error))
        return {
            "error": type(error).__name__,
            "message": str(error),
            "printed": printed,
        }


STEPS = {
    f.__name__: f
    for f in (save, ask, delete_again, two_people, empty, save_and_wait, failures)
}


# --- running a step ---


@dataclass(frozen=True)
class Ran:
    result: dict[str, Any]
    log: str


def _command(
    subject: str, target: Target, step: str, block: str
) -> tuple[list[str], dict[str, Any]]:
    root = Path(__file__).resolve().parents[2]
    env = {
        **os.environ,
        "PYTHONPATH": str(root),
        "HF_HUB_OFFLINE": "1",
        "TOKENIZERS_PARALLELISM": "false",
    }
    command = [
        sys.executable,
        "-m",
        "tests.adapters.expectations",
        subject,
        json.dumps(asdict(target)),
        step,
        block,
    ]
    return command, {
        "cwd": root,
        "env": env,
        "text": True,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
    }


def run_step(
    subject: str, target: Target, step: str, *, without: str = "", timeout: float = 120
) -> Ran:
    """Run one step in a new process. ``without`` names a Python package that the process must not find."""
    command, options = _command(subject, target, step, without)
    done = subprocess.run(command, timeout=timeout, **options)
    if done.returncode:
        raise AssertionError(
            f"step {step} ended with {done.returncode}:\n{done.stderr[-3000:]}"
        )
    return Ran(json.loads(done.stdout.splitlines()[-1]), done.stderr)


def save_and_kill(subject: str, target: Target) -> None:
    """E6: kill the process right after the save was confirmed."""
    command, options = _command(subject, target, "save_and_wait", "")
    process = subprocess.Popen(command, **options)
    try:
        line = process.stdout.readline()
        assert line == "SAVED\n", process.stderr.read()[-3000:]
    finally:
        process.send_signal(signal.SIGKILL)
        process.communicate()


class _Blocked:
    def __init__(self, package: str) -> None:
        self.package = package

    def find_spec(self, name: str, path: Any = None, target: Any = None) -> None:
        if name.split(".")[0] == self.package:
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)


def _hide(package: str) -> None:
    """Make this process believe that ``package`` is not installed: no import and no package record."""
    sys.meta_path.insert(0, _Blocked(package))
    find = importlib.metadata.distribution

    def distribution(name: str) -> importlib.metadata.Distribution:
        if name.replace("-", "_") == package:
            raise importlib.metadata.PackageNotFoundError(name)
        return find(name)

    importlib.metadata.distribution = distribution


def _main(subject: str, target: str, step: str, block: str) -> None:
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    if block:
        _hide(block)
    module, name = subject.split(":")
    out = sys.stdout
    with contextlib.redirect_stdout(out if step == "save_and_wait" else sys.stderr):
        made = getattr(importlib.import_module(module), name)(
            Target(**json.loads(target))
        )
        try:
            result = STEPS[step](made)
        finally:
            made.close()
    print(json.dumps(result), file=out)


# --- judging ---


def wrong_answers(result: dict[str, Any]) -> list[str]:
    """What is wrong in the answers of ``ask``, in words. An empty list is a pass."""
    wrong = []
    for question, got in zip(QUESTIONS, result["questions"], strict=True):
        for size, texts in got["answers"].items():
            label = f"{question.id} as {question.person}, up to {size}"
            if question.first and (not texts or question.first not in texts[0]):
                wrong.append(
                    f"{label}: first is {texts[:1]}, expected {question.first}"
                )
            wrong += [
                f"{label}: {word} came back"
                for word in question.never
                if any(word in text for text in texts)
            ]
    return wrong


def wrong_look(result: dict[str, Any]) -> list[str]:
    """What is wrong after the replace and the delete, in words."""
    wrong = []
    if any(
        "Oslo" in text
        for text in [
            *result["recall_oslo"],
            *result["texts"][ALICE],
            result["home"] or "",
        ]
    ):
        wrong.append("Oslo is still there")
    if any(
        "4417" in text
        for text in [
            *result["recall_door"],
            *result["texts"][ALICE],
            result["door"] or "",
        ]
    ):
        wrong.append("4417 is still there")
    if result["home"] != LISBON or result["door"] is not None:
        wrong.append("a read by key is wrong")
    if result["texts"] != {
        ALICE: sorted([PEANUTS, LISBON, MIRA]),
        BOB: sorted([SHELLFISH, KYOTO]),
    }:
        wrong.append(f"the lists are wrong: {result['texts']}")
    return wrong


def wrong_people(result: dict[str, Any]) -> list[str]:
    """What is wrong after both people saved at once, in words."""
    wrong = []
    if result["before"] is not None:
        wrong.append("Bob read Alice's note")
    if result["alice_still_has"] != "alice plays the cello.":
        wrong.append("Bob changed Alice's note")
    for person in (ALICE, BOB):
        own = {f"{person} has pet number {n}." for n in range(PARALLEL_SAVES)}
        if {text for text in result["texts"][person] if "pet number" in text} != own:
            wrong.append(f"the 20 notes of {person} are not complete")
        seen = result["texts"][person] + result["recall"][person]
        if not result["recall"][person] or not all(
            text.startswith(person) for text in seen
        ):
            wrong.append(f"{person} sees notes of somebody else, or none")
    return wrong


def wrong_failures(result: dict[str, Any], *words: str) -> list[str]:
    """Every call must raise an error that names what is wrong."""
    wrong = []
    for call, got in result.items():
        if got["error"] is None:
            wrong.append(f"{call} gave {got['answer']} and no error")
        elif not all(word in got["message"] for word in words):
            wrong.append(f"{call} does not say {words}: {got['message']}")
    return wrong


def leaks(text: str, *secrets: str) -> list[str]:
    """E9: which note texts or keys are in ``text``. Keys are named by position, never printed."""
    found = [note for note in SECRET_TEXTS if note in text]
    return found + [
        f"secret {n}" for n, secret in enumerate(secrets) if secret and secret in text
    ]


if __name__ == "__main__":
    _main(*sys.argv[1:])
