"""Quantify Chapter 2 process-water demand at each plant and pathway."""

from __future__ import annotations

import csv
from pathlib import Path

import openpyxl


ROOT = Path(__file__).resolve().parent.parent
DEMAND = ROOT / "results" / "chapter2" / "cement_demand_baseline.csv"
OUTPUT = ROOT / "results" / "chapter2" / "water_demand_baseline.csv"
STOICHIOMETRIC_WATER_L_PER_KG_H2 = 9.0


def csv_rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def workbook_water_intensity(pathway: str) -> float:
    path = ROOT / "parameters" / "NG" / pathway / "technology_parameters.xlsx"
    sheet = openpyxl.load_workbook(path, data_only=True)["Water"]
    for row in sheet.iter_rows(min_row=2, values_only=True):
        if row[0] == "Water demand  (L/kg of commodity)":
            return float(row[1])
    raise KeyError(f"Water demand parameter not found in {path}")


def workbook_demands(pathway: str, substitution: int) -> dict[str, float]:
    path = (
        ROOT
        / "parameters"
        / "NG"
        / pathway
        / f"demand_parameters_{substitution}pct.xlsx"
    )
    sheet = openpyxl.load_workbook(path, data_only=True)["Demand centers"]
    values = {}
    for row in sheet.iter_rows(min_row=2, values_only=True):
        plant = str(row[0]).split(" (")[0]
        values[plant] = float(row[3])
    return values


def main() -> None:
    demand_rows = [
        row
        for row in csv_rows(DEMAND)
        if row["production_basis"] == "nameplate"
    ]
    h2_intensity = workbook_water_intensity("hydrogen")
    nh3_intensity = workbook_water_intensity("ammonia")
    output = []
    for substitution in (30, 60, 100):
        h2_model_demand = workbook_demands("hydrogen", substitution)
        nh3_model_demand = workbook_demands("ammonia", substitution)
        rows = [
            row for row in demand_rows if int(row["substitution_pct"]) == substitution
        ]
        for row in rows:
            plant = row["plant"]
            useful_h2 = float(row["h2_demand_kg_per_year"])
            stoich_m3 = useful_h2 * STOICHIOMETRIC_WATER_L_PER_KG_H2 / 1000
            h2_m3 = h2_model_demand[plant] * h2_intensity / 1000
            nh3_m3 = nh3_model_demand[plant] * nh3_intensity / 1000
            for pathway, commodity, intensity, annual_m3 in (
                ("hydrogen", "H2", h2_intensity, h2_m3),
                ("ammonia", "NH3", nh3_intensity, nh3_m3),
            ):
                output.append(
                    {
                        "plant": plant,
                        "substitution_pct": substitution,
                        "pathway": pathway,
                        "model_commodity": commodity,
                        "model_water_l_per_kg_commodity": intensity,
                        "useful_h2_kg_per_year": round(useful_h2),
                        "stoichiometric_electrolysis_water_m3_per_year": round(stoich_m3, 2),
                        "model_process_water_m3_per_year": round(annual_m3, 2),
                        "model_process_water_l_per_kg_useful_h2": round(
                            annual_m3 * 1000 / useful_h2, 4
                        ),
                        "availability_constraint_status": "not constrained",
                        "interpretation": (
                            "NH3 pathway includes extra upstream production for 90% H2 recovery"
                            if pathway == "ammonia"
                            else "21 L/kg H2 process-water assumption"
                        ),
                    }
                )

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(output[0]))
        writer.writeheader()
        writer.writerows(output)
    print(f"Wrote {len(output)} rows to {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
