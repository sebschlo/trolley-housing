import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

from scenario_model import (
    Assumptions, adu_additional, adu_eligible_homes, adu_lot_share, adu_range, effective_years, fee_cost_share, fees_additional, fees_range,
    missing_middle_additional, missing_middle_range, relative_market_factors, scenario_row,
    to_manifest)


def sample_county():
    return {
        "annual_permits": 100,
        "sf_detached": 10_000,
        "sf_attached": 2_000,
        "occupied": 10_000,
        "owner_occupied": 6_000,
        "share_pre1980": 0.5,
        "mm_market_factor": 0.5,
        "fee_cost_per_unit": 400_000,
        "adu_lot_share": 0.85,
    }


def test_baseline_uses_five_year_historical_average():
    # 100 permits a year x 5 years, reported as net homes at 0.82 per permit.
    result = scenario_row(sample_county())
    assert result["baseline_permits_5yr"] == 500
    assert result["baseline_5yr"] == 410


def test_adu_eligible_homes_use_the_measured_lot_share():
    # 12,000 single family homes x 85% with room.
    assert adu_eligible_homes(sample_county()) == pytest.approx(10_200)


def test_adu_lot_share_falls_back_to_the_fitted_line():
    county = sample_county()
    del county["adu_lot_share"]
    fit = Assumptions(adu_lot_room_intercept=1.0, adu_lot_room_slope=-0.8)
    # Attached share 2,000 / 12,000.
    assert adu_lot_share(county, fit) == pytest.approx(1 - 0.8 / 6)
    assert adu_lot_share(county | {"sf_attached": 12_000, "sf_detached": 0},
                         Assumptions(adu_lot_room_intercept=0.5, adu_lot_room_slope=-0.8)) == 0.0


def test_adu_formula_with_ramp():
    # 10,200 eligible x 0.08% a year x 4 effective years (first two at half)
    # x 0.82 net homes per permit.
    assert adu_additional(sample_county()) == pytest.approx(26.7648)
    assert scenario_row(sample_county())["adu_additional_5yr"] == 27


def test_adu_range_uses_evidence_rates():
    assert adu_range(sample_county()) == {"low": 7, "central": 27, "high": 67}


def test_ramp_runs_first_two_years_at_half_effect():
    assert effective_years() == 4.0
    assert effective_years(Assumptions(missing_middle_ramp_years=0)) == 5.0


def test_missing_middle_formula():
    # (2,000 attached x 2.4/1,000 x 1.4 net + 10,000 detached x 0.27/1,000 x 2.2 net)
    # x factor 0.5 x 4 effective years.
    assert missing_middle_additional(sample_county()) == pytest.approx(25.32)
    assert scenario_row(sample_county())["missing_middle_additional_5yr"] == 25


def test_market_factor_is_capped_at_the_calibration_county():
    strong = sample_county() | {"mm_market_factor": 3.0}
    at_cap = sample_county() | {"mm_market_factor": 1.0}
    assert missing_middle_additional(strong) == missing_middle_additional(at_cap)


def test_market_factor_cannot_go_negative():
    assert missing_middle_additional(sample_county() | {"mm_market_factor": -1.0}) == 0


def test_relative_market_factors_divide_by_calibration_county():
    factors = relative_market_factors({"42101": 0.25, "42029": 0.75, "42023": 0.0})
    assert factors == {"42101": 1.0, "42029": 3.0, "42023": 0.0}


def test_relative_market_factors_reject_unusable_reference():
    with pytest.raises(ValueError):
        relative_market_factors({"42101": 0.0, "42029": 0.5})


def test_missing_middle_range_is_ordered():
    for factor in (0.1, 1.0, 3.0):
        r = missing_middle_range(sample_county() | {"mm_market_factor": factor})
        assert r["low"] <= r["central"] <= r["high"]


def test_missing_middle_requires_a_market_factor():
    county = sample_county()
    del county["mm_market_factor"]
    with pytest.raises(KeyError):
        scenario_row(county)


BENCHMARK = Assumptions(pa_fee_per_unit=50_000)


