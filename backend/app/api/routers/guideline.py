"""FastAPI endpoints for TNREGINET / SRO guideline values (public GET, admin-guarded POST/import)."""

from __future__ import annotations

import datetime
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.routers.infrastructure import require_admin_key
from app.db.session import get_db
from app.models.locality import Locality
from app.services.provenance import ProvenanceBlock, build_guideline_row_provenance
from backend.guideline.import_csv import import_guideline_csv_text
from backend.guideline.models import GuidelineValue
from backend.guideline.service import (
    GuidelineValidationError,
    UnknownLocalityError,
    create_guideline_value,
    ensure_guideline_table,
)

router = APIRouter(prefix="/guideline-values", tags=["guideline-values"])

MAX_CSV_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB


class GuidelineValueCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    locality_id: int
    street_name: str = Field(..., min_length=1, max_length=255)
    land_type: Optional[str] = None
    rate_value: float
    rate_unit: str
    source_url: Optional[str] = None
    source_note: str = Field(..., min_length=1)
    as_of_date: datetime.date
    is_sample: bool = False


class GuidelineValueItemResponse(BaseModel):
    id: int
    locality_id: int
    locality_name: Optional[str] = None
    street_name: str
    land_type: Optional[str] = None
    rate_value: float
    rate_unit: str
    rate_per_sqft: float
    source_url: Optional[str] = None
    source_note: str
    as_of_date: datetime.date
    is_sample: bool
    created_at: datetime.datetime
    provenance: ProvenanceBlock


class GuidelineValueListResponse(BaseModel):
    count: int
    items: list[GuidelineValueItemResponse]


class GuidelineImportIssueResponse(BaseModel):
    row_number: int
    status: str
    locality_raw: str
    reason: str


class GuidelineImportResponse(BaseModel):
    total_rows: int
    matched: int
    inserted: int
    replaced: int = 0
    duplicates_skipped: int = 0
    unmatched: int
    rejected: int
    dry_run: bool
    issues: list[GuidelineImportIssueResponse]


def _serialize_row(row: GuidelineValue, locality_name: Optional[str]) -> GuidelineValueItemResponse:
    return GuidelineValueItemResponse(
        id=row.id,
        locality_id=row.locality_id,
        locality_name=locality_name,
        street_name=row.street_name,
        land_type=row.land_type,
        rate_value=float(row.rate_value),
        rate_unit=row.rate_unit,
        rate_per_sqft=float(row.rate_per_sqft),
        source_url=row.source_url,
        source_note=row.source_note,
        as_of_date=row.as_of_date,
        is_sample=bool(row.is_sample),
        created_at=row.created_at,
        provenance=build_guideline_row_provenance(
            is_sample=bool(row.is_sample),
            source_note=row.source_note,
            source_url=row.source_url,
            as_of_date=row.as_of_date,
        ),
    )


@router.get("", response_model=GuidelineValueListResponse)
def list_guideline_values(
    locality_id: Optional[int] = Query(default=None),
    include_sample: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> GuidelineValueListResponse:
    """Publicly list stored guideline values, optionally filtered by locality_id."""
    ensure_guideline_table(db)
    if locality_id is not None and db.get(Locality, locality_id) is None:
        raise HTTPException(status_code=404, detail="Locality not found in this city.")
    stmt = select(GuidelineValue)
    if locality_id is not None:
        stmt = stmt.where(GuidelineValue.locality_id == locality_id)
    if not include_sample:
        stmt = stmt.where(GuidelineValue.is_sample.is_(False))
    stmt = stmt.order_by(desc(GuidelineValue.as_of_date), desc(GuidelineValue.id))

    rows = list(db.scalars(stmt).all())
    loc_names = {loc.id: loc.name for loc in db.scalars(select(Locality)).all()}
    items = [_serialize_row(r, loc_names.get(r.locality_id)) for r in rows]
    return GuidelineValueListResponse(count=len(items), items=items)


@router.post(
    "",
    response_model=GuidelineValueItemResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin_key)],
)
def create_guideline_value_endpoint(
    payload: GuidelineValueCreateRequest,
    db: Session = Depends(get_db),
) -> GuidelineValueItemResponse:
    """Insert a single guideline value row (admin-guarded when ADMIN_API_KEY is set)."""
    try:
        row = create_guideline_value(
            db,
            locality_id=payload.locality_id,
            street_name=payload.street_name,
            land_type=payload.land_type,
            rate_value=payload.rate_value,
            rate_unit=payload.rate_unit,
            source_url=payload.source_url,
            source_note=payload.source_note,
            as_of_date=payload.as_of_date,
            is_sample=payload.is_sample,
        )
    except UnknownLocalityError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except GuidelineValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A guideline value for this locality, street_name, land_type, and as_of_date already exists.",
        ) from exc

    loc = db.get(Locality, row.locality_id)
    return _serialize_row(row, loc.name if loc is not None else None)


@router.post(
    "/import",
    response_model=GuidelineImportResponse,
    dependencies=[Depends(require_admin_key)],
)
async def import_guideline_values_csv_endpoint(
    file: UploadFile = File(...),
    dry_run: bool = Query(default=False),
    replace: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> GuidelineImportResponse:
    """Import guideline values from an uploaded CSV (admin-guarded when ADMIN_API_KEY is set)."""
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded CSV file is empty.",
        )
    if len(raw_bytes) > MAX_CSV_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded CSV exceeds 5 MB size limit.",
        )
    try:
        csv_text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded CSV must be valid UTF-8 text.",
        ) from exc

    try:
        summary = import_guideline_csv_text(db, csv_text, dry_run=dry_run, replace=replace)
    except GuidelineValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return GuidelineImportResponse(**summary.to_dict())
