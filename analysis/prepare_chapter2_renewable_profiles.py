"""Cache hourly solar and wind profiles shared by Chapter 2 plant batches."""

import atlite
import geopandas as gpd
import xarray as xr


def main() -> None:
    hexagons = gpd.read_file(snakemake.input.hexagons)
    cutout = atlite.Cutout(snakemake.input.cutout)
    layout = cutout.uniform_layout()
    frequency = snakemake.config["freq"]
    solar = cutout.pv(
        panel=snakemake.config["panel"],
        orientation="latitude_optimal",
        layout=layout,
        shapes=hexagons,
        per_unit=True,
    ).resample(time=frequency).mean().rename({"dim_0": "hexagon"})
    wind = cutout.wind(
        turbine=snakemake.config["turbine"],
        layout=layout,
        shapes=hexagons,
        per_unit=True,
    ).resample(time=frequency).mean().rename({"dim_0": "hexagon"})
    dataset = xr.Dataset({"solar": solar, "wind": wind})
    dataset.attrs.update(
        {
            "panel": snakemake.config["panel"],
            "turbine": snakemake.config["turbine"],
            "frequency": frequency,
            "hexagon_count": len(hexagons),
            "ordering": "data/{country}/hex_final_{country}.geojson row order",
        }
    )
    dataset.to_netcdf(snakemake.output[0])


if __name__ == "__main__":
    main()
