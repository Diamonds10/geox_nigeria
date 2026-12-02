"""Build audited Chapter 2 water-source and access-proxy sensitivities."""

from __future__ import annotations

import math
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

from build_chapter2_scale_spatial_results import (
    CANONICAL_PLANT,
    ROOT,
    ROUTES,
    SUBSTITUTIONS,
    cracker_lookup,
    demand_series,
    nh3_mass_ratio,
    result_path,
    terminal_lookup,
    transport_mode,
)


RESULT_ROOT = ROOT / "results" / "chapter2"
PLOT_ROOT = ROOT / "plots" / "chapter2"
SOURCE_SCENARIOS = {
    "least_cost": {"column": "Lowest water cost", "max_ocean_km": None},
    "freshwater_only": {"column": "Freshwater costs", "max_ocean_km": None},
    "ocean_only": {"column": "Ocean water costs", "max_ocean_km": None},
    "coastal_desalination_50km": {
        "column": "Ocean water costs",
        "max_ocean_km": 50.0,
    },
}
COMMODITY_WATER_L_PER_KG = {"h2_25bar": 21.0, "nh3_carrier": 3.717}


def access_class(distance_km: pd.Series, source: str) -> pd.Categorical:
    labels = [
        "intersects mapped feature",
        "0-10 km",
        "10-50 km",
        ">50 km",
    ]
    values = pd.cut(
        distance_km,
        bins=[-1e-12, 1e-12, 10, 50, np.inf],
        labels=labels,
        include_lowest=True,
        right=True,
    )
    values = values.cat.rename_categories(
        [f"{source}: {label}" for label in labels]
    )
    return values


def useful_h2_costs(
    frame: gpd.GeoDataFrame,
    route: str,
    plant: str,
    substitution: int,
    source_column: str,
    crackers: dict[tuple[str, int], float],
    terminals: dict[tuple[str, int], float],
) -> pd.Series:
    commodity = (
        pd.to_numeric(frame[f"{plant} lowest cost"], errors="coerce")
        - pd.to_numeric(frame["Lowest water cost"], errors="coerce")
        + pd.to_numeric(frame[source_column], errors="coerce")
    )
    if route == "h2_25bar":
        return commodity
    canonical = CANONICAL_PLANT[plant]
    key = (canonical, substitution)
    return commodity * nh3_mass_ratio() + crackers[key] + terminals[key]


