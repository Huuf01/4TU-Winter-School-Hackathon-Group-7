"""Viewer copy: what connects a study area to the rest of the city.

Writes one small GeoJSON (EPSG:4326) for the map:
  kind = "trunk"   the City's trunk sewers, one feature per named trunk sewer
                   (file "Trunk Sewer" of sewer-gravity-mains, Open Data Toronto,
                   Open Government Licence - Toronto; not part of the repo data)
  kind = "onward"  street-water sewers outside a study area that carry its water on,
                   followed pipe by pipe (field `nxt`) in data/citywide/tracing/network.npz
  kind = "end"     points where the area's sewer trees end (hand-over to a trunk sewer or outfall)

Nothing here is a model result: it is geometry from the two files, simplified to 3 m.

    python src/web/scripts/build_connections.py <trunk-sewer-2952.gpkg> <out.geojson> [DA034 DA036 DA272]
"""
import json
import sys
import warnings

import geopandas as gpd
import numpy as np
from shapely.geometry import LineString, MultiLineString, Point

warnings.filterwarnings("ignore")
trunk_path, out_path = sys.argv[1], sys.argv[2]
study = sys.argv[3:] or ["DA034", "DA036", "DA272"]

rows = []

trunk = gpd.read_file(trunk_path)
for name, grp in trunk.groupby("Trunk Sewer Name"):
    geom = grp.geometry.union_all() if hasattr(grp.geometry, "union_all") else grp.geometry.unary_union
    rows.append(
        {
            "kind": "trunk",
            "name": str(name),
            "km": round(float(grp.geometry.length.sum()) / 1000, 1),
            "area_id": None,
            "through": None,
            "geometry": geom.simplify(3.0),
        }
    )

net = np.load("data/citywide/tracing/network.npz", allow_pickle=True)
areas = np.load("data/citywide/areas/areas.npz", allow_pickle=True)
nxt, pipe_area, ids = net["nxt"], areas["pipe_area"], [str(a) for a in areas["area_id"]]
sx, sy, ex, ey, length = net["sx"], net["sy"], net["ex"], net["ey"], net["len_m"]

for area in study:
    k = ids.index(area)
    onward, ends = [], set()
    seen = set()
    for i in np.where(pipe_area == k)[0]:
        j = int(i)
        while True:
            nx = int(nxt[j])
            if nx < 0:
                ends.add(j)
                break
            if pipe_area[nx] != k:
                j = nx
                while j >= 0 and j not in seen:
                    seen.add(j)
                    onward.append(j)
                    j = int(nxt[j])
                break
            j = nx
    if onward:
        through = sorted({ids[int(pipe_area[j])] for j in onward})
        rows.append(
            {
                "kind": "onward",
                "name": None,
                "km": round(float(length[onward].sum()) / 1000, 1),
                "area_id": area,
                "through": ",".join(through),
                "geometry": MultiLineString([LineString([(sx[j], sy[j]), (ex[j], ey[j])]) for j in onward]),
            }
        )
    for j in sorted(ends):
        rows.append(
            {"kind": "end", "name": None, "km": None, "area_id": area, "through": None, "geometry": Point(ex[j], ey[j])}
        )

gdf = gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:2952").to_crs("EPSG:4326")
fc = json.loads(gdf.to_json(drop_id=True))


def rnd(c):
    return [rnd(x) for x in c] if isinstance(c[0], (list, tuple)) else [round(c[0], 6), round(c[1], 6)]


for f in fc["features"]:
    f["geometry"]["coordinates"] = rnd(f["geometry"]["coordinates"])
with open(out_path, "w") as fh:
    json.dump(fc, fh, separators=(",", ":"))
kinds = [r["kind"] for r in rows]
print({k: kinds.count(k) for k in ("trunk", "onward", "end")}, "trunk km", round(sum(r["km"] for r in rows if r["kind"] == "trunk"), 1))
for r in rows:
    if r["kind"] == "onward":
        print("onward", r["area_id"], r["km"], "km through", r["through"])
