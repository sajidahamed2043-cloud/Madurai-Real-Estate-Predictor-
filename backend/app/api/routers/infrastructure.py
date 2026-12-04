"""FastAPI endpoints for the Projects & Notices review queue, manual notice entry, and live scrape runs.

Leaves the existing ``GET /api/v1/infrastructure/projects`` endpoint in ``v1.py`` untouched.
All mutating routes are protected by ``require_admin_key`` (enforced when ``ADMIN_API_KEY``
is configured in the environment; open for local dev when unset).
"""

from __future__ import annotations

import datetime
import hmac
import ipaddress
import json
import math
import os
import threading
from typing import Callable, Literal, Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, desc, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models.locality import Locality
from backend.infrastructure.config import (
    load_bridge_config,
    load_config,
    load_live_scraper_config,
)
from backend.infrastructure.extractor import NoticeExtractor
from backend.infrastructure.models import (
    NoticeRecord,
    ProjectStatus,
    ProjectType,
    ReviewStatus,
    ScrapeRun,
)
from backend.infrastructure.pipeline import ensure_tables, run_pipeline
from backend.infrastructure.review_service import (
    NoticeConflictError,
    NoticeNotFoundError,
    NoticeValidationError,
    approve_notice,
    assign_notice_locality,
    reject_notice,
)
from backend.infrastructure.sources.live_scraper import LiveScraperNoticeSource

router = APIRouter(prefix="/infrastructure", tags=["infrastructure-notices"])

_SCRAPE_LOCK = threading.Lock()
_RAW_TEXT_PREVIEW_LEN = 500


# ---------------------------------------------------------------------------
# Admin Key Security Dependency (env-only, constant-time compare, never logged)
# ---------------------------------------------------------------------------


def _get_configured_admin_key() -> Optional[str]:
    if "ADMIN_API_KEY" in os.environ:
        val = os.environ.get("ADMIN_API_KEY", "").strip()
        return val or None
    val = (settings.ADMIN_API_KEY or "").strip()
    return val or None


def is_admin_key_required() -> bool:
    return _get_configured_admin_key() is not None


def require_admin_key(
    x_admin_key: Optional[str] = Header(default=None, alias="X-Admin-Key"),
) -> None:
    """Require ``X-Admin-Key`` header matching ``ADMIN_API_KEY`` when configured."""
    expected = _get_configured_admin_key()
    if expected is None:
        return
    provided = x_admin_key or ""
    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid X-Admin-Key header.",
        )


def get_live_scraper_factory() -> Callable[[], LiveScraperNoticeSource]:
    """Dependency providing a LiveScraperNoticeSource factory (overridable in tests)."""
    return lambda: LiveScraperNoticeSource()


# ---------------------------------------------------------------------------
# URL & Input Validation Helpers
# ---------------------------------------------------------------------------


def validate_notice_source_url(raw_url: str) -> str:
    """Validate that ``source_url`` is a public http(s) URL not on blocked/private/local hosts."""
    cleaned = (raw_url or "").strip()
    if not cleaned or len(cleaned) > 255:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="source_url must be a non-empty URL of at most 255 characters.",
        )

    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="source_url must use http:// or https:// scheme.",
        )

    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="source_url must include a valid hostname.",
        )

    if host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"source_url host '{host}' is not allowed (localhost/local hosts rejected).",
        )

    # Reject loopback, private, link-local, reserved, multicast, or unspecified IP literals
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
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"source_url IP literal '{host}' is not allowed (loopback/private IPs rejected).",
        )

    blocked_hosts = load_bridge_config().blocked_url_hosts
    for blocked in blocked_hosts:
        norm = blocked.strip().lower().rstrip(".")
        if norm and (host == norm or host.endswith(f".{norm}")):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"source_url host '{host}' is in blocked sample hosts.",
            )

    return cleaned


def _compute_approve_eligibility(row: NoticeRecord) -> tuple[bool, Optional[str]]:
    if row.is_sample:
        return False, "Sample notice cannot be approved."
    if row.review_status != ReviewStatus.PENDING.value:
        return False, f"Notice is already {row.review_status}."
    if row.locality_id is None:
        return False, "Assign a locality before approving."
    return True, None


