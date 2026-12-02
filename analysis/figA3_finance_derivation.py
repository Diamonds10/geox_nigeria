"""Appendix Figure A3: finance scenarios S1-S4, cost of capital and CRF.

Rates and scenario descriptions are read from
``parameters/NG/hydrogen/finance_scenarios.csv`` and asset lives from the model
inputs, so the figure cannot drift from the register. The earlier version
mislabelled S2/S4 as "DFI / blended" and "concessional" finance, attributed the
rates to Hampp et al. (2023) instead of Egli et al. (2025), and stated that one
20-year CRF applied to every asset class.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402


ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "plots" / "chapter2"
FINANCE = ROOT / "parameters" / "NG" / "hydrogen" / "finance_scenarios.csv"
COUNTRY = ROOT / "parameters" / "NG" / "hydrogen" / "country_parameters_S2.xlsx"
PIPELINE = (
    ROOT / "parameters" / "chapter2" / "pipeline_corrected"
    / "hydrogen_pipeline_parameters_ehb2021_central.xlsx"
)
SOURCE = "Egli et al. (2025), Nature Energy 10, 750-761, doi:10.1038/s41560-025-01768-y"

INK, INK2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e6e5e0", "#fcfcfb"
COLOURS = {"S1": "#2a78d6", "S2": "#eb6834", "S3": "#1baf7a", "S4": "#eda100"}
LABELS = {
    "cash_constrained_private": "High-rate environment;\nprivate sponsor bears risk",
    "cash_constrained_derisked": "High-rate environment;\nEuropean price and offtake guarantee",
    "investment_friendly_private": "Low-rate environment;\nprivate sponsor bears risk",
    "investment_friendly_derisked": "Low-rate environment;\nEuropean price and offtake guarantee",
}


def crf(rate: float, life: float) -> float:
    return rate * (1 + rate) ** life / ((1 + rate) ** life - 1)


def asset_lives() -> list[tuple[str, float]]:
    country = pd.read_excel(COUNTRY).iloc[0]
    pipeline = pd.read_excel(PIPELINE, sheet_name="All", index_col="Parameter").squeeze("columns")
    return [
        ("Solar, wind, electrolysis plant", float(country["Plant lifetime (years)"])),
        ("Pipeline compressors", float(pipeline["Compressor lifetime (a)"])),
        ("Pipelines", float(pipeline["Pipeline lifetime (a)"])),
        ("Roads and other infrastructure", float(country["Infrastructure lifetime (years)"])),
    ]


def main() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": SURFACE, "axes.facecolor": SURFACE,
            "savefig.facecolor": SURFACE, "axes.edgecolor": "#8a8984",
            "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
            "text.color": INK, "font.size": 9,
            "axes.spines.top": False, "axes.spines.right": False,
        }
    )
    finance = pd.read_csv(FINANCE).sort_values("interest_rate", ascending=False)
    lives = asset_lives()

    fig, (ax1, ax2, ax3) = plt.subplots(
        1, 3, figsize=(14, 4.8), gridspec_kw={"width_ratios": [1.15, 1, 1.25]}
    )

    width = 0.8 / len(lives)
    shades = ["#2a2a28", "#6b6a65", "#a3a29c", "#cfcec8"]
    for j, (name, life) in enumerate(lives):
        values = [crf(r, life) for r in finance.interest_rate]
        x = np.arange(len(finance)) + (j - (len(lives) - 1) / 2) * width
        ax1.bar(x, values, width=width - 0.02, color=shades[j], label=f"{name} ({life:g} yr)")
    ax1.set_xticks(range(len(finance)), finance.finance_scenario)
    ax1.set_ylabel("Capital recovery factor")
    ax1.set_title("CRF by scenario and asset life", loc="left")
    ax1.grid(axis="y", color=GRID, linewidth=0.6)
    ax1.set_axisbelow(True)
    ax1.legend(frameon=False, fontsize=7.5, loc="upper right")

    rates = np.linspace(0.03, 0.20, 200)
    for (name, life), shade in zip(lives, shades):
        ax2.plot(rates * 100, [crf(r, life) for r in rates], color=shade, linewidth=1.6)
    for row in finance.itertuples():
        ax2.axvline(row.interest_rate * 100, color=COLOURS[row.finance_scenario], linewidth=1.2, linestyle="--")
        ax2.text(row.interest_rate * 100 + 0.2, 0.205, row.finance_scenario, color=INK, fontsize=8.5)
    ax2.set_xlabel("Cost of capital (%)")
    ax2.set_ylabel("Capital recovery factor")
    ax2.set_ylim(0, 0.22)
    ax2.set_title("CRF against cost of capital", loc="left")
    ax2.grid(color=GRID, linewidth=0.6)
    ax2.set_axisbelow(True)

    ax3.axis("off")
    columns = [0.0, 0.23, 0.37]
    y = 0.95
    for x, header in zip(columns, ("Scenario", "Rate", "Source-study condition")):
        ax3.text(x, y, header, fontweight="bold", transform=ax3.transAxes)
    for row in finance.itertuples():
        y -= 0.17
        ax3.plot(columns[0], y - 0.03, "s", color=COLOURS[row.finance_scenario], transform=ax3.transAxes, markersize=7)
        ax3.text(columns[0] + 0.04, y, row.finance_scenario, transform=ax3.transAxes, va="top")
        ax3.text(columns[1], y, f"{row.interest_rate * 100:.1f}%", transform=ax3.transAxes, va="top")
        ax3.text(columns[2], y, LABELS[row.label], transform=ax3.transAxes, va="top", fontsize=8)
    ax3.text(
        0.0, 0.0,
        "Nigeria plant cost of capital from " + SOURCE + ".\n"
        "Applied uniformly to all GeoX asset classes as a simplification.\n"
        "Scenario rates, not quotations available to Nigerian developers.",
        transform=ax3.transAxes, fontsize=7.5, color=INK2, va="bottom",
    )

    fig.suptitle("Appendix A3: finance scenarios and capital recovery factors", x=0.01, ha="left")
    fig.tight_layout()
    OUT.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(OUT / f"figA3_finance_derivation.{ext}", dpi=300, bbox_inches="tight")
    print("Saved plots/chapter2/figA3_finance_derivation.png/.pdf")


if __name__ == "__main__":
    main()
