"""Audited fixed-design 2030 solar/wind CAPEX revaluation (Chapter 2).

Replaces ``analysis/s2_2030_renewable_capex_sensitivity.py``, which read
pre-audit archives (``results/chapter2/S2/30pct``) and legacy cost constants.

Method (unchanged in principle): GeoX is not rerun. For every feasible hexagon
the audited solar and wind cost shares (``LC - solar portion`` and
``LC - wind portion``, i.e. capacity x CAPEX x CRF / annual demand, written by
``src/main/costs_by_component.py``) are scaled by the Allington et al. (2022)
Africa 2020-to-2030 CAPEX ratio. Capacities, other components, water and
transport are held fixed, and the least-cost hexagon is reselected among the
already-solved designs. Results are an upper bound on 2030 cost: a
re-optimisation could only lower it further.

Ammonia is reported per kg NH3 and as the change in the NH3 carrier chain per kg
useful H2 (x kg NH3 per kg useful H2). Reconversion, receiving-terminal and
other post-processed NH3 components are unaffected by renewable CAPEX and are
deliberately not recomputed here; add this delta to the audited NH3 total.

Limitation: the ratio is applied to the audited ``nature_2023_eur`` CAPEX,
which is a 2023 basis, while the source ratio spans 2020-2030. The reduction
may therefore be modestly overstated.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
RESULT_ROOT = ROOT / "results" / "chapter2"
OUTPUT = RESULT_ROOT / "renewable_capex_2030_sensitivity.csv"

SOURCE = (
    "Allington et al. (2022), Data in Brief / CCG Starter Kit, Africa projected "
    "renewable technology costs, Table 11, https://pmc.ncbi.nlm.nih.gov/articles/PMC8943422/"
)
SOURCE_USD_PER_KW = {"solar": (1378.0, 886.0), "wind": (1489.0, 1087.0)}
RATIO = {gen: new / old for gen, (old, new) in SOURCE_USD_PER_KW.items()}

RUNS = tuple(
    (delivery, product, "S2", substitution)
    for delivery, product in (("h2_25bar", "hydrogen"), ("nh3_carrier", "ammonia"))
    for substitution in ("30pct", "60pct", "100pct")
)


def components_path(delivery: str, product: str, scenario: str, substitution: str) -> Path:
    return (
        RESULT_ROOT / "nature_2023_eur" / delivery / scenario / substitution
        / f"hex_cost_components_NG_2023_{product}_nature_2023_eur_{delivery}_"
        f"{scenario}_R0_{substitution}.geojson"
    )


def nh3_per_useful_h2() -> dict[str, float]:
    core = pd.read_csv(RESULT_ROOT / "comparable_delivered_h2_core.csv")
    nh3 = core[core.delivery_case == "nh3_carrier"]
    return {
        row.plant.split()[0]: float(row.kg_nh3_per_kg_useful_h2)
        for row in nh3.itertuples()
        if row.finance_scenario == "S2"
    }


def centres(properties: dict) -> list[str]:
    suffix = " lowest cost"
    return [key[: -len(suffix)] for key in properties if key.endswith(suffix)]


def main() -> None:
    nh3_ratio = nh3_per_useful_h2()
    rows = []
    for delivery, product, scenario, substitution in RUNS:
        path = components_path(delivery, product, scenario, substitution)
        features = [f["properties"] for f in json.loads(path.read_text())["features"]]
        for centre in centres(features[0]):
            base_best = adjusted_best = None
            for p in features:
                total = p.get(f"{centre} lowest cost")
                if total is None:
                    continue
                solar = p.get(f"{centre} LC - solar portion") or 0.0
                wind = p.get(f"{centre} LC - wind portion") or 0.0
                delta = solar * (RATIO["solar"] - 1) + wind * (RATIO["wind"] - 1)
                record = (total, total + delta, delta, p["h3_index"], solar, wind)
                if base_best is None or total < base_best[0]:
                    base_best = record
                if adjusted_best is None or record[1] < adjusted_best[1]:
                    adjusted_best = record
            short = centre.split()[0]
            scale = nh3_ratio.get(short, 1.0) if product == "ammonia" else 1.0
            unit = "EUR/kg NH3" if product == "ammonia" else "EUR/kg H2"
            rows.append(
                {
                    "delivery_case": delivery,
                    "finance_scenario": scenario,
                    "substitution_pct": int(substitution.rstrip("pct")),
                    "plant": centre,
                    "commodity_unit": unit,
                    "base_best_h3_index": base_best[3],
                    "base_commodity_cost": base_best[0],
                    "base_solar_share": base_best[4],
                    "base_wind_share": base_best[5],
                    "revalued_same_site_commodity_cost": base_best[1],
                    "revalued_best_h3_index": adjusted_best[3],
                    "revalued_best_commodity_cost": adjusted_best[1],
                    "best_site_changed": adjusted_best[3] != base_best[3],
                    "change_commodity_cost": adjusted_best[1] - base_best[0],
                    "change_pct": 100 * (adjusted_best[1] / base_best[0] - 1),
                    "kg_nh3_per_kg_useful_h2": scale if product == "ammonia" else 0.0,
                    "change_eur_per_kg_useful_h2": (adjusted_best[1] - base_best[0]) * scale,
                    "solar_capex_ratio_2030_to_2020": RATIO["solar"],
                    "wind_capex_ratio_2030_to_2020": RATIO["wind"],
                    "method": "fixed-design revaluation of audited components; upper bound on 2030 cost",
                    "source": SOURCE,
                }
            )
    frame = pd.DataFrame(rows)
    frame.to_csv(OUTPUT, index=False, float_format="%.6f")
    print(f"Wrote {len(frame)} rows to {OUTPUT.relative_to(ROOT)}")
    print(
        frame[
            [
                "delivery_case", "substitution_pct", "plant", "base_commodity_cost",
                "revalued_best_commodity_cost", "change_pct",
                "change_eur_per_kg_useful_h2", "best_site_changed",
            ]
        ].round(3).to_string(index=False)
    )


if __name__ == "__main__":
    main()
