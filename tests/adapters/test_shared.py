"""DIST-ADAPTER-SHARED-1: the expectations on the shared core itself, then the cases only a fake service can show."""

from __future__ import annotations

import logging
import os
import socket
import stat
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest

from smartmemory_client import SmartMemoryClient
from smartmemory_client.integrations import (
    EditHeldError,
    InvalidNoteError,
    Memories,
    MemoryTools,
    MemoryUnavailableError,
    MissingCredentialsError,
    NoPersonError,
    SharedWorkspaceError,
    UnknownWorkspaceError,
)
from smartmemory_client.integrations import _hosted, _notes
from smartmemory_client.integrations._tools import NO_MATCH, NOTHING_SAVED
from tests.adapters import expectations as ex

CORE = "tests.adapters.expectations:core_subject"
KEY = "sk_secret"


def _run(target: ex.Target, step: str, **options: str) -> dict:
    """Run a step and check E9 on everything it logged."""
    ran = ex.run_step(CORE, target, step, **options)
    assert ex.leaks(ran.log, os.getenv("SMARTMEMORY_API_KEY", "")) == []
    return ran.result


# --- the expectations, in Lite and hosted, each step in its own process ---


def test_questions_replaced_and_deleted_in_new_processes(target: ex.Target) -> None:
    """E1, E2, E3, E9, Q1 to Q8. Q8: the locker note is in Alice's own place, saved outside the adapter."""
    saved = _run(target, "save")
    assert ex.wrong_look(saved) == []
    if target.mode == "hosted":
        _save_outside(target, ex.ALICE, ex.LOCKER)
    asked = _run(target, "ask")
    assert ex.wrong_answers(asked) == []
    assert ex.wrong_look(asked) == []
    print(f"{target.mode}: {ex.KNOWN_GAP} -> {asked['known_gap']}")
    again = _run(target, "delete_again")
    assert again["read"] == "The door is painted blue."
    assert "The door is painted blue." in again["recall"]
    assert not any("4417" in text for text in again["recall"])


def _save_outside(target: ex.Target, person: str, text: str) -> None:
    client = SmartMemoryClient(
        base_url=target.base_url,
        token=os.environ["SMARTMEMORY_API_KEY"],
        workspace_id=target.workspaces[person],
    )
    client.add(text, use_pipeline=False, embed=True)
    assert [
        hit.content for hit in client.search("What is the locker number?", top_k=5)
    ][:1] == [text]
    client.close()


def test_two_people_at_the_same_time(target: ex.Target) -> None:
    """E4."""
    assert ex.wrong_people(_run(target, "two_people")) == []


def test_killed_right_after_a_save(target: ex.Target) -> None:
    """E6."""
    ex.save_and_kill(CORE, target)
    assert _run(target, "empty")["texts"] == [ex.LISBON]


def test_a_new_person_gets_an_empty_answer(target: ex.Target) -> None:
    """E8."""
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
    """E7."""
    with open(lite.folder, "w"):
        pass
    _failed(lite, "could not be reached")


def test_lite_without_the_language_file(lite: ex.Target) -> None:
    """E7."""
    _failed(lite, "smartmemory-core install-models", without="en_core_web_sm")


def test_hosted_closed_port(monkeypatch: pytest.MonkeyPatch) -> None:
    """E7. Needs no service."""
    monkeypatch.setenv("SMARTMEMORY_API_KEY", KEY)
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    _failed(
        ex.Target(
            "hosted", base_url=f"http://127.0.0.1:{port}", workspaces={ex.ALICE: "ws"}
        ),
        "could not be reached",
    )


def test_hosted_wrong_key(hosted: ex.Target, monkeypatch: pytest.MonkeyPatch) -> None:
    """E7."""
    monkeypatch.setenv("SMARTMEMORY_API_KEY", "sk_this_key_is_not_known")
    _failed(hosted, "refused the key", "401")


def test_hosted_unknown_workspace(hosted: ex.Target) -> None:
    """E5."""
    _failed(
        replace(hosted, workspaces={ex.ALICE: "ws_nobody_has_this"}),
        "workspace is unknown",
        "403",
    )


