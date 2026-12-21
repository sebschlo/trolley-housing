"""Build the small, shareable data package used by the static UI.

From the repository root, use the rebuild commands in README.md.
The export contains 67 aggregated county rows and statewide permit history;
raw source data remain in the git-ignored data/raw directory.
"""

import json
import sys
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))
import feasibility_data  # noqa: E402
import pa_data  # noqa: E402
import uncertainty  # noqa: E402
from dataclasses import replace  # noqa: E402

from scenario_model import (  # noqa: E402
    FEES_HIGH, FEES_LOW, fees_additional, DEFAULTS, adu_eligible_homes, adu_lot_share, adu_market_factors, adu_range, baseline_range, fees_range, missing_middle_range, net_homes,
    relative_market_factors, scenario_row, to_manifest)

OUTPUT = REPO / "app" / "dashboard-data.json"
BASEMAP_OUTPUT = OUTPUT.with_name("dashboard-basemap.json")
BACKTEST = ROOT / "calibration" / "baseline_backtest.json"
PHILADELPHIA = ROOT / "calibration" / "philadelphia_missing_middle.json"
BENCHMARKS = ROOT / "calibration" / "missing_middle_benchmarks.json"
PA_FEES = ROOT / "calibration" / "pa_fees.json"
SF_ONLY = ROOT / "calibration" / "sf_only_check.json"
ADU_LOTS = ROOT / "calibration" / "adu_lot_coverage.json"


def walkthrough_evidence(philadelphia: dict, backtest: dict, scenario_inputs: dict) -> dict:
    """What the Methodology walkthrough needs to redraw its charts in the browser."""
    inputs = feasibility_data.proforma(feasibility_data.county_inputs(), dict(feasibility_data.DEFAULTS))
    return {
        "scenarioInputs": scenario_inputs,
        "backtest": {"origins": backtest["origins"], "statewide": backtest["statewide"]},
        "philadelphia": {"windows": philadelphia["windows"]},
        "benchmarks": {"places": [
            {"place": p["place"], "sites_per_1k_per_year": p["sites_per_1k_per_year"]}
            for p in json.loads(BENCHMARKS.read_text(encoding="utf-8"))["places"]]},
        "aduLots": json.loads(ADU_LOTS.read_text(encoding="utf-8")),
        "feeCases": json.loads(PA_FEES.read_text(encoding="utf-8"))["cases"],
        "sfOnlyCheck": {k: v for k, v in json.loads(SF_ONLY.read_text(encoding="utf-8")).items()
                        if k != "counties"},
        "buildingTypes": {name: {k: t[k] for k in ("units", "sqft", "code", "exit")}
                          for name, t in feasibility_data.TYPOLOGIES.items()},
        "countyInputs": {
            r["fips"]: {"costIndex": r["cost_index"], "medianGrossRent": r["median_gross_rent"]}
            for r in inputs.filter(pl.col("typology") == "ADU").sort("fips").iter_rows(named=True)},
    }


