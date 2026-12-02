"""Figure for the scale half of sub-question 1: why delivered cost changes with substitution.

S2 finance. For each plant and route, delivered cost at 30, 60 and 100%
substitution split into production (with water), transport and conversion, and
NH3 cracking plus receiving terminal. Above each bar: source zone and delivery
mode. A bar is flagged "land limit" when the plant keeps the same source
hexagon as at the previous level and its production cost rises by more than
1%, which happens only when that hexagon's renewable land bound binds.

Writes results/chapter2/scale_explained_S2.csv.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from chapter2_style import (  # noqa: E402
    COMPONENT_COLOUR, INK, INK2, MUTED, PLANTS, RESULTS, ROUTE_COLOUR, ROUTE_LABEL, apply_style, footer, grid_y,
    save,
)
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

ZONE_ABBR = {"North East": "NE", "North West": "NW", "North Central": "NC", "South West": "SW",
             "South South": "SS", "South East": "SE"}
MODE = {"trucking": "truck", "pipeline": "pipe", "local": "local"}


def table() -> pd.DataFrame:
    c = pd.read_csv(RESULTS / "comparable_delivered_h2_core.csv")
    c = c[c.finance_scenario == "S2"].copy()
    c["short"] = c.plant.str.split().str[0]
    zones = pd.read_csv(RESULTS / "production_envelope_by_hex_S2.csv").drop_duplicates("h3_index").set_index("h3_index").zone
    c["zone"] = c.best_h3_index.map(zones).map(ZONE_ABBR)
    c["mode"] = np.where(c.transport_and_conversion_eur_per_kg_useful_h2 <= 1e-9, "local", c.selected_transport_mode)
    c["production_water"] = c.production_eur_per_kg_useful_h2 + c.water_eur_per_kg_useful_h2
    c["cracking_terminal"] = (c.reconversion_eur_per_kg_useful_h2
                              + c.receiving_storage_and_vaporisation_eur_per_kg_useful_h2)
    c = c.sort_values(["delivery_case", "short", "substitution_pct"])
    prev_site = c.groupby(["delivery_case", "short"]).best_h3_index.shift()
    prev_prod = c.groupby(["delivery_case", "short"]).production_eur_per_kg_useful_h2.shift()
    c["land_limit"] = (c.best_h3_index == prev_site) & (c.production_eur_per_kg_useful_h2 > prev_prod * 1.01)
    c["site_changed"] = prev_site.notna() & (c.best_h3_index != prev_site)
    cols = ["delivery_case", "short", "substitution_pct", "best_h3_index", "zone", "mode", "production_water",
            "transport_and_conversion_eur_per_kg_useful_h2", "cracking_terminal", "total_eur_per_kg_useful_h2",
            "site_changed", "land_limit"]
    out = c[cols].rename(columns={"short": "plant", "transport_and_conversion_eur_per_kg_useful_h2": "transport"})
    out.to_csv(RESULTS / "scale_explained_S2.csv", index=False, float_format="%.4f")
    return out


def main() -> None:
    apply_style()
    t = table()
    print(t.round(3).to_string(index=False))
    fig, axes = plt.subplots(2, 4, figsize=(14, 7.6), sharey=True)
    for row, route in enumerate(("h2_25bar", "nh3_carrier")):
        for col, plant in enumerate(PLANTS):
            ax = axes[row, col]
            d = t[(t.delivery_case == route) & (t.plant == plant)]
            x = np.arange(3)
            bottom = np.zeros(3)
            for column, colour, label in (("production_water", COMPONENT_COLOUR["production"], "Production and water"),
                                          ("transport", COMPONENT_COLOUR["transport"], "Transport and conversion"),
                                          ("cracking_terminal", COMPONENT_COLOUR["cracking"], "NH3 cracking and terminal")):
                vals = d[column].to_numpy()
                ax.bar(x, vals, 0.62, bottom=bottom, color=colour, edgecolor="white", linewidth=0.8, label=label)
                bottom += vals
            for xi, r in zip(x, d.itertuples()):
                ax.text(xi, r.total_eur_per_kg_useful_h2 + 0.12, f"{r.total_eur_per_kg_useful_h2:.2f}",
                        ha="center", fontsize=7.8, color=INK, fontweight="bold")
                tag = f"{r.zone} · {MODE[r.mode]}"
                ax.text(xi, r.total_eur_per_kg_useful_h2 + 0.62, tag, ha="center", fontsize=7.1,
                        color=INK2 if not r.site_changed else ROUTE_COLOUR[route])
                if r.land_limit:
                    ax.text(xi, r.total_eur_per_kg_useful_h2 + 1.1, "land limit", ha="center", fontsize=7,
                            color=INK, fontstyle="italic")
            ax.set_xticks(x, ["30%", "60%", "100%"])
            ax.set_ylim(0, 10.6)
            grid_y(ax)
            if row == 0:
                ax.set_title(plant, loc="center", fontsize=10, fontweight="bold")
            if col == 0:
                ax.set_ylabel(f"{ROUTE_LABEL[route]}\nDelivered cost (EUR/kg useful H2)")
    handles = [Patch(color=COMPONENT_COLOUR["production"], label="Production and water"),
               Patch(color=COMPONENT_COLOUR["transport"], label="Transport and conversion"),
               Patch(color=COMPONENT_COLOUR["cracking"], label="NH3 cracking and receiving terminal")]
    fig.legend(handles=handles, loc="upper center", ncol=3, fontsize=8.5, bbox_to_anchor=(0.5, 1.02))
    footer(fig, "S2 finance (9.4%). Labels above bars: source zone and delivery mode; coloured label = the source hexagon "
           "changed from the previous level. 'Land limit': same hexagon as the previous level, production cost up by more "
           "than 1%\nbecause its renewable land bound binds. Each plant is supplied from a single hexagon; plants do not share "
           "capacity.", y=-0.04)
    fig.tight_layout(rect=(0, 0.02, 1, 0.97))
    archive = RESULTS.parent.parent / "plots" / "chapter2" / "archive" / "retired_audited_final"
    archive.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(archive / f"scale_explained_technical_S2.{ext}", dpi=300, bbox_inches="tight")
    print("Saved plots/chapter2/archive/retired_audited_final/scale_explained_technical_S2.png/.pdf")


if __name__ == "__main__":
    main()
