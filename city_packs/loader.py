"""Strict shared loader used by Python consumers and the Vite build adapter.

No database access, training, network calls or silent data repair.
"""
from __future__ import annotations

import argparse
import hashlib
from datetime import date
from functools import lru_cache
import json
from pathlib import Path
import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PACK = Path(__file__).resolve().parent / "madurai"
Text = Annotated[str, Field(min_length=1)]
Positive = Annotated[float, Field(gt=0)]
Nonnegative = Annotated[float, Field(ge=0)]
Zone = Literal["core", "developed", "developing", "peripheral"]
Stage = Literal["proposed", "approved", "under_construction", "completed", "on_hold", "cancelled"]
Origin = Literal["assumed", "verified", "unverified"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    @field_validator("*", mode="after")
    @classmethod
    def reject_blank_strings(cls, value):
        if isinstance(value, str) and not value.strip():
            raise ValueError("Blank strings are not valid pack values")
        return value


class Coordinates(Strict):
    latitude: Annotated[float, Field(ge=-90, le=90)]
    longitude: Annotated[float, Field(ge=-180, le=180)]


class Bounds(Strict):
    lat_min: float
    lat_max: float
    lng_min: float
    lng_max: float

    @model_validator(mode="after")
    def valid_bounds(self):
        if not (-90 <= self.lat_min < self.lat_max <= 90 and -180 <= self.lng_min < self.lng_max <= 180):
            raise ValueError("Invalid coverage bounds")
        return self


class PackFiles(Strict):
    localities: Text
    aliases: Text
    landmarks: Text
    projects: Text
    curated_projects: Text
    jurisdiction: Text


class Manifest(Strict):
    schema_version: Literal[1]
    city_id: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]*$")]
    display_name: Text
    pack_version: Annotated[str, Field(pattern=r"^\d+\.\d+\.\d+$")]
    country: Literal["IN"]
    currency: Literal["INR"]
    coordinate_system: Literal["EPSG:4326"]
    data_origin: Literal["synthetic", "real", "mixed", "unverified"]
    map_center: tuple[float, float]
    coverage_bbox: Bounds
    snapshot_date: date
    provenance_policy: Literal["include_assumed", "verified_only"]
    files: PackFiles
    sha256: PackFiles


class Locality(Coordinates):
    locality_id: Annotated[int, Field(gt=0)]
    name: Text
    zone_type: Zone
    coords_verified: bool
    base_price_per_sqft: Positive
    base_price_sqft: Positive

    @model_validator(mode="after")
    def same_legacy_price(self):
        if self.base_price_per_sqft != self.base_price_sqft:
            raise ValueError("Legacy base-price aliases disagree")
        return self


class Localities(Strict):
    rows: list[Locality] = Field(min_length=1)


class Aliases(Strict):
    localities: dict[Text, list[Text]]


class Landmark(Coordinates):
    name: Text


class Landmarks(Strict):
    city_centre: list[Landmark] = Field(min_length=1, max_length=1)
    bus_stand: list[Landmark] = Field(min_length=1)
    railway: list[Landmark] = Field(min_length=1)
    commercial_hub: list[Landmark] = Field(min_length=1)
    hospital: list[Landmark] = Field(min_length=1)
    school: list[Landmark] = Field(min_length=1)
    main_road: list[Landmark] = Field(min_length=1)


class RoutePoint(Coordinates):
    seq: Annotated[int, Field(gt=0)]


class StageHistory(Strict):
    stage: Stage
    effective_from: date
    provenance_status: Origin
    notes: Text


