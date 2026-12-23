"""What a workspace export writes and an import takes (EXPORT-IMPORT-FILTERS-1), as query parameters.

The server decides what a filter means and refuses a name it does not know (422). This module only spells the values.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Mapping, Optional, TypedDict, Union


class OkfFilters(TypedDict, total=False):
    """One filter object for ``export_okf`` and ``import_okf``. Every name is optional, and a note must match all given.

    Attributes:
        kinds: Memory types such as "decision", plus "entity", "reference" and "ontology".
        from_date: This day or ISO 8601 time on (UTC without a zone).
        to_date: Up to and including this day or time (UTC without a zone).
        date_field: "created_at" (default) or "valid_start_time".
        tags: Notes with any of these tags.
        sources: Notes whose origin or source is one of these.
        note_ids: These notes, by their id in the exported workspace.
        withheld_fields: "keep" (default) or "leave_out": the fields normal reads hide.
        leave_out: Whole parts: "graph", "grounding", "evolution", "ontology".
    """

    kinds: Union[str, List[str]]
    from_date: Union[str, date]
    to_date: Union[str, date]
    date_field: str
    tags: Union[str, List[str]]
    sources: Union[str, List[str]]
    note_ids: Union[str, List[str]]
    withheld_fields: str
    leave_out: Union[str, List[str]]


def okf_filter_params(filters: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """The query parameters of ``filters``; ``None`` and a ``None`` value ask for nothing.

    Raises:
        ValueError: a list is empty. It would send no parameter at all, so the answer would be the full copy.
    """
    params: Dict[str, Any] = {}
    for name, value in (filters or {}).items():
        if value is None:
            continue
        if isinstance(value, date):
            value = value.isoformat()
        elif not isinstance(value, str):
            value = [str(one) for one in value]
            if not value:
                raise ValueError(
                    f"filters[{name!r}] is empty: leave it out for no filter"
                )
            if name == "leave_out":
                value = ",".join(value)
        params[name] = value
    return params
