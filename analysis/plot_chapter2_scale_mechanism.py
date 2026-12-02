"""Figure: where demand-scale effects come from in the Chapter 2 model.

Computed directly from the GeoX cost functions used in the transport step
(``functions.pipeline_costs`` and ``functions.direct_h2_trucking_cost``), with
the core Nigeria pipeline workbook, S2 finance and Obajana's audited demand. No
optimisation results are read, so the figure is independent of runs in
progress. Production cost per kg is not plotted: in the linear plant model it
does not change with demand at a given site unless a resource limit binds.
Road-construction cost for trucking is excluded (it depends on each site's
distance to the road network).
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "main"))
import functions  # noqa: E402

_READ = pd.read_excel
_CACHE: dict = {}


def _cached(path, *args, **kwargs):
    key = (str(path), repr(args), repr(sorted(kwargs.items())))
    if key not in _CACHE:
        _CACHE[key] = _READ(path, *args, **kwargs)
    return _CACHE[key].copy()


functions.pd.read_excel = _cached

PIPELINE = ROOT / "parameters/chapter2/pipeline_corrected/hydrogen_pipeline_parameters_nigeria_2023.xlsx"
TRANSPORT = ROOT / "parameters/chapter2/transport_harmonised/hydrogen_transport_parameters.xlsx"
CONVERSION = ROOT / "parameters/NG/hydrogen/conversion_parameters_chapter2.xlsx"
COUNTRY = ROOT / "parameters/NG/hydrogen/country_parameters_S2.xlsx"
OUT = ROOT / "plots" / "chapter2" / "audited_draft"
PLANT = "Obajana Cement"
FIXED_DISTANCE_KM = 750.0

INK, INK2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e6e5e0", "#fcfcfb"
LEVEL_COLOURS = {30: "#9ec5f0", 60: "#4f8fd9", 100: "#1c4f91"}  # ordinal single hue


def inputs() -> tuple[float, float, float, dict[int, float]]:
    country = pd.read_excel(COUNTRY).iloc[0]
    demand = {}
    for level in (30, 60, 100):
        frame = pd.read_excel(
            ROOT / f"parameters/NG/hydrogen/demand_parameters_{level}pct_25bar.xlsx",
            index_col="Demand center",
        )
        demand[level] = float(frame.loc[PLANT, "Annual demand [kg/a]"])
    return (
        float(country["Electricity price (euros/kWh)"]),
        float(country["Heat price (euros/kWh)"]),
        float(country["Infrastructure interest rate"]),
        demand,
    )


def pipeline(distance, quantity, elec, rate):
    annual, size = functions.pipeline_costs(distance, quantity, elec, PIPELINE, rate, "euros")
    return annual / quantity, size


def truck(distance, quantity, elec, heat, rate):
    return functions.direct_h2_trucking_cost(
        "25 bar", quantity, distance, elec, heat, rate, CONVERSION, TRANSPORT, "euros"
    )


def main() -> None:
    elec, heat, rate, demand = inputs()
    plt.rcParams.update({
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
        "axes.edgecolor": "#8a8984", "axes.labelcolor": INK2, "xtick.color": INK2,
        "ytick.color": INK2, "text.color": INK, "font.size": 9,
        "axes.spines.top": False, "axes.spines.right": False,
    })
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2))

    quantities = np.linspace(20e6, 400e6, 200)
    pipe, sizes = zip(*(pipeline(FIXED_DISTANCE_KM, q, elec, rate) for q in quantities))
    trucks = [truck(FIXED_DISTANCE_KM, q, elec, heat, rate) for q in quantities]
    pipe = np.array(pipe)
    small = np.array([s == "Small Pipeline" for s in sizes])
    ax1.plot(quantities[small] / 1e6, pipe[small], color=INK, linewidth=2, label="Pipeline, small (20 inch)")
    ax1.plot(quantities[~small] / 1e6, pipe[~small], color=INK, linewidth=2, linestyle=(0, (1, 1.5)),
             label="Pipeline, medium (36 inch)")
    ax1.plot(quantities / 1e6, trucks, color=INK2, linewidth=1.6, linestyle="--", label="500-bar tube trailer")
    for level, q in demand.items():
        ax1.axvline(q / 1e6, color=LEVEL_COLOURS[level], linewidth=1.2)
        ax1.text(q / 1e6, 0.08, f" {level}%", color=INK2, va="bottom")
    threshold = quantities[~small][0] / 1e6
    ax1.annotate("size-class step", xy=(threshold, pipe[~small][0]), xytext=(threshold + 25, pipe[~small][0] + 0.6),
                 arrowprops={"arrowstyle": "-", "color": INK2, "linewidth": 0.8}, color=INK2)
    ax1.set_ylim(0, 3.4)
    ax1.set_xlabel(f"Annual H2 demand (kt/yr); vertical lines mark {PLANT.split()[0]} at 30/60/100%")
    ax1.set_ylabel("Transport cost (EUR/kg H2)")
    ax1.set_title(f"A. Cost per kg against demand, {FIXED_DISTANCE_KM:.0f} km route", loc="left")
    ax1.grid(color=GRID, linewidth=0.6)
    ax1.set_axisbelow(True)
    ax1.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.17), ncol=3)

    distances = np.linspace(25, 1200, 120)
    for level, q in demand.items():
        colour = LEVEL_COLOURS[level]
        ax2.plot(distances, [pipeline(d, q, elec, rate)[0] for d in distances], color=colour, linewidth=2)
        ax2.plot(distances, [truck(d, q, elec, heat, rate) for d in distances], color=colour,
                 linewidth=1.4, linestyle="--")
        end = pipeline(distances[-1], q, elec, rate)
        offset = {30: 0.0, 60: -0.12, 100: 0.12}[level]
        ax2.text(distances[-1] + 15, end[0] + offset, f"{level}% pipeline ({end[1].split()[0].lower()})",
                 color=INK2, va="center", fontsize=8)
    crossing = next(
        d for d in distances
        if pipeline(d, demand[30], elec, rate)[0] > truck(d, demand[30], elec, heat, rate)
    )
    ax2.axvline(crossing, color=INK2, linewidth=0.8, linestyle=":")
    ax2.text(crossing + 10, 0.15, f"30%: trucking cheaper\nbeyond ~{crossing:.0f} km", color=INK2, fontsize=8)
    ax2.set_xlim(0, 1500)
    ax2.set_xlabel("Production site to plant, geodesic distance (km)")
    ax2.set_ylabel("Transport cost (EUR/kg H2)")
    ax2.set_title("B. Cost per kg against distance (solid: pipeline; dashed: truck)", loc="left")
    ax2.grid(color=GRID, linewidth=0.6)
    ax2.set_axisbelow(True)

    fig.suptitle(
        "Demand-scale effects arise in delivery: fixed per-km pipeline cost is spread over more H2 "
        "(Nigeria pipeline CAPEX, S2 finance, 25-bar handoff)",
        x=0.01, ha="left", fontsize=10,
    )
    fig.tight_layout()
    OUT.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(OUT / f"scale_mechanism_transport.{ext}", dpi=300, bbox_inches="tight")
    print(f"Saved plots/chapter2/audited_draft/scale_mechanism_transport.png/.pdf; 30% crossover ~{crossing:.0f} km")


if __name__ == "__main__":
    main()
