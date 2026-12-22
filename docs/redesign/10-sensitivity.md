# Price Sensitivity Curves Audit & Spec (`10-sensitivity.md`)

**Date:** 2026-12-21
**Branch:** `feature/sensitivity-curves` (branched from `main` @ `4f124ee`)
**Scope:** One-at-a-time model sensitivity curves for `road_width_ft` and `area_sqft` on `POST /api/v1/valuation/sensitivity` and a new **Sensitivity** tab inside the Valuate results workspace. No model retraining, no chart libraries, no new dependencies.

---

## 1. Read-Only Audit Findings (a–f)

- **a) Prediction entry point:** `POST /api/v1/valuation/fair-price` calls `check_fair_price()` → `explain_parcel()` → `preprocessor.transform(encoded_df)` + `model.predict(encoded)`. The underlying LightGBM pipeline (`preprocessor.transform(batch_df)` → `model.predict(encoded)`) natively accepts arbitrary multi-row `pandas.DataFrame` batches in a single call.
- **b) Training distribution (`parcels_df`, 6,000 rows × 52 cols, `model_variant: no_locality`):**
  - **`road_width_ft`** (`float64`, unit `ft`): **discrete** — 8 distinct observed values (`min = 15.0`, `p5 = 15.0`, `p95 = 80.0`, `max = 100.0`). Counts: `15.0: 556`, `20.0: 1016`, `24.0: 1128`, `30.0: 1374`, `40.0: 941`, `60.0: 570`, `80.0: 300`, `100.0: 115`.
  - **`area_sqft`** (`float64`, unit `sq ft`): **continuous** — 5,445 distinct values (`min = 410.8`, `p5 = 811.66`, `p95 = 6931.92`, `max = 19000.0`). Ratio `p95 / p5 ≈ 8.54× > 5×`.
- **c) LightGBM monotone constraints:** `model.get_params().get("monotone_constraints")` is **`None`** (no monotone constraints set on either feature). Non-monotone curves are therefore possible and reported honestly via `curve_shape = "non_monotone"`.
- **d) Feature-building path:** The Valuate form sends the exact 29-feature `ParcelFeaturesRequest` body (`buildFairPricePayload`). `SensitivityRequest` subclasses `ParcelFeaturesRequest` with `vary: Literal["road_width", "area"]` and `extra="forbid"`, guaranteeing zero feature drift from `/fair-price`.
- **e) Existing SVG/chart helpers:** Only inline icons (`frontend/src/ui/Icon.jsx`) and tiny badge markers (`frontend/src/ui/Surfaces.jsx`). No chart helper exists; we added a lightweight hand-built responsive SVG line chart inside `SensitivityTab.jsx`.
- **f) Headline `Estimated total` reconciliation:** Previously `valuateLogic.js:268` multiplied raw `estimatePerSqft * areaNum` (`9449.936 × 1500 = ₹1,41,74,904`). Step 2 (commit `f794ac5`) moved `roundHalfUpRupee` into `frontend/src/valuate/formatters.js` and updated `adaptFairPriceResponse` to compute `roundHalfUpRupee(estimatePerSqft) * areaNum` (`9450 × 1500 = ₹1,41,75,000`), matching the `Total cost` tab exactly.

---

## 2. Grid Construction, Rounding & Latency

- **`road_width`:** Discrete (`<= 20` distinct values) → uses the 8 observed values `[15, 20, 24, 30, 40, 60, 80, 100]` ft (`grid_kind = "discrete"`).
- **`area`:** Continuous with `p95 / p5 > 5×` → 12 log-spaced points (`numpy.geomspace`) between `p5` (`811.66`) and `p95` (`6931.92`) sq ft (`grid_kind = "continuous_log"`), plus the user's value when in range.
- **No extrapolation:** Points outside `[training_min, training_max]` are never inserted into the plotted grid; the user's exact row is appended to the same batched `model.predict()` call so `user_point.price_per_sqft` matches `/fair-price` identically even when `user_point.in_range` is `false`.
- **Rounding rule:** `Decimal(str(raw_pred)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)` for `price_per_sqft`, and `total_value = int((Decimal(rounded_rate) * Decimal(str(row_area))).quantize(Decimal("1"), rounding=ROUND_HALF_UP))`.
- **Measured endpoint latency (dev laptop, Simmakkal default):**
  - `road_width` (8 pts + user): **`59.4 ms`** (`monotone_increasing`)
  - `area` (13 pts incl. user): **`36.4 ms`** (`non_monotone`)
  - Well under the `500 ms` target.

---

## 3. Why There Is No Confidence Band & Key Limits

- **No conformal band:** Conformal intervals quantify per-parcel prediction uncertainty against the calibration set; drawing them across a one-at-a-time partial-dependence grid would visually imply joint curve uncertainty that the single-point calibration does not guarantee.
- **Synthetic training data:** Every curve reflects patterns learned from the 6,000 generated synthetic Madurai parcels, not observed market deeds or causal elasticities.
- **Non-monotone honesty & cumulative tolerance:** Curves are never smoothed or sorted to look textbook. For `curve_shape` classification only (`curve_shape_tolerance_pct = 0.5`, where `tol = max(values) × 0.5%`): a curve whose total span `max - min < tol` is labelled **`"flat"`**; otherwise direction comes from `net = last - first` (if `|net| <= tol`, `"non_monotone"`); an increasing curve is `monotone_increasing` only if the largest drawdown from any running peak is `<= tol` (mirrored for decreasing curves via rise from a running trough). On Simmakkal default inputs, `road_width` stays `monotone_increasing` and `area` stays `non_monotone` (drop of `−₹109` / `1.112%` of max `₹9,800`).
