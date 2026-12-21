# Missing Units web app

This directory is the static publishing root. It contains the Pennsylvania housing story, a county dashboard, and the Methodology and Data sources pages. The browser uses HTML, CSS, JavaScript, and two bundled JSON files.

From the repository root:

```sh
python -m http.server 8000 --bind 127.0.0.1 --directory app
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000/). For a static host, publish the contents of this directory at the chosen URL. Assets are referenced relative to the page.

The Methodology page opens on a walkthrough of how the model was built (`walkthrough.js`). Its sliders recompute in the browser with the formulas in `walkthrough-model.js`, which a test checks against the Python model; they do not change the dashboard.

The [model build](../model/README.md) regenerates `dashboard-data.json` and `dashboard-basemap.json`. The first contains model results, assumptions, permit history, and county boundaries. The second contains surrounding state outlines.

The map can display unit counts or additions as a share of existing housing stock. The Statistics panel separately offers additions as a share of baseline permits. The CSV records each county’s baseline, central additions by reform, and results for the active scenario and estimate range.
