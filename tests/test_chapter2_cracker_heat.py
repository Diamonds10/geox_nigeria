"""Regression tests for the cracker heat-source sensitivity."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))

from build_chapter2_cracker_heat_sensitivity import (  # noqa: E402
    RESULTS,
    breakeven,
    core_ranking,
    heat_cases,
)


class CrackerHeatTests(unittest.TestCase):
    def test_heat_case_costs(self) -> None:
        cases = heat_cases()
        self.assertAlmostEqual(cases["surplus_kiln_heat"], 0.16)
        self.assertAlmostEqual(cases["fully_electric"], 1.04)
        # Upper-bound tail gas: 0.111 kg H2 = 3.70 kWh, fired at 85-90%, rest electric.
        self.assertAlmostEqual(cases["tail_gas_electric_85"], (8 - 0.85 * 120 / 3.6 / 9) * 0.13)
        self.assertAlmostEqual(cases["tail_gas_electric_90"], (8 - 0.90 * 120 / 3.6 / 9) * 0.13)

    def test_surplus_heat_case_reproduces_core(self) -> None:
        core = pd.read_csv(RESULTS / "comparable_delivered_h2_core.csv")
        ranked = core_ranking()
        ranked = ranked[ranked.heat_case == "surplus_kiln_heat"]
        for route, column in (("h2_25bar", "direct_h2_eur_per_kg"), ("nh3_carrier", "nh3_route_eur_per_kg_useful_h2")):
            expected = core[core.delivery_case == route].set_index(["finance_scenario", "substitution_pct", "plant"])
            got = ranked.set_index(["finance_scenario", "substitution_pct", "plant"])[column]
            diff = (got - expected.total_eur_per_kg_useful_h2.reindex(got.index)).abs().max()
            self.assertLess(diff, 1e-9)

    def test_heat_shift_is_uniform_across_plants(self) -> None:
        ranked = core_ranking().set_index(["finance_scenario", "substitution_pct", "plant", "heat_case"])
        shift = (ranked.xs("fully_electric", level="heat_case").nh3_route_eur_per_kg_useful_h2
                 - ranked.xs("surplus_kiln_heat", level="heat_case").nh3_route_eur_per_kg_useful_h2)
        self.assertLess((shift - 0.88).abs().max(), 1e-9)

    def test_breakeven_core_and_direct_route(self) -> None:
        be = breakeven()
        be = be[(be.counterfactual == "coal_benchmark") & (be.substitution_pct == 30)].set_index(
            ["delivery_case", "heat_case"]).breakeven_eur_per_tco2
        self.assertAlmostEqual(be["nh3_carrier", "surplus_kiln_heat"], 609, delta=0.5)
        self.assertAlmostEqual(be["h2_25bar", "fully_electric"], be["h2_25bar", "surplus_kiln_heat"])
        self.assertGreater(be["nh3_carrier", "fully_electric"], be["nh3_carrier", "tail_gas_electric_90"])


if __name__ == "__main__":
    unittest.main()
