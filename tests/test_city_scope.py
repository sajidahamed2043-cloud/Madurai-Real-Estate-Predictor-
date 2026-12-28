import shutil
import sqlite3
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from city_packs.scope import available_cities, city_context
from app.models.locality import Locality
from scripts.city_scope_migration import migrate


def test_migration_roundtrip_and_loss_guard(tmp_path):
    source = Path(__file__).resolve().parents[1] / "dev.db"
    copy = tmp_path / "copy.db"
    shutil.copy2(source, copy)
    migrate(copy, "upgrade")
    with sqlite3.connect(copy) as db:
        original = db.execute("SELECT id, name FROM localities ORDER BY id").fetchall()
        assert original
        assert db.execute("SELECT count(*) FROM localities WHERE city_id != 'madurai'").fetchone()[0] == 0
        db.execute("INSERT INTO localities (name, latitude, longitude, zone_type, city_id) VALUES (?,11,77,'core','test_city')", (original[0][1],))
    with pytest.raises(ValueError, match="Rollback would lose"):
        migrate(copy, "downgrade")
    with sqlite3.connect(copy) as db:
        db.execute("DELETE FROM localities WHERE city_id='test_city'")
    migrate(copy, "downgrade")
    with sqlite3.connect(copy) as db:
        assert db.execute("SELECT id, name FROM localities ORDER BY id").fetchall() == original
        assert "city_id" not in [r[1] for r in db.execute("PRAGMA table_info(localities)")]


def test_same_name_isolated_by_city():
    engine = create_engine("sqlite://")
    Locality.__table__.create(engine)
    with Session(engine) as db:
        db.add(Locality(name="Anna Nagar", latitude=9, longitude=78, zone_type="core"))
        db.commit()
        token = city_context.set("test_city")
        try:
            db.add(Locality(name="Anna Nagar", latitude=11, longitude=77, zone_type="core"))
            db.commit()
            assert [r.city_id for r in db.scalars(select(Locality))] == ["test_city"]
        finally:
            city_context.reset(token)
    with Session(engine) as db:
        assert [r.city_id for r in db.scalars(select(Locality))] == ["madurai"]
    engine.dispose()


def test_test_city_is_opt_in_and_cannot_use_madurai_services(monkeypatch):
    from app.main import create_app
    monkeypatch.delenv("MLI_DEV_CITIES", raising=False)
    available_cities.cache_clear()
    client = TestClient(create_app())
    assert client.get("/api/v1/localities?city=test_city").status_code == 404
    monkeypatch.setenv("MLI_DEV_CITIES", "1")
    available_cities.cache_clear()
    try:
        cities = client.get("/api/v1/cities").json()["cities"]
        assert cities[1]["test_data"] is True
        rows = client.get("/api/v1/localities?city=test_city").json()["localities"]
        assert rows[0]["locality_name"] == "Anna Nagar"
        assert rows[0]["avg_price_per_sqft"] is None
        assert client.get("/api/v1/localities/1/context?city=test_city").status_code == 404
        assert client.get("/api/v1/localities/101/context?city=madurai").status_code == 404
        for path in ("/valuation/predict", "/valuation/compare", "/valuation/budget-finder"):
            assert client.post("/api/v1" + path + "?city=test_city", json={}).status_code == 503
        assert client.get("/api/v1/plan/rules?city=test_city").status_code == 503
        assert client.post("/api/v1/valuation/acquisition-cost?city=test_city", json={}).status_code == 503
    finally:
        available_cities.cache_clear()
