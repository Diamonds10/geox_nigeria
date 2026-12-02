"""Regression tests for Chapter 2 mass and finance accounting."""

from __future__ import annotations

import math
import csv
import sys
import unittest
from pathlib import Path

import openpyxl
import geopandas as gpd
import pypsa
from shapely.geometry import Point


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "main"))
sys.path.insert(0, str(ROOT / "analysis"))

from functions import (  # noqa: E402
    CRF,
    STOICHIOMETRIC_H2_MASS_FRACTION_IN_NH3,
    calculate_nh3_pipeline_costs,
    calculate_trucking_costs,
    direct_h2_trucking_cost,
    hydrogen_mass_from_ammonia,
    h2_conversion_stand,
)
from merge_chapter2_plant_batches import merge_batches  # noqa: E402
from network import Network  # noqa: E402
from plant_optimization import _is_infeasible_solve  # noqa: E402
from build_cement_demand_baseline import (  # noqa: E402
    CENTRAL_NH3_TO_H2_RECOVERY,
    KG_H2_PER_KG_NH3,
    calculate_sensitivity,
)
from build_chapter2_comparable_results import (  # noqa: E402
    commodity_cost_breakdown,
)
from build_chapter2_scale_spatial_results import (  # noqa: E402
    result_path as scale_result_path,
    transport_mode as scale_transport_mode,
)
from build_chapter2_water_sensitivity import (  # noqa: E402
    COMMODITY_WATER_L_PER_KG,
    nh3_mass_ratio as water_nh3_mass_ratio,
)


