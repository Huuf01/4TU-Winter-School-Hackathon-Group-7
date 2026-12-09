"""Contribution tracing, step 1b (run once): who drains to which low spot over the surface.

From the city-wide 10 m terrain: fills the depressions (priority flood, Barnes et al. 2014, as in citywide_screen/terrain.py
and flood_engine), labels every depression at least MIN_DEPTH_M deep, and gives every cell the first depression its water
reaches when it runs downhill. Then sums, per pair (pipe subcatchment, depression), the road, other paved and unpaved area,
so that trace.py can send the water that does not fit into the pipes to the low spots.

Usage: python surface.py <screen_out> <net_out>      (needs dem.tif, landcover_2m.tif; network.npz, subcatchment_10m.tif)
"""
from __future__ import annotations

import heapq
import sys
import time
from pathlib import Path

import numpy as np
import rasterio
from scipy import ndimage

MIN_DEPTH_M = 0.10  # a cell counts as part of a low spot from 10 cm of fill: flood_engine/config.py FLOODED_DEPTH_M (an ASSUMPTION there)
CELL = 10.0
BOX = (291500.0, 4824620.0, 337500.0, 4859500.0)
LC = {"road": (6,), "paved": (7,), "perv": (1, 2, 3, 8)}  # as network.py


def priority_flood(dem: np.ndarray):
    """Filled terrain, and per cell the cell it drains through (parent) in the order the flood reached them."""
    ny, nx = dem.shape
    w = nx + 2
    z = np.full((ny + 2, w), np.inf, dtype="float64")
    z[1:-1, 1:-1] = dem
    zl = z.ravel().tolist()
    closed = bytearray(b"\x01") * ((ny + 2) * w)
    inner = np.zeros((ny + 2, w), dtype=bool)
    inner[1:-1, 1:-1] = True
    for i in np.flatnonzero(inner.ravel()).tolist():
        closed[i] = 0
    edge = np.zeros((ny + 2, w), dtype=bool)
    edge[1, 1:-1] = edge[-2, 1:-1] = edge[1:-1, 1] = edge[1:-1, -2] = True
    heap = [(zl[i], i) for i in np.flatnonzero(edge.ravel()).tolist()]
    for _, i in heap:
        closed[i] = 1
    heapq.heapify(heap)
    parent = [-1] * len(zl)
    order = []
    offs = (-w - 1, -w, -w + 1, -1, 1, w - 1, w, w + 1)
    pop, push = heapq.heappop, heapq.heappush
    while heap:
        e, c = pop(heap)
        order.append(c)
        for o in offs:
            nb = c + o
            if closed[nb]:
                continue
            closed[nb] = 1
            parent[nb] = c
            zn = zl[nb]
            if zn < e:
                zn = e
                zl[nb] = e
            push(heap, (zn, nb))
    return np.array(zl).reshape(ny + 2, w), parent, order


