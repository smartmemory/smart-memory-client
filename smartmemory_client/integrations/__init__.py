"""Memory for agent frameworks: one person's notes, in Lite or hosted.

    memories = Memories.lite("~/.myapp/memory")                     # no account, one folder per person
    memories = Memories.hosted(workspace_for=my_users.workspace_id)  # one workspace per person

    notes = memories.for_user("alice")
    notes.put("home", "I live in Lisbon.")
    notes.search("Where do I live?")[0].text

A memory that cannot be reached raises ``MemoryUnavailableError``. It is never an empty answer.

An app must give each person their own workspace: two processes that start with the same empty workspace for two people
are not stopped at that moment.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import TYPE_CHECKING

from smartmemory_client.integrations._errors import (
    EditHeldError,
    InvalidNoteError,
    MemoriesError,
    MemoryUnavailableError,
    MissingCredentialsError,
    NoPersonError,
    SharedWorkspaceError,
    UnknownWorkspaceError,
)
from smartmemory_client.integrations._notes import Note, Notes
from smartmemory_client.integrations._tools import (
    FORGET,
    RECALL,
    REMEMBER,
    MemoryTools,
    ToolResult,
    ToolSpec,
)

if TYPE_CHECKING:
    from types import TracebackType

    from smartmemory_client.integrations._notes import People

__all__ = [
    "FORGET",
    "RECALL",
    "REMEMBER",
    "EditHeldError",
    "InvalidNoteError",
    "Memories",
    "MemoriesError",
    "MemoryTools",
    "MemoryUnavailableError",
    "MissingCredentialsError",
    "NoPersonError",
    "Note",
    "Notes",
    "SharedWorkspaceError",
    "ToolResult",
    "ToolSpec",
    "UnknownWorkspaceError",
]


class Memories:
    """Everybody's memory in one app. Make it once, then ask for one person's notes with ``for_user``."""

    def __init__(self, people: People) -> None:
        self._people = people

    @classmethod
    def lite(
        cls,
        folder: str | os.PathLike[str],
        *,
        extract: bool = False,
        max_open: int = 16,
    ) -> Memories:
        """Memory on this computer, one folder per person below ``folder``.

        Needs the ``lite`` extra and, once, ``smartmemory-core install-models``. ``max_open`` is how many people's
        folders stay open. The one idle longest is closed first, never one in use.
        """
        if extract:
            raise ValueError("extract=True works with hosted memory only")
        from smartmemory_client.integrations._lite import LitePeople

        return cls(LitePeople(folder, max_open))

    @classmethod
    def hosted(
        cls,
        *,
        workspace_for: Callable[[str], str | None],
        api_key: str | None = None,
        token: str | None = None,
        base_url: str | None = None,
        timeout: float = 30.0,
        extract: bool = False,
        max_open: int = 64,
    ) -> Memories:
        """Memory in the SmartMemory service, one workspace per person.

        ``workspace_for`` takes a user id and returns that person's workspace id. Create the workspace when the person
        signs up (``SmartMemoryClient.create_workspace``) and store its id. Two people on one workspace is an error.

        The key is ``api_key`` or ``token``, else ``SMARTMEMORY_TOKEN`` or ``SMARTMEMORY_API_KEY``. It needs the scopes
        ``read:memories``, ``write:memories`` and ``delete:memories``.

        ``extract=True`` also pulls people, places and links out of new notes. A newer note may then retire an older
        one.
        """
        from smartmemory_client.integrations._hosted import (
            HostedPeople,
            find_credential,
        )

        credential = find_credential(api_key, token)
        return cls(
            HostedPeople(
                workspace_for, credential, base_url, timeout, extract, max_open
            )
        )

    def for_user(self, user: str) -> Notes:
        """One person's notes. Nothing is opened until the first read or write."""
        return Notes(self._people, user)

    def close(self) -> None:
        """Close what is open. Operations that are running finish first."""
        self._people.close()

    def __enter__(self) -> Memories:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()

    def __repr__(self) -> str:
        return f"<Memories: {self._people!r}>"
