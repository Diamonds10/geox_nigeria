"""Reconstruct and stress-test the land-eligibility layer behind theo_pv/theo_turbines.

Provenance (see Supplementary Note S3): the per-hexagon
counts in data/NG/hex_final_NG.geojson were produced by the Geo-X-data-prep
repository (GLAES placements). GLAES excluded only ocean (250 m buffer),
permanent water, herbaceous wetland and built-up land for both technologies,
plus cropland for PV, using Copernicus LC100 v3.0.1 (2019). No slope, forest
or protected-area exclusion was applied.

This script recounts the GLAES placements per hexagon (validating the counts
GeoX uses) and derives a stricter-land sensitivity that additionally excludes
  * forest (LC100 classes 111-126), and
  * steep slopes, recomputed correctly from the 3-arc-second HydroSHEDS DEM
    with the data-prep thresholds (PV: >= 6.28 deg on N/E/W aspects,
    >= 33 deg on S aspects; wind: >= 8.53 deg).

The data-prep slope rasters are not used: their Sobel gradient is divided by
2 pixel widths instead of 8, which overstates slope roughly fourfold.

Output: parameters/chapter2/land_eligibility/hex_land_eligibility_sensitivity.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from scipy.ndimage import gaussian_filter, sobel

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PREP = ROOT.parent.parent / "Geo-X-data-prep"
HEXAGONS = ROOT / "data" / "NG" / "hex_final_NG.geojson"
OUT = ROOT / "parameters" / "chapter2" / "land_eligibility" / "hex_land_eligibility_sensitivity.csv"

FOREST_CLASSES = range(111, 127)
PV_SLOPE_NEW_DEG = 6.28
PV_SLOPE_S_DEG = 33.0
WIND_SLOPE_DEG = 8.53
ARCSEC3_M = 3 / 3600 * 111_320.0  # metres per 3 arc-seconds of latitude
BLOCK_ROWS = 1500
HALO = 8


def sample_raster(path: Path, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    with rasterio.open(path) as src:
        rows, cols = rasterio.transform.rowcol(src.transform, xs, ys)
        rows, cols = np.asarray(rows), np.asarray(cols)
        inside = (rows >= 0) & (rows < src.height) & (cols >= 0) & (cols < src.width)
        data = src.read(1)
        out = np.zeros(len(xs), dtype=data.dtype)
        out[inside] = data[rows[inside], cols[inside]]
    return out


def slope_aspect_at(dem_path: Path, xs: np.ndarray, ys: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Slope and aspect (degrees) at points, computed block-wise from the DEM."""
    slope = np.full(len(xs), np.nan)
    aspect = np.full(len(xs), np.nan)
    with rasterio.open(dem_path) as src:
        rows, cols = rasterio.transform.rowcol(src.transform, xs, ys)
        rows, cols = np.asarray(rows), np.asarray(cols)
        inside = (rows >= 0) & (rows < src.height) & (cols >= 0) & (cols < src.width)
        for start in range(0, src.height, BLOCK_ROWS):
            stop = min(start + BLOCK_ROWS, src.height)
            pick = inside & (rows >= start) & (rows < stop)
            if not pick.any():
                continue
            lo, hi = max(0, start - HALO), min(src.height, stop + HALO)
            window = rasterio.windows.Window(0, lo, src.width, hi - lo)
            dem = src.read(1, window=window).astype("float32")
            if src.nodata is not None:
                dem[dem == src.nodata] = np.nan
            dem = gaussian_filter(np.nan_to_num(dem, nan=float(np.nanmean(dem))), sigma=1)
            lat = src.transform.f + src.transform.e * (np.arange(lo, hi) + 0.5)
            px_x = (ARCSEC3_M * np.cos(np.radians(lat)))[:, None]
            # Sobel weights sum to 8 pixel widths across the 3x3 stencil.
            gx = sobel(dem, axis=1) / (8 * px_x)
            gy = sobel(dem, axis=0) / (8 * ARCSEC3_M)
            r = rows[pick] - lo
            c = cols[pick]
            gxp, gyp = gx[r, c], gy[r, c]
            slope[pick] = np.degrees(np.arctan(np.hypot(gxp, gyp)))
            # Aspect formula copied from the data-prep script so that the
            # aspect-dependent PV threshold is applied identically; only the
            # gradient scaling (which affects slope, not aspect) is corrected.
            asp = np.degrees(np.arctan2(-gyp, gxp))
            aspect[pick] = np.where(asp < 0, asp + 360, asp)
    return slope, aspect


def load_points(path: Path) -> gpd.GeoDataFrame:
    points = gpd.read_file(path)[["geometry"]].to_crs(4326)
    return points


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-prep", type=Path, default=DEFAULT_PREP)
    args = parser.parse_args()
    prep = args.data_prep
    hexes = gpd.read_file(HEXAGONS)[["h3_index", "theo_pv", "theo_turbines", "geometry"]].to_crs(4326)
    lc_path = prep / "glaes" / "glaes" / "data" / "Nigeria_CLC.tif"
    dem_path = prep / "Slope-Exclusion" / "data" / "dem.tif"

    result = hexes.drop(columns="geometry").set_index("h3_index")
    for tech, shp in (("pv", "Nigeria_pv_placements.shp"), ("wind", "Nigeria_turbine_placements.shp")):
        print(f"{tech}: loading placements")
        pts = load_points(prep / "inputs_glaes" / "processed" / shp)
        pts = gpd.sjoin(pts, hexes[["h3_index", "geometry"]], predicate="within", how="inner")
        xs, ys = pts.geometry.x.to_numpy(), pts.geometry.y.to_numpy()
        print(f"{tech}: sampling land cover and slope for {len(pts):,} placements")
        lc = sample_raster(lc_path, xs, ys)
        forest = np.isin(lc, list(FOREST_CLASSES))
        slope, aspect = slope_aspect_at(dem_path, xs, ys)
        if tech == "pv":
            south = (aspect > 135) & (aspect < 225)
            steep = np.where(south, slope >= PV_SLOPE_S_DEG, slope >= PV_SLOPE_NEW_DEG)
        else:
            steep = slope >= WIND_SLOPE_DEG
        steep = np.nan_to_num(steep, nan=0).astype(bool)
        frame = pd.DataFrame({
            "h3_index": pts.h3_index.to_numpy(), "forest": forest, "steep": steep,
            "strict_keep": ~(forest | steep),
        })
        grouped = frame.groupby("h3_index").agg(
            recount=("forest", "size"), on_forest=("forest", "sum"),
            on_steep=("steep", "sum"), strict=("strict_keep", "sum"),
        )
        grouped.columns = [f"{tech}_{c}" for c in grouped.columns]
        result = result.join(grouped)
        print(f"{tech}: forest {forest.mean():.1%}, steep {steep.mean():.1%}, "
              f"excluded by either {(forest | steep).mean():.1%}")
    result = result.fillna(0)
    for tech, col in (("pv", "theo_pv"), ("wind", "theo_turbines")):
        share = (result[f"{tech}_strict"] / result[f"{tech}_recount"]).where(result[f"{tech}_recount"] > 0, 0)
        result[f"{col}_strict"] = (result[col] * share).round().astype(int)
        diff = (result[f"{tech}_recount"] - result[col]).abs().sum() / result[col].sum()
        print(f"{tech}: recount vs GeoX counts, total absolute difference {diff:.2%}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    result.reset_index().to_csv(OUT, index=False)
    print(f"Wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
