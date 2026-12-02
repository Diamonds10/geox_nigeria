"""Export the audited Chapter 2 pathway-boundary figure."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Patch


ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = ROOT / "results" / "chapter2" / "figures"
COLOURS = {
    "geox": "#DCEEF8",
    "post": "#FCE8C3",
    "unpriced": "#F3D6D3",
    "boundary": "#DDE8D5",
    "outside": "#E7E7E7",
}


def box(ax, x, y, width, text, status, height=0.62):
    patch = FancyBboxPatch(
        (x, y),
        width,
        height,
        boxstyle="round,pad=0.02,rounding_size=0.04",
        facecolor=COLOURS[status],
        edgecolor="#4B5358",
        linewidth=0.9,
    )
    ax.add_patch(patch)
    ax.text(
        x + width / 2,
        y + height / 2,
        text,
        ha="center",
        va="center",
        fontsize=8.2,
        linespacing=1.15,
    )
    return x + width, y + height / 2


def arrow(ax, start, end):
    ax.annotate(
        "",
        xy=end,
        xytext=start,
        arrowprops={"arrowstyle": "->", "color": "#596168", "lw": 1.15},
    )


def draw_chain(ax, y, entries):
    x = 0.25
    previous = None
    for width, text, status in entries:
        if previous is not None:
            arrow(ax, previous, (x, y + 0.31))
        previous = box(ax, x, y, width, text, status)
        x += width + 0.20


def main() -> None:
    fig, ax = plt.subplots(figsize=(14, 6.8), constrained_layout=True)
    ax.set_xlim(0, 14)
    ax.set_ylim(0, 7)
    ax.axis("off")

    ax.text(0.25, 6.62, "Chapter 2 comparable supply-chain boundaries", fontsize=16, fontweight="bold")
    ax.text(
        0.25,
        6.28,
        "Common output: H2 at the cement-site custody-transfer inlet; downstream kiln integration is outside both route totals",
        fontsize=10,
        color="#535B61",
    )

    ax.text(0.25, 5.66, "Direct H2", fontsize=11.5, fontweight="bold")
    draw_chain(
        ax,
        4.75,
        [
            (1.55, "Renewables\n+ water", "geox"),
            (1.55, "Electrolysis\n+ production storage", "geox"),
            (1.70, "Pipeline at 25 bar\nor 500-bar truck", "geox"),
            (1.55, "Custody-transfer\ninlet", "boundary"),
            (1.50, "Final buffer\n(sensitivity)", "outside"),
            (1.40, "Regulator +\nburner", "outside"),
        ],
    )

    ax.text(0.25, 3.78, "H2 via ammonia carrier", fontsize=11.5, fontweight="bold")
    draw_chain(
        ax,
        2.85,
        [
            (1.35, "Renewables\n+ water", "geox"),
            (1.45, "Electrolysis +\nHaber-Bosch", "geox"),
            (1.25, "NH3 storage\n+ transport", "geox"),
            (1.35, "Receiving tank\n+ vaporiser", "post"),
            (1.30, "Cracker +\nheat", "post"),
            (1.30, "Separation +\nNH3 polishing", "post"),
            (1.20, "Custody-transfer\ninlet", "boundary"),
        ],
    )

    ax.text(
        0.25,
        1.95,
        "PURE_CENTRAL: 90% recoverable H2, 8 kWh heat/kg useful H2, 2 kWh separation electricity/kg useful H2, nominal 20-bar cracker output",
        fontsize=8.8,
        color="#555D62",
    )
    ax.text(
        0.25,
        1.55,
        "Geodesic distances are screening distances. Common downstream buffer/regulator/burner equipment is excluded from both routes; buffer and loss effects are bounded separately.",
        fontsize=8.8,
        color="#555D62",
    )

    legend = [
        Patch(facecolor=COLOURS["geox"], edgecolor="#4B5358", label="Priced inside GeoX"),
        Patch(facecolor=COLOURS["post"], edgecolor="#4B5358", label="Priced in reconversion post-processor"),
        Patch(facecolor=COLOURS["boundary"], edgecolor="#4B5358", label="Common functional output"),
        Patch(facecolor=COLOURS["outside"], edgecolor="#4B5358", label="Common downstream exclusion/sensitivity"),
    ]
    ax.legend(handles=legend, loc="lower left", ncol=4, frameon=False, fontsize=8.5)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for suffix in ("png", "pdf"):
        output = OUTPUT_DIR / f"chapter2_system_boundaries.{suffix}"
        fig.savefig(output, dpi=300, bbox_inches="tight", facecolor="white")
        print(f"Wrote {output.relative_to(ROOT)}")
    plt.close(fig)


if __name__ == "__main__":
    main()
