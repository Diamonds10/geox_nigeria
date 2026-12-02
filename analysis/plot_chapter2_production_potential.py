"""Figure: where green hydrogen and ammonia can be produced, and how much (S2, 30%).

Reads the tables written by build_chapter2_production_envelope.py.

a, b  Source cost (production + water, no transport) of a constant, kiln-like
      supply at every hexagon, for direct H2 and for NH3 expressed per kg of
      useful H2 recovered at the kiln (6.26 kg NH3 per kg; cracking excluded).
      Stars: cheapest site in each geopolitical zone, labelled with its cost
      and cost-preserving envelope.
c     Cost-supply curve of the envelope against the four plants' useful-H2
      demand at 30, 60 and 100% substitution.
d     Envelope by zone and cost band, with zone shares (one decimal).

Main figure (production_potential_S2): envelope on land excluding forest and
steep slopes. Supplementary
figure (production_potential_S2_geox_land): panels c and d on the GeoX-eligible
land used by the optimisation. Costs do not depend on the land case; only the
envelope (how much each site can supply) does. Every site selected in the core
delivered-cost results fits the stricter land at 30% and 60%; at 100% the
selected sites sit at their land limit on both land cases.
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

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "analysis"))
from chapter2_geo import ZONES, smoothed_zone_shapes  # noqa: E402

RESULTS = ROOT / "results" / "chapter2"
OUT = ROOT / "plots" / "chapter2" / "audited_final"
INK, INK2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e6e5e0", "#fcfcfb"
ROUTE_COLOUR = {"hydrogen": "#2a78d6", "ammonia": "#eb6834"}
ROUTE_LABEL = {"hydrogen": "Direct H2", "ammonia": "NH3 (recoverable-H2 equivalent)"}
BAND_COLOURS = ["#0f5c4f", "#2f8f7c", "#7cc3b1", "#d3ece5"]
BAND_LABELS = ["< 7", "7-8", "8-9", "≥ 9"]
# Land cases: envelope column, summary-column suffix, label.
LAND = {
    "strict": ("envelope_mt_useful_h2_strict_land", "_strict_land", "excluding forest and steep land"),
    "geox": ("envelope_mt_useful_h2", "", "GeoX-eligible land"),
}
PLANT_LABEL_OFFSET = {"Obajana": (0.25, 0.15, "left"), "Obu": (0.25, -0.05, "left"),
                      "Ibese": (0.2, -0.3, "left"), "Kalambaina": (0.2, -0.3, "left")}
# Label anchor positions (lon, lat) for the cheapest site in each zone.
STAR_LABEL_POS = {"North West": (9.7, 14.75), "North East": (12.9, 14.75),
                  "North Central": (13.6, 9.0), "South West": (2.3, 9.6),
                  "South South": (4.3, 5.0), "South East": (9.6, 4.3)}
ZONE_ABBR = {"North East": "NE", "North West": "NW", "North Central": "NC",
             "South West": "SW", "South South": "SS", "South East": "SE"}


def load():
    hexes = gpd.read_file(ROOT / "data" / "NG" / "hex_final_NG.geojson")[["h3_index", "geometry"]]
    env = pd.read_csv(RESULTS / "production_envelope_by_hex_S2.csv")
    zones = pd.read_csv(RESULTS / "production_envelope_by_zone_S2.csv")
    summary = pd.read_csv(RESULTS / "production_envelope_summary_S2.csv").set_index("product")
    plants = pd.read_csv(ROOT / "parameters" / "NG" / "cement" / "chapter2_demand_basis.csv")
    zone_shapes = smoothed_zone_shapes()
    return hexes, env, zones, summary, plants, zone_shapes


def draw_map(ax, hexes, env, product, norm, zone_shapes, plants):
    data = hexes.merge(env[env["product"] == product], on="h3_index")
    data[~data.feasible].plot(ax=ax, color="#d9d8d3", edgecolor="none")
    data[data.feasible].plot(ax=ax, column="source_cost_eur_per_kg_useful_h2", cmap="viridis_r",
                             norm=norm, edgecolor="none")
    zone_shapes.boundary.plot(ax=ax, color="white", linewidth=1.4)
    zone_shapes.boundary.plot(ax=ax, color=INK2, linewidth=0.5)
    for zone, shp in zone_shapes.geometry.items():
        p = shp.representative_point()
        ax.text(p.x, p.y, ZONE_ABBR[zone], fontsize=6, color="white", ha="center", va="center",
                fontweight="bold", alpha=0.9)
    feasible = data[data.feasible]
    for row in plants.itertuples():
        ax.plot(row.longitude, row.latitude, marker="^", markersize=5.5, color="white",
                markeredgecolor=INK, markeredgewidth=0.8, zorder=5)
        name = row.plant.split()[0]
        dx, dy, ha = PLANT_LABEL_OFFSET.get(name, (0.2, -0.3, "left"))
        ax.text(row.longitude + dx, row.latitude + dy, name, fontsize=5.8, color=INK, ha=ha,
                fontstyle="italic", zorder=6)
    for zone in ZONES:
        z = feasible[feasible.zone == zone]
        best = z.loc[z.source_cost_eur_per_kg_useful_h2.idxmin()]
        c = best.geometry.representative_point()
        ax.plot(c.x, c.y, marker="*", markersize=8.5, color=INK, markeredgecolor="white",
                markeredgewidth=0.5, zorder=7)
        # Labels sit outside the country where possible, with a leader line.
        lx, ly = STAR_LABEL_POS[zone]
        ax.annotate(f"{ZONE_ABBR[zone]}  €{best.source_cost_eur_per_kg_useful_h2:.2f}/kg\n"
                    f"{best.envelope_mt_useful_h2_strict_land:.2f} Mt/yr",
                    (c.x, c.y), xytext=(lx, ly), fontsize=5.3, color=INK, ha="center", va="center",
                    arrowprops=dict(arrowstyle="-", color=INK2, linewidth=0.45),
                    bbox=dict(boxstyle="round,pad=0.15", fc="white", ec=GRID, alpha=0.95), zorder=8)
    ax.set_xlim(1.6, 15.2)
    ax.set_ylim(3.7, 15.6)
    ax.set_axis_off()
    ax.set_aspect("equal")


def panel_supply(ax, feasible, summary, land: str, legend: bool = True) -> None:
    """c: cost-supply curves for both carriers on one land case."""
    column, suffix, land_label = LAND[land]
    for product in ("hydrogen", "ammonia"):
        f = feasible[feasible["product"] == product].sort_values("source_cost_eur_per_kg_useful_h2")
        g = f[f[column] > 0]
        x = np.concatenate([[0], g[column].cumsum().to_numpy()])
        y = np.concatenate([g.source_cost_eur_per_kg_useful_h2.to_numpy(),
                            [g.source_cost_eur_per_kg_useful_h2.iloc[-1]]])
        ax.step(x, y, where="post", color=ROUTE_COLOUR[product], linewidth=1.2, label=ROUTE_LABEL[product])
    s = summary.loc["hydrogen"]
    lines = []
    for pct, shade in ((30, "#b9b8b3"), (60, "#8a8984"), (100, INK2)):
        need = s[f"demand_{pct}pct_mt_useful_h2"]
        ax.axvline(need, color=shade, linewidth=0.8, zorder=0)
        ax.text(need * 1.04, 6.3, f"{pct}%", fontsize=6, color=INK2, ha="left", va="bottom")
        lines.append(f"{pct}%: {need:.2f} Mt; sites: H2 {int(s[f'cheapest_sites_needed_{pct}pct{suffix}'])}, "
                     f"NH3 {int(summary.loc['ammonia', f'cheapest_sites_needed_{pct}pct{suffix}'])}")
    share = 100 * s["demand_100pct_mt_useful_h2"] / s[column]
    ax.text(1.05, 11.0, "Four plants' H2 demand\n" + "\n".join(lines)
            + f"\n100% = {share:.1f}% of the H2\nenvelope ({s[column]:.1f} Mt)",
            fontsize=5.8, color=INK2, va="top", linespacing=1.3,
            bbox=dict(boxstyle="round,pad=0.3", fc=SURFACE, ec=GRID))
    ax.set_xscale("log")
    ax.set_xlim(0.1, 120)
    ax.set_ylim(6.2, 11.2)
    ax.set_xlabel("Cumulative envelope, cheapest sites first (Mt useful H2/yr, log scale)")
    ax.set_ylabel("Source cost (EUR/kg useful H2)")
    ax.grid(color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    if legend:
        ax.legend(frameon=False, loc="lower right", fontsize=6.2, handlelength=1.8)
        # Why the NH3 line has bigger steps.
        ax.annotate("Each step is one site:\nwidth = its output,\nheight = its cost.\nNH3's first sites are\n"
                    "larger and further\napart in cost, so its\nsteps are bigger",
                    xy=(0.45, 6.97), xytext=(0.115, 8.5), fontsize=5.6, color=ROUTE_COLOUR["ammonia"],
                    ha="left", va="center", linespacing=1.2,
                    bbox=dict(boxstyle="round,pad=0.25", fc=SURFACE, ec="none"),
                    arrowprops=dict(arrowstyle="-", color=ROUTE_COLOUR["ammonia"], linewidth=0.5))
    ax.set_title(f"c  Cheapest sites against the four plants' demand\n    {land_label[0].upper() + land_label[1:]}", loc="left")


def panel_zones(ax, zones, norm, land: str) -> None:
    """d: direct-H2 envelope by zone and cost band on one land case."""
    _, suffix, land_label = LAND[land]
    prefix = "strict_envelope_mt_cost_" if land == "strict" else "envelope_mt_cost_"
    share_col = "share_pct" + suffix
    # Cost bands take the maps' colours (band midpoints on the same scale): yellow = cheapest.
    band_colours = [plt.cm.viridis_r(norm(v)) for v in (6.85, 7.5, 8.5, 9.8)]
    z = zones[zones["product"] == "hydrogen"].set_index("zone").reindex(ZONES)
    nh3 = zones[zones["product"] == "ammonia"].set_index("zone").reindex(ZONES)
    max_gap = (z[share_col] - nh3[share_col]).abs().max()
    band_cols = [c for c in zones.columns if c.startswith(prefix)]
    x = np.arange(len(ZONES))
    bottom = np.zeros(len(ZONES))
    for colour, col, lab in zip(band_colours, band_cols, BAND_LABELS):
        vals = z[col].to_numpy()
        ax.bar(x, vals, 0.62, bottom=bottom, color=colour, edgecolor="white", linewidth=0.6, alpha=0.95,
               label=f"{lab} EUR/kg")
        bottom += vals
    for xi, top, share in zip(x, bottom, z[share_col]):
        ax.text(xi, top + 0.4, f"{share:.1f}%", ha="center", fontsize=6, color=INK2)
    ax.text(0.99, 0.55, f"Labels: share of the national\nenvelope (NH3 shares within\n{max_gap:.1f} points of direct H2)",
            transform=ax.transAxes, ha="right", va="top", fontsize=5.8, color=INK2, linespacing=1.3)
    ax.set_xticks(x, [zn.replace(" ", "\n") for zn in ZONES], fontsize=6.2)
    ax.tick_params(axis="x", length=0)
    ax.set_ylim(0, 33)
    ax.set_ylabel("Direct-H2 envelope (Mt H2/yr)")
    ax.grid(axis="y", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=6, title="Source cost band (EUR/kg H2)", title_fontsize=6, loc="upper right",
              handlelength=1.2, labelspacing=0.3)
    ax.set_title(f"d  Direct-H2 envelope by zone and cost band\n    {land_label[0].upper() + land_label[1:]}", loc="left")


LAND_NOTE = ("Eligible land: GLAES placements (excluding water, wetland, built-up land and coast; cropland for solar), "
             "minus forest (Copernicus LC100) and steep slopes (recomputed from HydroSHEDS); protected areas are not excluded. ")


def map_legend(fig, anchor) -> None:
    """Key to the map symbols, shared by panels a and b."""
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    handles = [
        Line2D([], [], marker="*", color=INK, markeredgecolor="white", markersize=8, linestyle="none",
               label="Cheapest site in each zone (source cost; its envelope)"),
        Line2D([], [], marker="^", color="white", markeredgecolor=INK, markersize=5.5, linestyle="none",
               label="Cement plant"),
        Patch(facecolor="#d9d8d3", label="No feasible design"),
        Line2D([], [], color=INK2, linewidth=0.6, label="Geopolitical zone (NW, NE, NC, SW, SS, SE)"),
    ]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=anchor, fontsize=6, frameon=True, ncol=4,
               facecolor="white", edgecolor=GRID, framealpha=1, handlelength=1.3, columnspacing=1.4,
               borderpad=0.4)


def main() -> None:
    from chapter2_style import PAGE_WIDTH_IN, compact_style, footnote, headline

    hexes, env, zones, summary, plants, zone_shapes = load()
    feasible = env[env.feasible]
    lo, hi = np.nanpercentile(feasible.source_cost_eur_per_kg_useful_h2, [1, 97])
    norm = Normalize(vmin=lo, vmax=hi)

    compact_style()
    fig = plt.figure(figsize=(PAGE_WIDTH_IN, 6.9))
    grid = fig.add_gridspec(2, 2, height_ratios=[1.15, 1], hspace=0.45, wspace=0.2,
                            left=0.0, right=1.0, top=0.95, bottom=0.08)
    axes = {"a": fig.add_subplot(grid[0, 0]), "b": fig.add_subplot(grid[0, 1]),
            "c": fig.add_subplot(grid[1, 0]), "d": fig.add_subplot(grid[1, 1])}
    for key, product in (("a", "hydrogen"), ("b", "ammonia")):
        draw_map(axes[key], hexes, env, product, norm, zone_shapes, plants)
        s = summary.loc[product]
        title = ("a  Direct H2 source cost\n    (production + water; transport excluded)"
                 if product == "hydrogen" else
                 "b  NH3 source cost, recoverable-H2 equivalent\n    (cracking and transport excluded)")
        axes[key].set_title(title, loc="left")
        axes[key].text(0.0, 1.0,
                       f"Technical envelope, 2023 weather,\nexcluding forest and steep land:\n"
                       f"{s.envelope_mt_useful_h2_strict_land:.0f} "
                       + ("Mt H2/yr" if product == "hydrogen" else "Mt recoverable-H2-eq./yr"),
                       transform=axes[key].transAxes, fontsize=5.8, color=INK2, va="top", ha="left")
    cbar = fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap="viridis_r"),
                        ax=[axes["a"], axes["b"]], orientation="horizontal", fraction=0.035,
                        pad=0.02, aspect=45, extend="max", shrink=0.7)
    cbar.ax.tick_params(labelsize=6, length=2, pad=1)
    cbar.set_label("Source cost: production + water, no transport (EUR/kg H2; NH3 per kg recoverable H2 at 90% recovery)",
                   fontsize=6.2)
    panel_supply(axes["c"], feasible, summary, "strict")
    panel_zones(axes["d"], zones, norm, "strict")
    map_legend(fig, (0.5, 0.522))
    footnote(fig,
             "S2 finance (9.4%), 2023 weather, constant (kiln-like) supply including storage. Envelope: each hexagon's least-cost "
             "design scaled at unchanged unit cost until its first land limit; all eligible hexagons developed independently; no "
             "water, grid, build-rate or competing-land-use limits. A technical envelope, not a forecast of deployable supply. "
             "NH3 costs exclude cracking.\n"
             + LAND_NOTE +
             "Costs do not depend on the land case; the envelope on GeoX-eligible land (87 Mt H2/yr) is in the supplementary material.\n"
             "c: sites are added from the cheapest to the most expensive; the line shows how much hydrogen they could supply "
             "in total (x) and the cost of the last site added (y).")
    headline(fig, "Nigeria's renewable potential far exceeds the plants' needs, but the cheapest sites are few and northern",
             gap_in=0.12, fontsize=8.5)
    OUT.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(OUT / f"production_potential_S2.{ext}", dpi=300, bbox_inches="tight")
    print("Saved plots/chapter2/audited_final/production_potential_S2.png/.pdf")

    # Supplementary: panels c and d on the GeoX-eligible land used by the optimisation.
    fig, (ax_c, ax_d) = plt.subplots(1, 2, figsize=(PAGE_WIDTH_IN, 3.1),
                                     gridspec_kw={"wspace": 0.22, "left": 0.07, "right": 1.0, "top": 0.86, "bottom": 0.16})
    panel_supply(ax_c, feasible, summary, "geox", legend=True)
    panel_zones(ax_d, zones, norm, "geox")
    g, st = summary.loc["hydrogen"], summary.loc["hydrogen"]
    footnote(fig,
             f"As Figure 3c-d, on the GeoX-eligible land used in the optimisation (GLAES placements, forest and steep slopes not "
             f"excluded): direct-H2 envelope {g.envelope_mt_useful_h2:.1f} Mt/yr against "
             f"{st.envelope_mt_useful_h2_strict_land:.1f} Mt/yr when forest and steep land are excluded. Forest removal mainly "
             "affects the south, so northern shares rise on the stricter land. Costs and the number of cheapest sites needed at "
             "30, 60 and 100% are the same on both land cases. S2 finance, 2023 weather.")
    headline(fig, "On the GeoX-eligible land the envelope is larger, but the cheapest sites and site counts are unchanged",
             gap_in=0.1, fontsize=8.5)
    for ext in ("png", "pdf"):
        fig.savefig(OUT / f"production_potential_S2_geox_land.{ext}", dpi=300, bbox_inches="tight")
    print("Saved plots/chapter2/audited_final/production_potential_S2_geox_land.png/.pdf")


if __name__ == "__main__":
    main()
