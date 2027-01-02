# Madurai Land Price Intelligence

An explainable land valuation, infrastructure scenario overlay, and patta/chitta consistency screening web application built for 18 micro-market localities in Madurai, Tamil Nadu. The system pairs a LightGBM regression model trained on synthetic benchmark parcels with split conformal prediction intervals, rule-based reliability scoring, comparable parcel matching, SHAP explanations, and explicit provenance badges so every figure is clearly labelled as synthetic, ML estimate, rule-based assumption, or manually collected reference data.

> **Demo Data Disclaimer**: All parcel prices and seeded infrastructure projects in this repository are **synthetic demonstration data** (`is_synthetic=True`). Do not use model outputs for real estate transactions, appraisals, or legal decisions.

---

## Features

- **Parcel Valuation & Split Conformal Ranges**: LightGBM (`no_locality`, 28 spatial/parcel/infrastructure features) with calibrated 80% (`±15.95%`) and 90% (`±20.94%`) relative prediction intervals.
- **Fair-Price Check**: 5-level graded verdict (`underpriced`, `slightly_underpriced`, `fair`, `slightly_overpriced`, `overpriced`) against calibrated intervals.
- **Three-Way Price Comparison**: Neutral visual comparison of Asking Price, ML Estimate, and manually loaded TNREGINET / SRO Guideline Values (with strict land-type matching).
- **Reliability Indicator & Comparable Parcels**: Rule-based `High` / `Medium` / `Low` reliability score, separate `Outside training range` flag, plain-language reasons, and top-5 synthetic comparable parcels.
- **SHAP Explanations**: Per-parcel LightGBM `TreeExplainer` breakdown with exact additivity (`1e-6`).
- **Infrastructure What-If v2 Scenario Overlay**: Type-specific `Low` / `Base` / `High` multiplicative scenario overlay with distance decay, 6-stage confidence weights, 25% total cap, and `in_model_snapshot` overlap filter.
- **Valuate-a-Pin on Map**: Click any point inside Madurai's coverage area on the Leaflet map to derive coordinate-based landmark/project features, assign the nearest locality, and valuate without persisting or logging raw coordinates.
- **Two-Plot Comparison**: Side-by-side comparison of two plots with neutral difference summaries, 80%/90% range overlap checks, and grouped SHAP driver deltas (`Plot A − Plot B`).
- **Patta / Chitta Consistency Screening**: OCR extraction with automatic owner-line redaction, human-in-the-loop confirmation, and a rule-based consistency checklist (`Matched` / `Needs attention` / `Cannot verify`) against valuation inputs.
- **Printable A4 Valuation Report**: Browser-native (`window.print()`) A4 report assembling in-memory valuation, reliability, comparables, optional guideline/scenario/screening sections, filtered evidence key, model metadata, disclaimers, and limitations.
- **Provenance & Evidence Labels**: Consistent `EvidenceBadge` tokens (`ML estimate`, `Rule-based assumption`, `Synthetic data`, `Seeded / assumed`, `User input`, `Official source, manually collected`, etc.) across every screen.

---

## Architecture Overview

```mermaid
flowchart LR
  UI["React + Vite Frontend<br/>(Leaflet Map, Valuation, Compare,<br/>Simulator, Documents, Report)"]
  API["FastAPI Backend<br/>(/api/health, /api/v1/*)"]
  CFG["config.yaml<br/>(thresholds, weights, maps, disclaimers)"]
  ML["models_store/<br/>(LightGBM + Preprocessor + calibration.json)"]
  DB["SQLite dev.db<br/>(localities, parcels, guideline_values,<br/>patta_chitta_documents, notices)"]
  SCRIPTS["CLI & Eval Scripts<br/>(smoke_test, reset_demo,<br/>real_world_check, workbook/export)"]

  UI <-->|HTTP JSON| API
  API --> CFG
  API --> ML
  API <--> DB
  SCRIPTS --> CFG
  SCRIPTS --> ML
  SCRIPTS <--> DB
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the complete module-by-module map.

---

## Fresh-Machine Setup (Windows PowerShell)

### Prerequisites
- Python 3.11+ (tested on Python 3.13)
- Node.js 18+ and npm
- Optional: Tesseract OCR (`C:\Program Files\Tesseract-OCR\tesseract.exe`) for image OCR on the Patta/Chitta tab

### 1. Python virtual environment & pinned dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```
*(`requirements-dev.txt` includes `-r requirements.txt`, and `backend/requirements.txt` points to `-r ../requirements.txt`, so the root files are the single source of truth. On Windows machines where Application Control blocks `pip.exe`, use `python.exe -m pip` as shown above.)*

