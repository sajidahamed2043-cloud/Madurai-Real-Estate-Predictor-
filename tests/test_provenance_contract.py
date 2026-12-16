"""Contract, default-unverified, no-real, and official-host tests for the API provenance block."""

from __future__ import annotations

import datetime
import io
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
for _p in (PROJECT_ROOT, BACKEND_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.locality import Locality  # noqa: E402
from app.services.provenance import (  # noqa: E402
    CURRENT_TRAINING_DATA_ORIGIN,
    build_comparable_parcel_provenance,
    build_computed_provenance,
    build_default_provenance,
    build_document_provenance,
    build_guideline_row_provenance,
    build_guideline_summary_provenance,
    build_infrastructure_project_provenance,
    build_locality_provenance,
    build_notice_provenance,
)
from backend.infrastructure.review_service import is_official_source_url  # noqa: E402

REQUIRED_PROVENANCE_KEYS = {
    "origin",
    "source_kind",
    "source_name",
    "source_url",
    "source_is_official",
    "verified",
    "as_of",
    "is_sample",
}
VALID_ORIGINS = {"synthetic", "real", "mixed", "user_input", "unverified"}
VALID_SOURCE_KINDS = {
    "official",
    "news",
    "user_entered",
    "seed",
    "model_output",
    "unknown",
}


def _assert_valid_provenance_block(
    block: dict,
    *,
    expect_computed: bool = False,
    forbid_real: bool = True,
) -> None:
    assert isinstance(block, dict), f"Expected provenance dict, got {type(block)}"
    missing = REQUIRED_PROVENANCE_KEYS - set(block.keys())
    assert not missing, f"Missing required provenance keys: {missing}"
    assert block["origin"] in VALID_ORIGINS, f"Invalid origin: {block['origin']!r}"
    assert block["source_kind"] in VALID_SOURCE_KINDS, (
        f"Invalid source_kind: {block['source_kind']!r}"
    )
    assert isinstance(block["source_is_official"], bool)
    assert isinstance(block["verified"], bool)
    assert isinstance(block["is_sample"], bool)
    if forbid_real:
        assert block["origin"] != "real", f"Origin must never be 'real' today: {block}"
    if expect_computed:
        assert "model_variant" in block
        assert "training_data_origin" in block
        assert block["source_kind"] == "model_output"
        if forbid_real:
            assert block["training_data_origin"] != "real"


def _assert_no_real_anywhere(payload: object, path: str = "root") -> None:
    if isinstance(payload, dict):
        if "provenance" in payload and isinstance(payload["provenance"], dict):
            prov = payload["provenance"]
            assert prov.get("origin") != "real", f"Found origin='real' at {path}.provenance"
            assert prov.get("training_data_origin") != "real", (
                f"Found training_data_origin='real' at {path}.provenance"
            )
        for k, v in payload.items():
            _assert_no_real_anywhere(v, f"{path}.{k}")
    elif isinstance(payload, list):
        for idx, item in enumerate(payload):
            _assert_no_real_anywhere(item, f"{path}[{idx}]")


# ---------------------------------------------------------------------------
# 1. Official-host allowlist & builder unit tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "expected_official"),
    [
        # Valid official government hosts
        ("https://tnreginet.gov.in", True),
        ("https://tnreginet.gov.in/", True),
        ("https://madurai.nic.in/path", True),
        ("https://madurai.nic.in/notice_category/announcements/", True),
        ("https://www.tn.gov.in/x", True),
        ("https://www.tn.gov.in/press-release", True),
        # Spoofing & non-official host attacks
        ("https://evilgov.in", False),
        ("https://gov.in.evil.com", False),
        ("https://tn.gov.in@evil.com/", False),
        ("https://evil.com/?u=tn.gov.in", False),
        ("https://nic.in.evil.com", False),
        ("https://fakenic.in", False),
        ("tn.gov.in/no-scheme", False),
        ("not-a-url-garbage-input", False),
        ("javascript://tn.gov.in/alert(1)", False),
        # News / unknown / placeholder hosts
        (
            "https://newstodaynet.com/2026/07/27/centre-rejects-metro-plans-for-coimbatore-madurai/",
            False,
        ),
        ("https://unknown-land-blog.org/madurai-rates", False),
        ("https://example.madurai.gov.in/notice/1", False),
        ("https://example.invalid/notice/2", False),
        (None, False),
        ("", False),
    ],
)
def test_official_host_allowlist_rules(url: str | None, expected_official: bool) -> None:
    assert is_official_source_url(url) is expected_official


