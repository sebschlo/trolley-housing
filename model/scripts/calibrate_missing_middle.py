"""Recompute the Philadelphia missing middle calibration from raw city records.

Run after `fetch_data.py` (which fetches sources.d/parcels.toml):
    uv run python scripts/calibrate_missing_middle.py

Writes calibration/philadelphia_missing_middle.json: counts and rates for single
family parcels in RM-1 (2+ homes legal) and RSA-5 (single family only) for two
permit windows. Only district-level aggregates are written; the raw extracts
contain no owner names or mailing addresses.

tests/test_calibration.py checks that the model's constants match this file,
and, when the raw data are present, that this script reproduces it.
"""

import json
import sys
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import parcels_data  # noqa: E402

OUTPUT = ROOT / "calibration" / "philadelphia_missing_middle.json"
LEGAL, CONTROL = "RM1", "RSA5"
WINDOWS = {"recent": (2019, 2025), "earlier": (2010, 2018)}
RAW_FILES = ["parcels_phl_opa/opa_properties.csv", "parcels_phl_permits/permits.csv"]


def _district(rates: pl.DataFrame, zone: str) -> dict:
    row = rates.filter(pl.col("zoning") == zone).row(0, named=True)
    return {
        "single_family_parcels": int(row["stock"]),
        "conversions": int(row["conversions"]),
        "net_added_homes": int(row["net_units"]),
        "per_1k_per_year": round(row["rate_per_1000"], 4),
    }


def _provenance() -> dict:
    """Source URL, sha256 and access time of each raw file, from the fetch log."""
    log = json.loads((parcels_data.RAW / "fetch_log.json").read_text(encoding="utf-8"))
    return {name: {k: log[name][k] for k in ("sha256", "accessed")}
            for name in RAW_FILES if name in log}


def calibrate() -> dict:
    windows = {}
    for label, (first, last) in WINDOWS.items():
        rates = parcels_data.phl_conversion_rates(first, last)
        legal, control = _district(rates, LEGAL), _district(rates, CONTROL)
        windows[label] = {
            "years": [first, last],
            "legal_RM1": legal,
            "control_RSA5": control,
            # Reform effect: the conversion rate where 2+ homes are legal, minus the
            # rate that already happens by variance where they are not.
            "effect_per_1k_per_year": round(legal["per_1k_per_year"] - control["per_1k_per_year"], 4),
        }
    recent = windows["recent"]["legal_RM1"]
    sf = parcels_data.phl_sf().filter(pl.col("max_units").is_not_null())
    single_only = sf.filter(pl.col("max_units") == 1).height
    return {
        "description": ("Philadelphia single family parcels converted to 2-6 homes, by zoning "
                        "district. Rates are conversions per 1,000 single family parcels a year; "
                        "the parcel count includes parcels that converted in the window."),
        "method": "model/parcels_data.py: phl_conversion_rates",
        "windows": windows,
        "net_homes_per_conversion": round(recent["net_added_homes"] / recent["conversions"], 4),
        # Share of single family parcels (in a residential or mixed-use district) whose
        # district allows only one home: the lots the reform would newly open.
        "single_family_only": {"parcels": single_only, "of_single_family_parcels": sf.height,
                               "share": round(single_only / sf.height, 4)},
        "raw_files": _provenance(),
    }


def write(result: dict) -> None:
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    result = calibrate()
    write(result)
    for label, w in result["windows"].items():
        print(f"{label} {w['years']}: RM-1 {w['legal_RM1']['per_1k_per_year']:.2f}, "
              f"RSA-5 {w['control_RSA5']['per_1k_per_year']:.2f}, "
              f"effect {w['effect_per_1k_per_year']:.2f} per 1,000 a year")
    print(f"net homes per conversion {result['net_homes_per_conversion']:.2f}")
    print(f"Wrote {OUTPUT.relative_to(ROOT)}")
