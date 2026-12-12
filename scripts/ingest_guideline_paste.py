"""Paste-assisted TNREGINET / SRO guideline-value parser (strictly offline, no scraping).

Reads hand-copied text files (with optional ``# key=value`` default headers), parses
street-level guideline rates into the exact CSV schema expected by
``backend.guideline.import_csv``, writes ambiguous/invalid lines to
``guideline_review_needed.csv``, and runs the importer in ``--dry-run`` mode.

Never performs network access and never writes to ``dev.db``.

Usage:
    python scripts/ingest_guideline_paste.py <input1.txt> [input2.txt ...] [--out-dir data/external/exported]
"""

from __future__ import annotations

import argparse
import csv
import datetime
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
for _p in (PROJECT_ROOT, BACKEND_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from backend.documents.pipeline import match_locality_fuzzy  # noqa: E402
from backend.guideline.import_csv import REQUIRED_COLUMNS as GUIDELINE_CSV_COLUMNS  # noqa: E402
from backend.guideline.models import VALID_LAND_TYPES  # noqa: E402
from backend.guideline.service import load_unit_factors, parse_iso_date  # noqa: E402

DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"
DEFAULT_OUT_DIR = PROJECT_ROOT / "data" / "external" / "exported"

HEADER_KEYS: frozenset[str] = frozenset(
    {"locality", "land_type", "rate_unit", "as_of_date", "source_url", "source_note"}
)

# Standalone numeric/money tokens (excludes ordinal suffixes like 1st/2nd and alphanumeric codes like NH44)
_MONEY_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9/])(?:(?:₹|rs\.?|inr)\s*)?(\d[\d,]*(?:\.\d+)?)(?!(?:st|nd|rd|th)\b|[A-Za-z0-9])",
    re.IGNORECASE,
)
# Numbers immediately preceded by classification/label words (e.g. "Type 1", "Class 2", "Ward 14")
_LABEL_PREFIX_RE = re.compile(
    r"(?:type|class|ward|block|phase|sector|zone|stage|division|part|grade)\s*[-:.]?\s*$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class GuidelinePasteConfig:
    default_source_url: str
    default_source_note: str
    default_rate_unit: str
    fuzzy_locality_threshold: float
    short_locality_max_chars: int
    short_locality_fuzzy_threshold: float
    rate_sanity_min_per_sqft: float
    rate_sanity_max_per_sqft: float
    column_separators: tuple[str, ...]
    ignore_line_patterns: tuple[re.Pattern[str], ...]
    classification_keywords: dict[str, tuple[str, ...]]
    unit_to_sqft_factors: dict[str, float]


@dataclass(frozen=True)
class GuidelineAcceptedRow:
    locality: str
    street_name: str
    land_type: str
    rate_value: float
    rate_unit: str
    source_url: str
    source_note: str
    as_of_date: str

    def to_csv_dict(self) -> dict[str, Any]:
        rate_str = (
            str(int(self.rate_value))
            if float(self.rate_value).is_integer()
            else f"{self.rate_value:.2f}"
        )
        return {
            "locality": self.locality,
            "street_name": self.street_name,
            "land_type": self.land_type,
            "rate_value": rate_str,
            "rate_unit": self.rate_unit,
            "source_url": self.source_url,
            "source_note": self.source_note,
            "as_of_date": self.as_of_date,
        }


@dataclass(frozen=True)
class GuidelineReviewRow:
    line_number: int
    original_line: str
    reason: str


@dataclass
class GuidelinePasteResult:
    accepted_rows: list[GuidelineAcceptedRow] = field(default_factory=list)
    review_rows: list[GuidelineReviewRow] = field(default_factory=list)
    ignored_lines: int = 0


def load_guideline_paste_config(
    config_path: str | Path | None = None,
) -> GuidelinePasteConfig:
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    with path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    section = (raw.get("paste_ingest") or {}).get("guideline") or {}
    doc_sec = raw.get("doc_screening") or {}
    unit_factors = load_unit_factors(path)

    ignore_patterns = tuple(
        re.compile(pat, re.IGNORECASE) for pat in (section.get("ignore_line_patterns") or [])
    )
    raw_cls = section.get("classification_keywords") or {}
    cls_map = {
        str(k).strip().lower(): tuple(str(v).strip().lower() for v in vals)
        for k, vals in raw_cls.items()
    }
    seps = tuple(str(s) for s in (section.get("column_separators") or ["\t", "|", "  +"]))

    return GuidelinePasteConfig(
        default_source_url=str(section.get("default_source_url", "https://tnreginet.gov.in/portal/")),
        default_source_note=str(
            section.get("default_source_note", "TNREGINET Guide Value search, pasted manually")
        ),
        default_rate_unit=str(section.get("default_rate_unit", "per_sqft")).strip().lower(),
        fuzzy_locality_threshold=float(section.get("fuzzy_locality_threshold", 80.0)),
        short_locality_max_chars=int(doc_sec.get("short_locality_max_chars", 6)),
        short_locality_fuzzy_threshold=float(doc_sec.get("short_locality_fuzzy_threshold", 95.0)),
        rate_sanity_min_per_sqft=float(section.get("rate_sanity_min_per_sqft", 50.0)),
        rate_sanity_max_per_sqft=float(section.get("rate_sanity_max_per_sqft", 500000.0)),
        column_separators=seps,
        ignore_line_patterns=ignore_patterns,
        classification_keywords=cls_map,
        unit_to_sqft_factors=unit_factors,
    )


def _match_locality_guarded(text: str, cfg: GuidelinePasteConfig) -> Optional[str]:
    res = match_locality_fuzzy(text, threshold=cfg.fuzzy_locality_threshold)
    if res.locality_name is None:
        return None
    is_short = len(res.locality_name.strip()) <= cfg.short_locality_max_chars
    if is_short and res.method != "exact" and res.score < cfg.short_locality_fuzzy_threshold:
        return None
    return res.locality_name


def _is_ignored_line(line: str, cfg: GuidelinePasteConfig) -> bool:
    stripped = line.strip()
    if not stripped:
        return True
    for pat in cfg.ignore_line_patterns:
        if pat.match(stripped):
            return True
    return False


def _extract_money_candidates(line: str) -> list[tuple[int, int, float]]:
    """Return (start, end, float_value) for plausible standalone numeric/money tokens."""
    candidates: list[tuple[int, int, float]] = []
    for match in _MONEY_TOKEN_RE.finditer(line):
        prefix = line[: match.start()]
        if _LABEL_PREFIX_RE.search(prefix):
            continue
        num_str = match.group(1).replace(",", "")
        try:
            val = float(num_str)
        except ValueError:
            continue
        candidates.append((match.start(), match.end(), val))
    return candidates


def _extract_street_name(line: str, first_num_start: int, cfg: GuidelinePasteConfig) -> str:
    """Take leading text up to the first numeric token or first known column separator."""
    prefix = line[:first_num_start]
    cut_pos = len(prefix)
    for sep in cfg.column_separators:
        if sep == "  +":
            m = re.search(r"  +", prefix)
            if m and m.start() < cut_pos:
                cut_pos = m.start()
        else:
            idx = prefix.find(sep)
            if idx != -1 and idx < cut_pos:
                cut_pos = idx
    street = prefix[:cut_pos].strip(" \t|-:,;.")
    return " ".join(street.split())


def _infer_land_type(line: str, cfg: GuidelinePasteConfig) -> Optional[str]:
    lower = line.lower()
    matched: set[str] = set()
    for lt, keywords in cfg.classification_keywords.items():
        for kw in keywords:
            if re.search(rf"\b{re.escape(kw)}\b", lower):
                matched.add(lt)
                break
    if len(matched) == 1:
        return next(iter(matched))
    return None


def parse_guideline_paste_text(
    text: str,
    *,
    config: Optional[GuidelinePasteConfig] = None,
) -> GuidelinePasteResult:
    """Parse pasted TNREGINET guideline text into accepted rows and review-needed rows."""
    cfg = config if config is not None else load_guideline_paste_config()
    result = GuidelinePasteResult()

    defaults: dict[str, str] = {
        "locality": "",
        "land_type": "",
        "rate_unit": cfg.default_rate_unit,
        "as_of_date": datetime.date.today().isoformat(),
        "source_url": cfg.default_source_url,
        "source_note": cfg.default_source_note,
    }

    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            result.ignored_lines += 1
            continue

        # Handle optional # key=value header lines and comments
        if stripped.startswith("#"):
            body = stripped[1:].strip()
            if "=" in body:
                key, val = body.split("=", 1)
                key_norm = key.strip().lower()
                if key_norm in HEADER_KEYS:
                    defaults[key_norm] = val.strip()
            result.ignored_lines += 1
            continue

        if _is_ignored_line(stripped, cfg):
            result.ignored_lines += 1
            continue

        candidates = _extract_money_candidates(stripped)
        if not candidates:
            result.review_rows.append(
                GuidelineReviewRow(
                    line_number=line_no,
                    original_line=stripped,
                    reason="No rate value found on line",
                )
            )
            continue

        if len(candidates) > 1:
            result.review_rows.append(
                GuidelineReviewRow(
                    line_number=line_no,
                    original_line=stripped,
                    reason=f"Ambiguous rate: {len(candidates)} candidate numeric values found",
                )
            )
            continue

        first_start, _, rate_value = candidates[-1]
        street_name = _extract_street_name(stripped, first_start, cfg)
        if not street_name or sum(ch.isalpha() for ch in street_name) < 2:
            result.review_rows.append(
                GuidelineReviewRow(
                    line_number=line_no,
                    original_line=stripped,
                    reason="Missing or invalid street name",
                )
            )
            continue

        # Validate rate_unit and sanity bounds
        rate_unit = defaults["rate_unit"].strip().lower()
        factor = cfg.unit_to_sqft_factors.get(rate_unit)
        if factor is None or factor <= 0:
            result.review_rows.append(
                GuidelineReviewRow(
                    line_number=line_no,
                    original_line=stripped,
                    reason=f"Unsupported rate_unit '{rate_unit}'",
                )
            )
            continue

        rate_per_sqft = rate_value / factor
        if rate_per_sqft < cfg.rate_sanity_min_per_sqft or rate_per_sqft > cfg.rate_sanity_max_per_sqft:
            result.review_rows.append(
                GuidelineReviewRow(
                    line_number=line_no,
                    original_line=stripped,
                    reason=(
                        f"Rate {rate_value:,.2f} ({rate_unit} -> Rs {rate_per_sqft:,.2f}/sq ft) "
                        f"outside configured sanity range "
                        f"[{cfg.rate_sanity_min_per_sqft:,.0f}, {cfg.rate_sanity_max_per_sqft:,.0f}]"
                    ),
                )
            )
            continue

        # Validate as_of_date
        try:
            as_of_iso = parse_iso_date(defaults["as_of_date"]).isoformat()
        except Exception:
            result.review_rows.append(
                GuidelineReviewRow(
                    line_number=line_no,
                    original_line=stripped,
                    reason=f"Invalid as_of_date '{defaults['as_of_date']}' (expected YYYY-MM-DD)",
                )
            )
            continue

        # Resolve locality from header first, else fuzzy match against line text
        locality_matched: Optional[str] = None
        if defaults["locality"].strip():
            locality_matched = _match_locality_guarded(defaults["locality"].strip(), cfg)
        else:
            locality_matched = _match_locality_guarded(stripped, cfg)

        if locality_matched is None:
            result.review_rows.append(
                GuidelineReviewRow(
                    line_number=line_no,
                    original_line=stripped,
                    reason="Locality could not be matched to Madurai's 18 localities",
                )
            )
            continue

        # Resolve land_type: header default, or inferred from line classification text
        land_type = defaults["land_type"].strip().lower()
        if not land_type:
            inferred = _infer_land_type(stripped, cfg)
            land_type = inferred or ""
        if land_type and land_type not in VALID_LAND_TYPES:
            result.review_rows.append(
                GuidelineReviewRow(
                    line_number=line_no,
                    original_line=stripped,
                    reason=f"Unsupported land_type '{land_type}'",
                )
            )
            continue

        result.accepted_rows.append(
            GuidelineAcceptedRow(
                locality=locality_matched,
                street_name=street_name,
                land_type=land_type,
                rate_value=rate_value,
                rate_unit=rate_unit,
                source_url=defaults["source_url"].strip() or cfg.default_source_url,
                source_note=defaults["source_note"].strip() or cfg.default_source_note,
                as_of_date=as_of_iso,
            )
        )

    return result


def write_guideline_outputs(
    result: GuidelinePasteResult,
    out_dir: str | Path = DEFAULT_OUT_DIR,
) -> tuple[Path, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    csv_path = out / "guideline_values.csv"
    review_path = out / "guideline_review_needed.csv"

    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(GUIDELINE_CSV_COLUMNS))
        writer.writeheader()
        for row in result.accepted_rows:
            writer.writerow(row.to_csv_dict())

    with review_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["line_number", "original_line", "reason"])
        writer.writeheader()
        for rev in result.review_rows:
            writer.writerow(
                {
                    "line_number": rev.line_number,
                    "original_line": rev.original_line,
                    "reason": rev.reason,
                }
            )

    return csv_path, review_path


