"""Build Chapter 2 fuel counterfactuals and back-of-envelope checks."""

from __future__ import annotations

import csv
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
FUEL_PATH = ROOT / "parameters" / "NG" / "cement" / "fuel_counterfactuals.csv"
DEMAND_PATH = ROOT / "results" / "chapter2" / "cement_demand_baseline.csv"
COUNTERFACTUAL_OUTPUT = ROOT / "results" / "chapter2" / "fuel_counterfactual_summary.csv"
BOTE_OUTPUT = ROOT / "results" / "chapter2" / "back_of_envelope_checks.csv"
ABATEMENT_OUTPUT = ROOT / "results" / "chapter2" / "combustion_abatement_baseline.csv"

H2_LHV_GJ_PER_KG = 0.120
CALCINATION_TCO2_PER_T_CLINKER = 0.52
ILLUSTRATIVE_H2_COSTS_EUR_PER_KG = (4.0, 6.0, 8.0)


def read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def summarise_counterfactuals() -> list[dict]:
    grouped: dict[str, list[dict]] = {}
    for row in read_csv(FUEL_PATH):
        grouped.setdefault(row["counterfactual"], []).append(row)

    output = []
    for name, rows in grouped.items():
        share_sum = sum(float(row["thermal_share"]) for row in rows)
        output.append(
            {
                "counterfactual": name,
                "thermal_share_sum": round(share_sum, 6),
                "weighted_price_low_eur_per_gj_lhv": round(
                    sum(
                        float(row["thermal_share"])
                        * float(row["price_low_eur_per_gj_lhv"])
                        for row in rows
                    )
                    / share_sum,
                    6,
                ),
                "weighted_price_central_eur_per_gj_lhv": round(
                    sum(
                        float(row["thermal_share"])
                        * float(row["price_central_eur_per_gj_lhv"])
                        for row in rows
                    )
                    / share_sum,
                    6,
                ),
                "weighted_price_high_eur_per_gj_lhv": round(
                    sum(
                        float(row["thermal_share"])
                        * float(row["price_high_eur_per_gj_lhv"])
                        for row in rows
                    )
                    / share_sum,
                    6,
                ),
                "weighted_combustion_ef_tco2_per_gj_lhv": round(
                    sum(
                        float(row["thermal_share"])
                        * float(row["combustion_ef_tco2_per_gj_lhv"])
                        for row in rows
                    )
                    / share_sum,
                    6,
                ),
                "scope_note": "combustion CO2 only; upstream lifecycle emissions excluded",
            }
        )
    return output


def build_bote(counterfactuals: list[dict]) -> list[dict]:
    lookup = {row["counterfactual"]: row for row in counterfactuals}
    rows = []
    for counterfactual in ("petcoke_benchmark", "dangote_2023_proxy"):
        fuel = lookup[counterfactual]
        fuel_price = float(fuel["weighted_price_central_eur_per_gj_lhv"])
        fuel_ef = float(fuel["weighted_combustion_ef_tco2_per_gj_lhv"])
        for h2_kg, example in ((10.0, "10_kg_H2"),):
            displaced_heat = h2_kg * H2_LHV_GJ_PER_KG
            avoided = displaced_heat * fuel_ef
            displaced_cost = displaced_heat * fuel_price
            for h2_price in ILLUSTRATIVE_H2_COSTS_EUR_PER_KG:
                h2_cost = h2_kg * h2_price
                rows.append(
                    {
                        "example": example,
                        "counterfactual": counterfactual,
                        "h2_price_eur_per_kg": h2_price,
                        "h2_mass_kg": h2_kg,
                        "displaced_heat_gj_lhv": round(displaced_heat, 6),
                        "combustion_co2_avoided_t": round(avoided, 6),
                        "h2_cost_eur": round(h2_cost, 6),
                        "displaced_fuel_cost_eur": round(displaced_cost, 6),
                        "incremental_cost_eur": round(h2_cost - displaced_cost, 6),
                        "mac_eur_per_tco2": round(
                            (h2_cost - displaced_cost) / avoided, 3
                        ),
                        "remaining_calcination_tco2": "not_applicable",
                    }
                )

    # One-tonne-clinker check uses Dangote's 2023 company SHC proxy.
    clinker_heat = 3.428
    substitution = 0.30
    displaced_heat = clinker_heat * substitution
    h2_kg = displaced_heat / H2_LHV_GJ_PER_KG
    for counterfactual in ("petcoke_benchmark", "dangote_2023_proxy"):
        fuel = lookup[counterfactual]
        fuel_price = float(fuel["weighted_price_central_eur_per_gj_lhv"])
        fuel_ef = float(fuel["weighted_combustion_ef_tco2_per_gj_lhv"])
        avoided = displaced_heat * fuel_ef
        displaced_cost = displaced_heat * fuel_price
        for h2_price in ILLUSTRATIVE_H2_COSTS_EUR_PER_KG:
            h2_cost = h2_kg * h2_price
            rows.append(
                {
                    "example": "1_t_clinker_30pct",
                    "counterfactual": counterfactual,
                    "h2_price_eur_per_kg": h2_price,
                    "h2_mass_kg": round(h2_kg, 6),
                    "displaced_heat_gj_lhv": round(displaced_heat, 6),
                    "combustion_co2_avoided_t": round(avoided, 6),
                    "h2_cost_eur": round(h2_cost, 6),
                    "displaced_fuel_cost_eur": round(displaced_cost, 6),
                    "incremental_cost_eur": round(h2_cost - displaced_cost, 6),
                    "mac_eur_per_tco2": round(
                        (h2_cost - displaced_cost) / avoided, 3
                    ),
                    "remaining_calcination_tco2": CALCINATION_TCO2_PER_T_CLINKER,
                }
            )
    return rows


def build_abatement(counterfactuals: list[dict]) -> list[dict]:
    output = []
    for demand in read_csv(DEMAND_PATH):
        displaced_heat = float(demand["substituted_heat_gj_per_year"])
        clinker = float(demand["clinker_output_t_per_year"])
        for fuel in counterfactuals:
            if (
                fuel["counterfactual"] == "dangote_2023_proxy"
                and demand["company"] != "Dangote Cement"
            ):
                continue
            emission_factor = float(
                fuel["weighted_combustion_ef_tco2_per_gj_lhv"]
            )
            output.append(
                {
                    "plant": demand["plant"],
                    "production_basis": demand["production_basis"],
                    "substitution_pct": demand["substitution_pct"],
                    "counterfactual": fuel["counterfactual"],
                    "displaced_heat_gj_per_year_lhv": round(displaced_heat),
                    "combustion_co2_avoided_t_per_year": round(
                        displaced_heat * emission_factor
                    ),
                    "remaining_calcination_co2_t_per_year_default": round(
                        clinker * CALCINATION_TCO2_PER_T_CLINKER
                    ),
                    "scope_note": (
                        "fuel-combustion abatement only; calcination shown separately"
                    ),
                }
            )
    return output


def write(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    counterfactuals = summarise_counterfactuals()
    write(COUNTERFACTUAL_OUTPUT, counterfactuals)
    write(BOTE_OUTPUT, build_bote(counterfactuals))
    write(ABATEMENT_OUTPUT, build_abatement(counterfactuals))
    print(f"Wrote {COUNTERFACTUAL_OUTPUT.relative_to(ROOT)}")
    print(f"Wrote {BOTE_OUTPUT.relative_to(ROOT)}")
    print(f"Wrote {ABATEMENT_OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
