"""Polite, rule-based live government notice scraper for madurai.nic.in (S3WaaS HTML tables).

Implements ``LiveScraperNoticeSource(NoticeSource)`` yielding ``RawNotice`` rows with
``is_sample=False``. Respects ``robots.txt``, enforces max 1 request/second rate limiting,
applies a configurable English keyword relevance prefilter before staging, and never crashes
the ingestion pipeline on timeouts, HTTP errors, or robots disallows.
"""

from __future__ import annotations

import datetime
import logging
import re
import time
from dataclasses import dataclass
from typing import Callable, Optional, Sequence
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from backend.documents.pipeline import pdf_support_available
from ..config import LiveScraperConfig, load_live_scraper_config
from .base import NoticeSource, RawNotice

logger = logging.getLogger("madurai_land_intelligence.infrastructure.live_scraper")

_MAX_PDF_PAGES = 2
_MAX_PDF_TEXT_CHARS = 4000


@dataclass(frozen=True)
class ScrapedRowDecision:
    """Audit record for a single scraped table row (used by logging and CLI --dry-run)."""

    title: str
    source_url: str
    category_url: str
    published_date: Optional[datetime.date]
    relevant: bool
    matched_keyword: Optional[str]


@dataclass(frozen=True)
class LiveScrapeStats:
    """Counters emitted by a single ``LiveScraperNoticeSource.fetch()`` call."""

    urls_requested: int = 0
    urls_blocked_by_robots: int = 0
    urls_failed: int = 0
    rows_fetched: int = 0
    rows_kept: int = 0
    rows_skipped_irrelevant: int = 0
    rows_skipped_no_url: int = 0


def compile_keyword_patterns(keywords: Sequence[str]) -> list[tuple[str, re.Pattern[str]]]:
    """Compile whole-word case-insensitive regex patterns for relevance filtering."""
    compiled: list[tuple[str, re.Pattern[str]]] = []
    for kw in keywords:
        cleaned = str(kw).strip().lower()
        if not cleaned:
            continue
        parts = cleaned.split()
        escaped = r"\s+".join(re.escape(part) for part in parts)
        compiled.append((cleaned, re.compile(rf"\b{escaped}\b", re.IGNORECASE)))
    return compiled


def match_relevance_keyword(
    text: str,
    compiled_patterns: Sequence[tuple[str, re.Pattern[str]]],
) -> Optional[str]:
    """Return the first matching relevance keyword in ``text``, or ``None``."""
    if not text:
        return None
    for kw, pattern in compiled_patterns:
        if pattern.search(text) is not None:
            return kw
    return None


def evaluate_notice_relevance(
    title: str,
    description: str,
    compiled_keywords: Sequence[tuple[str, re.Pattern[str]]],
    compiled_intent_keywords: Sequence[tuple[str, re.Pattern[str]]],
) -> Optional[str]:
    """Return match reason if relevant, else ``None``.

    A notice is relevant if and only if:
    1. A relevance keyword appears in ``title``, OR
    2. A relevance keyword AND a project-intent word both appear in ``description``.
    """
    title_kw = match_relevance_keyword(title, compiled_keywords)
    if title_kw is not None:
        return title_kw

    desc_kw = match_relevance_keyword(description, compiled_keywords)
    if desc_kw is not None:
        intent_kw = match_relevance_keyword(description, compiled_intent_keywords)
        if intent_kw is not None:
            return f"{desc_kw}+{intent_kw}"

    return None


def parse_notice_date(raw: str) -> Optional[datetime.date]:
    """Parse common Indian government portal date formats (DD/MM/YYYY, YYYY-MM-DD, etc.)."""
    cleaned = " ".join((raw or "").strip().split())
    if not cleaned:
        return None
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d.%m.%Y", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


