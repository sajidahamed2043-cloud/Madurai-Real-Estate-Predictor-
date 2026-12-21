# Acquisition Cost Audit & Specification (`09-acquisition-cost.md`)

**Date:** 2026-12-19
**Branch:** `feature/acquisition-cost` (branched from `main` @ `ca2c697`)
**Scope:** Config-driven Tamil Nadu plain land sale-deed acquisition cost breakdown (stamp duty + registration fee) on a new `Total cost` tab inside the Valuate results workspace. Zero schema migrations, zero DB writes, zero model changes.

---

## 1. Read-Only Audit

### How `config.yaml` Is Loaded & Tested
- Modules follow a consistent pattern (e.g. `backend/reliability/config.py`):
  - Resolve `PROJECT_ROOT = Path(__file__).resolve().parents[2]` and `DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"`.
  - Provide a pure `parse_*_config(raw, source_label)` validator that rejects missing mappings, booleans, non-numeric values, or out-of-range numbers with clear `ValueError` messages.
  - Provide `load_*_config(config_path: str | Path | None = None)` so tests can pass a temporary YAML path without mutating the repo's `config.yaml`.

### Guideline Comparison in `/api/v1/valuation/fair-price`
- `backend/guideline/service.py` (`query_locality_guideline_summary` → `summarize_guideline_comparison`) queries non-sample `guideline_values` rows for the locality.
- **Matching rules:** Strict land-type match by default (`fallback_land_type: bool = False`). If no non-sample rows exist for the locality, or none match the requested `land_type`, it returns `available: False`, `median: None`, and an explanation in `note`.
- **Available value:** When rows match, `guideline.median` is the per-sq-ft median rate (`float`, rounded to 2 decimals) alongside `min`, `max`, `count`, `as_of_date`, and `provenance` built via `build_guideline_summary_provenance`.
- **Current `dev.db` state:** `guideline_values` currently contains **0 rows**, so live valuations return `available: False` (`"Guideline value not loaded for this locality."`).

### Decision: Guideline Value Availability & Missing Behaviour
- When `guideline.available === true` and `guideline.median != null`, the frontend passes `guideline_value_per_sqft: guideline.median` to `POST /api/v1/valuation/acquisition-cost`. The backend computes `guideline_value = guideline_value_per_sqft × area_sqft` with `Decimal` and uses `max(price_value, guideline_value)` as the duty base.
- When no guideline row matches (`guideline_value_per_sqft` omitted or `null`), the backend computes duty and registration fee on `price_value` only, sets `guideline_value: null`, `duty_base_source: "price"`, and `guideline_missing: true`, and returns a plain note warning that actual government charges may be higher if the official guideline value exceeds the price.

### Provenance Blocks (`backend/app/services/provenance.py`)
- All user-visible responses emit a `ProvenanceBlock` from the central helper module.
- Acquisition-cost rates come from `config.yaml` (not user input, not synthetic training data).
- We add one small central builder `build_config_rates_provenance(...)` in `provenance.py`:
  - `origin`: `"unverified"` when `verified` is `False` (never emits `"real"` while unverified or before the real-data switch).
  - `source_kind`: `"official"` when `is_official_source_url(source_url)` is `True` (TNREGINET is on the `.gov.in` allowlist), otherwise `"unknown"`.
  - `source_name`: `"Tamil Nadu Registration fee config (config.yaml)"`.
  - `source_url`: from config (`https://tnreginet.gov.in`).
  - `source_is_official`: via `is_official_source_url(source_url)`.
  - `verified`: **exact boolean from config `acquisition_costs.verified`** (`False` today; flips to `True` only after the user confirms rates against TNREGINET).
  - `as_of`: from config (`"2026-12-19"`).
  - `is_sample`: `False`.

### Valuate Results Tabs (`frontend/src/valuate/ValuateResults.jsx`)
- `RESULT_TABS` currently has 3 tabs: `Summary`, `Why`, `Comparables`.
- We add a 4th tab **`Total cost`** (`id: "total-cost"`) after `Comparables`.
- To preserve tab state across view switches and avoid unmounting when switching tabs within Valuate, `AcquisitionCostTab` receives `adapted` (estimate, area, asking price, guideline block & provenance), `connection` (offline / reconnect state), and lives inside `ValuateResults` (kept mounted by the app shell when switching to other views).

---

## 2. Rounding Rule
- **Model-estimate per-sq-ft rounding (frontend):** When the **Model estimate** basis is selected on the `Total cost` tab, `resolvePriceBasis` rounds `estimatePerSqft` to the nearest whole rupee (`ROUND_HALF_UP`: `Math.floor(value + 0.5)`) **before** sending `price_per_sqft` to the backend, and displays that exact rounded rate with the helper note `"Model estimate, rounded to the nearest ₹1 / sq ft."`. This ensures displayed arithmetic reconciles cleanly (e.g. `₹9,450 × 1,500 sq ft = ₹1,41,75,000` instead of `₹1,41,74,904` from raw `9449.936`). **Asking price** and **Custom amount** pass through exactly as entered without rounding.
- **Backend whole-rupee rounding:** All monetary calculations use Python `decimal.Decimal` (inputs converted via `Decimal(str(...))`).
- Intermediate values (`price_value`, `guideline_value`, `duty_base`, `stamp_duty_amount`, `registration_fee_amount`) are rounded to **whole rupees** using **`ROUND_HALF_UP`** (`Decimal("1")`).
- `total_govt_charges = stamp_duty_amount + registration_fee_amount` (sum of rounded whole-rupee charges so displayed rows add up cleanly with zero ₹1 discrepancy).
- `total_acquisition_cost = price_value + total_govt_charges` (note: the buyer pays the transaction `price_value` plus government charges, even when the higher `guideline_value` is used as the duty base!).

---

## 3. Flipping `verified` to `true`
Once you manually confirm the plain land sale-deed stamp duty and registration fee percentages against the official TNREGINET fee table:
1. Open `config.yaml` → `acquisition_costs`.
2. Update `stamp_duty_pct` and `registration_fee_pct` if needed.
3. Update `as_of` to the confirmation date (`YYYY-MM-DD`).
4. Update `note` to record the confirmation reference.
5. Change `verified: false` to `verified: true`.
6. Restart the backend. The unverified notice disappears automatically and `provenance.verified` becomes `true` (no frontend or backend code changes required).
