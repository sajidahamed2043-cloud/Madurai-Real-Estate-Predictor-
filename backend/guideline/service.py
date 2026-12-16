"""Pure unit-conversion, comparison, and DB service helpers for guideline values."""

from __future__ import annotations

import datetime
import math
import statistics
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.locality import Locality
from app.services.provenance import build_guideline_summary_provenance
from backend.guideline.models import GuidelineValue, RateUnit, VALID_LAND_TYPES

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"


class GuidelineValidationError(ValueError):
    """Base typed validation error for guideline value operations."""


class UnknownLocalityError(GuidelineValidationError):
    """Raised when a locality_id or locality name cannot be resolved."""


class InvalidRateError(GuidelineValidationError):
    """Raised when rate_value is non-positive, non-finite, or non-numeric."""


class InvalidUnitError(GuidelineValidationError):
    """Raised when rate_unit is not in the configured unit_to_sqft_factors."""


def load_unit_factors(config_path: str | Path | None = None) -> dict[str, float]:
    """Load ``guideline_values.unit_to_sqft_factors`` from config.yaml (never hardcoded)."""
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    if not path.is_file():
        raise FileNotFoundError(f"Configuration file not found: {path}")

    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    gv_cfg = raw.get("guideline_values")
    if not isinstance(gv_cfg, dict) or not isinstance(gv_cfg.get("unit_to_sqft_factors"), dict):
        raise ValueError(f"Missing 'guideline_values.unit_to_sqft_factors' in {path}.")

    factors: dict[str, float] = {}
    for unit_key, val in gv_cfg["unit_to_sqft_factors"].items():
        num = float(val)
        if not math.isfinite(num) or num <= 0.0:
            raise ValueError(f"Unit factor for '{unit_key}' must be finite and > 0; got {val!r}.")
        factors[str(unit_key).strip().lower()] = num

    for required in RateUnit:
        if required.value not in factors:
            raise ValueError(f"Missing required unit factor '{required.value}' in {path}.")
    return factors


def normalize_rate_to_sqft(
    rate_value: Any,
    rate_unit: str,
    *,
    unit_factors: Optional[Mapping[str, float]] = None,
    config_path: str | Path | None = None,
) -> float:
    """Convert ``rate_value`` in ``rate_unit`` to INR per sq ft using config factors."""
    if isinstance(rate_value, bool) or not isinstance(rate_value, (int, float)):
        raise InvalidRateError(f"rate_value must be a positive number; got {rate_value!r}.")
    val = float(rate_value)
    if not math.isfinite(val) or val <= 0.0:
        raise InvalidRateError(f"rate_value must be finite and > 0; got {rate_value!r}.")

    unit_norm = str(rate_unit or "").strip().lower()
    factors = dict(unit_factors) if unit_factors is not None else load_unit_factors(config_path)
    if unit_norm not in factors:
        allowed = ", ".join(sorted(factors.keys()))
        raise InvalidUnitError(f"Unsupported rate_unit {rate_unit!r}. Allowed: {allowed}.")

    return round(val / float(factors[unit_norm]), 4)


def ensure_guideline_table(session: Session) -> None:
    """Create ``guideline_values`` table if it does not yet exist."""
    GuidelineValue.__table__.create(bind=session.get_bind(), checkfirst=True)


def parse_iso_date(raw: Any) -> datetime.date:
    """Parse an ISO date string (YYYY-MM-DD) or datetime.date."""
    if isinstance(raw, datetime.date) and not isinstance(raw, datetime.datetime):
        return raw
    if isinstance(raw, datetime.datetime):
        return raw.date()
    text = str(raw or "").strip()
    if not text:
        raise GuidelineValidationError("as_of_date is required (YYYY-MM-DD).")
    try:
        return datetime.date.fromisoformat(text)
    except ValueError as exc:
        raise GuidelineValidationError(
            f"Invalid as_of_date {raw!r}; expected ISO YYYY-MM-DD."
        ) from exc


