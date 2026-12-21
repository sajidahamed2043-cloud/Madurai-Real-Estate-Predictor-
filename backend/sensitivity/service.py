"""Pure grid construction, classification, and batched prediction for sensitivity curves.

Rounding rule:
- Each raw LightGBM prediction is rounded to the nearest whole rupee using
  ``decimal.Decimal`` with ``ROUND_HALF_UP``.
- ``total_value`` is computed from the rounded whole-rupee ``price_per_sqft``
  multiplied by ``area_sqft`` (rounded half-up to whole rupees) so displayed
  values reconcile cleanly.
"""

from __future__ import annotations

import math
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Literal, Mapping, Sequence

import numpy as np
import pandas as pd

SensitivityVaryField = Literal["road_width", "area"]

_WHOLE_RUPEE = Decimal("1")
_DISCRETE_MAX_DISTINCT = 20
_CONTINUOUS_GRID_POINTS = 12
_LOG_SPACE_RATIO_THRESHOLD = 5.0
CURVE_SHAPE_TOLERANCE_PCT = 0.5

VARY_FEATURE_MAP: dict[str, tuple[str, str]] = {
    "road_width": ("road_width_ft", "ft"),
    "area": ("area_sqft", "sq ft"),
}


def _round_rupee(value: Any) -> int:
    return int(Decimal(str(value)).quantize(_WHOLE_RUPEE, rounding=ROUND_HALF_UP))


def _round_total(rounded_price_per_sqft: int, area_sqft: float | int) -> int:
    return int(
        (Decimal(rounded_price_per_sqft) * Decimal(str(area_sqft))).quantize(
            _WHOLE_RUPEE, rounding=ROUND_HALF_UP
        )
    )


def classify_curve_shape(
    values: Sequence[int | float],
    *,
    tolerance_pct: float = CURVE_SHAPE_TOLERANCE_PCT,
) -> Literal["monotone_increasing", "monotone_decreasing", "non_monotone", "flat"]:
    """Classify curve direction using cumulative range and drawdown, not single steps.

    - ``tol = max(values) * (tolerance_pct / 100)``.
    - ``flat``: total span ``max - min < tol``.
    - Otherwise ``net = last - first``. If ``abs(net) <= tol``, return ``non_monotone``.
    - Increasing (``net > tol``): track largest drop from any running peak; if
      ``max_drawdown <= tol`` return ``monotone_increasing``, else ``non_monotone``.
    - Decreasing (``net < -tol``): mirror using largest rise from any running trough.
    """
    if len(values) < 2:
        return "flat"
    nums = [float(v) for v in values]
    max_val = max(nums)
    min_val = min(nums)
    tol = abs(max_val) * (float(tolerance_pct) / 100.0)
    if (max_val - min_val) < tol:
        return "flat"

    net = nums[-1] - nums[0]
    if abs(net) <= tol:
        return "non_monotone"

    if net > 0.0:
        peak = nums[0]
        max_drop = 0.0
        for v in nums[1:]:
            if v > peak:
                peak = v
            else:
                max_drop = max(max_drop, peak - v)
        return "monotone_increasing" if max_drop <= tol else "non_monotone"

    trough = nums[0]
    max_rise = 0.0
    for v in nums[1:]:
        if v < trough:
            trough = v
        else:
            max_rise = max(max_rise, v - trough)
    return "monotone_decreasing" if max_rise <= tol else "non_monotone"


