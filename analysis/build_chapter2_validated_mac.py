"""Build strict fuel-counterfactual and MAC results from validated core runs."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D


ROOT = Path(__file__).resolve().parent.parent
RESULT_ROOT = ROOT / "results" / "chapter2"
PLOT_ROOT = ROOT / "plots" / "chapter2" / "archive" / "retired_audited_final"
H2_LHV_GJ_PER_KG = 0.120
PRICE_COLUMNS = {
    "low": "weighted_price_low_eur_per_gj_lhv",
    "central": "weighted_price_central_eur_per_gj_lhv",
    "high": "weighted_price_high_eur_per_gj_lhv",
}


def load_inputs() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    pathways = pd.read_csv(RESULT_ROOT / "comparable_delivered_h2_core.csv")
    demands = pd.read_csv(RESULT_ROOT / "cement_demand_baseline.csv")
    fuels = pd.read_csv(RESULT_ROOT / "fuel_counterfactual_summary.csv")
    pathways = pathways[
        (pathways["technology_case"] == "nature_2023_eur")
        & (pathways["finance_scenario"] == "S2")
        & pathways["result_status"].isin(["simulated", "analytically scaled"])
    ].copy()
    demands = demands[demands["production_basis"] == "nameplate"].copy()
    if pathways.empty:
        raise ValueError("No validated revised-boundary pathway results")
    return pathways, demands, fuels


def build_mac_rows() -> pd.DataFrame:
    pathways, demands, fuels = load_inputs()
    demand_lookup = demands.set_index(["plant", "substitution_pct"])
    rows: list[dict] = []
    for pathway in pathways.itertuples(index=False):
        key = (pathway.plant, int(pathway.substitution_pct))
        if key not in demand_lookup.index:
            raise ValueError(f"Missing demand basis for {key}")
        demand = demand_lookup.loc[key]
        h2_demand = float(demand["h2_demand_kg_per_year"])
        displaced_heat = float(demand["substituted_heat_gj_per_year"])
        if not np.isclose(
            displaced_heat,
            h2_demand * H2_LHV_GJ_PER_KG,
            rtol=0,
            atol=1.0,
        ):
            raise ValueError(f"LHV energy mismatch for {key}")
        delivered_h2 = float(pathway.total_eur_per_kg_useful_h2)
        pathway_annual_cost = delivered_h2 * h2_demand
        for fuel in fuels.itertuples(index=False):
            if (
                fuel.counterfactual == "dangote_2023_proxy"
                and demand["company"] != "Dangote Cement"
            ):
                continue
            emission_factor = float(
                fuel.weighted_combustion_ef_tco2_per_gj_lhv
            )
            avoided = displaced_heat * emission_factor
            for price_case, price_column in PRICE_COLUMNS.items():
                fuel_price = float(getattr(fuel, price_column))
                displaced_fuel_cost = displaced_heat * fuel_price
                incremental_cost = pathway_annual_cost - displaced_fuel_cost
                clinker_output = float(demand["clinker_output_t_per_year"])
                cement_output = float(demand["cement_output_t_per_year"])
                rows.append(
                    {
                        "technology_case": pathway.technology_case,
                        "finance_scenario": pathway.finance_scenario,
                        "weather_year": int(pathway.weather_year),
                        "delivery_case": pathway.delivery_case,
                        "route": pathway.route,
                        "plant": pathway.plant,
                        "company": demand["company"],
                        "production_basis": "nameplate",
                        "substitution_pct": int(pathway.substitution_pct),
                        "counterfactual": fuel.counterfactual,
                        "fuel_price_case": price_case,
                        "delivered_eur_per_kg_useful_h2": delivered_h2,
                        "delivered_eur_per_gj_h2_lhv": (
                            delivered_h2 / H2_LHV_GJ_PER_KG
                        ),
                        "delivered_eur_per_t_useful_h2": delivered_h2 * 1000,
                        "annual_useful_h2_kg": h2_demand,
                        "substituted_heat_gj_per_year_lhv": displaced_heat,
                        "h2_kg_per_t_clinker": h2_demand / clinker_output,
                        "pathway_cost_eur_per_t_clinker": (
                            pathway_annual_cost / clinker_output
                        ),
                        "pathway_cost_eur_per_t_cement": (
                            pathway_annual_cost / cement_output
                        ),
                        "pathway_annual_cost_eur": pathway_annual_cost,
                        "displaced_fuel_price_eur_per_gj_lhv": fuel_price,
                        "displaced_fuel_annual_cost_eur": displaced_fuel_cost,
                        "displaced_fuel_cost_eur_per_t_clinker": (
                            displaced_fuel_cost / clinker_output
                        ),
                        "combustion_ef_tco2_per_gj_lhv": emission_factor,
                        "combustion_co2_avoided_t_per_year": avoided,
                        "combustion_co2_avoided_t_per_t_clinker": (
                            avoided / clinker_output
                        ),
                        "incremental_annual_cost_eur": incremental_cost,
                        "incremental_cost_eur_per_t_clinker": (
                            incremental_cost / clinker_output
                        ),
                        "mac_eur_per_tco2_combustion": incremental_cost / avoided,
                        "remaining_calcination_co2_t_per_year_default": (
                            clinker_output * 0.52
                        ),
                        "emissions_boundary": (
                            "avoided kiln-fuel combustion CO2 only; excludes "
                            "calcination, construction, upstream fuel emissions, "
                            "H2 leakage, and NH3 slip"
                        ),
                        "pathway_source_file": pathway.source_file,
                        "fuel_scope_note": fuel.scope_note,
                    }
                )
    return pd.DataFrame(rows)


def build_summary(rows: pd.DataFrame) -> pd.DataFrame:
    central = rows[rows["fuel_price_case"] == "central"].copy()
    group_columns = [
        "delivery_case",
        "route",
        "substitution_pct",
        "counterfactual",
    ]
    summaries: list[dict] = []
    for key, group in central.groupby(group_columns, sort=True):
        incremental = group["incremental_annual_cost_eur"].sum()
        avoided = group["combustion_co2_avoided_t_per_year"].sum()
        all_price_cases = rows[
            (rows["delivery_case"] == key[0])
            & (rows["route"] == key[1])
            & (rows["substitution_pct"] == key[2])
            & (rows["counterfactual"] == key[3])
        ]
        mac_by_price = {
            price_case: (
                frame["incremental_annual_cost_eur"].sum()
                / frame["combustion_co2_avoided_t_per_year"].sum()
            )
            for price_case, frame in all_price_cases.groupby("fuel_price_case")
        }
        summaries.append(
            {
                "delivery_case": key[0],
                "route": key[1],
                "substitution_pct": key[2],
                "counterfactual": key[3],
                "plant_count": group["plant"].nunique(),
                "annual_useful_h2_kg": group["annual_useful_h2_kg"].sum(),
                "combustion_co2_avoided_mt_per_year": avoided / 1e6,
                "pathway_annual_cost_billion_eur": (
                    group["pathway_annual_cost_eur"].sum() / 1e9
                ),
                "displaced_fuel_annual_cost_million_eur": (
                    group["displaced_fuel_annual_cost_eur"].sum() / 1e6
                ),
                "incremental_annual_cost_billion_eur": incremental / 1e9,
                "portfolio_mac_central_eur_per_tco2": incremental / avoided,
                "portfolio_mac_low_fuel_price_eur_per_tco2": mac_by_price["low"],
                "portfolio_mac_high_fuel_price_eur_per_tco2": mac_by_price["high"],
                "plant_mac_min_eur_per_tco2": group[
                    "mac_eur_per_tco2_combustion"
                ].min(),
                "plant_mac_max_eur_per_tco2": group[
                    "mac_eur_per_tco2_combustion"
                ].max(),
                "interpretation": (
                    "Portfolio MAC is total incremental annual cost divided by "
                    "total avoided combustion CO2; it is not divided by lifetime."
                ),
            }
        )
    return pd.DataFrame(summaries)


def lifecycle_status() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "component": "renewable H2 construction and upstream supply",
                "core_treatment": "excluded",
                "quantified_sensitivity": "no",
                "reason": "No harmonised location- and technology-matched lifecycle inventory in the current evidence package.",
            },
            {
                "component": "incumbent fuel extraction and transport",
                "core_treatment": "excluded",
                "quantified_sensitivity": "no",
                "reason": "No plant-specific Nigerian supply-chain inventory consistent across petcoke, coal, and gas.",
            },
            {
                "component": "hydrogen leakage",
                "core_treatment": "excluded",
                "quantified_sensitivity": "no",
                "reason": "Delivery-specific leakage rate and agreed climate-characterisation factor are absent.",
            },
            {
                "component": "ammonia slip and NOx",
                "core_treatment": "excluded",
                "quantified_sensitivity": "no",
                "reason": "Kiln-specific slip, burner, and abatement performance are not established.",
            },
        ]
    )


def make_figure(rows: pd.DataFrame) -> None:
    central = rows[rows["fuel_price_case"] == "central"].copy()
    cases = sorted(
        central[["delivery_case", "substitution_pct"]]
        .drop_duplicates()
        .itertuples(index=False, name=None),
        key=lambda item: (item[0] != "h2_25bar", item[1]),
    )
    labels = {
        "petcoke_benchmark": "Petcoke",
        "coal_benchmark": "Coal",
        "natural_gas_benchmark": "Natural gas",
        "dangote_2023_proxy": "Dangote proxy",
    }
    colours = {
        "petcoke_benchmark": "#5b5b5b",
        "coal_benchmark": "#8a6f47",
        "natural_gas_benchmark": "#2a7f9e",
        "dangote_2023_proxy": "#2f855a",
    }
    markers = {
        "h2_25bar": "o",
        "nh3_carrier": "s",
    }
    fig, axes = plt.subplots(1, len(cases), figsize=(12, 4.8), sharey=True)
    axes = np.atleast_1d(axes)
    for ax, (delivery_case, substitution) in zip(axes, cases):
        selected = central[
            (central["delivery_case"] == delivery_case)
            & (central["substitution_pct"] == substitution)
        ]
        order = [name for name in labels if name in set(selected["counterfactual"])]
        positions = {name: index for index, name in enumerate(order)}
        for fuel, group in selected.groupby("counterfactual"):
            ax.scatter(
                group["mac_eur_per_tco2_combustion"],
                np.repeat(positions[fuel], len(group)),
                color=colours[fuel],
                marker=markers[delivery_case],
                s=42,
            )
        ax.set_yticks(range(len(order)), [labels[name] for name in order])
        title_route = "Direct H2" if delivery_case == "h2_25bar" else "NH3 carrier"
        ax.set_title(f"{title_route}, {substitution}%")
        ax.set_xlabel("MAC (EUR/tCO2 avoided)")
        ax.grid(axis="x", color="#dddddd", linewidth=0.8)
        ax.spines[["top", "right"]].set_visible(False)
    fig.legend(
        handles=[
            Line2D([0], [0], marker="o", linestyle="None", color="#333333", label="Direct H2"),
            Line2D([0], [0], marker="s", linestyle="None", color="#333333", label="NH3 carrier"),
        ],
        loc="upper center",
        ncol=2,
        frameon=False,
    )
    fig.text(
        0.5,
        0.02,
        "Central provisional fuel prices; points are plants. Combustion CO2 boundary only.",
        ha="center",
        fontsize=8.5,
        color="#444444",
    )
    fig.tight_layout(rect=(0, 0.07, 1, 0.91))
    PLOT_ROOT.mkdir(parents=True, exist_ok=True)
    fig.savefig(PLOT_ROOT / "validated_mac_fuel_counterfactuals.png", dpi=300)
    fig.savefig(PLOT_ROOT / "validated_mac_fuel_counterfactuals.pdf")
    plt.close(fig)


def build_abatement_summary_and_figure() -> pd.DataFrame:
    baseline = pd.read_csv(RESULT_ROOT / "combustion_abatement_baseline.csv")
    summary = (
        baseline.groupby(
            ["production_basis", "substitution_pct", "counterfactual"],
            as_index=False,
        )
        .agg(
            plant_count=("plant", "nunique"),
            combustion_co2_avoided_t_per_year=(
                "combustion_co2_avoided_t_per_year",
                "sum",
            ),
            remaining_calcination_co2_t_per_year_default=(
                "remaining_calcination_co2_t_per_year_default",
                "sum",
            ),
        )
    )
    summary["combustion_co2_avoided_mt_per_year"] = (
        summary["combustion_co2_avoided_t_per_year"] / 1e6
    )
    summary["remaining_calcination_co2_mt_per_year_default"] = (
        summary["remaining_calcination_co2_t_per_year_default"] / 1e6
    )
    summary["interpretation"] = (
        "Physical combustion-abatement potential only; observed output is a "
        "company-level utilisation proxy and remaining calcination is not avoided."
    )

    labels = {
        "petcoke_benchmark": "Petcoke",
        "coal_benchmark": "Coal",
        "natural_gas_benchmark": "Natural gas",
        "dangote_2023_proxy": "Dangote proxy (2 plants)",
    }
    colours = {
        "petcoke_benchmark": "#5b5b5b",
        "coal_benchmark": "#8a6f47",
        "natural_gas_benchmark": "#2a7f9e",
        "dangote_2023_proxy": "#2f855a",
    }
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 4.8), sharey=False)
    for ax, basis in zip(axes, ("nameplate", "observed_output_proxy")):
        selected = summary[summary["production_basis"] == basis]
        for counterfactual, group in selected.groupby("counterfactual"):
            group = group.sort_values("substitution_pct")
            ax.plot(
                group["substitution_pct"],
                group["combustion_co2_avoided_mt_per_year"],
                marker="o",
                linewidth=1.5,
                color=colours[counterfactual],
                label=labels[counterfactual],
            )
        calcination = selected[
            selected["counterfactual"] == "petcoke_benchmark"
        ]["remaining_calcination_co2_mt_per_year_default"].iloc[0]
        ax.axhline(
            calcination,
            color="#b44b4b",
            linestyle="--",
            linewidth=1.2,
            label="Remaining calcination CO2",
        )
        ax.set_xticks([30, 60, 100])
        ax.set_xlabel("Thermal substitution (%)")
        ax.set_title(
            "Design capacity" if basis == "nameplate" else "Observed-output proxy"
        )
        ax.grid(axis="y", color="#dddddd", linewidth=0.8)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Annual emissions (Mt CO2/year)")
    handles, legend_labels = axes[0].get_legend_handles_labels()
    fig.legend(
        handles,
        legend_labels,
        loc="upper center",
        ncol=3,
        frameon=False,
        fontsize=8,
    )
    fig.text(
        0.5,
        0.02,
        "Avoided fuel-combustion CO2; calcination emissions remain.",
        ha="center",
        fontsize=8.5,
        color="#444444",
    )
    fig.tight_layout(rect=(0, 0.07, 1, 0.88))
    fig.savefig(PLOT_ROOT / "validated_combustion_abatement.png", dpi=300)
    fig.savefig(PLOT_ROOT / "validated_combustion_abatement.pdf")
    plt.close(fig)
    return summary


def main() -> None:
    rows = build_mac_rows()
    summary = build_summary(rows)
    RESULT_ROOT.mkdir(parents=True, exist_ok=True)
    rows.to_csv(RESULT_ROOT / "validated_mac_results.csv", index=False)
    summary.to_csv(RESULT_ROOT / "validated_mac_summary.csv", index=False)
    lifecycle_status().to_csv(
        RESULT_ROOT / "lifecycle_sensitivity_status.csv", index=False
    )
    build_abatement_summary_and_figure().to_csv(
        RESULT_ROOT / "combustion_abatement_summary.csv", index=False
    )
    make_figure(rows)
    print(f"Wrote {len(rows)} validated MAC rows and {len(summary)} summaries")


if __name__ == "__main__":
    main()
