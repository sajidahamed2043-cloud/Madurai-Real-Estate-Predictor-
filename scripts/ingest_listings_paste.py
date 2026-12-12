"""Paste-assisted property listing parser with privacy-first sanitizing (strictly offline, no scraping).

Reads hand-copied listing text files (listings separated by ``---``, optional ``# key=value``
default headers), strips contact/owner/phone/email/URL data BEFORE storing or printing anything,
extracts structured fields into ``asking_prices.csv`` (exact validator schema), routes ambiguous or
incomplete listings to ``listings_review_needed.csv`` (without raw text), deduplicates within the
batch, and runs ``backend.evaluation.asking_prices`` in ``--dry-run`` mode.

Never performs network access and never writes to ``dev.db``.

Usage:
    python scripts/ingest_listings_paste.py <input1.txt> [input2.txt ...] [--out-dir data/external/exported] [--interactive]
"""

from __future__ import annotations

import argparse
import csv
import datetime
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
for _p in (PROJECT_ROOT, BACKEND_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from backend.documents.pipeline import match_locality_fuzzy  # noqa: E402
from backend.evaluation.asking_prices import (  # noqa: E402
    REQUIRED_COLUMNS as ASKING_CSV_COLUMNS,
    SUPPORTED_LAND_TYPES,
    main as asking_validator_main,
)

DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"
DEFAULT_OUT_DIR = PROJECT_ROOT / "data" / "external" / "exported"

HEADER_KEYS: frozenset[str] = frozenset({"source", "noted_on", "locality", "land_type"})

# Privacy scrubbing regexes
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
# Indian mobile numbers (+91 / 91 / 0 optional, 10 digits starting with 6-9, with optional spaces/dashes)
_INDIAN_MOBILE_RE = re.compile(
    r"(?<!\d)(?:\+?91[\s\-]?|0)?[6-9]\d{2}[\s\-]?\d{3}[\s\-]?\d{4}(?!\d)"
)
_INDIAN_MOBILE_5_5_RE = re.compile(
    r"(?<!\d)(?:\+?91[\s\-]?|0)?[6-9]\d{4}[\s\-]?\d{5}(?!\d)"
)
# General landline / dashed phone numbers like 0452-2345678 or 98765-43210
_DASHED_PHONE_RE = re.compile(r"(?<!\d)(?:\+?\d{2,5}[\s\-])+\d{4,6}(?!\d)")
# Any bare 10+ consecutive digits (never a valid rupee price without commas)
_BARE_LONG_DIGITS_RE = re.compile(r"(?<!\d)\d{10,}(?!\d)")

# Unit price patterns (matched first so they are not confused with total prices)
_UNIT_PRICE_SQFT_RE = re.compile(
    r"(?:₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*(?:(lakhs?|lacs?|l\b|crores?|crs?\.?|cr\b)\s*)?"
    r"(?:/|per\s+)(?:sq\.?\s*ft\.?|sqft|sft)\b",
    re.IGNORECASE,
)
_UNIT_PRICE_CENT_RE = re.compile(
    r"(?:₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*(?:(lakhs?|lacs?|l\b|crores?|crs?\.?|cr\b)\s*)?"
    r"(?:/|per\s+)(?:cents?)\b",
    re.IGNORECASE,
)

# Total price patterns
_CRORE_RE = re.compile(
    r"(?:₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*(?:crores?|crs?\.?|cr\b)(?!\s*(?:/|per\s+))",
    re.IGNORECASE,
)
_LAKH_RE = re.compile(
    r"(?:₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*(?:lakhs?|lacs?|l\b)(?!\s*(?:/|per\s+))",
    re.IGNORECASE,
)
_PLAIN_RUPEE_RE = re.compile(
    r"(?:₹|rs\.?|inr)\s*(\d[\d,]*(?:\.\d+)?)(?!\s*(?:lakhs?|lacs?|l\b|crores?|crs?\.?|cr\b|/|per\s+))",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ListingsPasteConfig:
    default_source: str
    fuzzy_locality_threshold: float
    short_locality_max_chars: int
    short_locality_fuzzy_threshold: float
    price_sanity_min_total: float
    price_sanity_max_total: float
    area_sanity_min_sqft: float
    area_sanity_max_sqft: float
    privacy_drop_keywords: tuple[str, ...]
    area_unit_aliases: dict[str, tuple[str, ...]]
    unit_to_sqft_factors: dict[str, float]
    land_type_keywords: dict[str, tuple[str, ...]]


@dataclass(frozen=True)
class ListingAcceptedRow:
    locality: str
    land_type: str
    area_sqft: float
    asking_price_total: float
    source_note: str
    noted_on: str
    derived_total: bool = False

    def to_csv_dict(self) -> dict[str, Any]:
        area_str = (
            str(int(self.area_sqft))
            if float(self.area_sqft).is_integer()
            else f"{self.area_sqft:.2f}"
        )
        price_str = (
            str(int(round(self.asking_price_total)))
            if abs(self.asking_price_total - round(self.asking_price_total)) < 1e-6
            else f"{self.asking_price_total:.2f}"
        )
        return {
            "locality": self.locality,
            "land_type": self.land_type,
            "area_sqft": area_str,
            "asking_price_total": price_str,
            "source_note": self.source_note,
            "noted_on": self.noted_on,
        }


@dataclass(frozen=True)
class ListingReviewRow:
    """Structured review-needed record (NEVER contains raw pasted text or personal data)."""

    listing_index: int
    locality: str
    land_type: str
    area_sqft: Optional[float]
    asking_price_total: Optional[float]
    source_note: str
    noted_on: str
    reason: str

    def to_csv_dict(self) -> dict[str, Any]:
        return {
            "listing_index": self.listing_index,
            "locality": self.locality,
            "land_type": self.land_type,
            "area_sqft": "" if self.area_sqft is None else f"{self.area_sqft:.2f}",
            "asking_price_total": (
                "" if self.asking_price_total is None else f"{self.asking_price_total:.2f}"
            ),
            "source_note": self.source_note,
            "noted_on": self.noted_on,
            "reason": self.reason,
        }


@dataclass
class ListingsPasteResult:
    accepted_rows: list[ListingAcceptedRow] = field(default_factory=list)
    review_rows: list[ListingReviewRow] = field(default_factory=list)
    duplicates_dropped: int = 0
    derived_totals_count: int = 0


def load_listings_paste_config(
    config_path: str | Path | None = None,
) -> ListingsPasteConfig:
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    with path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    section = (raw.get("paste_ingest") or {}).get("listings") or {}
    doc_sec = raw.get("doc_screening") or {}

    unit_factors = {
        str(k).strip().lower(): float(v)
        for k, v in (doc_sec.get("unit_to_sqft_factors") or {}).items()
    }
    if not unit_factors:
        unit_factors = {
            "sqft": 1.0,
            "sqm": 10.7639,
            "cent": 435.6,
            "ground": 2400.0,
            "acre": 43560.0,
        }

    area_aliases = {
        str(k).strip().lower(): tuple(str(p) for p in vals)
        for k, vals in (section.get("area_unit_aliases") or {}).items()
    }
    lt_keywords = {
        str(k).strip().lower(): tuple(str(w).strip().lower() for w in vals)
        for k, vals in (section.get("land_type_keywords") or {}).items()
    }

    return ListingsPasteConfig(
        default_source=str(section.get("default_source", "Manual Listing Paste")),
        fuzzy_locality_threshold=float(section.get("fuzzy_locality_threshold", 80.0)),
        short_locality_max_chars=int(doc_sec.get("short_locality_max_chars", 6)),
        short_locality_fuzzy_threshold=float(doc_sec.get("short_locality_fuzzy_threshold", 95.0)),
        price_sanity_min_total=float(section.get("price_sanity_min_total", 50000.0)),
        price_sanity_max_total=float(section.get("price_sanity_max_total", 10000000000.0)),
        area_sanity_min_sqft=float(section.get("area_sanity_min_sqft", 100.0)),
        area_sanity_max_sqft=float(section.get("area_sanity_max_sqft", 5000000.0)),
        privacy_drop_keywords=tuple(
            str(k).strip().lower() for k in (section.get("privacy_drop_keywords") or [])
        ),
        area_unit_aliases=area_aliases,
        unit_to_sqft_factors=unit_factors,
        land_type_keywords=lt_keywords,
    )


def sanitize_listing_text(
    raw_text: str,
    *,
    config: Optional[ListingsPasteConfig] = None,
) -> str:
    """Strip personal/contact lines, phone numbers, emails, and URLs before any parsing."""
    cfg = config if config is not None else load_listings_paste_config()
    kw_patterns = [
        re.compile(rf"\b{re.escape(kw)}\b", re.IGNORECASE) for kw in cfg.privacy_drop_keywords
    ]

    kept_lines: list[str] = []
    for line in raw_text.splitlines():
        if any(pat.search(line) for pat in kw_patterns):
            continue
        cleaned = _URL_RE.sub(" ", line)
        cleaned = _EMAIL_RE.sub(" ", cleaned)
        cleaned = _INDIAN_MOBILE_5_5_RE.sub(" ", cleaned)
        cleaned = _INDIAN_MOBILE_RE.sub(" ", cleaned)
        cleaned = _DASHED_PHONE_RE.sub(" ", cleaned)
        cleaned = _BARE_LONG_DIGITS_RE.sub(" ", cleaned)
        cleaned = " ".join(cleaned.split())
        if cleaned:
            kept_lines.append(cleaned)
    return "\n".join(kept_lines)


def _match_locality_guarded(text: str, cfg: ListingsPasteConfig) -> Optional[str]:
    res = match_locality_fuzzy(text, threshold=cfg.fuzzy_locality_threshold)
    if res.locality_name is None:
        return None
    is_short = len(res.locality_name.strip()) <= cfg.short_locality_max_chars
    if is_short and res.method != "exact" and res.score < cfg.short_locality_fuzzy_threshold:
        return None
    return res.locality_name


def _extract_area_sqft(text: str, cfg: ListingsPasteConfig) -> tuple[Optional[float], Optional[str]]:
    """Return (area_sqft, error_reason). Returns error if missing or conflicting."""
    # Remove unit-price spans so "6,500 per sq ft" is not mistaken for an area of 6,500 sq ft
    scrubbed = _UNIT_PRICE_SQFT_RE.sub(" ", text)
    scrubbed = _UNIT_PRICE_CENT_RE.sub(" ", scrubbed)

    matches: list[float] = []
    for unit_key, aliases in cfg.area_unit_aliases.items():
        factor = cfg.unit_to_sqft_factors.get(unit_key)
        if factor is None:
            continue
        alias_pat = "|".join(aliases)
        pattern = re.compile(
            rf"(?<![A-Za-z0-9/])(\d[\d,]*(?:\.\d+)?)\s*(?:{alias_pat})(?![A-Za-z0-9])",
            re.IGNORECASE,
        )
        for m in pattern.finditer(scrubbed):
            val = float(m.group(1).replace(",", ""))
            if val > 0:
                matches.append(round(val * factor, 2))

    if not matches:
        return None, "Missing area"

    # Deduplicate nearly identical conversions (within 1%)
    distinct: list[float] = []
    for val in matches:
        if not any(abs(val - existing) / max(existing, 1.0) <= 0.01 for existing in distinct):
            distinct.append(val)

    if len(distinct) > 1:
        return None, "Ambiguous area"

    area_sqft = distinct[0]
    if area_sqft < cfg.area_sanity_min_sqft or area_sqft > cfg.area_sanity_max_sqft:
        return None, "Area outside configured sanity range"
    return area_sqft, None


def _multiplier_for_word(word: Optional[str]) -> float:
    if not word:
        return 1.0
    w = word.strip().lower().rstrip(".")
    if w.startswith("cr"):
        return 1e7
    if w.startswith("l"):
        return 1e5
    return 1.0


def _extract_price_total(
    text: str,
    area_sqft: Optional[float],
    cfg: ListingsPasteConfig,
) -> tuple[Optional[float], bool, Optional[str]]:
    """Return (total_price_inr, derived_total, error_reason)."""
    unit_sqft_prices: list[float] = []
    for m in _UNIT_PRICE_SQFT_RE.finditer(text):
        val = float(m.group(1).replace(",", "")) * _multiplier_for_word(m.group(2))
        if val > 0:
            unit_sqft_prices.append(val)

    unit_cent_prices: list[float] = []
    for m in _UNIT_PRICE_CENT_RE.finditer(text):
        val = float(m.group(1).replace(",", "")) * _multiplier_for_word(m.group(2))
        if val > 0:
            unit_cent_prices.append(val)

    # Strip unit-price matches before looking for total prices
    scrubbed = _UNIT_PRICE_SQFT_RE.sub(" ", text)
    scrubbed = _UNIT_PRICE_CENT_RE.sub(" ", scrubbed)

    totals: list[float] = []
    for m in _CRORE_RE.finditer(scrubbed):
        val = float(m.group(1).replace(",", "")) * 1e7
        if val > 0:
            totals.append(round(val, 2))
    scrubbed_no_cr = _CRORE_RE.sub(" ", scrubbed)

    for m in _LAKH_RE.finditer(scrubbed_no_cr):
        val = float(m.group(1).replace(",", "")) * 1e5
        if val > 0:
            totals.append(round(val, 2))
    scrubbed_no_lk = _LAKH_RE.sub(" ", scrubbed_no_cr)

    for m in _PLAIN_RUPEE_RE.finditer(scrubbed_no_lk):
        val = float(m.group(1).replace(",", ""))
        if val > 0:
            totals.append(round(val, 2))

    # Deduplicate close total candidates (within 2%)
    distinct_totals: list[float] = []
    for t in totals:
        if not any(abs(t - existing) / max(existing, 1.0) <= 0.02 for existing in distinct_totals):
            distinct_totals.append(t)

    if len(distinct_totals) > 1:
        return None, False, "Ambiguous price"

    if len(distinct_totals) == 1:
        total = distinct_totals[0]
        if total < cfg.price_sanity_min_total or total > cfg.price_sanity_max_total:
            return None, False, "Price outside configured sanity range"
        return total, False, None

    # Fallback: derive from unit price * area
    cent_factor = cfg.unit_to_sqft_factors.get("cent", 435.6)
    derived_candidates: list[float] = []
    if area_sqft is not None and area_sqft > 0:
        for p in unit_sqft_prices:
            derived_candidates.append(round(p * area_sqft, 2))
        for p in unit_cent_prices:
            derived_candidates.append(round(p * (area_sqft / cent_factor), 2))
    elif unit_sqft_prices or unit_cent_prices:
        return None, False, "Unit price found but area is missing"

    distinct_derived: list[float] = []
    for t in derived_candidates:
        if not any(abs(t - existing) / max(existing, 1.0) <= 0.02 for existing in distinct_derived):
            distinct_derived.append(t)

    if len(distinct_derived) > 1:
        return None, False, "Ambiguous price"

    if len(distinct_derived) == 1:
        total = distinct_derived[0]
        if total < cfg.price_sanity_min_total or total > cfg.price_sanity_max_total:
            return None, True, "Price outside configured sanity range"
        return total, True, None

    return None, False, "Missing price"


_GENERIC_LAND_NOUNS: frozenset[str] = frozenset({"plot", "site"})
_PLOT_AREA_LABEL_RE = re.compile(r"\b(?:plot|site)\s+(?:size|area|extent|dimension)\b", re.IGNORECASE)


def _extract_land_type(text: str, cfg: ListingsPasteConfig) -> tuple[Optional[str], Optional[str]]:
    lower = _PLOT_AREA_LABEL_RE.sub(" ", text.lower())
    matched_by_type: dict[str, set[str]] = {}
    for lt, keywords in cfg.land_type_keywords.items():
        hits = {kw for kw in keywords if re.search(rf"\b{re.escape(kw)}\b", lower)}
        if hits:
            matched_by_type[lt] = hits

    # If residential matched ONLY via generic land nouns ("plot"/"site") while a specific
    # commercial or agricultural keyword also matched (e.g. "Commercial Shop Site"),
    # do not treat the generic noun as a conflict.
    if (
        "residential" in matched_by_type
        and len(matched_by_type) > 1
        and matched_by_type["residential"].issubset(_GENERIC_LAND_NOUNS)
    ):
        del matched_by_type["residential"]

    if len(matched_by_type) == 1:
        return next(iter(matched_by_type)), None
    if len(matched_by_type) > 1:
        return None, f"Land type unclear (conflicting keywords: {', '.join(sorted(matched_by_type))})"
    return None, "Land type unclear"


def _parse_date_iso(raw: str) -> Optional[str]:
    cleaned = raw.strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.datetime.strptime(cleaned, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def parse_listings_paste_text(
    text: str,
    *,
    config: Optional[ListingsPasteConfig] = None,
    seen_keys: Optional[set[tuple[str, str, float, float]]] = None,
    start_index: int = 1,
) -> ListingsPasteResult:
    """Parse pasted listings text (separated by ``---``) into accepted and review-needed rows."""
    cfg = config if config is not None else load_listings_paste_config()
    result = ListingsPasteResult()
    dedup_seen = seen_keys if seen_keys is not None else set()

    file_defaults: dict[str, str] = {
        "source": cfg.default_source,
        "noted_on": datetime.date.today().isoformat(),
        "locality": "",
        "land_type": "",
    }

    # Split into raw blocks separated by lines containing only ---
    blocks: list[list[str]] = [[]]
    for raw_line in text.splitlines():
        if raw_line.strip() == "---":
            blocks.append([])
        else:
            blocks[-1].append(raw_line)

    listing_idx = start_index
    for block_lines in blocks:
        block_defaults = dict(file_defaults)
        body_lines: list[str] = []
        for ln in block_lines:
            stripped = ln.strip()
            if stripped.startswith("#"):
                hdr = stripped[1:].strip()
                if "=" in hdr:
                    k, v = hdr.split("=", 1)
                    k_norm = k.strip().lower()
                    if k_norm in HEADER_KEYS:
                        # Update both block defaults and file defaults if before any body line
                        block_defaults[k_norm] = v.strip()
                        if not body_lines and listing_idx == start_index:
                            file_defaults[k_norm] = v.strip()
                continue
            body_lines.append(ln)

        raw_block = "\n".join(body_lines).strip()
        if not raw_block:
            continue

        # PRIVACY FIRST: sanitize immediately before any extraction or logging
        sanitized = sanitize_listing_text(raw_block, config=cfg)

        source_name = block_defaults["source"].strip() or cfg.default_source
        source_note = f"{source_name}, pasted manually"
        noted_iso = _parse_date_iso(block_defaults["noted_on"]) or datetime.date.today().isoformat()

        reasons: list[str] = []

        # 1. Locality
        if block_defaults["locality"].strip():
            locality = _match_locality_guarded(block_defaults["locality"].strip(), cfg)
        else:
            locality = _match_locality_guarded(sanitized, cfg)
        if locality is None:
            reasons.append("Locality not matched")

        # 2. Land type
        land_type: Optional[str] = None
        if block_defaults["land_type"].strip():
            lt_cand = block_defaults["land_type"].strip().lower()
            if lt_cand in SUPPORTED_LAND_TYPES:
                land_type = lt_cand
            else:
                reasons.append(f"Land type unclear (unsupported default '{lt_cand}')")
        else:
            land_type, lt_err = _extract_land_type(sanitized, cfg)
            if lt_err:
                reasons.append(lt_err)

        # 3. Area
        area_sqft, area_err = _extract_area_sqft(sanitized, cfg)
        if area_err:
            reasons.append(area_err)

        # 4. Price
        price_total, derived_total, price_err = _extract_price_total(sanitized, area_sqft, cfg)
        if price_err:
            reasons.append(price_err)

        if reasons:
            result.review_rows.append(
                ListingReviewRow(
                    listing_index=listing_idx,
                    locality=locality or "",
                    land_type=land_type or "",
                    area_sqft=area_sqft,
                    asking_price_total=price_total,
                    source_note=source_note,
                    noted_on=noted_iso,
                    reason="; ".join(reasons),
                )
            )
            listing_idx += 1
            continue

        assert locality is not None and land_type is not None
        assert area_sqft is not None and price_total is not None

        # 5. Deduplicate within batch
        dedup_key = (locality, land_type, round(area_sqft, 1), round(price_total, 0))
        if dedup_key in dedup_seen:
            result.duplicates_dropped += 1
            listing_idx += 1
            continue
        dedup_seen.add(dedup_key)

        if derived_total:
            result.derived_totals_count += 1

        result.accepted_rows.append(
            ListingAcceptedRow(
                locality=locality,
                land_type=land_type,
                area_sqft=area_sqft,
                asking_price_total=price_total,
                source_note=source_note,
                noted_on=noted_iso,
                derived_total=derived_total,
            )
        )
        listing_idx += 1

    return result


def interactive_review(
    result: ListingsPasteResult,
    *,
    config: Optional[ListingsPasteConfig] = None,
    input_fn: Callable[[str], str] = input,
) -> ListingsPasteResult:
    """Prompt interactively in the terminal to accept/edit/skip each review-needed row."""
    cfg = config if config is not None else load_listings_paste_config()
    remaining_review: list[ListingReviewRow] = []

    for rev in result.review_rows:
        print(
            f"\n[Review #{rev.listing_index}] reason={rev.reason}\n"
            f"  locality={rev.locality or '<missing>'} | land_type={rev.land_type or '<missing>'} | "
            f"area_sqft={rev.area_sqft} | asking_price_total={rev.asking_price_total}"
        )
        choice = input_fn("Action ([e]dit / [s]kip): ").strip().lower()
        if choice not in ("e", "edit"):
            remaining_review.append(rev)
            continue

        loc_in = input_fn(f"  locality [{rev.locality}]: ").strip() or rev.locality
        lt_in = (input_fn(f"  land_type [{rev.land_type}]: ").strip() or rev.land_type).lower()
        area_in = input_fn(f"  area_sqft [{rev.area_sqft or ''}]: ").strip()
        price_in = input_fn(f"  asking_price_total [{rev.asking_price_total or ''}]: ").strip()

        matched_loc = _match_locality_guarded(loc_in, cfg) if loc_in else None
        try:
            area_val = float(area_in.replace(",", "")) if area_in else (rev.area_sqft or 0.0)
            price_val = (
                float(price_in.replace(",", "")) if price_in else (rev.asking_price_total or 0.0)
            )
        except ValueError:
            print("  Invalid number; keeping row in review_needed.")
            remaining_review.append(rev)
            continue

        if not matched_loc or lt_in not in SUPPORTED_LAND_TYPES or area_val <= 0 or price_val <= 0:
            print("  Incomplete or invalid values; keeping row in review_needed.")
            remaining_review.append(rev)
            continue

        result.accepted_rows.append(
            ListingAcceptedRow(
                locality=matched_loc,
                land_type=lt_in,
                area_sqft=area_val,
                asking_price_total=price_val,
                source_note=rev.source_note,
                noted_on=rev.noted_on,
                derived_total=False,
            )
        )

    result.review_rows = remaining_review
    return result


def write_listings_outputs(
    result: ListingsPasteResult,
    out_dir: str | Path = DEFAULT_OUT_DIR,
) -> tuple[Path, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    csv_path = out / "asking_prices.csv"
    review_path = out / "listings_review_needed.csv"

    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(ASKING_CSV_COLUMNS))
        writer.writeheader()
        for row in result.accepted_rows:
            writer.writerow(row.to_csv_dict())

    review_fields = [
        "listing_index",
        "locality",
        "land_type",
        "area_sqft",
        "asking_price_total",
        "source_note",
        "noted_on",
        "reason",
    ]
    with review_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=review_fields)
        writer.writeheader()
        for rev in result.review_rows:
            writer.writerow(rev.to_csv_dict())

    return csv_path, review_path


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Parse hand-copied property listing text into asking_prices.csv with "
            "privacy sanitizing and dry-run validation (offline, no DB writes)."
        )
    )
    parser.add_argument(
        "input_files",
        nargs="+",
        type=Path,
        help="One or more pasted .txt files (listings separated by ---).",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="Output directory for asking_prices.csv and listings_review_needed.csv.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help="Path to config.yaml.",
    )
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Interactively review/edit/skip flagged listings in the terminal.",
    )
    parser.add_argument(
        "--skip-dry-run",
        action="store_true",
        help="Skip running backend.evaluation.asking_prices --dry-run after writing outputs.",
    )
    args = parser.parse_args(argv)

    cfg = load_listings_paste_config(args.config)
    combined = ListingsPasteResult()
    seen_keys: set[tuple[str, str, float, float]] = set()
    next_index = 1

    for path in args.input_files:
        if not path.is_file():
            print(f"[ERROR] Input file not found: {path}", file=sys.stderr)
            return 1
        text = path.read_text(encoding="utf-8-sig")
        part = parse_listings_paste_text(
            text, config=cfg, seen_keys=seen_keys, start_index=next_index
        )
        combined.accepted_rows.extend(part.accepted_rows)
        combined.review_rows.extend(part.review_rows)
        combined.duplicates_dropped += part.duplicates_dropped
        combined.derived_totals_count += part.derived_totals_count
        next_index += len(part.accepted_rows) + len(part.review_rows) + part.duplicates_dropped

    if args.interactive and combined.review_rows:
        interactive_review(combined, config=cfg)

    csv_path, review_path = write_listings_outputs(combined, args.out_dir)

    reason_counts = Counter(r.reason for r in combined.review_rows)
    print(
        f"[LISTINGS PASTE] accepted={len(combined.accepted_rows)} "
        f"review_needed={len(combined.review_rows)} "
        f"duplicates_dropped={combined.duplicates_dropped} "
        f"derived_totals={combined.derived_totals_count}"
    )
    print(f"  CSV output:    {csv_path}")
    print(f"  Review output: {review_path}")
    if reason_counts:
        print("  Review reasons breakdown:")
        for reason, count in reason_counts.most_common():
            print(f"    - {reason}: {count}")

    if not args.skip_dry_run:
        print("\nRunning backend.evaluation.asking_prices --dry-run ...")
        rc = asking_validator_main([str(csv_path), "--dry-run"])
        if rc != 0:
            return rc

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
