"""Bound common cement-site H2 buffering and final delivery losses."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results" / "chapter2"
H2_LHV_MWH_PER_KG = 0.120 / 3.6
STORAGE_CAPEX_EUR_PER_MWH = float(
    pd.read_csv(
        ROOT
        / "parameters"
        / "chapter2"
        / "nature_2023_eur"
        / "hydrogen"
        / "stores.csv",
        index_col="name",
    ).loc["Compressed H2 Store", "capital_cost"]
)


def crf(rate: float, lifetime: float) -> float:
    return rate * (1 + rate) ** lifetime / ((1 + rate) ** lifetime - 1)


def main() -> None:
    core = pd.read_csv(RESULTS / "comparable_delivered_h2_core.csv")
    cases = pd.read_csv(
        ROOT / "parameters" / "NG" / "hydrogen" / "final_boundary_scenarios.csv"
    )
    finance: dict[tuple[str, str], tuple[float, float]] = {}
    for delivery_case, pathway in (
        ("h2_25bar", "hydrogen"),
        ("nh3_carrier", "ammonia"),
    ):
        for scenario in ("S1", "S2", "S3", "S4"):
            country = pd.read_excel(
                ROOT
                / "parameters"
                / "NG"
                / pathway
                / f"country_parameters_{scenario}.xlsx"
            ).iloc[0]
            finance[(delivery_case, scenario)] = (
                float(country["Plant interest rate"]),
                float(country["Plant lifetime (years)"]),
            )
    rows: list[dict] = []
    for result in core.itertuples(index=False):
        rate, lifetime = finance[(result.delivery_case, result.finance_scenario)]
        capital_recovery = crf(rate, lifetime)
        for case in cases.itertuples(index=False):
            buffer_adder = (
                STORAGE_CAPEX_EUR_PER_MWH
                * capital_recovery
                * float(case.buffer_hours)
                * H2_LHV_MWH_PER_KG
                / 8760
            )
            loss = float(case.final_delivery_loss_fraction)
            delivered = float(result.total_eur_per_kg_useful_h2)
            adjusted = delivered / (1 - loss) + buffer_adder
            rows.append(
                {
                    "delivery_case": result.delivery_case,
                    "finance_scenario": result.finance_scenario,
                    "substitution_pct": int(result.substitution_pct),
                    "plant": result.plant,
                    "boundary_case": case.case,
                    "base_custody_transfer_eur_per_kg_useful_h2": delivered,
                    "buffer_hours": float(case.buffer_hours),
                    "final_delivery_loss_fraction": loss,
                    "buffer_capex_eur_per_mwh_h2": STORAGE_CAPEX_EUR_PER_MWH,
                    "buffer_annualised_eur_per_kg_useful_h2": buffer_adder,
                    "post_boundary_eur_per_kg_useful_h2": adjusted,
                    "post_boundary_adder_eur_per_kg_useful_h2": adjusted - delivered,
                    "plant_interest_rate": rate,
                    "plant_lifetime_years": lifetime,
                    "interpretation": case.interpretation,
                    "evidence_status": case.evidence_status,
                    "pressure_regulation_and_burner_treatment": (
                        "excluded common cement-site integration equipment; no "
                        "route preference inferred from this exclusion"
                    ),
                }
            )
    output = RESULTS / "final_h2_boundary_sensitivity.csv"
    pd.DataFrame(rows).to_csv(output, index=False)
    print(f"Wrote {len(rows)} rows to {output.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
