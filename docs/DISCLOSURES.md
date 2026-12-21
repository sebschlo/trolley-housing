# Disclosures

## AI-assisted development

We used AI assistants throughout this project, mostly GitHub Copilot, ChatGPT (including OpenAI Codex) and Claude. The team made the modeling decisions, checked the results, and is responsible for all submitted code, numbers and text. No AI model or hosted AI service runs inside the tool.

## Runtime and public sources

The web app uses native browser HTML, CSS, and JavaScript. The story and dashboard load the bundled county and map data from the same host. The model downloads the public inputs described in [Data provenance](DATA_PROVENANCE.md). No credentials or hosted AI services are required.

## Dependencies and license review

The model and test dependencies are pinned in [model/uv.lock](../model/uv.lock). The [CycloneDX inventory](dependencies.cdx.json) is generated from that lockfile:

```sh
uv export --locked --project model --format cyclonedx1.5 --output-file docs/dependencies.cdx.json
```

| Component | Role | Review status |
| --- | --- | --- |
| Browser app | Static tool and story | Native web APIs and no package-manager dependencies |
| Model and tests | Data build and validation | Uses [MIT-licensed PyShp](https://pypi.org/project/pyshp/3.1.11/) to read county attributes. Uses openpyxl for the FHFA workbook and Polars and Python’s math library for county tables and feasibility calculations. The lockfile and inventory exclude NumPy, pandas, PyArrow, and the former GeoPandas chain including `certifi`. |
| GitHub Actions | CI and security scanning | actions/checkout, actions/setup-python and github/codeql-action, all MIT-licensed. They run in CI only and are not part of the tool. |
| Published datasets | Public inputs | Retain each publisher’s terms and attribution. |

See the [official dependency rules](https://housingchallenge.turnout.rocks/rules.html). GitHub’s SPDX SBOM for this repository, exported December 21, 2026, is in [sbom.spdx.json](sbom.spdx.json). Its 11 Python packages and versions match the [local inventory](dependencies.cdx.json) exactly, and every license is permissive (MIT, BSD-2-Clause, BSD-3-Clause, Apache-2.0, 0BSD, Python-2.0), so no exceptions are needed.

## Data and code attribution

The app displays a versioned derivative of Census cartographic boundaries. No external application source code was intentionally copied. Project code uses [Apache-2.0](../LICENSE). See [NOTICE](../NOTICE) and [Data provenance](DATA_PROVENANCE.md) for attribution.
