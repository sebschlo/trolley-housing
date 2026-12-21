import json
import re
import sys
from dataclasses import fields
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import pytest

from scenario_model import DEFAULTS, LEDGER, Assumptions, range_assumptions

REQUIRED = {"label", "value", "unit", "kind", "scenarios", "source", "note", "adapt"}
KINDS = {"spec", "evidence", "judgment"}
SCENARIOS = {"baseline", "adu", "missing_middle", "fees"}
# Code that reads Assumptions fields; every ledger entry must appear in at least one.
READERS = [ROOT / "scenario_model.py", ROOT / "scripts" / "build_dashboard.py"]


def lookup(ref: str):
    path, _, dotted = ref.partition("#")
    value = json.loads((ROOT / path).read_text(encoding="utf-8"))
    for key in dotted.split("."):
        value = value[key]
    return value


def test_ledger_and_model_have_the_same_inputs():
    assert set(LEDGER) == {f.name for f in fields(Assumptions)}


@pytest.mark.parametrize("name", sorted(LEDGER))
def test_every_entry_is_complete_and_sourced(name):
    p = LEDGER[name]
    assert REQUIRED <= set(p), REQUIRED - set(p)
    assert p["kind"] in KINDS
    assert set(p["scenarios"]) <= SCENARIOS
    assert p["source"].strip() and p["note"].strip() and p["adapt"].strip()
    assert "placeholder" not in p["source"].lower()


@pytest.mark.parametrize("name", sorted(LEDGER))
def test_ranges_are_ordered_and_only_where_they_are_used(name):
    p = LEDGER[name]
    if "low" in p or "high" in p:
        assert "range_for" in p, "a range nobody uses"
        assert p["low"] <= p["value"] <= p["high"]
    if "range_for" in p:
        assert p["range_for"] in p["scenarios"]


@pytest.mark.parametrize("name", sorted(LEDGER))
def test_every_entry_is_read_by_the_model(name):
    code = "\n".join(path.read_text(encoding="utf-8") for path in READERS)
    uses = re.findall(rf"\.{name}\b", code)
    assert uses, f"{name} is never read"


@pytest.mark.parametrize("name", sorted(n for n, p in LEDGER.items() if "derived_from" in p))
def test_derived_values_match_their_source_file(name):
    p = LEDGER[name]
    assert p["value"] == round(lookup(p["derived_from"]), p["digits"])
    if "low_derived_from" in p:
        assert p["low"] == round(lookup(p["low_derived_from"]), p["digits"])
    if "high_derived_from" in p:
        assert p["high"] == round(lookup(p["high_derived_from"]), p["digits"])


def test_model_defaults_are_the_ledger_values():
    for name, p in LEDGER.items():
        assert getattr(DEFAULTS, name) == p["value"]


def test_missing_middle_low_uses_every_missing_middle_range():
    low = range_assumptions("missing_middle", "low")
    assert low.missing_middle_eligible_share == LEDGER["missing_middle_eligible_share"]["low"]
    assert low.missing_middle_effect_per_1k_per_year == 1.3


def test_range_moves_only_the_inputs_marked_for_it():
    low = range_assumptions("fees", "low")
    changed = {f.name for f in fields(Assumptions) if getattr(low, f.name) != getattr(DEFAULTS, f.name)}
    assert changed == {"fee_supply_elasticity", "pa_fee_per_unit"}


def test_generated_assumptions_doc_is_up_to_date():
    import build_assumptions_doc
    committed = build_assumptions_doc.OUTPUT.read_text(encoding="utf-8")
    assert committed == build_assumptions_doc.render(), (
        "run: uv run python scripts/build_assumptions_doc.py")


# --- Feasibility calculation inputs --------------------------------------------

from scenario_model import FEASIBILITY_LEDGER  # noqa: E402

FEASIBILITY_REQUIRED = {"label", "value", "unit", "kind", "source", "note", "adapt"}


@pytest.mark.parametrize("name", sorted(FEASIBILITY_LEDGER))
def test_every_feasibility_entry_is_complete_and_sourced(name):
    p = FEASIBILITY_LEDGER[name]
    assert FEASIBILITY_REQUIRED <= set(p), FEASIBILITY_REQUIRED - set(p)
    assert p["kind"] in KINDS
    assert p["source"].strip() and p["note"].strip()
    if "low" in p or "high" in p:
        assert p["low"] <= p["value"] <= p["high"]


@pytest.mark.parametrize("name", sorted(FEASIBILITY_LEDGER))
def test_every_feasibility_entry_is_read_by_the_pro_forma(name):
    code = (ROOT / "feasibility_data.py").read_text(encoding="utf-8")
    assert f'p["{name}"]' in code, f"{name} is never read"


@pytest.mark.parametrize("name", sorted(n for n, p in FEASIBILITY_LEDGER.items()
                                        if "derived_from" in p))
def test_derived_feasibility_values_match_their_source_file(name):
    p = FEASIBILITY_LEDGER[name]
    assert p["value"] == round(lookup(p["derived_from"]), p["digits"])


def test_pro_forma_defaults_come_from_the_ledger_and_the_fee_scenario():
    import feasibility_data
    for name, p in FEASIBILITY_LEDGER.items():
        assert feasibility_data.DEFAULTS[name] == p["value"]
    assert feasibility_data.DEFAULTS["fee_per_unit"] == DEFAULTS.development_fee_per_unit
    assert feasibility_data.DEFAULTS["fee_cut"] == DEFAULTS.development_fee_reduction
