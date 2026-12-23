"""Pure-Python field extractors for patta/chitta OCR text (no OCR runtime dependency).

Extracts:
- Survey number (e.g. ``123/4A``)
- Area + original unit (``sqft``, ``sqm``, ``acre``, ``cent``, ``ground``) with no conversion
- Land classification (``residential``, ``commercial``, ``agricultural``, ``industrial``, ``unknown``)
- Madurai locality (earliest-mention rule using ``backend/infrastructure/locality_aliases.yaml``)

IMPORTANT DISCLAIMER:
This module checks input consistency only. It does NOT verify document authenticity against
government records.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LOCALITY_ALIASES_PATH = (
    PROJECT_ROOT / "backend" / "infrastructure" / "locality_aliases.yaml"
)

# Survey number pattern: S.No / Survey No / Sy.No + digits + optional /subdivision (e.g. 123/4A)
_SURVEY_PATTERN = re.compile(
    r"\b(?:survey\s*(?:no\.?|number)|s\.?\s*no\.?|sy\.?\s*no\.?)\s*[:#\-]?\s*"
    r"([0-9]+(?:\s*/\s*[0-9A-Za-z]+)*)\b",
    re.IGNORECASE,
)
_STRICT_SURVEY_RE = re.compile(r"^[0-9]+(?:/[0-9]{1,5}[A-Za-z]{0,2}[0-9]{0,2})*$")

# Area value + unit pattern (keeps original unit, no conversion)
_AREA_PATTERN = re.compile(
    r"\b([0-9]+(?:,[0-9]+)*(?:\.[0-9]+)?)\s*"
    r"(sq\.?\s*ft\.?|sqft|square\s+feet|square\s+foot|"
    r"sq\.?\s*m\.?|sqm|sq\.?\s*mtrs?\.?|square\s+met(?:er|re)s?|"
    r"acres?|cents?|grounds?)\b",
    re.IGNORECASE,
)

# Documented English keyword lists for land classification (whole-word matching)
CLASSIFICATION_KEYWORDS: dict[str, tuple[str, ...]] = {
    "residential": (
        "residential",
        "house site",
        "housing plot",
        "dwelling",
        "grama natham",
        "natham",
    ),
    "commercial": (
        "commercial",
        "business",
        "shop",
        "retail",
        "office",
        "market",
    ),
    "agricultural": (
        "agricultural",
        "agriculture",
        "wet land",
        "wetland",
        "dry land",
        "dryland",
        "nanja",
        "nanjai",
        "punja",
        "punjai",
        "farmland",
        "cultivation",
    ),
    "industrial": (
        "industrial",
        "factory",
        "manufacturing",
        "warehouse",
        "sipcot",
    ),
    "unknown": (
        "unclassified",
        "classification unknown",
        "not specified",
    ),
}


def _compile_whole_word(phrase: str) -> re.Pattern[str]:
    parts = phrase.strip().split()
    escaped = r"\s+".join(re.escape(part) for part in parts)
    return re.compile(rf"\b{escaped}\b", re.IGNORECASE)


def _compile_alias_pattern(alias: str) -> re.Pattern[str]:
    parts = alias.strip().split()
    escaped = r"\s+".join(re.escape(part) for part in parts)
    if alias.isascii() and alias[0].isalnum() and alias[-1].isalnum():
        return re.compile(rf"\b{escaped}\b", re.IGNORECASE)
    return re.compile(rf"(?<!\w){escaped}(?!\w)", re.IGNORECASE)


_COMPILED_CLASSIFICATION_PATTERNS: list[tuple[str, str, re.Pattern[str]]] = [
    (label, kw, _compile_whole_word(kw))
    for label, keywords in CLASSIFICATION_KEYWORDS.items()
    for kw in keywords
]


def _normalize_area_unit(raw_unit: str) -> str:
    cleaned = re.sub(r"[\s\.]+", "", raw_unit.strip().lower())
    if cleaned in {"sqft", "squarefeet", "squarefoot"}:
        return "sqft"
    if cleaned in {"sqm", "sqmtr", "sqmtrs", "squaremeter", "squaremeters", "squaremetre", "squaremetres"}:
        return "sqm"
    if cleaned in {"acre", "acres"}:
        return "acre"
    if cleaned in {"cent", "cents"}:
        return "cent"
    if cleaned in {"ground", "grounds"}:
        return "ground"
    raise ValueError(f"Unsupported area unit: {raw_unit!r}")


def parse_area_string(raw: str) -> Optional[tuple[float, str]]:
    """Parse a user-supplied area string like ``'2400 sqft'`` or ``'5.5 cents'``."""
    return extract_area(raw)


def load_locality_aliases(path: str | Path | None = None) -> dict[str, list[str]]:
    """Load Madurai locality aliases from ``backend/infrastructure/locality_aliases.yaml``."""
    aliases_path = Path(path) if path is not None else DEFAULT_LOCALITY_ALIASES_PATH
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


def extract_survey_number(text: str) -> Optional[str]:
    """Extract survey number with optional subdivision (e.g. ``123/4A``) from OCR text."""
    match = _SURVEY_PATTERN.search(text)
    if match is None:
        return None
    # Collapse any accidental OCR spaces around '/'
    cleaned = re.sub(r"\s*/\s*", "/", match.group(1).strip()).upper()
    if not _STRICT_SURVEY_RE.fullmatch(cleaned):
        return None
    return cleaned


def extract_area(text: str) -> Optional[tuple[float, str]]:
    """Extract ``(value, unit)`` from OCR text without unit conversion."""
    match = _AREA_PATTERN.search(text)
    if match is None:
        return None
    try:
        value = float(match.group(1).replace(",", ""))
    except ValueError:
        return None
    unit = _normalize_area_unit(match.group(2))
    return (value, unit)


def extract_classification(text: str) -> Optional[str]:
    """Extract land classification using whole-word English keywords (earliest match wins)."""
    matches: list[tuple[int, int, str]] = []
    for label, kw, pattern in _COMPILED_CLASSIFICATION_PATTERNS:
        match = pattern.search(text)
        if match is not None:
            matches.append((match.start(), -len(kw), label))
    if not matches:
        return None
    matches.sort(key=lambda item: (item[0], item[1]))
    return matches[0][2]


def extract_locality(
    text: str,
    aliases: Optional[Mapping[str, Sequence[str]]] = None,
) -> Optional[str]:
    """Resolve Madurai locality by earliest first occurrence in text; ties go to longer alias."""
    alias_map = aliases if aliases is not None else load_locality_aliases()
    matches: list[tuple[int, int, str]] = []
    for canonical, alias_list in alias_map.items():
        seen: set[str] = set()
        for alias in (canonical, *alias_list):
            cleaned = str(alias).strip()
            if not cleaned or cleaned.lower() in seen:
                continue
            seen.add(cleaned.lower())
            match = _compile_alias_pattern(cleaned).search(text)
            if match is not None:
                matches.append((match.start(), -len(cleaned), canonical))
    if not matches:
        return None
    matches.sort(key=lambda item: (item[0], item[1]))
    return matches[0][2]


def extract_all_fields(
    text: str,
    aliases: Optional[Mapping[str, Sequence[str]]] = None,
) -> dict[str, Any]:
    """Extract all four patta/chitta validation fields from plain text."""
    return {
        "locality": extract_locality(text, aliases=aliases),
        "survey_number": extract_survey_number(text),
        "area": extract_area(text),
        "classification": extract_classification(text),
    }
