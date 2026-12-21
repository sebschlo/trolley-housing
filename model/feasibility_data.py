"""County pro forma for small residential prototypes in Pennsylvania.

A deliberately simple, fully visible feasibility model: for each county and
building type it compares what the finished homes are worth with what they cost
to build (hard + soft + fees + land) plus the profit a builder needs. Every
number is either a county statistic from Census data or a named assumption in
the `feasibility` table of assumptions.toml.

Data inputs (all county-level, via pa_data):
- ACS 2020–2024 median home value and median gross rent  -> what homes are worth
- Census BPS 2021–2025 permit valuation per 1-unit home  -> local build-cost index
Statewide anchors (Census Survey of Construction, Northeast region) are in `SOC_NE`.
"""

import math

import polars as pl

import pa_data
from scenario_model import DEFAULTS as SCENARIO_DEFAULTS, FEASIBILITY_LEDGER

# Census Survey of Construction / Characteristics of New Housing, Northeast region,
# 2025 annual medians. Source files: data/raw/feasibility_soc_chars/*.xls
# (https://www.census.gov/construction/chars/). Transcribed here because the files
# are legacy .xls and the project has no .xls reader; values checked 2026-10-28.
SOC_NE = {
    "contract_price_per_sqft": 179.30,   # contractor-built SF, excl. lot (contractpricesqft)
    "contract_price_per_sqft_2024": 187.72,
    "sold_price_per_sqft": 229.55,       # new SF sold, excl. lot (soldpricesqft)
    "sf_started_median_sqft": 2459,      # all new SF started (squarefeet)
    "sf_sold_median_sqft": 2568,         # new SF sold (soldsquarefeet)
    "mf_unit_median_sqft": 864,          # new multifamily units completed (mfu_squarefeet)
    "sold_median_price": 750_800,        # new SF sold, incl. lot (soldprice)
}

# Building types. `code` marks which building code applies in PA's UCC:
# 1–2 family homes use the residential code (IRC); 3+ units fall under the
# commercial code (IBC R-2: sprinklers, fire separation), hence a cost premium.
TYPOLOGIES = {
    "Single-family": {"units": 1, "sqft": 2000, "code": "IRC", "exit": "sale", "mm": False},
    "Duplex":        {"units": 2, "sqft": 1250, "code": "IRC", "exit": "sale", "mm": True},
    "Fourplex":      {"units": 4, "sqft": 1000, "code": "IBC", "exit": "rent", "mm": True},
    "Sixplex":       {"units": 6, "sqft": 900,  "code": "IBC", "exit": "rent", "mm": True},
    "ADU":           {"units": 1, "sqft": 600,  "code": "ADU", "exit": "rent", "mm": False},
}

# Every input comes from the `feasibility` table of assumptions.toml (with its source and
# range); the fee level and cut are the scenario's own. `sizes` optionally overrides the
# square footage in TYPOLOGIES.
DEFAULTS = {name: entry["value"] for name, entry in FEASIBILITY_LEDGER.items()} | {
    "fee_per_unit": float(SCENARIO_DEFAULTS.development_fee_per_unit),
    "fee_cut": SCENARIO_DEFAULTS.development_fee_reduction,
    "sizes": {},
}


def county_inputs(years: tuple[int, int] = (2021, 2025)) -> pl.DataFrame:
    """One row per PA county with the observed inputs the pro forma needs."""
    bps = pa_data.bps_county().filter(pl.col("year").is_between(*years))
    agg = bps.group_by("fips", "name").agg(
        pl.col("u1_units", "u1_value", "units_total", "units_2to4", "u5p_units").sum())
    state_v1 = agg["u1_value"].sum() / agg["u1_units"].sum()
    acs = pa_data.acs_county().select(
        "fips", "population", "housing_units", "median_home_value", "median_gross_rent",
        "median_hh_income", "sf_detached", "sf_attached")
    nyears = years[1] - years[0] + 1
    return (
        agg.join(acs, on="fips")
        .with_columns(
            permit_value_per_sf=pl.col("u1_value") / pl.col("u1_units"),
            raw_cost_index=(pl.col("u1_value") / pl.col("u1_units") / state_v1).fill_nan(None),
            sf_permits_per_1k=pl.col("u1_units") / nyears / pl.col("housing_units") * 1000,
            permits_per_1k=pl.col("units_total") / nyears / pl.col("housing_units") * 1000,
        )
        .with_columns(state_permit_value_per_sf=pl.lit(state_v1))
        .sort("name")
    )