def test_hosted_two_people_on_one_workspace_in_two_processes(hosted: ex.Target) -> None:
    """E5: Bob's process does not know that the workspace is Alice's, but her notes are there."""
    _run(hosted, "save")
    swapped = replace(hosted, workspaces={ex.ALICE: hosted.workspaces[ex.BOB]})
    _failed(swapped, "another person")


# --- one process, a fake service ---


@pytest.fixture
def memories(service):
    with Memories.hosted(
        workspace_for={"alice": "ws-a", "bob": "ws-b"}.get, api_key=KEY
    ) as made:
        yield made


@pytest.mark.parametrize("user", [None, "", "  ", 7])
def test_no_person(memories, user) -> None:
    with pytest.raises(NoPersonError):
        memories.for_user(user)


@pytest.mark.parametrize(
    "workspace_for", [lambda user: None, lambda user: " ", {}.__getitem__]
)
def test_the_app_knows_no_workspace(service, workspace_for) -> None:
    notes = Memories.hosted(workspace_for=workspace_for, api_key=KEY).for_user("alice")
    with pytest.raises(UnknownWorkspaceError) as caught:
        notes.search("Where do I live?")
    assert "alice" not in str(caught.value) and caught.value.__context__ is None
    assert service.calls == []


def test_two_people_on_one_workspace_in_one_process(service) -> None:
    both = Memories.hosted(workspace_for=lambda user: "ws", api_key=KEY)
    alice, bob = both.for_user("alice"), both.for_user("bob")
    alice.put("home", ex.LISBON)
    for person in (bob, alice):
        for call in (
            lambda p=person: p.search("live"),
            person.list,
            lambda p=person: p.delete("home"),
        ):
            with pytest.raises(SharedWorkspaceError):
                call()
    assert len(service.items) == 1


def test_a_workspace_with_notes_of_somebody_else_is_refused_before_a_save(
    memories, service
) -> None:
    service.put(
        "ws-a", ex.KYOTO, sm_adapter="1", sm_adapter_owner="bob", sm_adapter_key="k"
    )
    with pytest.raises(SharedWorkspaceError):
        memories.for_user("alice").put("home", ex.LISBON)
    assert [item["content"] for item in service.items.values()] == [ex.KYOTO]


def test_a_note_of_somebody_else_that_arrives_later_is_an_error(
    memories, service
) -> None:
    alice = memories.for_user("alice")
    alice.put("home", ex.LISBON)
    service.put(
        "ws-a",
        "I live in Kyoto.",
        sm_adapter="1",
        sm_adapter_owner="bob",
        sm_adapter_key="k",
    )
    for call in (lambda: alice.search("live"), alice.list):
        with pytest.raises(SharedWorkspaceError):
            call()


def test_notes_from_outside_the_adapter_are_left_out(memories, service) -> None:
    alice = memories.for_user("alice")
    alice.put("home", ex.LISBON)
    service.put("ws-a", ex.LOCKER)
    assert alice.search("What is the locker number?") == []
    assert [note.text for note in alice.list()] == [ex.LISBON]


def test_an_edit_held_for_review_is_an_error(memories, service) -> None:
    alice = memories.for_user("alice")
    alice.put("home", ex.OSLO)
    service.held = True
    with pytest.raises(EditHeldError, match="old text still stands"):
        alice.put("home", ex.LISBON)
    assert alice.get("home").text == ex.OSLO


def test_an_edit_that_changes_nothing_is_an_error(
    memories, service, monkeypatch
) -> None:
    alice = memories.for_user("alice")
    alice.put("home", ex.OSLO)
    monkeypatch.setattr(SmartMemoryClient, "update", lambda *a, **k: None)
    with pytest.raises(MemoryUnavailableError, match="could not be confirmed"):
        alice.put("home", ex.LISBON)


@pytest.mark.parametrize(
    ("other_time", "stays"), [("1999", ex.LISBON), ("2999", ex.OSLO)]
)
def test_two_processes_make_one_key_at_once(
    memories, service, caplog, other_time, stays
) -> None:
    def other_writer(item: dict) -> None:
        doc = item["metadata"]["sm_adapter_doc"].replace(
            '"updated": "2', f'"updated": "{other_time}-2'
        )
        service.put("ws-a", ex.OSLO, **{**item["metadata"], "sm_adapter_doc": doc})
        service.after_add = None

    service.after_add = other_writer
    alice = memories.for_user("alice")
    assert alice.put("home", ex.LISBON).text == stays
    assert [item["content"] for item in service.items.values()] == [stays]
    assert "1 older one(s) are deleted" in caplog.text
    assert ex.leaks(caplog.text, KEY) == []


