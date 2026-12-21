# Data pipeline and model

Run the following commands from the repository root with [uv](https://docs.astral.sh/uv/getting-started/installation/) and Python 3.12 or newer:

```sh
uv sync --locked --project model
uv run --locked --project model python model/scripts/fetch_data.py
uv run --locked --project model python model/scripts/build_dashboard.py
uv run --locked --project model pytest model/tests
```

`sources.toml` and `sources.d/` define the public inputs. `pa_data.py` reads county data. `feasibility_data.py` estimates how county development economics differ. `scenario_model.py` defines the assumptions and scenario calculations. The builder writes the browser bundle to [app/](../app/) using the [versioned map geography](../data/reference/dashboard-geography.json). The tests cover the model and verify the dashboard assets, all 67 counties, the scenario ranges, and the map geometry.

`assumptions.toml` lists every model value with its range, kind and source: the scenario inputs and, in its `feasibility` table, the county pro forma inputs that `feasibility_data.py` reads. `scenario_model.py` reads its values only from it, `scripts/build_assumptions_doc.py` generates [docs/ASSUMPTIONS.md](../docs/ASSUMPTIONS.md) from it, and `tests/test_assumptions.py` checks that each value is sourced, used and, where derived, matches its calculation.

`scripts/calibrate_missing_middle.py` recomputes the Philadelphia missing middle rates from city parcel and permit records (`parcels_data.py`, `sources.d/parcels.toml`; owner names are never downloaded) into `calibration/philadelphia_missing_middle.json`. The model's values are tested against that file, and the script is tested to reproduce it whenever the raw files match its recorded checksums.

`scripts/calibrate_baseline.py` back-tests the baseline method against every past five-year window and measures net homes per permit from decennial counts (`baseline_backtest_data.py`, `sources.d/baseline_backtest.toml`), writing `calibration/baseline_backtest.json`.

`scripts/check_feasibility.py` checks the feasibility pro forma against Pennsylvania data, the new-home premium from Philadelphia and Allegheny assessments and the county ranking against actual permits, writing `calibration/feasibility_check.json`.

`uncertainty.py` draws every input that has a range in `assumptions.toml` together (1,000 draws, fixed seed) and ranks inputs by how much each moves the statewide results; the builder writes both to `meta.uncertainty` in the dashboard data.

`scripts/benchmark_missing_middle.py` compares the missing middle rate with published post-reform counts in Minneapolis and Portland, writing `calibration/missing_middle_benchmarks.json`.

`scripts/archive_raw.py` bundles the exact raw downloads (checked against their recorded checksums) for archiving, and restores them; see [Data provenance](../docs/DATA_PROVENANCE.md).

For details, see [Model and assumptions](../docs/MODEL_AND_ASSUMPTIONS.md), [Data provenance](../docs/DATA_PROVENANCE.md), and [Disclosures](../docs/DISCLOSURES.md).
