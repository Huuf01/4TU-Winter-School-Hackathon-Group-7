"""Area loading, the static drainage structure, and one simulation run.

Method (details and limits in docs/flood-engine.md):

1. Terrain = 5 m DEM with building footprints raised to their roof level, so water
   runs around buildings and roof water drains off onto the street next to them.
2. A priority flood from the area edge gives every cell a receiver (a drainage tree
   towards the edge) and a spill level. Cells below their spill level form depressions.
3. Per run: rain minus losses and roof storage is passed down the tree, upstream first.
   Sewer inlets on the way take water up to their pipe's capacity over the storm.
   Water reaching a depression fills it (level found by bisection); what does not fit
   spills on. Water reaching the edge leaves the area.

Steps 1-2 depend only on the area and are computed once when the engine loads.
"""

from __future__ import annotations

import heapq
import json
import math
import os

# A PROJ_LIB / PROJ_DATA pointing at another PROJ install (e.g. PostGIS on Windows) breaks rasterio's
# EPSG lookups ("proj.db ... comes from another PROJ installation"). Let rasterio use its own data.
for _v in ("PROJ_LIB", "PROJ_DATA"):
    os.environ.pop(_v, None)
from dataclasses import dataclass, field
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio import features
from rasterio.transform import rowcol
from scipy import ndimage

from . import config as C
from . import rain as R

NEIGH = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))
REPO = Path(__file__).resolve().parents[2]


# ------------------------------------------------------------------ drainage structure
def priority_flood(z: np.ndarray):
    """Priority flood (Barnes et al. 2014) that also records each cell's receiver.

    Returns filled levels, receiver index per cell (-1 = leaves the area), and the
    order cells were reached (downstream first).
    """
    nr, nc = z.shape
    zf = z.ravel().tolist()
    n = nr * nc
    filled = list(zf)
    recv = [-1] * n
    closed = bytearray(n)
    order = []
    heap = []
    cnt = 0
    for r in range(nr):
        for c in range(nc):
            if r in (0, nr - 1) or c in (0, nc - 1):
                i = r * nc + c
                closed[i] = 1
                heap.append((zf[i], cnt, i))
                cnt += 1
    heapq.heapify(heap)
    pop, push = heapq.heappop, heapq.heappush
    while heap:
        h, _, i = pop(heap)
        order.append(i)
        r, c = divmod(i, nc)
        for dr, dc in NEIGH:
            rr, cc = r + dr, c + dc
            if 0 <= rr < nr and 0 <= cc < nc:
                j = rr * nc + cc
                if not closed[j]:
                    closed[j] = 1
                    fj = zf[j] if zf[j] > h else h
                    filled[j] = fj
                    recv[j] = i
                    cnt += 1
                    push(heap, (fj, cnt, j))
    return np.array(filled).reshape(z.shape), np.array(recv), np.array(order)


def scs_runoff_mm(p: np.ndarray, cn: float) -> np.ndarray:
    """SCS curve-number runoff depth (TR-55): Q = (P - 0.2S)^2 / (P + 0.8S) for P > 0.2S."""
    s = 25400.0 / cn - 254.0
    ia = 0.2 * s
    return np.where(p > ia, (p - ia) ** 2 / (p + 0.8 * s), 0.0)


def manning_full_m3s(d_m: np.ndarray, slope: np.ndarray, n: float) -> np.ndarray:
    """Full-bore capacity of a circular pipe, Manning: Q = A R^(2/3) S^(1/2) / n."""
    a = math.pi * d_m ** 2 / 4.0
    rh = d_m / 4.0
    return a * rh ** (2.0 / 3.0) * np.sqrt(slope) / n


@dataclass
class Area:
    name: str
    bundle: Path
    transform: object
    shape: tuple
    crs: str
    bbox: list
    dem: np.ndarray
    impervious: np.ndarray
    z: np.ndarray  # terrain with buildings raised
    bldg_index: np.ndarray  # cell -> building row, -1 for ground
    ring_index: list  # building row -> flat indices of the ground cells around it
    roof_cells: list  # building row -> flat indices of its roof cells
    buildings: gpd.GeoDataFrame
    pipes: gpd.GeoDataFrame
    pipe_cells: list  # pipe row -> flat ground-cell indices
    cell_intake_m3s: np.ndarray  # sewer intake capacity per cell (m3/s), from pipe capacity
    recv: list
    order_rev: list
    comp_of: list  # cell -> depression id or -1
    comp_pour: np.ndarray
    comp_cells: list
    comp_cap_m3: np.ndarray
    presets: dict
    xx: np.ndarray
    yy: np.ndarray
    notes: dict = field(default_factory=dict)

    @property
    def cell_area(self) -> float:
        return abs(self.transform.a * self.transform.e)


