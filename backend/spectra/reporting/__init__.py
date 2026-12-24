from typing import Any

from ..experiments.store import Record
from .tables import table


def report(record: Record, views: dict[str, Any] | None = None) -> bytes:
    """PDF. The libraries for pages and figures load only when a report is made."""
    from .document import build

    return build(record, views)


__all__ = ["report", "table"]
