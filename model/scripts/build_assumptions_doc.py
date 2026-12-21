"""Write docs/ASSUMPTIONS.md from model/assumptions.toml.

    uv run python scripts/build_assumptions_doc.py

tests/test_assumptions.py fails if the committed page is out of date.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scenario_model import FEASIBILITY_LEDGER, LEDGER  # noqa: E402

OUTPUT = ROOT.parent / "docs" / "ASSUMPTIONS.md"
SCENARIOS = [("baseline", "Baseline"), ("adu", "ADUs"), ("missing_middle", "Missing middle"),
             ("fees", "Fee cut")]


def fmt(value, unit: str) -> str:
    if isinstance(value, str):
        return value
    if unit == "share":
        pct = 100 * value
        return f"{pct:.2f}%" if pct < 1 else f"{pct:g}%"
    if unit == "usd":
        return f"${value:,.0f}"
    if unit == "year" or isinstance(value, bool):
        return str(value).lower() if isinstance(value, bool) else str(value)
    return f"{value:,g}"


def cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _row(name: str, p: dict) -> str:
    unit = p["unit"]
    low = fmt(p["low"], unit) if "low" in p else ""
    high = fmt(p["high"], unit) if "high" in p else ""
    kind = p["kind"] + (" · drives range" if "range_for" in p else "")
    source = cell(p["source"])
    if "source_url" in p:
        source = f"[{source}]({p['source_url']})"
    if "derived_from" in p:
        path, _, field = p["derived_from"].partition("#")
        source += f" — computed in [`{path}`](../model/{path}) (`{field}`)"
    label = f"{cell(p['label'])}<br>`{name}`"
    return (f"| {label} | {fmt(p['value'], unit)} | {low} | {high} | {kind} | "
            f"{source}. {cell(p['note'])} | {cell(p['adapt'])} |")


def render(ledger: dict = LEDGER, feasibility: dict = FEASIBILITY_LEDGER) -> str:
    lines = [
        "# Assumptions",
        "",
        "Generated from [`model/assumptions.toml`](../model/assumptions.toml) by "
        "`model/scripts/build_assumptions_doc.py`; do not edit by hand. The model reads "
        "every value from that file.",
        "",
        "*Kind*: **spec** is fixed by the challenge, **evidence** comes from data or published "
        "studies, **judgment** is a team choice. Low and high are evidence ranges, not "
        "confidence intervals; only inputs marked *drives range* move a scenario's low and high. "
        "*Elsewhere* says how to set the value for another state; \"Keep\" means it does not "
        "depend on Pennsylvania.",
        "",
    ]
    for key, title in SCENARIOS:
        rows = [(name, p) for name, p in ledger.items() if p["scenarios"][0] == key]
        if not rows:
            continue
        lines += [f"## {title}", "", "| Input | Value | Low | High | Kind | Source | Elsewhere |",
                  "|---|---|---|---|---|---|---|"]
        for name, p in rows:
            lines.append(_row(name, p))
        lines.append("")
    lines += ["## Feasibility calculation", "",
              "The county pro forma behind the missing middle and ADU market factors and each "
              "county's cost per new home. Low and high here feed the combined uncertainty run "
              "only; the fee level and cut are the fee scenario's own.", "",
              "| Input | Value | Low | High | Kind | Source | Elsewhere |", "|---|---|---|---|---|---|---|"]
    lines += [_row(name, p) for name, p in feasibility.items()]
    lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    OUTPUT.write_text(render(), encoding="utf-8")
    print(f"Wrote {OUTPUT.relative_to(ROOT.parent)}")
