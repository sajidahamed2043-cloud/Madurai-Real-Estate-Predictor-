"""Stub for future live government notice scraping."""

from __future__ import annotations

from .base import NoticeSource, RawNotice


class LiveScraperNoticeSource(NoticeSource):
    """Placeholder source for live Tamil Nadu / Madurai government notice portals."""

    def __init__(self, portal_urls: list[str] | None = None) -> None:
        self.portal_urls = list(portal_urls or [])

    def fetch(self) -> list[RawNotice]:
        # TODO: Implement compliant scraping/API ingestion for official Madurai Corporation,
        # TN Highways, CMRL, and ELCOT tender/press-release portals with rate limiting and
        # robots.txt checks.
        raise NotImplementedError(
            "LiveScraperNoticeSource.fetch() is not implemented yet. "
            "TODO: integrate official Madurai/Tamil Nadu government notice portals."
        )
