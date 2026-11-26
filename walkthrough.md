# Module 3 Walkthrough: Infrastructure Projects

This module adds a curated infrastructure-project data layer and parcel-level
infrastructure proximity features. It does not scrape government websites; the
seed JSON is illustrative and intentionally unverified.

## What was built

### 1. Data model

`backend/infrastructure/models.py` defines:

- `ProjectType` enum: `road_project`, `ring_road`, `it_park`, `master_plan_change`,
  `metro_or_rail`, `hospital`, `school`, `commercial_hub`, `other`.
- `ProjectStatus` enum: `proposed`, `approved`, `under_construction`, `completed`.
- `InfrastructureProject`, storing name, type, status, announced date, expected
  completion year, coordinates, locality, source URL, verification flag, and notes.

The table is named `infrastructure_seed_projects`. This deliberately avoids
colliding with the pre-existing legacy `infrastructure_projects` table/model in
the repository. The model uses the shared SQLAlchemy `Base`, portable `Enum`
columns (`native_enum=False`, stored as VARCHAR plus a check constraint), and a
unique constraint on `(name, locality)`.

### 2. Seed data

`data/seed/infrastructure_projects.json` contains 30 illustrative projects
covering all 18 Module 2 localities. It includes one of each project type and a
mix of statuses. Every record has:

- `source_verified: false`
- `source_url: null`
- no invented official URLs

The top-level `_disclaimer` states that the records are illustrative and must be
verified against government sources before real-world use.

### 3. Loader

`backend/infrastructure/loader.py` exposes:

```python
load_seed_projects(session, path) -> dict[str, int]
```

It:

- reads either a top-level `{"projects": [...]}` object or a bare JSON list;
- validates every locality against `ml.data_generation.localities.MADURAI_LOCALITIES`
  and raises a clear `ValueError` for unknown localities;
- validates project types and statuses against the enums;
- parses ISO-format announced dates;
- matches existing rows on `(name, locality)`, updating them in place, so repeat
  runs do not create duplicates;
- creates the module table if it does not already exist;
- commits on success and rolls back on failure.

A CLI is included for loading the default seed file.

### 4. Proximity features

`backend/infrastructure/features.py` exposes `haversine_km(...)` and:

```python
compute_infra_features(parcel_lat, parcel_lon, projects) -> dict
```

The returned columns are:

| Feature | Meaning |
| --- | --- |
| `dist_nearest_ring_road_km` | Nearest ring-road project, or `None` |
| `dist_nearest_it_park_km` | Nearest IT-park project, or `None` |
| `dist_nearest_metro_or_rail_km` | Nearest metro/rail project, or `None` |
| `dist_nearest_hospital_km` | Nearest hospital project, or `None` |
| `dist_nearest_school_km` | Nearest school project, or `None` |
| `count_infra_projects_3km` | Count of all project types within 3 km |
| `count_approved_or_under_construction_5km` | Count of approved/under-construction projects within 5 km |
| `nearest_project_expected_completion_year` | Completion year of the geometrically nearest project overall, or `None` |

Distances use the Haversine formula in pure Python. Missing project types return
`None`, never infinity. Radius comparisons are inclusive (`<= 3.0`, `<= 5.0` km).

Project rows may be SQLAlchemy model instances or plain dictionaries, which keeps
the function easy to test without a database.

### 5. Integration

`backend/infrastructure/__init__.py` exposes:

```python
build_infra_feature_frame(parcels_df, session) -> pd.DataFrame
```

It reads the curated projects from the session, computes features for every parcel,
and appends them to the Module 2 DataFrame. The input index, row order, row count,
and existing columns are preserved. Nothing is written to disk. Existing copies of
the feature columns are replaced if present.

### 6. Tests

`tests/test_infrastructure.py` covers:

- Haversine sanity against a known city pair, symmetry, and zero distance;
- loader idempotency (run twice, unchanged row count);
- rejection of an unknown locality;
- `None` distances for missing project types;
- feature-frame columns, row count, and id preservation.

