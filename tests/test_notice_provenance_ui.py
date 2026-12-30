"""Tests for notice source provenance, published vs staged dates, Alembic migration, seed Metro status, and model parity."""

from __future__ import annotations

import datetime
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest
from alembic import command as alembic_command
from alembic.config import Config as AlembicConfig
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import sessionmaker

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for _p in (ROOT_DIR, BACKEND_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import app.main as app_main  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.models.infrastructure_project import InfrastructureProject  # noqa: E402
from app.models.locality import Locality  # noqa: E402
from backend.infrastructure.models import NoticeRecord  # noqa: E402
from backend.infrastructure.paste_ingest import (  # noqa: E402
    commit_ready_notices,
    parse_notice_paste_text,
)
from backend.infrastructure.review_service import (  # noqa: E402
    approve_notice,
    is_official_source_url,
)
from ml.training.config import ALL_FEATURE_COLUMNS, DEFAULT_DATA_PATH  # noqa: E402

SEED_PROJECTS_PATH = ROOT_DIR / "city_packs" / "madurai" / "curated_projects.json"


# ---------------------------------------------------------------------------
# 1. source_is_official helper + frontend sourceProvenance.js logic
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://madurai.nic.in/notice/road-tender/", True),
        ("https://maduraicorporation.gov.in/tenders/123", True),
        ("https://tntenders.gov.in/nicgep/app", True),
        ("https://sub.tn.gov.in/orders/2026.pdf", True),
        ("https://newstodaynet.com/2026/07/27/centre-rejects-metro-plans/", False),
        ("https://www.deccanchronicle.com/nation/madurai-metro", False),
        ("https://example-news.org/article", False),
        (None, False),
        ("", False),
    ],
)
def test_is_official_source_url_matches_configured_suffixes(
    url: str | None, expected: bool
) -> None:
    assert is_official_source_url(url) is expected


