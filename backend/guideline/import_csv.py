"""CSV importer and CLI for TNREGINET / SRO guideline values.

Usage:
    python -m backend.guideline.import_csv <file.csv> [--dry-run]

Matches locality names using ``backend.documents.pipeline.match_locality_fuzzy``
(exact alias first, then RapidFuzz above threshold). Unmatched localities are
never silently guessed and are reported clearly.
"""

from __future__ import annotations

import argparse
import csv
import io
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
for p in (PROJECT_ROOT, BACKEND_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app.models.locality import Locality  # noqa: E402
from backend.documents.pipeline import match_locality_fuzzy  # noqa: E402
from backend.guideline.models import GuidelineValue, VALID_LAND_TYPES  # noqa: E402
from backend.guideline.service import (  # noqa: E402
    GuidelineValidationError,
    create_guideline_value,
    ensure_guideline_table,
    load_unit_factors,
    normalize_rate_to_sqft,
    parse_iso_date,
)

REQUIRED_COLUMNS = (
    "locality",
    "street_name",
    "land_type",
    "rate_value",
    "rate_unit",
    "source_url",
    "source_note",
    "as_of_date",
)


@dataclass
class ImportRowIssue:
    row_number: int
    status: str  # "unmatched" | "rejected"
    locality_raw: str
    reason: str


@dataclass
class ImportSummary:
    total_rows: int = 0
    matched: int = 0
    inserted: int = 0
    replaced: int = 0
    duplicates_skipped: int = 0
    unmatched: int = 0
    rejected: int = 0
    dry_run: bool = False
    issues: list[ImportRowIssue] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_rows": self.total_rows,
            "matched": self.matched,
            "inserted": self.inserted,
            "replaced": self.replaced,
            "duplicates_skipped": self.duplicates_skipped,
            "unmatched": self.unmatched,
            "rejected": self.rejected,
            "dry_run": self.dry_run,
            "issues": [
                {
                    "row_number": i.row_number,
                    "status": i.status,
                    "locality_raw": i.locality_raw,
                    "reason": i.reason,
                }
                for i in self.issues
            ],
        }


def _find_existing_row(
    session: Session,
    *,
    locality_id: int,
    street_name: str,
    land_type: Optional[str],
    as_of_date: Any,
) -> Optional[GuidelineValue]:
    stmt = select(GuidelineValue).where(
        GuidelineValue.locality_id == locality_id,
        GuidelineValue.street_name == street_name,
        GuidelineValue.as_of_date == as_of_date,
    )
    if land_type is None:
        stmt = stmt.where(GuidelineValue.land_type.is_(None))
    else:
        stmt = stmt.where(GuidelineValue.land_type == land_type)
    return session.scalar(stmt)


def _parse_bool(raw: Optional[str]) -> bool:
    if raw is None:
        return False
    return str(raw).strip().lower() in ("1", "true", "yes", "y")


