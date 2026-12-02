"""Generate immutable Chapter 2 finance and audited substitution workbooks.

Existing generated files are validated and left untouched unless their
contents conflict with the declared cement-demand basis.
"""

from __future__ import annotations

import argparse
import csv
import math
import shutil
from pathlib import Path

import openpyxl


ROOT = Path(__file__).resolve().parent.parent
COUNTRY = "NG"
RATE_COLUMNS = (4, 6, 8, 10, 12, 14)
SUBSTITUTION_LEVELS = (30, 60, 100)
MW_H2 = 2.016
MW_NH3 = 17.031
KG_H2_PER_KG_NH3 = (3 * MW_H2) / (2 * MW_NH3)

FINANCE = {
    "S1": 0.163,
    "S2": 0.094,
    "S3": 0.133,
    "S4": 0.064,
}


def core_nh3_recovery() -> float:
    path = ROOT / "parameters" / COUNTRY / "ammonia" / "cracker_scenarios.csv"
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    match = [
        row for row in rows if row["case"] == "PURE_CENTRAL"
    ]
    if len(match) != 1:
        raise ValueError(f"Expected one PURE_CENTRAL cracker case in {path}")
    recovery = float(match[0]["recoverable_fraction_of_stoichiometric_h2"])
    if not 0 < recovery <= 1:
        raise ValueError(f"Invalid PURE_CENTRAL recovery: {recovery}")
    return recovery


def load_demand_basis() -> list[dict]:
    path = ROOT / "parameters" / COUNTRY / "cement" / "chapter2_demand_basis.csv"
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != 4:
        raise ValueError(f"Expected four cement plants in {path}, found {len(rows)}")
    return rows


def expected_h2_demand(row: dict, substitution: int) -> int:
    cement = float(row["cement_capacity_t_per_year"])
    clinker_ratio = float(row["clinker_to_cement_ratio"])
    kiln_heat = float(row["specific_kiln_heat_gj_per_t_clinker"])
    h2_lhv = float(row["h2_lhv_gj_per_kg"])
    return round(cement * clinker_ratio * kiln_heat * substitution / 100 / h2_lhv)


def plant_state(plant: str) -> str:
    return {
        "Obajana Cement": "Kogi",
        "Ibese Cement": "Ogun",
        "Obu Cement": "Edo",
        "Kalambaina Cement": "Sokoto",
    }[plant]


def workbook_rows(path: Path) -> list[list]:
    workbook = openpyxl.load_workbook(path, data_only=True)
    sheet = workbook["Demand centers"]
    return [
        list(row)
        for row in sheet.iter_rows(min_row=2, values_only=True)
        if row[0] is not None
    ]


def rows_match(actual: list[list], expected: list[list]) -> bool:
    if len(actual) != len(expected):
        return False
    for actual_row, expected_row in zip(actual, expected):
        if len(actual_row) < len(expected_row):
            return False
        for actual_value, expected_value in zip(actual_row, expected_row):
            if isinstance(expected_value, float):
                if not isinstance(actual_value, (int, float)) or not math.isclose(
                    float(actual_value), expected_value, rel_tol=0, abs_tol=1e-9
                ):
                    return False
            elif actual_value != expected_value:
                return False
    return True


def ensure_demand_workbook(
    pathway: str, substitution: int, basis: list[dict], replace: bool
) -> Path:
    directory = ROOT / "parameters" / COUNTRY / pathway
    output = directory / f"demand_parameters_{substitution}pct.xlsx"
    template = directory / "demand_parameters_original.xlsx"
    if not template.exists():
        raise FileNotFoundError(f"Missing demand template: {template}")

    expected = []
    nh3_recovery = core_nh3_recovery()
    for row in basis:
        h2_demand = expected_h2_demand(row, substitution)
        if pathway == "hydrogen":
            expected.append(
                [
                    row["plant"],
                    float(row["latitude"]),
                    float(row["longitude"]),
                    h2_demand,
                    "500 bar",
                ]
            )
        else:
            expected.append(
                [
                    f"{row['plant']} ({plant_state(row['plant'])})",
                    float(row["latitude"]),
                    float(row["longitude"]),
                    round(h2_demand / (KG_H2_PER_KG_NH3 * nh3_recovery)),
                    "NH3",
                ]
            )

    if output.exists():
        actual = workbook_rows(output)
        if rows_match(actual, expected):
            return output
        if not replace:
            raise ValueError(f"Existing generated workbook conflicts with declared basis: {output}")
    shutil.copyfile(template, output)
    workbook = openpyxl.load_workbook(output)
    sheet = workbook["Demand centers"]
    if sheet.max_row > 1:
        sheet.delete_rows(2, sheet.max_row - 1)
    for values in expected:
        sheet.append(values)
    workbook.properties.description = (
        f"Chapter 2 provisional {substitution}% kiln-thermal substitution input; "
        "generated from parameters/NG/cement/chapter2_demand_basis.csv; ammonia "
        "uses the PURE_CENTRAL recoverable-H2 fraction"
    )
    workbook.save(output)
    return output


