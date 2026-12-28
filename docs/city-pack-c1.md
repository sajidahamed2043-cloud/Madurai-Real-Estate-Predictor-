Phase C1 extracts Madurai reference data while preserving the existing application behavior.
The active application still supports Madurai only. The tiny pack proves loader generality,
without claiming that request routing, database identity or model selection support another city.

The approved merged-main baseline is `7e93f0cc972efddb3721ab48dc69f52747efa33e`.
`fix/upload-limit` was already an ancestor of main, so its second merge was a no-op.
Merged-main gates passed with 750 pytest tests, 125 frontend tests, smoke 13/13 and a production build.
The main JavaScript asset measured 519,643 bytes.

The pre-refactor golden requests and responses were committed separately at `ef2440b`.
They contain all response fields, list order and exact numeric values for 15 requests.
Object-key order is ignored through canonical JSON serialization. No values are rounded,
masked, omitted or accepted with tolerances. The response-set SHA-256 is
`bc0bdfb9ff9be332d8f4e753d64a98364cd3e8215ffa00aaf39b33e3c41cdebd`.
Responses cover the locality list, contexts, predictions, fair-price explanations,
briefs and scenarios for locality IDs 1 and 18, a comparison of IDs 1 and 6,
budget finder, a valid pin and an out-of-area pin.

The following files are the canonical pack data under `city_packs/madurai/`.
All existing approximate, synthetic, assumed and unverified labels remain in effect.

| File | Required contents |
| --- | --- |
| `manifest.json` | Schema version 1, city ID, display name, pack version, country/currency/CRS, data origin, map centre, bounding box, snapshot date, provenance policy, file paths and SHA-256 hashes |
| `localities.json` | Ordered records with locality ID, name, latitude, longitude, zone, coordinate-verification flag and the two existing assumed base-price aliases |
| `aliases.json` | Canonical locality names mapped to ordered alias lists |
| `landmarks.json` | Ordered named coordinates for city centre, bus stand, railway, commercial hub, hospital, school and main-road reference categories |
| `projects.json` | Existing model snapshot with project identity, category, status, dates, coordinates, assumed influence parameters, provenance, route points and stage history |
| `curated_projects.json` | Existing separate notice/scenario seed catalogue with disclaimer, authority, status, dates, coordinates, cost, source and verification flags |
| `jurisdiction.json` | Country, state, authority, reference to the existing config file and its acquisition/building sections, unverified status and scope note |

JSON was chosen so the same ordered records and exact floating-point values are preserved.
The schemas live in `city_packs/loader.py` using the existing Pydantic dependency.
Unknown fields, wrong types, non-finite numbers, duplicate JSON keys, duplicate IDs/names,
ambiguous aliases, invalid coordinates, invalid project chronology and invalid route sequence
are rejected. Alias canonical names must exactly match the locality catalogue.
Every reference coordinate and map centre must be inside the declared coverage box.
Paths must remain within the pack, and all six referenced files must match their manifest hashes.
Pack JSON uses UTF-8 and LF line endings enforced by `.gitattributes`, keeping byte hashes
stable when the repository is checked out on Windows with `core.autocrlf=true`.
The jurisdiction config reference must remain within the repository and identify existing sections.
This validates configuration structure and does not establish legal correctness.

Historical imports in `ml/data_generation/localities.py`, `projects.py`, `constants.py`
and `backend/app/services/landmark_names.py` now project from that loader.
Document and notice alias readers use the same loader. The historical YAML alias path
and JSON seed path are compatibility pointers, without another copy of the lists.
Both backend infrastructure loaders and `src/infrastructure/loader.py` resolve the seed pointer.
The model snapshot and curated seed remain separate because their existing statuses and purposes differ.

`frontend/cityPackPlugin.js` invokes the same Python loader during Vite development and builds.
Its virtual module supplies the old frontend locality exports and the unchanged map centre.
There is no new HTTP endpoint or frontend dependency. A working project `.venv` is now
needed for Vite development/build commands. Invalid packs fail the build visibly.
Restart the API after changing pack data because compatibility exports are loaded at startup.
Vite watches the pack files and reloads the page after valid changes.

The test fixture under `tests/fixtures/city_pack/tiny/` has two synthetic localities with
IDs 7 and 42, different coordinates and one landmark in each category. It has no projects.
Both Python and the frontend build adapter load it. Existing Madurai count tests remain
as regression tests. Three seed tests now point their expected-data reads to the canonical
curated JSON file. Their assertions were retained.

Use these commands from the repository root with `RAPIDFUZZ_IMPLEMENTATION=python`.

```powershell
.\.venv\Scripts\python.exe -m city_packs.loader
.\.venv\Scripts\python.exe -m city_packs.loader --pack tests/fixtures/city_pack/tiny
.\.venv\Scripts\python.exe scripts/city_pack_golden.py
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
.\.venv\Scripts\python.exe scripts/smoke_test.py
```

`scripts/city_pack_golden.py` copies `dev.db` before importing the application and disposes
the temporary engine before cleanup on Windows. Its capture mode refuses to overwrite
an existing golden file. Normal use only compares against the committed baseline.
Pytest uses the existing temporary-database connection guard.

The following assumptions remain for later phases. They were deliberately preserved for C1 parity.

