"""Build strict scale and spatial outputs from completed Chapter 2 core runs."""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D


ROOT = Path(__file__).resolve().parent.parent
RESULT_ROOT = ROOT / "results" / "chapter2"
PLOT_ROOT = ROOT / "plots" / "chapter2" / "archive" / "retired_audited_final"
SUBSTITUTIONS = (30, 60, 100)
ROUTES = {
    "h2_25bar": {
        "pathway": "hydrogen",
        "model_plants": (
            "Obajana Cement",
            "Ibese Cement",
            "Obu Cement",
            "Kalambaina Cement",
        ),
    },
    "nh3_carrier": {
        "pathway": "ammonia",
        "model_plants": (
            "Obajana Cement (Kogi)",
            "Ibese Cement (Ogun)",
            "Obu Cement (Edo)",
            "Kalambaina Cement (Sokoto)",
        ),
    },
}
CANONICAL_PLANT = {
    "Obajana Cement (Kogi)": "Obajana Cement",
    "Ibese Cement (Ogun)": "Ibese Cement",
    "Obu Cement (Edo)": "Obu Cement",
    "Kalambaina Cement (Sokoto)": "Kalambaina Cement",
}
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
METRIC_SUFFIXES = (
    "solar capacity factor",
    "wind capacity factor",
    "solar curtailment fraction",
    "wind curtailment fraction",
    "electrolyzer capacity factor",
)


def result_path(route: str, substitution: int) -> Path:
    pathway = ROUTES[route]["pathway"]
    return ROOT / (
        f"results/chapter2/nature_2023_eur/{route}/S2/{substitution}pct/"
        f"hex_cost_components_NG_2023_{pathway}_nature_2023_eur_{route}_"
        f"S2_R0_{substitution}pct.geojson"
    )


def demand_series(pathway: str, substitution: int) -> pd.Series:
    path = ROOT / (
        f"parameters/NG/{pathway}/demand_parameters_{substitution}pct.xlsx"
    )
    return pd.read_excel(path, index_col="Demand center")[
        "Annual demand [kg/a]"
    ].astype(float)


def transport_mode(row: pd.Series, plant: str) -> str:
    trucking = pd.to_numeric(
        pd.Series([row.get(f"{plant} trucking total cost")]), errors="coerce"
    ).iloc[0]
    pipeline = pd.to_numeric(
        pd.Series([row.get(f"{plant} pipeline total cost")]), errors="coerce"
    ).iloc[0]
    if math.isfinite(trucking) and (
        not math.isfinite(pipeline) or trucking <= pipeline
    ):
        return "trucking"
    if math.isfinite(pipeline):
        return "pipeline"
    return "unavailable"


def cracker_lookup() -> dict[tuple[str, int], float]:
    frame = pd.read_csv(RESULT_ROOT / "cracker_sensitivity.csv")
    frame = frame[
        (frame["finance_scenario"] == "S2")
        & (frame["cracker_case"] == "PURE_CENTRAL")
    ]
    return {
        (str(row.plant), int(row.substitution_pct)): float(
            row.total_reconversion_eur_per_kg_useful_h2
        )
        for row in frame.itertuples()
    }


def terminal_lookup() -> dict[tuple[str, int], float]:
    frame = pd.read_csv(RESULT_ROOT / "nh3_receiving_terminal_sensitivity.csv")
    # Same selection as build_chapter2_comparable_results.read_terminal_rows:
    # central terminal with the central purified-H2 cracker, whose recovery
    # sets the NH3 throughput the terminal is sized for.
    frame = frame[
        (frame["finance_scenario"] == "S2")
        & (frame["terminal_case"] == "TERMINAL_CENTRAL")
        & (frame["cracker_case"] == "PURE_CENTRAL")
    ]
    return {
        (str(row.plant), int(row.substitution_pct)): float(
            row.terminal_eur_per_kg_useful_h2
        )
        for row in frame.itertuples()
    }


