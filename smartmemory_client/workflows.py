"""Workflow, placement and move methods of ``SmartMemoryClient`` (SM-WORKFLOW-CLIENTS-1).

Routes: ``/memory/workflows*``, ``/memory/placements*`` and ``/memory/items/placements`` from SM-WORKFLOW-SERVICE-1.
Method names mirror the contract endpoint names (``contracts/workflows.json``) with a ``workflows_`` or
``placements_`` prefix. Errors raise the client's status-classed exceptions; ``workflow_error_code(exc)`` reads the
contract code (``workflow_not_found``, ``version_conflict`` ...) from the answer.

Privacy: another member's private workflow, placement or move list answers 404 ``workflow_not_found`` /
``placement_not_found`` exactly like an id that does not exist. Opening one as an admin is a deliberate act: pass
``admin_open="<reason>"`` (sent as the ``X-Workflow-Admin-Open`` header, logged by the service).
"""

# 1. Imports ------------------------------------------------------------------------------------------------------------
from __future__ import annotations

import json
from typing import Any, Dict, List, Mapping, Optional

from smartmemory_client.models.workflows import (
    MoveAppended,
    MovePage,
    PlacementCreated,
    PlacementPage,
    Workflow,
    WorkflowPage,
    WorkflowPlacement,
    WorkflowVersionPage,
)
from smartmemory_client.path_guard import path_id

ADMIN_OPEN_HEADER = "X-Workflow-Admin-Open"
IDEMPOTENCY_HEADER = "Idempotency-Key"


# 2. Helpers ------------------------------------------------------------------------------------------------------------
def workflow_error_code(exc: BaseException) -> Optional[str]:
    """The contract error code of a failed workflow call (``{"error": code, "message": ...}``), else None."""
    detail = getattr(exc, "detail", None)
    if not isinstance(detail, str):
        return None
    try:
        body = json.loads(detail)
    except ValueError:
        return None
    if isinstance(body, dict):
        code = body.get("error")
        if isinstance(code, str):
            return code
        nested = body.get("detail")
        if isinstance(nested, dict) and isinstance(nested.get("code"), str):
            return nested["code"]
    return None


def _wf(workflow_id: str) -> str:
    return "/memory/workflows/" + path_id(workflow_id, under="/memory/workflows/")


def _pl(placement_id: str) -> str:
    return "/memory/placements/" + path_id(placement_id, under="/memory/placements/")


def _page(limit: Optional[int], offset: int, **extra: Any) -> Dict[str, Any]:
    params: Dict[str, Any] = {k: v for k, v in extra.items() if v is not None}
    if limit is not None:
        params["limit"] = limit
    if offset:
        params["offset"] = offset
    return params


def _admin(admin_open: Optional[str]) -> Optional[Dict[str, str]]:
    if admin_open is None:
        return None
    return {ADMIN_OPEN_HEADER: admin_open or "admin open"}


def _ref(item_ref: Mapping[str, str]) -> Dict[str, str]:
    if (
        not isinstance(item_ref, Mapping)
        or not item_ref.get("kind")
        or not item_ref.get("id")
    ):
        raise ValueError("item_ref needs a non-empty kind and id")
    return {"kind": str(item_ref["kind"]), "id": str(item_ref["id"])}


