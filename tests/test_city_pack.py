"""C1 pack validation, compatibility exports and exact pre-refactor responses."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import shutil
import sys

import pytest
from fastapi.testclient import TestClient

from city_packs.loader import DEFAULT_PACK, load_aliases, load_city_pack, madurai_pack

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
TINY = ROOT / "tests/fixtures/city_pack/tiny"


def rewrite(directory, name, edit):
    path = directory / (name + ".json")
    raw = json.loads(path.read_text(encoding="utf-8"))
    edit(raw)
    path.write_text(json.dumps(raw, ensure_ascii=False) + "\n", encoding="utf-8")
    if name != "manifest":
        manifest = directory / "manifest.json"
        raw = json.loads(manifest.read_text())
        raw["sha256"][name] = hashlib.sha256(path.read_bytes()).hexdigest()
        manifest.write_text(json.dumps(raw), encoding="utf-8")


def test_tiny_pack_has_two_localities_and_non_positional_ids():
    pack = load_city_pack(TINY)
    assert [r.locality_id for r in pack.localities] == [7, 42]
    assert list(pack.alias_map()) == ["Fixture North", "Fixture South"]
    assert len(pack.frontend()["localities"]) == 2
    assert pack.frontend()["map_center"] == [11.0, 77.0]
    assert len(pack.landmark_points("hospital")) == 1
    assert pack.projects == []


@pytest.mark.parametrize(("file", "edit"), [
    ("manifest", lambda r: r.update(schema_version=2)),
    ("manifest", lambda r: r.update(extra="unexpected")),
    ("manifest", lambda r: r.update(city_id="../escape")),
    ("manifest", lambda r: r.update(map_center=[90.0, 180.0])),
    ("manifest", lambda r: r["coverage_bbox"].update(lat_max=0.0)),
    ("manifest", lambda r: r["files"].update(localities="../outside.json")),
    ("manifest", lambda r: r["files"].update(localities="aliases.json")),
    ("localities", lambda r: r[1].update(locality_id=7)),
    ("localities", lambda r: r[1].update(name="Fixture North")),
    ("localities", lambda r: r[0].update(latitude="11.1")),
    ("localities", lambda r: r[0].update(coords_verified="false")),
    ("localities", lambda r: r[0].update(name="  ")),
    ("localities", lambda r: r[0].update(latitude=91)),
    ("localities", lambda r: r[0].update(latitude=13)),
    ("localities", lambda r: r[0].update(base_price_sqft=0)),
    ("localities", lambda r: r[0].update(base_price_sqft=999)),
    ("localities", lambda r: r[0].update(zone_type="unknown")),
    ("localities", lambda r: r[0].update(owner_name="Rejected field")),
    ("aliases", lambda r: r["localities"].update(Unknown=[])),
    ("aliases", lambda r: r["localities"]["Fixture South"].append("North Fixture")),
    ("landmarks", lambda r: r.update(hospital=[])),
    ("landmarks", lambda r: r["city_centre"].append(r["city_centre"][0])),
    ("jurisdiction", lambda r: r.update(config_path="../outside.yaml")),
    ("jurisdiction", lambda r: r.update(verified=True)),
])
def test_invalid_pack_is_rejected(tmp_path, file, edit):
    shutil.copytree(TINY, tmp_path, dirs_exist_ok=True)
    rewrite(tmp_path, file, edit)
    with pytest.raises(ValueError):
        load_city_pack(tmp_path)


@pytest.mark.parametrize("change", ["unknown-field", "duplicate", "history", "route", "verified", "outside-route"])
def test_project_validation(tmp_path, change):
    shutil.copytree(DEFAULT_PACK, tmp_path, dirs_exist_ok=True)
    def edit(rows):
        if change == "unknown-field": rows[0]["unexpected"] = True
        if change == "duplicate": rows.append(copy.deepcopy(rows[0]))
        if change == "history": rows[0]["stage_history"].reverse()
        if change == "route": rows[1]["route_points"][0]["seq"] = 2
        if change == "verified": rows[0]["is_verified"] = True
        if change == "outside-route": rows[1]["route_points"][0]["latitude"] = 50.0
    rewrite(tmp_path, "projects", edit)
    with pytest.raises(ValueError):
        load_city_pack(tmp_path)


def test_integrity_duplicate_json_keys_and_nonfinite_numbers(tmp_path):
    shutil.copytree(TINY, tmp_path, dirs_exist_ok=True)
    (tmp_path / "localities.json").write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256"):
        load_city_pack(tmp_path)
    manifest = tmp_path / "manifest.json"
    manifest.write_text('{"city_id":"one","city_id":"two"}', encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate JSON key"):
        load_city_pack(tmp_path)
    manifest.write_text('{"x":NaN}', encoding="utf-8")
    with pytest.raises(ValueError, match="Non-finite"):
        load_city_pack(tmp_path)


def test_legacy_exports_and_alias_readers_share_pack():
    from ml.data_generation.localities import MADURAI_LOCALITIES
    from ml.data_generation.projects import MADURAI_INFRASTRUCTURE_PROJECTS
    from app.services.landmark_names import verify_landmark_alignment
    from backend.documents.fields import load_locality_aliases as document_aliases
    from backend.infrastructure.extractor import load_locality_aliases as notice_aliases
    pack = madurai_pack()
    assert MADURAI_LOCALITIES == pack.legacy_localities()
    assert MADURAI_INFRASTRUCTURE_PROJECTS == [r.model_dump() for r in pack.projects]
    path = ROOT / "backend/infrastructure/locality_aliases.yaml"
    assert document_aliases() == notice_aliases(path) == load_aliases(path) == pack.alias_map()
    verify_landmark_alignment()


def test_exact_golden_responses_on_temporary_database_copy():
    # tests/conftest.py has already copied dev.db and installed a connection guard.
    from app.main import create_app
    from scripts.city_pack_golden import GOLDEN, canonical, collect
    with TestClient(create_app()) as client:
        actual = collect(client)
    expected = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert len(actual) == len(expected) == 15
    for response, golden in zip(actual, expected):
        assert canonical(response) == canonical(golden), response["label"]