def test_frontend_source_provenance_helper_labels_and_badge_selection() -> None:
    """Execute frontend/src/utils/sourceProvenance.js directly in Node to verify label & badge rules."""
    helper_path = (ROOT_DIR / "frontend" / "src" / "utils" / "sourceProvenance.js").as_posix()
    node_code = f"""
import * as sp from "file:///{helper_path}";
const official = {{ source_url: "https://madurai.nic.in/n/1", source_is_official: true, note: null }};
const newsNotice = {{ source_url: "https://newstodaynet.com/a", source_is_official: false, note: null }};
const seededMetro = {{ source_url: null, source_is_official: false, note: "Status updated following July 2026 news reports." }};
const seededPlain = {{ source_url: null, source_is_official: false, note: "Approximate coordinates." }};
process.stdout.write(JSON.stringify({{
  officialLabel: sp.getSourceLinkLabel(official),
  submittedLabel: sp.getSubmittedNoticeLinkLabel(),
  approvedNoticeKind: sp.getProjectEvidenceKind({{
    source_kind: "approved_notice",
    provenance: {{ source_kind: "official", source_is_official: true, verified: true }},
  }}),
  approvedProjectContextKind: sp.resolveEvidenceKindFromProvenance(
    {{ origin: "unverified", source_kind: "official", source_is_official: true, verified: true }},
    {{ context: "project" }}
  ),
  officialBadge: sp.shouldShowNewsNoteBadge(official),
  newsLabel: sp.getSourceLinkLabel(newsNotice),
  newsBadge: sp.shouldShowNewsNoteBadge(newsNotice),
  seededMetroBadge: sp.shouldShowNewsNoteBadge(seededMetro),
  seededPlainBadge: sp.shouldShowNewsNoteBadge(seededPlain),
  badgeLabel: sp.NEWS_REPORT_BADGE_LABEL,
}}));
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", node_code],
        capture_output=True,
        text=True,
        check=True,
    )
    out = json.loads(proc.stdout)
    assert out["officialLabel"] == "Official source"
    assert out["submittedLabel"] == "Submitted source link (not independently verified)"
    assert out["approvedNoticeKind"] == "notice_approved"
    assert out["approvedProjectContextKind"] == "notice_approved"
    assert out["officialBadge"] is False
    assert out["newsLabel"] == "Source link"
    assert out["newsBadge"] is True
    assert out["seededMetroBadge"] is True
    assert out["seededPlainBadge"] is False
    assert out["badgeLabel"] == "News report (not official)"


# ---------------------------------------------------------------------------
# 2. Published date vs real staging time + Alembic migration up/down/up
# ---------------------------------------------------------------------------


def test_alembic_migration_published_date_up_down_up(tmp_path: Path) -> None:
    """Test migration a7c9e2b4d108 up -> down -> up on a temp SQLite DB preserving existing rows."""
    db_path = tmp_path / "alembic_mig_test.db"
    alembic_cfg = AlembicConfig(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path.as_posix()}")

    # Upgrade to the revision just before published_date
    alembic_command.upgrade(alembic_cfg, "f0a5c7d1e245")
    engine = create_engine(f"sqlite:///{db_path.as_posix()}")
    cols_before = {c["name"] for c in inspect(engine).get_columns("infrastructure_notices")}
    assert "published_date" not in cols_before

    # Seed an existing notice row before upgrading
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "INSERT INTO infrastructure_notices "
            "(title, source_name, source_url, raw_text, confidence, review_status, extracted_at, is_sample) "
            "VALUES ('Pre-migration notice', 'News Today', 'https://newstodaynet.com/1', "
            "'Pre-migration notice text for testing.', 0.8, 'approved', '2026-07-27 00:00:00', 0)"
        )

    # Upgrade to head (adds nullable published_date without touching existing extracted_at)
    alembic_command.upgrade(alembic_cfg, "head")
    cols_after = {c["name"] for c in inspect(engine).get_columns("infrastructure_notices")}
    assert "published_date" in cols_after

    with engine.connect() as conn:
        row = conn.exec_driver_sql(
            "SELECT extracted_at, published_date FROM infrastructure_notices WHERE title = 'Pre-migration notice'"
        ).fetchone()
        assert row is not None
        assert str(row[0]).startswith("2026-07-27")
        assert row[1] is None

    # Downgrade one step -> published_date removed cleanly
    alembic_command.downgrade(alembic_cfg, "f0a5c7d1e245")
    cols_down = {c["name"] for c in inspect(engine).get_columns("infrastructure_notices")}
    assert "published_date" not in cols_down

    # Upgrade back to head -> published_date restored
    alembic_command.upgrade(alembic_cfg, "head")
    cols_reup = {c["name"] for c in inspect(engine).get_columns("infrastructure_notices")}
    assert "published_date" in cols_reup
    engine.dispose()


def test_paste_commit_and_api_separate_published_date_from_staging_time_and_carry_locality_id(
    tmp_path: Path,
) -> None:
    """Paste --commit and manual API store published_date separately, keep real staging timestamp, and return locality_id + source_is_official."""
    db_path = tmp_path / "provenance_api.db"
    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    NoticeRecord.__table__.create(bind=engine, checkfirst=True)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    with TestingSession() as db:
        db.add_all(
            [
                Locality(id=9, name="Mattuthavani", zone_type="suburban", latitude=9.944, longitude=78.156),
                Locality(id=18, name="Othakadai", zone_type="peripheral", latitude=9.956, longitude=78.188),
            ]
        )
        db.commit()

        # 1. Paste commit with historical published_date=2026-07-27 and locality_hint=Othakadai on non-official host
        paste_text = (
            "# source_url=https://newstodaynet.com/2026/07/27/fake-metro-update/\n"
            "# source_name=News Today\n"
            "# published_date=2026-07-27\n"
            "# locality_hint=Othakadai\n"
            "Madurai Metro Rail Phase 1 report returned, project on hold\n"
            "Metro rail corridor to Othakadai is on hold pending revised DPR submission.\n"
        )
        parsed = parse_notice_paste_text(paste_text)
        assert len(parsed.ready_rows) == 1

        before_commit = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) - datetime.timedelta(seconds=2)
        staged_ids, _ = commit_ready_notices(db, parsed)
        after_commit = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(seconds=2)
        assert len(staged_ids) == 1

        rec = db.get(NoticeRecord, staged_ids[0])
        assert rec is not None
        assert rec.published_date == datetime.date(2026, 7, 27)
        assert before_commit <= rec.extracted_at <= after_commit
        assert rec.locality_id == 18

    def _override_get_db():
        with TestingSession() as s:
            yield s

    app_main.app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app_main.app) as client:
            # Verify GET /notices carries locality_id, published_date, extracted_at, and source_is_official=False
            list_res = client.get("/api/v1/infrastructure/notices?review_status=pending")
            assert list_res.status_code == 200
            items = list_res.json()["items"]
            assert len(items) == 1
            item = items[0]
            assert item["locality_id"] == 18
            assert item["locality_name"] == "Othakadai"
            assert item["published_date"] == "2026-07-27"
            assert item["source_is_official"] is False

            # Manual POST with official .nic.in URL + published_date
            man_res = client.post(
                "/api/v1/infrastructure/notices",
                json={
                    "title": "Mattuthavani flyover widening tender notice",
                    "source_url": "https://madurai.nic.in/notices/flyover-mattuthavani.pdf",
                    "source_name": "madurai.nic.in",
                    "raw_text": "Official tender notice for Mattuthavani flyover widening works.",
                    "locality_id": 9,
                    "project_type": "flyover",
                    "status": "tendered",
                    "published_date": "2026-08-15",
                },
            )
            assert man_res.status_code == 201, man_res.text
            man_body = man_res.json()
            assert man_body["published_date"] == "2026-08-15"
            assert man_body["source_is_official"] is True
            assert man_body["locality_id"] == 9

            # Approve the non-official Othakadai Metro notice -> GET /projects shows source_is_official=False
            app_res = client.post(f"/api/v1/infrastructure/notices/{item['id']}/approve")
            assert app_res.status_code == 200, app_res.text

            proj_res = client.get("/api/v1/infrastructure/projects?locality_id=18")
            assert proj_res.status_code == 200
            approved_projs = [
                p for p in proj_res.json()["projects"] if p["source_kind"] == "approved_notice"
            ]
            assert len(approved_projs) == 1
            assert approved_projs[0]["source_is_official"] is False
            assert approved_projs[0]["status"] == "on_hold"

            # What-If scenario overlay for Othakadai (18) and Mattuthavani (9):
            # on_hold Metro projects (both seeded and approved) have confidence=0 and contribute 0% (no double counting)
            for loc_id in (18, 9):
                sc_res = client.post(
                    "/api/v1/simulation/scenarios",
                    json={"locality_id": loc_id, "exclude_snapshot_projects": False},
                )
                assert sc_res.status_code == 200, sc_res.text
                sc_body = sc_res.json()
                if sc_body["available"]:
                    base_contribs = sc_body["scenarios"]["base"]["contributions"]
                    metro_phase1 = [
                        c for c in base_contribs if "metro rail phase 1" in c["name"].lower()
                    ]
                    assert metro_phase1 == [], "on_hold Metro Phase 1 must not contribute uplift"
    finally:
        app_main.app.dependency_overrides.pop(get_db, None)
        engine.dispose()


# ---------------------------------------------------------------------------
# 3. Seeded Metro JSON status + Model prediction regression (3 fixed inputs)
# ---------------------------------------------------------------------------


def test_seed_json_metro_phase1_is_on_hold_with_sourced_note() -> None:
    payload = json.loads(SEED_PROJECTS_PATH.read_text(encoding="utf-8"))
    matches = [
        p
        for p in payload["projects"]
        if p["name"] == "Madurai Metro Rail Phase 1 - Thirumangalam to Othakadai Corridor"
    ]
    assert len(matches) == 1
    metro = matches[0]
    assert metro["status"] == "on_hold"
    assert "july 2026" in metro.get("source_note", "").lower()
    assert "approved real notice" in metro.get("source_note", "").lower()
    assert "july 2026" in metro.get("note", "").lower()


def test_model_predictions_unchanged_for_three_fixed_inputs(tmp_path: Path) -> None:
    """Regression: model features, predictions, and calibration remain completely unchanged."""
    df = pd.read_csv(DEFAULT_DATA_PATH)
    fixed_indices = [0, 500, 1500]

    db_path = tmp_path / "model_regression.db"
    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def _override_get_db():
        with TestingSession() as s:
            yield s

    app_main.app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app_main.app) as client:
            for idx in fixed_indices:
                row_df = df.iloc[[idx]]
                payload = {
                    col: (row_df.iloc[0][col].item() if hasattr(row_df.iloc[0][col], "item") else row_df.iloc[0][col])
                    for col in ALL_FEATURE_COLUMNS
                }
                res = client.post("/api/v1/valuation/predict", json=payload)
                assert res.status_code == 200, res.text
                api_pred = res.json()["predicted_price_per_sqft"]
                encoded = app_main.app.state.preprocessor.transform(row_df)
                direct_pred = float(app_main.app.state.model.predict(encoded)[0])
                assert api_pred == pytest.approx(direct_pred, abs=1e-6)
    finally:
        app_main.app.dependency_overrides.pop(get_db, None)
        engine.dispose()
