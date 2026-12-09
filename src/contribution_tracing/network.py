"""Contribution tracing, step 1 (run once): who drains to whom through the sewers.

Builds from Toronto open data
  - the street-water sewer network as a one-way graph (each pipe points to the pipe it flows into),
  - a full-bore capacity per pipe,
  - a subcatchment per pipe: the roofs, roads, other paved and unpaved ground nearest to it,
  - each building's pipe.
Nothing here depends on the rain; trace.py does the per-storm arithmetic on these tables.

Usage: python network.py <raw> <screen_out> <out>
  <raw>         Toronto raw data (toronto_data.sources), needs sewer-gravity-mains/
  <screen_out>  output folder of the city-wide screen (buildings.pkl, landcover_2m.tif)
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pyogrio
import rasterio
import shapely
from rasterio import features
from rasterio.transform import from_origin
from scipy import ndimage

# Pipes that carry street water downstream. CSO/SCSO are overflow pipes: they carry water on, but take none from the street.
CARRIER = ("Storm", "Combined", "CSO", "SCSO")
INTAKE = ("Storm", "Combined")  # same rule as flood_engine.config.SURFACE_RUNOFF_FLOW_TYPES (GRO-2)
MANNING_N = 0.013  # as flood_engine/config.py (City of Toronto Design Criteria for Sewers and Watermains, Tables 7 and 22); taken from the team's config, not re-opened here
MIN_SLOPE = 0.001  # as flood_engine/config.py (an ASSUMPTION there): flatter or adverse slopes are set to 0.1 %
MIN_INVERT_M = 30.0  # as docs/data-layer.md: inverts <= 30 m are treated as errors
JUNCTION_TOL_M = 0.1  # MEASURED on the file (see main): a pipe end within 0.1 m of another pipe is a junction on that pipe
MAX_DIST_M = 150.0  # PROPOSAL: ground farther than this from any storm/combined pipe is not assigned (ravines, large parks, lake shore)
CELL = 10.0  # m, grid of the city-wide terrain (citywide_screen/terrain.py)
BOX = (291500.0, 4824620.0, 337500.0, 4859500.0)  # as citywide_screen/terrain.py
LC = {"road": (6,), "paved": (7,), "perv": (1, 2, 3, 8)}  # Land Cover 2018 codes: 1 tree 2 grass 3 bare 4 water 5 building 6 road 7 other 8 shrub; "other" taken as paved (assumption of the data layer)


def manning_full_m3s(d_m, slope, n=MANNING_N):
    """Full-bore capacity of a circular pipe, Manning (same formula as flood_engine.engine)."""
    a = np.pi * d_m ** 2 / 4.0
    return a * (d_m / 4.0) ** (2.0 / 3.0) * np.sqrt(slope) / n


def kahn(nxt: np.ndarray):
    """Upstream-first order and level (longest pipe count from a headwater) of a one-way graph given as next-pointers."""
    n = len(nxt)
    indeg = np.bincount(nxt[nxt >= 0], minlength=n)
    level = np.zeros(n, dtype=np.int32)
    stack = list(np.flatnonzero(indeg == 0))
    seen = np.zeros(n, dtype=bool)
    while stack:
        i = stack.pop()
        seen[i] = True
        j = nxt[i]
        if j >= 0:
            if level[i] + 1 > level[j]:
                level[j] = level[i] + 1
            indeg[j] -= 1
            if indeg[j] == 0:
                stack.append(j)
    return level, seen


def main(raw: Path, screen: Path, out: Path):
    t0 = time.time()
    out.mkdir(parents=True, exist_ok=True)
    g = pyogrio.read_dataframe(raw / "sewer-gravity-mains/sewer-gravity-main-2952.gpkg")
    g.columns = [c.replace("Sewer Gravity ", "") for c in g.columns]
    g = g.rename(columns={"Asset Identification": "asset", "Upstream Maintenance Hole": "us", "Downstream Maintenance Hole": "ds", "Flow Type": "ft",
                          "Structure Type": "st", "Diameter": "d_mm", "Upstream Elevation": "ue", "Downstream Elevation": "de", "Measured Length": "len_m"})
    n_all = len(g)
    g = g[g.ft.isin(CARRIER) & (g.us != g.ds)].reset_index(drop=True)
    n = len(g)
    for c in ("ue", "de"):
        g[c] = pd.to_numeric(g[c], errors="coerce")
        g.loc[g[c] <= MIN_INVERT_M, c] = np.nan
    slope = (g.ue - g.de) / g.len_m.where(g.len_m > 0)
    ok = slope >= MIN_SLOPE
    med = float(slope[ok].median())
    g["slope"] = np.where(ok, slope, np.where(slope.notna(), MIN_SLOPE, med))
    g["slope_flag"] = np.where(ok, "", np.where(slope.notna(), "below minimum: set to minimum", "missing inverts: median slope"))
    d = g.d_mm.where(g.d_mm > 0)
    g["cap_m3s"] = manning_full_m3s(d / 1000.0, g.slope)  # NaN where the diameter is missing
    intake = g.ft.isin(INTAKE).to_numpy()
    overflow = ((g.st == "OVF") | g.ft.isin(("CSO", "SCSO"))).to_numpy()
    print(f"pipes in file {n_all}, street-water carriers {n} (intake {intake.sum()}), capacity known {int(g.cap_m3s.notna().sum())}, "
          f"slope: measured {int(ok.sum())}, set to minimum {int((~ok & slope.notna()).sum())}, median {int(slope.isna().sum())} (median slope {med:.4f})", flush=True)

    # next pipe: the main pipe leaving the downstream manhole. Where several leave (5 % of manholes), flow is not split:
    # prefer a non-overflow pipe, then the same flow type, then the largest diameter.
    by_us: dict[str, list[int]] = {}
    for i, u in enumerate(g.us.to_numpy()):
        by_us.setdefault(u, []).append(i)
    ft, dv, ds = g.ft.to_numpy(), g.d_mm.fillna(0).to_numpy(), g.ds.to_numpy()
    nxt = np.full(n, -1, dtype=np.int64)
    n_split = 0
    for i in range(n):
        c = [j for j in by_us.get(ds[i], ()) if j != i]
        if c:
            n_split += len(c) > 1
            nxt[i] = max(c, key=lambda j: (not overflow[j], ft[j] == ft[i], dv[j]))
    # Junctions between maintenance holes. Most pipes without a next pipe do not end the network: their downstream
    # node (type "CN") lies ON another pipe, between that pipe's two maintenance holes, so no pipe starts at the node.
    # Measured on the file: 4,209 of the 7,081 such pipes end within 0.01 m of another carrier pipe, 4,301 within 0.1 m.
    # Such a pipe is linked to the pipe it ends on. A pipe that only ends at the same point is not a target.
    geoms = g.geometry.to_numpy()
    has_geom = ~shapely.is_missing(geoms) & ~shapely.is_empty(geoms)
    co, ci = shapely.get_coordinates(geoms, return_index=True)
    i0 = np.r_[0, np.flatnonzero(np.diff(ci)) + 1]
    end_xy = np.full((n, 2), np.nan)
    end_xy[ci[i0]] = co[np.r_[i0[1:] - 1, len(ci) - 1]]  # last vertex: 99.96 % of the pipes are drawn from upstream to downstream
    start_xy = np.full((n, 2), np.nan)
    start_xy[ci[i0]] = co[i0]
    loose = np.flatnonzero((nxt < 0) & has_geom)
    tree = shapely.STRtree(geoms[has_geom])
    gi = np.flatnonzero(has_geom)
    pts = shapely.points(end_xy[loose])
    a, bq = tree.query(pts, predicate="dwithin", distance=JUNCTION_TOL_M)
    bq = gi[bq]
    keep = (bq != loose[a]) & (np.hypot(*(end_xy[loose[a]] - end_xy[bq]).T) > JUNCTION_TOL_M)
    cand: dict[int, list[int]] = {}
    for i, j in zip(loose[a[keep]], bq[keep]):
        cand.setdefault(int(i), []).append(int(j))
    for i, c in cand.items():
        nxt[i] = max(c, key=lambda j: (not overflow[j], ft[j] == ft[i], dv[j]))
    n_junction = len(cand)
    # cut loops (data errors): one pipe per loop loses its pointer
    cuts = 0
    while True:
        level, seen = kahn(nxt)
        if seen.all():
            break
        i = int(np.flatnonzero(~seen)[0])
        path = set()
        while i not in path:
            path.add(i)
            i = int(nxt[i])
        nxt[i] = -1
        cuts += 1
    ends = g.ds[nxt < 0].str[:2].value_counts()
    print(f"next pipe found for {int((nxt >= 0).sum())} of {n} ({(nxt >= 0).mean():.1%}), of these {n_junction} through a junction between maintenance holes; "
          f"manholes with a choice {n_split}; loops cut {cuts}; "
          f"longest chain {int(level.max())} pipes; network ends by node type {ends.head(6).to_dict()}", flush=True)

    # subcatchments: every 10 m cell goes to the nearest intake pipe
    nx, ny = int((BOX[2] - BOX[0]) / CELL), int((BOX[3] - BOX[1]) / CELL)
    tr = from_origin(BOX[0], BOX[3], CELL, CELL)
    ras = features.rasterize(((geom, i + 1) for i, geom in enumerate(g.geometry) if intake[i] and geom is not None),
                             out_shape=(ny, nx), transform=tr, fill=0, dtype="int32", all_touched=True)
    dist, (iy, ix) = ndimage.distance_transform_edt(ras == 0, return_indices=True)
    sub = ras[iy, ix]
    sub[dist * CELL > MAX_DIST_M] = 0
    del dist, iy, ix, ras
    with rasterio.open(out / "subcatchment_10m.tif", "w", driver="GTiff", height=ny, width=nx, count=1, dtype="int32", crs="EPSG:2952",
                       transform=tr, compress="deflate", tiled=True, nodata=0) as dst:
        dst.write(sub, 1)
    print(f"subcatchments {time.time() - t0:.0f} s", flush=True)

    with rasterio.open(screen / "landcover_2m.tif") as src:
        lc = src.read(1)
    k = int(round(CELL / 2.0))
    area = {}
    for name, codes in LC.items():
        m = np.isin(lc, codes).reshape(ny, k, nx, k).sum(axis=(1, 3)).astype("float32") * 4.0  # m2 per 10 m cell
        area[name] = np.bincount(sub.ravel(), weights=m.ravel(), minlength=n + 1)[1:]
        print(f"  land cover {name}: city {m.sum() / 1e6:.1f} km2, assigned to a pipe {area[name].sum() / 1e6:.1f} km2", flush=True)
    lc_bld_km2 = float((lc == 5).sum() * 4.0 / 1e6)
    del lc

    b = pd.read_pickle(screen / "buildings.pkl")  # x, y, atom (FSA x ward piece), fp (footprint m2), h
    col = ((b.x.to_numpy() - BOX[0]) / CELL).astype(int).clip(0, nx - 1)
    row = ((BOX[3] - b.y.to_numpy()) / CELL).astype(int).clip(0, ny - 1)
    bp = sub[row, col].astype(np.int64) - 1
    has = bp >= 0
    a_roof = np.bincount(bp[has], weights=b.fp.to_numpy()[has], minlength=n)
    n_bld = np.bincount(bp[has], minlength=n)
    print(f"buildings {len(b)}, assigned to a pipe {int(has.sum())} ({has.mean():.1%}); roof area footprints {b.fp.sum() / 1e6:.1f} km2 "
          f"(land cover class building {lc_bld_km2:.1f} km2), assigned {a_roof.sum() / 1e6:.1f} km2", flush=True)

    cen = shapely.centroid(g.geometry.to_numpy())
    np.savez_compressed(
        out / "network.npz",
        asset=g.asset.to_numpy().astype("U16"), ft=g.ft.to_numpy().astype("U8"), ds=g.ds.to_numpy().astype("U16"), nxt=nxt, level=level, intake=intake,
        cap_m3s=g.cap_m3s.to_numpy(), d_mm=g.d_mm.to_numpy(), slope=g.slope.to_numpy(), len_m=g.len_m.to_numpy(),
        px=shapely.get_x(cen), py=shapely.get_y(cen), sx=start_xy[:, 0].round(1), sy=start_xy[:, 1].round(1), ex=end_xy[:, 0].round(1), ey=end_xy[:, 1].round(1),
        a_roof=a_roof, a_road=area["road"], a_paved=area["paved"], a_perv=area["perv"], n_bld=n_bld,
        bx=b.x.to_numpy(), by=b.y.to_numpy(), bfp=b.fp.to_numpy(), batom=b.atom.to_numpy(), bpipe=bp)
    g["next_asset"] = np.where(nxt >= 0, g.asset.to_numpy()[np.maximum(nxt, 0)], "")
    g["level"], g["n_bld"] = level, n_bld
    g["roof_m2"], g["road_m2"], g["paved_m2"], g["perv_m2"] = a_roof.round(0), area["road"].round(0), area["paved"].round(0), area["perv"].round(0)
    g[["asset", "next_asset", "us", "ds", "ft", "st", "d_mm", "len_m", "slope", "slope_flag", "cap_m3s", "level", "n_bld",
       "roof_m2", "road_m2", "paved_m2", "perv_m2", "geometry"]].to_file(out / "pipes.gpkg", driver="GPKG", engine="pyogrio")
    print(f"DONE network {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
