"""Tracing for the viewer: request dict -> response dict (docs/api-contract.md, "POST /trace").

Loads the tracing tables and the drainage areas once (about 0.3 s) and answers each request with the per-rain
arithmetic of contribution_tracing (about 0.05 s for the whole city). Needs numpy, pandas and pyproj only.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np

from . import core as C
from .core import KINDS, LABEL, T

REPO = Path(__file__).resolve().parents[2]
CITY = REPO / "data" / "citywide"
MAX_LIST = 5000  # upper limit of any list in a response, to keep it small enough for the browser (an API limit, not a model parameter)


class Tracer:
    def __init__(self, city: Path | None = None):
        self.city = city or CITY
        self._loaded = False

    def load(self):
        if self._loaded:
            return self
        from pyproj import Transformer
        self.net = T.Net(self.city / "tracing")
        z = np.load(self.city / "areas" / "areas.npz")
        self.pipe_area = z["pipe_area"].astype(np.int64)
        self.area_ids = [str(a) for a in z["area_id"]]
        self.area_index = {a: i for i, a in enumerate(self.area_ids)}
        prof = json.loads((self.city / "areas" / "profiles.json").read_text())
        self.profiles = prof
        self.area_name = {a["area_id"]: a["name"] for a in prof["areas"]}
        self.storms = prof["reference"]["storms"]
        self.b_area = np.where(self.net.bhas, self.pipe_area[np.maximum(self.net.bpipe, 0)], -1)
        self.to_lonlat = Transformer.from_crs(2952, 4326, always_xy=True).transform
        self.bundles: dict[str, tuple] = {}
        self._loaded = True
        return self

    # ------------------------------------------------------------------ inputs
    def rain(self, storm: dict):
        net = self.net
        if "historic" in storm or str(storm.get("preset_id", "")).startswith("hist-"):
            day = storm.get("historic") or storm["preset_id"][5:]
            if day not in self.storms:
                raise ValueError(f"historic storm must be one of {self.storms}")
            p, pk = T.rain_replay(self.city, day, net.px, net.py, scale=float(storm.get("scale", 1.0)))
            return p, pk, {"type": "historic", "storm": day, "scale": float(storm.get("scale", 1.0))}
        if "total_mm" not in storm:
            raise ValueError("storm needs 'historic' (one of the 14 storms) or 'total_mm' and 'duration_h'")
        total, dur_min = float(storm["total_mm"]), float(storm.get("duration_h", 2.0)) * 60.0
        if not (0 < total <= 500 and 5 <= dur_min <= 2880):
            raise ValueError("total_mm must be in (0, 500] and duration_h in [5 min, 48 h]")
        cell = storm.get("cell")
        if cell:
            cx, cy = cell["centre_xy"]
            p, pk = T.rain_block(total, dur_min, net.px, net.py, (float(cx), float(cy), float(cell["radius_m"])),
                                 float(cell.get("track_azimuth_deg", 90.0)), float(cell.get("track_km", 0.0)))
        else:
            p, pk = T.rain_block(total, dur_min, net.px, net.py)
        return p, pk, {"type": "block", "total_mm": total, "duration_h": dur_min / 60.0, "cell": cell or None}

    def bundle_box(self, name: str):
        path = REPO / "data" / name / "manifest.json"
        if not path.exists():
            raise ValueError(f"no bundle {name}")
        m = json.loads(path.read_text())
        box = m.get("bbox")
        if not box:
            raise ValueError(f"bundle {name} has no bbox in its manifest")
        return [float(v) for v in box]

    def receivers(self, rec: dict | None):
        """Mask of the buildings that count as receivers, and a description."""
        net = self.net
        if not rec:
            return np.ones(len(net.bx), dtype=bool), {"kind": "all"}, None
        if "area_id" in rec or "area_ids" in rec:
            ids = rec.get("area_ids") or [rec["area_id"]]
            bad = [a for a in ids if a not in self.area_index]
            if bad:
                raise ValueError(f"unknown drainage area {bad}; ids are listed by GET /drainage-areas/profiles")
            idx = np.array([self.area_index[a] for a in ids])
            return np.isin(self.b_area, idx), {"kind": "drainage_area", "area_ids": ids, "names": [self.area_name[a] for a in ids]}, idx
        if "bundle" in rec or "bbox" in rec:
            x0, y0, x1, y1 = self.bundle_box(rec["bundle"]) if "bundle" in rec else [float(v) for v in rec["bbox"]]
            m = (net.bx >= x0) & (net.bx <= x1) & (net.by >= y0) & (net.by <= y1)
            return m, {"kind": "bundle" if "bundle" in rec else "bbox", "bundle": rec.get("bundle"), "bbox": [x0, y0, x1, y1]}, None
        raise ValueError("receivers needs 'area_id', 'area_ids', 'bundle' or 'bbox'; leave it out for all buildings")

    # ------------------------------------------------------------------ the request
    def trace(self, req: dict) -> dict:
        t0 = time.perf_counter()
        self.load()
        net = self.net
        p, pk, storm = self.rain(req.get("storm") or {})
        recv, rdesc, ridx = self.receivers(req.get("receivers"))
        top_n = int(min(max(req.get("top_roofs", 50), 0), MAX_LIST))
        max_items = int(min(max(req.get("max_items", 1000), 0), MAX_LIST))
        r = T.run(net, p, pk)
        nb = np.bincount(net.bpipe[recv & net.bhas], minlength=net.n)
        exposed, attr, d = C.attribute(net, r, nb)
        tot = {k: float(attr[k].sum()) for k in KINDS}
        total = sum(tot.values())
        sh = C.shares(tot)
        lead, two_way, lead_pts = C.type_of(*(sh[LABEL[k]] if sh[LABEL[k]] is not None else np.nan for k in KINDS))
        if ridx is not None:
            inside = np.isin(self.pipe_area, ridx)
        elif rdesc["kind"] == "all":
            inside = np.ones(net.n, dtype=bool)
        else:
            x0, y0, x1, y1 = rdesc["bbox"]
            inside = (net.px >= x0) & (net.px <= x1) & (net.py >= y0) & (net.py <= y1)
        from_outside = float(sum(attr[k][~inside].sum() for k in KINDS)) / total if total > 0 else None

        hot = np.flatnonzero(exposed > 0)
        hot = hot[np.argsort(-exposed[hot])][:max_items]
        lon0, lat0 = self.to_lonlat(net.sx[hot], net.sy[hot])
        lon1, lat1 = self.to_lonlat(net.ex[hot], net.ey[hot])
        pipes = [{"pipe_id": str(net.asset[i]), "flow_type": str(net.ft[i]), "line_lonlat": [[round(float(a), 6), round(float(b), 6)], [round(float(c), 6), round(float(e), 6)]],
                  "load_ratio": round(float(r["ratio"][i]), 2), "severity": round(float(r["sev"][i]), 3), "exposed_buildings": round(float(exposed[i]), 2),
                  "area_id": self.area_ids[self.pipe_area[i]]}
                 for i, a, b, c, e in zip(hot, lon0, lat0, lon1, lat1)]

        bsev = r["b_sev"] * recv
        eb = np.flatnonzero(bsev > 0)
        n_on = int(len(eb))
        eb = eb[np.argsort(-bsev[eb])][:max_items]
        b_attr = r["b_peak_ls"] / 1000.0 * d[np.maximum(net.bpipe, 0)] * net.bhas
        top = np.argsort(-b_attr)[:top_n]
        top = top[b_attr[top] > 0]
        bldg_id = self.bundle_ids(rdesc.get("bundle")) if rdesc.get("bundle") else None

        def buildings(idx, extra):
            lon, lat = self.to_lonlat(net.bx[idx], net.by[idx])
            out = []
            for n_, (i, lo, la) in enumerate(zip(idx, lon, lat)):
                o = {"lonlat": [round(float(lo), 6), round(float(la), 6)], "xy": [round(float(net.bx[i]), 1), round(float(net.by[i]), 1)], "roof_m2": round(float(net.bfp[i])),
                     "area_id": self.area_ids[self.b_area[i]] if self.b_area[i] >= 0 else None, **extra(n_, i)}
                if bldg_id is not None:
                    o["bldg_id"] = bldg_id(net.bx[i], net.by[i])
                out.append(o)
            return out

        src_area = {k: np.bincount(self.pipe_area, weights=attr[k], minlength=len(self.area_ids)) for k in KINDS}
        src_tot = sum(src_area.values())
        order = np.argsort(-src_tot)
        order = order[src_tot[order] > 0][:50]
        return {
            "storm": {**storm, "rain_mm": {"total_median": round(float(np.median(p)), 1), "peak60_median": round(float(np.median(pk)), 1)}},
            "receivers": {**rdesc, "buildings": int(recv.sum())},
            "kpis": {"pipes_overloaded_city": int((r["sev"] > 0).sum()), "pipes_overloaded_with_receivers": int((exposed > 0).sum()),
                     "buildings_on_overloaded_pipes": n_on, "exposed_buildings": round(float(exposed.sum()), 1),
                     "contribution_share": sh, "contribution_exposed_buildings": {LABEL[k]: round(tot[k], 1) for k in KINDS},
                     "leading_source": lead, "type": two_way, "lead_points": None if np.isnan(lead_pts) else lead_pts,
                     "share_from_outside_receivers": None if from_outside is None else round(from_outside, 3)},
            "overloaded_pipes": pipes,
            "exposed_buildings": buildings(eb, lambda n_, i: {"severity": round(float(bsev[i]), 3), "pipe_id": str(net.asset[net.bpipe[i]])}),
            "top_roofs": buildings(top, lambda n_, i: {"rank": n_ + 1, "runoff_m3": round(float(r["b_runoff_m3"][i]), 1), "peak_l_s": round(float(r["b_peak_ls"][i]), 2),
                                                         "attributed_exposed_buildings": round(float(b_attr[i]), 3), "pipe_id": str(net.asset[net.bpipe[i]])}),
            "contributing_areas": [{"area_id": self.area_ids[i], "name": self.area_name[self.area_ids[i]], "attributed_exposed_buildings": round(float(src_tot[i]), 1),
                                    "share": round(float(src_tot[i] / total), 3), "contribution_share": C.shares({k: src_area[k][i] for k in KINDS})} for i in order],
            "limits": "Screening arithmetic without hydraulics: no surcharge, backwater or travel time; nearest sewer assumed for every roof. See docs/contribution-tracing.md.",
            "seconds": round(time.perf_counter() - t0, 3),
        }

    def bundle_ids(self, name: str):
        """Lookup from a point to the bldg_id of a bundle's building footprint (None if the bundle cannot be read)."""
        if name not in self.bundles:
            try:
                import geopandas as gpd
                import shapely
                g = gpd.read_file(REPO / "data" / name / "buildings.gpkg", columns=["bldg_id"])
                self.bundles[name] = (shapely.STRtree(g.geometry.to_numpy()), g.bldg_id.to_numpy())
            except Exception:  # the ids are a convenience; the response still carries coordinates
                self.bundles[name] = None
        b = self.bundles[name]
        if b is None:
            return None
        import shapely

        def look(x, y):
            hit = b[0].query(shapely.Point(x, y), predicate="intersects")
            return str(b[1][hit[0]]) if len(hit) else None
        return look
