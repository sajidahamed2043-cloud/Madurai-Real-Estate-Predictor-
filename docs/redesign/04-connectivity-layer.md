# Frontend Connectivity Layer (`04-connectivity-layer.md`)

**Date:** 2026-12-16
**Branch:** `feature/frontend-connectivity-layer`
**Scope:** Audit of current frontend–backend plumbing, additive backend status fields on `GET /api/health`, shared plain-JS `httpClient.js` (with `node --test` unit suite), `useApiRequest` + `useConnectionMonitor` hooks, 4 shared request-state components + global `OfflineStrip`, and pilot migration of (1) the header status pill and (2) the initial localities load on `MaduraiMap`.

---

## 1. Read-Only Audit of Existing Connectivity

### 1a. Transport, Base URL, Headers & CORS/Proxy Setup

- **HTTP transport:** Native `fetch()` via `frontend/src/api/client.js`. `axios` (`^1.7.9`) is listed in `frontend/package.json` but has **zero imports** anywhere in `frontend/src/`.
- **Base URL source:** `import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8001"` (`frontend/.env.local` sets `VITE_API_BASE_URL=http://127.0.0.1:8001`).
- **Vite proxy vs CORS:** `frontend/vite.config.js` configures a dev proxy for `/api` → `http://127.0.0.1:8001` (`changeOrigin: true`), while `client.js` prepends the absolute `http://127.0.0.1:8001` URL, so browser requests go cross-origin from `http://localhost:5173` to `http://127.0.0.1:8001` and rely on FastAPI's `CORSMiddleware` (`allow_origins=settings.cors_origins_list`, `allow_methods=["*"]`, `allow_headers=["*"]` in `backend/app/main.py`).
- **Headers:** `Content-Type: application/json` when `body !== undefined` (omitted on `uploadDocument` so the browser sets the `multipart/form-data` boundary); `X-Admin-Key` attached via `buildAdminHeaders(adminKey)` on admin-guarded infrastructure notice/scrape mutations.
- **Timeouts & unmount cancellation before this phase:** **None** (`0` `AbortController` usages in `client.js`; only simple boolean `cancelled` flags inside 2 `useEffect`s).

### 1b. Why `HealthBadge` Duplicated Initial Fetches

1. On mount, `App.jsx` immediately called `refreshLocalities()` (`GET /api/v1/localities`) and `refreshProjects()` (`GET /api/v1/infrastructure/projects`), while `HealthBadge.jsx` mounted and called `checkHealth()` (`GET /api/health`).
2. `App.jsx` passed `handleBackendHealthy` (`useCallback(..., [localities.length, projects.length, ...])`) as `onHealthy` to `HealthBadge`.
3. Whenever `GET /api/health` resolved *before* `/localities` or `/projects` finished, `onHealthy()` saw `localities.length === 0` / `projects.length === 0` and fired a **second** `GET /api/v1/localities` and `GET /api/v1/infrastructure/projects`.
4. Worse, when `localities.length` and `projects.length` subsequently changed from `0` to `18` / `33`, `handleBackendHealthy` got a new function identity → `HealthBadge`'s `checkHealth = useCallback(..., [onHealthy])` got a new identity → `useEffect(() => { checkHealth(); ... }, [checkHealth])` re-ran and fired **extra `GET /api/health` calls** on initial load.

### 1c. Complete Frontend Call-Site Audit Table (Before Pilot)

