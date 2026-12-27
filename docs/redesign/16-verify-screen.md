# Phase 7b — Verify Screen (`#verify` & Printable Report)

Branch: `feature/verify-screen` (branched from `main` @ `ef54c45`, after Step 0 `fix/6b-closeouts` merge).

## Step 1 — Read-Only Audit

### (a) Endpoints, payloads, state & old `client.js` usage (before migration)

| Component | Endpoints (method + path) | Key state | Used old `client.js`? |
|---|---|---|---|
| `DocumentsPanel.jsx` | `POST /api/v1/documents/upload` (`FormData`), `POST /api/v1/documents/{id}/review`, `GET /api/v1/documents/{id}` | file, optional comparison fields, upload/review status, `doc`, redacted OCR toggle | Yes (now migrated to `httpClient.js`) |
| `ScreeningChecklist.jsx` | `POST /api/v1/documents/{id}/screen` | localityId, landType, areaSqft, loading/error/result | Yes (now migrated to `httpClient.js`) |
| `ValuationReport.jsx` | `GET /api/v1/report/meta` | `meta`, `metaError`, `generatedAt` | Yes (now migrated to `httpClient.js` + `useApiRequest`) |

### (b) Upload & OCR pipeline (redaction order & storage)

- **Accepted types:** `.png`, `.jpg`, `.jpeg`, `.tif`, `.tiff`, `.bmp`, `.webp`, `.gif`, `.pdf`.
- **Size limit:** `10 MB` (`MAX_UPLOAD_BYTES = 10 * 1024 * 1024`).
- **Upload limit:** The server reads the multipart upload in 1 MB chunks and stops after the first chunk that takes the total over 10 MB. It returns HTTP `413` with *"Uploaded file exceeds the 10 MB limit."* before OCR starts.
- **Temporary-file handling:** The server keeps accepted upload bytes in memory, while the OCR helper writes an image or first-page PDF render inside a `TemporaryDirectory`. The directory is removed on both successful OCR and OCR failure. No original upload is retained.
- **Redaction timing:** `backend/documents/pipeline.py` extracts structured fields from the OCR text and runs `redact_owner_lines(raw_ocr_text)`. The API response and `PattaChittaDocument` storage expose an empty `redacted_ocr_text` field, so raw or redacted OCR text is not returned or persisted by this endpoint.
- **Privacy regression test:** `tests/test_verify_privacy.py` uploads a SAMPLE patta with invented owner `SAMPLE_OWNER_THIRU_KUMARAN_999` on a temp SQLite DB and asserts it never appears in DB columns, API response, or `caplog.text`.

### (c) `pymupdf` behaviour when blocked by Windows Application Control

- `backend/documents/pipeline.py` checks `import pymupdf` lazily inside a try/except and raises `RuntimeError` → HTTP `503` when unavailable or blocked.
- `frontend/src/verify/verifyLogic.js` maps HTTP `503` (or messages mentioning `tesseract`, `pymupdf`, or `ocr`) to `ocr_unavailable` with a plain message: *"OCR reader is unavailable on this machine (Tesseract or PDF support is missing)."*

### (d) Patta autofill path into Valuate

- When a user clicks **Confirm Extraction** in `DocumentsPanel.jsx`, `onDocumentConfirmed(merged)` fires into `App.jsx`, storing the confirmed document fields and prefilling Valuate's locality, land type, and area (converted to sq ft when cents/other units are parsed).
- Verified end-to-end against a temp copy of `dev.db` during Phase 7b browser verification.

### (e) Wording audit (no legal verification or approval claims)

- `DocumentsPanel.jsx` displays *"Machine-read (English only). Check every field against your document before confirming."* before confirming, and *"No fields could be read from this file…"* when `hasExtractedFields(doc)` is false.
- `ScreeningChecklist.jsx` shows *"Screening aid only — compares extracted text with your inputs. It is not legal verification or proof of title."* directly in the title area.
- Missing / `"Cannot verify"` items are mapped via `mapScreeningStatusLabel()` to `"Not checked"` — never shown as passed — in both `ScreeningChecklist.jsx` and `ValuationReport.jsx`.

## Step 2 — Changes Made

