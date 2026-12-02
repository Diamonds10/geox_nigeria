"""Build corrected Chapter 2 hydrogen pipeline workbooks from EHB (2021).

The inherited GeoX workbook ``parameters/NG/hydrogen/pipeline_parameters.xlsx``
prices a new small (20-inch) hydrogen pipeline at EUR 0.09 M/km. In the cited
source (European Hydrogen Backbone, April 2021, Table 2 and Appendix A table)
EUR 0.09 M/km is the small-pipeline *compression* CAPEX; the new 20-inch
pipeline CAPEX is EUR 1.5 M/km (range 1.4-1.8). The medium (36-inch) compressor
CAPEX is EUR 0.32 M/km in the Appendix A table, not 0.31, and the medium sheet's
4.2 GW capacity contradicts the 4.7 GW threshold used by the code.

The legacy workbook is left unchanged as a legacy input. This script writes
corrected workbooks with numeric (not formula) values so pandas reads them
reliably, plus a register documenting every changed value.

Pipeline CAPEX cases use the EHB low/medium/high ranges. Compressor CAPEX per
km is held at the Appendix A central values in every case, because EHB gives
compressor uncertainty only per MWe, and converting it would add an
undocumented assumption.
"""

from __future__ import annotations

import csv
import hashlib
from pathlib import Path

import openpyxl


ROOT = Path(__file__).resolve().parent.parent
LEGACY = ROOT / "parameters" / "NG" / "hydrogen" / "pipeline_parameters.xlsx"
OUT_DIR = ROOT / "parameters" / "chapter2" / "pipeline_corrected"
REGISTER = OUT_DIR / "pipeline_parameter_register.csv"

SOURCE = (
    "Jens et al. (2021) European Hydrogen Backbone, April 2021, "
    "Table 2 (pipeline CAPEX ranges) and Appendix A table (compression CAPEX, "
    "capacity)"
)

# EUR/km. Pipeline CAPEX: EHB Table 2 low / medium / high, new pipelines.
PIPELINE_CAPEX = {
    "low": {"Small": 1.4e6, "Medium": 2.0e6, "Large": 2.5e6},
    "central": {"Small": 1.5e6, "Medium": 2.2e6, "Large": 2.8e6},
    "high": {"Small": 1.8e6, "Medium": 2.7e6, "Large": 3.4e6},
}
# EUR/km. EHB Appendix A, new pipelines.
COMPRESSOR_CAPEX = {"Small": 0.09e6, "Medium": 0.32e6, "Large": 0.62e6}
# GW H2 (LHV). EHB Appendix A, new pipelines.
MAX_CAPACITY_GW = {"Small": 1.2, "Medium": 4.7, "Large": 13.0}


# --- Nigeria-specific pipeline CAPEX ---------------------------------------
# Observed Nigerian natural-gas trunkline contract values, normalised per inch
# of diameter per km (the usual pipeline cost-scaling unit), escalated to 2023
# USD and converted at the repository rate of 0.93 EUR/USD:
#   AKK, Ajaokuta-Kaduna-Kano: 40-inch, 614 km, USD 2.8 bn (contracts signed
#     April 2018; NNPC). 2018 -> 2023 US CPI-U escalation 304.702/251.107.
#   OB3, Obiafu-Obrikom-Oben: 48-inch, 130 km, USD 700 M (NNPC estimate as
#     reported 2023-2024; treated as a 2023 value).
# Limitations: these are natural-gas pipelines (no hydrogen material premium is
# added); linear scaling to 20 and 36 inches likely understates small-diameter
# cost per inch-km; contract values may include stations, so EHB compression
# CAPEX is kept separately and may double-count a small share.
NIGERIA_PROJECTS = (
    # name, diameter_inch, length_km, cost_usd, escalation_to_2023
    ("AKK", 40.0, 614.0, 2.8e9, 304.702 / 251.107),
    ("OB3", 48.0, 130.0, 0.7e9, 1.0),
)
EUR_PER_USD = 0.93
DIAMETER_INCH = {"Small": 20.0, "Medium": 36.0, "Large": 48.0}
NIGERIA_SOURCE = (
    "AKK: NNPC contract award, 40-inch 614 km USD 2.8 bn (BusinessDay; Offshore "
    "Technology); OB3: NNPC, 48-inch 130 km USD 700 M (Global Energy Monitor; "
    "Arise News). Normalised per inch-km, escalated to 2023 USD (US CPI-U), "
    "0.93 EUR/USD; EHB 2021 compression CAPEX and capacities retained"
)


