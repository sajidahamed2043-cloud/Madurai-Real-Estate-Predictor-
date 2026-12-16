# API Provenance Contract (`03-provenance-contract.md`)

**Date:** 2026-12-15
**Branch:** `feature/api-provenance-contract`
**Goal:** Give every user-visible API response one consistent, additive `provenance` block built in ONE backend module (`backend/app/services/provenance.py`), reusing ONE official-host check (`is_official_source_url`), so the frontend never guesses provenance from URL presence or hardcoded strings.

---

## 1. Read-Only Audit of User-Visible API Responses

### 1a. Row-Level Data Responses

| Endpoint / Nested Row | Existing Origin / Source Fields Returned | Where Frontend Currently Decides the Label |
|---|---|---|
| `GET /api/v1/localities` (`localities[]`) | None | `SidePanelLocality.jsx` hardcodes `"synthetic"` (avg rate) and `"rule_based"` (urban/rural); `MaduraiMap.jsx` renders no badge. |
| `GET /api/v1/infrastructure/projects` (`projects[]`) | `source_authority`, `verified`, `is_synthetic`, `provenance_status`, `source_url`, `source_is_official`, `source_kind` (`seed` \| `approved_notice`), `note` | `SidePanelLocality.jsx` & `NoticesPanel.jsx` branch on `source_kind === "approved_notice"` vs hardcoded `"seeded_project"`, plus `shouldShowNewsNoteBadge()`. |
| `GET /api/v1/infrastructure/notices`, `GET /notices/{id}`, `POST /notices`, `PATCH /notices/{id}`, `POST /notices/{id}/approve\|reject` | `source_name`, `source_url`, `source_is_official`, `review_status`, `is_sample`, `extracted_at`, `published_date` | `NoticesPanel.jsx` checks `is_sample` and `review_status === "approved"` (bug: rejected notices fall through to `notice_pending`), plus `shouldShowNewsNoteBadge()`. |
| `GET /api/v1/guideline-values`, `POST /api/v1/guideline-values` | `source_url`, `source_note`, `as_of_date`, `is_sample`, `created_at` | Not yet wired in UI; `GuidelineComparisonBlock` in valuation responses exposes only `has_source_url` (no `source_is_official`). |
| `comparables.items[]` (inside `/predict`, `/fair-price`, `/pin`, `/compare`) | `is_synthetic` (default `True`) | `ReliabilityCard.jsx` ignores `item.is_synthetic` and hardcodes `"synthetic"`. |
| `POST /api/v1/documents/upload`, `GET /documents/{id}`, `POST /documents/{id}/review` | `upload_timestamp`, `review_status` | `DocumentsPanel.jsx` checks `review_status === "confirmed"` (bug: rejected docs fall through to `doc_unverified`). |

### 1b. Computed Results Responses

| Endpoint / Nested Block | Existing Origin / Source Fields Returned | Where Frontend Currently Decides the Label |
|---|---|---|
| `GET /api/v1/localities/{id}/context` | `as_of_date`, `note` | `ParcelLocationInputs.jsx` hardcodes `"synthetic"` and `"seeded_project"` (with hardcoded date fallback `"2026-10-01"`). |
| `POST /api/v1/valuation/predict` | Nested `comparables.items[].is_synthetic` only | `ValuationPanel.jsx` hardcodes `"ml_estimate"`, `"rule_based"`, `"synthetic"`. |
| `POST /api/v1/valuation/fair-price` | Nested `guideline.has_source_url`, `guideline.as_of_date`, `comparables.items[].is_synthetic`, `scope` | `ValuationPanel.jsx` & `ExplanationPanel.jsx` hardcode `"ml_estimate"`, `"rule_based"`, `"user_entered"`. `ThreeWayComparison.jsx` infers `"official_lookup"` from `guideline.has_source_url` (bug: ANY URL becomes "Official source"). |
| `POST /api/v1/valuation/pin` | `derived_context.provenance`, `comparables.items[].is_synthetic`, `guideline.has_source_url`, `scope` | `PinValuationPanel.jsx` reads `derived_context.provenance` for context badges, hardcodes `"ml_estimate"` / `"rule_based"` for estimate/verdict, and delegates guideline to `ThreeWayComparison.jsx`. |
| `POST /api/v1/valuation/compare` | Per-plot `guideline`, `comparables`, `comparison.disclaimer`, `scope` | `ComparePlotsPanel.jsx` hardcodes `"ml_estimate"`, `"rule_based"`, `"synthetic"`; delegates guideline to `ThreeWayComparison.jsx`. |
| `POST /api/v1/simulation/infra-uplift` | `assumption_note` | Unused in UI. |
| `POST /api/v1/simulation/scenarios` | `contributions[].provenance_kind`, `in_model_snapshot`, `assumptions_used[].source_note`, `disclaimers`, `snapshot_disclosure` | `SimulatorPanel.jsx` hardcodes `"ml_estimate"` (baseline) and `"rule_based"` (overlay), whitelists `contributions[].provenance_kind` (falls back to `"seeded_project"`). |
| `GET /api/v1/report/meta` | `is_synthetic_training_data`, `trained_on`, `model_variant`, `project_snapshot_as_of_date`, `guideline_as_of_range` | `ValuationReport.jsx` hardcodes `"ml_estimate"`, `"rule_based"`, `"user_entered"`, `"doc_confirmed"`, `"synthetic"`. |
| `POST /api/v1/documents/{id}/screen` | `review_status`, `disclaimer` | `ScreeningChecklist.jsx` hardcodes `"rule_based"`. |
| Nested `ReliabilityBlock` | None | `ReliabilityCard.jsx` hardcodes `"rule_based"`. |
| Nested `GuidelineComparisonBlock` | `has_source_url`, `as_of_date`, `note` | `ThreeWayComparison.jsx` uses `has_source_url ? "official_lookup" : "user_entered"` (bug). |

