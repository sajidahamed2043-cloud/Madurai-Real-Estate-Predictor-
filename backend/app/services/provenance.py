"""Central provenance block builder for all user-visible API responses.

Every row-level and computed API response builds its ``provenance`` block through
this module so provenance rules live in ONE place:

1. Missing or unknown provenance resolves to ``origin="unverified"`` (never ``"real"``).
2. ``origin="real"`` requires an explicit real-data marker; until real rows exist in
   the database, no builder emits ``"real"``.
3. ``source_is_official`` is computed exclusively via ``is_official_source_url``
   (allowlist of government host suffixes in ``config.yaml``), never from URL presence.
4. Computed results carry ``ComputedProvenanceBlock`` describing the model variant
   and the origin of the training data (``"synthetic"`` today), not a per-row source.
"""

from __future__ import annotations

import datetime
from typing import Any, Literal, Optional, Sequence

from pydantic import BaseModel

from backend.infrastructure.review_service import is_official_source_url

ProvenanceOrigin = Literal["synthetic", "real", "mixed", "user_input", "unverified"]
ProvenanceSourceKind = Literal[
    "official",
    "news",
    "user_entered",
    "seed",
    "model_output",
    "unknown",
]
TrainingDataOrigin = Literal["synthetic", "real", "mixed", "unverified"]

# Current training dataset origin. Will later be read from the trained model's metadata.
CURRENT_TRAINING_DATA_ORIGIN: TrainingDataOrigin = "synthetic"


class ProvenanceBlock(BaseModel):
    """Consistent, additive provenance metadata for row-level API responses."""

    origin: ProvenanceOrigin = "unverified"
    source_kind: ProvenanceSourceKind = "unknown"
    source_name: Optional[str] = None
    source_url: Optional[str] = None
    source_is_official: bool = False
    verified: bool = False
    as_of: Optional[str] = None
    is_sample: bool = False


class ComputedProvenanceBlock(ProvenanceBlock):
    """Provenance metadata for computed / ML / rule-engine responses."""

    model_variant: Optional[str] = None
    training_data_origin: Optional[TrainingDataOrigin] = None


def _iso_date(value: Optional[datetime.date | datetime.datetime | str]) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime.datetime):
        return value.date().isoformat()
    if isinstance(value, datetime.date):
        return value.isoformat()
    cleaned = str(value).strip()
    return cleaned or None


