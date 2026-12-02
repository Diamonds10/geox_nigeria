"""Calculate levelised NH3 receiving storage and vaporisation costs.

The calculation sizes storage from annual NH3 throughput and inventory days,
scales reference terminal CAPEX, and annualises it using each finance scenario.
It does not represent a vendor design; low, central and high cases retain the
scope and evidence qualifications in the parameter register.
"""

from __future__ import annotations

import csv
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
PARAMETERS = ROOT / "parameters/NG/ammonia/receiving_terminal_scenarios.csv"
FINANCE = ROOT / "parameters/NG/hydrogen/finance_scenarios.csv"
CRACKERS = ROOT / "results/chapter2/cracker_sensitivity.csv"
OUTPUT = ROOT / "results/chapter2/nh3_receiving_terminal_sensitivity.csv"


def crf(rate: float, lifetime: float) -> float:
    return rate * (1 + rate) ** lifetime / ((1 + rate) ** lifetime - 1)


def main() -> None:
    with PARAMETERS.open(newline="", encoding="utf-8") as handle:
        cases = list(csv.DictReader(handle))
    with FINANCE.open(newline="", encoding="utf-8") as handle:
        rates = {
            row["finance_scenario"]: float(row["interest_rate"])
            for row in csv.DictReader(handle)
        }
    with CRACKERS.open(newline="", encoding="utf-8") as handle:
        demands = list(csv.DictReader(handle))

    rows = []
    for demand in demands:
        annual_nh3_kg = float(demand["required_nh3_kg_per_year"])
        annual_h2_kg = float(demand["useful_h2_kg_per_year"])
        rate = rates[demand["finance_scenario"]]
        for case in cases:
            storage_t = (
                annual_nh3_kg / 365 / 1000 * float(case["storage_days"])
            )
            scaled_capex_eur = (
                float(case["reference_capex_usd"])
                * (storage_t / float(case["reference_storage_t_nh3"]))
                ** float(case["scaling_exponent"])
                * float(case["eur_per_usd"])
                * float(case["installation_multiplier"])
            )
            annualised_capex_eur = scaled_capex_eur * crf(
                rate, float(case["lifetime_years"])
            )
            annual_opex_eur = scaled_capex_eur * float(
                case["fixed_opex_fraction_of_capex"]
            )
            annual_cost_eur = annualised_capex_eur + annual_opex_eur
            rows.append(
                {
                    "plant": demand["plant"],
                    "substitution_pct": demand["substitution_pct"],
                    "finance_scenario": demand["finance_scenario"],
                    "cracker_case": demand["cracker_case"],
                    "terminal_case": case["case"],
                    "required_nh3_kg_per_year": f"{annual_nh3_kg:.6f}",
                    "storage_capacity_t_nh3": f"{storage_t:.6f}",
                    "scaled_capex_eur": f"{scaled_capex_eur:.6f}",
                    "annualised_capex_eur": f"{annualised_capex_eur:.6f}",
                    "annual_fixed_opex_eur": f"{annual_opex_eur:.6f}",
                    "terminal_eur_per_kg_useful_h2": f"{annual_cost_eur / annual_h2_kg:.9f}",
                    "scope": case["scope"],
                    "source": case["source"],
                    "evidence_status": case["evidence_status"],
                }
            )

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} rows to {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
