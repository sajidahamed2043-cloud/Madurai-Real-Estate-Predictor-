"""Pure-function rule-based consistency screening for confirmed patta/chitta documents.

Compares extracted document fields against user-entered valuation inputs.
Produces neutral, factual checks only — no legal-validity or authenticity claims,
and never accesses, logs, or returns owner/personal information.
"""

from __future__ import annotations

import math
import re
from typing import Any, Mapping, Optional

from rapidfuzz import fuzz

from backend.doc_screening.config import DocScreeningConfig, load_doc_screening_config
from backend.documents.pipeline import match_locality_fuzzy

STATUS_MATCHED = "Matched"
STATUS_NEEDS_ATTENTION = "Needs attention"
STATUS_CANNOT_VERIFY = "Cannot verify"

SCREENING_DISCLAIMER = (
    "Consistency check of the extracted text against what you entered. "
    "It does not verify legal title or document authenticity."
)

_FIELD_LABELS: dict[str, str] = {
    "locality_name": "locality",
    "survey_number": "survey number",
    "extracted_area_value": "area value",
    "extracted_area_unit": "area unit",
    "land_classification": "land classification",
}

_CHECK_SPECS: tuple[tuple[str, str], ...] = (
    ("locality_match", "Locality consistency"),
    ("area_consistency", "Area consistency"),
    ("land_classification", "Land classification vs land type"),
    ("survey_number_format", "Survey number format"),
    ("required_fields", "Required fields completeness"),
)


def _norm(val: Any) -> str:
    if val is None:
        return ""
    return " ".join(str(val).strip().lower().split())


def _fmt_num(val: float) -> str:
    if float(val).is_integer():
        return f"{int(val):,}"
    return f"{val:,.1f}"


def _check_locality(
    doc: Mapping[str, Any],
    entered: Mapping[str, Any],
    cfg: DocScreeningConfig,
) -> dict[str, str]:
    entered_loc = str(entered.get("locality_name") or "").strip()
    doc_loc = str(doc.get("locality_name") or "").strip()

    # Fallback: try fuzzy matching against redacted OCR text if structured locality is missing
    if not doc_loc and doc.get("redacted_ocr_text"):
        fuzzy_res = match_locality_fuzzy(
            str(doc["redacted_ocr_text"]),
            threshold=cfg.fuzzy_locality_threshold,
        )
        if fuzzy_res.locality_name:
            is_short = len(fuzzy_res.locality_name.strip()) <= cfg.short_locality_max_chars
            if not is_short or fuzzy_res.method == "exact" or fuzzy_res.score >= cfg.short_locality_fuzzy_threshold:
                doc_loc = fuzzy_res.locality_name

    if not entered_loc:
        return {
            "id": "locality_match",
            "label": "Locality consistency",
            "status": STATUS_CANNOT_VERIFY,
            "detail": "No locality was provided in the valuation inputs.",
        }
    if not doc_loc:
        return {
            "id": "locality_match",
            "label": "Locality consistency",
            "status": STATUS_CANNOT_VERIFY,
            "detail": "No locality was extracted from the document.",
        }

    score = float(fuzz.ratio(_norm(doc_loc), _norm(entered_loc)))
    if score >= cfg.fuzzy_locality_threshold:
        if _norm(doc_loc) == _norm(entered_loc):
            detail = f"Document locality '{doc_loc}' matches entered '{entered_loc}'."
        else:
            detail = (
                f"Document locality '{doc_loc}' matches entered '{entered_loc}' "
                f"(similarity {score:.0f}%)."
            )
        return {
            "id": "locality_match",
            "label": "Locality consistency",
            "status": STATUS_MATCHED,
            "detail": detail,
        }

    return {
        "id": "locality_match",
        "label": "Locality consistency",
        "status": STATUS_NEEDS_ATTENTION,
        "detail": (
            f"Document locality '{doc_loc}' differs from entered '{entered_loc}' "
            f"(similarity {score:.0f}%, threshold {cfg.fuzzy_locality_threshold:.0f}%)."
        ),
    }


