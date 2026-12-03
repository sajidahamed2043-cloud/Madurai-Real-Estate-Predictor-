"""Human-in-the-loop review queue CLI for staged infrastructure notices.

Approving a notice promotes it atomically into the canonical ``infrastructure_projects``
table and records its initial ``ProjectStageHistory`` transition.
"""

from __future__ import annotations

import argparse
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="review_cli",
        description="Review queue CLI for Madurai infrastructure notices.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    list_parser = subparsers.add_parser("list", help="List staged infrastructure notices.")
    list_parser.add_argument(
        "--status",
        choices=["all", "pending", "approved", "rejected"],
        default="all",
        help="Filter notices by review_status (default: all).",
    )

    show_parser = subparsers.add_parser("show", help="Show full details for a single notice.")
    show_parser.add_argument("id", type=int, help="NoticeRecord ID.")

    approve_parser = subparsers.add_parser(
        "approve",
        help="Approve a notice and promote it into infrastructure_projects.",
    )
    approve_parser.add_argument("id", type=int, help="NoticeRecord ID.")

    reject_parser = subparsers.add_parser("reject", help="Reject a notice by ID.")
    reject_parser.add_argument("id", type=int, help="NoticeRecord ID.")

    assign_parser = subparsers.add_parser(
        "assign-locality",
        help="Assign locality (and optionally type/status) on a pending non-sample notice.",
    )
    assign_parser.add_argument("id", type=int, help="NoticeRecord ID.")
    assign_parser.add_argument(
        "--locality",
        required=True,
        help="Target locality ID or name (case-insensitive) from the localities table.",
    )
    assign_parser.add_argument(
        "--type",
        dest="project_type",
        default=None,
        help="Optional updated ProjectType value.",
    )
    assign_parser.add_argument(
        "--status",
        dest="project_status",
        default=None,
        help="Optional updated ProjectStatus value.",
    )

    return parser


def cmd_list(
    session: Session,
    status_filter: str = "all",
    config: Optional[InfrastructureIntelligenceConfig] = None,
) -> int:
    ensure_tables(session)
    cfg = config or load_config()
    stmt = select(NoticeRecord).order_by(NoticeRecord.id)
    if status_filter != "all":
        stmt = stmt.where(NoticeRecord.review_status == status_filter)
    rows = list(session.scalars(stmt).all())

    if not rows:
        print(f"No infrastructure notices found (filter={status_filter}).")
        return 0

    localities = {loc.id: loc.name for loc in session.scalars(select(Locality)).all()}

    header = (
        f"{'ID':<4} {'REVIEW':<10} {'FLAG':<5} {'SAMPLE':<7} {'CONF':<6} {'LOCALITY':<18} "
        f"{'TYPE':<15} {'STATUS':<18} TITLE"
    )
    print(header)
    print("-" * len(header))
    for row in rows:
        flag = "YES" if row.confidence < cfg.confidence_threshold else "no"
        sample = "yes" if row.is_sample else "no"
        locality_name = localities.get(row.locality_id, "-") if row.locality_id is not None else "-"
        print(
            f"{row.id:<4} {row.review_status:<10} {flag:<5} {sample:<7} "
            f"{row.confidence:<6.2f} {locality_name:<18} "
            f"{row.project_type or '-':<15} {row.status or '-':<18} {row.title}"
        )
    print(f"\nTotal notices: {len(rows)}")
    return 0


def cmd_show(session: Session, record_id: int) -> int:
    ensure_tables(session)
    row = session.get(NoticeRecord, record_id)
    if row is None:
        print(f"Notice #{record_id} not found.", file=sys.stderr)
        return 1

    locality_name = row.locality.name if row.locality is not None else "-"
    print(f"ID:            {row.id}")
    print(f"Title:         {row.title}")
    print(f"Source URL:    {row.source_url or '-'}")
    print(f"Source Name:   {row.source_name}")
    print(f"Project Type:  {row.project_type or '-'}")
    print(f"Status:        {row.status or '-'}")
    print(f"Locality:      {locality_name} (id={row.locality_id})")
    print(f"Confidence:    {row.confidence:.2f}")
    print(f"Review Status: {row.review_status}")
    print(f"Extracted At:  {row.extracted_at}")
    print("\n--- Raw Text ---")
    print(row.raw_text)
    return 0


