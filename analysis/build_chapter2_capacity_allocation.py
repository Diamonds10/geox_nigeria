"""Shared-site capacity check for the four plants, S2.

The core results choose each plant's least-cost site independently. At 30% the
ammonia route draws all four plants from one North East hexagon, which can
supply them; at 60% and 100% the combined demand exceeds that hexagon's land
limit, so the core 60% and 100% results are independent plant counterfactuals,
not a jointly feasible portfolio.

This solves, for each route and substitution level, the transportation problem
that assigns each plant's demand to sites at least total cost, subject to each
site's production envelope (production_envelope_by_hex_S2.csv, in useful H2,
on GeoX land and on the stricter land case). Plants may split their demand
across sites. All four plants are assigned to the same route, which overstates
competition for sites relative to a mixed-carrier portfolio, so the cost
increases are conservative.

Approximations: site capacity is the envelope of the 30% reference design;
per-kg production and transport costs are those of each plant's own solve, so
transport of a split supply is priced at the plant's full flow; cracking and
the terminal are constant per plant and cancel in the increase.
"""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.optimize import linprog

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results" / "chapter2"
PLANTS = ["Obajana Cement", "Ibese Cement", "Obu Cement", "Kalambaina Cement"]
# The ammonia outputs label plants with their state.
STATE = {"Obajana Cement": "Kogi", "Ibese Cement": "Ogun", "Obu Cement": "Edo", "Kalambaina Cement": "Sokoto"}
ROUTES = {"h2_25bar": "hydrogen", "nh3_carrier": "ammonia"}
CAPACITY = {"geox_land": "envelope_mt_useful_h2", "strict_land": "envelope_mt_useful_h2_strict_land"}
KG_NH3_PER_KG_USEFUL_H2 = 1 / (3 * 2.01588 / (2 * 17.03052) * 0.90)


def site_costs(source_file: str, product: str, hexes: list[str]) -> np.ndarray:
    """Production, water and transport cost per kg of useful H2, plants x sites."""
    g = gpd.read_file(ROOT / source_file).set_index("h3_index").reindex(hexes)
    suffix = "transport costs" if product == "ammonia" else "transport and conversion costs"
    scale = KG_NH3_PER_KG_USEFUL_H2 if product == "ammonia" else 1.0
    rows = []
    for plant in PLANTS:
        name = f"{plant} ({STATE[plant]})" if product == "ammonia" else plant
        truck = g[f"{name} trucking {suffix}"] + g[f"{name} road construction costs"].fillna(0)
        transport = np.fmin(truck.fillna(np.inf), g[f"{name} pipeline {suffix}"].fillna(np.inf))
        rows.append(scale * (g[f"{name} production cost"] + g["Lowest water cost"] + transport).to_numpy())
    return np.nan_to_num(np.array(rows, dtype=float), nan=np.inf)


def allocate(cost: np.ndarray, demand: np.ndarray, capacity: np.ndarray) -> np.ndarray:
    """Share of each plant's demand from each site, at least total cost."""
    n_plants, n_sites = cost.shape
    finite = np.isfinite(cost)
    c = np.where(finite, cost, 0.0) * demand[:, None]
    bounds = [(0, None) if ok else (0, 0) for ok in finite.ravel()]
    a_ub = np.hstack([np.eye(n_sites) * d for d in demand])
    a_eq = np.kron(np.eye(n_plants), np.ones(n_sites))
    res = linprog(c.ravel(), A_ub=a_ub, b_ub=capacity, A_eq=a_eq, b_eq=np.ones(n_plants),
                  bounds=bounds, method="highs")
    if not res.success:
        raise RuntimeError(res.message)
    return res.x.reshape(n_plants, n_sites)


def main() -> None:
    core = pd.read_csv(RESULTS / "comparable_delivered_h2_core.csv")
    core = core[core.finance_scenario == "S2"]
    envelope = pd.read_csv(RESULTS / "production_envelope_by_hex_S2.csv")
    demand = pd.read_csv(RESULTS / "cement_demand_baseline.csv")
    demand = demand[demand.production_basis == "nameplate"]
    rows = []
    for route, product in ROUTES.items():
        sites = envelope[envelope["product"] == product].set_index("h3_index")
        for sub in (30, 60, 100):
            c = core[(core.delivery_case == route) & (core.substitution_pct == sub)].set_index("plant").reindex(PLANTS)
            hexes = list(sites.index)
            cost = site_costs(c.source_file.iloc[0], product, hexes)
            independent = cost.min(axis=1)
            if not np.allclose(independent + _downstream(c), c.total_eur_per_kg_useful_h2, atol=0.02):
                raise ValueError(f"{route} {sub}%: site costs do not reproduce the core results")
            mt = demand.set_index(["plant", "substitution_pct"]).h2_demand_kg_per_year
            d = np.array([mt[(p, sub)] for p in PLANTS]) / 1e9
            for case, col in CAPACITY.items():
                share = allocate(cost, d, sites[col].fillna(0).to_numpy())
                increase = (np.where(share > 0, cost, 0) * share).sum(axis=1) - independent
                for i, plant in enumerate(PLANTS):
                    rows.append({"route": route, "substitution_pct": sub, "capacity_case": case, "plant": plant,
                                 "demand_mt_h2": d[i], "total_demand_mt_h2": d.sum(),
                                 "independent_eur_per_kg_useful_h2": c.total_eur_per_kg_useful_h2.iloc[i],
                                 "allocation_increase_eur_per_kg_useful_h2": increase[i],
                                 "allocated_eur_per_kg_useful_h2": c.total_eur_per_kg_useful_h2.iloc[i] + increase[i],
                                 "n_sites": int((share[i] > 1e-6).sum())})
    out = pd.DataFrame(rows)
    out.to_csv(RESULTS / "capacity_allocation_S2.csv", index=False, float_format="%.4f")

    view = out.pivot_table(index=["substitution_pct", "plant"], columns=["route", "capacity_case"],
                           values="allocated_eur_per_kg_useful_h2")
    print("Delivered cost with shared-site capacity (EUR/kg useful H2), S2:")
    print(view.round(2).to_string())
    print("\nIncrease over independent plant solutions:")
    print(out.pivot_table(index=["substitution_pct", "plant"], columns=["route", "capacity_case"],
                          values="allocation_increase_eur_per_kg_useful_h2").round(2).to_string())


def _downstream(c: pd.DataFrame) -> np.ndarray:
    """Cracking and terminal cost per kg useful H2 (zero for direct H2)."""
    return (c.reconversion_eur_per_kg_useful_h2 + c.receiving_storage_and_vaporisation_eur_per_kg_useful_h2).to_numpy()


if __name__ == "__main__":
    main()