def nh3_mass_ratio() -> float:
    return 1 / (((3 * 2.016) / (2 * 17.031)) * 0.90)


def useful_cost_series(
    frame: gpd.GeoDataFrame,
    route: str,
    plant: str,
    substitution: int,
    crackers: dict[tuple[str, int], float],
    terminals: dict[tuple[str, int], float],
) -> pd.Series:
    commodity = pd.to_numeric(frame[f"{plant} lowest cost"], errors="coerce")
    if route == "h2_25bar":
        return commodity
    canonical = CANONICAL_PLANT[plant]
    key = (canonical, substitution)
    return commodity * nh3_mass_ratio() + crackers[key] + terminals[key]


def build_outputs() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    crackers = cracker_lookup()
    terminals = terminal_lookup()
    best_rows: list[dict] = []
    hub_rows: list[dict] = []
    availability_rows: list[dict] = []

    for route, route_data in ROUTES.items():
        pathway = str(route_data["pathway"])
        for substitution in SUBSTITUTIONS:
            path = result_path(route, substitution)
            available = path.exists()
            availability_rows.append(
                {
                    "delivery_case": route,
                    "substitution_pct": substitution,
                    "status": "available" if available else "missing",
                    "source_file": str(path.relative_to(ROOT)),
                }
            )
            if not available:
                continue

            frame = gpd.read_file(path)
            if len(frame) != 552 or frame["h3_index"].nunique() != 552:
                raise ValueError(f"Invalid spatial coverage: {path}")
            useful_demands: dict[str, float] = {}
            useful_costs: dict[str, pd.Series] = {}

            for plant in route_data["model_plants"]:
                canonical = CANONICAL_PLANT.get(plant, plant)
                useful_demand = float(
                    demand_series("hydrogen", substitution).loc[canonical]
                )
                useful_demands[plant] = useful_demand
                costs = useful_cost_series(
                    frame, route, plant, substitution, crackers, terminals
                )
                useful_costs[plant] = costs
                feasible = costs.map(math.isfinite)
                if not feasible.any():
                    raise ValueError(f"No feasible cells for {route} {plant}")
                best_index = costs[feasible].idxmin()
                source = frame.loc[best_index]
                row = {
                    "delivery_case": route,
                    "substitution_pct": substitution,
                    "plant": canonical,
                    "annual_useful_h2_kg": useful_demand,
                    "best_h3_index": source["h3_index"],
                    "delivered_eur_per_kg_useful_h2": float(costs.loc[best_index]),
                    "production_eur_per_kg_commodity": float(
                        source[f"{plant} production cost"]
                    ),
                    "distance_km": float(
                        source[f"{plant} distance to demand (km)"]
                    ),
                    "transport_mode": transport_mode(source, plant),
                    "pipeline_size": source.get(f"{plant} pipeline size", ""),
                    "feasible_hexagons": int(feasible.sum()),
                    "infeasible_hexagons": int((~feasible).sum()),
                    "production_result_status": source.get(
                        f"{plant} production result status", "missing"
                    ),
                    "source_file": str(path.relative_to(ROOT)),
                }
                for suffix in CAPACITY_SUFFIXES + METRIC_SUFFIXES:
                    column = f"{plant} {suffix}"
                    row[suffix.replace(" ", "_")] = (
                        float(source[column]) if column in frame else np.nan
                    )
                best_rows.append(row)

            common = pd.Series(True, index=frame.index)
            annual_cost = pd.Series(0.0, index=frame.index)
            for plant, costs in useful_costs.items():
                finite = costs.map(math.isfinite)
                common &= finite
                annual_cost += costs.fillna(0) * useful_demands[plant]
            if not common.any():
                raise ValueError(f"No common feasible cell for {route} {substitution}%")
            hub_index = annual_cost[common].idxmin()
            independent_annual_cost = sum(
                costs[costs.map(math.isfinite)].min() * useful_demands[plant]
                for plant, costs in useful_costs.items()
            )
            hub_annual_cost = float(annual_cost.loc[hub_index])
            hub_rows.append(
                {
                    "delivery_case": route,
                    "substitution_pct": substitution,
                    "configuration": "common_location_proxy_no_shared_assets",
                    "common_h3_index": frame.loc[hub_index, "h3_index"],
                    "common_feasible_hexagons": int(common.sum()),
                    "independent_annual_cost_eur": independent_annual_cost,
                    "common_location_annual_cost_eur": hub_annual_cost,
                    "common_location_premium_eur": (
                        hub_annual_cost - independent_annual_cost
                    ),
                    "common_location_premium_pct": 100
                    * (hub_annual_cost / independent_annual_cost - 1),
                    "interpretation": (
                        "Co-located but independently sized plant supply chains; "
                        "no shared generation, storage, conversion, or transport."
                    ),
                }
            )

    return (
        pd.DataFrame(best_rows),
        pd.DataFrame(hub_rows),
        pd.DataFrame(availability_rows),
    )


