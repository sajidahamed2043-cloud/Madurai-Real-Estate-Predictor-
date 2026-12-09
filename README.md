# Madurai Land Price Intelligence

An explainable parcel-level land valuation, fair-price verification, and infrastructure impact simulation system for **Madurai, Tamil Nadu**.

---

## Planned Architecture & Modules

1. **LightGBM Land Price Prediction** — Price per sq.ft prediction across ~18 Madurai localities at the parcel level.
2. **SHAP Explainable Valuation** — Local & global feature attribution explaining why a parcel commands its predicted price.
3. **Fair-Price Checker** — Compares a seller's asking price against model-predicted fair market range.
4. **Infrastructure Impact Simulator** — Counterfactual what-if simulation when government projects are announced or completed.
5. **Govt Development Plan Ingestion** — LLM-assisted document extraction from TN Registration Dept, DTCP, NHAI, and TNRERA, geocoded and linked to nearby Madurai localities.
6. **"Why is the Price Rising?" Module** — Combines SHAP drivers with an announcement timeline.
7. **Interactive Map (Leaflet)** — Spatial visualization with locality growth and price filters.

---

## Prerequisites (Windows 11)

- **Python 3.11+** (tested with Python 3.11–3.13 on Windows)
- **Node.js 18+ & npm** (for the React + Vite + Tailwind frontend)
- **PostgreSQL 15+** *(Optional for initial local run — the backend automatically falls back to local SQLite `dev.db` if `DATABASE_URL` is not set)*

---

## 1. Backend Setup (Windows Command Prompt / PowerShell)

Open **PowerShell** or **Command Prompt** in the `madurai-land-intelligence` root directory:

```powershell
# 1. Create a virtual environment in the project root
python -m venv .venv

# 2. Activate the virtual environment
# In Command Prompt (cmd.exe):
.venv\Scripts\activate
# In PowerShell:
.venv\Scripts\Activate.ps1

# 3. Install pinned backend & ML dependencies
pip install -r backend\requirements.txt
```

### Environment Configuration (`.env`)

Copy `.env.example` to `.env` in the project root (or inside `backend\.env`):

```powershell
copy .env.example .env
```

- **Zero-Config Dev Fallback (SQLite)**: If `DATABASE_URL` is left commented out or unset in `.env`, the backend automatically uses `sqlite:///./dev.db` and logs a startup message indicating SQLite is active.
- **PostgreSQL Setup**:
  1. Open `psql` or pgAdmin and create the database:
     ```sql
     CREATE DATABASE madurai_land;
     ```
  2. Set `DATABASE_URL` in your `.env` file:
     ```ini
     DATABASE_URL=postgresql+psycopg2://postgres:your_password@localhost:5432/madurai_land
     ```
  3. Run Alembic migrations from the `backend` folder:
     ```powershell
     cd backend
     alembic upgrade head
     ```

### Fresh-Clone Setup: Train the Default Model

Trained model artifacts under `models_store/` are gitignored. On a fresh clone (before starting the backend), train the default `no_locality` model variant from the project root:

```powershell
.\.venv\Scripts\python.exe -m ml.training.train --variant no_locality
```

Or via npm:

```powershell
npm run train:model
```

If the configured model directory (`models_store/lightgbm_no_locality/` when `model.variant: "no_locality"` in `config.yaml`) is missing, the backend fails fast at startup with the missing path and the exact command above.

### Run the FastAPI Backend

From the `backend` directory (with `.venv` activated):

```powershell
cd backend
uvicorn app.main:app --reload
```

- **API Base URL**: `http://localhost:8000`
- **Health Check**: `http://localhost:8000/api/health`
- **Interactive Swagger Docs**: `http://localhost:8000/docs`

---

## 2. Running Tests (`pytest`)

From the `madurai-land-intelligence` root directory (with `.venv` activated):

```powershell
pytest
```

---

## 3. Frontend Setup (React + Vite + Tailwind + Leaflet)

Open a second terminal in the `madurai-land-intelligence` root directory:

```powershell
cd frontend

# Optional: create local .env from .env.example
copy .env.example .env

# Install Node packages
npm install

# Start Vite development server (http://localhost:5173)
npm run dev
```

Open `http://localhost:5173` in your browser to view the **Madurai Land Price Intelligence** dashboard header, live API + Database status badge, and interactive OpenStreetMap Leaflet map centered on Madurai (`9.9252° N, 78.1198° E`, zoom `12`).

