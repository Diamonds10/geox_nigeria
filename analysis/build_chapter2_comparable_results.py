"""Build like-for-like delivered useful-H2 results from audited GeoX runs.

The core ammonia route is NH3 delivered to the cement plant and reconverted
under the PURE_CENTRAL cracker case. The script deliberately refuses legacy
paths and incomplete matrices unless ``--allow-incomplete`` is supplied.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
RESULT_ROOT = ROOT / "results" / "chapter2"
OUTPUT = RESULT_ROOT / "comparable_delivered_h2_core.csv"
COMPONENT_OUTPUT = RESULT_ROOT / "comparable_delivered_h2_components.csv"
CRACKER_OUTPUT = RESULT_ROOT / "cracker_sensitivity.csv"
TERMINAL_OUTPUT = RESULT_ROOT / "nh3_receiving_terminal_sensitivity.csv"
PRODUCTION_ROOT = ROOT / "resources" / "chapter2" / "nature_2023_eur"
FINANCE_BASIS_SUFFIX = " production finance basis"
CRF_RATIO_RE = re.compile(r"derived from solved S2 by CRF ratio (?P<ratio>[0-9.]+)")
_FINANCE_BASIS_CACHE: dict[tuple[str, str, str], dict[str, str]] = {}

RESULT_RE = re.compile(
    r"hex_total_cost_NG_(?P<weather_year>\d{4})_"
    r"(?P<pathway>hydrogen|ammonia)_nature_2023_eur_"
    r"(?P<delivery_case>h2_500bar|h2_25bar|nh3_carrier)_"
    r"(?P<finance>S[1-4])_R0_(?P<substitution>30|60|100)pct\.geojson$"
)

PLANTS = {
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


def finite(value: object) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def canonical_plant(name: str) -> str:
    return re.sub(r" \([^)]+\)$", "", name)


def read_cracker_rows() -> dict[tuple[str, int, str], dict]:
    with CRACKER_OUTPUT.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    return {
        (row["plant"], int(row["substitution_pct"]), row["finance_scenario"]): row
        for row in rows
        if row["cracker_case"] == "PURE_CENTRAL"
    }


def read_terminal_rows() -> dict[tuple[str, int, str], dict]:
    with TERMINAL_OUTPUT.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    return {
        (row["plant"], int(row["substitution_pct"]), row["finance_scenario"]): row
        for row in rows
        if row["terminal_case"] == "TERMINAL_CENTRAL"
        and row["cracker_case"] == "PURE_CENTRAL"
    }


def production_finance_basis(
    pathway: str, finance: str, substitution: str
) -> dict[str, str]:
    """Return {model plant: basis text} from the merged production surface.

    The transport step does not carry the finance-basis field, so it is read
    from the production surface the result was built on. A plant with no
    basis field was solved in full for this finance scenario.
    """
    key = (pathway, finance, str(substitution))
    if key not in _FINANCE_BASIS_CACHE:
        path = (
            PRODUCTION_ROOT / finance / f"{substitution}pct"
            / f"hex_lc_NG_2023_{pathway}.geojson"
        )
        if not path.exists():
            raise FileNotFoundError(f"Production surface missing: {path}")
        with path.open(encoding="utf-8") as handle:
            features = json.load(handle)["features"]
        bases: dict[str, str] = {}
        for feature in features:
            for name, value in feature["properties"].items():
                if name.endswith(FINANCE_BASIS_SUFFIX) and value:
                    bases.setdefault(name[: -len(FINANCE_BASIS_SUFFIX)], value)
        _FINANCE_BASIS_CACHE[key] = bases
    return _FINANCE_BASIS_CACHE[key]


def finance_basis_fields(basis_text: str | None, finance: str) -> dict[str, object]:
    if not basis_text:
        return {
            "production_finance_basis": "solved",
            "production_finance_crf_ratio": "",
        }
    match = CRF_RATIO_RE.search(basis_text)
    if not match or not basis_text.startswith(finance):
        raise ValueError(f"Unrecognised finance basis {basis_text!r} for {finance}")
    return {
        "production_finance_basis": "derived_from_S2_by_CRF",
        "production_finance_crf_ratio": float(match["ratio"]),
    }


def best_feature(features: list[dict], plant: str) -> dict:
    column = f"{plant} lowest cost"
    candidates = [
        feature for feature in features if finite(feature["properties"].get(column))
    ]
    if not candidates:
        raise ValueError(f"No finite values found for {column!r}")
    return min(candidates, key=lambda feature: feature["properties"][column])


def selected_mode(properties: dict, plant: str) -> str:
    trucking = properties.get(f"{plant} trucking total cost")
    pipeline = properties.get(f"{plant} pipeline total cost")
    if not finite(trucking):
        return "pipeline"
    if not finite(pipeline):
        return "trucking"
    return "trucking" if trucking <= pipeline else "pipeline"


def commodity_cost_breakdown(properties: dict, plant: str) -> dict[str, float]:
    """Return mutually exclusive delivered-commodity cost components."""
    mode = selected_mode(properties, plant)
    production = float(properties[f"{plant} production cost"])
    water = float(properties["Lowest water cost"])
    if mode == "trucking":
        transport = float(
            properties[f"{plant} trucking transport and conversion costs"]
            if f"{plant} trucking transport and conversion costs" in properties
            else properties[f"{plant} trucking transport costs"]
        )
        road = float(properties[f"{plant} road construction costs"])
    else:
        transport = float(
            properties[f"{plant} pipeline transport and conversion costs"]
            if f"{plant} pipeline transport and conversion costs" in properties
            else properties[f"{plant} pipeline transport costs"]
        )
        road = 0.0
    return {
        "production": production,
        "water": water,
        "transport_and_conversion": transport,
        "road_access": road,
    }


def rows_from_result(
    path: Path, metadata: dict, crackers: dict, terminals: dict
) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        features = json.load(handle)["features"]
    pathway = metadata["pathway"]
    rows = []
    for model_plant in PLANTS[pathway]:
        plant = canonical_plant(model_plant)
        feature = best_feature(features, model_plant)
        properties = feature["properties"]
        delivered = float(properties[f"{model_plant} lowest cost"])
        commodity_components = commodity_cost_breakdown(properties, model_plant)
        component_total = sum(commodity_components.values())
        if not math.isclose(component_total, delivered, rel_tol=0, abs_tol=1e-6):
            raise ValueError(
                f"Delivered commodity components do not reconcile for "
                f"{model_plant}: {component_total} versus {delivered}"
            )
        common = {
            "technology_case": "nature_2023_eur",
            "delivery_case": metadata["delivery_case"],
            "finance_scenario": metadata["finance"],
            "substitution_pct": int(metadata["substitution"]),
            "weather_year": int(metadata["weather_year"]),
            "plant": plant,
            "best_h3_index": properties.get("h3_index", ""),
            "selected_transport_mode": selected_mode(properties, model_plant),
            "source_file": str(path.relative_to(ROOT)),
            "production_result_status": properties.get(
                f"{model_plant} production result status", "missing"
            ),
            "production_basis_source": properties.get(
                f"{model_plant} production basis source", "missing"
            ),
            "transport_result_status": properties.get(
                f"{model_plant} transport result status", "missing"
            ),
            "result_status": (
                "simulated"
                if properties.get(f"{model_plant} production result status")
                == "simulated"
                else "analytically scaled"
            ),
        }
        # result_status above only records the plant-design basis (own solve or
        # demand-ratio scaling of another plant's solve at the same hexagon).
        # The finance basis is a separate, independent dimension.
        own_design = common["production_result_status"] == "simulated"
        common["production_design_basis"] = (
            "own_plant_solve"
            if own_design
            else "demand_scaled_from:" + canonical_plant(common["production_basis_source"])
        )
        common.update(
            finance_basis_fields(
                production_finance_basis(
                    pathway, metadata["finance"], metadata["substitution"]
                ).get(model_plant),
                metadata["finance"],
            )
        )
        common["evidence_class"] = (
            ("optimised" if common["production_finance_basis"] == "solved"
             else "CRF-derived")
            + ("" if own_design else "; demand-scaled design")
        )
        if pathway == "hydrogen":
            rows.append(
                {
                    **common,
                    "route": "direct_h2_industrial",
                    "product_boundary": (
                        "H2 at cement-site custody-transfer inlet; direct route "
                        "modelled at 25 bar"
                    ),
                    "delivered_commodity_eur_per_kg": delivered,
                    "kg_nh3_per_kg_useful_h2": 0.0,
                    "carrier_chain_eur_per_kg_useful_h2": delivered,
                    "production_eur_per_kg_useful_h2": commodity_components[
                        "production"
                    ],
                    "water_eur_per_kg_useful_h2": commodity_components["water"],
                    "transport_and_conversion_eur_per_kg_useful_h2": (
                        commodity_components["transport_and_conversion"]
                        + commodity_components["road_access"]
                    ),
                    "cracker_capital_and_fixed_opex_eur_per_kg_useful_h2": 0.0,
                    "cracker_heat_eur_per_kg_useful_h2": 0.0,
                    "separation_electricity_eur_per_kg_useful_h2": 0.0,
                    "reconversion_eur_per_kg_useful_h2": 0.0,
                    "receiving_storage_and_vaporisation_eur_per_kg_useful_h2": 0.0,
                    "total_eur_per_kg_useful_h2": delivered,
                    "recovery_fraction": 1.0,
                    "upstream_handling_loss_fraction": 0.0,
                    "unpriced_boundary_components": "",
                    "common_downstream_exclusions": (
                        "final H2 buffer; pressure regulation; burner modification"
                    ),
                    "quantified_boundary_sensitivity": (
                        "final buffer duration and delivery loss in "
                        "final_h2_boundary_sensitivity.csv"
                    ),
                }
            )
            continue

        key = (plant, int(metadata["substitution"]), metadata["finance"])
        cracker = crackers.get(key)
        if cracker is None:
            raise ValueError(f"Missing PURE_CENTRAL cracker result for {key}")
        terminal = terminals.get(key)
        if terminal is None:
            raise ValueError(f"Missing TERMINAL_CENTRAL result for {key}")
        useful_h2 = float(cracker["useful_h2_kg_per_year"])
        required_nh3 = float(cracker["required_nh3_kg_per_year"])
        nh3_per_h2 = required_nh3 / useful_h2
        carrier_cost = delivered * nh3_per_h2
        reconversion = float(cracker["total_reconversion_eur_per_kg_useful_h2"])
        receiving_terminal = float(
            terminal["terminal_eur_per_kg_useful_h2"]
        )
        rows.append(
            {
                **common,
                "route": "nh3_carrier_pure_h2",
                "product_boundary": (
                    "purified H2 at cement-site custody-transfer inlet; nominal "
                    "20-bar cracker output"
                ),
                "delivered_commodity_eur_per_kg": delivered,
                "kg_nh3_per_kg_useful_h2": nh3_per_h2,
                "carrier_chain_eur_per_kg_useful_h2": carrier_cost,
                "production_eur_per_kg_useful_h2": (
                    commodity_components["production"] * nh3_per_h2
                ),
                "water_eur_per_kg_useful_h2": (
                    commodity_components["water"] * nh3_per_h2
                ),
                "transport_and_conversion_eur_per_kg_useful_h2": (
                    (
                        commodity_components["transport_and_conversion"]
                        + commodity_components["road_access"]
                    )
                    * nh3_per_h2
                ),
                "cracker_capital_and_fixed_opex_eur_per_kg_useful_h2": float(
                    cracker["capital_and_fixed_opex_eur_per_kg_h2"]
                ),
                "cracker_heat_eur_per_kg_useful_h2": float(
                    cracker["heat_eur_per_kg_h2"]
                ),
                "separation_electricity_eur_per_kg_useful_h2": float(
                    cracker["separation_electricity_eur_per_kg_h2"]
                ),
                "reconversion_eur_per_kg_useful_h2": reconversion,
                "receiving_storage_and_vaporisation_eur_per_kg_useful_h2": (
                    receiving_terminal
                ),
                "total_eur_per_kg_useful_h2": (
                    carrier_cost + reconversion + receiving_terminal
                ),
                "recovery_fraction": float(
                    cracker["recoverable_fraction_of_stoichiometric_h2"]
                ),
                "upstream_handling_loss_fraction": float(
                    cracker["upstream_handling_loss_fraction"]
                ),
                "unpriced_boundary_components": "",
                "common_downstream_exclusions": (
                    "final H2 buffer; pressure regulation; burner modification"
                ),
                "quantified_boundary_sensitivity": (
                    "final buffer duration and delivery loss in "
                    "final_h2_boundary_sensitivity.csv"
                ),
            }
        )
    return rows


def component_rows(rows: list[dict]) -> list[dict]:
    components = (
        ("production", "production_eur_per_kg_useful_h2"),
        ("water", "water_eur_per_kg_useful_h2"),
        (
            "transport_and_route_conversion",
            "transport_and_conversion_eur_per_kg_useful_h2",
        ),
        (
            "cracker_capital_and_fixed_opex",
            "cracker_capital_and_fixed_opex_eur_per_kg_useful_h2",
        ),
        (
            "receiving_storage_and_vaporisation",
            "receiving_storage_and_vaporisation_eur_per_kg_useful_h2",
        ),
        ("cracker_heat", "cracker_heat_eur_per_kg_useful_h2"),
        (
            "separation_electricity",
            "separation_electricity_eur_per_kg_useful_h2",
        ),
    )
    output = []
    for row in rows:
        for component, field in components:
            output.append(
                {
                    "technology_case": row["technology_case"],
                    "delivery_case": row["delivery_case"],
                    "finance_scenario": row["finance_scenario"],
                    "substitution_pct": row["substitution_pct"],
                    "plant": row["plant"],
                    "route": row["route"],
                    "component": component,
                    "cost_eur_per_kg_useful_h2": row[field],
                    "pricing_status": "priced",
                    "source_file": row["source_file"],
                }
            )
        for component in filter(None, row["unpriced_boundary_components"].split("; ")):
            output.append(
                {
                    "technology_case": row["technology_case"],
                    "delivery_case": row["delivery_case"],
                    "finance_scenario": row["finance_scenario"],
                    "substitution_pct": row["substitution_pct"],
                    "plant": row["plant"],
                    "route": row["route"],
                    "component": component,
                    "cost_eur_per_kg_useful_h2": "",
                    "pricing_status": "not_priced",
                    "source_file": row["source_file"],
                }
            )
        for component in row["common_downstream_exclusions"].split("; "):
            output.append(
                {
                    "technology_case": row["technology_case"],
                    "delivery_case": row["delivery_case"],
                    "finance_scenario": row["finance_scenario"],
                    "substitution_pct": row["substitution_pct"],
                    "plant": row["plant"],
                    "route": row["route"],
                    "component": component,
                    "cost_eur_per_kg_useful_h2": "",
                    "pricing_status": "outside_common_boundary",
                    "source_file": row["source_file"],
                }
            )
    return output


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--allow-incomplete", action="store_true")
    args = parser.parse_args()
    crackers = read_cracker_rows()
    terminals = read_terminal_rows()
    rows = []
    paths = sorted(
        RESULT_ROOT.glob("nature_2023_eur/*/S[1-4]/*pct/hex_total_cost_*.geojson")
    )
    for path in paths:
        match = RESULT_RE.fullmatch(path.name)
        if match and not (
            match["pathway"] == "hydrogen"
            and match["delivery_case"] != "h2_25bar"
        ):
            rows.extend(
                rows_from_result(path, match.groupdict(), crackers, terminals)
            )

    expected_rows = 4 * 3 * 2 * 4
    if len(rows) != expected_rows and not args.allow_incomplete:
        raise RuntimeError(
            f"Expected {expected_rows} plant-route rows from the complete core matrix; "
            f"found {len(rows)}. Complete the audited GeoX runs first."
        )
    if not rows:
        print("No audited core results are available; no comparison file written.")
        return

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    components = component_rows(rows)
    with COMPONENT_OUTPUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(components[0]))
        writer.writeheader()
        writer.writerows(components)
    print(f"Wrote {len(rows)} rows to {OUTPUT.relative_to(ROOT)}")
    print(
        f"Wrote {len(components)} rows to "
        f"{COMPONENT_OUTPUT.relative_to(ROOT)}"
    )


if __name__ == "__main__":
    main()