| # | Component / Hook | Client Function | Method & Path | Headers | Timeout / Abort Before | Error / Offline Pattern Before | Status in This Phase |
|---|---|---|---|---|---|---|---|
| 1 | `HealthBadge.jsx` | `fetchHealthStatus` | `GET /api/health` | None | None (30s `setInterval`, ran even when tab hidden) | `try/catch` → `status: "offline"` | **Migrated (Pilot A)** → `useConnectionMonitor` + `httpClient` |
| 2 | `App.jsx` → `MaduraiMap.jsx` | `fetchLocalities` | `GET /api/v1/localities` | None | None | `setLocalitiesError(err.message)` + banner exposing raw `/api/v1/localities` | **Migrated (Pilot B)** → `useApiRequest` + `RequestStates` |
| 3 | `App.jsx` | `fetchSeededProjects` | `GET /api/v1/infrastructure/projects` | None | None | Silent catch (`return null`) | Backlog (Phase 5: Explore) |
| 4 | `useParcelLocationForm.js` | `fetchLocalityContext` | `GET /api/v1/localities/{id}/context` | None | Boolean `cancelled` flag only | Generic `setContextError(err.message)` | Backlog (Phase 4: Valuate) |
| 5 | `ValuationPanel.jsx` | `predictValuation` | `POST /api/v1/valuation/predict` | `Content-Type: application/json` | None | Generic `setPredictError(err.message)` | Backlog (Phase 4: Valuate) |
| 6 | `ValuationPanel.jsx` | `checkFairPrice` | `POST /api/v1/valuation/fair-price` | `Content-Type: application/json` | None | Generic `setFairError(err.message)` | Backlog (Phase 4: Valuate) |
| 7 | `ExplanationPanel.jsx` | `checkFairPrice` | `POST /api/v1/valuation/fair-price` | `Content-Type: application/json` | None | Generic `setError(err.message)` | Backlog (Phase 4: merged into Valuate) |
| 8 | `PinValuationPanel.jsx` | `valuatePin` | `POST /api/v1/valuation/pin` | `Content-Type: application/json` | None | Checks `err.code` (`out_of_area`/`out_of_coverage`) + generic alert | Backlog (Phase 5: Explore / Pin) |
| 9 | `ValuationReport.jsx` | `fetchReportMeta` | `GET /api/v1/report/meta` | None | Boolean `cancelled` flag only | `ErrorNotice` (`metaError`) | Backlog (Phase 4: Valuate Report) |
| 10 | `ComparePlotsPanel.jsx` | `comparePlots` | `POST /api/v1/valuation/compare` | `Content-Type: application/json` | None | Checks `err.isNetworkError` + `err.plot` + `ErrorNotice` | Backlog (Phase 6: Compare) |
| 11 | `SimulatorPanel.jsx` | `simulateInfraScenarios` | `POST /api/v1/simulation/scenarios` | `Content-Type: application/json` | None | Generic `setError(err.message)` | Backlog (Phase 6: What-If) |
| 12 | `client.js` *(unused)* | `simulateInfraUplift` | `POST /api/v1/simulation/infra-uplift` | `Content-Type: application/json` | None | Unused in UI | Backlog (Retire in Phase 6) |
| 13 | `DocumentsPanel.jsx` | `uploadDocument` | `POST /api/v1/documents/upload` | Multipart `FormData` | None | Generic `setUploadError(err.message)` | Backlog (Phase 7: Data & Verify) |
| 14 | `DocumentsPanel.jsx` | `reviewDocument` / `fetchDocument` | `POST /api/v1/documents/{id}/review`, `GET .../documents/{id}` | `Content-Type: application/json` | None | Handles `409` sync + `setReviewError` | Backlog (Phase 7: Data & Verify) |
| 15 | `ScreeningChecklist.jsx` | `screenDocument` | `POST /api/v1/documents/{id}/screen` | `Content-Type: application/json` | None | Generic `setError(err.message)` | Backlog (Phase 7: Data & Verify) |
| 16 | `NoticesPanel.jsx` | `fetchScrapeRuns` / `triggerScrapeRun` | `GET` & `POST /api/v1/infrastructure/scrape/run(s)` | Optional `X-Admin-Key` | None | Handles `401`/`409`/`422`/`429` `retryAfter` + generic error | Backlog (Phase 7: Data & Verify) |
| 17 | `NoticesPanel.jsx` | `fetchInfrastructureNotices` / `fetchInfrastructureNotice` | `GET /api/v1/infrastructure/notices`, `GET .../notices/{id}` | None | None | `ErrorNotice` + per-row `rowErrorById` | Backlog (Phase 7: Data & Verify) |
| 18 | `NoticesPanel.jsx` | `createManualNotice`, `patchInfrastructureNotice`, `approve...`, `reject...` | `POST`/`PATCH /api/v1/infrastructure/notices*` | Optional `X-Admin-Key` | None | Handles `422` `fieldErrors` + `rowErrorById` | Backlog (Phase 7: Data & Verify) |
| 19 | `NoticesPanel.jsx` | `fetchSeededProjects` | `GET /api/v1/infrastructure/projects` | None | None | `projectsError` + `Retry` button | Backlog (Phase 5 / Phase 7) |

---

## 2. What This Phase Built

1. **Additive Backend Status (`GET /api/health` in `backend/app/api/routers/health.py`):**
   - Preserves `status` (`"ok"` | `"degraded"`), `db_connected`, `db_backend`, `environment`.
   - Adds `model_loaded` (`bool`), `model_variant` (`str | null`), `training_data_origin` (from `CURRENT_TRAINING_DATA_ORIGIN`), and `server_time` (UTC ISO-8601). Exposes zero file paths, secrets, connection URLs, or row counts.