def _compute_cooldown_remaining(db: Session, min_interval_seconds: int) -> int:
    if min_interval_seconds <= 0:
        return 0
    ScrapeRun.__table__.create(bind=db.get_bind(), checkfirst=True)
    latest = db.scalar(select(ScrapeRun).order_by(desc(ScrapeRun.started_at), desc(ScrapeRun.id)).limit(1))
    if latest is None or latest.started_at is None:
        return 0
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    elapsed = (now - latest.started_at).total_seconds()
    remaining = min_interval_seconds - elapsed
    if remaining <= 0:
        return 0
    return int(math.ceil(remaining))


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------


class NoticeListItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    source_name: str
    source_url: Optional[str] = None
    project_type: Optional[str] = None
    status: Optional[str] = None
    locality_id: Optional[int] = None
    locality_name: Optional[str] = None
    confidence: float
    low_confidence: bool
    review_status: str
    is_sample: bool
    extracted_at: datetime.datetime
    can_approve: bool
    approve_block_reason: Optional[str] = None
    raw_text_preview: str


class NoticeDetailResponse(NoticeListItemResponse):
    raw_text: str


class NoticeListEnvelopeResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[NoticeListItemResponse]


class ManualNoticeCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    source_url: str = Field(..., min_length=1, max_length=255)
    source_name: str = Field(..., min_length=1, max_length=160)
    raw_text: str = Field(..., min_length=1)
    locality_id: Optional[int] = None
    project_type: Optional[str] = None
    status: Optional[str] = None


class NoticePatchRequest(BaseModel):
    locality_id: Optional[int] = None
    locality: Optional[str] = None
    project_type: Optional[str] = None
    status: Optional[str] = None


class NoticeApproveResponse(BaseModel):
    notice: NoticeDetailResponse
    promoted_project_id: int
    promoted_project_name: str


class ScrapeRunItemResponse(BaseModel):
    id: int
    started_at: datetime.datetime
    finished_at: datetime.datetime
    source_name: str
    category_urls: list[str]
    dry_run: bool
    urls_requested: int
    urls_blocked_by_robots: int
    urls_failed: int
    rows_fetched: int
    rows_kept: int
    rows_skipped_irrelevant: int
    rows_skipped_no_url: int
    rows_staged: int
    skipped_duplicates: int
    errors: list[str]
    trigger: str


class ScrapeRunsListResponse(BaseModel):
    runs: list[ScrapeRunItemResponse]
    configured_category_urls: list[str]
    cooldown_remaining_seconds: int
    min_run_interval_seconds: int
    admin_key_required: bool


class ScrapeRunTriggerRequest(BaseModel):
    dry_run: bool = False


def _serialize_notice(
    row: NoticeRecord,
    *,
    locality_name: Optional[str],
    confidence_threshold: float,
    include_full_text: bool = False,
) -> NoticeListItemResponse | NoticeDetailResponse:
    can_approve, block_reason = _compute_approve_eligibility(row)
    raw_text = row.raw_text or ""
    preview = raw_text[:_RAW_TEXT_PREVIEW_LEN]
    base_data = {
        "id": row.id,
        "title": row.title,
        "source_name": row.source_name,
        "source_url": row.source_url,
        "project_type": row.project_type,
        "status": row.status,
        "locality_id": row.locality_id,
        "locality_name": locality_name,
        "confidence": float(row.confidence),
        "low_confidence": float(row.confidence) < confidence_threshold,
        "review_status": row.review_status,
        "is_sample": bool(row.is_sample),
        "extracted_at": row.extracted_at,
        "can_approve": can_approve,
        "approve_block_reason": block_reason,
        "raw_text_preview": preview,
    }
    if include_full_text:
        return NoticeDetailResponse(**base_data, raw_text=raw_text)
    return NoticeListItemResponse(**base_data)


