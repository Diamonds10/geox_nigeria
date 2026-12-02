"""Model-implied cost-preserving production envelope (S2, 2023 weather).

What it is
----------
For every hexagon, GeoX solved the least-cost plant that supplies a constant
(kiln-like) hydrogen or ammonia demand. The plant model is linear and its
constraints are homogeneous in demand, so the optimal design can be scaled up
proportionally, at unchanged unit cost, until its first renewable land bound
(theo_pv x 1 MW, theo_turbines x 4 MW) becomes active. The output at that
point is the hexagon's cost-preserving envelope. Summed over hexagons it is a
technical envelope under the model's land bounds, not a forecast of
deployable national supply: it assumes every eligible hexagon is developed
independently and simultaneously, ignores competing land uses beyond the
GLAES exclusions, water availability, grid, finance and build-rate limits,
and uses one weather year.

Homogeneity is checked here against independent solves: at hexagons where
the 30% design can be doubled (60%) or more than tripled (100%) without
reaching a land bound, the independently solved 60%/100% unit cost must equal
the 30% unit cost.

Reference solve: Obajana at 30% substitution (S2), which is solved directly
at every hexagon for both pathways (other plants reuse it by demand ratio).

Outputs (results/chapter2/):
  production_envelope_by_hex_S2.csv
  production_envelope_by_zone_S2.csv
  production_envelope_summary_S2.csv
  production_scaling_homogeneity_check_S2.csv
  single_site_min_production_cost_S2.csv
"""

from __future__ import annotations

import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "analysis"))
from chapter2_geo import ZONES, hex_zones  # noqa: E402

RESULTS = ROOT / "results" / "chapter2"
PRODUCTION = ROOT / "resources" / "chapter2" / "nature_2023_eur" / "S2"
LAND = ROOT / "parameters" / "chapter2" / "land_eligibility" / "hex_land_eligibility_sensitivity.csv"
SOLAR_MW, WIND_MW = 1.0, 4.0  # config gen_capacity per GLAES placement
REF = {"hydrogen": "Obajana Cement", "ammonia": "Obajana Cement (Kogi)"}
PLANT_NAMES = {
    "hydrogen": ["Obajana Cement", "Ibese Cement", "Obu Cement", "Kalambaina Cement"],
    "ammonia": ["Obajana Cement (Kogi)", "Ibese Cement (Ogun)", "Obu Cement (Edo)",
                "Kalambaina Cement (Sokoto)"],
}
COST_BANDS = [(0, 7.0), (7.0, 8.0), (8.0, 9.0), (9.0, np.inf)]
HOMOGENEITY_TOLERANCE = 1e-6


def surface(product: str, substitution: int) -> gpd.GeoDataFrame:
    return gpd.read_file(PRODUCTION / f"{substitution}pct" / f"hex_lc_NG_2023_{product}.geojson")


def annual_demand(product: str, substitution: int) -> pd.Series:
    frame = pd.read_excel(ROOT / f"parameters/NG/{product}/demand_parameters_{substitution}pct.xlsx",
                          sheet_name="Demand centers", index_col="Demand center")
    return frame["Annual demand [kg/a]"]


def scale_limit(frame: pd.DataFrame, centre: str, pv: pd.Series, turbines: pd.Series) -> np.ndarray:
    """Largest factor by which the solved design can be scaled before a land bound."""
    solar = frame[f"{centre} solar capacity"].to_numpy(float)
    wind = frame[f"{centre} wind capacity"].to_numpy(float)
    cap_s = pv.to_numpy(float) * SOLAR_MW
    cap_w = turbines.to_numpy(float) * WIND_MW
    with np.errstate(divide="ignore", invalid="ignore"):
        k_s = np.where(solar > 1e-6, cap_s / solar, np.inf)
        k_w = np.where(wind > 1e-6, cap_w / wind, np.inf)
    return np.minimum(k_s, k_w)


