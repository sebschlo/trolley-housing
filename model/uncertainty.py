"""Combined uncertainty for the statewide scenario results.

Each scenario's own low and high (scenario_model) move one evidence range at a time.
This module draws every uncertain input together: the scenario inputs that carry a
range in assumptions.toml and the feasibility inputs with a range, which shift the
county market factors and costs. Each input is drawn from a triangular distribution
over its low and high with its central value as the mode, independently, with a fixed
seed, so the run is reproducible. It also ranks inputs by how much each one alone,
moved from its low to its high, changes each statewide result.

The baseline is held at its central value here; its own band comes from the back-test.
"""

from __future__ import annotations

import random
import statistics
from dataclasses import replace
from typing import Any

import polars as pl

import feasibility_data
from scenario_model import (
    DEFAULTS, FEASIBILITY_LEDGER, LEDGER, Assumptions, adu_additional, adu_eligible_homes,
    adu_market_factors, fees_additional, missing_middle_additional, relative_market_factors)

SCENARIOS = ("adu", "middle", "fees")
SCENARIO_INPUTS = {n: p for n, p in LEDGER.items() if "range_for" in p}
FEASIBILITY_INPUTS = {n: p for n, p in FEASIBILITY_LEDGER.items() if "low" in p}
DRAWS = 1000
SEED = 2026


def statewide(counties: list[dict[str, Any]], assumptions: Assumptions, feasibility: dict,
              inputs: pl.DataFrame, mix: pl.DataFrame) -> dict[str, float]:
    """Statewide additions per scenario for one set of inputs (unrounded)."""
    rows = feasibility_data.proforma(inputs, feasibility)
    middle_factor = relative_market_factors(feasibility_data.shares(rows, "Duplex"), assumptions)
    eligible = {c["fips"]: adu_eligible_homes(c, assumptions) for c in counties}
    adu_factor = adu_market_factors(feasibility_data.shares(rows, "ADU"), eligible, assumptions)
    cost = feasibility_data.blended_cost(rows, mix)
    totals = dict.fromkeys(SCENARIOS, 0.0)
    for county in counties:
        c = county | {"mm_market_factor": middle_factor[county["fips"]],
                      "adu_market_factor": adu_factor[county["fips"]],
                      "fee_cost_per_unit": cost[county["fips"]]}
        totals["adu"] += adu_additional(c, assumptions)
        totals["middle"] += missing_middle_additional(c, assumptions)
        totals["fees"] += fees_additional(c, assumptions)
    return totals


def _draw(rng: random.Random, entries: dict[str, dict]) -> dict[str, float]:
    return {n: rng.triangular(p["low"], p["high"], p["value"]) for n, p in entries.items()}


def _percentiles(values: list[float]) -> dict[str, int]:
    deciles = statistics.quantiles(values, n=10, method="inclusive")
    return {"p10": round(deciles[0]), "p50": round(statistics.median(values)),
            "p90": round(deciles[8])}


def run(counties: list[dict[str, Any]], inputs: pl.DataFrame, mix: pl.DataFrame,
        draws: int = DRAWS, seed: int = SEED) -> dict[str, Any]:
    """Joint draws (10th, 50th, 90th percentile) and a one-at-a-time ranking per scenario."""
    base_feasibility = dict(feasibility_data.DEFAULTS)
    central = statewide(counties, DEFAULTS, base_feasibility, inputs, mix)

    rng = random.Random(seed)
    results: dict[str, list[float]] = {s: [] for s in SCENARIOS}
    for _ in range(draws):
        assumptions = replace(DEFAULTS, **_draw(rng, SCENARIO_INPUTS))
        feasibility = base_feasibility | _draw(rng, FEASIBILITY_INPUTS)
        for s, value in statewide(counties, assumptions, feasibility, inputs, mix).items():
            results[s].append(value)

    ranking: dict[str, list[dict[str, Any]]] = {s: [] for s in SCENARIOS}
    for table, entries in (("scenario", SCENARIO_INPUTS), ("feasibility", FEASIBILITY_INPUTS)):
        for name, p in entries.items():
            ends = {}
            for bound in ("low", "high"):
                if table == "scenario":
                    a, f = replace(DEFAULTS, **{name: p[bound]}), base_feasibility
                else:
                    a, f = DEFAULTS, base_feasibility | {name: p[bound]}
                ends[bound] = statewide(counties, a, f, inputs, mix)
            for s in SCENARIOS:
                low, high = round(ends["low"][s]), round(ends["high"][s])
                if low != high:
                    ranking[s].append({"input": name, "label": p["label"], "atLow": low,
                                       "atHigh": high, "swing": abs(high - low)})
    for s in SCENARIOS:
        ranking[s].sort(key=lambda r: (-r["swing"], r["input"]))

    return {
        "method": ("All uncertain inputs drawn together, each from a triangular distribution "
                   "over its low and high with its central value as the mode, independently; "
                   f"{draws} draws, seed {seed}. Baseline held at its central value."),
        "draws": draws,
        "seed": seed,
        "central": {s: round(v) for s, v in central.items()},
        "joint": {s: _percentiles(v) for s, v in results.items()},
        "ranking": ranking,
        "interpretation": ("The 10th to 90th percentile range of statewide additions when all "
                           "uncertain inputs vary together, under the stated ranges. A spread "
                           "of plausible outcomes, not a forecast probability."),
    }
