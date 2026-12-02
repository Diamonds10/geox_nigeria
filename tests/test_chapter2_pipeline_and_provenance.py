"""Regression tests for the corrected hydrogen pipeline inputs and provenance labels."""

from __future__ import annotations

import csv
import hashlib
import json
import sys
import unittest
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "main"))
sys.path.insert(0, str(ROOT / "analysis"))

from functions import CRF, pipeline_costs  # noqa: E402
from calculate_final_h2_boundary_sensitivity import (  # noqa: E402
    H2_LHV_MWH_PER_KG,
    STORAGE_CAPEX_EUR_PER_MWH,
    crf,
)


CORRECTED_DIR = ROOT / "parameters" / "chapter2" / "pipeline_corrected"
CENTRAL = CORRECTED_DIR / "hydrogen_pipeline_parameters_ehb2021_central.xlsx"
NIGERIA = CORRECTED_DIR / "hydrogen_pipeline_parameters_nigeria_2023.xlsx"
LEGACY = ROOT / "parameters" / "NG" / "hydrogen" / "pipeline_parameters.xlsx"

# European Hydrogen Backbone (April 2021), new pipelines, EUR/km and GW.
EHB_CENTRAL = {
    "Small": (1.5e6, 0.09e6, 1.2),
    "Medium": (2.2e6, 0.32e6, 4.7),
    "Large": (2.8e6, 0.62e6, 13.0),
}
EHB_PIPELINE_RANGE = {
    "low": {"Small": 1.4e6, "Medium": 2.0e6, "Large": 2.5e6},
    "high": {"Small": 1.8e6, "Medium": 2.7e6, "Large": 3.4e6},
}


def _sheet(path: Path, name: str) -> pd.Series:
    return pd.read_excel(path, sheet_name=name, index_col="Parameter").squeeze(
        "columns"
    )


class PipelineParameterTests(unittest.TestCase):
    def test_central_workbook_matches_ehb_2021(self) -> None:
        for size, (pipe, compressor, capacity) in EHB_CENTRAL.items():
            sheet = _sheet(CENTRAL, size)
            self.assertEqual(float(sheet["Pipeline capex (euros)"]), pipe, size)
            self.assertEqual(float(sheet["Compressor capex (euros)"]), compressor, size)
            self.assertEqual(float(sheet["Maximum capacity (GW)"]), capacity, size)
        summary = _sheet(CENTRAL, "All")
        self.assertEqual(float(summary["Small pipeline max capcity (GW)"]), 1.2)
        self.assertEqual(float(summary["Medium pipeline max capacity (GW)"]), 4.7)
        self.assertEqual(float(summary["Large pipeline max capacity (GW)"]), 13.0)

    def test_small_pipeline_is_not_priced_at_compressor_capex(self) -> None:
        sheet = _sheet(CENTRAL, "Small")
        self.assertGreater(
            float(sheet["Pipeline capex (euros)"]),
            10 * float(sheet["Compressor capex (euros)"]),
        )

    def test_bounding_workbooks_vary_only_pipeline_capex(self) -> None:
        for case, values in EHB_PIPELINE_RANGE.items():
            path = CORRECTED_DIR / f"hydrogen_pipeline_parameters_ehb2021_{case}.xlsx"
            for size, pipe in values.items():
                sheet = _sheet(path, size)
                self.assertEqual(float(sheet["Pipeline capex (euros)"]), pipe)
                self.assertEqual(
                    float(sheet["Compressor capex (euros)"]), EHB_CENTRAL[size][1]
                )

    def test_legacy_workbook_is_preserved_unchanged(self) -> None:
        with (CORRECTED_DIR / "pipeline_parameter_register.csv").open(
            newline="", encoding="utf-8"
        ) as handle:
            rows = list(csv.DictReader(handle))
        recorded = {row["legacy_sha256"] for row in rows}
        actual = hashlib.sha256(LEGACY.read_bytes()).hexdigest()
        self.assertEqual(recorded, {actual})

    def test_snakefile_uses_corrected_hydrogen_workbook(self) -> None:
        text = (ROOT / "Snakefile_chapter2").read_text(encoding="utf-8")
        self.assertIn("hydrogen_pipeline_parameters_nigeria_2023.xlsx", text)
        self.assertIn("pipeline_parameters = chapter2_pipeline_parameters", text)

    def test_small_pipeline_annual_cost_formula(self) -> None:
        distance, quantity, elec, interest = 100.0, 30e6, 0.13, 0.094
        annual, size = pipeline_costs(
            distance, quantity, elec, CENTRAL, interest, "euros"
        )
        self.assertEqual(size, "Small Pipeline")
        expected = (
            1.5e6 * distance * CRF(interest, 42.5)
            + 0.09e6 * distance * CRF(interest, 24)
            + 0.0125 * (1.5e6 + 0.09e6) * distance
            + 0.000613819 * distance * quantity * elec
        )
        self.assertAlmostEqual(annual, expected, places=3)


