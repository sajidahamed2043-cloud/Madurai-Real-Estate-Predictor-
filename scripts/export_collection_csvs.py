"""Export sheets from data_collection.xlsx to CSVs and run dry-run validators.

Does NOT auto-import anything into dev.db.

Usage:
    python scripts/export_collection_csvs.py --workbook data/templates/data_collection.xlsx --out-dir data/external/exported
"""

from __future__ import annotations

import argparse
import csv
import datetime
import sys
from pathlib import Path
from typing import Any, Optional

from openpyxl import load_workbook

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
for _p in (PROJECT_ROOT, BACKEND_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from app.db.session import SessionLocal  # noqa: E402
from backend.evaluation.asking_prices import load_asking_prices_csv  # noqa: E402
from backend.guideline.import_csv import import_guideline_csv_text  # noqa: E402

SHEETS_TO_EXPORT = ("guideline_values", "asking_prices", "landmarks_wrong")


def _cell_to_str(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, datetime.datetime):
        return val.date().isoformat()
    if isinstance(val, datetime.date):
        return val.isoformat()
    if isinstance(val, bool):
        return "true" if val else "false"
    return str(val).strip()


def export_workbook_to_csvs(
    workbook_path: str | Path,
    out_dir: str | Path,
    *,
    run_validators: bool = True,
) -> dict[str, Any]:
    """Export workbook sheets (header on row 2, data from row 3) to CSVs, skipping blank rows."""
    wb_path = Path(workbook_path)
    if not wb_path.is_file():
        raise FileNotFoundError(f"Workbook not found: {wb_path}")

    out_root = Path(out_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    wb = load_workbook(wb_path, data_only=True)

    exported: dict[str, dict[str, Any]] = {}
    for sheet_name in SHEETS_TO_EXPORT:
        if sheet_name not in wb.sheetnames:
            continue
        ws = wb[sheet_name]
        rows = list(ws.iter_rows(values_only=True))
        if len(rows) < 2:
            continue
        headers = [_cell_to_str(h) for h in rows[1] if _cell_to_str(h)]
        data_rows: list[list[str]] = []
        for raw_row in rows[2:]:
            vals = [_cell_to_str(raw_row[i] if i < len(raw_row) else None) for i in range(len(headers))]
            if not any(vals):
                continue
            data_rows.append(vals)

        csv_path = out_root / f"{sheet_name}.csv"
        with csv_path.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(headers)
            writer.writerows(data_rows)

        exported[sheet_name] = {
            "csv_path": csv_path,
            "row_count": len(data_rows),
        }

    validation_summary: dict[str, Any] = {}
    if run_validators:
        if "asking_prices" in exported:
            ap_res = load_asking_prices_csv(exported["asking_prices"]["csv_path"])
            validation_summary["asking_prices"] = {
                "total": ap_res.total_rows,
                "matched": len(ap_res.valid_rows),
                "rejected": len(ap_res.rejected_rows),
                "reasons": [f"Row {r.row_number}: {r.reason}" for r in ap_res.rejected_rows],
            }
        if "guideline_values" in exported:
            g_path = exported["guideline_values"]["csv_path"]
            with SessionLocal() as db:
                g_res = import_guideline_csv_text(
                    db, g_path.read_text(encoding="utf-8"), dry_run=True
                )
                validation_summary["guideline_values"] = {
                    "total": g_res.total_rows,
                    "matched": g_res.matched,
                    "unmatched": g_res.unmatched,
                    "rejected": g_res.rejected,
                    "dry_run": g_res.dry_run,
                }

    return {"exported": exported, "validation": validation_summary}


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Export data_collection.xlsx sheets to CSVs and run dry-run validators."
    )
    parser.add_argument(
        "--workbook",
        type=Path,
        default=PROJECT_ROOT / "data" / "templates" / "data_collection.xlsx",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=PROJECT_ROOT / "data" / "external" / "exported",
    )
    args = parser.parse_args(argv)

    summary = export_workbook_to_csvs(args.workbook, args.out_dir, run_validators=True)
    for sheet, info in summary["exported"].items():
        print(f"Exported {sheet}: {info['row_count']} row(s) -> {info['csv_path']}")
    for name, val in summary["validation"].items():
        print(f"Dry-run validation [{name}]: {val}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
