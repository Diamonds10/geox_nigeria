"""Bound direct-H2 delivered cost against pipeline-cost and pipeline-length cases.

Production and water costs are taken unchanged from the archived GeoX surfaces
(transport is post-processed over production, so no re-optimisation is
needed). Pipeline cost is recomputed with ``functions.pipeline_costs`` for each
EHB (2021) CAPEX case; trucking cost is taken from the archived 500-bar
tube-trailer calculation. Cases:

- ``nigeria_2023``: Nigerian gas-trunkline-derived construction proxy used by
  the core workflow.
- ``ehb_low`` / ``ehb_central`` / ``ehb_high``: EHB Table 2 new-pipeline CAPEX
  range; least-cost of pipeline and trucking at each hexagon.
- ``pipeline_max_200km``: EHB central CAPEX, but pipelines only where the
  route is <= 200 km, the distance EHB describes as typical for small
  pipelines; trucking otherwise.
- ``trucking_only``: no pipeline construction.

The plant's own hexagon keeps GeoX's zero-transport convention in every case.
Results are a screening sensitivity: EHB costs describe European transmission
infrastructure, not Nigerian single-customer pipelines.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "main"))
import functions  # noqa: E402
from functions import pipeline_costs  # noqa: E402

_READ_EXCEL = pd.read_excel
_EXCEL_CACHE: dict = {}


def _cached_read_excel(path, *args, **kwargs):
    # pipeline_costs() rereads its workbook on every call; cache the parsed
    # sheets so the bounding loop calls the unmodified model function quickly.
    key = (str(path), repr(args), repr(sorted(kwargs.items())))
    if key not in _EXCEL_CACHE:
        _EXCEL_CACHE[key] = _READ_EXCEL(path, *args, **kwargs)
    return _EXCEL_CACHE[key].copy()


functions.pd.read_excel = _cached_read_excel

RESULT_ROOT = ROOT / "results" / "chapter2"
PIPELINE_DIR = ROOT / "parameters" / "chapter2" / "pipeline_corrected"
OUTPUT = RESULT_ROOT / "pipeline_cost_bounds.csv"
EHB_SMALL_PIPELINE_TYPICAL_MAX_KM = 200.0
RUNS = tuple(
    ("h2_25bar", scenario, substitution)
    for scenario in ("S1", "S2", "S3", "S4")
    for substitution in ("30pct", "60pct", "100pct")
)
CASES = {
    "nigeria_2023": ("hydrogen_pipeline_parameters_nigeria_2023.xlsx", None, True),
    "ehb_low": ("hydrogen_pipeline_parameters_ehb2021_low.xlsx", None, True),
    "ehb_central": ("hydrogen_pipeline_parameters_ehb2021_central.xlsx", None, True),
    "ehb_high": ("hydrogen_pipeline_parameters_ehb2021_high.xlsx", None, True),
    "pipeline_max_200km": (
        "hydrogen_pipeline_parameters_nigeria_2023.xlsx",
        EHB_SMALL_PIPELINE_TYPICAL_MAX_KM,
        True,
    ),
    "trucking_only": ("hydrogen_pipeline_parameters_nigeria_2023.xlsx", None, False),
}


def run_path(delivery: str, scenario: str, substitution: str) -> Path:
    return (
        RESULT_ROOT / "nature_2023_eur" / delivery / scenario / substitution
        / f"hex_total_cost_NG_2023_hydrogen_nature_2023_eur_{delivery}_"
        f"{scenario}_R0_{substitution}.geojson"
    )


def country_inputs(scenario: str) -> tuple[float, float]:
    params = pd.read_excel(
        ROOT / "parameters" / "NG" / "hydrogen" / f"country_parameters_{scenario}.xlsx"
    ).iloc[0]
    return (
        float(params["Electricity price (euros/kWh)"]),
        float(params["Infrastructure interest rate"]),
    )


def demand(delivery: str, substitution: str) -> pd.Series:
    suffix = "_25bar" if delivery == "h2_25bar" else ""
    return pd.read_excel(
        ROOT / "parameters" / "NG" / "hydrogen"
        / f"demand_parameters_{substitution}{suffix}.xlsx",
        index_col="Demand center",
    )["Annual demand [kg/a]"].astype(float)


def best_for_case(features, centre, quantity, workbook, max_km, allow_pipe,
                  elec, interest):
    best = None
    for feature in features:
        p = feature["properties"]
        production = p.get(f"{centre} production cost")
        if production is None:
            continue
        base = production + p["Lowest water cost"]
        distance = float(p[f"{centre} distance to demand (km)"])
        if p[f"{centre} pipeline size"] == "local":
            total, mode, size = base, "local", "local"
        else:
            options = [(p[f"{centre} trucking total cost"], "trucking", "")]
            if allow_pipe and (max_km is None or distance <= max_km):
                annual, size = pipeline_costs(
                    distance, quantity, elec, workbook, interest, "euros"
                )
                options.append((base + annual / quantity, "pipeline", size))
            total, mode, size = min(options, key=lambda item: item[0])
        if best is None or total < best["delivered_eur_per_kg_h2"]:
            best = {
                "delivered_eur_per_kg_h2": total,
                "best_h3_index": p["h3_index"],
                "selected_transport_mode": mode,
                "pipeline_size_if_pipeline": size if mode == "pipeline" else "",
                "distance_km": distance,
                "production_eur_per_kg_h2": production,
            }
    return best


def nh3_reference() -> dict[tuple[str, int, str], float]:
    core = pd.read_csv(RESULT_ROOT / "comparable_delivered_h2_core.csv")
    nh3 = core[core.delivery_case == "nh3_carrier"]
    return {
        (row.finance_scenario, int(row.substitution_pct), row.plant): float(
            row.total_eur_per_kg_useful_h2
        )
        for row in nh3.itertuples()
    }


def main() -> None:
    nh3 = nh3_reference()
    rows = []
    for delivery, scenario, substitution in RUNS:
        features = json.loads(
            run_path(delivery, scenario, substitution).read_text(encoding="utf-8")
        )["features"]
        elec, interest = country_inputs(scenario)
        quantities = demand(delivery, substitution)
        for case, (workbook_name, max_km, allow_pipe) in CASES.items():
            workbook = PIPELINE_DIR / workbook_name
            for centre, quantity in quantities.items():
                best = best_for_case(
                    features, centre, quantity, workbook, max_km, allow_pipe,
                    elec, interest,
                )
                row = {
                    "delivery_case": delivery,
                    "finance_scenario": scenario,
                    "substitution_pct": int(substitution.rstrip("pct")),
                    "case": case,
                    "plant": centre,
                    **best,
                }
                reference = nh3.get(
                    (scenario, int(substitution.rstrip("pct")), centre)
                )
                row["nh3_pure_central_eur_per_kg_useful_h2"] = reference
                row["preferred_route_vs_nh3_pure_central"] = (
                    "direct_h2"
                    if best["delivered_eur_per_kg_h2"] < reference
                    else "nh3"
                )
                rows.append(row)
    frame = pd.DataFrame(rows)
    frame.to_csv(OUTPUT, index=False, float_format="%.6f")
    print(f"Wrote {len(frame)} rows to {OUTPUT.relative_to(ROOT)}")
    print(
        frame.pivot_table(
            index=["substitution_pct", "plant"], columns="case",
            values="delivered_eur_per_kg_h2",
        ).round(3).to_string()
    )


if __name__ == "__main__":
    main()
