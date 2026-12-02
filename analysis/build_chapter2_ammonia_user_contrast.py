"""What the NH3 route would cost an industry that uses ammonia itself (for example fertiliser).

The cement kiln needs hydrogen, so the NH3 route pays for cracking, the receiving
terminal and the hydrogen lost in cracking (recovery below 100%). A user that
consumes ammonia directly avoids all three. This post-processes the core results
(comparable_delivered_h2_core.csv); nothing is re-optimised.

For each plant, finance scenario and substitution level:

- delivered NH3 cost at the plant gate (EUR/t NH3), unchanged from the core run;
- the same cost per kg of hydrogen contained in the ammonia (17.76 wt% H2);
- the cement kiln's NH3-route cost per kg of useful H2, and how much of it is
  reconversion: recovery loss, cracking (capital, heat, separation electricity)
  and the receiving terminal.

This is an illustration of how the carrier result changes with the end use, not
a modelled fertiliser plant: supply is sized to the cement plant's demand and
keeps the constant, kiln-like delivery profile, and the comparison with direct
H2 plus on-site ammonia synthesis is not modelled.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results" / "chapter2"
H2_MASS_FRACTION_NH3 = 3 * 1.00794 / 17.03052  # kg H2 per kg NH3


def main() -> None:
    core = pd.read_csv(RESULTS / "comparable_delivered_h2_core.csv")
    n = core[core.delivery_case == "nh3_carrier"].copy()
    n["delivered_nh3_eur_per_t"] = 1000 * n.delivered_commodity_eur_per_kg
    n["delivered_eur_per_kg_contained_h2"] = n.delivered_commodity_eur_per_kg / H2_MASS_FRACTION_NH3
    n["recovery_loss_eur_per_kg_useful_h2"] = n.carrier_chain_eur_per_kg_useful_h2 - n.delivered_eur_per_kg_contained_h2
    n["cracking_and_terminal_eur_per_kg_useful_h2"] = (
        n.reconversion_eur_per_kg_useful_h2 + n.receiving_storage_and_vaporisation_eur_per_kg_useful_h2)
    n["reconversion_total_eur_per_kg_useful_h2"] = (
        n.total_eur_per_kg_useful_h2 - n.delivered_eur_per_kg_contained_h2)
    n["reconversion_share_of_kiln_cost"] = n.reconversion_total_eur_per_kg_useful_h2 / n.total_eur_per_kg_useful_h2
    out = n[["plant", "finance_scenario", "substitution_pct", "recovery_fraction", "delivered_nh3_eur_per_t",
             "delivered_eur_per_kg_contained_h2", "total_eur_per_kg_useful_h2",
             "recovery_loss_eur_per_kg_useful_h2", "cracking_and_terminal_eur_per_kg_useful_h2",
             "reconversion_total_eur_per_kg_useful_h2", "reconversion_share_of_kiln_cost"]]
    out = out.rename(columns={"total_eur_per_kg_useful_h2": "kiln_nh3_route_eur_per_kg_useful_h2"})
    out.to_csv(RESULTS / "ammonia_user_contrast.csv", index=False, float_format="%.4f")
    s2 = out[(out.finance_scenario == "S2") & (out.substitution_pct == 30)]
    print(s2.drop(columns=["finance_scenario", "substitution_pct"]).round(3).to_string(index=False))
    print("Wrote results/chapter2/ammonia_user_contrast.csv")


if __name__ == "__main__":
    main()
