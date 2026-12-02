"""Validate an audited direct-H2 Chapter 2 result before matrix expansion."""

from __future__ import annotations

import math
import argparse
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
PLANTS = (
    "Obajana Cement",
    "Ibese Cement",
    "Obu Cement",
    "Kalambaina Cement",
)
TOLERANCE = 1e-9


def finite_series(frame: pd.DataFrame, column: str) -> pd.Series:
    if column not in frame:
        raise AssertionError(f"Missing required column: {column}")
    values = pd.to_numeric(frame[column], errors="coerce")
    if not values.map(math.isfinite).all():
        raise AssertionError(f"Non-finite values in {column}")
    return values


def capacity_bound_mask(
    frame: gpd.GeoDataFrame, plant: str
) -> pd.Series:
    maximums = {
        "solar capacity": frame["theo_pv"],
        "wind capacity": frame["theo_turbines"] * 4,
        "electrolyzer capacity": 1_000_000,
        "H2 compression capacity": 1_000_000,
        "H2 storage capacity": 10_000_000,
    }
    bounded = pd.Series(False, index=frame.index)
    for suffix, maximum in maximums.items():
        capacity = pd.to_numeric(
            frame[f"{plant} {suffix}"], errors="coerce"
        )
        if isinstance(maximum, pd.Series):
            mask = (maximum > 0) & (capacity >= 0.999 * maximum)
        else:
            mask = capacity >= 0.999 * maximum
        bounded |= mask.fillna(False)
    return bounded


