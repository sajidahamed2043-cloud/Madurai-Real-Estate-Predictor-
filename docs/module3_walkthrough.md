# Module 3 Walkthrough: Infrastructure Intelligence Pipeline

This module ingests unstructured government infrastructure notices for Madurai, extracts structured project attributes using deterministic whole-word rules, resolves each notice to one of the 18 Module 2 localities, and queues every record for human-in-the-loop review before downstream ML or API consumption.

## Architecture Overview

```text
data/fixtures/gov_notices/*.txt
        │
        ▼
FixtureNoticeSource (sources/fixture_source.py)
  [or future LiveScraperNoticeSource stub]
        │  list[RawNotice]
        ▼
NoticeExtractor (extractor.py)
  ├── Whole-word regex (\b) ProjectType & ProjectStatus matching
  ├── Earliest-mention locality resolution (locality_aliases.yaml)
  └── Confidence scoring (1.0 - 0.35 missing type - 0.20 missing status - 0.35 missing locality)
        │
        ▼
run_pipeline (pipeline.py)
  ├── Deduplicates on (source_url, title)
  ├── Never auto-approves (review_status = pending)
  ├── Flags confidence < threshold (needs_review = true)
  └── Persists to infra_intelligence_projects (linked to localities.id)
        │
        ▼
review_cli.py (list / show / approve / reject)
        │
        ▼
get_approved_projects(session, locality_id=None)
```

## Key Files

- [config.yaml](file:///c:/Users/DELL/Desktop/madurai-land-intelligence/config.yaml): `infrastructure_intelligence` section (`confidence_threshold: 0.75`, `fixtures_dir`, `locality_aliases_path`).
- [config.py](file:///c:/Users/DELL/Desktop/madurai-land-intelligence/backend/infrastructure/config.py): Typed, validated `InfrastructureIntelligenceConfig` loader.
- [models.py](file:///c:/Users/DELL/Desktop/madurai-land-intelligence/backend/infrastructure/models.py): SQLAlchemy 2.x `InfrastructureProject` (table `infra_intelligence_projects`) with `ProjectType`, `ProjectStatus`, and `ReviewStatus` enums and FK to Module 2 `localities.id`.
- [locality_aliases.yaml](file:///c:/Users/DELL/Desktop/madurai-land-intelligence/backend/infrastructure/locality_aliases.yaml): Canonical 18 Madurai localities with English variants, abbreviations, and Tamil script/transliterations.
- [extractor.py](file:///c:/Users/DELL/Desktop/madurai-land-intelligence/backend/infrastructure/extractor.py): Rule-based whole-word (`\b`) extractor, earliest-mention locality resolver (ties broken by longer alias), and confidence calculator.
- [pipeline.py](file:///c:/Users/DELL/Desktop/madurai-land-intelligence/backend/infrastructure/pipeline.py): Idempotent ingestion pipeline (`run_pipeline`) and `get_approved_projects(session, locality_id=None)`.
- [review_cli.py](file:///c:/Users/DELL/Desktop/madurai-land-intelligence/backend/infrastructure/review_cli.py): `argparse` CLI supporting `list`, `show <id>`, `approve <id>`, and `reject <id>`.
- [sources/](file:///c:/Users/DELL/Desktop/madurai-land-intelligence/backend/infrastructure/sources): `NoticeSource` / `RawNotice` base types, `FixtureNoticeSource`, and `LiveScraperNoticeSource` (`NotImplementedError` stub).
- [data/fixtures/gov_notices/](file:///c:/Users/DELL/Desktop/madurai-land-intelligence/data/fixtures/gov_notices): 8 clearly labelled sample `.txt` notices named after their target locality.
- [test_pipeline.py](file:///c:/Users/DELL/Desktop/madurai-land-intelligence/tests/infrastructure/test_pipeline.py): Unit and integration tests covering all keywords, whole-word guards, earliest-mention resolution, confidence flagging, deduplication, and review gating.

## Design Guarantees

1. **Whole-word matching only**: All `ProjectType` and `ProjectStatus` keywords compile with `\b` word boundaries. Bare `"rob"` is deliberately omitted so `"probably"`, `"problem"`, and `"robust"` never trigger `FLYOVER`.
2. **Earliest-mention locality resolution**: Every matching alias across all 18 localities is collected with its first character index; the lowest index wins, and exact index ties go to the longer alias.
3. **Human-in-the-loop safety**: The pipeline never auto-approves records. Records with `confidence < 0.75` are stored with `review_status = pending` and `needs_review = true`. Only records explicitly approved via `review_cli approve <id>` are returned by `get_approved_projects()`.
4. **Zero impact on existing schema**: `InfrastructureProject` writes to its own `infra_intelligence_projects` table on the shared SQLAlchemy `Base` and references Module 2's `localities.id` without altering `Locality`, `Parcel`, ML training, or frontend code.

## Running & Verifying

From the project root (`C:\Users\DELL\Desktop\madurai-land-intelligence`):

```powershell
.\.venv\Scripts\python.exe -m pytest tests/infrastructure -v
.\.venv\Scripts\python.exe -m backend.infrastructure.pipeline
.\.venv\Scripts\python.exe -m backend.infrastructure.review_cli list
```

To inspect and approve a queued record:

```powershell
.\.venv\Scripts\python.exe -m backend.infrastructure.review_cli show 1
.\.venv\Scripts\python.exe -m backend.infrastructure.review_cli approve 1 --notes "Verified against fixture"
```