def test_verified_semantics_across_all_provenance_builders() -> None:
    """verified=True ONLY for reviewer-approved rows; never for user input, seed, or model output."""
    assert build_default_provenance().verified is False
    assert build_locality_provenance().verified is False
    assert build_comparable_parcel_provenance().verified is False

    # User-confirmed document must NOT set provenance.verified=True
    assert (
        build_document_provenance(
            review_status="confirmed",
            upload_timestamp=datetime.datetime(2026, 12, 15, 10, 0, 0),
        ).verified
        is False
    )
    assert build_document_provenance(review_status="pending").verified is False
    assert build_document_provenance(review_status="rejected").verified is False

    # User-entered / manually collected guideline rows & summaries must NOT set verified=True
    gov_row = SimpleNamespace(
        source_url="https://tnreginet.gov.in/",
        source_note="TNREGINET",
        as_of_date=datetime.date(2026, 5, 1),
    )
    assert (
        build_guideline_row_provenance(
            is_sample=False,
            source_note="TNREGINET",
            source_url="https://tnreginet.gov.in/",
            as_of_date=datetime.date(2026, 5, 1),
        ).verified
        is False
    )
    assert (
        build_guideline_summary_provenance(
            [gov_row], as_of_date=datetime.date(2026, 5, 1)
        ).verified
        is False
    )

    # Computed / model outputs must NOT set verified=True and must use central constant
    comp = build_computed_provenance(model_variant="no_locality")
    assert comp.verified is False
    assert comp.training_data_origin == CURRENT_TRAINING_DATA_ORIGIN

    # Seeded projects are NEVER verified=True even if a caller passes verified=True
    assert (
        build_infrastructure_project_provenance(
            source_kind_raw="seed", is_synthetic=True, verified=True
        ).verified
        is False
    )
    # Only reviewer-approved notice promotions set verified=True
    assert (
        build_infrastructure_project_provenance(
            source_kind_raw="approved_notice",
            is_synthetic=False,
            source_url="https://newstodaynet.com/article",
        ).verified
        is True
    )

    # Notices: verified=True ONLY when non-sample AND review_status=='approved'
    assert build_notice_provenance(is_sample=False, review_status="approved").verified is True
    assert build_notice_provenance(is_sample=False, review_status="pending").verified is False
    assert build_notice_provenance(is_sample=False, review_status="rejected").verified is False
    assert build_notice_provenance(is_sample=True, review_status="approved").verified is False


def test_unverified_by_default_and_never_real() -> None:
    default_block = build_default_provenance().model_dump()
    _assert_valid_provenance_block(default_block)
    assert default_block["origin"] == "unverified"
    assert default_block["source_kind"] == "unknown"
    assert default_block["source_is_official"] is False
    assert default_block["verified"] is False

    # Passing non-synthetic without a real marker still resolves to unverified, never real
    loc_unverified = build_locality_provenance(is_synthetic=False).model_dump()
    assert loc_unverified["origin"] == "unverified"

    comp_unverified = build_comparable_parcel_provenance(is_synthetic=False).model_dump()
    assert comp_unverified["origin"] == "unverified"

    # Computed provenance refuses to emit 'real' today
    computed_guard = build_computed_provenance(
        model_variant="no_locality", training_data_origin="real"
    ).model_dump()
    assert computed_guard["origin"] == "unverified"
    assert computed_guard["training_data_origin"] == "unverified"

    # Empty guideline summary resolves to unverified
    empty_gl = build_guideline_summary_provenance([]).model_dump()
    assert empty_gl["origin"] == "unverified"
    assert empty_gl["source_is_official"] is False