class Project(Coordinates):
    name: Text
    project_type: Literal["airport", "bus_terminus", "civic", "highway", "hospital", "industrial_corridor", "it_park", "metro", "ring_road"]
    status: Stage
    announced_date: date
    approval_date: date | None
    construction_start_date: date | None
    expected_completion_date: date
    completed_date: date | None
    impact_radius_km: Positive
    impact_strength: Annotated[float, Field(ge=0, le=1)]
    source_name: Text
    source_url: str | None
    is_verified: bool
    is_synthetic: bool
    provenance_status: Origin
    route_points: list[RoutePoint]
    stage_history: list[StageHistory] = Field(min_length=1)

    @model_validator(mode="after")
    def coherent(self):
        dates = [s.effective_from for s in self.stage_history]
        if dates != sorted(dates) or len(dates) != len(set(dates)):
            raise ValueError("Project history must have unique ordered dates")
        if dates[0] != self.announced_date:
            raise ValueError("Project history must start at announcement")
        actual = [d for d in (self.announced_date, self.approval_date, self.construction_start_date, self.completed_date) if d]
        if actual != sorted(actual):
            raise ValueError("Project milestones are out of order")
        seq = [p.seq for p in self.route_points]
        if seq != list(range(1, len(seq) + 1)):
            raise ValueError("Route sequence must be contiguous and ordered")
        if self.is_verified and (self.is_synthetic or self.provenance_status != "verified" or not self.source_url):
            raise ValueError("Verified project needs evidence and cannot be synthetic")
        return self


class Projects(Strict):
    rows: list[Project]


class CuratedProject(Coordinates):
    name: Text
    project_type: Literal["road", "bridge_or_flyover", "metro_or_rail", "bus_terminal", "airport", "industrial_or_it", "hospital", "education", "water_or_drainage", "other", "ring_road", "it_park", "school", "master_plan_change"]
    description: Text
    source_authority: Text
    source_url: str | None
    status: Stage
    announced_date: date
    expected_completion_date: date | None
    estimated_cost_crores: Nonnegative | None
    is_seeded: bool
    verified: bool
    source_note: str | None = None
    note: str | None = None

    @model_validator(mode="after")
    def coherent(self):
        if self.expected_completion_date and self.expected_completion_date < self.announced_date:
            raise ValueError("Expected completion precedes announcement")
        if self.verified and (self.is_seeded or not self.source_url):
            raise ValueError("Verified project requires non-seed evidence")
        return self


class CuratedProjects(Strict):
    disclaimer: Text = Field(alias="_disclaimer")
    projects: list[CuratedProject]


class Jurisdiction(Strict):
    country: Literal["IN"]
    state: Text
    authority: Text
    config_path: Text
    acquisition_section: Literal["acquisition_costs"]
    building_section: Literal["plan_rules"]
    verified: Literal[False]
    note: Text


class CityPack(Strict):
    manifest: Manifest
    localities: list[Locality]
    aliases: Aliases
    landmarks: Landmarks
    projects: list[Project]
    curated_projects: CuratedProjects
    jurisdiction: Jurisdiction

    def legacy_localities(self):
        return [r.model_dump(exclude={"locality_id"}) for r in self.localities]

    def alias_map(self):
        return {name: list(dict.fromkeys([name, *items])) for name, items in self.aliases.localities.items()}

    def frontend(self):
        return {"localities": [r.model_dump(include={"name", "latitude", "longitude", "zone_type"}) for r in self.localities],
                "map_center": list(self.manifest.map_center)}

    def landmark_points(self, category):
        return [(r.latitude, r.longitude) for r in getattr(self.landmarks, category)]


def _json(path: Path):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError(f"Duplicate JSON key {key!r} in {path.name}")
            result[key] = value
        return result
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=pairs,
                      parse_constant=lambda value: (_ for _ in ()).throw(ValueError(f"Non-finite number {value}")))


def _validate(cls, value):
    # JSON mode preserves strict numeric/bool types while accepting ISO dates and arrays.
    return cls.model_validate_json(json.dumps(value, allow_nan=False))


def _inside(directory: Path, relative: str):
    path = (directory / relative).resolve()
    if Path(relative).is_absolute() or not path.is_relative_to(directory.resolve()):
        raise ValueError("Pack paths must stay inside their directory")
    return path


