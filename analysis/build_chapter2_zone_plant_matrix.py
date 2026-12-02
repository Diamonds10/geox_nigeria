"""Zone-by-plant delivered-cost matrix and circuity-factor sensitivity (S2).

For each route (direct H2, NH3 carrier), substitution level and plant, the
script finds the least-cost source hexagon in each of the six geopolitical
zones and nationally, and records delivered cost, its split, the selected
delivery mode and the straight-line distance.

Circuity-factor sensitivity: GeoX prices transport on geodesic (straight-line)
distance. The script multiplies that distance by assumed circuity factors of
1.2 and 1.4, re-prices trucking and pipeline transport for every hexagon with
the model's own cost functions, re-selects the cheapest mode and site, and
reports whether site, zone, mode or route ranking change. It tests robustness
to longer assumed distances only; it does not trace roads, pipeline corridors,
terrain or other infrastructure constraints. At factor 1.0 the recomputed
costs must reproduce the model's stored transport costs; the script stops if
they do not.

Cost split definitions (EUR/kg useful H2):
  production  plant production cost (NH3: per kg NH3 x kg NH3 per kg useful H2)
  water       water supply cost
  transport   transport and route conversion (incl. road access)
  reconversion_terminal  NH3 cracking (PURE_CENTRAL) and receiving terminal
transport_share = transport / total.
"""

from __future__ import annotations

import functools
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "main"))
sys.path.insert(0, str(ROOT / "analysis"))
import functions as gx  # noqa: E402
from chapter2_geo import PLANTS, ZONES, hex_zones  # noqa: E402

RESULTS = ROOT / "results" / "chapter2"
OUT_MATRIX = RESULTS / "zone_plant_matrix_S2.csv"
OUT_CIRCUITY = RESULTS / "circuity_sensitivity_S2.csv"
SCENARIO = "S2"
SUBSTITUTIONS = (30, 60, 100)
CIRCUITY = (1.0, 1.2, 1.4)
ROUTES = {
    "h2_25bar": dict(product="hydrogen", label="Direct H2"),
    "nh3_carrier": dict(product="ammonia", label="NH3 carrier"),
}
PIPELINE = {
    "hydrogen": ROOT / "parameters/chapter2/pipeline_corrected/hydrogen_pipeline_parameters_nigeria_2023.xlsx",
    "ammonia": ROOT / "parameters/NG/ammonia/pipeline_parameters.xlsx",
}

# The GeoX cost functions read Excel files on every call; cache those reads.
_read_excel = pd.read_excel


@functools.lru_cache(maxsize=None)
def _cached_excel(path, sheet_name, index_col):
    return _read_excel(path, sheet_name=sheet_name, index_col=index_col)


def _excel(path, sheet_name=0, index_col=None, **kwargs):
    if kwargs:
        return _read_excel(path, sheet_name=sheet_name, index_col=index_col, **kwargs)
    result = _cached_excel(str(path), sheet_name, index_col)
    return {k: v.copy() for k, v in result.items()} if isinstance(result, dict) else result.copy()


gx.pd.read_excel = _excel


def demand_file(product: str, delivery: str, substitution: int) -> Path:
    suffix = "_25bar" if delivery == "h2_25bar" else ""
    return ROOT / f"parameters/NG/{product}/demand_parameters_{substitution}pct{suffix}.xlsx"


def total_cost_file(delivery: str, product: str, substitution: int) -> Path:
    return (
        RESULTS / "nature_2023_eur" / delivery / SCENARIO / f"{substitution}pct"
        / f"hex_total_cost_NG_2023_{product}_nature_2023_eur_{delivery}_{SCENARIO}_R0_{substitution}pct.geojson"
    )


