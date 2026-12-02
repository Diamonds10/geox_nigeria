"""Build final Chapter 2 result figures from the complete audited tables."""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.transforms  # noqa: E402,F401
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402


ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results" / "chapter2"
OUT = ROOT / "plots" / "chapter2" / "archive" / "retired_audited_final"
PLANTS = ("Obajana Cement", "Ibese Cement", "Obu Cement", "Kalambaina Cement")
NH3_PLANTS = {
    "Obajana Cement": "Obajana Cement (Kogi)",
    "Ibese Cement": "Ibese Cement (Ogun)",
    "Obu Cement": "Obu Cement (Edo)",
    "Kalambaina Cement": "Kalambaina Cement (Sokoto)",
}
ROUTE_LABELS = {"h2_25bar": "Direct H2", "nh3_carrier": "NH3-mediated H2"}
ROUTE_COLOURS = {"h2_25bar": "#1f77b4", "nh3_carrier": "#d95f02"}
PLANT_COLOURS = {
    "Obajana Cement": "#2667a6",
    "Ibese Cement": "#d55e00",
    "Obu Cement": "#17875d",
    "Kalambaina Cement": "#9a6b00",
}
SCENARIO_ORDER = ("S4", "S2", "S3", "S1")
SCENARIO_LABELS = {
    "S4": "S4\n6.4%",
    "S2": "S2\n9.4%",
    "S3": "S3\n13.3%",
    "S1": "S1\n16.3%",
}

plt.rcParams.update(
    {
        "font.size": 9,
        "axes.titlesize": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.facecolor": "white",
        "savefig.facecolor": "white",
    }
)


def save(fig: plt.Figure, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for extension in ("png", "pdf"):
        fig.savefig(OUT / f"{name}.{extension}", dpi=300, bbox_inches="tight")
    plt.close(fig)


def load_core() -> pd.DataFrame:
    frame = pd.read_csv(RESULTS / "comparable_delivered_h2_core.csv")
    keys = ["delivery_case", "finance_scenario", "substitution_pct", "plant"]
    if len(frame) != 96 or frame[keys].drop_duplicates().shape[0] != 96:
        raise ValueError("Final figures require the complete 96-row core table")
    return frame


def finance_figure(core: pd.DataFrame) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(11.2, 3.5), sharey=True)
    x = np.arange(len(SCENARIO_ORDER))
    for ax, substitution in zip(axes, (30, 60, 100)):
        selected = core[core["substitution_pct"] == substitution]
        for route in ROUTE_LABELS:
            route_data = selected[selected["delivery_case"] == route]
            grouped = route_data.groupby("finance_scenario")[
                "total_eur_per_kg_useful_h2"
            ]
            means = grouped.mean().reindex(SCENARIO_ORDER)
            lows = grouped.min().reindex(SCENARIO_ORDER)
            highs = grouped.max().reindex(SCENARIO_ORDER)
            ax.errorbar(
                x,
                means,
                yerr=np.vstack([means - lows, highs - means]),
                marker="o" if route == "h2_25bar" else "s",
                color=ROUTE_COLOURS[route],
                capsize=3,
                linewidth=1.5,
                label=ROUTE_LABELS[route],
            )
        ax.set_title(f"{substitution}% thermal substitution", loc="left")
        ax.set_xticks(x, [SCENARIO_LABELS[item] for item in SCENARIO_ORDER])
        ax.set_xlabel("Finance scenario and COC")
        ax.grid(axis="y", color="#dddddd", linewidth=0.7)
    axes[0].set_ylabel("Delivered cost (EUR/kg useful H2)")
    axes[-1].legend(frameon=False, loc="best")
    fig.suptitle("Finance effect on delivered useful-H2 cost (mean and plant range)", x=0.01, ha="left")
    fig.tight_layout()
    save(fig, "finance_scenario_delivered_cost")


