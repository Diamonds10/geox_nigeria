"""Figure 2: integrated framework, from cement output to green hydrogen demand.

a  A coloured flow (chevrons) with the four-plant totals at 30% substitution
   (nameplate): cement -> clinker -> kiln heat -> heat from H2 -> H2 demand;
   below it, the two supply routes modelled by GeoX (direct H2; NH3 with
   cracking), with the delivery step marked. CO2 avoided is shown in Figure 6.
b  The four plants on the Figure 3 production-cost background, labelled with
   their H2 demand range (30-100% substitution); grey hexagons have no
   feasible design.
c  H2 demand of the four plants, grouped by substitution level (30, 60, 100%).

Reads results/chapter2/cement_demand_baseline.csv.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from chapter2_style import (  # noqa: E402
    GRID, INK, INK2, PLANTS, RESULTS, ROOT, ROUTE_COLOUR, apply_style, footer, grid_x, save,
)
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Patch, Polygon  # noqa: E402

COMPANY_COLOUR = {"Dangote Cement": "#6250d6", "BUA Cement": "#1baf7a"}
# Flow colours: material (grey) -> heat (warm) -> green hydrogen (green).
FLOW = ["#8a8984", "#a3a29d", "#e34948", "#eb6834", "#1f9a5a"]
NO_DESIGN = "#d9d8d3"  # hexagons with no feasible production design
# Plant shades within each company colour: darker for the larger plant.
PLANT_SHADE = {"Obajana": "#4b3bb3", "Ibese": "#9d92e6", "Obu": "#12865e", "Kalambaina": "#7dd3b0"}


def chevron(ax, x, y, w, h, colour, first=False, tip=0.025):
    notch = 0 if first else tip
    pts = [(x, y), (x + w, y), (x + w + tip, y + h / 2), (x + w, y + h), (x, y + h), (x + notch, y + h / 2)]
    ax.add_patch(Polygon(pts, closed=True, facecolor=colour, edgecolor="white", linewidth=1.2))


def panel_flow(ax, demand):
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_axis_off()
    t = demand[(demand.production_basis == "nameplate") & (demand.substitution_pct == 30)].sum(numeric_only=True)
    observed = demand[(demand.production_basis == "observed_output_proxy")
                      & (demand.substitution_pct == 30)].sum(numeric_only=True)
    steps = [
        ("Cement", f"{t.cement_output_t_per_year / 1e6:.1f}", "Mt/yr", "four plants,\nnameplate"),
        ("Clinker", f"{t.clinker_output_t_per_year / 1e6:.1f}", "Mt/yr", "x clinker ratio\n0.73-0.91"),
        ("Kiln fuel heat", f"{t.kiln_heat_gj_per_year / 1e6:.0f}", "PJ/yr", "x 3.2-3.4 GJ\nper t clinker"),
        ("Heat from green H2", f"{t.substituted_heat_gj_per_year / 1e6:.0f}", "PJ/yr", "x 30% share\n(also 60, 100%)"),
        ("Green hydrogen", f"{t.h2_demand_kg_per_year / 1e6:.0f}", "kt H2/yr",
         f"0.12 GJ/kg H2 (LHV)\n2023 output: {observed.h2_demand_kg_per_year / 1e6:.0f} kt/yr"),
    ]
    w, h, y = 0.182, 0.36, 0.53
    for i, (name, value, unit, note) in enumerate(steps):
        x = 0.0 + i * (w + 0.013)
        chevron(ax, x, y, w, h, FLOW[i], first=(i == 0))
        cx = x + w / 2 + (0.006 if i else 0)
        ax.text(cx, y + h * 0.8, name, ha="center", va="center", fontsize=7, color="white", fontweight="bold",
                linespacing=1.0)
        ax.text(cx, y + h * 0.47, value, ha="center", va="center", fontsize=12, color="white", fontweight="bold")
        ax.text(cx, y + h * 0.17, unit, ha="center", va="center", fontsize=6.6, color="white")
        ax.text(cx, y - 0.03, note, ha="center", va="top", fontsize=6.3, color=INK2, linespacing=1.2)
    # Supply lanes: from hydrogen demand back to production, two routes.
    lane_y = {"h2_25bar": 0.135, "nh3_carrier": 0.0}
    lanes = {
        "h2_25bar": ["Solar + wind", "Electrolyser\n+ H2 storage", "Truck (500 bar)\nor pipeline", "Kiln gate"],
        "nh3_carrier": ["Solar + wind", "Electrolyser\n+ NH3 synthesis", "NH3 truck\n+ storage", "Cracker\n→ kiln gate"],
    }
    x0, bw, gap = 0.20, 0.135, 0.028
    # Column header over the delivery step, shared by both routes.
    deliver_x = x0 + 2 * (bw + gap) + bw / 2
    ax.text(deliver_x, lane_y["h2_25bar"] + 0.115, "Delivered by", ha="center", va="bottom", fontsize=6.8,
            color=INK, fontweight="bold", style="italic")
    for route, steps_r in lanes.items():
        colour = ROUTE_COLOUR[route]
        yy = lane_y[route]
        ax.text(x0 - 0.012, yy + 0.05, "Direct green H2" if route == "h2_25bar" else "Green NH3 carrier", ha="right",
                va="center", fontsize=7, color=colour, fontweight="bold")
        for k, label in enumerate(steps_r):
            xx = x0 + k * (bw + gap)
            ax.add_patch(FancyBboxPatch((xx, yy), bw, 0.1, boxstyle="round,pad=0.004,rounding_size=0.012",
                                        facecolor=colour, edgecolor="white", linewidth=1.2, alpha=0.92))
            ax.text(xx + bw / 2, yy + 0.05, label, ha="center", va="center", fontsize=6.3, color="white",
                    fontweight="bold", linespacing=1.15)
            if k < len(steps_r) - 1:
                ax.annotate("", xy=(xx + bw + gap - 0.002, yy + 0.05), xytext=(xx + bw + 0.002, yy + 0.05),
                            arrowprops=dict(arrowstyle="-|>", color=colour, linewidth=0.9, mutation_scale=7))
    end_x = x0 + 4 * (bw + gap) - gap
    ax.text(end_x + 0.012, 0.12, "Least-cost source among\n552 hexagons, 2023\nhourly weather (GeoX);\nsee Figs 3-7",
            fontsize=6.3, color=INK2, va="center", linespacing=1.25)
    ax.text(0.0, 0.99, "Demand: what the kilns need", fontsize=7.2, color=INK, fontweight="bold", va="top")
    ax.text(0.0, 0.3, "Supply: how it gets there", fontsize=7.2, color=INK, fontweight="bold", va="top")
    ax.set_title("a  From cement to green hydrogen: nameplate upper bound at 30% thermal substitution")


def panel_map(ax, demand, hexes, plants):
    import geopandas as gpd  # noqa: F401
    import matplotlib.patheffects as pe
    from matplotlib.colors import Normalize
    from chapter2_geo import GEO_ZONE, state_shapes

    env = pd.read_csv(RESULTS / "production_envelope_by_hex_S2.csv")
    feasible = env[env.feasible]
    lo, hi = np.nanpercentile(feasible.source_cost_eur_per_kg_useful_h2, [1, 97])
    norm = Normalize(vmin=lo, vmax=hi)
    h2 = hexes.merge(env[env["product"] == "hydrogen"], on="h3_index")
    h2[~h2.feasible].plot(ax=ax, color=NO_DESIGN, edgecolor="none")
    h2[h2.feasible].plot(ax=ax, column="source_cost_eur_per_kg_useful_h2", cmap="viridis_r", norm=norm,
                         edgecolor="none")
    states = state_shapes()
    states["zone"] = states.state.map(GEO_ZONE)
    zones = states.dissolve("zone")
    map_crs = zones.crs
    zones = zones.to_crs(zones.estimate_utm_crs())
    zones["geometry"] = zones.buffer(3_000).buffer(-3_000).simplify(3_000)
    zones = zones.to_crs(map_crs)
    zones.boundary.plot(ax=ax, color="white", linewidth=0.9)
    zones.boundary.plot(ax=ax, color="#52514e", linewidth=0.35)
    halo = [pe.withStroke(linewidth=2, foreground="white")]
    n = demand[demand.production_basis == "nameplate"].copy()
    n["short"] = n.plant.str.split().str[0]
    # One marker per plant in its panel-c colour; demand by level is read from panel c.
    for plant in PLANTS:
        g = n[n.short == plant].set_index("substitution_pct")
        p = plants.loc[plant]
        ax.scatter(p.longitude, p.latitude, s=46, facecolor=PLANT_SHADE[plant], edgecolor="white",
                   linewidth=1.0, zorder=6)
        ux, uy, ha, va = {"Kalambaina": (1, 0, "left", "center"), "Obajana": (1, 0.35, "left", "center"),
                          "Obu": (1, -0.35, "left", "center"), "Ibese": (0, 1, "center", "bottom")}[plant]
        norm_ = (ux ** 2 + uy ** 2) ** 0.5
        gap = 6
        ax.annotate(
            f"{plant} ({g.loc[30].company.split()[0]})\n{g.loc[30].h2_demand_kg_per_year / 1e6:.0f}-{g.loc[100].h2_demand_kg_per_year / 1e6:.0f} kt H2/yr",
            (p.longitude, p.latitude), xytext=(gap * ux / norm_, gap * uy / norm_), textcoords="offset points",
            ha=ha, va=va, fontsize=6, fontweight="bold", color=INK, path_effects=halo, zorder=8)
    handles = [
        Line2D([], [], marker="o", color=INK2, linestyle="none", markersize=5, markeredgecolor="white",
               label="Cement plant (colour as in c);\nH2 demand at 30-100%"),
        Patch(facecolor=NO_DESIGN, edgecolor="none", label="No feasible design\n(coastal wetland and water)"),
    ]
    ax.legend(handles=handles, fontsize=6.0, loc="lower right", frameon=True, facecolor="white", edgecolor=GRID,
              framealpha=1, borderpad=0.4, labelspacing=0.5, handletextpad=0.4, bbox_to_anchor=(1.03, -0.03))
    cax = ax.inset_axes([0.05, 0.08, 0.3, 0.028])
    bar = plt.colorbar(plt.cm.ScalarMappable(norm=norm, cmap="viridis_r"), cax=cax, orientation="horizontal",
                       extend="max")
    bar.ax.tick_params(labelsize=6.2, length=2, pad=1)
    bar.set_label(f"Direct-H2 production cost\n(EUR/kg; darkest {hi:.1f} or more)", fontsize=6.0, labelpad=1.5)
    cax.xaxis.set_label_position("bottom")
    ax.set_xlim(2.3, 15.0)
    ax.set_ylim(3.0, 14.2)
    ax.set_axis_off()
    ax.set_aspect("equal")
    ax.set_title("b  Demand in the south and centre; cheap supply in the north")


def panel_bars(ax, demand):
    """c: four plants' H2 demand grouped by substitution level."""
    n = demand[demand.production_basis == "nameplate"].copy()
    n["short"] = n.plant.str.split().str[0]
    # Plants from smallest to largest demand within each group.
    order = n[n.substitution_pct == 30].sort_values("h2_demand_kg_per_year").short.tolist()
    levels = (30, 60, 100)
    width = 0.19
    offsets = (np.arange(len(PLANTS)) - (len(PLANTS) - 1) / 2) * (width + 0.02)
    for offset, plant in zip(offsets, order):
        g = n[n.short == plant].set_index("substitution_pct")
        kt = [g.loc[level].h2_demand_kg_per_year / 1e6 for level in levels]
        x = np.arange(len(levels)) + offset
        ax.bar(x, kt, width, color=PLANT_SHADE[plant], edgecolor="white", linewidth=0.8, label=plant)
        for xi, v in zip(x, kt):
            ax.text(xi, v + 4, f"{v:.0f}", ha="center", va="bottom", fontsize=5.6, color=INK)
    tot = n.groupby("substitution_pct").h2_demand_kg_per_year.sum() / 1e6
    for xi, level in enumerate(levels):
        group_top = n[n.substitution_pct == level].h2_demand_kg_per_year.max() / 1e6
        ax.text(xi, group_top + 24, f"Total {tot[level]:.0f} kt", ha="center", va="bottom", fontsize=6.2,
                color=INK, fontweight="bold")
    ax.set_xticks(np.arange(len(levels)), ["30%", "60%\n(analytical)", "100%\n(analytical)"], fontsize=6.4)
    ax.tick_params(axis="x", length=0)
    ax.set_xlabel("Share of kiln fuel heat replaced by hydrogen")
    ax.set_ylabel("Green hydrogen demand (kt H2/yr)")
    ax.set_ylim(0, 420)
    ax.grid(axis="y", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    info = n[n.substitution_pct == 30].set_index("short")
    handles = [plt.Rectangle((0, 0), 1, 1, color=PLANT_SHADE[p]) for p in order]
    labels = [f"{p} ({info.loc[p].company.split()[0]}; {info.loc[p].cement_output_t_per_year / 1e6:.1f} Mt cement)"
              for p in order]
    ax.legend(handles, labels, fontsize=5.6, loc="upper left", frameon=True, facecolor="white", edgecolor=GRID,
              handlelength=1.1, labelspacing=0.3, borderpad=0.4)
    ax.set_title("c  Nameplate hydrogen demand by substitution level")


def main() -> None:
    import geopandas as gpd

    apply_style()
    demand = pd.read_csv(RESULTS / "cement_demand_baseline.csv")
    hexes = gpd.read_file(ROOT / "data" / "NG" / "hex_final_NG.geojson")[["h3_index", "geometry"]]
    plants = pd.read_csv(ROOT / "parameters" / "NG" / "cement" / "chapter2_demand_basis.csv")
    plants["short"] = plants.plant.str.split().str[0]
    plants = plants.set_index("short")
    plt.rcParams.update({"font.size": 6.5, "axes.titlesize": 7.4, "axes.labelsize": 6.4,
                         "xtick.labelsize": 6, "ytick.labelsize": 6, "axes.linewidth": 0.6})
    fig = plt.figure(figsize=(7.48, 6.0))
    grid = fig.add_gridspec(2, 2, height_ratios=[0.78, 1], width_ratios=[1, 1], hspace=0.16, wspace=0.2,
                            left=0.0, right=0.995, top=0.93, bottom=0.12)
    panel_flow(fig.add_subplot(grid[0, :]), demand)
    panel_map(fig.add_subplot(grid[1, 0]), demand, hexes, plants)
    panel_bars(fig.add_subplot(grid[1, 1]), demand)
    fig.text(0.0, 0.0,
             "Nameplate capacity is an upper-bound case; 2023 output is a company-level utilisation proxy. Hydrogen replaces fuel heat 1:1 "
             "(LHV);\nburner and heat-transfer penalties are not modelled. Dangote: company clinker ratio and kiln heat "
             "(3.43 GJ/t clinker); BUA: 2023\ncompany report (3.21 GJ/t). 60% and 100% are analytical cases.",
             fontsize=6.5, color=INK2, va="bottom", linespacing=1.3)
    fig.text(0.0, 0.995, "Cement demand sits in the south and centre; low-cost green hydrogen production is in the north",
             ha="left", va="top", fontsize=8.5, fontweight="bold", color=INK)
    save(fig, "framework_and_demand")


if __name__ == "__main__":
    main()
