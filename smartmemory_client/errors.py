"""SmartMemory client exceptions.

The five HTTP-status classes lived in ``client.py`` and are re-exported from it, so
``from smartmemory_client.client import SmartMemoryClientError`` keeps working. The receipt,
conflict and stage-chain errors (REL-CALLERS-PYSDK-1) are here so ``receipt.py`` can raise them
without importing the client.
"""

from __future__ import annotations

import json
from typing import Any, Dict, Optional


class SmartMemoryClientError(Exception):
    """Base exception for SmartMemory client errors.

    Subclasses (raised by the SDK on HTTP-status errors) expose:
        status_code (int | None): the HTTP status the server returned, if any.
        detail (str): the response body (best-effort).

    Every error also carries three optional fields the save path fills in:
        retry_after_s (float | None): the server's ``Retry-After``, in seconds.
        idempotency_key (str | None): the key of the save that failed, so an explicit
            later retry can send the same key and the same body.
        attempts (int | None): how many automatic attempts were made.

    Catching ``SmartMemoryClientError`` continues to handle every typed
    subclass for backwards compatibility.
    """

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        detail: str | None = None,
        *,
        retry_after_s: float | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.detail = detail or ""
        self.retry_after_s = retry_after_s
        self.idempotency_key: Optional[str] = None
        self.attempts: Optional[int] = None

    #: Set by the Types & patterns methods (WEB-ONTOLOGY-REVIEW-PAGE-1): the contract's error ``code``, and the
    #: ``decision`` that stands now for ``already_undone``, ``decided_meanwhile`` and ``merged_away``.
    code: str | None = None
    decision: Dict[str, Any] | None = None

    #: Server ``error`` code of the response (``routing_prefs_human_only``,
    #: ``insufficient_team_permissions``, ...), set by the routing methods
    #: (WS-ROUTING-2b); ``None`` when the body carried none.
    error_code: str | None = None


class SmartMemoryNotFoundError(SmartMemoryClientError):
    """Raised on HTTP 404 — the requested resource does not exist."""


class SmartMemoryPermissionError(SmartMemoryClientError):
    """Raised on HTTP 401/403 — auth missing, expired, or insufficient."""


class SmartMemoryValidationError(SmartMemoryClientError):
    """Raised on HTTP 400/409/422 — request shape or state was rejected."""


class SmartMemoryRateLimitError(SmartMemoryClientError):
    """Raised on HTTP 429 when a request exceeds the service budget."""


class SmartMemoryRoutingConflictError(SmartMemoryValidationError):
    """Raised by ``set_routing_prefs`` on ``409 routing_prefs_version_conflict``: the
    prefs changed since they were read (WS-ROUTING-2b). Catch it, re-read with
    ``get_routing_prefs()`` and retry with the fresh ``version``."""

    error_code = "routing_prefs_version_conflict"


class SmartMemoryServerError(SmartMemoryClientError):
    """Raised on HTTP 5xx — the server failed to process the request."""


class SmartMemoryTransportError(SmartMemoryClientError):
    """Raised when the request never got an HTTP answer (connection lost, timeout).

    This is the "transport loss" the save retry policy (ST14) retries with the same key.
    """


class WriteOutcomeUnknown(SmartMemoryClientError):
    """A write may have committed. Read the current state before deliberately retrying.

    ``code`` is ``"outcome_unknown"`` when a Types & patterns method raised it.
    """

    code = "write_outcome_unknown"


