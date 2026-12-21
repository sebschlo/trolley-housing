"""Scenario calculations for the Pennsylvania prototype.

This is a sensitivity sandbox, not a calibrated causal forecast. Inputs are
county level observed and derived values; policy uptake and elasticity remain
explicit assumptions. All scenario effects are independent of one another.
"""

from __future__ import annotations

import tomllib
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

LEDGER_PATH = Path(__file__).with_name("assumptions.toml")


def load_ledger(path: Path = LEDGER_PATH, table: str = "param") -> dict[str, dict[str, Any]]:
    """Model values with their ranges and sources. `param` holds the scenario inputs,
    keyed by Assumptions field name; `feasibility` holds the county pro forma inputs."""
    return tomllib.loads(path.read_text(encoding="utf-8"))[table]


LEDGER = load_ledger()
FEASIBILITY_LEDGER = load_ledger(table="feasibility")


def _central(name: str) -> Any:
    return LEDGER[name]["value"]


@dataclass(frozen=True)
class Assumptions:
    """Model inputs. Defaults, ranges and sources live in assumptions.toml."""

    baseline_first_year: int = _central("baseline_first_year")
    baseline_last_year: int = _central("baseline_last_year")
    horizon_years: int = _central("horizon_years")
    baseline_low_ratio: float = _central("baseline_low_ratio")
    baseline_high_ratio: float = _central("baseline_high_ratio")
    net_homes_per_permit: float = _central("net_homes_per_permit")
    adu_uptake_per_year: float = _central("adu_uptake_per_year")
    adu_market_factor_floor: float = _central("adu_market_factor_floor")
    adu_lot_room_intercept: float = _central("adu_lot_room_intercept")
    adu_lot_room_slope: float = _central("adu_lot_room_slope")
    adu_ramp_years: int = _central("adu_ramp_years")
    adu_ramp_share: float = _central("adu_ramp_share")
    missing_middle_effect_per_1k_per_year: float = _central("missing_middle_effect_per_1k_per_year")
    missing_middle_market_factor_cap: float = _central("missing_middle_market_factor_cap")
    missing_middle_calibration_fips: str = _central("missing_middle_calibration_fips")
    missing_middle_net_units_per_conversion: float = _central("missing_middle_net_units_per_conversion")
    missing_middle_detached_sites_per_1k_per_year: float = _central("missing_middle_detached_sites_per_1k_per_year")
    missing_middle_detached_net_units_per_site: float = _central("missing_middle_detached_net_units_per_site")
    missing_middle_eligible_share: float = _central("missing_middle_eligible_share")
    missing_middle_ramp_years: int = _central("missing_middle_ramp_years")
    missing_middle_ramp_share: float = _central("missing_middle_ramp_share")
    development_fee_per_unit: float = _central("development_fee_per_unit")
    pa_fee_per_unit: float = _central("pa_fee_per_unit")
    development_fee_reduction: float = _central("development_fee_reduction")
    fee_supply_elasticity: float = _central("fee_supply_elasticity")
    fee_pass_through: float = _central("fee_pass_through")


DEFAULTS = Assumptions()


def range_assumptions(scenario: str, bound: str) -> Assumptions:
    """Defaults with every input that drives `scenario`'s range set to its `bound`."""
    return replace(DEFAULTS, **{name: p[bound] for name, p in LEDGER.items()
                                if p.get("range_for") == scenario})


# Evidence ranges, not confidence intervals; see `range_for` in assumptions.toml.
MISSING_MIDDLE_LOW = range_assumptions("missing_middle", "low")
MISSING_MIDDLE_HIGH = range_assumptions("missing_middle", "high")
ADU_LOW = range_assumptions("adu", "low")
ADU_HIGH = range_assumptions("adu", "high")
FEES_LOW = range_assumptions("fees", "low")
FEES_HIGH = range_assumptions("fees", "high")


def baseline_range(county: dict[str, Any], assumptions: Assumptions = DEFAULTS) -> dict[str, int]:
    """Five-year baseline in net homes with the back-tested band: `baseline_low_ratio` and
    `baseline_high_ratio` on the county, if set (its county type's band), else statewide."""
    base = (county["annual_permits"] * assumptions.horizon_years
            * assumptions.net_homes_per_permit)
    low = county.get("baseline_low_ratio", assumptions.baseline_low_ratio)
    high = county.get("baseline_high_ratio", assumptions.baseline_high_ratio)
    return {"low": round(base * low), "central": round(base), "high": round(base * high)}


def net_homes(permits: float, assumptions: Assumptions = DEFAULTS) -> int:
    """Permitted units expressed as net added homes (statewide decennial ratio)."""
    return round(permits * assumptions.net_homes_per_permit)