---

## Reproducing the results

> **Note:** This project uses a 100% synthetic parcel dataset (`is_synthetic=True`); real Madurai land transaction prices are not included. All reproducible steps below use `seed=42`. Running the training step overwrites `models_store/baseline_lightgbm/`, so back up `models_store/` first if you want to keep the original saved artifacts. See [docs/CHANGELOG_PIPELINE.md](docs/CHANGELOG_PIPELINE.md) for the processed CSV column history.

Run the following commands in **PowerShell** from the `madurai-land-intelligence/` project root:

```powershell
# 1. Create virtual environment and install pinned requirements
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt

# 2. Generate the synthetic parcel dataset (seed=42, 6000 rows)
.\.venv\Scripts\python.exe -m ml.data_generation.generate_parcels --n 6000 --seed 42

# 3. Compute legacy project-proximity features and write data/processed/parcels_with_projects.csv
.\.venv\Scripts\python.exe -m ml.data_generation.add_project_features

# 4. Train the baseline LightGBM model (overwrites models_store/baseline_lightgbm/)
.\.venv\Scripts\python.exe -m ml.training.train

# 5. Generate reports/explainability/global_importance.csv on the test split
.\.venv\Scripts\python.exe -m ml.explainability.build_global_importance

# 6. Verify saved metrics against metadata.json/metrics.json and regenerate reports/results_and_limitations.md
.\.venv\Scripts\python.exe reproduce_results.py

# 7. Run the full test suite
.\.venv\Scripts\python.exe -m pytest tests -q
```

### Database Note

The API's `/api/health` endpoint reports a live SQLite connection (`dev.db`), whereas the `/api/v1/valuation/*` and `/api/v1/simulation/*` endpoints use the startup-loaded model artifacts (`models_store/baseline_lightgbm/`) and the processed parcel CSV (`data/processed/parcels_with_projects.csv`), not the database.

## Frontend

The React + Vite frontend lives under `frontend/` and connects to the FastAPI backend (`VITE_API_BASE_URL`, defaulting to `http://127.0.0.1:8001`).

### First-Time Setup
From the project root:
```powershell
npm run install:all
```

### Start Backend + Frontend Together (One Command)
From the project root:
```powershell
npm run dev
```
This runs `predev` (`scripts/check-ports.mjs`) to verify `.venv\Scripts\python.exe`, `frontend/node_modules`, and that ports `8001` (FastAPI backend) and `5173` (Vite frontend) are free, then starts both services together with `[backend]` (cyan) and `[frontend]` (magenta) prefixes. Press **Ctrl+C** once to stop both.

### Root npm Scripts
- `npm run install:all` — Installs root (`concurrently`) and `frontend/` npm dependencies.
- `npm run dev` — Runs pre-flight checks and launches backend (`http://127.0.0.1:8001`) + frontend (`http://localhost:5173`) together.
- `npm run dev:backend` — Starts only the FastAPI backend on port `8001`.
- `npm run dev:frontend` — Starts only the Vite frontend on port `5173` (`--strictPort`).
- `npm run build` — Builds the production Vite bundle in `frontend/dist/`.
- `npm test` — Runs the Python pytest suite (`.venv\Scripts\python.exe -m pytest -q`).

### Run Services Separately
```powershell
npm run dev:backend
npm run dev:frontend
```

### If the Port Check Fails
`predev` never kills existing processes. If port `8001` or `5173` is busy, inspect the PID holding it:
```powershell
netstat -ano | findstr :8001
Get-Process -Id <PID> | Select-Object Id, ProcessName, Path
```

### Panels & Demo-Data Banner
- **Persistent top banner**: Every screen displays `"Demo data: synthetic parcels and projects. Not for real valuation decisions."`
- **Madurai Map**: Existing Leaflet map view and backend `HealthBadge`.
- **Valuation & Fair Price** (`ValuationPanel`): Predicts parcel ₹/sq ft and total price (`POST /api/v1/valuation/predict`) and checks an asking price against the fair-price band (`POST /api/v1/valuation/fair-price`).
- **SHAP Explanation** (`ExplanationPanel`): Displays per-parcel predicted value and a sorted table/bar breakdown of signed SHAP feature contributions (`POST /api/v1/valuation/fair-price`).
- **What-If Simulator** (`SimulatorPanel`): Simulates hypothetical infrastructure uplift (`POST /api/v1/simulation/infra-uplift`) labeled `"What-if: hypothetical project, not approved."`