def test_notice_and_project_provenance_news_vs_official() -> None:
    metro_news_url = (
        "https://newstodaynet.com/2026/07/27/centre-rejects-metro-plans-for-coimbatore-madurai/"
    )
    news_notice = build_notice_provenance(
        is_sample=False,
        review_status="approved",
        source_name="News Today",
        source_url=metro_news_url,
        published_date=datetime.date(2026, 7, 27),
    ).model_dump()
    _assert_valid_provenance_block(news_notice)
    assert news_notice["origin"] == "unverified"
    assert news_notice["source_kind"] == "news"
    assert news_notice["source_is_official"] is False
    assert news_notice["verified"] is True
    assert news_notice["as_of"] == "2026-07-27"

    gov_notice = build_notice_provenance(
        is_sample=False,
        review_status="pending",
        source_name="madurai.nic.in",
        source_url="https://madurai.nic.in/notice/42",
    ).model_dump()
    _assert_valid_provenance_block(gov_notice)
    assert gov_notice["origin"] == "unverified"
    assert gov_notice["source_kind"] == "official"
    assert gov_notice["source_is_official"] is True
    assert gov_notice["verified"] is False

    approved_proj = build_infrastructure_project_provenance(
        source_kind_raw="approved_notice",
        is_synthetic=False,
        verified=False,
        source_authority="News Today",
        source_url=metro_news_url,
    ).model_dump()
    _assert_valid_provenance_block(approved_proj)
    assert approved_proj["source_is_official"] is False
    assert approved_proj["source_kind"] == "news"
    assert approved_proj["verified"] is True


def test_guideline_summary_provenance_checks_official_host_not_url_presence() -> None:
    news_row = SimpleNamespace(
        source_url="https://random-blog.example.org/rates",
        source_note="Blog estimate",
        as_of_date=datetime.date(2026, 5, 1),
    )
    non_official = build_guideline_summary_provenance(
        [news_row], as_of_date=datetime.date(2026, 5, 1)
    ).model_dump()
    _assert_valid_provenance_block(non_official)
    assert non_official["source_is_official"] is False
    assert non_official["source_kind"] == "unknown"

    gov_row = SimpleNamespace(
        source_url="https://tnreginet.gov.in/guideline/madurai",
        source_note="TNREGINET lookup",
        as_of_date=datetime.date(2026, 5, 1),
    )
    official = build_guideline_summary_provenance(
        [gov_row], as_of_date=datetime.date(2026, 5, 1)
    ).model_dump()
    _assert_valid_provenance_block(official)
    assert official["source_is_official"] is True
    assert official["source_kind"] == "official"
    assert official["origin"] == "unverified"

    # Mixed official + non-official rows must NOT be marked official
    mixed = build_guideline_summary_provenance(
        [gov_row, news_row], as_of_date=datetime.date(2026, 5, 1)
    ).model_dump()
    assert mixed["source_is_official"] is False

    # Single guideline row helper & document helper
    gl_row_prov = build_guideline_row_provenance(
        is_sample=False,
        source_note="SRO lookup",
        source_url="https://tnreginet.gov.in/",
        as_of_date=datetime.date(2026, 5, 1),
    ).model_dump()
    _assert_valid_provenance_block(gl_row_prov)
    assert gl_row_prov["source_is_official"] is True

    doc_prov = build_document_provenance(
        review_status="confirmed",
        upload_timestamp=datetime.datetime(2026, 12, 15, 10, 0, 0),
    ).model_dump()
    _assert_valid_provenance_block(doc_prov)
    assert doc_prov["origin"] == "user_input"
    assert doc_prov["verified"] is False


# ---------------------------------------------------------------------------
# 2. End-to-end API contract tests across all user-visible endpoints
# ---------------------------------------------------------------------------


