"""Split the rise in direct-H2 transport cost from 6.4% (S4) to 16.3% (S1) into a rate
effect (same sites, transport assets annualised at the higher rate) and a site effect
(supply moving to other sites), averaged over both orderings (Shapley split).

Output: results/chapter2/transport_finance_decomposition_S4_S1.csv
"""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results" / "chapter2"


def transport(frames: dict, scenario: str, plant: str, hexagon: str, mode: str) -> float:
    row = frames[scenario].loc[hexagon]
    value = row[f"{plant} {mode} transport and conversion costs"]
    if mode == "trucking":
        value += row[f"{plant} road construction costs"]
    return float(value)


def main() -> None:
    core = pd.read_csv(RESULTS / "comparable_delivered_h2_core.csv")
    core = core[(core.delivery_case == "h2_25bar") & (core.substitution_pct == 30)]
    frames = {s: gpd.read_file(ROOT / core[core.finance_scenario == s].source_file.iloc[0]).set_index("h3_index")
              for s in ("S4", "S1")}
    rows = []
    for plant in core.plant.unique():
        low = core[(core.finance_scenario == "S4") & (core.plant == plant)].iloc[0]
        high = core[(core.finance_scenario == "S1") & (core.plant == plant)].iloc[0]
        rows.append({
            "plant": plant,
            "low_rate_low_site": transport(frames, "S4", plant, low.best_h3_index, low.selected_transport_mode),
            "high_rate_low_site": transport(frames, "S1", plant, low.best_h3_index, low.selected_transport_mode),
            "low_rate_high_site": transport(frames, "S4", plant, high.best_h3_index, high.selected_transport_mode),
            "high_rate_high_site": transport(frames, "S1", plant, high.best_h3_index, high.selected_transport_mode),
        })
    d = pd.DataFrame(rows)
    mean = d.drop(columns="plant").mean()
    total = mean.high_rate_high_site - mean.low_rate_low_site
    rate = ((mean.high_rate_low_site - mean.low_rate_low_site) + (mean.high_rate_high_site - mean.low_rate_high_site)) / 2
    d = pd.concat([d, pd.DataFrame([{"plant": "Four-plant average", **mean.to_dict(),
                                     "increase_pct": 100 * total / mean.low_rate_low_site,
                                     "rate_effect_share": rate / total, "site_effect_share": 1 - rate / total}])])
    d.to_csv(RESULTS / "transport_finance_decomposition_S4_S1.csv", index=False)
    print(d.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
