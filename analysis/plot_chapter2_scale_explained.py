"""Figure for the scale part of sub-question 1: what happens as the kilns use more hydrogen?

Written for a non-specialist reader. S2 finance (9.4%).

a  Delivered cost at 30, 60 and 100% thermal substitution for each plant and
   route; marker shows how direct H2 arrives (truck, pipeline, on site).
b  Why: transport cost per kg for a 700 km haul by truck and by pipeline as the
   yearly flow grows, from the GeoX cost functions; ticks mark each plant's
   flow at 30% and 100%.
c  Where direct H2 comes from at 30% (black) and 100% (pink), with production
   cost at each source and the plants it supplies.
d  Table: source, production, transport and delivered cost per plant.

Writes results/chapter2/scale_explained_S2.csv (plant-level cost split, used by
tests) and results/chapter2/scale_transport_curve_S2.csv (panel b curves). The
earlier technical version is plot_chapter2_scale_explained_technical.py.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from chapter2_style import (  # noqa: E402
    GRID, INK, INK2, PLANTS, RESULTS, ROOT, ROUTE_COLOUR, apply_style, footer, grid_y, save,
)
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

H2, NH3 = ROUTE_COLOUR["h2_25bar"], ROUTE_COLOUR["nh3_carrier"]
LOW, HIGH = 30, 100
LOW_COLOUR, HIGH_COLOUR = "#1a1a19", "#d55181"
ZONE_ABBR = {"North East": "NE", "North West": "NW", "North Central": "NC", "South West": "SW",
             "South South": "SS", "South East": "SE"}
HAUL_KM = 700


def core() -> pd.DataFrame:
    c = pd.read_csv(RESULTS / "comparable_delivered_h2_core.csv")
    c = c[c.finance_scenario == "S2"].copy()
    c["short"] = c.plant.str.split().str[0]
    c["mode"] = np.where(c.transport_and_conversion_eur_per_kg_useful_h2 <= 1e-9, "on site", c.selected_transport_mode)
    return c


def write_split(c: pd.DataFrame, zones: pd.Series) -> None:
    """Plant-level cost split and land-limit flag (kept for tests and the text)."""
    t = c.copy()
    t["zone"] = t.best_h3_index.map(zones).map(ZONE_ABBR)
    t["production_water"] = t.production_eur_per_kg_useful_h2 + t.water_eur_per_kg_useful_h2
    t["cracking_terminal"] = t.reconversion_eur_per_kg_useful_h2 + t.receiving_storage_and_vaporisation_eur_per_kg_useful_h2
    t = t.sort_values(["delivery_case", "short", "substitution_pct"])
    prev_site = t.groupby(["delivery_case", "short"]).best_h3_index.shift()
    prev_prod = t.groupby(["delivery_case", "short"]).production_eur_per_kg_useful_h2.shift()
    t["land_limit"] = (t.best_h3_index == prev_site) & (t.production_eur_per_kg_useful_h2 > prev_prod * 1.01)
    t["site_changed"] = prev_site.notna() & (t.best_h3_index != prev_site)
    out = t[["delivery_case", "short", "substitution_pct", "best_h3_index", "zone", "mode", "production_water",
             "transport_and_conversion_eur_per_kg_useful_h2", "cracking_terminal", "total_eur_per_kg_useful_h2",
             "site_changed", "land_limit"]].rename(columns={"short": "plant",
                                                            "transport_and_conversion_eur_per_kg_useful_h2": "transport"})
    out.to_csv(RESULTS / "scale_explained_S2.csv", index=False, float_format="%.4f")


def transport_curves() -> pd.DataFrame:
    import build_chapter2_zone_plant_matrix as zm  # reuses the GeoX cost functions with cached inputs

    gx = zm.gx
    country = pd.read_excel(ROOT / "parameters/NG/hydrogen/country_parameters_S2.xlsx", index_col="Country").iloc[0]
    elec, heat = country["Electricity price (euros/kWh)"], country["Heat price (euros/kWh)"]
    rate = country["Infrastructure interest rate"]
    tp = ROOT / "parameters/chapter2/transport_harmonised/hydrogen_transport_parameters.xlsx"
    cp = ROOT / "parameters/NG/hydrogen/conversion_parameters_chapter2.xlsx"
    rows = []
    for kt in np.linspace(20, 360, 69):
        q = kt * 1e6
        rows.append({
            "flow_kt_per_year": kt,
            "truck_eur_per_kg": gx.direct_h2_trucking_cost("25 bar", q, HAUL_KM, elec, heat, rate, cp, tp, "euros"),
            "pipeline_eur_per_kg": gx.cheapest_pipeline_strategy("25 bar", q, HAUL_KM, elec, heat, rate, cp,
                                                                 zm.PIPELINE["hydrogen"], "euros",
                                                                 elec_cost_grid=elec)[0],
        })
    out = pd.DataFrame(rows)
    out.to_csv(RESULTS / "scale_transport_curve_S2.csv", index=False, float_format="%.4f")
    return out


def panel_cost(ax, c):
    marker = {"trucking": ("o", "white"), "pipeline": ("o", None), "on site": ("D", None)}
    for route in ("nh3_carrier", "h2_25bar"):
        for plant in PLANTS:
            g = c[(c.delivery_case == route) & (c.short == plant)].sort_values("substitution_pct")
            colour = ROUTE_COLOUR[route]
            ax.plot(g.substitution_pct, g.total_eur_per_kg_useful_h2, color=colour, linewidth=1.8,
                    alpha=0.9 if route == "h2_25bar" else 0.6, zorder=3)
            for r in g.itertuples():
                if route == "h2_25bar":
                    shape, face = marker[r.mode]
                    ax.plot(r.substitution_pct, r.total_eur_per_kg_useful_h2, shape, markersize=8,
                            markerfacecolor=face or colour, markeredgecolor=colour, markeredgewidth=1.8, zorder=5)
                else:
                    ax.plot(r.substitution_pct, r.total_eur_per_kg_useful_h2, "s", markersize=5, color=colour,
                            zorder=4)
            last = g.iloc[-1]
            if route == "h2_25bar":
                nudge = {"Obu": 0.07, "Obajana": -0.07}.get(plant, 0.0)
                delta = last.total_eur_per_kg_useful_h2 - g.iloc[0].total_eur_per_kg_useful_h2
                ax.text(103, last.total_eur_per_kg_useful_h2 + nudge, f"{plant}  {delta:+.2f}".replace("-", "−"),
                        va="center", fontsize=8, color=INK)
    nh3_end = c[(c.delivery_case == "nh3_carrier") & (c.substitution_pct == HIGH)].set_index("short")
    nh3_start = c[(c.delivery_case == "nh3_carrier") & (c.substitution_pct == LOW)].set_index("short")
    d = (nh3_end.total_eur_per_kg_useful_h2 - nh3_start.total_eur_per_kg_useful_h2)
    ax.text(103, nh3_end.total_eur_per_kg_useful_h2.mean(),
            f"NH3, all four\n{d.min():+.2f} to {d.max():+.2f}".replace("-", "−"), va="center", fontsize=8, color=NH3)
    top = c[(c.delivery_case == "h2_25bar") & (c.substitution_pct == HIGH)].total_eur_per_kg_useful_h2.max()
    ax.text(103, top + 0.22, "Change,\n30% → 100%", va="bottom", fontsize=7.4, color=INK2)
    ob = c[(c.delivery_case == "h2_25bar") & (c.short == "Obajana")].set_index("substitution_pct").sort_index()
    rise = (ob.production_eur_per_kg_useful_h2 + ob.water_eur_per_kg_useful_h2).diff().loc[HIGH]
    ax.annotate(f"Obajana: its best site runs out of land\nat 100%: production +€{rise:.2f}/kg vs 60%",
                (HIGH, ob.loc[HIGH].total_eur_per_kg_useful_h2), xytext=(46, 9.12), fontsize=7.6, color=INK2,
                arrowprops=dict(arrowstyle="-", color=INK2, linewidth=0.7))
    ax.text(30, 7.12, "NH3: trucked from the same North East site at every level",
            fontsize=7.6, color=NH3, va="top")
    ax.set_xticks([30, 60, 100], ["30%", "60%", "100%"])
    ax.set_xlim(25, 124)
    ax.set_ylim(6.6, 9.3)
    ax.set_xlabel("Share of kiln heat supplied by hydrogen")
    ax.set_ylabel("Hydrogen cost at the kiln (EUR/kg)")
    grid_y(ax)
    ax.legend(handles=[
        Line2D([], [], color=H2, marker="o", markerfacecolor="white", markeredgewidth=1.8, label="Direct H2, by truck"),
        Line2D([], [], color=H2, marker="o", markeredgewidth=1.8, label="Direct H2, by pipeline"),
        Line2D([], [], color=H2, marker="D", markeredgewidth=1.8, linestyle="none", label="Direct H2, on site"),
        Line2D([], [], color=NH3, marker="s", markersize=5, alpha=0.8, label="NH3 carrier"),
    ], fontsize=7.6, loc="upper center", bbox_to_anchor=(0.5, -0.13), ncol=2, frameon=False)
    ax.text(0.0, 1.0, "Delivered cost at the kiln gate per plant; S2 baseline scenario", transform=ax.transAxes,
            fontsize=8, color=INK2, va="bottom")
    ax.set_title("a  More volume cuts direct-H2 cost, but NH3 stays cheaper\n"
                 "    at Obajana, Ibese and Obu", pad=16)


def panel_why(ax, curves, c):
    x, truck, pipe = curves.flow_kt_per_year, curves.truck_eur_per_kg, curves.pipeline_eur_per_kg
    cross = curves[pipe < truck].flow_kt_per_year.min()
    # Faded: the option that is never chosen at that volume. Bold: the cheaper option the model picks.
    ax.plot(x, truck, color=INK, linewidth=1.3, alpha=0.3)
    ax.plot(x, pipe, color=H2, linewidth=1.3, alpha=0.3)
    ax.plot(x.where(x <= cross), truck.where(x <= cross), color=INK, linewidth=3.0)
    ax.plot(x.where(x >= cross), pipe.where(x >= cross), color=H2, linewidth=3.0)
    ax.text(22, 2.2, "pipeline too costly\nat small volumes", fontsize=7.4, color=H2, alpha=0.8)
    ax.text(310, 1.8, "truck: no\nlonger chosen", fontsize=7.4, color=INK, alpha=0.55)
    ax.axvline(cross, color=INK2, linewidth=0.9, linestyle=(0, (3, 2)))
    ax.text(cross + 4, 3.4, f"pipeline cheaper above\n~{cross:.0f} kt/yr (this 700 km\nexample and model pipeline costs)", fontsize=7.6, color=INK2)
    demand = c[(c.delivery_case == "h2_25bar")].drop_duplicates(["short", "substitution_pct"])
    flows = pd.read_excel(ROOT / "parameters/NG/hydrogen/demand_parameters_30pct.xlsx", sheet_name="Demand centers",
                          index_col="Demand center")["Annual demand [kg/a]"] / 1e6
    on_site = set(c[(c.delivery_case == "h2_25bar") & (c["mode"] == "on site")]
                  .apply(lambda r: (r.short, r.substitution_pct), axis=1))
    ticks = []
    for plant in PLANTS:
        f30 = flows[[k for k in flows.index if k.startswith(plant)][0]]
        for sub, colour in ((LOW, LOW_COLOUR), (HIGH, HIGH_COLOUR)):
            if (plant, sub) not in on_site:  # supplied on site: nothing to haul
                ticks.append((f30 * sub / 30, plant, colour))
    for k, (f, plant, colour) in enumerate(sorted(ticks)):
        ax.plot([f, f], [0, 0.32], color=colour, linewidth=2.2)
        ax.text(f, 0.38 + 0.42 * (k % 2), plant, rotation=90, ha="center", va="bottom", fontsize=6.8, color=colour)
    jump = curves[curves.pipeline_eur_per_kg.diff() > 0.2]
    if not jump.empty:
        j = jump.iloc[0]
        ax.annotate("model switches to a\nlarger pipeline size", (j.flow_kt_per_year, j.pipeline_eur_per_kg),
                    xytext=(j.flow_kt_per_year - 70, 2.6), fontsize=7.4, color=INK2,
                    arrowprops=dict(arrowstyle="-", color=INK2, linewidth=0.7))
    ax.set_xlim(15, 365)
    ax.set_ylim(0, 6.0)
    ax.set_xlabel(f"Hydrogen moved per year (thousand tonnes), {HAUL_KM} km haul")
    ax.set_ylabel("Transport cost (EUR/kg)")
    grid_y(ax)
    ax.legend(handles=[Line2D([], [], color=INK, linewidth=3.0, label="Truck: cost per kg stays flat (chosen below crossover)"),
                       Line2D([], [], color=H2, linewidth=3.0, label="Pipeline: cost per kg falls with volume (chosen above)"),
                       Line2D([], [], color=LOW_COLOUR, linewidth=2.2, label="Plant demand at 30% (tick)"),
                       Line2D([], [], color=HIGH_COLOUR, linewidth=2.2, label="Plant demand at 100% (tick)")]
              + [Line2D([], [], color="none", label=f"{p} at {s}%: supplied on site, no tick")
                 for p, s in sorted(on_site)],
              fontsize=7.6, loc="upper right", frameon=True, facecolor="white", edgecolor=GRID, framealpha=1)
    ax.text(0.0, 1.0, f"Transport cost for an illustrative {HAUL_KM} km haul, GeoX cost functions",
            transform=ax.transAxes, fontsize=8, color=INK2, va="bottom")
    ax.set_title("b  Why: a pipeline is a fixed cost shared by every tonne it carries,\n"
                 f"    so it beats trucks above ~{cross:.0f} kt H2 a year", pad=16)


def panel_map(ax, c, hexes, plants):
    import geopandas as gpd
    import matplotlib.patheffects as pe
    from matplotlib.colors import Normalize
    from chapter2_geo import smoothed_zone_shapes

    env = pd.read_csv(RESULTS / "production_envelope_by_hex_S2.csv")
    feasible = env[env.feasible]
    lo, hi = np.nanpercentile(feasible.source_cost_eur_per_kg_useful_h2, [1, 97])
    norm = Normalize(vmin=lo, vmax=hi)
    h2 = hexes.merge(env[env["product"] == "hydrogen"], on="h3_index")
    h2[~h2.feasible].plot(ax=ax, color="#d9d8d3", edgecolor="none")
    h2[h2.feasible].plot(ax=ax, column="source_cost_eur_per_kg_useful_h2", cmap="viridis_r", norm=norm,
                         edgecolor="none")
    zones = smoothed_zone_shapes()
    zones.boundary.plot(ax=ax, color="white", linewidth=1.4)
    zones.boundary.plot(ax=ax, color=INK2, linewidth=0.5)
    for zone, (x, y) in {"North West": (6.3, 11.6), "North East": (12.2, 11.0), "North Central": (8.9, 9.0),
                         "South West": (3.9, 8.1), "South South": (6.1, 5.0), "South East": (7.9, 5.6)}.items():
        ax.text(x, y, ZONE_ABBR[zone], fontsize=8, color="white", ha="center", fontweight="bold", zorder=1)
    geom = hexes.set_index("h3_index").geometry
    centroid = geom.representative_point()
    halo = [pe.withStroke(linewidth=3, foreground="white")]
    rows = c[c.delivery_case == "h2_25bar"]
    labelled = {}
    for sub, colour, offset in ((HIGH, HIGH_COLOUR, 0.08), (LOW, LOW_COLOUR, -0.08)):
        for r in rows[rows.substitution_pct == sub].itertuples():
            plant = plants.loc[r.short]
            gpd.GeoSeries([geom[r.best_h3_index]]).plot(ax=ax, color=colour, edgecolor="white", linewidth=1.4,
                                                        zorder=4, alpha=0.9)
            src = centroid[r.best_h3_index]
            if r.mode != "on site":
                ax.plot([src.x, plant.longitude + offset], [src.y, plant.latitude + offset], color=colour,
                        linewidth=2.6, linestyle="-" if r.mode == "pipeline" else (0, (5, 2.5)), zorder=3,
                        path_effects=[pe.Stroke(linewidth=4.8, foreground="white"), pe.Normal()])
            entry = labelled.setdefault((r.best_h3_index, sub), [src, r.production_eur_per_kg_useful_h2
                                                                 + r.water_eur_per_kg_useful_h2, colour, []])
            entry[3].append(r.short + (" (on site)" if r.mode == "on site" else ""))
    items = []
    for (h3, sub), (src, prod, colour, served) in labelled.items():
        names = sorted(served, key=lambda n: PLANTS.index(n.split()[0]))
        text = (f"€{prod:.1f}, on site at {names[0].split()[0]}" if len(names) == 1 and names[0].endswith("(on site)")
                else f"€{prod:.1f} → {', '.join(names)}")
        items.append((src, text, colour))
    north = sorted([it for it in items if it[0].y > 12.0], key=lambda it: it[0].x)
    rows_end = {0: 2.3, 1: 2.3, 2: 2.3}
    for k, (src, text, colour) in enumerate(north):
        row = k % 3
        width = 0.16 * len(text)
        x0 = max(src.x - width / 2, rows_end[row] + 0.2)
        rows_end[row] = x0 + width
        ty = {0: 15.55, 1: 15.05, 2: 14.55}[row]
        ax.plot([x0 + width / 2, src.x], [ty - 0.17, src.y + 0.12], color="#8a8984", linewidth=0.7,
                linestyle=(0, (1, 1.5)), zorder=7)
        ax.text(x0, ty, text, ha="left", va="center", fontsize=7.6, color=colour, fontweight="bold", zorder=8,
                path_effects=halo)
    for src, text, colour in items:
        if src.y <= 12.0:
            ax.text(src.x + 0.4, src.y, text, ha="left", va="center", fontsize=7.6, color=colour, fontweight="bold",
                    zorder=8, path_effects=halo)
    for name, plant in plants.iterrows():
        ax.plot(plant.longitude, plant.latitude, marker="^", markersize=10, color="white", markeredgecolor=INK,
                markeredgewidth=1.3, zorder=6)
        dx, dy, ha = {"Kalambaina": (-0.3, -0.5, "right"), "Obajana": (0.35, 0.1, "left"),
                      "Obu": (-0.35, -0.3, "right"), "Ibese": (0.3, 0.25, "left")}[name]
        ax.text(plant.longitude + dx, plant.latitude + dy, name, fontsize=8.5, fontweight="bold", ha=ha,
                va="center", color=INK, zorder=7, path_effects=halo)
    cax = ax.inset_axes([0.64, 0.10, 0.33, 0.022])
    bar = plt.colorbar(plt.cm.ScalarMappable(norm=norm, cmap="viridis_r"), cax=cax, orientation="horizontal",
                       extend="max")
    bar.ax.tick_params(labelsize=6.5, length=2, pad=1)
    bar.set_label("Background: direct-H2 production cost,\nS2 (EUR/kg, as Figures 3 and 4)", fontsize=6.8)
    cax.xaxis.set_label_position("top")
    ax.legend(handles=[
        Line2D([], [], color=LOW_COLOUR, linewidth=2.6, label="30% of kiln heat"),
        Line2D([], [], color=HIGH_COLOUR, linewidth=2.6, label="100% of kiln heat (analytical case)"),
        Line2D([], [], color=INK2, linewidth=2.0, label="Pipeline"),
        Line2D([], [], color=INK2, linewidth=2.0, linestyle=(0, (5, 2.5)), label="Truck"),
        Patch(facecolor="white", edgecolor=INK2, label="Source site (label: production\ncost/kg → plants supplied)"),
        Line2D([], [], color="#8a8984", linewidth=0.8, linestyle=(0, (1, 1.5)), label="Label pointer (not a route)"),
        Patch(facecolor="#d9d8d3", edgecolor="none", label="No feasible design\n(coastal wetland and water)"),
    ], fontsize=7.6, loc="upper center", bbox_to_anchor=(0.5, 0.0), ncol=3, frameon=False)
    ax.set_xlim(2.3, 15.0)
    ax.set_ylim(3.9, 15.85)
    ax.set_axis_off()
    ax.set_aspect("equal")
    ax.text(0.0, 1.0, "Least-cost direct-H2 source per plant at 30% and 100%", transform=ax.transAxes, fontsize=8,
            color=INK2, va="bottom")
    ax.set_title("c  At 100%, every plant switches to pipelines;\n    supply stays in the north", pad=16)


def panel_table(ax, c, zones):
    import geopandas as gpd

    ax.set_axis_off()
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    rows = c[c.delivery_case == "h2_25bar"].set_index(["substitution_pct", "short"])
    cols = {LOW: 0.15, HIGH: 0.6}
    offs = [0.0, 0.21, 0.285, 0.36]
    ax.text(cols[LOW], 0.97, "30% of kiln heat", fontsize=9, fontweight="bold", color=LOW_COLOUR)
    ax.text(cols[HIGH], 0.97, "100% of kiln heat (analytical)", fontsize=9, fontweight="bold", color=HIGH_COLOUR)
    ax.text(0, 0.91, "Plant", fontsize=7.8, color=INK2)
    for sub in (LOW, HIGH):
        for o, h in zip(offs, ["Source", "Prod.", "Trans.", "Total"]):
            ax.text(cols[sub] + o, 0.91, h, fontsize=7.8, color=INK2)
    ax.plot([0, 1], [0.885, 0.885], color=INK2, linewidth=0.8)
    paths = {}
    for i, plant in enumerate(PLANTS):
        y = 0.83 - i * 0.075
        ax.text(0, y, plant, fontsize=8.2, fontweight="bold", color=INK, va="center")
        for sub in (LOW, HIGH):
            r = rows.loc[(sub, plant)]
            if sub not in paths:
                paths[sub] = gpd.read_file(
                    ROOT / "results" / "chapter2" / "nature_2023_eur" / "h2_25bar" / "S2" / f"{sub}pct"
                    / f"hex_total_cost_NG_2023_hydrogen_nature_2023_eur_h2_25bar_S2_R0_{sub}pct.geojson"
                ).set_index("h3_index")
            km = paths[sub].loc[r.best_h3_index, f"{r.plant} distance to demand (km)"]
            mode = "on site" if r["mode"] == "on site" else f"{'pipe' if r['mode'] == 'pipeline' else 'truck'} {km:,.0f} km"
            vals = [f"{ZONE_ABBR[zones[r.best_h3_index]]}, {mode}",
                    f"{r.production_eur_per_kg_useful_h2 + r.water_eur_per_kg_useful_h2:.2f}",
                    f"{r.transport_and_conversion_eur_per_kg_useful_h2:.2f}", f"{r.total_eur_per_kg_useful_h2:.2f}"]
            for o, v in zip(offs, vals):
                ax.text(cols[sub] + o, y, v, fontsize=7.8, color=INK, va="center",
                        fontweight="bold" if o == offs[-1] else "normal")
        ax.plot([0, 1], [y - 0.037, y - 0.037], color=GRID, linewidth=0.6)
    # Second table: what changes from 30% to 100%, and whether the cheaper carrier changes.
    nh3 = c[c.delivery_case == "nh3_carrier"].set_index(["substitution_pct", "short"])
    winners = {sub: tuple(rows.loc[sub].total_eur_per_kg_useful_h2.sort_index()
                          < nh3.loc[sub].total_eur_per_kg_useful_h2.sort_index()) for sub in (30, 60, 100)}
    assert len(set(winners.values())) == 1, "carrier ranking changes with scale: update the panel d note"
    ax.text(0, 0.47, "From 30% to 100%: direct-H2 change and the carrier comparison", fontsize=9,
            fontweight="bold", color=INK)
    xs = [0, 0.19, 0.34, 0.49, 0.66, 0.83]
    for x, h in zip(xs, ["Plant", "Δ Prod.", "Δ Trans.", "Δ Total", "NH3 at 100%", "Cheaper at 100%"]):
        ax.text(x, 0.41, h, fontsize=7.8, color=INK2)
    ax.plot([0, 1], [0.385, 0.385], color=INK2, linewidth=0.8)
    sign = lambda v: f"{v:+.2f}".replace("-", "−")  # noqa: E731
    for i, plant in enumerate(PLANTS):
        y = 0.33 - i * 0.065
        a, b = rows.loc[(LOW, plant)], rows.loc[(HIGH, plant)]
        prod = lambda r: r.production_eur_per_kg_useful_h2 + r.water_eur_per_kg_useful_h2  # noqa: E731
        n100 = nh3.loc[(HIGH, plant)].total_eur_per_kg_useful_h2
        h2_wins = b.total_eur_per_kg_useful_h2 < n100
        vals = [plant, sign(prod(b) - prod(a)),
                sign(b.transport_and_conversion_eur_per_kg_useful_h2 - a.transport_and_conversion_eur_per_kg_useful_h2),
                sign(b.total_eur_per_kg_useful_h2 - a.total_eur_per_kg_useful_h2), f"{n100:.2f}",
                "Direct H2" if h2_wins else "NH3"]
        for k, (x, v) in enumerate(zip(xs, vals)):
            colour = (H2 if h2_wins else NH3) if k == 5 else INK
            ax.text(x, y, v, fontsize=8.2 if k == 0 else 7.8, color=colour, va="center",
                    fontweight="bold" if k in (0, 3, 5) else "normal")
        ax.plot([0, 1], [y - 0.032, y - 0.032], color=GRID, linewidth=0.6)
    ax.text(0, -0.01,
            "Pipelines cut transport cost as volume grows; land at single sites limits the gain (Obajana).\n"
            "With assumed low-cost kiln heat for the cracker, scale changes how direct H2 is delivered, not which carrier\n"
            "is cheaper: NH3 at Obajana, Ibese and Obu and direct H2 at Kalambaina at 30%, 60% and 100%.\n"
            "If the cracker's heat must be bought, direct H2 becomes cheaper at more plants as scale grows (Figure S4).",
            fontsize=7.8, color=INK2, va="top", linespacing=1.45)
    ax.text(0.0, 1.05, "Source, production, transport and delivered cost (EUR/kg useful H2)", transform=ax.transAxes,
            fontsize=8, color=INK2, va="bottom")
    ax.set_title("d  Direct-H2 supply per plant, and what changes with scale", pad=28)


def main() -> None:
    import geopandas as gpd

    apply_style()
    c = core()
    zones = pd.read_csv(RESULTS / "production_envelope_by_hex_S2.csv").drop_duplicates("h3_index").set_index(
        "h3_index").zone
    write_split(c, zones)
    curves = transport_curves()
    hexes = gpd.read_file(ROOT / "data" / "NG" / "hex_final_NG.geojson")[["h3_index", "geometry"]]
    plants = pd.read_csv(ROOT / "parameters" / "NG" / "cement" / "chapter2_demand_basis.csv")
    plants["short"] = plants.plant.str.split().str[0]
    plants = plants.set_index("short")
    # Full-page portrait: two charts side by side, then the map and the table at full width, so the
    # figure prints at a larger scale on an A4 page than a 2 x 2 layout.
    fig = plt.figure(figsize=(11, 15.5))
    grid = fig.add_gridspec(3, 2, height_ratios=[1, 1.45, 0.75], hspace=0.42, wspace=0.3)
    panel_cost(fig.add_subplot(grid[0, 0]), c)
    panel_why(fig.add_subplot(grid[0, 1]), curves, c)
    panel_map(fig.add_subplot(grid[1, :]), c, hexes, plants)
    panel_table(fig.add_subplot(grid[2, :]), c, zones)
    scaled = c[c.production_design_basis.str.startswith("demand_scaled")]
    scaled_txt = "; ".join(
        f"{'direct H2' if route == 'h2_25bar' else 'NH3'}: " + ", ".join(
            f"{p} ({'/'.join(str(v) for v in sorted(g2.substitution_pct))}%)" for p, g2 in g.groupby("short"))
        for route, g in scaled.groupby("delivery_case"))
    footer(fig, "S2 baseline scenario (9.4% cost of capital), 2023 weather, Nigeria pipeline CAPEX, NH3 with the central "
           "cracker (90% recovery). Substitution is the share of each kiln's fuel heat supplied by hydrogen (four plants together: "
           "0.26 Mt H2/yr at 30%,\n0.86 Mt at 100%); 100% is an analytical bound, not an engineering recommendation. "
           "b: GeoX truck and pipeline cost functions for an illustrative 700 km straight-line haul of compressed hydrogen "
           "(pipeline cost includes compression); ticks mark\neach plant's yearly volume only, not its own haul distance "
           "(78-1,091 km, table in d). c, d: least-cost direct-H2 source for each plant; each plant is supplied from a single "
           "site, plants do not share capacity, distances are straight-line.\nSome plant results reuse the design solved for "
           "another plant at the same site, scaled by demand (exact under the linear plant model): " + scaled_txt + ".",
           y=0.0)
    from chapter2_style import headline
    headline(fig, "Scale cuts direct-H2 cost through pipelines; with assumed low-cost kiln heat for cracking, the carrier is unchanged",
             fontsize=12)
    save(fig, "scale_explained_S2")


if __name__ == "__main__":
    main()
