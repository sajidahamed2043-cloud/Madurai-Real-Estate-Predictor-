"""Tests for offline paste-assisted guideline and listing ingestion scripts."""

from __future__ import annotations

import ast
import csv
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.base import Base  # noqa: E402
from app.models.locality import Locality  # noqa: E402
from backend.evaluation.asking_prices import load_asking_prices_csv  # noqa: E402
from backend.guideline.import_csv import import_guideline_csv_text  # noqa: E402
from scripts import ingest_guideline_paste as g_mod  # noqa: E402
from scripts import ingest_listings_paste as l_mod  # noqa: E402

FIXTURES_DIR = PROJECT_ROOT / "tests" / "fixtures" / "paste"

FORBIDDEN_NETWORK_MODULES: frozenset[str] = frozenset(
    {
        "requests",
        "httpx",
        "urllib",
        "urllib.request",
        "selenium",
        "playwright",
        "aiohttp",
        "socket",
    }
)


def _imported_module_names(py_path: Path) -> set[str]:
    tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add(alias.name)
                found.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
            found.add(node.module.split(".")[0])
    return found


@pytest.mark.parametrize(
    "script_rel_path",
    [
        "scripts/ingest_guideline_paste.py",
        "scripts/ingest_listings_paste.py",
        "scripts/ingest_notice_paste.py",
        "backend/infrastructure/paste_ingest.py",
    ],
)
def test_no_network_imports_guard(script_rel_path: str) -> None:
    """Paste-ingestion scripts must never import HTTP, browser automation, or socket modules."""
    py_path = PROJECT_ROOT / script_rel_path
    imported = _imported_module_names(py_path)
    violations = sorted(imported & FORBIDDEN_NETWORK_MODULES)
    assert not violations, f"Forbidden network/automation imports in {script_rel_path}: {violations}"


# ---------------------------------------------------------------------------
# Guideline paste parser tests
# ---------------------------------------------------------------------------


def test_guideline_fixture_parsing_and_review_routing() -> None:
    text = (FIXTURES_DIR / "guideline_fake.txt").read_text(encoding="utf-8")
    res = g_mod.parse_guideline_paste_text(text)

    assert len(res.accepted_rows) == 3
    streets = [r.street_name for r in res.accepted_rows]
    assert streets == [
        "North Veli Street",
        "West Masi Extension",
        "East Avani Moola Street",
    ]
    rates = [r.rate_value for r in res.accepted_rows]
    assert rates == [4200.0, 3850.0, 5100.5]
    assert all(r.locality == "Simmakkal" for r in res.accepted_rows)
    assert all(r.land_type == "residential" for r in res.accepted_rows)
    assert all(r.rate_unit == "per_sqft" for r in res.accepted_rows)
    assert all(r.as_of_date == "2026-12-01" for r in res.accepted_rows)

    # Ambiguous dual-rate, too-low (15), and too-high (950000) go to review
    assert len(res.review_rows) == 3
    reasons = [r.reason.lower() for r in res.review_rows]
    assert any("ambiguous" in r for r in reasons)
    assert sum("outside configured sanity range" in r for r in reasons) == 2

    # Header, separator, captcha, copyright, and # comment lines were ignored
    assert res.ignored_lines >= 10


def test_guideline_rate_unit_header_respected_for_per_cent_and_per_sqm() -> None:
    text = (
        "# locality=Anna Nagar\n"
        "# land_type=residential\n"
        "# rate_unit=per_cent\n"
        "# as_of_date=2026-12-01\n"
        "# source_note=TNREGINET FAKE\n"
        "Main Avenue\t₹12,00,000\n"
        "Too Low Cent Road\t₹5,000\n"
    )
    res = g_mod.parse_guideline_paste_text(text)
    # 12,00,000 / 435.6 = 2754.82 / sq ft (valid); 5,000 / 435.6 = 11.48 / sq ft (too low -> review)
    assert len(res.accepted_rows) == 1
    assert res.accepted_rows[0].rate_unit == "per_cent"
    assert res.accepted_rows[0].rate_value == 1200000.0
    assert len(res.review_rows) == 1
    assert "outside configured sanity range" in res.review_rows[0].reason.lower()


