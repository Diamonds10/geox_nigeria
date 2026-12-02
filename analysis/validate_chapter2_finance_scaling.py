"""Compare a fully solved finance scenario with its CRF-scaled S2 counterpart.

Writes ``results/chapter2/finance_scaling_validation.csv`` with, per plant:
maximum relative production-cost deviation, maximum relative capacity
deviation, feasibility mismatches, whether the least-cost production site
agrees, and the least-cost production-cost difference. A plant passes when the
best site agrees, feasibility matches and the best-site cost differs by less
than ``TOLERANCE`` (relative).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "analysis"))
from derive_chapter2_finance_scenarios import RESOURCES, scaling_factor  # noqa: E402

OUTPUT = ROOT / "results" / "chapter2" / "finance_scaling_validation.csv"
TOLERANCE = 1e-3
CAPACITIES = ("solar capacity", "wind capacity", "electrolyzer capacity",
              "battery capacity", "H2 storage capacity")


def load(scenario: str, substitution: int, plant_type: str) -> list[dict]:
    """Load the merged surface, or merge the batches if they are newer.

    Snakemake merges batches only when a job slot is free, so the merged file
    can lag behind freshly solved batches. Comparing against a stale merged
    file would mix demand bases, so the batches are merged in memory instead.
    """
    import math

    import geopandas as gpd
    from merge_chapter2_plant_batches import merge_batches

    folder = RESOURCES / scenario / f"{substitution}pct"
    path = folder / f"hex_lc_NG_2023_{plant_type}.geojson"
    batches = sorted(
        (folder / "batches_12").glob(f"batch_*/hex_lc_NG_2023_{plant_type}.geojson"),
        key=lambda p: int(p.parent.name.split("_")[1]),
    )
    stale = not path.exists() or any(b.stat().st_mtime > path.stat().st_mtime for b in batches)
    if not stale:
        return [f["properties"] for f in json.loads(path.read_text())["features"]]
    if len(batches) != 12:
        raise FileNotFoundError(f"{folder}: expected 12 batch files, found {len(batches)}")
    base = gpd.read_file(RESOURCES / scenario / f"hex_water_NG_{plant_type}.geojson")
    merged = merge_batches(base, [gpd.read_file(b) for b in batches])
    rows = []
    for record in merged.drop(columns="geometry").to_dict("records"):
        rows.append({
            k: (None if isinstance(v, float) and math.isnan(v) else v)
            for k, v in record.items()
        })
    print(f"merged {len(batches)} fresh batches in memory for {scenario} {substitution}%")
    return rows


def compare(plant_type: str, scenario: str, substitution: int) -> list[dict]:
    factor = scaling_factor(plant_type, scenario)
    solved, base = load(scenario, substitution, plant_type), load("S2", substitution, plant_type)
    centres = [k[: -len(" production cost")] for k in solved[0] if k.endswith(" production cost")]
    rows = []
    for centre in centres:
        cost_dev = cap_dev = 0.0
        mismatches = 0
        best_solved = best_scaled = None
        for s, b in zip(solved, base):
            y, x = s[f"{centre} production cost"], b[f"{centre} production cost"]
            if (y is None) != (x is None):
                mismatches += 1
                continue
            if y is None:
                continue
            scaled = x * factor
            cost_dev = max(cost_dev, abs(y / scaled - 1))
            for cap in CAPACITIES:
                u, v = s.get(f"{centre} {cap}") or 0.0, b.get(f"{centre} {cap}") or 0.0
                cap_dev = max(cap_dev, abs(u - v) / max(abs(v), 1.0))
            if best_solved is None or y < best_solved[0]:
                best_solved = (y, s["h3_index"])
            if best_scaled is None or scaled < best_scaled[0]:
                best_scaled = (scaled, b["h3_index"])
        best_diff = abs(best_solved[0] / best_scaled[0] - 1)
        status = (
            "pass"
            if mismatches == 0 and best_solved[1] == best_scaled[1] and best_diff < TOLERANCE
            else "fail"
        )
        rows.append({
            "plant_type": plant_type, "scenario": scenario, "substitution_pct": substitution,
            "plant": centre, "crf_ratio": factor,
            "max_relative_cost_deviation": cost_dev,
            "max_relative_capacity_deviation": cap_dev,
            "feasibility_mismatches": mismatches,
            "best_site_solved": best_solved[1], "best_site_scaled": best_scaled[1],
            "best_site_cost_relative_difference": best_diff,
            "tolerance": TOLERANCE, "status": status,
        })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plant-type", required=True)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--substitution", type=int, required=True)
    args = parser.parse_args()
    rows = compare(args.plant_type, args.scenario, args.substitution)
    existing = []
    if OUTPUT.exists():
        with OUTPUT.open(newline="", encoding="utf-8") as handle:
            existing = [
                r for r in csv.DictReader(handle)
                if not (r["plant_type"] == args.plant_type and r["scenario"] == args.scenario
                        and int(r["substitution_pct"]) == args.substitution)
            ]
    with OUTPUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(existing + rows)
    for row in rows:
        print(f"{row['plant']}: cost dev {row['max_relative_cost_deviation']:.2e}, "
              f"capacity dev {row['max_relative_capacity_deviation']:.2e}, "
              f"best site {'same' if row['best_site_solved'] == row['best_site_scaled'] else 'DIFFERENT'}, "
              f"{row['status']}")


if __name__ == "__main__":
    main()
