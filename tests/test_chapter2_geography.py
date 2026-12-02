"""Regression tests for the Chapter 2 production and delivery geography."""

from __future__ import annotations

import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results" / "chapter2"
sys.path.insert(0, str(ROOT / "analysis"))


@pytest.fixture(scope="module")
def zones():
    if not (ROOT / "data" / "gadm_nga_states.geojson").exists():
        pytest.skip("needs data/gadm_nga_states.geojson (GADM 4.1; see README)")
    from chapter2_geo import hex_zones

    return hex_zones(gpd.read_file(ROOT / "data" / "NG" / "hex_final_NG.geojson"))


def test_border_hexagon_assigned_by_area(zones):
    # Entirely inside Yobe; the legacy centroid rule put it in the North West.
    assert zones["8458091ffffffff"] == "North East"
    assert zones.notna().all() and len(zones) == 552


def test_scaling_homogeneity_holds_where_testable():
    check = pd.read_csv(RESULTS / "production_scaling_homogeneity_check_S2.csv")
    assert not (check.result == "FAIL").any()
    for product in ("hydrogen", "ammonia"):
        assert (check[check["product"] == product].result == "pass").any()
    assert check.max_abs_relative_unit_cost_difference.max() < 1e-6


def test_envelope_shares_and_sites():
    by_zone = pd.read_csv(RESULTS / "production_envelope_by_zone_S2.csv")
    for _, group in by_zone.groupby("product"):
        assert abs(group.share_pct.sum() - 100) < 0.3
    summary = pd.read_csv(RESULTS / "production_envelope_summary_S2.csv").set_index("product")
    assert summary.loc["hydrogen", "cheapest_sites_needed_100pct"] == 6
    assert summary.loc["hydrogen", "envelope_mt_useful_h2_strict_land"] < summary.loc[
        "hydrogen", "envelope_mt_useful_h2"]


def test_matrix_national_best_matches_core():
    matrix = pd.read_csv(RESULTS / "zone_plant_matrix_S2.csv")
    core = pd.read_csv(RESULTS / "comparable_delivered_h2_core.csv")
    core = core[core.finance_scenario == "S2"].assign(short=lambda d: d.plant.str.split().str[0])
    best = matrix[(matrix.circuity_factor == 1.0) & (matrix.is_national_best == True)]  # noqa: E712
    merged = best.merge(core, left_on=["delivery_case", "substitution_pct", "plant"],
                        right_on=["delivery_case", "substitution_pct", "short"])
    assert len(merged) == 24
    assert np.allclose(merged.total, merged.total_eur_per_kg_useful_h2, rtol=1e-6)


def test_route_ranking_robust_to_circuity_factor():
    circuity = pd.read_csv(RESULTS / "circuity_sensitivity_S2.csv")
    assert (circuity.groupby(["substitution_pct", "plant"]).cheaper_route.nunique() == 1).all()
    nh3 = circuity[circuity.delivery_case == "nh3_carrier"]
    assert (nh3.best_zone == "North East").all()


def test_route_breakeven_and_finance_siting():
    be = pd.read_csv(RESULTS / "route_breakeven_S2.csv")
    south = be[be.plant != "Kalambaina"]
    # Holding central cracking cost, NH3 stays cheaper down to below 90% recovery
    # at the southern plants; Kalambaina needs higher recovery than the central case.
    assert (south.breakeven_recovery_at_central_cracking_cost < 0.9).all()
    assert (be[be.plant == "Kalambaina"].breakeven_recovery_at_central_cracking_cost > 0.9).all()
    core = pd.read_csv(RESULTS / "comparable_delivered_h2_core.csv")
    g = core.groupby(["delivery_case", "plant", "substitution_pct"]).best_h3_index.nunique()
    assert (g.xs("nh3_carrier", level=0) == 1).all()
    assert (g.xs("h2_25bar", level=0) > 1).sum() == 5


def test_scale_land_limit_flag():
    scale = pd.read_csv(RESULTS / "scale_explained_S2.csv")
    flagged = scale[scale.land_limit]
    assert set(zip(flagged.delivery_case, flagged.plant, flagged.substitution_pct)) == {("h2_25bar", "Obajana", 100)}