### 2. Regenerate synthetic dataset features, models & conformal calibration
`data/processed/parcels_with_projects.csv` (2.9 MB) and `models_store/` (~575 KB total across both synthetic models) are gitignored; `data/raw/parcels_synthetic.csv` and `data/seed/infrastructure_projects.json` are tracked. Regenerate them deterministically from a clean clone:
```powershell
.\.venv\Scripts\python.exe -m ml.data_generation.add_project_features
.\.venv\Scripts\python.exe -m ml.training.train --variant no_locality
.\.venv\Scripts\python.exe scripts/calibrate_conformal.py
# Required for the full pytest suite (legacy baseline_lightgbm comparison tests):
.\.venv\Scripts\python.exe -m ml.training.train --variant full
```

### 3. Initialize / migrate the local SQLite database & seed demo data
```powershell
.\scripts\reset_demo.ps1
```
*(Backs up any existing `dev.db` to `dev.db.bak.<timestamp>`, runs `alembic upgrade head`, and idempotently seeds the 18 localities and 12 synthetic candidate projects without touching guideline values or evaluation CSVs.)*

### 4. Install frontend dependencies (reproducible lockfile install)
```powershell
npm ci
npm ci --prefix frontend
```

### 5. Start backend & frontend
Either launch both in separate PowerShell windows:
```powershell
.\scripts\start_dev.ps1
```
Or run concurrently in one terminal:
```powershell
npm run dev
```
- Frontend: `http://localhost:5173`
- Backend API & Swagger docs: `http://127.0.0.1:8001/docs`

#### Troubleshooting: Windows blocks `fuzz_cpp.pyd`
On some Windows 11 machines, Smart App Control / Application Control blocks RapidFuzz's compiled C++ extension (`fuzz_cpp.cp313-win_amd64.pyd`) with a security pop-up. `scripts\start_dev.ps1` and `scripts\reset_demo.ps1` already set `RAPIDFUZZ_IMPLEMENTATION=python` automatically. To set it permanently for direct CLI commands (`pytest`, `npm run dev`, paste/import scripts), run once and **reopen your terminal**:
```powershell
setx RAPIDFUZZ_IMPLEMENTATION python
```

---

## Tests, Smoke Test & Demo Reset

```powershell
# Full pytest suite (592+ tests)
.\.venv\Scripts\python.exe -m pytest -q

# In-process smoke test across all 13 public endpoints (uses throwaway DB copy)
.\.venv\Scripts\python.exe scripts/smoke_test.py

# Frontend production build check
npm run build --prefix frontend

# Idempotent demo DB reset (creates timestamped dev.db.bak.* first)
.\scripts\reset_demo.ps1
```

---

## Hand-Collected Data & Evaluation Workflow

No scraping is used for prices or guideline rates. To evaluate against hand-collected Madurai data:

1. Fill in [data/templates/data_collection.xlsx](data/templates/data_collection.xlsx) (`guideline_values`, `asking_prices`, and `landmarks_wrong` sheets using built-in dropdowns; always include `source_url` or `source_note`; never record personal/owner details).
2. Export sheets to CSVs and run dry-run validators (no DB writes):
   ```powershell
   .\.venv\Scripts\python.exe scripts/export_collection_csvs.py --workbook data/templates/data_collection.xlsx --out-dir data/external/exported
   ```
3. Optionally import validated guideline values manually:
   ```powershell
   .\.venv\Scripts\python.exe -m backend.guideline.import_csv data/external/exported/guideline_values.csv
   ```
4. Run the read-only real-world asking-price check (writes `docs/evaluation/real_world_check.md`):
   ```powershell
   .\.venv\Scripts\python.exe scripts/real_world_check.py --asking data/external/exported/asking_prices.csv
   ```

### Paste-assisted data collection

Data is entered by hand; no scraping or automated access is used. Check each source's terms before copying.