def _norm_cdf(z: float) -> float:
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def proforma(inputs: pl.DataFrame, p: dict, fee_cut: float = 0.0,
             allowed: set[str] | None = None) -> pl.DataFrame:
    """Long table: county x typology with every intermediate column.

    fee_cut: fraction of `p["fee_per_unit"]` removed (0 = baseline fees).
    allowed: building types legal on a single-family lot; others are "prohibited".
    """
    allowed = set(TYPOLOGIES) if allowed is None else allowed
    k = p["index_shrink_units"]
    idx = (
        pl.when(pl.lit(p["use_county_index"]))
        .then(1 + (pl.col("raw_cost_index").fill_null(1.0) - 1)
              * pl.col("u1_units") / (pl.col("u1_units") + k))
        .otherwise(1.0)
    )
    base = inputs.with_columns(cost_index=idx)
    fee = p["fee_per_unit"] * (1 - fee_cut)
    lot_vacant = pl.col("median_home_value") * p["land_share"]
    lot_teardown = pl.col("median_home_value") + p["demo_cost"]
    frames = []
    for name, t in TYPOLOGIES.items():
        prem = {"IRC": 0.0, "IBC": p["ibc_premium"], "ADU": p["adu_premium"]}[t["code"]]
        n, sqft = t["units"], p.get("sizes", {}).get(name, t["sqft"])
        exit_mode = t["exit"] if p["exit"] == "typical" else p["exit"]
        rent = (pl.col("median_gross_rent") * p["rent_premium"]
                * (sqft / p["ref_rent_sqft"]) ** p["rent_size_elasticity"])
        v_rent = rent * 12 * (1 - p["opex_share"]) / p["cap_rate"] * n
        v_sale = pl.col("median_home_value") / p["ref_home_sqft"] * p["sale_premium"] * sqft * n
        if name == "ADU":   # an ADU cannot be sold apart from the main house: value it as rental
            value = v_rent
        else:
            value = {"sale": v_sale, "rent": v_rent,
                     "best": pl.max_horizontal(v_sale, v_rent)}[exit_mode]
        land = (pl.lit(0.0) if name == "ADU"
                else lot_teardown if p["site"] == "teardown" else lot_vacant)
        fee_t = fee * (p["adu_fee_share"] if name == "ADU" else 1.0)
        frames.append(base.select(
            "fips", "name", "population", "median_home_value", "median_gross_rent",
            "cost_index", "sf_permits_per_1k", "permits_per_1k",
            typology=pl.lit(name), units=pl.lit(n), sqft=pl.lit(sqft),
            exit=pl.lit("rent" if name == "ADU" else exit_mode),
            hard=p["hard_cost_psf"] * pl.col("cost_index") * (1 + prem) * sqft * n,
            fees=pl.lit(fee_t * n),
            land=land,
            value=value,
        ))
    df = pl.concat(frames).with_columns(soft=pl.col("hard") * p["soft_share"])
    df = df.with_columns(
        total_cost=pl.col("hard") + pl.col("soft") + pl.col("fees") + pl.col("land"),
    ).with_columns(
        margin=pl.col("value") / pl.col("total_cost") - 1,
        # what a builder could pay for the lot and still earn the required profit
        residual_land=pl.col("value") / (1 + p["profit"]) - pl.col("hard") - pl.col("soft")
        - pl.col("fees"),
        # highest per-unit fee at which the project still earns the required profit
        breakeven_fee=(pl.col("value") / (1 + p["profit"]) - pl.col("hard") - pl.col("soft")
                       - pl.col("land")) / pl.col("units"),
        value_per_unit=pl.col("value") / pl.col("units"),
        cost_per_unit=pl.col("total_cost") / pl.col("units"),
    )
    # Share of sites that pencil if site values vary log-normally around the county median.
    z = (pl.col("value") / (pl.col("total_cost") * (1 + p["profit"]))).log() / p["value_sigma"]
    df = df.with_columns(
        share_sites_viable=z.fill_null(float("nan")).map_elements(_norm_cdf, return_dtype=pl.Float64)
    )
    status = (
        pl.when(~pl.col("typology").is_in(sorted(allowed))).then(pl.lit("prohibited"))
        .when(pl.col("margin") >= p["profit"]).then(pl.lit("viable"))
        .when(pl.col("margin") >= p["profit"] - p["marginal_band"]).then(pl.lit("marginal"))
        .otherwise(pl.lit("infeasible"))
    )
    return df.with_columns(status=status)