def build_scale_change_table(best: pd.DataFrame) -> pd.DataFrame:
    """Compare audited 30% and 100% endpoints for both delivery routes."""
    rows: list[dict] = []
    indexed = best.set_index(["delivery_case", "plant", "substitution_pct"])
    route_plants = best[["delivery_case", "plant"]].drop_duplicates()
    for route, plant in route_plants.itertuples(index=False, name=None):
        if (route, plant, 30) not in indexed.index or (
            route,
            plant,
            100,
        ) not in indexed.index:
            continue
        low = indexed.loc[(route, plant, 30)]
        high = indexed.loc[(route, plant, 100)]
        cost_30 = float(low["delivered_eur_per_kg_useful_h2"])
        cost_100 = float(high["delivered_eur_per_kg_useful_h2"])
        demand_30 = float(low["annual_useful_h2_kg"])
        demand_100 = float(high["annual_useful_h2_kg"])
        row = {
            "delivery_case": route,
            "plant": plant,
            "demand_30_kg_per_year": demand_30,
            "demand_100_kg_per_year": demand_100,
            "demand_ratio_100_to_30": demand_100 / demand_30,
            "cost_30_eur_per_kg": cost_30,
            "cost_100_eur_per_kg": cost_100,
            "cost_change_eur_per_kg": cost_100 - cost_30,
            "cost_change_pct": 100 * (cost_100 / cost_30 - 1),
            "best_h3_30": low["best_h3_index"],
            "best_h3_100": high["best_h3_index"],
            "best_h3_changed": low["best_h3_index"] != high["best_h3_index"],
            "distance_30_km": float(low["distance_km"]),
            "distance_100_km": float(high["distance_km"]),
            "transport_mode_30": low["transport_mode"],
            "transport_mode_100": high["transport_mode"],
            "pipeline_size_30": low["pipeline_size"],
            "pipeline_size_100": high["pipeline_size"],
            "feasible_hexagons_30": int(low["feasible_hexagons"]),
            "feasible_hexagons_100": int(high["feasible_hexagons"]),
            "feasible_hexagons_change": int(high["feasible_hexagons"])
            - int(low["feasible_hexagons"]),
        }
        for capacity in (
            "solar_capacity",
            "wind_capacity",
            "electrolyzer_capacity",
            "battery_capacity",
            "H2_storage_capacity",
        ):
            low_value = float(low[capacity])
            high_value = float(high[capacity])
            row[f"{capacity}_30"] = low_value
            row[f"{capacity}_100"] = high_value
            row[f"{capacity}_ratio_100_to_30"] = (
                high_value / low_value if low_value > 0 else np.nan
            )
        for metric in (
            "solar_capacity_factor",
            "wind_capacity_factor",
            "solar_curtailment_fraction",
            "wind_curtailment_fraction",
            "electrolyzer_capacity_factor",
        ):
            row[f"{metric}_30"] = float(low[metric])
            row[f"{metric}_100"] = float(high[metric])
            row[f"{metric}_change"] = float(high[metric]) - float(low[metric])
        rows.append(row)
    return pd.DataFrame(rows)


