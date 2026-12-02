"""Supplementary figure: does ammonia's carrier advantage survive without kiln heat?

Direct-H2 minus ammonia-route delivered cost at 30% substitution, against the cracker
heat cost per kg of useful H2, one panel per cost-of-capital scenario. Above zero,
ammonia is the cheaper carrier. Heat cost shifts the ammonia route one for one, so
each line is straight; the three marked cases are assumed low-cost kiln heat, tail gas (upper
bound) plus electric heat, and fully electric heat
(analysis/build_chapter2_cracker_heat_sensitivity.py).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_chapter2_cracker_heat_sensitivity import heat_cases  # noqa: E402
from chapter2_style import (  # noqa: E402
    GRID, INK, INK2, PAGE_WIDTH_IN, PLANT_COLOUR, PLANTS, RESULTS, ROUTE_COLOUR, compact_style,
    grid_y, save,
)
import matplotlib.pyplot as plt  # noqa: E402

SCENARIOS = [("S4", "6.4%"), ("S2", "9.4% (baseline)"), ("S3", "13.3%"), ("S1", "16.3%")]
X_MAX = 1.2


def main() -> None:
    compact_style()
    d = pd.read_csv(RESULTS / "cracker_heat_sensitivity.csv")
    d = d[(d.substitution_pct == 30) & (d.heat_case == "surplus_kiln_heat")]
    d["short"] = d.plant.str.split().str[0]
    cases = heat_cases()
    core_heat = cases["surplus_kiln_heat"]
    tail = (cases["tail_gas_electric_90"], cases["tail_gas_electric_85"])
    marks = [(core_heat, "Assumed\nkiln heat"), (sum(tail) / 2, "Tail gas\n+ electric"), (cases["fully_electric"], "Fully\nelectric")]

    fig, axes = plt.subplots(1, 4, figsize=(PAGE_WIDTH_IN, 2.6), sharey=True, gridspec_kw={"wspace": 0.22})
    x = np.array([0.0, X_MAX])
    for ax, (scen, label) in zip(axes, SCENARIOS):
        ax.axhspan(0, 2, color=ROUTE_COLOUR["nh3_carrier"], alpha=0.06, lw=0)
        ax.axhspan(-2, 0, color=ROUTE_COLOUR["h2_25bar"], alpha=0.06, lw=0)
        ax.axhline(0, color=INK, lw=0.8)
        ax.axvspan(*tail, color=INK2, alpha=0.25, lw=0)
        for xv, _ in (marks[0], marks[2]):
            ax.axvline(xv, color=INK2, lw=0.6, ls=(0, (3, 2)))
        g = d[d.finance_scenario == scen].set_index("short")
        for plant in PLANTS:
            margin = g.loc[plant, "direct_minus_nh3_eur_per_kg"]
            ax.plot(x, margin - (x - core_heat), color=PLANT_COLOUR[plant], lw=1.4, label=plant)
            ax.plot(core_heat, margin, "o", ms=3.2, color=PLANT_COLOUR[plant], mec="white", mew=0.5, zorder=3)
        ax.set_title(label)
        ax.set_xlim(0, X_MAX)
        ax.set_ylim(-1.4, 1.7)
        ax.set_xticks([0, 0.4, 0.8, 1.2])
        grid_y(ax)
        ax.set_xlabel("Cracker heat cost (€/kg H$_2$)")
    axes[0].set_ylabel("Direct H$_2$ minus NH$_3$ route (€/kg H$_2$)")
    axes[0].text(0.03, 1.6, "NH$_3$ cheaper", color=ROUTE_COLOUR["nh3_carrier"], fontsize=6.2, va="top")
    axes[0].text(0.03, -1.3, "Direct H$_2$ cheaper", color=ROUTE_COLOUR["h2_25bar"], fontsize=6.2, va="bottom")
    for xv, text in marks:
        axes[-1].text(xv + 0.02, -1.36, text, fontsize=5.6, color=INK2, va="bottom")
    axes[0].legend(loc="lower left", bbox_to_anchor=(0.0, 1.13), ncol=4, handlelength=1.6, columnspacing=1.2)
    save(fig, "cracker_heat_sensitivity")


if __name__ == "__main__":
    main()
