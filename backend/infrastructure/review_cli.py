"""Human-in-the-loop review queue CLI for staged infrastructure notices.

Delegates transactional state changes to ``backend.infrastructure.review_service``
so CLI and FastAPI share identical validation and promotion logic.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.models.locality import Locality  # noqa: E402

from .config import InfrastructureIntelligenceConfig, load_config
from .models import NoticeRecord
from .pipeline import ensure_tables
from .review_service import (
    NoticeError,
    approve_notice,
    assign_notice_locality,
    reject_notice,
)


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
    try:
        notice, project = approve_notice(session, record_id, config=config)
    except NoticeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(
        f"Notice #{notice.id} approved and promoted to infrastructure_projects "
        f"(project_id={project.id}, name={project.name!r}, status={project.status!r})."
    )
    return 0


def cmd_reject(session: Session, record_id: int) -> int:
    """Mark a pending staged notice as rejected without touching ``infrastructure_projects``."""
    try:
        reject_notice(session, record_id)
    except NoticeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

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
    try:
        notice, locality = assign_notice_locality(
            session,
            record_id,
            locality_ref,
            project_type=project_type,
            project_status=project_status,
        )
    except NoticeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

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
