"""Check workbook parsing and the log-normal feasibility calculation."""

import sys
from math import log
from pathlib import Path
from statistics import NormalDist

import polars as pl
import pytest
from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import feasibility_data
import pa_data


def test_fhfa_loader_handles_county_codes_and_suppressed_values(tmp_path, monkeypatch):
    directory = tmp_path / "fhfa_hpi_county"
    directory.mkdir()
    workbook = Workbook()
    sheet = workbook.active
    for _ in range(5):
        sheet.append(["FHFA preamble"])
    sheet.append(["State", "FIPS code", "Year", "Annual Change (%)", "HPI with 2000 base"])
    sheet.append(["PA", "42003", 2024, ".", 123.5])
    sheet.append(["PA", "42001", 2019, -2.5, "."])
    sheet.append(["NY", "36001", 2024, 0, 100.0])
    workbook.save(directory / "hpi_at_county.xlsx")
    workbook.close()
    monkeypatch.setattr(pa_data, "RAW", tmp_path)

    assert pa_data.fhfa_hpi().rows() == [
        ("42001", 2019, -2.5, None),
        ("42003", 2024, None, 123.5),
    ]


def test_proforma_keeps_log_normal_viability_share():
    inputs = pl.DataFrame({
        "fips": ["42001"],
        "name": ["Adams"],
        "population": [100_000],
        "median_home_value": [300_000.0],
        "median_gross_rent": [1_200.0],
        "raw_cost_index": [1.0],
        "u1_units": [500],
        "sf_permits_per_1k": [2.0],
        "permits_per_1k": [3.0],
    })
    params = feasibility_data.DEFAULTS
    spread = NormalDist(sigma=params["value_sigma"])
    proforma = feasibility_data.proforma(inputs, params)

    for row in proforma.iter_rows(named=True):
        expected = spread.cdf(log(row["value"] / (row["total_cost"] * (1 + params["profit"]))))
        assert row["share_sites_viable"] == pytest.approx(expected, abs=1e-14)
