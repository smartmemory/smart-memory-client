"""Server-sent events reader for the client's streamed routes (PERF-FIX-ASK-STREAM-1)."""

from __future__ import annotations

import json
from typing import Any, Iterable, Iterator, Tuple


def iter_events(lines: Iterable[str]) -> Iterator[Tuple[str, Any]]:
    """``(event, data)`` per SSE frame from the response's text lines; ``data`` is parsed JSON.

    A frame is the lines up to a blank line. ``event:`` names it (``message`` when absent), ``data:`` lines are joined
    with newlines, comment lines (``:``) are skipped.
    """
    event, data = "message", []
    for line in lines:
        if line == "":
            if data:
                yield event, json.loads("\n".join(data))
            event, data = "message", []
            continue
        if line.startswith(":"):
            continue
        field, _, value = line.partition(":")
        value = value[1:] if value.startswith(" ") else value
        if field == "event":
            event = value
        elif field == "data":
            data.append(value)
    if data:
        yield event, json.loads("\n".join(data))
