"""Config-driven Tamil Nadu land acquisition cost (stamp duty + registration fee) helpers."""

from backend.acquisition_cost.service import (
    AcquisitionCostConfig,
    AcquisitionCostNotConfiguredError,
    DEFAULT_CONFIG_PATH,
    SCOPE_NOTES,
    calculate_acquisition_cost,
    load_acquisition_cost_config,
    parse_acquisition_cost_config,
)

__all__ = [
    "AcquisitionCostConfig",
    "AcquisitionCostNotConfiguredError",
    "DEFAULT_CONFIG_PATH",
    "SCOPE_NOTES",
    "calculate_acquisition_cost",
    "load_acquisition_cost_config",
    "parse_acquisition_cost_config",
]