# 3. Workflow methods ---------------------------------------------------------------------------------------------------
class WorkflowsMixin:
    """Mixed into ``SmartMemoryClient``; every call goes through its ``_request``."""

    _request: Any  # provided by SmartMemoryClient

    def workflows_list(
        self,
        *,
        status: Optional[str] = None,
        owner: Optional[str] = None,
        limit: Optional[int] = None,
        offset: int = 0,
        admin_open: Optional[str] = None,
    ) -> WorkflowPage:
        """Workflows the caller may see (own private, every team one); ``owner`` may name only the caller."""
        params = _page(limit, offset, status=status, owner=owner)
        return self._request(
            "GET", "/memory/workflows", params=params, headers=_admin(admin_open)
        )

    def workflows_create(self, spec: Mapping[str, Any]) -> Workflow:
        """Create a workflow (no id, version or timestamps; ``status`` optional: active|candidate)."""
        return self._request("POST", "/memory/workflows", json_body=dict(spec))

    def workflows_get(
        self, workflow_id: str, *, admin_open: Optional[str] = None
    ) -> Workflow:
        return self._request("GET", _wf(workflow_id), headers=_admin(admin_open))

    def workflows_update(self, workflow_id: str, *, name: str) -> Workflow:
        """Rename only (no version bump); every other change is a proposal (``workflows_propose_change``)."""
        return self._request("PATCH", _wf(workflow_id), json_body={"name": name})

    def workflows_list_versions(
        self, workflow_id: str, *, limit: Optional[int] = None, offset: int = 0
    ) -> WorkflowVersionPage:
        return self._request(
            "GET", _wf(workflow_id) + "/versions", params=_page(limit, offset)
        )

    def workflows_propose_change(
        self,
        workflow_id: str,
        after: Mapping[str, Any],
        *,
        base_version: int,
        proposed_by: Optional[str] = None,
    ) -> Workflow:
        """File an inert proposal (a candidate); nothing changes until the owner accepts it."""
        body: Dict[str, Any] = {"after": dict(after), "base_version": base_version}
        if proposed_by is not None:
            body["proposed_by"] = proposed_by
        return self._request("POST", _wf(workflow_id) + "/versions", json_body=body)

    def workflows_accept(
        self,
        workflow_id: str,
        *,
        expected_version: Optional[int] = None,
        stage_dispositions: Optional[Mapping[str, Any]] = None,
    ) -> Workflow:
        """Owner only; ``expected_version`` answers 409 ``version_conflict`` when the head moved."""
        body: Dict[str, Any] = {}
        if expected_version is not None:
            body["expected_version"] = expected_version
        if stage_dispositions is not None:
            body["stage_dispositions"] = dict(stage_dispositions)
        return self._request("POST", _wf(workflow_id) + "/accept", json_body=body)

    def workflows_dismiss(self, workflow_id: str) -> Workflow:
        return self._request("POST", _wf(workflow_id) + "/dismiss")

    def workflows_archive(self, workflow_id: str) -> Workflow:
        return self._request("POST", _wf(workflow_id) + "/archive")

    # 4. Placement methods ----------------------------------------------------------------------------------------------
    def placements_create(
        self,
        workflow_id: str,
        item_ref: Mapping[str, str],
        *,
        stage: Optional[str] = None,
        run_id: Optional[str] = None,
        came_from: Optional[str] = None,
    ) -> PlacementCreated:
        """Place an item (first stage by default); a second place of the same item answers 409 ``placement_exists``."""
        body: Dict[str, Any] = {"item_ref": _ref(item_ref)}
        for key, value in (
            ("stage", stage),
            ("run_id", run_id),
            ("came_from", came_from),
        ):
            if value is not None:
                body[key] = value
        return self._request("POST", _wf(workflow_id) + "/placements", json_body=body)

    def placements_list(
        self,
        workflow_id: str,
        *,
        stage: Optional[str] = None,
        limit: Optional[int] = None,
        offset: int = 0,
        admin_open: Optional[str] = None,
    ) -> PlacementPage:
        """The board: placements of a workflow, optionally one stage."""
        params = _page(limit, offset, stage=stage)
        return self._request(
            "GET",
            _wf(workflow_id) + "/placements",
            params=params,
            headers=_admin(admin_open),
        )

    def placements_get(
        self, placement_id: str, *, admin_open: Optional[str] = None
    ) -> WorkflowPlacement:
        return self._request("GET", _pl(placement_id), headers=_admin(admin_open))

    def placements_delete(
        self,
        placement_id: str,
        *,
        reason: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> WorkflowPlacement:
        """Take an item off a board: appends a final move, deletes no history."""
        params = {"reason": reason} if reason is not None else None
        headers = (
            {IDEMPOTENCY_HEADER: idempotency_key}
            if idempotency_key is not None
            else None
        )
        return self._request(
            "DELETE", _pl(placement_id), params=params, headers=headers
        )

    def placements_append_move(
        self,
        placement_id: str,
        *,
        to: str,
        by: str,
        via: str,
        idempotency_key: str,
        reason: Optional[str] = None,
        field_write: Optional[Mapping[str, Any]] = None,
    ) -> MoveAppended:
        """Append one move; the same key and body again answers the stored move with ``replayed`` and adds nothing."""
        if not idempotency_key:
            raise ValueError("idempotency_key is required: a move is appended once")
        body: Dict[str, Any] = {
            "to": to,
            "by": by,
            "via": via,
            "idempotency_key": idempotency_key,
        }
        if reason is not None:
            body["reason"] = reason
        if field_write is not None:
            body["field_write"] = dict(field_write)
        return self._request("POST", _pl(placement_id) + "/moves", json_body=body)

    def placements_list_moves(
        self,
        placement_id: str,
        *,
        limit: Optional[int] = None,
        offset: int = 0,
        admin_open: Optional[str] = None,
    ) -> MovePage:
        """Every move of a placement, newest first. There is no edit or delete of a move."""
        return self._request(
            "GET",
            _pl(placement_id) + "/moves",
            params=_page(limit, offset),
            headers=_admin(admin_open),
        )

    def placements_for_item(
        self,
        item_ref: Mapping[str, str],
        *,
        include_moves: bool = False,
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> PlacementPage:
        """Every placement the caller may see for one item (it may sit in several workflows); with ``include_moves``
        each carries its moves newest first (note B6: an item's history across workflows)."""
        ref = _ref(item_ref)
        params = _page(limit, offset, kind=ref["kind"], id=ref["id"])
        if include_moves:
            params["include_moves"] = "true"
        return self._request("GET", "/memory/items/placements", params=params)

    def placements_history(self, item_ref: Mapping[str, str]) -> List[Dict[str, Any]]:
        """Note B6: every move of an item across the workflows the caller may see, newest first.

        Each move carries ``workflow_id`` and ``workflow_name`` (stamped from its placement when the move lacks them),
        ``by`` and ``at``. Reads every placement page, and the full move list of a placement whose embedded moves were
        truncated (``moves_truncated``), so nothing is missing.
        """
        moves: List[Dict[str, Any]] = []
        offset = 0
        while True:
            page = self.placements_for_item(
                item_ref, include_moves=True, limit=100, offset=offset
            )
            rows = page.get("placements") or []
            for placement in rows:
                moves.extend(self._placement_moves_all(placement))
            offset += len(rows)
            total = page.get("total")
            if not rows or total is None or offset >= total:
                break
        moves.sort(key=lambda m: (m.get("at") or "", m.get("id") or ""), reverse=True)
        return moves

    def _placement_moves_all(
        self, placement: Mapping[str, Any]
    ) -> List[Dict[str, Any]]:
        rows = list(placement.get("moves") or [])
        if placement.get("moves_truncated"):
            rows, offset = [], 0
            while True:
                page = self.placements_list_moves(
                    placement["id"], limit=200, offset=offset
                )
                chunk = page.get("moves") or []
                rows.extend(chunk)
                offset += len(chunk)
                if not chunk or offset >= (page.get("total") or 0):
                    break
        stamp = {
            "workflow_id": placement.get("workflow_id"),
            "workflow_name": placement.get("workflow_name"),
        }
        return [
            {**{k: v for k, v in stamp.items() if v is not None}, **move}
            for move in rows
        ]


__all__ = [
    "ADMIN_OPEN_HEADER",
    "IDEMPOTENCY_HEADER",
    "WorkflowsMixin",
    "workflow_error_code",
]
