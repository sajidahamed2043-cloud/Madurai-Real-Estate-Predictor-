"""Module 3: Madurai Infrastructure Notice Intelligence Pipeline.

Owns notice ingestion, the ``infrastructure_notices`` review queue, and approval-based
promotion into the canonical ``infrastructure_projects`` table.
"""

from __future__ import annotations

from .config import ImpactDefaults, InfrastructureIntelligenceConfig, load_config
from .extractor import (
    PROJECT_STATUS_KEYWORDS,
    PROJECT_TYPE_KEYWORDS,
    ExtractedProject,
    NoticeExtractor,
    load_locality_aliases,
)
from .models import NoticeRecord, ProjectStatus, ProjectType, ReviewStatus
from .sources import FixtureNoticeSource, LiveScraperNoticeSource, NoticeSource, RawNotice

__all__ = [
    "ExtractedProject",
    "FixtureNoticeSource",
    "ImpactDefaults",
    "InfrastructureIntelligenceConfig",
    "LiveScraperNoticeSource",
    "NoticeExtractor",
    "NoticeRecord",
    "NoticeSource",
    "PROJECT_STATUS_KEYWORDS",
    "PROJECT_TYPE_KEYWORDS",
    "PipelineStats",
    "ProjectStatus",
    "ProjectType",
    "RawNotice",
    "ReviewStatus",
    "get_approved_projects",
    "load_config",
    "load_locality_aliases",
    "run_pipeline",
]


def __getattr__(name: str):
    """Lazily expose pipeline symbols to avoid runpy RuntimeWarning on ``python -m``."""
    if name in {"PipelineStats", "get_approved_projects", "run_pipeline"}:
        from . import pipeline

        return getattr(pipeline, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
