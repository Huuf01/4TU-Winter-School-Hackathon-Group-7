"""One study area for the replay: the flood engine's area bundle, the drainage area inside it, and the link to the
city-wide tracing tables. Imports the flood engine and the tracing; changes neither."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from contribution_tracing import trace as T  # noqa: E402
from flood_engine import triage as TRI  # noqa: E402
from flood_engine.service import Engine  # noqa: E402

REPO = Path(__file__).resolve().parents[2]


class StudyArea:
    def __init__(self, name: str, data_dir: Path | None = None, engine: Engine | None = None, net: T.Net | None = None):
        import geopandas as gpd
        import shapely
        data_dir = data_dir or REPO / "data"
        self.name = name
        self.data_dir = Path(data_dir)
        self.engine = engine or Engine(data_dir, REPO / "runs")
        self.a = self.engine.area(name)
        b = self.a.buildings
        self.n_bldg = len(b)
        self.bldg_id = b["bldg_id"].astype(str).to_numpy()
        self.roof_m2 = b["footprint_area_m2"].to_numpy(dtype="float64")
        # the engine's size rule (GRO-21: off by default in the engine), so that the comparison programmes
        # "large_roofs" and "all_eligible" keep their meaning; "all_roofs" does not use it
        self.eligible = [TRI.eligible_measures(r, size_rule=True) for r in b.to_dict("records")]
        # buildings inside the drainage area (the bundle is a box around it); a bundle without the outline counts all
        outline = data_dir / name / "drainage_area.gpkg"
        if outline.exists():
            poly = gpd.read_file(outline).union_all()
            self.outline = poly
            self.inside = shapely.contains_xy(poly, b.geometry.representative_point().x.to_numpy(), b.geometry.representative_point().y.to_numpy())
        else:
            self.inside = np.ones(self.n_bldg, bool)
            self.outline = None
        # ring of cells around every building, as one flat index (the engine's depth at a building is the deepest ring cell)
        rings = self.a.ring_index
        self.ring_flat = np.concatenate([np.asarray(r, dtype=np.int64) for r in rings]) if len(rings) else np.zeros(0, np.int64)
        self.ring_len = np.array([len(r) for r in rings])
        self.ring_start = np.concatenate([[0], np.cumsum(self.ring_len)[:-1]])
        self.centre = (float(self.a.xx.mean()), float(self.a.yy.mean()))
        # link to the tracing tables: every tracing building in the box -> row of the bundle building it stands in
        self.net = net or T.Net(data_dir / "citywide" / "tracing")
        nt = self.net
        x0, y0, x1, y1 = self.a.bbox
        cand = np.flatnonzero((nt.bx >= x0) & (nt.bx <= x1) & (nt.by >= y0) & (nt.by <= y1))
        tree = shapely.STRtree(b.geometry.to_numpy())
        pts = shapely.points(nt.bx[cand], nt.by[cand])
        qi, bi = tree.query(pts, predicate="intersects")
        self.t_bldg = np.full(len(nt.bx), -1, dtype=np.int64)  # per tracing building: bundle row or -1
        self.t_bldg[cand[qi]] = bi
        self.b_tbldg = np.full(self.n_bldg, -1, dtype=np.int64)  # per bundle building: tracing building or -1
        self.b_tbldg[bi] = cand[qi]
        self.pipe_of_bldg = np.where(self.b_tbldg >= 0, nt.bpipe[np.maximum(self.b_tbldg, 0)], -1)  # tracing pipe index
        # receivers of the tracing = tracing buildings that are bundle buildings inside the drainage area
        self.recv = np.zeros(len(nt.bx), bool)
        ok = self.t_bldg >= 0
        self.recv[ok] = self.inside[self.t_bldg[ok]]

    def depth_at_buildings(self, depth: np.ndarray) -> np.ndarray:
        """Deepest water in the ring of cells around each building (m), as flood_engine.service.per_building."""
        d = depth.ravel()[self.ring_flat]
        out = np.zeros(self.n_bldg)
        has = self.ring_len > 0
        out[has] = np.maximum.reduceat(d, self.ring_start[has])
        return out
