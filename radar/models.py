"""Data models for ai-deals-radar."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional

TZ_UTC8 = timezone(timedelta(hours=8))


@dataclass
class SourceConfig:
    id: str
    name: str
    category: str
    type: str
    url: str
    enabled: bool = True
    weight: float = 1.0


@dataclass
class Item:
    title: str
    url: str
    source_id: str
    source_name: str
    category: str
    published_at: datetime
    summary: str = ""
    author: str = ""
    score: float = 0.0
    tags: List[str] = field(default_factory=list)
    normalized_url: str = ""
    item_hash: str = ""
    cross_sources: List[str] = field(default_factory=list)
    is_new: bool = True
    llm_verdict: str = ""
    extra: Dict[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.cross_sources and self.source_name:
            self.cross_sources = [self.source_name]

    def published_utc8_str(self, tz_offset_hours: int = 8) -> str:
        tz = timezone(timedelta(hours=tz_offset_hours))
        dt = self.published_at.astimezone(tz)
        return dt.strftime("%Y-%m-%d %H:%M")


@dataclass
class SourceHealth:
    source_id: str
    source_name: str
    category: str
    url: str
    ok: bool
    item_count: int = 0
    elapsed_ms: int = 0
    error: str = ""


@dataclass
class RunStats:
    generated_at: datetime
    timezone_label: str
    total_sources: int
    succeeded_sources: int
    failed_sources: int
    total_fetched: int
    after_time_filter: int
    after_dedup: int
    new_items: int
    displayed_items: int
    category_counts: Dict[str, int] = field(default_factory=dict)
    llm_used: bool = False
    llm_provider: str = ""
    overview_markdown: str = ""