def test_incomplete_search_looks_wider_once_and_warns(
    memories, service, caplog
) -> None:
    alice = memories.for_user("alice")
    alice.put("home", ex.LISBON)
    service.coverage = {"complete": False}
    service.calls.clear()
    assert [note.text for note in alice.search("live")] == [ex.LISBON]
    assert service.calls.count("POST /memory/search") == 2
    assert "incomplete: 1 notes were checked" in caplog.text


@pytest.fixture(params=["skipped_rows", "unattributable_skipped_rows"])
def unreadable(request) -> dict[str, int]:
    """What the service says when it left one row out because it could not read it."""
    return {request.param: 1}


NOTE_CALLS = {
    "list": lambda notes: notes.list(),
    "search": lambda notes: notes.search("locker"),
    "get": lambda notes: notes.get("home"),
    "get another key": lambda notes: notes.get("door"),
    "save": lambda notes: notes.put("door", ex.LOCKER),
    "replace": lambda notes: notes.put("home", ex.LISBON),
    "delete": lambda notes: notes.delete("home"),
}


def test_a_row_the_service_cannot_read_is_an_error(
    memories, service, caplog, unreadable
) -> None:
    """The place is open already, so each operation has to see the count by itself. Nothing is changed."""
    alice = memories.for_user("alice")
    alice.put("home", ex.OSLO)
    service.skipped = unreadable
    service.calls.clear()
    told = {}
    for name, call in NOTE_CALLS.items():
        try:
            told[name] = f"answered {call(alice)!r}"
        except MemoryUnavailableError as error:
            told[name] = str(error)
    assert {
        name: text
        for name, text in told.items()
        if "could not read every saved note" not in text
    } == {}
    assert [item["content"] for item in service.items.values()] == [ex.OSLO]
    assert set(service.calls) == {"GET /memory/list", "POST /memory/search"}
    assert ex.leaks("".join(told.values()) + caplog.text, KEY) == []


def test_a_row_the_service_cannot_read_stops_the_check_for_other_people(
    memories, service, unreadable
) -> None:
    """Both counts of notes agree here, but the row that is missing could be somebody else's."""
    service.skipped = unreadable
    with pytest.raises(MemoryUnavailableError, match="could not read every saved note"):
        memories.for_user("alice").put("home", ex.LISBON)
    assert set(service.calls) == {"GET /memory/list"} and service.items == {}


def test_the_tools_never_say_nothing_is_saved_over_an_unreadable_row(
    memories, service, caplog, unreadable
) -> None:
    alice = memories.for_user("alice")
    assert alice.list() == []
    service.skipped = unreadable
    _tools_tell_an_unreadable_row(MemoryTools(alice))
    assert service.items == {}
    service.skipped = {}
    alice.put("home", ex.OSLO)
    service.skipped = unreadable
    _tools_tell_an_unreadable_row(MemoryTools(alice))
    assert [item["content"] for item in service.items.values()] == [ex.OSLO]
    assert ex.leaks(caplog.text, KEY) == []


def _tools_tell_an_unreadable_row(tools: MemoryTools) -> None:
    recalled = tools.recall("locker")
    assert "This does not mean there are none." in recalled.text
    for result in (
        recalled,
        tools.remember(ex.LISBON),
        tools.remember(ex.LISBON, "home"),
        tools.forget("home"),
    ):
        assert result.is_error and "could not read every saved note" in result.text
        assert NOTHING_SAVED not in result.text and NO_MATCH not in result.text
        assert ex.leaks(result.text, KEY) == []


def test_a_row_that_becomes_unreadable_on_a_later_page_is_an_error(
    memories, service, monkeypatch, unreadable
) -> None:
    alice = memories.for_user("alice")
    monkeypatch.setattr(_hosted, "_PAGE", 1)
    for key in ("home", "door"):
        alice.put(key, ex.LISBON)
    answer = service._list

    def second_page_differs(params, own):
        service.skipped = unreadable if params["offset"] == "1" else {}
        return answer(params, own)

    monkeypatch.setattr(service, "_list", second_page_differs)
    with pytest.raises(MemoryUnavailableError, match="could not read every saved note"):
        alice.list()