def make_figure(best: pd.DataFrame) -> None:
    PLOT_ROOT.mkdir(parents=True, exist_ok=True)
    colours = {
        "Obajana Cement": "#1b6ca8",
        "Ibese Cement": "#c44e52",
        "Obu Cement": "#2f855a",
        "Kalambaina Cement": "#8c6d31",
    }
    markers = {"h2_25bar": "o", "nh3_carrier": "s"}
    labels = {"h2_25bar": "Direct H2, 25 bar", "nh3_carrier": "NH3 carrier"}
    fig, ax = plt.subplots(figsize=(9.4, 5.2))
    for (route, plant), group in best.groupby(["delivery_case", "plant"]):
        group = group.sort_values("annual_useful_h2_kg")
        ax.scatter(
            group["annual_useful_h2_kg"] / 1e6,
            group["delivered_eur_per_kg_useful_h2"],
            color=colours[plant],
            marker=markers[route],
            s=48,
            label=f"{plant}: {labels[route]}",
        )
    ax.set_xlabel("Annual useful H2 demand (million kg/year)")
    ax.set_ylabel("Delivered cost (EUR/kg useful H2)")
    ax.grid(axis="y", color="#d9d9d9", linewidth=0.8)
    ax.spines[["top", "right"]].set_visible(False)
    fig.text(
        0.08,
        0.025,
        "Validated S2 core runs. NH3 includes central cracking, recovery, receiving storage, and vaporisation.",
        fontsize=8,
        color="#444444",
        va="bottom",
    )
    handles = [
        Line2D(
            [0],
            [0],
            marker="o",
            color="none",
            markerfacecolor=colour,
            markeredgecolor=colour,
            label=plant,
        )
        for plant, colour in colours.items()
    ] + [
        Line2D(
            [0],
            [0],
            marker=markers[route],
            color="#333333",
            linestyle="None",
            label=label,
        )
        for route, label in labels.items()
    ]
    ax.legend(
        handles=handles,
        frameon=False,
        fontsize=8,
        loc="center left",
        bbox_to_anchor=(1.01, 0.5),
    )
    fig.tight_layout(rect=(0, 0.10, 0.82, 1))
    fig.savefig(PLOT_ROOT / "scale_unit_cost_vs_demand.png", dpi=300)
    fig.savefig(PLOT_ROOT / "scale_unit_cost_vs_demand.pdf")
    plt.close(fig)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--allow-incomplete",
        action="store_true",
        help="Write draft outputs from available runs instead of requiring all six S2 cases.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    best, hubs, availability = build_outputs()
    missing = availability[availability["status"] != "available"]
    if not args.allow_incomplete and not missing.empty:
        cases = ", ".join(
            f"{row.delivery_case}/{row.substitution_pct}%"
            for row in missing.itertuples(index=False)
        )
        raise FileNotFoundError(f"Incomplete S2 scale matrix: {cases}")
    changes = build_scale_change_table(best)
    RESULT_ROOT.mkdir(parents=True, exist_ok=True)
    best.to_csv(RESULT_ROOT / "scale_spatial_best_site_table.csv", index=False)
    changes.to_csv(RESULT_ROOT / "scale_change_30_to_100.csv", index=False)
    hubs.to_csv(RESULT_ROOT / "scale_common_location_proxy.csv", index=False)
    availability.to_csv(RESULT_ROOT / "scale_run_availability.csv", index=False)
    make_figure(best)
    print(f"Wrote {len(best)} best-site rows and {len(hubs)} co-location rows")
    print(availability.to_string(index=False))


if __name__ == "__main__":
    main()
