"""FastAPI endpoints for patta/chitta OCR document upload, retrieval, and review."""

from __future__ import annotations

import datetime
import re
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.locality import Locality
from app.models.patta_chitta_document import PattaChittaDocument
from app.services.provenance import (
    ComputedProvenanceBlock,
    ProvenanceBlock,
    build_computed_provenance,
    build_document_provenance,
)
from backend.doc_screening import screen_document
from backend.documents.fields import _STRICT_SURVEY_RE
from backend.documents.pipeline import (
    extract_text_from_upload,
    run_document_extraction,
)

KNOWN_LAND_CLASSIFICATIONS: frozenset[str] = frozenset(
    {"residential", "commercial", "agricultural", "industrial", "unknown"}
)

router = APIRouter(prefix="/documents", tags=["documents"])

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
UPLOAD_READ_CHUNK_BYTES = 1024 * 1024


class PattaChittaDocumentResponse(BaseModel):
    """Typed API response for a patta/chitta OCR document (never exposes owner names or raw OCR)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    locality_id: Optional[int] = None
    locality_name: Optional[str] = None
    survey_number: Optional[str] = None
    extracted_area_value: Optional[float] = None
    extracted_area_unit: Optional[str] = None
    land_classification: Optional[str] = None
    upload_timestamp: datetime.datetime
    redacted_ocr_text: str
    extraction_confidence: float
    review_status: str
    validation_warnings: list[str] = Field(default_factory=list)
    provenance: ProvenanceBlock


class DocumentReviewRequest(BaseModel):
    """Review transition payload mirroring the infrastructure_notices approve/reject pattern."""

    action: Literal["confirm", "reject"]
    confirmed_area_value: Optional[float] = Field(default=None, gt=0.0)
    confirmed_area_unit: Optional[Literal["sqft", "sqm", "acre", "cent", "ground"]] = None
    confirmed_survey_number: Optional[str] = None
    confirmed_locality_id: Optional[int] = None
    confirmed_land_classification: Optional[str] = None


class DocumentScreenRequest(BaseModel):
    """Valuation inputs to compare against a patta/chitta document."""

    model_config = ConfigDict(extra="forbid")

    locality_id: int
    land_type: str = Field(..., min_length=1)
    area_sqft: float = Field(..., gt=0.0)


class ScreeningCheckItem(BaseModel):
    """Single rule-based consistency check item."""

    id: str
    label: str
    status: Literal["Matched", "Needs attention", "Cannot verify"]
    detail: str


class ScreeningSummary(BaseModel):
    """Status counts across all consistency checks."""

    matched: int
    needs_attention: int
    cannot_verify: int
    total: int


class DocumentScreenResponse(BaseModel):
    """Typed response for POST /api/v1/documents/{id}/screen (no owner or legal-validity claims)."""

    document_id: int
    review_status: str
    checks: list[ScreeningCheckItem]
    summary: ScreeningSummary
    disclaimer: str
    provenance: ComputedProvenanceBlock


def _resolve_locality_id(db: Session, locality_name: Optional[str]) -> Optional[int]:
    if not locality_name:
        return None
    stmt = select(Locality.id).where(func.lower(Locality.name) == locality_name.strip().lower())
    return db.scalar(stmt)


def _to_response(
    doc: PattaChittaDocument,
    *,
    locality_name: Optional[str] = None,
    validation_warnings: Optional[list[str]] = None,
) -> PattaChittaDocumentResponse:
    resolved_name = locality_name
    if resolved_name is None and doc.locality is not None:
        resolved_name = doc.locality.name
    upload_ts = doc.upload_timestamp
    if upload_ts is not None and upload_ts.tzinfo is None:
        upload_ts = upload_ts.replace(tzinfo=datetime.timezone.utc)
    return PattaChittaDocumentResponse(
        id=doc.id,
        locality_id=doc.locality_id,
        locality_name=resolved_name,
        survey_number=doc.survey_number,
        extracted_area_value=doc.extracted_area_value,
        extracted_area_unit=doc.extracted_area_unit,
        land_classification=doc.land_classification,
        upload_timestamp=upload_ts,
        redacted_ocr_text="",
        extraction_confidence=doc.extraction_confidence,
        review_status=doc.review_status,
        validation_warnings=validation_warnings or [],
        provenance=build_document_provenance(
            review_status=doc.review_status,
            upload_timestamp=upload_ts,
        ),
    )


@router.post(
    "/upload",
    response_model=PattaChittaDocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_patta_chitta_document(
    file: UploadFile = File(...),
    user_locality: Optional[str] = Form(default=None),
    user_survey_number: Optional[str] = Form(default=None),
    user_area: Optional[str] = Form(default=None),
    user_classification: Optional[str] = Form(default=None),
    db: Session = Depends(get_db),
) -> PattaChittaDocumentResponse:
    """Upload a patta/chitta image or PDF, run OCR + extraction + owner-line redaction, and store."""
    file_chunks: list[bytes] = []
    total_bytes = 0
    while True:
        chunk = await file.read(UPLOAD_READ_CHUNK_BYTES)
        if not chunk:
            break
        total_bytes += len(chunk)
        if total_bytes > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Uploaded file exceeds the 10 MB limit.",
            )
        file_chunks.append(chunk)
    file_bytes = b"".join(file_chunks)
    filename = file.filename or "upload"

    try:
        raw_ocr_text = extract_text_from_upload(file_bytes, filename)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    user_entries = {
        "locality": user_locality,
        "survey_number": user_survey_number,
        "area": user_area,
        "classification": user_classification,
    }
    result = run_document_extraction(raw_ocr_text, user_entries=user_entries)
    locality_id = _resolve_locality_id(db, result["locality_name"])

    doc = PattaChittaDocument(
        locality_id=locality_id,
        survey_number=result["survey_number"],
        extracted_area_value=result["extracted_area_value"],
        extracted_area_unit=result["extracted_area_unit"],
        land_classification=result["land_classification"],
        redacted_ocr_text="",
        extraction_confidence=result["extraction_confidence"],
        review_status="pending",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    return _to_response(
        doc,
        locality_name=result["locality_name"],
        validation_warnings=result["validation_warnings"],
    )


@router.get("/{document_id}", response_model=PattaChittaDocumentResponse)
def get_patta_chitta_document(
    document_id: int,
    db: Session = Depends(get_db),
) -> PattaChittaDocumentResponse:
    """Retrieve a persisted patta/chitta OCR document by ID."""
    doc = db.get(PattaChittaDocument, document_id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document #{document_id} not found.",
        )
    return _to_response(doc)


@router.post("/{document_id}/review", response_model=PattaChittaDocumentResponse)
def review_patta_chitta_document(
    document_id: int,
    payload: DocumentReviewRequest,
    db: Session = Depends(get_db),
) -> PattaChittaDocumentResponse:
    """Confirm or reject a pending patta/chitta OCR document."""
    doc = db.get(PattaChittaDocument, document_id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document #{document_id} not found.",
        )

    if doc.review_status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Document #{document_id} has already been reviewed "
                f"(status='{doc.review_status}')."
            ),
        )

    if payload.action == "confirm":
        required_fields = (
            "confirmed_area_value", "confirmed_area_unit", "confirmed_survey_number",
            "confirmed_locality_id", "confirmed_land_classification",
        )
        if any(getattr(payload, field) is None for field in required_fields):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Confirm all fields: area value and unit, survey number, locality and land classification.",
            )
        if payload.confirmed_area_value is None or payload.confirmed_area_unit is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    "Confirming a document requires both confirmed_area_value (> 0) "
                    "and confirmed_area_unit."
                ),
            )
        doc.extracted_area_value = float(payload.confirmed_area_value)
        doc.extracted_area_unit = payload.confirmed_area_unit

        if payload.confirmed_survey_number is not None:
            cleaned_survey = re.sub(
                r"\s*/\s*", "/", payload.confirmed_survey_number.strip()
            ).upper()
            if not cleaned_survey or not _STRICT_SURVEY_RE.fullmatch(cleaned_survey):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=(
                        "Invalid survey number format. Expected digits with optional "
                        "subdivision, e.g. '123/4A'."
                    ),
                )
            doc.survey_number = cleaned_survey

        if payload.confirmed_locality_id is not None:
            loc = db.get(Locality, payload.confirmed_locality_id)
            if loc is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Unknown locality_id #{payload.confirmed_locality_id}.",
                )
            doc.locality_id = loc.id

        if payload.confirmed_land_classification is not None:
            cleaned_cls = payload.confirmed_land_classification.strip().lower()
            if cleaned_cls not in KNOWN_LAND_CLASSIFICATIONS:
                allowed = ", ".join(sorted(KNOWN_LAND_CLASSIFICATIONS))
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Unknown land classification '{cleaned_cls}'. Allowed: {allowed}.",
                )
            doc.land_classification = cleaned_cls

    doc.review_status = "confirmed" if payload.action == "confirm" else "rejected"
    db.commit()
    db.refresh(doc)
    return _to_response(doc)


@router.post("/{document_id}/screen", response_model=DocumentScreenResponse)
def screen_patta_chitta_document(
    document_id: int,
    payload: DocumentScreenRequest,
    db: Session = Depends(get_db),
) -> DocumentScreenResponse:
    """Compare a patta/chitta document's extracted fields against entered valuation inputs."""
    doc = db.get(PattaChittaDocument, document_id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document #{document_id} not found.",
        )

    locality = db.get(Locality, payload.locality_id)
    if locality is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Locality #{payload.locality_id} not found.",
        )

    doc_payload = {
        "locality_name": doc.locality.name if doc.locality is not None else None,
        "survey_number": doc.survey_number,
        "extracted_area_value": doc.extracted_area_value,
        "extracted_area_unit": doc.extracted_area_unit,
        "land_classification": doc.land_classification,
        "review_status": doc.review_status,
    }
    entered_payload = {
        "locality_name": locality.name,
        "land_type": payload.land_type,
        "area_sqft": payload.area_sqft,
    }
    result = screen_document(doc_payload, entered_payload)
    return DocumentScreenResponse(
        document_id=doc.id,
        review_status=doc.review_status,
        checks=result["checks"],
        summary=result["summary"],
        disclaimer=result["disclaimer"],
        provenance=build_computed_provenance(
            model_variant="rule_based",
            model_name="Document consistency screener",
            training_data_origin=None,
            as_of=doc.upload_timestamp,
        ),
    )
