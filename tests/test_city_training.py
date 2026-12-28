import csv
import json
from pathlib import Path
import shutil
import sys

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from city_training.pack import import_pack, read_pack
from city_training.train import active_version, load_model, train_city


@pytest.fixture
def source(tmp_path):
    dest = tmp_path / "source"
    shutil.copytree(ROOT / "examples/fictional_city", dest)
    return dest


def test_dry_run_and_owner_columns_are_rejected_atomically(source, tmp_path):
    output = tmp_path / "output"
    pack, errors = import_pack(source, data_root=output)
    assert not errors and len(pack["parcels"]) == 160
    assert not output.exists()
    path = source / "parcels.csv"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("parcel_key,", "owner_name,parcel_key,", 1), encoding="utf-8")
    _, errors = import_pack(source, apply=True, data_root=output)
    assert errors and not output.exists()


def test_row_errors_do_not_write_partial_pack(source, tmp_path):
    path = source / "parcels.csv"
    with path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.reader(stream))
    rows[3][1] = "Unknown locality"
    rows[7][-1] = "nan"
    with path.open("w", newline="", encoding="utf-8") as stream:
        csv.writer(stream).writerows(rows)
    _, errors = import_pack(source, apply=True, data_root=tmp_path / "out")
    assert any("row 4" in e for e in errors)
    assert any("row 8" in e for e in errors)
    assert not (tmp_path / "out").exists()


def test_duplicates_removed_and_conflicts_rejected(source):
    path = source / "parcels.csv"
    with path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.reader(stream))
    with path.open("a", newline="", encoding="utf-8") as stream:
        csv.writer(stream).writerow(rows[1])
    pack, errors = read_pack(source)
    assert not errors and len(pack["parcels"]) == 160 and pack["duplicates_removed"] == 1
    conflict = rows[1].copy()
    conflict[-1] = "99999"
    with path.open("a", newline="", encoding="utf-8") as stream:
        csv.writer(stream).writerow(conflict)
    assert read_pack(source)[1]


def test_training_refuses_thin_and_protected_cities(source, tmp_path):
    path = source / "parcels.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join(lines[:11]) + "\n", encoding="utf-8")
    data, models = tmp_path / "data", tmp_path / "models"
    assert not import_pack(source, apply=True, data_root=data)[1]
    with pytest.raises(ValueError, match="120 distinct"):
        train_city("sundara_demo", "1.0.0", data_root=data, model_root=models)
    with pytest.raises(ValueError, match="protected"):
        train_city("madurai", "1.0.0", data_root=data, model_root=models)
    assert not models.exists()


def test_model_cache_evicts_least_recently_used(tmp_path, monkeypatch):
    import city_training.train as training
    loaded = []
    monkeypatch.setattr(training.joblib, "load", lambda path: loaded.append(path) or object())
    for version in ("1.0.0", "1.0.1", "1.0.2", "1.0.3"):
        directory = tmp_path / "city_a" / version
        directory.mkdir(parents=True)
        (directory / "report.json").write_text(json.dumps({"city_id": "city_a", "version": version}))
    training.load_model.cache_clear()
    try:
        for version in ("1.0.0", "1.0.1", "1.0.2", "1.0.3", "1.0.0"):
            training.load_model("city_a", version, tmp_path)
        assert len(loaded) == 5
        assert training.load_model.cache_info().currsize == 3
    finally:
        training.load_model.cache_clear()


def test_training_preserves_madurai_artifacts(source, tmp_path):
    data, models = tmp_path / "data", tmp_path / "models"
    madurai = models / "madurai"
    madurai.mkdir(parents=True)
    sentinel = madurai / "model.joblib"
    sentinel.write_bytes(b"deployed model sentinel")
    assert not import_pack(source, apply=True, data_root=data)[1]
    train_city("sundara_demo", "1.0.0", activate=True, data_root=data, model_root=models)
    assert sentinel.read_bytes() == b"deployed model sentinel"


def test_duplicate_parcels_cannot_cross_training_and_evaluation(source, tmp_path, monkeypatch):
    from sklearn.pipeline import Pipeline

    path = source / "parcels.csv"
    with path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.reader(stream))
    with path.open("a", newline="", encoding="utf-8") as stream:
        csv.writer(stream).writerow(rows[1])
    data, models = tmp_path / "data", tmp_path / "models"
    pack, errors = import_pack(source, apply=True, data_root=data)
    assert not errors and pack["duplicates_removed"] == 1
    fitted, predicted = [], []
    original_fit, original_predict = Pipeline.fit, Pipeline.predict
    def capture_fit(self, X, y, **kwargs):
        fitted.append(set(X.index))
        return original_fit(self, X, y, **kwargs)
    def capture_predict(self, X, **kwargs):
        predicted.append(set(X.index))
        return original_predict(self, X, **kwargs)
    monkeypatch.setattr(Pipeline, "fit", capture_fit)
    monkeypatch.setattr(Pipeline, "predict", capture_predict)
    train_city("sundara_demo", "1.0.0", data_root=data, model_root=models)
    assert len(fitted) == 1 and len(predicted) == 3
    assert all(fitted[0].isdisjoint(group) for group in predicted)
    assert sum(map(len, [fitted[0], *predicted])) == 160


def test_city_training_api_and_isolation(source, tmp_path, monkeypatch):
    import city_training.pack as pack_module
    import city_training.train as train_module
    import city_packs.scope as scope
    import app.api.routers.city_model as router
    from app.main import create_app

    data, models = tmp_path / "data", tmp_path / "models"
    assert not import_pack(source, apply=True, data_root=data)[1]
    report = train_city("sundara_demo", "1.0.0", activate=True, data_root=data, model_root=models)
    assert report["counts"] == dict(train=90, calibration=19, test=19, held_out_locality=32, total=160)
    assert report["test"]["sample_count"] == 19 and report["held_out"]["sample_count"] == 32
    assert 0 <= report["held_out"]["interval_80_coverage"] <= 1
    assert active_version("sundara_demo", models) == "1.0.0"
    with pytest.raises(ValueError, match="immutable"):
        train_city("sundara_demo", "1.0.0", data_root=data, model_root=models)
    original_imported = pack_module.imported_cities
    monkeypatch.setattr(pack_module, "imported_cities", lambda: original_imported(data))
    monkeypatch.setattr(router, "active_version", lambda city: active_version(city, models))
    monkeypatch.setattr(router, "load_model", lambda city, version: load_model(city, version, models))
    monkeypatch.setenv("MLI_DEV_CITIES", "1")
    scope.available_cities.cache_clear()
    try:
        client = TestClient(create_app())
        info = client.get("/api/v1/city-model?city=sundara_demo").json()
        assert info["available"] and info["data_basis"] == "synthetic"
        localities = client.get("/api/v1/localities?city=sundara_demo").json()["localities"]
        assert len(localities) == 5
        loc = localities[0]
        payload = dict(locality_id=loc["locality_id"], latitude=loc["latitude"],
            longitude=loc["longitude"], area_sqft=1500, road_width_ft=30, land_type="residential")
        result = client.post("/api/v1/city-model/valuation?city=sundara_demo", json=payload)
        assert result.status_code == 200 and result.json()["price_per_sqft"] > 0
        assert client.post("/api/v1/city-model/valuation?city=sundara_demo",
                           json={**payload, "locality_id": 1}).status_code == 404
        assert client.post("/api/v1/city-model/valuation?city=madurai", json=payload).status_code == 404
        assert client.get("/api/v1/city-model?city=test_city").json()["available"] is False
    finally:
        scope.available_cities.cache_clear()
        train_module.load_model.cache_clear()
