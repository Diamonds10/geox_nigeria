"""Build the Africa cement context tables for Figure 1 from their primary sources.

1. africa_cement_country_latest.csv: hydraulic cement production for all 54
   African states, using the USGS 2024 Minerals Yearbook value where reported
   and otherwise the latest earlier USGS yearbook value, with the year kept.
   Installed cement capacity per country is added from the Global Energy
   Monitor (GEM) Global Cement and Concrete Tracker, July 2026 (V1), CC BY 4.0.
2. africa_cement_groups_gem2026.csv: operating cement capacity by controlling
   group. Each operating plant is assigned in full to the named parent holding
   at least 50% (or the only named parent); otherwise to its operating owner.
   Four documented changes of control since the GEM parent records were made
   are applied (OWNERSHIP_UPDATES below).
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "parameters" / "chapter2" / "africa_context"
GEM_FILE = DATA / "Plant-level data - Global Cement and Concrete Tracker - July 2026 - Standard Copy V1.xlsx"
CAP = "Cement capacity (million metric tonnes per annum)"
OPERATING = {"operating", "operating pre-retirement"}
GENERIC = ("small shareholder", "unknown", "natural person")

# Countries without a 2024 USGS value: latest earlier USGS yearbook value.
EARLIER_USGS = {
    "South Africa": (12.0, 2022, "estimated",
                     "https://pubs.usgs.gov/myb/vol3/2022/myb3-2022-south-africa.xlsx",
                     "Hydraulic cement sales, USGS estimate"),
    "Malawi": (0.243075, 2019, "reported",
               "https://pubs.usgs.gov/myb/vol3/2019/myb3-2019-malawi.xlsx", ""),
    "Botswana": (0.0, 2019, "reported",
                 "https://pubs.usgs.gov/myb/vol3/2019/myb3-2019-botswana.xlsx",
                 "USGS reports no output in 2019 after 1 kt in 2018; Matsiloje plant idle"),
}

# Completed changes of control not reflected in the GEM parent field.
OWNERSHIP_UPDATES = {
    "Lafarge Africa PLC": ("Huaxin Cement Co Ltd",
                           "Huaxin acquired Holcim's 83.81% holding, completed 29 Aug 2025",
                           "https://www.holcim.com/media/media-releases/nigeria-divestment"),
    "Chilanga Cement PLC": ("Huaxin Cement Co Ltd",
                            "Chilanga became a Huaxin subsidiary in 2021",
                            "https://en.huaxincem.com/list/5.html"),
    "Bamburi Cement PLC": ("Amsons Group",
                           "Amsons acquired Holcim's 58.6% holding, completed 20 Dec 2024",
                           "https://www.holcim.com/sites/holcim/files/docs/mr_kenya-divestment-closed_20241219-final.pdf"),
    "Ciments du Maroc SA": ("Heidelberg Materials AG",
                            "Heidelberg Materials retained a 54.6% controlling holding after its 2019 placement",
                            "https://www.heidelbergmaterials.com/en/pr-21-02-2019"),
}

# GEM country names that differ from the USGS register names.
GEM_TO_REGISTER = {
    "Republic of the Congo": "Congo", "DR Congo": "Dem. Rep. Congo", "Eswatini": "eSwatini",
    "South Sudan": "S. Sudan", "Central African Republic": "Central African Rep.",
    "Western Sahara": "Morocco", "São Tomé and Príncipe": "Sao Tome and Principe",
    "The Gambia": "Gambia",
}
# Non-sovereign territories in GEM's Africa region (French overseas departments).
NOT_STATES = {"Réunion", "Mayotte"}


def parse_parent(text: str) -> list[tuple[str, float | None]]:
    parts = []
    for part in str(text).split(";"):
        m = re.match(r"\s*(.*?)\s*(?:\[([\d.]+|unknown)%\])?\s*$", part)
        share = float(m[2]) if m[2] not in (None, "unknown") else None
        parts.append((m[1].strip(), share))
    return parts


def controller(row: pd.Series) -> str:
    holders = parse_parent(row.Parent)
    named = [(n, s) for n, s in holders if n and not n.startswith(GENERIC)]
    majority = [(n, s) for n, s in named if s is not None and s >= 50]
    if majority:
        return max(majority, key=lambda x: x[1])[0]
    generic_majority = any(s is not None and s >= 50 for n, s in holders if n.startswith(GENERIC))
    if len(named) == 1 and not generic_majority:
        return named[0][0]
    return parse_parent(row["Owner (English)"])[0][0]


def load_gem() -> pd.DataFrame:
    gem = pd.read_excel(GEM_FILE, sheet_name="Final data")
    gem = gem[gem.Region.eq("Africa") & gem["Operating status"].isin(OPERATING)
              & ~gem["Country/area"].isin(NOT_STATES)].copy()
    gem["capacity_mt"] = pd.to_numeric(gem[CAP], errors="coerce")
    gem["gem_controller"] = gem.apply(controller, axis=1)
    gem["group"] = gem.gem_controller.map(lambda c: OWNERSHIP_UPDATES.get(c, (c, "", ""))[0])
    gem["country"] = gem["Country/area"].replace(GEM_TO_REGISTER)
    return gem


def build_countries(gem: pd.DataFrame) -> pd.DataFrame:
    reg = pd.read_csv(DATA / "africa_cement_2024.csv")
    rows = []
    for r in reg.itertuples():
        if pd.notna(r.cement_production_2024_mt):
            rows.append((r.country, r.cement_production_2024_mt, 2024, r.data_status, r.source,
                         r.coverage_note if isinstance(r.coverage_note, str) else ""))
        elif r.country in EARLIER_USGS:
            value, year, status, source, note = EARLIER_USGS[r.country]
            rows.append((r.country, value, year, status, source, note))
        else:
            rows.append((r.country, None, None, "no USGS value", r.source,
                         "No hydraulic-cement value in USGS yearbooks 2016-2024"))
    out = pd.DataFrame(rows, columns=["country", "production_mt", "production_year",
                                      "data_status", "source", "note"])
    cap = gem.groupby("country").capacity_mt.sum().round(2)
    unmatched = set(cap.index) - set(out.country)
    if unmatched:
        raise ValueError(f"GEM countries not in the register: {sorted(unmatched)}")
    out["gem_capacity_mt"] = out.country.map(cap).fillna(0.0)
    return out


def build_groups(gem: pd.DataFrame) -> pd.DataFrame:
    total = gem.capacity_mt.sum()
    g = gem.groupby("group").agg(
        capacity_mt=("capacity_mt", "sum"),
        plants=("capacity_mt", "size"),
        countries=("country", lambda s: "; ".join(sorted(set(s)))),
        nigeria_capacity_mt=("capacity_mt", lambda s: s[gem.loc[s.index, "country"].eq("Nigeria")].sum()),
    ).sort_values("capacity_mt", ascending=False)
    g["share_of_africa_pct"] = 100 * g.capacity_mt / total
    g["ownership_note"] = [
        "; ".join(note for old, (new, note, source) in OWNERSHIP_UPDATES.items()
                  if new == grp and old in set(gem.loc[gem.group.eq(grp), "gem_controller"]))
        for grp in g.index
    ]
    g["ownership_source"] = [
        "; ".join(source for old, (new, note, source) in OWNERSHIP_UPDATES.items()
                  if new == grp and old in set(gem.loc[gem.group.eq(grp), "gem_controller"]))
        for grp in g.index
    ]
    return g.round(2).reset_index()


def main() -> None:
    gem = load_gem()
    countries = build_countries(gem)
    groups = build_groups(gem)
    countries.to_csv(DATA / "africa_cement_country_latest.csv", index=False)
    groups.to_csv(DATA / "africa_cement_groups_gem2026.csv", index=False)
    reported = countries.production_mt.notna()
    print(f"Countries with a USGS value: {reported.sum()} of {len(countries)}; "
          f"production {countries.production_mt.sum():.1f} Mt; "
          f"GEM operating capacity {gem.capacity_mt.sum():.1f} Mt in {len(gem)} plants")
    print(countries.sort_values("production_mt", ascending=False).head(8).to_string(index=False))
    print(groups.head(10)[["group", "capacity_mt", "share_of_africa_pct", "nigeria_capacity_mt"]].to_string(index=False))


if __name__ == "__main__":
    main()
