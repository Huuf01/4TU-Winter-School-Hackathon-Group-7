"""Drainage areas, step 3: build the area bundle of a drainage area with the data layer, so that the flood engine and
the viewer run there. The bundle box is the bounding box of the area's main parts.

Usage (from src/): python -m drainage_areas.package --raw ~/toronto/raw --area-id DA036 [--name briar-hill] [--out ../data]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import geopandas as gpd
from pyproj import Transformer

from toronto_data import build as data_build

MIN_PART_SHARE = 0.05  # PROPOSAL: parts smaller than 5 % of the area do not widen the bundle box
REPO = Path(__file__).resolve().parents[2]
AREAS = REPO / "data" / "citywide" / "areas"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--area-id", required=True)
    ap.add_argument("--name", help="folder name of the bundle; default: the area id in lower case")
    ap.add_argument("--out", type=Path, default=REPO / "data")
    a = ap.parse_args(argv)
    g = gpd.read_file(AREAS / "areas.gpkg", engine="pyogrio")
    g = g[g.area_id == a.area_id]
    if g.empty:
        raise SystemExit(f"no drainage area {a.area_id}")
    # box around the parts that hold at least MIN_PART_SHARE of the area: stray cells of an interlocked area do not widen the bundle
    parts = gpd.GeoSeries(list(g.geometry.iloc[0].geoms) if g.geometry.iloc[0].geom_type == "MultiPolygon" else [g.geometry.iloc[0]], crs=g.crs)
    x0, y0, x1, y1 = parts[parts.area >= MIN_PART_SHARE * parts.area.sum()].total_bounds
    t = Transformer.from_crs(2952, 4326, always_xy=True)
    lon0, lat0 = t.transform(x0, y0)
    lon1, lat1 = t.transform(x1, y1)
    name = a.name or a.area_id.lower()
    out = a.out / name
    data_build.main(["--raw", str(a.raw), "--area", name, "--bbox", str(lon0), str(lat0), str(lon1), str(lat1), "--out", str(out)])
    m = json.loads((out / "manifest.json").read_text())
    row = g.iloc[0]
    m["name"] = f"{row['name']} (drainage area {a.area_id})"
    m["drainage_area"] = {"area_id": a.area_id, "name": row["name"], "outline": "drainage_area.gpkg", "outline_web": "web/drainage_area_4326.geojson",
                          "note": "The bundle is the bounding box of the main parts of the drainage area; the outline marks the area inside it."}
    (out / "manifest.json").write_text(json.dumps(m, indent=1, default=str))
    g.to_file(out / "drainage_area.gpkg", driver="GPKG", engine="pyogrio")
    g.to_crs(4326).to_file(out / "web" / "drainage_area_4326.geojson", driver="GeoJSON", engine="pyogrio")
    print(f"bundle {out}: box {[round(v) for v in m['bbox']]}, {round((m['bbox'][2] - m['bbox'][0]) * (m['bbox'][3] - m['bbox'][1]) / 1e6, 2)} km2")


if __name__ == "__main__":
    main()
