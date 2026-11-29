"""Document-assisted patta/chitta input validation package for Madurai Land Intelligence.

IMPORTANT DISCLAIMER:
This package validates INPUT CONSISTENCY only by comparing OCR-extracted fields from a
user-supplied patta/chitta scan against user-entered valuation inputs, followed by explicit
human review and confirmation. A ``document-verified`` label means the user reviewed and
confirmed the extracted fields; it does NOT verify document authenticity, legal title, or
ownership against official Tamil Nadu government registries.
"""

from __future__ import annotations

from .compare import CHECKED_FIELDS, FieldCheck, compare_fields
from .fields import (
    CLASSIFICATION_KEYWORDS,
    extract_all_fields,
    extract_area,
    extract_classification,
    extract_locality,
    extract_survey_number,
    load_locality_aliases,
    parse_area_string,
)
from .models import DocumentSubmission
from .ocr import extract_text, load_tesseract_cmd
from .review import REQUIRED_FIELDS, apply_user_corrections, build_review_payload

__all__ = [
    "CHECKED_FIELDS",
    "CLASSIFICATION_KEYWORDS",
    "DocumentSubmission",
    "FieldCheck",
    "REQUIRED_FIELDS",
    "apply_user_corrections",
    "build_review_payload",
    "compare_fields",
    "extract_all_fields",
    "extract_area",
    "extract_classification",
    "extract_locality",
    "extract_survey_number",
    "extract_text",
    "load_locality_aliases",
    "load_tesseract_cmd",
    "parse_area_string",
]