2. **Shared Plain-JS HTTP Client (`frontend/src/api/httpClient.js`):**
   - Single base URL resolver, 15s default `AbortController` timeout (overridable), 7 stable error kinds (`offline`, `timeout`, `aborted`, `validation`, `client`, `server`, `parse`), `X-Request-Id` extraction, user-safe message sanitizer (strips raw `/api/...` paths), up to 2 short-backoff retries strictly for idempotent `GET` on `offline`/`timeout`/`server`, and per-caller-abort-safe in-flight `GET` deduplication.
   - Tested with 17 unit tests via Node's built-in `node --test` (`npm run test:unit`: 9 HTTP client tests + 8 pure hook state-machine tests in `requestStateMachine.test.js`).
3. **Hooks & Shared State Components:**
   - `requestStateMachine.js` + `useApiRequest.js` (`idle | loading | success | empty | error | offline`, keeps stale data during refetch, resets to `loading` on `retry()`, aborts on unmount with zero state mutation, auto-refetches on reconnect).
   - `useConnectionMonitor.js` (visibility-aware adaptive polling + `reconnectCount` recovery signal).
   - `RequestStates.jsx` (`LoadingState`, `EmptyState`, `ErrorState` with collapsible technical details, `OfflineState`, and global `OfflineStrip`).

---

## 3. Migration Backlog (Phases 4–7) & Legacy Client Deprecation Rule

**Deprecation rule:** The legacy `frontend/src/api/client.js` module will be **deleted in the Hardening phase** once every item in the backlog below is migrated. **Until then, no new code may import or call `frontend/src/api/client.js`** — all new and rewritten code must use `frontend/src/api/httpClient.js` and `useApiRequest`.

| Target Phase | Screen / Surface | Call Sites to Migrate to `httpClient` + `useApiRequest` + `RequestStates` |
|---|---|---|
| **Phase 4** | **Valuate** (Valuation, SHAP, Fair Price, Report) | ~~`fetchLocalityContext`, `checkFairPrice`~~ (**Migrated** to `fetchLocalityContextWithClient` + `postFairPriceWithClient` in `ValuateView`; `predictValuation` retired from Valuate); remaining: `fetchReportMeta` (`ValuationReport`) |
| **Phase 5** | **Explore** (Map, Side Panel, Pin Valuation, Buyer-Facing Projects) | `fetchSeededProjects` (`GET /api/v1/infrastructure/projects`), `valuatePin` (`POST /api/v1/valuation/pin`) |
| **Phase 6** | **Compare and What-If** | `comparePlots`, `simulateInfraScenarios` (retire unused `simulateInfraUplift`) |
| **Phase 7** | **Data and Verify** (Documents, Notices, Guideline Values) | `uploadDocument` (with `SLOW_TIMEOUT_MS`), `fetchDocument`, `reviewDocument`, `screenDocument`, `fetchScrapeRuns`, `triggerScrapeRun`, `fetchInfrastructureNotices`, `fetchInfrastructureNotice`, `createManualNotice`, `patchInfrastructureNotice`, `approveInfrastructureNotice`, `rejectInfrastructureNotice`, plus `/api/v1/guideline-values*` endpoints |

---

## 4. Visual Evidence Inventory (`docs/redesign/screenshots/after-connectivity/`)

| Screenshot | What It Verifies | Backend Used |
|---|---|---|
| `01-loading.png` | New `LoadingState` (`"Loading Madurai localities…"`) + `API: Checking…` | Real workflow (initial load during GET retry window) |
| `02-offline.png` | `API: OFFLINE \| DB: Disconnected`, global red `OfflineStrip`, and new amber `OfflineState` | Real backend stopped |
| `03-success.png` | `API: ONLINE \| DB: Connected (sqlite)` + live Simmakkal locality rate | Real FastAPI backend |
| `04-recovery-in-place.png` | Automatic `OFFLINE → ONLINE` recovery in-place (no reload, banners auto-cleared, live rate refetched) | Real FastAPI backend started while tab stayed open |
| `05-error-out-of-coverage.png` | **Old UI** (`422 out_of_coverage` from `PinValuationPanel`, **not** the new `ErrorState` component) | Real FastAPI backend |
| `06-empty-stub-backend.png` | **New `EmptyState`** + `Retry` button on `GET /api/v1/localities` *(tests frontend component only, not backend behaviour)* | Out-of-repo throwaway stub HTTP server (deleted after capture) |
| `07-error-stub-backend.png` | **New `ErrorState`** + `Retry` button + expanded `Technical details` (`Kind: server`, `Status: HTTP 500`, `Request ID: stub-req-500-01`) *(tests frontend component only, not backend behaviour)* | Out-of-repo throwaway stub HTTP server (deleted after capture) |
| `08-retry-after-error-stub-backend.png` | Clicking `ErrorState`'s **`Retry`** button clears the error in-place and loads localities *(tests frontend component only, not backend behaviour)* | Out-of-repo throwaway stub HTTP server (deleted after capture) |
