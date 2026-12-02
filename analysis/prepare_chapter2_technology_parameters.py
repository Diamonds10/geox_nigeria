"""Create immutable, documented Chapter 2 plant-technology parameter sets."""

from __future__ import annotations

import csv
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIRS = {
    "hydrogen": ROOT / "parameters" / "basic_h2_plant",
    "ammonia": ROOT / "parameters" / "basic_nh3_plant",
}

CASES = {
    "nature_2023_eur": {
        "description": (
            "Benchmark using the Nature Energy supplementary Table 1 model "
            "values, expressed in 2023 euros."
        ),
        "solar": 1_415_544.0,
        "wind": 1_529_568.0,
        "electrolyser": 382_084.0,
        "electrolyser_efficiency": 0.74,
        "battery": 151_089.0,
        "h2_compression": 148_505.0,
        "h2_storage": 22_873.0,
        "hb": 2_908_055.0,
        "nh3_storage": 839.74,
        "battery_interface": 142_909.0,
        "fuel_cell": 1_070_000.0,
        "fuel_cell_efficiency": 0.50,
    },
    "projected_2030_partial": {
        "description": (
            "Partial 2030 sensitivity: renewable CAPEX from the documented "
            "Africa 2020-to-2030 ratios and PEM CAPEX from the repository's "
            "explicit 2030 assumption; other components remain at benchmark values."
        ),
        "solar": 945_152.0,
        "wind": 1_153_432.0,
        "electrolyser": 306_000.0,
        "electrolyser_efficiency": 0.74,
        "battery": 151_089.0,
        "h2_compression": 148_505.0,
        "h2_storage": 22_873.0,
        "hb": 2_908_055.0,
        "nh3_storage": 839.74,
        "battery_interface": 142_909.0,
        "fuel_cell": 1_070_000.0,
        "fuel_cell_efficiency": 0.50,
    },
}


def read_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or []), list(reader)


def write_rows(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def update_named_value(
    rows: list[dict[str, str]], name: str, field: str, value: float
) -> None:
    for row in rows:
        if row["name"] == name:
            row[field] = f"{value:.10g}"
            return
    raise KeyError(f"Missing component {name!r} while updating {field!r}")


def build_case(case_name: str, values: dict[str, object], pathway: str) -> Path:
    source = SOURCE_DIRS[pathway]
    output = ROOT / "parameters" / "chapter2" / case_name / pathway
    output.mkdir(parents=True, exist_ok=True)

    for source_file in source.glob("*.csv"):
        shutil.copyfile(source_file, output / source_file.name)

    generators_path = output / "generators.csv"
    fields, rows = read_rows(generators_path)
    update_named_value(rows, "Solar", "capital_cost", float(values["solar"]))
    update_named_value(rows, "Wind", "capital_cost", float(values["wind"]))
    write_rows(generators_path, fields, rows)

    links_path = output / "links.csv"
    fields, rows = read_rows(links_path)
    update_named_value(rows, "Electrolysis", "capital_cost", float(values["electrolyser"]))
    update_named_value(
        rows, "Electrolysis", "efficiency", float(values["electrolyser_efficiency"])
    )
    compression_name = "Hydrogen Compression" if pathway == "hydrogen" else "HydrogenCompression"
    update_named_value(
        rows, compression_name, "capital_cost", float(values["h2_compression"])
    )
    if pathway == "ammonia":
        update_named_value(rows, "HB", "capital_cost", float(values["hb"]))
        update_named_value(
            rows,
            "BatteryInterfaceOut",
            "capital_cost",
            float(values["battery_interface"]),
        )
        update_named_value(
            rows,
            "HydrogenFuelCell",
            "capital_cost",
            float(values["fuel_cell"]),
        )
        update_named_value(
            rows,
            "HydrogenFuelCell",
            "efficiency",
            float(values["fuel_cell_efficiency"]),
        )
    write_rows(links_path, fields, rows)

    stores_path = output / "stores.csv"
    fields, rows = read_rows(stores_path)
    h2_store_name = "Compressed H2 Store" if pathway == "hydrogen" else "CompressedH2Store"
    update_named_value(rows, h2_store_name, "capital_cost", float(values["h2_storage"]))
    if pathway == "ammonia":
        update_named_value(rows, "Ammonia", "capital_cost", float(values["nh3_storage"]))
        update_named_value(rows, "Battery", "capital_cost", float(values["battery"]))
    write_rows(stores_path, fields, rows)

    if pathway == "hydrogen":
        storage_units_path = output / "storage_units.csv"
        fields, rows = read_rows(storage_units_path)
        update_named_value(rows, "Battery", "capital_cost", float(values["battery"]))
        write_rows(storage_units_path, fields, rows)

    return output


def write_register() -> Path:
    output = ROOT / "parameters" / "chapter2" / "technology_parameter_register.csv"
    rows = []
    for case_name, values in CASES.items():
        common = {
            "technology_case": case_name,
            "description": values["description"],
        }
        parameters = (
            ("Solar PV", "capital_cost", values["solar"], "EUR/MW", "both"),
            ("Onshore wind", "capital_cost", values["wind"], "EUR/MW", "both"),
            ("PEM electrolysis", "capital_cost", values["electrolyser"], "EUR/MW", "both"),
            ("PEM electrolysis", "efficiency", values["electrolyser_efficiency"], "MWh_H2_HHV/MWh_e", "both"),
            ("Battery", "capital_cost", values["battery"], "EUR/MWh", "both"),
            ("Hydrogen compression", "capital_cost", values["h2_compression"], "EUR/MW", "both"),
            ("Compressed hydrogen storage", "capital_cost", values["h2_storage"], "EUR/MWh_H2", "both"),
            ("Haber-Bosch", "capital_cost", values["hb"], "EUR/MW_NH3", "ammonia"),
            ("Ammonia storage", "capital_cost", values["nh3_storage"], "EUR/MWh_NH3", "ammonia"),
            ("Battery discharge interface", "capital_cost", values["battery_interface"], "EUR/MW", "ammonia"),
            ("Hydrogen fuel cell", "capital_cost", values["fuel_cell"], "EUR/MW", "ammonia"),
            ("Hydrogen fuel cell", "efficiency", values["fuel_cell_efficiency"], "MWh_e/MWh_H2_HHV", "ammonia"),
        )
        for component, parameter, value, unit, pathway in parameters:
            rows.append(
                {
                    **common,
                    "pathway": pathway,
                    "component": component,
                    "parameter": parameter,
                    "value": value,
                    "unit": unit,
                    "status": "core benchmark" if case_name == "nature_2023_eur" else "sensitivity",
                }
            )

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return output


def main() -> None:
    for case_name, values in CASES.items():
        for pathway in SOURCE_DIRS:
            print(build_case(case_name, values, pathway).relative_to(ROOT))
    print(write_register().relative_to(ROOT))


if __name__ == "__main__":
    main()
