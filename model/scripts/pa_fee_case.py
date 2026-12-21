"""Itemize what a new single family home pays in Pennsylvania fees, for the fee scenario.

    uv run python scripts/pa_fee_case.py

The challenge benchmark is $50,000 per home. This script adds up published fees for a
1,800 sq ft new home in three cases and writes calibration/pa_fees.json, which
assumptions.toml reads (`pa_fee_per_unit`, low, central and high):

- low: Philadelphia. Permits and the Development Impact Tax, no tapping or impact fees.
- central: a typical township or borough. The same building permits, plus the median
  sewer tapping fee in a county survey.
- high: a township with a transportation impact fee. The same permits, the 90th
  percentile tapping fee, and one peak-hour trip at a recent Act 209 rate.

Permit amounts outside Philadelphia vary by municipality; Philadelphia's building trade
permits stand in for them. Water tapping fees are left out for lack of a survey, so the
central and high cases understate where a separate water authority charges one.
"""

import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "calibration" / "pa_fees.json"

HOME_SQFT = 1800

LI = "https://www.phila.gov/media/20260729134349/PG_012_INF_Summary-of-construction-permit-fees-Eff-1.1.2025-Rev-7.2026.pdf"
ZONING = "https://phila.gov/departments/department-of-records/regulations/fee_schedule2024.pdf"
PWD = "https://www.phila.gov/media/20250812093312/FY-26-and-FY-27-Final-Charges.pdf"
PWD_SEWER = "https://business.phila.gov/media/Sewer-Connection-Process.pdf"
DIT = "https://www.phila.gov/services/payments-assistance-taxes/taxes/business-taxes/business-taxes-by-type/development-impact-tax/"
BERKS = "https://berkspa.gov/getmedia/377c95fd-7cc6-427f-9292-45152ce4dae9/Sewer-Bill-Tapping-Fee-Comparison.pdf"
ACT209 = "https://ecode360.com/11174657"
CPI = "https://www.bls.gov/cpi/tables/supplemental-files/historical-cpi-u-202412.pdf"

ELECTRICAL_COST = 15_000      # assumed electrical contract for an 1,800 sq ft home
FIXTURES = 10                 # assumed plumbing fixtures
DIT_COST_PSF = 94.75          # city's adjusted cost, 1-2 family, construction type VA (wood frame)

PERMITS = [
    ("Building permit, new 1-2 family dwelling", 1328, "flat fee", LI),
    ("Zoning permit, new 1-2 family dwelling", 189, "flat fee (2024 schedule)", ZONING),
    ("Plumbing, new construction", 284 + 25 * (FIXTURES - 7),
     f"$284 for 7 fixtures + $25 each above 7; {FIXTURES} fixtures assumed", LI),
    ("Plumbing, new underground service lines", 253, "flat fee", LI),
    ("Electrical", 25 * ELECTRICAL_COST / 1000,
     f"$25 per $1,000 of electrical cost; ${ELECTRICAL_COST:,} assumed", LI),
    ("Mechanical, ductwork", 189, "minimum fee", LI),
]
PHILADELPHIA_ONLY = [
    ("Water connection, 1-inch ferrule", 265, "PWD Rates and Charges 6.7(b)", PWD),
    ("Sewer connection", 265, "basic connection fee", PWD_SEWER),
    ("Development Impact Tax", 0.01 * HOME_SQFT * DIT_COST_PSF,
     f"1% of {HOME_SQFT:,} sq ft x ${DIT_COST_PSF}/sq ft", DIT),
]