## Running the tests on Windows

From PowerShell, in the project root:

```powershell
cd "C:\Users\DELL\Desktop\madurai real estate investment and predictor\madurai-land-intelligence"
.venv\Scripts\python.exe -m pytest tests\test_infrastructure.py -v
```

Run the full existing suite:

```powershell
.venv\Scripts\python.exe -m pytest
```

If you prefer activating the environment first:

```powershell
.venv\Scripts\Activate.ps1
python -m pytest tests\test_infrastructure.py -v
python -m pytest
```

If PowerShell blocks activation, use the direct `.venv\Scripts\python.exe ...`
commands above, or run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.venv\Scripts\Activate.ps1
```

## Loading the seed data

Run from the `backend` directory so the application package imports resolve:

```powershell
cd "C:\Users\DELL\Desktop\madurai real estate investment and predictor\madurai-land-intelligence\backend"
..\.venv\Scripts\python.exe -m infrastructure.loader
```

Expected first run:

```text
Infrastructure seed loaded: 30 inserted, 0 updated, 30 records in file.
```

Expected second run:

```text
Infrastructure seed loaded: 0 inserted, 30 updated, 30 records in file.
```

A custom seed path can be supplied:

```powershell
..\.venv\Scripts\python.exe -m infrastructure.loader --path "..\data\seed\infrastructure_projects.json"
```

## Using the feature frame

Load the seed first, then run:

```python
import sys
sys.path.insert(0, "backend")

import pandas as pd
from app.db.session import SessionLocal
from infrastructure import build_infra_feature_frame

parcels = pd.read_csv("data/raw/parcels_synthetic.csv")

with SessionLocal() as session:
    enriched = build_infra_feature_frame(parcels, session)

print(enriched.shape)
```

## Assumptions and caveats

1. **All seed data is illustrative.** Project names, dates, coordinates, statuses,
   and completion years are approximate benchmarks, not verified government facts.
   `source_verified` is false and `source_url` is null for every row.
2. **Coordinates are approximate.** They are chosen near the 18 Module 2 locality
   centres and are suitable only for synthetic feature engineering.
3. **Distances are straight-line Haversine distances**, not road-network or travel
   distances.
4. **The module table is separate from the legacy infrastructure table.** This keeps
   the existing modules' behaviour unchanged. The loader creates the module table
   with SQLAlchemy `create_all`; no new Alembic revision was added in this module.
5. **No new runtime dependency was added.** `pytest` was already present in
   `backend/requirements.txt` and is also pinned in `requirements-dev.txt`.
6. **The seed DataFrame does not contain a parcel `id` column.** The integration
   function therefore preserves the input index/order positionally. If the input
   contains an `id` or `parcel_id` column, it is preserved unchanged.
7. **Nearest completion year** refers to the geometrically nearest project overall.
   If that project has no expected completion year, the feature is `None`.
8. **Loader commits the supplied session.** This matches the other seed scripts in
   the project. On error it rolls back and re-raises.
9. **Legacy ORM compatibility.** The repository already contains a different model
   also named `InfrastructureProject`. Two relationship strings in
   `backend/app/models/infrastructure_project.py` were changed to fully qualified
   paths so SQLAlchemy can resolve them unambiguously. No legacy table, column,
   status, or feature behaviour was changed.

## Files created or changed

Created:

- `backend/infrastructure/__init__.py`
- `backend/infrastructure/models.py`
- `backend/infrastructure/loader.py`
- `backend/infrastructure/features.py`
- `data/seed/infrastructure_projects.json`
- `tests/test_infrastructure.py`
- `requirements-dev.txt`
- `walkthrough.md`

Changed:

- `backend/app/models/infrastructure_project.py` (two relationship strings fully
  qualified to avoid SQLAlchemy registry ambiguity with the new model class name)
