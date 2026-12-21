"""Compare the Philadelphia missing middle rate with cities that legalized 2-4 homes.

Run after `fetch_data.py`:
    uv run --locked --project model python model/scripts/benchmark_missing_middle.py

Each reference city's published count of new middle housing lots or buildings is
divided by its single family homes (ACS 2020-2024, 1-unit detached plus attached,
the same table the model uses for Pennsylvania counties) and by the years covered,
giving lots per 1,000 single family homes a year, the unit of the model's rate.
Writes calibration/missing_middle_benchmarks.json. The counts are typed in below,
each with its source; the denominators are read from the ACS file.
"""

import json
import sys
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pa_data  # noqa: E402
from scenario_model import DEFAULTS  # noqa: E402

OUTPUT = ROOT / "calibration" / "missing_middle_benchmarks.json"
PHILADELPHIA = ROOT / "calibration" / "philadelphia_missing_middle.json"

# Published counts after each reform. `sites` is what the source counts (lots or
# buildings); `units` the homes on them where given.
REFERENCES = [
    {
        "place": "Minneapolis, MN",
        "acs_geo_id": "1600000US2743000",
        "reform": "Minneapolis 2040 Plan: 2-3 homes allowed on every residential lot (2020)",
        "period": "2020-2025",
        "years": 6.0,
        "sites": 47,
        "site_kind": "new 2-4 unit buildings on parcels previously limited to single family",
        "units_per_site": round(317 / 106, 2),
        "units_basis": "317 units in all 106 new 2-4 unit buildings, citywide",
        "includes_conversions": "not stated; counts new buildings",
        "source": "Federal Reserve Bank of Minneapolis, Minneapolis 2040 Plan indicators (October 2026)",
        "source_url": "https://www.minneapolisfed.org/article/2026/minneapolis-2040-plan-indicators-point-to-stable-rents-stalled-development",
    },
    {
        "place": "Portland, OR",
        "acs_geo_id": "1600000US4159000",
        "reform": "Residential Infill Project: up to 4 homes (6 if affordable) on single-dwelling lots (August 2021)",
        "period": "August 2021 - July 2022",
        "years": 1.0,
        "sites": 81,
        "site_kind": "lots with permitted middle housing in the R2.5, R5 and R7 zones",
        "units_per_site": round(271 / 81, 2),
        "units_basis": "271 middle housing units on the 81 lots",
        "includes_conversions": "not stated",
        "source": "City of Portland, Residential Infill Project year-one results (July 2023)",
        "source_url": "https://www.portland.gov/bps/planning/rip/news/2023/7/5/new-study-shows-promising-housing-production-results-residential",
    },
]


def single_family_homes() -> dict[str, float]:
    """ACS 2020-2024 1-unit detached plus attached homes for each reference place."""
    path = pa_data.RAW / "acs5_2024" / "acsdt5y2024-b25024.dat"
    ids = [r["acs_geo_id"] for r in REFERENCES]
    rows = (pl.scan_csv(path, separator="|", infer_schema=False)
            .filter(pl.col("GEO_ID").is_in(ids))
            .select("GEO_ID", homes=pl.col("B25024_E002").cast(pl.Float64)
                    + pl.col("B25024_E003").cast(pl.Float64))
            .collect())
    return dict(rows.iter_rows())


def benchmark() -> dict:
    homes = single_family_homes()
    places = []
    for r in REFERENCES:
        sf = homes[r["acs_geo_id"]]
        rate = r["sites"] / r["years"] / sf * 1000
        places.append(r | {
            "single_family_homes": int(sf),
            "sites_per_1k_per_year": round(rate, 4),
            "gross_units_per_1k_per_year": round(rate * r["units_per_site"], 4),
        })
    phl = json.loads(PHILADELPHIA.read_text(encoding="utf-8"))
    model_rate = DEFAULTS.missing_middle_effect_per_1k_per_year
    return {
        "description": ("Middle housing sites per 1,000 single family homes a year in cities "
                        "that legalized 2-4 homes per lot, against the model's rate. The model "
                        "rate is conversions of existing Philadelphia rowhouses; the reference "
                        "cities count mostly new buildings on detached-house lots."),
        "model": {
            "effect_per_1k_per_year": model_rate,
            "net_homes_per_site": DEFAULTS.missing_middle_net_units_per_conversion,
            "net_homes_per_1k_per_year": round(model_rate
                                               * DEFAULTS.missing_middle_net_units_per_conversion, 4),
            "philadelphia_effect_unrounded": phl["windows"]["recent"]["effect_per_1k_per_year"],
            "applies_at": "market factor 1 (Philadelphia or stronger markets, capped)",
        },
        "places": places,
        # Summary used by assumptions.toml for detached single family homes.
        "detached": {
            "mean_sites_per_1k_per_year": round(sum(p["sites_per_1k_per_year"] for p in places)
                                                / len(places), 4),
            "min_sites_per_1k_per_year": min(p["sites_per_1k_per_year"] for p in places),
            "max_sites_per_1k_per_year": max(p["sites_per_1k_per_year"] for p in places),
            "mean_units_per_site": round(sum(p["units_per_site"] for p in places) / len(places), 4),
            # Net of one existing home per site, as if each project replaces a house; the
            # sources do not say how many were vacant lots, so this is the cautious reading.
            "mean_net_units_per_site": round(sum(p["units_per_site"] for p in places)
                                             / len(places) - 1, 4),
        },
        "denominator": "ACS 2020-2024 5-year B25024: 1-unit detached plus 1-unit attached",
    }


if __name__ == "__main__":
    result = benchmark()
    OUTPUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    m = result["model"]
    print(f"model: {m['effect_per_1k_per_year']} sites per 1,000 a year at market factor 1")
    for p in result["places"]:
        print(f"{p['place']}: {p['sites_per_1k_per_year']:.3f} sites, "
              f"{p['gross_units_per_1k_per_year']:.3f} gross units per 1,000 a year")
    print(f"Wrote {OUTPUT.relative_to(ROOT)}")