def component_figure() -> None:
    frame = pd.read_csv(RESULTS / "comparable_delivered_h2_components.csv")
    selected = frame[
        (frame["finance_scenario"] == "S2")
        & (frame["substitution_pct"] == 30)
        & (frame["pricing_status"] == "priced")
    ].copy()
    components = (
        selected.pivot_table(
            index=["delivery_case", "plant"],
            columns="component",
            values="cost_eur_per_kg_useful_h2",
            aggfunc="sum",
        )
        .fillna(0)
    )
    order = [
        "production",
        "water",
        "transport_and_route_conversion",
        "cracker_capital_and_fixed_opex",
        "cracker_heat",
        "separation_electricity",
        "receiving_storage_and_vaporisation",
    ]
    colours = {
        "production": "#4c78a8",
        "water": "#72b7b2",
        "transport_and_route_conversion": "#f2cf5b",
        "cracker_capital_and_fixed_opex": "#e45756",
        "cracker_heat": "#b279a2",
        "separation_electricity": "#ff9da6",
        "receiving_storage_and_vaporisation": "#9d755d",
    }
    labels = {
        "production": "Production",
        "water": "Water",
        "transport_and_route_conversion": "Transport/conversion",
        "cracker_capital_and_fixed_opex": "Cracker CAPEX/fixed O&M",
        "cracker_heat": "Cracker heat",
        "separation_electricity": "H2 separation",
        "receiving_storage_and_vaporisation": "NH3 receiving terminal",
    }
    index = pd.MultiIndex.from_product([ROUTE_LABELS, PLANTS])
    components = components.reindex(index, fill_value=0)
    fig, ax = plt.subplots(figsize=(9.2, 4.2))
    bottom = np.zeros(len(components))
    # Leave a gap between the route groups so each group can carry one heading.
    route_of = [route for route, _ in components.index]
    group = np.array([list(ROUTE_LABELS).index(route) for route in route_of])
    xpos = np.arange(len(components)) + 0.6 * group
    for component in order:
        values = components.get(component, pd.Series(0, index=components.index)).to_numpy()
        ax.bar(xpos, values, bottom=bottom, color=colours[component], label=labels[component])
        bottom += values
    ax.set_xticks(xpos, [plant.split()[0] for _, plant in components.index])
    ax.set_ylim(0, bottom.max() * 1.08)
    heading_transform = matplotlib.transforms.blended_transform_factory(
        ax.transData, ax.transAxes
    )
    for index, route in enumerate(ROUTE_LABELS):
        centre = xpos[group == index].mean()
        ax.text(centre, -0.13, ROUTE_LABELS[route], transform=heading_transform,
                ha="center", va="top", fontsize=9, fontweight="bold")
    ax.set_ylabel("EUR/kg useful H2")
    ax.grid(axis="y", color="#dddddd", linewidth=0.7)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.24))
    ax.set_title("Delivered-cost components, S2 and 30% substitution", loc="left")
    fig.text(
        0.01,
        -0.03,
        "Common final buffer/regulator/burner equipment is outside the custody-transfer boundary; buffer and loss cases are reported separately.",
        fontsize=8,
        color="#555555",
    )
    fig.tight_layout()
    save(fig, "delivered_cost_components_S2_30pct")


def scale_figure(core: pd.DataFrame) -> None:
    selected = core[core["finance_scenario"] == "S2"]
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 3.7), sharey=True)
    for ax, route in zip(axes, ROUTE_LABELS):
        route_data = selected[selected["delivery_case"] == route]
        for plant in PLANTS:
            rows = route_data[route_data["plant"] == plant].sort_values("substitution_pct")
            ax.plot(
                rows["substitution_pct"],
                rows["total_eur_per_kg_useful_h2"],
                marker="o",
                color=PLANT_COLOURS[plant],
                label=plant.split()[0],
            )
        ax.set_xticks((30, 60, 100), ("30%", "60%", "100%"))
        ax.set_xlabel("Kiln thermal substitution")
        ax.set_title(ROUTE_LABELS[route], loc="left")
        ax.grid(axis="y", color="#dddddd", linewidth=0.7)
    axes[0].set_ylabel("Delivered cost (EUR/kg useful H2)")
    axes[-1].legend(frameon=False, loc="best")
    fig.suptitle("Demand-scale effect under S2 finance", x=0.01, ha="left")
    fig.tight_layout()
    save(fig, "scale_and_substitution_S2")