def _rasterise_buildings(b: gpd.GeoDataFrame, transform, shape):
    idx = features.rasterize(((g, i) for i, g in enumerate(b.geometry)), out_shape=shape,
                             transform=transform, fill=-1, dtype="int32")
    # buildings smaller than a cell: give them the cell under their centroid if it is free
    present = np.zeros(len(b), bool)
    present[np.unique(idx[idx >= 0])] = True
    for i in np.flatnonzero(~present):
        p = b.geometry.iloc[i].representative_point()
        r, c = rowcol(transform, p.x, p.y)
        if 0 <= r < shape[0] and 0 <= c < shape[1] and idx[r, c] < 0:
            idx[r, c] = i
    return idx


def _pipe_cells(pipes: gpd.GeoDataFrame, transform, shape, ground: np.ndarray):
    out = []
    for g in pipes.geometry:
        cells = set()
        if g is not None and not g.is_empty:
            L = g.length
            for d in np.linspace(0, L, max(2, int(L / 2.5) + 1)):
                p = g.interpolate(d)
                r, c = rowcol(transform, p.x, p.y)
                if 0 <= r < shape[0] and 0 <= c < shape[1] and ground[r, c]:
                    cells.add(r * shape[1] + c)
        out.append(np.array(sorted(cells), dtype=np.int64))
    return out