def create_guideline_value(
    session: Session,
    *,
    locality_id: int,
    street_name: str,
    rate_value: float,
    rate_unit: str,
    source_note: str,
    as_of_date: datetime.date | str,
    land_type: Optional[str] = None,
    source_url: Optional[str] = None,
    is_sample: bool = False,
    unit_factors: Optional[Mapping[str, float]] = None,
    commit: bool = True,
) -> GuidelineValue:
    """Validate, normalise, and insert a single ``GuidelineValue`` row."""
    ensure_guideline_table(session)

    loc = session.get(Locality, int(locality_id))
    if loc is None:
        raise UnknownLocalityError(f"Unknown locality_id={locality_id}.")

    cleaned_street = (street_name or "").strip()
    if not cleaned_street or len(cleaned_street) > 255:
        raise GuidelineValidationError("street_name must be between 1 and 255 characters.")

    cleaned_note = (source_note or "").strip()
    if not cleaned_note:
        raise GuidelineValidationError("source_note is required.")

    norm_land_type: Optional[str] = None
    if land_type is not None and str(land_type).strip():
        lt = str(land_type).strip().lower()
        if lt not in VALID_LAND_TYPES:
            raise GuidelineValidationError(
                f"Invalid land_type {land_type!r}. Allowed: {', '.join(VALID_LAND_TYPES)}."
            )
        norm_land_type = lt

    cleaned_url: Optional[str] = None
    if source_url is not None and str(source_url).strip():
        u = str(source_url).strip()
        if len(u) > 512:
            raise GuidelineValidationError("source_url must be at most 512 characters.")
        cleaned_url = u

    unit_norm = str(rate_unit or "").strip().lower()
    rate_per_sqft = normalize_rate_to_sqft(
        rate_value, unit_norm, unit_factors=unit_factors
    )
    parsed_date = parse_iso_date(as_of_date)

    row = GuidelineValue(
        locality_id=loc.id,
        street_name=cleaned_street,
        land_type=norm_land_type,
        rate_value=float(rate_value),
        rate_unit=unit_norm,
        rate_per_sqft=rate_per_sqft,
        source_url=cleaned_url,
        source_note=cleaned_note,
        as_of_date=parsed_date,
        is_sample=bool(is_sample),
    )
    session.add(row)
    if commit:
        session.commit()
        session.refresh(row)
    return row


