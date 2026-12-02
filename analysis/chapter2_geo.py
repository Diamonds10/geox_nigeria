"""Shared geography helpers for Chapter 2 spatial analyses."""

from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parent.parent
STATES = ROOT / "data" / "gadm_nga_states.geojson"

GEO_ZONE = {
    "Abia": "South East", "Anambra": "South East", "Ebonyi": "South East",
    "Enugu": "South East", "Imo": "South East",
    "AkwaIbom": "South South", "Akwa Ibom": "South South", "Bayelsa": "South South",
    "CrossRiver": "South South", "Cross River": "South South", "Delta": "South South",
    "Edo": "South South", "Rivers": "South South",
    "Ekiti": "South West", "Lagos": "South West", "Ogun": "South West",
    "Ondo": "South West", "Osun": "South West", "Oyo": "South West",
    "Abuja": "North Central", "FederalCapitalTerritory": "North Central",
    "Federal Capital Territory": "North Central", "Benue": "North Central",
    "Kogi": "North Central", "Kwara": "North Central", "Nasarawa": "North Central",
    "Niger": "North Central", "Plateau": "North Central",
    "Adamawa": "North East", "Bauchi": "North East", "Borno": "North East",
    "Gombe": "North East", "Taraba": "North East", "Yobe": "North East",
    "Jigawa": "North West", "Kaduna": "North West", "Kano": "North West",
    "Katsina": "North West", "Kebbi": "North West", "Sokoto": "North West",
    "Zamfara": "North West",
}
ZONES = ["North East", "North West", "North Central", "South West", "South South", "South East"]
PLANTS = ["Obajana", "Ibese", "Obu", "Kalambaina"]


def state_shapes() -> gpd.GeoDataFrame:
    features = json.loads(STATES.read_text())["features"]
    return gpd.GeoDataFrame(
        {"state": [f["properties"]["state"] for f in features]},
        geometry=[shape(f["geometry"]) for f in features], crs=4326,
    )


def smoothed_zone_shapes() -> gpd.GeoDataFrame:
    """Return geopolitical-zone outlines smoothed in a metric CRS."""
    states = state_shapes()
    states["zone"] = states["state"].map(GEO_ZONE)
    zones = states.dissolve("zone")
    output_crs = zones.crs
    zones = zones.to_crs(32632)
    zones["geometry"] = zones.buffer(3_000).buffer(-3_000).simplify(3_000)
    return zones.to_crs(output_crs)


def hex_zones(hexes: gpd.GeoDataFrame) -> pd.Series:
    """Geopolitical zone of each hexagon by majority area overlap with states.

    Hexagons that do not intersect any (simplified) state polygon take the zone
    of the nearest state polygon. Earlier scripts used the state containing the
    centroid with a nearest-state-centroid fallback, which misassigned border
    hexagons (for example 8458091ffffffff, entirely in Yobe, to the North West).
    """
    states = state_shapes().to_crs(6933)
    states["zone"] = states["state"].map(GEO_ZONE)
    if states["zone"].isna().any():
        raise ValueError(f"Unmapped states: {sorted(states.state[states.zone.isna()])}")
    cells = hexes[["h3_index", "geometry"]].to_crs(6933)
    overlap = gpd.overlay(cells, states[["zone", "geometry"]], how="intersection")
    overlap["area"] = overlap.area
    areas = overlap.groupby(["h3_index", "zone"])["area"].sum().unstack(fill_value=0.0)
    zones = areas.idxmax(axis=1)
    for h3 in cells.h3_index[~cells.h3_index.isin(zones.index)]:
        geom = cells.set_index("h3_index").geometry[h3]
        zones[h3] = states.loc[states.distance(geom).idxmin(), "zone"]
    return zones.reindex(cells.h3_index.to_numpy())