class ProvenanceLabelTests(unittest.TestCase):
    def test_self_solved_rows_record_their_own_demand_centre(self) -> None:
        paths = sorted(
            (ROOT / "results" / "chapter2" / "nature_2023_eur").glob(
                "**/hex_total_cost_*.geojson"
            )
        )
        if not paths:
            self.skipTest("needs the optimisation outputs; run the model first (see README)")
        suffix = " production result status"
        for path in paths:
            features = json.loads(path.read_text(encoding="utf-8"))["features"]
            for feature in features:
                properties = feature["properties"]
                for key, status in properties.items():
                    if not key.endswith(suffix):
                        continue
                    centre = key[: -len(suffix)]
                    basis = properties.get(f"{centre} production basis source")
                    if status in ("simulated", "infeasible"):
                        self.assertEqual(basis, centre, path.name)
                    elif status == "analytically scaled":
                        self.assertNotEqual(basis, centre, path.name)

    def test_plant_optimisation_assigns_own_centre_before_reuse(self) -> None:
        text = (ROOT / "src" / "main" / "plant_optimization.py").read_text(
            encoding="utf-8"
        )
        own = text.index("production_basis_sources[i] = demand_center")
        reuse = text.index("production_basis_sources[i] = source_center")
        self.assertLess(own, reuse)


class NigeriaPipelineTests(unittest.TestCase):
    def test_nigeria_capex_scales_per_inch_km_from_akk_and_ob3(self) -> None:
        per_inch_km = (
            (2.8e9 * 304.702 / 251.107 / (40 * 614)) + (0.7e9 / (48 * 130))
        ) / 2 * 0.93
        for size, inches in (("Small", 20), ("Medium", 36), ("Large", 48)):
            sheet = _sheet(NIGERIA, size)
            self.assertAlmostEqual(
                float(sheet["Pipeline capex (euros)"]), per_inch_km * inches, delta=1.0
            )
            self.assertEqual(
                float(sheet["Compressor capex (euros)"]), EHB_CENTRAL[size][1]
            )


class PipelineReconciliationTests(unittest.TestCase):
    def test_archived_pipeline_costs_reproduce_from_corrected_workbook(self) -> None:
        """Every non-local row equals pipeline_costs(); the demand hexagon is zero."""
        path = (
            ROOT / "results" / "chapter2" / "nature_2023_eur" / "h2_25bar" / "S2"
            / "30pct"
            / "hex_total_cost_NG_2023_hydrogen_nature_2023_eur_h2_25bar_S2_R0_30pct.geojson"
        )
        if not path.exists():
            self.skipTest("needs the optimisation outputs; run the model first (see README)")
        demand = pd.read_excel(
            ROOT / "parameters" / "NG" / "hydrogen" / "demand_parameters_30pct_25bar.xlsx",
            index_col="Demand center",
        )["Annual demand [kg/a]"]
        features = json.loads(path.read_text(encoding="utf-8"))["features"]
        for centre, quantity in demand.items():
            local_rows = 0
            for feature in features:
                properties = feature["properties"]
                cost = properties[f"{centre} pipeline transport and conversion costs"]
                if properties[f"{centre} pipeline size"] == "local":
                    local_rows += 1
                    self.assertEqual(cost, 0.0)
                    continue
                annual, _ = pipeline_costs(
                    properties[f"{centre} distance to demand (km)"],
                    float(quantity), 0.13, NIGERIA, 0.094, "euros",
                )
                self.assertAlmostEqual(cost, annual / float(quantity), places=8)
            self.assertEqual(local_rows, 1, centre)