def validate_result(
    frame: gpd.GeoDataFrame, annual_demand: pd.Series
) -> list[dict]:
    summaries = []
    for plant in PLANTS:
        production = pd.to_numeric(
            frame[f"{plant} production cost"], errors="coerce"
        )
        water = finite_series(frame, "Lowest water cost")
        delivered = pd.to_numeric(
            frame[f"{plant} lowest cost"], errors="coerce"
        )
        status_series = frame[f"{plant} production result status"].astype(str)
        feasible = status_series.isin({"simulated", "analytically scaled"})
        if not feasible.any():
            raise AssertionError(f"{plant} has no feasible production hexagons")
        for values, label in ((production, "production"), (delivered, "delivered")):
            if not values[feasible].map(math.isfinite).all():
                raise AssertionError(f"Non-finite feasible {label} values for {plant}")
            if values[~feasible].notna().any():
                raise AssertionError(f"Finite infeasible {label} values for {plant}")
        residual = pd.to_numeric(
            frame[f"{plant} LC - unallocated production cost"], errors="coerce"
        )
        if residual[feasible].abs().max() > 0.001:
            raise AssertionError(
                f"{plant} component residual exceeds 0.001 EUR/kg"
            )
        if ((delivered[feasible] + TOLERANCE) < (
            production[feasible] + water[feasible]
        )).any():
            raise AssertionError(
                f"{plant} delivered cost is below production plus water cost"
            )
        states = set(frame[f"{plant} trucking state"].dropna().astype(str))
        if not states <= {"500 bar", "None"}:
            raise AssertionError(
                f"{plant} direct-H2 route contains other carriers: {states}"
            )
        basis_series = frame[f"{plant} production basis source"].astype(str)
        production_status = set(status_series)
        if plant == "Obajana Cement":
            if not production_status <= {"simulated", "infeasible"}:
                raise AssertionError(
                    f"Unexpected reference production status: {production_status}"
                )
            if set(basis_series) != {plant}:
                raise AssertionError("Reference production basis must be itself")
        else:
            if not production_status <= {
                "simulated", "analytically scaled", "infeasible"
            }:
                raise AssertionError(
                    f"Unexpected production status for {plant}: "
                    f"{production_status}"
                )
            scaled_mask = status_series == "analytically scaled"
            own_basis = basis_series[~scaled_mask]
            if not own_basis.empty and set(own_basis) != {plant}:
                raise AssertionError(
                    f"{plant} self-solved rows must record their own basis, "
                    f"found {sorted(set(own_basis))}"
                )
            for source in set(basis_series[scaled_mask]):
                if source not in annual_demand:
                    raise AssertionError(f"Unknown production basis source: {source}")
                if annual_demand[source] <= annual_demand[plant]:
                    raise AssertionError(
                        f"{plant} basis {source} is not a larger demand"
                    )
                source_rows = basis_series == source
                source_bounded = capacity_bound_mask(frame, source)
                source_infeasible = (
                    frame[f"{source} production result status"].astype(str)
                    == "infeasible"
                )
                explicit_required = source_bounded | source_infeasible
                invalid_explicit = source_rows & explicit_required & (
                    status_series == "analytically scaled"
                )
                if invalid_explicit.any():
                    raise AssertionError(
                        f"{plant} was scaled from capacity-bound or infeasible "
                        f"basis {source}"
                    )

                scaled_rows = source_rows & (
                    status_series == "analytically scaled"
                )
                ratio = annual_demand[plant] / annual_demand[source]
                for suffix in (
                    "solar capacity",
                    "wind capacity",
                    "electrolyzer capacity",
                    "battery capacity",
                    "H2 storage capacity",
                    "H2 compression capacity",
                ):
                    actual = frame.loc[scaled_rows, f"{plant} {suffix}"]
                    expected = frame.loc[scaled_rows, f"{source} {suffix}"] * ratio
                    if not np.allclose(actual, expected, rtol=1e-7, atol=1e-7):
                        raise AssertionError(
                            f"{plant} scaled {suffix} does not match {source}"
                        )
                for suffix in (
                    "production cost",
                    "solar capacity factor",
                    "wind capacity factor",
                    "solar curtailment fraction",
                    "wind curtailment fraction",
                    "electrolyzer capacity factor",
                ):
                    actual = frame.loc[scaled_rows, f"{plant} {suffix}"]
                    expected = frame.loc[scaled_rows, f"{source} {suffix}"]
                    if not np.allclose(actual, expected, rtol=1e-7, atol=1e-7):
                        raise AssertionError(
                            f"{plant} scaled {suffix} does not match {source}"
                        )
        transport_status = set(
            frame[f"{plant} transport result status"].dropna().astype(str)
        )
        if transport_status != {"simulated"}:
            raise AssertionError(
                f"Unexpected transport status for {plant}: {transport_status}"
            )
        best_index = delivered[feasible].idxmin()
        summaries.append(
            {
                "plant": plant,
                "best_h3_index": frame.loc[best_index, "h3_index"],
                "production_eur_per_kg_h2": round(production.loc[best_index], 6),
                "water_eur_per_kg_h2": round(water.loc[best_index], 6),
                "delivered_eur_per_kg_h2": round(delivered.loc[best_index], 6),
                "distance_km": round(
                    float(frame.loc[best_index, f"{plant} distance to demand (km)"]),
                    3,
                ),
                "selected_transport_mode": (
                    "pipeline"
                    if np.isclose(
                        float(frame.loc[best_index, f"{plant} lowest cost"]),
                        float(frame.loc[best_index, f"{plant} pipeline total cost"]),
                        rtol=0,
                        atol=1e-12,
                    )
                    else "trucking"
                ),
                "pipeline_size_if_pipeline": frame.loc[
                    best_index, f"{plant} pipeline size"
                ],
                "maximum_component_residual_eur_per_kg": round(
                    residual[feasible].abs().max(), 10
                ),
                "simulated_hexagons": int((status_series == "simulated").sum()),
                "analytically_scaled_hexagons": int(
                    (status_series == "analytically scaled").sum()
                ),
                "infeasible_hexagons": int((status_series == "infeasible").sum()),
            }
        )
    return summaries


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", choices=("S1", "S2", "S3", "S4"), default="S2")
    parser.add_argument("--substitution", choices=(30, 60, 100), type=int, default=30)
    parser.add_argument("--delivery-case", choices=("h2_500bar", "h2_25bar"), default="h2_25bar")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    substitution = f"{args.substitution}pct"
    result = ROOT / (
        f"results/chapter2/nature_2023_eur/{args.delivery_case}/"
        f"{args.scenario}/{substitution}/hex_cost_components_NG_2023_"
        f"hydrogen_nature_2023_eur_{args.delivery_case}_{args.scenario}_"
        f"R0_{substitution}.geojson"
    )
    plant_resource = ROOT / (
        f"resources/chapter2/nature_2023_eur/{args.scenario}/{substitution}/"
        "hex_lc_NG_2023_hydrogen.geojson"
    )
    if not result.exists() or not plant_resource.exists():
        raise FileNotFoundError(
            "Audited direct-H2 outputs are incomplete; run the requested target first."
        )
    result_frame = gpd.read_file(result)
    plant_frame = gpd.read_file(plant_resource)
    if len(result_frame) != 552 or len(plant_frame) != 552:
        raise AssertionError("Expected 552 Nigerian hexagons in both outputs")
    demand = pd.read_excel(
        ROOT / f"parameters/NG/hydrogen/demand_parameters_{substitution}.xlsx",
        index_col="Demand center",
    )["Annual demand [kg/a]"].astype(float)
    summaries = validate_result(result_frame, demand)
    output = ROOT / (
        f"results/chapter2/{args.scenario.lower()}_{substitution}_"
        f"direct_h2_{args.delivery_case}_validation.csv"
    )
    pd.DataFrame(summaries).to_csv(output, index=False)
    print(f"PASS: wrote {output.relative_to(ROOT)}")
    print(pd.DataFrame(summaries).to_string(index=False))


if __name__ == "__main__":
    main()
