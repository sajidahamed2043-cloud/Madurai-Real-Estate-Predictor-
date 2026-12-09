"""Rule-based valuation reliability scoring and synthetic comparable parcel matching."""

from backend.reliability.comparables import find_comparables
from backend.reliability.config import (
    ComparablesConfig,
    ReliabilityConfig,
    ScoringConfig,
    load_reliability_config,
)
from backend.reliability.scoring import (
    RELIABILITY_NOTE,
    TrainingRangeBounds,
    compute_training_range_bounds,
    score_reliability,
)

__all__ = [
    "ComparablesConfig",
    "RELIABILITY_NOTE",
    "ReliabilityConfig",
    "ScoringConfig",
    "TrainingRangeBounds",
    "compute_training_range_bounds",
    "find_comparables",
    "load_reliability_config",
    "score_reliability",
]