def _serialize_scrape_run(row: ScrapeRun) -> ScrapeRunItemResponse:
    try:
        urls = json.loads(row.category_urls_json or "[]")
        if not isinstance(urls, list):
            urls = []
    except json.JSONDecodeError:
        urls = []
    try:
        errors = json.loads(row.errors_json) if row.errors_json else []
        if not isinstance(errors, list):
            errors = []
    except json.JSONDecodeError:
        errors = []
    return ScrapeRunItemResponse(
        id=row.id,
        started_at=row.started_at,
        finished_at=row.finished_at,
        source_name=row.source_name,
        category_urls=[str(u) for u in urls],
        dry_run=bool(row.dry_run),
        urls_requested=int(row.urls_requested),
        urls_blocked_by_robots=int(row.urls_blocked_by_robots),
        urls_failed=int(row.urls_failed),
        rows_fetched=int(row.rows_fetched),
        rows_kept=int(row.rows_kept),
        rows_skipped_irrelevant=int(row.rows_skipped_irrelevant),
        rows_skipped_no_url=int(row.rows_skipped_no_url),
        rows_staged=int(row.rows_staged),
        skipped_duplicates=int(row.skipped_duplicates),
        errors=[str(e) for e in errors],
        trigger=row.trigger,
    )


def _map_notice_error(exc: Exception) -> HTTPException:
    if isinstance(exc, NoticeNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, NoticeConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if isinstance(exc, NoticeValidationError):
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/notices", response_model=NoticeListEnvelopeResponse)
def list_infrastructure_notices(
    review_status: Literal["pending", "approved", "rejected", "all"] = Query(default="pending"),
    include_sample: bool = Query(default=False),
    locality_id: Optional[int] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> NoticeListEnvelopeResponse:
    """List staged infrastructure notices with filtering, pagination, and approval eligibility."""
    ensure_tables(db)
    cfg = load_config()

    filters = []
    if review_status != "all":
        filters.append(NoticeRecord.review_status == review_status)
    if not include_sample:
        filters.append(NoticeRecord.is_sample.is_(False))
    if locality_id is not None:
        filters.append(NoticeRecord.locality_id == locality_id)

    total = int(
        db.scalar(select(func.count()).select_from(NoticeRecord).where(*filters)) or 0
    )
    rows = list(
        db.scalars(
            select(NoticeRecord)
            .where(*filters)
            .order_by(desc(NoticeRecord.extracted_at), desc(NoticeRecord.id))
            .offset(offset)
            .limit(limit)
        ).all()
    )

    localities_by_id = {loc.id: loc.name for loc in db.scalars(select(Locality)).all()}
    items = [
        _serialize_notice(
            row,
            locality_name=localities_by_id.get(row.locality_id) if row.locality_id is not None else None,
            confidence_threshold=cfg.confidence_threshold,
            include_full_text=False,
        )
        for row in rows
    ]
    return NoticeListEnvelopeResponse(total=total, limit=limit, offset=offset, items=items)


@router.get("/notices/{notice_id}", response_model=NoticeDetailResponse)
def get_infrastructure_notice(
    notice_id: int,
    db: Session = Depends(get_db),
) -> NoticeDetailResponse:
    """Return full details (including full ``raw_text``) for a single staged notice."""
    ensure_tables(db)
    cfg = load_config()
    row = db.get(NoticeRecord, notice_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Notice #{notice_id} not found.",
        )
    loc_name = row.locality.name if row.locality is not None else None
    return _serialize_notice(
        row,
        locality_name=loc_name,
        confidence_threshold=cfg.confidence_threshold,
        include_full_text=True,
    )


@router.post(
    "/notices",
    response_model=NoticeDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin_key)],
)
def create_manual_notice(
    payload: ManualNoticeCreateRequest,
    db: Session = Depends(get_db),
) -> NoticeDetailResponse:
    """Stage a hand-collected real government notice (always ``is_sample=False``, ``pending``)."""
    ensure_tables(db)
    cfg = load_config()

    title = payload.title.strip()
    if len(title) < 5 or len(title) > 255:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="title must be between 5 and 255 characters.",
        )

    source_name = payload.source_name.strip()
    if not source_name or len(source_name) > 160:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="source_name must be between 1 and 160 characters.",
        )

    raw_text = payload.raw_text.strip()
    if len(raw_text) < 20:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="raw_text must be at least 20 characters.",
        )

    source_url = validate_notice_source_url(payload.source_url)

    # Duplicate check on (source_url, title)
    existing = db.scalar(
        select(NoticeRecord.id).where(
            and_(
                NoticeRecord.source_url == source_url,
                NoticeRecord.title == title,
            )
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A notice with the same source_url and title already exists.",
        )

    # Validate optional explicit locality_id, project_type, status
    resolved_locality_id: Optional[int] = None
    resolved_locality_name: Optional[str] = None
    if payload.locality_id is not None:
        loc_obj = db.get(Locality, payload.locality_id)
        if loc_obj is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown locality_id={payload.locality_id}.",
            )
        resolved_locality_id = loc_obj.id
        resolved_locality_name = loc_obj.name

    resolved_type: Optional[str] = None
    if payload.project_type is not None and payload.project_type.strip():
        norm_type = payload.project_type.strip().lower()
        valid_types = [t.value for t in ProjectType]
        if norm_type not in valid_types:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid project_type {payload.project_type!r}. Allowed: {', '.join(valid_types)}.",
            )
        resolved_type = norm_type

    resolved_status: Optional[str] = None
    if payload.status is not None and payload.status.strip():
        norm_status = payload.status.strip().lower()
        valid_statuses = [s.value for s in ProjectStatus]
        if norm_status not in valid_statuses:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid status {payload.status!r}. Allowed: {', '.join(valid_statuses)}.",
            )
        resolved_status = norm_status

    # Run NoticeExtractor to fill any omitted fields and compute confidence
    extractor = NoticeExtractor.from_aliases_file(cfg.locality_aliases_path)
    extracted = extractor.extract(f"{title}\n{raw_text}")

    if resolved_type is None and extracted.project_type is not None:
        resolved_type = extracted.project_type.value
    if resolved_status is None and extracted.status is not None:
        resolved_status = extracted.status.value
    if resolved_locality_id is None and extracted.locality_name is not None:
        loc_match = db.scalar(
            select(Locality).where(func.lower(Locality.name) == extracted.locality_name.lower())
        )
        if loc_match is not None:
            resolved_locality_id = loc_match.id
            resolved_locality_name = loc_match.name

    record = NoticeRecord(
        title=title,
        project_type=resolved_type,
        status=resolved_status,
        locality_id=resolved_locality_id,
        source_name=source_name,
        source_url=source_url,
        raw_text=raw_text,
        confidence=float(extracted.confidence),
        review_status=ReviewStatus.PENDING.value,
        extracted_at=datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None),
        is_sample=False,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return _serialize_notice(
        record,
        locality_name=resolved_locality_name,
        confidence_threshold=cfg.confidence_threshold,
        include_full_text=True,
    )


