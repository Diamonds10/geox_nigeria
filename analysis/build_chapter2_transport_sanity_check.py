"""Generate transparent transport-only checks at standard distances."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "main"))

from functions import (  # noqa: E402
    STOICHIOMETRIC_H2_MASS_FRACTION_IN_NH3,
    calculate_nh3_pipeline_costs,
    calculate_trucking_costs,
    cheapest_pipeline_strategy,
    direct_h2_trucking_cost,
)


def demand(pathway: str) -> float:
    path = ROOT / "parameters" / "NG" / pathway / "demand_parameters_30pct.xlsx"
    return float(
        pd.read_excel(path, index_col="Demand center").iloc[0][
            "Annual demand [kg/a]"
        ]
    )


def main() -> None:
    h2_quantity = demand("hydrogen")
    nh3_quantity = demand("ammonia")
    recovery = 0.90
    kg_nh3_per_kg_useful_h2 = 1 / (
        STOICHIOMETRIC_H2_MASS_FRACTION_IN_NH3 * recovery
    )
    conversion = ROOT / "parameters/NG/hydrogen/conversion_parameters_chapter2.xlsx"
    h2_transport = ROOT / "parameters/chapter2/transport_harmonised/hydrogen_transport_parameters.xlsx"
    nh3_transport = ROOT / "parameters/chapter2/transport_harmonised/ammonia_transport_parameters.xlsx"
    h2_pipeline = (
        ROOT / "parameters/chapter2/pipeline_corrected/"
        "hydrogen_pipeline_parameters_ehb2021_central.xlsx"
    )
    nh3_pipeline = ROOT / "parameters/NG/ammonia/pipeline_parameters.xlsx"
    rows = []
    for distance in (100, 500, 1000):
        h2_truck = direct_h2_trucking_cost(
            "500 bar", h2_quantity, distance, 0.13, 0.02, 0.094,
            conversion, h2_transport, "euros",
        )
        h2_pipe_25, h2_pipe_25_size = cheapest_pipeline_strategy(
            "25 bar", h2_quantity, distance, 0.13, 0.02, 0.094,
            conversion, h2_pipeline, "euros", elec_cost_grid=0.13,
        )
        h2_pipe_500, h2_pipe_500_size = cheapest_pipeline_strategy(
            "500 bar", h2_quantity, distance, 0.13, 0.02, 0.094,
            conversion, h2_pipeline, "euros", elec_cost_grid=0.13,
        )
        nh3_truck = calculate_trucking_costs(
            "NH3", distance, nh3_quantity, 0.094, nh3_transport, "euros"
        ) / nh3_quantity
        nh3_pipe, nh3_pipe_size = calculate_nh3_pipeline_costs(
            distance, nh3_quantity, 0.13, nh3_pipeline, 0.094, "euros"
        )
        for route, mode, commodity_cost, useful_h2_cost, size in (
            (
                "direct_h2_industrial", "truck", h2_truck, h2_truck,
                "500-bar trailer; regulated at demand centre",
            ),
            (
                "direct_h2_industrial", "pipeline", h2_pipe_25, h2_pipe_25,
                h2_pipe_25_size,
            ),
            (
                "direct_h2_500bar_sensitivity", "pipeline", h2_pipe_500,
                h2_pipe_500, h2_pipe_500_size,
            ),
            (
                "nh3_carrier_before_cracking", "truck", nh3_truck,
                nh3_truck * kg_nh3_per_kg_useful_h2, "30-t NH3 trailer",
            ),
            (
                "nh3_carrier_before_cracking", "pipeline", nh3_pipe,
                nh3_pipe * kg_nh3_per_kg_useful_h2, nh3_pipe_size,
            ),
        ):
            rows.append(
                {
                    "finance_scenario": "S2",
                    "plant_demand_basis": "Obajana 30% nameplate",
                    "distance_km_geodesic": distance,
                    "route": route,
                    "mode": mode,
                    "infrastructure_class": size,
                    "commodity_cost_eur_per_kg": round(commodity_cost, 6),
                    "transport_and_delivery_eur_per_kg_useful_h2": round(
                        useful_h2_cost, 6
                    ),
                    "cracker_cost_included": "no",
                    "kg_nh3_per_kg_useful_h2": (
                        round(kg_nh3_per_kg_useful_h2, 6)
                        if route.startswith("nh3") else 0
                    ),
                }
            )

    output = ROOT / "results/chapter2/transport_sanity_check.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} rows to {output.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