def build() -> dict:
    permits = pa_data.bps_county()
    acs = pa_data.acs_county()
    hpi = pa_data.fhfa_hpi()
    counties = pa_data.counties()
    first, last = DEFAULTS.baseline_first_year, DEFAULTS.baseline_last_year
    baseline_years = list(range(first, last + 1))
    yearly = permits.filter(pl.col("year").is_in(baseline_years))
    found = set(yearly["year"].unique().to_list())
    if found != set(baseline_years):
        raise ValueError(f"BPS baseline needs {baseline_years}; found {sorted(found)}")
    annual = yearly.group_by("fips").agg(
        annual_permits=pl.col("units_total").mean(),
        permits_sf_avg=pl.col("u1_units").mean(),
    )
    hpi_change = (
        hpi.filter(pl.col("year").is_in([2019, 2024]))
        .group_by("fips")
        .agg(
            hpi_2019=pl.col("hpi_2000_base").filter(pl.col("year") == 2019).first(),
            hpi_2024=pl.col("hpi_2000_base").filter(pl.col("year") == 2024).first(),
        )
        .with_columns(hpi_growth_2019_2024=pl.col("hpi_2024") / pl.col("hpi_2019") - 1)
    )
    county_data = (
        counties
        .join(acs, on="fips", how="left")
        .rename({"owner_occ": "owner_occupied"})
        .join(annual, on="fips", how="left")
        .join(hpi_change, on="fips", how="left")
        .sort("name")
    )
    if county_data.height != 67 or county_data["fips"].n_unique() != 67:
        raise ValueError(f"Expected 67 unique PA counties, got {county_data.height}")
    # Counties with measured zoning carry their own share of single family only lots.
    philadelphia = json.loads(PHILADELPHIA.read_text(encoding="utf-8"))
    measured = {DEFAULTS.missing_middle_calibration_fips:
                round(philadelphia["single_family_only"]["share"], 2)}
    county_data = county_data.with_columns(
        mm_eligible_share=pl.col("fips").replace_strict(measured, default=None,
                                                        return_dtype=pl.Float64))
    lot_share = {f: c["share_room_for_adu"] for f, c in
                 json.loads(ADU_LOTS.read_text(encoding="utf-8"))["counties"].items()}
    county_data = county_data.with_columns(
        adu_lot_share=pl.col("fips").replace_strict(lot_share, default=None,
                                                    return_dtype=pl.Float64))
    market_factor = relative_market_factors(feasibility_data.duplex_viable_share())
    cost_per_unit = feasibility_data.blended_cost_per_unit((first, last))
    adu_factor = adu_market_factors(
        feasibility_data.adu_viable_share(),
        {c["fips"]: adu_eligible_homes(c) for c in county_data.iter_rows(named=True)})
    backtest = json.loads(BACKTEST.read_text(encoding="utf-8"))["backtest"]
    records = []
    scenario_inputs = {}
    benchmark = {"low": 0, "central": 0, "high": 0}
    for county in county_data.iter_rows(named=True):
        county["mm_market_factor"] = market_factor[county["fips"]]
        county["fee_cost_per_unit"] = cost_per_unit[county["fips"]]
        county["adu_market_factor"] = adu_factor[county["fips"]]
        county_type = backtest["county_type"][county["fips"]]
        band = backtest["by_county_type"][county_type]
        county["baseline_low_ratio"] = band["low_ratio"]
        county["baseline_high_ratio"] = band["high_ratio"]
        values = scenario_row(county)
        scenario_inputs[county["fips"]] = {
            "baseline": county["annual_permits"] * DEFAULTS.horizon_years,
            "aduMarketFactor": county["adu_market_factor"],
            "aduLotShare": adu_lot_share(county),
            "middleMarketFactor": county["mm_market_factor"],
            "feeCostPerUnit": county["fee_cost_per_unit"],
        }
        base = baseline_range(county)
        middle = missing_middle_range(county)
        fee_range = fees_range(county)
        for bound, a in (("low", FEES_LOW), ("central", DEFAULTS), ("high", FEES_HIGH)):
            benchmark[bound] += round(fees_additional(
                county, replace(a, pa_fee_per_unit=a.development_fee_per_unit)))
        adu = adu_range(county)
        records.append({
            "id": county["fips"], "name": county["name"],
            "baseline": values["baseline_5yr"],
            "baselinePermits": values["baseline_permits_5yr"],
            "baselineLow": base["low"],
            "baselineHigh": base["high"],
            "countyType": county_type,
            "adu": values["adu_additional_5yr"],
            "aduLow": adu["low"],
            "aduHigh": adu["high"],
            "aduMarketFactor": round(county["adu_market_factor"], 4),
            "aduLotShare": round(adu_lot_share(county), 4),
            "aduLotMeasured": county["adu_lot_share"] is not None,
            "middle": values["missing_middle_additional_5yr"],
            "middleLow": middle["low"],
            "middleHigh": middle["high"],
            "middleMarketFactor": round(county["mm_market_factor"], 4),
            "middleEligibleShare": county["mm_eligible_share"],
            "feesLow": fee_range["low"],
            "feesHigh": fee_range["high"],
            "feeCostPerUnit": round(county["fee_cost_per_unit"]),
            "fees": values["fee_reduction_additional_5yr"],
            "annualBaseline": round(county["annual_permits"]),
            "permitsPer1k": 1000 * county["annual_permits"] / county["housing_units"],
            "hpiGrowth2019to2024": (None if county["hpi_growth_2019_2024"] is None
                                    else county["hpi_growth_2019_2024"]),
            "housingUnits": round(county["housing_units"]),
            "sfDetached": round(county["sf_detached"]),
            "sfAttached": round(county["sf_attached"]),
            "units2to4": round(county["u2"] + county["u3_4"]),
            "sharePre1980": county["share_pre1980"],
            "population": round(county["population"]),
            "medianIncome": county["median_hh_income"],
            "medianHomeValue": county["median_home_value"],
            "vacancyRate": county["vacancy_rate"],
            "landSqMi": county["land_sqmi"],
        })
    history = (
        permits.group_by("year")
        .agg(
            units=pl.col("units_total").sum(),
            one_unit=pl.col("u1_units").sum(),
            two_unit=pl.col("u2_units").sum(),
            three_four_unit=pl.col("u34_units").sum(),
            five_plus=pl.col("u5p_units").sum(),
        )
        .sort("year")
        .to_dicts()
    )
    philadelphia_history = (
        permits.filter(pl.col("fips") == "42101")
        .select("year", units=pl.col("units_total"))
        .sort("year")
        .to_dicts()
    )
    total_baseline = sum(r["baseline"] for r in records)
    total_permits = sum(r["baselinePermits"] for r in records)
    by_type = {}
    for r in records:
        t = by_type.setdefault(r["countyType"], {"counties": 0, **{
            k: 0 for k in ("baseline", "adu", "aduLow", "aduHigh", "middle", "middleLow",
                           "middleHigh", "fees", "feesLow", "feesHigh")}})
        t["counties"] += 1
        for k in t:
            if k != "counties":
                t[k] += r[k]
    statewide = baseline_range({"annual_permits": total_permits / DEFAULTS.horizon_years})
    return {
        "schemaVersion": 1,
        "meta": {
            "project": "Missing Units",
            "geography": "Pennsylvania, 67 counties",
            "forecastYears": [2027, 2031],
            "baselineYears": baseline_years,
            "outcome": ("net change in the housing stock: permitted new construction (Census Building Permits Survey) times the statewide net homes per permit, and for missing middle the homes added net of the house already on the lot"),
            "dataStatus": "observed and derived public data with illustrative policy assumptions",
            "scenarioStatus": "sensitivity sandbox; not an empirically calibrated forecast",
            "housingNeedContext": {
                "unitsNeededBy2035": 450000,
                "currentRateShortfallBy2035": 185000,
                "paceYears": 10,
                "annualNeedPace": 45000,
                "source": "https://dced.pa.gov/housing-and-development/pennsylvania-housing-action-plan/",
                "interpretation": "Straight-line annual pace implied by the plan's 450,000 homes by 2035 projection; context only, not a time series or model input.",
            },
            "baselineRange": {
                **statewide,
                "lowRatio": DEFAULTS.baseline_low_ratio,
                "highRatio": DEFAULTS.baseline_high_ratio,
                "backtestOrigins": backtest["origins"],
                "medianMiss": backtest["statewide"]["median_abs_pct_error"],
                "interpretation": ("How far this method's five-year totals missed in the past "
                                   "(10th to 90th percentile of actual / forecast, origins "
                                   f"{backtest['origins'][0]}-{backtest['origins'][1]}). County "
                                   "rows use the band for their county type, so they do not sum "
                                   "to the statewide band. An empirical error spread, not a "
                                   "probability."),
            },
            "byCountyType": {
                "types": dict(sorted(by_type.items())),
                "interpretation": ("Sums of county results by county type (Philadelphia, "
                                   "Allegheny, Philadelphia suburbs, other urban, rural below "
                                   "291 people per square mile), from the back-test grouping."),
            },
            "feeBenchmark": {
                **benchmark,
                "feePerUnit": DEFAULTS.development_fee_per_unit,
                "interpretation": ("The challenge's $50,000 per home benchmark with the same "
                                   "50% cut, elasticities and county costs. The dashboard uses "
                                   "the itemized Pennsylvania fee instead."),
            },
            "netHomes": {
                "perPermit": DEFAULTS.net_homes_per_permit,
                "baseline": net_homes(total_permits),
                "baselinePermits": total_permits,
                "interpretation": ("Statewide net added homes per permitted unit from decennial "
                                   "census counts, 2000-2020. Every result is reported in net "
                                   "homes: baseline, ADU and fee permits are multiplied by this "
                                   "ratio; missing middle already counts homes net of the house "
                                   "on the lot."),
            },
            "uncertainty": uncertainty.run(
                list(county_data.iter_rows(named=True)), feasibility_data.county_inputs(),
                feasibility_data.permit_mix((first, last))),
            "assumptions": to_manifest(),
            "walkthrough": walkthrough_evidence(philadelphia, backtest, scenario_inputs),
            "sources": [
                {"name": "Census Building Permits Survey", "url": "https://www.census.gov/construction/bps/", "use": "annual county permits by structure type"},
                {"name": "ACS 2020–2024 5-year estimates", "url": "https://www.census.gov/programs-surveys/acs/data/data-via-api.html", "use": "county housing stock and characteristics"},
                {"name": "FHFA House Price Index", "url": "https://www.fhfa.gov/data/hpi", "use": "exploratory county price trend comparison only"},
                {"name": "Census 2024 county boundaries", "url": "https://www.census.gov/geographies/mapping-files/time-series/geo/cartographic-boundary.html", "use": "county geography and land area"},
                {"name": "Pennsylvania Housing Action Plan", "url": "https://dced.pa.gov/housing-and-development/pennsylvania-housing-action-plan/", "use": "statewide demand context only; not a model input"},
            ],
        },
        "records": records,
        "statewidePermitHistory": history,
        "philadelphiaPermitHistory": philadelphia_history,
        "countyBoundaries": pa_data.dashboard_geography()["countyBoundaries"],
    }


if __name__ == "__main__":
    data = build()
    OUTPUT.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT.relative_to(REPO)} ({len(data['records'])} counties)")
    outlines = pa_data.dashboard_geography()["basemap"]
    basemap = ",\n".join(json.dumps(outline, separators=(",", ":")) for outline in outlines)
    BASEMAP_OUTPUT.write_text("[\n" + basemap + "\n]\n", encoding="utf-8")
    print(f"Wrote {BASEMAP_OUTPUT.relative_to(REPO)}")
