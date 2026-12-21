"""The walkthrough's browser formulas must agree with the Python model."""

import json
import shutil
import subprocess
from pathlib import Path

import polars as pl
import pytest

import feasibility_data

APP = Path(__file__).resolve().parents[2] / "app"
DATA = json.loads((APP / "dashboard-data.json").read_text(encoding="utf-8"))

SCRIPT = """
import {readFileSync} from 'node:fs';
const model = await import(process.argv[1]);
const data = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const {values, feasibilityLedger} = data.meta.assumptions;
const {countyInputs, buildingTypes} = data.meta.walkthrough;
const p = Object.fromEntries(Object.entries(feasibilityLedger).map(([k, e]) => [k, e.value]));
p.fee_per_unit = values.development_fee_per_unit;
const exact = data.records.map(r => ({...r, ...data.meta.walkthrough.scenarioInputs[r.id]}));
const ranges = {adu: ['aduRange', model.aduAdditional], middle: ['missingMiddleRange', model.middleAdditional],
  fees: ['feesRange', model.feesAdditional]};
console.log(JSON.stringify({
  totals: Object.fromEntries(Object.entries(ranges).map(([key, [range, formula]]) => [key,
    [data.meta.assumptions[range].low, values, data.meta.assumptions[range].high]
      .map(a => model.statewide(exact, formula, a))])),
  margins: data.records.flatMap(r => Object.entries(buildingTypes).map(([name, type]) =>
    ({id: r.id, name, margin: model.proforma({...r, ...countyInputs[r.id]}, name, type, p).margin})))
}));
"""


@pytest.fixture(scope="module")
def browser():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is not installed")
    out = subprocess.run(
        [node, "--input-type=module", "-e", SCRIPT, (APP / "walkthrough-model.js").as_uri(),
         str(APP / "dashboard-data.json")],
        check=True, capture_output=True, text=True).stdout
    return json.loads(out)


def test_scenario_totals_match_published_low_central_high(browser):
    for key in ("adu", "middle", "fees"):
        published = [sum(r[f"{key}{bound}"] for r in DATA["records"]) for bound in ("Low", "", "High")]
        assert browser["totals"][key] == published, key


def test_proforma_matches_python(browser):
    inputs = pl.DataFrame([
        {"fips": r["id"], "name": r["name"], "population": r["population"],
         "median_home_value": r["medianHomeValue"],
         "median_gross_rent": DATA["meta"]["walkthrough"]["countyInputs"][r["id"]]["medianGrossRent"],
         # With no shrinkage and one permit, the index used is exactly the bundled one.
         "raw_cost_index": DATA["meta"]["walkthrough"]["countyInputs"][r["id"]]["costIndex"],
         "u1_units": 1, "sf_permits_per_1k": 0.0, "permits_per_1k": 0.0}
        for r in DATA["records"]])
    rows = feasibility_data.proforma(inputs, feasibility_data.DEFAULTS | {"index_shrink_units": 0})
    expected = {(r["fips"], r["typology"]): r["margin"] for r in rows.iter_rows(named=True)}
    assert len(browser["margins"]) == len(expected)
    for result in browser["margins"]:
        assert result["margin"] == pytest.approx(expected[result["id"], result["name"]], abs=1e-9)
