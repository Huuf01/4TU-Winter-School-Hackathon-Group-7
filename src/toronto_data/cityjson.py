"""Write an area bundle as a semantic 3D city model: CityGML 3.0 data model, CityJSON 2.0 encoding.

City object types used (CityGML module -> CityJSON type):
- Building:       Building, LoD1.2 Solid (footprint extruded from base to roof elevation),
                  semantic surfaces GroundSurface / RoofSurface / WallSurface
- Relief:         TINRelief, the city's 2023 LiDAR TIN (CGVD2013), triangles of the area
- Transportation: Road, LoD0 MultiLineString (street centreline, z from the 5 m DEM)
- LandUse:        LandUse, LoD0 MultiSurface (parks and green spaces, z from the 5 m DEM)
- Generics:       GenericCityObject, sewer pipes as MultiLineString at invert elevation
                  (CityGML has no utility-network module; the Utility Network ADE was not used)
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry.polygon import orient

from .areas import CRS
from .layers import sample

SCALE = 0.001


class Writer:
    def __init__(self, bx):
        self.t = (bx[0], bx[1], 0.0)
        self.idx: dict[tuple, int] = {}
        self.v: list[list[int]] = []
        self.objects: dict = {}

    def vid(self, x, y, z) -> int:
        k = (round((x - self.t[0]) / SCALE), round((y - self.t[1]) / SCALE), round(z / SCALE))
        i = self.idx.get(k)
        if i is None:
            i = self.idx[k] = len(self.v)
            self.v.append(list(k))
        return i

    def ring(self, coords, z) -> list[int]:
        out = [self.vid(x, y, z) for x, y in list(coords)[:-1]]
        return [a for j, a in enumerate(out) if a != out[j - 1]] if len(out) > 1 else out

    # -- building solid
    def prism(self, poly, zb, zt):
        poly = orient(poly, 1.0)  # exterior CCW, holes CW
        rings = [list(poly.exterior.coords)] + [list(r.coords) for r in poly.interiors]
        bottom = [self.ring(r, zb)[::-1] for r in rings]
        top = [self.ring(r, zt) for r in rings]
        walls = []
        for r in rings:
            for (ax, ay), (bx, by) in zip(r[:-1], r[1:]):
                if (ax, ay) == (bx, by):
                    continue
                walls.append([[self.vid(ax, ay, zb), self.vid(bx, by, zb), self.vid(bx, by, zt), self.vid(ax, ay, zt)]])
        shell = [bottom, top] + walls
        return [shell], [0, 1] + [2] * len(walls)

    def building(self, oid, geom, zb, zt, attrs):
        polys = list(geom.geoms) if geom.geom_type == "MultiPolygon" else [geom]
        solids, values = [], []
        for p in polys:
            if p.is_empty or p.area < 0.5:
                continue
            s, v = self.prism(p, zb, zt)
            solids.append(s)
            values.append([v])
        if not solids:
            return False
        sem = {"surfaces": [{"type": "GroundSurface"}, {"type": "RoofSurface"}, {"type": "WallSurface"}]}
        if len(solids) == 1:
            g = {"type": "Solid", "lod": "1.2", "boundaries": solids[0], "semantics": {**sem, "values": values[0]}}
        else:
            g = {"type": "MultiSolid", "lod": "1.2", "boundaries": solids, "semantics": {**sem, "values": values}}
        self.objects[oid] = {"type": "Building", "attributes": attrs, "geometry": [g]}
        return True

    def lines(self, oid, typ, geom, zfun, attrs, lod="0"):
        parts = list(geom.geoms) if geom.geom_type == "MultiLineString" else [geom]
        b = []
        for ln in parts:
            c = np.asarray(ln.coords)
            if len(c) < 2:
                continue
            z = zfun(c)
            b.append([self.vid(x, y, zz) for (x, y), zz in zip(c[:, :2], z)])
        if b:
            self.objects[oid] = {"type": typ, "attributes": attrs,
                                 "geometry": [{"type": "MultiLineString", "lod": lod, "boundaries": b}]}

    def surfaces(self, oid, typ, geom, zfun, attrs, lod="0"):
        polys = list(geom.geoms) if geom.geom_type == "MultiPolygon" else [geom]
        b = []
        for p in polys:
            if p.geom_type != "Polygon" or p.is_empty:
                continue
            p = orient(p, 1.0)
            rings = []
            for r in [p.exterior, *p.interiors]:
                c = np.asarray(r.coords)[:-1, :2]
                rings.append([self.vid(x, y, z) for (x, y), z in zip(c, zfun(c))])
            b.append(rings)
        if b:
            self.objects[oid] = {"type": typ, "attributes": attrs,
                                 "geometry": [{"type": "MultiSurface", "lod": lod, "boundaries": b}]}

    def tin(self, oid, tri, attrs):
        b = []
        for t in tri:
            (x1, y1, _), (x2, y2, _), (x3, y3, _) = t
            if (x2 - x1) * (y3 - y1) - (x3 - x1) * (y2 - y1) < 0:
                t = t[::-1]
            b.append([[self.vid(*p) for p in t]])
        self.objects[oid] = {"type": "TINRelief", "attributes": attrs,
                             "geometry": [{"type": "CompositeSurface", "lod": "1", "boundaries": b}]}

    def dump(self, path: Path, title: str):
        doc = {
            "type": "CityJSON", "version": "2.0",
            "transform": {"scale": [SCALE] * 3, "translate": list(self.t)},
            "metadata": {"title": title, "referenceSystem": "https://www.opengis.net/def/crs/EPSG/0/2952",
                         "geographicalExtent": self.extent()},
            "CityObjects": self.objects, "vertices": self.v,
        }
        path.write_text(json.dumps(doc, separators=(",", ":"), allow_nan=False))

    def extent(self):
        a = np.asarray(self.v, dtype=float) * SCALE + np.asarray(self.t)
        return [*a.min(0).round(3).tolist(), *a.max(0).round(3).tolist()]


def _clean(d: dict) -> dict:
    out = {}
    for k, v in d.items():
        if v is None or (isinstance(v, float) and math.isnan(v)):
            continue
        out[k] = v.item() if hasattr(v, "item") else v
    return out


def _inv_ok(r) -> bool:
    """Both inverts present and plausible (> 30 m; lowest ground in Toronto is Lake Ontario at about 74-75 m in this DEM)."""
    return all(not math.isnan(v) and v > 30 for v in (r.us_invert_m, r.ds_invert_m))


def write(path: Path, bx, title, bld, tri, dem, roads, parks, pipes) -> dict:
    w = Writer(bx)
    skipped = 0
    for _, r in bld.iterrows():
        # Elevations from the 5 m DEM (CGVD2013) at the footprint's representative point: the 3D Massing
        # SURF_ELEV differs from the DEM by up to tens of metres for some buildings (see manifest).
        zb = r.dem_ground_elev_m + r.base_above_ground_m
        zt = r.dem_ground_elev_m + r.height_avg_m
        attrs = _clean(r.drop(["geometry", "bldg_id"]).to_dict())
        if not (zt > zb + 0.1 and w.building(r.bldg_id, r.geometry, zb, zt, attrs)):
            skipped += 1
    # triangles fully inside the box (the DEM covers the full box; the TIN relief stops at the last whole triangle)
    inside = ((tri[:, :, 0] >= bx[0]) & (tri[:, :, 0] <= bx[2]) & (tri[:, :, 1] >= bx[1]) & (tri[:, :, 1] <= bx[3])).all(1)
    w.tin("TIN-2023", tri[inside], {"source": "Open Data Toronto triangular-irregular-network-tin (2023 LiDAR)",
                                    "vertical_datum": "CGVD2013"})
    zdem = lambda c: sample(dem, bx, c[:, 0], c[:, 1])
    for _, r in roads.iterrows():
        w.lines(f"ROAD-{r.street_id}", "Road", r.geometry, zdem, _clean(r.drop(["geometry"]).to_dict()))
    for _, r in parks.iterrows():
        w.surfaces(f"PARK-{r.park_id}", "LandUse", r.geometry, zdem, _clean(r.drop(["geometry"]).to_dict()))
    for _, r in pipes.iterrows():
        def zpipe(c, r=r):
            if _inv_ok(r):
                f = np.r_[0, np.cumsum(np.hypot(*np.diff(c, axis=0).T))]
                f = f / f[-1] if f[-1] > 0 else f
                return r.us_invert_m + f * (r.ds_invert_m - r.us_invert_m)
            return zdem(c)
        a = _clean(r.drop(["geometry"]).to_dict())
        a["function"] = "sewer gravity main"
        a["z_source"] = "invert elevation" if _inv_ok(r) else "ground (invert unknown or implausible)"
        w.lines(f"PIPE-{r.pipe_id}", "GenericCityObject", r.geometry, zpipe, a, lod="1")
    w.dump(path, title)
    return {"city_objects": len(w.objects), "vertices": len(w.v), "buildings_skipped_no_height": skipped,
            "tin_triangles": int(inside.sum())}
