# Phase 6b — Budget-to-Locality Finder

Branch: `feature/budget-finder` (branched from `main` @ `2c04383`).

## 1. Method & Why Median

`POST /api/v1/valuation/budget-finder` ranks all 18 Madurai localities against a user's total all-in budget (`budget_inr`, `area_sqft`, `land_type`; strict `extra="forbid"`, no defaults):
- Filters synthetic training parcels by `(locality_id, land_type)` across all plot sizes.
- Computes **p25, median (p50), and p75** of `price_per_sqft`, each rounded half up (`ROUND_HALF_UP`) to whole rupees. **Median** is used instead of the mean because skewed plot sizes/corner plots pull the mean away from a typical parcel.
- Computes `price_value` and government charges via `backend/acquisition_cost/service.py` (`calculate_acquisition_cost`) using `config.yaml`'s `acquisition_costs` rates and guideline value when present (falls back cleanly to price-only if `acquisition_costs` is absent).
- Classifies each locality by **total cost**:
  - `within`: `median_total_cost <= budget_inr`
  - `stretch`: `p25_total_cost <= budget_inr < median_total_cost`
  - `over`: `budget_inr < p25_total_cost`
  - `insufficient_data`: `parcel_count < 20` (no price figures emitted; e.g., 11 localities have `0` agricultural parcels)

## 2. Limits & Honesty Rules

- Figures are **synthetic training-parcel quantiles**, never live listings — no plot is known to be for sale.
- Stamp duty and registration rates (`7% + 2%`) are flagged `rates_verified: false` until confirmed against the TNREGINET fee table.
- Explore shows the **mean of all land types**, so Explore rates differ from Budget Finder's per-land-type median.
- `guideline_values` in `dev.db` has `0` rows today, so each locality carries `"No guideline value on file"`.
- Contract fixture: `frontend/src/compare/__tests__/fixtures/budget_finder_residential_85L.json` (captured `2026-12-23`), validated by `tests/test_phase6_contract.py`.

## 3. Parcel Count Table (6,000 rows)

| Locality | Agricultural | Commercial | Residential | Total |
|---|---:|---:|---:|---:|
| Anna Nagar | 0 | 87 | 247 | 334 |
| Arapalayam | 0 | 150 | 184 | 334 |
| Avaniyapuram | 129 | 30 | 174 | 333 |
| Goripalayam | 0 | 152 | 182 | 334 |
| Iyer Bungalow | 0 | 54 | 279 | 333 |
| K.K. Nagar | 0 | 82 | 252 | 334 |
| Mattuthavani | 0 | 130 | 203 | 333 |
| Othakadai | 134 | 31 | 168 | 333 |
| Pasumalai | 65 | 40 | 228 | 333 |
| S.S. Colony | 0 | 103 | 230 | 333 |
| Sellur | 0 | 149 | 185 | 334 |
| Simmakkal | 0 | 154 | 180 | 334 |
| Tallakulam | 0 | 101 | 232 | 333 |
| Thirunagar | 0 | 62 | 271 | 333 |
| Thiruparankundram | 131 | 27 | 175 | 333 |
| Vandiyur | 51 | 41 | 241 | 333 |
| Vilangudi | 57 | 51 | 225 | 333 |
| Villapuram | 61 | 44 | 228 | 333 |