def run_importer_dry_run(csv_path: Path) -> int:
    """Invoke the existing guideline importer in --dry-run mode (read-only, no DB writes)."""
    from backend.guideline import import_csv

    return import_csv.main([str(csv_path), "--dry-run"])


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Parse hand-copied TNREGINET guideline text into guideline_values.csv "
            "and run the importer in --dry-run mode (offline, no DB writes)."
        )
    )
    parser.add_argument(
        "input_files",
        nargs="+",
        type=Path,
        help="One or more pasted .txt files.",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="Output directory for guideline_values.csv and guideline_review_needed.csv.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help="Path to config.yaml.",
    )
    parser.add_argument(
        "--skip-dry-run",
        action="store_true",
        help="Skip running backend.guideline.import_csv --dry-run after writing outputs.",
    )
    args = parser.parse_args(argv)

    cfg = load_guideline_paste_config(args.config)
    combined = GuidelinePasteResult()

    for path in args.input_files:
        if not path.is_file():
            print(f"[ERROR] Input file not found: {path}", file=sys.stderr)
            return 1
        text = path.read_text(encoding="utf-8-sig")
        part = parse_guideline_paste_text(text, config=cfg)
        combined.accepted_rows.extend(part.accepted_rows)
        combined.review_rows.extend(part.review_rows)
        combined.ignored_lines += part.ignored_lines

    csv_path, review_path = write_guideline_outputs(combined, args.out_dir)

    print(
        f"[GUIDELINE PASTE] accepted={len(combined.accepted_rows)} "
        f"review_needed={len(combined.review_rows)} ignored={combined.ignored_lines}"
    )
    print(f"  CSV output:    {csv_path}")
    print(f"  Review output: {review_path}")
    if combined.review_rows:
        print("  Review reasons:")
        for rev in combined.review_rows:
            print(f"    Line {rev.line_number}: {rev.reason}")

    if not args.skip_dry_run:
        print("\nRunning backend.guideline.import_csv --dry-run ...")
        rc = run_importer_dry_run(csv_path)
        if rc != 0:
            return rc

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
