"""Bridge approved, non-synthetic app infrastructure projects into ML-side tables.

Copies eligible rows from ``infrastructure_projects`` (app side, matched uniquely to an
approved ``infrastructure_notices`` record) into ``infra_projects`` and
``project_locality_links`` (ML side, ``src/infrastructure/models.py``).

OFF by default via ``config.yaml`` key ``infra_bridge.include_approved_notices: false``.
Never writes to ``infrastructure_projects`` or ``infrastructure_notices``.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
for _path in (ROOT_DIR, BACKEND_DIR):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from app.models.infrastructure_project import (  # noqa: E402
    InfrastructureProject as AppInfrastructureProject,
)
from src.infrastructure.models import (  # noqa: E402
    InfrastructureProject as MLInfrastructureProject,
    ProjectLocalityLink,
    ProjectStatus as MLProjectStatus,
    ProjectType as MLProjectType,
)

from .config import load_bridge_config
from .models import NoticeRecord, ReviewStatus

# Single source of truth: app 6-stage vocabulary -> ML 5-stage vocabulary.
STAGE_MAP: dict[str, MLProjectStatus] = {
    "announced": MLProjectStatus.PROPOSED,
    "tendered": MLProjectStatus.PROPOSED,
    "under_construction": MLProjectStatus.UNDER_CONSTRUCTION,
    "completed": MLProjectStatus.COMPLETED,
    "cancelled": MLProjectStatus.CANCELLED,
    "on_hold": MLProjectStatus.PROPOSED,
}

# Single source of truth: app ProjectType -> ML ProjectType (9-value enum).
# Note: "airport" is mapped to OTHER (not metro_or_rail) so rail/bus transit weights
# stay strictly ground-transit focused.
TYPE_MAP: dict[str, MLProjectType] = {
    "metro": MLProjectType.METRO_OR_RAIL,
    "railway": MLProjectType.METRO_OR_RAIL,
    "airport": MLProjectType.OTHER,
    "ring_road": MLProjectType.RING_ROAD,
    "it_park": MLProjectType.IT_PARK,
    "bus_terminus": MLProjectType.BUS_TERMINAL,
    "bus_terminal": MLProjectType.BUS_TERMINAL,
    "hospital": MLProjectType.HOSPITAL,
    "education": MLProjectType.SCHOOL,
    "school": MLProjectType.SCHOOL,
    "flyover": MLProjectType.ROAD,
    "highway": MLProjectType.ROAD,
    "road_widening": MLProjectType.ROAD,
    "water_supply": MLProjectType.OTHER,
    "drainage": MLProjectType.OTHER,
    "civic": MLProjectType.OTHER,
    "industrial_corridor": MLProjectType.OTHER,
    "other": MLProjectType.OTHER,
}

# ASSUMED default impact weight for bridged locality-centroid links (overridable via config.yaml).
DEFAULT_BRIDGED_IMPACT_WEIGHT = 0.3
SOURCE_AUTHORITY_PREFIX = "approved-notice:"


def format_source_authority(notice_id: int) -> str:
    """Format the reversible source marker storing the approved notice id."""
    marker = f"{SOURCE_AUTHORITY_PREFIX}{notice_id}"
    return marker[:120]


def _notice_matches_app_row(app_row: AppInfrastructureProject, notice: NoticeRecord) -> bool:
    if notice.source_url != app_row.source_url:
        return False
    return app_row.name == notice.title or app_row.name.startswith(notice.title)


def _is_blocked_source_url(source_url: Optional[str], blocked_hosts: Sequence[str]) -> bool:
    """Return True if ``source_url``'s hostname matches a blocked host (exact or subdomain)."""
    if not source_url or not blocked_hosts:
        return False
    parsed = urlparse(source_url.strip())
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host:
        return False
    for blocked in blocked_hosts:
        norm = blocked.strip().lower().rstrip(".")
        if norm and (host == norm or host.endswith(f".{norm}")):
            return True
    return False


