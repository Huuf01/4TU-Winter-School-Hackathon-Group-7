"""Drainage areas, step 2: the source profile of every area.

For each area and two rains it computes
  - the load side: overloaded pipes, buildings on them, exposed buildings (severity-weighted), and whose water it is:
    shares of roofs / roads / other paved / unpaved ground, and the share that comes from areas upstream;
  - the source side: exposed buildings anywhere downstream that are attributed to the area's own surfaces;
  - the screen's risk: expected extra reports, observed extra reports and observed hits, spread by buildings.
Rain columns: "hist" = the 14 historic storms of the screen (sums and means over the storms), "design" = block rain
of 80 mm in 2 h. Static columns (density, roof share, combined-sewer share) come from build.py.

Usage: python profiles.py <net_out> <screen_out> <areas_out> [<design_screen.gpkg>]
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core as C  # noqa: E402
from core import KINDS, LABEL, T  # noqa: E402

AREA1_BOX = (310605.0, 4832560.0, 312870.0, 4834015.0)  # EPSG:2952, toronto_data.areas "area1" (docs/contribution-tracing.md)
MIN_RANK_KM2 = 1.0  # as build.MIN_KM2: smaller areas are isolated leftovers and are not ranked
CLEAR_LEAD_POINTS = 5.0  # PROPOSAL: the leading source counts as clear when it is 5 percentage points ahead of the second
HIT = 3.0  # as citywide_screen/m1lib.py: "hit" = at least 3 extra reports


def one_rain(net, pipe_area, A, p, pk, extra_receivers=None):
    """Numbers per area for one rain. extra_receivers: {name: building mask} for boxes that are not areas."""
    r = T.run(net, p, pk)
    over = r["sev"] > 0
    cnt = lambda w: np.bincount(pipe_area, weights=w, minlength=A)
    out = {"pipes_overloaded": cnt(over), "buildings_on_overloaded": cnt(net.n_bld * over), "exposed": cnt(r["exposed"])}
    for k in KINDS:
        out[f"runoff_{k}"] = cnt(r["v"][k])
        out[f"source_{k}"] = cnt(r["attr"][k])  # the area's surfaces as a source, for all receivers downstream
        out[f"load_{k}"] = np.zeros(A)
        out[f"load_local_{k}"] = np.zeros(A)
    for a in np.flatnonzero(out["exposed"] > 0):
        m = pipe_area == a
        _, attr, _ = C.attribute(net, r, net.n_bld * m)
        for k in KINDS:
            out[f"load_{k}"][a] = attr[k].sum()
            out[f"load_local_{k}"][a] = attr[k][m].sum()
    extra = {}
    for name, bm in (extra_receivers or {}).items():
        nb = np.bincount(net.bpipe[bm & net.bhas], minlength=net.n)
        ex, attr, _ = C.attribute(net, r, nb)
        extra[name] = {"buildings": int(bm.sum()), "buildings_on_overloaded": int(nb[over].sum()), "exposed": float(ex.sum()), **{f"load_{k}": float(attr[k].sum()) for k in KINDS}}
    city = {"pipes_overloaded": int(over.sum()), "buildings_on_overloaded": int(net.n_bld[over].sum()), "exposed": float(r["exposed"].sum()),
            **{f"load_{k}": float(r["attr"][k].sum()) for k in KINDS}}
    return out, extra, city


def main(net_out: Path, screen: Path, areas_out: Path, design_screen: Path | None):
    t0 = time.time()
    net = T.Net(net_out)
    z = np.load(areas_out / "areas.npz")
    pipe_area = z["pipe_area"].astype(np.int64)
    S = pd.read_csv(areas_out / "areas.csv")
    A = len(S)
    storms = pd.read_csv(screen / "storms.csv").storm.tolist()
    box = {"area1_box": (net.bx >= AREA1_BOX[0]) & (net.bx <= AREA1_BOX[2]) & (net.by >= AREA1_BOX[1]) & (net.by <= AREA1_BOX[3])}

    per_storm, ex_storm, city_storm = {}, {}, {}
    for st in storms:
        p, pk = T.rain_replay(screen, st, net.px, net.py)
        per_storm[st], ex_storm[st], city_storm[st] = one_rain(net, pipe_area, A, p, pk, box)
        per_storm[st]["rain_total_mm"] = np.bincount(pipe_area, weights=p, minlength=A) / np.bincount(pipe_area, minlength=A)
        per_storm[st]["rain_peak60_mm"] = np.bincount(pipe_area, weights=pk, minlength=A) / np.bincount(pipe_area, minlength=A)
    p, pk = T.rain_block(C.DESIGN_STORM[0], C.DESIGN_STORM[1], net.px, net.py)
    design, ex_design, city_design = one_rain(net, pipe_area, A, p, pk, box)
    print(f"tracing: {len(storms)} storms and the design storm, {time.time() - t0:.0f} s", flush=True)

    n_cap = np.bincount(pipe_area, weights=net.cap_ok, minlength=A)
    nb = S.n_buildings.to_numpy()

    def columns(tag, d, n_rains):
        """d: sums over the rains of this column."""
        o = {}
        o[f"pipes_overloaded_share_{tag}"] = (d["pipes_overloaded"] / n_rains / np.maximum(n_cap, 1)).round(3)
        o[f"buildings_on_overloaded_{tag}"] = (d["buildings_on_overloaded"] / n_rains).round(1)
        o[f"exposed_{tag}"] = (d["exposed"] / n_rains).round(1)
        o[f"exposed_per_100_buildings_{tag}"] = (100 * d["exposed"] / n_rains / np.maximum(nb, 1)).round(2)
        load = sum(d[f"load_{k}"] for k in KINDS)
        for k in KINDS:
            o[f"load_share_{LABEL[k]}_{tag}"] = np.where(load > 0, d[f"load_{k}"] / np.maximum(load, 1e-12), np.nan).round(3)
        o[f"load_share_from_upstream_areas_{tag}"] = np.where(load > 0, 1 - sum(d[f"load_local_{k}"] for k in KINDS) / np.maximum(load, 1e-12), np.nan).round(3)
        src = sum(d[f"source_{k}"] for k in KINDS)
        o[f"source_exposed_{tag}"] = (src / n_rains).round(1)  # exposed buildings (anywhere) attributed to this area's surfaces
        o[f"source_share_roofs_{tag}"] = np.where(src > 0, d["source_roof"] / np.maximum(src, 1e-12), np.nan).round(3)
        run = sum(d[f"runoff_{k}"] for k in KINDS)
        o[f"runoff_share_roofs_{tag}"] = np.where(run > 0, d["runoff_roof"] / np.maximum(run, 1e-12), np.nan).round(3)
        ty = [C.type_of(a, b, c, e) for a, b, c, e in zip(*(o[f"load_share_{LABEL[k]}_{tag}"] for k in KINDS))]
        o[f"leading_source_{tag}"], o[f"type_{tag}"], o[f"lead_points_{tag}"] = zip(*ty)
        return o

    keys = [k for k in design if k not in ("rain_total_mm", "rain_peak60_mm")]
    hist = {k: sum(per_storm[st][k] for st in storms) for k in keys}
    P = pd.DataFrame({**columns("hist", hist, len(storms)), **columns("design", design, 1)})
    P["storms_with_overload_hist"] = sum((per_storm[st]["pipes_overloaded"] > 0).astype(int) for st in storms)
    P["rain_peak60_mm_hist_mean"] = (sum(per_storm[st]["rain_peak60_mm"] for st in storms) / len(storms)).round(1)

    # screen: spread the unit pieces ("atoms") over the areas by buildings
    import pyogrio
    M = pyogrio.read_dataframe(screen / "m1_atoms.gpkg", read_geometry=False).set_index("atom")
    ba = pd.DataFrame({"atom": net.batom[net.bhas], "area": pipe_area[net.bpipe[net.bhas]]}).groupby(["atom", "area"]).size().rename("n").reset_index()
    ba["w"] = ba.n / ba.atom.map(pd.Series(net.batom).value_counts())
    def spread(col):
        return (ba.w * ba.atom.map(col)).groupby(ba.area).sum().reindex(range(A)).fillna(0).to_numpy()
    tags = [s.replace("-", "") for s in storms]
    mu = np.c_[[spread(M["mu_" + t]) for t in tags]]
    obs = np.c_[[spread(M["obs_" + t]) for t in tags]]
    P["screen_expected_reports_hist"] = mu.mean(0).round(2)  # mean per storm
    P["observed_extra_reports_hist"] = obs.sum(0).round(1)  # sum over the 14 storms
    P["observed_extra_reports_wo2013"] = (obs.sum(0) - obs[storms.index("2013-07-07")]).round(1)
    P["storms_hit_observed"] = (obs >= HIT).sum(0)
    if design_screen and design_screen.exists():
        D = pyogrio.read_dataframe(design_screen, read_geometry=False).set_index("atom")
        D[["expected_extra_reports", "p_hit"]].round(4).to_csv(areas_out / "screen_design_80mm_2h_atoms.csv")
    D = pd.read_csv(areas_out / "screen_design_80mm_2h_atoms.csv").set_index("atom")
    P["screen_expected_reports_design"] = spread(D.expected_extra_reports).round(2)

    # risk rank (PROPOSAL, equal weights as in the screen's candidate ranking): mean percentile of three values per km2 of
    # the area: observed extra reports without July 2013, the screen's expected reports in the design storm, and the
    # exposed buildings of the tracing in the design storm. Per km2, because the areas differ in size (1 to 4 km2).
    # Areas below the minimum size (isolated leftovers) are not ranked.
    km2 = S.area_km2.to_numpy()
    ranked = km2 >= MIN_RANK_KM2
    crit = {"observed_wo2013_per_km2": P.observed_extra_reports_wo2013 / km2, "screen_design_per_km2": P.screen_expected_reports_design / km2, "exposed_design_per_km2": P.exposed_design / km2}
    for c, v in crit.items():
        P[c] = v.round(2)
        P["pct_" + c] = v.where(ranked).rank(pct=True).round(3)
    P["risk_score"] = P[["pct_" + c for c in crit]].mean(axis=1).round(3)
    P["risk_rank"] = P.risk_score.rank(ascending=False, method="min").astype("Int64")
    P["sewer_system"] = np.where(S.combined_share >= C.COMBINED_FROM, "combined", "separated")
    R = pd.concat([S, P], axis=1)
    R.to_csv(areas_out / "profiles.csv", index=False)

    def ref(city, n):
        load = {k: sum(c[f"load_{k}"] for c in city) for k in KINDS}
        return {"exposed_buildings_mean_per_rain": round(sum(c["exposed"] for c in city) / n, 1), "load_share": C.shares(load)}
    def boxref(ex, n):
        e = [x["area1_box"] for x in ex]
        load = {k: sum(c[f"load_{k}"] for c in e) for k in KINDS}
        sh = C.shares(load)
        return {"buildings": e[0]["buildings"], "exposed_buildings_mean_per_rain": round(sum(c["exposed"] for c in e) / n, 1),
                "buildings_on_overloaded_mean_per_rain": round(sum(c["buildings_on_overloaded"] for c in e) / n, 1), "load_share": sh,
                "leading_source": C.type_of(*(sh[LABEL[k]] if sh[LABEL[k]] is not None else np.nan for k in KINDS))[0]}
    refs = {"note": "Reference lines only. Source shares are reported per area (decision W-E12); the city-wide line is not a general statement.",
            "city": {"hist": ref(list(city_storm.values()), len(storms)), "design": ref([city_design], 1)},
            "area1_box": {"bbox_2952": AREA1_BOX, "hist": boxref(list(ex_storm.values()), len(storms)), "design": boxref([ex_design], 1),
                          "per_storm_exposed": {st: round(ex_storm[st]["area1_box"]["exposed"], 1) for st in storms}},
            "storms": storms, "design_storm": {"total_mm": C.DESIGN_STORM[0], "duration_min": C.DESIGN_STORM[1]},
            "per_storm_city": {st: {"exposed": round(city_storm[st]["exposed"], 1), "load_share": C.shares({k: city_storm[st][f"load_{k}"] for k in KINDS})} for st in storms}}
    # which areas hold Area 1's buildings
    b = box["area1_box"] & net.bhas
    hold = pd.Series(pipe_area[net.bpipe[b]]).value_counts()
    refs["area1_box"]["areas"] = [{"area_id": S.area_id[i], "name": S.name[i], "buildings_of_box": int(c), "share_of_box": round(c / b.sum(), 3),
                                   "share_of_area_buildings": round(c / max(nb[i], 1), 3), "risk_rank": (int(P.risk_rank[i]) if pd.notna(P.risk_rank[i]) else None)} for i, c in hold.items()]
    json.dump(refs, open(areas_out / "reference.json", "w"), indent=1)
    # shortlist: the two best-ranked areas of every class (leading source in the design storm x sewer system) whose
    # leading source is clear (lead of at least CLEAR_LEAD_POINTS), plus the two areas that hold most of Area 1
    sl = R[R.risk_rank.notna() & (R.lead_points_design >= CLEAR_LEAD_POINTS)].sort_values("risk_rank").groupby(["leading_source_design", "sewer_system"], sort=False).head(2)
    a1 = R[R.area_id.isin([x["area_id"] for x in refs["area1_box"]["areas"][:2]])]
    pd.concat([sl, a1]).drop_duplicates("area_id").to_csv(areas_out / "shortlist.csv", index=False)
    # per storm and area, long table (for checks and for the docs)
    L = pd.concat([pd.DataFrame({"area_id": S.area_id, "storm": st, "rain_peak60_mm": per_storm[st]["rain_peak60_mm"].round(1), "exposed": per_storm[st]["exposed"].round(2),
                                 **{f"load_{LABEL[k]}": per_storm[st][f"load_{k}"].round(3) for k in KINDS}}) for st in storms])
    L[L.exposed > 0].to_csv(areas_out / "profiles_per_storm.csv", index=False)
    recs = json.loads(R.to_json(orient="records"))
    json.dump({"reference": refs, "areas": recs}, open(areas_out / "profiles.json", "w"))
    print(json.dumps(refs, indent=1)[:3000], flush=True)
    print(R.leading_source_hist.value_counts().to_dict(), R.leading_source_design.value_counts().to_dict(), pd.crosstab(R.leading_source_design, R.sewer_system).to_dict(), flush=True)
    print(R[[c for c in R.columns if c.startswith("load_share")]].describe().round(3).to_string(), flush=True)
    print(f"DONE profiles {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]) if len(sys.argv) > 4 else None)
