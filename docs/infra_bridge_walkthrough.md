# Infrastructure Bridge Walkthrough (`backend/infrastructure/bridge.py`)

## Purpose

The infrastructure bridge connects human-approved, non-synthetic projects from the application table (`infrastructure_projects`, defined in [backend/app/models/infrastructure_project.py](file:///c:/Users/DELL/Desktop/madurai-land-intelligence/backend/app/models/infrastructure_project.py)) into the ML-side tables (`infra_projects` and `project_locality_links`, defined in [src/infrastructure/models.py](file:///c:/Users/DELL/Desktop/madurai-land-intelligence/src/infrastructure/models.py)).

An app row is bridged **only** when all of the following hold:
1. `infrastructure_projects.is_synthetic == False` (synthetic demo rows are never copied).
2. `infrastructure_projects.locality_id` is not null.
3. Exactly one `infrastructure_notices` row with `review_status == 'approved'` matches on `source_url` and `title` (exact match or prefix match for `" (notice <id>)"` collision suffixes).
4. Neither `source_authority` (`approved-notice:<notice_id>`) nor `name` already exists in `infra_projects` (idempotent; never overwrites).

The bridge writes **only** to `infra_projects` and `project_locality_links`. It never writes to `infrastructure_projects` or `infrastructure_notices`.

---

## Stage & Project-Type Mappings

Both mappings live in a single module: [backend/infrastructure/bridge.py](file:///c:/Users/DELL/Desktop/madurai-land-intelligence/backend/infrastructure/bridge.py).

### `STAGE_MAP` (App 6-Stage Vocabulary → ML 5-Stage Vocabulary)
| App Stage (`infrastructure_projects`) | ML Stage (`infra_projects`) |
|---|---|
| `announced` | `proposed` |
| `tendered` | `proposed` |
| `under_construction` | `under_construction` |
| `completed` | `completed` |
| `cancelled` | `cancelled` |
| `on_hold` | `proposed` |

### `TYPE_MAP` (App Project Type → ML `ProjectType`)
| App Project Type | ML `ProjectType` |
|---|---|
| `metro`, `railway` | `metro_or_rail` |
| `ring_road` | `ring_road` |
| `it_park` | `it_park` |
| `bus_terminus`, `bus_terminal` | `bus_terminal` |
| `hospital` | `hospital` |
| `education`, `school` | `school` |
| `flyover`, `highway`, `road_widening` | `road` |
| `airport`, `water_supply`, `drainage`, `civic`, `industrial_corridor`, `other`, any unmapped value | `other` |

*(Choice note: `airport` is mapped to `other` rather than `metro_or_rail` so `infra_type_transit_weight` remains strictly ground-transit focused.)*

---

## OFF by Default & How to Enable

The bridge is **OFF by default** in [config.yaml](file:///c:/Users/DELL/Desktop/madurai-land-intelligence/config.yaml):

```yaml
infra_bridge:
  include_approved_notices: false
  impact_weight: 0.3
```

- When `include_approved_notices: false`, `bridge_to_ml(session, enabled=False)` returns immediately with all counts zero and makes zero writes, leaving all existing ML features unchanged.
- To preview what would be bridged without writing:
  ```powershell
  .\.venv\Scripts\python.exe -m backend.infrastructure.bridge --dry-run
  ```
- To enable and run the bridge, set `infra_bridge.include_approved_notices: true` in [config.yaml](file:///c:/Users/DELL/Desktop/madurai-land-intelligence/config.yaml) and run:
  ```powershell
  .\.venv\Scripts\python.exe -m backend.infrastructure.bridge --run
  ```
  (When the flag is `false`, `--run` prints `bridge disabled in config.yaml` and exits `0`.)

---

## Known Limitations & Retraining Requirement

1. **Locality-Centroid Coordinates**: Approved notices inherit the centroid `(latitude, longitude)` of their resolved Madurai locality rather than exact site polygons or route waypoints. Each bridged project therefore receives a single `project_locality_links` row for its own locality with `distance_km = 0.0`.
2. **Assumed Default Impact Weight**: Bridged links use `impact_weight = 0.3` (configured via `infra_bridge.impact_weight` in `config.yaml`). This is an **ASSUMED** default, not an empirically fitted weight.
3. **Model Retraining Required**: Bridging rows into `infra_projects` and `project_locality_links` updates only the database tables used by `build_infrastructure_features()`. Saved LightGBM predictions will **not** reflect bridged projects until the model is explicitly retrained with `infra_session` enabled.

---

## Sample data

- The text files under `data/fixtures/gov_notices/` are **sample data** for offline pipeline testing (not official government orders).
- **Primary guard (recorded at ingest)**: `FixtureNoticeSource` inspects every line (including `#` comment headers) for `SAMPLE DATA` before stripping the header banner and sets `RawNotice.is_sample = True`, which `pipeline.py` persists on `infrastructure_notices.is_sample`.
- **Approval refusal**: `review_cli.py approve <id>` refuses any notice with `is_sample = True` and exits non-zero without promoting it.
- **Bridge refusal + host guard (second layer)**: `bridge.py`'s `select_bridgeable_projects()` refuses any app row whose matched notice has `is_sample = True`, and additionally checks [config.yaml](file:///c:/Users/DELL/Desktop/madurai-land-intelligence/config.yaml) `infra_bridge.blocked_url_hosts` (`example.madurai.gov.in`, `example.invalid`) as a second layer. Both are counted under `skipped_sample_source`.
- Real infrastructure notices intended for approval and bridging must come from official government sources without a sample banner and with real `source_url` values.
