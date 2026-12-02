"""Supplementary context figure: largest African clinker and cement export flows.

Flows use the complete 2023 UN Comtrade extraction. For each bilateral flow,
the importer's customs record is preferred and the exporter's record is used
only when no mirror record is present. The maps show the largest flows, not the
complete trade network.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from chapter2_style import GRID, INK, INK2, ROOT, apply_style, save  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import FancyArrowPatch  # noqa: E402

DATA = ROOT / "parameters" / "chapter2" / "africa_context"
RESULTS = ROOT / "results" / "chapter2"
FLOW_FILE = DATA / "comtrade_cement_trade_raw.csv"
TRADE_YEAR = 2023
AFRICA_ISO3 = {
    "DZA", "AGO", "BEN", "BWA", "BFA", "BDI", "CPV", "CMR", "CAF", "TCD", "COM", "COG",
    "COD", "CIV", "DJI", "EGY", "GNQ", "ERI", "SWZ", "ETH", "GAB", "GMB", "GHA", "GIN",
    "GNB", "KEN", "LSO", "LBR", "LBY", "MDG", "MWI", "MLI", "MRT", "MUS", "MAR", "MOZ",
    "NAM", "NER", "NGA", "RWA", "STP", "SEN", "SYC", "SLE", "SOM", "ZAF", "SSD", "SDN",
    "TZA", "TGO", "TUN", "UGA", "ZMB", "ZWE",
}
COLOUR = {"clinker": "#2a78d6", "grey cement": "#eb6834"}
LABEL = {"clinker": "Clinker (HS 252310)", "grey cement": "Other Portland cement (HS 252329)"}
MANUAL_COORDS = {
    "CPV": (-23.6, 15.1), "COM": (43.3, -11.7), "MUS": (57.6, -20.2),
    "STP": (6.7, 0.2), "SYC": (55.5, -4.6), "FRA": (2.2, 46.2),
    "USA": (-98.5, 39.8), "DOM": (-70.2, 18.9), "ITA": (12.6, 42.8),
    "BRA": (-52.0, -10.0), "NLD": (5.4, 52.2), "ESP": (-3.7, 40.3),
}


def load_world():
    import geopandas as gpd

    world = gpd.read_file(gpd.datasets.get_path("naturalearth_lowres"))
    points = world.geometry.representative_point()
    coords = {
        iso: (point.x, point.y)
        for iso, point in zip(world["iso_a3"], points)
        if iso != "-99"
    }
    coords.update(MANUAL_COORDS)
    africa = world[world["continent"] == "Africa"].copy()
    return world, africa, coords


def width(mt: float, maximum: float) -> float:
    return 0.8 + 3.2 * np.sqrt(mt / maximum)


def arrow(ax, start, end, colour, linewidth, index, world_panel=False):
    dx = end[0] - start[0]
    curve = (0.10 if index % 2 == 0 else -0.10) * (1 if dx >= 0 else -1)
    if world_panel:
        curve *= 0.7
    patch = FancyArrowPatch(
        start, end, arrowstyle="-|>", mutation_scale=7 + 1.8 * linewidth,
        connectionstyle=f"arc3,rad={curve}", linewidth=linewidth, color=colour,
        alpha=0.76, shrinkA=3, shrinkB=3, zorder=5,
    )
    ax.add_patch(patch)


def flow_text(frame: pd.DataFrame, limit: int = 7) -> str:
    lines = ["Largest displayed flows (Mt/yr)"]
    for row in frame.head(limit).itertuples():
        product = "clinker" if row.commodity == "clinker" else "cement"
        lines.append(
            f"{row.exporter} → {row.importer}  "
            f"{row.net_weight_t / 1e6:.2f}  {product}"
        )
    nigeria = frame[frame["exporter_iso3"] == "NGA"].sort_values("net_weight_t", ascending=False)
    if not nigeria.empty:
        lines.append("Nigeria's principal flows")
        for row in nigeria.itertuples():
            product = "clinker" if row.commodity == "clinker" else "cement"
            lines.append(f"Nigeria → {row.importer}  {row.net_weight_t / 1e6:.2f}  {product}")
    return "\n".join(lines)


def draw_panel(ax, base, flows, coords, title, world_panel=False):
    base.plot(ax=ax, color="#efefec", edgecolor="white", linewidth=0.35)
    flows = flows[
        flows["exporter_iso3"].isin(coords) & flows["importer_iso3"].isin(coords)
    ].copy()
    maximum = flows["net_weight_t"].max()
    for index, row in enumerate(flows.itertuples()):
        start, end = coords[row.exporter_iso3], coords[row.importer_iso3]
        line_width = width(row.net_weight_t, maximum)
        arrow(ax, start, end, COLOUR[row.commodity], line_width, index, world_panel)
        ax.scatter(*start, s=9 + 2 * line_width, color=COLOUR[row.commodity],
                   edgecolor="white", linewidth=0.4, zorder=6)
    if not world_panel and "NGA" in set(flows["exporter_iso3"]):
        x, y = coords["NGA"]
        ax.scatter(x, y, s=60, facecolor="none", edgecolor=INK, linewidth=1.4, zorder=7)
        ax.text(x + 1.0, y + 1.0, "Nigeria", fontsize=7.2, color=INK, fontweight="bold", zorder=8)
    if world_panel:
        ax.set_xlim(-130, 145)
        ax.set_ylim(-45, 70)
        text_xy = (0.02, 0.03)
    else:
        ax.set_xlim(-25, 55)
        ax.set_ylim(-38, 39)
        text_xy = (0.015, 0.03)
    ax.set_aspect("equal")
    ax.set_axis_off()
    ax.set_title(title, loc="left")
    ax.text(*text_xy, flow_text(flows), transform=ax.transAxes, va="bottom", fontsize=7.2,
            color=INK, linespacing=1.35,
            bbox=dict(boxstyle="square,pad=0.35", fc="white", ec=GRID, alpha=0.94))


def main() -> None:
    apply_style()
    raw = pd.read_csv(FLOW_FILE)
    # Discard sub-kilogram numerical residues that round to zero tonnes.
    raw = raw[(raw["year"] == TRADE_YEAR) & (raw["net_weight_t"] >= 0.001)].copy()
    raw = raw.dropna(subset=["exporter_iso3", "importer_iso3"])
    raw = raw[raw["exporter_iso3"] != raw["importer_iso3"]]
    keys = ["exporter_iso3", "importer_iso3", "commodity"]
    # Importer customs records usually measure the arrival directly. Keep the
    # exporter record only where that mirror observation is absent.
    flows = (
        raw.sort_values("basis", key=lambda values: values.ne("importer_reported"))
        .drop_duplicates(keys, keep="first")
    )
    flows["intra_africa"] = flows["importer_iso3"].isin(AFRICA_ISO3)
    RESULTS.mkdir(parents=True, exist_ok=True)
    flows.sort_values("net_weight_t", ascending=False).to_csv(
        RESULTS / "africa_cement_trade_reconciled_2023.csv", index=False, float_format="%.3f"
    )
    intra_all = flows[flows["intra_africa"]]
    intra = pd.concat([
        intra_all.nlargest(12, "net_weight_t"),
        intra_all[intra_all["exporter_iso3"] == "NGA"].nlargest(3, "net_weight_t"),
    ]).drop_duplicates(keys).sort_values("net_weight_t", ascending=False)
    extra = flows[~flows["intra_africa"]].nlargest(10, "net_weight_t")
    world, africa, coords = load_world()

    fig, axes = plt.subplots(1, 2, figsize=(16.0, 7.4), gridspec_kw={"wspace": 0.05})
    draw_panel(axes[0], africa, intra, coords,
               "a  The largest regional flows, with Nigeria's principal routes shown")
    draw_panel(axes[1], world, extra, coords,
               "b  North African exporters also supply markets outside Africa", world_panel=True)

    handles = [
        Line2D([], [], color=COLOUR[key], linewidth=3, label=LABEL[key])
        for key in ("clinker", "grey cement")
    ]
    handles += [
        Line2D([], [], color=INK2, linewidth=width(mt * 1e6, 1e6),
               label=f"{mt:.1f} Mt/yr")
        for mt in (0.1, 0.5, 1.0)
    ]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.69, 0.915),
               ncol=5, frameon=False, fontsize=7.7)
    intra_share = 100 * flows.loc[flows["intra_africa"], "net_weight_t"].sum() / flows["net_weight_t"].sum()
    fig.suptitle(
        "Most reported African cement trade stays within the continent, while North African clinker also reaches overseas markets",
        x=0.02, y=0.975, ha="left", fontsize=13, fontweight="bold",
    )
    fig.text(
        0.02, 0.025,
        f"Source: UN Comtrade public API, bilateral net weight, {TRADE_YEAR}; {intra_share:.0f}% of reconciled reported exports went to African destinations. "
        "Arrows show the 12 largest intra-African flows, Nigeria's three principal routes, and the 10 largest extra-African flows.\n"
        "Importer-reported customs records are preferred for each bilateral product flow; exporter-reported records are used only where the mirror record is absent. "
        "Products: cement clinker (HS 252310) and other Portland cement (HS 252329). Arrow width scales with mass; displayed flows are not the complete trade network.",
        fontsize=7.3, color=INK2, va="bottom",
    )
    fig.subplots_adjust(left=0.02, right=0.99, top=0.90, bottom=0.10)
    save(fig, "africa_cement_trade_flows")


if __name__ == "__main__":
    main()
