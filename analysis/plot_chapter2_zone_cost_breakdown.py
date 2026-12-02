"""Best-site delivered cost by geopolitical zone and finance scenario (audited).

Replaces ``analysis/plot_zone_cost_breakdown.py`` (legacy: pre-audit runs,
500-bar trucking, understated pipeline CAPEX, NH3 reported per kg NH3 without
reconversion, hand-scaled finance cases).

Method
------
- Inputs: audited 30% substitution component files for every finance scenario
  (``results/chapter2/nature_2023_eur/{h2_25bar,nh3_carrier}/S*/30pct``).
  S1, S3 and S4 production comes from CRF scaling of the solved S2 surfaces
  (exact for direct H2; validated approximation for NH3, except NH3 S1 which is
  solved in full); transport is modelled per scenario.
- Boundary: EUR per kg of useful H2 at the kiln for both routes. NH3 components
  are multiplied by kg NH3 per kg useful H2 (central 90% recovery), and the
  central purified-H2 cracker and central receiving terminal are added.
- Best site per zone: the hexagon in the zone with the lowest S2 delivered cost
  to any of the four plants; the same hexagon and plant are shown for all four
  finance scenarios (production design is identical across scenarios).
- Transport = lowest delivered cost - production - water, read per scenario.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from shapely.geometry import Point, shape  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results" / "chapter2"
OUT = ROOT / "plots" / "chapter2" / "archive" / "retired_audited_final"
OUT_CSV = RESULTS / "zone_best_site_cost_breakdown.csv"
SUBSTITUTION = "30pct"
SCENARIOS = ("S4", "S2", "S3", "S1")
RATES = {"S4": 6.4, "S2": 9.4, "S3": 13.3, "S1": 16.3}

GEO_ZONE = {
    "Abia": "South East", "Anambra": "South East", "Ebonyi": "South East",
    "Enugu": "South East", "Imo": "South East",
    "AkwaIbom": "South South", "Akwa Ibom": "South South", "Bayelsa": "South South",
    "CrossRiver": "South South", "Cross River": "South South", "Delta": "South South",
    "Edo": "South South", "Rivers": "South South",
    "Ekiti": "South West", "Lagos": "South West", "Ogun": "South West",
    "Ondo": "South West", "Osun": "South West", "Oyo": "South West",
    "Abuja": "North Central", "FederalCapitalTerritory": "North Central",
    "Federal Capital Territory": "North Central", "Benue": "North Central",
    "Kogi": "North Central", "Kwara": "North Central", "Nasarawa": "North Central",
    "Niger": "North Central", "Plateau": "North Central",
    "Adamawa": "North East", "Bauchi": "North East", "Borno": "North East",
    "Gombe": "North East", "Taraba": "North East", "Yobe": "North East",
    "Jigawa": "North West", "Kaduna": "North West", "Kano": "North West",
    "Katsina": "North West", "Kebbi": "North West", "Sokoto": "North West",
    "Zamfara": "North West",
}
ZONES = ["North East", "North West", "North Central", "South West", "South East", "South South"]
ZONE_BG = {
    "North East": "#fbeeee", "North West": "#fdf6ea", "North Central": "#fcfbe9",
    "South West": "#ecf7f1", "South East": "#edf1f9", "South South": "#f4eef9",
}
# Stack order bottom to top. Colours from the validated reference palette.
COMPONENTS = {
    "Solar": "#eda100",
    "Wind": "#2a78d6",
    "Electrolyser": "#4a3aa7",
    "Storage & compression": "#1baf7a",
    "NH3 synthesis": "#eb6834",
    "Water & other production": "#008300",
    "Transport": "#e34948",
    "Cracking & receiving (NH3)": "#e87ba4",
}
STORAGE_KEYS = (
    "battery costs portion", "H2 storage portion", "H2 compression portion",
    "NH3 storage portion", "H2 withdrawal portion", "battery discharge portion",
    "fuel cell portion",
)
INK, INK2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e6e5e0", "#fcfcfb"
ROUTES = {
    "h2_25bar": ("hydrogen", "a  Direct green H2: best-site delivered cost by geopolitical zone"),
    "nh3_carrier": ("ammonia", "b  NH3-carrier H2 (cracked at the plant): best-site delivered cost by geopolitical zone"),
}


def short(name: str) -> str:
    return name.split()[0]


def component_path(delivery: str, product: str, scenario: str) -> Path:
    return (
        RESULTS / "nature_2023_eur" / delivery / scenario / SUBSTITUTION
        / f"hex_cost_components_NG_2023_{product}_nature_2023_eur_{delivery}_{scenario}_R0_{SUBSTITUTION}.geojson"
    )


def load(delivery: str, product: str, scenario: str) -> dict[str, dict]:
    data = json.loads(component_path(delivery, product, scenario).read_text())
    return {f["properties"]["h3_index"]: f for f in data["features"]}


def zone_lookup() -> dict[str, str]:
    """Legacy helper kept for reference; zones now come from chapter2_geo.hex_zones."""
    states = json.loads((ROOT / "data" / "gadm_nga_states.geojson").read_text())["features"]
    return {f["properties"]["state"]: shape(f["geometry"]) for f in states}


def assign_zone(geometry: dict, state_shapes: dict) -> str | None:
    centre = shape(geometry).centroid
    point = Point(centre.x, centre.y)
    for state, geom in state_shapes.items():
        if geom.contains(point):
            return GEO_ZONE.get(state)
    nearest = min(state_shapes, key=lambda s: state_shapes[s].centroid.distance(point))
    return GEO_ZONE.get(nearest)


def nh3_extras() -> tuple[float, dict]:
    core = pd.read_csv(RESULTS / "comparable_delivered_h2_core.csv")
    ratio = float(core[core.delivery_case == "nh3_carrier"].kg_nh3_per_kg_useful_h2.iloc[0])
    crack = pd.read_csv(RESULTS / "cracker_sensitivity.csv")
    crack = crack[(crack.cracker_case == "PURE_CENTRAL") & (crack.substitution_pct == 30)]
    term = pd.read_csv(RESULTS / "nh3_receiving_terminal_sensitivity.csv")
    term = term[
        (term.cracker_case == "PURE_CENTRAL") & (term.terminal_case == "TERMINAL_CENTRAL")
        & (term.substitution_pct == 30)
    ]
    extras = {}
    for row in crack.itertuples():
        t = term[(term.plant == row.plant) & (term.finance_scenario == row.finance_scenario)]
        extras[(short(row.plant), row.finance_scenario)] = (
            float(row.total_reconversion_eur_per_kg_useful_h2)
            + float(t.terminal_eur_per_kg_useful_h2.iloc[0])
        )
    return ratio, extras


def centres(props: dict) -> list[str]:
    return [k[: -len(" lowest cost")] for k in props if k.endswith(" lowest cost")]


def delivered(props: dict, centre: str, delivery: str, scenario: str, ratio: float, extras: dict):
    lowest = props.get(f"{centre} lowest cost")
    if lowest is None:
        return None
    if delivery == "nh3_carrier":
        return lowest * ratio + extras[(short(centre), scenario)]
    return lowest


def breakdown(props: dict, centre: str, delivery: str, scenario: str, ratio: float, extras: dict) -> dict:
    scale = ratio if delivery == "nh3_carrier" else 1.0
    get = lambda key: (props.get(f"{centre} LC - {key}") or 0.0)  # noqa: E731
    production = props[f"{centre} production cost"]
    water = props.get("Lowest water cost") or 0.0
    parts = {
        "Solar": get("solar portion"),
        "Wind": get("wind portion"),
        "Electrolyser": get("electrolyzer portion"),
        "Storage & compression": sum(get(k) for k in STORAGE_KEYS),
        "NH3 synthesis": get("HB portion"),
    }
    parts["Water & other production"] = water + max(production - sum(parts.values()), 0.0)
    parts["Transport"] = props[f"{centre} lowest cost"] - production - water
    parts = {k: v * scale for k, v in parts.items()}
    parts["Cracking & receiving (NH3)"] = (
        extras[(short(centre), scenario)] if delivery == "nh3_carrier" else 0.0
    )
    return parts


def build() -> pd.DataFrame:
    import geopandas as gpd  # local import: only needed here
    from chapter2_geo import hex_zones

    hexes = gpd.read_file(ROOT / "data" / "NG" / "hex_final_NG.geojson")
    zone_of = hex_zones(hexes).to_dict()
    ratio, extras = nh3_extras()
    rows = []
    for delivery, (product, _) in ROUTES.items():
        data = {s: load(delivery, product, s) for s in SCENARIOS}
        best = {}
        for h3, feature in data["S2"].items():
            zone = zone_of.get(h3)
            if zone not in ZONES:
                continue
            props = feature["properties"]
            for centre in centres(props):
                value = delivered(props, centre, delivery, "S2", ratio, extras)
                if value is not None and (zone not in best or value < best[zone][2]):
                    best[zone] = (h3, centre, value)
        for zone, (h3, centre, _) in best.items():
            for scenario in SCENARIOS:
                props = data[scenario][h3]["properties"]
                parts = breakdown(props, centre, delivery, scenario, ratio, extras)
                total = delivered(props, centre, delivery, scenario, ratio, extras)
                if abs(sum(parts.values()) - total) > 1e-6:
                    raise AssertionError(f"{delivery} {zone} {scenario}: components do not sum to total")
                rows.append({
                    "route": delivery, "zone": zone, "finance_scenario": scenario,
                    "h3_index": h3, "serves_plant": short(centre),
                    "distance_km": props.get(f"{centre} distance to demand (km)"),
                    "total_eur_per_kg_useful_h2": total, **parts,
                })
    return pd.DataFrame(rows)


def plot(frame: pd.DataFrame) -> None:
    plt.rcParams.update({
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
        "axes.edgecolor": "#8a8984", "axes.labelcolor": INK2, "xtick.color": INK2,
        "ytick.color": INK2, "text.color": INK, "font.size": 9.5,
        "axes.spines.top": False, "axes.spines.right": False,
    })
    fig, axes = plt.subplots(2, 1, figsize=(13, 11), sharey=True)
    ymax = 1.12 * float(frame["total_eur_per_kg_useful_h2"].max())
    width, gap = 0.19, 0.06
    for ax, (delivery, (_, title)) in zip(axes, ROUTES.items()):
        data = frame[frame.route == delivery]
        for zi, zone in enumerate(ZONES):
            ax.axvspan(zi - 0.48, zi + 0.48, color=ZONE_BG[zone], zorder=0, linewidth=0)
            zone_rows = data[data.zone == zone].set_index("finance_scenario")
            if zone_rows.empty:
                continue
            for si, scenario in enumerate(SCENARIOS):
                x = zi + (si - 1.5) * (width + gap / 4)
                bottom = 0.0
                for comp, colour in COMPONENTS.items():
                    value = float(zone_rows.loc[scenario, comp])
                    if value <= 0:
                        continue
                    ax.bar(x, value, width=width, bottom=bottom, color=colour,
                           edgecolor=SURFACE, linewidth=0.8, zorder=3)
                    bottom += value
                ax.text(x, bottom + 0.12, f"{bottom:.1f}", ha="center", fontsize=7, color=INK2)
                ax.text(x, -0.03 * ymax, scenario, ha="center", va="top", fontsize=7.5, color=INK2)
            first = zone_rows.iloc[0]
            ax.text(zi, -0.035 * ymax * 3.4, f"serves {first.serves_plant}, {first.distance_km:.0f} km",
                    ha="center", fontsize=7.5, color=INK2, va="top")
            ax.text(zi, ymax * 0.985, zone, ha="center", va="top", fontsize=10, color=INK)
        ax.set_xticks([])
        ax.set_xlim(-0.5, len(ZONES) - 0.5)
        ax.set_ylim(0, ymax)
        ax.set_ylabel("Delivered cost (EUR/kg useful H2)")
        ax.grid(axis="y", color=GRID, linewidth=0.6, zorder=1)
        ax.set_title(title, loc="left", fontsize=11)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in COMPONENTS.values()]
    fig.legend(handles, list(COMPONENTS), loc="center right", bbox_to_anchor=(1.0, 0.5),
               frameon=False, title="Cost component")
    fig.text(
        0.01, 0.005,
        "30% thermal substitution, 2023 weather, Nigeria pipeline CAPEX. Bars left to right: "
        "S4 (6.4%), S2 (9.4%), S3 (13.3%), S1 (16.3%). Best site per zone chosen at S2 and held fixed.\n"
        "S1/S3/S4 production derived from S2 by CRF scaling (exact for direct H2, validated for NH3); transport modelled per scenario. "
        "NH3 includes central purified-H2 cracking (90% recovery) and receiving storage.",
        fontsize=8, color=INK2,
    )
    fig.tight_layout(rect=(0, 0.04, 0.82, 1), h_pad=3.0)
    OUT.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(OUT / f"zone_best_site_cost_breakdown_30pct.{ext}", dpi=300, bbox_inches="tight")
    print("Saved plots/chapter2/archive/retired_audited_final/zone_best_site_cost_breakdown_30pct.png/.pdf")


def main() -> None:
    frame = build()
    frame.to_csv(OUT_CSV, index=False, float_format="%.4f")
    summary = frame.pivot_table(index=["route", "zone"], columns="finance_scenario",
                                values="total_eur_per_kg_useful_h2")[list(SCENARIOS)]
    print(summary.round(2).to_string())
    print(frame[frame.finance_scenario == "S2"][["route", "zone", "serves_plant", "distance_km"]]
          .round(0).to_string(index=False))
    plot(frame)


if __name__ == "__main__":
    main()