def fee_comparison(inputs: pl.DataFrame, p: dict, allowed: set[str] | None = None) -> pl.DataFrame:
    """Baseline fees vs cut fees side by side, with a `flips` flag."""
    keys = ["fips", "typology"]
    a = proforma(inputs, p, 0.0, allowed)
    b = proforma(inputs, p, p["fee_cut"], allowed).select(
        *keys, margin_cut="margin", status_cut="status",
        share_sites_viable_cut="share_sites_viable", fees_cut="fees")
    return a.join(b, on=keys).with_columns(
        flips=(pl.col("status") != "viable") & (pl.col("status_cut") == "viable")
        & (pl.col("status") != "prohibited"),
        margin_gain=pl.col("margin_cut") - pl.col("margin"),
    )


def shares(proforma_rows: pl.DataFrame, typology: str) -> dict[str, float]:
    """{fips: share of sites that pay} for one building type from pro forma rows."""
    rows = proforma_rows.filter(pl.col("typology") == typology)
    return dict(rows.select("fips", "share_sites_viable").iter_rows())


def viable_share(typology: str, p: dict | None = None) -> dict[str, float]:
    """Share of `typology` sites that pay in each county ({fips: share}), at default assumptions."""
    rows = (proforma(county_inputs(), dict(DEFAULTS if p is None else p))
            .filter(pl.col("typology") == typology))
    return dict(rows.select("fips", "share_sites_viable").iter_rows())


def duplex_viable_share(p: dict | None = None) -> dict[str, float]:
    """Share of duplex sites that pay in each county ({fips: share})."""
    return viable_share("Duplex", p)


def adu_viable_share(p: dict | None = None) -> dict[str, float]:
    """Share of sites where a rented ADU pays in each county ({fips: share})."""
    return viable_share("ADU", p)


# Census permit size classes mapped to the closest prototype in TYPOLOGIES.
PERMIT_CLASS_TYPOLOGY = {"u1_units": "Single-family", "u2_units": "Duplex",
                         "u34_units": "Fourplex", "u5p_units": "Sixplex"}


def permit_mix(years: tuple[int, int]) -> pl.DataFrame:
    """fips, typology, units: each county's permitted units over `years` by prototype."""
    return (pa_data.bps_county().filter(pl.col("year").is_between(*years))
            .group_by("fips").agg(pl.col(list(PERMIT_CLASS_TYPOLOGY)).sum())
            .unpivot(index="fips", variable_name="permit_class", value_name="units")
            .with_columns(typology=pl.col("permit_class").replace(PERMIT_CLASS_TYPOLOGY)))


def blended_cost_per_unit(years: tuple[int, int] = (2022, 2025),
                          p: dict | None = None) -> dict[str, float]:
    """County cost per new home at full fees ({fips: dollars}).

    Prototype cost per unit, weighted by the county's mix of permitted units by
    building size over `years`. Buildings with 5+ units use the sixplex as a proxy.
    """
    costs = proforma(county_inputs(), dict(DEFAULTS if p is None else p))
    return blended_cost(costs, permit_mix(years))


def blended_cost(proforma_rows: pl.DataFrame, mix: pl.DataFrame) -> dict[str, float]:
    """Cost per new home by county from pro forma rows and a permit mix (see permit_mix)."""
    costs = proforma_rows.select("fips", "typology", "cost_per_unit")
    blended = (mix.join(costs, on=["fips", "typology"])
               .group_by("fips")
               .agg(total_units=pl.col("units").sum(),
                    weighted=(pl.col("units") * pl.col("cost_per_unit")).sum(),
                    single_family=pl.col("cost_per_unit").filter(pl.col("typology") == "Single-family").first())
               # A county with no permits in the window falls back to the single-family cost.
               .with_columns(cost=pl.when(pl.col("total_units") > 0)
                             .then(pl.col("weighted") / pl.col("total_units"))
                             .otherwise(pl.col("single_family"))))
    return dict(blended.select("fips", "cost").iter_rows())
