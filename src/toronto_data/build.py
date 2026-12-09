"""Build one area bundle under data/<area>/ (GRO-1).

    python -m toronto_data.build --raw ~/toronto/raw --area area1 --out data/area1
    python -m toronto_data.build --raw ~/toronto/raw --area custom --bbox -79.43 43.63 -79.40 43.65 --out data/custom

Then check it with:  python -m toronto_data.validate data/area1
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import time
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

from . import cityjson, layers, web_layers
from .areas import AREAS, CELL, CRS, box_2952


def write_tif(path: Path, arr: np.ndarray, bx, nodata=None):
    with rasterio.open(path, "w", driver="GTiff", height=arr.shape[0], width=arr.shape[1], count=1,
                       dtype=arr.dtype, crs=CRS, transform=from_origin(bx[0], bx[3], CELL, CELL),
                       nodata=nodata, compress="deflate") as f:
        f.write(arr, 1)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--area", default="area1")
    ap.add_argument("--bbox", type=float, nargs=4, metavar=("LON0", "LAT0", "LON1", "LAT1"))
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    area = AREAS.get(a.area, {"name": a.area, "lonlat": tuple(a.bbox) if a.bbox else None})
    if a.bbox:
        area = {**area, "lonlat": tuple(a.bbox)}
    bx = box_2952(*area["lonlat"])
    out = a.out
    (out / "web").mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    log = {}

    tri = layers.tin_triangles(a.raw, bx)
    dem, filled = layers.dem_5m(tri, bx)
    write_tif(out / "dem_5m.tif", dem, bx)
    log["dem"] = {"shape": list(dem.shape), "cells_filled_nearest": filled, "min": float(dem.min()), "max": float(dem.max())}

    roads, streets_all = layers.streets(a.raw, bx)
    bld = layers.buildings(a.raw, bx, dem)
    bld, permits = layers.green_roofs(a.raw, bx, bld, streets_all)
    bld.to_file(out / "buildings.gpkg", driver="GPKG")
    permits.to_file(out / "green_roof_permits.gpkg", driver="GPKG")
    d = (bld["massing_surf_elev_m"] - bld["dem_ground_elev_m"])
    log["buildings"] = {"count": len(bld), "existing_green_roof": int(bld["existing_green_roof"].sum()),
                        "green_roof_permits_located_in_area": len(permits),
                        "green_roof_permits_matched_to_building": int(permits["bldg_id"].notna().sum()) if len(permits) else 0,
                        "massing_ground_minus_dem_m_median": round(float(d.median()), 2),
                        "massing_ground_minus_dem_m_p05_p95": [round(float(d.quantile(.05)), 2), round(float(d.quantile(.95)), 2)],
                        "building_use_counts": bld["building_use"].value_counts().to_dict()}

    frac, nocls = layers.impervious_fraction(a.raw, bx)
    write_tif(out / "impervious_fraction_5m.tif", frac, bx)
    log["impervious"] = {"mean_fraction": round(float(frac.mean()), 3), "pixels_1m_without_class": nocls,
                         "classes_counted": layers.IMPERVIOUS_CLASSES}

    roads.to_file(out / "streets.gpkg", driver="GPKG")
    pk = layers.parks(a.raw, bx)
    pk.to_file(out / "parks.gpkg", driver="GPKG")
    pipes = layers.sewers(a.raw, bx)
    pipes.to_file(out / "sewers.gpkg", driver="GPKG")
    log["streets"], log["parks"] = len(roads), len(pk)
    log["sewers"] = {"count": len(pipes), "flow_type": pipes["flow_type"].value_counts().to_dict(),
                     "with_both_inverts": int(pipes[["us_invert_m", "ds_invert_m"]].notna().all(1).sum())}

    (out / "storms.json").write_text(json.dumps(layers.storms(a.raw, bx), indent=1, allow_nan=False))

    log["cityjson"] = cityjson.write(out / "citymodel.city.json", bx, area["name"], bld, tri, dem, roads, pk, pipes)

    web = bld.to_crs("EPSG:4326")[["bldg_id", "height_avg_m", "base_above_ground_m", "storeys_est", "building_use",
                                   "existing_green_roof", "footprint_area_m2", "geometry"]]
    web.to_file(out / "web" / "buildings_4326.geojson", driver="GeoJSON")
    log["web_layers"] = web_layers.write(out)  # offline basemap for the viewer (GRO-8)

    manifest = {
        "area": a.area, "name": area["name"], "lonlat_bbox": list(area["lonlat"]),
        "crs": CRS, "bbox": list(bx), "cell_size_m": CELL, "vertical_datum": "CGVD2013 (TIN/DEM); building ground and roof elevations taken from the DEM; 3D Massing SURF_ELEV kept as massing_surf_elev_m (datum not stated)",
        "created": dt.datetime.now().isoformat(timespec="seconds"), "runtime_s": round(time.time() - t0, 1),
        "files": {
            "dem_5m.tif": "5 m DEM from the city TIN (linear on triangles), float32, m",
            "impervious_fraction_5m.tif": "share of building/road/other-paved per 5 m cell (Land Cover 2018)",
            "buildings.gpkg": "3D Massing 2025 footprints with heights, storeys (estimate), use (zoning proxy), green-roof flag",
            "green_roof_permits.gpkg": "green-roof permits located by address interpolation, with matched bldg_id",
            "streets.gpkg": "street centrelines", "parks.gpkg": "green spaces / parks",
            "sewers.gpkg": "gravity sewer mains with diameter, inverts, slope, flow type",
            "storms.json": "historical storm presets (gauges) and the synthetic storm parameter list",
            "citymodel.city.json": "CityJSON 2.0 (CityGML 3.0 model): LoD1.2 buildings, TIN relief, roads, parks, sewer pipes",
            "web/buildings_4326.geojson": "derived copy in EPSG:4326 for MapLibre (not part of the one-CRS check)",
            "web/streets_4326.geojson": "derived copy in EPSG:4326 for the viewer's offline basemap",
            "web/parks_4326.geojson": "derived copy in EPSG:4326 for the viewer's offline basemap",
            "web/sewers_4326.geojson": "derived copy in EPSG:4326 for the viewer's offline basemap",
        },
        "summary": log,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, default=str))
    print(json.dumps(manifest["summary"], indent=1, default=str))


if __name__ == "__main__":
    main()
