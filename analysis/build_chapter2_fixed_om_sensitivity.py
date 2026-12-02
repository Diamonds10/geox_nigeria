"""Production fixed O&M sensitivity for the core delivered-cost results.

GeoX, following the Egli et al. (2025) benchmark (Supplementary Table 1 lists
capital costs only), annualises production assets as capital x CRF(r, 20) and
models no fixed O&M for them. Cracker, terminal and transport costs already
include their own fixed O&M. This post-processes the core results
(comparable_delivered_h2_core.csv); nothing is re-optimised.

Production cost is annualised capital (the plant components have zero marginal
cost), so a fixed O&M of f per year, as a share of capital, multiplies it by
1 + f / CRF(r, 20). Water is priced separately and is not scaled.

The least-cost site is held at the core result. O&M raises production cost but
not transport cost, so re-ranking sites could only lower the delivered cost:
the values here are upper bounds for each O&M rate.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results" / "chapter2"
RATES = {"S1": 0.163, "S2": 0.094, "S3": 0.133, "S4": 0.064}
FOM_SHARES = (0.015, 0.02, 0.025)
LIFETIME_YEARS = 20
H2_LHV_GJ_PER_KG = 0.120
COAL_EUR_PER_GJ = 6.0
COAL_TCO2_PER_GJ = 0.0946


def crf(rate: float, years: int) -> float:
    return rate * (1 + rate) ** years / ((1 + rate) ** years - 1)


def main() -> None:
    core = pd.read_csv(RESULTS / "comparable_delivered_h2_core.csv")
    rows = []
    for share in (0.0, *FOM_SHARES):
        d = core.copy()
        d["fixed_om_share_of_capex"] = share
        d["production_scale_factor"] = d.finance_scenario.map(
            lambda s: 1 + share / crf(RATES[s], LIFETIME_YEARS))
        d["added_fixed_om_eur_per_kg_useful_h2"] = (
            d.production_eur_per_kg_useful_h2 * (d.production_scale_factor - 1))
        d["total_with_fixed_om_eur_per_kg_useful_h2"] = (
            d.total_eur_per_kg_useful_h2 + d.added_fixed_om_eur_per_kg_useful_h2)
        rows.append(d)
    out = pd.concat(rows)[[
        "route", "plant", "finance_scenario", "substitution_pct", "fixed_om_share_of_capex",
        "production_scale_factor", "production_eur_per_kg_useful_h2",
        "added_fixed_om_eur_per_kg_useful_h2", "total_eur_per_kg_useful_h2",
        "total_with_fixed_om_eur_per_kg_useful_h2"]]
    out.to_csv(RESULTS / "fixed_om_sensitivity.csv", index=False, float_format="%.4f")

    # Portfolio break-even against coal (central price), as in build_chapter2_validated_mac.py:
    # total incremental annual cost divided by total avoided combustion CO2.
    demand = pd.read_csv(RESULTS / "cement_demand_baseline.csv")
    demand = demand[demand.production_basis == "nameplate"][["plant", "substitution_pct", "h2_demand_kg_per_year"]]
    m = out.merge(demand, on=["plant", "substitution_pct"], validate="many_to_one")
    coal_parity = H2_LHV_GJ_PER_KG * COAL_EUR_PER_GJ
    m["incremental_eur"] = m.h2_demand_kg_per_year * (m.total_with_fixed_om_eur_per_kg_useful_h2 - coal_parity)
    m["avoided_tco2"] = m.h2_demand_kg_per_year * H2_LHV_GJ_PER_KG * COAL_TCO2_PER_GJ
    keys = ["route", "finance_scenario", "substitution_pct", "fixed_om_share_of_capex"]
    summary = m.groupby(keys).agg(
        production_scale_factor=("production_scale_factor", "first"),
        min_delivered_eur_per_kg=("total_with_fixed_om_eur_per_kg_useful_h2", "min"),
        max_delivered_eur_per_kg=("total_with_fixed_om_eur_per_kg_useful_h2", "max"),
        incremental_eur=("incremental_eur", "sum"),
        avoided_tco2=("avoided_tco2", "sum")).reset_index()
    summary["portfolio_breakeven_vs_coal_eur_per_tco2"] = summary.incremental_eur / summary.avoided_tco2
    summary = summary.drop(columns=["incremental_eur", "avoided_tco2"])
    summary.to_csv(RESULTS / "fixed_om_sensitivity_summary.csv", index=False, float_format="%.4f")

    # Does the cheaper carrier change at any plant?
    wide = out.pivot_table(index=["plant", "finance_scenario", "substitution_pct", "fixed_om_share_of_capex"],
                           columns="route", values="total_with_fixed_om_eur_per_kg_useful_h2").reset_index()
    wide["cheaper_route"] = (wide.nh3_carrier_pure_h2 < wide.direct_h2_industrial).map(
        {True: "nh3", False: "direct_h2"})
    base = wide[wide.fixed_om_share_of_capex == 0].set_index(["plant", "finance_scenario", "substitution_pct"])
    flips = wide.join(base.cheaper_route.rename("cheaper_route_core"),
                      on=["plant", "finance_scenario", "substitution_pct"])
    flips = flips[flips.cheaper_route != flips.cheaper_route_core]

    s2 = summary[(summary.finance_scenario == "S2") & (summary.substitution_pct == 30)]
    print(s2.round(3).to_string(index=False))
    print("Cheaper-route changes against the core result:")
    print(flips.round(3).to_string(index=False) if len(flips) else "none")
    print("Wrote results/chapter2/fixed_om_sensitivity.csv and fixed_om_sensitivity_summary.csv")


if __name__ == "__main__":
    main()
