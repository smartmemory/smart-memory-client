"""Audit log methods of ``SmartMemoryClient`` (AUDIT-LOG-SDK-1).

Routes (service AUDIT-LOG-READ-1, contract ``audit-event-contract.json`` ``routes``):
``GET /memory/audit/events`` (a page, Team and Enterprise) and ``GET /memory/audit/events/export`` (a streamed file,
Enterprise). Both read one workspace, named by the caller: it is sent as ``X-Workspace-Id`` and nothing else is added.

Errors raise the client's status-classed exceptions, never an empty answer: 402 ``audit_log_plan_required`` or
``audit_export_enterprise_only`` (``SmartMemoryClientError``, ``status_code == 402``; the body carries ``upgrade_url``),
403 ``audit_log_admin_only`` (``SmartMemoryPermissionError``), 404 ``workspace_not_found``
(``SmartMemoryNotFoundError``), 422 ``audit_query_invalid`` (``SmartMemoryValidationError``). ``audit_error_code(exc)``
reads the contract code from the failed call.
"""

# 1. Imports ------------------------------------------------------------------------------------------------------------
from __future__ import annotations

import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Union
from uuid import uuid4

from httpx import Response, TransportError

from smartmemory_client.errors import SmartMemoryTransportError

LIST_PATH = "/memory/audit/events"
VERIFY_PATH = "/memory/audit/verify"
EXPORT_PATH = LIST_PATH + "/export"
EXPORT_FORMATS = ("csv", "jsonl")
log = logging.getLogger(__name__)


# 2. Helpers ------------------------------------------------------------------------------------------------------------
def audit_error_code(exc: BaseException) -> Optional[str]:
    """The contract error code of a failed audit call (``audit_log_admin_only`` ...), else None."""
    detail = getattr(exc, "detail", None)
    if not isinstance(detail, str):
        return None
    try:
        body = json.loads(detail)
    except ValueError:
        return None
    nested = body.get("detail") if isinstance(body, dict) else None
    for holder in (nested, body):
        if isinstance(holder, dict) and isinstance(holder.get("error"), str):
            return holder["error"]
    return None


def _time(value: Union[str, datetime, None]) -> Optional[str]:
    return value.isoformat() if isinstance(value, datetime) else value


def _workspace_headers(workspace_id: str) -> Dict[str, str]:
    if not workspace_id:
        raise ValueError(
            "workspace_id is required: the audit log is read one workspace at a time"
        )
    return {"X-Workspace-Id": workspace_id}


def _drop_none(params: Dict[str, Any]) -> Dict[str, Any]:
    return {key: value for key, value in params.items() if value is not None}


