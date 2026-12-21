"""The missing middle benchmark file is internally consistent."""

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BENCH = json.loads((ROOT / "calibration" / "missing_middle_benchmarks.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("place", BENCH["places"], ids=lambda p: p["place"])
def test_rates_follow_from_counts_and_homes(place):
    rate = place["sites"] / place["years"] / place["single_family_homes"] * 1000
    assert place["sites_per_1k_per_year"] == pytest.approx(rate, abs=1e-3)
    assert place["gross_units_per_1k_per_year"] == pytest.approx(rate * place["units_per_site"], abs=1e-3)
    assert place["source_url"].startswith("https://")


def test_model_rate_matches_the_model():
    from sys import path
    path.insert(0, str(ROOT))
    from scenario_model import DEFAULTS
    assert BENCH["model"]["effect_per_1k_per_year"] == DEFAULTS.missing_middle_effect_per_1k_per_year