def homogeneity_check(product: str, base: gpd.GeoDataFrame, k: pd.Series) -> list[dict]:
    centre = REF[product]
    rows = []
    for substitution in (60, 100):
        other = surface(product, substitution).set_index("h3_index")
        factor = substitution / 30
        cost30 = base.set_index("h3_index")[f"{centre} production cost"]
        cost = other[f"{centre} production cost"].reindex(cost30.index)
        status = other[f"{centre} production result status"].reindex(cost30.index)
        free = (k.reindex(cost30.index) >= factor) & np.isfinite(cost30) & np.isfinite(cost) & (status == "simulated")
        rel = (cost[free] / cost30[free] - 1).abs()
        bound = (k.reindex(cost30.index) < factor) & np.isfinite(cost) & np.isfinite(cost30)
        rise = cost[bound] / cost30[bound] - 1
        rows.append({
            "product": product, "comparison": f"{substitution}% vs 30%", "demand_factor": factor,
            "hexagons_land_not_binding": int(free.sum()),
            "max_abs_relative_unit_cost_difference": float(rel.max()) if len(rel) else np.nan,
            "hexagons_land_binding_feasible": int(bound.sum()),
            "median_unit_cost_rise_when_binding": float(rise.median()) if len(rise) else np.nan,
            "hexagons_infeasible_at_higher_demand": int((~np.isfinite(cost) & np.isfinite(cost30)).sum()),
            "result": ("not testable (land binds at every hexagon)" if not len(rel)
                       else "pass" if rel.max() < HOMOGENEITY_TOLERANCE else "FAIL"),
        })
    return rows


