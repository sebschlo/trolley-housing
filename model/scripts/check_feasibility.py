"""Check the feasibility pro forma against observed Pennsylvania data.

Run after `fetch_data.py`:
    uv run python scripts/check_feasibility.py

Writes calibration/feasibility_check.json with two checks:

1. New-home premium. The pro forma prices a new home at
   `sale_premium` x county median home value / `ref_home_sqft` per sq ft. We
   measure the same quantity in the two counties with open parcel data:
   assessed value per sq ft of single family homes built 2018 or later against
   older homes in the same census tract (Philadelphia) or municipality
   (Allegheny), converted into the pro forma's units.
2. Ranking. Rank correlation across the 67 counties between the pro forma's
   share of duplex (and single family) sites that pay and the 2015-2025 permit
   rate for 2-4 unit (and single family) buildings, next to the same
   correlation for county median home value alone.
"""

import json
import sys
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import feasibility_data as fd  # noqa: E402
import pa_data  # noqa: E402
import parcels_data  # noqa: E402

OUTPUT = ROOT / "calibration" / "feasibility_check.json"
NEW_FROM = 2018          # "new" = built in or after this year
MIN_NEW = 10             # tracts / municipalities with at least this many new homes
PERMIT_YEARS = (2015, 2025)
SOURCES = ["parcels_phl_opa", "parcels_alle_assess", "acs5_2024", "bps_county",
           "county_boundaries"]


def _provenance() -> dict:
    log = json.loads((parcels_data.RAW / "fetch_log.json").read_text(encoding="utf-8"))
    return {name: meta["sha256"] for name, meta in sorted(log.items())
            if name.split("/")[0] in SOURCES}


def _matched_ratio(df: pl.DataFrame, area: str) -> dict:
    """Median over areas of (new homes' median $/sq ft) / (older homes' median $/sq ft)."""
    by_area = (df.group_by(area)
               .agg(new_psf=pl.col("psf").filter(pl.col("new")).median(),
                    old_psf=pl.col("psf").filter(~pl.col("new")).median(),
                    n_new=pl.col("new").sum())
               .filter(pl.col("n_new") >= MIN_NEW)
               .with_columns(ratio=pl.col("new_psf") / pl.col("old_psf")))
    return {"areas": by_area.height, "new_homes": int(by_area["n_new"].sum()),
            "median_ratio": round(float(by_area["ratio"].median()), 4)}


def premium_check() -> dict:
    acs = pa_data.acs_county().select("fips", "median_home_value")
    acs_value = dict(acs.iter_rows())
    ref = fd.DEFAULTS["ref_home_sqft"]

    phl = (parcels_data.phl_opa()
           .filter((pl.col("category_code") == "1") & (pl.col("total_livable_area") > 400)
                   & (pl.col("market_value") > 10_000))
           .with_columns(psf=pl.col("market_value") / pl.col("total_livable_area"),
                         new=pl.col("year_built") >= NEW_FROM))
    phl_ratio = _matched_ratio(phl, "census_tract")
    phl_old_psf = float(phl.filter(~pl.col("new"))["psf"].median())
    # Current OPA values are market values, so the older homes' $/sq ft is comparable
    # with the ACS median: premium = matched ratio x older $/sq ft / (ACS median / ref sq ft).
    phl_premium = phl_ratio["median_ratio"] * phl_old_psf / (acs_value["42101"] / ref)

    alle = (parcels_data.alle_assess()
            .filter((pl.col("USECODE") == "010") & (pl.col("FINISHEDLIVINGAREA") > 400)
                    & (pl.col("FAIRMARKETTOTAL") > 10_000))
            .with_columns(psf=pl.col("FAIRMARKETTOTAL") / pl.col("FINISHEDLIVINGAREA"),
                          new=pl.col("YEARBLT") >= NEW_FROM))
    alle_ratio = _matched_ratio(alle, "MUNICODE")
    alle_sqft = float(alle.filter(~pl.col("new"))["FINISHEDLIVINGAREA"].median())
    # Allegheny values are on a 2012 base, so only the ratio is usable; older homes'
    # $/sq ft is approximated as ACS median value / their median size.
    alle_premium = alle_ratio["median_ratio"] * ref / alle_sqft

    return {
        "model_ref_home_sqft": ref,
        "model_sale_premium": fd.DEFAULTS["sale_premium"],
        "philadelphia": phl_ratio | {"older_median_psf": round(phl_old_psf, 2),
                                     "acs_median_value": acs_value["42101"],
                                     "implied_sale_premium": round(phl_premium, 4)},
        "allegheny": alle_ratio | {"older_median_sqft": alle_sqft,
                                   "implied_sale_premium": round(alle_premium, 4)},
        "implied_sale_premium_mean": round((phl_premium + alle_premium) / 2, 4),
    }