Instead of typing rows into Excel one by one, you can copy text by hand from the official **TNREGINET Guide Value** search results page (`https://tnreginet.gov.in/portal/`) or public property listing pages, paste it into local `.txt` files under `data/external/paste/` (gitignored), and parse them offline into the exact CSV formats expected by the existing validators:

1. **Guideline values** (`data/external/paste/<name>.txt`):
   - Select and copy the street-value rows from the TNREGINET results table and paste them into a `.txt` file with optional `#` default headers:
     ```text
     # locality=Simmakkal
     # land_type=residential
     # rate_unit=per_sqft
     # as_of_date=2026-12-01
     # source_url=https://tnreginet.gov.in/portal/
     # source_note=TNREGINET Guide Value search, <SRO/village>, period <as shown on portal>
     North Veli Street    Simmakkal    Residential Class I Type 1    ₹4,200
     ```
   - Parse and run the importer dry-run (writes `data/external/exported/guideline_values.csv` and `guideline_review_needed.csv`; never writes to `dev.db`):
     ```powershell
     .\.venv\Scripts\python.exe scripts/ingest_guideline_paste.py data/external/paste/<name>.txt
     ```
2. **Property listings** (`data/external/paste/<listings>.txt`):
   - Select and copy individual listing cards and paste them into a `.txt` file separated by a line containing only `---`, with optional `#` headers (`# source=<site>`, `# noted_on=YYYY-MM-DD`, `# locality=...`, `# land_type=...`).
   - Contact/owner/agent lines, phone numbers, emails, and URLs are stripped before any output is written; raw text is never stored.
   - Parse and run the asking-price validator dry-run (add `--interactive` to review/edit flagged rows in the terminal):
     ```powershell
     .\.venv\Scripts\python.exe scripts/ingest_listings_paste.py data/external/paste/<listings>.txt
     ```
   - See `data/external/paste/README.txt` and the `example_*_fake.txt` files for ready-to-copy templates.

### Entering real infrastructure notices by paste

Entered by hand from official pages; no scraping or automated access is used. Check each source's terms before copying. Coordinates are locality centroids, not exact project locations.

You can copy announcement or tender text by hand from official portals (**Madurai Corporation**, **`madurai.nic.in` announcements/tenders**, **NHAI**, **Southern Railway**, **TN e-tender (`tntenders.gov.in`)**, **CPPP (`eprocure.gov.in`)**) into a local `.txt` file under `data/external/paste/` (gitignored), separating multiple notices with a line containing only `---`:

```text
# source_url=https://madurai.nic.in/notice/<notice-slug>/
# source_name=Madurai District Portal announcements
# published_date=2026-12-01
# locality_hint=Mattuthavani
Four-lane elevated flyover corridor near Mattuthavani integrated bus terminus
Foundation stone laid and civil works commenced for the elevated flyover corridor.
```

- `# source_url=https://...` is required (file-level default or per-notice override inside a block); non-official domains are flagged `non_official_source`, while `http://`, localhost, and blocked/placeholder hosts are rejected.
- Officer/signature/contact lines, phone numbers, emails, and body URLs are stripped before anything is written; `NoticeRecord.raw_text` stores only sanitized text capped by `paste_ingest.notices.max_raw_text_chars` (default `1500`), never unsanitized input.
- **Step 1 — Dry-run preview** (default; writes `data/external/exported/notices_ready.csv` and `notices_review_needed.csv`, zero DB writes):
  ```powershell
  .\.venv\Scripts\python.exe scripts/ingest_notice_paste.py data/external/paste/<notices>.txt
  ```
- **Step 2 — Stage into the pending review queue** (creates a timestamped `dev.db.bak.*` backup automatically, stages ready rows into `infrastructure_notices` with `review_status='pending'` and `is_sample=false`, and **never** auto-approves):
  ```powershell
  Copy-Item dev.db dev.db.manual.bak -ErrorAction SilentlyContinue
  .\.venv\Scripts\python.exe scripts/ingest_notice_paste.py data/external/paste/<notices>.txt --commit
  ```
- **Step 3 — Human review & approval**: Open the **Projects & Notices** tab in the app (or `python -m backend.infrastructure.review_cli list --status pending`) to inspect, edit locality/stage if needed, and approve or reject each staged notice.

---

## Evaluation Summary

