"""Shared visual style for the paper figures.

Matches plot_chapter2_production_potential.py and
plot_chapter2_delivery_geography.py: warm off-white surface, ink text, blue
for direct H2, orange for the NH3 carrier, viridis_r for cost surfaces.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results" / "chapter2"
OUT = ROOT / "plots" / "chapter2" / "audited_final"

INK, INK2, MUTED, GRID, SURFACE = "#0b0b0b", "#52514e", "#8a8984", "#e6e5e0", "#fcfcfb"
ROUTE_COLOUR = {"h2_25bar": "#2a78d6", "nh3_carrier": "#eb6834"}
ROUTE_LABEL = {"h2_25bar": "Direct H2", "nh3_carrier": "NH3 carrier"}
ROUTE_MARKER = {"h2_25bar": "o", "nh3_carrier": "s"}
PLANTS = ["Obajana", "Ibese", "Obu", "Kalambaina"]
# Validated with the dataviz palette checker (adjacent order as stacked):
# production, water, transport, cracking, terminal.
COMPONENT_COLOUR = {
    "production": "#6250d6", "water": "#1baf7a", "transport": "#e34948",
    "cracking": "#eda100", "terminal": "#e87ba4",
}
# Fuels (validated set): petcoke, coal, Dangote mix, natural gas.
FUEL_COLOUR = {
    "petcoke_benchmark": "#6250d6", "coal_benchmark": "#008300",
    "dangote_2023_proxy": "#eda100", "natural_gas_benchmark": "#1baf7a",
}
# Plants (validated all-pairs, kept clear of the route blue and orange).
PLANT_COLOUR = {"Obajana": "#6250d6", "Ibese": "#1baf7a", "Obu": "#eda100", "Kalambaina": "#e87ba4"}
# Ordinal ramp for 30 / 60 / 100% substitution.
SUBSTITUTION_COLOUR = {30: "#86c9b3", 60: "#2f9a7c", 100: "#0f5c4f"}
REFERENCE_GREY = "#8a8984"
FUEL_LABEL = {
    "petcoke_benchmark": "Petcoke", "coal_benchmark": "Coal",
    "dangote_2023_proxy": "Dangote fuel mix", "natural_gas_benchmark": "Natural gas",
}


def apply_style() -> None:
    plt.rcParams.update({
        "font.size": 9, "axes.edgecolor": MUTED, "axes.labelcolor": INK2,
        "xtick.color": INK2, "ytick.color": INK2, "text.color": INK,
        "axes.spines.top": False, "axes.spines.right": False,
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
        "axes.titlesize": 10, "axes.titlelocation": "left", "legend.frameon": False,
    })


def grid_y(ax) -> None:
    ax.grid(axis="y", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)


def grid_x(ax) -> None:
    ax.grid(axis="x", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)


def footer(fig, text: str, y: float = 0.01) -> None:
    fig.text(0.01, y, text, fontsize=7.5, color=INK2, va="bottom")


def save(fig, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(OUT / f"{name}.{ext}", dpi=300, bbox_inches="tight")
    print(f"Saved plots/chapter2/audited_final/{name}.png/.pdf")


PAGE_WIDTH_IN = 7.48  # double-column width, 190 mm; draw at this size so font sizes are printed sizes


def compact_style() -> None:
    """House style at page width: 6-7 pt text, 7.5 pt panel titles."""
    apply_style()
    plt.rcParams.update({"font.size": 6.5, "axes.titlesize": 7.5, "axes.labelsize": 6.5,
                         "xtick.labelsize": 6.2, "ytick.labelsize": 6.2, "legend.fontsize": 6.2,
                         "axes.linewidth": 0.6, "lines.linewidth": 1.2})


def footnote(fig, text: str, fontsize: float = 6.5, gap_in: float = 0.12, width: int = 150) -> None:
    """Source and method note placed a fixed gap below the lowest rendered panel element.

    Each paragraph (split on newlines) is wrapped to the page width.
    """
    import textwrap

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    bottom_px = min(ax.get_tightbbox(renderer).y0 for ax in fig.axes if ax.get_visible())
    h_in = fig.get_size_inches()[1]
    wrapped = "\n".join(textwrap.fill(par, width) for par in text.split("\n"))
    fig.text(0.0, bottom_px / (h_in * fig.dpi) - gap_in / h_in, wrapped, ha="left", va="top",
             fontsize=fontsize, color=INK2, linespacing=1.3)


def headline(fig, text: str, gap_in: float = 0.22, fontsize: float = 13) -> None:
    """Figure-level takeaway headline placed a fixed gap above the highest rendered panel element."""
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    top_px = max(ax.get_tightbbox(renderer).y1 for ax in fig.axes if ax.get_visible())
    h_px = fig.get_size_inches()[1] * fig.dpi
    fig.text(0.01, top_px / h_px + gap_in / fig.get_size_inches()[1], text, ha="left", va="bottom", fontsize=fontsize,
             fontweight="bold", color=INK)
