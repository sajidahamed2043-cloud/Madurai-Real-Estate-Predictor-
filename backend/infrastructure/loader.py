"""Idempotent loader for the curated infrastructure-project seed file."""

from __future__ import annotations

import argparse
import datetime
import json
import sys
from pathlib import Path
from typing import Any, Iterable

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from .models import (
    PROJECT_STATUS_VALUES,
    PROJECT_TYPE_VALUES,
    InfrastructureProject,
    ProjectStatus,
    ProjectType,
)

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_SEED_PATH = ROOT_DIR / "data" / "seed" / "infrastructure_projects.json"

try:  # Normal application import (backend directory on sys.path)
    from ml.data_generation.localities import MADURAI_LOCALITIES
except ModuleNotFoundError:  # Running from the backend directory without the project root
    if str(ROOT_DIR) not in sys.path:
        sys.path.insert(0, str(ROOT_DIR))
    from ml.data_generation.localities import MADURAI_LOCALITIES

VALID_LOCALITIES: frozenset[str] = frozenset(
    str(item["name"]) for item in MADURAI_LOCALITIES
)

from city_packs.loader import read_curated_seed  # after the standalone-CLI path setup


def _read_seed_payload(path: str | Path) -> list[dict[str, Any]]:
    """Read the seed JSON and return its list of project dictionaries."""
    seed_path = Path(path)
    if not seed_path.exists():
        raise FileNotFoundError(f"Infrastructure seed file not found: {seed_path}")

    payload = read_curated_seed(seed_path)
    if isinstance(payload, dict):
        projects = payload.get("projects")
    elif isinstance(payload, list):
        projects = payload
    else:  # pragma: no cover - defensive guard for malformed files
        projects = None

    if not isinstance(projects, list):
        raise ValueError(
            "Infrastructure seed file must contain a 'projects' list "
            "(or be a bare JSON list)."
        )
    return projects


def _parse_date(value: Any, project_name: str) -> datetime.date | None:
    """Parse an optional ISO date string into a ``datetime.date``."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    try:
        return datetime.date.fromisoformat(str(value).strip())
    except ValueError as exc:
        raise ValueError(
            f"Project '{project_name}' has invalid announced_date {value!r}; "
            "expected YYYY-MM-DD."
        ) from exc


def _normalise_projects(raw_projects: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate and normalise raw seed records before touching the database."""
    normalised: list[dict[str, Any]] = []
    for index, raw in enumerate(raw_projects, start=1):
        if not isinstance(raw, dict):
            raise ValueError(f"Seed entry #{index} must be a JSON object.")

        name = str(raw.get("name", "")).strip()
        locality = str(raw.get("locality", "")).strip()
        if not name:
            raise ValueError(f"Seed entry #{index} is missing a non-empty 'name'.")
        if not locality:
            raise ValueError(f"Seed entry #{index} ('{name}') is missing a 'locality'.")
        if locality not in VALID_LOCALITIES:
            example = ", ".join(sorted(VALID_LOCALITIES)[:3])
            raise ValueError(
                f"Unknown locality '{locality}' for project '{name}'. "
                f"Locality must match one of the 18 Module 2 localities "
                f"(for example: {example}, ...)."
            )

        raw_type = str(raw.get("project_type", "")).strip().lower()
        try:
            project_type = ProjectType(raw_type)
        except ValueError as exc:
            raise ValueError(
                f"Project '{name}' has invalid project_type '{raw.get('project_type')}'. "
                f"Allowed values: {', '.join(PROJECT_TYPE_VALUES)}."
            ) from exc

        raw_status = str(raw.get("status", "proposed")).strip().lower()
        try:
            status = ProjectStatus(raw_status)
        except ValueError as exc:
            raise ValueError(
                f"Project '{name}' has invalid status '{raw.get('status')}'. "
                f"Allowed values: {', '.join(PROJECT_STATUS_VALUES)}."
            ) from exc

        try:
            latitude = float(raw["latitude"])
            longitude = float(raw["longitude"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(
                f"Project '{name}' must have numeric latitude and longitude."
            ) from exc

        completion_year = raw.get("expected_completion_year")
        if completion_year is not None and completion_year != "":
            try:
                completion_year = int(completion_year)
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Project '{name}' has invalid expected_completion_year "
                    f"{completion_year!r}; expected an integer or null."
                ) from exc
        else:
            completion_year = None

        normalised.append(
            {
                "name": name,
                "project_type": project_type,
                "status": status,
                "announced_date": _parse_date(raw.get("announced_date"), name),
                "expected_completion_year": completion_year,
                "latitude": latitude,
                "longitude": longitude,
                "locality": locality,
                "source_url": raw.get("source_url"),
                "source_verified": bool(raw.get("source_verified", False)),
                "notes": raw.get("notes"),
            }
        )
    return normalised


def load_seed_projects(session: Session, path: str | Path) -> dict[str, int]:
    """Insert or update curated infrastructure projects idempotently.

    Records are matched on ``(name, locality)``.  Re-running the loader updates
    the existing row instead of creating a duplicate.  The function commits the
    supplied session; on failure it rolls back and re-raises.

    Parameters
    ----------
    session:
        Active SQLAlchemy session.
    path:
        Path to the JSON seed file.

    Returns
    -------
    dict
        Counts for inserted, updated, and total seed records.
    """
    projects = _normalise_projects(_read_seed_payload(path))

    InfrastructureProject.metadata.create_all(bind=session.get_bind())

    inserted = 0
    updated = 0
    try:
        for values in projects:
            existing = session.execute(
                select(InfrastructureProject).where(
                    and_(
                        InfrastructureProject.name == values["name"],
                        InfrastructureProject.locality == values["locality"],
                    )
                )
            ).scalars().first()

            if existing is None:
                session.add(InfrastructureProject(**values))
                inserted += 1
            else:
                for field_name, field_value in values.items():
                    setattr(existing, field_name, field_value)
                updated += 1

        session.commit()
    except Exception:
        session.rollback()
        raise

    return {"inserted": inserted, "updated": updated, "total": len(projects)}


def main(argv: list[str] | None = None) -> int:
    """CLI entry point: load the default (or supplied) seed file into the database."""
    parser = argparse.ArgumentParser(description="Load curated Madurai infrastructure projects.")
    parser.add_argument(
        "--path",
        default=str(DEFAULT_SEED_PATH),
        help="Path to infrastructure_projects.json (default: data/seed/infrastructure_projects.json)",
    )
    args = parser.parse_args(argv)

    try:  # Normal application import (backend directory on sys.path)
        from app.db.session import SessionLocal
    except ModuleNotFoundError:  # Running with only the project root on sys.path
        from backend.app.db.session import SessionLocal

    with SessionLocal() as session:
        summary = load_seed_projects(session, args.path)

    print(
        "Infrastructure seed loaded: "
        f"{summary['inserted']} inserted, {summary['updated']} updated, "
        f"{summary['total']} records in file."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
