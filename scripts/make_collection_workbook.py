"""Generate the hand-collection Excel workbook ``data/templates/data_collection.xlsx``.

Sheets:
  - ``guideline_values``: exact ``backend/guideline/import_csv.py`` columns + dropdowns
  - ``asking_prices``: exact ``backend/evaluation/asking_prices.py`` columns + dropdowns
  - ``landmarks_wrong``: landmark correction log
  - ``Lists``: canonical Madurai localities, land types, rate units, booleans

Usage:
    python scripts/make_collection_workbook.py [--output data/templates/data_collection.xlsx]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.data_generation.localities import MADURAI_LOCALITIES  # noqa: E402

DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "data" / "templates" / "data_collection.xlsx"
MAX_ENTRY_ROW = 202

GUIDELINE_HEADERS = (
    "locality",
    "street_name",
    "land_type",
    "rate_value",
    "rate_unit",
    "source_url",
    "source_note",
    "as_of_date",
    "is_sample",
)
ASKING_HEADERS = (
    "locality",
    "land_type",
    "area_sqft",
    "asking_price_total",
    "source_note",
    "noted_on",
)
LANDMARKS_HEADERS = (
    "landmark_name_in_app",
    "correct_name",
    "correct_lat_optional",
    "correct_lng_optional",
    "notes",
)
LAND_TYPES = ("residential", "commercial", "agricultural")
RATE_UNITS = ("per_sqft", "per_sqm", "per_cent", "per_acre")
BOOL_VALUES = ("false", "true")


def build_collection_workbook(output_path: Path = DEFAULT_OUTPUT_PATH) -> Path:
    wb = Workbook()
    localities = sorted(str(loc["name"]) for loc in MADURAI_LOCALITIES)

    note_fill = PatternFill(start_color="F6E3C3", end_color="F6E3C3", fill_type="solid")
    header_fill = PatternFill(start_color="DCEBE4", end_color="DCEBE4", fill_type="solid")
    note_font = Font(bold=True, size=10)
    header_font = Font(bold=True, size=10)

    def _style_sheet(ws, note_text: str, headers: tuple[str, ...]) -> None:
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
        note_cell = ws.cell(row=1, column=1, value=note_text)
        note_cell.fill = note_fill
        note_cell.font = note_font
        note_cell.alignment = Alignment(wrap_text=True)
        ws.row_dimensions[1].height = 30

        for col_idx, col_name in enumerate(headers, start=1):
            c = ws.cell(row=2, column=col_idx, value=col_name)
            c.fill = header_fill
            c.font = header_font
            ws.column_dimensions[c.column_letter].width = max(18, len(col_name) + 6)
        ws.freeze_panes = "A3"

    # 1. guideline_values
    ws_g = wb.active
    ws_g.title = "guideline_values"
    _style_sheet(
        ws_g,
        "SOURCE RULE: Record source_url or source_note for every row; skip rows you cannot source. "
        "Format as_of_date as YYYY-MM-DD. Set is_sample=false for real TNREGINET/SRO lookups.",
        GUIDELINE_HEADERS,
    )

    # 2. asking_prices
    ws_a = wb.create_sheet("asking_prices")
    _style_sheet(
        ws_a,
        "SOURCE RULE: Record source_note for every row; skip rows you cannot source. "
        "Do NOT add owner names, phone numbers, or personal details. Format noted_on as YYYY-MM-DD.",
        ASKING_HEADERS,
    )

    # 3. landmarks_wrong
    ws_l = wb.create_sheet("landmarks_wrong")
    _style_sheet(
        ws_l,
        "Log any landmark name or location that looks inaccurate in the app (optional lat/lng).",
        LANDMARKS_HEADERS,
    )

    # 4. Lists
    ws_lists = wb.create_sheet("Lists")
    ws_lists.append(["localities", "land_types", "rate_units", "is_sample_flags"])
    max_len = max(len(localities), len(LAND_TYPES), len(RATE_UNITS), len(BOOL_VALUES))
    for i in range(max_len):
        ws_lists.append(
            [
                localities[i] if i < len(localities) else None,
                LAND_TYPES[i] if i < len(LAND_TYPES) else None,
                RATE_UNITS[i] if i < len(RATE_UNITS) else None,
                BOOL_VALUES[i] if i < len(BOOL_VALUES) else None,
            ]
        )

    loc_end = len(localities) + 1
    lt_end = len(LAND_TYPES) + 1
    ru_end = len(RATE_UNITS) + 1
    bool_end = len(BOOL_VALUES) + 1

    def _add_list_validation(ws, formula: str, col_letter: str) -> None:
        dv = DataValidation(type="list", formula1=formula, allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(f"{col_letter}3:{col_letter}{MAX_ENTRY_ROW}")

    # Dropdown validations on guideline_values
    _add_list_validation(ws_g, f"=Lists!$A$2:$A${loc_end}", "A")
    _add_list_validation(ws_g, f"=Lists!$B$2:$B${lt_end}", "C")
    _add_list_validation(ws_g, f"=Lists!$C$2:$C${ru_end}", "E")
    _add_list_validation(ws_g, f"=Lists!$D$2:$D${bool_end}", "I")
    for r in range(3, MAX_ENTRY_ROW + 1):
        ws_g[f"H{r}"].number_format = "yyyy-mm-dd"

    # Dropdown validations on asking_prices
    _add_list_validation(ws_a, f"=Lists!$A$2:$A${loc_end}", "A")
    _add_list_validation(ws_a, f"=Lists!$B$2:$B${lt_end}", "B")
    for r in range(3, MAX_ENTRY_ROW + 1):
        ws_a[f"F{r}"].number_format = "yyyy-mm-dd"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate data_collection.xlsx workbook.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args()
    out = build_collection_workbook(args.output)
    print(f"Wrote collection workbook to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