def _pipe_capacity(p: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    p = p.copy()
    p["accepts_surface_runoff"] = p["flow_type"].isin(C.SURFACE_RUNOFF_FLOW_TYPES)
    p["combined_sewer"] = p["flow_type"].eq("Combined")
    s = p["slope"].astype(float)
    valid = s.notna() & (s >= C.MIN_SLOPE)
    med = float(s[valid].median()) if valid.any() else 0.005
    p["slope_used"] = np.where(valid, s, np.where(s.notna() & (s < C.MIN_SLOPE) & (s > -1), C.MIN_SLOPE, med))
    p["slope_flag"] = np.where(valid, "", np.where(s.notna(), "below minimum: set to minimum", "missing inverts: median slope"))
    d = p["diameter_mm"].astype(float) / 1000.0
    p["capacity_m3s"] = np.where(d.notna() & (d > 0), manning_full_m3s(d.fillna(0).to_numpy(), p["slope_used"].to_numpy(), C.MANNING_N), 0.0)
    # incremental intake: a pipe can take from its own street what its upstream pipes do not already fill
    acc = p[p["accepts_surface_runoff"]]
    up = acc.groupby("ds_manhole")["capacity_m3s"].sum()
    upstream_q = p["us_manhole"].map(up).fillna(0.0)
    p["intake_m3s"] = np.where(p["accepts_surface_runoff"], np.maximum(p["capacity_m3s"] - upstream_q, 0.0), 0.0)
    return p


def load_area(name: str = "area1", data_dir: Path | None = None) -> Area:
    bundle = (data_dir or REPO / "data") / name
    with rasterio.open(bundle / "dem_5m.tif") as src:
        dem = src.read(1).astype("float64")
        transform, crs = src.transform, src.crs.to_string()
        bounds = list(src.bounds)
    with rasterio.open(bundle / "impervious_fraction_5m.tif") as src:
        imp = np.clip(src.read(1).astype("float64"), 0, 1)
    shape = dem.shape
    b = gpd.read_file(bundle / "buildings.gpkg").reset_index(drop=True)
    bidx = _rasterise_buildings(b, transform, shape)

    roof = b["roof_elev_m"].astype(float).to_numpy()
    roof = np.where(np.isfinite(roof), roof, b["dem_ground_elev_m"].astype(float).to_numpy() + C.DEFAULT_BUILDING_HEIGHT_M)
    z = dem.copy()
    m = bidx >= 0
    z[m] = np.maximum(dem[m], roof[bidx[m]])

    flat = bidx.ravel()
    order = np.argsort(flat, kind="stable")
    sorted_ids = flat[order]
    roof_cells = [np.empty(0, np.int64)] * len(b)
    starts = np.searchsorted(sorted_ids, np.arange(len(b)))
    ends = np.searchsorted(sorted_ids, np.arange(len(b)), side="right")
    for i in range(len(b)):
        roof_cells[i] = order[starts[i]:ends[i]]
    ground = ~m
    ring_index = []
    nc = shape[1]
    for i in range(len(b)):
        rc = roof_cells[i]
        if len(rc) == 0:
            ring_index.append(np.empty(0, np.int64))
            continue
        rr, cc = np.divmod(rc, nc)
        r0, r1, c0, c1 = max(rr.min() - 1, 0), min(rr.max() + 2, shape[0]), max(cc.min() - 1, 0), min(cc.max() + 2, nc)
        win = bidx[r0:r1, c0:c1] == i
        dil = ndimage.binary_dilation(win, structure=np.ones((3, 3), bool)) & ~win & ground[r0:r1, c0:c1]
        wr, wc = np.nonzero(dil)
        ring_index.append((wr + r0) * nc + (wc + c0))

    pipes = _pipe_capacity(gpd.read_file(bundle / "sewers.gpkg").reset_index(drop=True))
    pcells = _pipe_cells(pipes, transform, shape, ground)
    intake = np.zeros(shape[0] * shape[1])
    for i, cells in enumerate(pcells):
        q = pipes["intake_m3s"].iat[i]
        if q > 0 and len(cells):
            intake[cells] += q / len(cells)

    filled, recv, popped = priority_flood(z)
    dep = (filled - z) > 1e-6
    lab, ncomp = ndimage.label(dep, structure=np.ones((3, 3), int))
    labf = lab.ravel() - 1  # -1 = not in a depression
    rank = np.empty_like(popped)
    rank[popped] = np.arange(len(popped))
    comp_cells, comp_pour, comp_cap = [], np.zeros(ncomp, np.int64), np.zeros(ncomp)
    if ncomp:
        o = np.argsort(labf, kind="stable")
        sl = labf[o]
        st = np.searchsorted(sl, np.arange(ncomp))
        en = np.searchsorted(sl, np.arange(ncomp), side="right")
        cell_area = abs(transform.a * transform.e)
        zf, ff = z.ravel(), filled.ravel()
        for k in range(ncomp):
            cells = o[st[k]:en[k]]
            comp_cells.append(cells)
            comp_pour[k] = cells[np.argmin(rank[cells])]
            comp_cap[k] = float((ff[cells] - zf[cells]).sum() * cell_area)

    with open(bundle / "storms.json") as f:
        presets = {p["id"]: p for p in json.load(f)["presets"]}
    xx, yy = R.cell_centres(transform, shape)
    return Area(
        name=name, bundle=bundle, transform=transform, shape=shape, crs=crs, bbox=bounds,
        dem=dem, impervious=imp, z=z, bldg_index=bidx, ring_index=ring_index, roof_cells=roof_cells,
        buildings=b, pipes=pipes, pipe_cells=pcells, cell_intake_m3s=intake,
        recv=recv.tolist(), order_rev=popped[::-1].tolist(), comp_of=labf.tolist(),
        comp_pour=comp_pour, comp_cells=comp_cells, comp_cap_m3=comp_cap,
        presets=presets, xx=xx, yy=yy,
        notes={"depressions": int(ncomp), "filled": filled})


# ------------------------------------------------------------------ one run
@dataclass
class RunResult:
    depth: np.ndarray  # max ponding depth per cell, m
    balance: dict  # m3: rain, losses, roof_retained, sewer, stored, outflow
    roof_retained_bldg: np.ndarray  # m3 per building held by roof storage
    pipe_overloaded: np.ndarray  # bool per pipe
    storm: R.Storm


def _component_level(zc: np.ndarray, top: np.ndarray, vol_cells: float) -> np.ndarray:
    """Depths in one depression holding `vol_cells` (volume / cell area): bathtub fill, capped at the spill level."""
    lo, hi = float(zc.min()), float(top.max())
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        v = np.clip(mid - zc, 0, top - zc).sum()
        if v < vol_cells:
            lo = mid
        else:
            hi = mid
    return np.clip(hi - zc, 0, top - zc)


def simulate(area: Area, storm: dict, roof_storage_mm: np.ndarray, sewer_capacity: bool = True) -> RunResult:
    """One run. roof_storage_mm: storage depth per building (existing + selected measures)."""
    st = R.resolve(storm, area.presets, area.xx, area.yy)
    P = st.rain_mm
    A = area.cell_area
    imp = area.impervious
    bidx = area.bldg_index
    is_roof = bidx >= 0

    # effective rain (SCS curve number) on the paved and the pervious share of each ground cell
    eff = imp * scs_runoff_mm(P, C.CN_IMPERVIOUS) + (1 - imp) * scs_runoff_mm(P, C.CN_PERVIOUS)
    store = np.zeros(P.shape)
    store[is_roof] = roof_storage_mm[bidx[is_roof]]
    roof_avail = scs_runoff_mm(P, C.CN_ROOF)
    held = np.minimum(roof_avail, store)
    eff = np.where(is_roof, roof_avail - held, eff)
    rain_m3 = float(P.sum() * A / 1000.0)
    held_m3 = held * A / 1000.0
    roof_ret_b = np.bincount(bidx[is_roof], weights=held_m3[is_roof], minlength=len(area.buildings))
    runoff = (eff * A / 1000.0).ravel()
    runoff_m3 = float(runoff.sum())
    losses_m3 = float(((P - np.where(is_roof, roof_avail, eff)) * A / 1000.0).sum())  # infiltration + wetting

    dur_s = st.duration_h * 3600.0
    if sewer_capacity:
        cap = area.cell_intake_m3s * dur_s * R.sewer_time_factor(st.hyetograph)
    else:  # same network total, spread evenly over the ground cells (the brief's uniform baseline drainage)
        g = (~is_roof).ravel()
        cap = np.where(g, area.cell_intake_m3s.sum() / max(g.sum(), 1), 0.0) * dur_s * R.sewer_time_factor(st.hyetograph)

    inflow = runoff.tolist()
    sink = cap.tolist()
    used = [0.0] * len(inflow)
    recv, comp_of = area.recv, area.comp_of
    pour = area.comp_pour
    ncomp = len(area.comp_cells)
    comp_in = [0.0] * ncomp
    comp_sink = [0.0] * ncomp
    comp_store = np.zeros(ncomp)
    pour_set = {int(p): k for k, p in enumerate(pour)}
    out = 0.0
    drained = 0.0
    for i in area.order_rev:
        w = inflow[i]
        c = comp_of[i]
        if c >= 0:
            comp_in[c] += w
            comp_sink[c] += sink[i]
            k = pour_set.get(i)
            if k is None:
                continue
            W = comp_in[k]
            s = comp_sink[k]
            if s > 0 and W > 0:
                take = W if W < s else s
                W -= take
                drained += take
                cells = area.comp_cells[k]
                caps = cap[cells]
                tot = caps.sum()
                if tot > 0:
                    for cell, share in zip(cells.tolist(), (caps / tot * take).tolist()):
                        used[cell] += share
            V = area.comp_cap_m3[k]
            keep = W if W < V else V
            comp_store[k] = keep
            w = W - keep
            j = recv[i]
            if j < 0:
                out += w
            else:
                inflow[j] += w
            continue
        s = sink[i]
        if s > 0 and w > 0:
            take = w if w < s else s
            w -= take
            drained += take
            used[i] = take
        j = recv[i]
        if j < 0:
            out += w
        else:
            inflow[j] += w

    depth = np.zeros(area.shape[0] * area.shape[1])
    zf = area.z.ravel()
    ff = area.notes["filled"].ravel()
    for k in np.flatnonzero(comp_store > 1e-9):
        cells = area.comp_cells[k]
        if comp_store[k] >= area.comp_cap_m3[k] - 1e-9:
            depth[cells] = ff[cells] - zf[cells]
        else:
            depth[cells] = _component_level(zf[cells], ff[cells], comp_store[k] / A)
    depth = depth.reshape(area.shape)

    used = np.array(used)
    over = np.zeros(len(area.pipes), bool)
    if sewer_capacity:  # a pipe is overloaded when its inlets ran full: the street offered more than it could take
        intake = area.pipes["intake_m3s"].to_numpy()
        for p, cells in enumerate(area.pipe_cells):
            if intake[p] <= 0 or len(cells) == 0:
                continue
            share = (intake[p] / len(cells)) / area.cell_intake_m3s[cells]  # this pipe's share of each cell's inlet
            mine = (cap[cells] * share).sum()
            over[p] = (used[cells] * share).sum() >= 0.999 * mine
    stored = float((depth * A).sum())
    bal = {"rain_m3": rain_m3, "losses_m3": losses_m3, "runoff_m3": runoff_m3, "roof_retained_m3": float(held_m3.sum()),
           "sewer_m3": float(drained), "stored_m3": stored, "outflow_m3": float(out)}
    return RunResult(depth=depth, balance=bal, roof_retained_bldg=roof_ret_b, pipe_overloaded=over, storm=st)
