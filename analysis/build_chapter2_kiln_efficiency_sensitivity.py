"""Kiln heat-replacement penalty sensitivity for the break-even carbon price.

The core case assumes one unit of hydrogen LHV replaces one unit of incumbent-fuel heat.
Here hydrogen must supply 1/(1 - penalty) units of heat per unit of fuel heat displaced,
for penalties of 5% and 10%. Displaced fuel and avoided CO2 are unchanged; hydrogen use
and its cost rise in proportion. Delivered cost per kg is held at the core value, so
small scale effects of the higher demand are ignored.

Output: results/chapter2/kiln_efficiency_sensitivity_S2.csv
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results" / "chapter2"
PENALTIES = (0.0, 0.05, 0.10)


def main() -> None:
    d = pd.read_csv(RESULTS / "validated_mac_results.csv")
    d = d[(d.fuel_price_case == "central") & (d.substitution_pct == 30)]
    rows = []
    for (route, fuel), g in d.groupby(["delivery_case", "counterfactual"]):
        for penalty in PENALTIES:
            factor = 1 / (1 - penalty)
            cost = (factor * g.pathway_annual_cost_eur - g.displaced_fuel_annual_cost_eur).sum()
            rows.append({"delivery_case": route, "counterfactual": fuel, "heat_penalty": penalty,
                         "h2_demand_factor": factor,
                         "breakeven_eur_per_tco2": cost / g.combustion_co2_avoided_t_per_year.sum()})
    out = pd.DataFrame(rows)
    out.to_csv(RESULTS / "kiln_efficiency_sensitivity_S2.csv", index=False)
    print(out.round(1).to_string(index=False))


if __name__ == "__main__":
    main()
