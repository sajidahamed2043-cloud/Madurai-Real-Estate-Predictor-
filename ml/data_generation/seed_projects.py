"""Idempotent database seed script for Madurai candidate infrastructure projects and stage history."""

from __future__ import annotations

import datetime
import logging
import sys
from pathlib import Path
from typing import Dict

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.models.infrastructure_project import (  # noqa: E402
    InfrastructureProject,
    ProjectPoint,
    ProjectStageHistory,
)
from ml.data_generation.projects import MADURAI_INFRASTRUCTURE_PROJECTS  # noqa: E402

logger = logging.getLogger("madurai_land_intelligence.seed_projects")

STAGE_REMAP: Dict[str, str] = {
    "proposed": "announced",
    "approved": "announced",
    "tender_floated": "tendered",
    "delayed": "on_hold",
}


def _normalize_stage(stage: str) -> str:
    """Remap legacy stage names to the canonical 6-stage vocabulary."""
    return STAGE_REMAP.get(stage, stage)


def seed_infrastructure_projects(session: Session | None = None) -> Dict[str, int]:
    """Idempotently load candidate infrastructure projects, route points, and stage history into the DB."""
    Base.metadata.create_all(bind=engine)

    owns_session = session is None
    db = session or SessionLocal()
    inserted_count = 0
    updated_count = 0
    today = datetime.date.today()

    try:
        with db.begin_nested() if db.in_transaction() else db.begin():
            for item in MADURAI_INFRASTRUCTURE_PROJECTS:
                existing = db.execute(
                    select(InfrastructureProject).where(InfrastructureProject.name == item["name"])
                ).scalar_one_or_none()

                if existing is None:
                    proj = InfrastructureProject(
                        name=item["name"],
                        project_type=item["project_type"],
                        status=_normalize_stage(item["status"]),
                        announced_date=item["announced_date"],
                        approval_date=item.get("approval_date"),
                        construction_start_date=item.get("construction_start_date"),
                        expected_completion_date=item.get("expected_completion_date"),
                        completed_date=item.get("completed_date"),
                        latitude=float(item["latitude"]),
                        longitude=float(item["longitude"]),
                        impact_radius_km=float(item["impact_radius_km"]),
                        impact_strength=float(item["impact_strength"]),
                        source_name=item["source_name"],
                        source_url=item.get("source_url"),
                        is_verified=bool(item.get("is_verified", False)),
                        is_synthetic=bool(item.get("is_synthetic", True)),
                        provenance_status=item.get("provenance_status", "assumed"),
                    )
                    db.add(proj)
                    db.flush()

                    # Add route points
                    for pt in item.get("route_points", []):
                        route_pt = ProjectPoint(
                            project_id=proj.id,
                            seq=int(pt["seq"]),
                            latitude=float(pt["latitude"]),
                            longitude=float(pt["longitude"]),
                        )
                        db.add(route_pt)

                    # Add stage history transitions
                    for h in item.get("stage_history", []):
                        hist = ProjectStageHistory(
                            project_id=proj.id,
                            stage=_normalize_stage(h["stage"]),
                            effective_from=h["effective_from"],
                            recorded_at=h.get("recorded_at") or datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None),
                            provenance_status=h.get("provenance_status", "assumed"),
                            source_name=h.get("source_name") or item["source_name"],
                            source_url=h.get("source_url"),
                            source_ref=h.get("source_ref"),
                            notes=h.get("notes"),
                        )
                        db.add(hist)

                    # Determine status from latest transition <= today
                    stage_transitions = item.get("stage_history", [])
                    past_transitions = [t for t in stage_transitions if t["effective_from"] <= today]
                    if past_transitions:
                        latest_transition = max(past_transitions, key=lambda t: t["effective_from"])
                        proj.status = _normalize_stage(latest_transition["stage"])

                    inserted_count += 1
                else:
                    existing.project_type = item["project_type"]
                    existing.announced_date = item["announced_date"]
                    existing.approval_date = item.get("approval_date")
                    existing.construction_start_date = item.get("construction_start_date")
                    existing.expected_completion_date = item.get("expected_completion_date")
                    existing.completed_date = item.get("completed_date")
                    existing.latitude = float(item["latitude"])
                    existing.longitude = float(item["longitude"])
                    existing.impact_radius_km = float(item["impact_radius_km"])
                    existing.impact_strength = float(item["impact_strength"])
                    existing.source_name = item["source_name"]
                    existing.source_url = item.get("source_url")
                    existing.is_verified = bool(item.get("is_verified", False))
                    existing.is_synthetic = bool(item.get("is_synthetic", True))
                    existing.provenance_status = item.get("provenance_status", "assumed")

                    # Re-sync route points
                    db.execute(delete(ProjectPoint).where(ProjectPoint.project_id == existing.id))
                    for pt in item.get("route_points", []):
                        route_pt = ProjectPoint(
                            project_id=existing.id,
                            seq=int(pt["seq"]),
                            latitude=float(pt["latitude"]),
                            longitude=float(pt["longitude"]),
                        )
                        db.add(route_pt)

                    # Re-sync stage history
                    db.execute(delete(ProjectStageHistory).where(ProjectStageHistory.project_id == existing.id))
                    for h in item.get("stage_history", []):
                        hist = ProjectStageHistory(
                            project_id=existing.id,
                            stage=_normalize_stage(h["stage"]),
                            effective_from=h["effective_from"],
                            recorded_at=h.get("recorded_at") or datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None),
                            provenance_status=h.get("provenance_status", "assumed"),
                            source_name=h.get("source_name") or item["source_name"],
                            source_url=h.get("source_url"),
                            source_ref=h.get("source_ref"),
                            notes=h.get("notes"),
                        )
                        db.add(hist)

                    # Update status convenience field
                    stage_transitions = item.get("stage_history", [])
                    past_transitions = [t for t in stage_transitions if t["effective_from"] <= today]
                    if past_transitions:
                        latest_transition = max(past_transitions, key=lambda t: t["effective_from"])
                        existing.status = _normalize_stage(latest_transition["stage"])

                    updated_count += 1

        all_projects = db.execute(
            select(InfrastructureProject)
            .where(InfrastructureProject.is_synthetic.is_(True))
            .order_by(InfrastructureProject.id)
        ).scalars().all()
        name_to_id = {p.name: p.id for p in all_projects}

        logger.info(
            "Infrastructure projects seed complete: %d inserted, %d updated, %d total in DB.",
            inserted_count,
            updated_count,
            len(name_to_id),
        )
        return name_to_id
    finally:
        if owns_session:
            db.close()


if __name__ == "__main__":
    mapping = seed_infrastructure_projects()
    print(f"Successfully seeded {len(mapping)} infrastructure projects with stage history.")
