# Data

The browser-ready results are checked in under [app/](../app/). Raw source files are downloaded to the ignored `data/raw/` directory. The [versioned map geography](reference/dashboard-geography.json) is a rebuild input derived from the Census county archive.

To download the public inputs from the repository root:

```sh
uv run --locked --project model python model/scripts/fetch_data.py
```

The fetcher skips existing files and records the URL, byte size, checksum, and access time in `data/raw/fetch_log.json`. See the [source manifest](../model/sources.toml) and [data provenance](../docs/DATA_PROVENANCE.md) for dataset details and reuse terms.