def transport_costs(product: str, delivery: str, plant_row: pd.Series, distance: np.ndarray,
                    country: pd.Series, local: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return per-kg trucking and pipeline cost arrays at the given distances."""
    quantity = plant_row["Annual demand [kg/a]"]
    state = plant_row["Demand state"]
    elec, heat = country["Electricity price (euros/kWh)"], country["Heat price (euros/kWh)"]
    rate = country["Infrastructure interest rate"]
    transport = ROOT / f"parameters/chapter2/transport_harmonised/{product}_transport_parameters.xlsx"
    conversion = ROOT / "parameters/NG/hydrogen/conversion_parameters_chapter2.xlsx"
    truck = np.full(len(distance), np.nan)
    pipe = np.full(len(distance), np.nan)
    for i, d in enumerate(distance):
        if local[i]:
            continue
        if product == "hydrogen":
            truck[i] = gx.direct_h2_trucking_cost(state, quantity, d, elec, heat, rate,
                                                  conversion, transport, "euros")
            pipe[i] = gx.cheapest_pipeline_strategy(state, quantity, d, elec, heat, rate,
                                                    conversion, PIPELINE[product], "euros",
                                                    elec_cost_grid=elec)[0]
        else:
            truck[i] = gx.calculate_trucking_costs(state, d, quantity, rate, transport, "euros") / quantity
            pipe[i] = gx.calculate_nh3_pipeline_costs(d, quantity, elec, PIPELINE[product], rate, "euros")[0]
    return truck, pipe


def main() -> None:
    core = pd.read_csv(RESULTS / "comparable_delivered_h2_core.csv")
    core = core[core.finance_scenario == SCENARIO]
    matrix_rows, circuity_rows = [], []
    zones = None
    for delivery, meta in ROUTES.items():
        product = meta["product"]
        country = pd.read_excel(ROOT / f"parameters/NG/{product}/country_parameters_{SCENARIO}.xlsx",
                                index_col="Country").iloc[0]
        for substitution in SUBSTITUTIONS:
            hexes = gpd.read_file(total_cost_file(delivery, product, substitution))
            if zones is None:
                zones = hex_zones(hexes)
            hexes["zone"] = hexes.h3_index.map(zones)
            demand = pd.read_excel(demand_file(product, delivery, substitution),
                                   sheet_name="Demand centers", index_col="Demand center")
            for model_plant, plant_row in demand.iterrows():
                plant = model_plant.split()[0]
                c = core[(core.delivery_case == delivery) & (core.substitution_pct == substitution)
                         & (core.plant.str.startswith(plant))].iloc[0]
                ratio = float(c.kg_nh3_per_kg_useful_h2) if product == "ammonia" else 1.0
                extra = (float(c.reconversion_eur_per_kg_useful_h2)
                         + float(c.receiving_storage_and_vaporisation_eur_per_kg_useful_h2)
                         if product == "ammonia" else 0.0)
                p = model_plant
                production = hexes[f"{p} production cost"].to_numpy(float)
                water = hexes["Lowest water cost"].to_numpy(float)
                road = hexes[f"{p} road construction costs"].to_numpy(float)
                distance = hexes[f"{p} distance to demand (km)"].to_numpy(float)
                sizes = hexes[f"{p} pipeline size"].astype(str).to_numpy()
                local = sizes == "local"
                truck_key = (f"{p} trucking transport and conversion costs"
                             if product == "hydrogen" else f"{p} trucking transport costs")
                pipe_key = (f"{p} pipeline transport and conversion costs"
                            if product == "hydrogen" else f"{p} pipeline transport costs")
                stored_truck = hexes[truck_key].to_numpy(float)
                stored_pipe = hexes[pipe_key].to_numpy(float)
                feasible = np.isfinite(production)
                for factor in CIRCUITY:
                    truck, pipe = transport_costs(product, delivery, plant_row, distance * factor,
                                                  country, local)
                    truck[local], pipe[local] = stored_truck[local], stored_pipe[local]
                    if factor == 1.0:
                        for name, new, old in (("trucking", truck, stored_truck), ("pipeline", pipe, stored_pipe)):
                            both = np.isfinite(new) & np.isfinite(old)
                            if (np.isfinite(new) != np.isfinite(old)).any() or (
                                both.any() and np.max(np.abs(new[both] - old[both]) / np.maximum(old[both], 1e-12)) > 1e-9
                            ):
                                raise AssertionError(f"{delivery} {plant} {substitution}% {name}: recomputation mismatch")
                    truck_total = truck + road
                    use_truck = ~np.isfinite(pipe) | (np.isfinite(truck_total) & (truck_total <= pipe))
                    transport = np.where(use_truck, truck_total, pipe)
                    mode = np.where(local, "on-site", np.where(use_truck, "trucking", "pipeline"))
                    carrier = production + water + transport
                    total = np.where(feasible, carrier * ratio + extra, np.nan)
                    frame = pd.DataFrame({
                        "h3_index": hexes.h3_index, "zone": hexes.zone, "distance_km": distance,
                        "assumed_km": distance * factor, "mode": mode,
                        "production": production * ratio, "water": water * ratio,
                        "transport": transport * ratio, "reconversion_terminal": extra, "total": total,
                    }).dropna(subset=["total"])
                    best_nat = frame.loc[frame.total.idxmin()]
                    base = dict(route=meta["label"], delivery_case=delivery, substitution_pct=substitution,
                                plant=plant, circuity_factor=factor)
                    circuity_rows.append({**base, "best_h3_index": best_nat.h3_index, "best_zone": best_nat.zone,
                                        "mode": best_nat["mode"], "straight_km": best_nat.distance_km,
                                        "assumed_km": best_nat.assumed_km, "total": best_nat.total,
                                        "transport": best_nat.transport})
                    if factor == 1.0 and not np.isclose(best_nat.total, c.total_eur_per_kg_useful_h2, rtol=1e-9):
                        raise AssertionError(f"{delivery} {plant} {substitution}%: national best does not match core")
                    for zone in ZONES:
                        z = frame[frame.zone == zone]
                        if z.empty:  # no hexagon in the zone can meet this demand
                            matrix_rows.append({**base, "zone": zone, "mode": "infeasible",
                                                "is_national_best": False})
                            continue
                        b = z.loc[z.total.idxmin()]
                        matrix_rows.append({**base, "zone": zone, "h3_index": b.h3_index,
                                            "distance_km": b.distance_km, "assumed_km": b.assumed_km,
                                            "mode": b["mode"], "production": b.production, "water": b.water,
                                            "transport": b.transport,
                                            "reconversion_terminal": b.reconversion_terminal,
                                            "total": b.total, "transport_share": b.transport / b.total,
                                            "is_national_best": b.h3_index == best_nat.h3_index})
                print(f"{meta['label']} {substitution}% {plant}: done")
    matrix = pd.DataFrame(matrix_rows)
    circuity = pd.DataFrame(circuity_rows)
    matrix.to_csv(OUT_MATRIX, index=False, float_format="%.6g")
    # Route ranking at each circuity factor.
    pivot = circuity.pivot_table(index=["substitution_pct", "plant", "circuity_factor"],
                               columns="delivery_case", values="total").reset_index()
    pivot["cheaper_route"] = np.where(pivot.nh3_carrier < pivot.h2_25bar, "NH3 carrier", "Direct H2")
    circuity = circuity.merge(pivot[["substitution_pct", "plant", "circuity_factor", "cheaper_route"]],
                          on=["substitution_pct", "plant", "circuity_factor"])
    circuity.to_csv(OUT_CIRCUITY, index=False, float_format="%.6g")
    base = matrix[matrix.circuity_factor == 1.0]
    print("\nMax transport share at 30% (straight-line):")
    print(base[base.substitution_pct == 30].groupby("route").transport_share.max().round(4))
    print("\nCircuity-factor sensitivity (national best):")
    print(circuity.pivot_table(index=["route", "substitution_pct", "plant"], columns="circuity_factor",
                             values="total").round(2).to_string())
    print(pivot.pivot_table(index=["substitution_pct", "plant"], columns="circuity_factor",
                            values="cheaper_route", aggfunc="first").to_string())


if __name__ == "__main__":
    main()
