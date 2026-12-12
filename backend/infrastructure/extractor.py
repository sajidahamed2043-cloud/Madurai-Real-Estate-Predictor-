"""Rule-based infrastructure notice extractor with whole-word matching and earliest-mention locality resolution."""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional, Sequence

import yaml

from .models import ProjectStatus, ProjectType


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

# Whole-word keyword dictionaries.
# IMPORTANT: Do NOT include bare "rob" in FLYOVER; words like "probably", "problem",
# and "robust" must never trigger FLYOVER.
PROJECT_TYPE_KEYWORDS: dict[ProjectType, tuple[str, ...]] = {
    ProjectType.FLYOVER: (
        "flyover",
        "flyovers",
        "overbridge",
        "road over bridge",
        "grade separator",
        "elevated corridor",
        "viaduct",
    ),
    ProjectType.METRO: (
        "metro rail",
        "metro",
        "cmrl",
        "light rail",
        "rapid transit",
    ),
    ProjectType.RING_ROAD: (
        "outer ring road",
        "inner ring road",
        "ring road",
        "bypass road",
        "bypass",
    ),
    ProjectType.HIGHWAY: (
        "elevated highway",
        "national highway",
        "expressway",
        "nh-785",
        "nh-44",
    ),
    ProjectType.ROAD_WIDENING: (
        "road widening",
        "four-laning",
        "four laning",
        "six-laning",
        "six laning",
        "lane expansion",
        "carriageway widening",
        "highway widening",
        "road expansion",
    ),
    ProjectType.BUS_TERMINUS: (
        "bus terminal",
        "bus terminus",
        "bus stand",
        "isbt",
        "mofussil bus",
        "integrated bus",
    ),
    ProjectType.IT_PARK: (
        "it park",
        "tidel park",
        "elcot",
        "tidco",
        "tech park",
        "software park",
        "it corridor",
    ),
    ProjectType.INDUSTRIAL_CORRIDOR: (
        "industrial corridor",
        "industrial estate",
        "sipcot",
        "manufacturing park",
    ),
    ProjectType.HOSPITAL: (
        "hospital",
        "aiims",
        "medical college",
        "primary health centre",
        "trauma centre",
        "super specialty",
    ),
    ProjectType.EDUCATION: (
        "university",
        "engineering college",
        "government school",
        "education hub",
    ),
    ProjectType.WATER_SUPPLY: (
        "water supply",
        "drinking water",
        "mullaiperiyar",
        "water treatment plant",
        "overhead tank",
        "pipeline project",
    ),
    ProjectType.DRAINAGE: (
        "stormwater drain",
        "storm water drain",
        "underground drainage",
        "ugds",
        "sewerage",
        "drainage",
    ),
    ProjectType.RAILWAY: (
        "railway station",
        "railway",
        "rail line",
        "track doubling",
        "rail electrification",
        "level crossing",
    ),
    ProjectType.AIRPORT: (
        "airport",
        "runway",
        "terminal building",
        "aviation",
    ),
    ProjectType.CIVIC: (
        "civic infrastructure",
        "smart city",
        "multilevel parking",
        "multi-level parking",
        "auditorium",
        "public library",
        "market complex",
    ),
    ProjectType.OTHER: (
        "urban renewal",
        "public utility",
        "logistics hub",
    ),
}

PROJECT_STATUS_KEYWORDS: dict[ProjectStatus, tuple[str, ...]] = {
    ProjectStatus.CANCELLED: (
        "cancelled",
        "canceled",
        "scrapped",
        "shelved",
        "dropped",
        "withdrawn",
    ),
    ProjectStatus.COMPLETED: (
        "completed",
        "inaugurated",
        "commissioned",
        "opened to public",
        "opened for traffic",
        "operational",
    ),
    ProjectStatus.UNDER_CONSTRUCTION: (
        "under construction",
        "construction underway",
        "work in progress",
        "ongoing construction",
        "civil works underway",
        "piling work",
        "foundation laid",
    ),
    ProjectStatus.ON_HOLD: (
        "on hold",
        "delayed",
        "stalled",
        "behind schedule",
        "postponed",
        "halted",
    ),
    ProjectStatus.TENDERED: (
        "tendered",
        "tender floated",
        "tenders invited",
        "e-tender",
        "nit issued",
        "bids invited",
        "rfp issued",
        "bidding process",
    ),
    ProjectStatus.ANNOUNCED: (
        "announced",
        "proposed",
        "planned",
        "approved",
        "sanctioned",
        "administrative sanction",
        "clearance granted",
        "cabinet nod",
        "go issued",
        "dpr approved",
        "feasibility study",
        "dpr preparation",
        "envisaged",
        "conceptualised",
        "conceptualized",
        "proposal submitted",
    ),
}

_BUDGET_PATTERN = re.compile(
    r"(?:rs\.?|inr|₹)\s*([0-9]+(?:,[0-9]+)*(?:\.[0-9]+)?)\s*(?:crore|crores|cr\.?)\b",
    re.IGNORECASE,
)


def _compile_whole_word_pattern(phrase: str) -> re.Pattern[str]:
    """Compile a case-insensitive whole-word regex using ``\\b`` word boundaries."""
    parts = phrase.strip().split()
    escaped = r"\s+".join(re.escape(part) for part in parts)
    return re.compile(rf"\b{escaped}\b", re.IGNORECASE)