def test_guideline_unmatched_locality_goes_to_review() -> None:
    text = (
        "# locality=NonExistentHamletXYZ\n"
        "# rate_unit=per_sqft\n"
        "# as_of_date=2026-12-01\n"
        "Temple Street\t2,500\n"
    )
    res = g_mod.parse_guideline_paste_text(text)
    assert len(res.accepted_rows) == 0
    assert len(res.review_rows) == 1
    assert "locality" in res.review_rows[0].reason.lower()


def test_guideline_output_accepted_by_importer_dry_run(tmp_path: Path) -> None:
    text = (FIXTURES_DIR / "guideline_fake.txt").read_text(encoding="utf-8")
    res = g_mod.parse_guideline_paste_text(text)
    csv_path, review_path = g_mod.write_guideline_outputs(res, tmp_path)

    assert csv_path.is_file()
    assert review_path.is_file()

    # Validate against an isolated in-memory SQLite DB with Simmakkal seeded
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    with Session() as db:
        db.add(
            Locality(
                name="Simmakkal",
                zone_type="urban_core",
                latitude=9.926,
                longitude=78.121,
            )
        )
        db.commit()
        summary = import_guideline_csv_text(
            db, csv_path.read_text(encoding="utf-8"), dry_run=True
        )

    assert summary.total_rows == 3
    assert summary.matched == 3
    assert summary.unmatched == 0
    assert summary.rejected == 0
    assert summary.inserted == 0


# ---------------------------------------------------------------------------
# Listings paste parser tests
# ---------------------------------------------------------------------------


def test_listings_fixture_parsing_units_prices_dedup_and_short_name_guard() -> None:
    text = (FIXTURES_DIR / "listings_fake.txt").read_text(encoding="utf-8")
    res = l_mod.parse_listings_paste_text(text)

    # Expected accepted (5):
    # 1. Anna Nagar, residential, 1500 sqft, 78,00,000
    # 2. K.K. Nagar, commercial, 2400 sqft, 6500 * 2400 = 1,56,00,000 (derived_total=True)
    # 3. Thiruparankundram, agricultural, 2 acres = 87,120 sqft, 1,50,00,000
    # 4. (duplicate of #1 -> dropped)
    # 5. Sellur (whole-token exact match), residential, 5 cents = 2178 sqft, 50,00,000 (derived_total=True)
    # 6. Teppakulam, residential, 1 ground = 2400 sqft, 64,00,000
    assert len(res.accepted_rows) == 5
    assert res.duplicates_dropped == 1
    assert res.derived_totals_count == 2

    by_loc = {r.locality: r for r in res.accepted_rows}
    assert by_loc["Anna Nagar"].asking_price_total == pytest.approx(7_800_000.0)
    assert by_loc["Anna Nagar"].derived_total is False

    assert by_loc["K.K. Nagar"].land_type == "commercial"
    assert by_loc["K.K. Nagar"].area_sqft == pytest.approx(2400.0)
    assert by_loc["K.K. Nagar"].asking_price_total == pytest.approx(15_600_000.0)
    assert by_loc["K.K. Nagar"].derived_total is True

    assert by_loc["Thiruparankundram"].land_type == "agricultural"
    assert by_loc["Thiruparankundram"].area_sqft == pytest.approx(87_120.0)
    assert by_loc["Thiruparankundram"].asking_price_total == pytest.approx(15_000_000.0)

    assert by_loc["Sellur"].area_sqft == pytest.approx(2178.0)
    assert by_loc["Sellur"].asking_price_total == pytest.approx(5_000_000.0)
    assert by_loc["Sellur"].derived_total is True

    assert by_loc["Tallakulam"].area_sqft == pytest.approx(2400.0)
    assert by_loc["Tallakulam"].asking_price_total == pytest.approx(6_400_000.0)

    # Expected review_rows (4):
    # - Mattuthavani: Missing area
    # - Bypass Road: Missing price
    # - "Direct seller plot": Locality not matched (must NOT falsely match Sellur!)
    # - "Residential house site and commercial showroom": conflicting land type keywords
    assert len(res.review_rows) == 4
    reasons = [r.reason for r in res.review_rows]
    assert any("Missing area" in r for r in reasons)
    assert any("Missing price" in r for r in reasons)
    assert any("Locality not matched" in r for r in reasons)
    assert any("conflicting keywords" in r for r in reasons)
    # Specifically assert the "seller" block did NOT match Sellur
    seller_review = [r for r in res.review_rows if "Locality not matched" in r.reason]
    assert len(seller_review) == 1
    assert seller_review[0].locality == ""


