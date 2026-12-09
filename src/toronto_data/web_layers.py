"""EPSG:4326 copies of the street, park and sewer layers for the viewer's offline basemap (GRO-8).

Run on its own for an existing bundle:  python -m toronto_data.web_layers data/area1
build.py also calls it, so a rebuilt bundle has them.
"""

import sys
from pathlib import Path

import geopandas as gpd

LAYERS = {
    "streets": ["street_id", "name", "road_class"],
    "parks": ["park_id", "name", "area_class"],
    "sewers": ["pipe_id", "flow_type", "diameter_mm"],
}


def write(out: Path) -> dict:
    """Write web/<layer>_4326.geojson for each layer; returns the feature counts."""
    (out / "web").mkdir(exist_ok=True)
    counts = {}
    for name, cols in LAYERS.items():
        g = gpd.read_file(out / f"{name}.gpkg")
        g = g[[c for c in cols if c in g.columns] + ["geometry"]].to_crs("EPSG:4326")
        g["geometry"] = g.geometry.simplify(0.000005)  # ~0.5 m: smaller files, no visible change
        g.to_file(out / "web" / f"{name}_4326.geojson", driver="GeoJSON", COORDINATE_PRECISION=6)
        counts[name] = len(g)
    return counts


if __name__ == "__main__":
    print(write(Path(sys.argv[1] if len(sys.argv) > 1 else "data/area1")))
