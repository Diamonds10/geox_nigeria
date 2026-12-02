"""Rank direct H2 against NH3-mediated H2 across the full core matrix.

The GeoX NH3 run delivers ammonia sized for the central 90% recovery
(``PURE_CENTRAL``). For other cracker cases the carrier chain per kg of useful
H2 is rescaled by the ratio of NH3 required:

    chain(case) = chain(PURE_CENTRAL) * 0.90 / (recovery(case) * (1 - loss(case)))

This is exact for production (linear LP, no active capacity bounds at the
selected site) and an approximation for road transport, whose truck count is
rounded per delivery. It is post-processing, not a GeoX re-run; ``CG_OPT`` in
particular combines 98% recovery, zero heat cost (integrated waste heat) and
no H2/N2 separation, and delivers cracked H2/N2 gas whose kiln use is
unvalidated. Direct-H2 values span the pipeline bounding cases.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
RESULT_ROOT = ROOT / "results" / "chapter2"
OUTPUT = RESULT_ROOT / "route_ranking_by_cracker_case.csv"
CENTRAL_RECOVERY = 0.90


def short(plant: str) -> str:
    return plant.split()[0]


def main() -> None:
    core = pd.read_csv(RESULT_ROOT / "comparable_delivered_h2_core.csv")
    nh3 = core[core.delivery_case == "nh3_carrier"]
    chain = {
        (r.finance_scenario, int(r.substitution_pct), short(r.plant)):
        r.carrier_chain_eur_per_kg_useful_h2
        for r in nh3.itertuples()
    }

    bounds = pd.read_csv(RESULT_ROOT / "pipeline_cost_bounds.csv")
    direct = {}
    for (scenario, substitution, plant), group in bounds.groupby(
        ["finance_scenario", "substitution_pct", "plant"]
    ):
        values = group.set_index("case")["delivered_eur_per_kg_h2"]
        direct[(scenario, int(substitution), short(plant))] = (
            float(values["nigeria_2023"]), float(values.min()), float(values.max())
        )

    cracker = pd.read_csv(RESULT_ROOT / "cracker_sensitivity.csv")
    terminal = pd.read_csv(RESULT_ROOT / "nh3_receiving_terminal_sensitivity.csv")

    rows = []
    for record in cracker.itertuples():
        plant = short(record.plant)
        key = (record.finance_scenario, int(record.substitution_pct), plant)
        recovery = record.recoverable_fraction_of_stoichiometric_h2 * (
            1 - record.upstream_handling_loss_fraction
        )
        nh3_chain = chain[key] * CENTRAL_RECOVERY / recovery
        terminal_cases = terminal[
            (terminal.plant == record.plant)
            & (terminal.cracker_case == record.cracker_case)
            & (terminal.finance_scenario == record.finance_scenario)
            & (terminal.substitution_pct == record.substitution_pct)
        ].set_index("terminal_case")["terminal_eur_per_kg_useful_h2"]
        terminal_central = float(terminal_cases["TERMINAL_CENTRAL"])
        terminal_low = float(terminal_cases.min())
        terminal_high = float(terminal_cases.max())
        before_terminal = nh3_chain + record.total_reconversion_eur_per_kg_useful_h2
        nh3_total = before_terminal + terminal_central
        nh3_low = before_terminal + terminal_low
        nh3_high = before_terminal + terminal_high
        central, low, high = direct[key]
        if nh3_high < low:
            verdict = "nh3_cheaper_across_pipeline_and_terminal_bounds"
        elif nh3_low > high:
            verdict = "direct_h2_cheaper_across_pipeline_and_terminal_bounds"
        else:
            verdict = "depends_on_pipeline_or_terminal_case"
        rows.append(
            {
                "plant": record.plant,
                "finance_scenario": record.finance_scenario,
                "substitution_pct": int(record.substitution_pct),
                "cracker_case": record.cracker_case,
                "product_boundary": record.product_boundary,
                "effective_recovery": round(recovery, 6),
                "nh3_carrier_chain_eur_per_kg_useful_h2": nh3_chain,
                "reconversion_eur_per_kg_useful_h2": record.total_reconversion_eur_per_kg_useful_h2,
                "receiving_terminal_central_eur_per_kg_useful_h2": terminal_central,
                "nh3_total_eur_per_kg_useful_h2": nh3_total,
                "nh3_min_across_terminal_cases": nh3_low,
                "nh3_max_across_terminal_cases": nh3_high,
                "direct_h2_core_nigeria_eur_per_kg": central,
                "direct_h2_min_across_pipeline_cases": low,
                "direct_h2_max_across_pipeline_cases": high,
                "ranking": verdict,
                "central_margin_vs_cheapest_direct_eur_per_kg_useful_h2": (
                    low - nh3_total
                ),
                "method": "post-processed recovery rescaling of the PURE_CENTRAL GeoX NH3 run",
            }
        )
    frame = pd.DataFrame(rows)
    frame.to_csv(OUTPUT, index=False, float_format="%.6f")
    print(f"Wrote {len(frame)} rows to {OUTPUT.relative_to(ROOT)}")
    print(
        frame.pivot_table(
            index=["finance_scenario", "substitution_pct", "plant"],
            columns="cracker_case",
            values="nh3_total_eur_per_kg_useful_h2",
        ).round(3).to_string()
    )
    print(
        frame.pivot(
            index=["finance_scenario", "substitution_pct", "plant"],
            columns="cracker_case",
            values="ranking",
        ).to_string()
    )


if __name__ == "__main__":
    main()