@router.patch(
    "/notices/{notice_id}",
    response_model=NoticeDetailResponse,
    dependencies=[Depends(require_admin_key)],
)
def patch_infrastructure_notice(
    notice_id: int,
    payload: NoticePatchRequest,
    db: Session = Depends(get_db),
) -> NoticeDetailResponse:
    """Assign locality (and optional type/status) on a pending non-sample notice."""
    cfg = load_config()
    locality_ref: str | int | None = (
        payload.locality_id if payload.locality_id is not None else payload.locality
    )
    if locality_ref is None:
        existing = db.get(NoticeRecord, notice_id)
        if existing is not None and existing.locality_id is not None:
            locality_ref = existing.locality_id
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Provide locality_id or locality to update this notice.",
            )

    try:
        notice, locality = assign_notice_locality(
            db,
            notice_id,
            locality_ref,
            project_type=payload.project_type,
            project_status=payload.status,
        )
    except Exception as exc:
        raise _map_notice_error(exc) from exc

    return _serialize_notice(
        notice,
        locality_name=locality.name,
        confidence_threshold=cfg.confidence_threshold,
        include_full_text=True,
    )


@router.post(
    "/notices/{notice_id}/approve",
    response_model=NoticeApproveResponse,
    dependencies=[Depends(require_admin_key)],
)
def approve_infrastructure_notice(
    notice_id: int,
    db: Session = Depends(get_db),
) -> NoticeApproveResponse:
    """Approve a pending non-sample notice and promote it into ``infrastructure_projects``."""
    cfg = load_config()
    try:
        notice, project = approve_notice(db, notice_id, config=cfg)
    except Exception as exc:
        raise _map_notice_error(exc) from exc

    loc_name = notice.locality.name if notice.locality is not None else None
    return NoticeApproveResponse(
        notice=_serialize_notice(
            notice,
            locality_name=loc_name,
            confidence_threshold=cfg.confidence_threshold,
            include_full_text=True,
        ),
        promoted_project_id=project.id,
        promoted_project_name=project.name,
    )


