"""Drainage areas, step 1 (run once): fixed sewer-catchment areas for the whole city.

One idea: an area is a piece of the sewer tree whose water leaves through one pipe.
  1. Cut the sewer trees by size. Going downstream from the top pipes, the drained ground is added up; where the sum
     reaches TARGET_KM2, the tree is cut and everything above that pipe is one block.
  2. Leftovers. What remains below the last cut, and every tree that never reaches the target, is a leftover block.
     A block below MIN_KM2 joins a block it touches: first one of the same sewer tree, then one that ends at the same
     trunk sewer, then the one with the longest common border. A join may not exceed MAX_KM2.
  3. Each area gets the name of the Toronto neighbourhood most of its ground lies in.
The areas do not depend on the rain. profiles.py computes the source profile of each area.

Usage: python build.py <net_out> <raw_areas> <trunk_gpkg> <out>
  <net_out>    output of contribution_tracing/network.py (network.npz, pipes.gpkg is not needed, subcatchment_10m.tif)
  <raw_areas>  folder with neighbourhoods-2952.gpkg and basement-flooding-study-areas-2952.gpkg (Open Data Toronto)
"""
from __future__ import annotations

import heapq
import json
import sys
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import rasterio
import shapely
from rasterio import features

TARGET_KM2 = 2.0  # DECISION Philipp, 9 Dec 2026 (W-E13, confirmed after the note that the Area 1 box itself is 3.3 km2)
MIN_KM2 = 1.0  # PROPOSAL: half the target; a smaller block joins a neighbour
MAX_KM2 = 4.0  # PROPOSAL: twice the target; a join may not make a block larger than this
TRUNK_TOL_M = 5.0  # PROPOSAL, checked on the file: of the network ends within 25 m of a trunk sewer, most lie at 0 m (see build log)
SIMPLIFY_M = 10.0  # the grid of the subcatchments is 10 m; outlines are simplified by one cell for the web layer
CELL = 10.0


def partition(nxt, level, a_m2, target_m2):
    """Cut each tree where the ground drained through a pipe reaches the target. Returns the outlet pipe of every pipe's block."""
    n = len(nxt)
    rem = a_m2.astype("float64").copy()
    cut = np.zeros(n, dtype=bool)
    order = np.argsort(level, kind="stable")
    groups = np.split(order, np.flatnonzero(np.diff(level[order])) + 1)
    for g in groups:  # upstream first: every pipe is visited after all pipes that flow into it
        c = rem[g] >= target_m2
        cut[g[c]] = True
        on = g[~c & (nxt[g] >= 0)]
        np.add.at(rem, nxt[on], rem[on])
    outlet = np.where(cut | (nxt < 0), np.arange(n), -1)
    for g in reversed(groups):
        m = outlet[g] < 0
        outlet[g[m]] = outlet[nxt[g[m]]]
    root = np.where(nxt < 0, np.arange(n), -1)
    for g in reversed(groups):
        m = root[g] < 0
        root[g[m]] = root[nxt[g[m]]]
    return outlet, root, cut


def borders(lab):
    """Common border (m) of every pair of touching labels in a label grid (0 = none)."""
    out = {}
    for a, b in ((lab[:, :-1], lab[:, 1:]), (lab[:-1, :], lab[1:, :])):
        m = (a != b) & (a > 0) & (b > 0)
        lo, hi = np.minimum(a[m], b[m]).astype(np.int64), np.maximum(a[m], b[m]).astype(np.int64)
        k, cnt = np.unique(lo * (int(lab.max()) + 1) + hi, return_counts=True)
        for kk, c in zip(k.tolist(), cnt.tolist()):
            key = divmod(kk, int(lab.max()) + 1)
            out[key] = out.get(key, 0.0) + c * CELL
    return out


