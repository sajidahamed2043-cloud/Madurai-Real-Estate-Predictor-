# City scope C2

## Audit and migration

The API previously used one process-wide parcel dataframe, model, preprocessor,
SHAP explainer, calibration and landmark registry. Localities had globally unique
names. Guidelines, parcels, project links, notices and documents referenced
localities, with some records allowing no locality. Project histories and points
inherit ownership through their project. Scrape runs and document submissions
had no locality. The legacy ML infrastructure tables remain Madurai training
artifacts and must not be used to train another city without a separate migration.

The v1 routes include localities, context, brief, prediction, fair price, pin,
compare, budget finder, sensitivity, acquisition cost, simulations, projects,
guidelines, documents, infrastructure review and plan rules/envelopes. These
share cached data or reference database records. Browser request deduplication,
mounted views, selected localities, report snapshots and plan JSON also carry
city-specific state.

The SQLite migration adds a non-null city ID to localities, canonical projects,
notices, both document tables and scrape runs. Existing rows become madurai.
Dependent parcels, guidelines and project children inherit their city via their
foreign keys. Locality and canonical project names become unique per city.
The migration preserves IDs and checks foreign keys. Downgrade refuses to
discard another city's records. The script creates a timestamped backup first.
This is a separate SQLite revision marker, not an Alembic revision.

Stop the API and close database writers before running the following command.
The root database has not been migrated. The command writes a backup alongside
it and then changes it. Run only when ready to authorize that change.

~~~powershell
$env:RAPIDFUZZ_IMPLEMENTATION = 'python'
.\.venv\Scripts\python.exe scripts/city_scope_migration.py --database .\dev.db upgrade --allow-root
~~~

For a copy, omit --allow-root and specify its path. Rollback uses downgrade
instead of upgrade. Restore the pre-upgrade backup if data from another city
must be retained or the downgrade refuses. Keep backups private.

## Behavior

Use `?city=madurai` on v1 requests. Omitting it selects Madurai. Unknown cities
return 404. The registry currently has a trained model and jurisdiction only
for Madurai. Other cities return 503 for model and rules services. The
synthetic test pack is enabled only with `MLI_DEV_CITIES=1` on the API.
It supplies locality metadata without prices. Other services remain unavailable
for that pack. It is a read-only test surface, and has no trained model or
applicable jurisdiction. Do not use its placeholder jurisdiction file as law.

Changing the header city remounts the screens and clears prior results. Saved
plan files include cityId. Legacy files without it are treated as Madurai.
Loading a file for a different city asks the user to switch first.

The model and rule selection remains explicitly Madurai-only. New production
cities need scoped training artifacts, feature derivation, jurisdiction
configuration, ingestion and provenance review before enabling these services.
The existing guideline CSV importer is Madurai-specific. The old ML-side
infrastructure bridge also remains Madurai-only.

## Guideline CSV contract

Importer `backend/guideline/import_csv.py` accepts UTF-8, including a BOM.
Required headers are locality, street_name, land_type, rate_value, rate_unit,
source_url, source_note and as_of_date. is_sample is optional. Header names
must match exactly. Header-only example

~~~csv
locality,street_name,land_type,rate_value,rate_unit,source_url,source_note,as_of_date,is_sample
~~~

* locality matches Madurai aliases exactly first, then RapidFuzz ratio with
  threshold 80. Unmatched rows are reported and skipped.
* street_name must contain 1–255 characters after trimming.
* land_type may be blank or residential, commercial or agricultural.
* rate_value is a finite positive number in INR per rate_unit.
* rate_unit accepts per_sqft, per_sqm, per_cent or per_acre. Conversion to
  INR/sq ft divides by 1, 10.7639, 435.6 or 43560 respectively and rounds
  to four decimal places.
* source_url is a required header with an optional value of up to 512 characters.
  The importer does not verify the URL or its authority.
* source_note must be nonblank. as_of_date accepts an ISO date, conventionally
  YYYY-MM-DD. is_sample is true for 1, true, yes or y, ignoring case.
  Other values, including a missing value, become false. Explicitly mark
  sample rows true. Sample rows are excluded from guideline comparisons.
* Duplicate locality ID, street name, land type and date rows are skipped.
  --replace updates the matching rate and source fields. --dry-run validates
  without inserting rows. Review reported unmatched and rejected rows.

Run against a migrated temporary database first

~~~powershell
.\.venv\Scripts\python.exe -m backend.guideline.import_csv .\values.csv --dry-run
~~~
