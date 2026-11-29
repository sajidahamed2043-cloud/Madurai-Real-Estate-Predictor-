"""User review and explicit confirmation workflow for document-assisted validation.

A field is ``document-verified`` ONLY when the user has explicitly confirmed or corrected it.
Auto-extracted, unconfirmed fields NEVER count as document-verified.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Iterable, Mapping, Optional

REQUIRED_FIELDS: tuple[str, ...] = ("locality", "survey_number", "area", "classification")


def _has_value(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str) and not value.strip():
        return False
    return True


def build_review_payload(
    extracted: Mapping[str, Any],
    confidence_per_field: Optional[Mapping[str, float]] = None,
) -> dict[str, Any]:
    """Construct an unconfirmed review payload from auto-extracted fields.

    Every field starts with ``confirmed=False`` and ``document_verified=False``, and the
    overall payload starts with ``document_verified=False``.
    """
    conf_map = confidence_per_field or {}
    fields_payload: dict[str, dict[str, Any]] = {}
    for field in REQUIRED_FIELDS:
        value = extracted.get(field)
        conf = float(conf_map.get(field, 1.0 if _has_value(value) else 0.0))
        fields_payload[field] = {
            "extracted": value,
            "final": value,
            "confidence": round(max(0.0, min(1.0, conf)), 2),
            "confirmed": False,
            "document_verified": False,
        }

    return {
        "fields": fields_payload,
        "final_fields": {field: extracted.get(field) for field in REQUIRED_FIELDS},
        "document_verified": False,
    }


def apply_user_corrections(
    payload: Mapping[str, Any],
    corrections: Optional[Mapping[str, Any]] = None,
    confirmed_fields: Optional[Iterable[str]] = None,
    accept_all: bool = False,
) -> dict[str, Any]:
    """Apply explicit user corrections/confirmations and compute ``document_verified``.

    - Any field in ``corrections`` has its ``final`` value updated and is marked confirmed.
    - Any field in ``confirmed_fields`` (or all required fields when ``accept_all=True``)
      is marked confirmed if it has a non-empty final value.
    - A field is ``document_verified=True`` only if explicitly confirmed with a value.
    - Overall ``document_verified`` is ``True`` only when ALL required fields are
      ``document_verified=True``.
    """
    updated = deepcopy(dict(payload))
    fields_map: dict[str, dict[str, Any]] = updated.setdefault("fields", {})
    correction_map = dict(corrections or {})
    explicit_confirmed = set(confirmed_fields or ())

    for field in REQUIRED_FIELDS:
        entry = fields_map.setdefault(
            field,
            {
                "extracted": None,
                "final": None,
                "confidence": 0.0,
                "confirmed": False,
                "document_verified": False,
            },
        )
        if field in correction_map:
            entry["final"] = correction_map[field]
            entry["confirmed"] = _has_value(entry["final"])
        elif accept_all or field in explicit_confirmed:
            entry["confirmed"] = _has_value(entry["final"])

        entry["document_verified"] = bool(entry["confirmed"] and _has_value(entry["final"]))

    final_fields = {field: fields_map[field]["final"] for field in REQUIRED_FIELDS}
    all_verified = all(fields_map[field]["document_verified"] for field in REQUIRED_FIELDS)

    updated["final_fields"] = final_fields
    updated["document_verified"] = all_verified
    return updated
