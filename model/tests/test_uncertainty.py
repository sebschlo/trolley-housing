"""Combined uncertainty run on a small synthetic state (no raw data needed)."""

import sys
from pathlib import Path

import polars as pl
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import uncertainty
from scenario_model import DEFAULTS

FIPS = ["42101", "42029", "42023"]  # calibration county first, as in the model


def synthetic():
    inputs = pl.DataFrame({
        "fips": FIPS,
        "name": ["Philadelphia", "Chester", "Cameron"],
        "population": [1_600_000, 540_000, 4_500],
        "median_home_value": [240_000.0, 480_000.0, 95_000.0],
        "median_gross_rent": [1_350.0, 1_750.0, 750.0],
        "raw_cost_index": [1.0, 1.1, 0.9],
        "u1_units": [800, 1_500, 10],
        "sf_permits_per_1k": [1.0, 4.0, 1.0],
        "permits_per_1k": [5.0, 5.0, 1.0],
    })
    mix = pl.DataFrame({
        "fips": [f for f in FIPS for _ in range(2)],
        "typology": ["Single-family", "Sixplex"] * 3,
        "units": [200, 3_000, 1_500, 300, 10, 0],
    })
    counties = [
        {"fips": "42101", "annual_permits": 4_000, "sf_detached": 40_000, "sf_attached": 300_000},
        {"fips": "42029", "annual_permits": 2_000, "sf_detached": 150_000, "sf_attached": 30_000},
        {"fips": "42023", "annual_permits": 10, "sf_detached": 2_000, "sf_attached": 100},
    ]
    return counties, inputs, mix


def test_run_is_reproducible_and_ordered():
    counties, inputs, mix = synthetic()
    first = uncertainty.run(counties, inputs, mix, draws=50, seed=7)
    again = uncertainty.run(counties, inputs, mix, draws=50, seed=7)
    assert first == again
    for s in uncertainty.SCENARIOS:
        q = first["joint"][s]
        assert 0 <= q["p10"] <= q["p50"] <= q["p90"]


def test_central_matches_the_model_at_default_inputs():
    counties, inputs, mix = synthetic()
    import feasibility_data
    central = uncertainty.statewide(counties, DEFAULTS, dict(feasibility_data.DEFAULTS),
                                    inputs, mix)
    result = uncertainty.run(counties, inputs, mix, draws=5)
    assert result["central"] == {s: round(v) for s, v in central.items()}


def test_feasibility_inputs_do_not_move_the_statewide_adu_total():
    # The ADU market factor only redistributes ADUs between counties.
    counties, inputs, mix = synthetic()
    ranking = uncertainty.run(counties, inputs, mix, draws=5)["ranking"]["adu"]
    assert [r["input"] for r in ranking] == ["adu_uptake_per_year"]


def test_ranking_is_sorted_by_swing():
    counties, inputs, mix = synthetic()
    for rows in uncertainty.run(counties, inputs, mix, draws=5)["ranking"].values():
        swings = [r["swing"] for r in rows]
        assert swings == sorted(swings, reverse=True)
        assert all(r["swing"] == abs(r["atHigh"] - r["atLow"]) for r in rows)


def test_every_ranged_input_is_drawn():
    assert set(uncertainty.SCENARIO_INPUTS) == {
        "adu_uptake_per_year", "missing_middle_effect_per_1k_per_year",
        "missing_middle_market_factor_cap", "missing_middle_eligible_share",
        "missing_middle_detached_sites_per_1k_per_year",
        "fee_supply_elasticity", "pa_fee_per_unit"}
    assert "sale_premium" in uncertainty.FEASIBILITY_INPUTS
    with pytest.raises(KeyError):
        uncertainty.FEASIBILITY_INPUTS["ref_home_sqft"]  # no range, not drawn