def fee_cost_share(county: dict[str, Any], assumptions: Assumptions = DEFAULTS) -> float:
    """Fee cut that reaches builders, as a share of the county's cost per new home.
    The fee is `pa_fee_per_unit`; set it to `development_fee_per_unit` for the
    challenge's $50,000 benchmark case."""
    cost = county["fee_cost_per_unit"]
    if cost <= 0:
        raise ValueError("cost per unit must be positive")
    return (assumptions.pa_fee_per_unit * assumptions.development_fee_reduction
            * assumptions.fee_pass_through / cost)


def fees_additional(county: dict[str, Any], assumptions: Assumptions = DEFAULTS) -> float:
    """Net added homes over the horizon, before rounding:
    baseline permits x elasticity x cost share x net homes per permit."""
    baseline = county["annual_permits"] * assumptions.horizon_years
    return (baseline * assumptions.fee_supply_elasticity * fee_cost_share(county, assumptions)
            * assumptions.net_homes_per_permit)


def fees_range(county: dict[str, Any]) -> dict[str, int]:
    """Low, central and high additions from the elasticity evidence, rounded per county."""
    return {
        "low": round(fees_additional(county, FEES_LOW)),
        "central": round(fees_additional(county, DEFAULTS)),
        "high": round(fees_additional(county, FEES_HIGH)),
    }


def ramped_years(horizon: int, ramp_years: int, ramp_share: float) -> float:
    """Horizon in full-effect years when the first `ramp_years` run at `ramp_share`."""
    ramp = min(ramp_years, horizon)
    return (horizon - ramp) + ramp * ramp_share


def effective_years(assumptions: Assumptions = DEFAULTS) -> float:
    """Full-effect years for missing middle."""
    return ramped_years(assumptions.horizon_years, assumptions.missing_middle_ramp_years,
                        assumptions.missing_middle_ramp_share)


def adu_lot_share(county: dict[str, Any], assumptions: Assumptions = DEFAULTS) -> float:
    """Share of single family lots with room for a detached ADU.

    Measured from parcels where available (`adu_lot_share` on the county), otherwise
    from the line fitted through the measured counties on the attached share of
    single family homes.
    """
    measured = county.get("adu_lot_share")
    if measured is not None:
        return measured
    homes = county.get("sf_detached", 0) + county.get("sf_attached", 0)
    attached = county.get("sf_attached", 0) / homes if homes else 0.0
    share = assumptions.adu_lot_room_intercept + assumptions.adu_lot_room_slope * attached
    return min(max(share, 0.0), 1.0)


def adu_eligible_homes(county: dict[str, Any], assumptions: Assumptions = DEFAULTS) -> float:
    """Single family homes (detached and attached) on lots with room for an ADU."""
    return ((county.get("sf_detached", 0) + county.get("sf_attached", 0))
            * adu_lot_share(county, assumptions))


def adu_market_factors(viable_share: dict[str, float], eligible: dict[str, float],
                       assumptions: Assumptions = DEFAULTS) -> dict[str, float]:
    """County multiplier on the statewide ADU rate ({fips: factor}).

    floor + (1 - floor) x share of ADU sites that pay / statewide average share,
    the average weighted by eligible homes, so the eligible-weighted mean factor
    is exactly 1 and the statewide total stays at the evidence rate.
    """
    total = sum(eligible.values())
    mean = sum(viable_share[f] * eligible[f] for f in eligible) / total
    if mean <= 0:
        raise ValueError("no county has viable ADU sites; factors are undefined")
    floor = assumptions.adu_market_factor_floor
    return {f: floor + (1 - floor) * viable_share[f] / mean for f in eligible}


def adu_additional(county: dict[str, Any], assumptions: Assumptions = DEFAULTS) -> float:
    """Net added homes from ADUs over the horizon, before rounding.

    eligible homes x statewide rate x county market factor (1 if not given) x effective years
    x net homes per permit (some permitted ADUs are never built).
    """
    years = ramped_years(assumptions.horizon_years, assumptions.adu_ramp_years,
                         assumptions.adu_ramp_share)
    return (adu_eligible_homes(county, assumptions) * assumptions.adu_uptake_per_year
            * county.get("adu_market_factor", 1.0) * years * assumptions.net_homes_per_permit)


def adu_range(county: dict[str, Any]) -> dict[str, int]:
    """Low, central and high ADU additions from the evidence range, rounded per county."""
    return {
        "low": round(adu_additional(county, ADU_LOW)),
        "central": round(adu_additional(county, DEFAULTS)),
        "high": round(adu_additional(county, ADU_HIGH)),
    }


