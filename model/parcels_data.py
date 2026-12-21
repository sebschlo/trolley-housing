"""Loaders for the Philadelphia / Allegheny parcel calibration.

Used by scripts/calibrate_missing_middle.py and scripts/check_feasibility.py.

Raw files come from sources.d/parcels.toml. Everything here parses, classifies
and pre-aggregates; only district- and county-level aggregates leave this module.
"""

from functools import cache
from pathlib import Path

import polars as pl

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"

# --- Zoning rules -------------------------------------------------------------
# Philadelphia base districts (Zoning Code Title 14, ch. 14-200/14-400) and the
# most dwelling units a lot may hold by right in each. Simplified: the RM/RMX/CMX
# limits also depend on lot area per unit, which we ignore (any 2+ is "legal").
PHL_MAX_UNITS = {
    "RSD1": 1, "RSD2": 1, "RSD3": 1,                       # detached single-family
    "RSA1": 1, "RSA2": 1, "RSA3": 1, "RSA4": 1, "RSA5": 1,  # semi-/attached single-family
    "RSA6": 1,
    "RTA1": 2, "RTA2": 2,                                  # two-family attached (RTA-2 new 2025)
    "RM1": 99, "RM2": 99, "RM3": 99, "RM4": 99,            # multi-family
    "RMX1": 99, "RMX2": 99, "RMX3": 99,
    "CMX1": 99, "CMX2": 99, "CMX2.5": 99, "CMX3": 99, "CMX4": 99, "CMX5": 99,
}


def legal_label(max_units: int | None) -> str:
    if max_units is None or max_units == 0:
        return "other / non-residential"
    return "1 unit only" if max_units == 1 else ("2 units" if max_units == 2 else "2+ units (multi)")


# --- Philadelphia -------------------------------------------------------------

OPA_NUM = ["total_area", "total_livable_area", "frontage", "depth", "market_value",
           "taxable_land", "exempt_land", "taxable_building", "exempt_building",
           "year_built", "number_stories"]


@cache
def phl_opa() -> pl.DataFrame:
    """One row per OPA account. land/bldg = taxable + exempt parts of market value."""
    df = pl.read_csv(RAW / "parcels_phl_opa" / "opa_properties.csv", infer_schema=False)
    return (
        df.with_columns(pl.col(OPA_NUM).cast(pl.Float64, strict=False))
        .with_columns(
            land=pl.col("taxable_land").fill_null(0) + pl.col("exempt_land").fill_null(0),
            bldg=pl.col("taxable_building").fill_null(0) + pl.col("exempt_building").fill_null(0),
            zoning=pl.col("zoning").str.strip_chars().fill_null(""),
        )
        .with_columns(
            land_share=pl.when(pl.col("land") + pl.col("bldg") > 0)
            .then(pl.col("land") / (pl.col("land") + pl.col("bldg"))),
            max_units=pl.col("zoning").replace_strict(PHL_MAX_UNITS, default=None,
                                                      return_dtype=pl.Int64),
        )
        .with_columns(legal=pl.col("max_units").map_elements(legal_label, return_dtype=pl.String)
                            .fill_null("other / non-residential"))
    )


def phl_sf() -> pl.DataFrame:
    """Single-family parcels with a real lot (drops ~30k condo units with lot area 0)."""
    return phl_opa().filter((pl.col("category_code") == "1") & (pl.col("total_area") > 0))


