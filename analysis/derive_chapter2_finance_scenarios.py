"""Derive S1/S3/S4 production surfaces from the solved S2 surfaces.

Why this is exact for the hydrogen plant model
-----------------------------------------------
Every extendable component in the Chapter 2 hydrogen plant (solar, wind,
electrolysis, battery, compression, H2 store) carries only an annualised capital
cost, capital_cost x CRF(rate, lifetime), and all classes share one rate and one
20-year lifetime in each finance scenario. Changing the scenario multiplies the
whole LP objective by k = CRF(rate_S) / CRF(rate_S2) without changing the
feasible set, so the optimal design is unchanged and production cost scales by
k. The archived S1-S4 100% runs confirm this to ~1e-10 relative error across
1,604 feasible plant-site rows.

Ammonia
-------
The ammonia plant also contains small terms that do not scale with CRF (a ramp
penalty marginal cost, a 1e-4 compression marginal cost, a nominal withdrawal
cost). Ammonia derivation is therefore refused unless
``results/chapter2/finance_scaling_validation.csv`` records a passing comparison
between a fully solved ammonia scenario and its derived counterpart.

Outputs are written as the 12 batch files of each derived scenario, so
``Snakefile_chapter2`` merges them and runs transport normally (transport uses
each scenario's own infrastructure rate). Each derived row records its basis in
``{centre} production finance basis``.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
RESOURCES = ROOT / "resources" / "chapter2" / "nature_2023_eur"
VALIDATION = ROOT / "results" / "chapter2" / "finance_scaling_validation.csv"
BATCH_COUNT = 12
RATE_COLUMNS = (
    "Solar interest rate", "Wind interest rate", "Plant interest rate",
)
LIFE_COLUMNS = (
    "Solar lifetime (years)", "Wind lifetime (years)", "Plant lifetime (years)",
)
COST_SUFFIX = " production cost"
BASIS_SUFFIX = " production finance basis"


def crf(rate: float, lifetime: float) -> float:
    return rate * (1 + rate) ** lifetime / ((1 + rate) ** lifetime - 1)


def uniform_rate_and_life(plant_type: str, scenario: str) -> tuple[float, float]:
    params = pd.read_excel(
        ROOT / "parameters" / "NG" / plant_type / f"country_parameters_{scenario}.xlsx"
    ).iloc[0]
    rates = {float(params[c]) for c in RATE_COLUMNS}
    lives = {float(params[c]) for c in LIFE_COLUMNS}
    if len(rates) != 1 or len(lives) != 1:
        raise ValueError(
            f"{plant_type} {scenario}: plant asset classes do not share one rate "
            f"and lifetime ({rates}, {lives}); CRF scaling would not be exact."
        )
    return rates.pop(), lives.pop()


def scaling_factor(plant_type: str, scenario: str) -> float:
    rate, life = uniform_rate_and_life(plant_type, scenario)
    base_rate, base_life = uniform_rate_and_life(plant_type, "S2")
    if life != base_life:
        raise ValueError(f"Lifetime differs between {scenario} and S2")
    return crf(rate, life) / crf(base_rate, base_life)


def scale_properties(properties: dict, factor: float, scenario: str) -> dict:
    """Return a copy with every production cost scaled and its basis recorded."""
    scaled = dict(properties)
    for key, value in properties.items():
        if not key.endswith(COST_SUFFIX):
            continue
        centre = key[: -len(COST_SUFFIX)]
        scaled[key] = None if value is None else value * factor
        scaled[centre + BASIS_SUFFIX] = (
            f"{scenario} derived from solved S2 by CRF ratio {factor:.8f}"
        )
    return scaled


def batch_path(scenario: str, substitution: int, batch: int, plant_type: str) -> Path:
    return (
        RESOURCES / scenario / f"{substitution}pct" / f"batches_{BATCH_COUNT}"
        / f"batch_{batch}" / f"hex_lc_NG_2023_{plant_type}.geojson"
    )


def ammonia_validation_passed() -> bool:
    if not VALIDATION.exists():
        return False
    with VALIDATION.open(newline="", encoding="utf-8") as handle:
        rows = [r for r in csv.DictReader(handle) if r["plant_type"] == "ammonia"]
    return bool(rows) and all(r["status"] == "pass" for r in rows)


def derive(plant_type: str, scenario: str, substitution: int, replace: bool) -> int:
    factor = scaling_factor(plant_type, scenario)
    written = 0
    for batch in range(BATCH_COUNT):
        source = batch_path("S2", substitution, batch, plant_type)
        target = batch_path(scenario, substitution, batch, plant_type)
        if not source.exists():
            raise FileNotFoundError(f"Solved S2 batch missing: {source}")
        if target.exists() and not replace:
            raise FileExistsError(
                f"{target} exists; pass --replace only if it is not a solved run"
            )
        data = json.loads(source.read_text(encoding="utf-8"))
        for feature in data["features"]:
            feature["properties"] = scale_properties(
                feature["properties"], factor, scenario
            )
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data), encoding="utf-8")
        written += 1
    print(f"{plant_type} {scenario} {substitution}%: k={factor:.6f}, {written} batches")
    return written


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plant-type", choices=("hydrogen", "ammonia"), required=True)
    parser.add_argument("--scenarios", nargs="+", default=["S1", "S3", "S4"])
    parser.add_argument("--substitutions", nargs="+", type=int, default=[30, 60, 100])
    parser.add_argument("--skip", nargs="*", default=[],
                        help="scenario:substitution pairs that were fully solved")
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()
    if args.plant_type == "ammonia" and not ammonia_validation_passed():
        raise SystemExit(
            "Ammonia derivation refused: no passing ammonia row in "
            f"{VALIDATION.relative_to(ROOT)}."
        )
    for scenario in args.scenarios:
        if scenario == "S2":
            raise SystemExit("S2 is the solved basis and is never derived.")
        for substitution in args.substitutions:
            if f"{scenario}:{substitution}" in args.skip:
                print(f"skip {scenario} {substitution}% (fully solved)")
                continue
            derive(args.plant_type, scenario, substitution, args.replace)


if __name__ == "__main__":
    main()
