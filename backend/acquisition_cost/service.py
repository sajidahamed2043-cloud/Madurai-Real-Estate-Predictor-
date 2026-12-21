"""Config loader and exact Decimal acquisition cost calculator for plain land sale deeds.

Rounding rule:
- All monetary arithmetic uses ``decimal.Decimal`` (inputs converted via ``Decimal(str(x))``).
- ``price_value``, ``guideline_value``, ``duty_base``, ``stamp_duty_amount``, and
  ``registration_fee_amount`` are each rounded to whole rupees using ``ROUND_HALF_UP``.
- ``total_govt_charges = stamp_duty_amount + registration_fee_amount``.
- ``total_acquisition_cost = price_value + total_govt_charges``.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Mapping, Optional

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"
_WHOLE_RUPEE = Decimal("1")
_HUNDRED = Decimal("100")

SCOPE_NOTES: tuple[str, ...] = (
    "Applies to plain land sale deeds only.",
    "Does not cover woman-buyer, SC/ST, or other government duty concessions or exemptions.",
    "Does not cover first-sale apartment composite-value rules.",
    "Does not include document writer charges, encumbrance certificate, patta transfer, or legal fees.",
    "Does not include GST on construction or under-construction properties.",
)


class AcquisitionCostNotConfiguredError(ValueError):
    """Raised when the ``acquisition_costs`` section is absent from config.yaml."""


@dataclass(frozen=True)
class AcquisitionCostConfig:
    """Validated config values for Tamil Nadu land sale deed stamp duty & registration fee."""

    stamp_duty_pct: Decimal
    registration_fee_pct: Decimal
    verified: bool
    as_of: Optional[str]
    source_url: Optional[str]
    note: str


def _parse_rate_pct(mapping: Mapping[str, Any], key: str, source_label: str) -> Decimal:
    if key not in mapping:
        raise ValueError(f"Missing required config key '{key}' in {source_label}.")
    raw = mapping[key]
    if isinstance(raw, bool) or not isinstance(raw, (int, float, Decimal)):
        raise ValueError(
            f"Config key '{key}' must be numeric in {source_label}; got {raw!r}."
        )
    try:
        dec = Decimal(str(raw))
    except InvalidOperation as exc:
        raise ValueError(
            f"Config key '{key}' is not a valid decimal in {source_label}; got {raw!r}."
        ) from exc
    if not dec.is_finite() or dec < Decimal("0") or dec > _HUNDRED:
        raise ValueError(
            f"Config key '{key}' must be between 0 and 100 in {source_label}; got {raw!r}."
        )
    return dec


def parse_acquisition_cost_config(
    raw: Mapping[str, Any],
    source_label: str = "config.yaml",
) -> AcquisitionCostConfig:
    """Parse and strictly validate the ``acquisition_costs`` section."""
    if not isinstance(raw, Mapping) or "acquisition_costs" not in raw:
        raise AcquisitionCostNotConfiguredError(
            f"Missing 'acquisition_costs' section in {source_label}."
        )
    section = raw.get("acquisition_costs")
    if section is None or not isinstance(section, Mapping):
        raise AcquisitionCostNotConfiguredError(
            f"Missing or invalid 'acquisition_costs' section in {source_label}."
        )

    label = f"{source_label}.acquisition_costs"
    stamp_duty_pct = _parse_rate_pct(section, "stamp_duty_pct", label)
    registration_fee_pct = _parse_rate_pct(section, "registration_fee_pct", label)

    verified_raw = section.get("verified", False)
    if not isinstance(verified_raw, bool):
        raise ValueError(
            f"Config key 'verified' must be a boolean in {label}; got {verified_raw!r}."
        )

    as_of_raw = section.get("as_of")
    as_of = str(as_of_raw).strip() if as_of_raw is not None and str(as_of_raw).strip() else None

    source_url_raw = section.get("source_url")
    source_url = (
        str(source_url_raw).strip()
        if source_url_raw is not None and str(source_url_raw).strip()
        else None
    )

    note_raw = section.get("note", "")
    note = str(note_raw).strip() if note_raw is not None else ""

    return AcquisitionCostConfig(
        stamp_duty_pct=stamp_duty_pct,
        registration_fee_pct=registration_fee_pct,
        verified=verified_raw,
        as_of=as_of,
        source_url=source_url,
        note=note,
    )


def load_acquisition_cost_config(
    config_path: str | Path | None = None,
) -> AcquisitionCostConfig:
    """Load and validate ``acquisition_costs`` from ``config.yaml`` (no hardcoded fallback)."""
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    if not path.is_file():
        raise AcquisitionCostNotConfiguredError(f"Configuration file not found: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return parse_acquisition_cost_config(raw, source_label=str(path))


def _to_positive_decimal(value: Any, name: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
        raise ValueError(f"{name} must be a positive number; got {value!r}.")
    try:
        dec = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError(f"{name} must be a valid decimal number; got {value!r}.") from exc
    if not dec.is_finite() or dec <= Decimal("0"):
        raise ValueError(f"{name} must be finite and greater than 0; got {value!r}.")
    return dec


def _round_rupee(value: Decimal) -> int:
    return int(value.quantize(_WHOLE_RUPEE, rounding=ROUND_HALF_UP))


def calculate_acquisition_cost(
    *,
    price_per_sqft: int | float | str | Decimal,
    area_sqft: int | float | str | Decimal,
    stamp_duty_pct: int | float | str | Decimal,
    registration_fee_pct: int | float | str | Decimal,
    guideline_value_per_sqft: Optional[int | float | str | Decimal] = None,
) -> dict[str, Any]:
    """Compute exact whole-rupee acquisition cost breakdown using ``Decimal``.

    Duty and registration fee are charged on ``max(price_value, guideline_value)``.
    When ``guideline_value_per_sqft`` is ``None``, charges are computed on ``price_value``
    only and ``guideline_missing`` is set to ``True``.
    """
    price_rate = _to_positive_decimal(price_per_sqft, "price_per_sqft")
    area = _to_positive_decimal(area_sqft, "area_sqft")
    sd_pct = Decimal(str(stamp_duty_pct))
    reg_pct = Decimal(str(registration_fee_pct))
    if not sd_pct.is_finite() or sd_pct < Decimal("0") or sd_pct > _HUNDRED:
        raise ValueError(f"stamp_duty_pct must be between 0 and 100; got {stamp_duty_pct!r}.")
    if not reg_pct.is_finite() or reg_pct < Decimal("0") or reg_pct > _HUNDRED:
        raise ValueError(
            f"registration_fee_pct must be between 0 and 100; got {registration_fee_pct!r}."
        )

    price_value_exact = price_rate * area
    price_value = _round_rupee(price_value_exact)

    guideline_missing = guideline_value_per_sqft is None
    guideline_value: Optional[int] = None
    if not guideline_missing:
        guide_rate = _to_positive_decimal(guideline_value_per_sqft, "guideline_value_per_sqft")
        guideline_value_exact = guide_rate * area
        guideline_value = _round_rupee(guideline_value_exact)
        if guideline_value > price_value:
            duty_base = guideline_value
            duty_base_source = "guideline"
        else:
            duty_base = price_value
            duty_base_source = "price"
    else:
        duty_base = price_value
        duty_base_source = "price"

    duty_base_dec = Decimal(duty_base)
    stamp_duty_amount = _round_rupee(duty_base_dec * sd_pct / _HUNDRED)
    registration_fee_amount = _round_rupee(duty_base_dec * reg_pct / _HUNDRED)
    total_govt_charges = stamp_duty_amount + registration_fee_amount
    total_acquisition_cost = price_value + total_govt_charges

    return {
        "price_value": price_value,
        "guideline_value": guideline_value,
        "duty_base": duty_base,
        "duty_base_source": duty_base_source,
        "stamp_duty_amount": stamp_duty_amount,
        "registration_fee_amount": registration_fee_amount,
        "total_govt_charges": total_govt_charges,
        "total_acquisition_cost": total_acquisition_cost,
        "guideline_missing": guideline_missing,
        "rounding_rule": "ROUND_HALF_UP to whole INR",
    }
