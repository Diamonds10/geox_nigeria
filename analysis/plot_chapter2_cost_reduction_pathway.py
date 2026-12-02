"""Cost-reduction pathway for delivered H2 against fuel break-even lines.

Starts from the validated S2 30% delivered cost of the cheapest plant on each
route (direct H2: Kalambaina; NH3: Obajana; both keep the same production site
under S2 and S4) and applies levers cumulatively:

1. S4 finance: modelled result from the core matrix.
2. 2030 Africa solar and wind CAPEX (Allington et al. 2022 ratios 0.643 and
   0.730): fixed-design revaluation of the solar and wind cost shares, which
   scale with the CRF, so the S2 shares are multiplied by CRF(S4)/CRF(S2).
3. Global 2023 utility-solar CAPEX (IRENA, USD 758/kW against the USD 1,378/kW
   Africa-2020 basis, ratio 0.550) in place of the 2030 Africa solar ratio.
4. NH3 only: optimistic cracker (CG_OPT, 98% recovery, integrated heat, no
   H2/N2 separation) instead of the central purified-H2 cracker.

Levers 2-4 are post-processing on a fixed plant design, so they are upper
bounds on cost at each step. Break-even lines are the delivered H2 price at
which H2 matches each fuel: with no carbon price (fuel-cost parity), and at
EUR 130/tCO2, the hybrid capture cost reported by Cremona et al. (2026)
(Scope 1+2 134.7, Scope 1 129.3 EUR/tCO2).
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results" / "chapter2"
OUT_FIG = ROOT / "plots" / "chapter2" / "audited_draft"
OUT_CSV = RESULTS / "cost_reduction_pathway.csv"
OUT_BREAKEVEN_CSV = RESULTS / "cost_reduction_breakeven.csv"

H2_LHV_GJ_PER_KG = 0.12
CAPTURE_BENCHMARK = 130.0  # EUR/tCO2, Cremona et al. (2026) hybrid capture
RATIO_2030 = {"solar": 886 / 1378, "wind": 1087 / 1489}
RATIO_IRENA_SOLAR = 758 / 1378
SUBSTITUTION = 30
ROUTES = {
    "direct_h2": ("h2_25bar", "Kalambaina Cement", "Direct H2, Kalambaina"),
    "nh3": ("nh3_carrier", "Obajana Cement", "NH3 carrier, Obajana"),
}
FUELS = {  # counterfactual key: (label, colour from validated categorical slots)
    "petcoke_benchmark": ("Petcoke", "#2a78d6"),
    "coal_benchmark": ("Coal", "#eb6834"),
    "dangote_2023_proxy": ("Dangote 2023 fuel mix", "#1baf7a"),
    "natural_gas_benchmark": ("Natural gas", "#eda100"),
}
INK, INK2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e6e5e0", "#fcfcfb"


def crf(rate: float, life: float = 20.0) -> float:
    return rate * (1 + rate) ** life / ((1 + rate) ** life - 1)


def short(plant: str) -> str:
    return plant.split()[0]


def pathway() -> pd.DataFrame:
    core = pd.read_csv(RESULTS / "comparable_delivered_h2_core.csv")
    core["short"] = core.plant.map(short)
    renewables = pd.read_csv(RESULTS / "renewable_capex_2030_sensitivity.csv")
    renewables["short"] = renewables.plant.map(short)
    cracker = pd.read_csv(RESULTS / "route_ranking_by_cracker_case.csv")
    cracker["short"] = cracker.plant.map(short)
    finance = pd.read_csv(ROOT / "parameters/NG/hydrogen/finance_scenarios.csv").set_index(
        "finance_scenario"
    )["interest_rate"]
    k = crf(finance["S4"]) / crf(finance["S2"])

    rows = []
    for route, (delivery, plant, label) in ROUTES.items():
        pick = lambda s: core[  # noqa: E731
            (core.delivery_case == delivery) & (core.finance_scenario == s)
            & (core.substitution_pct == SUBSTITUTION) & (core.short == short(plant))
        ].iloc[0]
        s2, s4 = pick("S2"), pick("S4")
        if s2.best_h3_index != s4.best_h3_index:
            raise ValueError(f"{label}: best site changes between S2 and S4")
        rv = renewables[
            (renewables.delivery_case == delivery)
            & (renewables.substitution_pct == SUBSTITUTION)
            & (renewables.short == short(plant))
        ].iloc[0]
        if rv.base_best_h3_index != s2.best_h3_index:
            raise ValueError(f"{label}: renewable shares are for a different site")
        scale = rv.kg_nh3_per_kg_useful_h2 if delivery == "nh3_carrier" else 1.0
        solar = rv.base_solar_share * scale * k  # EUR/kg useful H2 at S4
        wind = rv.base_wind_share * scale * k

        steps = [("S2 finance (9.4%), central case", float(s2.total_eur_per_kg_useful_h2))]
        value = float(s4.total_eur_per_kg_useful_h2)
        steps.append(("S4 finance (6.4%)", value))
        cut_2030 = solar * (1 - RATIO_2030["solar"]) + wind * (1 - RATIO_2030["wind"])
        value -= cut_2030
        steps.append(("+ 2030 Africa solar and wind CAPEX", value))
        value -= solar * (RATIO_2030["solar"] - RATIO_IRENA_SOLAR)
        steps.append(("+ global 2023 solar CAPEX (IRENA)", value))
        if delivery == "nh3_carrier":
            # Reduce the carrier chain by the renewable cuts, then re-apply the
            # optimistic cracker's recovery, reconversion and terminal cost.
            chain = (
                float(s4.carrier_chain_eur_per_kg_useful_h2)
                - cut_2030 - solar * (RATIO_2030["solar"] - RATIO_IRENA_SOLAR)
            )
            opt = cracker[
                (cracker.finance_scenario == "S4") & (cracker.substitution_pct == SUBSTITUTION)
                & (cracker.short == short(plant)) & (cracker.cracker_case == "CG_OPT")
            ].iloc[0]
            value = (
                chain * float(s4.recovery_fraction) / float(opt.effective_recovery)
                + float(opt.reconversion_eur_per_kg_useful_h2)
                + float(opt.receiving_terminal_central_eur_per_kg_useful_h2)
            )
            steps.append(("+ optimistic cracker (NH3 only)", value))
        for order, (step, cost) in enumerate(steps):
            rows.append({"route": label, "step_order": order, "step": step,
                         "delivered_eur_per_kg_useful_h2": cost})
    return pd.DataFrame(rows)


def breakevens() -> pd.DataFrame:
    fuels = pd.read_csv(RESULTS / "fuel_counterfactual_summary.csv").set_index("counterfactual")
    rows = []
    for key, (label, colour) in FUELS.items():
        price = float(fuels.loc[key, "weighted_price_central_eur_per_gj_lhv"])
        ef = float(fuels.loc[key, "weighted_combustion_ef_tco2_per_gj_lhv"])
        rows.append({
            "fuel": label, "colour": colour,
            "parity_eur_per_kg_h2": H2_LHV_GJ_PER_KG * price,
            "capture_equivalent_eur_per_kg_h2": H2_LHV_GJ_PER_KG * (price + CAPTURE_BENCHMARK * ef),
            "fuel_price_eur_per_gj": price, "ef_tco2_per_gj": ef,
        })
    return pd.DataFrame(rows)


def main() -> None:
    path, lines = pathway(), breakevens()
    path.to_csv(OUT_CSV, index=False, float_format="%.4f")
    lines.drop(columns="colour").to_csv(OUT_BREAKEVEN_CSV, index=False, float_format="%.4f")
    print(path.round(2).to_string(index=False))
    print(lines.drop(columns="colour").round(2).to_string(index=False))

    plt.rcParams.update({
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
        "axes.edgecolor": "#8a8984", "axes.labelcolor": INK2, "xtick.color": INK2,
        "ytick.color": INK2, "text.color": INK, "font.size": 9,
        "axes.spines.top": False, "axes.spines.right": False,
    })
    fig, ax = plt.subplots(figsize=(11.5, 5.8))
    steps = list(dict.fromkeys(path.sort_values("step_order").step))
    tick_labels = {
        "S2 finance (9.4%), central case": "S2 finance\n(9.4%)",
        "S4 finance (6.4%)": "S4 finance\n(6.4%)",
        "+ 2030 Africa solar and wind CAPEX": "+ 2030 Africa\nsolar & wind CAPEX",
        "+ global 2023 solar CAPEX (IRENA)": "+ global 2023\nsolar CAPEX (IRENA)",
        "+ optimistic cracker (NH3 only)": "+ optimistic\ncracker (NH3 only)",
    }
    xpos = {s: i for i, s in enumerate(steps)}
    styles = {"Direct H2, Kalambaina": ("o", INK, -0.48), "NH3 carrier, Obajana": ("s", INK2, 0.18)}
    for route, group in path.groupby("route", sort=False):
        marker, shade, dy = styles[route]
        g = group.sort_values("step_order")
        x = [xpos[s] for s in g.step]
        ax.plot(x, g.delivered_eur_per_kg_useful_h2, marker=marker, color=shade, linewidth=1.8,
                markersize=7, markerfacecolor=shade, markeredgecolor=SURFACE, zorder=4, label=route)
        for xi, v in zip(x, g.delivered_eur_per_kg_useful_h2):
            ax.text(xi + 0.08, v + dy, f"{v:.2f}", color=shade, fontsize=8)
    line_end = len(steps) - 0.55
    for row in lines.itertuples():
        ax.hlines(row.capture_equivalent_eur_per_kg_h2, -0.4, line_end, color=row.colour, linewidth=1.6)
        ax.hlines(row.parity_eur_per_kg_h2, -0.4, line_end, color=row.colour, linewidth=1.2,
                  linestyles=(0, (2, 2)))
    previous = -1.0
    for row in lines.sort_values("capture_equivalent_eur_per_kg_h2").itertuples():
        y = max(row.capture_equivalent_eur_per_kg_h2, previous + 0.24)
        previous = y
        ax.text(line_end + 0.08, y, f"{row.fuel}  {row.capture_equivalent_eur_per_kg_h2:.2f}"
                f"  (parity {row.parity_eur_per_kg_h2:.2f})", color=INK2, va="center", fontsize=8)
    ax.set_xticks(range(len(steps)), [tick_labels.get(s, s) for s in steps], fontsize=8)
    ax.set_xlim(-0.4, len(steps) + 1.5)
    ax.set_ylim(0, 8.2)
    ax.set_ylabel("Delivered cost at the kiln (EUR/kg useful H2)")
    ax.grid(axis="y", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    handles, labels = ax.get_legend_handles_labels()
    handles += [
        plt.Line2D([], [], color=INK2, linewidth=1.6),
        plt.Line2D([], [], color=INK2, linewidth=1.2, linestyle=(0, (2, 2))),
    ]
    labels += [
        f"H2 price matching hybrid CCS (EUR {CAPTURE_BENCHMARK:.0f}/tCO2), by fuel",
        "H2 price at fuel-cost parity (no carbon price), by fuel",
    ]
    ax.legend(handles, labels, frameon=False, loc="upper right", fontsize=8)
    ax.set_title(
        "Cost-reduction levers against the H2 price needed to compete, 30% substitution\n"
        "(levers after S4 are fixed-design upper bounds; fuel labels: CCS-equivalent and parity price, EUR/kg)",
        loc="left", fontsize=9.5,
    )
    OUT_FIG.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(OUT_FIG / f"cost_reduction_pathway_breakeven.{ext}", dpi=300, bbox_inches="tight")
    print("Saved plots/chapter2/audited_draft/cost_reduction_pathway_breakeven.png/.pdf")


if __name__ == "__main__":
    main()
