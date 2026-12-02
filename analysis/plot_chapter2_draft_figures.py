"""Draft Chapter 2 figures from audited tables only (S2 endpoints).

Every value is read from validated outputs; nothing is hard-coded. Energy
accounting is LHV throughout (inherited from the audited tables). NH3 totals and
MAC figures are deliberately excluded: NH3 receiving-terminal pricing is being
added in the comparison builder, and MAC figures are produced by
``analysis/build_chapter2_validated_mac.py``.

Outputs go to ``plots/chapter2/audited_draft/`` and are drafts until the core
matrix is complete.
"""

from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402


ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results" / "chapter2"
OUT = ROOT / "plots" / "chapter2" / "audited_draft"

PLANTS = ["Obajana Cement", "Ibese Cement", "Obu Cement", "Kalambaina Cement"]
PLANT_COLOURS = {  # validated categorical slots 1-4 (adjacent pairlist, light)
    "Obajana Cement": "#2a78d6",
    "Ibese Cement": "#eb6834",
    "Obu Cement": "#1baf7a",
    "Kalambaina Cement": "#eda100",
}
INK, INK2, MUTED, GRID, SURFACE = "#0b0b0b", "#52514e", "#8a8984", "#e6e5e0", "#fcfcfb"
# Single-hue sequential ramp, truncated so the costliest cells stay visibly
# distinct from the surface (dark = cheap, light = expensive).
SEQUENTIAL = matplotlib.colors.LinearSegmentedColormap.from_list(
    "blues_truncated", plt.cm.Blues_r(np.linspace(0.0, 0.78, 256))
)

plt.rcParams.update(
    {
        "figure.facecolor": SURFACE,
        "axes.facecolor": SURFACE,
        "savefig.facecolor": SURFACE,
        "axes.edgecolor": MUTED,
        "axes.labelcolor": INK2,
        "xtick.color": INK2,
        "ytick.color": INK2,
        "text.color": INK,
        "axes.grid": False,
        "font.size": 9,
        "axes.titlesize": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
    }
)


def short(plant: str) -> str:
    return plant.split()[0]


