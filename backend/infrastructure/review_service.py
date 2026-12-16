"""Transactional review-queue service functions shared by review_cli.py and FastAPI endpoints.

Raises typed exceptions (``NoticeNotFoundError``, ``NoticeConflictError``,
``NoticeValidationError``) so callers can map them cleanly to CLI stderr/exit-codes
or HTTP 404/409/400 status codes without duplicating business logic.
"""

from __future__ import annotations

import datetime
import ipaddress
import re
import sys
from functools import lru_cache
from pathlib import Path
from typing import Optional, Sequence

import yaml
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.models.infrastructure_project import InfrastructureProject  # noqa: E402
from app.models.locality import Locality  # noqa: E402

from .config import InfrastructureIntelligenceConfig, load_bridge_config, load_config
from .extractor import NoticeExtractor
from .models import NoticeRecord, ProjectStatus, ProjectType, ReviewStatus


class NoticeError(Exception):
    """Base exception for infrastructure notice review-queue operations."""


class NoticeNotFoundError(NoticeError):
    """Raised when a requested NoticeRecord does not exist."""


class NoticeConflictError(NoticeError):
    """Raised when a state/sample conflict prevents the requested transition."""


class NoticeValidationError(NoticeError):
    """Raised when input values or required prerequisites (e.g. locality_id) are invalid."""


_URL_RE = re.compile(r"^([A-Za-z][A-Za-z0-9+.\-]*)://([^/?#\s]*)(?:[/?#].*)?$")
_IPV6_AUTH_RE = re.compile(r"^\[([^\]]+)\](?::\d+)?$")
_HOST_PORT_RE = re.compile(r"^([^:]+)(?::\d+)?$")


def ensure_tables(session: Session) -> None:
    """Create the ``infrastructure_notices`` table if it does not exist (zero network imports)."""
    bind = session.get_bind()
    NoticeRecord.__table__.create(bind=bind, checkfirst=True)


def normalize_notice_title(title: str) -> str:
    """Normalize whitespace and case for duplicate-title comparisons."""
    return " ".join((title or "").strip().lower().split())


def parse_url_scheme_and_host(raw_url: str) -> tuple[str, str]:
    """Parse ``(scheme_lower, host_lower)`` from a URL without importing ``urllib``."""
    cleaned = (raw_url or "").strip()
    match = _URL_RE.match(cleaned)
    if match is None:
        if "://" in cleaned:
            scheme_part = cleaned.split("://", 1)[0].strip().lower()
            return scheme_part, ""
        return "", ""

    scheme = match.group(1).lower()
    authority = match.group(2).strip()
    if not authority or "@" in authority:
        return scheme, ""

    if authority.startswith("["):
        v6 = _IPV6_AUTH_RE.match(authority)
        return (scheme, v6.group(1).strip().lower()) if v6 else (scheme, "")

    hp = _HOST_PORT_RE.match(authority)
    if hp is None:
        return scheme, ""
    host = hp.group(1).strip().lower().rstrip(".")
    return scheme, host


DEFAULT_OFFICIAL_HOST_SUFFIXES: tuple[str, ...] = (".gov.in", ".nic.in", ".tn.gov.in")


@lru_cache(maxsize=4)
def load_official_host_suffixes(config_path: Optional[str] = None) -> tuple[str, ...]:
    """Load ``paste_ingest.notices.official_host_suffixes`` from ``config.yaml``."""
    path = (
        Path(config_path).resolve()
        if config_path is not None
        else (Path(__file__).resolve().parents[2] / "config.yaml")
    )
    if not path.is_file():
        return DEFAULT_OFFICIAL_HOST_SUFFIXES
    with path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    section = (raw.get("paste_ingest") or {}).get("notices") or {}
    suffixes = section.get("official_host_suffixes") or list(DEFAULT_OFFICIAL_HOST_SUFFIXES)
    return tuple(str(s).strip().lower() for s in suffixes if str(s).strip())


