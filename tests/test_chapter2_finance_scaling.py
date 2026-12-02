"""Tests for deriving S1/S3/S4 production surfaces from solved S2 surfaces."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))

from derive_chapter2_finance_scenarios import (  # noqa: E402
    crf,
    scale_properties,
    scaling_factor,
    uniform_rate_and_life,
)


class FinanceScalingTests(unittest.TestCase):
    def test_scaling_factor_is_crf_ratio(self) -> None:
        for scenario, rate in (("S1", 0.163), ("S3", 0.133), ("S4", 0.064)):
            expected = crf(rate, 20) / crf(0.094, 20)
            self.assertAlmostEqual(scaling_factor("hydrogen", scenario), expected, places=12)
            self.assertAlmostEqual(scaling_factor("ammonia", scenario), expected, places=12)

    def test_all_plant_asset_classes_share_one_rate_and_life(self) -> None:
        for plant_type in ("hydrogen", "ammonia"):
            for scenario in ("S1", "S2", "S3", "S4"):
                rate, life = uniform_rate_and_life(plant_type, scenario)
                self.assertEqual(life, 20.0)
                self.assertGreater(rate, 0.0)

    def test_scale_properties_scales_costs_only_and_records_basis(self) -> None:
        properties = {
            "h3_index": "x",
            "A production cost": 2.0,
            "A solar capacity": 100.0,
            "A production result status": "simulated",
            "B production cost": None,
        }
        scaled = scale_properties(properties, 1.5, "S1")
        self.assertEqual(scaled["A production cost"], 3.0)
        self.assertIsNone(scaled["B production cost"])
        self.assertEqual(scaled["A solar capacity"], 100.0)
        self.assertEqual(scaled["A production result status"], "simulated")
        self.assertIn("derived from solved S2", scaled["A production finance basis"])
        self.assertEqual(properties["A production cost"], 2.0)


if __name__ == "__main__":
    unittest.main()
