"""Unit and integration tests for Module 7: rule-based infrastructure impact simulator."""

from __future__ import annotations

import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ml.preprocessing.pipeline import ParcelPreprocessor  # noqa: E402
from ml.simulation.infra_impact import (  # noqa: E402
    ASSUMPTION_NOTE,
    load_simulation_config,
    simulate_infra_uplift,
)
from ml.training.config import DEFAULT_DATA_PATH, DEFAULT_OUTPUT_DIR  # noqa: E402
from src.infrastructure.loader import load_infrastructure_config  # noqa: E402


@pytest.fixture(scope="module")
def sim_context():
    """Load saved model, preprocessor, and processed parcel dataset."""
    model = joblib.load(DEFAULT_OUTPUT_DIR / "model.joblib")
    preprocessor = ParcelPreprocessor.load(DEFAULT_OUTPUT_DIR / "preprocessor.joblib")
    parcels_df = pd.read_csv(DEFAULT_DATA_PATH)
    return model, preprocessor, parcels_df


def test_distance_at_or_beyond_radius_gives_zero_uplift(sim_context) -> None:
    """Distance >= configured radius yields zero uplift and combined == baseline."""
    model, preprocessor, parcels_df = sim_context
    radius_km = float(load_infrastructure_config()["locality_link_radius_km"])

    for dist in (radius_km, radius_km + 2.5):
        res = simulate_infra_uplift(
            model,
            preprocessor,
            parcels_df,
            locality_id=1,
            project_spec={
                "project_type": "it_park",
                "status": "under_construction",
                "distance_km": dist,
            },
        )
        assert res["uplift_fraction"] == 0.0
        assert res["uplift_mean_amount"] == 0.0
        assert res["combined_mean_price"] == pytest.approx(res["baseline_mean_price"])


def test_distance_zero_matches_coefficient_times_multiplier(sim_context) -> None:
    """At distance 0 km, uplift_fraction == (coeff / 100) * status_multiplier."""
    model, preprocessor, parcels_df = sim_context
    cfg = load_simulation_config()
    coeff = cfg["uplift_pct_per_unit_impact"]
    mult = cfg["status_multipliers"]["approved"]

    res = simulate_infra_uplift(
        model,
        preprocessor,
        parcels_df,
        locality_id=2,
        project_spec={
            "project_type": "metro_or_rail",
            "status": "approved",
            "distance_km": 0.0,
        },
    )
    assert res["uplift_fraction"] == pytest.approx((coeff / 100.0) * mult)


def test_halving_distance_matches_linear_weight_ratio(sim_context) -> None:
    """Halving distance from 2 km to 1 km increases uplift by exact linear weight ratio."""
    model, preprocessor, parcels_df = sim_context
    radius_km = float(load_infrastructure_config()["locality_link_radius_km"])

    res_2km = simulate_infra_uplift(
        model,
        preprocessor,
        parcels_df,
        locality_id=3,
        project_spec={"project_type": "road", "status": "completed", "distance_km": 2.0},
    )
    res_1km = simulate_infra_uplift(
        model,
        preprocessor,
        parcels_df,
        locality_id=3,
        project_spec={"project_type": "road", "status": "completed", "distance_km": 1.0},
    )

    expected_ratio = (1.0 - 1.0 / radius_km) / (1.0 - 2.0 / radius_km)
    assert res_1km["uplift_mean_amount"] > res_2km["uplift_mean_amount"]
    assert (res_1km["uplift_mean_amount"] / res_2km["uplift_mean_amount"]) == pytest.approx(
        expected_ratio
    )


def test_under_construction_gives_larger_uplift_than_proposed(sim_context) -> None:
    """Status multiplier for under_construction exceeds proposed at the same distance."""
    model, preprocessor, parcels_df = sim_context
    res_proposed = simulate_infra_uplift(
        model,
        preprocessor,
        parcels_df,
        locality_id=4,
        project_spec={"project_type": "hospital", "status": "proposed", "distance_km": 1.0},
    )
    res_uc = simulate_infra_uplift(
        model,
        preprocessor,
        parcels_df,
        locality_id=4,
        project_spec={
            "project_type": "hospital",
            "status": "under_construction",
            "distance_km": 1.0,
        },
    )
    assert res_uc["uplift_mean_amount"] > res_proposed["uplift_mean_amount"]