## Patta/Chitta Document OCR API

The document OCR endpoints (`POST /api/v1/documents/upload`, `GET /api/v1/documents/{id}`, `POST /api/v1/documents/{id}/review`) accept scanned images (`.png`, `.jpg`, `.jpeg`, `.tif`, `.tiff`, `.bmp`, `.webp`, `.gif`) or single/multi-page `.pdf` files (first page rendered to PNG).

- **PDF rendering (`pymupdf`)**: Self-contained Python wheel — **no external Poppler installation is required** on Windows, Linux, or macOS.
- **OCR engine (Tesseract on Windows)**: `pytesseract` requires the Tesseract OCR system binary (English `eng` language pack). On Windows, install via winget or the UB Mannheim installer:
  ```powershell
  winget install UB-Mannheim.TesseractOCR
  ```
  By default, the backend checks `document_validation.tesseract_cmd` in `config.yaml`, then `PATH`, then `C:\Program Files\Tesseract-OCR\tesseract.exe`.
- **Privacy invariant**: Owner/pattadar/name lines are stripped via `redact_owner_lines()` before any OCR text is persisted or returned; no owner-name column or response field exists.
- **Landmark verification checklist**: Regenerate `docs/landmark_check.html` from `backend/app/services/landmark_names.py` with `.\.venv\Scripts\python.exe scripts/landmark_check.py`.
- **Infrastructure Admin Key (`ADMIN_API_KEY`)**: Set `ADMIN_API_KEY` in `.env` (or environment) to require the `X-Admin-Key` header on mutating `/api/v1/infrastructure/*` endpoints (`POST /notices`, `PATCH /notices/{id}`, `POST /notices/{id}/approve`, `POST /notices/{id}/reject`, `POST /scrape/run`). Leave unset in local dev to allow unauthenticated local testing.

## Known environment issue: pymupdf blocked by Windows Application Control

On Windows machines where Application Control blocks `.venv\Lib\site-packages\pymupdf\_mupdf.pyd`, `import pymupdf` raises `ImportError`. The app still starts normally (image uploads continue to work; PDF uploads return HTTP `503` and the live scraper skips PDF snippet extraction with a warning), and the following two PDF integration tests are automatically skipped via `pytest.importorskip("pymupdf")`:

- `tests/documents/test_documents_api.py::test_pdf_upload_end_to_end_redaction_and_get`
- `tests/infrastructure/test_live_scraper.py::test_relevance_filter_keeps_infra_drops_recruitment_and_extracts_pdf_text`

To run both PDF tests on a machine where `import pymupdf` works:

```powershell
.\.venv\Scripts\python.exe -m pytest -v tests/documents/test_documents_api.py::test_pdf_upload_end_to_end_redaction_and_get tests/infrastructure/test_live_scraper.py::test_relevance_filter_keeps_infra_drops_recruitment_and_extracts_pdf_text
```

## Data provenance and known limitations

- **Synthetic parcels & model projects (`assumed`)**: The 6,000 training parcels (`data/processed/parcels_with_projects.csv`) and the 12 infrastructure projects used to compute model proximity features (`ml/data_generation/projects.py`) are synthetic benchmark data explicitly marked `is_synthetic=True`, `is_verified=False`, and `provenance_status="assumed"`. They are not real transaction records and must not be used for actual valuation decisions.
- **Training-time project stage snapshot**: Project features passed to the valuation model reflect a fixed training-time snapshot (`as_of_date = 2026-10-01`). Project stages in that snapshot may differ from current real-world status (for example, Madurai Metro Phase 1 is `"approved"` in the training snapshot and `"proposed"` in `data/seed/infrastructure_projects.json`); see the **Projects & Notices** tab for live portal checks and human-reviewed notices.
- **Rule-based What-If simulator**: The infrastructure uplift simulator (`POST /api/v1/simulation/infra-uplift`) applies transparent, configurable assumption-based multipliers (`config.yaml` `valuation_simulation`), not empirically fitted causal effects.
- **Centroid-level mapping only**: Map pins and auto-derived distances are computed at the locality-centroid level (18 Madurai localities); no cadastral parcel boundaries or survey-grade geometries are stored or rendered.
- **Approximate landmark names**: The 52 reference landmark coordinates in `ml/data_generation/constants.py` and their parallel display names in `backend/app/services/landmark_names.py` are approximate reference points and are pending manual map verification (see `docs/landmark_check.html`).
- **English-only OCR**: Patta/Chitta document validation (`pytesseract`) is configured for English (`eng`) only and does not parse Tamil-script deeds.
- **PDF rendering (`pymupdf`) on Windows Application Control**: `pymupdf` is blocked by Windows Application Control on the primary development machine; PDF upload and scraper PDF-snippet paths degrade gracefully, and the two end-to-end PDF tests should be verified on a machine where `import pymupdf` is permitted.
- **Guideline values and real notices not yet included**: Official Tamil Nadu Registration Department guideline values and verified government notices are not yet integrated into the training dataset or valuation model.

