"""M1 Schritt 5: Karten, GeoPackage und Rangliste der Kandidatengebiete.

Aufruf: python outputs.py <raw> <out>
Ausgabe: m1_atoms.gpkg (Teilflaechen mit Vorhersagen), candidates.csv / candidates.gpkg, area1.json, Karten (PNG).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).parent))
import m1lib as L

CRS = "EPSG:2952"
AREA1 = (310605.0, 4832560.0, 312870.0, 4834015.0)  # Area 1 "Downtown West": Projektbrief 43,633-43,646 N, 79,428-79,400 W -> EPSG:2952 (data/area1/manifest.json, Rueckmeldung m1-modell)
GRID = 50.0  # m, Zaehlraster fuer Gebaeude. VORSCHLAG (Rechenraster, kein Modellparameter)
BOX_NX, BOX_NY = 45, 29  # Kandidatenfenster 2250 x 1450 m = Groesse von Area 1 (2265 x 1455 m) auf das 50-m-Raster gerundet
STEP = 5  # Fenster alle 250 m verschoben. VORSCHLAG
MIN_BOX_BLD = L.MIN_BLD  # Fenster zaehlt ab 200 Gebaeuden (wie MIN_BLD)
UNIFORM = {"U24": "2024-07-16", "U13": "2013-07-07"}  # ueberall gleicher Regen = Median der Einheiten dieses Sturms (aus samples.csv)


def main(raw: Path, out: Path):
    atoms, storms, gf, d, ev = L.load(out, raw)
    S = pd.read_csv(out / "samples.csv")
    m = L.load_model(out / "m1_model.json")
    ALL = L.RAIN + L.STATIC
    A, F = L.atom_frame(atoms)
    E = pd.read_csv(out / "atoms_observed_excess.csv", index_col=0)
    P = pd.DataFrame({"atom": A.atom})
    for st in storms.storm:
        R = L.rain_at(gf, st, A.bx.values, A.by.values)
        k = st.replace("-", "")
        P[f"mu_{k}"] = L.predict(m, pd.concat([R, F], axis=1), ALL, A.n_bld)
        P[f"p_{k}"] = L.p_hit(out, P[f"mu_{k}"])
        P[f"obs_{k}"] = E[st].reindex(A.atom).values
        P[f"rain60_{k}"] = R.pk60_mm.values
    for name, st in UNIFORM.items():
        med = S[S.storm == st][L.RAIN].median()
        R = pd.DataFrame({c: np.full(len(A), med[c]) for c in L.RAIN})
        P[f"mu_{name}"] = L.predict(m, pd.concat([R, F], axis=1), ALL, A.n_bld)
        P[f"p_{name}"] = L.p_hit(out, P[f"mu_{name}"])
        print(name, "gleichmaessiger Regen:", med.round(1).to_dict(), "Summe Mehrmeldungen", round(P[f"mu_{name}"].sum()), flush=True)
    obs_cols = [c for c in P if c.startswith("obs_")]
    P["obs_total"] = P[obs_cols].sum(axis=1)
    P["obs_total_wo2013"] = P[[c for c in obs_cols if c != "obs_20130707"]].sum(axis=1)
    P["n_bld"] = A.n_bld.values
    P["area_km2"] = A.area_m2.values / 1e6
    for c in ("mu_U24", "mu_U13", "obs_total", "obs_total_wo2013"):
        P[c + "_per1000bld"] = P[c] / P.n_bld * 1000
    G = gpd.read_file(out / "atoms.gpkg")[["atom", "fsa", "w44", "w25", "geometry"]].merge(pd.concat([P, F], axis=1), on="atom", how="inner")
    G.to_file(out / "m1_atoms.gpkg", driver="GPKG")

    # Kaur-Gegenprobe: liegt die Anfaelligkeit fuer den Sturm 2013 im Westen? (Kaur S. 12, Abb. 8)
    xm = np.average(A.bx, weights=A.n_bld)
    west = A.bx.values < xm
    print("Sturm 08.07.2013, Anteil westlich des Gebaeudeschwerpunkts der Stadt: M1", round(P.mu_20130707[west].sum() / P.mu_20130707.sum(), 3),
          "| beobachtet", round(P.obs_20130707[west].sum() / P.obs_20130707.sum(), 3), "| Gebaeude", round(A.n_bld[west].sum() / A.n_bld.sum(), 3), flush=True)

    # Kandidatenfenster: Werte je Gebaeude (Teilflaechenwert / Gebaeude der Teilflaeche) auf 50-m-Raster, gleitende Summe
    B = pd.read_pickle(out / "buildings.pkl").merge(P, on="atom", how="inner")
    x0, y0 = np.floor(B.x.min() / GRID) * GRID, np.floor(B.y.min() / GRID) * GRID
    nx, ny = int((B.x.max() - x0) // GRID) + 1, int((B.y.max() - y0) // GRID) + 1
    ix, iy = ((B.x - x0) // GRID).astype(int).values, ((B.y - y0) // GRID).astype(int).values
    storms_k = [c[4:] for c in obs_cols]
    layers = {"n_bld": np.ones(len(B)), "mu_U24": B.mu_U24 / B.n_bld, "mu_U13": B.mu_U13 / B.n_bld, "obs_total": B.obs_total / B.n_bld,
              "obs_wo2013": B.obs_total_wo2013 / B.n_bld}
    for k in storms_k:
        layers["obs_" + k] = B["obs_" + k] / B.n_bld
        layers["mu_" + k] = B["mu_" + k] / B.n_bld

    def boxsum(w):
        g = np.zeros((ny, nx))
        np.add.at(g, (iy, ix), np.asarray(w, dtype=float))
        c = np.pad(g.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
        return (c[BOX_NY:, BOX_NX:] - c[:-BOX_NY, BOX_NX:] - c[BOX_NY:, :-BOX_NX] + c[:-BOX_NY, :-BOX_NX])[::STEP, ::STEP]

    W = {k: boxsum(v) for k, v in layers.items()}
    jj, ii = np.meshgrid(np.arange(W["n_bld"].shape[1]) * STEP, np.arange(W["n_bld"].shape[0]) * STEP)
    C = pd.DataFrame({k: v.ravel() for k, v in W.items()})
    C["xmin"], C["ymin"] = x0 + jj.ravel() * GRID, y0 + ii.ravel() * GRID
    C["xmax"], C["ymax"] = C.xmin + BOX_NX * GRID, C.ymin + BOX_NY * GRID
    C = C[C.n_bld >= MIN_BOX_BLD].reset_index(drop=True)
    C["storms_hit_obs"] = sum((C["obs_" + k] >= L.HIT).astype(int) for k in storms_k)
    C["storms_hit_m1"] = sum((C["mu_" + k] >= L.HIT).astype(int) for k in storms_k)
    for c in ("mu_U24", "mu_U13", "obs_total", "obs_wo2013", "storms_hit_obs"):
        C["pct_" + c] = C[c].rank(pct=True).round(3)
    C["pct_mean"] = C[["pct_mu_U24", "pct_obs_wo2013", "pct_storms_hit_obs"]].mean(axis=1).round(3)  # gleich gewichtet: VORSCHLAG

    # Area 1 genau in seiner Box
    a1 = B[(B.x >= AREA1[0]) & (B.x < AREA1[2]) & (B.y >= AREA1[1]) & (B.y < AREA1[3])]
    A1 = {k: float((np.asarray(v)[a1.index]).sum()) for k, v in layers.items()}
    A1["storms_hit_obs"] = int(sum(A1["obs_" + k] >= L.HIT for k in storms_k))
    A1["storms_hit_m1"] = int(sum(A1["mu_" + k] >= L.HIT for k in storms_k))
    for c in ("mu_U24", "mu_U13", "obs_total", "obs_wo2013", "storms_hit_obs"):
        A1["pct_" + c] = round(float((C[c] < A1[c]).mean()), 3)
    A1["pct_mean"] = round(float(np.mean([A1["pct_mu_U24"], A1["pct_obs_wo2013"], A1["pct_storms_hit_obs"]])), 3)
    a1a = B.loc[a1.index].groupby("atom").size().sort_values(ascending=False)
    A1["teilflaechen"] = {f"{G.set_index('atom').fsa[k]}/w25 {G.set_index('atom').w25[k]}": int(v) for k, v in a1a.head(6).items()}

    # Rangliste ueberschneidungsfreier Fenster je Kriterium (gierig: bestes Fenster, dann alle ueberlappenden streichen)
    def greedy(col, n=400):
        o = C.sort_values(col, ascending=False)
        keep = []
        xs, ys = [], []
        for i, r in o.iterrows():
            if all(abs(r.xmin - a) >= BOX_NX * GRID or abs(r.ymin - b) >= BOX_NY * GRID for a, b in zip(xs, ys)):
                keep.append(i); xs.append(r.xmin); ys.append(r.ymin)
                if len(keep) >= n:
                    break
        return C.loc[keep]

    w25n = gpd.read_file(next((raw / "city-wards").rglob("WARD_WGS84.shp")))[["AREA_S_CD", "AREA_NAME"]]
    w25n = dict(zip(w25n.AREA_S_CD.astype(str).str.zfill(2), w25n.AREA_NAME))
    Gi = G.set_index("atom")

    def label(r):
        b = B[(B.x >= r.xmin) & (B.x < r.xmax) & (B.y >= r.ymin) & (B.y < r.ymax)]
        top = b.groupby("atom").size().sort_values(ascending=False)
        fs = pd.Series(Gi.fsa.reindex(top.index).values, index=top.index)
        f3 = top.groupby(fs).sum().sort_values(ascending=False).head(3).index.tolist()
        w = top.groupby(pd.Series(Gi.w25.reindex(top.index).values, index=top.index)).sum().idxmax()
        comb = np.average(Gi.comb_share.reindex(top.index).fillna(0), weights=top.values)
        return pd.Series({"fsa_top3": "/".join(f3), "ward25": w25n.get(w, w), "comb_share": round(float(comb), 2)})

    res = {}
    for col in ("mu_U24", "obs_wo2013", "pct_mean"):
        g = greedy(col)
        a1v = A1[col]
        res[col] = {"area1_wert": round(a1v, 2), "area1_rang_unter_ueberschneidungsfreien": int((g[col] > a1v).sum() + 1), "anzahl_fenster": int(len(g))}
        top = g.head(12).copy()
        top = pd.concat([top, top.apply(label, axis=1)], axis=1)
        cen = gpd.GeoSeries.from_xy((top.xmin + top.xmax) / 2, (top.ymin + top.ymax) / 2, crs=CRS).to_crs("EPSG:4326")
        top["lat"], top["lon"] = cen.y.round(4).values, cen.x.round(4).values
        top.insert(0, "rang", range(1, len(top) + 1))
        cols = ["rang", "lat", "lon", "ward25", "fsa_top3", "n_bld", "mu_U24", "mu_U13", "obs_total", "obs_wo2013", "storms_hit_obs", "storms_hit_m1", "comb_share",
                "pct_mu_U24", "pct_obs_wo2013", "pct_storms_hit_obs", "pct_mean", "xmin", "ymin", "xmax", "ymax"]
        top[cols].round(2).to_csv(out / f"candidates_top_{col}.csv", index=False)
        print(f"\n=== Ueberschneidungsfreie Fenster nach {col} (Area 1: Wert {a1v:.2f}, Rang {res[col]['area1_rang_unter_ueberschneidungsfreien']} von {len(g)}) ===", flush=True)
        print(top[cols[:17]].round(2).to_string(index=False), flush=True)
        gpd.GeoDataFrame(top[cols], geometry=[box(*r) for r in top[["xmin", "ymin", "xmax", "ymax"]].values], crs=CRS).to_file(out / "candidates.gpkg", layer=f"top_{col}", driver="GPKG")
    C.round(3).to_csv(out / "candidates_all_windows.csv", index=False)
    A1["rang"] = res
    A1r = {k: (round(v, 3) if isinstance(v, float) else v) for k, v in A1.items()}
    json.dump(A1r, open(out / "area1.json", "w"), indent=1)
    print("\nArea 1:", json.dumps({k: v for k, v in A1r.items() if not k.startswith(("obs_2", "mu_2"))}, indent=1), flush=True)
    print("Area 1 je Sturm (beobachtet | M1):", {k: (round(A1['obs_' + k], 1), round(A1['mu_' + k], 1)) for k in storms_k}, flush=True)
    print("Fenster gesamt:", len(C), "| Korrelation Fenster mu_U24 gegen obs_wo2013 (Spearman):", round(C[["mu_U24", "obs_wo2013"]].corr(method="spearman").iloc[0, 1], 3), flush=True)

    # Karten
    city = G.dissolve().boundary
    def panel(ax, col, title, vmax=None, cmap="YlOrRd", per=1000):
        v = G[col] / G.n_bld * per
        G.assign(v=v).plot(column="v", ax=ax, cmap=cmap, vmin=0, vmax=vmax or np.nanpercentile(v, 98), legend=True, legend_kwds={"shrink": 0.6}, linewidth=0)
        city.plot(ax=ax, color="k", linewidth=0.4)
        ax.plot(*box(*AREA1).exterior.xy, color="blue", linewidth=1.6)
        ax.set_title(title, fontsize=10); ax.set_axis_off()

    fig, ax = plt.subplots(2, 2, figsize=(15, 10))
    vm = np.nanpercentile(G.obs_20130707 / G.n_bld * 1000, 98)
    panel(ax[0, 0], "obs_20130707", "Observed, storm of 8 July 2013: extra sewer-backup reports per 1,000 buildings", vm)
    panel(ax[0, 1], "mu_20130707", "M1 (trained on all 14 storms), 8 July 2013: expected extra reports per 1,000 buildings", vm)
    vm = np.nanpercentile(G.obs_20240716 / G.n_bld * 1000, 98)
    panel(ax[1, 0], "obs_20240716", "Observed, storm of 16 July 2024", vm)
    panel(ax[1, 1], "mu_20240716", "M1 (trained on all 14 storms), 16 July 2024", vm)
    fig.suptitle("M1 flood susceptibility, Toronto. Unit: postal area x ward. Blue box: Area 1 Downtown West. Data: Open Data Toronto, Statistics Canada", fontsize=11)
    fig.tight_layout(); fig.savefig(out / "m1_map_storms.png", dpi=130); plt.close(fig)

    fig, ax = plt.subplots(1, 2, figsize=(16, 6.5))
    panel(ax[0], "mu_U24", "M1, same rain everywhere (median of 16 July 2024): expected extra reports per 1,000 buildings")
    panel(ax[1], "obs_total_wo2013", "Observed, 13 storms 2010-2026 without July 2013: extra reports per 1,000 buildings")
    for a_, col, colr in ((ax[0], "mu_U24", "k"), (ax[1], "obs_wo2013", "k")):
        t = pd.read_csv(out / f"candidates_top_{col}.csv").head(5)
        for _, r in t.iterrows():
            a_.plot(*box(r.xmin, r.ymin, r.xmax, r.ymax).exterior.xy, color=colr, linewidth=1.2)
            a_.text(r.xmin, r.ymax, str(int(r.rang)), fontsize=11, weight="bold", va="bottom")
    fig.suptitle("Candidate study areas (black, size of Area 1; number = rank). Blue: Area 1 Downtown West. Values inside a unit are spread evenly over its buildings (downscaled)", fontsize=11)
    fig.tight_layout(); fig.savefig(out / "m1_map_candidates.png", dpi=130); plt.close(fig)
    print("FERTIG outputs", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