def uncertainty_figure() -> None:
    ranking = pd.read_csv(RESULTS / "route_ranking_by_cracker_case.csv")
    ranking = ranking[
        (ranking["finance_scenario"] == "S2")
        & (ranking["substitution_pct"] == 30)
        & (ranking["cracker_case"] == "PURE_CENTRAL")
    ].set_index("plant")
    boundary = pd.read_csv(RESULTS / "final_h2_boundary_sensitivity.csv")
    boundary = boundary[
        (boundary["finance_scenario"] == "S2")
        & (boundary["substitution_pct"] == 30)
        & (boundary["boundary_case"] != "CUSTODY_TRANSFER_BASE")
    ]
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.8))
    ax = axes[0]
    y = np.arange(len(PLANTS))
    for offset, route, low_col, central_col, high_col in (
        (-0.12, "h2_25bar", "direct_h2_min_across_pipeline_cases", "direct_h2_core_nigeria_eur_per_kg", "direct_h2_max_across_pipeline_cases"),
        (0.12, "nh3_carrier", "nh3_min_across_terminal_cases", "nh3_total_eur_per_kg_useful_h2", "nh3_max_across_terminal_cases"),
    ):
        rows = ranking.reindex(PLANTS)
        central = rows[central_col]
        ax.errorbar(
            central,
            y + offset,
            xerr=np.vstack([central - rows[low_col], rows[high_col] - central]),
            marker="o" if route == "h2_25bar" else "s",
            color=ROUTE_COLOURS[route],
            linestyle="none",
            capsize=3,
            label=ROUTE_LABELS[route],
        )
    ax.set_yticks(y, [plant.split()[0] for plant in PLANTS])
    ax.invert_yaxis()
    ax.set_xlabel("Delivered cost (EUR/kg useful H2)")
    ax.grid(axis="x", color="#dddddd", linewidth=0.7)
    ax.legend(frameon=False)
    ax.set_title("Route-specific infrastructure bounds", loc="left")
    ax = axes[1]
    case_labels = {
        "BUFFER_6H_LOSS_0P5": "6 h buffer, 0.5% loss",
        "BUFFER_24H_LOSS_2P0": "24 h buffer, 2% loss",
    }
    x = np.arange(len(case_labels))
    for route in ROUTE_LABELS:
        selected = boundary[boundary["delivery_case"] == route]
        grouped = selected.groupby("boundary_case")[
            "post_boundary_adder_eur_per_kg_useful_h2"
        ]
        means = grouped.mean().reindex(case_labels)
        lows = grouped.min().reindex(case_labels)
        highs = grouped.max().reindex(case_labels)
        offset = -0.08 if route == "h2_25bar" else 0.08
        ax.errorbar(
            x + offset,
            means,
            yerr=np.vstack([means - lows, highs - means]),
            marker="o" if route == "h2_25bar" else "s",
            color=ROUTE_COLOURS[route],
            capsize=3,
            linestyle="none",
            label=ROUTE_LABELS[route],
        )
    ax.set_xticks(x, [case_labels[item] for item in case_labels], rotation=12, ha="right")
    ax.set_ylabel("Adder above custody-transfer cost (EUR/kg useful H2)")
    ax.grid(axis="y", color="#dddddd", linewidth=0.7)
    ax.set_title("Common final-buffer and loss sensitivity", loc="left")
    ax.legend(frameon=False)
    fig.suptitle("Delivered-cost uncertainty, S2 and 30% substitution", x=0.01, ha="left")
    fig.tight_layout()
    save(fig, "route_cost_uncertainty_S2_30pct")


