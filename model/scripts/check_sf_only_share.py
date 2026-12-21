"""Check the missing middle eligibility assumption against ACS units-in-structure totals.

    uv run python scripts/check_sf_only_share.py

Outside Philadelphia the central case assumes every single family home sits on a lot
limited to one home (missing_middle_eligible_share = 1.0). Pennsylvania has no zoning
inventory, but the ACS asks what type of structure each household lives in. Where 2 to 4
unit buildings are a large share of the stock, more single family homes are likely to sit
in zones that already allow them.

In Philadelphia both sides are measured: 15% of single family parcels are in districts
that allow 2+ homes (parcel zoning), and 2-4 unit buildings hold 14% of homes (ACS). We
use that ratio to turn each county's 2-4 unit share into an implied share of single
family homes on single-family-only lots, and compare the statewide total with what the
assumption implies. This is a consistency check, not a measurement: existing duplexes
can predate zoning, and zoning can allow duplexes where none were built.

Writes calibration/sf_only_check.json.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pa_data  # noqa: E402
from scenario_model import DEFAULTS  # noqa: E402

OUTPUT = ROOT / "calibration" / "sf_only_check.json"
PHILADELPHIA = ROOT / "calibration" / "philadelphia_missing_middle.json"
BACKTEST = ROOT / "calibration" / "baseline_backtest.json"


def build() -> dict:
    acs = pa_data.acs_county()
    types = json.loads(BACKTEST.read_text(encoding="utf-8"))["backtest"]["county_type"]
    measured_sf_only = json.loads(PHILADELPHIA.read_text(encoding="utf-8"))["single_family_only"]["share"]
    phl = DEFAULTS.missing_middle_calibration_fips

    rows = {}
    for r in acs.iter_rows(named=True):
        sf = r["sf_detached"] + r["sf_attached"]
        small = r["u2"] + r["u3_4"]
        rows[r["fips"]] = {"type": types[r["fips"]], "sf_homes": sf, "homes_2_4": small,
                           "all_homes": r["units_in_structure_total"],
                           "share_2_4": small / r["units_in_structure_total"]}
    # Philadelphia: share of single family lots where 2+ homes are legal, per point of
    # 2-4 unit share of the stock.
    ratio = (1 - measured_sf_only) / rows[phl]["share_2_4"]
    for fips, r in rows.items():
        r["implied_sf_only_share"] = max(0.0, min(1.0, 1 - ratio * r["share_2_4"]))

    def total(selected, key):
        return sum(r[key] for r in selected)

    by_type = {}
    for name in sorted({r["type"] for r in rows.values()}):
        sel = [r for r in rows.values() if r["type"] == name]
        sf = total(sel, "sf_homes")
        by_type[name] = {
            "counties": len(sel),
            "share_sf": sf / total(sel, "all_homes"),
            "share_2_4": total(sel, "homes_2_4") / total(sel, "all_homes"),
            "implied_sf_only_share": sum(r["sf_homes"] * r["implied_sf_only_share"] for r in sel) / sf,
        }
    outside = [r for f, r in rows.items() if f != phl]
    assumed = total(outside, "sf_homes") * DEFAULTS.missing_middle_eligible_share
    implied = sum(r["sf_homes"] * r["implied_sf_only_share"] for r in outside)
    return {
        "method": ("implied single-family-only share = 1 - k x (homes in 2-4 unit buildings / "
                   "all homes), with k set so Philadelphia's ACS share reproduces its parcel-"
                   "measured share of single family lots in single-family-only districts"),
        "philadelphia": {"measured_sf_only_share": measured_sf_only,
                         "share_2_4": rows[phl]["share_2_4"], "k": ratio},
        "outside_philadelphia": {
            "sf_homes": total(outside, "sf_homes"),
            "assumed_eligible_homes": assumed,
            "implied_eligible_homes": implied,
            "implied_share": implied / total(outside, "sf_homes"),
        },
        "by_county_type": by_type,
        "counties": dict(sorted(rows.items())),
    }


if __name__ == "__main__":
    data = build()
    OUTPUT.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    o = data["outside_philadelphia"]
    print(f"k = {data['philadelphia']['k']:.2f}; outside Philadelphia the ACS implies "
          f"{o['implied_share']:.1%} of {o['sf_homes']:,.0f} single family homes on "
          f"single-family-only lots (assumed {DEFAULTS.missing_middle_eligible_share:.0%})")
    for name, t in data["by_county_type"].items():
        print(f"  {name:15} 2-4 share {t['share_2_4']:.1%}  implied {t['implied_sf_only_share']:.1%}")