def build_sensitivity_grid(
    parcels_df: pd.DataFrame,
    vary: SensitivityVaryField,
    user_value: float,
) -> dict[str, Any]:
    """Build grid points inside the training range for ``road_width`` or ``area``."""
    if vary not in VARY_FEATURE_MAP:
        raise ValueError(f"Unsupported vary field: {vary!r}.")
    col_name, unit = VARY_FEATURE_MAP[vary]
    if col_name not in parcels_df.columns:
        raise ValueError(f"Column {col_name!r} missing from parcels dataset.")

    series = pd.to_numeric(parcels_df[col_name], errors="coerce").dropna()
    if series.empty:
        raise ValueError(f"No valid training values available for {col_name!r}.")

    t_min = float(series.min())
    t_max = float(series.max())
    p5 = float(series.quantile(0.05))
    p95 = float(series.quantile(0.95))

    distinct_vals = sorted(float(v) for v in series.unique())
    if len(distinct_vals) <= _DISCRETE_MAX_DISTINCT:
        grid_kind = "discrete"
        grid_points = [v for v in distinct_vals if t_min <= v <= t_max]
    elif p5 > 0 and p95 > p5 and (p95 / p5) > _LOG_SPACE_RATIO_THRESHOLD:
        grid_kind = "continuous_log"
        raw_grid = np.geomspace(p5, p95, num=_CONTINUOUS_GRID_POINTS)
        grid_points = sorted({round(float(v), 1) for v in raw_grid})
    else:
        grid_kind = "continuous_linear"
        raw_grid = np.linspace(p5, p95, num=_CONTINUOUS_GRID_POINTS)
        grid_points = sorted({round(float(v), 1) for v in raw_grid})

    user_val = float(user_value)
    in_range = t_min <= user_val <= t_max

    # Never extrapolate: only merge user's value into the plotted curve grid if it lies in range.
    if in_range:
        grid_points = sorted({*grid_points, user_val})

    return {
        "feature_col": col_name,
        "unit": unit,
        "grid_kind": grid_kind,
        "grid_points": grid_points,
        "user_value_in_range": in_range,
        "training_range": {
            "min": round(t_min, 2),
            "max": round(t_max, 2),
            "p5": round(p5, 2),
            "p95": round(p95, 2),
        },
    }


def compute_sensitivity_curve(
    *,
    model: Any,
    preprocessor: Any,
    parcels_df: pd.DataFrame,
    parcel_row: Mapping[str, Any],
    vary: SensitivityVaryField,
) -> dict[str, Any]:
    """Evaluate a one-at-a-time sensitivity curve in a single batched model.predict() call."""
    col_name, unit = VARY_FEATURE_MAP[vary]
    user_x = float(parcel_row[col_name])
    if not math.isfinite(user_x) or user_x <= 0:
        raise ValueError(f"{col_name} must be finite and greater than 0; got {user_x!r}.")

    grid_info = build_sensitivity_grid(parcels_df, vary, user_x)
    grid_xs: list[float] = grid_info["grid_points"]

    # Always append the user's exact row at the end of the single batch so we get
    # an exact match with /fair-price even when the user's value is out of range.
    rows: list[dict[str, Any]] = []
    for x_val in grid_xs:
        r = dict(parcel_row)
        r[col_name] = float(x_val)
        rows.append(r)

    user_row = dict(parcel_row)
    user_row[col_name] = user_x
    rows.append(user_row)

    batch_df = pd.DataFrame(rows)
    encoded = preprocessor.transform(batch_df)
    preds = model.predict(encoded)

    base_area = float(parcel_row["area_sqft"])
    points: list[dict[str, Any]] = []
    for idx, x_val in enumerate(grid_xs):
        rounded_rate = _round_rupee(float(preds[idx]))
        area_for_row = float(x_val) if vary == "area" else base_area
        total_val = _round_total(rounded_rate, area_for_row)
        points.append(
            {
                "x": float(x_val),
                "price_per_sqft": rounded_rate,
                "total_value": total_val,
            }
        )

    user_pred_rate = _round_rupee(float(preds[-1]))
    user_total = _round_total(user_pred_rate, base_area)

    curve_shape = classify_curve_shape([p["price_per_sqft"] for p in points])

    notes: list[str] = [
        "Shows how the model's estimate changes when only this single input varies.",
        "Reflects learned patterns in synthetic training data, not causal market rules.",
    ]
    if grid_info["grid_kind"] == "discrete":
        notes.append(
            f"Road width is discrete in the training data ({len(grid_xs)} observed values)."
        )
    elif grid_info["grid_kind"] == "continuous_log":
        notes.append("Plot area grid is log-spaced between the 5th and 95th training percentiles.")
    if curve_shape == "non_monotone":
        notes.append(
            "The model's curve is not smooth here; this reflects the training data, not a market rule."
        )
    if not grid_info["user_value_in_range"]:
        notes.append(
            "Your value is outside the range the model was trained on; the highlighted point is not reliable."
        )

    return {
        "vary": vary,
        "unit": unit,
        "grid_kind": grid_info["grid_kind"],
        "points": points,
        "user_point": {
            "x": user_x,
            "price_per_sqft": user_pred_rate,
            "total_value": user_total,
            "in_range": bool(grid_info["user_value_in_range"]),
        },
        "training_range": grid_info["training_range"],
        "curve_shape": curve_shape,
        "curve_shape_tolerance_pct": CURVE_SHAPE_TOLERANCE_PCT,
        "notes": notes,
    }