def test_fee_benchmark_case_uses_the_challenge_fee_and_county_cost():
    # 500 baseline permits x 0.5 elasticity x ($50k x 50% cut / $400k county cost per home)
    # x 0.82 net homes per permit.
    assert fee_cost_share(sample_county(), BENCHMARK) == pytest.approx(0.0625)
    assert fees_additional(sample_county(), BENCHMARK) == pytest.approx(12.8125)


def test_fee_scenario_cuts_the_pennsylvania_fee():
    # Same, with the itemized $7,100 Pennsylvania fee.
    assert fee_cost_share(sample_county()) == pytest.approx(7100 * 0.5 / 400_000)
    assert fees_additional(sample_county()) == pytest.approx(12.8125 * 7100 / 50_000)
    assert scenario_row(sample_county())["fee_reduction_additional_5yr"] == 2


def test_fee_effect_falls_where_homes_cost_more():
    cheap = fees_additional(sample_county() | {"fee_cost_per_unit": 250_000})
    dear = fees_additional(sample_county() | {"fee_cost_per_unit": 500_000})
    assert cheap == pytest.approx(2 * dear)


def test_fee_pass_through_scales_the_effect():
    half = Assumptions(fee_pass_through=0.5)
    assert fees_additional(sample_county(), half) == pytest.approx(fees_additional(sample_county()) / 2)


def test_fee_range_is_ordered_and_uses_elasticity_evidence():
    r = fees_range(sample_county() | {"annual_permits": 1000})
    # Low: elasticity 0.3 at $4,900; high: 1.1 at $14,300 (5,000 permits x 0.82).
    assert (r["low"], r["central"], r["high"]) == (
        round(5000 * 0.3 * 4900 * 0.5 / 400_000 * 0.82),
        round(5000 * 0.5 * 7100 * 0.5 / 400_000 * 0.82),
        round(5000 * 1.1 * 14300 * 0.5 / 400_000 * 0.82))


def test_fee_cost_must_be_positive():
    with pytest.raises(ValueError):
        fees_additional(sample_county() | {"fee_cost_per_unit": 0})


def test_every_scenario_range_is_disclosed_as_evidence_not_confidence():
    manifest = to_manifest()
    for key in ("aduRange", "missingMiddleRange", "feesRange"):
        assert "not confidence intervals" in manifest[key]["interpretation"]
    assert "not confidence intervals" in manifest["sensitivity"]


def test_baseline_range_uses_statewide_band_by_default():
    from scenario_model import baseline_range
    assert baseline_range(sample_county()) == {"low": 213, "central": 410, "high": 529}


def test_baseline_range_uses_county_band_when_given():
    from scenario_model import baseline_range
    county = sample_county() | {"baseline_low_ratio": 0.4, "baseline_high_ratio": 2.0}
    assert baseline_range(county) == {"low": 164, "central": 410, "high": 820}


def test_net_homes_apply_the_decennial_ratio():
    from scenario_model import net_homes
    assert net_homes(1000) == 820


def test_adu_market_factors_keep_the_statewide_total():
    from scenario_model import adu_market_factors
    shares = {"a": 0.6, "b": 0.2, "c": 0.0}
    eligible = {"a": 1000, "b": 3000, "c": 6000}
    factors = adu_market_factors(shares, eligible)
    weighted = sum(factors[f] * eligible[f] for f in eligible) / sum(eligible.values())
    assert weighted == pytest.approx(1.0)
    assert factors["c"] == pytest.approx(0.25)  # the floor
    assert factors["a"] > factors["b"] > factors["c"]


def test_adu_market_factor_scales_county_adus():
    from scenario_model import adu_additional
    base = adu_additional(sample_county())
    assert adu_additional(sample_county() | {"adu_market_factor": 2.0}) == pytest.approx(2 * base)


def test_measured_eligible_share_overrides_the_statewide_value():
    base = missing_middle_additional(sample_county())
    measured = sample_county() | {"mm_eligible_share": 0.85}
    assert missing_middle_additional(measured) == pytest.approx(0.85 * base)
    assert missing_middle_additional(sample_county() | {"mm_eligible_share": None}) == base
