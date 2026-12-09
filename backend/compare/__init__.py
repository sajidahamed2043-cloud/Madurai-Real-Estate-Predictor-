"""Rule-based two-plot comparison with grouped SHAP driver deltas and neutral summaries."""

from backend.compare.config import CompareConfig, FeatureGroupConfig, load_compare_config
from backend.compare.engine import (
    build_comparison_block,
    group_shap_deltas,
    ranges_overlap,
)

__all__ = [
    "CompareConfig",
    "FeatureGroupConfig",
    "build_comparison_block",
    "group_shap_deltas",
    "load_compare_config",
    "ranges_overlap",
]