def test_listings_sqm_unit_conversion() -> None:
    text = (
        "# source=DemoSite\n"
        "# noted_on=2026-12-01\n"
        "Residential plot in Simmakkal\n"
        "Area: 100 sq.m\n"
        "Price: ₹40 Lakhs\n"
    )
    res = l_mod.parse_listings_paste_text(text)
    assert len(res.accepted_rows) == 1
    assert res.accepted_rows[0].area_sqft == pytest.approx(1076.39, abs=0.05)
    assert res.accepted_rows[0].asking_price_total == pytest.approx(4_000_000.0)


def test_listings_privacy_stripping_no_pii_in_files_or_stdout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc = l_mod.main(
        [
            str(FIXTURES_DIR / "listings_fake.txt"),
            "--out-dir",
            str(tmp_path),
        ]
    )
    assert rc == 0

    captured = capsys.readouterr()
    asking_text = (tmp_path / "asking_prices.csv").read_text(encoding="utf-8")
    review_text = (tmp_path / "listings_review_needed.csv").read_text(encoding="utf-8")
    combined_surface = "\n".join([captured.out, captured.err, asking_text, review_text])

    forbidden_pii = [
        "98765 43210",
        "98765-43210",
        "9876543210",
        "9123456789",
        "9988776655",
        "fake.owner@example.invalid",
        "https://example.invalid/listing/12345",
        "Fake Person Name",
        "Demo Agent",
    ]
    for token in forbidden_pii:
        assert token not in combined_surface, f"PII leaked into outputs/stdout: {token!r}"


def test_listings_output_accepted_by_asking_price_validator(tmp_path: Path) -> None:
    text = (FIXTURES_DIR / "listings_fake.txt").read_text(encoding="utf-8")
    res = l_mod.parse_listings_paste_text(text)
    csv_path, review_path = l_mod.write_listings_outputs(res, tmp_path)

    assert csv_path.is_file()
    assert review_path.is_file()

    # Check exact CSV header and source_note format
    with csv_path.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 5
    assert all(r["source_note"] == "FakeListingSite, pasted manually" for r in rows)

    val_res = load_asking_prices_csv(csv_path)
    assert val_res.total_rows == 5
    assert len(val_res.valid_rows) == 5
    assert len(val_res.rejected_rows) == 0


def test_listings_interactive_review_accepts_edit() -> None:
    text = (
        "# source=DemoSite\n"
        "# noted_on=2026-12-01\n"
        "Residential plot in Mattuthavani\n"
        "Price: ₹55 Lakhs\n"
    )
    res = l_mod.parse_listings_paste_text(text)
    assert len(res.accepted_rows) == 0
    assert len(res.review_rows) == 1

    answers = iter(["e", "", "", "1500", ""])
    updated = l_mod.interactive_review(res, input_fn=lambda _prompt: next(answers))
    assert len(updated.accepted_rows) == 1
    assert len(updated.review_rows) == 0
    assert updated.accepted_rows[0].locality == "Mattuthavani"
    assert updated.accepted_rows[0].area_sqft == pytest.approx(1500.0)
    assert updated.accepted_rows[0].asking_price_total == pytest.approx(5_500_000.0)