def is_official_source_url(
    source_url: Optional[str],
    *,
    official_suffixes: Optional[Sequence[str]] = None,
    config_path: str | Path | None = None,
) -> bool:
    """Return True iff ``source_url`` is an http/https URL whose hostname matches ``official_host_suffixes``.

    Explicitly rejects blocked/placeholder sample hosts (e.g. ``example.madurai.gov.in``,
    ``example.invalid``, ``*.example``, ``*.invalid``) so fixture URLs never register as official.
    """
    if not source_url or not str(source_url).strip():
        return False
    scheme, host = parse_url_scheme_and_host(str(source_url))
    if scheme not in ("http", "https") or not host:
        return False
    norm_host = host.strip().lower().rstrip(".")
    placeholder_hosts = {
        "example.madurai.gov.in",
        "example.invalid",
        "example.com",
        "example.org",
        "example.net",
    }
    placeholder_suffixes = (".example", ".invalid", ".localhost", ".test")
    if (
        norm_host in placeholder_hosts
        or norm_host.startswith("example.")
        or any(norm_host.endswith(suf) for suf in placeholder_suffixes)
    ):
        return False
    suffixes = (
        tuple(official_suffixes)
        if official_suffixes is not None
        else load_official_host_suffixes(
            str(Path(config_path).resolve()) if config_path is not None else None
        )
    )
    for suf in suffixes:
        norm_suf = suf.strip().lower()
        if not norm_suf:
            continue
        if not norm_suf.startswith("."):
            norm_suf = f".{norm_suf}"
        bare = norm_suf.lstrip(".")
        if norm_host == bare or norm_host.endswith(norm_suf):
            return True
    return False


def validate_notice_url(
    raw_url: str,
    *,
    require_https: bool = False,
    blocked_hosts: Optional[Sequence[str]] = None,
    placeholder_hosts: Optional[Sequence[str]] = None,
    placeholder_suffixes: Optional[Sequence[str]] = None,
) -> tuple[str, str]:
    """Validate a notice ``source_url`` and return ``(cleaned_url, normalized_host)``."""
    cleaned = (raw_url or "").strip()
    if not cleaned or len(cleaned) > 255:
        raise NoticeValidationError(
            "source_url must be a non-empty URL of at most 255 characters."
        )

    scheme, host = parse_url_scheme_and_host(cleaned)
    if require_https:
        if scheme != "https":
            raise NoticeValidationError("source_url must use https:// scheme.")
    elif scheme not in ("http", "https"):
        raise NoticeValidationError("source_url must use http:// or https:// scheme.")

    if not host:
        raise NoticeValidationError("source_url must include a valid hostname.")

    if host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
        raise NoticeValidationError(
            f"source_url host '{host}' is not allowed (localhost/local hosts rejected)."
        )

    try:
        ip_obj = ipaddress.ip_address(host)
    except ValueError:
        ip_obj = None

    if ip_obj is not None and (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_reserved
        or ip_obj.is_multicast
        or ip_obj.is_unspecified
    ):
        raise NoticeValidationError(
            f"source_url IP literal '{host}' is not allowed (loopback/private IPs rejected)."
        )

    resolved_blocked = (
        tuple(blocked_hosts)
        if blocked_hosts is not None
        else load_bridge_config().blocked_url_hosts
    )
    for blocked in resolved_blocked:
        norm = blocked.strip().lower().rstrip(".")
        if norm and (host == norm or host.endswith(f".{norm}")):
            raise NoticeValidationError(
                f"source_url host '{host}' is in blocked sample hosts."
            )

    for ph in placeholder_hosts or ():
        norm = ph.strip().lower().rstrip(".")
        if norm and (host == norm or host.endswith(f".{norm}")):
            raise NoticeValidationError(
                f"source_url host '{host}' is a blocked placeholder host."
            )

    for suffix in placeholder_suffixes or ():
        norm_suf = suffix.strip().lower()
        if not norm_suf:
            continue
        if not norm_suf.startswith("."):
            norm_suf = f".{norm_suf}"
        if host == norm_suf.lstrip(".") or host.endswith(norm_suf):
            raise NoticeValidationError(
                f"source_url host '{host}' uses a blocked placeholder domain suffix '{norm_suf}'."
            )

    return cleaned, host


