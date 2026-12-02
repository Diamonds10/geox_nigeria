"""Panels for Figure 4 (supply and carrier) and Figure S2 (S2, 30% substitution).

Reads results/chapter2/zone_plant_matrix_S2.csv and
circuity_sensitivity_S2.csv (build_chapter2_zone_plant_matrix.py) and
the audited core table.

a  National least-cost source for each plant and route; arrows point from the
   source hexagon to the plant.
b  Delivered cost at each plant from that source, split into production,
   transport and NH3 cracking/terminal, with the transport share; row labels
   give source zone, mode and straight-line distance. Circuity and cracker
   checks are reported in the footnote.
Panels a and b are drawn into Figure 4 by plot_chapter2_supply_and_carrier.py.
This script writes the supplementary delivery_zone_matrix_S2_30pct (Figure S2): zone x
plant matrices of the delivered cost from the best site in each zone.
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import geopandas as gpd  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import Normalize  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch, Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "analysis"))
from chapter2_geo import PLANTS, ZONES, smoothed_zone_shapes  # noqa: E402

RESULTS = ROOT / "results" / "chapter2"
OUT = ROOT / "plots" / "chapter2" / "audited_final"
INK, INK2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e6e5e0", "#fcfcfb"
ROUTE_COLOUR = {"h2_25bar": "#2a78d6", "nh3_carrier": "#eb6834"}
ROUTE_LABEL = {"h2_25bar": "Direct H2", "nh3_carrier": "NH3 carrier"}
COMPONENTS = [
    ("production_eur_per_kg_useful_h2", "Production", "#6250d6"),
    ("water_eur_per_kg_useful_h2", "Water", "#1baf7a"),
    ("transport_and_conversion_eur_per_kg_useful_h2", "Transport and conversion", "#e34948"),
    ("reconversion_eur_per_kg_useful_h2", "NH3 cracking", "#eda100"),
    ("receiving_storage_and_vaporisation_eur_per_kg_useful_h2", "NH3 receiving terminal", "#e87ba4"),
]
MODE_SHORT = {"trucking": "truck", "pipeline": "pipe", "on-site": "on site"}
MODE_LETTER = {"trucking": "T", "pipeline": "P", "on-site": "L"}
SUBSTITUTION = 30


def core_table() -> pd.DataFrame:
    core = pd.read_csv(RESULTS / "comparable_delivered_h2_core.csv")
    core = core[core.finance_scenario == "S2"].copy()
    core["short"] = core.plant.str.split().str[0]
    return core


ZONE_TINT = {"North East": "#efe6e2", "North West": "#f1ebdc", "North Central": "#eeeedc",
             "South West": "#e2ece5", "South South": "#e9e4ee", "South East": "#e1e7f0"}
SOURCE_MARKER = {"h2_25bar": "o", "nh3_carrier": "s"}


def best_row(matrix, delivery, plant):
    return matrix[(matrix.delivery_case == delivery) & (matrix.plant == plant)
                  & matrix.is_national_best & (matrix.substitution_pct == SUBSTITUTION)
                  & (matrix.circuity_factor == 1.0)].iloc[0]


def draw_map(ax, core, matrix, plants, hexes, advantage=None):
    """advantage: NH3 advantage by plant (EUR/kg); when given, plants are marked by the cheaper route."""
    import matplotlib.patheffects as pe

    # Background in the Figure 3 style: direct-H2 source cost per hexagon.
    env = pd.read_csv(RESULTS / "production_envelope_by_hex_S2.csv")
    feasible = env[env.feasible]
    lo, hi = np.nanpercentile(feasible.source_cost_eur_per_kg_useful_h2, [1, 97])
    source_norm = Normalize(vmin=lo, vmax=hi)
    h2 = hexes.merge(env[env["product"] == "hydrogen"], on="h3_index")
    h2[~h2.feasible].plot(ax=ax, color="#d9d8d3", edgecolor="none")
    h2[h2.feasible].plot(ax=ax, column="source_cost_eur_per_kg_useful_h2", cmap="viridis_r",
                         norm=source_norm, edgecolor="none")
    zones = smoothed_zone_shapes()
    zones.boundary.plot(ax=ax, color="white", linewidth=1.4)
    zones.boundary.plot(ax=ax, color=INK2, linewidth=0.5)
    label_pos = {"North West": (6.3, 11.6), "North East": (12.2, 11.0), "North Central": (8.9, 9.0),
                 "South West": (3.9, 8.1), "South South": (6.1, 5.0), "South East": (7.9, 5.6)}
    abbr = {"North West": "NW", "North East": "NE", "North Central": "NC", "South West": "SW",
            "South South": "SS", "South East": "SE"}
    for zone, (x, y) in label_pos.items():
        ax.text(x, y, abbr[zone], fontsize=6, color="white", ha="center", va="center",
                fontweight="bold", zorder=5, alpha=0.95)
    halo = [pe.withStroke(linewidth=2, foreground="white")]
    hexes_idx = hexes.set_index("h3_index")
    centroid = hexes_idx.geometry.representative_point()
    base = core[core.substitution_pct == SUBSTITUTION]
    for delivery, offset in (("h2_25bar", -0.07), ("nh3_carrier", 0.07)):
        for row in base[base.delivery_case == delivery].itertuples():
            plant = plants.loc[row.short]
            m = best_row(matrix, delivery, row.short)
            src = centroid[row.best_h3_index]
            gpd.GeoSeries([hexes_idx.geometry[row.best_h3_index]]).plot(
                ax=ax, color=ROUTE_COLOUR[delivery], edgecolor="white", linewidth=1.0, zorder=4)
            gpd.GeoSeries([hexes_idx.geometry[row.best_h3_index]]).plot(
                ax=ax, facecolor="none", edgecolor=INK, linewidth=0.5, zorder=4)
            if m["mode"] == "on-site":
                continue
            end = np.array([plant.longitude + offset, plant.latitude + offset])
            start = np.array([src.x, src.y])
            # Arrowhead half-way along the route points from the source towards the plant.
            unit = (end - start) / np.linalg.norm(end - start)
            mid = start + (end - start) * 0.55
            tip = end - unit * 0.12
            ax.plot([start[0], tip[0]], [start[1], tip[1]],
                    color=ROUTE_COLOUR[delivery], linewidth=1.5, solid_capstyle="round",
                    linestyle="-" if m["mode"] == "pipeline" else (0, (4, 2)), zorder=3,
                    path_effects=[pe.Stroke(linewidth=2.9, foreground="white"), pe.Normal()])
            ax.annotate("", xy=mid + unit * 0.3, xytext=mid - unit * 0.05,
                        arrowprops=dict(arrowstyle="-|>,head_length=0.9,head_width=0.5", color=ROUTE_COLOUR[delivery],
                                        linewidth=0.8, shrinkA=0, shrinkB=0, mutation_scale=7,
                                        path_effects=[pe.Stroke(linewidth=2.0, foreground="white"), pe.Normal()]),
                        zorder=4)
    name_offset = {"Kalambaina": (-0.35, -0.05, "right"), "Obajana": (0.3, 0.05, "left"),
                   "Obu": (-0.3, -0.05, "right"), "Ibese": (0.3, -0.05, "left")}
    for name, plant in plants.iterrows():
        if advantage is None:
            ax.plot(plant.longitude, plant.latitude, marker="^", markersize=7, color="white",
                    markeredgecolor=INK, markeredgewidth=1.0, zorder=6)
        else:
            nh3 = advantage[name] > 0
            ax.plot(plant.longitude, plant.latitude, "o", markersize=9,
                    color=ROUTE_COLOUR["nh3_carrier" if nh3 else "h2_25bar"], markeredgecolor=INK,
                    markeredgewidth=0.8, zorder=6)
            ax.text(plant.longitude, plant.latitude, "N" if nh3 else "H", ha="center", va="center",
                    fontsize=5.5, color="white", fontweight="bold", zorder=7)
        dx, dy, ha = name_offset[name]
        ax.text(plant.longitude + dx, plant.latitude + dy, name, fontsize=6.5, fontweight="bold",
                color=INK, ha=ha, va="center", zorder=7, path_effects=halo)
    if advantage is None:
        plant_keys = [Line2D([], [], marker="^", color="white", markeredgecolor=INK, markersize=6,
                             linestyle="none", label="Cement plant (demand)")]
    else:
        plant_keys = [Line2D([], [], marker="o", color=ROUTE_COLOUR[d], markeredgecolor=INK, markersize=6,
                             linestyle="none", label=f"Plant: {text} cheaper ({letter})")
                      for d, text, letter in (("nh3_carrier", "NH3", "N"), ("h2_25bar", "direct H2", "H"))]
    ax.legend(handles=[
        Line2D([], [], color=ROUTE_COLOUR["h2_25bar"], linewidth=1.5, label="Direct H2"),
        Line2D([], [], color=ROUTE_COLOUR["nh3_carrier"], linewidth=1.5, label="NH3 carrier"),
        Line2D([], [], color=INK2, linewidth=1.3, linestyle=(0, (4, 2)), marker=">", markevery=[1],
               markersize=4.5, label="Truck route; arrow points\nfrom source to plant"),
        Patch(facecolor="#d9d8d3", edgecolor="none", label="No feasible design\n(coastal wetland and water)"),
        Patch(facecolor="white", edgecolor=INK, label="Source hexagon (production site)"),
        *plant_keys,
    ], frameon=False, fontsize=6, ncol=2, loc="upper center", bbox_to_anchor=(0.5, 0.03),
        columnspacing=1.2, handlelength=2.2)
    cax = ax.inset_axes([0.68, 0.11, 0.3, 0.025])
    bar = plt.colorbar(plt.cm.ScalarMappable(norm=source_norm, cmap="viridis_r"), cax=cax,
                       orientation="horizontal", extend="max")
    bar.ax.tick_params(labelsize=5.8, length=2, pad=1)
    bar.outline.set_linewidth(0.5)
    bar.set_label("Background: direct-H2\nsource cost (EUR/kg)", fontsize=5.8, labelpad=2)
    cax.xaxis.set_label_position("top")
    ax.set_xlim(0.6, 15.0)
    ax.set_ylim(3.6, 14.1)
    ax.set_axis_off()
    ax.set_aspect("equal")
    ax.set_title("a  Where each plant's hydrogen comes from\n    (least-cost source, 30% substitution)", loc="left")


def draw_breakdown(ax, core, matrix, advantage=None):
    """b: delivered cost at each plant from its least-cost source, split into what is paid where.

    advantage: NH3 advantage by plant (EUR/kg); when given, the cheaper route is named beside each plant.
    """
    base = core[core.substitution_pct == SUBSTITUTION]
    parts = [("Production (incl. water)", "#6250d6"), ("Transport and conversion", "#e34948"),
             ("NH3 cracking and terminal", "#eda100")]
    ticks, labels = [], []
    for i, plant in enumerate(PLANTS):
        y0 = i * 3.0
        ax.text(0.0, y0 - 0.85, plant, fontsize=7, fontweight="bold", color=INK, va="center")
        if advantage is not None:
            adv = advantage[plant]
            ax.text(3.0, y0 - 0.85, f"{'NH3' if adv > 0 else 'direct H2'} cheaper by €{abs(adv):.2f}/kg",
                    fontsize=6.3, fontweight="bold", va="center",
                    color=ROUTE_COLOUR["nh3_carrier" if adv > 0 else "h2_25bar"])
        for j, delivery in enumerate(("h2_25bar", "nh3_carrier")):
            y = y0 + j * 1.0
            row = base[(base.short == plant) & (base.delivery_case == delivery)].iloc[0]
            m = best_row(matrix, delivery, plant)
            values = [row.production_eur_per_kg_useful_h2 + row.water_eur_per_kg_useful_h2,
                      row.transport_and_conversion_eur_per_kg_useful_h2,
                      row.reconversion_eur_per_kg_useful_h2
                      + row.receiving_storage_and_vaporisation_eur_per_kg_useful_h2]
            left = 0.0
            for (label, colour), v in zip(parts, values):
                if v > 0:
                    ax.barh(y, v, 0.8, left=left, color=colour, edgecolor="white", linewidth=0.6,
                            label=label if (i, j) == (0, 1) else None)
                left += v
            share = 100 * values[1] / left
            note = f"transport {share:.0f}%" if values[1] > 0 else "no transport"
            if values[2] > 0:
                note += f", cracking {100 * values[2] / left:.0f}%"
            ax.text(left + 0.12, y, f"€{left:.2f}", fontsize=6.5, fontweight="bold", color=INK, va="center")
            ax.text(left + 1.5, y, note, fontsize=6, color=INK2, va="center")
            where = "on site" if m["mode"] == "on-site" else f"{MODE_SHORT[m['mode']]} {m.distance_km:,.0f} km"
            ticks.append(y)
            labels.append(f"{ROUTE_LABEL[delivery].replace(' carrier', '')}: {ZONE_ABBR[m.zone]}, {where}")
    ax.set_yticks(ticks, labels, fontsize=6.2)
    for tick, label in zip(ax.get_yticklabels(), labels):
        tick.set_color(ROUTE_COLOUR["h2_25bar" if label.startswith("Direct") else "nh3_carrier"])
    ax.tick_params(axis="y", length=0)
    ax.set_ylim(len(PLANTS) * 3.0 - 1.4, -1.5)
    ax.set_xlim(0, 13.2)
    ax.set_xticks(range(0, 11, 2))
    ax.set_xlabel("Delivered cost at the kiln gate (EUR/kg useful H2)")
    ax.grid(axis="x", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    ax.legend(frameon=False, fontsize=6, loc="upper center", bbox_to_anchor=(0.45, -0.13), ncol=3,
              handlelength=1.2, columnspacing=1.0)
    ax.set_title("b  Cheapest source and cost build-up for each plant\n"
                 "    Row label: source zone, delivery mode, straight-line distance", loc="left")


ZONE_ABBR = {"North East": "NE", "North West": "NW", "North Central": "NC", "South West": "SW",
             "South South": "SS", "South East": "SE"}


def circuity_note(circuity) -> str:
    """One sentence on the circuity-factor test, generated from the results."""
    parts = []
    for delivery in ("h2_25bar", "nh3_carrier"):
        r = circuity[(circuity.delivery_case == delivery) & (circuity.substitution_pct == SUBSTITUTION)]
        base_r = r[r.circuity_factor == 1.0].set_index("plant")
        rise = (r[r.circuity_factor == 1.4].set_index("plant").total / base_r.total - 1).max()
        moves = []
        for plant in PLANTS:
            for factor in (1.2, 1.4):
                row = r[(r.circuity_factor == factor) & (r.plant == plant)].iloc[0]
                if row.best_zone != base_r.loc[plant, "best_zone"] and row["mode"] == "pipeline":
                    moves.append(f"{plant} ({row.best_zone}, from x{factor})")
                    break
        text = f"{ROUTE_LABEL[delivery]} cost rises by {100 * rise:.0f}% at most"
        text += ("; local pipeline supply becomes cheapest for " + " and ".join(moves)) if moves else \
            ", with all sources unchanged"
        parts.append(text)
    ranking = circuity[circuity.substitution_pct == SUBSTITUTION].groupby("plant").cheaper_route.nunique()
    verdict = "the cheaper route is unchanged at every plant" if (ranking == 1).all() else "the cheaper route changes"
    return ("Circuity test (straight-line distance x1.2 and x1.4, assumed, not traced routes): "
            + "; ".join(parts) + f"; under both factors {verdict}.")


def cracker_note() -> str:
    crack = pd.read_csv(RESULTS / "route_ranking_by_cracker_case.csv")
    crack = crack[(crack.finance_scenario == "S2") & (crack.substitution_pct == SUBSTITUTION)
                  & (crack.cracker_case == "PURE_CONSERVATIVE")]
    direct_wins = (crack.nh3_total_eur_per_kg_useful_h2 > crack.direct_h2_core_nigeria_eur_per_kg).sum()
    return (f"With the conservative cracker ({100 * crack.effective_recovery.iloc[0]:.1f}% recovery) NH3 costs "
            f"€{crack.nh3_total_eur_per_kg_useful_h2.min():.2f}-{crack.nh3_total_eur_per_kg_useful_h2.max():.2f}/kg "
            f"and direct H2 is cheaper at {direct_wins} of {len(crack)} plants (panel c).")


def draw_matrix(ax, matrix, delivery, norm, title):
    m = matrix[(matrix.delivery_case == delivery) & (matrix.substitution_pct == SUBSTITUTION)
               & (matrix.circuity_factor == 1.0)]
    grid = m.pivot(index="zone", columns="plant", values="total").reindex(index=ZONES, columns=PLANTS)
    ax.imshow(grid.to_numpy(), cmap="viridis_r", norm=norm, aspect="auto")
    for i, zone in enumerate(ZONES):
        for j, plant in enumerate(PLANTS):
            cell = m[(m.zone == zone) & (m.plant == plant)].iloc[0]
            value = cell.total
            colour = "white" if norm(value) > 0.55 else INK
            where = "on site" if cell["mode"] == "on-site" else f"{MODE_SHORT[cell['mode']]} {cell.distance_km:.0f} km"
            ax.text(j, i - 0.15, f"€{value:.2f}", ha="center", va="center", fontsize=6.3, color=colour,
                    fontweight="bold" if cell.is_national_best else "normal")
            ax.text(j, i + 0.22, f"{where} · {100 * cell.transport_share:.0f}%", ha="center",
                    va="center", fontsize=4.9, color=colour)
            if cell.is_national_best:
                ax.add_patch(Rectangle((j - 0.47, i - 0.47), 0.94, 0.94, fill=False, edgecolor=INK,
                                       linewidth=1.3))
    ax.set_xticks(range(len(PLANTS)), PLANTS, fontsize=6.2)
    ax.set_yticks(range(len(ZONES)), ZONES, fontsize=6.2)
    ax.xaxis.tick_top()
    ax.tick_params(length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_title(title, loc="left", pad=16)


def main() -> None:
    from chapter2_style import PAGE_WIDTH_IN, compact_style, footnote, headline

    # The main-text figure (map and cost build-up merged with the carrier comparison) is drawn by
    # plot_chapter2_supply_and_carrier.py from the panel functions above; this script draws Figure S2.
    matrix = pd.read_csv(RESULTS / "zone_plant_matrix_S2.csv")
    compact_style()
    OUT.mkdir(parents=True, exist_ok=True)

    # Supplementary: delivered cost from the best site in every zone (the former panels c and d).
    fig, (axc, axd) = plt.subplots(1, 2, figsize=(PAGE_WIDTH_IN, 3.3),
                                   gridspec_kw={"wspace": 0.08, "left": 0.12, "right": 1.0, "top": 0.86, "bottom": 0.2})
    base = matrix[(matrix.substitution_pct == SUBSTITUTION) & (matrix.circuity_factor == 1.0)]
    norm = Normalize(vmin=base.total.min(), vmax=base.total.max())
    draw_matrix(axc, matrix, "h2_25bar", norm, "a  Direct H2")
    draw_matrix(axd, matrix, "nh3_carrier", norm, "b  NH3 carrier (central cracker and terminal)")
    axd.set_yticklabels([])
    cbar = fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap="viridis_r"), ax=[axc, axd],
                        orientation="horizontal", fraction=0.05, pad=0.04, aspect=50, shrink=0.8)
    cbar.ax.tick_params(labelsize=6, length=2, pad=1)
    cbar.set_label("Delivered cost at the kiln gate (EUR/kg useful H2)", fontsize=6.4)
    footnote(fig,
             "Each cell: delivered cost to the plant (column) from the cheapest site in the zone (row); second line: delivery "
             "mode, straight-line distance and transport share of delivered cost. Outlined: national least-cost source (Figure 4a). "
             "S2 finance, 30% substitution, 2023 weather.")
    headline(fig, "Delivered cost to each plant from the best site in every zone", gap_in=0.1, fontsize=8.5)
    for ext in ("png", "pdf"):
        fig.savefig(OUT / f"delivery_zone_matrix_S2_30pct.{ext}", dpi=300, bbox_inches="tight")
    print("Saved plots/chapter2/audited_final/delivery_zone_matrix_S2_30pct.png/.pdf")


if __name__ == "__main__":
    main()
