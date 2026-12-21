# Missing Units

**Missing Units** is a Pennsylvania housing policy explorer by **Trolley Housing** (Sebastian Schloesser and Hao Lee). It shows how three alternative reforms could affect housing permits across 67 counties from 2027 to 2031.

**Live dashboard:** [sebschlo.github.io/trolley-housing](https://sebschlo.github.io/trolley-housing/)

## Run the dashboard

From the repository root, with Python 3.12 or newer installed:

```sh
python -m http.server 8000 --bind 127.0.0.1 --directory app
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000/) and select **Dashboard**. The story, map, and charts use the checked-in data bundle and run offline after checkout.

- Choose an ADU, missing-middle, or development-fee reform and a **Low**, **Central**, or **High** estimate. The sidebar shows the active assumption.
- Explore the default **3D** map or switch to **2D**. Click a county to see its results, or open **Statistics** to compare counties. Middle-drag orbits the 3D map. The map’s **% of stock** measure divides modeled additions by existing housing units.
- Open **Methodology** or **Data sources** for the assumptions and provenance. **Export CSV** downloads the county results for the active scenario and range.

## Rebuild and test

Install Python 3.12 or newer and [uv](https://docs.astral.sh/uv/getting-started/installation/). Run these commands from the repository root:

```sh
uv sync --locked --project model
uv run --locked --project model python model/scripts/fetch_data.py
uv run --locked --project model python model/scripts/build_dashboard.py
uv run --locked --project model pytest model/tests
```

The fetch command downloads public data to the ignored `data/raw/` directory. The build regenerates the two JSON files in `app/`. The tests use the checked-in bundle and can run before downloading the raw data.

## Statewide results

The baseline projects the 2022–2025 annual permit average across five years: **129,989 permitted units**, or about **106,600 net homes** at 0.82 net homes per permit. Every result is a net change in the housing stock, and each reform is modeled separately against that baseline.

| Net homes added, 2027–2031 | Low | Central | High |
| --- | ---: | ---: | ---: |
| ADU legalization | 2,454 | 9,809 | 24,528 |
| Missing-middle housing | 7,658 | 17,852 | 30,605 |
| 50% cut to Pennsylvania development fees | 219 | 531 | 2,352 |

The fee row halves an itemized Pennsylvania fee ($4,900 to $14,300 per home). At the competition's $50,000 benchmark the same cut gives 2,238, 3,732 and 8,209.

These are sensitivity scenarios, not forecasts. They illustrate how the assumptions affect results. See [Model and assumptions](docs/MODEL_AND_ASSUMPTIONS.md) and the [policy scenario comparison](docs/POLICY_SCENARIO_COMPARISON.md) for interpretation and limits.

## AI disclosure

We used AI assistants throughout this project, mostly GitHub Copilot, ChatGPT (including OpenAI Codex) and Claude. The team made the modeling decisions, checked the results, and is responsible for all submitted code, numbers and text. No AI model or hosted AI service runs inside the tool. See [Disclosures](docs/DISCLOSURES.md).

## Repository guide

| Location | Contents |
| --- | --- |
| [app/](app/) | Static story, dashboard, methodology, data sources, and browser-ready data |
| [model/](model/) | Data acquisition, model, bundle builder, and automated tests |
| [docs/](docs/) | [Data provenance](docs/DATA_PROVENANCE.md), [disclosures](docs/DISCLOSURES.md), and submission materials |

Project code is [Apache-2.0](LICENSE). Public data retain their [source terms](docs/DATA_PROVENANCE.md). See [NOTICE](NOTICE) for attribution.