def merge_small(area, nb, tree, trunk, min_m2, max_m2):
    """Blocks below min_m2 join a touching block, smallest first. Returns block -> final block."""
    parent = {b: b for b in area}
    heap = [(a, b) for b, a in area.items() if a < min_m2]
    heapq.heapify(heap)
    stats = {"same_tree": 0, "same_trunk": 0, "border_only": 0, "no_neighbour": 0, "neighbours_too_large": 0}
    while heap:
        a, b = heapq.heappop(heap)
        if parent[b] != b or area[b] != a or a >= min_m2:
            continue
        if not nb.get(b):
            stats["no_neighbour"] += 1
            continue
        cands = [(o, bl) for o, bl in nb[b].items() if area[o] + a <= max_m2]
        if not cands:
            stats["neighbours_too_large"] += 1
            continue
        o, _ = max(cands, key=lambda t: (tree[t[0]] == tree[b], trunk[b] is not None and trunk[t[0]] == trunk[b], t[1]))
        stats["same_tree" if tree[o] == tree[b] else "same_trunk" if (trunk[b] is not None and trunk[o] == trunk[b]) else "border_only"] += 1
        parent[b] = o
        area[o] += a
        for x, bl in nb.pop(b).items():
            nb[x].pop(b, None)
            if x != o:
                nb[o][x] = nb[o].get(x, 0.0) + bl
                nb[x][o] = nb[x].get(o, 0.0) + bl
        if area[o] < min_m2:
            heapq.heappush(heap, (area[o], o))

    def find(b):
        while parent[b] != b:
            b = parent[b]
        return b
    return {b: find(b) for b in parent}, stats


