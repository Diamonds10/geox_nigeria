"""Figures for sub-question 3: how much CO2, at what cost, and what would make it pay?

S2 finance, combustion CO2 only (calcination CO2 is not avoided). The figure
stays within the scope of the study: hydrogen against the fuels it replaces.
Other abatement options (for example carbon capture) are discussed in the text.

abatement_competitiveness_S2 (Figure 6, results of this study)
a  Avoided combustion CO2 (Mt/yr) by displaced fuel and substitution level,
   nameplate capacity; dots: observed-output proxy.
b  Carbon price at which hydrogen breaks even with each fuel (the abatement
   cost) at 30%: four-plant value (bar, labelled) and plant range (whisker).

policy_levers_S2 (Figure 7, what would make it pay)
a  Cost-reduction pathway for the cheapest plant on each route against the
   H2 price that matches each fuel with no carbon price (dotted) and the H2
   price that matches petcoke at illustrative carbon prices of EUR 50, 100 and
   200/tCO2 (solid fan). Reuses plot_chapter2_cost_reduction_pathway.
b  What would close the gap: carbon price needed against coal for the
   cheapest plant (direct H2, Kalambaina) today and after all levers, without
   a production subsidy, with an EU Hydrogen Bank-scale premium (EUR 0.48/kg,
   2024 pilot auction clearing price) and with a US 45V-scale credit (USD 3/kg,
   maximum tier). Illustrative policy benchmarks: none applies in Nigeria today.
   Also reports annual carbon revenue for the four plants at EUR 50/tCO2.
   Writes results/chapter2/incentive_gap_S2.csv.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from chapter2_style import (  # noqa: E402
    FUEL_LABEL, GRID, INK, INK2, PAGE_WIDTH_IN, RESULTS, ROUTE_COLOUR, compact_style, footnote, grid_x, grid_y,
    headline, save,
)
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
import plot_chapter2_cost_reduction_pathway as crp  # noqa: E402

FUELS = ["coal_benchmark", "natural_gas_benchmark", "dangote_2023_proxy", "petcoke_benchmark"]
from chapter2_style import FUEL_COLOUR as FUEL_SHADE  # noqa: E402
ROUTE_KEY = {"direct_h2_industrial": "h2_25bar", "nh3_carrier_pure_h2": "nh3_carrier"}
CARBON_PRICES = (50, 100, 200)   # illustrative, EUR/tCO2
EUR_PER_USD = 0.93               # as in the cracker scenarios
US_45V_MAX_USD = 0.656 * 5      # IRS Notice 2026-41: 2026 base USD 0.656/kg x5 (wage/apprenticeship) = USD 3.28/kg
INCENTIVES = [("No production support", 0.0),
              ("EU Hydrogen Bank 2024 pilot,\nhighest winning bid (EUR 0.48/kg)", 0.48),
              ("US 45V maximum tier, 2026\n(USD 3.28/kg); scale comparison only", US_45V_MAX_USD * EUR_PER_USD)]
H2_LHV_GJ_PER_KG = 0.12
# Both schemes pay for 10 years, but delivered cost levelises capital over 20 years; a per-kg payment for the
# first 10 years is worth rate x CRF(r, 20) / CRF(r, 10) per kg over the plant life.
SUPPORT_YEARS, PLANT_YEARS = 10, 20
START_RATE = {"Today": 0.094, "All levers": 0.064}   # S2 baseline; the stacked case starts with S4 finance


def crf(rate: float, years: int) -> float:
    return rate * (1 + rate) ** years / ((1 + rate) ** years - 1)


def levelised_support(rate_eur_per_kg: float, cost_of_capital: float) -> float:
    return rate_eur_per_kg * crf(cost_of_capital, PLANT_YEARS) / crf(cost_of_capital, SUPPORT_YEARS)


def panel_a(ax):
    a = pd.read_csv(RESULTS / "combustion_abatement_summary.csv")
    width = 0.2
    for k, fuel in enumerate(FUELS):
        n = a[(a.production_basis == "nameplate") & (a.counterfactual == fuel)].sort_values("substitution_pct")
        o = a[(a.production_basis == "observed_output_proxy") & (a.counterfactual == fuel)].sort_values("substitution_pct")
        x = np.arange(3) + (k - 1.5) * width
        label = FUEL_LABEL[fuel] + {"dangote_2023_proxy": " (2 Dangote plants only)",
                                    "petcoke_benchmark": " (international reference)"}.get(fuel, "")
        ax.bar(x, n.combustion_co2_avoided_mt_per_year, width * 0.92, color=FUEL_SHADE[fuel],
               edgecolor="white", linewidth=0.6, label=label,
               hatch="////" if fuel == "dangote_2023_proxy" else None)
        ax.plot(x, o.combustion_co2_avoided_mt_per_year, "o", color="white", markeredgecolor=INK,
                markersize=3.5, markeredgewidth=0.7)
        for xi, v in zip(x, n.combustion_co2_avoided_mt_per_year):
            if fuel in ("coal_benchmark", "natural_gas_benchmark"):
                ax.text(xi, v + 0.2, f"{v:.1f}", ha="center", fontsize=5.6, color=INK)
    calc = a[(a.production_basis == "nameplate") & (a.counterfactual == "petcoke_benchmark")]
    calc = calc.remaining_calcination_co2_mt_per_year_default.iloc[0]
    ax.set_xticks(range(3), ["30%", "60%", "100%"])
    ax.set_xlabel("Thermal substitution")
    ax.set_ylabel("Avoided combustion CO2 (Mt/yr)")
    ax.set_ylim(0, 13.5)
    grid_y(ax)
    handles, labels = ax.get_legend_handles_labels()
    handles.append(Line2D([], [], marker="o", color="white", markeredgecolor=INK, linestyle="none",
                          markersize=3.5, label="Observed-output proxy (2023)"))
    ax.legend(handles=handles, fontsize=5.8, loc="upper left", handlelength=1.4)
    ax.text(0.02, 0.56, f"Calcination CO2 not avoided:\n{calc:.1f} Mt/yr (nameplate)", transform=ax.transAxes,
            ha="left", fontsize=5.8, color=INK2)
    ax.set_title("a  Hydrogen could avoid up to 10 Mt of CO2 a year")


def panel_b(ax):
    """Break-even carbon price per fuel: one bar per route at 30%, labelled, with the plant range as a whisker."""
    s = pd.read_csv(RESULTS / "validated_mac_summary.csv")
    s = s[s.substitution_pct == 30]
    order = s[s.route == "direct_h2_industrial"].set_index("counterfactual").portfolio_mac_central_eur_per_tco2
    fuels = order.reindex(FUELS).sort_values(ascending=False).index.tolist()  # cheapest to abate on top
    for y, fuel in enumerate(fuels):
        for route, dy in (("direct_h2_industrial", 0.19), ("nh3_carrier_pure_h2", -0.19)):
            key = ROUTE_KEY[route]
            r = s[(s.route == route) & (s.counterfactual == fuel)].iloc[0]
            v = r.portfolio_mac_central_eur_per_tco2
            ax.barh(y + dy, v, 0.36, color=ROUTE_COLOUR[key], edgecolor="white", linewidth=0.5)
            ax.plot([r.plant_mac_min_eur_per_tco2, r.plant_mac_max_eur_per_tco2], [y + dy] * 2, color=INK,
                    linewidth=0.7, solid_capstyle="butt")
            ax.text(max(v, r.plant_mac_max_eur_per_tco2) + 18, y + dy, f"€{v:,.0f}", va="center", fontsize=6.2,
                    color=INK, fontweight="bold")
    labels = {"dangote_2023_proxy": "Dangote fuel mix\n(2 Dangote plants)", "petcoke_benchmark": "Petcoke",
              "coal_benchmark": "Coal", "natural_gas_benchmark": "Natural gas"}
    ax.set_yticks(range(len(fuels)), [labels[f] for f in fuels])
    ax.tick_params(axis="y", length=0)
    ax.axvline(0, color=INK, linewidth=0.8)
    ax.set_xlim(0, 1450)
    ax.set_ylim(-0.6, len(fuels) + 0.25)
    ax.set_xlabel("Carbon price needed for hydrogen to cost the same\nas the fuel it replaces (EUR per tonne CO2 avoided)")
    grid_x(ax)
    ax.annotate("Nigeria today: no carbon price\ncovering cement (€0)", xy=(0, len(fuels) - 0.05), xytext=(90, len(fuels) - 0.05),
                fontsize=5.8, color=INK2, va="center",
                arrowprops=dict(arrowstyle="-|>", color=INK2, linewidth=0.6, mutation_scale=6))
    ax.legend(handles=[Patch(color=ROUTE_COLOUR["h2_25bar"], label="Direct H2"),
                       Patch(color=ROUTE_COLOUR["nh3_carrier"], label="NH3 carrier"),
                       Line2D([], [], color=INK, linewidth=0.7, label="Range across plants")],
              fontsize=5.8, loc="upper right", frameon=True, facecolor="white", edgecolor=GRID, framealpha=1)
    ax.set_title("b  Break-even carbon price against each fuel (30% substitution)")


def panel_c(ax):
    path, lines = crp.pathway(), crp.breakevens()
    steps = list(dict.fromkeys(path.sort_values("step_order").step))
    labels = {
        "S2 finance (9.4%), central case": "S2\nbaseline\nscenario\n(9.4%)",
        "S4 finance (6.4%)": "S4\nfinance\n(6.4%)",
        "+ 2030 Africa solar and wind CAPEX": "2030 African\nrenewable costs\n(solar -36%,\nwind -27%)",
        "+ global 2023 solar CAPEX (IRENA)": "Solar at 2023\nglobal average\ncost\n(USD 758/kW)",
        "+ optimistic cracker (NH3 only)": "+ optimistic\ncracker\n(NH3 only;\nunpurified)",
    }
    xpos = {st: i for i, st in enumerate(steps)}
    cracker_step = "+ optimistic cracker (NH3 only)"
    for route, g in path.groupby("route", sort=False):
        key = "h2_25bar" if route.startswith("Direct") else "nh3_carrier"
        colour = ROUTE_COLOUR[key]
        marker = "o" if key == "h2_25bar" else "s"
        g = g.sort_values("step_order")
        x = [xpos[st] for st in g.step]
        values = g.delivered_eur_per_kg_useful_h2.to_numpy()
        speculative = [st == cracker_step for st in g.step]
        for k in range(len(values)):
            ax.plot(x[k], values[k], marker=marker, linestyle="none", markersize=5.5, zorder=5,
                    color="white" if speculative[k] else colour, markeredgecolor=colour,
                    markeredgewidth=1.8 if speculative[k] else 1.0)
        for k in range(1, len(values)):
            ax.annotate("", xy=(x[k], values[k]), xytext=(x[k - 1], values[k - 1]),
                        arrowprops=dict(arrowstyle="-|>", color=colour, lw=1.4, mutation_scale=9, shrinkA=4, shrinkB=4,
                                        linestyle=(0, (4, 3)) if speculative[k] else "-"), zorder=4)
            drop = values[k] - values[k - 1]
            ax.text(x[k] - 0.5, (values[k] + values[k - 1]) / 2 + (0.3 if key == "nh3_carrier" else -0.38),
                    f"{drop:+.2f}", ha="center", fontsize=5.8, color=colour, fontweight="bold")
        if key == "nh3_carrier":
            ax.text(x[-1] + 0.18, values[-1], f"€{values[-1]:.2f}/kg\nTechnical sensitivity:\nunpurified cracked gas",
                    ha="left", va="center", fontsize=5.8, color=colour)
    first = path.sort_values("step_order").groupby("route").delivered_eur_per_kg_useful_h2.first().max()
    ax.text(0, first + 0.45, "S2 baseline scenario", ha="left", fontsize=6.2, fontweight="bold", color=INK)
    direct = path[path.route.str.startswith("Direct")].sort_values("step_order")
    end_row = direct.iloc[-1]
    end_x, end_y = xpos[end_row.step], end_row.delivered_eur_per_kg_useful_h2
    coal = lines[lines.fuel == "Coal"].iloc[0]
    parity = coal.parity_eur_per_kg_h2
    at200 = H2_LHV_GJ_PER_KG * (coal.fuel_price_eur_per_gj + 200 * coal.ef_tco2_per_gj)
    span = len(steps) - 0.5
    ax.hlines(parity, -0.3, span, color=FUEL_SHADE["coal_benchmark"], linewidth=1.4, linestyles=(0, (2, 2)))
    ax.hlines(at200, -0.3, span, color=FUEL_SHADE["coal_benchmark"], linewidth=1.8)
    ax.text(span + 0.05, parity, f"Coal parity, no carbon price: €{parity:.2f}/kg", fontsize=5.9,
            color=FUEL_SHADE["coal_benchmark"], va="center")
    ax.text(span + 0.05, at200, f"Coal parity at €200/tCO2: €{at200:.2f}/kg", fontsize=5.9,
            color=FUEL_SHADE["coal_benchmark"], va="center")
    gx = end_x + 0.18
    ax.annotate("", xy=(gx, parity), xytext=(gx, end_y), arrowprops=dict(arrowstyle="<->", color="#c0392b", lw=1.6))
    ax.text(end_x - 0.15, end_y - 1.45, f"Stacked sensitivity: €{end_y:.2f}/kg\nstill €{end_y - parity:.2f}/kg above coal\n"
            "without carbon pricing", ha="right", va="top", fontsize=5.9, color="#c0392b", fontweight="bold")
    ax.set_xticks(range(len(steps)), [labels.get(st, st) for st in steps], fontsize=5.6)
    ax.set_xlim(-0.3, len(steps) + 1.35)
    ax.set_ylim(0, 8.4)
    ax.set_ylabel("Delivered cost (EUR/kg useful H2)")
    grid_y(ax)
    ax.legend(handles=[
        Line2D([], [], color=ROUTE_COLOUR["h2_25bar"], marker="o", linewidth=2, label="Direct H2, Kalambaina"),
        Line2D([], [], color=ROUTE_COLOUR["nh3_carrier"], marker="s", linewidth=2, label="NH3 carrier, Obajana"),
        Line2D([], [], color=ROUTE_COLOUR["nh3_carrier"], marker="s", markerfacecolor="white", linewidth=2,
               linestyle=(0, (4, 3)), label="Speculative step (kiln use unvalidated)"),
    ], fontsize=5.8, loc="upper right")
    ax.text(0.0, 1.0, "Cheapest plant on each route; S2, 30% substitution", transform=ax.transAxes, fontsize=6.4,
            color=INK2, va="bottom")
    ax.set_title("a  Stacked optimistic assumptions reduce delivered cost by about 46%,\n"
                 "    but do not reach coal parity", pad=16)


def incentive_table():
    path, lines = crp.pathway(), crp.breakevens()
    direct = path[path.route.str.startswith("Direct")].sort_values("step_order")
    starts = {"Today": direct.delivered_eur_per_kg_useful_h2.iloc[0],
              "All levers": direct.delivered_eur_per_kg_useful_h2.iloc[-1]}
    coal = lines[lines.fuel == "Coal"].iloc[0]
    t_per_kg = H2_LHV_GJ_PER_KG * coal.ef_tco2_per_gj
    rows = []
    for start, cost in starts.items():
        for name, rate in INCENTIVES:
            credit = levelised_support(rate, START_RATE[start])
            gap = cost - coal.parity_eur_per_kg_h2 - credit
            rows.append({"start": start, "delivered_eur_per_kg": cost, "incentive": name.replace("\n", " "),
                         "headline_rate_eur_per_kg": rate, "cost_of_capital": START_RATE[start],
                         "credit_eur_per_kg": credit, "gap_after_credit_eur_per_kg": gap,
                         "carbon_price_needed_eur_per_tco2": max(gap, 0) / t_per_kg})
    table = pd.DataFrame(rows)
    table.to_csv(RESULTS / "incentive_gap_S2.csv", index=False, float_format="%.3f")
    return table, t_per_kg


def support_value_table():
    """Supplementary table: illustrative annual values for the four plants (not shown in the figure)."""
    a = pd.read_csv(RESULTS / "combustion_abatement_summary.csv")
    d = pd.read_csv(RESULTS / "cement_demand_baseline.csv")
    rows = []
    for basis in ("nameplate", "observed_output_proxy"):
        co2 = a[(a.production_basis == basis) & (a.counterfactual == "coal_benchmark")].set_index(
            "substitution_pct").combustion_co2_avoided_mt_per_year
        h2 = d[d.production_basis == basis].groupby("substitution_pct").h2_demand_kg_per_year.sum() / 1e6
        for sub in (30, 60, 100):
            rows.append({
                "production_basis": basis, "substitution_pct": sub, "h2_kt_per_year": h2[sub],
                "co2_avoided_vs_coal_mt_per_year": co2[sub],
                "hypothetical_carbon_value_at_eur50_meur_per_year": co2[sub] * 50,
                "subsidy_expenditure_eu_pilot_upper_bid_meur_per_year": h2[sub] * 0.48,
                "subsidy_expenditure_us_45v_2026_max_meur_per_year": h2[sub] * US_45V_MAX_USD * EUR_PER_USD,
            })
    out = pd.DataFrame(rows)
    out.to_csv(RESULTS / "support_value_illustrative_S2.csv", index=False, float_format="%.2f")
    return out


COVER_COLOUR = {"EU": "#7fa3b5", "US": "#1f4e3d"}
RESIDUAL_COLOUR = "#e7c3be"


def panel_d(ax):
    """Gap to coal parity (EUR/kg), split into the share a production subsidy would cover and the residual."""
    table, t_per_kg = incentive_table()
    support_value_table()
    starts = list(dict.fromkeys(table.start))          # ["Today", "All levers"]
    case_label = {starts[0]: "S2 baseline scenario", starts[1]: "Stacked sensitivity"}
    rows = []
    for k, start in enumerate([starts[1], starts[0]]):  # drawn bottom-up: baseline ends on top, as in c
        sub = table[table.start == start]
        for name, _ in INCENTIVES:
            r = sub[sub.incentive == name.replace("\n", " ")].iloc[0]
            key = "EU" if "EU" in name else ("US" if "US" in name else "NONE")
            rows.append((k, key, r))
    y_of = {}
    y = 0.0
    yticks, ylabels = [], []
    for k, key, r in rows:
        y_of[(k, key)] = y
        gap = r.gap_after_credit_eur_per_kg + r.credit_eur_per_kg
        covered = min(r.credit_eur_per_kg, gap)
        residual = max(gap - covered, 0)
        if key == "NONE":
            ax.barh(y, gap, 0.62, color="#5a5955", edgecolor="white", linewidth=1)
            ax.text(gap / 2, y, f"full gap €{gap:.2f}/kg", ha="center", va="center", fontsize=6.2, color="white",
                    fontweight="bold")
            ax.text(gap + 0.08, y, f"≈ €{gap / t_per_kg:,.0f}/tCO2", ha="left", va="center", fontsize=6.2,
                    color=INK)
            yticks.append(y)
            ylabels.append("No production support")
            y += 0.8
            continue
        ax.barh(y, covered, 0.62, color=COVER_COLOUR[key], edgecolor="white", linewidth=1)
        ax.barh(y, residual, 0.62, left=covered, color=RESIDUAL_COLOUR, edgecolor="white", linewidth=1,
                hatch="////")
        share = 100 * covered / gap
        if key == "US":
            ax.text(covered / 2, y, f"{share:.0f}% covered", ha="center", va="center", fontsize=6.2,
                    color="white", fontweight="bold")
        else:
            ax.text(covered + 0.1, y, f"{share:.0f}% covered", ha="left", va="center", fontsize=6.2, color=INK,
                    fontweight="bold", bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.85))
        ax.text(gap + 0.08, y, f"residual €{residual:.2f}/kg ≈ €{residual / t_per_kg:,.0f}/tCO2", ha="left",
                va="center", fontsize=6.2, color="#a33a2c", fontweight="bold" if key == "US" else "normal")
        yticks.append(y)
        ylabels.append(f"US 45V 2026 maximum scale\n(€3.05/kg for 10 yr = €{r.credit_eur_per_kg:.2f}/kg)" if key == "US"
                       else f"EU pilot upper winning bid\n(€0.48/kg for 10 yr = €{r.credit_eur_per_kg:.2f}/kg)")
        y += 0.8 if key in ("NONE", "EU") else 1.3
    # Case headers and total gap brackets.
    for k in (0, 1):
        ys = [y_of[(k, "NONE")], y_of[(k, "EU")], y_of[(k, "US")]]
        start = starts[1] if k == 0 else starts[0]
        r = table[table.start == start].iloc[0]
        gap = r.delivered_eur_per_kg - (r.delivered_eur_per_kg - r.gap_after_credit_eur_per_kg - r.credit_eur_per_kg) \
            if False else r.gap_after_credit_eur_per_kg + r.credit_eur_per_kg
        top = max(ys) + 0.5
        parity = r.delivered_eur_per_kg - gap
        ax.text(0, top, f"{case_label[start]}: starting cost €{r.delivered_eur_per_kg:.2f}/kg − coal parity "
                f"€{parity:.2f}/kg = gap €{gap:.2f}/kg", fontsize=6.6, fontweight="bold", color=INK, va="bottom")
    ax.set_yticks(yticks, ylabels, fontsize=6.2)
    ax.set_xlim(0, 10.2)
    ax.set_ylim(-0.6, y + 0.3)
    ax.set_xlabel("Gap between delivered H2 cost and coal parity without carbon pricing (EUR/kg)")
    grid_x(ax)
    ax.tick_params(axis="y", length=0)
    ax.legend(handles=[Patch(color="#5a5955", label="Full gap, no production support"),
                       Patch(color=COVER_COLOUR["EU"], label="Covered by EU-pilot-scale support"),
                       Patch(color=COVER_COLOUR["US"], label="Covered by US-45V-scale support"),
                       Patch(facecolor=RESIDUAL_COLOUR, hatch="////", edgecolor="white",
                             label="Residual gap (also as carbon-price equivalent)")],
              fontsize=6.1, loc="upper center", bbox_to_anchor=(0.45, -0.17), ncol=2, frameon=False,
              handlelength=1.4, columnspacing=1.2)
    ax.text(0.0, 1.0, "Kalambaina, direct H2, 30% substitution; illustrative international support scales",
            transform=ax.transAxes, fontsize=6.4, color=INK2, va="bottom")
    us = table[(table.start == starts[1]) & table.incentive.str.startswith("US")].iloc[0]
    us_share = 100 * us.credit_eur_per_kg / (us.credit_eur_per_kg + us.gap_after_credit_eur_per_kg)
    ax.set_title(f"b  Even a US-scale production credit covers only {us_share:.0f}% of the best-case gap", pad=16)


COMMON_NOTE = ("S2 finance (9.4%), central screening fuel prices (not observed plant contracts), nameplate capacity "
               "unless stated; combustion CO2 only (calcination CO2 is not avoided). ")


def main() -> None:
    compact_style()
    s = pd.read_csv(RESULTS / "validated_mac_summary.csv")
    full = s[s.substitution_pct == 100].portfolio_mac_central_eur_per_tco2

    # Figure 6: what this study finds (abatement and its cost).
    fig = plt.figure(figsize=(PAGE_WIDTH_IN, 3.3))
    grid = fig.add_gridspec(1, 2, width_ratios=[1, 1.05], wspace=0.42, left=0.07, right=0.98, top=0.9, bottom=0.2)
    panel_a(fig.add_subplot(grid[0]))
    panel_b(fig.add_subplot(grid[1]))
    footnote(fig, COMMON_NOTE + "b: the carbon price at which hydrogen costs the same as the fuel it replaces, per "
             "tonne of CO2 avoided (bar: four-plant value; whisker: range across plants). At 100% substitution the "
             f"values are €{full.min():,.0f}-{full.max():,.0f}/tCO2. What would close the gap is shown in Figure 7.")
    headline(fig, "Hydrogen could avoid up to 10 Mt CO2 a year at full substitution; at 30% it matches incumbent fuels only at €600-1,200/tCO2",
             gap_in=0.1, fontsize=8.5)
    save(fig, "abatement_competitiveness_S2")

    # Figure 7: policy levers (cost reductions and production support).
    fig = plt.figure(figsize=(PAGE_WIDTH_IN, 6.6))
    grid = fig.add_gridspec(2, 1, height_ratios=[1, 1], hspace=0.5, left=0.17, right=0.84, top=0.93, bottom=0.12)
    panel_c(fig.add_subplot(grid[0]))
    panel_d(fig.add_subplot(grid[1]))
    footnote(fig, COMMON_NOTE + "\n"
             "a: cumulative cost-reduction sensitivity, not a chronological pathway, for the cheapest plant on each route "
             "(direct H2: Kalambaina; NH3: Obajana; S2, 30%). Steps: S4 finance (Egli et al., 2025); 2030 African solar and "
             "wind capital costs (Allington et al., 2022); solar at the 2023 global average cost (IRENA, USD 758/kW against "
             "the 2020 African basis of USD 1,378/kW); NH3 only, an optimistic cracker (98% recovery, free heat, unpurified "
             "cracked gas whose kiln use is unvalidated; dashed). Renewable-cost steps revalue a fixed plant design rather "
             "than re-optimising it. Reference lines: coal parity with no carbon price (dashed) and at EUR 200/tCO2 (solid), "
             "fuel price per GJ x 0.12 GJ per kg H2.\n"
             "b: support-equivalence sensitivity for the best-site case (direct H2, Kalambaina, 30%), continuing from the gap "
             "in a: bars show the gap to coal parity without carbon pricing, the share a production subsidy would cover and "
             "the residual, also as a carbon-price equivalent. Both schemes pay for 10 years; their per-kg rate is levelised "
             "over the 20-year plant life at the case's cost of capital (rate x CRF(r, 20) / CRF(r, 10): 0.71 at 9.4%, "
             "0.65 at 6.4%). The benchmarks are instruments from other jurisdictions, none "
             "available to a Nigerian plant: EU Hydrogen Bank 2024 pilot auction, winning bids EUR 0.37-0.48/kg (fixed "
             "premium for verified European production, up to 10 years; highest bid shown); US 45V maximum tier for 2026 "
             "(USD 0.656/kg x 5 = USD 3.28/kg, IRS Notice 2026-41; requires US production, lifecycle emissions below 0.45 "
             "kgCO2e/kg H2 and construction before 2028; this study does not establish eligibility). USD 1 = EUR 0.93. "
             "Illustrative annual values: results/chapter2/support_value_illustrative_S2.csv.")
    headline(fig, "Cost cuts alone do not make green hydrogen competitive, and even very large production support leaves a gap",
             gap_in=0.1, fontsize=8.3)
    save(fig, "policy_levers_S2")


if __name__ == "__main__":
    main()