def _spearman(x, y) -> float:
    df = pl.DataFrame({"x": list(x), "y": list(y)}, schema={"x": pl.Float64, "y": pl.Float64})
    return round(df.select(pl.corr("x", "y", method="spearman")).item(), 4)


def ranking_check() -> dict:
    first, last = PERMIT_YEARS
    years = last - first + 1
    permits = (pa_data.bps_county().filter(pl.col("year").is_between(first, last))
               .group_by("fips").agg(pl.col("u1_units", "u2_units", "u34_units").sum()))
    inputs = fd.county_inputs()
    pf = fd.proforma(inputs, dict(fd.DEFAULTS))
    share = {t: dict(pf.filter(pl.col("typology") == t)
                     .select("fips", "share_sites_viable").iter_rows())
             for t in ("Duplex", "Single-family")}
    obs = (permits.join(inputs.select("fips", "housing_units", "median_home_value"), on="fips")
           .with_columns(
               small_mf_per_1k=(pl.col("u2_units") + pl.col("u34_units")) / years
               / pl.col("housing_units") * 1000,
               sf_per_1k=pl.col("u1_units") / years / pl.col("housing_units") * 1000)
           .sort("fips"))
    fips = obs["fips"].to_list()
    duplex = [share["Duplex"][f] for f in fips]
    single = [share["Single-family"][f] for f in fips]
    return {
        "permit_years": list(PERMIT_YEARS),
        "counties": len(fips),
        "counties_with_no_2_4_unit_permits": int((obs["small_mf_per_1k"] == 0).sum()),
        "duplex_share_vs_2_4_unit_permits": _spearman(duplex, obs["small_mf_per_1k"]),
        "median_value_vs_2_4_unit_permits": _spearman(obs["median_home_value"], obs["small_mf_per_1k"]),
        "single_family_share_vs_sf_permits": _spearman(single, obs["sf_per_1k"]),
        "median_value_vs_sf_permits": _spearman(obs["median_home_value"], obs["sf_per_1k"]),
    }


def check() -> dict:
    return {
        "description": ("Checks of the feasibility pro forma against Pennsylvania data: the "
                        "new-home premium from assessed values, and whether its county ranking "
                        "matches where homes are permitted (Spearman rank correlations)."),
        "premium": premium_check(),
        "ranking": ranking_check(),
        "raw_files_sha256": _provenance(),
    }


if __name__ == "__main__":
    result = check()
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    p, r = result["premium"], result["ranking"]
    print(f"implied sale premium: Philadelphia {p['philadelphia']['implied_sale_premium']:.2f}, "
          f"Allegheny {p['allegheny']['implied_sale_premium']:.2f} (model {p['model_sale_premium']})")
    print(f"rank corr. with 2-4 unit permits: duplex share {r['duplex_share_vs_2_4_unit_permits']:.2f}, "
          f"median value {r['median_value_vs_2_4_unit_permits']:.2f}")
    print(f"rank corr. with SF permits: SF share {r['single_family_share_vs_sf_permits']:.2f}, "
          f"median value {r['median_value_vs_sf_permits']:.2f}")
    print(f"Wrote {OUTPUT.relative_to(ROOT)}")