def save(fig, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(OUT / f"{name}.{ext}", dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved plots/chapter2/audited_draft/{name}.png/.pdf")


def direct_path(substitution: str) -> Path:
    return (
        RESULTS / "nature_2023_eur" / "h2_25bar" / "S2" / substitution
        / f"hex_total_cost_NG_2023_hydrogen_nature_2023_eur_h2_25bar_S2_R0_{substitution}.geojson"
    )


def plant_points() -> dict[str, tuple[float, float]]:
    demand = pd.read_excel(
        ROOT / "parameters" / "NG" / "hydrogen" / "demand_parameters_30pct_25bar.xlsx",
        index_col="Demand center",
    )
    return {p: (demand.loc[p, "Lon [deg]"], demand.loc[p, "Lat [deg]"]) for p in PLANTS}


def spatial_maps(substitution: str) -> None:
    gdf = gpd.read_file(direct_path(substitution))
    points = plant_points()
    columns = [f"{p} lowest cost" for p in PLANTS]
    values = pd.concat([gdf[c] for c in columns]).dropna()
    vmin, vmax = np.floor(values.min()), np.ceil(values.quantile(0.95))
    fig, axes = plt.subplots(2, 2, figsize=(8.2, 7.4))
    for ax, plant in zip(axes.flat, PLANTS):
        column = f"{plant} lowest cost"
        feasible = gdf[gdf[column].notna()]
        infeasible = gdf[gdf[column].isna()]
        if not infeasible.empty:
            infeasible.plot(ax=ax, color=SURFACE, edgecolor=INK2, linewidth=0.4, hatch="xxxx")
        feasible.plot(
            ax=ax, column=column, cmap=SEQUENTIAL, vmin=vmin, vmax=vmax,
            edgecolor=SURFACE, linewidth=0.2,
        )
        best = feasible.loc[feasible[column].idxmin()]
        centroid = best.geometry.centroid
        lon, lat = points[plant]
        ax.plot([centroid.x, lon], [centroid.y, lat], color=INK, linewidth=1, linestyle=(0, (3, 2)))
        ax.plot(centroid.x, centroid.y, marker="*", markersize=11, color=INK, markeredgecolor=SURFACE)
        ax.plot(lon, lat, marker="^", markersize=8, color=PLANT_COLOURS[plant], markeredgecolor=INK)
        mode = (
            "pipeline"
            if np.isclose(best[column], best[f"{plant} pipeline total cost"])
            else "500-bar truck"
        )
        ax.set_title(
            f"{short(plant)}: EUR {best[column]:.2f}/kg, {mode}, "
            f"{best[f'{plant} distance to demand (km)']:.0f} km",
            loc="left", color=INK,
        )
        ax.set_axis_off()
    mappable = plt.cm.ScalarMappable(cmap=SEQUENTIAL, norm=plt.Normalize(vmin, vmax))
    bar = fig.colorbar(mappable, ax=axes, orientation="horizontal", fraction=0.04, pad=0.03)
    bar.set_label("Delivered direct-H2 cost (EUR/kg H2); cells above the 95th percentile take the lightest colour")
    fig.suptitle(
        f"Direct H2 at the kiln boundary, S2, {substitution.replace('pct', '%')} substitution "
        "(star: least-cost site; triangle: plant; hatched: infeasible)",
        x=0.02, ha="left", fontsize=10,
    )
    save(fig, f"direct_h2_spatial_S2_{substitution}")


def pipeline_bounds() -> None:
    frame = pd.read_csv(RESULTS / "pipeline_cost_bounds.csv")
    if "finance_scenario" in frame.columns:
        frame = frame[frame.finance_scenario == "S2"]
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4), sharey=True)
    for ax, pct in zip(axes, (30, 100)):
        data = frame[frame.substitution_pct == pct]
        for y, plant in enumerate(PLANTS):
            rows = data[data.plant == plant].set_index("case")["delivered_eur_per_kg_h2"]
            ax.plot([rows["ehb_low"], rows["ehb_high"]], [y, y], color=INK2, linewidth=2, solid_capstyle="round")
            core = rows["nigeria_2023"] if "nigeria_2023" in rows else rows["ehb_central"]
            ax.plot(core, y, "o", markersize=8, color=PLANT_COLOURS[plant], markeredgecolor=INK, zorder=3)
            ax.plot(rows["pipeline_max_200km"], y + 0.22, "s", markersize=6, markerfacecolor="none", markeredgecolor=INK2)
            ax.plot(rows["trucking_only"], y - 0.22, "D", markersize=6, markerfacecolor="none", markeredgecolor=INK2)
        ax.set_title(f"S2, {pct}% substitution", loc="left")
        ax.set_xlabel("Delivered direct-H2 cost (EUR/kg H2)")
        ax.grid(axis="x", color=GRID, linewidth=0.6)
        ax.set_axisbelow(True)
    axes[0].set_yticks(range(len(PLANTS)), [short(p) for p in PLANTS])
    axes[0].invert_yaxis()
    handles = [
        plt.Line2D([], [], color=INK2, linewidth=2, label="EHB 2021 low to high pipeline CAPEX"),
        plt.Line2D([], [], marker="o", linestyle="", color=MUTED, markeredgecolor=INK, label="Nigeria pipeline CAPEX (core)"),
        plt.Line2D([], [], marker="s", linestyle="", markerfacecolor="none", markeredgecolor=INK2, label="Pipelines only up to 200 km"),
        plt.Line2D([], [], marker="D", linestyle="", markerfacecolor="none", markeredgecolor=INK2, label="Trucking only"),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=4, frameon=False, bbox_to_anchor=(0.5, -0.08))
    fig.suptitle("Direct-H2 delivered cost under pipeline-cost and pipeline-length bounds", x=0.02, ha="left")
    save(fig, "direct_h2_pipeline_bounds_S2")


