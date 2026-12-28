import os
import shutil
import sqlite3
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from city_packs.scope import available_cities, city_context
from app.models.locality import Locality
from scripts.city_scope_migration import migrate


def copy_legacy_database(destination):
    source = Path(os.environ.get("MLI_TEST_DB_SOURCE", Path(__file__).resolve().parents[1] / "dev.db"))
    shutil.copy2(source, destination)
    # The current root baseline is migrated. Reverse only the temporary copy
    # to exercise the upgrade and unmigrated-startup paths.
    with sqlite3.connect(destination) as db:
        migrated = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='city_scope_revision'").fetchone()
    if migrated:
        migrate(destination, "downgrade")


def snapshot_tables(path, columns=None):
    with sqlite3.connect(path) as db:
        if columns is None:
            tables = [r[0] for r in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )]
            columns = {
                table: [r[1] for r in db.execute(f'PRAGMA table_info("{table}")')]
                for table in tables
            }
        data = {}
        for table, names in columns.items():
            fields = ", ".join(f'"{name}"' for name in names)
            data[table] = sorted(db.execute(f'SELECT {fields} FROM "{table}"').fetchall(), key=repr)
        return columns, data


def test_migration_preserves_every_existing_value(tmp_path):
    copy = tmp_path / "roundtrip.db"
    copy_legacy_database(copy)
    columns, before = snapshot_tables(copy)
    migrate(copy, "upgrade")
    assert snapshot_tables(copy, columns)[1] == before
    migrate(copy, "downgrade")
    assert snapshot_tables(copy, columns)[1] == before
    assert snapshot_tables(copy)[0] == columns


def test_unmigrated_database_stops_startup_with_command(tmp_path):
    from app.main import create_app
    copy = tmp_path / "unmigrated.db"
    copy_legacy_database(copy)
    before = copy.read_bytes()
    engine = create_engine(f"sqlite:///{copy.as_posix()}")
    app = create_app()
    app.state.schema_engine = engine
    try:
        with pytest.raises(RuntimeError, match="City scope database migration required") as error:
            with TestClient(app):
                pass
        assert "scripts/city_scope_migration.py" in str(error.value)
        assert "upgrade --allow-root" in str(error.value)
        assert copy.read_bytes() == before
        migrate(copy, "upgrade")
        from app.db.schema_check import check_city_schema
        check_city_schema(engine)
    finally:
        engine.dispose()


@pytest.fixture
def city_client(monkeypatch):
    import app.db.session as session_module
    from app.main import create_app
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Locality.__table__.create(engine)
    with engine.begin() as connection:
        connection.execute(Locality.__table__.insert(), [
            dict(id=1, name="Anna Nagar", latitude=9, longitude=78, zone_type="core", city_id="madurai"),
            dict(id=90001, name="Foreign Only", latitude=11, longitude=77, zone_type="core", city_id="test_city"),
            dict(id=90002, name="Anna Nagar", latitude=11, longitude=77, zone_type="core", city_id="test_city"),
        ])
    monkeypatch.setattr(session_module, "engine", engine)
    monkeypatch.setenv("MLI_DEV_CITIES", "1")
    available_cities.cache_clear()
    try:
        yield TestClient(create_app())
    finally:
        available_cities.cache_clear()
        engine.dispose()


@pytest.mark.parametrize(("method", "path", "payload"), [
    ("GET", "/localities/90001/context", None),
    ("GET", "/localities/90001/brief", None),
    ("GET", "/guideline-values?locality_id=90001", None),
    ("GET", "/infrastructure/notices?locality_id=90001", None),
    ("GET", "/infrastructure/projects?locality_id=90001", None),
    ("POST", "/valuation/compare", {"plot_a": {"locality_id": 90001}}),
    ("POST", "/simulation/scenarios", {"locality_id": 90001}),
    ("POST", "/simulation/infra-uplift", {"locality_id": 90001}),
    ("POST", "/documents/1/screen", {"locality_id": 90001}),
    ("POST", "/documents/1/review", {"confirmed_locality_id": 90001}),
    ("POST", "/guideline-values", {"locality_id": 90001}),
    ("POST", "/infrastructure/notices", {"locality_id": 90001}),
    ("PATCH", "/infrastructure/notices/1", {"locality": "Foreign Only"}),
    ("POST", "/valuation/predict", {"locality_name": "Foreign Only"}),
    ("POST", "/valuation/fair-price", {"locality_name": "Foreign Only"}),
    ("POST", "/valuation/sensitivity", {"locality_name": "Foreign Only"}),
])
def test_foreign_locality_rejected_before_endpoint(city_client, method, path, payload):
    response = city_client.request(method, "/api/v1" + path, **({"json": payload} if payload else {}))
    assert response.status_code == 404
    assert response.json()["detail"] == "Locality not found in this city."


def test_shared_name_is_not_treated_as_foreign(city_client):
    from city_packs.scope import foreign_locality_exists
    assert not foreign_locality_exists(set(), {"anna nagar"}, "madurai")
    assert not foreign_locality_exists(set(), {"anna nagar"}, "test_city")
    assert foreign_locality_exists({90002}, set(), "madurai")


@pytest.mark.parametrize(("path", "message"), [
    ("/valuation/predict", "Model unavailable"),
    ("/valuation/fair-price", "Model unavailable"),
    ("/valuation/pin", "Model unavailable"),
    ("/valuation/budget-finder", "Model unavailable"),
    ("/simulation/scenarios", "Model unavailable"),
    ("/valuation/acquisition-cost", "Tax rules unavailable"),
    ("/plan/envelope", "Building rules unavailable"),
])
def test_missing_city_artifacts_never_fall_back(city_client, path, message):
    response = city_client.post("/api/v1" + path + "?city=test_city", json={})
    assert response.status_code == 503
    assert message in response.json()["detail"]


def test_migration_roundtrip_and_loss_guard(tmp_path):
    copy = tmp_path / "copy.db"
    copy_legacy_database(copy)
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
