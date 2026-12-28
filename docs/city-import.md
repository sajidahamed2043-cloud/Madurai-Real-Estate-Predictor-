# Importing and training a city

Run these commands from the repository root in PowerShell. Use the existing virtual environment and set `$env:RAPIDFUZZ_IMPLEMENTATION = 'python'`. Back up `dev.db` and record its hash first. These commands do not migrate or write the database.

## Prepare a pack

Copy the blank files in `docs/templates/city-pack/` into a private working directory. Fill in `manifest.json` and both CSVs. Keep source records separately with appropriate access controls. Use only data you are authorized to use. Never include owner names or other personal identifiers.

- `city_id` is a unique lowercase identifier of 2–48 characters, starting with a letter and containing letters, digits or underscores. `madurai` and `test_city` are reserved.
- `name` is the display name. `data_basis` is `real`, `unverified` or `synthetic`. Use `unverified` when evidence has not been verified. `as_of_date` is an ISO date. `source` is a non-personal lowercase reference ID using letters, digits, `_`, `:` or `-`.
- Locality coordinates and parcel coordinates are WGS84 decimal degrees. `zone_type` is `core`, `developed`, `developing` or `peripheral`. Locality names must be unique within the pack, ignoring case.
- `parcel_key` is an opaque lowercase hexadecimal identifier of 8–64 characters. Use a stable non-personal key. `area_sqft` is square feet, `road_width_ft` is feet, and `price_per_sqft` is INR per square foot. All must be positive. `land_type` is `residential`, `commercial` or `agricultural`. Each parcel must reference a listed locality.
- Headers and order must match the templates exactly. Extra columns, including owner fields, are rejected. Identical keys or matching feature fingerprints are deduplicated. Conflicting duplicates are rejected. Validation errors identify rows without printing their values.

## Validate, import and train

Replace `C:\private\city-pack` and `new_city` with your directory and city ID. Dry run is the default and writes nothing.

```powershell
$env:RAPIDFUZZ_IMPLEMENTATION = 'python'
.\.venv\Scripts\python.exe -m city_training import-pack --source C:\private\city-pack
.\.venv\Scripts\python.exe -m city_training import-pack --source C:\private\city-pack --apply
.\.venv\Scripts\python.exe -m city_training train --city new_city --version 1.0.0 --activate
```

Import writes a validated pack atomically under `city_data/<city>/`. Existing imports are not overwritten. Training writes an immutable `models_store/<city>/<version>/` with `model.joblib` and `report.json`. `--activate` updates that city's active version pointer. Omit it to leave the active version unchanged. Restart the API after importing a city so its city registry is refreshed. Model artifacts use pickle-based serialization, so only load artifacts produced by trusted training processes.

Training requires 120 distinct parcels, at least four represented localities and 20 parcels per locality. One locality is reserved for geographic evaluation. At least 60 training, 15 calibration and 15 random test rows must remain. These are engineering floors that allow separate evaluation sets, not evidence of adequate market coverage. Gather more representative data before relying on predictions. The report includes MAE in INR/sq ft, MAPE in percent, R², median baselines, counts and empirical 80% interval coverage on both test sets. Coverage can deteriorate substantially in a new locality.

## Fictional demonstration

The included Sundara Demo pack is entirely synthetic. It is hidden unless the API starts with `MLI_DEV_CITIES=1`. Use separate roots to avoid changing your normal imports and models.

```powershell
$env:MLI_CITY_DATA_ROOT = Join-Path $env:TEMP 'mli-demo-packs'
$env:MLI_MODEL_ROOT = Join-Path $env:TEMP 'mli-demo-models'
$env:MLI_DEV_CITIES = '1'
.\.venv\Scripts\python.exe -m city_training import-pack --source .\examples\fictional_city
.\.venv\Scripts\python.exe -m city_training import-pack --source .\examples\fictional_city --apply
.\.venv\Scripts\python.exe -m city_training train --city sundara_demo --version 1.0.0 --activate
```

Start the API with those same variables and a temporary database as described in `AGENTS.md`. Select Sundara Demo and open Valuate. The city model endpoint is `/api/v1/city-model?city=<city>` and prediction is `POST /api/v1/city-model/valuation?city=<city>`. Other legacy tools remain limited to Madurai until their city-specific services are implemented.

The measured demonstration report is in `docs/fictional-city-report.json`. Its held-out locality had only 9.4% coverage for the nominal 80% interval. Synthetic scores do not establish real-world accuracy.
