"""Verify the shipped browser entry point and data without raw downloads."""

import json
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

REPO = Path(__file__).resolve().parents[2]
APP = REPO / "app"


class AssetLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths = []

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "script" and attrs.get("type") == "module":
            self.paths.append(attrs["src"])
        if tag == "link" and attrs.get("rel") == "stylesheet":
            self.paths.append(attrs["href"])


def test_dashboard_entry_point_resolves_to_local_assets():
    parser = AssetLinks()
    parser.feed((APP / "index.html").read_text(encoding="utf-8"))
    assert {urlsplit(asset).path for asset in parser.paths} == {"app.js", "styles.css"}
    for asset in parser.paths:
        assert not urlsplit(asset).netloc
        assert (APP / urlsplit(asset).path).is_file()
    assert (APP / "dashboard-map.js").is_file()


def test_dashboard_data_covers_all_counties_and_ranges():
    data = json.loads((APP / "dashboard-data.json").read_text(encoding="utf-8"))
    basemap = json.loads((APP / "dashboard-basemap.json").read_text(encoding="utf-8"))
    rows = data["records"]
    county_ids = {row["id"] for row in rows}
    features = data["countyBoundaries"]["features"]
    assert data["schemaVersion"] == 1
    assert len(rows) == len(county_ids) == len(features) == 67
    assert county_ids == {feature["id"] for feature in features}
    assert basemap and all(basemap)
    for row in rows:
        assert row["baseline"] >= 0 and row["housingUnits"] > 0
        for scenario in ("adu", "middle", "fees"):
            assert 0 <= row[f"{scenario}Low"] <= row[scenario] <= row[f"{scenario}High"]


def test_dashboard_geography_matches_reference():
    snapshot = json.loads((REPO / "data/reference/dashboard-geography.json").read_text(encoding="utf-8"))
    data = json.loads((APP / "dashboard-data.json").read_text(encoding="utf-8"))
    basemap = json.loads((APP / "dashboard-basemap.json").read_text(encoding="utf-8"))
    assert data["countyBoundaries"] == snapshot["countyBoundaries"]
    assert basemap == snapshot["basemap"]
