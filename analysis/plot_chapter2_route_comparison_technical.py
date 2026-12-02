"""Figure for sub-question 2: when is NH3-mediated delivery cheaper than direct H2?

S2 finance. Reads results/chapter2/route_ranking_by_cracker_case.csv.

a  Delivered cost at each plant (30%): direct H2 (dot, with the pipeline-CAPEX
   range) against NH3 under the four cracker cases.
b  Decision map (30%): NH3 delivered cost as a function of cracker recovery and
   cracking cost. For each plant the line marks equal cost with direct H2; NH3
   is cheaper below the line. Points are the four cracker cases (plant mean).
c  Cracking-cost headroom: the highest cracking cost (EUR/kg useful H2) at
   which NH3 still matches direct H2, at 90% recovery, by plant and
   substitution level, against the central and conservative cracker costs.

NH3 carrier-chain cost scales with 1/recovery (the chain at 90% recovery is
multiplied by 0.9/recovery); the receiving terminal is held at its central
value. Writes results/chapter2/route_breakeven_S2.csv.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from chapter2_style import (  # noqa: E402
    GRID, INK, INK2, MUTED, PLANTS, RESULTS, ROUTE_COLOUR, apply_style, footer, grid_x, grid_y, save,
)
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

CASES = {  # cracker case: (label, marker, filled)
    "CG_OPT": ("Optimistic, H2/N2 gas (98%)", "D", False),
    "CG_CENTRAL": ("Central, H2/N2 gas (95%)", "^", False),
    "PURE_CENTRAL": ("Central, purified H2 (90%)", "s", True),
    "PURE_CONSERVATIVE": ("Conservative, purified H2 (84.6%)", "v", True),
}
from chapter2_style import PLANT_COLOUR as PLANT_SHADE, SUBSTITUTION_COLOUR  # noqa: E402


def load() -> pd.DataFrame:
    data = pd.read_csv(RESULTS / "route_ranking_by_cracker_case.csv")
    data = data[data.finance_scenario == "S2"].copy()
    data["short"] = data.plant.str.split().str[0]
    return data


def breakeven(data: pd.DataFrame) -> pd.DataFrame:
    central = data[data.cracker_case == "PURE_CENTRAL"].copy()
    chain90 = central.nh3_carrier_chain_eur_per_kg_useful_h2
    direct = central.direct_h2_core_nigeria_eur_per_kg
    terminal = central.receiving_terminal_central_eur_per_kg_useful_h2
    central["breakeven_recovery_at_central_cracking_cost"] = (
        chain90 * 0.9 / (direct - central.reconversion_eur_per_kg_useful_h2 - terminal))
    central["breakeven_cracking_cost_at_90pct_recovery"] = direct - terminal - chain90
    conservative = data[data.cracker_case == "PURE_CONSERVATIVE"].set_index(["short", "substitution_pct"])
    central["conservative_cracking_cost"] = [
        conservative.loc[(s, p), "reconversion_eur_per_kg_useful_h2"]
        for s, p in zip(central.short, central.substitution_pct)]
    cols = ["short", "substitution_pct", "direct_h2_core_nigeria_eur_per_kg", "nh3_total_eur_per_kg_useful_h2",
            "reconversion_eur_per_kg_useful_h2", "conservative_cracking_cost",
            "breakeven_recovery_at_central_cracking_cost", "breakeven_cracking_cost_at_90pct_recovery"]
    out = central[cols].rename(columns={"short": "plant", "reconversion_eur_per_kg_useful_h2": "central_cracking_cost"})
    out.to_csv(RESULTS / "route_breakeven_S2.csv", index=False, float_format="%.4f")
    return out


def panel_a(ax, data):
    d = data[data.substitution_pct == 30]
    for i, plant in enumerate(PLANTS):
        rows = d[d.short == plant]
        y = len(PLANTS) - 1 - i
        first = rows.iloc[0]
        lo, hi, core = (first.direct_h2_min_across_pipeline_cases, first.direct_h2_max_across_pipeline_cases,
                        first.direct_h2_core_nigeria_eur_per_kg)
        ax.plot([lo, hi], [y + 0.16, y + 0.16], color=ROUTE_COLOUR["h2_25bar"], linewidth=5, alpha=0.3,
                solid_capstyle="round")
        ax.plot(core, y + 0.16, "o", color=ROUTE_COLOUR["h2_25bar"], markersize=8, markeredgecolor="white")
        ax.plot([rows.nh3_total_eur_per_kg_useful_h2.min(), rows.nh3_total_eur_per_kg_useful_h2.max()],
                [y - 0.16, y - 0.16], color=ROUTE_COLOUR["nh3_carrier"], linewidth=1, alpha=0.6)
        for case, (label, marker, filled) in CASES.items():
            v = rows[rows.cracker_case == case].nh3_total_eur_per_kg_useful_h2.iloc[0]
            ax.plot(v, y - 0.16, marker, markersize=7.5, markeredgewidth=1.3,
                    color=ROUTE_COLOUR["nh3_carrier"] if filled else "white",
                    markeredgecolor=ROUTE_COLOUR["nh3_carrier"])
    for i, plant in enumerate(PLANTS):
        ax.plot(6.27, len(PLANTS) - 1 - i, "s", color=PLANT_SHADE[plant], markersize=8, clip_on=False, zorder=6)
    ax.set_yticks(range(len(PLANTS)), PLANTS[::-1])
    ax.set_xlabel("Delivered cost at the kiln gate (EUR/kg useful H2)")
    ax.set_xlim(6.2, 9.8)
    ax.set_ylim(-0.6, len(PLANTS) - 0.4)
    grid_x(ax)
    handles = [Line2D([], [], marker="o", color=ROUTE_COLOUR["h2_25bar"], linestyle="none", markersize=8,
                      label="Direct H2 (band: pipeline-CAPEX range)")]
    for case, (label, marker, filled) in CASES.items():
        handles.append(Line2D([], [], marker=marker, linestyle="none", markersize=7.5, markeredgewidth=1.3,
                              color=ROUTE_COLOUR["nh3_carrier"] if filled else "white",
                              markeredgecolor=ROUTE_COLOUR["nh3_carrier"], label=f"NH3, {label}"))
    ax.legend(handles=handles, fontsize=7.3, loc="upper center", bbox_to_anchor=(0.5, -0.17), ncol=2)
    ax.set_title("a  Delivered cost by cracker case (30%)")


def panel_b(ax, data):
    d = data[data.substitution_pct == 30]
    central = d[d.cracker_case == "PURE_CENTRAL"]
    r = np.linspace(0.75, 1.0, 200)
    for row in central.itertuples():
        boundary = (row.direct_h2_core_nigeria_eur_per_kg - row.receiving_terminal_central_eur_per_kg_useful_h2
                    - row.nh3_carrier_chain_eur_per_kg_useful_h2 * 0.9 / r)
        ax.plot(100 * r, boundary, color=PLANT_SHADE[row.short], linewidth=2.2)
        ax.text(100 * r[-1] + 0.4, boundary[-1], row.short, fontsize=7.5, color=INK2,
                va="center", clip_on=False)
    # One marker per plant and cracker case (plant-specific cracking cost).
    for row in d.itertuples():
        label, marker, filled = CASES[row.cracker_case]
        shade = PLANT_SHADE[row.short]
        ax.plot(100 * row.effective_recovery, row.reconversion_eur_per_kg_useful_h2, marker, markersize=6.5,
                markeredgewidth=1.2, color=shade if filled else "white", markeredgecolor=shade, zorder=5)
    ax.fill_between(100 * r, -1, 0, color="white")
    ax.text(77, 0.15, "below a plant's line: NH3 cheaper", fontsize=7.5, color=INK2)
    ax.text(77, 2.4, "above: direct H2 cheaper", fontsize=7.5, color=INK2)
    ax.set_xlim(75, 100)
    ax.set_ylim(0, 2.6)
    ax.set_xlabel("Cracker H2 recovery (%)")
    ax.set_ylabel("Cracking cost (EUR/kg useful H2)")
    grid_y(ax)
    ax.grid(axis="x", color=GRID, linewidth=0.6)
    ax.set_title("b  Where NH3 beats direct H2 (30%)")
    ax.text(77, 2.25, "markers: each plant's cracker cases", fontsize=7, color=INK2)


def panel_c(ax, be):
    width = 0.25
    for k, sub in enumerate((30, 60, 100)):
        b = be[be.substitution_pct == sub].set_index("plant").reindex(PLANTS)
        x = np.arange(len(PLANTS)) + (k - 1) * width
        ax.bar(x, b.breakeven_cracking_cost_at_90pct_recovery, width * 0.92,
               color=SUBSTITUTION_COLOUR[sub], label=f"{sub}%", edgecolor="white", linewidth=0.6)
    central = be.central_cracking_cost
    conservative = be.conservative_cracking_cost
    ax.axhspan(central.min(), central.max(), color=ROUTE_COLOUR["nh3_carrier"], alpha=0.35, linewidth=0)
    ax.axhspan(conservative.min(), conservative.max(), color=ROUTE_COLOUR["nh3_carrier"], alpha=0.15, linewidth=0)
    ax.set_xlim(-0.5, 3.5)
    ax.text(3.55, central.mean(), "central\ncracker", fontsize=7.3, color=INK2, va="center", ha="left",
            clip_on=False)
    ax.text(3.55, conservative.mean(), "conservative\ncracker", fontsize=7.3, color=INK2, va="center",
            ha="left", clip_on=False)
    ax.set_xticks(range(len(PLANTS)), PLANTS)
    ax.set_ylabel("Break-even cracking cost (EUR/kg useful H2)")
    ax.set_ylim(0, 2.3)
    grid_y(ax)
    ax.legend(title="Substitution", fontsize=7.5, title_fontsize=7.5, loc="upper left", ncol=3)
    ax.set_title("c  Cracking-cost headroom at 90% recovery")


def main() -> None:
    apply_style()
    data = load()
    be = breakeven(data)
    print(be.round(3).to_string(index=False))
    fig = plt.figure(figsize=(14, 5.6))
    grid = fig.add_gridspec(1, 3, width_ratios=[1.15, 1, 1], wspace=0.36)
    panel_a(fig.add_subplot(grid[0]), data)
    panel_b(fig.add_subplot(grid[1]), data)
    panel_c(fig.add_subplot(grid[2]), be)
    footer(fig, "Analytical sensitivity on the S2 core results, not separate optimisations. S2 finance (9.4%). NH3 chain cost scales with 1/recovery; receiving terminal at its central value. "
           "Hollow markers: cracked H2/N2 gas;\nits kiln use (combustion, NOx, burner compatibility) is unvalidated, so these cases do not support the principal route "
           "recommendation. Direct-H2 band: range across the pipeline-CAPEX cases "
           "(EHB 2021 low/central/high and Nigeria). Lines in b: equal delivered cost with direct H2 for each plant.",
           y=-0.2)
    archive = RESULTS.parent.parent / "plots" / "chapter2" / "archive" / "retired_audited_final"
    archive.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(archive / f"route_comparison_technical_S2.{ext}", dpi=300, bbox_inches="tight")
    print("Saved plots/chapter2/archive/retired_audited_final/route_comparison_technical_S2.png/.pdf")


if __name__ == "__main__":
    main()