def build_sensitivity() -> tuple[pd.DataFrame, pd.DataFrame, gpd.GeoDataFrame]:
    crackers = cracker_lookup()
    terminals = terminal_lookup()
    rows: list[dict] = []
    availability: list[dict] = []

    base_map = gpd.read_file(ROOT / "data" / "NG" / "hex_final_NG.geojson")
    base_map["nearest_freshwater_feature_km"] = base_map[
        ["waterbody_dist", "waterway_dist"]
    ].min(axis=1)
    base_map["freshwater_access_proxy_class"] = access_class(
        base_map["nearest_freshwater_feature_km"], "freshwater"
    ).astype(str)
    base_map["ocean_access_proxy_class"] = access_class(
        base_map["ocean_dist"], "ocean"
    ).astype(str)

    for route, route_data in ROUTES.items():
        pathway = str(route_data["pathway"])
        for substitution in SUBSTITUTIONS:
            path = result_path(route, substitution)
            availability.append(
                {
                    "delivery_case": route,
                    "substitution_pct": substitution,
                    "status": "available" if path.exists() else "missing",
                    "source_file": str(path.relative_to(ROOT)),
                }
            )
            if not path.exists():
                continue
            frame = gpd.read_file(path)
            if len(frame) != 552 or frame["h3_index"].nunique() != 552:
                raise ValueError(f"Invalid spatial coverage: {path}")

            for plant in route_data["model_plants"]:
                canonical = CANONICAL_PLANT.get(plant, plant)
                useful_demand = float(
                    demand_series("hydrogen", substitution).loc[canonical]
                )
                carrier_ratio = 1.0 if route == "h2_25bar" else nh3_mass_ratio()
                water_l_per_useful_h2 = (
                    COMMODITY_WATER_L_PER_KG[route] * carrier_ratio
                )
                scenario_rows: list[dict] = []
                for source_mode, scenario in SOURCE_SCENARIOS.items():
                    source_column = str(scenario["column"])
                    costs = useful_h2_costs(
                        frame,
                        route,
                        plant,
                        substitution,
                        source_column,
                        crackers,
                        terminals,
                    )
                    max_ocean_km = scenario["max_ocean_km"]
                    if max_ocean_km is not None:
                        costs = costs.where(frame["ocean_dist"] <= max_ocean_km)
                    finite = costs.map(math.isfinite)
                    if not finite.any():
                        scenario_rows.append(
                            {
                                "delivery_case": route,
                                "substitution_pct": substitution,
                                "plant": canonical,
                                "water_source_scenario": source_mode,
                                "scenario_status": "no_feasible_hexagon",
                                "best_h3_index": "",
                                "delivered_eur_per_kg_useful_h2": np.nan,
                                "water_eur_per_kg_commodity": np.nan,
                                "water_eur_per_kg_useful_h2": np.nan,
                                "water_l_per_kg_useful_h2": water_l_per_useful_h2,
                                "annual_useful_h2_kg": useful_demand,
                                "annual_water_m3": (
                                    useful_demand * water_l_per_useful_h2 / 1000
                                ),
                                "nearest_freshwater_feature_km": np.nan,
                                "ocean_distance_km": np.nan,
                                "transport_mode": "unavailable",
                                "source_file": str(path.relative_to(ROOT)),
                                "interpretation": (
                                    "No feasible production hexagon under the "
                                    "spatial water-source restriction."
                                ),
                            }
                        )
                        continue
                    best_index = costs[finite].idxmin()
                    source = frame.loc[best_index]
                    nearest_freshwater = min(
                        float(source["waterbody_dist"]),
                        float(source["waterway_dist"]),
                    )
                    scenario_rows.append(
                        {
                            "delivery_case": route,
                            "substitution_pct": substitution,
                            "plant": canonical,
                            "water_source_scenario": source_mode,
                            "scenario_status": "feasible",
                            "best_h3_index": source["h3_index"],
                            "delivered_eur_per_kg_useful_h2": float(
                                costs.loc[best_index]
                            ),
                            "water_eur_per_kg_commodity": float(
                                source[source_column]
                            ),
                            "water_eur_per_kg_useful_h2": float(
                                source[source_column]
                            )
                            * carrier_ratio,
                            "water_l_per_kg_useful_h2": water_l_per_useful_h2,
                            "annual_useful_h2_kg": useful_demand,
                            "annual_water_m3": (
                                useful_demand * water_l_per_useful_h2 / 1000
                            ),
                            "nearest_freshwater_feature_km": nearest_freshwater,
                            "ocean_distance_km": float(source["ocean_dist"]),
                            "transport_mode": transport_mode(source, plant),
                            "source_file": str(path.relative_to(ROOT)),
                            "interpretation": (
                                "Cost-and-distance proxy only; no abstraction "
                                "yield, seasonality, quality, permit, ecological "
                                "flow, or competing-use constraint."
                            ),
                        }
                    )
                baseline = next(
                    row
                    for row in scenario_rows
                    if row["water_source_scenario"] == "least_cost"
                )
                for row in scenario_rows:
                    row["cost_change_vs_least_cost_eur_per_kg"] = (
                        row["delivered_eur_per_kg_useful_h2"]
                        - baseline["delivered_eur_per_kg_useful_h2"]
                    )
                    row["cost_change_vs_least_cost_pct"] = 100 * (
                        row["delivered_eur_per_kg_useful_h2"]
                        / baseline["delivered_eur_per_kg_useful_h2"]
                        - 1
                    )
                    row["best_site_changed_vs_least_cost"] = (
                        row["best_h3_index"] != baseline["best_h3_index"]
                    )
                rows.extend(scenario_rows)

    return pd.DataFrame(rows), pd.DataFrame(availability), base_map