def extract_pdf_text_snippet(
    pdf_bytes: bytes,
    *,
    max_pages: int = _MAX_PDF_PAGES,
    max_chars: int = _MAX_PDF_TEXT_CHARS,
) -> str:
    """Extract plain text from the first ``max_pages`` of a PDF using PyMuPDF."""
    if not pdf_bytes:
        return ""
    try:
        import pymupdf
    except ImportError:
        return ""
    try:
        doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        logger.warning("Could not open PDF bytes for text extraction: %s", exc)
        return ""

    chunks: list[str] = []
    try:
        for page_idx in range(min(len(doc), max_pages)):
            page_text = (doc[page_idx].get_text("text") or "").strip()
            if page_text:
                chunks.append(page_text)
    finally:
        doc.close()

    combined = "\n".join(chunks).strip()
    return combined[:max_chars]


def parse_s3waas_notice_rows(
    html: str,
    listing_url: str,
) -> list[dict[str, object]]:
    """Parse S3WaaS HTML notice table rows into structured dictionaries.

    Expected columns: Title, Description, Start Date, End Date, File (PDF/detail link).
    Rows without a per-row link (``<a href>``) return ``source_url=None`` and are never
    assigned the bare listing URL.
    """
    soup = BeautifulSoup(html, "html.parser")
    parsed_rows: list[dict[str, object]] = []

    for table in soup.find_all("table"):
        headers = [
            " ".join(th.get_text(" ", strip=True).lower().split())
            for th in table.find_all("th")
        ]
        # Map header labels to column indices (with standard S3WaaS positional defaults)
        col_idx: dict[str, int] = {
            "title": 0,
            "description": 1,
            "start_date": 2,
            "end_date": 3,
            "file": 4,
        }
        for idx, hdr in enumerate(headers):
            if "title" in hdr:
                col_idx["title"] = idx
            elif "description" in hdr or "detail" in hdr:
                col_idx["description"] = idx
            elif "start" in hdr or "publish" in hdr or hdr == "date":
                col_idx["start_date"] = idx
            elif "end" in hdr or "last" in hdr or "closing" in hdr:
                col_idx["end_date"] = idx
            elif "file" in hdr or "download" in hdr or "document" in hdr or "view" in hdr:
                col_idx["file"] = idx

        for tr in table.find_all("tr"):
            cells = tr.find_all("td")
            if len(cells) < 2:
                continue

            def _cell_text(key: str) -> str:
                i = col_idx[key]
                if 0 <= i < len(cells):
                    return " ".join(cells[i].get_text(" ", strip=True).split())
                return ""

            title = _cell_text("title")
            if not title:
                continue
            description = _cell_text("description") or title
            start_date = parse_notice_date(_cell_text("start_date"))
            end_date = parse_notice_date(_cell_text("end_date"))

            # Resolve per-row URL from File cell first, then Title/Description cell; NEVER listing_url
            row_href: Optional[str] = None
            candidate_indices = [col_idx["file"], col_idx["title"], col_idx["description"]]
            for ci in candidate_indices:
                if 0 <= ci < len(cells):
                    anchor = cells[ci].find("a", href=True)
                    if anchor is not None:
                        href = str(anchor["href"]).strip()
                        if href and not href.startswith("#") and not href.lower().startswith("javascript:"):
                            row_href = urljoin(listing_url, href)
                            break

            # Ensure we never emit the listing page URL itself as a per-row source_url
            if row_href and row_href.rstrip("/") == listing_url.rstrip("/"):
                row_href = None

            parsed_rows.append(
                {
                    "title": title[:255],
                    "description": description,
                    "start_date": start_date,
                    "end_date": end_date,
                    "source_url": row_href,
                }
            )

    return parsed_rows


