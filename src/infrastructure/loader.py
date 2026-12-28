"""Idempotent seed loader for Madurai infrastructure projects and locality links."""

from __future__ import annotations

from city_packs.loader import read_curated_seed

import json
import sys
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.base import Base  # noqa: E402
from app.models.locality import Locality  # noqa: E402

from src.infrastructure.geo import compute_impact_weight, haversine_km  # noqa: E402
from src.infrastructure.models import (  # noqa: E402
    InfrastructureProject,
    ProjectLocalityLink,
)
from src.infrastructure.schemas import InfrastructureProjectSeed  # noqa: E402

DEFAULT_CONFIG_PATH = ROOT_DIR / "config.yaml"
DEFAULT_SEED_PATH = ROOT_DIR / "data" / "seed" / "infrastructure_projects.json"


def create_infrastructure_tables(engine: Engine) -> None:
    """Create all ORM tables (including Module 3 infrastructure tables) on ``engine``."""
    Base.metadata.create_all(bind=engine)


def load_infrastructure_config(config_path: str | Path | None = None) -> dict[str, Any]:
    """Read the 'infrastructure' section from config.yaml."""
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {path}")

    raw_config = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    infra_cfg = raw_config.get("infrastructure")
    if not isinstance(infra_cfg, dict) or "locality_link_radius_km" not in infra_cfg:
        raise ValueError(
            f"Missing 'infrastructure.locality_link_radius_km' in {path}."
        )

    radius_km = float(infra_cfg["locality_link_radius_km"])
    if radius_km <= 0.0:
        raise ValueError(
            f"'locality_link_radius_km' must be > 0, got {radius_km}."
        )
    return infra_cfg


def _read_seed_entries(seed_path: Path) -> list[InfrastructureProjectSeed]:
    """Load and validate all seed project records using Pydantic."""
    if not seed_path.exists():
        raise FileNotFoundError(f"Infrastructure seed file not found: {seed_path}")

    payload = read_curated_seed(seed_path)
    raw_items = payload.get("projects") if isinstance(payload, dict) else payload
    if not isinstance(raw_items, list):
        raise ValueError("Seed JSON must be a list or an object with a 'projects' list.")

    return [InfrastructureProjectSeed.model_validate(item) for item in raw_items]


def load_seed_projects(
    session: Session,
    seed_path: str | Path | None = None,
    config_path: str | Path | None = None,
) -> dict[str, int]:
    """Load validated seed projects and auto-link them to nearby localities.

    Idempotency: projects whose ``name`` already exists in ``infra_projects``
    are skipped without creating duplicate projects or duplicate links.
    """
    infra_cfg = load_infrastructure_config(config_path)
    radius_km = float(infra_cfg["locality_link_radius_km"])

    if seed_path is not None:
        resolved_seed_path = Path(seed_path)
    else:
        cfg_seed = infra_cfg.get("seed_file")
        resolved_seed_path = (ROOT_DIR / cfg_seed) if cfg_seed else DEFAULT_SEED_PATH

    validated_entries = _read_seed_entries(resolved_seed_path)

    localities = list(session.scalars(select(Locality).order_by(Locality.id)).all())
    existing_names = set(session.scalars(select(InfrastructureProject.name)).all())

    inserted_projects = 0
    skipped_projects = 0
    created_links = 0

    try:
        for entry in validated_entries:
            if entry.name in existing_names:
                skipped_projects += 1
                continue

            project = InfrastructureProject(
                name=entry.name,
                project_type=entry.project_type,
                description=entry.description,
                source_authority=entry.source_authority,
                source_url=entry.source_url,
                status=entry.status,
                announced_date=entry.announced_date,
                expected_completion_date=entry.expected_completion_date,
                latitude=entry.latitude,
                longitude=entry.longitude,
                estimated_cost_crores=entry.estimated_cost_crores,
            )
            session.add(project)
            session.flush()  # Populate project.id for foreign-key links.
            existing_names.add(entry.name)
            inserted_projects += 1

            for locality in localities:
                dist_km = haversine_km(
                    project.latitude,
                    project.longitude,
                    locality.latitude,
                    locality.longitude,
                )
                if dist_km <= radius_km:
                    weight = compute_impact_weight(dist_km, radius_km)
                    session.add(
                        ProjectLocalityLink(
                            project_id=project.id,
                            locality_id=locality.id,
                            distance_km=round(dist_km, 4),
                            impact_weight=round(weight, 4),
                        )
                    )
                    created_links += 1

        session.commit()
    except Exception:
        session.rollback()
        raise

    return {
        "inserted_projects": inserted_projects,
        "skipped_projects": skipped_projects,
        "created_links": created_links,
    }
