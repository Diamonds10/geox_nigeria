"""Figure 1 and its trade companion, drawn at double-column width (190 mm).

africa_cement_context (Figure 1)
    a  2024 hydraulic-cement production from USGS, with the latest earlier
       observation for three missing countries.
    b  Operating cement capacity controlled by each group, from GEM's July 2026
       Global Cement and Concrete Tracker; capacity is not production.
africa_cement_export_destinations
    Reported 2023 clinker and cement export destinations of every producer of at
    least 6 Mt, from the reconciled UN Comtrade table written by
    plot_chapter2_africa_trade.py (a one-year customs snapshot, not a structural
    trade network).

Both figures are 7.48 in wide so the stated font sizes are the printed sizes.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from chapter2_style import GRID, INK, INK2, ROOT, apply_style, grid_x, save  # noqa: E402
import matplotlib.patheffects as pe  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import BoundaryNorm  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

DATA = ROOT / "parameters" / "chapter2" / "africa_context"
OUT = ROOT / "plots" / "chapter2" / "audited_final"
NO_DATA = "#e4e3df"
NIGERIA = "#d75f21"
NIGERIAN_GROUP = "#d75f21"
OTHER_GROUP = "#777873"
BANDS = [0, 1, 3, 6, 12, 25, 55]
TRADE_YEAR = 2023
TOP_PRODUCER_MT = 6
PAGE_WIDTH_IN = 7.48  # double-column width, 190 mm
DEST_COLOUR = {
    "Other African countries": "#1f5f7a", "Europe": "#7aa6c2", "Americas": "#d9a441",
    "Asia and Middle East": "#a7a59e", "Other": "#dcdad3",
}
DEST_OF_CONTINENT = {"Europe": "Europe", "North America": "Americas", "South America": "Americas",
                     "Asia": "Asia and Middle East", "Oceania": "Other"}
DEST_NAME = {"United Rep. of Tanzania": "Tanzania", "Dominican Rep.": "Dominican Rep.", "USA": "USA"}
CMAP = plt.get_cmap("YlOrBr")
NORM = BoundaryNorm(BANDS, CMAP.N)
SHORT_PARENT = {
    "Dangote Cement PLC": "Dangote Cement",
    "Holcim Ltd": "Holcim",
    "Groupe industriel des ciments d'Algérie SpA": "GICA (Algeria)",
    "LafargeHolcim Maroc SA": "LafargeHolcim Maroc",
    "BUA International Ltd": "BUA",
    "Heidelberg Materials AG": "Heidelberg Materials",
    "Omnium des industries et de la promotion": "Omnium (CIMAF)",
    "Huaxin Cement Co Ltd": "Huaxin Cement",
    "El Arish Cement Company SAE": "El Arish Cement",
    "Groupe Fauzie Layousse SA": "Groupe Fauzie Layousse",
    "Ciments du Maroc SA": "Ciments du Maroc",
    "West African Cement SA": "WACEM",
}


def load():
    import geopandas as gpd

    production = pd.read_csv(DATA / "africa_cement_country_latest.csv")
    production["estimated"] = production["data_status"].eq("estimated")
    companies = pd.read_csv(DATA / "africa_cement_groups_gem2026.csv")
    companies["country_count"] = companies["countries"].str.split(";").str.len()
    world = gpd.read_file(gpd.datasets.get_path("naturalearth_lowres"))
    world["name"] = world["name"].replace({"Eq. Guinea": "Equatorial Guinea", "Somaliland": "Somalia"})
    africa = world[world["continent"] == "Africa"].dissolve("name", as_index=False)
    trade = pd.read_csv(ROOT / "results" / "chapter2" / f"africa_cement_trade_reconciled_{TRADE_YEAR}.csv")
    iso_of = dict(zip(world["name"], world["iso_a3"]))
    continent_of = dict(zip(world["iso_a3"], world["continent"]))
    # Natural Earth codes France and Norway as -99; Malta is too small to be included.
    continent_of.update({"FRA": "Europe", "NOR": "Europe", "MLT": "Europe"})
    return production, companies, africa, trade, iso_of, continent_of


def format_output(row: pd.Series) -> str:
    value = row["production_mt"]
    if pd.isna(value):
        return "n.r."
    # One rule for every country: one decimal from 1 Mt, two below. Estimate status
    # is stated in the legend and listed per country in Table S1, not as a suffix.
    text = f"{value:.1f}" if value >= 1 else f"{value:.2f}"
    text = text.rstrip("0").rstrip(".") if value else "0"
    year = "" if row["production_year"] == 2024 else f" ({int(row['production_year'])})"
    return text + year


def panel_map(ax, production, africa):
    merged = africa.merge(production, left_on="name", right_on="country", how="left")
    missing = merged[merged["production_mt"].isna()]
    zero = merged[merged["production_mt"].eq(0)]
    reported = merged[merged["production_mt"].notna() & ~merged["production_mt"].eq(0)]
    missing.plot(ax=ax, facecolor="#f4f3ef", edgecolor="#b5b4af", hatch="////", linewidth=0.55)
    zero.plot(ax=ax, color=NO_DATA, edgecolor="white", linewidth=0.55)
    reported.plot(ax=ax, column="production_mt", cmap=CMAP, norm=NORM, edgecolor="white", linewidth=0.55)
    africa[africa["name"] == "W. Sahara"].plot(
        ax=ax, facecolor="#f4f3ef", edgecolor="#b5b4af", hatch="////", linewidth=0.5
    )
    africa[africa["name"] == "Nigeria"].boundary.plot(ax=ax, color=INK, linewidth=2.0, zorder=4)

    # Numeric labels provide map-level detail; the complete country-name register
    # below resolves small states and countries absent from Natural Earth.
    points = merged.set_index("name").geometry.representative_point()
    manual = {
        "Nigeria": (8.0, 9.3), "Ghana": (-1.5, 7.8), "Togo": (1.2, 8.5),
        "Benin": (2.6, 10.1), "Rwanda": (29.9, -1.9), "Burundi": (30.1, -3.5),
        "Uganda": (32.0, 1.4), "Malawi": (34.2, -13.0), "eSwatini": (31.4, -26.5),
        "Lesotho": (28.5, -29.5), "Namibia": (16.0, -20.0), "Gambia": (-15.4, 13.5), "Guinea-Bissau": (-15.2, 11.8),
    }
    # Small coastal states are labelled offshore with a leader line (lon, lat of the label).
    offshore = {"Togo": (0.2, 2.6), "Benin": (3.4, 1.0), "Sierra Leone": (-18.5, 6.6),
                "Liberia": (-12.5, 3.6), "Guinea": (-18.5, 10.2), "Gabon": (6.2, -2.8),
                "Senegal": (-21.0, 15.0), "Djibouti": (46.5, 13.6), "Eritrea": (43.5, 18.5)}
    halo = [pe.withStroke(linewidth=1.8, foreground="white")]
    lookup = production.set_index("country")
    for country, row in lookup.iterrows():
        if pd.isna(row["production_mt"]) or country not in points.index:
            continue
        point = points[country]
        x, y = manual.get(country, (point.x, point.y))
        if country in offshore:
            ax.annotate(format_output(row), (x, y), xytext=offshore[country], ha="center", va="center",
                        fontsize=5.6, color=INK, fontweight="bold", path_effects=halo, zorder=6,
                        arrowprops=dict(arrowstyle="-", color=INK2, linewidth=0.4, shrinkA=1, shrinkB=1))
            continue
        ax.text(x, y, format_output(row), ha="center", va="center", fontsize=5.6,
                color=INK, fontweight="bold", path_effects=halo, zorder=6)

    color_ax = ax.inset_axes([0.07, 0.37, 0.30, 0.026])
    bar = plt.colorbar(plt.cm.ScalarMappable(norm=NORM, cmap=CMAP), cax=color_ax, orientation="horizontal")
    bar.set_ticks(BANDS)
    bar.ax.tick_params(labelsize=6, length=2, pad=1)
    bar.set_label("Production, Mt (2024 unless stated)", fontsize=6.5, labelpad=2)
    bar.ax.xaxis.set_label_position("top")
    n_est = int(production["estimated"].sum())
    ax.text(0.07, 0.275, f"{n_est} of {int(production['production_mt'].notna().sum())} values are\nUSGS estimates (Table S1)", transform=ax.transAxes,
            fontsize=6.5, color=INK2, va="top")
    ax.legend(handles=[
        Patch(facecolor=NO_DATA, label="Zero output (Botswana, 2019)"),
        Patch(facecolor="#f4f3ef", edgecolor="#b5b4af", hatch="////",
              label="No USGS production value"),
        Patch(facecolor="#f4f3ef", edgecolor="#b5b4af", hatch="////",
              label="W. Sahara (with Morocco)"),
        Patch(facecolor="none", edgecolor=INK, linewidth=2, label="Nigeria (study country)"),
    ], fontsize=6.5, loc="lower left", bbox_to_anchor=(0.0, 0.0), frameon=True, handlelength=1.4,
       facecolor="white", edgecolor=GRID, framealpha=1)
    ax.set_xlim(-30, 53)
    ax.set_ylim(-36, 38)
    # Hand-placed labels must stay clear of the legend and colour scale; checked visually at print size.
    ax.set_aspect("equal")
    ax.set_axis_off()
    ax.set_title("a  Production: Nigeria third after Egypt and Algeria", loc="left")


def panel_companies(ax, companies):
    top = companies.nlargest(12, "capacity_mt").iloc[::-1].copy()
    top["label"] = top["group"].map(SHORT_PARENT).fillna(top["group"])
    highlighted = top["group"].isin({"Dangote Cement PLC", "BUA International Ltd"})
    colours = np.where(highlighted, NIGERIAN_GROUP, OTHER_GROUP)
    y = np.arange(len(top))
    ax.barh(y, top["capacity_mt"], height=0.68, color=colours,
            edgecolor="white", linewidth=0.8)
    for yi, row in zip(y, top.itertuples()):
        ax.text(row.capacity_mt + 0.7, yi,
                f"{row.capacity_mt:.1f} ({row.country_count})",
                va="center", fontsize=6.3, color=INK,
                fontweight="bold" if row.group in {"Dangote Cement PLC", "BUA International Ltd"} else "normal")
    ax.set_yticks(y, top["label"], fontsize=6.8)
    for tick, parent in zip(ax.get_yticklabels(), top["group"]):
        if parent in {"Dangote Cement PLC", "BUA International Ltd"}:
            tick.set_fontweight("bold")
            tick.set_color(NIGERIAN_GROUP)
    ax.set_xlim(0, 66)
    ax.set_xlabel("Operating cement capacity controlled (Mt/yr)")
    grid_x(ax)
    ax.text(0.99, 0.02,
            "Orange: Nigerian groups\nLabel: Mt/yr (African countries)\nCapacity, not production",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=6.8, color=INK2)
    bua_rank = int(companies["capacity_mt"].rank(method="min", ascending=False)[companies["group"] == "BUA International Ltd"].iloc[0])
    ax.set_title(f"b  Capacity: Dangote first, BUA {bua_rank}th", loc="left")


def panel_exports(ax, production, trade, iso_of, continent_of):
    """Where each producer of at least 6 Mt sends its exports, by destination region."""
    top = production[production["production_mt"] >= TOP_PRODUCER_MT].sort_values("production_mt")
    trade = trade.assign(mt=trade["net_weight_t"] / 1e6)
    trade["region"] = np.where(trade["intra_africa"], "Other African countries",
                               trade["importer_iso3"].map(continent_of).fillna("Other").map(
                                   lambda c: DEST_OF_CONTINENT.get(c, "Other")))
    y = np.arange(len(top))
    left = np.zeros(len(top))
    for region, colour in DEST_COLOUR.items():
        values = np.array([trade[(trade["exporter_iso3"] == iso_of[c]) & (trade["region"] == region)]["mt"].sum()
                           for c in top["country"]])
        ax.barh(y, values, 0.66, left=left, color=colour, label=region, edgecolor="white", linewidth=0.6)
        left += values
    # Totals beside each bar; clinker share and main destinations in a fixed text column.
    ax.text(1.02, len(top) - 0.35, "Clinker share; largest destinations (Mt)", transform=ax.get_yaxis_transform(),
            fontsize=6.3, fontweight="bold", color=INK2)
    for yi, (_, row) in zip(y, top.iterrows()):
        flows = trade[trade["exporter_iso3"] == iso_of[row["country"]]]
        total = flows["mt"].sum()
        is_ng = row["country"] == "Nigeria"
        style = dict(va="center", fontsize=6.3, color=NIGERIA if is_ng else INK,
                     fontweight="bold" if is_ng else "normal")
        ax.text(total + 0.15, yi, "<0.01" if total < 0.01 else f"{total:.2f}" if total < 0.1 else f"{total:.1f}", **style)
        if total < 0.05:
            text = "reported exports below 0.05 Mt"
        else:
            clinker = 100 * flows.loc[flows["commodity"] == "clinker", "mt"].sum() / total
            dest = flows.groupby("importer")["mt"].sum().nlargest(3)
            dest_text = ", ".join(f"{DEST_NAME.get(k, k)} {v:.1f}" for k, v in dest.items() if v >= 0.05)
            text = f"{clinker:.0f}% clinker; {dest_text}"
        ax.text(1.02, yi, text, transform=ax.get_yaxis_transform(), **style)
    labels = [f"{c} ({v:.0f})" for c, v in zip(top["country"], top["production_mt"])]
    ax.set_yticks(y, labels, fontsize=6.8)
    for tick, c in zip(ax.get_yticklabels(), top["country"]):
        if c == "Nigeria":
            tick.set_color(NIGERIA)
            tick.set_fontweight("bold")
    ax.set_xlim(0, 13.5)
    ax.set_xlabel(f"Reported exports, {TRADE_YEAR} (Mt), by destination")
    ax.set_ylabel("Producer (2024 production, Mt)", fontsize=6.8)
    grid_x(ax)
    ax.legend(fontsize=6.2, loc="lower right", ncol=1, frameon=True, facecolor="white", edgecolor=GRID,
              handlelength=1.2)


def compact_style() -> None:
    """Printed sizes at 7.48 in: 6-7 pt text, 8 pt titles."""
    apply_style()
    plt.rcParams.update({"font.size": 7, "axes.titlesize": 7.8, "axes.labelsize": 7,
                         "xtick.labelsize": 6.5, "ytick.labelsize": 6.5})


def figure_context(production, companies, africa) -> None:
    fig = plt.figure(figsize=(PAGE_WIDTH_IN, 4.3))
    grid = fig.add_gridspec(1, 2, width_ratios=[1.08, 1], left=0.0, right=0.99, top=0.9, bottom=0.2,
                            wspace=0.32)
    panel_map(fig.add_subplot(grid[0]), production, africa)
    panel_companies(fig.add_subplot(grid[1]), companies)
    fig.suptitle("Nigeria is Africa's third-largest cement producer and home to its largest cement group",
                 x=0.0, y=0.995, ha="left", fontsize=8.5, fontweight="bold")
    reported = int(production["production_mt"].notna().sum())
    fig.text(0.0, 0.0,
             f"a USGS Minerals Yearbook, hydraulic cement, 2024 (South Africa 2022; Malawi, Botswana 2019); {reported} of 54 states "
             "have a value, the rest are not zero.\nb GEM Global Cement and Concrete Tracker, July 2026 (CC BY 4.0), operating "
             "plants, each counted fully\nto its controlling group; documented ownership changes applied.",
             fontsize=6.6, color=INK2, va="bottom")
    save(fig, "africa_cement_context")


def figure_exports(production, trade, iso_of, continent_of) -> None:
    fig, ax = plt.subplots(figsize=(PAGE_WIDTH_IN, 3.4))
    fig.subplots_adjust(left=0.15, right=0.52, top=0.88, bottom=0.25)
    panel_exports(ax, production, trade, iso_of, continent_of)
    fig.suptitle(f"Reported clinker and cement export destinations of Africa's largest producers, {TRADE_YEAR}",
                 x=0.0, y=0.985, ha="left", fontsize=8.5, fontweight="bold")
    fig.text(0.0, 0.0,
             f"UN Comtrade, {TRADE_YEAR}: reconciled bilateral customs records, net weight of clinker (HS 252310) and other "
             "Portland cement\n(HS 252329); importer records preferred, exporter records where absent. A one-year snapshot. "
             f"Producers of at least {TOP_PRODUCER_MT} Mt\n(USGS 2024 production in brackets).",
             fontsize=6.6, color=INK2, va="bottom")
    save(fig, "africa_cement_export_destinations")


def main() -> None:
    compact_style()
    production, companies, africa, trade, iso_of, continent_of = load()
    figure_context(production, companies, africa)
    figure_exports(production, trade, iso_of, continent_of)


if __name__ == "__main__":
    main()