# 3. Public API ---------------------------------------------------------------------------------------------------------
class AuditLogMixin:
    """List and export a workspace's audit events (workspace and tenant admins)."""

    def list_audit_events(
        self,
        workspace_id: str,
        *,
        since: Union[str, datetime, None] = None,
        until: Union[str, datetime, None] = None,
        kinds: Optional[List[str]] = None,
        actor: Optional[str] = None,
        result: Optional[str] = None,
        cursor: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> Dict[str, Any]:
        """One page: ``{"events", "next_cursor", "workspace_id", "retention_days", "recording_since"}``.

        ``kinds`` are exact kinds or a family prefix ending in ``.``; ``actor`` is ``<kind>:<id>`` as returned;
        ``result`` is ``ok``, ``refused``, ``error`` or ``unknown``. Pass ``next_cursor`` back as ``cursor`` for
        the next page (``None`` ends the list). Unset ``since`` / ``until`` leave the service default (last 7 days).
        """
        params = _drop_none(
            {
                "since": _time(since),
                "until": _time(until),
                "kind": list(kinds) if kinds else None,
                "actor": actor,
                "result": result,
                "cursor": cursor,
                "limit": limit,
            }
        )
        return self._request(
            "GET", LIST_PATH, params=params, headers=_workspace_headers(workspace_id)
        )

    def export_audit_events(
        self,
        workspace_id: str,
        *,
        since: Union[str, datetime],
        until: Union[str, datetime],
        format: str = "jsonl",
        kinds: Optional[List[str]] = None,
        actor: Optional[List[str]] = None,
        result: Optional[List[str]] = None,
        dest: Union[str, Path, None] = None,
    ) -> Union[Path, Iterator[str]]:
        """Export the window (at most 366 days) as ``jsonl`` or ``csv`` lines, oldest first (Enterprise).

        With ``dest`` the file is written there and its ``Path`` returned. Without it, an iterator of lines is
        returned. Either way a refusal (402, 403, 404, 422) raises here, before any line is returned.
        """
        if format not in EXPORT_FORMATS:
            raise ValueError("format is csv or jsonl")
        params = _drop_none(
            {
                "since": _time(since),
                "until": _time(until),
                "format": format,
                "kind": list(kinds) if kinds else None,
                "actor": list(actor) if actor else None,
                "result": list(result) if result else None,
            }
        )
        response = self._open_export(params, _workspace_headers(workspace_id))
        lines = _LineStream(response)
        if dest is None:
            return lines
        try:
            return _write_lines(lines, Path(dest))
        finally:
            lines.close()

    def verify_audit_chain(
        self,
        item_id: Optional[str] = None,
        item_limit: int = 100,
        item_offset: int = 0,
        *,
        workspace_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Ask the service "was anything rewritten?" (PLAT-AUDIT-VERIFY-MCP-1, Enterprise).

        Calls ``GET /memory/audit/verify`` and returns the body verbatim. With ``item_id`` it is item mode
        (``mode == "item"``, ``chain_verified`` is true, false or None for an all-legacy chain). Without it, workspace
        mode: one page of the latest checkpoint manifest (``mode == "workspace"``, one ``state``). A page with
        ``items_checked < items_total`` is PARTIAL, not a whole-workspace verdict; page with ``item_offset``.

        The state is the service's; it is never recomputed or reordered here. A refusal raises, never returns:
        402 (not Enterprise; per-item status is free through ``explain()``), 503 (``chain_verification_unavailable``,
        no verdict was computed). ``audit_error_code(exc)`` reads the code. ``workspace_id`` names the workspace of
        this call; left out, the client's own workspace header is used. Scope is never widened.
        """
        params = _drop_none(
            {"item_id": item_id, "item_limit": item_limit, "item_offset": item_offset}
        )
        if workspace_id is not None and not str(workspace_id).strip():
            raise ValueError(
                "workspace_id is blank: leave it out to use the client's own workspace, or name one"
            )
        headers = _workspace_headers(workspace_id) if workspace_id is not None else None
        return self._request("GET", VERIFY_PATH, params=params, headers=headers)

    # 4. Internal helpers -----------------------------------------------------------------------------------------------
    def _open_export(self, params: Dict[str, Any], headers: Dict[str, str]) -> Response:
        """Open the streamed export and raise the client's typed error on any refusal."""
        from smartmemory_client.client import (
            _exception_for_status,
            _printable_detail,
            _retry_after_s,
        )

        request_headers = {**self.headers, **headers}
        try:
            request = self._client.build_request(
                "GET",
                f"{self.base_url}{EXPORT_PATH}",
                params=params,
                headers=request_headers,
                timeout=self._effective_timeout(),
            )
            response = self._client.send(request, stream=True)
        except TransportError as e:
            raise SmartMemoryTransportError(f"Request failed: {e}") from e
        if response.status_code >= 400:
            try:
                response.read()
                status, detail = response.status_code, response.text
                raise _exception_for_status(status, detail)(
                    f"Request failed: {status} - Detail: {_printable_detail(status, detail)}",
                    status_code=status,
                    detail=detail,
                    retry_after_s=_retry_after_s(response),
                )
            finally:
                response.close()
        return response


class _LineStream:
    """Lines of an opened export response. The response is closed when the lines run out, on an error, on
    ``close()``, or when the stream is dropped, so an unstarted or abandoned stream never leaks its connection."""

    def __init__(self, response: Response) -> None:
        self._response = response
        self._lines: Optional[Iterator[str]] = None

    def __iter__(self) -> "_LineStream":
        return self

    def __next__(self) -> str:
        if self._response.is_closed:
            raise StopIteration
        try:
            if self._lines is None:
                self._lines = self._response.iter_lines()
            return next(self._lines)
        except StopIteration:
            self.close()
            raise
        except TransportError as e:
            self.close()
            raise SmartMemoryTransportError(f"Request failed: {e}") from e
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        self._response.close()

    def __del__(self) -> None:
        try:
            self._response.close()
        except Exception:  # interpreter teardown: nothing left to release
            pass


def _drain_lines(response: Response) -> Iterator[str]:
    """Kept for callers that hand in an opened response: a stream that owns its close."""
    return _LineStream(response)


def _write_lines(lines: Iterator[str], dest: Path) -> Path:
    """Write the stream to ``dest``, replacing an existing file only once the new export is complete.

    The lines go to a new file beside ``dest`` that is renamed over it at the end. A stream that fails midway removes
    that file and leaves ``dest`` as it was. A pipe or device cannot be renamed over, so it is written directly.
    """
    if dest.exists() and not dest.is_file():
        with dest.open("w", encoding="utf-8", newline="\n") as handle:
            for line in lines:
                handle.write(line + "\n")
        return dest
    target = (
        dest.resolve()
    )  # a symlink keeps pointing where it did; its file is the one replaced
    partial = target.with_name(f".export-{uuid4().hex}.partial")
    try:
        with partial.open("x", encoding="utf-8", newline="\n") as handle:
            for line in lines:
                handle.write(line + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        if target.exists():
            partial.chmod(target.stat().st_mode & 0o7777)
        os.replace(partial, target)
    except BaseException:
        partial.unlink(missing_ok=True)
        log.warning(
            "Audit export did not finish; %s was left as it was and the partial export discarded",
            dest,
        )
        raise
    return dest