class Chapter2AccountingTests(unittest.TestCase):
    def test_validated_mac_reconciles_from_common_lhv_boundary(self) -> None:
        path = ROOT / "results" / "chapter2" / "validated_mac_results.csv"
        with path.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        row = next(
            row
            for row in rows
            if row["delivery_case"] == "h2_25bar"
            and row["substitution_pct"] == "30"
            and row["plant"] == "Obajana Cement"
            and row["counterfactual"] == "petcoke_benchmark"
            and row["fuel_price_case"] == "central"
        )
        delivered = float(row["delivered_eur_per_kg_useful_h2"])
        fuel_price = float(row["displaced_fuel_price_eur_per_gj_lhv"])
        emission_factor = float(row["combustion_ef_tco2_per_gj_lhv"])
        expected = (delivered / 0.120 - fuel_price) / emission_factor
        self.assertTrue(
            math.isclose(
                float(row["mac_eur_per_tco2_combustion"]),
                expected,
                abs_tol=1e-9,
            )
        )
        self.assertNotIn("h2_500bar", row["pathway_source_file"])

    def test_validated_mac_does_not_support_legacy_ammonia_saving_claim(self) -> None:
        """The legacy ~34% NH3 saving is not reproduced on a common boundary.

        With Nigeria pipeline CAPEX, BUA 2023 demand, LHV-based cracker CAPEX
        and explicit receiving-terminal cost, NH3-mediated H2 has a portfolio
        MAC about 10.6% below direct H2 (S2, 30%, petcoke at EUR 3.9/GJ), far from the legacy
        34% saving. The pre-correction
        value (+9.95%) is archived in results/chapter2/superseded_pre_pipeline_fix/.
        """
        path = ROOT / "results" / "chapter2" / "validated_mac_summary.csv"
        with path.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        selected = {
            row["delivery_case"]: float(
                row["portfolio_mac_central_eur_per_tco2"]
            )
            for row in rows
            if row["substitution_pct"] == "30"
            and row["counterfactual"] == "petcoke_benchmark"
        }
        relative = selected["nh3_carrier"] / selected["h2_25bar"] - 1
        self.assertGreater(relative, -0.20)
        self.assertTrue(math.isclose(relative, -0.1057, abs_tol=0.001))

    def test_combustion_abatement_summary_uses_lhv_and_activity_bases(self) -> None:
        path = ROOT / "results" / "chapter2" / "combustion_abatement_summary.csv"
        with path.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        values = {
            (row["production_basis"], int(row["substitution_pct"])): float(
                row["combustion_co2_avoided_mt_per_year"]
            )
            for row in rows
            if row["counterfactual"] == "petcoke_benchmark"
        }
        # BUA 2023 data (clinker 0.906, 3.206 GJ/t) raised Obu and Kalambaina
        # demand by 3.74%; pre-BUA values were 9.895658 and 5.043060.
        self.assertTrue(math.isclose(values[("nameplate", 100)], 10.007880, abs_tol=1e-6))
        self.assertTrue(
            math.isclose(
                values[("observed_output_proxy", 100)], 5.111740, abs_tol=1e-6
            )
        )
        self.assertTrue(
            math.isclose(
                values[("nameplate", 60)], 2 * values[("nameplate", 30)], abs_tol=2e-6
            )
        )

    def test_water_intensity_uses_common_useful_h2_boundary(self) -> None:
        direct = COMMODITY_WATER_L_PER_KG["h2_25bar"]
        ammonia = (
            COMMODITY_WATER_L_PER_KG["nh3_carrier"]
            * water_nh3_mass_ratio()
        )
        self.assertTrue(math.isclose(direct, 21.0, abs_tol=1e-12))
        self.assertTrue(math.isclose(ammonia, 23.2599, abs_tol=1e-3))

    def test_water_sensitivity_retains_coastal_infeasibility(self) -> None:
        path = ROOT / "results" / "chapter2" / "water_source_sensitivity.csv"
        with path.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        selected = [
            row
            for row in rows
            if row["delivery_case"] == "h2_25bar"
            and row["substitution_pct"] == "100"
            and row["water_source_scenario"]
            == "coastal_desalination_50km"
        ]
        self.assertEqual(len(selected), 4)
        infeasible = {
            row["plant"]
            for row in selected
            if row["scenario_status"] == "no_feasible_hexagon"
        }
        self.assertEqual(infeasible, {"Obajana Cement", "Ibese Cement"})

    def test_scale_analysis_uses_only_revised_core_result_paths(self) -> None:
        path = scale_result_path("h2_25bar", 100)
        self.assertIn("nature_2023_eur/h2_25bar/S2/100pct", str(path))
        self.assertNotIn("h2_500bar", str(path))

    def test_scale_transport_mode_handles_missing_pipeline_cost(self) -> None:
        plant = "Test Cement"
        row = {
            f"{plant} trucking total cost": 7.0,
            f"{plant} pipeline total cost": float("nan"),
        }
        self.assertEqual(scale_transport_mode(row, plant), "trucking")

    def test_infeasible_solver_status_is_classified_explicitly(self) -> None:
        self.assertTrue(_is_infeasible_solve(("warning", "infeasible")))
        self.assertTrue(
            _is_infeasible_solve(("warning", "infeasibleOrUnbounded"))
        )
        self.assertTrue(_is_infeasible_solve(("warning", "unbounded")))
        self.assertFalse(_is_infeasible_solve(("ok", "optimal")))

    def test_network_removes_unconfigured_resource_generators_only(self) -> None:
        pypsa_network = pypsa.Network()
        pypsa_network.add("Bus", "Power")
        for name in ("Solar", "Wind", "Hydro", "Geothermal", "RampDummy"):
            pypsa_network.add("Generator", name, bus="Power")

        network = Network(
            "hydrogen",
            {"solar": [None, 1], "wind": [None, 1]},
            n=pypsa_network,
        )
        network._remove_unconfigured_resource_generators()

        self.assertEqual(
            set(network.n.generators.index),
            {"Solar", "Wind", "RampDummy"},
        )

    def test_ammonia_hydrogen_mass_fraction(self) -> None:
        expected = (3 * 2.016) / (2 * 17.031)
        self.assertTrue(
            math.isclose(
                STOICHIOMETRIC_H2_MASS_FRACTION_IN_NH3,
                expected,
                rel_tol=0,
                abs_tol=1e-12,
            )
        )
        self.assertTrue(
            math.isclose(
                hydrogen_mass_from_ammonia(1_000),
                177.558570,
                rel_tol=0,
                abs_tol=1e-6,
            )
        )

    def test_s2_twenty_year_crf(self) -> None:
        self.assertTrue(
            math.isclose(CRF(0.094, 20), 0.1126863703, abs_tol=1e-10)
        )

    def test_audited_demand_uses_lhv_and_scales_exactly(self) -> None:
        path = ROOT / "results" / "chapter2" / "cement_demand_baseline.csv"
        with path.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        obajana = {
            int(row["substitution_pct"]): int(row["h2_demand_kg_per_year"])
            for row in rows
            if row["plant"] == "Obajana Cement"
            and row["production_basis"] == "nameplate"
        }
        self.assertEqual(obajana[30], 101_661_625)
        self.assertEqual(obajana[60], 2 * obajana[30])
        self.assertTrue(math.isclose(obajana[100], obajana[30] / 0.30, abs_tol=1))

    def test_cement_demand_sensitivity_is_factorised_and_complete(self) -> None:
        rows = calculate_sensitivity()
        self.assertEqual(len(rows), 4 * 2 * 7 * 3)
        cases = {row["parameter_case"] for row in rows}
        self.assertEqual(
            cases,
            {
                "joint_low",
                "clinker_low",
                "heat_low",
                "central",
                "heat_high",
                "clinker_high",
                "joint_high",
            },
        )
        selected = {
            row["parameter_case"]: row
            for row in rows
            if row["plant"] == "Obajana Cement"
            and row["production_basis"] == "nameplate"
            and row["substitution_pct"] == 30
        }
        self.assertEqual(selected["central"]["h2_demand_kg_per_year"], 101_661_625)
        self.assertTrue(
            math.isclose(
                selected["clinker_low"]["demand_change_vs_central_pct"],
                (0.70 / 0.73 - 1) * 100,
                abs_tol=1e-6,
            )
        )
        self.assertTrue(
            math.isclose(
                selected["heat_high"]["demand_change_vs_central_pct"],
                (3.8 / 3.428 - 1) * 100,
                abs_tol=1e-6,
            )
        )
        observed = next(
            row
            for row in rows
            if row["plant"] == "Obajana Cement"
            and row["production_basis"] == "observed_output_proxy"
            and row["parameter_case"] == "central"
            and row["substitution_pct"] == 30
        )
        self.assertEqual(
            observed["h2_demand_kg_per_year"],
            round(101_661_625 * 0.46502),
        )
        self.assertEqual(
            selected["central"]["recovery_adjusted_nh3_feed_kg_per_year"],
            round(
                101_661_625
                / (KG_H2_PER_KG_NH3 * CENTRAL_NH3_TO_H2_RECOVERY)
            ),
        )
        self.assertGreater(
            selected["central"]["recovery_adjusted_nh3_feed_kg_per_year"],
            selected["central"]["stoichiometric_nh3_equivalent_kg_per_year"],
        )

    def test_dangote_proxy_fuel_shares_sum_to_one(self) -> None:
        path = ROOT / "parameters" / "NG" / "cement" / "fuel_counterfactuals.csv"
        with path.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        share = sum(
            float(row["thermal_share"])
            for row in rows
            if row["counterfactual"] == "dangote_2023_proxy"
        )
        self.assertTrue(math.isclose(share, 1.0, abs_tol=1e-9))

    def test_chapter2_compression_workbook_is_corrected(self) -> None:
        path = (
            ROOT
            / "parameters"
            / "NG"
            / "hydrogen"
            / "conversion_parameters_chapter2.xlsx"
        )
        sheet = openpyxl.load_workbook(path, data_only=True)["500 bar"]
        value = next(
            float(sheet.cell(row=row, column=2).value)
            for row in range(1, sheet.max_row + 1)
            if sheet.cell(row=row, column=1).value == "Heat capacity"
        )
        self.assertTrue(math.isclose(value, 0.0039444, abs_tol=1e-12))

    def test_nature_technology_case_matches_published_model_values(self) -> None:
        base = ROOT / "parameters" / "chapter2" / "nature_2023_eur"
        for pathway in ("hydrogen", "ammonia"):
            with (base / pathway / "generators.csv").open(
                newline="", encoding="utf-8"
            ) as handle:
                generators = {row["name"]: row for row in csv.DictReader(handle)}
            self.assertEqual(float(generators["Solar"]["capital_cost"]), 1_415_544)
            self.assertEqual(float(generators["Wind"]["capital_cost"]), 1_529_568)

            with (base / pathway / "links.csv").open(
                newline="", encoding="utf-8"
            ) as handle:
                links = {row["name"]: row for row in csv.DictReader(handle)}
            self.assertEqual(float(links["Electrolysis"]["capital_cost"]), 382_084)
            self.assertEqual(float(links["Electrolysis"]["efficiency"]), 0.74)

    def test_conversion_workbook_contains_no_formula_or_missing_cost_inputs(self) -> None:
        path = (
            ROOT
            / "parameters"
            / "NG"
            / "hydrogen"
            / "conversion_parameters_chapter2.xlsx"
        )
        workbook = openpyxl.load_workbook(path, data_only=False)
        for sheet in workbook.worksheets:
            for row in sheet.iter_rows(min_row=2, min_col=2, max_col=2):
                value = row[0].value
                self.assertIsNotNone(value, f"Missing value in {sheet.title}!{row[0].coordinate}")
                self.assertFalse(
                    isinstance(value, str) and value.startswith("="),
                    f"Formula remains in {sheet.title}!{row[0].coordinate}",
                )

    def test_25bar_sensitivity_preserves_demand_and_changes_only_state(self) -> None:
        for substitution in (30, 60, 100):
            base = openpyxl.load_workbook(
                ROOT
                / "parameters"
                / "NG"
                / "hydrogen"
                / f"demand_parameters_{substitution}pct.xlsx",
                data_only=True,
            )["Demand centers"]
            sensitivity = openpyxl.load_workbook(
                ROOT
                / "parameters"
                / "NG"
                / "hydrogen"
                / f"demand_parameters_{substitution}pct_25bar.xlsx",
                data_only=True,
            )["Demand centers"]
            for row in range(2, base.max_row + 1):
                self.assertEqual(base.cell(row, 4).value, sensitivity.cell(row, 4).value)
                self.assertEqual(sensitivity.cell(row, 5).value, "25 bar")

    def test_core_ammonia_demand_includes_pure_h2_recovery(self) -> None:
        h2_sheet = openpyxl.load_workbook(
            ROOT
            / "parameters"
            / "NG"
            / "hydrogen"
            / "demand_parameters_30pct.xlsx",
            data_only=True,
        )["Demand centers"]
        nh3_sheet = openpyxl.load_workbook(
            ROOT
            / "parameters"
            / "NG"
            / "ammonia"
            / "demand_parameters_30pct.xlsx",
            data_only=True,
        )["Demand centers"]
        stoichiometric_fraction = (3 * 2.016) / (2 * 17.031)
        for row in range(2, h2_sheet.max_row + 1):
            expected = round(
                h2_sheet.cell(row, 4).value / (stoichiometric_fraction * 0.90)
            )
            self.assertEqual(nh3_sheet.cell(row, 4).value, expected)

    def test_comparable_cost_components_reconcile_selected_pipeline(self) -> None:
        plant = "Test Cement"
        properties = {
            f"{plant} production cost": 5.0,
            "Lowest water cost": 0.1,
            f"{plant} trucking total cost": 6.2,
            f"{plant} pipeline total cost": 5.5,
            f"{plant} pipeline transport and conversion costs": 0.4,
            f"{plant} trucking transport and conversion costs": 1.0,
            f"{plant} road construction costs": 0.1,
        }
        components = commodity_cost_breakdown(properties, plant)
        self.assertEqual(components["road_access"], 0.0)
        self.assertTrue(math.isclose(sum(components.values()), 5.5, abs_tol=1e-12))

    def test_cracker_sensitivity_exposes_recovery_and_handling_losses(self) -> None:
        path = ROOT / "results" / "chapter2" / "cracker_sensitivity.csv"
        with path.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        selected = {
            row["cracker_case"]: row
            for row in rows
            if row["plant"] == "Obajana Cement"
            and row["substitution_pct"] == "30"
            and row["finance_scenario"] == "S2"
        }
        useful_h2 = float(selected["PURE_CENTRAL"]["useful_h2_kg_per_year"])
        central_expected = round(useful_h2 / (KG_H2_PER_KG_NH3 * 0.90))
        conservative_expected = round(
            useful_h2 / (KG_H2_PER_KG_NH3 * 0.85 * (1 - 0.005))
        )
        self.assertEqual(
            int(selected["PURE_CENTRAL"]["required_nh3_kg_per_year"]),
            central_expected,
        )
        self.assertEqual(
            int(selected["PURE_CONSERVATIVE"]["required_nh3_kg_per_year"]),
            conservative_expected,
        )
        self.assertEqual(
            float(selected["PURE_CENTRAL"]["output_pressure_bar"]), 20.0
        )

    def test_direct_h2_trucking_does_not_select_an_alternative_carrier(self) -> None:
        quantity = 100_000_000
        distance = 250
        interest = 0.094
        conversion = (
            ROOT
            / "parameters"
            / "NG"
            / "hydrogen"
            / "conversion_parameters_chapter2.xlsx"
        )
        transport = (
            ROOT / "parameters" / "NG" / "hydrogen" / "transport_parameters.xlsx"
        )
        expected = (
            h2_conversion_stand(
                "500 bar", quantity, 0.13, 0.02, interest, conversion, "euros"
            )[2]
            + calculate_trucking_costs(
                "500 bar", distance, quantity, interest, transport, "euros"
            )
        ) / quantity
        actual = direct_h2_trucking_cost(
            "500 bar",
            quantity,
            distance,
            0.13,
            0.02,
            interest,
            conversion,
            transport,
            "euros",
        )
        self.assertTrue(math.isclose(actual, expected, abs_tol=1e-12))

    def test_ammonia_pipeline_electricity_uses_kg_not_tonnes(self) -> None:
        pipeline = (
            ROOT / "parameters" / "NG" / "ammonia" / "pipeline_parameters.xlsx"
        )
        distance = 100
        quantity = 500_000_000
        electricity_price = 0.13
        without_energy = calculate_nh3_pipeline_costs(
            distance, quantity, 0, pipeline, 0.094, "euros"
        )[0]
        with_energy = calculate_nh3_pipeline_costs(
            distance, quantity, electricity_price, pipeline, 0.094, "euros"
        )[0]
        workbook = openpyxl.load_workbook(pipeline, data_only=True)["All"]
        coefficient = next(
            float(workbook.cell(row=row, column=2).value)
            for row in range(1, workbook.max_row + 1)
            if workbook.cell(row=row, column=1).value
            == "Electricity demand (kWh/kg*km)"
        )
        expected_increment = coefficient * distance * electricity_price
        self.assertTrue(
            math.isclose(
                with_energy - without_energy,
                expected_increment,
                rel_tol=0,
                abs_tol=1e-12,
            )
        )

    def test_core_trucking_uses_common_inputs_across_pathways(self) -> None:
        base = ROOT / "parameters" / "chapter2" / "transport_harmonised"
        hydrogen = openpyxl.load_workbook(
            base / "hydrogen_transport_parameters.xlsx", data_only=True
        )["500 bar"]
        ammonia = openpyxl.load_workbook(
            base / "ammonia_transport_parameters.xlsx", data_only=True
        )["NH3"]
        common_parameters = {
            "Average truck speed (km/h)",
            "Working hours (h/day)",
            "Diesel price (euros/L)",
            "Costs for driver (euros/h)",
            "Working days (per year)",
            "Max driving distance (km/a)",
            "Spec capex truck (euros)",
            "Spec opex truck (% of capex/a)",
            "Diesel consumption (L/100 km)",
            "Truck lifetime (a)",
        }

        def values(sheet):
            return {
                sheet.cell(row=row, column=1).value: sheet.cell(row=row, column=2).value
                for row in range(1, sheet.max_row + 1)
            }

        hydrogen_values = values(hydrogen)
        ammonia_values = values(ammonia)
        for parameter in common_parameters:
            self.assertEqual(hydrogen_values[parameter], ammonia_values[parameter])

    def test_plant_batch_merge_restores_base_order_and_coverage(self) -> None:
        base = gpd.GeoDataFrame(
            {"h3_index": ["a", "b", "c", "d"]},
            geometry=[Point(index, 0) for index in range(4)],
            crs="EPSG:4326",
        )
        solved = base.assign(value=[10, 20, 30, 40])
        batches = [solved.iloc[[1, 3]].copy(), solved.iloc[[0, 2]].copy()]
        merged = merge_batches(base, batches)
        self.assertEqual(merged["h3_index"].tolist(), ["a", "b", "c", "d"])
        self.assertEqual(merged["value"].tolist(), [10, 20, 30, 40])
        with self.assertRaises(ValueError):
            merge_batches(base, [batches[0], batches[0]])


if __name__ == "__main__":
    unittest.main()