class ReceiptError(SmartMemoryClientError):
    """The server answered, but the body is not a receipt this client can read as success.

    ``code`` is one of ``unsupported_version`` (major other than 1), ``unsupported_subject``,
    ``unsupported_state`` (an enum value this reader does not know at that ``schema_version``),
    ``malformed_receipt`` (a required field is missing, has the wrong type or breaks a contract condition) or ``not_a_receipt`` (a legacy projection or an old-style body).
    The handle survives: ``run_id`` and ``status_url`` are filled whenever the body carried them, and
    ``raw`` is the decoded body, so a caller can keep polling or show the opaque value. Never success.
    """

    def __init__(
        self,
        message: str,
        *,
        code: str,
        run_id: Optional[str] = None,
        status_url: Optional[str] = None,
        raw: Optional[Dict[str, Any]] = None,
        opaque: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.run_id = run_id
        self.status_url = status_url
        self.raw = raw or {}
        self.opaque = opaque or {}


class SaveConflictError(SmartMemoryValidationError):
    """HTTP 409 on a save or an edit: the scoped admission conflict, no new run was created.

    ``code`` is the contract's ``admission_error.code`` (``revision_conflict``, ``idempotency_conflict`` or
    ``retry_key_expired``), or ``None`` when the 409 body carried none (a WARNING is logged). A revision
    conflict also exposes ``expected_revision`` and ``current_revision``. The caller keeps its draft;
    the SDK never retries a 409 and never mints a new key.
    """

    code: Optional[str] = None

    def __init__(
        self,
        message: str,
        *,
        code: Optional[str] = None,
        status_code: int | None = 409,
        detail: str | None = None,
        expected_revision: Any = None,
        current_revision: Any = None,
        body: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message, status_code=status_code, detail=detail)
        self.code = code
        self.expected_revision = expected_revision
        self.current_revision = current_revision
        self.body = body or {}


class RevisionConflictError(SaveConflictError):
    """The item changed since ``expected_revision`` (G131). Review the current version before editing."""


class IdempotencyConflictError(SaveConflictError):
    """The retry key is bound to a different request."""


class RetryKeyExpiredError(SaveConflictError):
    """The 30-day retry key binding expired (G178). Keep the draft and ask before saving as new."""


#: Public stage-chain codes (ST33, ``save-read-client-contract.json#/$defs/stage_client_error``).
STAGE_CHAIN_CODES = (
    "stage_result_pending",
    "stage_result_expired",
    "stage_result_unavailable",
    "stage_chain_invalid",
    "stage_scope_denied",
    "unsupported_receipt_version",
)


class StageChainError(SmartMemoryClientError):
    """A public stage call cannot chain from the predecessor it was given (ST33, G169).

    ``code`` is one of ``STAGE_CHAIN_CODES``. ``run_id`` is the predecessor's receipt run when it may be
    disclosed (``None`` when hidden). A failed job's own receipt ``error.code`` is never overwritten by this.
    """

    def __init__(
        self,
        message: str,
        *,
        code: str,
        run_id: Optional[str] = None,
        retryable: bool = False,
        status_code: int | None = None,
        detail: str | None = None,
    ) -> None:
        super().__init__(message, status_code=status_code, detail=detail)
        if code not in STAGE_CHAIN_CODES:
            raise ValueError(f"unknown stage chain code {code!r}")
        self.code = code
        self.run_id = run_id
        self.retryable = retryable


def _conflict_wire(error: "SmartMemoryClientError") -> dict:
    """The 409 body's ``detail`` object as the service sent it, ``{}`` when it is not JSON."""
    try:
        body = json.loads(error.detail or "")
    except (TypeError, ValueError):
        return {}
    inner = body.get("detail") if isinstance(body, dict) else None
    return inner if isinstance(inner, dict) else {}


class RecallConflictError(SmartMemoryValidationError):
    """Strict recall refused (409). Scoped pairs are retained in JSON detail.

    ``method`` is how the conflict was decided (``"aligned_text"`` or ``"jev"``), read unchanged from the body; ``None``
    when the service did not send it.
    """

    code = "recall_conflict"

    @property
    def method(self) -> Optional[str]:
        return _conflict_wire(self).get("method")


class ConflictCheckUndecidedError(SmartMemoryValidationError):
    """A strict read (``fail_if_conflicted=True``) held pairs its conflict check could not decide (409
    ``conflict_check_undecided``). Not a proven conflict, so it is not a ``RecallConflictError``.

    ``pairs`` (scoped id pairs) and ``reason`` (fixed text, no claim text) are read from the response detail.
    With the server setting ``conflict_check_unsure="mark"`` the read succeeds instead and
    ``SmartMemoryClient.last_conflict_check`` holds the same pairs.
    """

    code = "conflict_check_undecided"

    def _wire(self) -> dict:
        return _conflict_wire(self)

    @property
    def pairs(self) -> list:
        return [list(pair) for pair in self._wire().get("pairs") or []]

    @property
    def reason(self) -> str:
        return str(self._wire().get("reason") or "")

    @property
    def method(self) -> Optional[str]:
        """How the pairs were checked (``"aligned_text"`` or ``"jev"``), unchanged from the body, else ``None``."""
        return self._wire().get("method")

    @property
    def hint(self) -> Optional[str]:
        """One sentence on turning the conflict judge on, when the service sent it."""
        return self._wire().get("hint")

    @property
    def pairs_not_checked(self) -> Optional[int]:
        """How many pairs were not checked, when the service sent the count."""
        return self._wire().get("pairs_not_checked")


class DecisionHistoryProtectedError(SmartMemoryValidationError):
    """HTTP 409 ``decision_history_protected``: a generic write (``update``, ``add_edge``, ``link``, a zettel link or
    a bulk graph write) would change a decision's history (its status, supersession or lifecycle links). Nothing was
    written; use the decision calls (``/memory/decisions/...``) instead. Never retried."""

    error_code = "decision_history_protected"


class DecisionConflictError(SmartMemoryValidationError):
    """HTTP 409 ``decision_conflict`` from ``create_decision``: the new decision contradicts rules in force and was
    NOT recorded (DECISION-CREATE-CONFLICT-CHECK-ALL-PATHS-1).

    ``conflicts`` is the list of rules it contradicts, each ``{id, content, kind, why?, dropped?}`` (``kind`` is
    ``replaces`` or ``clash``). ``choices`` is what the caller may answer (``replace``, ``keep_both``, ``cancel``).
    Call ``create_decision`` again with the same content and ``conflict_choices={rule_id: "replace"}`` (or
    ``{rule_id: {"choice": "keep_both", "scope": "..."}}``, or ``"cancel"``). A choice set that does not name exactly
    the rules found now is refused with a fresh 409.
    """

    error_code = "decision_conflict"

    def _wire(self) -> dict:
        return _conflict_wire(self)

    @property
    def conflicts(self) -> list:
        return [
            dict(rule)
            for rule in self._wire().get("conflicts") or []
            if isinstance(rule, dict)
        ]

    @property
    def choices(self) -> list:
        return list(self._wire().get("choices") or [])

    @property
    def message(self) -> str:
        return str(self._wire().get("message") or "")


# --- Work checkpoints (CORE-PLAN-NEXT-LOOP-1): one class per contract error code ---


class CheckpointNotFoundError(SmartMemoryNotFoundError):
    """HTTP 404 ``checkpoint_not_found``: no such checkpoint for this caller. Another workspace's checkpoint, or
    another user's personal one, reads the same way, so existence is not disclosed."""

    error_code = "checkpoint_not_found"


class PlanNotFoundError(SmartMemoryNotFoundError):
    """HTTP 404 ``plan_not_found``: ``save_checkpoint`` named a plan this caller cannot see; nothing was saved."""

    error_code = "plan_not_found"


class CheckpointsOffError(SmartMemoryNotFoundError):
    """HTTP 404 ``checkpoints_off``: checkpoints are switched off on this service. This is not "no checkpoint"."""

    error_code = "checkpoints_off"


class NextActionNotReadyError(SmartMemoryValidationError):
    """HTTP 409 ``next_action_not_ready``: the next action's plan task cannot start yet; nothing was saved.
    ``unmet_dependencies`` lists the task ids that are not complete."""

    error_code = "next_action_not_ready"

    @property
    def unmet_dependencies(self) -> list[str]:
        return list(_checkpoint_detail(self.detail).get("unmet_dependencies") or [])


class CheckpointInvalidError(SmartMemoryValidationError):
    """HTTP 400 ``checkpoint_invalid``: the request was rejected. ``field`` names the request field at fault."""

    error_code = "checkpoint_invalid"

    @property
    def field(self) -> Optional[str]:
        return _checkpoint_detail(self.detail).get("field")


def _checkpoint_detail(body: str) -> Dict[str, Any]:
    """The ``detail`` object of a checkpoint error body, or ``{}`` when the body carries none."""
    try:
        detail = json.loads(body).get("detail")
    except (TypeError, ValueError, AttributeError):
        return {}
    return detail if isinstance(detail, dict) else {}