def make_figures(sensitivity: pd.DataFrame, access: gpd.GeoDataFrame) -> None:
    PLOT_ROOT.mkdir(parents=True, exist_ok=True)
    available = sensitivity[
        sensitivity["water_source_scenario"].isin(
            [
                "freshwater_only",
                "ocean_only",
                "coastal_desalination_50km",
            ]
        )
    ].copy()
    available["case"] = (
        available["delivery_case"]
        + ", "
        + available["substitution_pct"].astype(str)
        + "%"
    )
    plants = [
        "Obajana Cement",
        "Ibese Cement",
        "Obu Cement",
        "Kalambaina Cement",
    ]
    colours = {
        "freshwater_only": "#2a7f9e",
        "ocean_only": "#c65d3b",
        "coastal_desalination_50km": "#58488a",
    }
    fig, axes = plt.subplots(1, len(available["case"].unique()), figsize=(12, 4.6), sharey=True)
    axes = np.atleast_1d(axes)
    infeasible_marker_y = (
        available["delivered_eur_per_kg_useful_h2"].max(skipna=True) + 0.2
    )
    for ax, (case, group) in zip(axes, available.groupby("case", sort=False)):
        positions = np.arange(len(plants))
        for offset, mode in [
            (-0.22, "freshwater_only"),
            (0.0, "ocean_only"),
            (0.22, "coastal_desalination_50km"),
        ]:
            values = (
                group[group["water_source_scenario"] == mode]
                .set_index("plant")
                .reindex(plants)["delivered_eur_per_kg_useful_h2"]
            )
            ax.scatter(
                positions + offset,
                values,
                s=42,
                color=colours[mode],
                label=mode.replace("_", " "),
            )
        coastal = group[
            group["water_source_scenario"] == "coastal_desalination_50km"
        ].set_index("plant").reindex(plants)
        infeasible = coastal["scenario_status"].eq("no_feasible_hexagon")
        if infeasible.any():
            ax.scatter(
                positions[infeasible.to_numpy()],
                np.repeat(infeasible_marker_y, int(infeasible.sum())),
                marker="X",
                s=62,
                color=colours["coastal_desalination_50km"],
            )
        ax.set_title(case.replace("h2_25bar", "Direct H2").replace("nh3_carrier", "NH3 carrier"))
        ax.set_xticks(positions, [p.replace(" Cement", "") for p in plants], rotation=45, ha="right")
        ax.grid(axis="y", color="#dddddd", linewidth=0.8)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Delivered cost (EUR/kg useful H2)")
    display_labels = {
        "freshwater_only": "freshwater proxy",
        "ocean_only": "ocean water, unrestricted distance",
        "coastal_desalination_50km": "coastal desalination (within 50 km)",
    }
    handles = [
        Line2D(
            [0],
            [0],
            marker="o",
            linestyle="None",
            color=colour,
            label=display_labels[mode],
        )
        for mode, colour in colours.items()
    ] + [
        Line2D(
            [0],
            [0],
            marker="X",
            linestyle="None",
            color=colours["coastal_desalination_50km"],
            label="no feasible coastal hexagon",
        )
    ]
    fig.legend(handles=handles, loc="upper center", ncol=2, frameon=False)
    fig.tight_layout(rect=(0, 0, 1, 0.90))
    fig.savefig(PLOT_ROOT / "water_source_cost_sensitivity.png", dpi=300)
    fig.savefig(PLOT_ROOT / "water_source_cost_sensitivity.pdf")
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(10.5, 5.2))
    access.plot(
        column="nearest_freshwater_feature_km",
        cmap="YlGnBu",
        legend=True,
        ax=axes[0],
        legend_kwds={"label": "Distance (km)", "shrink": 0.72},
    )
    access.plot(
        column="ocean_dist",
        cmap="YlOrRd",
        legend=True,
        ax=axes[1],
        legend_kwds={"label": "Distance (km)", "shrink": 0.72},
    )
    axes[0].set_title("Nearest mapped freshwater feature")
    axes[1].set_title("Ocean access proxy")
    for ax in axes:
        ax.set_axis_off()
    fig.text(
        0.5,
        0.025,
        "Screening distances only; intersection does not establish abstraction availability.",
        ha="center",
        fontsize=9,
        color="#444444",
    )
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(PLOT_ROOT / "water_access_distance_proxy.png", dpi=300)
    fig.savefig(PLOT_ROOT / "water_access_distance_proxy.pdf")
    plt.close(fig)


def main() -> None:
    sensitivity, availability, access = build_sensitivity()
    RESULT_ROOT.mkdir(parents=True, exist_ok=True)
    sensitivity.to_csv(RESULT_ROOT / "water_source_sensitivity.csv", index=False)
    availability.to_csv(
        RESULT_ROOT / "water_sensitivity_run_availability.csv", index=False
    )
    access.drop(columns="geometry").to_csv(
        RESULT_ROOT / "water_access_proxy_by_hexagon.csv", index=False
    )
    access.to_file(
        RESULT_ROOT / "water_access_proxy_by_hexagon.geojson",
        driver="GeoJSON",
    )
    make_figures(sensitivity, access)
    print(f"Wrote {len(sensitivity)} water-sensitivity rows")
    print(availability.to_string(index=False))


if __name__ == "__main__":
    main()