@pytest.mark.parametrize(
    ("status", "words"),
    [
        (503, "HTTP 503"),
        (401, "refused the key"),
        (403, "scopes"),
        (429, "limit of this account"),
    ],
)
def test_a_failing_service_is_told_and_leaks_nothing(
    memories, service, caplog, status, words
) -> None:
    caplog.set_level(logging.INFO)
    alice = memories.for_user("alice")
    alice.put("home", ex.OSLO)
    service.status = status
    tools = MemoryTools(alice)
    for result in (tools.recall("live"), tools.remember(ex.OSLO), tools.forget("home")):
        assert result.is_error and words in result.text
        assert ex.leaks(result.text + repr(result), KEY) == []
    with pytest.raises(MemoryUnavailableError) as caught:
        alice.search("live")
    assert caught.value.__context__ is None and caught.value.__cause__ is None
    assert ex.leaks(caplog.text, KEY) == []


def test_missing_credentials_are_refused_at_once(service) -> None:
    with pytest.raises(MissingCredentialsError):
        Memories.hosted(workspace_for=str)
    with pytest.raises(MissingCredentialsError):
        Memories.hosted(workspace_for=str, api_key=KEY, token=KEY)


def test_the_key_of_the_app_wins_over_the_environment(service, monkeypatch) -> None:
    monkeypatch.setenv("SMARTMEMORY_TOKEN", "sk_other")
    seen = []
    handle = service.handle
    monkeypatch.setattr(
        service,
        "handle",
        lambda r: (seen.append(r.headers["Authorization"]), handle(r))[1],
    )
    Memories.hosted(workspace_for=str, api_key=KEY).for_user("alice").list()
    assert set(seen) == {f"Bearer {KEY}"}


def test_nothing_secret_in_a_printed_object(memories) -> None:
    alice = memories.for_user("alice")
    note = alice.put("home", ex.LISBON, data={"said": ex.OSLO})
    for shown in (
        memories,
        alice,
        note,
        memories._people,
        vars(memories),
        vars(memories._people),
    ):
        assert ex.leaks(repr(shown), KEY) == []


def test_spaces_sort_notes_and_keep_them_apart(memories) -> None:
    alice = memories.for_user("alice")
    alice.put("home", ex.LISBON, space=("work", "trips"))
    alice.put("home", ex.LISBON, space=("private",))
    assert [n.space for n in alice.list(space=("work",))] == [("work", "trips")]
    assert (
        alice.list(space=("work",), exact=True) == []
        and alice.search("live", space=("wor",)) == []
    )
    assert alice.delete("home", space=("private",)) is True
    assert [n.space for n in alice.search("live")] == [("work", "trips")]


def test_replacing_a_note_replaces_its_data(memories) -> None:
    alice = memories.for_user("alice")
    first = alice.put("home", ex.OSLO, data={"city": "Oslo", "since": 2020})
    second = alice.put("home", ex.LISBON, data={"city": "Lisbon"})
    assert second.data == {"city": "Lisbon"} and second.created_at == first.created_at
    assert second.updated_at > first.updated_at


@pytest.mark.parametrize(
    "bad",
    [
        {"text": " "},
        {"key": ""},
        {"space": "work"},
        {"space": ("",)},
        {"data": {"x": {1}}},
    ],
)
def test_a_note_that_cannot_be_saved(memories, service, bad) -> None:
    with pytest.raises(InvalidNoteError):
        memories.for_user("alice").put(**{"key": "home", "text": ex.LISBON, **bad})
    assert service.items == {}


def test_recall_tells_no_match_from_nothing_saved(memories) -> None:
    tools = MemoryTools(memories.for_user("alice"))
    assert tools.recall("What is my number?").text == NOTHING_SAVED
    saved = tools.remember(ex.PEANUTS)
    assert saved.note_id in saved.text
    assert tools.recall("Which food must we avoid?").text == NO_MATCH
    assert ex.PEANUTS in tools.recall("allergic").text
    assert not tools.forget("not an id").is_error
    assert tools.remember(ex.SHELLFISH, note_id=saved.note_id).note_id == saved.note_id
    assert ex.PEANUTS not in tools.recall("allergic").text
    assert MemoryTools(memories.for_user("bob")).forget(saved.note_id).note_id is None
    assert tools.forget(saved.note_id).text == "The note is deleted."
    assert tools.recall("allergic").text == NOTHING_SAVED