### 1c. Evidence Kinds & Surfaces
- **13 Evidence Kinds** (`frontend/src/data/evidenceKinds.js`): `synthetic`, `ml_estimate`, `rule_based`, `seeded_project`, `user_entered`, `doc_unverified`, `doc_confirmed`, `notice_pending`, `notice_approved`, `news_note`, `system_log`, `official_lookup`, `asking_observed` *(unused)*.
- **7+ UI Surfaces:** Madurai Map (`SidePanelLocality`, `PinValuationPanel`), Valuation & Fair Price (`ValuationPanel`, `ParcelLocationInputs`, `ThreeWayComparison`, `ReliabilityCard`), Compare Plots (`ComparePlotsPanel`), SHAP Explanation (`ExplanationPanel`), What-If Simulator (`SimulatorPanel`), Patta / Chitta (`DocumentsPanel`, `ScreeningChecklist`), Projects & Notices (`NoticesPanel`), plus Printable Report (`ValuationReport`) and Global `EvidenceKey`.

### 1d. Single Official-Host Check
- **Location:** `is_official_source_url()` in `backend/infrastructure/review_service.py` (backed by named constant `DEFAULT_OFFICIAL_HOST_SUFFIXES = (".gov.in", ".nic.in", ".tn.gov.in")` and `paste_ingest.notices.official_host_suffixes` in `config.yaml`).
- **Spoofing & placeholder hardening:** Parses scheme and hostname strictly (`http`/`https` only; rejects userinfo `@`, missing scheme, garbage strings, substring tricks like `evilgov.in` / `gov.in.evil.com` / `evil.com/?u=tn.gov.in`) and excludes placeholder/sample hosts (`example.madurai.gov.in`, `example.invalid`, `example.*`, `*.example`, `*.invalid`).
- **Single source of truth:** All provenance builders in `backend/app/services/provenance.py` call `is_official_source_url()`; no endpoint or frontend component infers official status from URL presence.

---

## 2. The Provenance Contract (Additive)

### 2a. Row-Level `ProvenanceBlock`

Every row-level item (and nested `GuidelineComparisonBlock`) carries an additive `provenance` object with these fields:

| Field | Type | Allowed Values / Meaning |
|---|---|---|
| `origin` | `str` (enum) | `"synthetic" \| "real" \| "mixed" \| "user_input" \| "unverified"` |
| `source_kind` | `str` (enum) | `"official" \| "news" \| "user_entered" \| "seed" \| "model_output" \| "unknown"` |
| `source_name` | `str \| null` | Human-readable source label (e.g. `"News Today"`, `"Synthetic Madurai parcels dataset"`) |
| `source_url` | `str \| null` | Source URL if stored on the row, else `null` |
| `source_is_official` | `bool` | `true` **only** when `source_url` host matches the official government allowlist (`.gov.in`, `.nic.in`, `.tn.gov.in`) and is not a blocked/example host |
| `verified` | `bool` | `true` **only** when a reviewer explicitly approved the record (e.g. `review_status == "approved"` on non-sample notices / promoted projects); **never** `true` for user-entered/user-confirmed documents, guideline lookups, seeded rows, or model outputs |
| `as_of` | `str \| null` | ISO date (`YYYY-MM-DD`) the data refers to or was snapshotted, else `null` |
| `is_sample` | `bool` | Existing sample-fixture flag (`true` for fixture/sample rows) |

### 2b. Computed Results `ComputedProvenanceBlock`

Computed responses (`/valuation/predict`, `/fair-price`, `/pin`, `/compare`, `/simulation/infra-uplift`, `/simulation/scenarios`, `/report/meta`, `/localities/{id}/context`, `/documents/{id}/screen`, and `ReliabilityBlock`) carry a `provenance` object with **all 8 fields above PLUS**:

