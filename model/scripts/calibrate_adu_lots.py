"""Measure how many single family lots have room for a detached ADU, by county.

    uv run --locked --project model python model/scripts/calibrate_adu_lots.py

A lot has room when its open area (lot area minus what buildings cover) is at least
1,200 sq ft: a 600 sq ft unit plus as much again for access and separation. The share of
the lot that buildings cover is reported alongside as the guiding measure.

- Bucks, Chester, Delaware and Montgomery: county parcel polygons and Microsoft building
  footprints (lot_coverage_data.py). A single family lot is one with one to four
  buildings, the largest a house-sized 400 to 4,000 sq ft, on a lot under 5 acres; where
  the county marks residential parcels (Chester and Montgomery CLASS = R), only those.
- Philadelphia and Allegheny: assessment files, footprint = living area / stories.

Montgomery has both, so it checks the footprint rule against the assessment: parcels the
county records as one living unit (LIV_UNITS = 1, CLASS = R).

Writes calibration/adu_lot_coverage.json.
"""

import json
import statistics
import sys
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import lot_coverage_data as lots  # noqa: E402
import pa_data  # noqa: E402
import parcels_data  # noqa: E402

OUTPUT = ROOT / "calibration" / "adu_lot_coverage.json"
OPEN_SQFT = 1200
MIN_HOUSE, MAX_HOUSE = 400, 4000
MAX_LOT = 5 * 43_560
RESIDENTIAL_CLASS = {"chester": "CLASS", "montgomery": "CLASS"}


def single_family(row: dict, county: str) -> bool:
    if not (1 <= row["buildings"] <= 4 and MIN_HOUSE <= row["largest"] <= MAX_HOUSE
            and 0 < row["area"] <= MAX_LOT):
        return False
    field = RESIDENTIAL_CLASS.get(county)
    return field is None or (row["props"].get(field) or "").strip() == "R"


def summary(lot: list[float], covered: list[float]) -> dict:
    open_area = [a - c for a, c in zip(lot, covered)]
    coverage = [c / a for a, c in zip(lot, covered) if a > 0]
    q = statistics.quantiles(coverage, n=4)
    return {
        "sf_lots": len(lot),
        "share_room_for_adu": sum(o >= OPEN_SQFT for o in open_area) / len(lot),
        "median_lot_sqft": round(statistics.median(lot)),
        "median_open_sqft": round(statistics.median(open_area)),
        "coverage_p25": round(q[0], 3), "coverage_median": round(q[1], 3),
        "coverage_p75": round(q[2], 3),
    }


def from_assessment(df: pl.DataFrame, lot: str, living: str, stories: str) -> dict:
    df = df.with_columns(covered=pl.col(living) / pl.col(stories).fill_null(1).clip(1, None))
    df = df.filter((pl.col(lot) > 0) & pl.col("covered").is_not_null())
    return summary(df[lot].to_list(), df["covered"].to_list())


def suburb(county: str) -> tuple[dict, dict | None]:
    rows = lots.measure(county)
    sf = [r for r in rows if single_family(r, county)]
    result = summary([r["area"] for r in sf], [r["footprint"] for r in sf])
    result["shared_footprints"] = sum(r["shared"] for r in sf) / len(sf)
    check = None
    if county == "montgomery":
        recorded = [r for r in rows if (r["props"].get("CLASS") or "").strip() == "R"
                    and str(r["props"].get("LIV_UNITS") or "").strip() == "1"]
        rule_ids = {id(r) for r in sf}
        rec_ids = {id(r) for r in recorded}
        with_sfla = [r for r in recorded if id(r) in rule_ids and (r["props"].get("SFLA") or 0) > 0]

        def stories(r):
            try:
                return max(float(r["props"].get("STORIES") or 1), 1.0)
            except ValueError:
                return 1.0
        check = {
            "recorded_one_unit_lots": len(recorded),
            "rule_lots": len(sf),
            "rule_finds_recorded": len(rule_ids & rec_ids) / len(rec_ids),
            "rule_lots_recorded": len(rule_ids & rec_ids) / len(rule_ids),
            "share_room_footprints": sum(r["area"] - r["footprint"] >= OPEN_SQFT for r in with_sfla) / len(with_sfla),
            "share_room_living_area_proxy": sum(
                r["area"] - r["props"]["SFLA"] / stories(r) >= OPEN_SQFT for r in with_sfla) / len(with_sfla),
            "lots_compared": len(with_sfla),
        }
    return result, check


