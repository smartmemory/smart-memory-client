"""Errors of the framework adapters.

Every message is fixed text, at most with an HTTP status or an exception type. It never carries a key, a note's text or
what the service answered. Raise them outside an ``except`` block, so the original error (which can carry all three)
does not travel along as context.
"""

from __future__ import annotations

from smartmemory_client.errors import (
    SmartMemoryNotFoundError,
    SmartMemoryTransportError,
    WriteOutcomeUnknown,
)

INSTALL_MODELS = "smartmemory-core install-models"
INSTALL_LITE = 'pip install "smartmemory-client[lite]"'
SCOPES = "read:memories, write:memories and delete:memories"


class MemoriesError(Exception):
    """Base of every error the adapters raise."""


class MemoryUnavailableError(MemoriesError):
    """Memory could not be read or written. It never means that there are no notes."""


class UnknownWorkspaceError(MemoryUnavailableError):
    """The app named no workspace for this person, or the service refused the one it named."""


class MissingCredentialsError(MemoriesError):
    """No API key or token was given for hosted memory."""


class NoPersonError(MemoriesError, ValueError):
    """No user was given, so there is nobody whose notes may be opened."""


class SharedWorkspaceError(MemoriesError):
    """Two people lead to one place, or a note in this place belongs to somebody else."""

    def __init__(self) -> None:
        super().__init__(
            "This memory holds notes of another person, so it was not read or changed. Give each person "
            "their own workspace."
        )


class EditHeldError(MemoriesError):
    """The workspace holds edits for review. The old text still stands."""

    def __init__(self) -> None:
        super().__init__(
            "The new text was not saved: this workspace holds edits for review. The old text still stands "
            "until a person approves the edit."
        )


class InvalidNoteError(MemoriesError, ValueError):
    """The key, text, label or data of a note cannot be used."""


def explain(action: str, error: BaseException) -> MemoriesError:
    """The error to raise for a failure underneath, told by its type and HTTP status only."""
    name = type(error).__name__
    status = getattr(error, "status_code", None)
    if isinstance(error, MemoriesError):
        return error
    if name == "MissingModelError":
        return MemoryUnavailableError(
            f"Could not {action}: the language file of Lite is missing. Run once: {INSTALL_MODELS}"
        )
    if isinstance(error, WriteOutcomeUnknown):
        return MemoryUnavailableError(
            f"Could not {action} for certain: the answer was lost, so it may or may not have been done."
        )
    if status == 401:
        return MemoryUnavailableError(
            f"Could not {action}: the service refused the key (HTTP 401)."
        )
    if status == 403:
        return UnknownWorkspaceError(
            f"Could not {action}: the service refused access (HTTP 403). The workspace is unknown to this key, "
            f"or the key lacks one of the scopes {SCOPES}."
        )
    if status == 429:
        return MemoryUnavailableError(
            f"Could not {action}: the limit of this account is used up for now (HTTP 429). Try again later."
        )
    if status is not None:
        return MemoryUnavailableError(
            f"Could not {action}: the service answered HTTP {status}."
        )
    if isinstance(error, SmartMemoryTransportError):
        return MemoryUnavailableError(
            f"Could not {action}: the service could not be reached."
        )
    return MemoryUnavailableError(
        f"Could not {action}: memory could not be reached ({name})."
    )


def is_missing(error: BaseException) -> bool:
    """True when the service says that there is no such note."""
    return isinstance(error, SmartMemoryNotFoundError)