def _check_area(
    doc: Mapping[str, Any],
    entered: Mapping[str, Any],
    cfg: DocScreeningConfig,
) -> dict[str, str]:
    raw_val = doc.get("extracted_area_value")
    raw_unit = _norm(doc.get("extracted_area_unit"))
    entered_area_raw = entered.get("area_sqft")

    if raw_val is None or not raw_unit:
        return {
            "id": "area_consistency",
            "label": "Area consistency",
            "status": STATUS_CANNOT_VERIFY,
            "detail": "Document area value or unit was not extracted.",
        }
    try:
        doc_val = float(raw_val)
    except (TypeError, ValueError):
        return {
            "id": "area_consistency",
            "label": "Area consistency",
            "status": STATUS_CANNOT_VERIFY,
            "detail": "Document area value could not be parsed as a number.",
        }
    if not math.isfinite(doc_val) or doc_val <= 0.0:
        return {
            "id": "area_consistency",
            "label": "Area consistency",
            "status": STATUS_CANNOT_VERIFY,
            "detail": "Document area value is not a positive number.",
        }

    factor = cfg.unit_to_sqft_factors.get(raw_unit)
    if factor is None:
        return {
            "id": "area_consistency",
            "label": "Area consistency",
            "status": STATUS_CANNOT_VERIFY,
            "detail": f"Document area unit '{raw_unit}' is not configured for sq ft conversion.",
        }

    if entered_area_raw is None:
        return {
            "id": "area_consistency",
            "label": "Area consistency",
            "status": STATUS_CANNOT_VERIFY,
            "detail": "No entered area in sq ft was provided.",
        }
    try:
        entered_sqft = float(entered_area_raw)
    except (TypeError, ValueError):
        return {
            "id": "area_consistency",
            "label": "Area consistency",
            "status": STATUS_CANNOT_VERIFY,
            "detail": "Entered area could not be parsed as a number.",
        }
    if not math.isfinite(entered_sqft) or entered_sqft <= 0.0:
        return {
            "id": "area_consistency",
            "label": "Area consistency",
            "status": STATUS_CANNOT_VERIFY,
            "detail": "Entered area must be a positive number.",
        }

    doc_sqft = doc_val * factor
    diff_pct = abs(doc_sqft - entered_sqft) / entered_sqft * 100.0
    unit_note = "" if raw_unit == "sqft" else f" ({_fmt_num(doc_val)} {raw_unit})"

    if diff_pct <= cfg.area_tolerance_pct + 1e-9:
        return {
            "id": "area_consistency",
            "label": "Area consistency",
            "status": STATUS_MATCHED,
            "detail": (
                f"Document area {_fmt_num(doc_sqft)} sq ft{unit_note} vs entered "
                f"{_fmt_num(entered_sqft)} sq ft ({diff_pct:.1f}% difference, "
                f"within {cfg.area_tolerance_pct:g}% tolerance)."
            ),
        }

    return {
        "id": "area_consistency",
        "label": "Area consistency",
        "status": STATUS_NEEDS_ATTENTION,
        "detail": (
            f"Document area {_fmt_num(doc_sqft)} sq ft{unit_note} vs entered "
            f"{_fmt_num(entered_sqft)} sq ft ({diff_pct:.1f}% difference, "
            f"exceeds {cfg.area_tolerance_pct:g}% tolerance)."
        ),
    }


def _check_land_classification(
    doc: Mapping[str, Any],
    entered: Mapping[str, Any],
    cfg: DocScreeningConfig,
) -> dict[str, str]:
    raw_class = str(doc.get("land_classification") or "").strip()
    entered_lt = _norm(entered.get("land_type"))

    if not entered_lt:
        return {
            "id": "land_classification",
            "label": "Land classification vs land type",
            "status": STATUS_CANNOT_VERIFY,
            "detail": "No land type was provided in the valuation inputs.",
        }
    if not raw_class:
        return {
            "id": "land_classification",
            "label": "Land classification vs land type",
            "status": STATUS_CANNOT_VERIFY,
            "detail": "No land classification was extracted from the document.",
        }

    mapped = cfg.land_classification_map.get(_norm(raw_class))
    if mapped is None:
        return {
            "id": "land_classification",
            "label": "Land classification vs land type",
            "status": STATUS_CANNOT_VERIFY,
            "detail": (
                f"Document classification '{raw_class}' is not mapped to a valuation land type."
            ),
        }

    if mapped == entered_lt:
        return {
            "id": "land_classification",
            "label": "Land classification vs land type",
            "status": STATUS_MATCHED,
            "detail": (
                f"Document classification '{raw_class}' maps to '{mapped}', "
                f"matching entered '{entered_lt}'."
            ),
        }

    return {
        "id": "land_classification",
        "label": "Land classification vs land type",
        "status": STATUS_NEEDS_ATTENTION,
        "detail": (
            f"Document classification '{raw_class}' maps to '{mapped}', "
            f"which differs from entered '{entered_lt}'."
        ),
    }


