"""Query helpers for retrieving infrastructure projects linked to localities."""

from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from src.infrastructure.models import (
    InfrastructureProject,
    ProjectLocalityLink,
    ProjectStatus,
)


def get_projects_for_locality(
    session: Session,
    locality_id: int,
    status: Optional[ProjectStatus | str] = None,
) -> list[ProjectLocalityLink]:
    """Return ProjectLocalityLink rows (with eager-loaded ``project``) for a locality.

    Results are sorted by ``impact_weight`` descending, with deterministic
    tie-breaking by ``distance_km`` ascending and ``project_id`` ascending.
    """
    stmt = (
        select(ProjectLocalityLink)
        .join(ProjectLocalityLink.project)
        .options(joinedload(ProjectLocalityLink.project))
        .where(ProjectLocalityLink.locality_id == locality_id)
    )

    if status is not None:
        status_enum = status if isinstance(status, ProjectStatus) else ProjectStatus(status)
        stmt = stmt.where(InfrastructureProject.status == status_enum)

    stmt = stmt.order_by(
        ProjectLocalityLink.impact_weight.desc(),
        ProjectLocalityLink.distance_km.asc(),
        ProjectLocalityLink.project_id.asc(),
    )
    return list(session.scalars(stmt).all())
