"""Rule-based patta/chitta document consistency screening (no legal-validity claims)."""

from backend.doc_screening.config import DocScreeningConfig, load_doc_screening_config
from backend.doc_screening.screener import (
    SCREENING_DISCLAIMER,
    STATUS_CANNOT_VERIFY,
    STATUS_MATCHED,
    STATUS_NEEDS_ATTENTION,
    screen_document,
)

__all__ = [
    "DocScreeningConfig",
    "SCREENING_DISCLAIMER",
    "STATUS_CANNOT_VERIFY",
    "STATUS_MATCHED",
    "STATUS_NEEDS_ATTENTION",
    "load_doc_screening_config",
    "screen_document",
]
