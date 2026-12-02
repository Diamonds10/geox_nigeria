"""Figure 4: where each plant's hydrogen comes from, and in which form (S2, 30% substitution).

Combines the delivery geography with the carrier comparison.

a  Least-cost source for each plant and route; arrows point from source to plant;
   plants are marked by the cheaper route (plot_chapter2_delivery_geography.draw_map).
b  Delivered cost by component from that source, with source zone, mode, distance,
   transport and cracking shares, and the cheaper route by how much (draw_breakdown).
c  Cost gap between the routes under four cracker cases, with the tipping points
   (plot_chapter2_route_comparison.panel_cracker).
"""

from __future__ import annotations

import sys
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import geopandas as gpd  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from chapter2_style import PAGE_WIDTH_IN, compact_style, footnote, headline, save  # noqa: E402
from plot_chapter2_delivery_geography import (  # noqa: E402
    RESULTS, ROOT, circuity_note, core_table, draw_breakdown, draw_map,
)
from plot_chapter2_route_comparison import decomposition, panel_cracker  # noqa: E402


def main() -> None:
    core = core_table()
    matrix = pd.read_csv(RESULTS / "zone_plant_matrix_S2.csv")
    circuity = pd.read_csv(RESULTS / "circuity_sensitivity_S2.csv")
    plants = pd.read_csv(ROOT / "parameters" / "NG" / "cement" / "chapter2_demand_basis.csv")
    plants["short"] = plants.plant.str.split().str[0]
    plants = plants.set_index("short")
    hexes = gpd.read_file(ROOT / "data" / "NG" / "hex_final_NG.geojson")[["h3_index", "geometry"]]
    advantage = decomposition().nh3_advantage

    compact_style()
    fig = plt.figure(figsize=(PAGE_WIDTH_IN, 7.0))
    grid = fig.add_gridspec(2, 1, height_ratios=[1.3, 1], hspace=0.36, left=0.0, right=1.0, top=0.94, bottom=0.12)
    top = grid[0].subgridspec(1, 2, width_ratios=[1, 1.08], wspace=0.42)
    bottom = grid[1].subgridspec(1, 2, width_ratios=[2.75, 1], wspace=0.04)
    draw_map(fig.add_subplot(top[0]), core, matrix, plants, hexes, advantage)
    draw_breakdown(fig.add_subplot(top[1]), core, matrix, advantage)
    note_ax = fig.add_subplot(bottom[1])
    panel_cracker(fig.add_subplot(bottom[0]), note_ax)
    note = note_ax.texts[0]
    note.set_text("\n".join(textwrap.fill(par, 34) if par else "" for par in note.get_text().split("\n")))
    footnote(fig,
             "S2 baseline scenario (9.4% cost of capital), 30% thermal substitution, 2023 weather, cost at the kiln gate. "
             "Each plant is supplied from a single hexagon; routes are straight lines, not road or pipeline alignments. "
             "NH3 is cracked back to hydrogen at the plant; direct H2 is delivered as compressed gas. a and b: central "
             "purified-H2 cracker (90% recovery) plus receiving terminal; transport share = transport and conversion / "
             "delivered cost. " + circuity_note(circuity) + "\n"
             "c: the cases differ in purification and heat. Unpurified gas (about 75% H2, 25% N2) goes straight to the "
             "burner (98% and 95% recovered); purified cases remove the nitrogen (90% and 84.6%, plus separation "
             "electricity). Heat: free heat (optimistic), assumed low-cost kiln heat (EUR 0.02/kWh) or bought heat (EUR 0.13/kWh); "
             "Figure S4 tests the central cracker without kiln heat. "
             "*Burning unpurified cracked gas in a kiln is unproven. Delivered cost from the best site in every zone: "
             "Figure S2. At 30%, Ibese and Kalambaina (direct H2) and Ibese, Obu and Kalambaina (NH3) reuse the design "
             "solved for Obajana, scaled by demand (exact under the linear plant model).")
    headline(fig, "Ammonia trucked from the North East is cheapest for three plants and on-site hydrogen for "
                  "Kalambaina, unless cracking is costly", gap_in=0.1, fontsize=8.3)
    save(fig, "supply_and_carrier_S2_30pct")


if __name__ == "__main__":
    main()