def main() -> None:
    land = pd.read_csv(LAND).set_index("h3_index")
    core = pd.read_csv(RESULTS / "comparable_delivered_h2_core.csv")
    nh3_ratio = float(core[core.delivery_case == "nh3_carrier"].kg_nh3_per_kg_useful_h2.iloc[0])
    useful_h2_demand = {s: annual_demand("hydrogen", s).sum() / 1e9 for s in (30, 60, 100)}  # Mt/yr

    per_hex, checks = [], []
    zones = None
    for product in ("hydrogen", "ammonia"):
        base = surface(product, 30)
        if zones is None:
            zones = hex_zones(base)
        centre = REF[product]
        demand = annual_demand(product, 30)[centre]
        ref_land = land.reindex(base.h3_index)
        k = scale_limit(base, centre, base.theo_pv, base.theo_turbines)
        k_strict = scale_limit(base, centre, ref_land.theo_pv_strict, ref_land.theo_turbines_strict)
        production = base[f"{centre} production cost"].to_numpy(float)
        water = base["Lowest water cost"].to_numpy(float)
        feasible = np.isfinite(production) & np.isfinite(k)
        to_h2 = nh3_ratio if product == "ammonia" else 1.0
        solar = base[f"{centre} solar capacity"].to_numpy(float)
        wind = base[f"{centre} wind capacity"].to_numpy(float)
        gen_twh = (solar * base[f"{centre} solar capacity factor"].to_numpy(float)
                   + wind * base[f"{centre} wind capacity factor"].to_numpy(float)) * 8760 / 1e6
        frame = pd.DataFrame({
            "product": product, "h3_index": base.h3_index, "zone": base.h3_index.map(zones),
            "feasible": feasible,
            "production_eur_per_kg_product": production,
            "water_eur_per_kg_product": water,
            "source_cost_eur_per_kg_useful_h2": (production + water) * to_h2,
            "scale_limit_factor": k, "scale_limit_factor_strict_land": k_strict,
            "envelope_mt_product": np.where(feasible, demand * k / 1e9, 0.0),
            "envelope_mt_product_strict_land": np.where(feasible, demand * np.minimum(k_strict, 1e12) / 1e9, 0.0),
            "renewable_generation_twh_at_envelope": np.where(feasible, gen_twh * k, 0.0),
        })
        frame["envelope_mt_useful_h2"] = frame.envelope_mt_product / to_h2
        frame["envelope_mt_useful_h2_strict_land"] = frame.envelope_mt_product_strict_land / to_h2
        per_hex.append(frame)
        checks += homogeneity_check(product, base, pd.Series(k, index=base.h3_index.to_numpy()))
    hexes = pd.concat(per_hex, ignore_index=True)
    hexes.to_csv(RESULTS / "production_envelope_by_hex_S2.csv", index=False, float_format="%.6g")
    check = pd.DataFrame(checks)
    check.to_csv(RESULTS / "production_scaling_homogeneity_check_S2.csv", index=False)
    if (check.result == "FAIL").any() or not (check.result == "pass").any():
        raise AssertionError("Homogeneity check failed; the envelope is not cost-preserving.")

    zone_rows, summary_rows = [], []
    for product, frame in hexes.groupby("product"):
        f = frame[frame.feasible]
        total = f.envelope_mt_useful_h2.sum()
        total_strict = f.envelope_mt_useful_h2_strict_land.sum()
        for zone in ZONES:
            z = f[f.zone == zone]
            row = {"product": product, "zone": zone, "hexagons": len(z),
                   "min_source_cost_eur_per_kg_useful_h2": z.source_cost_eur_per_kg_useful_h2.min(),
                   "median_source_cost_eur_per_kg_useful_h2": z.source_cost_eur_per_kg_useful_h2.median(),
                   "envelope_mt_useful_h2": z.envelope_mt_useful_h2.sum(),
                   "share_pct": round(100 * z.envelope_mt_useful_h2.sum() / total, 1),
                   "envelope_mt_useful_h2_strict_land": z.envelope_mt_useful_h2_strict_land.sum(),
                   "share_pct_strict_land": round(100 * z.envelope_mt_useful_h2_strict_land.sum() / total_strict, 1)}
            for lo, hi in COST_BANDS:
                band = z[(z.source_cost_eur_per_kg_useful_h2 >= lo) & (z.source_cost_eur_per_kg_useful_h2 < hi)]
                label = f"<{hi:g}" if lo == 0 else (f">={lo:g}" if hi == np.inf else f"{lo:g}-{hi:g}")
                row[f"envelope_mt_cost_{label}"] = band.envelope_mt_useful_h2.sum()
                row[f"strict_envelope_mt_cost_{label}"] = band.envelope_mt_useful_h2_strict_land.sum()
            zone_rows.append(row)
        ordered = f.sort_values("source_cost_eur_per_kg_useful_h2")
        cumulative = ordered.envelope_mt_useful_h2.cumsum().to_numpy()
        summary = {"product": product, "feasible_hexagons": len(f),
                   "envelope_mt_useful_h2": total, "envelope_mt_useful_h2_strict_land": total_strict,
                   "renewable_generation_twh_at_envelope": f.renewable_generation_twh_at_envelope.sum(),
                   "min_source_cost_eur_per_kg_useful_h2": ordered.source_cost_eur_per_kg_useful_h2.iloc[0],
                   "hexagons_below_7_eur": int((f.source_cost_eur_per_kg_useful_h2 < 7).sum())}
        strict_cumulative = ordered.envelope_mt_useful_h2_strict_land.cumsum().to_numpy()
        for s, need in useful_h2_demand.items():
            summary[f"cheapest_sites_needed_{s}pct_strict_land"] = int(np.searchsorted(strict_cumulative, need) + 1)
            n = int(np.searchsorted(cumulative, need) + 1)
            summary[f"demand_{s}pct_mt_useful_h2"] = need
            summary[f"demand_{s}pct_share_of_envelope_pct"] = 100 * need / total
            summary[f"cheapest_sites_needed_{s}pct"] = n
            summary[f"marginal_source_cost_{s}pct"] = ordered.source_cost_eur_per_kg_useful_h2.iloc[n - 1]
        summary_rows.append(summary)
    pd.DataFrame(zone_rows).to_csv(RESULTS / "production_envelope_by_zone_S2.csv", index=False, float_format="%.6g")
    summary = pd.DataFrame(summary_rows)
    summary.to_csv(RESULTS / "production_envelope_summary_S2.csv", index=False, float_format="%.6g")

    # Single-site minimum production-only cost per plant (each plant served by one hexagon).
    rows = []
    for product in ("hydrogen", "ammonia"):
        to_h2 = nh3_ratio if product == "ammonia" else 1.0
        for substitution in (30, 60, 100):
            frame = surface(product, substitution)
            frame["zone"] = frame.h3_index.map(zones)
            for centre in PLANT_NAMES[product]:
                cost = (frame[f"{centre} production cost"] + frame["Lowest water cost"]) * to_h2
                i = cost.idxmin()
                rows.append({"product": product, "plant": centre.split()[0], "substitution_pct": substitution,
                             "min_source_cost_eur_per_kg_useful_h2": cost[i], "h3_index": frame.h3_index[i],
                             "zone": frame.zone[i], "feasible_hexagons": int(np.isfinite(cost).sum())})
    pd.DataFrame(rows).to_csv(RESULTS / "single_site_min_production_cost_S2.csv", index=False, float_format="%.6g")

    print(check.to_string(index=False))
    print(summary.T.to_string())
    print(pd.DataFrame(zone_rows)[["product", "zone", "share_pct", "share_pct_strict_land",
                                   "envelope_mt_useful_h2", "min_source_cost_eur_per_kg_useful_h2"]].round(2).to_string(index=False))
    print(pd.DataFrame(rows).pivot_table(index=["product", "plant"], columns="substitution_pct",
                                         values="min_source_cost_eur_per_kg_useful_h2").round(2))


if __name__ == "__main__":
    main()