# --- Lite and the pool ---


def test_lite_folders_are_private_and_do_not_name_the_person(lite: ex.Target) -> None:
    with Memories.lite(lite.folder) as memories:
        memories.for_user("alice").put("home", ex.LISBON)
    paths = [
        os.path.join(lite.folder, "people", name)
        for name in os.listdir(os.path.join(lite.folder, "people"))
    ]
    assert len(paths) == 1 and "alice" not in paths[0]
    assert {stat.S_IMODE(os.stat(path).st_mode) for path in (lite.folder, *paths)} == {
        0o700
    }


def test_lite_refuses_extract(tmp_path) -> None:
    with pytest.raises(ValueError, match="hosted memory only"):
        Memories.lite(tmp_path, extract=True)


def test_lite_with_more_people_than_open_folders(lite: ex.Target) -> None:
    people = [f"person {n}" for n in range(5)]
    with Memories.lite(lite.folder, max_open=2) as memories:
        with ThreadPoolExecutor(4) as threads:
            list(
                threads.map(
                    lambda p: memories.for_user(p).put("me", f"I am {p}."), people * 2
                )
            )
        assert memories._people._pool.open_count <= 2
        assert [memories.for_user(p).get("me").text for p in people] == [
            f"I am {p}." for p in people
        ]
    with pytest.raises(MemoryUnavailableError, match="closed"):
        memories.for_user("person 1").get("me")


class _Place:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


def test_the_pool_closes_idle_places_and_never_one_in_use() -> None:
    pool, opened = _notes.PlacePool(1), {}

    def lease(name: str):
        return pool.lease(name, lambda: opened.setdefault(name, _Place()))

    with lease("a") as a:
        with lease("b") as b:
            assert not a.closed and not b.closed
        assert b.closed and not a.closed
        pool.close()
        assert not a.closed
    assert a.closed


@pytest.mark.parametrize("end", ["full", "closed"])
def test_a_place_chosen_for_closing_stays_open_when_it_is_leased_again(
    monkeypatch, end
) -> None:
    """The closing thread stops between choosing "a" and closing it, and "a" is leased in that moment."""
    pool, chosen, leased = _notes.PlacePool(1), threading.Event(), threading.Event()
    opened: list[_Place] = []
    shut = pool._shut

    def open_place() -> _Place:
        opened.append(_Place())
        return opened[-1]

    def slow_shut(idle) -> None:
        if idle and threading.current_thread() is not threading.main_thread():
            chosen.set()
            assert leased.wait(10)
        shut(idle)

    def use_b() -> None:
        with pool.lease("b", _Place):
            pass

    monkeypatch.setattr(pool, "_shut", slow_shut)
    with pool.lease("a", open_place) as first:
        pass
    with ThreadPoolExecutor(1) as threads:
        closing = threads.submit(use_b)
        assert chosen.wait(10)
        with pool.lease("a", open_place) as again:
            leased.set()
            closing.result(10)
            assert again is first and not again.closed
            if end == "closed":
                pool.close()
                assert not again.closed
    # Calling the closing off must not leave a place open for good.
    assert pool.open_count == (0 if end == "closed" else 1)
    assert len(opened) == 1 and first.closed == (end == "closed")


def test_a_place_that_did_not_open_is_tried_again() -> None:
    pool, tries = _notes.PlacePool(1), []

    def open_place() -> _Place:
        tries.append(1)
        if len(tries) == 1:
            raise OSError("not now")
        return _Place()

    with pytest.raises(OSError):
        with pool.lease("a", open_place):
            pass
    with pool.lease("a", open_place) as place:
        assert not place.closed


def test_many_threads_on_a_small_pool_never_get_a_closed_place() -> None:
    pool, wrong = _notes.PlacePool(2), []
    gate = threading.Barrier(8)

    def work(n: int) -> None:
        gate.wait()
        for turn in range(300):
            with pool.lease(str((n + turn) % 5), _Place) as place:
                if place.closed:
                    wrong.append(turn)

    with ThreadPoolExecutor(8) as threads:
        list(threads.map(work, range(8)))
    assert wrong == [] and pool.open_count <= 2