def _clean_str(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned or None


def build_default_provenance(
    *,
    source_name: Optional[str] = None,
    source_url: Optional[str] = None,
    as_of: Optional[datetime.date | datetime.datetime | str] = None,
    is_sample: bool = False,
) -> ProvenanceBlock:
    """Fallback provenance block: always ``origin='unverified'`` (never ``'real'``)."""
    cleaned_url = _clean_str(source_url)
    official = False if is_sample else is_official_source_url(cleaned_url)
    return ProvenanceBlock(
        origin="synthetic" if is_sample else "unverified",
        source_kind="seed" if is_sample else ("official" if official else "unknown"),
        source_name=_clean_str(source_name),
        source_url=cleaned_url,
        source_is_official=official,
        verified=False,
        as_of=_iso_date(as_of),
        is_sample=bool(is_sample),
    )


def build_locality_provenance(
    *,
    as_of: Optional[datetime.date | datetime.datetime | str] = None,
    is_synthetic: bool = True,
) -> ProvenanceBlock:
    """Provenance for ``GET /api/v1/localities`` rows (currently synthetic parcels mean)."""
    if is_synthetic:
        return ProvenanceBlock(
            origin="synthetic",
            source_kind="seed",
            source_name="Synthetic Madurai parcels dataset",
            source_url=None,
            source_is_official=False,
            verified=False,
            as_of=_iso_date(as_of),
            is_sample=False,
        )
    return build_default_provenance(as_of=as_of)


def build_comparable_parcel_provenance(
    *,
    is_synthetic: bool = True,
    as_of: Optional[datetime.date | datetime.datetime | str] = None,
) -> ProvenanceBlock:
    """Provenance for comparable parcel rows inside valuation responses."""
    if is_synthetic:
        return ProvenanceBlock(
            origin="synthetic",
            source_kind="seed",
            source_name="Synthetic Madurai parcels dataset",
            source_url=None,
            source_is_official=False,
            verified=False,
            as_of=_iso_date(as_of),
            is_sample=False,
        )
    return build_default_provenance(as_of=as_of)


def build_infrastructure_project_provenance(
    *,
    source_kind_raw: Optional[str] = None,
    is_synthetic: bool = True,
    verified: bool = False,
    source_authority: Optional[str] = None,
    source_url: Optional[str] = None,
    as_of: Optional[datetime.date | datetime.datetime | str] = None,
) -> ProvenanceBlock:
    """Provenance for ``GET /api/v1/infrastructure/projects`` items."""
    cleaned_url = _clean_str(source_url)
    cleaned_name = _clean_str(source_authority)
    is_seed = bool(is_synthetic) or (source_kind_raw == "seed")

    if is_seed:
        return ProvenanceBlock(
            origin="synthetic",
            source_kind="seed",
            source_name=cleaned_name or "Seeded Madurai project snapshot",
            source_url=cleaned_url,
            source_is_official=False,
            verified=False,
            as_of=_iso_date(as_of),
            is_sample=False,
        )

    official = is_official_source_url(cleaned_url)
    if official:
        sk: ProvenanceSourceKind = "official"
    elif cleaned_url:
        sk = "news"
    else:
        sk = "unknown"

    reviewer_approved = source_kind_raw == "approved_notice"
    return ProvenanceBlock(
        origin="unverified",
        source_kind=sk,
        source_name=cleaned_name,
        source_url=cleaned_url,
        source_is_official=official,
        verified=reviewer_approved,
        as_of=_iso_date(as_of),
        is_sample=False,
    )


def build_notice_provenance(
    *,
    is_sample: bool = False,
    review_status: Optional[str] = None,
    source_name: Optional[str] = None,
    source_url: Optional[str] = None,
    published_date: Optional[datetime.date | datetime.datetime | str] = None,
) -> ProvenanceBlock:
    """Provenance for ``/api/v1/infrastructure/notices*`` rows."""
    cleaned_url = _clean_str(source_url)
    cleaned_name = _clean_str(source_name)

    if is_sample:
        return ProvenanceBlock(
            origin="synthetic",
            source_kind="seed",
            source_name=cleaned_name,
            source_url=cleaned_url,
            source_is_official=False,
            verified=False,
            as_of=_iso_date(published_date),
            is_sample=True,
        )

    official = is_official_source_url(cleaned_url)
    if official:
        sk: ProvenanceSourceKind = "official"
    elif cleaned_url:
        sk = "news"
    else:
        sk = "unknown"

    return ProvenanceBlock(
        origin="unverified",
        source_kind=sk,
        source_name=cleaned_name,
        source_url=cleaned_url,
        source_is_official=official,
        verified=(str(review_status or "").strip().lower() == "approved"),
        as_of=_iso_date(published_date),
        is_sample=False,
    )


def build_guideline_row_provenance(
    *,
    is_sample: bool = False,
    source_note: Optional[str] = None,
    source_url: Optional[str] = None,
    as_of_date: Optional[datetime.date | datetime.datetime | str] = None,
) -> ProvenanceBlock:
    """Provenance for ``GET/POST /api/v1/guideline-values`` rows."""
    cleaned_url = _clean_str(source_url)
    cleaned_note = _clean_str(source_note)

    if is_sample:
        return ProvenanceBlock(
            origin="synthetic",
            source_kind="seed",
            source_name=cleaned_note,
            source_url=cleaned_url,
            source_is_official=False,
            verified=False,
            as_of=_iso_date(as_of_date),
            is_sample=True,
        )

    official = is_official_source_url(cleaned_url)
    if official:
        sk: ProvenanceSourceKind = "official"
    elif cleaned_url:
        sk = "unknown"
    else:
        sk = "user_entered"

    return ProvenanceBlock(
        origin="unverified",
        source_kind=sk,
        source_name=cleaned_note,
        source_url=cleaned_url,
        source_is_official=official,
        verified=False,
        as_of=_iso_date(as_of_date),
        is_sample=False,
    )


def build_guideline_summary_provenance(
    selected_rows: Sequence[Any],
    *,
    as_of_date: Optional[datetime.date | datetime.datetime | str] = None,
) -> ProvenanceBlock:
    """Provenance for aggregated ``GuidelineComparisonBlock`` in valuation endpoints.

    Marks ``source_is_official=True`` only when at least one selected row has a URL
    AND every non-empty URL across the selected rows passes ``is_official_source_url``.
    """
    if not selected_rows:
        return build_default_provenance()

    urls = [_clean_str(getattr(r, "source_url", None)) for r in selected_rows]
    non_empty_urls = [u for u in urls if u]
    notes = [_clean_str(getattr(r, "source_note", None)) for r in selected_rows]
    first_note = next((n for n in notes if n), None)
    first_url = non_empty_urls[0] if non_empty_urls else None

    official = bool(non_empty_urls) and all(
        is_official_source_url(u) for u in non_empty_urls
    )
    if official:
        sk: ProvenanceSourceKind = "official"
    elif non_empty_urls:
        sk = "unknown"
    else:
        sk = "user_entered"

    return ProvenanceBlock(
        origin="unverified",
        source_kind=sk,
        source_name=first_note,
        source_url=first_url,
        source_is_official=official,
        verified=False,
        as_of=_iso_date(as_of_date),
        is_sample=False,
    )


def build_document_provenance(
    *,
    review_status: Optional[str] = None,
    upload_timestamp: Optional[datetime.date | datetime.datetime | str] = None,
    source_name: str = "Uploaded Patta/Chitta document",
) -> ProvenanceBlock:
    """Provenance for ``/api/v1/documents/*`` user-uploaded OCR records.

    ``verified`` is always ``False`` here: user confirmation is exposed via
    ``review_status`` on the document response and never maps to reviewer approval.
    """
    _ = review_status
    return ProvenanceBlock(
        origin="user_input",
        source_kind="user_entered",
        source_name=source_name,
        source_url=None,
        source_is_official=False,
        verified=False,
        as_of=_iso_date(upload_timestamp),
        is_sample=False,
    )


def build_computed_provenance(
    *,
    model_variant: Optional[str] = None,
    model_name: Optional[str] = "LightGBM",
    training_data_origin: Optional[TrainingDataOrigin] = CURRENT_TRAINING_DATA_ORIGIN,
    as_of: Optional[datetime.date | datetime.datetime | str] = None,
) -> ComputedProvenanceBlock:
    """Provenance for computed / ML / rule-based API responses.

    Never emits ``origin='real'`` today; defaults unknown training origin to ``'unverified'``.
    """
    safe_training_origin: Optional[TrainingDataOrigin]
    if training_data_origin in ("synthetic", "mixed", "unverified"):
        safe_training_origin = training_data_origin
    elif training_data_origin is None:
        safe_training_origin = None
    else:
        # Guardrail: 'real' requires explicit real-data switch (future phase)
        safe_training_origin = "unverified"

    block_origin: ProvenanceOrigin = (
        safe_training_origin if safe_training_origin is not None else "unverified"
    )
    return ComputedProvenanceBlock(
        origin=block_origin,
        source_kind="model_output",
        source_name=_clean_str(model_name),
        source_url=None,
        source_is_official=False,
        verified=False,
        as_of=_iso_date(as_of),
        is_sample=False,
        model_variant=_clean_str(model_variant),
        training_data_origin=safe_training_origin,
    )


def build_config_rates_provenance(
    *,
    verified: bool = False,
    source_name: str = "Tamil Nadu Registration fee config (config.yaml)",
    source_url: Optional[str] = None,
    as_of: Optional[datetime.date | datetime.datetime | str] = None,
) -> ProvenanceBlock:
    """Provenance for config-driven statutory fee rates (not user input or synthetic data).

    ``verified`` reflects the explicit config flag only. ``origin`` stays ``'unverified'``
    so this builder never prematurely claims ``'real'``.
    """
    cleaned_url = _clean_str(source_url)
    official = is_official_source_url(cleaned_url)
    return ProvenanceBlock(
        origin="unverified",
        source_kind="official" if official else "unknown",
        source_name=_clean_str(source_name),
        source_url=cleaned_url,
        source_is_official=official,
        verified=bool(verified),
        as_of=_iso_date(as_of),
        is_sample=False,
    )
