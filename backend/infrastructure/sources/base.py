"""Abstract base interfaces for government notice ingestion sources."""

from __future__ import annotations

import datetime
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class RawNotice:
    """Unstructured notice payload fetched from a local fixture or live portal."""

    title: str
    source_url: str
    raw_text: str
    source_name: str = "fixture"
    published_date: Optional[datetime.date] = None
    is_sample: bool = False


class NoticeSource(ABC):
    """Abstract source that yields raw government/infrastructure notices."""

    @abstractmethod
    def fetch(self) -> list[RawNotice]:
        """Fetch and return a list of ``RawNotice`` objects."""
        raise NotImplementedError