| Additional Field | Type | Meaning |
|---|---|---|
| `model_variant` | `str \| null` | Model or rule-engine variant that produced the result (e.g. `"no_locality"`, `"rule_based"`) |
| `training_data_origin` | `str \| null` | Origin of the dataset the model was trained on (`"synthetic" \| "real" \| "mixed" \| "unverified"` — sourced from central constant `CURRENT_TRAINING_DATA_ORIGIN = "synthetic"` in `provenance.py`, to be read from trained model metadata in a later phase; `null` for pure rule checks) |

*(Field naming note: Keeping the exact 8 requested field names on both blocks and adding `model_variant` and `training_data_origin` on computed blocks lets every frontend consumer and contract test rely on one uniform shape without breaking any existing fields.)*

### 2c. Binding Contract Rules

1. **Unverified by default:** Missing, empty, or unrecognized provenance inputs always resolve to `origin: "unverified"`, `source_kind: "unknown"`, `source_is_official: false`, `verified: false` — **never** `"real"`.
2. **No `"real"` today:** `origin: "real"` requires an explicit real-data marker on the row (to be introduced in the real-data readiness phase). Because no row in `dev.db` carries such a marker today, **no endpoint may emit `origin: "real"`**.
3. **Computed results describe model + training origin:** Computed endpoints carry `source_kind: "model_output"`, `model_variant`, and `training_data_origin` (`"synthetic"` today), never a per-row source URL.
4. **Strictly additive:** No existing API response field is renamed, removed, or changed in type.

---

## 3. Central Mapping Table (`backend/app/services/provenance.py`)

| Builder Function | Endpoints / Models | `origin` | `source_kind` | `source_is_official` | `verified` | `as_of` | `is_sample` |
|---|---|---|---|---|---|---|---|
| `build_default_provenance` | Fallback / missing data | `"unverified"` | `"unknown"` | `False` | `False` | `None` | `False` |
| `build_locality_provenance` | `GET /localities` | `"synthetic"` | `"seed"` | `False` | `False` | snapshot date | `False` |
| `build_comparable_parcel_provenance` | `comparables.items[]` | `"synthetic"` if `is_synthetic` else `"unverified"` | `"seed"` if `is_synthetic` else `"unknown"` | `False` | `False` | `None` | `False` |
| `build_infrastructure_project_provenance` | `GET /infrastructure/projects` | `"synthetic"` if `is_synthetic` or `source_kind == "seed"` else `"unverified"` | `"seed"` (if synthetic/seed); else `"official"` if official URL, `"news"` if non-official URL, `"unknown"` if no URL | `is_official_source_url(source_url)` (always `False` if synthetic/seed) | `True` **only** when `source_kind == "approved_notice"` (never for seed) | `as_of` (nullable) | `False` |
| `build_notice_provenance` | `GET/POST/PATCH /infrastructure/notices*` | `"synthetic"` if `is_sample` else `"unverified"` | `"seed"` if `is_sample`; else `"official"` if official URL, `"news"` if non-official URL, `"unknown"` if no URL | `False` if `is_sample` else `is_official_source_url(source_url)` | `review_status == "approved"` | `published_date` ISO or `None` | `bool(is_sample)` |
| `build_guideline_row_provenance` | `GET/POST /guideline-values` | `"synthetic"` if `is_sample` else `"unverified"` | `"seed"` if `is_sample`; else `"official"` if official URL, `"unknown"` if non-official URL, `"user_entered"` if no URL | `False` if `is_sample` else `is_official_source_url(source_url)` | `False` | `as_of_date` ISO | `bool(is_sample)` |
| `build_guideline_summary_provenance` | `GuidelineComparisonBlock` in `/fair-price`, `/pin`, `/compare` | `"unverified"` | `"unknown"` if unavailable; else `"official"` iff non-empty URLs exist AND **all** are official; `"unknown"` if any non-official URL; `"user_entered"` if no URL | `True` iff available, has URLs, and **all** pass `is_official_source_url` | `False` | latest `as_of_date` ISO | `False` |
| `build_document_provenance` | `POST/GET /documents*` | `"user_input"` | `"user_entered"` | `False` | `False` *(user confirmation stays on `review_status`)* | `upload_timestamp` date ISO | `False` |
| `build_computed_provenance` | `/predict`, `/fair-price`, `/pin`, `/compare`, `/simulation/*`, `/report/meta`, `/localities/{id}/context`, `/documents/{id}/screen`, `ReliabilityBlock` | `training_data_origin` (`"synthetic"` for ML, `"unverified"` if no training data) | `"model_output"` | `False` | `False` | snapshot `as_of` | `False` |
