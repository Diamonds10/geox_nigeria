"""Figure for sub-question 4: how the cost of capital shapes cost and location.

Written for a non-specialist reader. 30% substitution, four-plant averages
unless stated.

a  Why the cost of capital matters: average delivered cost split into production,
   transport and NH3 reconversion at 6.4%, 9.4% and 16.3% interest. Solar,
   wind and electrolysers are paid for up front, so production cost rises
   steeply with the cost of capital; transport rises less.
b  Finance against the other tested factors (tornado): change from the central
   cost (S2, 9.4%) when each factor is moved from its low to its high tested
   value, with the input values written at the bar ends.
c  Where direct H2 comes from at 6.4% (green) and 16.3% (pink): source
   hexagons labelled with their production cost.
d  Table: source, production, transport and delivered cost per plant.

Writes results/chapter2/cost_driver_swings_S2.csv (per plant) and
results/chapter2/finance_tornado_S2.csv (four-plant averages).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from chapter2_style import (  # noqa: E402
    COMPONENT_COLOUR, GRID, INK, INK2, PAGE_WIDTH_IN, PLANTS, RESULTS, ROOT, ROUTE_COLOUR, ROUTE_LABEL,
    compact_style, footnote, grid_x, grid_y, headline, save,
)
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

RATES = {"S4": 6.4, "S2": 9.4, "S3": 13.3, "S1": 16.3}
CHEAP, DEAR = "S4", "S1"
# Egli et al. (2025) scenario structure: general interest-rate environment x risk allocation.
SCEN_LABEL = {"S4": "6.4%\nlow rate,\nde-risked", "S2": "9.4%\nhigh rate,\nde-risked*",
              "S3": "13.3%\nlow rate,\nprivate", "S1": "16.3%\nhigh rate,\nprivate"}
CHEAP_COLOUR, DEAR_COLOUR = "#1a1a19", "#d55181"   # readable on the viridis production-cost background
FINANCE_HIGHLIGHT = "#efeafb"
ZONE_FILL = {"North East": "#f7dcc6", "North West": "#f4e7b4", "North Central": "#dceac2",
             "South West": "#cbe6dc", "South South": "#ddd3ee", "South East": "#cfdff3"}
ZONE_ABBR = {"North East": "NE", "North West": "NW", "North Central": "NC", "South West": "SW",
             "South South": "SS", "South East": "SE"}


def core() -> pd.DataFrame:
    c = pd.read_csv(RESULTS / "comparable_delivered_h2_core.csv")
    c["short"] = c.plant.str.split().str[0]
    return c


def tornado_table(c: pd.DataFrame) -> pd.DataFrame:
    """Low and high delivered cost per factor, route and plant (30%, S2 base)."""
    base = c[(c.finance_scenario == "S2") & (c.substitution_pct == 30)].set_index(["delivery_case", "short"])
    central = base.total_eur_per_kg_useful_h2
    rows = []

    def add(factor, low_label, high_label, route, plant, low, high):
        rows.append({"factor": factor, "low_input": low_label, "high_input": high_label, "delivery_case": route,
                     "plant": plant, "central": central[(route, plant)], "low": low, "high": high})

    fin = c[c.substitution_pct == 30].pivot_table(index=["delivery_case", "short"], columns="finance_scenario",
                                                  values="total_eur_per_kg_useful_h2")
    for (route, plant), r in fin.iterrows():
        add("Cost of capital", "6.4%", "16.3%", route, plant, r[CHEAP], r[DEAR])
    m = pd.read_csv(RESULTS / "zone_plant_matrix_S2.csv")
    m = m[(m.substitution_pct == 30) & (m.circuity_factor == 1.0) & (m["mode"] != "infeasible")]
    for (route, plant), g in m.groupby(["delivery_case", "plant"]):
        add("Where hydrogen is produced", "best zone", "worst zone", route, plant, g.total.min(), g.total.max())
    crack = pd.read_csv(RESULTS / "route_ranking_by_cracker_case.csv")
    crack = crack[(crack.finance_scenario == "S2") & (crack.substitution_pct == 30)]
    crack["short"] = crack.plant.str.split().str[0]
    for plant, g in crack.groupby("short"):
        v = g.set_index("cracker_case")
        add("Ammonia cracker technology", "best case", "conservative", "nh3_carrier", plant,
            v.loc["CG_OPT", "nh3_total_eur_per_kg_useful_h2"], v.loc["PURE_CONSERVATIVE", "nh3_total_eur_per_kg_useful_h2"])
        first = g.iloc[0]
        add("Pipeline building cost", "low", "high", "h2_25bar", plant,
            first.direct_h2_min_across_pipeline_cases, first.direct_h2_max_across_pipeline_cases)
        add("Receiving terminal cost", "low", "high", "nh3_carrier", plant,
            v.loc["PURE_CENTRAL", "nh3_min_across_terminal_cases"], v.loc["PURE_CENTRAL", "nh3_max_across_terminal_cases"])
    ren = pd.read_csv(RESULTS / "renewable_capex_2030_sensitivity.csv")
    ren = ren[(ren.finance_scenario == "S2") & (ren.substitution_pct == 30)]
    for r in ren.itertuples():
        plant = r.plant.split()[0]
        cen = central[(r.delivery_case, plant)]
        add("Solar and wind prices", "2030", "today", r.delivery_case, plant, cen + r.change_eur_per_kg_useful_h2, cen)
    circ = pd.read_csv(RESULTS / "circuity_sensitivity_S2.csv")
    circ = circ[circ.substitution_pct == 30].pivot_table(index=["delivery_case", "plant"], columns="circuity_factor",
                                                         values="total")
    for (route, plant), r in circ.iterrows():
        add("Longer real routes", "straight", "x1.4", route, plant, r[1.0], r[1.4])
    per_plant = pd.DataFrame(rows)
    per_plant.assign(swing_eur_per_kg=per_plant.high - per_plant.low).to_csv(
        RESULTS / "cost_driver_swings_S2.csv", index=False, float_format="%.4f")
    avg = per_plant.groupby(["factor", "low_input", "high_input", "delivery_case"], as_index=False)[
        ["central", "low", "high"]].mean()
    avg.to_csv(RESULTS / "finance_tornado_S2.csv", index=False, float_format="%.4f")
    return avg


def panel_split(ax, c):
    d = c[c.substitution_pct == 30].copy()
    d["production"] = d.production_eur_per_kg_useful_h2 + d.water_eur_per_kg_useful_h2
    d["transport"] = d.transport_and_conversion_eur_per_kg_useful_h2
    d["reconversion"] = d.reconversion_eur_per_kg_useful_h2 + d.receiving_storage_and_vaporisation_eur_per_kg_useful_h2
    avg = d.groupby(["delivery_case", "finance_scenario"])[["production", "transport", "reconversion"]].mean()
    parts = [("production", COMPONENT_COLOUR["production"], "Production (solar, wind, electrolyser, storage)"),
             ("transport", COMPONENT_COLOUR["transport"], "Transport"),
             ("reconversion", COMPONENT_COLOUR["cracking"], "NH3 cracking and terminal")]
    xs, labels = [], []
    for i, route in enumerate(("h2_25bar", "nh3_carrier")):
        for j, scen in enumerate((CHEAP, "S2", "S3", DEAR)):
            x = i * 4.6 + j * 1.0
            bottom = 0.0
            for key, colour, label in parts:
                v = avg.loc[(route, scen), key]
                if v > 1e-6:
                    ax.bar(x, v, 0.8, bottom=bottom, color=colour, edgecolor="white", linewidth=0.8,
                           label=label if (i, j) == (1, 0) else None)
                bottom += v
            ax.text(x, bottom + 0.15, f"€{bottom:.1f}", ha="center", fontsize=6.8, fontweight="bold", color=INK)
            xs.append(x)
            labels.append(f"{RATES[scen]}%" + ("*" if scen == "S2" else ""))
        ax.text(i * 4.6 + 1.5, -1.5, ROUTE_LABEL[route], ha="center", fontsize=7.2, fontweight="bold",
                color=ROUTE_COLOUR[route])
    prod = avg.production
    rise = (prod[("h2_25bar", DEAR)] / prod[("h2_25bar", CHEAP)] - 1) * 100
    trans = avg.transport
    t_rise = (trans[("h2_25bar", DEAR)] / trans[("h2_25bar", CHEAP)] - 1) * 100
    ax.set_xticks(xs, labels, fontsize=5.8)
    ax.set_ylim(0, 18.5)
    ax.set_ylabel("Hydrogen cost at the kiln (EUR/kg)")
    ax.set_xlabel("Cost of capital (Egli et al., 2025 finance scenarios)", labelpad=14)
    grid_y(ax)
    ax.legend(fontsize=6.2, loc="upper left")
    ax.text(0.02, 0.85, f"From 6.4% to 16.3%:\nproduction cost +{rise:.0f}% (paid up front);\n"
            f"direct-H2 transport +{t_rise:.0f}%, mainly because\nsupply moves to more distant sites (b)",
            transform=ax.transAxes, fontsize=6.2, color=INK2, va="top", ha="left")
    ax.set_title("a  Production is paid up front, so a higher\n    cost of capital raises it most")


FACTOR_LABEL = {
    "Cost of capital": "Cost of capital\n6.4% → 16.3%",
    "Where hydrogen is produced": "Where hydrogen is produced\nbest → worst zone",
    "Ammonia cracker technology": "Ammonia cracker (NH3 only)\nbest case → conservative",
    "Solar and wind prices": "Solar and wind costs\n2030 projection → today",
    "Longer real routes": "Longer real routes\nstraight line → +40% distance",
    "Pipeline building cost": "Pipeline building cost (H2)\nlow → high",
    "Receiving terminal cost": "NH3 receiving terminal\nlow → high",
}


def panel_tornado(ax, tor):
    order = tor.assign(span=tor.high - tor.low).groupby("factor").span.max().sort_values().index.tolist()
    top_factor = order[-1]
    ax.axhspan(len(order) - 1.5, len(order) - 0.5, color=FINANCE_HIGHLIGHT, zorder=0)
    for y, factor in enumerate(order):
        for route, dy in (("h2_25bar", 0.19), ("nh3_carrier", -0.19)):
            r = tor[(tor.factor == factor) & (tor.delivery_case == route)]
            if r.empty:
                continue
            r = r.iloc[0]
            lo, hi = r.low - r.central, r.high - r.central
            ax.barh(y + dy, hi - lo, 0.36, left=lo, color=ROUTE_COLOUR[route], edgecolor="white", linewidth=0.8,
                    zorder=3)
            if lo < -0.05:
                ax.text(lo - 0.07, y + dy, f"{lo:+.1f}", ha="right", va="center", fontsize=5.9, color=INK,
                        fontweight="bold" if factor == top_factor else "normal")
            if hi > 0.05:
                ax.text(hi + 0.07, y + dy, f"{hi:+.1f}", ha="left", va="center", fontsize=5.9, color=INK,
                        fontweight="bold" if factor == top_factor else "normal")
    ax.axvline(0, color=INK, linewidth=1.2, zorder=4)
    ax.text(0, -0.85, "baseline cost\n(9.4%, best site)", ha="center", va="top", fontsize=5.6, color=INK2)
    top = len(order) - 0.15
    for x0, x1, text, ha in ((-0.1, -1.0, "cheaper", "right"), (0.1, 1.0, "dearer", "left")):
        ax.annotate("", xy=(x1, top), xytext=(x0, top), arrowprops=dict(arrowstyle="->", color=INK2, linewidth=0.9))
        ax.text(x1 + (-0.05 if ha == "right" else 0.05), top, text, ha=ha, va="center", fontsize=6.2, color=INK2)
    labels = [FACTOR_LABEL.get(f, f) for f in order]
    ax.set_yticks(range(len(order)), labels, fontsize=6.3)
    for tick, f in zip(ax.get_yticklabels(), order):
        if f == top_factor:
            tick.set_fontweight("bold")
            tick.set_color(INK)
    ax.set_xlim(-2.6, 4.6)
    ax.set_ylim(-1.5, len(order) + 0.1)
    ax.set_xlabel("Change from the baseline cost (EUR/kg), four-plant average")
    grid_x(ax)
    central = tor.groupby("delivery_case").central.first()
    ax.legend(handles=[Patch(color=ROUTE_COLOUR["h2_25bar"], label=f"Direct H2 (baseline €{central['h2_25bar']:.2f}/kg)"),
                       Patch(color=ROUTE_COLOUR["nh3_carrier"], label=f"NH3 carrier (baseline €{central['nh3_carrier']:.2f}/kg)")],
              fontsize=6.2, loc="lower right", frameon=True, facecolor="white", edgecolor=GRID, framealpha=1)
    ax.set_title("a  Change in delivered cost when each factor moves across its tested range\n"
                 "    (bars: change in EUR/kg when each factor goes from its first to its second value)")


def panel_map(ax, c, hexes, plants):
    import geopandas as gpd
    import matplotlib.patheffects as pe
    from chapter2_geo import smoothed_zone_shapes

    zones = smoothed_zone_shapes()
    # Background as in Figures 3 and 4: direct-H2 source cost at the central 9.4% rate.
    from matplotlib.colors import Normalize
    env = pd.read_csv(RESULTS / "production_envelope_by_hex_S2.csv")
    feasible = env[env.feasible]
    lo, hi = np.nanpercentile(feasible.source_cost_eur_per_kg_useful_h2, [1, 97])
    norm = Normalize(vmin=lo, vmax=hi)
    h2 = hexes.merge(env[env["product"] == "hydrogen"], on="h3_index")
    h2[~h2.feasible].plot(ax=ax, color="#d9d8d3", edgecolor="none")
    h2[h2.feasible].plot(ax=ax, column="source_cost_eur_per_kg_useful_h2", cmap="viridis_r", norm=norm,
                         edgecolor="none")
    zones.boundary.plot(ax=ax, color="white", linewidth=1.4)
    zones.boundary.plot(ax=ax, color=INK2, linewidth=0.5)
    cax = ax.inset_axes([0.0, 0.02, 0.24, 0.022])
    bar = plt.colorbar(plt.cm.ScalarMappable(norm=norm, cmap="viridis_r"), cax=cax, orientation="horizontal",
                       extend="max")
    bar.ax.tick_params(labelsize=6.5, length=2, pad=1)
    bar.set_label("Background: direct-H2 production\ncost at 9.4% (EUR/kg)", fontsize=5.8)
    cax.xaxis.set_label_position("top")
    for zone, (x, y) in {"North West": (6.3, 11.6), "North East": (12.2, 11.0), "North Central": (8.9, 9.0),
                         "South West": (3.9, 8.1), "South South": (6.1, 5.0), "South East": (7.9, 5.6)}.items():
        ax.text(x, y, ZONE_ABBR[zone], fontsize=6.4, color="white", ha="center", fontweight="bold", zorder=1)
    geom = hexes.set_index("h3_index").geometry
    centroid = geom.representative_point()
    halo = [pe.withStroke(linewidth=2, foreground="white")]
    rows = c[(c.delivery_case == "h2_25bar") & (c.substitution_pct == 30)]
    labelled = {}
    for scen, colour, offset in ((DEAR, DEAR_COLOUR, 0.08), (CHEAP, CHEAP_COLOUR, -0.08)):
        for r in rows[rows.finance_scenario == scen].itertuples():
            plant = plants.loc[r.short]
            gpd.GeoSeries([geom[r.best_h3_index]]).plot(ax=ax, color=colour, edgecolor="white", linewidth=0.8,
                                                        zorder=4, alpha=0.95)
            src = centroid[r.best_h3_index]
            if r.transport_and_conversion_eur_per_kg_useful_h2 > 1e-9:
                ax.plot([src.x, plant.longitude + offset], [src.y, plant.latitude + offset], color=colour,
                        linewidth=1.6, linestyle="-" if r.selected_transport_mode == "pipeline" else (0, (4, 2)),
                        zorder=3, path_effects=[pe.Stroke(linewidth=3.0, foreground="white"), pe.Normal()])
            entry = labelled.setdefault((r.best_h3_index, scen),
                                        [src, r.production_eur_per_kg_useful_h2 + r.water_eur_per_kg_useful_h2,
                                         colour, []])
            entry[3].append(r.short + (" (on site)" if r.transport_and_conversion_eur_per_kg_useful_h2 <= 1e-9 else ""))
    # Northern sources are crowded: put their labels in two rows above the map with leader lines.
    items = []
    for (h3, scen), (src, prod, colour, served) in labelled.items():
        names = sorted(served, key=lambda n: PLANTS.index(n.split()[0]))
        text = (f"€{prod:.1f}, on site at {names[0].split()[0]}" if len(names) == 1 and names[0].endswith("(on site)")
                else f"€{prod:.1f} → {', '.join(names)}")
        items.append((src, text, colour))
    north = sorted([it for it in items if it[0].y > 12.0], key=lambda it: it[0].x)
    rows_end = {0: 2.3, 1: 2.3, 2: 2.3}
    for k, (src, text, colour) in enumerate(north):
        row = k % 3
        width = 0.155 * len(text)
        x0 = max(src.x - width / 2, rows_end[row] + 0.2)
        rows_end[row] = x0 + width
        ty = {0: 15.55, 1: 15.05, 2: 14.55}[row]
        ax.plot([x0 + width / 2, src.x], [ty - 0.17, src.y + 0.12], color="#8a8984", linewidth=0.7,
                linestyle=(0, (1, 1.5)), zorder=7)  # label pointer, not a delivery route
        ax.text(x0, ty, text, ha="left", va="center", fontsize=6.1, color=colour, fontweight="bold", zorder=8,
                path_effects=halo)
    for src, text, colour in items:
        if src.y <= 12.0:
            ax.text(src.x + 0.4, src.y, text, ha="left", va="center", fontsize=6.1, color=colour,
                    fontweight="bold", zorder=8, path_effects=halo)
    for name, plant in plants.iterrows():
        ax.plot(plant.longitude, plant.latitude, marker="^", markersize=7, color="white", markeredgecolor=INK,
                markeredgewidth=1.0, zorder=6)
        dx, dy, ha = {"Kalambaina": (-0.3, -0.5, "right"), "Obajana": (0.35, 0.1, "left"),
                      "Obu": (-0.35, -0.3, "right"), "Ibese": (0.3, 0.25, "left")}[name]
        ax.text(plant.longitude + dx, plant.latitude + dy, name, fontsize=6.8, fontweight="bold", ha=ha,
                va="center", color=INK, zorder=7, path_effects=halo)
    ax.legend(handles=[
        Line2D([], [], color=CHEAP_COLOUR, linewidth=1.6, label="Low cost of capital (6.4%)"),
        Line2D([], [], color=DEAR_COLOUR, linewidth=1.6, label="High cost of capital (16.3%)"),
        Line2D([], [], color=INK2, linewidth=1.4, label="Pipeline"),
        Line2D([], [], color=INK2, linewidth=1.4, linestyle=(0, (4, 2)), label="Truck"),
        Line2D([], [], marker="h", color=INK2, markeredgecolor="white", markersize=7, linestyle="none",
               label="Source site (coloured by case); tag: production\ncost per kg → plants it supplies"),
        Line2D([], [], marker="^", color="white", markeredgecolor=INK, markersize=6, linestyle="none",
               label="Cement plant (demand)"),
        Line2D([], [], color="#8a8984", linewidth=0.8, linestyle=(0, (1, 1.5)), label="Tag pointer (not a route)"),
        Patch(facecolor="#d9d8d3", edgecolor="none", label="No feasible design (coastal wetland and water)"),
    ], fontsize=6, loc="upper center", frameon=False, ncol=2, bbox_to_anchor=(0.5, 0.0), labelspacing=0.35,
        columnspacing=1.2, handlelength=2.0)
    ax.set_xlim(2.3, 15.0)
    ax.set_ylim(3.9, 15.85)
    ax.set_axis_off()
    ax.set_aspect("equal")
    ax.set_title("b  A low cost of capital pulls direct-H2 supply closer to the plants")


def panel_table(ax, c, zones):
    import geopandas as gpd

    ax.set_axis_off()
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    rows = c[(c.delivery_case == "h2_25bar") & (c.substitution_pct == 30)].set_index(["finance_scenario", "short"])
    cols = {CHEAP: 0.15, DEAR: 0.6}
    offs = [0.0, 0.21, 0.285, 0.36]
    ax.text(cols[CHEAP], 0.97, "Low cost of capital (6.4%)", fontsize=7.2, fontweight="bold", color=CHEAP_COLOUR)
    ax.text(cols[DEAR], 0.97, "High cost of capital (16.3%)", fontsize=7.2, fontweight="bold", color=DEAR_COLOUR)
    ax.text(0, 0.91, "Plant", fontsize=6.2, color=INK2)
    for scen in (CHEAP, DEAR):
        for o, h in zip(offs, ["Source", "Prod.", "Trans.", "Total"]):
            ax.text(cols[scen] + o, 0.91, h, fontsize=6.2, color=INK2)
    ax.plot([0, 1], [0.885, 0.885], color=INK2, linewidth=0.8)
    paths = {}
    for i, plant in enumerate(PLANTS):
        y = 0.83 - i * 0.075
        ax.text(0, y, plant, fontsize=6.6, fontweight="bold", color=INK, va="center")
        for scen in (CHEAP, DEAR):
            r = rows.loc[(scen, plant)]
            local = r.transport_and_conversion_eur_per_kg_useful_h2 <= 1e-9
            if scen not in paths:
                paths[scen] = gpd.read_file(
                    ROOT / "results" / "chapter2" / "nature_2023_eur" / "h2_25bar" / scen / "30pct"
                    / f"hex_total_cost_NG_2023_hydrogen_nature_2023_eur_h2_25bar_{scen}_R0_30pct.geojson"
                ).set_index("h3_index")
            km = paths[scen].loc[r.best_h3_index, f"{r.plant} distance to demand (km)"]
            mode = "on site" if local else f"{'pipe' if r.selected_transport_mode == 'pipeline' else 'truck'} {km:,.0f} km"
            vals = [f"{ZONE_ABBR[zones[r.best_h3_index]]}, {mode}",
                    f"{r.production_eur_per_kg_useful_h2 + r.water_eur_per_kg_useful_h2:.2f}",
                    f"{r.transport_and_conversion_eur_per_kg_useful_h2:.2f}", f"{r.total_eur_per_kg_useful_h2:.2f}"]
            for o, v in zip(offs, vals):
                ax.text(cols[scen] + o, y, v, fontsize=6.2, color=INK, va="center",
                        fontweight="bold" if o == offs[-1] else "normal")
        ax.plot([0, 1], [y - 0.037, y - 0.037], color=GRID, linewidth=0.6)
    ax.text(0, 0.47, "Why the sources move", fontsize=6.8, fontweight="bold", color=INK)
    ax.text(0, 0.42,
            "Production is paid for up front, so it costs most when capital is\n"
            "expensive. Plants then source from the very best northern sites\n"
            "and truck the hydrogen, because the production saving outweighs\n"
            "the haulage. When capital is cheap, production costs fall and the\n"
            "gap between sites narrows, so a pipeline to a nearer site becomes\n"
            "the better deal (Obajana, Ibese).\n\n"
            "NH3 route: always the same North East site, by truck, at every\n"
            "cost of capital, because ammonia is cheap to transport.",
            fontsize=6.2, color=INK2, va="top", linespacing=1.45)
    ax.set_title("b  Direct-H2 supply per plant (EUR/kg)", loc="left")


FINANCE_NOTE = ("30% substitution. Cost of capital: project-level weighted average cost of debt and equity for Nigeria, "
                "from the four finance scenarios of Egli et al. (2025), which combine a high or low general interest-rate "
                "environment with private or de-risked financing. *9.4% (high-rate, de-risked) is this study's modelling "
                "baseline. ")
SITE_NOTE = ("Least-cost direct-H2 source for each plant; distances are straight-line. Plant design at a given site does "
             "not change with the cost of capital by construction (6.4%, 13.3% and 16.3% are derived from the 9.4% "
             "solution); only the choice of site and transport does.")


def main() -> None:
    import geopandas as gpd

    compact_style()
    c = core()
    tor = tornado_table(c)
    print(tor.round(2).to_string(index=False))
    hexes = gpd.read_file(ROOT / "data" / "NG" / "hex_final_NG.geojson")[["h3_index", "geometry"]]
    zones = pd.read_csv(RESULTS / "production_envelope_by_hex_S2.csv").drop_duplicates("h3_index").set_index(
        "h3_index").zone
    plants = pd.read_csv(ROOT / "parameters" / "NG" / "cement" / "chapter2_demand_basis.csv")
    plants["short"] = plants.plant.str.split().str[0]
    plants = plants.set_index("short")

    # Main figure: why finance matters (a) and where it moves supply (b).
    fig = plt.figure(figsize=(PAGE_WIDTH_IN, 4.9))
    grid = fig.add_gridspec(1, 2, width_ratios=[0.8, 1.2], wspace=0.08, left=0.06, right=1.0, top=0.92, bottom=0.12)
    panel_split(fig.add_subplot(grid[0]), c)
    panel_map(fig.add_subplot(grid[1]), c, hexes, plants)
    fin = tor[(tor.factor == "Cost of capital")].set_index("delivery_case")
    footnote(fig, FINANCE_NOTE + "Scenarios: 6.4% low rate, de-risked; 13.3% low rate, private; 16.3% high rate, "
             "private. Of the factors tested, the cost of capital moves the four-plant average cost the most "
             f"(direct H2 €{fin.loc['h2_25bar', 'low']:.1f}-{fin.loc['h2_25bar', 'high']:.1f}/kg, NH3 "
             f"€{fin.loc['nh3_carrier', 'low']:.1f}-{fin.loc['nh3_carrier', 'high']:.1f}/kg; Figure S5). b: " + SITE_NOTE
             + " Per-plant sources and costs are tabulated in Figure S5.")
    headline(fig, "The cost of capital nearly doubles the price of hydrogen and moves where direct hydrogen is made",
             gap_in=0.1, fontsize=8.5)
    save(fig, "finance_and_cost_drivers_S2")

    # Supplementary: the tornado and the per-plant source table.
    fig = plt.figure(figsize=(PAGE_WIDTH_IN, 6.4))
    grid = fig.add_gridspec(2, 1, height_ratios=[1, 0.95], hspace=0.3, left=0.27, right=0.98, top=0.93, bottom=0.04)
    panel_tornado(fig.add_subplot(grid[0]), tor)
    table_ax = fig.add_axes([0.0, 0.03, 1.0, 0.42])
    panel_table(table_ax, c, zones)
    footnote(fig, FINANCE_NOTE + "a: each bar shows how far the four-plant average cost moves when one factor goes from "
             "its low to its high tested value, all else at baseline; the tested ranges differ in width, so the ranking "
             "applies to these ranges. One-sided tests: 2030 solar and wind costs (cheaper only) and longer real routes, "
             "which multiply the straight-line distances by 1.4 (dearer only). b: " + SITE_NOTE)
    headline(fig, "The cost of capital moves the price more than any other tested factor", gap_in=0.1, fontsize=8.5)
    save(fig, "finance_drivers_detail_S2")


if __name__ == "__main__":
    main()
