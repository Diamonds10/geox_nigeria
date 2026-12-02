"""Validate an audited ammonia-carrier Chapter 2 result."""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
PLANT_PAIRS = (
    ("Obajana Cement (Kogi)", "Obajana Cement"),
    ("Ibese Cement (Ogun)", "Ibese Cement"),
    ("Obu Cement (Edo)", "Obu Cement"),
    ("Kalambaina Cement (Sokoto)", "Kalambaina Cement"),
)
CAPACITY_SUFFIXES = (
    "solar capacity",
    "wind capacity",
    "electrolyzer capacity",
    "battery capacity",
    "H2 storage capacity",
    "H2 compression capacity",
    "NH3 storage capacity",
    "HB capacity",
    "H2 withdrawal capacity",
    "battery discharge capacity",
    "fuel cell capacity",
)
INTENSIVE_SUFFIXES = (
    "production cost",
    "solar capacity factor",
    "wind capacity factor",
    "solar curtailment fraction",
    "wind curtailment fraction",
    "electrolyzer capacity factor",
)
FEASIBLE_STATUSES = {"simulated", "analytically scaled"}


def finite_series(frame: pd.DataFrame, column: str) -> pd.Series:
    if column not in frame:
        raise AssertionError(f"Missing required column: {column}")
    values = pd.to_numeric(frame[column], errors="coerce")
    if not values.map(math.isfinite).all():
        raise AssertionError(f"Non-finite values in {column}")
    return values


def validate_mass_conversion(
    ammonia_demand: pd.Series,
    useful_h2_demand: pd.Series,
    recovery: float,
) -> float:
    # Keep this independent check aligned with GeoX's documented molar masses.
    stoichiometric_h2_per_nh3 = (3 * 2.016) / (2 * 17.031)
    expected = ammonia_demand * stoichiometric_h2_per_nh3 * recovery
    actual = useful_h2_demand.rename(
        index={hydrogen: ammonia for ammonia, hydrogen in PLANT_PAIRS}
    )
    actual = actual.reindex(ammonia_demand.index)
    if actual.isna().any():
        raise AssertionError("Could not align ammonia and useful-H2 demand centres")
    if not np.allclose(expected, actual, rtol=0, atol=1.0):
        raise AssertionError("Ammonia demand does not reconcile to useful-H2 demand")
    return 1 / (stoichiometric_h2_per_nh3 * recovery)


