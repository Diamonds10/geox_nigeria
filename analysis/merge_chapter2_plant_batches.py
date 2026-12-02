"""Merge independently solved plant batches with strict coverage checks."""

import geopandas as gpd
import pandas as pd


def merge_batches(base, batches):
    """Return batches merged in the base H3 order after integrity checks."""
    if not batches:
        raise ValueError("No plant batches were supplied")
    expected_columns = list(batches[0].columns)
    for index, batch in enumerate(batches[1:], start=1):
        if list(batch.columns) != expected_columns:
            raise ValueError(f"Plant batch {index} has a different schema")
    combined = gpd.GeoDataFrame(
        pd.concat(batches, ignore_index=True),
        geometry="geometry",
        crs=batches[0].crs,
    )
    if combined["h3_index"].duplicated().any():
        duplicates = combined.loc[
            combined["h3_index"].duplicated(), "h3_index"
        ].tolist()
        raise ValueError(f"Duplicate h3 indexes across plant batches: {duplicates[:10]}")
    expected = list(base["h3_index"])
    actual = set(combined["h3_index"])
    missing = [value for value in expected if value not in actual]
    extra = [value for value in actual if value not in set(expected)]
    if missing or extra or len(combined) != len(base):
        raise ValueError(
            f"Plant batch coverage failed: missing={missing[:10]}, "
            f"extra={extra[:10]}, rows={len(combined)}, expected={len(base)}"
        )
    combined = combined.set_index("h3_index").loc[expected].reset_index()
    return gpd.GeoDataFrame(combined, geometry="geometry", crs=base.crs)


def main() -> None:
    base = gpd.read_file(snakemake.input.hexagons)
    batches = [gpd.read_file(path) for path in snakemake.input.batches]
    combined = merge_batches(base, batches)
    combined.to_file(str(snakemake.output), driver="GeoJSON", encoding="utf-8")


if __name__ == "__main__":
    main()