All quantitative evaluations currently in the repository are **synthetic-on-synthetic** (see [docs/evaluation/README.md](docs/evaluation/README.md)):

- **Model (`no_locality`, 28 features)**: Selected over `full` because Leave-One-Locality-Out CV cuts cross-locality MAE in half (`₹2,085.79 → ₹1,035.54`, pooled LOLO $R^2$ `0.4698 → 0.8613`) while maintaining held-out test $R^2 = 0.9388$ (`MAPE = 10.21%`).
- **Split conformal calibration** (`n_calibration = 960`, `global_relative`, `q_80 = 15.95%`, `q_90 = 20.94%`): Held-out test empirical coverage is **81.67%** (80% target) and **91.42%** (90% target).
- **Reliability v2 validation on a fresh 3,000-row synthetic set (`seed=777`)** ([docs/evaluation/reliability_validation_v2.md](docs/evaluation/reliability_validation_v2.md)):
  - `High` (`n = 2,584`): Median APE **7.44%**, P90 APE **18.25%**, 80% coverage **84.71%**.
  - `Medium` (`n = 413`): Median APE **14.47%**, P90 APE **36.99%**, 80% coverage **59.56%**.
  - `Low` (`n = 3`): Median APE **17.50%**, P90 APE **24.58%** (flagged `< 30` rows — rare by design on in-distribution plots).
  - `Outside training range` (`n = 46`, 1.53%): Median APE **10.14%** vs **7.99%** in range.

To reproduce the fresh seed-777 reliability validation:
```powershell
.\.venv\Scripts\python.exe -m ml.data_generation.generate_parcels --n 3000 --seed 777 --output data/processed/validation_fresh_raw.csv
.\.venv\Scripts\python.exe -m ml.data_generation.add_project_features --raw-csv data/processed/validation_fresh_raw.csv --output-csv data/processed/validation_fresh.csv
Remove-Item data/processed/validation_fresh_raw.csv -Force
.\.venv\Scripts\python.exe scripts/reliability_validation.py --parcels data/processed/validation_fresh.csv
```

## Reliability indicator: what it means and its limits

- **What it measures**: A rule-based summary of how much similar synthetic training data supports a valuation (`High` / `Medium` / `Low`) plus a separate `Outside training range` flag when plot area or road width falls outside the 1st–99th training percentiles.
- **High vs Medium separation**: On a fresh 3,000-row synthetic validation set (`seed=777`), `High` and `Medium` separate error cleanly (median APE **7.4%** vs **14.5%**, 80% conformal coverage **84.7%** vs **59.6%**).
- **Low is rare by design**: `Low` represents the "no real support" state (2+ core comparable failures such as rare land-type/locality combinations or missing comparables) and fired on only 3 of 3,000 in-distribution rows.
- **No post-hoc tuning**: All thresholds live in `config.yaml` and were not tuned on the validation set.
- **Synthetic-only evidence**: All validation results are synthetic-on-synthetic; they do not establish real-world accuracy or serve as a market guarantee.

---

## Limitations

- **Synthetic training data**: The valuation model and conformal quantiles are trained on 6,000 synthetic Madurai parcels, not closed real-world sale deeds.
- **Centroid distances for locality inputs**: Locality-based valuations compute amenity and project distances from locality centroids rather than parcel boundaries; pin valuations compute distances from the pin coordinate but still inherit `zone_type` from the nearest covered locality.
- **Rule-based scenario overlays are assumptions**: Infrastructure What-If uplifts, decay radii, and stage confidence multipliers are uncalibrated scenario assumptions, not empirical forecasts or causal effects.
- **Document screening is consistency only**: Patta/Chitta OCR screening checks extracted text against entered valuation fields and redacts owner lines; it does not verify legal title, ownership, or authenticity against TNREGINET/government registries.
- **Asking prices are not transactions**: Any hand-collected listing prices evaluated via `scripts/real_world_check.py` reflect asking prices with negotiation margin rather than registered sale prices.

The model's project features come from a synthetic project snapshot with assumed statuses; the what-if overlay and approved notices reflect sourced status, and the two can differ.

See [docs/DEMO_CHECKLIST.md](docs/DEMO_CHECKLIST.md) for a step-by-step viva demonstration walkthrough.

## Quick demo
Run `.\start-demo.ps1` from the project folder to start the demo.