# Berks County sewer tapping fees per home, 2010, for systems with one published figure.
# Left out: Spring Township and Berks-Montgomery Municipal Authority (a fee per service
# area) and the systems that reported none.
BERKS_TAPPING_2010 = {
    "Centerport Borough": 3500, "Centre Township": 5355, "Fleetwood Borough": 6210.48,
    "Hamburg Borough": 3000, "Kutztown Borough": 3676, "Lenhartsville Borough": 2500,
    "Lyons Borough": 2800, "Maxatawny Township": 5000, "Richmond Township": 4200,
    "Shoemakersville Borough": 3181, "Tilden Township": 2000,
    "Antietam Valley Municipal Authority": 4000, "Bern Township": 4034,
    "Cumru Township": 1735.15, "Joint Municipal Authority of Wyomissing Valley": 2020,
    "Leesport Borough": 3000, "Muhlenberg Township": 9040, "Shillington Borough": 2202,
    "Sinking Spring Borough": 2500, "Wyomissing Borough": 0, "Bally Borough": 2600,
    "Boyertown Borough": 2000, "Oley Township": 2518, "Ruscombmanor Township (Pricetown)": 3500,
    "Topton Borough": 6000, "Washington Township": 9700, "Amity Township": 3007,
    "Birdsboro Borough": 1950, "Douglass Township": 3200, "Robeson Township": 2485,
    "Bernville Borough": 3500, "Bethel Township (new residential)": 7500,
    "Tulpehocken Township": 2823.32, "Wernersville Borough": 3500,
}
CPI_2010, CPI_2024 = 218.056, 313.689   # CPI-U annual averages
ACT209_PER_TRIP = 2754                  # Greene Township, Franklin County, 2024 amendment
TRIPS_PER_HOME = 1.0                    # PM peak-hour trips for a single family home


def build() -> dict:
    permits = sum(amount for _, amount, _, _ in PERMITS)
    inflate = CPI_2024 / CPI_2010
    taps = sorted(BERKS_TAPPING_2010.values())
    tap_median = statistics.median(taps) * inflate
    tap_p90 = statistics.quantiles(taps, n=10, method="inclusive")[8] * inflate
    items = lambda rows: [{"item": n, "usd": round(a), "basis": b, "source": s}
                          for n, a, b, s in rows]
    cases = {
        "low": {
            "label": "Philadelphia",
            "items": items(PERMITS + PHILADELPHIA_ONLY),
        },
        "central": {
            "label": "Typical township or borough",
            "items": items(PERMITS) + [
                {"item": "Sewer tapping fee (median of Berks County systems, in 2024 dollars)",
                 "usd": round(tap_median), "basis": f"2010 median x CPI {inflate:.2f}",
                 "source": BERKS}],
        },
        "high": {
            "label": "Township with a transportation impact fee",
            "items": items(PERMITS) + [
                {"item": "Sewer tapping fee (90th percentile of Berks County systems, in 2024 dollars)",
                 "usd": round(tap_p90), "basis": f"2010 90th percentile x CPI {inflate:.2f}",
                 "source": BERKS},
                {"item": "Transportation impact fee (Act 209)",
                 "usd": round(ACT209_PER_TRIP * TRIPS_PER_HOME),
                 "basis": f"${ACT209_PER_TRIP:,} per PM peak-hour trip x {TRIPS_PER_HOME:g} trip",
                 "source": ACT209}],
        },
    }
    for case in cases.values():
        case["total"] = sum(i["usd"] for i in case["items"])
        case["total_rounded"] = round(case["total"], -2)
    return {
        "home_sqft": HOME_SQFT,
        "note": ("Building trade permits are Philadelphia's, used as a stand-in elsewhere. Water "
                 "tapping fees are not included. Tapping fees are a 2010 survey of one county, "
                 "inflated with CPI-U."),
        "cpi": {"2010": CPI_2010, "2024": CPI_2024, "source": CPI},
        "berks_tapping_2010": {"systems": len(taps), "min": min(taps), "max": max(taps),
                               "median": statistics.median(taps)},
        "cases": cases,
    }


if __name__ == "__main__":
    data = build()
    OUTPUT.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    for key, case in data["cases"].items():
        print(f"{key:8} {case['label']:45} ${case['total']:,}")
