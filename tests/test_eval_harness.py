"""Tests for asking-price validator, real_world_check harness, workbook, and CSV export."""

from __future__ import annotations

import datetime
import sys
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import load_workbook

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.evaluation import (  # noqa: E402
    PersonalDataColumnError,
    load_asking_prices_csv,
    load_evaluation_config,
)
from backend.evaluation.config import EvaluationConfig  # noqa: E402
from scripts.export_collection_csvs import export_workbook_to_csvs  # noqa: E402
from scripts.make_collection_workbook import (  # noqa: E402
    ASKING_HEADERS,
    GUIDELINE_HEADERS,
    LANDMARKS_HEADERS,
    build_collection_workbook,
)
from scripts.real_world_check import (  # noqa: E402
    DEFAULT_OUTPUT_PATH,
    FIXTURE_BANNER,
    compute_group_metrics,
    run_real_world_check,
)

FIXTURE_CSV = ROOT_DIR / "tests" / "fixtures" / "asking_prices_fixture.csv"
WORKBOOK_PATH = ROOT_DIR / "data" / "templates" / "data_collection.xlsx"


def test_validator_on_fixture_accepts_10_and_rejects_unmatched() -> None:
    res = load_asking_prices_csv(FIXTURE_CSV)
    assert res.total_rows == 11
    assert len(res.valid_rows) == 10
    assert len(res.rejected_rows) == 1
    assert res.rejected_rows[0].locality_raw == "UnknownFakeTownXYZ"
    assert "Unmatched locality" in res.rejected_rows[0].reason
    assert res.valid_rows[0].asking_per_sqft == 13000.0


@pytest.mark.parametrize("bad_col", ["phone", "owner_name", "contact_email", "seller_mobile"])
def test_validator_rejects_personal_columns(tmp_path: Path, bad_col: str) -> None:
    p = tmp_path / "bad.csv"
    p.write_text(
        f"locality,land_type,area_sqft,asking_price_total,source_note,noted_on,{bad_col}\n"
        "Simmakkal,commercial,1000,10000000,test,2026-11-01,9999999999\n",
        encoding="utf-8",
    )
    with pytest.raises(PersonalDataColumnError):
        load_asking_prices_csv(p)


@pytest.mark.parametrize(
    ("row_csv", "expected_reason_substr"),
    [
        ("Simmakkal,industrial,1000,10000000,src,2026-11-01", "Unsupported land_type"),
        ("Simmakkal,commercial,0,10000000,src,2026-11-01", "area_sqft must be > 0"),
        ("Simmakkal,commercial,1000,-5,src,2026-11-01", "asking_price_total must be > 0"),
        ("Simmakkal,commercial,1000,10000000,,2026-11-01", "Missing source_note"),
        ("Simmakkal,commercial,1000,10000000,src,not-a-date", "Unparseable date"),
        (",commercial,1000,10000000,src,2026-11-01", "Missing locality"),
    ],
)
def test_validator_rejects_each_invalid_rule(
    tmp_path: Path, row_csv: str, expected_reason_substr: str
) -> None:
    p = tmp_path / "invalid.csv"
    p.write_text(
        "locality,land_type,area_sqft,asking_price_total,source_note,noted_on\n" + row_csv + "\n",
        encoding="utf-8",
    )
    res = load_asking_prices_csv(p)
    assert len(res.valid_rows) == 0
    assert len(res.rejected_rows) == 1
    assert expected_reason_substr in res.rejected_rows[0].reason


def test_validator_fuzzy_matches_minor_typo() -> None:
    # "Thallakulam" fuzzy-matches "Tallakulam" (>= 80% threshold)
    p = ROOT_DIR / "tests" / "fixtures" / "asking_prices_fixture.csv"
    assert p.is_file()
    tmp_text = (
        "locality,land_type,area_sqft,asking_price_total,source_note,noted_on\n"
        "Thallakulam,residential,1500,12000000,fixture fuzzy,2026-11-01\n"
    )
    tmp_file = ROOT_DIR / "tests" / "fixtures" / "_tmp_fuzzy_check.csv"
    try:
        tmp_file.write_text(tmp_text, encoding="utf-8")
        res = load_asking_prices_csv(tmp_file)
        assert len(res.valid_rows) == 1
        assert res.valid_rows[0].locality_name == "Tallakulam"
    finally:
        tmp_file.unlink(missing_ok=True)


def test_compute_group_metrics_exact_hand_computed_values() -> None:
    # Hand-computed: perfectly monotone pairs -> Spearman r = 1.0
    # Ratios = [1.0, 1.1, 1.2, 1.3] -> median = 1.15, IQR = Q75(1.225) - Q25(1.075) = 0.15
    df = pd.DataFrame(
        {
            "ml_estimate": [1000.0, 2000.0, 3000.0, 4000.0],
            "asking_per_sqft": [1000.0, 2200.0, 3600.0, 5200.0],
            "asking_vs_estimate": [1.0, 1.1, 1.2, 1.3],
            "ape_pct": [0.0, 9.0909, 16.6667, 23.0769],
            "in_80": [True, True, False, False],
            "in_90": [True, True, True, False],
            "asking_vs_guideline": [2.0, 2.2, None, None],
        }
    )
    m = compute_group_metrics(df)
    assert m["count"] == 4
    assert m["spearman_r"] == pytest.approx(1.0, abs=1e-6)
    assert m["ratio_median"] == pytest.approx(1.15, abs=1e-4)
    assert m["ratio_iqr"] == pytest.approx(0.15, abs=1e-4)
    assert m["in_80_pct"] == 50.0
    assert m["in_90_pct"] == 75.0
    assert m["guideline_count"] == 2
    assert m["asking_vs_guideline_median"] == pytest.approx(2.1, abs=1e-4)