def spatial_figure(core: pd.DataFrame) -> None:
    demand = pd.read_excel(
        ROOT / "parameters" / "NG" / "hydrogen" / "demand_parameters_30pct_25bar.xlsx",
        index_col="Demand center",
    )
    route_frames: dict[str, tuple[gpd.GeoDataFrame, dict[str, pd.Series]]] = {}
    for route, pathway in (("h2_25bar", "hydrogen"), ("nh3_carrier", "ammonia")):
        path = RESULTS / "nature_2023_eur" / route / "S2" / "30pct" / (
            f"hex_total_cost_NG_2023_{pathway}_nature_2023_eur_{route}_S2_R0_30pct.geojson"
        )
        frame = gpd.read_file(path)
        costs: dict[str, pd.Series] = {}
        for plant in PLANTS:
            model_plant = plant if route == "h2_25bar" else NH3_PLANTS[plant]
            commodity = pd.to_numeric(frame[f"{model_plant} lowest cost"], errors="coerce")
            if route == "h2_25bar":
                costs[plant] = commodity
            else:
                row = core[
                    (core["delivery_case"] == route)
                    & (core["finance_scenario"] == "S2")
                    & (core["substitution_pct"] == 30)
                    & (core["plant"] == plant)
                ].iloc[0]
                costs[plant] = (
                    commodity * row["kg_nh3_per_kg_useful_h2"]
                    + row["reconversion_eur_per_kg_useful_h2"]
                    + row["receiving_storage_and_vaporisation_eur_per_kg_useful_h2"]
                )
        route_frames[route] = (frame, costs)

    all_values = pd.concat(
        [series for _, costs in route_frames.values() for series in costs.values()]
    ).dropna()
    vmin, vmax = float(all_values.quantile(0.02)), float(all_values.quantile(0.98))
    fig, axes = plt.subplots(2, 4, figsize=(12.2, 6.2))
    for row_index, route in enumerate(ROUTE_LABELS):
        frame, costs = route_frames[route]
        for column_index, plant in enumerate(PLANTS):
            ax = axes[row_index, column_index]
            plot_frame = frame.assign(useful_cost=costs[plant])
            plot_frame.plot(
                ax=ax,
                column="useful_cost",
                cmap="viridis_r",
                vmin=vmin,
                vmax=vmax,
                edgecolor="white",
                linewidth=0.15,
                missing_kwds={"color": "#eeeeee", "hatch": "////"},
            )
            best_index = costs[plant].idxmin()
            centroid = frame.loc[best_index].geometry.centroid
            ax.plot(centroid.x, centroid.y, marker="*", markersize=9, color="black")
            ax.plot(
                demand.loc[plant, "Lon [deg]"],
                demand.loc[plant, "Lat [deg]"],
                marker="^",
                markersize=6,
                color=PLANT_COLOURS[plant],
                markeredgecolor="black",
            )
            ax.set_title(f"{plant.split()[0]}: {costs[plant].min():.2f} EUR/kg", loc="left")
            ax.set_axis_off()
        axes[row_index, 0].text(
            -0.08,
            0.5,
            ROUTE_LABELS[route],
            transform=axes[row_index, 0].transAxes,
            rotation=90,
            va="center",
            ha="right",
            fontweight="bold",
        )
    scalar = plt.cm.ScalarMappable(norm=plt.Normalize(vmin, vmax), cmap="viridis_r")
    colourbar = fig.colorbar(scalar, ax=axes, orientation="horizontal", fraction=0.035, pad=0.03)
    colourbar.set_label("Delivered cost (EUR/kg useful H2); 2nd-98th percentile colour limits")
    fig.suptitle("Spatial delivered-cost comparison, S2 and 30% substitution", x=0.01, ha="left")
    save(fig, "spatial_delivered_cost_S2_30pct")


def main() -> None:
    core = load_core()
    finance_figure(core)
    component_figure()
    scale_figure(core)
    uncertainty_figure()
    spatial_figure(core)
    print(f"PASS: wrote final figures to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
