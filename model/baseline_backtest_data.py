"""Inputs and helpers for back-testing the baseline (scripts/calibrate_baseline.py).

The baseline method turns each county's last `k` years of permitted units into a
flat five-year forecast. Back-testing replays it at every past origin year and
compares the forecast with what was actually permitted; the spread of those
errors is the band put on today's baseline. Decennial housing unit counts, which
do not depend on permits, give net homes per permit.

Uses pa_data loaders plus the Census housing unit counts listed in
sources.d/baseline_backtest.toml. Only polars, openpyxl and the standard library.
"""

import io
import math
import statistics
import sys
from pathlib import Path

import polars as pl
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pa_data  # noqa: E402

RAW = pa_data.RAW
HORIZON = 5

# Center for Rural Pennsylvania: a county is rural if its population density is
# below the statewide average of 291 people per square mile (2020 Census).
RURAL_DENSITY = 291
PHILLY_SUBURBS = {"42017", "42029", "42045", "42091"}  # Bucks, Chester, Delaware, Montgomery


def permit_panel() -> pl.DataFrame:
    """fips, year, units: total units permitted, every county in every year (0 if absent)."""
    p = pa_data.bps_county().select("fips", "year", pl.col("units_total").alias("units"))
    grid = (p.select("fips").unique()
            .join(p.select("year").unique(), how="cross"))
    return (grid.join(p, on=["fips", "year"], how="left")
            .with_columns(pl.col("units").fill_null(0))
            .sort("fips", "year"))


def _latin1_csv(path: Path) -> pl.DataFrame:
    return pl.read_csv(io.StringIO(path.read_bytes().decode("latin-1")), infer_schema=False)


def decennial_hu() -> pl.DataFrame:
    """Census-count housing units per county at 2000, 2010 and 2020 (independent of permits)."""
    d0 = (_latin1_csv(RAW / "baseline_backtest_hu_2000s" / "hu-est00int-tot.csv")
          .filter((pl.col("STATE") == pa_data.PA) & (pl.col("SUMLEV") == "050"))
          .select(fips=pl.col("STATE") + pl.col("COUNTY"),
                  hu2000=pl.col("HUESTBASE2000").cast(pl.Int64),
                  hu2010=pl.col("HUCENSUS2010").cast(pl.Int64)))
    book = load_workbook(RAW / "baseline_backtest_hu_2020s" / "CO-EST2025-HU-42.xlsx",
                         read_only=True, data_only=True)
    rows = []
    for row in book.worksheets[0].iter_rows(values_only=True):
        label = str(row[0]) if row[0] is not None else ""
        if label.startswith("."):
            name = label.strip(".").replace(" County, Pennsylvania", "")
            rows.append({"name": name, "hu2020": int(row[1])})
    book.close()
    names = pa_data.bps_county().select("fips", "name").unique()
    x = pl.DataFrame(rows).join(names, on="name", how="left").drop("name")
    return d0.join(x, on="fips")


def county_types() -> pl.DataFrame:
    """fips, name, county_type. Density from ACS 2020-24 population over land area."""
    acs = pa_data.acs_county().select("fips", "population")
    geo = pa_data.counties().select("fips", "name", "land_sqmi")
    df = geo.join(acs, on="fips").with_columns(density=pl.col("population") / pl.col("land_sqmi"))
    return df.with_columns(
        county_type=pl.when(pl.col("fips") == "42101").then(pl.lit("Philadelphia"))
        .when(pl.col("fips") == "42003").then(pl.lit("Allegheny"))
        .when(pl.col("fips").is_in(PHILLY_SUBURBS)).then(pl.lit("Philly suburbs"))
        .when(pl.col("density") >= RURAL_DENSITY).then(pl.lit("Other urban"))
        .otherwise(pl.lit("Rural")),
    ).select("fips", "name", "county_type")


def backtest(panel: pl.DataFrame, origins: range, k: int) -> pl.DataFrame:
    """Per county and origin: the k-year trailing mean x HORIZON against actual permits.

    Only origins with k years of history and a complete HORIZON-year holdout are used.
    """
    first, last = panel["year"].min(), panel["year"].max()
    frames = []
    for o in origins:
        if o + HORIZON > last or o - k + 1 < first:
            continue
        train = panel.filter(pl.col("year").is_between(o - k + 1, o))
        hold = panel.filter(pl.col("year").is_between(o + 1, o + HORIZON))
        frames.append(
            train.group_by("fips").agg(forecast=pl.col("units").mean() * HORIZON)
            .join(hold.group_by("fips").agg(actual=pl.col("units").sum()), on="fips")
            .with_columns(origin=pl.lit(o)))
    return (pl.concat(frames).select("fips", "origin", "forecast", "actual")
            .with_columns(log_ratio=((pl.col("actual") + 1) / (pl.col("forecast") + 1)).log())
            .sort("origin", "fips"))


def band(log_ratios: list[float], lo: float = 0.1, hi: float = 0.9) -> dict:
    """Multiplicative band (actual / forecast) at the lo and hi quantiles of past log errors,
    with linear interpolation between order statistics, plus the median absolute miss."""
    n = 100
    cuts = statistics.quantiles(log_ratios, n=n, method="inclusive")
    return {
        "low_ratio": math.exp(cuts[round(lo * n) - 1]),
        "high_ratio": math.exp(cuts[round(hi * n) - 1]),
        "median_abs_pct_error": statistics.median(abs(math.expm1(r)) for r in log_ratios),
        "n": len(log_ratios),
    }
