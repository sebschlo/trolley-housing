"""Back-test the baseline method and measure net homes per permit.

Run after `fetch_data.py` (which fetches sources.d/baseline_backtest.toml):
    uv run python scripts/calibrate_baseline.py

Writes calibration/baseline_backtest.json:
- how far the model's baseline method (each county's trailing 4-year mean of
  permitted units, times five) missed the next five years, replayed from every
  past origin year whose five-year holdout is complete; the 10th and 90th
  percentiles of actual / forecast become the baseline's low and high;
- the same bands pooled by county type, applied to each county's baseline;
- net added homes per permitted unit from decennial census counts, which are
  independent of permits (2000-2010 and 2010-2020).
"""

import json
import sys
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import baseline_backtest_data as bb  # noqa: E402
from scenario_model import DEFAULTS  # noqa: E402

OUTPUT = ROOT / "calibration" / "baseline_backtest.json"
QUANTILES = (0.1, 0.9)
FIRST_ORIGIN = 2003  # first year with four years of permits behind it (BPS starts 2000)
SOURCES = ["bps_county", "baseline_backtest_hu_2000s", "baseline_backtest_hu_2020s"]


def _window() -> int:
    return DEFAULTS.baseline_last_year - DEFAULTS.baseline_first_year + 1


def _band(log_ratios: list[float]) -> dict:
    b = bb.band(log_ratios, *QUANTILES)
    return {"low_ratio": round(b["low_ratio"], 4), "high_ratio": round(b["high_ratio"], 4),
            "median_abs_pct_error": round(b["median_abs_pct_error"], 4), "n": b["n"]}


def backtest_bands(panel: pl.DataFrame) -> dict:
    last_origin = int(panel["year"].max()) - DEFAULTS.horizon_years
    bt = bb.backtest(panel, range(FIRST_ORIGIN, last_origin + 1), _window())
    state = (bt.group_by("origin").agg(pl.col("forecast").sum(), pl.col("actual").sum())
             .sort("origin")
             .with_columns(log_ratio=((pl.col("actual") + 1) / (pl.col("forecast") + 1)).log()))
    types = bb.county_types().select("fips", "county_type")
    by_type = {}
    joined = bt.join(types, on="fips")
    for (name,), group in sorted(joined.group_by("county_type"), key=lambda g: g[0][0]):
        by_type[name] = _band(group["log_ratio"].to_list())
    return {
        "method": f"trailing {_window()}-year mean of units permitted, times {DEFAULTS.horizon_years}",
        "origins": [FIRST_ORIGIN, last_origin],
        "quantiles": list(QUANTILES),
        "statewide": _band(state["log_ratio"].to_list()) | {
            "by_origin": [{"origin": r["origin"], "forecast": round(r["forecast"]),
                           "actual": int(r["actual"])} for r in state.iter_rows(named=True)]},
        "by_county_type": by_type,
        "county_type": dict(sorted(types.iter_rows())),
    }


def net_per_permit(panel: pl.DataFrame) -> dict:
    """Decennial change in housing units divided by units permitted in that decade."""
    hu = bb.decennial_hu()
    totals = {f"hu{y}": int(hu[f"hu{y}"].sum()) for y in (2000, 2010, 2020)}
    decades = {}
    for start in (2000, 2010):
        permits = int(panel.filter(pl.col("year").is_between(start, start + 9))["units"].sum())
        net = totals[f"hu{start + 10}"] - totals[f"hu{start}"]
        decades[f"{start}s"] = {"permits": permits, "net_added_homes": net,
                                "ratio": round(net / permits, 4)}
    ratios = [d["ratio"] for d in decades.values()]
    return {"decades": decades, "mean_ratio": round(sum(ratios) / len(ratios), 4),
            "min_ratio": min(ratios), "max_ratio": max(ratios)}


def _provenance() -> dict:
    log = json.loads((bb.RAW / "fetch_log.json").read_text(encoding="utf-8"))
    return {name: meta["sha256"] for name, meta in sorted(log.items())
            if name.split("/")[0] in SOURCES}


def calibrate() -> dict:
    panel = bb.permit_panel()
    return {
        "description": ("Back-test of the baseline permit method and the statewide ratio of "
                        "net added homes to permitted units. Ratios are actual / forecast."),
        "backtest": backtest_bands(panel),
        "net_homes_per_permit": net_per_permit(panel),
        "raw_files_sha256": _provenance(),
    }


if __name__ == "__main__":
    result = calibrate()
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    s = result["backtest"]["statewide"]
    n = result["net_homes_per_permit"]
    print(f"statewide 5-year band x{s['low_ratio']:.2f} to x{s['high_ratio']:.2f} "
          f"({s['n']} origins, median miss {s['median_abs_pct_error']:.0%})")
    print(f"net homes per permit {n['mean_ratio']:.2f} ({n['min_ratio']:.2f}-{n['max_ratio']:.2f})")
    print(f"Wrote {OUTPUT.relative_to(ROOT)}")