class LiveScraperNoticeSource(NoticeSource):
    """Polite live notice scraper for official Madurai district HTML notice tables."""

    def __init__(
        self,
        portal_urls: Optional[Sequence[str]] = None,
        *,
        config: Optional[LiveScraperConfig] = None,
        config_path: Optional[str] = None,
        http_client: Optional[httpx.Client] = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        monotonic_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self.config = config or load_live_scraper_config(config_path)
        self.portal_urls: list[str] = (
            [u.strip() for u in portal_urls if str(u).strip()]
            if portal_urls is not None
            else list(self.config.category_urls)
        )
        self._external_client = http_client
        self._sleep = sleep_fn
        self._monotonic = monotonic_fn
        self._last_request_ts: Optional[float] = None
        self._robots_cache: dict[str, Optional[RobotFileParser]] = {}
        self._compiled_keywords = compile_keyword_patterns(self.config.relevance_keywords)
        self._compiled_intent_keywords = compile_keyword_patterns(
            self.config.project_intent_keywords
        )
        self.last_decisions: list[ScrapedRowDecision] = []
        self.last_stats: LiveScrapeStats = LiveScrapeStats()
        self.last_warnings: list[str] = []
        self._pdf_unavailable_warned: bool = False

    def _throttle(self) -> None:
        """Enforce max 1 request per ``min_delay_seconds``."""
        delay = self.config.min_delay_seconds
        if delay <= 0.0:
            self._last_request_ts = self._monotonic()
            return
        now = self._monotonic()
        if self._last_request_ts is not None:
            elapsed = now - self._last_request_ts
            if elapsed < delay:
                self._sleep(delay - elapsed)
        self._last_request_ts = self._monotonic()

    def _get(self, client: httpx.Client, url: str) -> Optional[httpx.Response]:
        """Perform a single polite GET (rate-limited, timeout, no retries)."""
        self._throttle()
        try:
            return client.get(
                url,
                headers={"User-Agent": self.config.user_agent},
                timeout=self.config.timeout_seconds,
                follow_redirects=True,
            )
        except (httpx.TimeoutException, httpx.HTTPError) as exc:
            logger.warning("HTTP request failed for %s: %s", url, exc)
            return None

    def _is_allowed_by_robots(self, client: httpx.Client, url: str) -> bool:
        """Check ``/robots.txt`` for the URL's origin (cached per origin)."""
        if not self.config.respect_robots_txt:
            return True
        parsed = urlparse(url)
        if not parsed.scheme or not parsed.netloc:
            return False
        origin = f"{parsed.scheme}://{parsed.netloc}"

        if origin not in self._robots_cache:
            robots_url = f"{origin}/robots.txt"
            resp = self._get(client, robots_url)
            if resp is None:
                logger.warning("Could not fetch %s; treating %s as disallowed.", robots_url, origin)
                self._robots_cache[origin] = None
                return False
            if resp.status_code in (204, 404):
                rp = RobotFileParser()
                rp.parse([])
                self._robots_cache[origin] = rp
            elif 200 <= resp.status_code < 300:
                rp = RobotFileParser()
                rp.parse(resp.text.splitlines())
                self._robots_cache[origin] = rp
            else:
                logger.warning(
                    "Unexpected HTTP %d from %s; treating %s as disallowed.",
                    resp.status_code,
                    robots_url,
                    origin,
                )
                self._robots_cache[origin] = None
                return False

        rp = self._robots_cache[origin]
        if rp is None:
            return False
        return rp.can_fetch(self.config.user_agent, url)

    def _maybe_fetch_pdf_text(self, client: httpx.Client, pdf_url: str) -> str:
        """Optionally download a small linked PDF and extract text via PyMuPDF."""
        if not self.config.extract_pdf_text or self.config.max_pdf_bytes <= 0:
            return ""
        if not urlparse(pdf_url).path.lower().endswith(".pdf"):
            return ""
        if not pdf_support_available():
            if not self._pdf_unavailable_warned:
                self._pdf_unavailable_warned = True
                note = "PDF support (pymupdf) unavailable on this machine; skipped PDF snippet extraction."
                logger.warning("%s", note)
                self.last_warnings.append(note)
            return ""
        if not self._is_allowed_by_robots(client, pdf_url):
            logger.info("Skipping PDF text extraction disallowed by robots.txt: %s", pdf_url)
            return ""

        resp = self._get(client, pdf_url)
        if resp is None or not (200 <= resp.status_code < 300):
            return ""
        content = resp.content
        if len(content) > self.config.max_pdf_bytes:
            logger.info(
                "Skipping PDF larger than %d bytes (%d bytes): %s",
                self.config.max_pdf_bytes,
                len(content),
                pdf_url,
            )
            return ""
        return extract_pdf_text_snippet(content)

    def fetch(self) -> list[RawNotice]:
        """Fetch configured notice listing pages, prefilter for infra relevance, and yield RawNotices."""
        self.last_decisions = []
        self.last_warnings = []
        self._pdf_unavailable_warned = False
        notices: list[RawNotice] = []
        urls_requested = 0
        urls_blocked = 0
        urls_failed = 0
        rows_fetched = 0
        rows_kept = 0
        rows_skipped_irrelevant = 0
        rows_skipped_no_url = 0

        def _run_with_client(client: httpx.Client) -> None:
            nonlocal urls_requested, urls_blocked, urls_failed
            nonlocal rows_fetched, rows_kept, rows_skipped_irrelevant, rows_skipped_no_url

            for listing_url in self.portal_urls:
                urls_requested += 1
                if not self._is_allowed_by_robots(client, listing_url):
                    logger.warning("Blocked by robots.txt, skipping: %s", listing_url)
                    urls_blocked += 1
                    continue

                resp = self._get(client, listing_url)
                if resp is None or not (200 <= resp.status_code < 300):
                    if resp is not None:
                        logger.warning("HTTP %d from %s; skipping.", resp.status_code, listing_url)
                    urls_failed += 1
                    continue

                rows = parse_s3waas_notice_rows(resp.text, listing_url)
                for row in rows:
                    rows_fetched += 1
                    title = str(row["title"])
                    description = str(row["description"])
                    source_url = row["source_url"]
                    start_date = row["start_date"]

                    if not isinstance(source_url, str) or not source_url:
                        rows_skipped_no_url += 1
                        continue

                    matched_kw = evaluate_notice_relevance(
                        title,
                        description,
                        self._compiled_keywords,
                        self._compiled_intent_keywords,
                    )
                    relevant = matched_kw is not None
                    self.last_decisions.append(
                        ScrapedRowDecision(
                            title=title,
                            source_url=source_url,
                            category_url=listing_url,
                            published_date=start_date if isinstance(start_date, datetime.date) else None,
                            relevant=relevant,
                            matched_keyword=matched_kw,
                        )
                    )
                    if not relevant:
                        rows_skipped_irrelevant += 1
                        continue

                    raw_text = description
                    pdf_snippet = self._maybe_fetch_pdf_text(client, source_url)
                    if pdf_snippet:
                        raw_text = f"{description}\n\n{pdf_snippet}"

                    notices.append(
                        RawNotice(
                            title=title,
                            source_url=source_url,
                            raw_text=raw_text,
                            source_name=self.config.source_name,
                            published_date=start_date if isinstance(start_date, datetime.date) else None,
                            is_sample=False,
                        )
                    )
                    rows_kept += 1

        if self._external_client is not None:
            _run_with_client(self._external_client)
        else:
            with httpx.Client() as owned_client:
                _run_with_client(owned_client)

        self.last_stats = LiveScrapeStats(
            urls_requested=urls_requested,
            urls_blocked_by_robots=urls_blocked,
            urls_failed=urls_failed,
            rows_fetched=rows_fetched,
            rows_kept=rows_kept,
            rows_skipped_irrelevant=rows_skipped_irrelevant,
            rows_skipped_no_url=rows_skipped_no_url,
        )
        logger.info(
            "Live scraper finished | urls=%d blocked=%d failed=%d "
            "rows_fetched=%d kept=%d skipped_irrelevant=%d skipped_no_url=%d",
            self.last_stats.urls_requested,
            self.last_stats.urls_blocked_by_robots,
            self.last_stats.urls_failed,
            self.last_stats.rows_fetched,
            self.last_stats.rows_kept,
            self.last_stats.rows_skipped_irrelevant,
            self.last_stats.rows_skipped_no_url,
        )
        return notices
