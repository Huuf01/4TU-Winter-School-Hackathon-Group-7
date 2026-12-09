"""Contribution tracing, step 2 (per rain, fast): whose water loads the overloaded sewers.

For a rain field it computes, on the tables from network.py:
  1. runoff of every pipe's subcatchment, split into roofs, roads, other paved and unpaved ground (SCS curve number);
  2. the peak-hour flow arriving at every pipe (sum of everything upstream; no travel time);
  3. overloaded pipes: arriving peak flow above the full-bore capacity. Severity = share of the flow that does not fit;
  4. receivers: buildings attached to overloaded pipes, weighted by severity ("exposed buildings");
  5. contributors: every exposed building is shared out among all roofs and surfaces upstream of its pipe, in proportion
     to their peak flow. The sum over all contributors equals the number of exposed buildings.

Usage:
  python trace.py <net_out> <screen_out> --name N --replay 2024-07-16 [--shift DX DY] [--scale F]
  python trace.py <net_out> <screen_out> --name N --block TOTAL_MM DURATION_MIN [--cell X Y RADIUS_M --azimuth DEG --track-km KM]
  optional: --receivers-bbox XMIN YMIN XMAX YMAX (EPSG:2952) or --receivers-fsa M6K M6J : only these buildings count as receivers
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

# Curve numbers as in flood_engine/config.py (USDA-SCS 1986, TR-55, Table 2-2a; soil group C is an assumption there)
CN_IMPERVIOUS = 98
CN_PERVIOUS = 74
IDW_POWER = 2.0  # as citywide_screen/m1lib.py (PROPOSAL there; Kaur 2025 p. 7 names IDW without a power)
PEAK_MIN = 60.0  # PROPOSAL: pipes are compared with the wettest 60 minutes of the storm (no travel time is modelled)


def scs_runoff_mm(p, cn):
    """SCS curve-number runoff, same formula as flood_engine.engine.scs_runoff_mm."""
    s = 25400.0 / cn - 254.0
    return np.where(p > 0.2 * s, (p - 0.2 * s) ** 2 / (p + 0.8 * s), 0.0)


class Net:
    def __init__(self, net_out: Path):
        z = np.load(net_out / "network.npz")
        for k in z.files:
            setattr(self, k, z[k])
        self.n = len(self.nxt)
        order = np.argsort(self.level, kind="stable")
        cuts = np.flatnonzero(np.diff(self.level[order])) + 1
        self.levels = [g[self.nxt[g] >= 0] for g in np.split(order, cuts)]  # per level: pipes that have a next pipe
        self.cap_ok = np.isfinite(self.cap_m3s) & (self.cap_m3s > 0)
        self.bhas = self.bpipe >= 0

    def accumulate(self, q):
        """Sum of q over each pipe and everything upstream of it."""
        acc = q.astype("float64").copy()
        for g in self.levels:
            np.add.at(acc, self.nxt[g], acc[g])
        return acc

    def downstream_sum(self, w):
        """Sum of w over each pipe and everything downstream of it."""
        d = w.astype("float64").copy()
        for g in reversed(self.levels):
            d[g] += d[self.nxt[g]]
        return d


def idw(gx, gy, gv, px, py, power=IDW_POWER):
    out = np.empty(len(px))
    for a in range(0, len(px), 20000):  # in blocks, to keep the distance matrix small
        d = np.hypot(px[a:a + 20000, None] - gx[None, :], py[a:a + 20000, None] - gy[None, :])
        w = 1.0 / np.maximum(d, 1.0) ** power
        out[a:a + 20000] = (w * gv[None, :]).sum(1) / w.sum(1)
    return out


def rain_replay(screen: Path, storm: str, px, py, shift=(0.0, 0.0), scale=1.0):
    """Event total (highest 24 h) and wettest 60 min at the points, interpolated from the gauges of a past storm."""
    g = pd.read_csv(screen / "rain_gauge_features.csv")
    g = g[(g.storm == storm) & g.valid & g.x.notna() & g.pk24h_mm.notna() & g.pk60_mm.notna()]
    if len(g) < 3:
        raise SystemExit(f"storm {storm}: fewer than 3 valid gauges")
    gx, gy = g.x.to_numpy() + shift[0], g.y.to_numpy() + shift[1]
    return idw(gx, gy, g.pk24h_mm.to_numpy() * scale, px, py), idw(gx, gy, g.pk60_mm.to_numpy() * scale, px, py)


def rain_block(total, dur_min, px, py, cell=None, azimuth=90.0, track_km=0.0):
    """Block rain (constant intensity), everywhere or as a cell that tapers linearly to its radius and may move along a track.
    Both shapes are assumptions, as in citywide_screen/synthetic.py."""
    w = np.ones(len(px))
    if cell:
        cx, cy, rad = cell
        az = np.radians(azimuth)
        ux, uy, half = np.sin(az), np.cos(az), track_km * 500.0
        t = np.clip((px - cx) * ux + (py - cy) * uy, -half, half)
        w = np.clip(1 - np.hypot(px - (cx + t * ux), py - (cy + t * uy)) / rad, 0, 1)
    return total * w, total * min(PEAK_MIN, dur_min) / dur_min * w


def run(net: Net, p_mm, pk_mm, recv_b=None):
    """The per-rain arithmetic. p_mm, pk_mm: event total and wettest 60 min at each pipe. recv_b: mask of buildings that count as receivers."""
    qi, qp = scs_runoff_mm(p_mm, CN_IMPERVIOUS), scs_runoff_mm(p_mm, CN_PERVIOUS)
    f = np.divide(pk_mm, p_mm, out=np.zeros_like(p_mm), where=p_mm > 0).clip(0, 1) / (PEAK_MIN * 60.0) / 1000.0  # mm runoff x m2 -> m3/s in the peak hour
    v = {"roof": qi * net.a_roof / 1000.0, "road": qi * net.a_road / 1000.0, "paved": qi * net.a_paved / 1000.0, "perv": qp * net.a_perv / 1000.0}  # m3
    q = {k: x * 1000.0 * f for k, x in v.items()}  # m3/s
    qtot = sum(q.values())
    acc = net.accumulate(qtot)
    ratio = np.where(net.cap_ok, acc / np.where(net.cap_ok, net.cap_m3s, 1.0), np.nan)
    sev = np.where(net.cap_ok & (acc > net.cap_m3s), 1.0 - net.cap_m3s / np.maximum(acc, 1e-12), 0.0)
    nb = net.n_bld if recv_b is None else np.bincount(net.bpipe[recv_b & net.bhas], minlength=net.n)
    exposed = nb * sev  # per pipe: buildings on it x share of the flow that does not fit
    w = np.divide(exposed, acc, out=np.zeros(net.n), where=acc > 0)
    d = net.downstream_sum(w)  # exposed buildings per m3/s of peak flow released at this pipe
    attr = {k: x * d for k, x in q.items()}
    bq = qi[net.bpipe] * net.bfp / 1000.0 * 1000.0 * f[net.bpipe] * net.bhas  # m3/s per building (roof)
    return dict(v=v, q=q, acc=acc, ratio=ratio, sev=sev, exposed=exposed, d=d, attr=attr,
                b_runoff_m3=qi[net.bpipe] * net.bfp / 1000.0 * net.bhas, b_peak_ls=bq * 1000.0, b_attr=bq * d[net.bpipe] * net.bhas,
                b_sev=sev[net.bpipe] * net.bhas)


def entry_links(net: Net, area_pipe_ids):
    """Pipes outside an area box whose next pipe is inside it: (index of the outside pipe, index of the receiving pipe)."""
    inside = np.isin(net.asset.astype(str), np.asarray(list(area_pipe_ids), dtype=str))
    has = net.nxt >= 0
    k = np.flatnonzero(has & ~inside & inside[np.where(has, net.nxt, 0)])
    return k, net.nxt[k]


def boundary_inflows(net: Net, p_mm, pk_mm, area_pipe_ids, storm_s=None, time_factor=1.0, peak_share=None):
    """Inflow from upstream into an area box (GRO-11), for the flood engine.

    p_mm, pk_mm: event total and wettest 60 min at each pipe, as for run(). For every pipe outside the box that drains
    into a pipe inside it: the peak flow arriving there (m3/s) and the runoff volume of everything upstream (m3).
    Both are capped at what the entering pipe can carry (full-bore capacity; volume over storm_s x time_factor, as the
    engine counts pipe capacity); the rest stays upstream, where run() counts it as overloaded.
    Returns [{"pipe_id": receiving area pipe, "peak_m3s", "volume_m3", "uncapped_peak_m3s", "n_entry"}], largest first.
    """
    out, recv = entry_links(net, area_pipe_ids)
    if len(out) == 0:
        return []
    r = run(net, p_mm, pk_mm)
    vacc = net.accumulate(sum(r["v"].values()))
    peak, vol = r["acc"][out], vacc[out]
    cap = np.where(net.cap_ok[out], net.cap_m3s[out], np.inf)
    peak_c = np.minimum(peak, cap)
    vol_c = np.minimum(vol, cap * storm_s * time_factor) if storm_s else vol
    ids = net.asset.astype(str)[recv]
    res = {}
    for i, pid in enumerate(ids):
        d = res.setdefault(pid, {"pipe_id": pid, "peak_m3s": 0.0, "volume_m3": 0.0, "uncapped_peak_m3s": 0.0, "n_entry": 0})
        d["peak_m3s"] += float(peak_c[i])
        d["volume_m3"] += float(vol_c[i])
        d["uncapped_peak_m3s"] += float(peak[i])
        d["n_entry"] += 1
    return sorted(res.values(), key=lambda d: -d["volume_m3"])


class Surf:
    """Tables from surface.py: depressions (low spots), and which ground and which roofs drain to them."""

    def __init__(self, net_out: Path):
        z = np.load(net_out / "surface.npz")
        for k in z.files:
            setattr(self, k, z[k])
        self.n = len(self.dep_vol)


def run_surface(net: Net, surf: Surf, p_pipe, p_dep, sev, recv_b=None):
    """Surface route. The share of each subcatchment's runoff that does not fit into its pipe (the pipe's severity; all of it
    where there is no pipe) runs downhill into the first low spot. A low spot fills up to its storage; receivers are the
    buildings standing in it, weighted by how full it gets. Each of them is shared out among the roofs and surfaces that
    sent the water, in proportion to volume. No spilling from a full low spot into the next one."""
    pp, pdp = surf.pair_pipe, surf.pair_dep
    hp = pp >= 0
    p = np.where(hp, p_pipe[np.maximum(pp, 0)], p_dep[pdp])
    s = np.where(hp, sev[np.maximum(pp, 0)], 1.0)
    qi, qp = scs_runoff_mm(p, CN_IMPERVIOUS), scs_runoff_mm(p, CN_PERVIOUS)
    v = {"road": qi * surf.pair_road / 1000.0 * s, "paved": qi * surf.pair_paved / 1000.0 * s, "perv": qp * surf.pair_perv / 1000.0 * s}
    br = surf.b_reach
    bm = br >= 0
    pb = np.where(net.bhas, p_pipe[np.maximum(net.bpipe, 0)], p_dep[np.maximum(br, 0)])
    sb = np.where(net.bhas, sev[np.maximum(net.bpipe, 0)], 1.0)
    vb = scs_runoff_mm(pb, CN_IMPERVIOUS) * net.bfp / 1000.0 * sb * bm
    vin = sum(np.bincount(pdp, weights=x, minlength=surf.n) for x in v.values()) + np.bincount(br[bm], weights=vb[bm], minlength=surf.n)
    fill = np.minimum(1.0, vin / np.maximum(surf.dep_vol, 1e-9))
    nb = surf.dep_nbld if recv_b is None else np.bincount(surf.b_dep[recv_b & (surf.b_dep >= 0)], minlength=surf.n)
    exposed = nb * fill
    w = np.divide(exposed, vin, out=np.zeros(surf.n), where=vin > 0)  # exposed buildings per m3 arriving in the low spot
    attr = {k: float((x * w[pdp]).sum()) for k, x in v.items()}
    b_attr = vb * w[np.maximum(br, 0)] * bm
    attr["roof"] = float(b_attr.sum())
    b_fill = np.where(surf.b_dep >= 0, fill[np.maximum(surf.b_dep, 0)], 0.0)
    return dict(vin=vin, fill=fill, exposed=exposed, attr=attr, b_attr=b_attr, b_fill=b_fill,
                v_m3={"roof": float(vb.sum()), **{k: float(x.sum()) for k, x in v.items()}})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("net", type=Path)
    ap.add_argument("screen", type=Path)
    ap.add_argument("--name", required=True)
    ap.add_argument("--replay")
    ap.add_argument("--shift", nargs=2, type=float, default=(0.0, 0.0))
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--block", nargs=2, type=float, metavar=("TOTAL_MM", "DURATION_MIN"))
    ap.add_argument("--cell", nargs=3, type=float, metavar=("X", "Y", "RADIUS_M"))
    ap.add_argument("--azimuth", type=float, default=90.0)
    ap.add_argument("--track-km", type=float, default=0.0)
    ap.add_argument("--receivers-bbox", nargs=4, type=float)
    ap.add_argument("--receivers-fsa", nargs="+")
    ap.add_argument("--top", type=int, default=1000)
    ap.add_argument("--no-files", action="store_true", help="numbers only, no GeoPackage and map")
    a = ap.parse_args()

    t0 = time.perf_counter()
    net = Net(a.net)
    t_load = time.perf_counter() - t0
    t0 = time.perf_counter()
    if a.replay:
        p, pk = rain_replay(a.screen, a.replay, net.px, net.py, a.shift, a.scale)
        note = {"type": "replay", "storm": a.replay, "shift_m": list(a.shift), "scale": a.scale}
    else:
        p, pk = rain_block(a.block[0], a.block[1], net.px, net.py, a.cell, a.azimuth, a.track_km)
        note = {"type": "block", "total_mm": a.block[0], "duration_min": a.block[1], "cell": a.cell, "azimuth": a.azimuth, "track_km": a.track_km}
    t_rain = time.perf_counter() - t0
    atoms = pd.read_csv(a.screen / "atoms_stats.csv", usecols=["atom", "fsa"])
    bfsa = atoms.set_index("atom").fsa.reindex(net.batom).to_numpy()
    recv = None
    if a.receivers_bbox:
        x0, y0, x1, y1 = a.receivers_bbox
        recv = (net.bx >= x0) & (net.bx <= x1) & (net.by >= y0) & (net.by <= y1)
    elif a.receivers_fsa:
        recv = np.isin(bfsa, a.receivers_fsa)
    t0 = time.perf_counter()
    r = run(net, p, pk, recv)
    t_run = time.perf_counter() - t0
    surf = rs = None
    if (a.net / "surface.npz").exists():
        surf = Surf(a.net)
        p_dep = (rain_replay(a.screen, a.replay, surf.dep_x, surf.dep_y, a.shift, a.scale) if a.replay
                 else rain_block(a.block[0], a.block[1], surf.dep_x, surf.dep_y, a.cell, a.azimuth, a.track_km))[0]
        t0 = time.perf_counter()
        rs = run_surface(net, surf, p, p_dep, r["sev"], recv)
        t_surf = time.perf_counter() - t0

    over = r["sev"] > 0
    tot_attr = {k: float(x.sum()) for k, x in r["attr"].items()}
    exposed = float(r["exposed"].sum())
    src = pd.Series(r["b_attr"]).groupby(bfsa).sum().sort_values(ascending=False)
    rcv_b = r["b_sev"] if recv is None else r["b_sev"] * recv
    rcv = pd.Series(rcv_b).groupby(bfsa).sum().sort_values(ascending=False)
    note.update(
        name=a.name, receivers="all buildings" if recv is None else f"{int(recv.sum())} buildings ({'bbox' if a.receivers_bbox else 'FSA ' + ' '.join(a.receivers_fsa)})",
        seconds={"load_tables": round(t_load, 2), "rain_field": round(t_rain, 2), "tracing": round(t_run, 3)},
        rain_mm={"total_median": round(float(np.median(p)), 1), "total_max": round(float(p.max()), 1), "peak60_median": round(float(np.median(pk)), 1), "peak60_max": round(float(pk.max()), 1)},
        runoff_m3={k: round(float(x.sum())) for k, x in r["v"].items()},
        pipes={"with_capacity": int(net.cap_ok.sum()), "overloaded": int(over.sum()), "overloaded_share": round(float(over.sum() / net.cap_ok.sum()), 3),
               "overloaded_km": round(float(np.nansum(net.len_m[over]) / 1000), 1)},
        buildings={"attached_to_a_pipe": int(net.bhas.sum()), "on_overloaded_pipes": int((net.n_bld[over]).sum()) if recv is None else int((recv & net.bhas & (r['b_sev'] > 0)).sum()),
                   "exposed_severity_weighted": round(exposed, 1)},
        contribution_share={k: round(v / max(sum(tot_attr.values()), 1e-9), 3) for k, v in tot_attr.items()},
        check_sum_of_contributions=round(sum(tot_attr.values()), 1),
        top_source_fsa_roofs={k: round(float(v), 1) for k, v in src.head(8).items()},
        top_receiver_fsa={k: round(float(v), 1) for k, v in rcv.head(8).items()},
        assumptions=["nearest storm/combined pipe takes the water of every roof and surface within 150 m", "no travel time: peak-hour flows of everything upstream add up",
                     "full-bore Manning capacity, no surcharge or backwater", "tracing ends where the local network meets a trunk sewer or an outfall",
                     "block rain and linearly tapering cell (synthetic only)"])
    if rs is not None:
        ta = sum(rs["attr"].values())
        srcs = pd.Series(rs["b_attr"]).groupby(bfsa).sum().sort_values(ascending=False)
        note["seconds"]["surface"] = round(t_surf, 3)
        note["surface"] = {
            "low_spots": int(surf.n), "low_spots_with_buildings": int((surf.dep_nbld > 0).sum()), "low_spots_receiving_water": int((rs["vin"] > 0).sum()),
            "low_spots_full": int((rs["fill"] >= 1).sum()), "water_on_surface_m3": {k: round(v) for k, v in rs["v_m3"].items()},
            "buildings_in_low_spots": int((surf.b_dep >= 0).sum()) if recv is None else int((recv & (surf.b_dep >= 0)).sum()),
            "exposed_fill_weighted": round(float(rs["exposed"].sum()), 1),
            "contribution_share": {k: round(v / max(ta, 1e-9), 3) for k, v in rs["attr"].items()}, "check_sum_of_contributions": round(ta, 1),
            "top_source_fsa_roofs": {k: round(float(v), 1) for k, v in srcs.head(8).items()},
            "assumptions": ["the share that does not fit into a pipe stays on the surface of that pipe's subcatchment", "water runs to the first low spot of the 10 m terrain; a full low spot does not spill on",
                            "low spot = connected cells with at least 0.10 m of fill"]}
    print(json.dumps(note, indent=1), flush=True)
    if a.no_files:
        return
    d = a.net / "runs" / a.name
    d.mkdir(parents=True, exist_ok=True)
    json.dump(note, open(d / "summary.json", "w"), indent=1)

    import geopandas as gpd
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from pyproj import Transformer

    b_surf = rs["b_attr"] if rs is not None else np.zeros(len(net.bx))
    b_tot = r["b_attr"] + b_surf
    top = np.argsort(-b_tot)[: a.top]
    lon, lat = Transformer.from_crs(2952, 4326, always_xy=True).transform(net.bx[top], net.by[top])
    pd.DataFrame({"rank": np.arange(1, len(top) + 1), "lon": np.round(lon, 6), "lat": np.round(lat, 6), "x": net.bx[top].round(1), "y": net.by[top].round(1), "fsa": bfsa[top],
                  "roof_m2": net.bfp[top].round(0), "runoff_m3": r["b_runoff_m3"][top].round(1), "peak_l_s": r["b_peak_ls"][top].round(2),
                  "attributed_via_pipes": r["b_attr"][top].round(3), "attributed_via_surface": b_surf[top].round(3), "attributed_total": b_tot[top].round(3),
                  "pipe": np.where(net.bpipe[top] >= 0, net.asset[np.maximum(net.bpipe[top], 0)], "")}).to_csv(d / "contributors_buildings_top.csv", index=False)
    contrib_total = sum(r["attr"].values())
    if (a.net / "pipes.gpkg").exists():  # pipe geometry is not in the repo (30 MB); network.py writes it
        G = gpd.read_file(a.net / "pipes.gpkg", columns=["asset", "ft", "d_mm", "cap_m3s", "n_bld"], engine="pyogrio")
        G["peak_m3s"], G["load_ratio"], G["severity"], G["exposed_buildings"] = r["acc"].round(4), np.round(r["ratio"], 3), r["sev"].round(3), r["exposed"].round(2)
        for k in ("roof", "road", "paved", "perv"):
            G[f"contrib_{k}"] = r["attr"][k].round(3)
        G["contrib_total"] = contrib_total.round(3)
        G[(G.severity > 0) | (G.contrib_total > 0.01)].to_file(d / "pipes.gpkg", driver="GPKG", engine="pyogrio")
    Z = gpd.read_file(a.screen / "atoms.gpkg", engine="pyogrio")[["atom", "fsa", "geometry"]]
    zs = pd.DataFrame({"atom": net.batom, "n_bld": 1, "source_roofs": r["b_attr"], "receiver_exposed": rcv_b, "source_roofs_surface": b_surf,
                       "receiver_exposed_surface": (rs["b_fill"] if rs is not None else 0.0) * (1 if recv is None else recv)}).groupby("atom").sum().reset_index()
    cell_atom = pd.DataFrame({"atom": net.batom[net.bhas], "pipe": net.bpipe[net.bhas]}).drop_duplicates("pipe").set_index("pipe").atom  # a pipe's zone = zone of a building on it
    ground = pd.Series(sum(r["attr"][k] for k in ("road", "paved", "perv"))).groupby(cell_atom.reindex(np.arange(net.n)).to_numpy()).sum()
    zs["source_ground"] = zs.atom.map(ground).fillna(0)
    zs["source_total"] = zs.source_roofs + zs.source_ground
    Z = Z.merge(zs, on="atom")
    Z.to_file(d / "zones.gpkg", driver="GPKG", engine="pyogrio")

    fig, ax = plt.subplots(1, 3, figsize=(22, 6.5))
    out = Z.dissolve().boundary
    sc = ax[0].scatter(net.px[::7], net.py[::7], c=pk[::7], s=0.3, cmap="Blues")
    plt.colorbar(sc, ax=ax[0], shrink=0.6)
    ax[0].set_title("Rain input: wettest 60 min (mm)")
    o = np.flatnonzero(over)
    sc = ax[1].scatter(net.px[o], net.py[o], c=r["sev"][o], s=0.4, cmap="YlOrRd", vmin=0, vmax=1)
    plt.colorbar(sc, ax=ax[1], shrink=0.6)
    ax[1].set_title(f"Overloaded pipes: share of the peak flow that does not fit\n{len(o):,} of {int(net.cap_ok.sum()):,} pipes; {exposed:,.0f} exposed buildings" + (" among the receivers asked for" if recv is not None else ""))
    if recv is not None:
        ax[2].scatter(net.bx[recv][::3], net.by[recv][::3], s=0.2, c="red", zorder=1)
    k = np.flatnonzero(r["b_attr"] > 0)
    hb = ax[2].hexbin(net.bx[k], net.by[k], C=r["b_attr"][k], reduce_C_function=np.sum, gridsize=160, cmap="viridis", mincnt=1, bins="log", zorder=2)
    plt.colorbar(hb, ax=ax[2], shrink=0.6)
    ax[2].set_title("Contributing roofs: exposed buildings attributed to them (sum per hexagon, log scale)" + ("\nred: the receiving buildings asked for" if recv is not None else ""))
    for x in ax:
        out.plot(ax=x, color="0.4", linewidth=0.5)
        x.set_aspect("equal")
        x.set_axis_off()
    fig.suptitle(f"Contribution tracing: {a.name}", fontsize=13)
    fig.tight_layout()
    fig.savefig(d / "map.png", dpi=130)
    if rs is not None:
        fig, ax = plt.subplots(1, 2, figsize=(15, 6.5))
        o = np.flatnonzero((rs["exposed"] > 0))
        sc = ax[0].scatter(surf.dep_x[o], surf.dep_y[o], c=rs["fill"][o], s=np.clip(rs["exposed"][o] * 2, 1, 80), cmap="YlOrRd", vmin=0, vmax=1, zorder=2)
        plt.colorbar(sc, ax=ax[0], shrink=0.6)
        ax[0].set_title(f"Low spots with buildings: how full they get (dot size = exposed buildings)\n{rs['exposed'].sum():,.0f} exposed buildings in {len(o):,} low spots")
        if recv is not None:
            ax[1].scatter(net.bx[recv][::3], net.by[recv][::3], s=0.2, c="red", zorder=1)
        k = np.flatnonzero(rs["b_attr"] > 0)
        if len(k):
            hb = ax[1].hexbin(net.bx[k], net.by[k], C=rs["b_attr"][k], reduce_C_function=np.sum, gridsize=160, cmap="viridis", mincnt=1, bins="log", zorder=2)
            plt.colorbar(hb, ax=ax[1], shrink=0.6)
        ax[1].set_title("Contributing roofs over the surface: exposed buildings attributed (sum per hexagon, log scale)")
        for x in ax:
            out.plot(ax=x, color="0.4", linewidth=0.5)
            x.set_aspect("equal")
            x.set_axis_off()
        fig.suptitle(f"Contribution tracing, surface route: {a.name}", fontsize=13)
        fig.tight_layout()
        fig.savefig(d / "map_surface.png", dpi=130)
    print("files in", d, flush=True)


if __name__ == "__main__":
    main()
