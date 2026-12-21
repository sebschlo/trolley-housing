"""Results by county type in the dashboard bundle add up to the statewide totals."""

import json
from pathlib import Path

BUNDLE = Path(__file__).resolve().parents[2] / "app" / "dashboard-data.json"


def test_county_type_totals_add_up_to_the_state():
    data = json.loads(BUNDLE.read_text(encoding="utf-8"))
    types = data["meta"]["byCountyType"]["types"]
    assert sum(t["counties"] for t in types.values()) == 67
    for key in ("baseline", "adu", "middle", "fees", "middleLow", "middleHigh"):
        assert sum(t[key] for t in types.values()) == sum(r[key] for r in data["records"])


def test_every_county_has_a_type():
    data = json.loads(BUNDLE.read_text(encoding="utf-8"))
    names = set(data["meta"]["byCountyType"]["types"])
    assert {r["countyType"] for r in data["records"]} == names