def main(screen: Path, net_out: Path):
    t0 = time.time()
    with rasterio.open(screen / "dem.tif") as src:
        dem = src.read(1).astype("float64")
    ny, nx = dem.shape
    nodata = ~np.isfinite(dem)
    low = float(np.nanmin(dem)) - 100.0
    dem[nodata] = low  # lake and cells outside the terrain model: water that reaches them leaves
    print(f"terrain {dem.shape}, cells without terrain {int(nodata.sum())}", flush=True)
    filled, parent, order = priority_flood(dem)
    depth = (filled[1:-1, 1:-1] - dem)
    depth[nodata] = 0.0
    print(f"priority flood {time.time() - t0:.0f} s", flush=True)
    lab, ndep = ndimage.label(depth >= MIN_DEPTH_M, structure=np.ones((3, 3)))
    # first depression reached downhill: cells are visited in flood order, so a cell's parent is always done before it
    w = nx + 2
    labp = np.zeros((ny + 2, w), dtype=np.int32)
    labp[1:-1, 1:-1] = lab
    ll = labp.ravel().tolist()
    reach = [0] * len(ll)
    for c in order:
        v = ll[c]
        if v:
            reach[c] = v
        else:
            p = parent[c]
            if p >= 0:
                reach[c] = reach[p]
    reach = np.array(reach, dtype=np.int32).reshape(ny + 2, w)[1:-1, 1:-1]
    reach[nodata] = 0
    del parent, order, ll, filled
    idx = np.arange(1, ndep + 1)
    vol = ndimage.sum_labels(depth, lab, idx) * CELL * CELL
    ncell = np.bincount(lab.ravel(), minlength=ndep + 1)[1:]
    cy, cx = np.array(ndimage.center_of_mass(np.ones_like(lab, dtype="uint8"), lab, idx)).T
    dx, dy = BOX[0] + (cx + 0.5) * CELL, BOX[3] - (cy + 0.5) * CELL
    print(f"depressions >= {MIN_DEPTH_M} m: {ndep}, storage {vol.sum() / 1e6:.2f} million m3, area {ncell.sum() * CELL * CELL / 1e6:.1f} km2; "
          f"cells draining to one {float((reach > 0).sum() / (~nodata).sum()):.1%}; {time.time() - t0:.0f} s", flush=True)

    z = np.load(net_out / "network.npz")
    bx, by, bpipe = z["bx"], z["by"], z["bpipe"]
    col = ((bx - BOX[0]) / CELL).astype(int).clip(0, nx - 1)
    row = ((BOX[3] - by) / CELL).astype(int).clip(0, ny - 1)
    b_dep, b_reach, b_depth = lab[row, col], reach[row, col], depth[row, col]
    dep_nbld = np.bincount(b_dep, minlength=ndep + 1)[1:]
    print(f"buildings standing in a depression: {int((b_dep > 0).sum())} ({(b_dep > 0).mean():.1%}); buildings whose roof water reaches one: {int((b_reach > 0).sum())} ({(b_reach > 0).mean():.1%})", flush=True)

    with rasterio.open(net_out / "subcatchment_10m.tif") as src:
        sub = src.read(1)
    with rasterio.open(screen / "landcover_2m.tif") as src:
        lc = src.read(1)
    k = int(round(CELL / 2.0))
    m = reach > 0
    key = sub[m].astype(np.int64) * (ndep + 1) + reach[m]
    uk, inv = np.unique(key, return_inverse=True)
    pair = {"pipe": (uk // (ndep + 1)).astype(np.int64) - 1, "dep": (uk % (ndep + 1)).astype(np.int64) - 1}  # pipe -1: ground with no pipe within reach
    for name, codes in LC.items():
        a = np.isin(lc, codes).reshape(ny, k, nx, k).sum(axis=(1, 3)).astype("float32") * 4.0
        pair[name] = np.bincount(inv, weights=a[m], minlength=len(uk))
    del lc
    print(f"pairs (pipe subcatchment, depression): {len(uk)}; road {pair['road'].sum() / 1e6:.1f}, paved {pair['paved'].sum() / 1e6:.1f}, unpaved {pair['perv'].sum() / 1e6:.1f} km2 drain to a depression", flush=True)
    np.savez_compressed(net_out / "surface.npz", dep_vol=vol, dep_ncell=ncell, dep_nbld=dep_nbld, dep_x=dx, dep_y=dy,
                        pair_pipe=pair["pipe"], pair_dep=pair["dep"], pair_road=pair["road"], pair_paved=pair["paved"], pair_perv=pair["perv"],
                        b_dep=b_dep.astype(np.int64) - 1, b_reach=b_reach.astype(np.int64) - 1, b_depth=b_depth.astype("float32"))
    from rasterio.transform import from_origin
    with rasterio.open(net_out / "depressions_10m.tif", "w", driver="GTiff", height=ny, width=nx, count=1, dtype="int32", crs="EPSG:2952",
                       transform=from_origin(BOX[0], BOX[3], CELL, CELL), compress="deflate", tiled=True, nodata=0) as dst:
        dst.write(lab.astype("int32"), 1)
    big = np.argsort(-dep_nbld)[:8]
    print("depressions with most buildings (buildings, storage m3, cells):", [(int(dep_nbld[i]), int(vol[i]), int(ncell[i])) for i in big], flush=True)
    print(f"DONE surface {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
