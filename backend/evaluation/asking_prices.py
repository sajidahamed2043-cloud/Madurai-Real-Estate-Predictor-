"""CSV-based validator and loader for hand-collected asking prices (no DB table, no scraping).

Usage:
    python -m backend.evaluation.asking_prices <file.csv> [--dry-run]
"""

from __future__ import annotations

import argparse
import csv
import datetime
import math
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from backend.documents.pipeline import match_locality_fuzzy
from backend.evaluation.config import EvaluationConfig, load_evaluation_config

REQUIRED_COLUMNS: tuple[str, ...] = (
    "locality",
    "land_type",
    "area_sqft",
    "asking_price_total",
    "source_note",
    "noted_on",
)
SUPPORTED_LAND_TYPES: frozenset[str] = frozenset({"residential", "commercial", "agricultural"})


class PersonalDataColumnError(ValueError):
    """Raised when an input CSV contains columns that appear to hold personal/contact data."""


@dataclass(frozen=True)
class ValidAskingRow:
    """Single validated hand-collected asking-price record."""

    row_number: int
    locality_raw: str
    locality_name: str
    land_type: str
    area_sqft: float
    asking_price_total: float
    asking_per_sqft: float
    source_note: str
    noted_on: datetime.date


@dataclass(frozen=True)
class RejectedAskingRow:
    """Single rejected row with explicit reason."""

    row_number: int
    locality_raw: str
    reason: str


@dataclass
class AskingPriceLoadResult:
    """Aggregated validation outcome for an asking-prices CSV."""

    valid_rows: list[ValidAskingRow] = field(default_factory=list)
    rejected_rows: list[RejectedAskingRow] = field(default_factory=list)
    total_rows: int = 0


def _check_personal_columns(headers: list[str], cfg: EvaluationConfig) -> None:
    """Reject files containing columns whose names look personal (phone, name, owner, contact, etc.)."""
    flagged: list[str] = []
    for col in headers:
        norm = col.strip().lower()
        if norm in REQUIRED_COLUMNS:
            continue
        tokens = [t for t in re.split(r"[^a-z0-9]+", norm) if t]
        for kw in cfg.personal_column_keywords:
            if kw in tokens or kw in norm:
                flagged.append(col)
                break
    if flagged:
        raise PersonalDataColumnError(
            f"Refusing file with personal/contact-like column(s): {', '.join(flagged)}. "
            "Remove personal columns before loading."
        )


def _parse_date(raw: str) -> datetime.date:
    cleaned = raw.strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Unparseable date {raw!r}; expected YYYY-MM-DD.")


def _parse_positive_float(raw: str, field_name: str) -> float:
    cleaned = raw.strip().replace(",", "")
    try:
        val = float(cleaned)
    except ValueError as exc:
        raise ValueError(f"Invalid numeric value for {field_name}: {raw!r}.") from exc
    if not math.isfinite(val) or val <= 0.0:
        raise ValueError(f"{field_name} must be > 0; got {raw!r}.")
    return val


def load_asking_prices_csv(
    csv_path: str | Path,
    *,
    config: Optional[EvaluationConfig] = None,
) -> AskingPriceLoadResult:
    """Validate and load a hand-collected asking-prices CSV file."""
    path = Path(csv_path)
    if not path.is_file():
        raise FileNotFoundError(f"Asking prices CSV not found: {path}")

    cfg = config if config is not None else load_evaluation_config()
    result = AskingPriceLoadResult()

    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError(f"CSV file has no header row: {path}")

        headers = [h.strip() for h in reader.fieldnames if h is not None]
        _check_personal_columns(headers, cfg)

        missing_cols = [c for c in REQUIRED_COLUMNS if c not in headers]
        if missing_cols:
            raise ValueError(f"CSV is missing required column(s): {', '.join(missing_cols)}.")

        for row_num, raw_row in enumerate(reader, start=2):
            # Skip completely blank rows
            if not any((v or "").strip() for v in raw_row.values()):
                continue

            result.total_rows += 1
            loc_raw = (raw_row.get("locality") or "").strip()
            lt_raw = (raw_row.get("land_type") or "").strip().lower()
            area_raw = (raw_row.get("area_sqft") or "").strip()
            total_raw = (raw_row.get("asking_price_total") or "").strip()
            source_raw = (raw_row.get("source_note") or "").strip()
            date_raw = (raw_row.get("noted_on") or "").strip()

            reasons: list[str] = []

            # 1. Locality fuzzy match (never guess unmatched)
            matched_locality: Optional[str] = None
            if not loc_raw:
                reasons.append("Missing locality")
            else:
                loc_match = match_locality_fuzzy(
                    loc_raw, threshold=cfg.fuzzy_locality_threshold
                )
                if loc_match.locality_name is None:
                    reasons.append(f"Unmatched locality {loc_raw!r}")
                else:
                    matched_locality = loc_match.locality_name

            # 2. Land type
            if lt_raw not in SUPPORTED_LAND_TYPES:
                reasons.append(
                    f"Unsupported land_type {lt_raw!r} (expected one of {sorted(SUPPORTED_LAND_TYPES)})"
                )

            # 3. Area & total price
            area_val: Optional[float] = None
            total_val: Optional[float] = None
            try:
                area_val = _parse_positive_float(area_raw, "area_sqft")
            except ValueError as exc:
                reasons.append(str(exc))
            try:
                total_val = _parse_positive_float(total_raw, "asking_price_total")
            except ValueError as exc:
                reasons.append(str(exc))

            # 4. Source note
            if not source_raw:
                reasons.append("Missing source_note")

            # 5. Date
            noted_date: Optional[datetime.date] = None
            try:
                noted_date = _parse_date(date_raw)
            except ValueError as exc:
                reasons.append(str(exc))

            if reasons:
                result.rejected_rows.append(
                    RejectedAskingRow(
                        row_number=row_num,
                        locality_raw=loc_raw,
                        reason="; ".join(reasons),
                    )
                )
                continue

            assert matched_locality is not None and area_val is not None and total_val is not None and noted_date is not None
            asking_per_sqft = round(total_val / area_val, 2)
            result.valid_rows.append(
                ValidAskingRow(
                    row_number=row_num,
                    locality_raw=loc_raw,
                    locality_name=matched_locality,
                    land_type=lt_raw,
                    area_sqft=area_val,
                    asking_price_total=total_val,
                    asking_per_sqft=asking_per_sqft,
                    source_note=source_raw,
                    noted_on=noted_date,
                )
            )

    return result


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate hand-collected asking-prices CSV (no DB writes)."
    )
    parser.add_argument("csv_path", type=Path, help="Path to asking_prices CSV file.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and print summary without downstream processing.",
    )
    args = parser.parse_args(argv)

    try:
        res = load_asking_prices_csv(args.csv_path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    mode = "DRY-RUN" if args.dry_run else "VALIDATED"
    print(
        f"[{mode}] {args.csv_path}: total={res.total_rows}, "
        f"matched={len(res.valid_rows)}, rejected={len(res.rejected_rows)}"
    )
    for rej in res.rejected_rows:
        print(f"  - Row {rej.row_number} ({rej.locality_raw or '<empty>'}): {rej.reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
