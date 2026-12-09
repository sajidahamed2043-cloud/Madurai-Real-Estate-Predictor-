# Architecture & Module Map

This document maps each backend package, frontend view, configuration section, API endpoint, and test suite in **Madurai Land Price Intelligence**.

## Backend & ML Modules

| Package / Path | Purpose | Key `config.yaml` Section | Primary Endpoints / CLI | Test Suite |
| --- | --- | --- | --- | --- |
| `backend/app/main.py` | FastAPI app factory & startup lifespan (loads model, preprocessor, calibration, `parcels_df`, SHAP explainer, training bounds once) | `model` | `/api/health`, `/api/v1/*` | `tests/test_api.py`, `tests/test_health.py` |
| `backend/app/services/location_context.py` | Auto-derives 7 landmark distances, nearest named landmarks, and 15 project snapshot features for a locality centroid or `(lat, lon)` | — | `GET /api/v1/localities/{id}/context` | `tests/test_location_context.py` |
| `ml/training/` & `ml/valuation/fair_price.py` | LightGBM (`no_locality`) training, split conformal 80%/90% intervals, graded fair-price verdicts, SHAP explanations | `model`, `valuation` | `POST /api/v1/valuation/predict`, `POST /api/v1/valuation/fair-price` | `tests/test_modeling.py`, `tests/test_fair_price.py`, `tests/test_fair_price_conformal.py`, `tests/test_explainability.py` |
| `backend/reliability/` | Synthetic comparable parcel matching (`find_comparables`) and v2 rule-based reliability scoring (`score_reliability` + `outside_training_range`) | `reliability` | Embedded in `/valuation/predict`, `/valuation/fair-price`, `/valuation/pin`, `/valuation/compare` | `tests/test_reliability_comparables.py`, `tests/test_reliability_scoring.py`, `tests/test_reliability_api.py` |
| `backend/pin_valuation/` | Bounding-box (`out_of_area`) and coverage-radius (`out_of_coverage`) validation, nearest-locality assignment, 3-dp rounding (no persistence/logging of raw coords) | `pin_valuation` | `POST /api/v1/valuation/pin` | `tests/test_pin_valuation.py` |
| `backend/compare/` | Side-by-side two-plot comparison: price/total diffs, 80%/90% range overlap, grouped SHAP deltas (`min_driver_abs_rs` filter), neutral summaries | `plot_comparison` | `POST /api/v1/valuation/compare` | `tests/test_compare_plots.py` |
| `backend/simulator_v2/` & `ml/simulation/` | Rule-based Low/Base/High infrastructure scenario overlay with linear/exponential decay, 6-stage confidence, 25% cap, and `in_model_snapshot` filter | `simulator_v2`, `valuation_simulation`, `infrastructure` | `POST /api/v1/simulation/scenarios`, `POST /api/v1/simulation/infra-uplift` | `tests/test_simulator_v2.py`, `tests/test_infra_impact.py` |
| `backend/guideline/` | TNREGINET/SRO guideline value storage, unit normalization, CSV importer (`--dry-run`, dedup), strict land-type summary | `guideline_values` | `GET /api/v1/guideline-values`, `POST /api/v1/guideline-values/*` | `tests/test_guideline_values.py` |
| `backend/documents/` & `backend/doc_screening/` | Patta/Chitta OCR extraction with owner-line redaction, confirmation workflow, and rule-based consistency checklist | `document_validation`, `doc_screening` | `POST /api/v1/documents/upload`, `/{id}/review`, `/{id}/screen` | `tests/documents/test_documents.py`, `tests/documents/test_documents_api.py`, `tests/documents/test_doc_screening.py` |
| `backend/infrastructure/` | Government notice staging, human review queue, bridge, and optional live portal check | `infrastructure_intelligence`, `infra_bridge`, `live_scraper` | `GET /api/v1/infrastructure/projects`, `/notices/*` | `tests/infrastructure/*` |
| `backend/report/` | Read-only report metadata (model version, conformal calibration, snapshot date, real guideline date range, disclaimers, limitations) | `report` | `GET /api/v1/report/meta` | `tests/test_report_meta.py` |
| `backend/evaluation/` & `scripts/` | Asking-price CSV validator (rejects personal columns), read-only `real_world_check.py`, Excel collection workbook & CSV exporter, `smoke_test.py`, `reset_demo.py` | `evaluation` | CLI scripts in `scripts/` | `tests/test_eval_harness.py`, `tests/test_smoke.py` |

## Frontend Structure (`frontend/src/`)

- `App.jsx`: Top-level tab workspace (`Madurai Map`, `Valuation & Fair Price`, `Compare Plots`, `SHAP Explanation`, `What-If Simulator`, `Patta / Chitta`, `Projects & Notices`) plus the printable `ValuationReport` overlay.
- `api/client.js`: Centralized `fetch` client with structured HTTP error parsing (`status`, `detail`, `code`, `plot`, `isNetworkError`).
- `components/EvidenceBadge.jsx` & `data/evidenceKinds.js`: Single source of truth for all 13 provenance badge kinds using `:root` CSS tokens in `styles.css`.
- `components/ErrorNotice.jsx`: Shared friendly error banner for unreachable backend or API failures.
- `utils/reportMatching.js`: Pure matching guards ensuring Scenario Overlay and Document Screening sections are included in a report only when they match the valuated plot.
