"""Strict, all-or-nothing city training pack validation and import."""
import csv
from datetime import date
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import tempfile
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = Path(os.environ.get("MLI_CITY_DATA_ROOT", ROOT / "city_data")).resolve()
MODEL_ROOT = Path(os.environ.get("MLI_MODEL_ROOT", ROOT / "models_store")).resolve()
LOCAL_FIELDS = ("locality", "latitude", "longitude", "zone_type")
PARCEL_FIELDS = ("parcel_key", "locality", "latitude", "longitude", "area_sqft",
                 "road_width_ft", "land_type", "price_per_sqft")
ZONES = {"core", "developed", "developing", "peripheral"}
LAND = {"residential", "commercial", "agricultural"}
CITY_RE = re.compile(r"[a-z][a-z0-9_]{1,47}")
VERSION_RE = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
MIN_PARCELS = 120
MIN_LOCALITIES = 4
MIN_PER_LOCALITY = 20


def locality_id(city, name):
    digest = hashlib.sha256((city + ":" + name.casefold()).encode()).digest()
    return 1_000_000 + int.from_bytes(digest[:4], "big") % 1_000_000_000


def read_pack(source):
    """Return validated rows or a list of row-numbered errors without input values."""
    source = Path(source)
    errors = []
    try:
        manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None, ["manifest.json: missing or invalid JSON"]
    required = {"city_id", "name", "data_basis", "as_of_date", "source"}
    if not isinstance(manifest, dict) or set(manifest) != required:
        return None, ["manifest.json: expected city_id, name, data_basis, as_of_date, source only"]
    city = manifest["city_id"]
    if not isinstance(city, str) or not CITY_RE.fullmatch(city) or city in {"madurai", "test_city"}:
        errors.append("manifest.json: invalid or reserved city_id")
    if manifest["data_basis"] not in ("synthetic", "real", "unverified"):
        errors.append("manifest.json: invalid data_basis")
    for field in ("name", "source"):
        if not isinstance(manifest[field], str) or not manifest[field].strip() or len(manifest[field]) > 120:
            errors.append(f"manifest.json: invalid {field}")
    if not isinstance(manifest["source"], str) or not re.fullmatch(r"[a-z0-9_:-]{1,120}", manifest["source"]):
        errors.append("manifest.json: source must be a non-personal lowercase reference ID")
    try:
        date.fromisoformat(manifest["as_of_date"])
    except (TypeError, ValueError):
        errors.append("manifest.json: as_of_date must be ISO date")
    if errors:
        return None, errors

    def rows(filename, fields):
        try:
            with (source / filename).open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream)
                if reader.fieldnames != list(fields):
                    errors.append(f"{filename}: headers must exactly match the template; extra fields are forbidden")
                    return []
                result = list(enumerate(reader, 2))
                for n, row in result:
                    if None in row or any(value is None for value in row.values()):
                        errors.append(f"{filename} row {n}: incorrect column count")
                return result
        except (OSError, UnicodeError, csv.Error):
            errors.append(f"{filename}: cannot read CSV")
            return []

    def number(row, field, low, high):
        value = float(row[field])
        if not math.isfinite(value) or not low <= value <= high:
            raise ValueError()
        return value

    localities = {}
    for n, row in rows("localities.csv", LOCAL_FIELDS):
        try:
            name = row["locality"].strip()
            if not name or len(name) > 120 or row["zone_type"] not in ZONES or name.casefold() in localities:
                raise ValueError()
            lat = number(row, "latitude", -90, 90)
            lon = number(row, "longitude", -180, 180)
            localities[name.casefold()] = dict(name=name, latitude=lat, longitude=lon,
                zone_type=row["zone_type"], locality_id=locality_id(city, name))
        except (ValueError, TypeError, AttributeError, KeyError):
            errors.append(f"localities.csv row {n}: invalid or duplicate locality")
    if len({r["locality_id"] for r in localities.values()}) != len(localities):
        errors.append("localities.csv: generated ID collision")

    parcels = []
    keys = {}
    fingerprints = {}
    duplicates = 0
    for n, row in rows("parcels.csv", PARCEL_FIELDS):
        try:
            key = row["parcel_key"]
            loc = localities[row["locality"].strip().casefold()]
            if not re.fullmatch(r"[a-f0-9]{8,64}", key) or row["land_type"] not in LAND:
                raise ValueError()
            clean = dict(parcel_key=key, locality=loc["name"], locality_id=loc["locality_id"],
                zone_type=loc["zone_type"], latitude=number(row, "latitude", -90, 90),
                longitude=number(row, "longitude", -180, 180),
                area_sqft=number(row, "area_sqft", 0.000001, 1e12),
                road_width_ft=number(row, "road_width_ft", 0.000001, 1e6),
                land_type=row["land_type"], price_per_sqft=number(row, "price_per_sqft", 0.000001, 1e12))
            fingerprint = tuple(clean[k] for k in ("latitude", "longitude", "area_sqft", "road_width_ft", "land_type"))
            comparable = (fingerprint, clean["price_per_sqft"])
            if key in keys and keys[key] != comparable:
                raise ValueError()
            if fingerprint in fingerprints and fingerprints[fingerprint] != clean["price_per_sqft"]:
                raise ValueError()
            duplicate = key in keys or fingerprint in fingerprints
            keys[key] = comparable
            fingerprints[fingerprint] = clean["price_per_sqft"]
            if duplicate:
                duplicates += 1
                continue
            parcels.append(clean)
        except (ValueError, TypeError, AttributeError, KeyError):
            errors.append(f"parcels.csv row {n}: invalid fields, locality, or conflicting duplicate")
    if not localities:
        errors.append("localities.csv: at least one locality required")
    if not parcels:
        errors.append("parcels.csv: at least one valid parcel required")
    if errors:
        return None, errors
    return dict(manifest=manifest, localities=list(localities.values()), parcels=parcels,
                duplicates_removed=duplicates), []


def import_pack(source, *, apply=False, data_root=DATA_ROOT):
    pack, errors = read_pack(source)
    if errors or not apply:
        return pack, errors
    city = pack["manifest"]["city_id"]
    root = Path(data_root)
    existing_ids = {r.locality_id for p in imported_cities(root).values() for r in p.localities}
    if existing_ids.intersection(r["locality_id"] for r in pack["localities"]):
        return None, ["Locality ID collision with an imported city."]
    destination = root / city
    if destination.exists():
        return None, ["City already imported; choose a new city ID or review the existing import."]
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root, prefix=".import-") as temp:
        stage = Path(temp) / city
        stage.mkdir()
        (stage / "pack.json").write_text(json.dumps(pack, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        # Only the validated, allowlisted representation is persisted.
        stage.rename(destination)
    return pack, []


def imported_cities(data_root=DATA_ROOT):
    result = {}
    root = Path(data_root)
    if not root.exists():
        return result
    for path in sorted(root.glob("*/pack.json")):
        pack = json.loads(path.read_text(encoding="utf-8"))
        manifest = pack["manifest"]
        if not CITY_RE.fullmatch(manifest["city_id"]) or manifest["city_id"] != path.parent.name:
            raise ValueError("Invalid imported city directory.")
        locs = [SimpleNamespace(**r) for r in pack["localities"]]
        center = (sum(r.latitude for r in locs) / len(locs), sum(r.longitude for r in locs) / len(locs))
        result[manifest["city_id"]] = SimpleNamespace(
            manifest=SimpleNamespace(city_id=manifest["city_id"], display_name=manifest["name"],
                data_origin=manifest["data_basis"], map_center=center), localities=locs)
    return result
