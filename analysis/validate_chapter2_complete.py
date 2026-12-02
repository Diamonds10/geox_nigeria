"""Fail unless the audited Chapter 2 core evidence package is complete."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results" / "chapter2"
SCENARIOS = ("S1", "S2", "S3", "S4")
SUBSTITUTIONS = (30, 60, 100)
ROUTES = {
    "h2_25bar": "hydrogen",
    "nh3_carrier": "ammonia",
}


def result_path(route: str, pathway: str, scenario: str, substitution: int, kind: str) -> Path:
    filename = (
        f"hex_{kind}_NG_2023_{pathway}_nature_2023_eur_{route}_"
        f"{scenario}_R0_{substitution}pct.geojson"
    )
    return RESULTS / "nature_2023_eur" / route / scenario / f"{substitution}pct" / filename


def check_spatial_files() -> None:
    failures: list[str] = []
    for route, pathway in ROUTES.items():
        for scenario in SCENARIOS:
            for substitution in SUBSTITUTIONS:
                for kind in ("total_cost", "cost_components"):
                    path = result_path(route, pathway, scenario, substitution, kind)
                    if not path.exists():
                        failures.append(f"missing {path.relative_to(ROOT)}")
                        continue
                    payload = json.loads(path.read_text(encoding="utf-8"))
                    features = payload.get("features", [])
                    if len(features) != 552:
                        failures.append(
                            f"{path.relative_to(ROOT)} has {len(features)} features, expected 552"
                        )
                validation = RESULTS / (
                    f"{scenario.lower()}_{substitution}pct_"
                    f"{'direct_h2_h2_25bar' if route == 'h2_25bar' else 'ammonia_carrier'}_validation.csv"
                )
                if not validation.exists():
                    failures.append(f"missing {validation.relative_to(ROOT)}")
                elif len(pd.read_csv(validation)) != 4:
                    failures.append(f"{validation.relative_to(ROOT)} must contain four plants")
    if failures:
        raise AssertionError("Core spatial gate failed:\n- " + "\n- ".join(failures))


def check_headline_table() -> None:
    path = RESULTS / "comparable_delivered_h2_core.csv"
    frame = pd.read_csv(path)
    key = ["delivery_case", "finance_scenario", "substitution_pct", "plant"]
    if len(frame) != 96 or frame[key].drop_duplicates().shape[0] != 96:
        raise AssertionError("Comparable core table must contain 96 unique plant-case rows")
    expected = {
        (route, scenario, substitution)
        for route in ROUTES
        for scenario in SCENARIOS
        for substitution in SUBSTITUTIONS
    }
    actual = set(
        frame[["delivery_case", "finance_scenario", "substitution_pct"]]
        .drop_duplicates()
        .itertuples(index=False, name=None)
    )
    if actual != expected:
        raise AssertionError(f"Comparable core case mismatch: {sorted(expected - actual)}")
    if not frame["result_status"].isin(("simulated", "analytically scaled")).all():
        raise AssertionError("Headline table contains a proxy or invalid result status")
    if not frame["transport_result_status"].eq("simulated").all():
        raise AssertionError("Headline table contains non-simulated transport")
    ammonia = frame[frame["delivery_case"] == "nh3_carrier"]
    terminal = ammonia["receiving_storage_and_vaporisation_eur_per_kg_useful_h2"]
    if terminal.isna().any() or not (terminal > 0).all():
        raise AssertionError("NH3 headline rows must include a positive receiving-terminal cost")
    expected_total = (
        ammonia["carrier_chain_eur_per_kg_useful_h2"]
        + ammonia["reconversion_eur_per_kg_useful_h2"]
        + terminal
    )
    if not (expected_total - ammonia["total_eur_per_kg_useful_h2"]).abs().lt(1e-8).all():
        raise AssertionError("NH3 headline totals do not reconcile")
    # An all-empty column (everything priced) is read as float NaN, so cast to
    # string before searching it.
    if ammonia["unpriced_boundary_components"].fillna("").astype(str).str.contains(
        "receiving storage", case=False, na=False
    ).any():
        raise AssertionError("Priced NH3 receiving storage remains labelled unpriced")
    expected_exclusions = "final H2 buffer; pressure regulation; burner modification"
    if not frame["common_downstream_exclusions"].eq(expected_exclusions).all():
        raise AssertionError("Routes do not use the same stated downstream exclusions")


def check_final_boundary_sensitivity() -> None:
    frame = pd.read_csv(RESULTS / "final_h2_boundary_sensitivity.csv")
    key = [
        "delivery_case",
        "finance_scenario",
        "substitution_pct",
        "plant",
        "boundary_case",
    ]
    if len(frame) != 288 or frame[key].drop_duplicates().shape[0] != 288:
        raise AssertionError("Final-H2 boundary sensitivity must contain 288 unique rows")
    ordered = frame.pivot_table(
        index=key[:-1],
        columns="boundary_case",
        values="post_boundary_eur_per_kg_useful_h2",
    )
    if not (
        ordered["CUSTODY_TRANSFER_BASE"]
        < ordered["BUFFER_6H_LOSS_0P5"]
    ).all() or not (
        ordered["BUFFER_6H_LOSS_0P5"]
        < ordered["BUFFER_24H_LOSS_2P0"]
    ).all():
        raise AssertionError("Final-H2 boundary sensitivity is not ordered")


def check_s2_scale_table() -> None:
    frame = pd.read_csv(RESULTS / "scale_spatial_best_site_table.csv")
    key = ["delivery_case", "substitution_pct", "plant"]
    if len(frame) != 24 or frame[key].drop_duplicates().shape[0] != 24:
        raise AssertionError("S2 scale table must contain 24 unique plant-route-scale rows")
    expected = {(route, pct) for route in ROUTES for pct in SUBSTITUTIONS}
    actual = set(
        frame[["delivery_case", "substitution_pct"]]
        .drop_duplicates()
        .itertuples(index=False, name=None)
    )
    if actual != expected:
        raise AssertionError("S2 scale table is incomplete")


def check_route_sensitivities() -> None:
    pipeline = pd.read_csv(RESULTS / "pipeline_cost_bounds.csv")
    pipeline_key = [
        "finance_scenario",
        "substitution_pct",
        "case",
        "plant",
    ]
    if len(pipeline) != 288 or pipeline[pipeline_key].drop_duplicates().shape[0] != 288:
        raise AssertionError("Pipeline sensitivity must contain 288 unique rows")
    ranking = pd.read_csv(RESULTS / "route_ranking_by_cracker_case.csv")
    ranking_key = [
        "finance_scenario",
        "substitution_pct",
        "cracker_case",
        "plant",
    ]
    if len(ranking) != 192 or ranking[ranking_key].drop_duplicates().shape[0] != 192:
        raise AssertionError("Route-ranking sensitivity must contain 192 unique rows")


def main() -> None:
    check_spatial_files()
    check_headline_table()
    check_final_boundary_sensitivity()
    check_s2_scale_table()
    check_route_sensitivities()
    print("PASS: Chapter 2 core package is complete (24 cases; 96 plant-level rows).")


if __name__ == "__main__":
    main()