def test_invalid_specs_and_unknown_locality_raise_value_error(sim_context) -> None:
    """Cancelled status, unknown type/status, bad distances, and unknown locality raise ValueError."""
    model, preprocessor, parcels_df = sim_context

    with pytest.raises(ValueError, match="cancelled"):
        simulate_infra_uplift(
            model,
            preprocessor,
            parcels_df,
            locality_id=1,
            project_spec={"project_type": "it_park", "status": "cancelled", "distance_km": 1.0},
        )

    with pytest.raises(ValueError, match="project_type"):
        simulate_infra_uplift(
            model,
            preprocessor,
            parcels_df,
            locality_id=1,
            project_spec={"project_type": "spaceport", "status": "approved", "distance_km": 1.0},
        )

    with pytest.raises(ValueError, match="status"):
        simulate_infra_uplift(
            model,
            preprocessor,
            parcels_df,
            locality_id=1,
            project_spec={"project_type": "it_park", "status": "paused", "distance_km": 1.0},
        )

    for bad_dist in (-0.5, float("nan"), float("inf"), "1.0", True):
        with pytest.raises(ValueError, match="distance_km"):
            simulate_infra_uplift(
                model,
                preprocessor,
                parcels_df,
                locality_id=1,
                project_spec={
                    "project_type": "it_park",
                    "status": "approved",
                    "distance_km": bad_dist,
                },
            )

    with pytest.raises(ValueError, match="locality_id"):
        simulate_infra_uplift(
            model,
            preprocessor,
            parcels_df,
            locality_id=9999,
            project_spec={"project_type": "it_park", "status": "approved", "distance_km": 1.0},
        )


def test_per_parcel_rows_and_immutability_and_assumption_note(sim_context) -> None:
    """per_parcel matches locality row count and arithmetic; inputs/model stay unchanged."""
    model, preprocessor, parcels_df = sim_context
    parcels_before = parcels_df.copy(deep=True)

    fixed_row = preprocessor.transform(parcels_df.iloc[[0]])
    pred_before = model.predict(fixed_row)

    locality_id = 5
    expected_count = int((parcels_df["locality_id"] == locality_id).sum())
    res = simulate_infra_uplift(
        model,
        preprocessor,
        parcels_df,
        locality_id=locality_id,
        project_spec={
            "project_type": "ring_road",
            "status": "under_construction",
            "distance_km": 1.5,
        },
    )

    per_parcel = res["per_parcel"]
    assert len(per_parcel) == expected_count
    assert list(per_parcel.columns) == [
        "parcel_index",
        "baseline_price",
        "uplift_amount",
        "combined_price",
    ]
    np.testing.assert_allclose(
        per_parcel["combined_price"].to_numpy(),
        (per_parcel["baseline_price"] + per_parcel["uplift_amount"]).to_numpy(),
        rtol=1e-12,
        atol=1e-9,
    )
    assert res["assumption_note"] == ASSUMPTION_NOTE
    assert res["assumption_note"] == (
        "Infrastructure uplift is a rule-based assumption, not a model output."
    )

    pd.testing.assert_frame_equal(parcels_df, parcels_before)
    pred_after = model.predict(fixed_row)
    np.testing.assert_array_equal(pred_before, pred_after)


def test_config_validation_rejects_missing_or_out_of_range_multiplier(tmp_path: Path) -> None:
    """load_simulation_config rejects missing status multipliers and values > 1."""
    missing_cfg = tmp_path / "missing_mult.yaml"
    missing_cfg.write_text(
        """
valuation_simulation:
  uplift_pct_per_unit_impact: 2.0
  status_multipliers:
    proposed: 0.5
    approved: 0.75
    under_construction: 1.0
""",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="completed"):
        load_simulation_config(missing_cfg)

    above_one_cfg = tmp_path / "above_one.yaml"
    above_one_cfg.write_text(
        """
valuation_simulation:
  uplift_pct_per_unit_impact: 2.0
  status_multipliers:
    proposed: 0.5
    approved: 1.25
    under_construction: 1.0
    completed: 1.0
""",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="approved"):
        load_simulation_config(above_one_cfg)