def validate_result(
    frame: gpd.GeoDataFrame,
    annual_demand: pd.Series,
    kg_nh3_per_kg_useful_h2: float,
) -> list[dict]:
    water = finite_series(frame, "Lowest water cost")
    summaries: list[dict] = []
    for plant, _ in PLANT_PAIRS:
        production = pd.to_numeric(frame[f"{plant} production cost"], errors="coerce")
        delivered = pd.to_numeric(frame[f"{plant} lowest cost"], errors="coerce")
        status = frame[f"{plant} production result status"].astype(str)
        feasible = status.isin(FEASIBLE_STATUSES)
        if not feasible.any():
            raise AssertionError(f"{plant} has no feasible production hexagons")
        if not production[feasible].map(math.isfinite).all():
            raise AssertionError(f"Non-finite feasible production values for {plant}")
        if not delivered[feasible].map(math.isfinite).all():
            raise AssertionError(f"Non-finite feasible delivered values for {plant}")
        if production[~feasible].notna().any() or delivered[~feasible].notna().any():
            raise AssertionError(f"Finite cost assigned to infeasible rows for {plant}")

        residual = pd.to_numeric(
            frame[f"{plant} LC - unallocated production cost"], errors="coerce"
        )
        if residual[feasible].abs().max() > 0.001:
            raise AssertionError(f"{plant} component residual exceeds 0.001 EUR/kg NH3")
        reconciliation = set(
            frame[f"{plant} production cost reconciliation status"].astype(str)
        )
        if reconciliation != {"passed (absolute residual <= 0.001 EUR/kg)"}:
            raise AssertionError(f"Unexpected reconciliation status for {plant}")
        if ((delivered[feasible] + 1e-9) < (production[feasible] + water[feasible])).any():
            raise AssertionError(f"{plant} delivered cost is below production plus water")

        states = set(frame[f"{plant} trucking state"].dropna().astype(str))
        if not states <= {"NH3", "None"}:
            raise AssertionError(f"Unexpected carrier state for {plant}: {states}")
        if set(status) - {"simulated", "analytically scaled", "infeasible"}:
            raise AssertionError(f"Unexpected production status for {plant}: {set(status)}")
        solver = frame[f"{plant} solver status"].astype(str)
        if set(solver) - {"ok:optimal", "analytically scaled", "warning:infeasibleOrUnbounded"}:
            raise AssertionError(f"Unexpected solver status for {plant}: {set(solver)}")
        if not (solver[status == "infeasible"].str.contains("infeasible", case=False)).all():
            raise AssertionError(f"Infeasible production rows lack solver evidence for {plant}")
        if set(frame[f"{plant} transport result status"].astype(str)) != {"simulated"}:
            raise AssertionError(f"Unexpected transport status for {plant}")

        basis = frame[f"{plant} production basis source"].astype(str)
        for source in set(basis[status == "analytically scaled"]):
            if source not in annual_demand or annual_demand[source] <= annual_demand[plant]:
                raise AssertionError(f"Invalid scaling source {source} for {plant}")
            rows = (basis == source) & (status == "analytically scaled")
            ratio = annual_demand[plant] / annual_demand[source]
            for suffix in CAPACITY_SUFFIXES:
                if not np.allclose(
                    frame.loc[rows, f"{plant} {suffix}"],
                    frame.loc[rows, f"{source} {suffix}"] * ratio,
                    rtol=1e-7,
                    atol=1e-7,
                ):
                    raise AssertionError(f"Invalid scaled {suffix} for {plant}")
            for suffix in INTENSIVE_SUFFIXES:
                if not np.allclose(
                    frame.loc[rows, f"{plant} {suffix}"],
                    frame.loc[rows, f"{source} {suffix}"],
                    rtol=1e-7,
                    atol=1e-7,
                ):
                    raise AssertionError(f"Invalid scaled {suffix} for {plant}")

        best = delivered[feasible].idxmin()
        summaries.append(
            {
                "plant": plant,
                "best_h3_index": frame.loc[best, "h3_index"],
                "production_eur_per_kg_nh3": round(production.loc[best], 6),
                "water_eur_per_kg_nh3": round(water.loc[best], 6),
                "delivered_eur_per_kg_nh3": round(delivered.loc[best], 6),
                "upstream_eur_per_kg_useful_h2": round(
                    delivered.loc[best] * kg_nh3_per_kg_useful_h2, 6
                ),
                "distance_km": round(
                    float(frame.loc[best, f"{plant} distance to demand (km)"]), 3
                ),
                "simulated_hexagons": int((status == "simulated").sum()),
                "analytically_scaled_hexagons": int(
                    (status == "analytically scaled").sum()
                ),
                "infeasible_hexagons": int((status == "infeasible").sum()),
                "maximum_component_residual_eur_per_kg_nh3": round(
                    float(residual[feasible].abs().max()), 10
                ),
            }
        )
    return summaries


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", choices=("S1", "S2", "S3", "S4"), default="S2")
    parser.add_argument("--substitution", choices=(30, 60, 100), type=int, default=30)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    substitution = f"{args.substitution}pct"
    result = ROOT / (
        f"results/chapter2/nature_2023_eur/nh3_carrier/{args.scenario}/"
        f"{substitution}/hex_cost_components_NG_2023_ammonia_nature_2023_eur_"
        f"nh3_carrier_{args.scenario}_R0_{substitution}.geojson"
    )
    resource = ROOT / (
        f"resources/chapter2/nature_2023_eur/{args.scenario}/{substitution}/"
        "hex_lc_NG_2023_ammonia.geojson"
    )
    if not result.exists() or not resource.exists():
        raise FileNotFoundError("Audited ammonia outputs are incomplete")
    frame = gpd.read_file(result)
    resource_frame = gpd.read_file(resource)
    if len(frame) != 552 or len(resource_frame) != 552:
        raise AssertionError("Expected 552 Nigerian hexagons in both outputs")
    if frame["h3_index"].nunique() != 552:
        raise AssertionError("Expected one result row per Nigerian H3 cell")

    ammonia_demand = pd.read_excel(
        ROOT / f"parameters/NG/ammonia/demand_parameters_{substitution}.xlsx",
        index_col="Demand center",
    )["Annual demand [kg/a]"].astype(float)
    useful_h2_demand = pd.read_excel(
        ROOT / f"parameters/NG/hydrogen/demand_parameters_{substitution}.xlsx",
        index_col="Demand center",
    )["Annual demand [kg/a]"].astype(float)
    cracker = pd.read_csv(ROOT / "parameters/NG/ammonia/cracker_scenarios.csv")
    recovery = float(
        cracker.loc[
            cracker["case"] == "PURE_CENTRAL",
            "recoverable_fraction_of_stoichiometric_h2",
        ].iloc[0]
    )
    mass_ratio = validate_mass_conversion(ammonia_demand, useful_h2_demand, recovery)
    summaries = validate_result(frame, ammonia_demand, mass_ratio)
    output = ROOT / (
        f"results/chapter2/{args.scenario.lower()}_{substitution}_"
        "ammonia_carrier_validation.csv"
    )
    pd.DataFrame(summaries).to_csv(output, index=False)
    print(f"PASS: wrote {output.relative_to(ROOT)}")
    print(f"Carrier ratio: {mass_ratio:.6f} kg NH3/kg useful H2")
    print(pd.DataFrame(summaries).to_string(index=False))


if __name__ == "__main__":
    main()
