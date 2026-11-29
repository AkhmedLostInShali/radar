"""Общий контракт источника данных."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..models import SourceStatus, utc_now


@dataclass
class SourceResult:
    source: str
    geography: str
    status: str
    records: list[dict[str, Any]] = field(default_factory=list)
    note: str = ""
    url: str = ""
    fetched_at: str = field(default_factory=utc_now)

    def to_status(self) -> SourceStatus:
        return SourceStatus(
            source=self.source,
            geography=self.geography,
            status=self.status,
            records=len(self.records),
            fetched_at=self.fetched_at,
            note=self.note,
            url=self.url,
        )