- **`frontend/src/api/httpClient.js`:** Added `uploadDocumentWithClient`, `fetchDocumentWithClient`, `reviewDocumentWithClient`, `screenDocumentWithClient`, and `fetchReportMetaWithClient`.
- **`frontend/src/verify/verifyLogic.js`:** Pure validation, upload error classification (`offline`, `ocr_unavailable`, `too_large`, `wrong_type`, `unreadable`, `server`), `hasExtractedFields`, `mapScreeningStatusLabel`, and fixed copy constants.
- **`frontend/src/verify/__tests__/verifyLogic.test.js`:** 4 unit tests covering validation, error classification, no-fields detection, and `"Not checked"` mapping.
- **`frontend/src/components/DocumentsPanel.jsx`**, **`ScreeningChecklist.jsx`**, **`ValuationReport.jsx`:** Migrated off `../api/client` to `httpClient.js`, `useApiRequest`, and `RequestStates` (`LoadingState`, `ErrorState`, `OfflineState`).
- **`frontend/src/styles.css`:** `@media print` A4 rules updated to keep `table` intact (`break-inside: avoid`), keep section headings with their content (`break-after: avoid`), and preserve crisp borders on `.demo-chip` and `.evidence-badge`.
- **`tests/test_verify_privacy.py`:** Privacy regression test on a temp SQLite DB using an invented SAMPLE patta.

## Remaining Old `client.js` Importers (after Phase 7b)

| File | Status |
|---|---|
| `frontend/src/components/NoticesPanel.jsx` | Active, out of scope for Phase 7b |
| `frontend/src/components/ComparePlotsPanel.jsx` | Legacy / unmounted |
| `frontend/src/components/PinValuationPanel.jsx` | Legacy / unmounted |
| `frontend/src/components/SimulatorPanel.jsx` | Legacy / unmounted |

## Bug Caught & Fixed During Browser Verification

- **`reviewDocumentWithClient` used `PATCH` instead of `POST`:** Backend `backend/app/api/routers/documents.py:207` exposes `@router.post("/{document_id}/review")`. Browser click on **Confirm Extraction** returned `HTTP 405 Method Not Allowed`.
- **Fix:** Switched `reviewDocumentWithClient` in `frontend/src/api/httpClient.js` to `apiClient.post(...)` and added wrapper tests in `frontend/src/api/__tests__/httpClientWrappers.test.js` covering `reviewDocumentWithClient` (`POST`), `screenDocumentWithClient` (`POST`), and `fetchReportMetaWithClient` (`GET`).
- **End-to-end verification (temp copy of `dev.db`):**
  - `POST /api/v1/documents/upload` with invented `sample_patta.png` → HTTP `201` (`72%` confidence, Simmakkal, Survey `123/44`, `residential`, machine-read English-only note displayed before confirming).
  - `POST /api/v1/documents/2/review` (`confirm`) → HTTP `200`, `review_status: "confirmed"`, `SAMPLE_OWNER_THIRU_KUMARAN_999` absent from response (`OWNER LEAKED: False`).
  - `POST /api/v1/documents/2/screen` → HTTP `200` (`matched: 3, needs_attention: 1, cannot_verify: 1` — `area_consistency` rendered as `"Not checked"`).

## Verification & Evidence

- Note on browser permissions: upload of `wrong_type.txt` was declined in the browser permission prompt (`custom(browser_upload:http://localhost:5173:wrong_type.txt)`); wrong-type validation is covered by `verifyLogic.test.js`.
- Screenshot preserved under `docs/redesign/screenshots/verify/` (`07-report.png` when copied from browser evidence).
- All live upload/write tests ran on a **temp copy** of `dev.db` via `DATABASE_URL`.
- `dev.db` SHA-256 is checked before and after each audit or test run and must remain unchanged.

## Manual Verification Sign-Off (on `78c5685`)

- **Passed (user-verified):** field correction (survey, locality, classification, area), confirm transition, consistency screening, and Valuate autofill.
- **Not checked in browser:** offline recovery, `400 px` viewport, keyboard focus check, and OCR unavailable (`503`).

## Hardening Backlog (from manual test)

- Server should require **all** confirmed fields on `POST /api/v1/documents/{id}/review` (currently only area value & unit are strictly required).
- Comparison warning displays a doubled backslash.
- Screening checklist says *"5 expected fields"* while the review card shows 4 editable fields (`locality`, `survey number`, `land classification`, `area`).
