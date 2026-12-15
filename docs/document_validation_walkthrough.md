# Document-Assisted Patta/Chitta Validation Walkthrough

## What This Module Does

The `backend/documents/` package validates **input consistency** between a user-uploaded scanned patta or chitta image and the parcel details entered for valuation:

1. **OCR (`ocr.py`)**: Wraps `pytesseract` (English `eng` language pack) with a configurable executable path under `document_validation.tesseract_cmd` in [config.yaml](file:///c:/Users/DELL/Desktop/madurai-land-intelligence/config.yaml).
2. **Field Extraction (`fields.py`)**: Pure-Python regex and keyword extractors (no OCR dependency) for:
   - **Survey number**: `S.No`, `Survey No`, `Sy.No` with optional subdivisions (e.g. `123/4A`)
   - **Area + original unit**: `sqft`, `sqm`, `acre`, `cent`, `ground` (no unit conversion)
   - **Land classification**: `residential`, `commercial`, `agricultural`, `industrial`, `unknown` (English whole-word keyword lists)
   - **Locality**: Earliest-mention resolution reusing [locality_aliases.yaml](file:///c:/Users/DELL/Desktop/madurai-land-intelligence/backend/infrastructure/locality_aliases.yaml)
3. **Consistency Comparison (`compare.py`)**: Compares OCR-extracted fields against user entries, emitting `match`, `mismatch`, `unit_mismatch`, `missing_in_document`, or `missing_in_user` per field.
4. **Explicit User Review (`review.py`)**: Auto-extracted fields are **never** marked `document-verified`. A submission is labeled `document_verified=True` only after the user explicitly confirms or corrects all four required fields.
5. **Persistence (`models.py` + Alembic migration)**: Stores submissions in `document_submissions` via `DocumentSubmission` on the shared SQLAlchemy `Base`, persisting owner-redacted OCR text in `redacted_ocr_text` (via `redact_owner_lines()`).

## What This Module Does NOT Do

> [!WARNING]
> **NO AUTHENTICITY OR LEGAL TITLE VERIFICATION**
> This module checks **input consistency only**. It does **NOT** verify document authenticity, detect forgeries, validate ownership, or cross-check against official Tamil Nadu government registries (e.g. TNREGINET, Tamil Nilam, or e-Services). A `document-verified` label means only that the user reviewed and confirmed the extracted fields against their valuation inputs.

## CLI Usage

All commands are run from the project root (`C:\Users\DELL\Desktop\madurai-land-intelligence`):

### 1. Submit a Scanned Document
```powershell
.\.venv\Scripts\python.exe -m backend.documents.cli submit path\to\patta.png `
  --locality "Tallakulam" `
  --survey "123/4A" `
  --area "2400 sqft" `
  --class "residential"
```
Saves a `DocumentSubmission` with `document_verified=False`, prints the per-field consistency checks table, and prints the submission `id`.

### 2. Review & Confirm (or Correct) Fields
Accept all non-empty extracted fields:
```powershell
.\.venv\Scripts\python.exe -m backend.documents.cli confirm 1 --accept-all
```
Or correct specific fields while confirming:
```powershell
.\.venv\Scripts\python.exe -m backend.documents.cli confirm 1 --accept-all --set survey="123/4A" --set area="2400 sqft"
```
Sets `document_verified=True` only when all four required fields (`locality`, `survey_number`, `area`, `classification`) are explicitly confirmed and non-empty.

### 3. Inspect a Submission
```powershell
.\.venv\Scripts\python.exe -m backend.documents.cli show 1
```
Displays the redacted OCR text (`redacted_ocr_text`), extracted fields, user entries, consistency checks, and `document_verified` state.

## Running Tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests/documents -q
.\.venv\Scripts\python.exe -m pytest -q
```
