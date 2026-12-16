"""Unit tests for backend.reliability.comparables (synthetic comparable parcel matching)."""

from __future__ import annotations

import pandas as pd
import pytest

from backend.reliability.comparables import find_comparables
from backend.reliability.config import ComparablesConfig, load_reliability_config


def _make_parcel(
    parcel_id: int,
    locality: str = "Simmakkal",
    land_type: str = "commercial",
    zone_type: str = "core",
    area_sqft: float = 1200.0,
    road_width_ft: float = 40.0,
    price_per_sqft: float = 12000.0,
    **extra,
) -> dict:
    return {
        "parcel_id": parcel_id,
        "locality_name": locality,
        "land_type": land_type,
        "zone_type": zone_type,
        "area_sqft": area_sqft,
        "road_width_ft": road_width_ft,
        "price_per_sqft": price_per_sqft,
        **extra,
    }


BASE_QUERY = {
    "locality_name": "Simmakkal",
    "land_type": "commercial",
    "zone_type": "core",
    "area_sqft": 1200.0,
    "road_width_ft": 40.0,
}


def test_empty_dataset_returns_nulls_not_zeros() -> None:
    res = find_comparables(BASE_QUERY, [], k=5)
    assert res["items"] == []
    assert res["median"] is None
    assert res["min"] is None
    assert res["max"] is None
    assert res["dispersion"] is None
    assert res["relaxed_land_type"] is False

    df_empty = pd.DataFrame(
        columns=["locality_name", "land_type", "zone_type", "area_sqft", "road_width_ft", "price_per_sqft"]
    )
    res_df = find_comparables(BASE_QUERY, df_empty, k=5)
    assert res_df["items"] == []
    assert res_df["median"] is None
    assert res_df["dispersion"] is None


def test_deterministic_order_and_parcel_id_tie_break() -> None:
    # Identical attributes across 6 parcels; order must break ties by ascending parcel_id.
    dataset = [
        _make_parcel(50, price_per_sqft=11000.0),
        _make_parcel(10, price_per_sqft=12000.0),
        _make_parcel(30, price_per_sqft=13000.0),
        _make_parcel(20, price_per_sqft=14000.0),
        _make_parcel(40, price_per_sqft=15000.0),
        _make_parcel(60, price_per_sqft=16000.0),
    ]
    res1 = find_comparables(BASE_QUERY, dataset, k=5)
    res2 = find_comparables(BASE_QUERY, list(reversed(dataset)), k=5)
    ids1 = [item["parcel_id"] for item in res1["items"]]
    ids2 = [item["parcel_id"] for item in res2["items"]]
    assert ids1 == [10, 20, 30, 40, 50]
    assert ids1 == ids2
    assert all(item["similarity"] == 1.0 for item in res1["items"])
    assert all(item["same_locality"] is True for item in res1["items"])
    assert all(item["is_synthetic"] is True for item in res1["items"])


def test_land_type_hard_filter_when_enough_matches_exist() -> None:
    # 5 commercial parcels in another locality vs 5 residential parcels in SAME locality.
    # Because >= k (5) commercial matches exist, hard filter keeps ONLY commercial.
    dataset = [
        _make_parcel(i, locality="Simmakkal", land_type="residential", price_per_sqft=9000.0)
        for i in range(1, 6)
    ] + [
        _make_parcel(10 + i, locality="Goripalayam", land_type="commercial", price_per_sqft=11000.0)
        for i in range(1, 6)
    ]
    res = find_comparables(BASE_QUERY, dataset, k=5)
    assert res["relaxed_land_type"] is False
    assert len(res["items"]) == 5
    assert all(item["land_type"] == "commercial" for item in res["items"])
    assert all(item["same_locality"] is False for item in res["items"])


def test_land_type_relaxed_fallback_when_fewer_than_k_matches() -> None:
    # Only 2 agricultural parcels exist when k=5 -> relaxes land_type and flags True.
    dataset = [
        _make_parcel(1, locality="Simmakkal", land_type="agricultural", price_per_sqft=3000.0),
        _make_parcel(2, locality="Simmakkal", land_type="agricultural", price_per_sqft=3200.0),
        _make_parcel(3, locality="Simmakkal", land_type="residential", price_per_sqft=9000.0),
        _make_parcel(4, locality="Simmakkal", land_type="residential", price_per_sqft=9500.0),
        _make_parcel(5, locality="Simmakkal", land_type="commercial", price_per_sqft=12000.0),
        _make_parcel(6, locality="Avaniyapuram", land_type="commercial", price_per_sqft=5000.0),
    ]
    query = {**BASE_QUERY, "land_type": "agricultural"}
    res = find_comparables(query, dataset, k=5)
    assert res["relaxed_land_type"] is True
    assert len(res["items"]) == 5
    # The 2 same-locality agricultural parcels rank highest due to same_land_type + same_locality.
    assert [res["items"][0]["parcel_id"], res["items"][1]["parcel_id"]] == [1, 2]


