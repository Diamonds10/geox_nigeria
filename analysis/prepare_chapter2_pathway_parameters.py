"""Create corrected, immutable Chapter 2 pathway parameter workbooks."""

from __future__ import annotations

import csv
import hashlib
import math
import shutil
from pathlib import Path

import openpyxl


ROOT = Path(__file__).resolve().parent.parent
H2_DIR = ROOT / "parameters" / "NG" / "hydrogen"
SOURCE = H2_DIR / "conversion_parameters.xlsx"
OUTPUT = H2_DIR / "conversion_parameters_chapter2.xlsx"
REGISTER = H2_DIR / "chapter2_parameter_corrections.csv"
CORRECT_CP = 0.0039444
FORMULA_REPLACEMENTS = {
    ("LH2", "Capex constant (euros)"): 300_000_000.0,
    ("NH3_unload", "Capex coefficient (euros per hourly g H2)"): 17_262_450.0,
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    source_hash = sha256(SOURCE)
    cached_workbook = openpyxl.load_workbook(SOURCE, data_only=True)
    cached_sheet = cached_workbook["500 bar"]
    legacy_value = next(
        float(cached_sheet.cell(row=row, column=2).value)
        for row in range(1, cached_sheet.max_row + 1)
        if cached_sheet.cell(row=row, column=1).value == "Heat capacity"
    )
    shutil.copyfile(SOURCE, OUTPUT)
    workbook = openpyxl.load_workbook(OUTPUT)
    sheet = workbook["500 bar"]
    target = None
    for row in range(1, sheet.max_row + 1):
        if sheet.cell(row=row, column=1).value == "Heat capacity":
            target = sheet.cell(row=row, column=2)
            break
    if target is None:
        raise ValueError("Heat capacity row not found in 500 bar conversion sheet")
    target.value = CORRECT_CP
    for (sheet_name, parameter), value in FORMULA_REPLACEMENTS.items():
        replacement_sheet = workbook[sheet_name]
        for row in range(1, replacement_sheet.max_row + 1):
            if replacement_sheet.cell(row=row, column=1).value == parameter:
                replacement_sheet.cell(row=row, column=2).value = value
                break
        else:
            raise ValueError(f"Missing {parameter!r} in {sheet_name!r}")
    workbook.properties.description = (
        "Chapter 2 conversion parameters. Corrects the 500-bar hydrogen heat "
        "capacity transcription error and materialises formula-derived values "
        "so non-Excel readers receive numeric inputs."
    )
    workbook.save(OUTPUT)

    check = openpyxl.load_workbook(OUTPUT, data_only=True)["500 bar"]
    corrected = next(
        float(check.cell(row=row, column=2).value)
        for row in range(1, check.max_row + 1)
        if check.cell(row=row, column=1).value == "Heat capacity"
    )
    if not math.isclose(corrected, CORRECT_CP, rel_tol=0, abs_tol=1e-12):
        raise ValueError(f"Correction was not written: {corrected}")

    with REGISTER.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=(
                "parameter",
                "legacy_value",
                "corrected_value",
                "unit",
                "reason",
                "source",
                "legacy_file_sha256",
                "corrected_file_sha256",
            ),
        )
        writer.writeheader()
        writer.writerow(
            {
                "parameter": "500-bar compression heat capacity",
                "legacy_value": legacy_value,
                "corrected_value": CORRECT_CP,
                "unit": "kWh/(kg H2 K)",
                "reason": "decimal-place transcription error in Nigeria workbook",
                "source": "GeoX README.md, conversion parameters table, line 357",
                "legacy_file_sha256": source_hash,
                "corrected_file_sha256": sha256(OUTPUT),
            }
        )
        for (sheet_name, parameter), corrected_value in FORMULA_REPLACEMENTS.items():
            writer.writerow(
                {
                    "parameter": f"{sheet_name}: {parameter}",
                    "legacy_value": "Excel formula without portable cached value",
                    "corrected_value": corrected_value,
                    "unit": "as stated in workbook parameter label",
                    "reason": "materialise formula to prevent pandas reading NaN",
                    "source": "legacy workbook formula and GeoX README parameter table",
                    "legacy_file_sha256": source_hash,
                    "corrected_file_sha256": sha256(OUTPUT),
                }
            )

    print(OUTPUT.relative_to(ROOT))
    print(REGISTER.relative_to(ROOT))


if __name__ == "__main__":
    main()