def relative_market_factors(viable_share: dict[str, float],
                            assumptions: Assumptions = DEFAULTS) -> dict[str, float]:
    """Each county's share of duplex sites that pay, divided by the calibration county's."""
    reference = viable_share[assumptions.missing_middle_calibration_fips]
    if reference <= 0:
        raise ValueError("calibration county has no viable sites; factors are undefined")
    return {fips: share / reference for fips, share in viable_share.items()}


def missing_middle_additional(county: dict[str, Any], assumptions: Assumptions = DEFAULTS) -> float:
    """Net added homes over the horizon, before rounding.

    (attached homes x Philadelphia conversion rate x net homes per conversion
     + detached homes x reform-city lot rate x net homes per lot)
    x eligible share x capped market factor x effective years, rates per 1,000 a year.
    """
    factor = min(county["mm_market_factor"], assumptions.missing_middle_market_factor_cap)
    # A county with measured zoning (Philadelphia) carries its own eligible share.
    eligible = county.get("mm_eligible_share")
    if eligible is None:
        eligible = assumptions.missing_middle_eligible_share
    per_year = (county.get("sf_attached", 0)
                * assumptions.missing_middle_effect_per_1k_per_year
                * assumptions.missing_middle_net_units_per_conversion
                + county.get("sf_detached", 0)
                * assumptions.missing_middle_detached_sites_per_1k_per_year
                * assumptions.missing_middle_detached_net_units_per_site) / 1000
    return per_year * eligible * max(factor, 0.0) * effective_years(assumptions)


def missing_middle_range(county: dict[str, Any]) -> dict[str, int]:
    """Low, central and high additions from the evidence ranges, rounded per county."""
    return {
        "low": round(missing_middle_additional(county, MISSING_MIDDLE_LOW)),
        "central": round(missing_middle_additional(county, DEFAULTS)),
        "high": round(missing_middle_additional(county, MISSING_MIDDLE_HIGH)),
    }


def scenario_row(county: dict[str, Any], assumptions: Assumptions = DEFAULTS) -> dict[str, Any]:
    """Return one county's five year baseline and separate scenario additions, all in
    net added homes (the change in the housing stock). The permit baseline is kept as
    `baseline_permits_5yr`.

    ACS single family stock counts are eligibility proxies, not parcel counts
    or legal determinations. Missing middle needs `mm_market_factor` (see
    relative_market_factors) and counts net units over the existing home. The
    fee scenario needs `fee_cost_per_unit`, the county's cost per new home.
    """
    permits = county["annual_permits"] * assumptions.horizon_years
    baseline = net_homes(permits, assumptions)
    adu = round(adu_additional(county, assumptions))

    missing_middle = round(missing_middle_additional(county, assumptions))

    fees = round(fees_additional(county, assumptions))
    return {
        "baseline_5yr": baseline,
        "baseline_permits_5yr": round(permits),
        "adu_additional_5yr": adu,
        "missing_middle_additional_5yr": missing_middle,
        "fee_reduction_additional_5yr": fees,
    }


def to_manifest(assumptions: Assumptions = DEFAULTS) -> dict[str, Any]:
    """Serializable assumptions with plain-language interpretation."""
    return {
        "values": asdict(assumptions),
        "ledger": LEDGER,
        "feasibilityLedger": FEASIBILITY_LEDGER,
        "status": ("missing middle calibrated on Philadelphia conversions; fee response "
                   "from published supply elasticities; ADU uptake from first-years rates "
                   "in comparable Northeast and Mid-Atlantic places"),
        "aduRange": {
            "low": asdict(ADU_LOW), "high": asdict(ADU_HIGH),
            "interpretation": ("Low is Montgomery County MD (rules left in place); high sits "
                               "between Austin and first-year Bay Area and Southern California rates. Evidence ranges, "
                               "not confidence intervals."),
        },
        "missingMiddleRange": {
            "low": asdict(MISSING_MIDDLE_LOW), "high": asdict(MISSING_MIDDLE_HIGH),
            "interpretation": ("Low uses the 2010-2018 Philadelphia reform effect; high lets "
                               "strong markets reach twice the calibration county. These are "
                               "evidence ranges, not confidence intervals."),
        },
        "feesRange": {
            "low": asdict(FEES_LOW), "high": asdict(FEES_HIGH),
            "interpretation": ("Low and high use the range of published housing supply "
                               "elasticities for 2000-2010; not confidence intervals."),
        },
        "sensitivity": ("Every scenario's low and high come from evidence ranges for its "
                        "most uncertain inputs; they are not confidence intervals."),
    }