def select_bridgeable_projects(
    session: Session,
    *,
    blocked_url_hosts: Optional[Sequence[str]] = None,
    config_path: str | Path | None = None,
) -> tuple[list[tuple[AppInfrastructureProject, NoticeRecord]], dict[str, int]]:
    """Select non-synthetic, locality-linked app projects uniquely matched to an approved notice.

    Excludes any row whose ``source_url`` host matches ``blocked_url_hosts`` (exact or subdomain).
    Returns ``(pairs, skip_counts)`` where ``pairs`` is a list of ``(app_row, notice)``
    and ``skip_counts`` tracks ``considered``, ``skipped_sample_source``,
    ``skipped_no_locality``, and ``skipped_unmatched``.
    """
    resolved_blocked = (
        tuple(blocked_url_hosts)
        if blocked_url_hosts is not None
        else load_bridge_config(config_path).blocked_url_hosts
    )

    app_rows = list(
        session.scalars(
            select(AppInfrastructureProject)
            .where(AppInfrastructureProject.is_synthetic.is_(False))
            .order_by(AppInfrastructureProject.id)
        ).all()
    )
    approved_notices = list(
        session.scalars(
            select(NoticeRecord)
            .where(NoticeRecord.review_status == ReviewStatus.APPROVED.value)
            .order_by(NoticeRecord.id)
        ).all()
    )

    pairs: list[tuple[AppInfrastructureProject, NoticeRecord]] = []
    skipped_sample_source = 0
    skipped_no_locality = 0
    skipped_unmatched = 0

    for app_row in app_rows:
        if _is_blocked_source_url(app_row.source_url, resolved_blocked):
            skipped_sample_source += 1
            continue

        if app_row.locality_id is None:
            skipped_no_locality += 1
            continue

        matches = [n for n in approved_notices if _notice_matches_app_row(app_row, n)]
        if len(matches) != 1:
            skipped_unmatched += 1
            continue

        if matches[0].is_sample:
            skipped_sample_source += 1
            continue

        pairs.append((app_row, matches[0]))

    skip_counts = {
        "considered": len(app_rows),
        "skipped_sample_source": skipped_sample_source,
        "skipped_no_locality": skipped_no_locality,
        "skipped_unmatched": skipped_unmatched,
    }
    return pairs, skip_counts


def map_project(
    app_row: AppInfrastructureProject,
    notice: NoticeRecord,
) -> MLInfrastructureProject:
    """Map an approved app ``InfrastructureProject`` + ``NoticeRecord`` to an ML ``infra_projects`` row."""
    if app_row.status not in STAGE_MAP:
        raise ValueError(
            f"Unmapped stage {app_row.status!r} for app project #{app_row.id} ({app_row.name!r})."
        )

    raw_type = str(app_row.project_type or "").strip().lower()
    ml_type = TYPE_MAP.get(raw_type, MLProjectType.OTHER)
    ml_status = STAGE_MAP[app_row.status]
    description = (app_row.raw_text or "").strip() or notice.title

    return MLInfrastructureProject(
        name=app_row.name[:200],
        project_type=ml_type,
        description=description,
        source_authority=format_source_authority(notice.id),
        source_url=app_row.source_url,
        status=ml_status,
        announced_date=app_row.announced_date,
        expected_completion_date=app_row.expected_completion_date,
        # Known limitation: coordinates come from the locality centroid rather than exact site geometry.
        latitude=float(app_row.latitude),
        longitude=float(app_row.longitude),
        estimated_cost_crores=None,
    )