def _check_survey_number(
    doc: Mapping[str, Any],
    cfg: DocScreeningConfig,
) -> dict[str, str]:
    raw_survey = str(doc.get("survey_number") or "").strip()
    if not raw_survey:
        return {
            "id": "survey_number_format",
            "label": "Survey number format",
            "status": STATUS_CANNOT_VERIFY,
            "detail": "No survey number was extracted from the document.",
        }

    if re.fullmatch(cfg.survey_number_pattern, raw_survey):
        return {
            "id": "survey_number_format",
            "label": "Survey number format",
            "status": STATUS_MATCHED,
            "detail": (
                f"Survey number '{raw_survey}' matches expected format (format check only; "
                "not checked against any registry)."
            ),
        }

    return {
        "id": "survey_number_format",
        "label": "Survey number format",
        "status": STATUS_NEEDS_ATTENTION,
        "detail": (
            f"Survey number '{raw_survey}' has an unexpected format "
            "(format check only; review against the original scan)."
        ),
    }


def _check_required_fields(
    doc: Mapping[str, Any],
    cfg: DocScreeningConfig,
) -> dict[str, str]:
    missing: list[str] = []
    for field in cfg.required_fields:
        val = doc.get(field)
        if val is None or (isinstance(val, str) and not val.strip()):
            missing.append(_FIELD_LABELS.get(field, field))

    if not missing:
        return {
            "id": "required_fields",
            "label": "Required fields completeness",
            "status": STATUS_MATCHED,
            "detail": f"All {len(cfg.required_fields)} expected document fields are present.",
        }

    if len(missing) == len(cfg.required_fields):
        return {
            "id": "required_fields",
            "label": "Required fields completeness",
            "status": STATUS_CANNOT_VERIFY,
            "detail": "None of the expected document fields were extracted.",
        }

    return {
        "id": "required_fields",
        "label": "Required fields completeness",
        "status": STATUS_NEEDS_ATTENTION,
        "detail": f"Missing extracted field(s): {', '.join(missing)}.",
    }


def screen_document(
    doc: Mapping[str, Any],
    entered: Mapping[str, Any],
    *,
    config: Optional[DocScreeningConfig] = None,
) -> dict[str, Any]:
    """Run rule-based consistency checks between a patta/chitta document and entered valuation inputs.

    If ``doc['review_status'] != 'confirmed'``, every check returns ``Cannot verify``
    with a note to confirm extracted fields first.
    Never reads, logs, or returns owner or personal information.
    """
    cfg = config if config is not None else load_doc_screening_config()
    review_status = _norm(doc.get("review_status"))

    if review_status != "confirmed":
        checks = [
            {
                "id": check_id,
                "label": label,
                "status": STATUS_CANNOT_VERIFY,
                "detail": "Confirm extracted document fields before running consistency checks.",
            }
            for check_id, label in _CHECK_SPECS
        ]
    else:
        checks = [
            _check_locality(doc, entered, cfg),
            _check_area(doc, entered, cfg),
            _check_land_classification(doc, entered, cfg),
            _check_survey_number(doc, cfg),
            _check_required_fields(doc, cfg),
        ]

    summary = {
        "matched": sum(1 for c in checks if c["status"] == STATUS_MATCHED),
        "needs_attention": sum(1 for c in checks if c["status"] == STATUS_NEEDS_ATTENTION),
        "cannot_verify": sum(1 for c in checks if c["status"] == STATUS_CANNOT_VERIFY),
        "total": len(checks),
    }

    return {
        "checks": checks,
        "summary": summary,
        "disclaimer": SCREENING_DISCLAIMER,
    }