def stage_pending_notice(
    session: Session,
    *,
    title: str,
    source_url: str,
    source_name: str,
    raw_text: str,
    locality_id: Optional[int] = None,
    project_type: Optional[str] = None,
    status: Optional[str] = None,
    published_date: Optional[datetime.date] = None,
    extracted_at: Optional[datetime.datetime] = None,
    require_https: bool = False,
    blocked_hosts: Optional[Sequence[str]] = None,
    placeholder_hosts: Optional[Sequence[str]] = None,
    placeholder_suffixes: Optional[Sequence[str]] = None,
    config: Optional[InfrastructureIntelligenceConfig] = None,
    commit: bool = True,
) -> NoticeRecord:
    """Validate and stage a real notice into ``infrastructure_notices`` as PENDING (``is_sample=False``).

    Never auto-approves and never writes to ``infrastructure_projects``.
    """
    ensure_tables(session)
    cfg = config or load_config()

    clean_title = (title or "").strip()
    if len(clean_title) < 5 or len(clean_title) > 255:
        raise NoticeValidationError("title must be between 5 and 255 characters.")

    clean_source_name = (source_name or "").strip()
    if not clean_source_name or len(clean_source_name) > 160:
        raise NoticeValidationError("source_name must be between 1 and 160 characters.")

    clean_raw_text = (raw_text or "").strip()
    if len(clean_raw_text) < 20:
        raise NoticeValidationError("raw_text must be at least 20 characters.")

    clean_url, _ = validate_notice_url(
        source_url,
        require_https=require_https,
        blocked_hosts=blocked_hosts,
        placeholder_hosts=placeholder_hosts,
        placeholder_suffixes=placeholder_suffixes,
    )

    # Duplicate check on same source_url + exact or whitespace/case-normalized title
    norm_title = normalize_notice_title(clean_title)
    existing_titles = session.scalars(
        select(NoticeRecord.title).where(NoticeRecord.source_url == clean_url)
    ).all()
    if any(normalize_notice_title(t) == norm_title for t in existing_titles):
        raise NoticeConflictError("A notice with the same source_url and title already exists.")

    resolved_locality_id: Optional[int] = None
    if locality_id is not None:
        loc_obj = session.get(Locality, locality_id)
        if loc_obj is None:
            raise NoticeValidationError(f"Unknown locality_id={locality_id}.")
        resolved_locality_id = loc_obj.id

    resolved_type: Optional[str] = None
    if project_type is not None and project_type.strip():
        norm_type = project_type.strip().lower()
        valid_types = [t.value for t in ProjectType]
        if norm_type not in valid_types:
            raise NoticeValidationError(
                f"Invalid project_type {project_type!r}. Allowed: {', '.join(valid_types)}."
            )
        resolved_type = norm_type

    resolved_status: Optional[str] = None
    if status is not None and status.strip():
        norm_status = status.strip().lower()
        valid_statuses = [s.value for s in ProjectStatus]
        if norm_status not in valid_statuses:
            raise NoticeValidationError(
                f"Invalid status {status!r}. Allowed: {', '.join(valid_statuses)}."
            )
        resolved_status = norm_status

    extractor = NoticeExtractor.from_aliases_file(cfg.locality_aliases_path)
    extracted = extractor.extract(f"{clean_title}\n{clean_raw_text}")

    if resolved_type is None and extracted.project_type is not None:
        resolved_type = extracted.project_type.value
    if resolved_status is None and extracted.status is not None:
        resolved_status = extracted.status.value
    if resolved_locality_id is None and extracted.locality_name is not None:
        loc_match = session.scalar(
            select(Locality).where(func.lower(Locality.name) == extracted.locality_name.lower())
        )
        if loc_match is not None:
            resolved_locality_id = loc_match.id

    confidence = float(extracted.confidence)

    record = NoticeRecord(
        title=clean_title,
        project_type=resolved_type,
        status=resolved_status,
        locality_id=resolved_locality_id,
        source_name=clean_source_name,
        source_url=clean_url,
        raw_text=clean_raw_text,
        confidence=confidence,
        review_status=ReviewStatus.PENDING.value,
        extracted_at=extracted_at
        or datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None),
        published_date=published_date,
        is_sample=False,
    )
    session.add(record)
    if commit:
        session.commit()
        session.refresh(record)
    else:
        session.flush()
    return record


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
    announced_date = notice.published_date or notice.extracted_at.date()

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