class AmmoniaReceivingTerminalTests(unittest.TestCase):
    def test_terminal_sensitivity_is_complete_and_ordered(self) -> None:
        path = (
            ROOT / "results" / "chapter2"
            / "nh3_receiving_terminal_sensitivity.csv"
        )
        frame = pd.read_csv(path)
        # 4 plants x 3 substitutions x 4 finance cases x 4 cracker cases x 3 terminals.
        self.assertEqual(len(frame), 576)
        for _, group in frame.groupby(
            ["plant", "substitution_pct", "finance_scenario", "cracker_case"]
        ):
            costs = group.set_index("terminal_case")[
                "terminal_eur_per_kg_useful_h2"
            ]
            self.assertLess(costs["TERMINAL_LOW"], costs["TERMINAL_CENTRAL"])
            self.assertLess(costs["TERMINAL_CENTRAL"], costs["TERMINAL_HIGH"])

    def test_core_ammonia_total_includes_receiving_terminal(self) -> None:
        frame = pd.read_csv(
            ROOT / "results" / "chapter2" / "comparable_delivered_h2_core.csv"
        )
        ammonia = frame[frame["delivery_case"] == "nh3_carrier"]
        self.assertFalse(ammonia.empty)
        expected = (
            ammonia["carrier_chain_eur_per_kg_useful_h2"]
            + ammonia["reconversion_eur_per_kg_useful_h2"]
            + ammonia[
                "receiving_storage_and_vaporisation_eur_per_kg_useful_h2"
            ]
        )
        self.assertTrue(
            (abs(expected - ammonia["total_eur_per_kg_useful_h2"]) < 1e-9).all()
        )
        self.assertFalse(
            ammonia["unpriced_boundary_components"].fillna("").astype(str).str.contains(
                "receiving storage", case=False
            ).any()
        )

    def test_route_ranking_uses_pipeline_and_terminal_bounds(self) -> None:
        frame = pd.read_csv(
            ROOT / "results" / "chapter2" / "route_ranking_by_cracker_case.csv"
        )
        # 4 plants x 4 finance cases x 3 substitution levels x 4 cracker cases.
        self.assertEqual(len(frame), 192)
        # Every row must use the bounded vocabulary; "depends" is a legitimate
        # outcome where pipeline or terminal bounds straddle the other route.
        self.assertTrue(
            frame["ranking"].isin({
                "nh3_cheaper_across_pipeline_and_terminal_bounds",
                "direct_h2_cheaper_across_pipeline_and_terminal_bounds",
                "depends_on_pipeline_or_terminal_case",
            }).all()
        )


class FinalHydrogenBoundaryTests(unittest.TestCase):
    def test_buffer_and_loss_scenarios_are_ordered(self) -> None:
        frame = pd.read_csv(
            ROOT
            / "parameters"
            / "NG"
            / "hydrogen"
            / "final_boundary_scenarios.csv"
        ).set_index("case")
        self.assertEqual(frame.loc["CUSTODY_TRANSFER_BASE", "buffer_hours"], 0)
        self.assertLess(
            frame.loc["BUFFER_6H_LOSS_0P5", "buffer_hours"],
            frame.loc["BUFFER_24H_LOSS_2P0", "buffer_hours"],
        )
        self.assertLess(
            frame.loc["BUFFER_6H_LOSS_0P5", "final_delivery_loss_fraction"],
            frame.loc["BUFFER_24H_LOSS_2P0", "final_delivery_loss_fraction"],
        )

    def test_buffer_adder_uses_model_storage_capex(self) -> None:
        expected = (
            STORAGE_CAPEX_EUR_PER_MWH
            * crf(0.094, 20)
            * 6
            * H2_LHV_MWH_PER_KG
            / 8760
        )
        self.assertGreater(expected, 0)
        self.assertLess(expected, 0.1)


if __name__ == "__main__":
    unittest.main()
