"""Workflow, placement and move shapes (SM-WORKFLOW-CLIENTS-1).

Contract: ``contracts/workflows.json`` 1.0.0 (versioned copy
``smart-memory-docs/docs/features/SM-WORKFLOW-KIND-1/workflows-contract.json``); the service routes as landed
(SM-WORKFLOW-SERVICE-1, ``memory_service/api/routes/workflows.py``) win where the two differ. Typing only: the
client returns the service's JSON as dicts, the way ``models/links.py`` does.
"""

# 1. Imports ------------------------------------------------------------------------------------------------------------
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional, TypedDict

# 2. Enumerations -------------------------------------------------------------------------------------------------------
WorkflowStatus = Literal["candidate", "active", "dismissed", "archived"]
WorkflowLevel = Literal["private", "team"]
StageMarker = Literal["open", "waiting", "done"]


# 3. Workflows ----------------------------------------------------------------------------------------------------------
class ItemRef(TypedDict):
    """The item a placement holds: ``{"kind": "person", "id": "..."}``."""

    kind: str
    id: str


class StageBound(TypedDict, total=False):
    """A stage bound to a record field: entering the stage writes ``field = value``."""

    field: str
    value: Any


class Stage(TypedDict, total=False):
    label: str
    marker: StageMarker
    status: str
    bound: StageBound


class Workflow(TypedDict, total=False):
    """One workflow (``schemas.workflow``)."""

    id: str
    workspace_id: str
    name: str
    owner: str
    level: WorkflowLevel
    status: WorkflowStatus
    version: int
    stages: List[Stage]
    item_kinds: List[str]
    flow: Optional[str]
    spec_digest: Optional[str]
    validated_by: Optional[Dict[str, Any]]
    step_stage: Optional[Dict[str, str]]
    waits: Optional[List[Dict[str, Any]]]
    rule_steps: Optional[List[str]]
    rule_domain: Optional[str]
    proposed_from: Optional[Dict[str, Any]]
    proposed_change: Optional[Dict[str, Any]]
    came_from: Optional[str]
    created_at: str
    updated_at: str
    # Set on an admin open of another member's private workflow (P2).
    opened_as_admin: bool


class WorkflowPage(TypedDict):
    """``GET /memory/workflows``."""

    workflows: List[Workflow]
    total: int


class WorkflowVersion(TypedDict, total=False):
    version: int
    body: Dict[str, Any]
    accepted_by: str
    accepted_at: str


class WorkflowVersionPage(TypedDict, total=False):
    """``GET /memory/workflows/{id}/versions``."""

    versions: List[WorkflowVersion]
    total: int


# 4. Placements and moves -----------------------------------------------------------------------------------------------
class FieldWrite(TypedDict, total=False):
    field: str
    value: Any
    previous: Any


class WorkflowMove(TypedDict, total=False):
    """One move (``schemas.workflow_move``); append-only, never edited (``history_append_only``)."""

    id: str
    placement_id: str
    workflow_id: str
    workflow_name: str
    # ``from`` is a Python keyword: read it as ``move["from"]``.
    to: str
    by: str
    via: str
    at: str
    reason: Optional[str]
    field_write: Optional[FieldWrite]
    idempotency_key: str


class WorkflowPlacement(TypedDict, total=False):
    """One item on one workflow (``schemas.workflow_placement``)."""

    id: str
    workflow_id: str
    workflow_version: int
    item_ref: ItemRef
    stage: str
    level: WorkflowLevel
    run_id: Optional[str]
    placed_by: str
    placed_at: str
    came_from: Optional[str]
    # Only on ``item_placements`` (``placements_for_item``).
    workflow_name: str
    moves: List[WorkflowMove]
    moves_total: int
    moves_truncated: bool


class PlacementCreated(TypedDict):
    """``POST /memory/workflows/{id}/placements``: the placement and its first move."""

    placement: WorkflowPlacement
    move: Optional[WorkflowMove]


class PlacementPage(TypedDict, total=False):
    """``GET /memory/workflows/{id}/placements`` and ``GET /memory/items/placements``."""

    placements: List[WorkflowPlacement]
    total: int


class MoveAppended(TypedDict):
    """``POST /memory/placements/{id}/moves``: ``replayed`` is true when the idempotency key was seen (nothing added)."""

    move: WorkflowMove
    replayed: bool


class MovePage(TypedDict):
    """``GET /memory/placements/{id}/moves``: newest first."""

    moves: List[WorkflowMove]
    total: int


__all__ = [
    "FieldWrite",
    "ItemRef",
    "MoveAppended",
    "MovePage",
    "PlacementCreated",
    "PlacementPage",
    "Stage",
    "StageBound",
    "StageMarker",
    "Workflow",
    "WorkflowLevel",
    "WorkflowMove",
    "WorkflowPage",
    "WorkflowPlacement",
    "WorkflowStatus",
    "WorkflowVersion",
    "WorkflowVersionPage",
]
