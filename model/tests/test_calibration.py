"""Calibration files are reproducible from the raw public data.

The model's values are checked against these files in test_assumptions.py
(`derived_from`). Here, when the raw files on disk are the ones each file was
built from (same sha256), the script must rebuild its file exactly. In CI the
raw data are absent and these tests skip.
"""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import pytest

RAW = ROOT.parent / "data" / "raw"


def committed(name: str) -> dict:
    return json.loads((ROOT / "calibration" / name).read_text(encoding="utf-8"))


def _sha(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def _raw_matches(hashes: dict[str, str]) -> bool:
    return all(_sha(RAW / name) == sha for name, sha in hashes.items())


PHILLY = committed("philadelphia_missing_middle.json")
BASELINE = committed("baseline_backtest.json")


@pytest.mark.skipif(not _raw_matches({k: v["sha256"] for k, v in PHILLY["raw_files"].items()}),
                    reason="Philadelphia raw files missing or refetched; run fetch_data.py "
                           "and scripts/calibrate_missing_middle.py")
def test_missing_middle_calibration_reproduces():
    import calibrate_missing_middle
    assert calibrate_missing_middle.calibrate() == PHILLY


@pytest.mark.skipif(not _raw_matches(BASELINE["raw_files_sha256"]),
                    reason="permit or census raw files missing or refetched; run fetch_data.py "
                           "and scripts/calibrate_baseline.py")
def test_baseline_calibration_reproduces():
    import calibrate_baseline
    assert calibrate_baseline.calibrate() == BASELINE


def test_every_county_has_a_backtest_band():
    types = BASELINE["backtest"]["county_type"]
    assert len(types) == 67
    assert set(types.values()) == set(BASELINE["backtest"]["by_county_type"])


FEASIBILITY = committed("feasibility_check.json")


def test_sale_premium_matches_assessment_check():
    import feasibility_data
    implied = FEASIBILITY["premium"]["implied_sale_premium_mean"]
    assert feasibility_data.DEFAULTS["sale_premium"] == round(implied, 1)


@pytest.mark.skipif(not _raw_matches(FEASIBILITY["raw_files_sha256"]),
                    reason="raw files missing or refetched; run fetch_data.py and "
                           "scripts/check_feasibility.py")
def test_feasibility_check_reproduces():
    import check_feasibility
    assert check_feasibility.check() == FEASIBILITY