def _compile_alias_pattern(alias: str) -> re.Pattern[str]:
    """Compile a case-insensitive whole-word/boundary regex for a locality alias."""
    parts = alias.strip().split()
    escaped = r"\s+".join(re.escape(part) for part in parts)
    if alias.isascii() and alias[0].isalnum() and alias[-1].isalnum():
        return re.compile(rf"\b{escaped}\b", re.IGNORECASE)
    return re.compile(rf"(?<!\w){escaped}(?!\w)", re.IGNORECASE)


_COMPILED_TYPE_PATTERNS: list[tuple[ProjectType, str, re.Pattern[str]]] = [
    (project_type, kw, _compile_whole_word_pattern(kw))
    for project_type, keywords in PROJECT_TYPE_KEYWORDS.items()
    for kw in keywords
]

_COMPILED_STATUS_PATTERNS: list[tuple[ProjectStatus, str, re.Pattern[str]]] = [
    (status, kw, _compile_whole_word_pattern(kw))
    for status, keywords in PROJECT_STATUS_KEYWORDS.items()
    for kw in keywords
]


@dataclass(frozen=True)
class ExtractedProject:
    """Structured fields and confidence score extracted from a single notice."""

    project_type: Optional[ProjectType]
    status: Optional[ProjectStatus]
    locality_name: Optional[str]
    budget_crore: Optional[float]
    confidence: float


def load_locality_aliases(path: str | Path) -> dict[str, list[str]]:
    """Load canonical locality -> alias list mapping from YAML."""
    aliases_path = Path(path)
    if not aliases_path.exists():
        raise FileNotFoundError(f"Locality aliases file not found: {aliases_path}")

    raw = yaml.safe_load(aliases_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not isinstance(raw.get("localities"), dict):
        raise ValueError(f"Invalid locality aliases YAML structure in {aliases_path}")

    result: dict[str, list[str]] = {}
    for canonical, aliases in raw["localities"].items():
        canonical_str = str(canonical).strip()
        if not canonical_str:
            continue
        alias_list: list[str] = [canonical_str]
        if isinstance(aliases, list):
            for alias in aliases:
                alias_str = str(alias).strip()
                if alias_str and alias_str not in alias_list:
                    alias_list.append(alias_str)
        result[canonical_str] = alias_list
    return result


class NoticeExtractor:
    """Rule-based extractor for Madurai infrastructure notices."""

    def __init__(self, locality_aliases: Mapping[str, Sequence[str]]) -> None:
        self._locality_patterns: list[tuple[str, str, re.Pattern[str]]] = []
        for canonical, aliases in locality_aliases.items():
            seen: set[str] = set()
            for alias in (canonical, *aliases):
                cleaned = alias.strip()
                if not cleaned or cleaned.lower() in seen:
                    continue
                seen.add(cleaned.lower())
                self._locality_patterns.append(
                    (canonical, cleaned, _compile_alias_pattern(cleaned))
                )

    @classmethod
    def from_aliases_file(cls, path: str | Path) -> "NoticeExtractor":
        return cls(load_locality_aliases(path))

    def extract_project_type(self, text: str) -> Optional[ProjectType]:
        """Return the earliest whole-word ProjectType match (ties go to longer keyword)."""
        matches: list[tuple[int, int, ProjectType]] = []
        for project_type, kw, pattern in _COMPILED_TYPE_PATTERNS:
            match = pattern.search(text)
            if match is not None:
                matches.append((match.start(), -len(kw), project_type))
        if not matches:
            return None
        matches.sort(key=lambda item: (item[0], item[1]))
        return matches[0][2]

    def extract_status(self, text: str) -> Optional[ProjectStatus]:
        """Return the earliest whole-word ProjectStatus match (ties go to longer keyword)."""
        matches: list[tuple[int, int, ProjectStatus]] = []
        for status, kw, pattern in _COMPILED_STATUS_PATTERNS:
            match = pattern.search(text)
            if match is not None:
                matches.append((match.start(), -len(kw), status))
        if not matches:
            return None
        matches.sort(key=lambda item: (item[0], item[1]))
        return matches[0][2]

    def extract_locality(self, text: str) -> Optional[str]:
        """Resolve locality by earliest first occurrence in text; ties go to longer alias."""
        matches: list[tuple[int, int, str]] = []
        for canonical, alias, pattern in self._locality_patterns:
            match = pattern.search(text)
            if match is not None:
                matches.append((match.start(), -len(alias), canonical))
        if not matches:
            return None
        matches.sort(key=lambda item: (item[0], item[1]))
        return matches[0][2]

    def extract_budget_crore(self, text: str) -> Optional[float]:
        """Extract optional project budget in INR crores."""
        match = _BUDGET_PATTERN.search(text)
        if match is None:
            return None
        try:
            return float(match.group(1).replace(",", ""))
        except ValueError:
            return None

    def extract(self, text: str) -> ExtractedProject:
        """Extract structured attributes and compute rule-based confidence score."""
        project_type = self.extract_project_type(text)
        status = self.extract_status(text)
        locality_name = self.extract_locality(text)
        budget_crore = self.extract_budget_crore(text)

        confidence = 1.0
        if project_type is None:
            confidence -= 0.35
        if status is None:
            confidence -= 0.20
        if locality_name is None:
            confidence -= 0.35
        confidence = round(max(0.0, confidence), 2)

        return ExtractedProject(
            project_type=project_type,
            status=status,
            locality_name=locality_name,
            budget_crore=budget_crore,
            confidence=confidence,
        )
