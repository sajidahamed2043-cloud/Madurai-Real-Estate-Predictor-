"""Transactional review-queue service functions shared by review_cli.py and FastAPI endpoints.

Raises typed exceptions (``NoticeNotFoundError``, ``NoticeConflictError``,
``NoticeValidationError``) so callers can map them cleanly to CLI stderr/exit-codes
or HTTP 404/409/400 status codes without duplicating business logic.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.models.infrastructure_project import InfrastructureProject  # noqa: E402
from app.models.locality import Locality  # noqa: E402

from .config import InfrastructureIntelligenceConfig, load_config
from .models import NoticeRecord, ProjectStatus, ProjectType, ReviewStatus
from .pipeline import ensure_tables


class NoticeError(Exception):
    """Base exception for infrastructure notice review-queue operations."""


class NoticeNotFoundError(NoticeError):
    """Raised when a requested NoticeRecord does not exist."""


class NoticeConflictError(NoticeError):
    """Raised when a state/sample conflict prevents the requested transition."""


class NoticeValidationError(NoticeError):
    """Raised when input values or required prerequisites (e.g. locality_id) are invalid."""


def approve_notice(
    session: Session,
    record_id: int,
    *,
    config: Optional[InfrastructureIntelligenceConfig] = None,
) -> tuple[NoticeRecord, InfrastructureProject]:
    """Promote a pending, non-sample notice into ``infrastructure_projects`` atomically."""
    ensure_tables(session)
    cfg = config or load_config()
    notice = session.get(NoticeRecord, record_id)
    if notice is None:
        raise NoticeNotFoundError(f"Notice #{record_id} not found.")

    if notice.is_sample:
        raise NoticeConflictError(f"Notice {record_id} is sample data and cannot be approved.")

    if notice.review_status == ReviewStatus.APPROVED.value:
        raise NoticeConflictError(f"Notice #{record_id} is already approved.")

    if notice.review_status != ReviewStatus.PENDING.value:
        raise NoticeConflictError(
            f"Cannot approve notice #{record_id}: review_status is '{notice.review_status}' "
            "(only 'pending' notices can be approved)."
        )

    if notice.locality_id is None:
        raise NoticeValidationError(
            f"Cannot approve notice #{record_id}: locality_id is null "
            "(locality could not be resolved; assign a locality before approval)."
        )

    locality = session.get(Locality, notice.locality_id)
    if locality is None:
        raise NoticeValidationError(
            f"Cannot approve notice #{record_id}: locality_id={notice.locality_id} "
            "does not exist in localities table."
        )

    # Ensure unique name in infrastructure_projects
    candidate_name = notice.title[:160]
    existing_name = session.scalar(
        select(InfrastructureProject.id).where(InfrastructureProject.name == candidate_name)
    )
    if existing_name is not None:
        suffix = f" (notice {notice.id})"
        candidate_name = f"{notice.title[: 160 - len(suffix)]}{suffix}"

    project_type = notice.project_type or ProjectType.OTHER.value
    status = notice.status or ProjectStatus.ANNOUNCED.value
    announced_date = notice.extracted_at.date()

    project = InfrastructureProject(
        name=candidate_name,
        project_type=project_type,
        status=status,
        announced_date=announced_date,
        latitude=float(locality.latitude),
        longitude=float(locality.longitude),
        impact_radius_km=cfg.impact_defaults.impact_radius_km,
        impact_strength=cfg.impact_defaults.impact_strength,
        source_name=notice.source_name,
        source_url=notice.source_url,
        locality_id=notice.locality_id,
        confidence=notice.confidence,
        raw_text=notice.raw_text,
        is_synthetic=False,
        is_verified=False,
        provenance_status="unverified",
    )
    session.add(project)
    session.flush()

    project.record_stage_transition(
        stage=status,
        effective_from=announced_date,
        provenance_status="unverified",
        source_name=notice.source_name,
        source_url=notice.source_url,
    )
    notice.review_status = ReviewStatus.APPROVED.value
    session.commit()
    session.refresh(notice)
    session.refresh(project)
    return notice, project


def reject_notice(session: Session, record_id: int) -> NoticeRecord:
    """Mark a pending staged notice as rejected without touching ``infrastructure_projects``."""
    ensure_tables(session)
    notice = session.get(NoticeRecord, record_id)
    if notice is None:
        raise NoticeNotFoundError(f"Notice #{record_id} not found.")

    if notice.review_status != ReviewStatus.PENDING.value:
        raise NoticeConflictError(
            f"Cannot reject notice #{record_id}: review_status is '{notice.review_status}' "
            "(only 'pending' notices can be rejected)."
        )

    notice.review_status = ReviewStatus.REJECTED.value
    session.commit()
    session.refresh(notice)
    return notice


def assign_notice_locality(
    session: Session,
    record_id: int,
    locality_ref: str | int,
    *,
    project_type: Optional[str] = None,
    project_status: Optional[str] = None,
) -> tuple[NoticeRecord, Locality]:
    """Assign locality (and optional type/status) on a pending, non-sample notice."""
    ensure_tables(session)
    notice = session.get(NoticeRecord, record_id)
    if notice is None:
        raise NoticeNotFoundError(f"Notice #{record_id} not found.")

    if notice.is_sample:
        raise NoticeConflictError(
            f"Cannot edit notice #{record_id}: sample data notices cannot be modified."
        )

    if notice.review_status != ReviewStatus.PENDING.value:
        raise NoticeConflictError(
            f"Cannot edit notice #{record_id}: review_status is '{notice.review_status}' "
            "(only 'pending' notices can be modified)."
        )

    raw_loc = str(locality_ref if locality_ref is not None else "").strip()
    if not raw_loc:
        raise NoticeValidationError("Locality value cannot be empty.")

    locality: Optional[Locality] = None
    if raw_loc.isdigit():
        locality = session.get(Locality, int(raw_loc))
    else:
        locality = session.scalar(
            select(Locality).where(func.lower(Locality.name) == raw_loc.lower())
        )

    if locality is None:
        raise NoticeValidationError(
            f"Unknown locality {locality_ref!r}: must match an existing ID or name in localities."
        )

    validated_type: Optional[str] = None
    if project_type is not None:
        norm_type = project_type.strip().lower()
        valid_types = [t.value for t in ProjectType]
        if norm_type not in valid_types:
            raise NoticeValidationError(
                f"Invalid --type {project_type!r}. Allowed values: {', '.join(valid_types)}."
            )
        validated_type = norm_type

    validated_status: Optional[str] = None
    if project_status is not None:
        norm_status = project_status.strip().lower()
        valid_statuses = [s.value for s in ProjectStatus]
        if norm_status not in valid_statuses:
            raise NoticeValidationError(
                f"Invalid --status {project_status!r}. Allowed values: {', '.join(valid_statuses)}."
            )
        validated_status = norm_status

    notice.locality_id = locality.id
    if validated_type is not None:
        notice.project_type = validated_type
    if validated_status is not None:
        notice.status = validated_status

    session.commit()
    session.refresh(notice)
    return notice, locality