def summarize_guideline_comparison(
    rows: Sequence[GuidelineValue],
    *,
    land_type: Optional[str] = None,
    asking_price_per_sqft: Optional[float] = None,
    predicted_price_per_sqft: Optional[float] = None,
    fallback_land_type: bool = False,
) -> dict[str, Any]:
    """Pure comparison summary over ``GuidelineValue`` rows for one locality.

    - Strictly ignores ``is_sample=True`` rows.
    - Land-type matching is strict by default: when ``land_type`` is provided and
      real rows exist for the locality but none match ``land_type``, returns
      ``available=False`` with note ``"No guideline rows for this land type in this locality."``.
    - When ``fallback_land_type=True`` and no rows match ``land_type``, falls back
      to all real rows for the locality and sets ``fallback_land_type_used=True``.
    - Returns ``available=False`` with all numeric fields ``None`` (never 0) if no
      applicable non-sample rows exist.
    - Sets ``low_support=True`` when fewer than 2 non-sample rows back the summary.
    - Neutral ratio wording only (never legal claims).
    """
    real_rows = [r for r in rows if not bool(r.is_sample)]

    asking_vs_estimate: Optional[float] = None
    if (
        asking_price_per_sqft is not None
        and predicted_price_per_sqft is not None
        and float(predicted_price_per_sqft) > 0.0
    ):
        asking_vs_estimate = round(
            float(asking_price_per_sqft) / float(predicted_price_per_sqft), 2
        )

    def _unavailable(note: str) -> dict[str, Any]:
        return {
            "available": False,
            "low_support": False,
            "has_source_url": False,
            "fallback_land_type_used": False,
            "median": None,
            "min": None,
            "max": None,
            "count": None,
            "as_of_date": None,
            "ratios": {
                "asking_vs_guideline": None,
                "estimate_vs_guideline": None,
                "asking_vs_estimate": asking_vs_estimate,
            },
            "note": note,
            "provenance": build_guideline_summary_provenance([]).model_dump(),
        }

    if not real_rows:
        return _unavailable("Guideline value not loaded for this locality.")

    selected = real_rows
    fallback_used = False
    if land_type:
        norm_lt = str(land_type).strip().lower()
        lt_matches = [r for r in real_rows if (r.land_type or "").lower() == norm_lt]
        if lt_matches:
            selected = lt_matches
        elif fallback_land_type:
            selected = real_rows
            fallback_used = True
        else:
            return _unavailable("No guideline rows for this land type in this locality.")

    rates = sorted(float(r.rate_per_sqft) for r in selected)
    median_rate = round(float(statistics.median(rates)), 2)
    min_rate = round(float(rates[0]), 2)
    max_rate = round(float(rates[-1]), 2)
    count = len(rates)
    latest_date = max(r.as_of_date for r in selected)
    has_source_url = any(bool((r.source_url or "").strip()) for r in selected)
    low_support = count < 2

    asking_vs_guideline: Optional[float] = None
    if asking_price_per_sqft is not None and median_rate > 0.0:
        asking_vs_guideline = round(float(asking_price_per_sqft) / median_rate, 2)

    estimate_vs_guideline: Optional[float] = None
    if predicted_price_per_sqft is not None and median_rate > 0.0:
        estimate_vs_guideline = round(float(predicted_price_per_sqft) / median_rate, 2)

    parts = []
    if asking_vs_guideline is not None:
        parts.append(f"Asking price is {asking_vs_guideline:.2f}x the guideline value.")
    if estimate_vs_guideline is not None:
        parts.append(f"Model estimate is {estimate_vs_guideline:.2f}x the guideline value.")
    if low_support:
        parts.append("Based on fewer than 2 street records (low support).")

    return {
        "available": True,
        "low_support": low_support,
        "has_source_url": has_source_url,
        "fallback_land_type_used": fallback_used,
        "median": median_rate,
        "min": min_rate,
        "max": max_rate,
        "count": count,
        "as_of_date": latest_date.isoformat(),
        "ratios": {
            "asking_vs_guideline": asking_vs_guideline,
            "estimate_vs_guideline": estimate_vs_guideline,
            "asking_vs_estimate": asking_vs_estimate,
        },
        "note": " ".join(parts) if parts else "Ratios compare prices against the locality median guideline value.",
        "provenance": build_guideline_summary_provenance(
            selected, as_of_date=latest_date
        ).model_dump(),
    }


def query_locality_guideline_summary(
    session: Session,
    *,
    locality_name: str,
    land_type: Optional[str] = None,
    asking_price_per_sqft: Optional[float] = None,
    predicted_price_per_sqft: Optional[float] = None,
    fallback_land_type: bool = False,
) -> dict[str, Any]:
    """Query non-sample guideline rows for ``locality_name`` and build the comparison block."""
    ensure_guideline_table(session)
    loc = session.scalar(
        select(Locality).where(Locality.name == locality_name)
    )
    if loc is None:
        rows: list[GuidelineValue] = []
    else:
        rows = list(
            session.scalars(
                select(GuidelineValue).where(
                    GuidelineValue.locality_id == loc.id,
                    GuidelineValue.is_sample.is_(False),
                )
            ).all()
        )
    return summarize_guideline_comparison(
        rows,
        land_type=land_type,
        asking_price_per_sqft=asking_price_per_sqft,
        predicted_price_per_sqft=predicted_price_per_sqft,
        fallback_land_type=fallback_land_type,
    )