def import_guideline_csv_text(
    session: Session,
    csv_text: str,
    *,
    dry_run: bool = False,
    replace: bool = False,
    config_path: str | Path | None = None,
) -> ImportSummary:
    """Parse and import guideline value rows from CSV text.

    Deduplicates on ``(locality_id, street_name, land_type, as_of_date)``.
    When ``replace=False`` (default), exact duplicates are skipped and counted in
    ``duplicates_skipped``. When ``replace=True``, existing matching rows have
    their rate and source fields updated and are counted in ``replaced``.
    """
    ensure_guideline_table(session)
    unit_factors = load_unit_factors(config_path)

    reader = csv.DictReader(io.StringIO(csv_text))
    if reader.fieldnames is None:
        raise GuidelineValidationError("CSV file is empty or missing a header row.")

    headers = {h.strip() for h in reader.fieldnames if h}
    missing = [col for col in REQUIRED_COLUMNS if col not in headers]
    if missing:
        raise GuidelineValidationError(
            f"CSV missing required column(s): {', '.join(missing)}."
        )

    localities_by_name = {
        loc.name.lower(): loc for loc in session.scalars(select(Locality)).all()
    }

    summary = ImportSummary(dry_run=bool(dry_run))
    seen_in_batch: dict[tuple[int, str, Optional[str], Any], Optional[GuidelineValue]] = {}

    for row_num, raw_row in enumerate(reader, start=2):
        # Skip completely blank lines
        if not any((v or "").strip() for v in raw_row.values()):
            continue

        summary.total_rows += 1
        loc_raw = (raw_row.get("locality") or "").strip()
        match = match_locality_fuzzy(loc_raw)
        loc_obj = (
            localities_by_name.get(match.locality_name.lower())
            if match.locality_name is not None
            else None
        )
        if loc_obj is None:
            summary.unmatched += 1
            summary.issues.append(
                ImportRowIssue(
                    row_number=row_num,
                    status="unmatched",
                    locality_raw=loc_raw,
                    reason=(
                        f"Locality '{loc_raw}' did not match any known Madurai locality "
                        f"(best fuzzy score={match.score:.1f})."
                    ),
                )
            )
            continue

        try:
            raw_rate_str = (raw_row.get("rate_value") or "").strip()
            try:
                rate_val = float(raw_rate_str)
            except ValueError as exc:
                raise GuidelineValidationError(
                    f"rate_value {raw_rate_str!r} is not a valid number."
                ) from exc

            rate_unit = (raw_row.get("rate_unit") or "").strip().lower()
            street_name = (raw_row.get("street_name") or "").strip()
            land_type_raw = (raw_row.get("land_type") or "").strip()
            land_type: Optional[str] = land_type_raw.lower() if land_type_raw else None
            if land_type is not None and land_type not in VALID_LAND_TYPES:
                raise GuidelineValidationError(
                    f"Invalid land_type {land_type_raw!r}. Allowed: {', '.join(VALID_LAND_TYPES)}."
                )
            source_url = (raw_row.get("source_url") or "").strip() or None
            source_note = (raw_row.get("source_note") or "").strip()
            as_of_date = parse_iso_date(raw_row.get("as_of_date"))
            is_sample = _parse_bool(raw_row.get("is_sample"))

            # Validate even in dry_run
            rate_per_sqft = normalize_rate_to_sqft(
                rate_val, rate_unit, unit_factors=unit_factors
            )
            if not street_name or not source_note:
                raise GuidelineValidationError("street_name and source_note are required.")

            dedup_key = (loc_obj.id, street_name, land_type, as_of_date)
            existing = seen_in_batch.get(dedup_key)
            if existing is None and dedup_key not in seen_in_batch:
                existing = _find_existing_row(
                    session,
                    locality_id=loc_obj.id,
                    street_name=street_name,
                    land_type=land_type,
                    as_of_date=as_of_date,
                )

            if existing is not None or dedup_key in seen_in_batch:
                if not replace:
                    summary.duplicates_skipped += 1
                    continue
                if not dry_run and existing is not None:
                    existing.rate_value = float(rate_val)
                    existing.rate_unit = rate_unit
                    existing.rate_per_sqft = rate_per_sqft
                    existing.source_url = source_url
                    existing.source_note = source_note
                    existing.is_sample = bool(is_sample)
                summary.replaced += 1
                summary.matched += 1
                continue

            if not dry_run:
                created = create_guideline_value(
                    session,
                    locality_id=loc_obj.id,
                    street_name=street_name,
                    land_type=land_type,
                    rate_value=rate_val,
                    rate_unit=rate_unit,
                    source_url=source_url,
                    source_note=source_note,
                    as_of_date=as_of_date,
                    is_sample=is_sample,
                    unit_factors=unit_factors,
                    commit=False,
                )
                seen_in_batch[dedup_key] = created
                summary.inserted += 1
            else:
                seen_in_batch[dedup_key] = None

            summary.matched += 1
        except GuidelineValidationError as exc:
            summary.rejected += 1
            summary.issues.append(
                ImportRowIssue(
                    row_number=row_num,
                    status="rejected",
                    locality_raw=loc_raw,
                    reason=str(exc),
                )
            )

    if not dry_run and (summary.inserted > 0 or summary.replaced > 0):
        session.commit()

    return summary


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="backend.guideline.import_csv",
        description="Import TNREGINET / SRO guideline values from a CSV file.",
    )
    parser.add_argument("csv_file", type=str, help="Path to the guideline values CSV file.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and match localities without writing rows to the database.",
    )
    parser.add_argument(
        "--replace",
        action="store_true",
        help="Update rate and source fields of existing matching rows instead of skipping duplicates.",
    )
    args = parser.parse_args(argv)

    path = Path(args.csv_file)
    if not path.is_file():
        print(f"Error: file not found: {path}", file=sys.stderr)
        return 1

    from app.db.session import SessionLocal

    csv_text = path.read_text(encoding="utf-8-sig")
    with SessionLocal() as db:
        summary = import_guideline_csv_text(
            db, csv_text, dry_run=bool(args.dry_run), replace=bool(args.replace)
        )

    mode = "DRY-RUN" if summary.dry_run else "IMPORTED"
    print(
        f"[{mode}] total={summary.total_rows} matched={summary.matched} "
        f"inserted={summary.inserted} replaced={summary.replaced} "
        f"duplicates skipped: {summary.duplicates_skipped} "
        f"unmatched={summary.unmatched} rejected={summary.rejected}"
    )
    for issue in summary.issues:
        print(f"  Row {issue.row_number} [{issue.status}] ({issue.locality_raw}): {issue.reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
