"""Build integrity and provenance inventories for Chapter 2 model artefacts."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
RESULT_ROOT = ROOT / "results" / "chapter2"

SCENARIOS = ("S1", "S2", "S3", "S4")
PATHWAYS = ("hydrogen", "ammonia")
SUBSTITUTION_LEVELS = (30, 60, 100)

PLANT_KEYS = {
    "hydrogen": (
        "Obajana Cement",
        "Ibese Cement",
        "Obu Cement",
        "Kalambaina Cement",
    ),
    "ammonia": (
        "Obajana Cement (Kogi)",
        "Ibese Cement (Ogun)",
        "Obu Cement (Edo)",
        "Kalambaina Cement (Sokoto)",
    ),
}

LEGACY_ARCHIVE_RE = re.compile(
    r"^hex_(?P<artifact>total_cost|cost_components)_NG_(?P<weather_year>\d{4})_"
    r"(?P<pathway>hydrogen|ammonia)_(?P<scenario>S[1-4])_R0_"
    r"(?P<substitution>30|60|100)pct\.(?P<extension>geojson|csv)$"
)

CHAPTER2_RE = re.compile(
    r"^hex_(?P<artifact>total_cost|cost_components)_NG_(?P<weather_year>\d{4})_"
    r"(?P<pathway>hydrogen|ammonia)_"
    r"(?P<technology_case>nature_2023_eur|projected_2030_partial)_"
    r"(?P<delivery_case>h2_500bar|h2_25bar|nh3_carrier)_"
    r"(?P<scenario>S[1-4])_R0_(?P<substitution>30|60|100)pct\."
    r"(?P<extension>geojson|csv)$"
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def utc_mtime(path: Path) -> str:
    timestamp = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    return timestamp.isoformat(timespec="seconds")


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def inspect_total_cost(path: Path, pathway: str) -> dict:
    try:
        with path.open(encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, json.JSONDecodeError) as error:
        return {
            "data_validation": "failed",
            "validation_detail": f"unreadable GeoJSON: {error}",
            "feature_count": "",
            "complete_cost_columns": 0,
            "minimum_costs": "",
        }

    features = payload.get("features")
    if payload.get("type") != "FeatureCollection" or not isinstance(features, list):
        return {
            "data_validation": "failed",
            "validation_detail": "not a GeoJSON FeatureCollection",
            "feature_count": "",
            "complete_cost_columns": 0,
            "minimum_costs": "",
        }

    failures = []
    minima = []
    complete = 0
    for plant in PLANT_KEYS[pathway]:
        column = f"{plant} lowest cost"
        values = []
        for feature in features:
            value = feature.get("properties", {}).get(column)
            if isinstance(value, (int, float)) and math.isfinite(value):
                values.append(float(value))
        if values:
            complete += 1
            minima.append(f"{plant}={min(values):.6f}")
        else:
            failures.append(f"no finite values for '{column}'")

    return {
        "data_validation": "passed" if not failures else "failed",
        "validation_detail": "; ".join(failures) if failures else "four demand-centre cost columns contain finite values",
        "feature_count": len(features),
        "complete_cost_columns": complete,
        "minimum_costs": "; ".join(minima),
    }


def build_artifact_manifest() -> list[dict]:
    rows = []
    if not RESULT_ROOT.exists():
        return rows

    generated_manifests = {"run_manifest.csv", "validated_run_inventory.csv", "input_manifest.csv"}
    for path in sorted(
        item
        for item in RESULT_ROOT.rglob("*")
        if item.is_file() and item.name not in generated_manifests
    ):
        relative = path.relative_to(ROOT)
        match = CHAPTER2_RE.match(path.name) or LEGACY_ARCHIVE_RE.match(path.name)
        row = {
            "path": str(relative),
            "artifact_type": "unclassified",
            "scenario": "",
            "pathway": "",
            "substitution_pct": "",
            "weather_year": "",
            "technology_case": "",
            "delivery_case": "",
            "size_bytes": path.stat().st_size,
            "modified_utc": utc_mtime(path),
            "sha256": sha256(path),
            "filename_validation": "unclassified",
        }
        if match:
            values = match.groupdict()
            row.update(
                artifact_type=values["artifact"],
                scenario=values["scenario"],
                pathway=values["pathway"],
                substitution_pct=values["substitution"],
                weather_year=values["weather_year"],
                technology_case=values.get("technology_case", "legacy_unspecified"),
                delivery_case=values.get("delivery_case", "legacy_unspecified"),
                filename_validation="passed",
            )
        rows.append(row)
    return rows


PRODUCTION_ROOT = ROOT / "resources" / "chapter2" / "nature_2023_eur"
SOLVE_LOGS = (
    "logs/chapter2_phase1_2026-10-08.log; logs/chapter2_phase1b_2026-10-12.log; "
    "logs/chapter2_phase1c_2026-10-12.log; logs/chapter2_phase1d_2026-10-12.log"
)
DERIVE_LOGS = (
    "logs/chapter2_phase2_2026-10-13.log (CRF derivation and transport); "
    "S2 basis surfaces solved in the phase 1 logs of 2026-10-08 and 2026-10-12"
)


def production_finance_basis(scenario: str, substitution: int, pathway: str) -> str:
    """'solved' or 'derived_from_S2_by_CRF', read from the production surface."""
    path = (
        PRODUCTION_ROOT / scenario / f"{substitution}pct"
        / f"hex_lc_NG_2023_{pathway}.geojson"
    )
    if not path.exists():
        return "production_surface_missing"
    with path.open(encoding="utf-8") as handle:
        features = json.load(handle)["features"]
    derived = any(
        name.endswith(" production finance basis") and value
        for feature in features
        for name, value in feature["properties"].items()
    )
    return "derived_from_S2_by_CRF" if derived else "solved"


def build_expected_inventory() -> list[dict]:
    rows = []
    for scenario in SCENARIOS:
        for pathway in PATHWAYS:
            for substitution in SUBSTITUTION_LEVELS:
                technology_case = "nature_2023_eur"
                delivery_case = "h2_25bar" if pathway == "hydrogen" else "nh3_carrier"
                filename = (
                    f"hex_total_cost_NG_2023_{pathway}_{technology_case}_{delivery_case}_"
                    f"{scenario}_R0_{substitution}pct.geojson"
                )
                path = (
                    RESULT_ROOT
                    / technology_case
                    / delivery_case
                    / scenario
                    / f"{substitution}pct"
                    / filename
                )
                row = {
                    "technology_case": technology_case,
                    "delivery_case": delivery_case,
                    "scenario": scenario,
                    "pathway": pathway,
                    "substitution_pct": substitution,
                    "expected_path": str(path.relative_to(ROOT)),
                    "file_status": "missing",
                    "result_status": "not_simulated_or_not_archived",
                    "data_validation": "not_run",
                    "validation_detail": "",
                    "feature_count": "",
                    "complete_cost_columns": 0,
                    "minimum_costs": "",
                    "sha256": "",
                    "provenance_status": "missing",
                    "headline_eligibility": "no",
                    "optimisation_environment": "geox",
                    "python_version": "3.10",
                    "snakemake_version": "7.32.4",
                    "pypsa_version": "0.26.0",
                    "solver_name": "Gurobi",
                    "solver_version": "12.0.3",
                    "solver_threads_per_model": "1",
                    "production_finance_basis": "",
                    "run_logs": "",
                }
                if path.exists():
                    inspection = inspect_total_cost(path, pathway)
                    row.update(inspection)
                    basis = production_finance_basis(scenario, substitution, pathway)
                    row.update(
                        file_status="present",
                        result_status=(
                            "production_solved"
                            if basis == "solved"
                            else "production_derived_from_S2_by_CRF"
                        ),
                        production_finance_basis=basis,
                        run_logs=SOLVE_LOGS if basis == "solved" else DERIVE_LOGS,
                        sha256=sha256(path),
                        provenance_status="audited_nature_2023_eur_core",
                        headline_eligibility=(
                            "yes"
                            if inspection["data_validation"] == "passed"
                            else "no"
                        ),
                    )
                rows.append(row)
    return rows


def input_role(path: Path) -> str:
    """Distinguish core inputs from sensitivity-only and legacy inputs."""
    name = path.name
    if name == "hydrogen_pipeline_parameters_nigeria_2023.xlsx":
        return "core input: direct-H2 pipeline CAPEX (Nigeria AKK/OB3 proxy) used by the 12 direct-H2 core runs"
    if name.startswith("hydrogen_pipeline_parameters_ehb2021_"):
        return "sensitivity input only: EHB 2021 pipeline bounds; not used by core runs"
    if path.parent.name == "ammonia" and name == "pipeline_parameters.xlsx":
        return "core input: NH3 pipeline parameters (unchanged workbook)"
    if path.parent.name == "hydrogen" and name == "pipeline_parameters.xlsx":
        return "legacy input: superseded hydrogen pipeline workbook; not used by core runs"
    if name == "hex_final_NG.geojson":
        return ("core input: hexagons and GLAES land bounds (untracked; from Geo-X-data-prep "
                "see Supplementary Note S3)")
    if name == "hex_land_eligibility_sensitivity.csv":
        return "sensitivity input only: stricter-land envelope (forest and corrected slope excluded)"
    return "current input"


def build_input_manifest() -> list[dict]:
    candidates = [
        ROOT / "Snakefile_chapter2",
        ROOT / "config_NG_top4_hydrogen.yaml",
        ROOT / "config_NG_top4_ammonia.yaml",
        ROOT / "config_NG_top4_hydrogen_25bar.yaml",
        ROOT / "environment.yaml",
        ROOT / "docs" / "chapter2_software_environment.csv",
        ROOT / "docs" / "chapter2_citation_verification.csv",
        ROOT / "parameters" / "chapter2" / "technology_parameter_register.csv",
    ]
    candidates.extend(
        sorted((ROOT / "parameters" / "chapter2").glob("*/*/*.csv"))
    )
    candidates.extend(
        sorted((ROOT / "parameters" / "chapter2").glob("*/*.xlsx"))
    )
    for pathway in ("hydrogen", "ammonia"):
        parameter_dir = ROOT / "parameters" / "NG" / pathway
        candidates.extend(sorted(parameter_dir.glob("country_parameters_S[1-4].xlsx")))
        candidates.extend(sorted(parameter_dir.glob("demand_parameters_*pct.xlsx")))
    candidates.extend(
        [
            ROOT / "parameters" / "NG" / "hydrogen" / "demand_parameters.xlsx",
            ROOT / "parameters" / "NG" / "ammonia" / "demand_parameters.xlsx",
            ROOT / "parameters" / "NG" / "hydrogen" / "conversion_parameters_chapter2.xlsx",
            ROOT / "parameters" / "NG" / "hydrogen" / "chapter2_parameter_corrections.csv",
            ROOT / "parameters" / "NG" / "ammonia" / "cracker_scenarios.csv",
            ROOT / "parameters" / "NG" / "ammonia" / "receiving_terminal_scenarios.csv",
            ROOT / "parameters" / "NG" / "hydrogen" / "final_boundary_scenarios.csv",
            ROOT / "parameters" / "NG" / "cement" / "chapter2_demand_basis.csv",
            ROOT / "parameters" / "NG" / "cement" / "fuel_counterfactuals.csv",
            ROOT / "parameters" / "NG" / "cement" / "pathway_boundary_register.csv",
            ROOT / "parameters" / "NG" / "hydrogen" / "technology_parameters.xlsx",
            ROOT / "parameters" / "NG" / "ammonia" / "technology_parameters.xlsx",
            ROOT / "parameters" / "NG" / "hydrogen" / "transport_parameters.xlsx",
            ROOT / "parameters" / "NG" / "ammonia" / "transport_parameters.xlsx",
            ROOT / "parameters" / "chapter2" / "pipeline_corrected"
            / "hydrogen_pipeline_parameters_nigeria_2023.xlsx",
            ROOT / "parameters" / "chapter2" / "pipeline_corrected"
            / "pipeline_parameter_register.csv",
            ROOT / "parameters" / "NG" / "ammonia" / "pipeline_parameters.xlsx",
            ROOT / "data" / "NG" / "hex_final_NG.geojson",
            ROOT / "parameters" / "chapter2" / "land_eligibility"
            / "hex_land_eligibility_sensitivity.csv",
        ]
    )

    rows = []
    seen: set[Path] = set()
    for path in candidates:
        if not path.exists() or path in seen:
            continue
        seen.add(path)
        rows.append(
            {
                "path": str(path.relative_to(ROOT)),
                "size_bytes": path.stat().st_size,
                "modified_utc": utc_mtime(path),
                "sha256": sha256(path),
                "note": input_role(path),
            }
        )
    return rows


def main() -> None:
    artifact_rows = build_artifact_manifest()
    expected_rows = build_expected_inventory()
    input_rows = build_input_manifest()

    write_csv(
        RESULT_ROOT / "run_manifest.csv",
        artifact_rows,
        [
            "path",
            "artifact_type",
            "scenario",
            "pathway",
            "substitution_pct",
            "weather_year",
            "technology_case",
            "delivery_case",
            "size_bytes",
            "modified_utc",
            "sha256",
            "filename_validation",
        ],
    )
    write_csv(
        RESULT_ROOT / "validated_run_inventory.csv",
        expected_rows,
        [
            "technology_case",
            "delivery_case",
            "scenario",
            "pathway",
            "substitution_pct",
            "expected_path",
            "file_status",
            "result_status",
            "data_validation",
            "validation_detail",
            "feature_count",
            "complete_cost_columns",
            "minimum_costs",
            "sha256",
            "provenance_status",
            "headline_eligibility",
            "optimisation_environment",
            "python_version",
            "snakemake_version",
            "pypsa_version",
            "solver_name",
            "solver_version",
            "solver_threads_per_model",
            "production_finance_basis",
            "run_logs",
        ],
    )
    write_csv(
        RESULT_ROOT / "input_manifest.csv",
        input_rows,
        ["path", "size_bytes", "modified_utc", "sha256", "note"],
    )

    present = sum(row["file_status"] == "present" for row in expected_rows)
    valid = sum(row["data_validation"] == "passed" for row in expected_rows)
    expected = len(expected_rows)
    print(f"Expected core runs: {expected}")
    print(f"Archived total-cost files: {present}")
    print(f"Files passing structural validation: {valid}")
    print(f"Missing core runs: {expected - present}")
    solved = sum(row["production_finance_basis"] == "solved" for row in expected_rows)
    derived = sum(
        row["production_finance_basis"] == "derived_from_S2_by_CRF" for row in expected_rows
    )
    print(f"Production surfaces solved in full: {solved}; derived from S2 by CRF: {derived}")


if __name__ == "__main__":
    main()