def renewable_2030() -> None:
    frame = pd.read_csv(RESULTS / "renewable_capex_2030_sensitivity.csv")
    data = frame[frame.delivery_case == "h2_25bar"]
    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    labels = []
    y = 0
    for pct in (30, 100):
        for plant in PLANTS:
            row = data[(data.substitution_pct == pct) & (data.plant == plant)].iloc[0]
            ax.plot([row.revalued_best_commodity_cost, row.base_commodity_cost], [y, y], color=GRID, linewidth=3, zorder=1)
            ax.plot(row.base_commodity_cost, y, "o", markersize=8, color="#2a78d6", markeredgecolor=SURFACE, zorder=3)
            ax.plot(row.revalued_best_commodity_cost, y, "o", markersize=8, color="#eb6834", markeredgecolor=SURFACE, zorder=3)
            ax.text(row.base_commodity_cost + 0.06, y, f"{row.change_pct:.0f}%", va="center", color=INK2, fontsize=8)
            labels.append(f"{short(plant)}, {pct}%")
            y += 1
        y += 0.5
    ticks = [i for i in range(4)] + [i + 4.5 for i in range(4)]
    ax.set_yticks(ticks, labels)
    ax.invert_yaxis()
    ax.set_xlabel("Delivered direct-H2 cost (EUR/kg H2)")
    ax.grid(axis="x", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.legend(
        handles=[
            plt.Line2D([], [], marker="o", linestyle="", color="#2a78d6", label="Audited S2 (2023 CAPEX)"),
            plt.Line2D([], [], marker="o", linestyle="", color="#eb6834", label="2030 solar and wind CAPEX, fixed design"),
        ],
        loc="lower center", bbox_to_anchor=(0.5, -0.38), ncol=2, frameon=False,
    )
    ax.set_title("2030 renewable CAPEX sensitivity, direct H2 (upper bound: designs not re-optimised)", loc="left")
    save(fig, "direct_h2_2030_capex_sensitivity_S2")


def abatement() -> None:
    frame = pd.read_csv(RESULTS / "combustion_abatement_summary.csv")
    data = frame[frame.counterfactual == "petcoke_benchmark"]
    fig, ax = plt.subplots(figsize=(5.6, 3.4))
    width = 0.36
    for offset, basis, colour, label in (
        (-width / 2, "nameplate", "#2a78d6", "Nameplate capacity"),
        (width / 2, "observed_output_proxy", "#eb6834", "Observed-output proxy"),
    ):
        rows = data[data.production_basis == basis].sort_values("substitution_pct")
        x = np.arange(len(rows)) + offset
        ax.bar(x, rows.combustion_co2_avoided_mt_per_year, width=width - 0.02, color=colour, label=label)
        for xi, value in zip(x, rows.combustion_co2_avoided_mt_per_year):
            ax.text(xi, value + 0.12, f"{value:.2f}", ha="center", color=INK2, fontsize=8)
    ax.set_ylim(0, data.combustion_co2_avoided_mt_per_year.max() * 1.12)
    ax.set_xticks(range(3), ["30%", "60%", "100%"])
    ax.set_xlabel("Kiln thermal substitution (LHV basis)")
    ax.set_ylabel("Avoided combustion CO2 (Mt/yr)")
    ax.grid(axis="y", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="upper left")
    ax.set_title("Four-plant combustion abatement vs petcoke (calcination CO2 excluded)", loc="left")
    save(fig, "combustion_abatement_petcoke")


def main() -> None:
    spatial_maps("30pct")
    spatial_maps("100pct")
    pipeline_bounds()
    renewable_2030()
    abatement()


if __name__ == "__main__":
    main()
