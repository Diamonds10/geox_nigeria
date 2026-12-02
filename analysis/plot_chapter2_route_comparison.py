"""Carrier comparison (an earlier figure; its panel c is now Figure 4c): which carrier is cheaper?

Written for a non-specialist reader. S2 finance (9.4%), 30% substitution.

a  Map: the winning route at each plant and by how much, on the same
   production-cost background as Figures 3 and 4; NH3 always comes from one
   North East site.
b  Why: what shipping hydrogen as ammonia saves (transport, production) and
   what it adds (cracking ammonia back to hydrogen, receiving terminal).
c  It depends on the cracker: the cost gap between the routes at each plant
   under four cracker assumptions (best to conservative, with H2 recovery),
   drawn as bars above zero where NH3 is cheaper and below where direct H2 is.

The detailed analytical version (break-even recovery and cracking cost) is
plot_chapter2_route_comparison_technical.py, written to the archive folder.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from chapter2_style import (  # noqa: E402
    COMPONENT_COLOUR, GRID, INK, INK2, PAGE_WIDTH_IN, PLANTS, RESULTS, ROOT, ROUTE_COLOUR, compact_style, footnote,
    grid_x, grid_y, headline, save,
)
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch, Rectangle  # noqa: E402

H2, NH3 = ROUTE_COLOUR["h2_25bar"], ROUTE_COLOUR["nh3_carrier"]
CRACKERS = [  # case, plain label, validated for kiln use
    ("CG_OPT", "Best case*\nunpurified gas, free heat", False),
    ("CG_CENTRAL", "Good*\nunpurified gas, kiln heat", False),
    ("PURE_CENTRAL", "Central (main case)\npurified H2, kiln heat", True),
    ("PURE_CONSERVATIVE", "Conservative\npurified H2, bought heat", True),
]


def decomposition() -> pd.DataFrame:
    c = pd.read_csv(RESULTS / "comparable_delivered_h2_core.csv")
    c = c[(c.finance_scenario == "S2") & (c.substitution_pct == 30)].copy()
    c["short"] = c.plant.str.split().str[0]
    c["prod"] = c.production_eur_per_kg_useful_h2 + c.water_eur_per_kg_useful_h2
    c["tr"] = c.transport_and_conversion_eur_per_kg_useful_h2
    c["rec"] = c.reconversion_eur_per_kg_useful_h2 + c.receiving_storage_and_vaporisation_eur_per_kg_useful_h2
    h = c[c.delivery_case == "h2_25bar"].set_index("short")
    n = c[c.delivery_case == "nh3_carrier"].set_index("short")
    out = pd.DataFrame({
        "transport_saving": h.tr - n.tr,
        "production_saving": h["prod"] - n["prod"],
        "cracking_and_terminal": n.rec,
        "direct_h2_total": h.total_eur_per_kg_useful_h2,
        "nh3_total": n.total_eur_per_kg_useful_h2,
    }).reindex(PLANTS)
    out["nh3_advantage"] = out.direct_h2_total - out.nh3_total
    out.to_csv(RESULTS / "route_advantage_decomposition_S2.csv", float_format="%.4f")
    return out


def panel_map(ax, dec, hexes, plants):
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
    halo = [pe.withStroke(linewidth=2, foreground="white")]
    # NH3 source: the same North East site for every plant.
    core = pd.read_csv(RESULTS / "comparable_delivered_h2_core.csv")
    nh3_site = core[(core.delivery_case == "nh3_carrier") & (core.finance_scenario == "S2")
                    & (core.substitution_pct == 30)].best_h3_index.iloc[0]
    geom = hexes.set_index("h3_index").geometry
    site = geom[nh3_site].representative_point()
    for name, p in plants.iterrows():
        start, end = np.array([site.x, site.y]), np.array([p.longitude, p.latitude])
        ax.plot(*zip(start, end), color=NH3, linewidth=1.1, linestyle=(0, (4, 2)),
                zorder=3, path_effects=[pe.Stroke(linewidth=2.4, foreground="white"), pe.Normal()])
        # Arrowhead half-way along the route points from the source towards the plant.
        unit = (end - start) / np.linalg.norm(end - start)
        mid = start + (end - start) * 0.55
        ax.annotate("", xy=mid + unit * 0.3, xytext=mid - unit * 0.05,
                    arrowprops=dict(arrowstyle="-|>,head_length=0.9,head_width=0.5", color=NH3, linewidth=0.8,
                                    shrinkA=0, shrinkB=0, mutation_scale=7,
                                    path_effects=[pe.Stroke(linewidth=2.0, foreground="white"), pe.Normal()]),
                    zorder=4)
    gpd.GeoSeries([geom[nh3_site]]).plot(ax=ax, color=NH3, edgecolor=INK, linewidth=0.6, zorder=4)
    ax.annotate("NH3 source for all four\nplants (North East), by truck", (site.x, site.y),
                xytext=(12.9, 9.4), fontsize=6, color=INK, ha="center", fontweight="bold",
                arrowprops=dict(arrowstyle="-", color=INK2, linewidth=0.5), path_effects=halo, zorder=8)
    offsets = {"Kalambaina": (-0.5, 0.0, "right"), "Obajana": (0.5, 0.35, "left"),
               "Obu": (0.45, -0.75, "left"), "Ibese": (-0.1, -0.95, "left")}
    for name, p in plants.iterrows():
        adv = dec.loc[name, "nh3_advantage"]
        winner = NH3 if adv > 0 else H2
        ax.plot(p.longitude, p.latitude, "o", markersize=10, color=winner, markeredgecolor="white",
                markeredgewidth=1.2, zorder=6)
        ax.text(p.longitude, p.latitude, "N" if adv > 0 else "H", ha="center", va="center", fontsize=6,
                color="white", fontweight="bold", zorder=7)
        dx, dy, ha = offsets[name]
        verdict = f"NH3 cheaper by €{adv:.2f}" if adv > 0 else f"Direct H2 cheaper by €{-adv:.2f}"
        ax.text(p.longitude + dx, p.latitude + dy, f"{name}\n{verdict}/kg", ha=ha, va="center", fontsize=6.2,
                color=INK, fontweight="bold", zorder=8, path_effects=halo, linespacing=1.3)
    cax = ax.inset_axes([0.03, -0.02, 0.36, 0.025])
    bar = plt.colorbar(plt.cm.ScalarMappable(norm=norm, cmap="viridis_r"), cax=cax, orientation="horizontal",
                       extend="max")
    bar.ax.tick_params(labelsize=5.8, length=2, pad=1)
    bar.set_label("Background: direct-H2 production cost (EUR/kg)", fontsize=5.8, labelpad=1.5)
    cax.xaxis.set_label_position("top")
    ax.legend(handles=[
        Line2D([], [], marker="o", color=NH3, markeredgecolor="white", markersize=7, linestyle="none",
               label="Plant: NH3 cheaper (N)"),
        Line2D([], [], marker="o", color=H2, markeredgecolor="white", markersize=7, linestyle="none",
               label="Plant: direct H2 cheaper (H)"),
        Patch(facecolor=NH3, edgecolor=INK, linewidth=0.6, label="NH3 source hexagon"),
        Line2D([], [], color=NH3, linewidth=1.1, linestyle=(0, (4, 2)), marker=">", markevery=[1], markersize=4,
               label="Truck route; arrow points\nfrom source to plant"),
    ], fontsize=5.8, loc="upper center", frameon=False, ncol=2, bbox_to_anchor=(0.55, -0.06),
        columnspacing=1.0, handlelength=2.0)
    ax.set_xlim(2.3, 15.0)
    ax.set_ylim(3.9, 14.2)
    ax.set_axis_off()
    ax.set_aspect("equal")
    ax.set_title("a  Main case: ammonia wins far from cheap resource,\n    direct hydrogen wins on it")


def panel_why(ax, dec):
    y = np.arange(len(PLANTS))[::-1]
    for yi, name in zip(y, PLANTS):
        r = dec.loc[name]
        left = 0.0
        for value, colour in ((r.transport_saving, COMPONENT_COLOUR["transport"]),
                              (r.production_saving, COMPONENT_COLOUR["production"])):
            ax.barh(yi + 0.17, value, 0.32, left=left if value >= 0 else 0, color=colour, edgecolor="white")
            left += max(value, 0)
        ax.barh(yi - 0.17, -r.cracking_and_terminal, 0.32, color=COMPONENT_COLOUR["cracking"], edgecolor="white")
        net = r.nh3_advantage
        ax.plot(net, yi, "D", color=NH3 if net > 0 else H2, markersize=5, markeredgecolor="white", zorder=5)
        ax.text(2.5, yi, f"{'+' if net > 0 else '−'}€{abs(net):.2f}", va="center", ha="left", fontsize=6.5,
                fontweight="bold", color=NH3 if net > 0 else H2)
    ax.axvline(0, color=INK, linewidth=1.1)
    ax.set_yticks(y, PLANTS)
    ax.set_xlim(-1.2, 3.0)
    ax.set_ylim(-0.6, len(PLANTS) - 0.4)
    ax.text(2.5, len(PLANTS) - 0.48, "net", fontsize=6.2, color=INK2, fontweight="bold")
    ax.set_xlabel("EUR/kg H2 at the kiln (positive = in favour of NH3)")
    grid_x(ax)
    ax.legend(handles=[
        Patch(color=COMPONENT_COLOUR["transport"], label="Saved: cheaper transport"),
        Patch(color=COMPONENT_COLOUR["production"], label="Saved: cheaper production"),
        Patch(color=COMPONENT_COLOUR["cracking"], label="Added: cracking and terminal"),
        Line2D([], [], marker="D", color=INK2, markeredgecolor="white", linestyle="none", markersize=5,
               label="Net advantage of NH3"),
    ], fontsize=6, loc="upper center", bbox_to_anchor=(0.45, -0.17), ncol=2, frameon=False,
        handlelength=1.2, columnspacing=1.0)
    ax.set_title("b  Why: ammonia is cheap to move\n    but must be cracked back")


def panel_cracker(ax, note_ax):
    """c: the cost gap between the routes at each plant, for each cracker case."""
    r = pd.read_csv(RESULTS / "route_ranking_by_cracker_case.csv")
    r = r[(r.finance_scenario == "S2") & (r.substitution_pct == 30)].copy()
    r["short"] = r.plant.str.split().str[0]
    r["adv"] = r.direct_h2_core_nigeria_eur_per_kg - r.nh3_total_eur_per_kg_useful_h2
    grid = r.pivot_table(index="short", columns="cracker_case", values="adv").reindex(
        index=PLANTS, columns=[c for c, _, _ in CRACKERS])
    recovery = r.groupby("cracker_case").effective_recovery.first()
    width, step = 0.19, 1.0
    for g, (case, label, validated) in enumerate(CRACKERS):
        if case == "PURE_CENTRAL":
            ax.axvspan(g * step - 0.46, g * step + 0.46, color="#efeee9", zorder=0)
        for k, plant in enumerate(PLANTS):
            x = g * step + (k - 1.5) * (width + 0.02)
            v = grid.loc[plant, case]
            ax.bar(x, v, width, color=NH3 if v > 0 else H2, edgecolor="white", linewidth=0.5, zorder=2)
            ax.text(x, v + (0.06 if v > 0 else -0.06), f"{abs(v):.2f}", ha="center",
                    va="bottom" if v > 0 else "top", fontsize=5.2, color=INK)
            # Plant initial at the foot of each bar, on the zero side.
            ax.text(x, -0.07 if v > 0 else 0.07, plant, ha="center", va="top" if v > 0 else "bottom",
                    fontsize=5, color=INK2, rotation=90)
    ax.axhline(0, color=INK, linewidth=0.8, zorder=3)
    ax.set_xticks([g * step for g in range(len(CRACKERS))],
                  [f"{label}\n{100 * recovery[case]:.1f}% H2 recovery".replace(".0%", "%")
                   for case, label, _ in CRACKERS], fontsize=5.9)
    for tick, (_, _, validated) in zip(ax.get_xticklabels(), CRACKERS):
        tick.set_color(INK if validated else INK2)
    ax.tick_params(axis="x", length=0, pad=4)
    ax.set_xlim(-0.55, len(CRACKERS) - 0.45)
    ax.set_ylim(-2.4, 2.6)
    ax.set_ylabel("Cost gap between routes (EUR/kg H2)")
    ax.text(len(CRACKERS) - 0.5, 2.45, "▲ NH3 cheaper", fontsize=6.2, color=NH3, fontweight="bold", va="top",
            ha="right")
    ax.text(-0.5, -2.3, "▼ Direct H2 cheaper", fontsize=6.2, color=H2, fontweight="bold", va="bottom")
    grid_y(ax)
    ax.set_title("c  The winner depends on the ammonia cracker: ammonia's lead shrinks from the best\n"
                 "    case to the conservative case, flipping first at Kalambaina, then everywhere")
    # Tipping points behind the reversal (route_breakeven_S2.csv), Obajana, Ibese and Obu vs Kalambaina.
    be = pd.read_csv(RESULTS / "route_breakeven_S2.csv")
    be = be[be.substitution_pct == 30].set_index("plant")
    south = be.drop(index="Kalambaina")
    rec, crack = south.breakeven_recovery_at_central_cracking_cost, south.breakeven_cracking_cost_at_90pct_recovery
    k = be.loc["Kalambaina"]
    note_ax.set_axis_off()
    note_ax.text(0.0, 0.92,
                 "Tipping points\n\n"
                 f"Obajana, Ibese, Obu: NH3 stays cheaper until cracking costs more than "
                 f"€{crack.min():.2f}-{crack.max():.2f}/kg (at 90% recovery) or recovery falls below "
                 f"{100 * rec.min():.0f}-{100 * rec.max():.0f}% (at central cracking cost).\n\n"
                 f"Kalambaina: NH3 would need cracking below €{k.breakeven_cracking_cost_at_90pct_recovery:.2f}/kg "
                 f"or recovery above {100 * k.breakeven_recovery_at_central_cracking_cost:.0f}%.\n\n"
                 "The conservative case reverses the ranking mainly through its cracking cost.\n\n"
                 "*Unproven in kilns; not used for the main conclusion.",
                 transform=note_ax.transAxes, ha="left", va="top", fontsize=6.2, color=INK, linespacing=1.3,
                 wrap=True, bbox=dict(boxstyle="round,pad=0.5", fc="white", ec=GRID))


def main() -> None:
    import geopandas as gpd
    import textwrap

    compact_style()
    dec = decomposition()
    print(dec.round(2).to_string())
    hexes = gpd.read_file(ROOT / "data" / "NG" / "hex_final_NG.geojson")[["h3_index", "geometry"]]
    plants = pd.read_csv(ROOT / "parameters" / "NG" / "cement" / "chapter2_demand_basis.csv")
    plants["short"] = plants.plant.str.split().str[0]
    plants = plants.set_index("short")
    fig = plt.figure(figsize=(PAGE_WIDTH_IN, 6.6))
    grid = fig.add_gridspec(2, 1, height_ratios=[1.15, 1], hspace=0.62, left=0.0, right=1.0, top=0.94, bottom=0.12)
    top = grid[0].subgridspec(1, 2, width_ratios=[1.15, 1], wspace=0.3)
    bottom = grid[1].subgridspec(1, 2, width_ratios=[2.75, 1], wspace=0.04)
    panel_map(fig.add_subplot(top[0]), dec, hexes, plants)
    panel_why(fig.add_subplot(top[1]), dec)
    note_ax = fig.add_subplot(bottom[1])
    panel_cracker(fig.add_subplot(bottom[0]), note_ax)
    # Wrap the tipping-point box to its column.
    note = note_ax.texts[0]
    note.set_text("\n".join(textwrap.fill(par, 34) if par else "" for par in note.get_text().split("\n")))
    footnote(fig, "S2 baseline scenario (9.4% cost of capital), 30% substitution, cost at the kiln gate. NH3 is shipped as "
             "ammonia and cracked back to hydrogen at the plant; direct H2 is delivered as compressed gas by truck or pipeline. "
             "Main case: purified-H2 cracker, 90% recovery, central receiving terminal.\n"
             "c: every case cracks ammonia; they differ in purification and heat. Unpurified gas (about 75% H2, 25% N2) goes "
             "straight to the burner (98% and 95% of H2 recovered); purified cases remove the nitrogen (90% and 84.6% "
             "recovered, plus separation electricity). Heat: free heat (optimistic), assumed low-cost kiln heat (EUR 0.02/kWh) or "
             "bought heat (EUR 0.13/kWh). *Burning unpurified cracked gas in a kiln (combustion, NOx, burners) is unproven, "
             "and plant waste heat is also wanted for drying and carbon capture. c is an analytical sensitivity on the core "
             "results.\n"
             "At 30%, Ibese and Kalambaina (direct H2) and Ibese, Obu and Kalambaina (NH3) reuse the design solved for "
             "Obajana, scaled by demand (exact under the linear plant model).")
    headline(fig, "Ammonia is cheaper for plants far from good resources and direct hydrogen near them, if cracking costs stay low",
             gap_in=0.1, fontsize=8.3)
    # Merged with the delivery figure into Figure 4
    # (plot_chapter2_supply_and_carrier.py), which reuses panel_cracker. Kept for the record.
    archive = ROOT / "plots" / "chapter2" / "archive" / "retired_audited_final"
    archive.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(archive / f"route_comparison_S2.{ext}", dpi=300, bbox_inches="tight")
    print("Saved plots/chapter2/archive/retired_audited_final/route_comparison_S2.png/.pdf")


if __name__ == "__main__":
    main()