_BAD_STATUS = ["Refused", "Denied", "Cancelled", "Withdrawn", "REVOKED", "ABANDONED"]
_NUMWORD = {"TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5, "SIX": 6}
_N = r"(TWO|THREE|FOUR|FIVE|SIX|[2-6])"
_TO_SINGLE = r"\b(IN)?TO (A |ONE \(1\) |1 )?SINGLE[- ]FAMILY"
_MULTI = rf"\b{_N}\)?[ -]*(FAMILY|DWELLING UNITS|DWELLINGS|RESIDENTIAL UNITS|UNITS)\b|DUPLEX|TRIPLEX"


@cache
def phl_permits() -> pl.DataFrame:
    """Permits classified into new_construction / demolition / conversion events.

    - new_construction: whole-building new construction permits; units = numberofunits.
    - demolition: full demolitions (Hansen FULL/FULLC, Eclipse Minor/Major/City).
      Units lost are not recorded; we count 1 unit per permit (see research note).
    - conversion: a zoning *use* permit for 2–6 household units in an existing
      building (Eclipse 'Change of Use' to two-/multi-family, Hansen ZP_USE scope
      text), kept only if OPA now records the parcel as multi-family (category 2)
      and the building predates the permit. units = target unit count (lower bound).
    """
    p = (
        pl.read_csv(RAW / "parcels_phl_permits" / "permits.csv", infer_schema=False)
        .filter(~pl.col("status").is_in(_BAD_STATUS) & pl.col("issue_date").is_not_null())
        .with_columns(
            year=pl.col("issue_date").str.slice(0, 4).cast(pl.Int32),
            units=pl.col("numberofunits").cast(pl.Float64, strict=False),
            s=pl.col("scope").str.to_uppercase().fill_null(""),
            pt=pl.col("permittype"), tw=pl.col("typeofwork").fill_null(""),
        )
    )
    newc = (
        ((pl.col("pt") == "BP_NEWCNST") & (pl.col("tw") == "ENTIRE"))
        | (pl.col("pt").is_in(["Residential Building", "Building"])
           & pl.col("tw").str.starts_with("New Construction"))
    )
    demo = (
        ((pl.col("pt") == "BP_DEMO") & pl.col("tw").is_in(["FULL", "FULLC"]))
        | ((pl.col("pt") == "Demolition")
           & pl.col("tw").is_in(["Minor Demolition", "Major Demolition", "City Demolition"]))
    )
    eclipse_conv = (pl.col("pt") == "Zoning") & (pl.col("tw") == "Change of Use") & (
        pl.col("s").str.contains("HOUSEHOLD LIVING - (TWO|MULTI)-FAMILY"))
    to_single = pl.col("s").str.contains(_TO_SINGLE)
    hansen_use = (pl.col("pt") == "ZP_USE") & pl.col("tw").is_in(["ENTSTR", "PARTCH"])
    hansen_conv = hansen_use & pl.col("s").str.contains(_MULTI) & ~pl.col("s").str.contains(
        "ERECT") & ~to_single
    eclipse_deconv = (pl.col("pt") == "Zoning") & (pl.col("tw") == "Change of Use") & (
        pl.col("s").str.contains("HOUSEHOLD LIVING - SINGLE-FAMILY$"))
    hansen_deconv = hansen_use & to_single & pl.col("s").str.contains(_MULTI)
    p = p.with_columns(
        kind=pl.when(newc).then(pl.lit("new_construction"))
        .when(demo).then(pl.lit("demolition"))
        .when(eclipse_conv | hansen_conv).then(pl.lit("conversion"))
        .when(eclipse_deconv | hansen_deconv).then(pl.lit("deconversion"))
    ).filter(pl.col("kind").is_not_null())

    # Target unit count for conversions.
    word = pl.col("s").str.extract(rf"\b{_N}\)?[ -]*(?:FAMILY|DWELLING UNITS|DWELLINGS|UNITS)", 1)
    conv_units = (
        pl.when(pl.col("s").str.contains("TWO-FAMILY|DUPLEX")).then(2.0)
        .when(pl.col("s").str.contains("MULTI-FAMILY|TRIPLEX")).then(3.0)
        .otherwise(word.replace(_NUMWORD).cast(pl.Float64, strict=False))
    )
    p = p.with_columns(
        units=pl.when(pl.col("kind") == "conversion").then(conv_units)
        .when(pl.col("kind").is_in(["demolition", "deconversion"])).then(1.0)
        .otherwise(pl.col("units")),
        legalization=pl.col("s").str.contains("LEGALIZ"),
    )
    opa = phl_opa().select(
        pl.col("parcel_number").alias("opa_account_num"), "category_code", "zoning",
        "max_units", "legal", "year_built")
    p = p.join(opa, on="opa_account_num", how="left")
    existing = pl.col("year_built").cast(pl.Float64, strict=False) < pl.col("year") - 1
    keep = (
        ~pl.col("kind").is_in(["conversion", "deconversion"])
        | ((pl.col("kind") == "conversion") & (pl.col("category_code") == "2") & existing
           & pl.col("units").is_between(2, 6))
        | ((pl.col("kind") == "deconversion") & (pl.col("category_code") == "1") & existing)
    )
    return p.filter(keep).select(
        "permitnumber", "opa_account_num", "year", "kind", "units", "legalization",
        "systemofrecord", "commercialorresidential", "zoning", "max_units", "legal",
        "council_district")


def phl_conversions(kind: str = "conversion") -> pl.DataFrame:
    """First (de)conversion event per parcel (several permits per job are common)."""
    return (
        phl_permits().filter(pl.col("kind") == kind)
        .sort("year").unique("opa_account_num", keep="first")
    )


def phl_conversion_rates(year_from: int, year_to: int) -> pl.DataFrame:
    """Annual 1 -> 2+ unit conversion rate by current zoning district.

    Denominator = parcels currently single-family (with a lot) + parcels that
    converted in the window (they were single-family at the start).
    """
    conv = phl_conversions().filter(pl.col("year").is_between(year_from, year_to))
    years = year_from and (year_to - year_from + 1)
    stock = phl_sf().group_by("zoning").agg(sf_now=pl.len())
    events = conv.group_by("zoning").agg(
        conversions=pl.len(), net_units=(pl.col("units") - 1).sum(),
        legalized=pl.col("legalization").sum())
    return (
        stock.join(events, on="zoning", how="full", coalesce=True)
        .fill_null(0)
        .with_columns(
            stock=pl.col("sf_now") + pl.col("conversions"),
            per_year=pl.col("conversions") / years,
            max_units=pl.col("zoning").replace_strict(PHL_MAX_UNITS, default=None,
                                                      return_dtype=pl.Int64),
        )
        .with_columns(
            rate_per_1000=1000 * pl.col("per_year") / pl.col("stock"),
            legal=pl.col("max_units").map_elements(legal_label, return_dtype=pl.String)
            .fill_null("other / non-residential"),
        )
        .filter(pl.col("stock") > 0)
        .sort("stock", descending=True)
    )


# --- Allegheny County ---------------------------------------------------------

ALLE_NUM = ["LOTAREA", "FAIRMARKETLAND", "FAIRMARKETBUILDING", "FAIRMARKETTOTAL",
            "YEARBLT", "STORIES", "FINISHEDLIVINGAREA"]


@cache
def alle_assess() -> pl.DataFrame:
    """Allegheny assessments (values on the county's 2012 base year)."""
    df = pl.read_csv(RAW / "parcels_alle_assess" / "assessments.csv", infer_schema=False)
    return df.with_columns(pl.col(ALLE_NUM).cast(pl.Float64, strict=False))
