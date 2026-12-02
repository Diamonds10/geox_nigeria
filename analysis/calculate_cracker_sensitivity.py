"""Calculate transparent ammonia-reconversion cost and mass sensitivities."""

from __future__ import annotations

import csv
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DEMAND_PATH = ROOT / "results" / "chapter2" / "cement_demand_baseline.csv"
SCENARIO_PATH = ROOT / "parameters" / "NG" / "ammonia" / "cracker_scenarios.csv"
OUTPUT_PATH = ROOT / "results" / "chapter2" / "cracker_sensitivity.csv"

# IRENA (2022) quotes cracker CAPEX in USD/kW H2 on a lower-heating-value basis
# (report-wide LHV convention; e.g. 1,400 t/d NH3 ~ 0.3 GW H2 only holds on LHV).
# Converting with HHV (39.4 kWh/kg) overstated plant kW and CAPEX by ~18%.
H2_LHV_KWH_PER_KG = 33.33
STOICHIOMETRIC_H2_MASS_FRACTION_IN_NH3 = (3 * 2.016) / (2 * 17.031)
FINANCE_RATES = {"S1": 0.163, "S2": 0.094, "S3": 0.133, "S4": 0.064}


def crf(rate: float, lifetime: float) -> float:
    return rate * (1 + rate) ** lifetime / ((1 + rate) ** lifetime - 1)


def read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def main() -> None:
    demand_rows = [
        row for row in read_csv(DEMAND_PATH) if row["production_basis"] == "nameplate"
    ]
    scenarios = read_csv(SCENARIO_PATH)
    output = []

    for demand in demand_rows:
        useful_h2_kg_per_year = float(demand["h2_demand_kg_per_year"])
        for scenario in scenarios:
            availability = float(scenario["availability"])
            recovery = float(scenario["recoverable_fraction_of_stoichiometric_h2"])
            handling_loss = float(scenario["upstream_handling_loss_fraction"])
            if not 0 <= handling_loss < 1:
                raise ValueError(
                    f"Invalid upstream handling loss for {scenario['case']}: "
                    f"{handling_loss}"
                )
            required_nh3 = useful_h2_kg_per_year / (
                STOICHIOMETRIC_H2_MASS_FRACTION_IN_NH3
                * recovery
                * (1 - handling_loss)
            )
            nameplate_h2_kg_per_day = useful_h2_kg_per_year / (365 * availability)
            actual_kw_h2 = nameplate_h2_kg_per_day * H2_LHV_KWH_PER_KG / 24

            reference_kg_per_day = (
                float(scenario["reference_capacity_t_h2_per_day"]) * 1000
            )
            reference_kw_h2 = reference_kg_per_day * H2_LHV_KWH_PER_KG / 24
            reference_capex_usd = (
                float(scenario["capex_usd_per_kw_h2"]) * reference_kw_h2
            )
            scale_exponent = float(scenario["scaling_exponent"])
            capex_eur = (
                reference_capex_usd
                * (actual_kw_h2 / reference_kw_h2) ** scale_exponent
                * float(scenario["eur_per_usd"])
            )

            heat_cost = (
                float(scenario["heat_kwh_per_kg_useful_h2"])
                * float(scenario["heat_cost_eur_per_kwh"])
            )
            electricity_cost = (
                float(
                    scenario["separation_electricity_kwh_per_kg_useful_h2"]
                )
                * float(scenario["electricity_cost_eur_per_kwh"])
            )
            for finance, rate in FINANCE_RATES.items():
                annual_capital = capex_eur * crf(
                    rate, float(scenario["lifetime_years"])
                )
                annual_fixed_opex = capex_eur * float(
                    scenario["fixed_opex_fraction_of_capex"]
                )
                capex_opex_per_kg = (
                    annual_capital + annual_fixed_opex
                ) / useful_h2_kg_per_year
                conversion_cost = capex_opex_per_kg + heat_cost + electricity_cost

                output.append(
                    {
                        "plant": demand["plant"],
                        "substitution_pct": demand["substitution_pct"],
                        "finance_scenario": finance,
                        "cracker_case": scenario["case"],
                        "product_boundary": scenario["product_boundary"],
                        "useful_h2_kg_per_year": round(useful_h2_kg_per_year),
                        "required_nh3_kg_per_year": round(required_nh3),
                        "nameplate_cracker_h2_kg_per_day": round(
                            nameplate_h2_kg_per_day, 3
                        ),
                        "cracker_capex_eur": round(capex_eur, 2),
                        "capital_and_fixed_opex_eur_per_kg_h2": round(
                            capex_opex_per_kg, 6
                        ),
                        "heat_eur_per_kg_h2": round(heat_cost, 6),
                        "separation_electricity_eur_per_kg_h2": round(
                            electricity_cost, 6
                        ),
                        "total_reconversion_eur_per_kg_useful_h2": round(
                            conversion_cost, 6
                        ),
                        "recoverable_fraction_of_stoichiometric_h2": recovery,
                        "upstream_handling_loss_fraction": handling_loss,
                        "output_pressure_bar": float(
                            scenario["output_pressure_bar"]
                        ),
                        "availability": availability,
                        "receiving_storage_cost_status": scenario[
                            "receiving_storage_cost_status"
                        ],
                        "final_h2_buffer_cost_status": scenario[
                            "final_h2_buffer_cost_status"
                        ],
                        "purity_and_use_note": scenario["purity_and_use_note"],
                        "evidence_status": scenario["evidence_status"],
                    }
                )

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(output[0]))
        writer.writeheader()
        writer.writerows(output)
    print(f"Wrote {len(output)} rows to {OUTPUT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
