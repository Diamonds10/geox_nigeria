"""Write the LaTeX tables for the Joule supplemental information.

Every table is built from the audited result and parameter files, so the
supplement changes whenever the results are rebuilt. Values are for the S2
baseline scenario (9.4% cost of capital), 30% substitution, nameplate output
and the central purified-H2 cracker unless a table says otherwise.

Output: results/chapter2/tables/table_s*.tex (Supplementary Tables S1-S9).
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results" / "chapter2"
PARAMS = ROOT / "parameters"
OUT = ROOT / "results" / "chapter2" / "tables"

PLANTS = ["Obajana", "Ibese", "Obu", "Kalambaina"]


def short(name: str) -> str:
    return name.replace(" Cement", "").replace(" (Kogi)", "")


def eur(value: float, digits: int = 2) -> str:
    return f"{value:,.{digits}f}"


def write(name: str, caption: str, label: str, colspec: str, header: str, body: list[str],
          note: str = "") -> None:
    lines = [
        r"\begin{table}[H]",
        r"\centering",
        r"\footnotesize",
        rf"\caption{{{caption}}}",
        rf"\label{{{label}}}",
        rf"\begin{{tabular}}{{{colspec}}}",
        r"\toprule",
        header + r" \\",
        r"\midrule",
        *body,
        r"\bottomrule",
        r"\end{tabular}",
    ]
    if note:
        lines += [r"\par\smallskip", rf"\begin{{minipage}}{{0.95\textwidth}}\scriptsize {note}\end{{minipage}}"]
    lines.append(r"\end{table}")
    text = "\n".join(lines) + "\n"
    # \euro (eurosym) rather than the UTF-8 sign, so the tables compile under any preamble.
    (OUT / f"{name}.tex").write_text(text.replace("€", "\\euro{}"))


def s2_30(frame: pd.DataFrame) -> pd.DataFrame:
    return frame[(frame.finance_scenario == "S2") & (frame.substitution_pct == 30)]


def by_plant(frame: pd.DataFrame, value: str) -> list[float]:
    values = frame.assign(p=frame.plant.map(short)).set_index("p")[value]
    return [values[p] for p in PLANTS]


def row(label: str, values: list[float], digits: int = 2) -> str:
    return label + " & " + " & ".join(eur(v, digits) for v in values) + r" \\"


def table_africa() -> None:
    d = pd.read_csv(PARAMS / "chapter2" / "africa_context" / "africa_cement_country_latest.csv")
    d = d.sort_values("country")
    rows = []
    for _, r in d.iterrows():
        if pd.isna(r.production_mt):
            value, year = "--", "--"
        else:
            value = f"{r.production_mt:.1f}" if r.production_mt >= 1 else f"{r.production_mt:.2f}"
            year = f"{int(r.production_year)}"
        rows.append(f"{r.country} & {value} & {year} & {r.data_status} \\\\")
    write("table_s1", "African hydraulic-cement production by country, as shown in Figure~1(a).", "tab:s_africa",
          "lrrl", r"Country & Production (Mt) & Year & USGS status", rows,
          "U.S. Geological Survey, 2024 Minerals Yearbook, Volume III. The latest value from 2016--2024 is used "
          "where 2024 is missing. ``Estimated'' and ``reported'' follow the USGS country tables; ``no USGS value'' "
          "means no value is published, not zero production.")


def table_ammonia_user() -> None:
    d = s2_30(pd.read_csv(RESULTS / "ammonia_user_contrast.csv"))
    rows = [
        row("Delivered NH$_3$ at the plant gate (€~t$^{-1}$)", by_plant(d, "delivered_nh3_eur_per_t"), 0),
        row("Same, per kg of contained H$_2$ (€~kg$^{-1}$)", by_plant(d, "delivered_eur_per_kg_contained_h2")),
        row("Recovery loss at 90\\% (€~kg$^{-1}$)", by_plant(d, "recovery_loss_eur_per_kg_useful_h2")),
        row("Cracking and terminal (€~kg$^{-1}$)", by_plant(d, "cracking_and_terminal_eur_per_kg_useful_h2")),
        row("Kiln NH$_3$-route cost (€~kg$^{-1}$ useful H$_2$)", by_plant(d, "kiln_nh3_route_eur_per_kg_useful_h2")),
        row("Reconversion share of kiln cost (\\%)",
            [100 * v for v in by_plant(d, "reconversion_share_of_kiln_cost")], 1),
    ]
    write("table_s2", "Ammonia-user contrast: what reconversion adds for a hydrogen user.", "tab:s_ammonia_user",
          "lrrrr", r" & Obajana & Ibese & Obu & Kalambaina", rows,
          "S2 baseline scenario, 30\\% substitution, nameplate output. Contained hydrogen uses the stoichiometric "
          "mass fraction (0.178). A user that consumes ammonia directly pays the plant-gate cost; the kiln also pays "
          "the recovery loss, cracking and the receiving terminal. The supply is sized to the cement plant's demand; "
          "a fertiliser plant is not modelled.")


def table_robustness() -> None:
    core = s2_30(pd.read_csv(RESULTS / "comparable_delivered_h2_core.csv"))
    direct = core[core.route == "direct_h2_industrial"]
    nh3 = core[core.route == "nh3_carrier_pure_h2"]
    pipes = s2_30(pd.read_csv(RESULTS / "pipeline_cost_bounds.csv"))
    pipes = pipes[pipes.delivery_case == "h2_25bar"]
    circ = pd.read_csv(RESULTS / "circuity_sensitivity_S2.csv")
    circ = circ[circ.substitution_pct == 30]
    crack = s2_30(pd.read_csv(RESULTS / "route_ranking_by_cracker_case.csv"))
    final = s2_30(pd.read_csv(RESULTS / "final_h2_boundary_sensitivity.csv"))
    om = s2_30(pd.read_csv(RESULTS / "fixed_om_sensitivity.csv"))
    heat = s2_30(pd.read_csv(RESULTS / "cracker_heat_sensitivity.csv"))
    water = pd.read_csv(RESULTS / "water_source_sensitivity.csv")
    water = water[water.substitution_pct == 30]

    def circuity(route: str, factor: float) -> list[float]:
        c = circ[(circ.route == route) & (circ.circuity_factor == factor)].set_index("plant")["total"]
        return [c[p] for p in PLANTS]

    def boundary(case: str, delivery: str) -> list[float]:
        f = final[(final.boundary_case == case) & (final.delivery_case == delivery)]
        return by_plant(f, "post_boundary_eur_per_kg_useful_h2")

    def fixed_om(route: str, share: float) -> list[float]:
        o = om[(om.route == route) & (om.fixed_om_share_of_capex.round(4) == share)]
        return by_plant(o, "total_with_fixed_om_eur_per_kg_useful_h2")

    def heat_source(case: str) -> list[float]:
        return by_plant(heat[heat.heat_case == case], "nh3_route_eur_per_kg_useful_h2")

    def water_source(case: str, delivery: str) -> list[float]:
        w = water[(water.water_source_scenario == case) & (water.delivery_case == delivery)]
        return by_plant(w, "delivered_eur_per_kg_useful_h2")

    def pipeline(case: str) -> list[float]:
        return by_plant(pipes[pipes.case == case], "delivered_eur_per_kg_h2")

    def cracker(case: str, column: str = "nh3_total_eur_per_kg_useful_h2") -> list[float]:
        return by_plant(crack[crack.cracker_case == case], column)

    rows = [r"\multicolumn{5}{l}{\textit{Direct hydrogen}} \\",
            row("Core (Nigerian pipeline costs)", by_plant(direct, "total_eur_per_kg_useful_h2")),
            row("EHB pipeline costs, low", pipeline("ehb_low")),
            row("EHB pipeline costs, central", pipeline("ehb_central")),
            row("EHB pipeline costs, high", pipeline("ehb_high")),
            row("Distance factor 1.2", circuity("Direct H2", 1.2)),
            row("Distance factor 1.4", circuity("Direct H2", 1.4)),
            row("Final buffer 6 h, 0.5\\% loss", boundary("BUFFER_6H_LOSS_0P5", "h2_25bar")),
            row("Final buffer 24 h, 2\\% loss", boundary("BUFFER_24H_LOSS_2P0", "h2_25bar")),
            row("Production fixed O\\&M 1.5\\%", fixed_om("direct_h2_industrial", 0.015)),
            row("Production fixed O\\&M 2.5\\%", fixed_om("direct_h2_industrial", 0.025)),
            row("Seawater, any distance$^{c}$", water_source("ocean_only", "h2_25bar")),
            row("Coastal production, desalinated water$^{c}$", water_source("coastal_desalination_50km", "h2_25bar")),
            r"\midrule",
            r"\multicolumn{5}{l}{\textit{Ammonia, cracked to hydrogen at the plant}} \\",
            row("Core (purified, 90\\% recovery)", by_plant(nh3, "total_eur_per_kg_useful_h2")),
            row("Unpurified cracker, 98\\% recovery$^{a}$", cracker("CG_OPT")),
            row("Unpurified cracker, 95\\% recovery$^{a}$", cracker("CG_CENTRAL")),
            row("Conservative purified, 84.6\\% recovery", cracker("PURE_CONSERVATIVE")),
            row("Cracker heat: tail gas + electric$^{b}$", heat_source("tail_gas_electric_85")),
            row("Cracker heat: fully electric$^{b}$", heat_source("fully_electric")),
            row("Receiving terminal, low", cracker("PURE_CENTRAL", "nh3_min_across_terminal_cases")),
            row("Receiving terminal, high", cracker("PURE_CENTRAL", "nh3_max_across_terminal_cases")),
            row("Distance factor 1.2", circuity("NH3 carrier", 1.2)),
            row("Distance factor 1.4", circuity("NH3 carrier", 1.4)),
            row("Final buffer 6 h, 0.5\\% loss", boundary("BUFFER_6H_LOSS_0P5", "nh3_carrier")),
            row("Final buffer 24 h, 2\\% loss", boundary("BUFFER_24H_LOSS_2P0", "nh3_carrier")),
            row("Production fixed O\\&M 1.5\\%", fixed_om("nh3_carrier_pure_h2", 0.015)),
            row("Production fixed O\\&M 2.5\\%", fixed_om("nh3_carrier_pure_h2", 0.025)),
            row("Seawater, any distance$^{c}$", water_source("ocean_only", "nh3_carrier")),
            row("Coastal production, desalinated water$^{c}$", water_source("coastal_desalination_50km", "nh3_carrier"))]
    write("table_s3", "Robustness of delivered cost to transport, reconversion, boundary and cost assumptions "
          "(€~kg$^{-1}$ of useful hydrogen).", "tab:s_robustness", "lrrrr",
          r"Case & Obajana & Ibese & Obu & Kalambaina", rows,
          "S2 baseline scenario, 30\\% substitution, nameplate output. Each row changes one assumption. EHB, European "
          "Hydrogen Backbone 2021. Distance factors multiply the straight-line distance and re-select the least-cost "
          "site. Final-buffer rows add common downstream equipment and losses beyond the kiln gate. Fixed O\\&M is a "
          "share of production capital a year, with sites held fixed, so it is an upper bound. "
          "$^{a}$Delivers a hydrogen--nitrogen mixture whose kiln use is unvalidated. "
          "$^{b}$Suitable kiln heat unavailable, in place of assumed low-cost kiln heat at €0.16~kg$^{-1}$. Tail gas: an "
          "upper-bound case assumes that all unrecovered hydrogen-equivalent is available as combustible purification "
          "tail gas, fired at 85\\% efficiency, with electricity at €0.13~kWh$^{-1}$ supplying the rest of the "
          "8~kWh~kg$^{-1}$ (€0.63~kg$^{-1}$; €0.61 at 90\\% efficiency). Fully electric: electricity supplies all of it "
          "(€1.04~kg$^{-1}$). Both price energy only, with no heater or burner capital, so they are lower bounds. "
          "$^{c}$Water source. The core takes the cheaper of fresh water, priced by distance to the nearest mapped "
          "water feature (zero for 539 of 552 sites, with no limit on abstraction), and desalinated seawater. "
          "Seawater, any distance: all water is desalinated and transported to the site. Coastal production: "
          "production is restricted to sites within 50~km of the coast, using desalinated seawater; the plant "
          "design at each site is unchanged. At 100\\% substitution no coastal site can supply Obajana or Ibese "
          "on either route.")


def table_demand() -> None:
    base = pd.read_csv(RESULTS / "cement_demand_baseline.csv")
    sens = pd.read_csv(RESULTS / "cement_demand_sensitivity.csv")
    name = base.plant.map(short)
    base = base.assign(p=name)
    nameplate = base[base.production_basis == "nameplate"]
    output = base[base.production_basis != "nameplate"]

    def pick(frame: pd.DataFrame, sub: int, column: str) -> list[float]:
        f = frame[frame.substitution_pct == sub].set_index("p")[column]
        return [f[p] for p in PLANTS]

    s30 = sens[(sens.substitution_pct == 30) & (sens.production_basis == "nameplate")].assign(
        p=lambda f: f.plant.map(short))

    def joint(case: str) -> list[float]:
        f = s30[s30.parameter_case == case].set_index("p")["h2_demand_kg_per_year"]
        return [f[p] / 1e6 for p in PLANTS]

    rows = [
        row("Cement capacity (Mt~yr$^{-1}$)", [v / 1e6 for v in pick(nameplate, 30, "cement_output_t_per_year")]),
        row("Clinker-to-cement ratio", pick(nameplate, 30, "clinker_to_cement_ratio"), 3),
        row("Kiln heat (GJ~t$^{-1}$ clinker)", pick(nameplate, 30, "specific_kiln_heat_gj_per_t_clinker"), 3),
        row("Kiln heat (PJ~yr$^{-1}$)", [v / 1e6 for v in pick(nameplate, 30, "kiln_heat_gj_per_year")], 1),
        row("2023 utilisation proxy (\\%)", [100 * v for v in pick(nameplate, 30, "capacity_utilisation_proxy")], 1),
        r"\midrule",
        row("H$_2$ at 30\\% (kt~yr$^{-1}$)", [v / 1e6 for v in pick(nameplate, 30, "h2_demand_kg_per_year")], 1),
        row("H$_2$ at 60\\% (kt~yr$^{-1}$)", [v / 1e6 for v in pick(nameplate, 60, "h2_demand_kg_per_year")], 1),
        row("H$_2$ at 100\\% (kt~yr$^{-1}$)", [v / 1e6 for v in pick(nameplate, 100, "h2_demand_kg_per_year")], 1),
        row("H$_2$ at 30\\%, 2023 output (kt~yr$^{-1}$)",
            [v / 1e6 for v in pick(output, 30, "h2_demand_kg_per_year")], 1),
        row("NH$_3$ feed at 30\\%, 90\\% recovery (kt~yr$^{-1}$)",
            [v / 1e6 for v in pick(nameplate, 30, "recovery_adjusted_nh3_feed_kg_per_year")], 0),
        r"\midrule",
        row("H$_2$ at 30\\%, joint low (kt~yr$^{-1}$)", joint("joint_low"), 1),
        row("H$_2$ at 30\\%, joint high (kt~yr$^{-1}$)", joint("joint_high"), 1),
    ]
    write("table_s4", "Plant demand basis and hydrogen demand.", "tab:s_demand", "lrrrr",
          r" & Obajana & Ibese & Obu & Kalambaina", rows,
          "Dangote values (Obajana, Ibese) and BUA values (Obu, Kalambaina) are company-level and applied to each "
          "plant. Demand follows Equation~1 at the hydrogen LHV of 0.120~GJ~kg$^{-1}$. The 2023 output case applies "
          "company-wide utilisation. Joint low and high vary clinker ratio and kiln heat together; they are "
          "deterministic bounds, not confidence intervals.")


def table_transport() -> None:
    def xlsx(path: Path) -> pd.Series:
        frame = pd.read_excel(path, header=None).dropna()
        return frame.set_index(0)[1]

    h2 = xlsx(PARAMS / "chapter2/transport_harmonised/hydrogen_transport_parameters.xlsx")
    nh3 = xlsx(PARAMS / "chapter2/transport_harmonised/ammonia_transport_parameters.xlsx")
    keys = [("Average truck speed (km/h)", "Truck speed (km~h$^{-1}$)", 0),
            ("Max driving distance (km/a)", "Maximum driving distance (km~yr$^{-1}$)", 0),
            ("Diesel price (euros/L)", "Diesel price (€~L$^{-1}$)", 2),
            ("Diesel consumption (L/100 km)", "Diesel use (L per 100~km)", 0),
            ("Costs for driver (euros/h)", "Driver cost (€~h$^{-1}$)", 2),
            ("Spec capex truck (euros)", "Tractor capital cost (€)", 0),
            ("Truck lifetime (a)", "Tractor life (years)", 0),
            ("Spec capex trailer (euros)", "Trailer capital cost (€)", 0),
            ("Net capacity (kg of commodity)", "Trailer payload (kg of product)", 0),
            ("Trailer lifetime (a)", "Trailer life (years)", 0),
            ("Loading unloading time (h)", "Loading and unloading (h)", 1)]
    rows = [f"{label} & {eur(float(h2[k]), d)} & {eur(float(nh3[k]), d)} \\\\" for k, label, d in keys]
    rows.append(r"Tractor O\&M (\% of capital a year) & "
                f"{100 * float(h2['Spec opex truck (% of capex/a)']):.0f} & "
                f"{100 * float(nh3['Spec opex truck (% of capex/a)']):.0f} \\\\")
    rows.append(r"Trailer O\&M (\% of capital a year) & "
                f"{100 * float(h2['Spec opex trailer (% of capex/a)']):.0f} & "
                f"{100 * float(nh3['Spec opex trailer (% of capex/a)']):.0f} \\\\")

    pipe = pd.read_excel(PARAMS / "chapter2/pipeline_corrected/hydrogen_pipeline_parameters_nigeria_2023.xlsx",
                         sheet_name=None)
    rows += [r"\midrule", r"\multicolumn{3}{l}{\textit{Hydrogen pipelines, Nigerian case}} \\"]
    for size, inches in (("Small", 20), ("Medium", 36), ("Large", 48)):
        sheet = pipe[size].set_index("Parameter").iloc[:, 0]
        rows.append(f"{size}, {inches} inch, up to {sheet['Maximum capacity (GW)']:g}~GW (M€~km$^{{-1}}$) & "
                    f"\\multicolumn{{2}}{{r}}{{{sheet['Pipeline capex (euros)'] / 1e6:.2f} pipe + "
                    f"{sheet['Compressor capex (euros)'] / 1e6:.2f} compression}} \\\\")
    common = pipe["All"].set_index("Parameter").iloc[:, 0]
    rows.append(f"Pipeline O\\&M; life & \\multicolumn{{2}}{{r}}{{{100 * common['Opex (% of capex)']:.2f}\\% of capital a year; "
                f"{common['Pipeline lifetime (a)']:g} years}} \\\\")
    infra = pd.read_excel(PARAMS / "NG/hydrogen/technology_parameters.xlsx", sheet_name="Infra",
                          index_col="Infrastructure")
    rows += [r"\midrule",
             f"Access road capital, under / over 10~km (€~km$^{{-1}}$) & \\multicolumn{{2}}{{r}}{{"
             f"{eur(infra.at['Short road', 'CAPEX'], 0)} / {eur(infra.at['Long road', 'CAPEX'], 0)}}} \\\\",
             f"Access road O\\&M; life & \\multicolumn{{2}}{{r}}{{€{eur(infra.at['Short road', 'OPEX'], 0)}~km$^{{-1}}$~yr$^{{-1}}$; "
             f"50 years}} \\\\"]

    check = pd.read_csv(RESULTS / "transport_sanity_check.csv")
    labels = {("direct_h2_industrial", "truck"): "Direct H$_2$, 500~bar truck",
              ("direct_h2_industrial", "pipeline"): "Direct H$_2$, pipeline (EHB central)",
              ("nh3_carrier_before_cracking", "truck"): "NH$_3$, truck (before cracking)",
              ("nh3_carrier_before_cracking", "pipeline"): "NH$_3$, pipeline (before cracking)"}
    rows += [r"\midrule", r"\multicolumn{3}{l}{\textit{Transport cost check, Obajana 30\% demand "
             r"(€~kg$^{-1}$ useful H$_2$): 100 / 500 / 1,000~km}} \\"]
    for (route, mode), label in labels.items():
        c = check[(check.route == route) & (check["mode"] == mode)].sort_values("distance_km_geodesic")
        values = " / ".join(f"{v:.2f}" for v in c.transport_and_delivery_eur_per_kg_useful_h2)
        rows.append(rf"{label} & \multicolumn{{2}}{{r}}{{{values}}} \\")
    write("table_s6", "Transport parameters and a transport cost check.", "tab:s_transport", "lrr",
          r"Parameter & Hydrogen & Ammonia", rows,
          "Truck parameters are harmonised across carriers except trailer cost, payload and loading time. Hydrogen "
          "pipeline costs are scaled from two Nigerian gas trunklines (Ajaokuta--Kaduna--Kano, Obiafu--Obrikom--Oben) "
          "to three diameter classes; compression follows the European Hydrogen Backbone (EHB). Access roads are "
          "built only where a production site is off the mapped road network. The transport "
          "check uses EHB central pipeline costs and excludes production, water and cracking.")


def table_technology() -> None:
    reg = pd.read_csv(PARAMS / "chapter2/technology_parameter_register.csv")
    reg = reg[reg.technology_case == "nature_2023_eur"]
    units = {"EUR/MW": "€~MW$^{-1}$", "EUR/MWh": "€~MWh$^{-1}$", "EUR/MWh_H2": "€~MWh$^{-1}$ H$_2$",
             "EUR/MW_NH3": "€~MW$^{-1}$ NH$_3$", "EUR/MWh_NH3": "€~MWh$^{-1}$ NH$_3$",
             "MWh_H2_HHV/MWh_e": "MWh H$_2$ (HHV) per MWh$_e$", "MWh_e/MWh_H2_HHV": "MWh$_e$ per MWh H$_2$ (HHV)"}
    rows = []
    for _, r in reg.iterrows():
        value = eur(r.value, 2) if r.value < 10 else eur(r.value, 0)
        route = {"both": "Both", "ammonia": "Ammonia"}[r.pathway]
        rows.append(f"{r.component} & {r.parameter.replace('_', ' ')} & {value} & {units.get(r.unit, r.unit)} & "
                    f"{route} \\\\")
    write("table_s5", "Production technology parameters (2023 euros).", "tab:s_technology", "llrll",
          r"Component & Parameter & Value & Unit & Route", rows,
          "Values reproduce Supplementary Table~1 of Egli et al.\\ (2025). All production assets are annualised over "
          "20 years at the scenario cost of capital, with no separate fixed O\\&M (tested in Table~\\ref{tab:s_robustness}). "
          "Hydrogen compression uses 0.05~MWh$_e$ per MWh H$_2$; Haber--Bosch uses 6.25~MWh$_e$ and 0.88~MWh H$_2$ per MWh NH$_3$.")

    crack = pd.read_csv(PARAMS / "NG/ammonia/cracker_scenarios.csv").set_index("case")
    term = pd.read_csv(PARAMS / "NG/ammonia/receiving_terminal_scenarios.csv").set_index("case")
    cases = ["PURE_CENTRAL", "PURE_CONSERVATIVE", "CG_CENTRAL", "CG_OPT"]
    names = {"PURE_CENTRAL": "Purified, central", "PURE_CONSERVATIVE": "Purified, conservative",
             "CG_CENTRAL": "Unpurified, central", "CG_OPT": "Unpurified, optimistic"}

    def line(label: str, values: list[str]) -> str:
        return label + " & " + " & ".join(values) + r" \\"

    rows = [
        line("Product", ["H$_2$" if c.startswith("PURE") else "H$_2$--N$_2$" for c in cases]),
        line("Recovery (\\% of stoichiometric H$_2$)",
             [f"{100 * crack.at[c, 'recoverable_fraction_of_stoichiometric_h2'] * (1 - crack.at[c, 'upstream_handling_loss_fraction']):.1f}" for c in cases]),
        line("Capital cost (USD per kW H$_2$)", [f"{crack.at[c, 'capex_usd_per_kw_h2']:.0f}" for c in cases]),
        line("Scaling exponent (reference 200~t~d$^{-1}$)", [f"{crack.at[c, 'scaling_exponent']:.3g}" for c in cases]),
        line("Availability (\\%)", [f"{100 * crack.at[c, 'availability']:.0f}" for c in cases]),
        line("Fixed O\\&M (\\% of capital a year)", [f"{100 * crack.at[c, 'fixed_opex_fraction_of_capex']:.0f}" for c in cases]),
        line("Heat (kWh per kg H$_2$; €~kWh$^{-1}$)",
             [f"{crack.at[c, 'heat_kwh_per_kg_useful_h2']:.0f}; {crack.at[c, 'heat_cost_eur_per_kwh']:.2f}" for c in cases]),
        line("Separation electricity (kWh per kg H$_2$)",
             [f"{crack.at[c, 'separation_electricity_kwh_per_kg_useful_h2']:.1f}" for c in cases]),
        line("Life (years)", [f"{crack.at[c, 'lifetime_years']:.0f}" for c in cases]),
        r"\midrule",
        r"\multicolumn{5}{l}{\textit{Receiving terminal: low / central / high}} \\",
        rf"Reference capital (USD million) & \multicolumn{{4}}{{r}}{{" + " / ".join(
            f"{term.at[c, 'reference_capex_usd'] / 1e6:.1f}" for c in ["TERMINAL_LOW", "TERMINAL_CENTRAL", "TERMINAL_HIGH"]) + r"} \\",
        rf"Storage (days); fixed O\&M (\%) & \multicolumn{{4}}{{r}}{{" + " / ".join(
            f"{term.at[c, 'storage_days']:.0f}; {100 * term.at[c, 'fixed_opex_fraction_of_capex']:.0f}"
            for c in ["TERMINAL_LOW", "TERMINAL_CENTRAL", "TERMINAL_HIGH"]) + r"} \\",
    ]
    write("table_s7", "Ammonia cracker and receiving-terminal cases.", "tab:s_cracker", "lrrrr",
          r" & " + " & ".join(names[c] for c in cases), rows,
          "Cracker capital follows IRENA's USD-per-kW-of-hydrogen convention and is scaled with the exponent from a "
          "200~t-per-day reference; costs are converted at €0.93 per US dollar. The conservative case includes a "
          "0.5\\% handling loss (85\\% $\\times$ 99.5\\% = 84.6\\%). Separation electricity costs €0.13~kWh$^{-1}$. "
          "Central-case heat is priced as assumed low-cost high-temperature heat from the kiln system, an optimistic case; "
          "the cases without suitable kiln heat are in Table~\\ref{tab:s_robustness}. "
          "Terminal sources: low, Prambudi and Juangsa (2026); central, US DOE/Argonne (2023), with the full "
          "two-site reference cost assigned to the plant; high, the central case with doubled inventory and "
          "installed cost. All are screening assumptions, not vendor quotes.")


def table_finance() -> None:
    def crf(r: float, n: int = 20) -> float:
        return r * (1 + r) ** n / ((1 + r) ** n - 1)

    scenarios = [("S1", "High", "Private", 0.163), ("S3", "Low", "Private", 0.133),
                 ("S2", "High", "De-risked", 0.094), ("S4", "Low", "De-risked", 0.064)]
    rows = [f"{s} & {rate} & {kind} & {100 * r:.1f} & {crf(r):.4f} & {crf(r) / crf(0.094):.4f} \\\\"
            for s, rate, kind, r in scenarios]
    write("table_s8", "Cost-of-capital scenarios and capital recovery factors.", "tab:s_finance", "lllrrr",
          r"Scenario & General rate & Finance & Cost of capital (\%) & CRF (20 years) & Ratio to S2", rows,
          "Nigerian project cost of capital from Egli et al.\\ (2025): risk-free rates of 5\\% (high) and 2\\% (low); "
          "de-risking is a European price and offtake guarantee in the source study and lowers Nigeria's rate by 6.9 "
          "points. Production costs in S1, S3 and S4 are the S2 solution multiplied by the ratio; transport and "
          "reconversion are recomputed at each rate. S2 is the baseline.")


def table_fuels() -> None:
    fuels = pd.read_csv(RESULTS / "fuel_counterfactual_summary.csv").set_index("counterfactual")
    names = [("coal_benchmark", "Coal (bituminous)"), ("petcoke_benchmark", "Petroleum coke"),
             ("natural_gas_benchmark", "Natural gas"), ("dangote_2023_proxy", "Dangote 2023 fuel mix$^{a}$")]
    rows = []
    for key, label in names:
        f = fuels.loc[key]
        parity = 0.120 * f.weighted_price_central_eur_per_gj_lhv
        rows.append(f"{label} & {f.weighted_price_low_eur_per_gj_lhv:.2f} & {f.weighted_price_central_eur_per_gj_lhv:.2f} & "
                    f"{f.weighted_price_high_eur_per_gj_lhv:.2f} & {f.weighted_combustion_ef_tco2_per_gj_lhv:.4f} & "
                    f"{parity:.2f} \\\\")
    write("table_s9", "Fuel counterfactuals: screening prices and combustion emission factors.", "tab:s_fuels",
          "lrrrrr", r"Fuel & Low & Central & High (€~GJ$^{-1}$) & tCO$_2$~GJ$^{-1}$ & Parity (€~kg$^{-1}$ H$_2$)",
          rows,
          "Prices are on a lower-heating-value basis and are screening ranges, not plant contracts. Coal is anchored "
          "to the World Bank South African export price (USD~94.8~t$^{-1}$ FOB Richards Bay, April 2026, about "
          "€3.5~GJ$^{-1}$) plus delivery and contract premiums; petroleum coke to its typical 15--20\\% discount to coal per tonne "
          "(US EIA, 2024), applied to the coal range and converted with IPCC (2006) heating values of 32.5 and 25.8~GJ~t$^{-1}$, "
          "about 35\\% below coal per gigajoule; natural gas to the regulated Nigerian commercial-sector price of USD~3 per thousand cubic feet (DPR, 2019), about €2.5~GJ$^{-1}$. Emission factors are IPCC (2006) defaults. "
          "Parity is the hydrogen cost at which hydrogen matches the fuel at the central price. "
          "$^{a}$Dangote's reported 2023 kiln-fuel categories, applied to its two plants only, with biomass at zero.")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    table_africa()
    table_ammonia_user()
    table_robustness()
    table_demand()
    table_transport()
    table_technology()
    table_finance()
    table_fuels()
    print(f"Wrote {len(list(OUT.glob('table_s*.tex')))} tables to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
