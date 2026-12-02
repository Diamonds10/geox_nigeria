#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
export MPLCONFIGDIR="${MPLCONFIGDIR:-$PWD/.cache/matplotlib}"
export XDG_CACHE_HOME="${XDG_CACHE_HOME:-$PWD/.cache}"
PYTHON_BIN="${PYTHON_BIN:-python}"

for scenario in S1 S2 S3 S4; do
  for substitution in 30 60 100; do
    "$PYTHON_BIN" analysis/validate_chapter2_pilot.py \
      --scenario "$scenario" --substitution "$substitution" --delivery-case h2_25bar
    "$PYTHON_BIN" analysis/validate_chapter2_ammonia.py \
      --scenario "$scenario" --substitution "$substitution"
  done
done

"$PYTHON_BIN" analysis/calculate_cracker_sensitivity.py
"$PYTHON_BIN" analysis/calculate_nh3_receiving_terminal.py
"$PYTHON_BIN" analysis/build_chapter2_comparable_results.py
"$PYTHON_BIN" analysis/build_chapter2_ammonia_user_contrast.py
"$PYTHON_BIN" analysis/build_chapter2_fixed_om_sensitivity.py
"$PYTHON_BIN" analysis/calculate_final_h2_boundary_sensitivity.py
"$PYTHON_BIN" analysis/build_chapter2_pipeline_bounds.py
"$PYTHON_BIN" analysis/build_chapter2_route_ranking_by_cracker.py
"$PYTHON_BIN" analysis/build_chapter2_scale_spatial_results.py
"$PYTHON_BIN" analysis/build_fuel_abatement_baseline.py
"$PYTHON_BIN" analysis/build_chapter2_validated_mac.py
"$PYTHON_BIN" analysis/build_chapter2_cracker_heat_sensitivity.py
"$PYTHON_BIN" analysis/build_chapter2_kiln_efficiency_sensitivity.py
"$PYTHON_BIN" analysis/build_chapter2_transport_finance_decomposition.py
"$PYTHON_BIN" analysis/build_chapter2_water_sensitivity.py
"$PYTHON_BIN" analysis/build_chapter2_2030_renewable_capex_sensitivity.py
"$PYTHON_BIN" analysis/build_chapter2_run_inventory.py
"$PYTHON_BIN" analysis/validate_chapter2_complete.py
"$PYTHON_BIN" analysis/plot_cement_demand_centres.py
"$PYTHON_BIN" analysis/plot_chapter2_system_boundaries.py
"$PYTHON_BIN" analysis/plot_chapter2_final_figures.py
"$PYTHON_BIN" analysis/plot_chapter2_draft_figures.py
"$PYTHON_BIN" analysis/plot_chapter2_scale_mechanism.py
"$PYTHON_BIN" analysis/plot_chapter2_zone_cost_breakdown.py
"$PYTHON_BIN" analysis/plot_chapter2_cost_reduction_pathway.py
"$PYTHON_BIN" analysis/figA3_finance_derivation.py
"$PYTHON_BIN" analysis/build_chapter2_production_envelope.py
"$PYTHON_BIN" analysis/build_chapter2_capacity_allocation.py
"$PYTHON_BIN" analysis/build_chapter2_zone_plant_matrix.py
# The trade script writes the reconciled table that Figure 1 panel c reads, so it runs first.
"$PYTHON_BIN" analysis/plot_chapter2_africa_trade.py
"$PYTHON_BIN" analysis/plot_chapter2_africa_context.py
"$PYTHON_BIN" analysis/plot_chapter2_framework.py
"$PYTHON_BIN" analysis/plot_chapter2_production_potential.py
"$PYTHON_BIN" analysis/plot_chapter2_delivery_geography.py
"$PYTHON_BIN" analysis/plot_chapter2_route_comparison_technical.py
"$PYTHON_BIN" analysis/plot_chapter2_route_comparison.py
# Figure 4 combines the delivery map and cost build-up with the carrier comparison.
"$PYTHON_BIN" analysis/plot_chapter2_supply_and_carrier.py
"$PYTHON_BIN" analysis/plot_chapter2_abatement_competitiveness.py
"$PYTHON_BIN" analysis/plot_chapter2_finance_drivers.py
"$PYTHON_BIN" analysis/plot_chapter2_scale_explained_technical.py
"$PYTHON_BIN" analysis/plot_chapter2_scale_explained.py
"$PYTHON_BIN" analysis/plot_chapter2_cracker_heat_sensitivity.py
"$PYTHON_BIN" analysis/build_chapter2_supplementary_tables.py
"$PYTHON_BIN" -m pytest -q tests

echo "PASS: Chapter 2 tables, figures, inventories, validations, and tests are current."