def load_city_pack(directory: str | Path = DEFAULT_PACK) -> CityPack:
    """Validate every file and cross-reference. No dependency on locality count."""
    directory = Path(directory)
    manifest = _validate(Manifest, _json(directory / "manifest.json"))
    names = manifest.files.model_dump()
    if len(set(names.values())) != len(names):
        raise ValueError("Pack files must be distinct")
    raw = {}
    for key, filename in names.items():
        path = _inside(directory, filename)
        digest = getattr(manifest.sha256, key)
        if not re.fullmatch(r"[a-f0-9]{64}", digest) or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"SHA-256 mismatch for {key}")
        raw[key] = _json(path)
    localities = _validate(Localities, {"rows": raw["localities"]}).rows
    pack = CityPack(manifest=manifest, localities=localities,
                    aliases=_validate(Aliases, raw["aliases"]), landmarks=_validate(Landmarks, raw["landmarks"]),
                    projects=_validate(Projects, {"rows": raw["projects"]}).rows,
                    curated_projects=_validate(CuratedProjects, raw["curated_projects"]),
                    jurisdiction=_validate(Jurisdiction, raw["jurisdiction"]))
    for values, label in (([r.locality_id for r in localities], "locality IDs"),
                          ([r.name.casefold() for r in localities], "locality names"),
                          ([r.name.casefold() for r in pack.projects], "project names"),
                          ([r.name.casefold() for r in pack.curated_projects.projects], "curated project names")):
        if len(values) != len(set(values)):
            raise ValueError(f"Duplicate {label}")
    if set(pack.aliases.localities) != {r.name for r in localities}:
        raise ValueError("Alias canonical names must exactly match locality names")
    seen = {}
    for name, aliases in pack.alias_map().items():
        for alias in aliases:
            key = re.sub(r"[^\w]", "", alias.casefold())
            if not key or (key in seen and seen[key] != name):
                raise ValueError("Empty or ambiguous locality alias")
            seen[key] = name
    b = manifest.coverage_bbox
    coordinates = [*localities, *pack.projects, *pack.curated_projects.projects,
                   *(point for project in pack.projects for point in project.route_points),
                   *(p for rows in pack.landmarks.model_dump().values() for p in rows)]
    for point in coordinates:
        lat, lon = (point["latitude"], point["longitude"]) if isinstance(point, dict) else (point.latitude, point.longitude)
        if not (b.lat_min <= lat <= b.lat_max and b.lng_min <= lon <= b.lng_max):
            raise ValueError("Reference coordinate outside pack bounds")
    lat, lon = manifest.map_center
    if not (b.lat_min <= lat <= b.lat_max and b.lng_min <= lon <= b.lng_max):
        raise ValueError("Map centre outside pack bounds")
    config_path = _inside(ROOT, pack.jurisdiction.config_path)
    import yaml
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    for section in (pack.jurisdiction.acquisition_section, pack.jurisdiction.building_section):
        if not isinstance(config.get(section), dict):
            raise ValueError(f"Missing jurisdiction configuration section {section}")
    return pack


@lru_cache(maxsize=1)
def madurai_pack() -> CityPack:
    """C1 compatibility selection. Multi-city request routing is a later phase."""
    return load_city_pack()


def load_aliases(path: str | Path | None = None):
    """One alias reader, including existing custom YAML input compatibility."""
    if path is None:
        return madurai_pack().alias_map()
    path = Path(path)
    import yaml
    raw = _json(path) if path.suffix == ".json" else yaml.safe_load(path.read_text(encoding="utf-8"))
    if raw == {"city_pack": "madurai"}:
        return madurai_pack().alias_map()
    aliases = _validate(Aliases, raw)
    return {name: list(dict.fromkeys([name, *items])) for name, items in aliases.localities.items()}


def read_curated_seed(path: str | Path):
    """Resolve the historical seed filename without maintaining a second list."""
    raw = _json(Path(path))
    if raw == {"city_pack": "madurai"}:
        return madurai_pack().curated_projects.model_dump(mode="json", by_alias=True, exclude_unset=True)
    return raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, default=DEFAULT_PACK)
    parser.add_argument("--frontend", action="store_true")
    args = parser.parse_args()
    pack = load_city_pack(args.pack)
    print(json.dumps(pack.frontend() if args.frontend else {
        "city_id": pack.manifest.city_id, "locality_count": len(pack.localities)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
