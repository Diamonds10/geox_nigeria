"""Calculate transparent Chapter 2 kiln heat and carrier demand tables."""

from __future__ import annotations

import csv
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
BASIS_PATH = ROOT / "parameters" / "NG" / "cement" / "chapter2_demand_basis.csv"
OUTPUT_PATH = ROOT / "results" / "chapter2" / "cement_demand_baseline.csv"
SENSITIVITY_PATH = ROOT / "results" / "chapter2" / "cement_demand_sensitivity.csv"
SUBSTITUTION_LEVELS = (30, 60, 100)
KG_H2_PER_KG_NH3 = (3 * 2.016) / (2 * 17.031)
CENTRAL_NH3_TO_H2_RECOVERY = 0.90


def load_basis() -> list[dict]:
    with BASIS_PATH.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def calculate() -> list[dict]:
    output = []
    for source in load_basis():
        capacity = float(source["cement_capacity_t_per_year"])
        utilisation = float(source["capacity_utilisation_proxy"])
        clinker_ratio = float(source["clinker_to_cement_ratio"])
        specific_heat = float(source["specific_kiln_heat_gj_per_t_clinker"])
        h2_lhv = float(source["h2_lhv_gj_per_kg"])
        h2_hhv = float(source["h2_hhv_gj_per_kg"])

        for production_basis, cement_output in (
            ("nameplate", capacity),
            ("observed_output_proxy", capacity * utilisation),
        ):
            clinker = cement_output * clinker_ratio
            kiln_heat = clinker * specific_heat
            for substitution in SUBSTITUTION_LEVELS:
                substituted_heat = kiln_heat * substitution / 100
                h2_demand = substituted_heat / h2_lhv
                stoichiometric_nh3 = h2_demand / KG_H2_PER_KG_NH3
                recovery_adjusted_nh3 = (
                    stoichiometric_nh3 / CENTRAL_NH3_TO_H2_RECOVERY
                )
                output.append(
                    {
                        "plant": source["plant"],
                        "company": source["company"],
                        "model_year": source["model_year"],
                        "production_basis": production_basis,
                        "substitution_pct": substitution,
                        "cement_output_t_per_year": round(cement_output),
                        "clinker_output_t_per_year": round(clinker),
                        "kiln_heat_gj_per_year": round(kiln_heat),
                        "substituted_heat_gj_per_year": round(substituted_heat),
                        "h2_demand_kg_per_year": round(h2_demand),
                        "stoichiometric_nh3_equivalent_kg_per_year": round(
                            stoichiometric_nh3
                        ),
                        "recovery_adjusted_nh3_feed_kg_per_year": round(
                            recovery_adjusted_nh3
                        ),
                        "nh3_to_h2_recovery": CENTRAL_NH3_TO_H2_RECOVERY,
                        "clinker_to_cement_ratio": clinker_ratio,
                        "specific_kiln_heat_gj_per_t_clinker": specific_heat,
                        "h2_lhv_gj_per_kg": h2_lhv,
                        "h2_hhv_gj_per_kg": h2_hhv,
                        "thermal_accounting_basis": source["thermal_accounting_basis"],
                        "capacity_utilisation_proxy": utilisation,
                        "basis_status": source["basis_status"],
                    }
                )
    return output


def calculate_sensitivity() -> list[dict]:
    output = []
    for source in load_basis():
        capacity = float(source["cement_capacity_t_per_year"])
        utilisation = float(source["capacity_utilisation_proxy"])
        h2_lhv = float(source["h2_lhv_gj_per_kg"])
        central_ratio = float(source["clinker_to_cement_ratio"])
        central_heat = float(source["specific_kiln_heat_gj_per_t_clinker"])
        low_ratio = float(source["clinker_ratio_low"])
        high_ratio = float(source["clinker_ratio_high"])
        low_heat = float(source["specific_kiln_heat_low"])
        high_heat = float(source["specific_kiln_heat_high"])
        parameter_cases = {
            "joint_low": (low_ratio, low_heat, "deterministic_joint_bound"),
            "clinker_low": (low_ratio, central_heat, "one_at_a_time"),
            "heat_low": (central_ratio, low_heat, "one_at_a_time"),
            "central": (central_ratio, central_heat, "central"),
            "heat_high": (central_ratio, high_heat, "one_at_a_time"),
            "clinker_high": (high_ratio, central_heat, "one_at_a_time"),
            "joint_high": (high_ratio, high_heat, "deterministic_joint_bound"),
        }
        for production_basis, cement_output in (
            ("nameplate", capacity),
            ("observed_output_proxy", capacity * utilisation),
        ):
            central_h2_per_unit_share = (
                cement_output * central_ratio * central_heat / h2_lhv
            )
            for parameter_case, (
                clinker_ratio,
                specific_heat,
                uncertainty_type,
            ) in parameter_cases.items():
                clinker = cement_output * clinker_ratio
                kiln_heat = clinker * specific_heat
                h2_per_unit_share = kiln_heat / h2_lhv
                change_pct = (
                    h2_per_unit_share / central_h2_per_unit_share - 1
                ) * 100
                for substitution in SUBSTITUTION_LEVELS:
                    substituted_heat = kiln_heat * substitution / 100
                    h2_demand = substituted_heat / h2_lhv
                    output.append(
                        {
                            "plant": source["plant"],
                            "production_basis": production_basis,
                            "parameter_case": parameter_case,
                            "uncertainty_type": uncertainty_type,
                            "substitution_pct": substitution,
                            "cement_output_t_per_year": round(cement_output),
                            "clinker_output_t_per_year": round(clinker),
                            "kiln_heat_gj_per_year": round(kiln_heat),
                            "clinker_to_cement_ratio": clinker_ratio,
                            "specific_kiln_heat_gj_per_t_clinker": specific_heat,
                            "demand_change_vs_central_pct": round(change_pct, 6),
                            "h2_lhv_gj_per_kg": h2_lhv,
                            "thermal_accounting_basis": source["thermal_accounting_basis"],
                            "h2_demand_kg_per_year": round(h2_demand),
                            "stoichiometric_nh3_equivalent_kg_per_year": round(
                                h2_demand / KG_H2_PER_KG_NH3
                            ),
                            "recovery_adjusted_nh3_feed_kg_per_year": round(
                                h2_demand
                                / (
                                    KG_H2_PER_KG_NH3
                                    * CENTRAL_NH3_TO_H2_RECOVERY
                                )
                            ),
                            "nh3_to_h2_recovery": CENTRAL_NH3_TO_H2_RECOVERY,
                        }
                    )
    return output


def main() -> None:
    rows = calculate()
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    sensitivity_rows = calculate_sensitivity()
    with SENSITIVITY_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(sensitivity_rows[0]))
        writer.writeheader()
        writer.writerows(sensitivity_rows)
    print(f"Wrote {len(rows)} rows to {OUTPUT_PATH.relative_to(ROOT)}")
    print(
        f"Wrote {len(sensitivity_rows)} rows to "
        f"{SENSITIVITY_PATH.relative_to(ROOT)}"
    )


if __name__ == "__main__":
    main()
