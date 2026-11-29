"""Consistency comparison between OCR-extracted document fields and user-entered values."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Mapping, Optional

from .fields import parse_area_string

CHECKED_FIELDS: tuple[str, ...] = ("locality", "survey_number", "area", "classification")
AREA_TOLERANCE = 1e-4


@dataclass(frozen=True)
class FieldCheck:
    """Comparison outcome for a single field between document OCR and user input."""

    field: str
    extracted: Any
    entered: Any
    status: str  # match | mismatch | missing_in_document | missing_in_user | unit_mismatch

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _coerce_area(value: Any) -> Optional[tuple[float, str]]:
    if value is None or value == "":
        return None
    if isinstance(value, (tuple, list)) and len(value) == 2:
        try:
            return (float(value[0]), str(value[1]).strip().lower())
        except (TypeError, ValueError):
            return None
    if isinstance(value, Mapping) and "value" in value and "unit" in value:
        try:
            return (float(value["value"]), str(value["unit"]).strip().lower())
        except (TypeError, ValueError):
            return None
    if isinstance(value, str):
        return parse_area_string(value)
    return None


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False


def _compare_area(extracted: Any, entered: Any) -> str:
    ext_area = _coerce_area(extracted)
    ent_area = _coerce_area(entered)
    if ext_area is None and ent_area is None:
        return "missing_in_document"
    if ext_area is None:
        return "missing_in_document"
    if ent_area is None:
        return "missing_in_user"

    ext_val, ext_unit = ext_area
    ent_val, ent_unit = ent_area
    if ext_unit != ent_unit:
        return "unit_mismatch"
    if math.isclose(ext_val, ent_val, rel_tol=0.0, abs_tol=AREA_TOLERANCE):
        return "match"
    return "mismatch"


def _compare_text(extracted: Any, entered: Any) -> str:
    if _is_missing(extracted):
        return "missing_in_document"
    if _is_missing(entered):
        return "missing_in_user"
    if str(extracted).strip().lower() == str(entered).strip().lower():
        return "match"
    return "mismatch"


def compare_fields(
    extracted: Mapping[str, Any],
    user_entries: Mapping[str, Any],
) -> list[FieldCheck]:
    """Compare extracted document fields against user-entered fields.

    Returns a list of ``FieldCheck`` items for ``locality``, ``survey_number``,
    ``area``, and ``classification``. Area values are only compared when units match;
    differing units yield ``status='unit_mismatch'``.
    """
    checks: list[FieldCheck] = []
    for field in CHECKED_FIELDS:
        ext_val = extracted.get(field)
        ent_val = user_entries.get(field)
        if field == "area":
            status = _compare_area(ext_val, ent_val)
        else:
            status = _compare_text(ext_val, ent_val)
        checks.append(FieldCheck(field=field, extracted=ext_val, entered=ent_val, status=status))
    return checks