def cmd_approve(
    session: Session,
    record_id: int,
    config: Optional[InfrastructureIntelligenceConfig] = None,
) -> int:
    """Promote a staged notice into ``infrastructure_projects`` in a single transaction."""
    ensure_tables(session)
    cfg = config or load_config()
    notice = session.get(NoticeRecord, record_id)
    if notice is None:
        print(f"Notice #{record_id} not found.", file=sys.stderr)
        return 1

    if notice.is_sample:
        print(f"Notice {record_id} is sample data and cannot be approved.", file=sys.stderr)
        return 1

    if notice.review_status == ReviewStatus.APPROVED.value:
        print(f"Notice #{record_id} is already approved.", file=sys.stderr)
        return 1

    if notice.locality_id is None:
        print(
            f"Cannot approve notice #{record_id}: locality_id is null "
            "(locality could not be resolved; assign a locality before approval).",
            file=sys.stderr,
        )
        return 1

    locality = session.get(Locality, notice.locality_id)
    if locality is None:
        print(
            f"Cannot approve notice #{record_id}: locality_id={notice.locality_id} "
            "does not exist in localities table.",
            file=sys.stderr,
        )
        return 1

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

    print(
        f"Notice #{notice.id} approved and promoted to infrastructure_projects "
        f"(project_id={project.id}, name={project.name!r}, status={project.status!r})."
    )
    return 0


def cmd_reject(session: Session, record_id: int) -> int:
    """Mark a staged notice as rejected without touching ``infrastructure_projects``."""
    ensure_tables(session)
    notice = session.get(NoticeRecord, record_id)
    if notice is None:
        print(f"Notice #{record_id} not found.", file=sys.stderr)
        return 1

    notice.review_status = ReviewStatus.REJECTED.value
    session.commit()
    print(f"Notice #{record_id} marked as rejected.")
    return 0


def cmd_assign_locality(
    session: Session,
    record_id: int,
    locality_ref: str,
    *,
    project_type: Optional[str] = None,
    project_status: Optional[str] = None,
) -> int:
    """Assign locality (and optional type/status) on a pending, non-sample notice."""
    ensure_tables(session)
    notice = session.get(NoticeRecord, record_id)
    if notice is None:
        print(f"Notice #{record_id} not found.", file=sys.stderr)
        return 1

    if notice.is_sample:
        print(
            f"Cannot edit notice #{record_id}: sample data notices cannot be modified.",
            file=sys.stderr,
        )
        return 1

    if notice.review_status != ReviewStatus.PENDING.value:
        print(
            f"Cannot edit notice #{record_id}: review_status is '{notice.review_status}' "
            "(only 'pending' notices can be modified).",
            file=sys.stderr,
        )
        return 1

    raw_loc = str(locality_ref or "").strip()
    if not raw_loc:
        print("Locality value cannot be empty.", file=sys.stderr)
        return 1

    locality: Optional[Locality] = None
    if raw_loc.isdigit():
        locality = session.get(Locality, int(raw_loc))
    else:
        locality = session.scalar(
            select(Locality).where(func.lower(Locality.name) == raw_loc.lower())
        )

    if locality is None:
        print(
            f"Unknown locality {locality_ref!r}: must match an existing ID or name in localities.",
            file=sys.stderr,
        )
        return 1

    validated_type: Optional[str] = None
    if project_type is not None:
        norm_type = project_type.strip().lower()
        valid_types = [t.value for t in ProjectType]
        if norm_type not in valid_types:
            print(
                f"Invalid --type {project_type!r}. Allowed values: {', '.join(valid_types)}.",
                file=sys.stderr,
            )
            return 1
        validated_type = norm_type

    validated_status: Optional[str] = None
    if project_status is not None:
        norm_status = project_status.strip().lower()
        valid_statuses = [s.value for s in ProjectStatus]
        if norm_status not in valid_statuses:
            print(
                f"Invalid --status {project_status!r}. Allowed values: {', '.join(valid_statuses)}.",
                file=sys.stderr,
            )
            return 1
        validated_status = norm_status

    notice.locality_id = locality.id
    if validated_type is not None:
        notice.project_type = validated_type
    if validated_status is not None:
        notice.status = validated_status

    session.commit()
    print(
        f"Notice #{notice.id} updated: locality={locality.name!r} (id={locality.id}), "
        f"type={notice.project_type!r}, status={notice.status!r}."
    )
    return 0


def run_cli(
    argv: Optional[list[str]] = None,
    session: Optional[Session] = None,
    config: Optional[InfrastructureIntelligenceConfig] = None,
) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    def _dispatch(db: Session) -> int:
        if args.command == "list":
            return cmd_list(db, status_filter=args.status, config=config)
        if args.command == "show":
            return cmd_show(db, args.id)
        if args.command == "approve":
            return cmd_approve(db, args.id, config=config)
        if args.command == "reject":
            return cmd_reject(db, args.id)
        if args.command == "assign-locality":
            return cmd_assign_locality(
                db,
                args.id,
                args.locality,
                project_type=args.project_type,
                project_status=args.project_status,
            )
        parser.error(f"Unknown command: {args.command}")
        return 2

    if session is not None:
        return _dispatch(session)

    from app.db.session import SessionLocal

    with SessionLocal() as db:
        return _dispatch(db)


def main() -> int:
    return run_cli()


if __name__ == "__main__":
    raise SystemExit(main())
