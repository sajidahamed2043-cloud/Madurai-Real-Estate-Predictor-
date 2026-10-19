# Candidate Infrastructure Projects Reference — Madurai

> [!CAUTION]
> **UNVERIFIED CANDIDATE BENCHMARK DATA — NOT OFFICIAL PROJECT DOCUMENTS**
> All records in `ml/data_generation/projects.py`, the `infrastructure_projects` database table, and the `project_stage_histories` table are **UNVERIFIED CANDIDATE BENCHMARKS** (`is_verified = False`, `provenance_status = 'assumed'`).
> - Timelines, status progressions, geographic coordinates, and stage weights ($0.0 - 1.0$) are **assumed engineering weights** for testing proximity feature extractors, LightGBM spatial features, and counterfactual simulation modules.
> - **The reported locality influence rankings are synthetic mathematical proximity scores, NOT empirical market capitalization measurements or proof that infrastructure caused price appreciation.**
> - **The future Ingestion Module (`ingestion/`) will replace these candidate rows with official government project notifications and orders extracted from the Tamil Nadu Registration Department, DTCP, NHAI, and TNRERA.**
> - Do not use these parameters for commercial appraisal, legal title verification, or property investment decisions.

---

## 1. Candidate Infrastructure Projects Inventory

The following 12 candidate infrastructure projects represent major transport, healthcare, industrial, and civic investments across the Madurai metropolitan area:

| # | Project Name | Type | Current Status | Announced Date | Completed Date | Radius (km) | Assumed Strength | Route Waypoints | Provenance |
| :-: | :--- | :--- | :--- | :--- | :--- | :-: | :-: | :-: | :--- |
| 1 | **Kalaignar Centenary Library** | `civic` | `completed` | 2021-06-03 | 2023-07-15 | 2.5 | 0.65 | Point | `assumed` |
| 2 | **Madurai New Natham Elevated Highway (NH-785)** | `highway` | `completed` | 2018-02-15 | 2023-04-08 | 3.5 | 0.85 | 4 waypoints | `assumed` |
| 3 | **Periyar Bus Stand Modernization (Smart City)** | `bus_terminus` | `completed` | 2019-01-20 | 2021-12-08 | 2.2 | 0.70 | Point | `assumed` |
| 4 | **ELCOT IT Park Ilandaikulam** | `it_park` | `completed` | 2019-04-10 | 2022-09-15 | 3.0 | 0.80 | Point | `assumed` |
| 5 | **AIIMS Madurai at Thoppur** | `hospital` | `under_construction` | 2015-02-28 | - | 6.0 | 0.90 | Point | `assumed` |
| 6 | **Madurai Airport Terminal & Runway Extension** | `airport` | `under_construction` | 2019-08-15 | - | 5.5 | 0.85 | Point | `assumed` |
| 7 | **Goripalayam Junction Flyover (candidate)** | `civic` | `under_construction` | 2021-11-20 | - | 2.2 | 0.75 | Point | `assumed` |
| 8 | **ELCOT IT Park Vadapalanji Phase 2 (candidate)** | `it_park` | `under_construction` | 2020-09-10 | - | 4.0 | 0.80 | Point | `assumed` |
| 9 | **Madurai-Thoothukudi Industrial Corridor - Kappalur (candidate)** | `industrial_corridor` | `approved` | 2020-02-14 | - | 5.0 | 0.75 | Point | `assumed` |
| 10 | **Madurai Metro Rail Corridor Phase 1** | `metro` | `approved` | 2021-05-10 | - | 3.0 | 0.95 | 8 waypoints | `assumed` |
| 11 | **Madurai Outer Ring Road Northern Arc (candidate)** | `ring_road` | `proposed` | 2022-08-20 | - | 3.5 | 0.85 | 6 waypoints | `assumed` |
| 12 | **Mattuthavani Integrated Bus Terminal Modernization (candidate)** | `bus_terminus` | `proposed` | 2023-03-12 | - | 2.5 | 0.70 | Point | `assumed` |

---

## 2. Effective-Dated Stage History & Migration Normalization

Lifecycle stages are tracked in the child table `project_stage_histories`. 

### Normalized Stage Vocabulary & Feature Weights
The previous undocumented `announced` status has been normalized to `proposed` (representing the earliest proposal/announcement event prior to statutory approval).

| Stage | Feature Weight | Definition |
| :--- | :---: | :--- |
| `proposed` | **0.20** | Initial public proposal, feasibility study, or government announcement |
| `approved` | **0.40** | Administrative, financial, or statutory cabinet sanction granted |
| `under_construction` | **0.70** | Civil works commenced on ground |
| `completed` | **1.00** | Project commissioned / open to public |
| `on_hold` | **0.10** | Work temporarily stalled |
| `cancelled` | **0.00** | Project scrapped or superseded (excluded from active counts) |

### Table Schema: `project_stage_histories`
- `id` (`Integer`, PK)
- `project_id` (`Integer`, FK `infrastructure_projects.id`, CASCADE)
- `stage` (`String(32)`): One of `proposed`, `approved`, `under_construction`, `completed`, `cancelled`, `on_hold`
- `effective_from` (`Date`): Date from which this stage became effective
- `recorded_at` (`DateTime`): Timestamp when transition was recorded in the database
- `provenance_status` (`String(32)`): `verified`, `unverified`, or `assumed`
- `source_name` (`String(160)`): Originating department or publication
- `source_url` (`String(255)`, nullable): Verified URL (strictly NULL for candidate data)
- `source_ref` (`String(160)`, nullable): Document / GO / DPR reference
- `notes` (`Text`, nullable): Contextual remarks
- **Constraint**: `UniqueConstraint('project_id', 'effective_from')` prevents same-date transition conflicts.

---

## 3. Provenance Policies

The feature engine strictly filters candidate projects based on caller provenance requirements:

1. `verified_only` (**Default**): Both the project and the resolved historical stage transition must have `provenance_status == 'verified'`.
2. `include_unverified`: Includes both `verified` and `unverified` records. Excludes `assumed` records.
3. `include_assumed`: All records (`verified`, `unverified`, `assumed`) are eligible. Synthetic benchmark pipelines explicitly specify this policy.

---

## 4. Exponential Spatial Decay & Proximity Formula

All spatial calculations are performed in **metres** using the spherical Haversine formula on WGS84:

- **Distance**:
  - Point project: $d_{i, k} = \text{Haversine}(p_i, \text{project}_k)$ in metres.
  - Linear project with waypoints: $d_{i, k} = \min_{wp \in \text{route}} \text{Haversine}(p_i, wp)$ in metres.
  - A corridor project with multiple waypoints counts **exactly once** per parcel.
- **Exponential Influence**:
  $$\text{project\_influence}_{i, k} = \text{stage\_weight}_k(\text{as\_of}) \times \exp\left(-\frac{d_{i, k}}{\text{decay\_distance\_m}}\right)$$
  where default $\text{decay\_distance\_m} = 2,000\text{ metres}$.
- **Inclusive Boundaries**:
  - 3 km boundary: $d_{i, k} \le 3,000\text{ metres}$
  - 5 km boundary: $d_{i, k} \le 5,000\text{ metres}$
- **Active Counts**: Cancelled projects have weight $0.0$ and are excluded from active project counts.
- **Deterministic Nearest Tie-Breaking**: Ties for nearest project are resolved strictly by $(d_{i, k}, \text{project\_id})$.