def test_all_user_visible_endpoints_return_valid_provenance_and_never_real() -> None:
    with TestClient(app) as client:
        # 1. GET /api/v1/localities
        r_loc = client.get("/api/v1/localities")
        assert r_loc.status_code == 200
        loc_body = r_loc.json()
        assert len(loc_body["localities"]) >= 1
        for item in loc_body["localities"]:
            _assert_valid_provenance_block(item["provenance"])
            assert item["provenance"]["origin"] == "synthetic"
        _assert_no_real_anywhere(loc_body, "/localities")

        first_loc_id = loc_body["localities"][0]["locality_id"]

        # 2. GET /api/v1/localities/{id}/context
        r_ctx = client.get(f"/api/v1/localities/{first_loc_id}/context")
        assert r_ctx.status_code == 200
        ctx_body = r_ctx.json()
        _assert_valid_provenance_block(ctx_body["provenance"], expect_computed=True)
        _assert_no_real_anywhere(ctx_body, "/localities/context")

        features = dict(ctx_body["model_features"])
        features["area_sqft"] = float(ctx_body["typical_area_sqft"])
        features["road_width_ft"] = float(ctx_body["typical_road_width_ft"])
        features["land_type"] = ctx_body["default_land_type"]

        # 3. POST /api/v1/valuation/predict
        r_pred = client.post("/api/v1/valuation/predict", json=features)
        assert r_pred.status_code == 200
        pred_body = r_pred.json()
        _assert_valid_provenance_block(pred_body["provenance"], expect_computed=True)
        _assert_valid_provenance_block(pred_body["reliability"]["provenance"], expect_computed=True)
        for comp in pred_body["comparables"]["items"]:
            _assert_valid_provenance_block(comp["provenance"])
        _assert_no_real_anywhere(pred_body, "/valuation/predict")

        # 4. POST /api/v1/valuation/fair-price
        r_fair = client.post(
            "/api/v1/valuation/fair-price",
            json={**features, "asking_price_per_sqft": 8500.0},
        )
        assert r_fair.status_code == 200
        fair_body = r_fair.json()
        _assert_valid_provenance_block(fair_body["provenance"], expect_computed=True)
        _assert_valid_provenance_block(fair_body["guideline"]["provenance"])
        _assert_valid_provenance_block(fair_body["reliability"]["provenance"], expect_computed=True)
        for comp in fair_body["comparables"]["items"]:
            _assert_valid_provenance_block(comp["provenance"])
        _assert_no_real_anywhere(fair_body, "/valuation/fair-price")

        # 5. POST /api/v1/valuation/pin
        r_pin = client.post(
            "/api/v1/valuation/pin",
            json={
                "lat": 9.9252,
                "lng": 78.1198,
                "land_type": "residential",
                "area_sqft": 1500.0,
                "road_width_ft": 30.0,
                "asking_price": 8000.0,
            },
        )
        assert r_pin.status_code == 200
        pin_body = r_pin.json()
        _assert_valid_provenance_block(pin_body["provenance"], expect_computed=True)
        _assert_valid_provenance_block(pin_body["guideline"]["provenance"])
        _assert_valid_provenance_block(pin_body["reliability"]["provenance"], expect_computed=True)
        _assert_no_real_anywhere(pin_body, "/valuation/pin")

        # 6. POST /api/v1/valuation/compare
        r_cmp = client.post(
            "/api/v1/valuation/compare",
            json={
                "plot_a": {"locality_id": 1, "land_type": "residential", "area_sqft": 1500.0},
                "plot_b": {"locality_id": 2, "land_type": "residential", "area_sqft": 1500.0},
            },
        )
        assert r_cmp.status_code == 200
        cmp_body = r_cmp.json()
        _assert_valid_provenance_block(cmp_body["provenance"], expect_computed=True)
        _assert_valid_provenance_block(cmp_body["plot_a"]["guideline"]["provenance"])
        _assert_valid_provenance_block(cmp_body["plot_b"]["guideline"]["provenance"])
        _assert_no_real_anywhere(cmp_body, "/valuation/compare")

        # 7. POST /api/v1/simulation/infra-uplift
        r_sim1 = client.post(
            "/api/v1/simulation/infra-uplift",
            json={
                "locality_id": 1,
                "project_type": "metro_or_rail",
                "status": "approved",
                "distance_km": 1.0,
            },
        )
        assert r_sim1.status_code == 200
        sim1_body = r_sim1.json()
        _assert_valid_provenance_block(sim1_body["provenance"], expect_computed=True)
        _assert_no_real_anywhere(sim1_body, "/simulation/infra-uplift")

        # 8. POST /api/v1/simulation/scenarios
        r_sim2 = client.post(
            "/api/v1/simulation/scenarios",
            json={"locality_id": 1, "area_sqft": 1500.0},
        )
        assert r_sim2.status_code == 200
        sim2_body = r_sim2.json()
        _assert_valid_provenance_block(sim2_body["provenance"], expect_computed=True)
        _assert_no_real_anywhere(sim2_body, "/simulation/scenarios")

        # 9. GET /api/v1/report/meta
        r_meta = client.get("/api/v1/report/meta")
        assert r_meta.status_code == 200
        meta_body = r_meta.json()
        _assert_valid_provenance_block(meta_body["provenance"], expect_computed=True)
        _assert_no_real_anywhere(meta_body, "/report/meta")

        # 10. GET /api/v1/infrastructure/projects
        r_proj = client.get("/api/v1/infrastructure/projects")
        assert r_proj.status_code == 200
        proj_body = r_proj.json()
        assert len(proj_body["projects"]) >= 1
        for proj in proj_body["projects"]:
            _assert_valid_provenance_block(proj["provenance"])
        _assert_no_real_anywhere(proj_body, "/infrastructure/projects")

        # 11. GET /api/v1/infrastructure/notices
        r_not = client.get("/api/v1/infrastructure/notices?include_sample=true&limit=20")
        assert r_not.status_code == 200
        not_body = r_not.json()
        for notice in not_body["items"]:
            _assert_valid_provenance_block(notice["provenance"])
        _assert_no_real_anywhere(not_body, "/infrastructure/notices")

        # 12. GET /api/v1/guideline-values
        r_gl = client.get("/api/v1/guideline-values?include_sample=true")
        assert r_gl.status_code == 200
        gl_body = r_gl.json()
        for row in gl_body["items"]:
            _assert_valid_provenance_block(row["provenance"])
        _assert_no_real_anywhere(gl_body, "/guideline-values")

        # 13. POST /api/v1/documents/upload & /screen on an isolated in-memory DB (never writes dev.db)
        mem_engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=mem_engine)
        MemSession = sessionmaker(autocommit=False, autoflush=False, bind=mem_engine)
        with MemSession() as seed_db:
            seed_db.add(
                Locality(
                    name="Tallakulam",
                    latitude=9.9369,
                    longitude=78.1286,
                    zone_type="residential",
                    coords_verified=False,
                )
            )
            seed_db.commit()

        def _override_mem_db():
            db = MemSession()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = _override_mem_db
        try:
            buf = io.BytesIO()
            Image.new("RGB", (64, 32), color=(255, 255, 255)).save(buf, format="PNG")
            with patch(
                "backend.documents.ocr.pytesseract.image_to_string",
                return_value="Village: Tallakulam\nS.No: 10/2A\nExtent: 1500 sqft\nResidential",
            ):
                r_doc = client.post(
                    "/api/v1/documents/upload",
                    files={"file": ("contract_test.png", buf.getvalue(), "image/png")},
                )
            assert r_doc.status_code == 201
            doc_body = r_doc.json()
            _assert_valid_provenance_block(doc_body["provenance"])
            assert doc_body["provenance"]["origin"] == "user_input"
            _assert_no_real_anywhere(doc_body, "/documents/upload")

            r_scr = client.post(
                f"/api/v1/documents/{doc_body['id']}/screen",
                json={"locality_id": 1, "land_type": "residential", "area_sqft": 1500.0},
            )
            assert r_scr.status_code == 200
            scr_body = r_scr.json()
            _assert_valid_provenance_block(scr_body["provenance"], expect_computed=True)
            _assert_no_real_anywhere(scr_body, "/documents/screen")
        finally:
            app.dependency_overrides.pop(get_db, None)
            mem_engine.dispose()