## Model selection (`model.variant`)

The valuation API supports two saved LightGBM model variants configured via `model.variant` in `config.yaml`:

- **`no_locality` (default)** — `models_store/lightgbm_no_locality/` (28 features, drops `locality_name`): selected as the production default because leave-one-locality-out evaluation ([docs/evaluation/README.md](docs/evaluation/README.md)) shows it cuts cross-locality MAE in half (`₹2,085.79 → ₹1,035.54`, pooled LOLO $R^2$ `0.4698 → 0.8613`) while keeping in-distribution accuracy high (`R² = 0.9389`, `MAPE = 10.10%`) and making SHAP explanations reflect spatial, parcel, and project features rather than a locality-name lookup.
- **`full`** — `models_store/baseline_lightgbm/` (29 features, includes `locality_name`): retained untouched for comparison and rollback.

The `/api/v1/valuation/predict` and `/api/v1/valuation/fair-price` request schemas still accept all 29 features (including `locality_name`) for backward compatibility; under `no_locality`, `locality_name` is ignored by the preprocessor and model.

## Fair-price intervals

`POST /api/v1/valuation/fair-price` uses **split conformal 80% and 90% relative prediction intervals** (`models_store/lightgbm_no_locality/calibration.json`, built by `scripts/calibrate_conformal.py` on `n = 960` locality-stratified calibration parcels) instead of a fixed ±10% band:

- **Ranges**: `interval_80_low`/`interval_80_high` (also returned as `band_low`/`band_high`) and `interval_90_low`/`interval_90_high`, calibrated via `global_relative` quantiles (`±15.95%` at 80%, `±20.94%` at 90%).
- **Graded verdicts**: `underpriced`, `slightly_underpriced`, `fair`, `slightly_overpriced`, `overpriced`.
- **Backward compatibility**: `tolerance_pct` is still accepted in the request payload but no longer used (the response returns `tolerance_pct_note` when supplied). See [docs/evaluation/README.md](docs/evaluation/README.md) for the full global vs conditional comparison.

## Reliability Validation (Fresh Synthetic Set)

To validate the rule-based reliability indicator on an independent synthetic parcel set (never used for training, calibration, or threshold selection):

```powershell
.\.venv\Scripts\python.exe -m ml.data_generation.generate_parcels --n 3000 --seed 777 --output data/processed/validation_fresh_raw.csv
.\.venv\Scripts\python.exe -m ml.data_generation.add_project_features --raw-csv data/processed/validation_fresh_raw.csv --output-csv data/processed/validation_fresh.csv
Remove-Item data/processed/validation_fresh_raw.csv -Force
.\.venv\Scripts\python.exe scripts/reliability_validation.py --parcels data/processed/validation_fresh.csv
```

`data/processed/validation_fresh.csv` is gitignored; the report is written to [docs/evaluation/reliability_validation_v2.md](docs/evaluation/reliability_validation_v2.md).

## Reliability indicator: what it means and its limits

- **What it measures**: A rule-based summary of how much similar synthetic training data supports a valuation (`High` / `Medium` / `Low`) plus a separate `Outside training range` flag when plot area or road width falls outside the 1st–99th training percentiles.
- **High vs Medium separation**: On a fresh 3,000-row synthetic validation set (`seed=777`), `High` and `Medium` separate error cleanly (median APE **7.4%** vs **14.5%**, 80% conformal coverage **84.7%** vs **59.6%**).
- **Low is rare by design**: `Low` represents the "no real support" state (2+ core comparable failures such as rare land-type/locality combinations or missing comparables) and fired on only 3 of 3,000 in-distribution rows.
- **No post-hoc tuning**: All thresholds live in `config.yaml` and were not tuned on the validation set.
- **Synthetic-only evidence**: All validation results are synthetic-on-synthetic; they do not establish real-world accuracy or serve as a market guarantee.