def test_real_world_check_exploratory_status_caveats_outlier_and_pooling(tmp_path: Path) -> None:
    out_md = tmp_path / "fixture_report.md"
    res = run_real_world_check(
        FIXTURE_CSV,
        output_path=out_md,
        use_guideline_db=False,
        title_suffix="TEST FIXTURE",
    )
    assert res["n_valid"] == 10
    assert res["n_rejected"] == 1
    assert res["n_outliers"] >= 1
    assert res["status_line"].startswith("EXPLORATORY: 10 rows is too few")
    md = out_md.read_text(encoding="utf-8")
    assert "## Caveats" in md
    assert "not transaction prices" in md.lower()
    assert "synthetic" in md.lower()
    assert "## Flagged Outliers" in md
    assert "| Simmakkal | 5 |" in md
    assert "Other localities (pooled, n < 5 each)" in md

    # Override min_rows_for_real_claim=5 -> no EXPLORATORY prefix
    base_cfg = load_evaluation_config()
    relaxed_cfg = EvaluationConfig(
        min_rows_for_real_claim=5,
        min_rows_per_group=base_cfg.min_rows_per_group,
        max_asking_per_sqft_outlier_factor=base_cfg.max_asking_per_sqft_outlier_factor,
        default_road_width_ft=base_cfg.default_road_width_ft,
        fuzzy_locality_threshold=base_cfg.fuzzy_locality_threshold,
        personal_column_keywords=base_cfg.personal_column_keywords,
    )
    res_full = run_real_world_check(
        FIXTURE_CSV,
        output_path=tmp_path / "full_report.md",
        use_guideline_db=False,
        eval_config=relaxed_cfg,
    )
    assert res_full["status_line"] == "10 rows, hand-collected"
    assert not res_full["status_line"].startswith("EXPLORATORY")


def test_collection_workbook_structure_and_export_roundtrip(tmp_path: Path) -> None:
    assert WORKBOOK_PATH.is_file()
    wb = load_workbook(WORKBOOK_PATH)
    assert set(wb.sheetnames) == {"guideline_values", "asking_prices", "landmarks_wrong", "Lists"}

    ws_g = wb["guideline_values"]
    ws_a = wb["asking_prices"]
    ws_l = wb["landmarks_wrong"]
    assert tuple(c.value for c in ws_g[2][: len(GUIDELINE_HEADERS)]) == GUIDELINE_HEADERS
    assert tuple(c.value for c in ws_a[2][: len(ASKING_HEADERS)]) == ASKING_HEADERS
    assert tuple(c.value for c in ws_l[2][: len(LANDMARKS_HEADERS)]) == LANDMARKS_HEADERS
    assert len(ws_g.data_validations.dataValidation) >= 3
    assert len(ws_a.data_validations.dataValidation) >= 2
    assert "source_url" in str(ws_g["A1"].value).lower()

    # Build a temp copy, populate 1 valid row per sheet, export, and run dry-run validators
    temp_wb_path = tmp_path / "filled.xlsx"
    build_collection_workbook(temp_wb_path)
    wb_fill = load_workbook(temp_wb_path)
    wb_fill["guideline_values"].append(
        [
            "Simmakkal",
            "West Masi Test Street",
            "commercial",
            5500,
            "per_sqft",
            "https://tnreginet.gov.in",
            "TNREGINET manual lookup",
            datetime.date(2026, 11, 1),
            "false",
        ]
    )
    wb_fill["asking_prices"].append(
        [
            "Simmakkal",
            "commercial",
            1200,
            15000000,
            "Manual listing note",
            datetime.date(2026, 11, 1),
        ]
    )
    wb_fill.save(temp_wb_path)

    out_dir = tmp_path / "exported"
    summary = export_workbook_to_csvs(temp_wb_path, out_dir, run_validators=True)
    assert summary["exported"]["asking_prices"]["row_count"] == 1
    assert summary["exported"]["guideline_values"]["row_count"] == 1
    assert summary["validation"]["asking_prices"]["matched"] == 1
    assert summary["validation"]["asking_prices"]["rejected"] == 0
    assert summary["validation"]["guideline_values"]["matched"] == 1
    assert summary["validation"]["guideline_values"]["dry_run"] is True


def test_real_world_check_refuses_repo_output_for_fixture_and_adds_banner() -> None:
    with pytest.raises(ValueError, match="Refusing to write docs/evaluation/real_world_check.md"):
        run_real_world_check(
            FIXTURE_CSV,
            output_path=DEFAULT_OUTPUT_PATH,
            use_guideline_db=False,
        )

    res = run_real_world_check(FIXTURE_CSV, output_path=None, use_guideline_db=False)
    out_path = Path(res["output_path"])
    try:
        assert out_path.is_file()
        assert out_path.resolve() != DEFAULT_OUTPUT_PATH.resolve()
        # Must be outside the repository root
        with pytest.raises(ValueError):
            out_path.resolve().relative_to(ROOT_DIR.resolve())
        content = out_path.read_text(encoding="utf-8")
        assert content.startswith(FIXTURE_BANNER)
    finally:
        out_path.unlink(missing_ok=True)