def ensure_h2_25bar_workbook(substitution: int, basis: list[dict], replace: bool) -> Path:
    directory = ROOT / "parameters" / COUNTRY / "hydrogen"
    output = directory / f"demand_parameters_{substitution}pct_25bar.xlsx"
    template = directory / "demand_parameters_original.xlsx"
    expected = [
        [
            row["plant"],
            float(row["latitude"]),
            float(row["longitude"]),
            expected_h2_demand(row, substitution),
            "25 bar",
        ]
        for row in basis
    ]
    if output.exists() and rows_match(workbook_rows(output), expected):
        return output
    if output.exists() and not replace:
        raise ValueError(f"Existing generated workbook conflicts with declared basis: {output}")
    shutil.copyfile(template, output)
    workbook = openpyxl.load_workbook(output)
    sheet = workbook["Demand centers"]
    if sheet.max_row > 1:
        sheet.delete_rows(2, sheet.max_row - 1)
    for values in expected:
        sheet.append(values)
    workbook.properties.description = (
        f"Chapter 2 {substitution}% kiln substitution, 25-bar H2 delivery sensitivity"
    )
    workbook.save(output)
    return output


def country_rates(path: Path) -> list[float]:
    workbook = openpyxl.load_workbook(path, data_only=True)
    sheet = workbook.active
    return [float(sheet.cell(row=2, column=column).value) for column in RATE_COLUMNS]


def ensure_country_workbook(pathway: str, scenario: str, rate: float) -> Path:
    directory = ROOT / "parameters" / COUNTRY / pathway
    output = directory / f"country_parameters_{scenario}.xlsx"
    if output.exists():
        rates = country_rates(output)
        if not all(math.isclose(value, rate, rel_tol=0, abs_tol=1e-12) for value in rates):
            raise ValueError(f"Interest-rate mismatch in {output}: {rates}, expected {rate}")
        return output

    template = directory / "country_parameters_original.xlsx"
    if not template.exists():
        template = directory / "country_parameters.xlsx"
    shutil.copyfile(template, output)
    workbook = openpyxl.load_workbook(output)
    sheet = workbook.active
    for column in RATE_COLUMNS:
        sheet.cell(row=2, column=column).value = rate
    workbook.properties.description = (
        f"Chapter 2 {scenario} finance input; all technology and infrastructure "
        f"interest-rate fields set to {rate:.3f}"
    )
    workbook.save(output)
    return output


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--replace-demand-files",
        action="store_true",
        help="Replace generated demand workbooks when the declared cement basis changed.",
    )
    args = parser.parse_args()
    basis = load_demand_basis()
    outputs = []
    for pathway in ("hydrogen", "ammonia"):
        for scenario, rate in FINANCE.items():
            outputs.append(ensure_country_workbook(pathway, scenario, rate))
        for substitution in SUBSTITUTION_LEVELS:
            outputs.append(
                ensure_demand_workbook(
                    pathway, substitution, basis, args.replace_demand_files
                )
            )
            if pathway == "hydrogen":
                outputs.append(
                    ensure_h2_25bar_workbook(
                        substitution, basis, args.replace_demand_files
                    )
                )

    for output in outputs:
        print(output.relative_to(ROOT))
    print("Validated/generated immutable Chapter 2 inputs.")


if __name__ == "__main__":
    main()