@router.post(
    "/notices/{notice_id}/reject",
    response_model=NoticeDetailResponse,
    dependencies=[Depends(require_admin_key)],
)
def reject_infrastructure_notice(
    notice_id: int,
    db: Session = Depends(get_db),
) -> NoticeDetailResponse:
    """Reject a pending staged notice without touching ``infrastructure_projects``."""
    cfg = load_config()
    try:
        notice = reject_notice(db, notice_id)
    except Exception as exc:
        raise _map_notice_error(exc) from exc

    loc_name = notice.locality.name if notice.locality is not None else None
    return _serialize_notice(
        notice,
        locality_name=loc_name,
        confidence_threshold=cfg.confidence_threshold,
        include_full_text=True,
    )


@router.get("/scrape/runs", response_model=ScrapeRunsListResponse)
def list_scrape_runs(
    limit: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
) -> ScrapeRunsListResponse:
    """Return recent live scrape runs, configured portals, cooldown state, and admin key status."""
    ScrapeRun.__table__.create(bind=db.get_bind(), checkfirst=True)
    live_cfg = load_live_scraper_config()

    rows = list(
        db.scalars(
            select(ScrapeRun)
            .order_by(desc(ScrapeRun.started_at), desc(ScrapeRun.id))
            .limit(limit)
        ).all()
    )
    cooldown_remaining = _compute_cooldown_remaining(db, live_cfg.min_run_interval_seconds)

    return ScrapeRunsListResponse(
        runs=[_serialize_scrape_run(r) for r in rows],
        configured_category_urls=list(live_cfg.category_urls),
        cooldown_remaining_seconds=cooldown_remaining,
        min_run_interval_seconds=live_cfg.min_run_interval_seconds,
        admin_key_required=is_admin_key_required(),
    )


@router.post(
    "/scrape/run",
    response_model=ScrapeRunItemResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin_key)],
)
def trigger_live_scrape_run(
    payload: Optional[ScrapeRunTriggerRequest] = Body(default=None),
    db: Session = Depends(get_db),
    scraper_factory: Callable[[], LiveScraperNoticeSource] = Depends(get_live_scraper_factory),
) -> ScrapeRunItemResponse:
    """Trigger a polite live portal check in the FastAPI threadpool with cooldown & concurrency lock."""
    if not _SCRAPE_LOCK.acquire(blocking=False):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A live scrape run is already in progress.",
        )

    try:
        live_cfg = load_live_scraper_config()
        remaining = _compute_cooldown_remaining(db, live_cfg.min_run_interval_seconds)
        if remaining > 0:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    f"Scrape cooldown active; wait {remaining} second(s) before running again."
                ),
                headers={"Retry-After": str(remaining)},
            )

        dry_run = bool(payload.dry_run) if payload is not None else False
        source = scraper_factory()
        run_pipeline(db, source=source, dry_run=dry_run, trigger="api")

        latest = db.scalar(
            select(ScrapeRun).order_by(desc(ScrapeRun.id)).limit(1)
        )
        if latest is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Scrape run completed but audit record was not persisted.",
            )
        return _serialize_scrape_run(latest)
    finally:
        _SCRAPE_LOCK.release()