def nigeria_eur_per_inch_km() -> float:
    values = [
        cost * escalation / (diameter * length)
        for _, diameter, length, cost, escalation in NIGERIA_PROJECTS
    ]
    return sum(values) / len(values) * EUR_PER_USD


PIPELINE_CAPEX["nigeria_2023"] = {
    size: round(nigeria_eur_per_inch_km() * inches, 0)
    for size, inches in DIAMETER_INCH.items()
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def legacy_values() -> dict[tuple[str, str], object]:
    """Return legacy cell values, evaluating the simple '=a * b' formulas."""
    workbook = openpyxl.load_workbook(LEGACY)
    values = {}
    for sheet in workbook:
        for parameter, value in sheet.iter_rows(min_row=2, values_only=True):
            if isinstance(value, str) and value.startswith("="):
                left, right = value[1:].split("*")
                value = float(left) * float(right)
            values[(sheet.title, parameter)] = value
    return values


def build(case: str) -> Path:
    workbook = openpyxl.load_workbook(LEGACY)
    for size in ("Small", "Medium", "Large"):
        sheet = workbook[size]
        for row in sheet.iter_rows(min_row=2):
            parameter = row[0].value
            if parameter == "Pipeline capex (euros)":
                row[1].value = PIPELINE_CAPEX[case][size]
            elif parameter == "Compressor capex (euros)":
                row[1].value = COMPRESSOR_CAPEX[size]
            elif parameter == "Maximum capacity (GW)":
                row[1].value = MAX_CAPACITY_GW[size]
    summary = workbook["All"]
    for row in summary.iter_rows(min_row=2):
        for size in ("Large", "Medium"):
            if row[0].value == f"{size} pipeline max capacity (GW)":
                row[1].value = MAX_CAPACITY_GW[size]
        if row[0].value == "Small pipeline max capcity (GW)":
            row[1].value = MAX_CAPACITY_GW["Small"]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    name = (
        "hydrogen_pipeline_parameters_nigeria_2023.xlsx"
        if case == "nigeria_2023"
        else f"hydrogen_pipeline_parameters_ehb2021_{case}.xlsx"
    )
    output = OUT_DIR / name
    workbook.save(output)
    return output


def main() -> None:
    legacy = legacy_values()
    rows = []
    for case in PIPELINE_CAPEX:
        output = build(case)
        for size in ("Small", "Medium", "Large"):
            for parameter, new in (
                ("Pipeline capex (euros)", PIPELINE_CAPEX[case][size]),
                ("Compressor capex (euros)", COMPRESSOR_CAPEX[size]),
                ("Maximum capacity (GW)", MAX_CAPACITY_GW[size]),
            ):
                old = legacy[(size, parameter)]
                if float(old) == float(new):
                    continue
                rows.append(
                    {
                        "case": case,
                        "sheet": size,
                        "parameter": parameter,
                        "legacy_value": old,
                        "corrected_value": new,
                        "source": NIGERIA_SOURCE if case == "nigeria_2023" else SOURCE,
                        "legacy_file": LEGACY.relative_to(ROOT).as_posix(),
                        "legacy_sha256": sha256(LEGACY),
                        "corrected_file": output.relative_to(ROOT).as_posix(),
                        "corrected_sha256": sha256(output),
                    }
                )
    with REGISTER.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} register rows to {REGISTER.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
