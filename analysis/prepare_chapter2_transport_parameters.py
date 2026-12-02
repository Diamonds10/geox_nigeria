"""Create immutable, harmonised Chapter 2 trucking parameter workbooks."""

from __future__ import annotations

import csv
import hashlib
import shutil
from pathlib import Path

import openpyxl


ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = ROOT / "parameters" / "chapter2" / "transport_harmonised"

COMMON_TRUCK_INPUTS = {
    "Average truck speed (km/h)": 70,
    "Working hours (h/day)": 24,
    "Diesel price (euros/L)": 1.5,
    "Costs for driver (euros/h)": 2.85,
    "Working days (per year)": 365,
    "Max driving distance (km/a)": 160_000,
    "Spec capex truck (euros)": 160_000,
    "Spec opex truck (% of capex/a)": 0.12,
    "Diesel consumption (L/100 km)": 35,
    "Truck lifetime (a)": 8,
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def update_sheet(path: Path, sheet_name: str) -> None:
    workbook = openpyxl.load_workbook(path)
    sheet = workbook[sheet_name]
    rows = {
        sheet.cell(row=row, column=1).value: row
        for row in range(1, sheet.max_row + 1)
    }
    for parameter, value in COMMON_TRUCK_INPUTS.items():
        sheet.cell(row=rows[parameter], column=2).value = value
    workbook.save(path)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    records = []
    for pathway, sheet in (("hydrogen", "500 bar"), ("ammonia", "NH3")):
        source = ROOT / "parameters" / "NG" / pathway / "transport_parameters.xlsx"
        destination = OUTPUT_DIR / f"{pathway}_transport_parameters.xlsx"
        shutil.copy2(source, destination)
        if pathway == "ammonia":
            update_sheet(destination, sheet)
        records.append(
            {
                "pathway": pathway,
                "source_path": str(source.relative_to(ROOT)),
                "output_path": str(destination.relative_to(ROOT)),
                "source_sha256": sha256(source),
                "output_sha256": sha256(destination),
                "common_input_source": "GeoX README trucking table",
                "carrier_specific_inputs_retained": (
                    "trailer CAPEX/OPEX, payload, trailer lifetime, loading time"
                ),
            }
        )

    register = OUTPUT_DIR / "transport_parameter_register.csv"
    with register.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    print(f"Wrote {register.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
