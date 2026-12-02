"""Cracker heat-source sensitivity for the carrier ranking and break-even carbon price.

The central purified cracker (PURE_CENTRAL) needs 8 kWh of heat per kg of useful H2,
priced at EUR 0.02/kWh as surplus high-temperature heat from the kiln system. This is an
optimistic case: integrated designs can supply cracking heat from kiln combustion gas
(Juangsa et al., 2022), but there the heat comes from hydrogen combustion and more
hydrogen must be burned to keep the heat delivered to the clinker constant. This tests
the case in which suitable kiln heat is unavailable:

- surplus_kiln_heat: 8 kWh at EUR 0.02/kWh (core case).
- tail_gas_electric: upper bound on the tail-gas credit. All unrecovered H2-equivalent at
  90% recovery, (1/0.90 - 1) kg per kg useful H2, is assumed to be combustible purification
  tail gas, fired in the cracker furnace at 85-90% efficiency; electric heating supplies the
  rest at the separation-electricity price, EUR 0.13/kWh. In practice part of the loss is
  unconverted ammonia or handling loss.
- fully_electric: electricity supplies all 8 kWh, with no kiln heat or tail-gas credit.

Both alternatives price energy only: electricity is converted to heat at 100% efficiency
and no burner, electric-heater, furnace or heat-exchanger capital is added, so they are
lower bounds on the cost of replacing kiln heat. Electric heat (EUR 0.13/kWh) is cheaper
than burning delivered hydrogen (about EUR 0.23/kWh of heat at EUR 7.6/kg), so a plant
without surplus kiln heat would choose it; the fully electric case therefore also bounds
the hydrogen-fired option on energy cost.

Only the heat cost changes. It is the same per kg of useful H2 at every source site,
so each plant's least-cost ammonia site is unchanged and no production or transport
model is rerun. Cracker capital, separation electricity, recovery, terminal,
transport and finance are held at the core values. Electricity is assumed to be
low-carbon; its emissions lie outside the combustion-only boundary in any case.

Outputs:
- results/chapter2/cracker_heat_sensitivity.csv (all scenarios and substitutions)
- results/chapter2/cracker_heat_pipeline_bounds.csv (with the pipeline cost bounds, 30%)
- results/chapter2/cracker_heat_breakeven_S2.csv (route break-even, S2, central fuels)
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results" / "chapter2"

HEAT_KWH_PER_KG = 8.0
KILN_HEAT_EUR_PER_KWH = 0.02
ELECTRICITY_EUR_PER_KWH = 0.13
RECOVERY = 0.90
H2_LHV_KWH_PER_KG = 120.0 / 3.6
TAIL_GAS_BURNER_EFFICIENCY = (0.85, 0.90)


def heat_cases() -> dict[str, float]:
    """Cracker heat cost per kg of useful H2 for each case."""
    tail_gas_kwh = (1 / RECOVERY - 1) * H2_LHV_KWH_PER_KG
    cases = {"surplus_kiln_heat": HEAT_KWH_PER_KG * KILN_HEAT_EUR_PER_KWH}
    for efficiency in TAIL_GAS_BURNER_EFFICIENCY:
        bought = HEAT_KWH_PER_KG - efficiency * tail_gas_kwh
        cases[f"tail_gas_electric_{round(100 * efficiency)}"] = bought * ELECTRICITY_EUR_PER_KWH
    cases["fully_electric"] = HEAT_KWH_PER_KG * ELECTRICITY_EUR_PER_KWH
    return cases


def ranking(direct: pd.DataFrame, ammonia: pd.DataFrame, keys: list[str],
            direct_col: str, ammonia_col: str) -> pd.DataFrame:
    rows = []
    merged = direct.merge(ammonia, on=keys)
    core_heat = HEAT_KWH_PER_KG * KILN_HEAT_EUR_PER_KWH
    for case, heat in heat_cases().items():
        out = merged[keys].copy()
        out["heat_case"] = case
        out["cracker_heat_eur_per_kg_useful_h2"] = heat
        out["direct_h2_eur_per_kg"] = merged[direct_col]
        out["nh3_route_eur_per_kg_useful_h2"] = merged[ammonia_col] + heat - core_heat
        out["direct_minus_nh3_eur_per_kg"] = out.direct_h2_eur_per_kg - out.nh3_route_eur_per_kg_useful_h2
        out["cheaper_carrier"] = out.direct_minus_nh3_eur_per_kg.gt(0).map({True: "nh3", False: "h2"})
        rows.append(out)
    return pd.concat(rows, ignore_index=True)


def core_ranking() -> pd.DataFrame:
    core = pd.read_csv(RESULTS / "comparable_delivered_h2_core.csv")
    core_heat = core.loc[core.delivery_case == "nh3_carrier", "cracker_heat_eur_per_kg_useful_h2"].unique()
    if not (len(core_heat) == 1 and abs(core_heat[0] - HEAT_KWH_PER_KG * KILN_HEAT_EUR_PER_KWH) < 1e-9):
        raise ValueError(f"Core cracker heat {core_heat} does not match the surplus-kiln-heat case")
    keys = ["finance_scenario", "substitution_pct", "plant"]
    cols = keys + ["total_eur_per_kg_useful_h2"]
    direct = core[core.delivery_case == "h2_25bar"][cols].rename(columns={"total_eur_per_kg_useful_h2": "h2"})
    ammonia = core[core.delivery_case == "nh3_carrier"][cols].rename(columns={"total_eur_per_kg_useful_h2": "nh3"})
    return ranking(direct, ammonia, keys, "h2", "nh3")


def pipeline_ranking() -> pd.DataFrame:
    bounds = pd.read_csv(RESULTS / "pipeline_cost_bounds.csv")
    bounds = bounds[bounds.substitution_pct == 30]
    keys = ["finance_scenario", "case", "plant"]
    direct = bounds[keys + ["delivered_eur_per_kg_h2"]]
    ammonia = bounds[keys + ["nh3_pure_central_eur_per_kg_useful_h2"]]
    out = ranking(direct, ammonia, keys, "delivered_eur_per_kg_h2", "nh3_pure_central_eur_per_kg_useful_h2")
    return out.rename(columns={"case": "pipeline_case"})


def breakeven() -> pd.DataFrame:
    """Route-level break-even carbon price, aggregated over the four plants, as in the core."""
    mac = pd.read_csv(RESULTS / "validated_mac_results.csv")
    mac = mac[mac.fuel_price_case == "central"]
    core_heat = HEAT_KWH_PER_KG * KILN_HEAT_EUR_PER_KWH
    rows = []
    for (route, fuel, sub), g in mac.groupby(["delivery_case", "counterfactual", "substitution_pct"]):
        for case, heat in heat_cases().items():
            extra = (heat - core_heat) if route == "nh3_carrier" else 0.0
            cost = (g.pathway_annual_cost_eur + extra * g.annual_useful_h2_kg - g.displaced_fuel_annual_cost_eur).sum()
            rows.append({"delivery_case": route, "counterfactual": fuel, "substitution_pct": sub,
                         "heat_case": case, "cracker_heat_eur_per_kg_useful_h2": heat,
                         "breakeven_eur_per_tco2": cost / g.combustion_co2_avoided_t_per_year.sum()})
    return pd.DataFrame(rows)


def main() -> None:
    core = core_ranking()
    core.to_csv(RESULTS / "cracker_heat_sensitivity.csv", index=False)
    pipes = pipeline_ranking()
    pipes.to_csv(RESULTS / "cracker_heat_pipeline_bounds.csv", index=False)
    be = breakeven()
    be.to_csv(RESULTS / "cracker_heat_breakeven_S2.csv", index=False)

    print("Heat cost by case (EUR/kg useful H2):")
    for case, heat in heat_cases().items():
        print(f"  {case:24s} {heat:.3f}")
    view = core[core.substitution_pct == 30].pivot_table(
        index=["finance_scenario", "plant"], columns="heat_case", values="direct_minus_nh3_eur_per_kg")
    print("\nDirect H2 minus NH3 route, 30% (positive = ammonia cheaper):")
    print(view.round(2).to_string())
    flips = core.pivot_table(index=["finance_scenario", "substitution_pct", "plant"],
                             columns="heat_case", values="cheaper_carrier", aggfunc="first")
    print("\nCheaper carrier:")
    print(flips.to_string())
    view = pipes[pipes.finance_scenario.isin(["S2", "S4"])].pivot_table(
        index=["finance_scenario", "pipeline_case", "plant"], columns="heat_case",
        values="direct_minus_nh3_eur_per_kg")
    print("\nWith pipeline cost bounds, 30%:")
    print(view.round(2).to_string())
    view = be[be.substitution_pct == 30].pivot_table(
        index=["counterfactual", "delivery_case"], columns="heat_case", values="breakeven_eur_per_tco2")
    print("\nBreak-even carbon price, S2, 30%, central fuel prices (EUR/tCO2):")
    print(view.round(0).to_string())


if __name__ == "__main__":
    main()