| Remaining assumption | Locations and later work |
| --- | --- |
| One active city | `city_packs/loader.py::madurai_pack`, Python compatibility exports and the Vite plugin select Madurai. Add request-scoped city selection later. |
| Database identity | `backend/app/models/locality.py` globally unique names, parcel locality FKs, guideline/document/project links and `src/infrastructure/models.py` lack city scoping. Add migrations later. |
| Locality API source | `backend/app/api/routers/v1.py` and `backend/brief/service.py` still enumerate localities from the global parcel dataset. A pack locality without parcels is not automatically exposed. |
| Positional locality identity | Generation, pin fallback, `frontend/src/App.jsx`, legacy `MaduraiMap.jsx` and `ComparePlotsPanel.jsx` still derive or fall back to list position plus one. The loader supports arbitrary IDs, but production adapters still preserve old semantics. |
| One model and dataset | `backend/app/main.py`, `ml/training/config.py`, explainability helpers and report metadata use global paths/state and one model variant. No city/version registry or model eviction exists. |
| Existing model vocabulary | Latitude/longitude, project names, zones and project-category distances encode the Madurai training geography. No retraining or feature changes occurred. |
| Existing feature snapshot | `ml/data_generation/add_project_features.py` and `backend/app/services/location_context.py` retain the fixed snapshot date, assumed-project policy and decay settings. The manifest records them but does not override pipeline behavior. |
| Synthetic generator assumptions | `ml/data_generation/constants.py` retains agricultural locality eligibility, degree-to-distance constants, jitter, land-use multipliers, zone modifiers and road-width distributions. `generate_parcels.py` retains area/price ranges and locality land-use probabilities. |
| Zone-derived urban/rural | `ml/data_generation/localities.py::derive_urban_rural` retains the four-zone mapping. It is not a verified administrative classification. |
| Coverage and distances | `config.yaml`, `backend/pin_valuation/config.py`, `resolver.py`, comparison/evaluation defaults retain the Madurai bbox, assignment limits, default road widths, feature categories and project-distance assumptions. The pack bbox is matching reference metadata only. |
| Training/evaluation policy | `ml/preprocessing/pipeline.py` retains the synthetic price floor. Training retains random split and five-fold grouped CV. `scripts/evaluate_models.py` retains global outputs and 18-locality report prose. Per-city temporal/spatial evaluation and evidence thresholds remain future work. |
| Acquisition/building logic | `backend/acquisition_cost`, `backend/plan_envelope` and `config.yaml` retain the existing unverified Tamil Nadu plain-sale and Rule 35 logic. Jurisdiction is a reference, not a generic legal engine. |
| Guideline/document scope | `backend/guideline`, `backend/documents`, `backend/doc_screening` and ingestion scripts retain Tamil Nadu document conventions, unit assumptions, shared thresholds and city-specific error messages. |
| Notice sources | `backend/infrastructure/config.py`, `sources/live_scraper.py`, models, CLI/config defaults and official-source checks retain Madurai source URLs, source names and example-host guards. Other cities may require different permitted collectors. |
| Reliability/provenance | Global comparable pools, calibration, training-origin constants, source labels and report limitations still refer to the existing synthetic Madurai model. |
| UI text and exports | App header, document title, shell navigation, Explore, Valuate, pin, locality panels, report fallback, notice placeholders and plan/house download names remain Madurai-specific. No city selector or city field was added to saved plans. |
| 3D locality density | `frontend/src/explore/price3dLogic.js` retains column width chosen for Madurai spacing. |
| Sample defaults | `frontend/src/api/client.js`, developer examples, collection workbook and notice/listing fixtures retain Madurai sample names, IDs, coordinates and projects. |
| Maintenance scripts | `scripts/reset_demo.py`, `landmark_check.py`, `make_collection_workbook.py`, `repair_notice_dates.py`, seed CLIs and validators retain Madurai labels or one-off project targets. |
| Existing regression expectations | `tests/test_api.py`, `test_data_generation.py`, `test_budget_finder.py`, `test_explore_api.py`, `test_localities_api.py`, `test_location_context.py`, `test_phase6_contract.py` and smoke retain exact Madurai counts. Other tests retain named locality/project fixtures and ID 18 checks. |
| Compatibility symbols and branding | `MADURAI_*` exports, logger names, comments, package descriptions, historical docs and migrations retain their names. They are not additional canonical lists. |
| Pack v1 scope | Country/currency are currently IN/INR. Landmark categories, zone vocabulary and both legacy project schemas are fixed. No parcel importer, real-data training pack or arbitrary-country rule support is claimed. |

No API schema, database schema, model artifact, legal value or UI design was changed.

Final C1 verification passed with 784 pytest tests, 127 frontend unit tests, smoke 13/13,
15/15 exact golden responses and a successful production build. The main JavaScript asset
remains 519,643 bytes. The existing Starlette deprecation and Vite large-chunk warnings remain.
Browser checks on a temporary database verified the locality list, Othakadai filtering and
keyboard activation, the map and a 400 px layout with no horizontal overflow.
Browser checks did not repeat every screen or force offline/WebGL failures in this extraction.
The temporary servers were stopped afterward.

An additional legacy CLI check found that `backend/infrastructure/loader.py` cannot start
because it imports `PROJECT_STATUS_VALUES` and `PROJECT_TYPE_VALUES` that its models module
does not export. Those imports are also present on the merged-main baseline. Its expected
seed record shape differs from the active curated seed. This unused entry point remains a
later cleanup item. The active `src/infrastructure/loader.py`, API and their tests pass.

The database SHA-256 before and after is
`8D1DE7CE3BD7564B0580934D118311FBB40EB7C88DD217FFBDBD1BAAA15F8CF2`.
No merge of C1 and no push were performed.