# Places whose ADU uptake rates the model borrows, compared with Pennsylvania on the
# housing traits that decide whether an owner can and will add a unit.
PLACES = {"0400000US42": "Pennsylvania", "0400000US25": "Massachusetts",
          "0400000US23": "Maine", "0500000US24031": "Montgomery County, Maryland"}


def comparison_places() -> dict:
    def table(name: str) -> dict:
        path = pa_data.RAW / "acs5_2024" / f"acsdt5y2024-{name}.dat"
        df = pl.read_csv(path, separator="|", infer_schema=False).filter(
            pl.col("GEO_ID").is_in(list(PLACES)))
        return {r["GEO_ID"]: r for r in df.iter_rows(named=True)}
    structure, built, rent, value = (table(t) for t in ("b25024", "b25034", "b25064", "b25077"))
    out = {}
    for geo, name in PLACES.items():
        s, b = structure[geo], built[geo]
        n = lambda r, k: float(r[k])
        sf = n(s, "B25024_E002") + n(s, "B25024_E003")
        out[name] = {
            "detached_share_of_homes": n(s, "B25024_E002") / n(s, "B25024_E001"),
            "attached_share_of_sf": n(s, "B25024_E003") / sf,
            "built_before_1980": sum(n(b, f"B25034_E{i:03d}") for i in range(7, 12)) / n(b, "B25034_E001"),
            "median_gross_rent": n(rent[geo], "B25064_E001"),
            "median_home_value": n(value[geo], "B25077_E001"),
        }
    return out


def build() -> dict:
    counties = {}
    check = None
    for fips, county in lots.SUBURBS.items():
        counties[fips], c = suburb(county)
        counties[fips]["method"] = "parcel polygons and building footprints"
        check = c or check
    phl = parcels_data.phl_sf()
    counties["42101"] = from_assessment(phl, "total_area", "total_livable_area", "number_stories")
    counties["42101"]["method"] = "assessment lot area and living area / stories"
    alle = parcels_data.alle_assess().filter(pl.col("USECODE") == "010")
    counties["42003"] = from_assessment(alle, "LOTAREA", "FINISHEDLIVINGAREA", "STORIES")
    counties["42003"]["method"] = "assessment lot area and living area / stories"
    # Counties without parcel data: a line through the measured counties, share with room
    # against the share of single family homes that are attached (ACS).
    acs = {r["fips"]: r for r in pa_data.acs_county().iter_rows(named=True)}
    for fips, c in counties.items():
        r = acs[fips]
        c["attached_share"] = r["sf_attached"] / (r["sf_attached"] + r["sf_detached"])
    xs = [c["attached_share"] for c in counties.values()]
    ys = [c["share_room_for_adu"] for c in counties.values()]
    fit = statistics.linear_regression(xs, ys)
    residuals = [y - (fit.intercept + fit.slope * x) for x, y in zip(xs, ys)]
    return {
        "rule": {"open_sqft": OPEN_SQFT, "house_sqft": [MIN_HOUSE, MAX_HOUSE], "max_lot_sqft": MAX_LOT},
        "counties": dict(sorted(counties.items())),
        "fit": {"intercept": fit.intercept, "slope": fit.slope,
                "max_abs_residual": max(abs(e) for e in residuals),
                "x": "attached share of single family homes (ACS B25024)",
                "y": "share of single family lots with room for an ADU"},
        "montgomery_check": check,
        "comparison_places": comparison_places(),
    }


if __name__ == "__main__":
    data = build()
    OUTPUT.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    for fips, c in data["counties"].items():
        print(f"{fips} {c['sf_lots']:>8,} lots  room {c['share_room_for_adu']:.1%}  "
              f"median lot {c['median_lot_sqft']:,}  coverage {c['coverage_median']:.0%}")
    f = data["fit"]
    print(f"fit: room = {f['intercept']:.3f} + {f['slope']:.3f} x attached share "
          f"(max residual {f['max_abs_residual']:.3f})")
    print(json.dumps(data["montgomery_check"], indent=2))