def main(net_out: Path, raw_areas: Path, trunk_gpkg: Path, out: Path):
    t0 = time.time()
    out.mkdir(parents=True, exist_ok=True)
    log = {"parameters": {"TARGET_KM2": TARGET_KM2, "MIN_KM2": MIN_KM2, "MAX_KM2": MAX_KM2, "TRUNK_TOL_M": TRUNK_TOL_M, "SIMPLIFY_M": SIMPLIFY_M}}
    z = np.load(net_out / "network.npz")
    nxt, level = z["nxt"], z["level"]
    n = len(nxt)
    a_m2 = z["a_roof"] + z["a_road"] + z["a_paved"] + z["a_perv"]
    outlet, root, cut = partition(nxt, level, a_m2, TARGET_KM2 * 1e6)
    ends = np.flatnonzero(nxt < 0)
    tree_km2 = np.bincount(root, weights=a_m2, minlength=n)[ends] / 1e6
    log["network"] = {"pipes": int(n), "ends": int(len(ends)), "ends_by_node_type": pd.Series(z["ds"][ends]).str[:2].value_counts().to_dict(),
                      "ground_assigned_km2": round(float(a_m2.sum() / 1e6), 1),
                      "tree_km2_quantiles_25_50_75_90_99_max": np.quantile(tree_km2, [.25, .5, .75, .9, .99, 1]).round(3).tolist(),
                      "trees_at_least_target": int((tree_km2 >= TARGET_KM2).sum()), "ground_share_in_those": round(float(tree_km2[tree_km2 >= TARGET_KM2].sum() / tree_km2.sum()), 3)}

    # trunk sewer of every tree: the named trunk sewer its end point lies on
    tr = pyogrio.read_dataframe(trunk_gpkg)
    tr.columns = [c.replace("Trunk Sewer ", "") for c in tr.columns]
    tname = tr["Name"].fillna("").str.strip().where(lambda s: s != "", "unnamed " + tr["Water Type"].fillna("")).to_numpy()
    tt = shapely.STRtree(tr.geometry.to_numpy())
    ep = shapely.points(z["ex"][ends], z["ey"][ends])
    ok = ~np.isnan(z["ex"][ends])
    qi, ti = tt.query_nearest(ep[ok], max_distance=25.0, return_distance=False, all_matches=False)
    d = shapely.distance(ep[ok][qi], tr.geometry.to_numpy()[ti])
    log["trunk"] = {"trunk_pipes": int(len(tr)), "named_trunk_sewers": int(tr["Name"].nunique()),
                    "ends_within_m": {str(k): int((d <= k).sum()) for k in (0.01, 1, 5, 10, 25)}}
    end_trunk = np.full(len(ends), None, dtype=object)
    sel = d <= TRUNK_TOL_M
    end_trunk[np.flatnonzero(ok)[qi[sel]]] = tname[ti[sel]]
    trunk_of_root = dict(zip(ends.tolist(), end_trunk.tolist()))
    kind_of_root = {int(e): ("trunk sewer" if t is not None else "outfall" if p == "OF" else "other end")
                    for e, t, p in zip(ends, end_trunk, pd.Series(z["ds"][ends]).str[:2])}

    # blocks on the 10 m grid of the subcatchments
    with rasterio.open(net_out / "subcatchment_10m.tif") as src:
        sub = src.read(1)
        transform, crs = src.transform, src.crs
    blocks, binv = np.unique(outlet, return_inverse=True)  # block index 0..B-1 per pipe
    lut = np.r_[0, binv + 1].astype(np.int32)  # subcatchment value (pipe + 1, 0 = none) -> block + 1
    lab = lut[sub]
    barea = np.bincount(binv, weights=a_m2, minlength=len(blocks))
    log["blocks"] = {"blocks": int(len(blocks)), "from_cuts": int(cut.sum()), "leftover_or_small_tree": int(len(blocks) - cut.sum()),
                     "without_ground": int((barea == 0).sum()), "below_min": int((barea < MIN_KM2 * 1e6).sum()),
                     "largest_cut_block_km2": round(float(barea[np.isin(blocks, np.flatnonzero(cut))].max() / 1e6), 2)}
    bd = borders(lab)
    nb: dict[int, dict[int, float]] = {}
    for (i, j), bl in bd.items():
        nb.setdefault(i - 1, {})[j - 1] = bl
        nb.setdefault(j - 1, {})[i - 1] = bl
    area = {int(b): float(barea[b]) for b in range(len(blocks)) if barea[b] > 0}
    tree = {b: int(root[blocks[b]]) for b in area}
    trunk = {b: trunk_of_root[tree[b]] for b in area}
    for b in area:
        nb.setdefault(b, {})
    final, mstats = merge_small(area, nb, tree, trunk, MIN_KM2 * 1e6, MAX_KM2 * 1e6)
    log["merging"] = mstats
    # blocks without ground (pipes only, no cells): take the block of the next pipe downstream, else of the nearest pipe with ground
    pipe_final = np.full(n, -1, dtype=np.int64)
    hasg = np.array([b in final for b in range(len(blocks))])
    pipe_final[hasg[binv]] = np.array([final[b] for b in binv[hasg[binv]]])
    from scipy.spatial import cKDTree
    known = np.flatnonzero(pipe_final >= 0)
    kd = cKDTree(np.c_[z["px"][known], z["py"][known]])
    miss = np.flatnonzero(pipe_final < 0)
    pipe_final[miss] = pipe_final[known[kd.query(np.c_[z["px"][miss], z["py"][miss]])[1]]]
    fin, pipe_area = np.unique(pipe_final, return_inverse=True)  # area index 0..A-1 per pipe
    A = len(fin)
    lab = np.r_[0, pipe_area + 1].astype(np.int32)[sub]

    # outlines
    polys = {}
    for geom, v in features.shapes(lab, mask=lab > 0, transform=transform, connectivity=4):
        polys.setdefault(int(v), []).append(shapely.geometry.shape(geom))
    G = gpd.GeoDataFrame({"idx": sorted(polys)}, geometry=[shapely.union_all(polys[v]) for v in sorted(polys)], crs=crs)
    G["idx"] -= 1
    G["n_parts"] = shapely.get_num_geometries(G.geometry.to_numpy())
    big = [max(shapely.get_parts(g), key=lambda p: p.area).area / g.area for g in G.geometry]
    G["largest_part_share"] = np.round(big, 3)

    # names: neighbourhood with most of the area's cells; cross-check: the City's basement-flooding study areas
    ny, nx = lab.shape
    def majority(path, col):
        P = gpd.read_file(path, engine="pyogrio")
        ras = features.rasterize(((g, i + 1) for i, g in enumerate(P.geometry)), out_shape=(ny, nx), transform=transform, fill=0, dtype="int32")
        m = lab > 0
        ct = pd.crosstab(lab[m] - 1, ras[m])
        top = ct.idxmax(axis=1)
        share = ct.max(axis=1) / ct.sum(axis=1)
        names = pd.Series(np.r_[["(outside)"], P[col].astype(str).to_numpy()])
        return top.map(lambda i: names[i]), share, ct
    nbh, nbh_share, _ = majority(raw_areas / "neighbourhoods-2952.gpkg", "AREA_NAME")
    sa, sa_share, ct_sa = majority(raw_areas / "basement-flooding-study-areas-2952.gpkg", "Asset Identification")

    S = pd.DataFrame({"idx": np.arange(A)})
    S["neighbourhood"], S["neighbourhood_share"] = S.idx.map(nbh), S.idx.map(nbh_share).round(3)
    S["study_area"], S["study_area_share"] = S.idx.map(sa), S.idx.map(sa_share).round(3)
    intake, ft, ln = z["intake"], z["ft"], np.nan_to_num(z["len_m"])
    def per_area(w):
        return np.bincount(pipe_area, weights=w, minlength=A)
    S["area_km2"] = per_area(a_m2) / 1e6
    for k in ("roof", "road", "paved", "perv"):
        S[f"{k}_km2"] = per_area(z[f"a_{k}"]) / 1e6
    S["n_buildings"] = per_area(z["n_bld"]).astype(int)
    S["n_pipes"] = per_area(np.ones(n)).astype(int)
    S["pipe_km"] = per_area(ln * intake) / 1000.0
    S["combined_share"] = (per_area(ln * (ft == "Combined")) / np.maximum(per_area(ln * intake), 1e-9)).round(3)
    S["roof_share"] = (S.roof_km2 / S.area_km2).round(3)
    S["impervious_share"] = ((S.roof_km2 + S.road_km2 + S.paved_km2) / S.area_km2).round(3)
    S["buildings_per_ha"] = (S.n_buildings / (S.area_km2 * 100)).round(2)
    # where the water leaves: areas downstream, or the end of the network
    nx_area = np.where(nxt >= 0, pipe_area[np.maximum(nxt, 0)], -1)
    leaves = (nx_area != pipe_area)
    down = pd.DataFrame({"a": pipe_area[leaves], "to": nx_area[leaves], "root": root[leaves]})
    S["downstream_idx"] = S.idx.map(down[down.to >= 0].groupby("a").to.agg(lambda s: sorted(set(s.tolist())))).map(lambda v: v if isinstance(v, list) else [])
    main_root = pd.Series(root).groupby(pipe_area).agg(lambda s: int(pd.Series(a_m2[s.index]).groupby(s.to_numpy()).sum().idxmax()))
    S["drains_to"] = S.idx.map(main_root).map(lambda r: trunk_of_root[r] if trunk_of_root[r] is not None else kind_of_root[r])
    S["end_kind"] = S.idx.map(main_root).map(kind_of_root)
    S["n_trees"] = S.idx.map(pd.Series(root).groupby(pipe_area).nunique())

    # ids and names: by neighbourhood, largest first
    S = S.sort_values(["neighbourhood", "area_km2"], ascending=[True, False]).reset_index(drop=True)
    k = S.groupby("neighbourhood").cumcount() + 1
    several = S.groupby("neighbourhood").idx.transform("size") > 1
    S["name"] = np.where(several, S.neighbourhood + " " + k.astype(str), S.neighbourhood)
    S["area_id"] = ["DA%03d" % (i + 1) for i in range(len(S))]
    idmap = dict(zip(S.idx, S.area_id))
    S["downstream"] = S.downstream_idx.map(lambda v: [idmap[i] for i in v])
    up = {}
    for a_id, dn in zip(S.area_id, S.downstream):
        for x in dn:
            up.setdefault(x, []).append(a_id)
    S["upstream"] = S.area_id.map(lambda a: up.get(a, []))
    new_index = np.empty(A, dtype=np.int64)
    new_index[S.idx.to_numpy()] = np.arange(A)
    pipe_area = new_index[pipe_area]  # per pipe: row of its area in the table
    G["row"] = new_index[G.idx.to_numpy()]
    S = S.drop(columns=["downstream_idx", "idx"])
    G = G.sort_values("row").reset_index(drop=True)
    assert len(G) == len(S)
    for c in ("area_km2", "roof_km2", "road_km2", "paved_km2", "perv_km2", "pipe_km"):
        S[c] = S[c].round(3)
    S["n_parts"], S["largest_part_share"] = G.n_parts.to_numpy(), G.largest_part_share.to_numpy()
    cen = G.geometry.representative_point().to_crs(4326)
    S["lon"], S["lat"] = cen.x.round(5).to_numpy(), cen.y.round(5).to_numpy()
    b = G.geometry.bounds.round(0)
    S["xmin"], S["ymin"], S["xmax"], S["ymax"] = b.minx.to_numpy(), b.miny.to_numpy(), b.maxx.to_numpy(), b.maxy.to_numpy()

    q = S.area_km2
    log["areas"] = {"areas": int(A), "km2_min_q10_median_q90_max": [round(float(x), 2) for x in (q.min(), q.quantile(.1), q.median(), q.quantile(.9), q.max())],
                    "below_min": int((q < MIN_KM2).sum()), "ground_in_areas_below_min_km2": round(float(q[q < MIN_KM2].sum()), 1), "above_max": int((q > MAX_KM2).sum()),
                    "in_one_piece": int((S.n_parts == 1).sum()), "largest_part_share_median": float(S.largest_part_share.median()),
                    "neighbourhoods_used": int(S.neighbourhood.nunique()), "neighbourhood_share_median": float(S.neighbourhood_share.median()),
                    "by_end": S.end_kind.value_counts().to_dict(), "with_upstream_areas": int((S.upstream.map(len) > 0).sum())}
    w = S.area_km2
    per_sa = S.groupby("study_area").agg(n=("area_id", "size"), km2=("area_km2", "sum"))
    log["cross_check_study_areas"] = {"study_areas": 67, "areas_with_90pct_in_one_study_area": int((S.study_area_share >= 0.9).sum()),
                                      "areas_with_50pct_in_one_study_area": int((S.study_area_share >= 0.5).sum()),
                                      "share_of_area_in_its_main_study_area_median": float(S.study_area_share.median()),
                                      "ground_weighted_share_in_main_study_area": round(float((S.study_area_share * w).sum() / w.sum()), 3),
                                      "drainage_areas_per_study_area_median_max": [float(per_sa.n.median()), int(per_sa.n.max())]}
    print(json.dumps(log, indent=1), flush=True)

    S.to_csv(out / "areas.csv", index=False)
    np.savez_compressed(out / "areas.npz", pipe_area=pipe_area.astype(np.int32), area_id=S.area_id.to_numpy().astype("U8"), outlet_cut=cut)
    cols = ["area_id", "name", "neighbourhood", "area_km2", "n_buildings", "buildings_per_ha", "roof_share", "impervious_share", "combined_share", "drains_to", "end_kind", "study_area"]
    GG = gpd.GeoDataFrame(S[cols].assign(upstream=S.upstream.map(",".join), downstream=S.downstream.map(",".join)), geometry=G.geometry.to_numpy(), crs=crs)
    GG.to_file(out / "areas.gpkg", driver="GPKG", engine="pyogrio")
    W = GG.copy()
    W["geometry"] = W.geometry.simplify(SIMPLIFY_M).buffer(0)
    W = W.to_crs(4326)
    W["geometry"] = shapely.set_precision(W.geometry.to_numpy(), 1e-6)
    W.to_file(out / "areas_4326.geojson", driver="GeoJSON", engine="pyogrio")
    with rasterio.open(out / "areas_10m.tif", "w", driver="GTiff", height=ny, width=nx, count=1, dtype="int16", crs=crs, transform=transform,
                       compress="deflate", tiled=True, nodata=0) as dst:
        dst.write((np.r_[0, pipe_area + 1].astype(np.int16))[sub], 1)
    log["seconds"] = round(time.time() - t0)
    json.dump(log, open(out / "build_log.json", "w"), indent=1)
    print(f"DONE areas {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
