"""Plot the Chapter 2 cement demand centres from the audited demand basis."""

from __future__ import annotations

import csv
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D


ROOT = Path(__file__).resolve().parent.parent
BASIS = ROOT / "parameters" / "NG" / "cement" / "chapter2_demand_basis.csv"
STATES = ROOT / "data" / "gadm_nga_states.geojson"
OUTPUT_DIR = ROOT / "results" / "chapter2" / "figures"
H2_LHV_GJ_PER_KG = 0.120
SUBSTITUTION_SHARE = 0.30

COMPANY_COLOURS = {
    "Dangote Cement": "#0072B2",
    "BUA Cement": "#D55E00",
}
LABEL_OFFSETS = {
    "Obajana Cement": (14, 20),
    "Ibese Cement": (8, -22),
    "Obu Cement": (14, -34),
    "Kalambaina Cement": (8, -22),
}


def load_plants() -> gpd.GeoDataFrame:
    with BASIS.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))

    for row in rows:
        capacity = float(row["cement_capacity_t_per_year"])
        clinker_ratio = float(row["clinker_to_cement_ratio"])
        kiln_heat = float(row["specific_kiln_heat_gj_per_t_clinker"])
        row["h2_demand_kt_per_year"] = (
            capacity
            * clinker_ratio
            * kiln_heat
            * SUBSTITUTION_SHARE
            / H2_LHV_GJ_PER_KG
            / 1_000_000
        )
        row["latitude"] = float(row["latitude"])
        row["longitude"] = float(row["longitude"])

    return gpd.GeoDataFrame(
        rows,
        geometry=gpd.points_from_xy(
            [row["longitude"] for row in rows],
            [row["latitude"] for row in rows],
        ),
        crs="EPSG:4326",
    )


def marker_area(demand_kt: float) -> float:
    return 35 + demand_kt * 3.2


def main() -> None:
    states = gpd.read_file(STATES)
    plants = load_plants()

    fig, ax = plt.subplots(figsize=(8.2, 8.2), constrained_layout=True)
    states.plot(
        ax=ax,
        color="#F3F4F4",
        edgecolor="#A7ADB2",
        linewidth=0.55,
        zorder=1,
    )
    states.dissolve().boundary.plot(
        ax=ax,
        color="#3F454A",
        linewidth=1.1,
        zorder=2,
    )

    for company, colour in COMPANY_COLOURS.items():
        subset = plants[plants["company"] == company]
        ax.scatter(
            subset.geometry.x,
            subset.geometry.y,
            s=[marker_area(value) for value in subset["h2_demand_kt_per_year"]],
            color=colour,
            edgecolor="white",
            linewidth=1.1,
            alpha=0.92,
            zorder=3,
        )

    for _, plant in plants.iterrows():
        offset = LABEL_OFFSETS[plant["plant"]]
        label = f"{plant['plant'].replace(' Cement', '')}\n{plant['h2_demand_kt_per_year']:.1f} kt H2/yr"
        ax.annotate(
            label,
            xy=(plant.geometry.x, plant.geometry.y),
            xytext=offset,
            textcoords="offset points",
            fontsize=8.5,
            color="#202428",
            linespacing=1.25,
            zorder=4,
        )

    company_handles = [
        Line2D(
            [0],
            [0],
            marker="o",
            linestyle="none",
            markerfacecolor=colour,
            markeredgecolor="white",
            markersize=8,
            label=company,
        )
        for company, colour in COMPANY_COLOURS.items()
    ]
    size_handles = [
        plt.scatter(
            [],
            [],
            s=marker_area(value),
            color="#70777D",
            edgecolor="white",
            linewidth=1,
            label=f"{value} kt H2/yr",
        )
        for value in (35, 70, 100)
    ]
    company_legend = ax.legend(
        handles=company_handles,
        title="Operator",
        loc="lower left",
        frameon=False,
        fontsize=8,
        title_fontsize=8.5,
    )
    ax.add_artist(company_legend)
    ax.legend(
        handles=size_handles,
        title="30% nameplate demand",
        loc="lower right",
        frameon=False,
        fontsize=8,
        title_fontsize=8.5,
    )

    ax.set_title(
        "Chapter 2 cement demand centres",
        loc="left",
        fontsize=14,
        fontweight="bold",
        pad=13,
    )
    ax.text(
        0,
        1.005,
        "Useful H2 for 30% kiln thermal-energy substitution, nameplate basis",
        transform=ax.transAxes,
        fontsize=9.5,
        color="#555B60",
        va="bottom",
    )
    ax.text(
        0,
        -0.025,
        "Demand is calculated on an LHV basis; marker area is proportional to annual H2 demand.",
        transform=ax.transAxes,
        fontsize=7.5,
        color="#62686D",
        va="top",
    )
    ax.set_xlim(2.3, 15.0)
    ax.set_ylim(3.9, 14.3)
    ax.set_aspect("equal")
    ax.set_axis_off()

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for suffix in ("png", "pdf"):
        output = OUTPUT_DIR / f"cement_demand_centres_30pct.{suffix}"
        fig.savefig(output, dpi=300, bbox_inches="tight", facecolor="white")
        print(f"Wrote {output.relative_to(ROOT)}")
    plt.close(fig)


if __name__ == "__main__":
    main()