def bridge_to_ml(
    session: Session,
    enabled: bool,
    *,
    dry_run: bool = False,
    impact_weight: Optional[float] = None,
    config_path: str | Path | None = None,
) -> dict[str, int]:
    """Copy approved, non-synthetic projects into ML-side ``infra_projects`` & ``project_locality_links``.

    When ``enabled`` is ``False``, returns immediately with all counts zero and makes no writes.
    """
    counts: dict[str, int] = {
        "considered": 0,
        "copied": 0,
        "skipped_duplicates": 0,
        "skipped_sample_source": 0,
        "skipped_unmatched": 0,
        "skipped_no_locality": 0,
        "skipped_unmapped_stage": 0,
    }
    if not enabled:
        return counts

    if not dry_run:
        bind = session.get_bind()
        MLInfrastructureProject.__table__.create(bind=bind, checkfirst=True)
        ProjectLocalityLink.__table__.create(bind=bind, checkfirst=True)

    bridge_cfg = load_bridge_config(config_path)
    resolved_weight = (
        float(impact_weight) if impact_weight is not None else bridge_cfg.impact_weight
    )

    pairs, skip_counts = select_bridgeable_projects(
        session,
        blocked_url_hosts=bridge_cfg.blocked_url_hosts,
    )
    counts["considered"] = skip_counts["considered"]
    counts["skipped_sample_source"] = skip_counts["skipped_sample_source"]
    counts["skipped_no_locality"] = skip_counts["skipped_no_locality"]
    counts["skipped_unmatched"] = skip_counts["skipped_unmatched"]

    existing_sources = set(session.scalars(select(MLInfrastructureProject.source_authority)).all())
    existing_names = set(session.scalars(select(MLInfrastructureProject.name)).all())

    for app_row, notice in pairs:
        if app_row.status not in STAGE_MAP:
            counts["skipped_unmapped_stage"] += 1
            continue

        source_marker = format_source_authority(notice.id)
        candidate_name = app_row.name[:200]
        # Match on source_authority first (idempotency), then unique name (never overwrite).
        if source_marker in existing_sources or candidate_name in existing_names:
            counts["skipped_duplicates"] += 1
            continue

        if dry_run:
            existing_sources.add(source_marker)
            existing_names.add(candidate_name)
            counts["copied"] += 1
            continue

        ml_project = map_project(app_row, notice)
        session.add(ml_project)
        session.flush()

        # ASSUMED default: locality-centroid link with distance_km=0.0 and impact_weight=0.3 (or config value).
        link = ProjectLocalityLink(
            project_id=ml_project.id,
            locality_id=int(app_row.locality_id),
            distance_km=0.0,
            impact_weight=resolved_weight,
        )
        session.add(link)
        existing_sources.add(source_marker)
        existing_names.add(candidate_name)
        counts["copied"] += 1

    if not dry_run:
        session.commit()

    return counts


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="backend.infrastructure.bridge",
        description="Bridge approved, non-synthetic infrastructure notices into ML-side tables.",
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview bridge counts without writing to the database.",
    )
    mode.add_argument(
        "--run",
        action="store_true",
        help="Execute the bridge if infra_bridge.include_approved_notices is true in config.yaml.",
    )
    return parser


def run_cli(
    argv: Optional[list[str]] = None,
    session: Optional[Session] = None,
    config_path: str | Path | None = None,
) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cfg = load_bridge_config(config_path)

    def _execute(db: Session) -> int:
        if args.run:
            if not cfg.include_approved_notices:
                print("bridge disabled in config.yaml")
                return 0
            counts = bridge_to_ml(
                db,
                enabled=True,
                dry_run=False,
                impact_weight=cfg.impact_weight,
                config_path=config_path,
            )
            print(f"Bridge run complete: {counts}")
            return 0

        # --dry-run: compute preview counts without writing
        counts = bridge_to_ml(
            db,
            enabled=True,
            dry_run=True,
            impact_weight=cfg.impact_weight,
            config_path=config_path,
        )
        flag_state = "enabled" if cfg.include_approved_notices else "disabled"
        print(f"Bridge dry-run (config flag is {flag_state}, no writes performed): {counts}")
        return 0

    if session is not None:
        return _execute(session)

    from app.db.session import SessionLocal

    with SessionLocal() as db:
        return _execute(db)


def main() -> int:
    return run_cli()


if __name__ == "__main__":
    raise SystemExit(main())