def test_locality_preference_outranks_other_locality() -> None:
    dataset = [
        _make_parcel(1, locality="Goripalayam", area_sqft=1200.0, road_width_ft=40.0),
        _make_parcel(2, locality="Simmakkal", area_sqft=1350.0, road_width_ft=35.0),
        _make_parcel(3, locality="Sellur", area_sqft=1200.0, road_width_ft=40.0),
    ]
    res = find_comparables(BASE_QUERY, dataset, k=3)
    assert res["items"][0]["parcel_id"] == 2
    assert res["items"][0]["same_locality"] is True
    assert res["items"][0]["similarity"] > res["items"][1]["similarity"]


def test_k_larger_than_available_returns_all_available() -> None:
    dataset = [
        _make_parcel(1, price_per_sqft=10000.0),
        _make_parcel(2, price_per_sqft=12000.0),
    ]
    res = find_comparables(BASE_QUERY, dataset, k=5)
    assert len(res["items"]) == 2
    assert res["relaxed_land_type"] is True
    assert res["median"] == 11000.0
    assert res["min"] == 10000.0
    assert res["max"] == 12000.0
    assert res["dispersion"] is not None and res["dispersion"] >= 0.0


def test_single_parcel_summary_stats() -> None:
    res = find_comparables(BASE_QUERY, [_make_parcel(7, price_per_sqft=8500.0)], k=1)
    assert len(res["items"]) == 1
    assert res["relaxed_land_type"] is False
    assert res["median"] == 8500.0
    assert res["min"] == 8500.0
    assert res["max"] == 8500.0
    assert res["dispersion"] == 0.0


def test_area_log_ratio_and_road_width_similarity_ordering() -> None:
    dataset = [
        _make_parcel(1, area_sqft=1200.0, road_width_ft=40.0),  # exact
        _make_parcel(2, area_sqft=1500.0, road_width_ft=40.0),  # slight area diff
        _make_parcel(3, area_sqft=4800.0, road_width_ft=40.0),  # 4x area diff
        _make_parcel(4, area_sqft=1200.0, road_width_ft=80.0),  # road width diff
    ]
    res = find_comparables(BASE_QUERY, dataset, k=4)
    ids = [it["parcel_id"] for it in res["items"]]
    assert ids[0] == 1
    assert ids.index(2) < ids.index(3)


def test_dataframe_input_and_no_personal_fields_exposed() -> None:
    df = pd.DataFrame(
        [
            _make_parcel(1, price_per_sqft=10000.0, owner_name="SHOULD_NOT_LEAK", phone="9999999999"),
            _make_parcel(2, price_per_sqft=11000.0, owner_name="SHOULD_NOT_LEAK_2", phone="8888888888"),
        ]
    )
    res = find_comparables(BASE_QUERY, df, k=2)
    for item in res["items"]:
        assert "owner_name" not in item
        assert "phone" not in item
        assert set(item.keys()) == {
            "parcel_id",
            "locality_name",
            "land_type",
            "area_sqft",
            "road_width_ft",
            "price_per_sqft",
            "similarity",
            "same_locality",
            "is_synthetic",
            "provenance",
        }


def test_config_weights_change_ranking() -> None:
    cfg = load_reliability_config().comparables
    assert cfg.default_k == 5
    # Heavy road weight overrides locality weight
    road_heavy = ComparablesConfig(
        default_k=2,
        weights={
            "same_locality": 0.05,
            "area_similarity": 0.05,
            "road_width_similarity": 0.80,
            "zone_type_match": 0.05,
            "same_land_type": 0.05,
        },
        area_log_scale=0.75,
        road_width_scale_ft=60.0,
    )
    dataset = [
        _make_parcel(1, locality="Simmakkal", road_width_ft=100.0),
        _make_parcel(2, locality="Goripalayam", road_width_ft=40.0),
    ]
    res = find_comparables(BASE_QUERY, dataset, k=2, config=road_heavy)
    assert res["items"][0]["parcel_id"] == 2


def test_invalid_k_or_missing_columns_raises() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        find_comparables(BASE_QUERY, [], k=-1)

    bad_df = pd.DataFrame([{"locality_name": "Simmakkal"}])
    with pytest.raises(ValueError, match="missing required columns"):
        find_comparables(BASE_QUERY, bad_df, k=5)
