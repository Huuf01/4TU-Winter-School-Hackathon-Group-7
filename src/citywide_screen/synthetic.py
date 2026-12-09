"""M1: Vorhersage fuer einen frei gewaehlten Regen (synthetisch oder ein vergangener Sturm, verschoben/skaliert).

Eingang -> Regenmerkmale je Teilflaeche -> M1 -> erwartete Mehrmeldungen und Trefferwahrscheinlichkeit je Teilflaeche
(GeoPackage + Karte PNG + JSON mit den Annahmen).

Beispiele:
  python synthetic.py <out> --name block80 --block 80 120                      # 80 mm in 120 min, ganze Stadt
  python synthetic.py <out> --name zelle --block 80 120 --cell 311700 4833300 4000 --azimuth 60 --track-km 15
  python synthetic.py <out> --name s2013_ost --replay 2013-07-07 --shift 8000 0 --scale 1.0

Blockregen (ANNAHME, VORSCHLAG): gleichbleibende Intensitaet ueber die Dauer; daraus Spitzen fuer 5/15/60/120 min und 24 h.
Wandernde Zelle (ANNAHME, VORSCHLAG): Regen faellt linear von der Zugbahn (Mittelpunkt, Richtung, Laenge) bis zum Radius auf 0.
Vorregen: Median der Trainingsstuerme, wenn nicht angegeben.
Regen ueber dem groessten Wert im Training: Baummodelle extrapolieren nicht, das Modell antwortet wie beim groessten
beobachteten Sturm (08.07.2013); die Ausgabe weist das in der Spalte beyond_observed und im JSON aus.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import m1lib as L

DUR = {"pk5_mm": 5, "pk15_mm": 15, "pk60_mm": 60, "pk120_mm": 120, "pk24h_mm": 1440}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--name", required=True)
    ap.add_argument("--block", nargs=2, type=float, metavar=("TOTAL_MM", "DURATION_MIN"))
    ap.add_argument("--cell", nargs=3, type=float, metavar=("X", "Y", "RADIUS_M"), help="Mittelpunkt und Radius in EPSG:2952")
    ap.add_argument("--azimuth", type=float, default=90.0, help="Zugrichtung in Grad von Nord")
    ap.add_argument("--track-km", type=float, default=0.0)
    ap.add_argument("--replay", help="Sturm aus storms.csv, z. B. 2013-07-07")
    ap.add_argument("--shift", nargs=2, type=float, default=(0.0, 0.0), metavar=("DX_M", "DY_M"))
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--ante7", type=float)
    ap.add_argument("--ante30", type=float)
    a = ap.parse_args()
    out = a.out
    atoms = pd.read_csv(out / "atoms_stats.csv", dtype={"w44": str, "w25": str})
    S = pd.read_csv(out / "samples.csv")
    A, F = L.atom_frame(atoms)
    med = S.groupby("storm")[["ante7_mm", "ante30_mm"]].median().median()
    note = {"name": a.name}
    if a.replay:
        gf = pd.read_csv(out / "rain_gauge_features.csv")
        gf = gf[gf.storm == a.replay].copy()
        gf["x"], gf["y"] = gf.x + a.shift[0], gf.y + a.shift[1]
        gf[list(DUR)] = gf[list(DUR)] * a.scale
        R = L.rain_at(gf, a.replay, A.bx.values, A.by.values)
        note.update(type="replay", storm=a.replay, shift_m=list(a.shift), scale=a.scale)
    else:
        tot, dur = a.block
        w = np.ones(len(A))
        if a.cell:
            cx, cy, rad = a.cell
            az = np.radians(a.azimuth)
            ux, uy, half = np.sin(az), np.cos(az), a.track_km * 500.0
            t = np.clip((A.bx.values - cx) * ux + (A.by.values - cy) * uy, -half, half)
            dist = np.hypot(A.bx.values - (cx + t * ux), A.by.values - (cy + t * uy))
            w = np.clip(1 - dist / rad, 0, 1)
        R = pd.DataFrame({k: tot * min(m, dur) / dur * w for k, m in DUR.items()})
        R["ante7_mm"], R["ante30_mm"] = np.nan, np.nan
        note.update(type="block", total_mm=tot, duration_min=dur, cell=a.cell, azimuth=a.azimuth, track_km=a.track_km,
                    annahmen=["Blockregen: gleichbleibende Intensitaet", "Zelle: lineare Abnahme bis zum Radius"])
    R["ante7_mm"] = a.ante7 if a.ante7 is not None else R.ante7_mm.fillna(med.ante7_mm)
    R["ante30_mm"] = a.ante30 if a.ante30 is not None else R.ante30_mm.fillna(med.ante30_mm)
    m = L.load_model(out / "m1_model.json")
    mu = L.predict(m, pd.concat([R[L.RAIN], F], axis=1), L.RAIN + L.STATIC, A.n_bld)
    beyond = L.beyond_range(out, R)
    G = gpd.read_file(out / "atoms.gpkg")[["atom", "fsa", "w44", "w25", "geometry"]].merge(
        pd.DataFrame({"atom": A.atom, "n_bld": A.n_bld, "expected_extra_reports": mu, "p_hit": L.p_hit(out, mu),
                      "per_1000_bld": mu / A.n_bld * 1000, "beyond_observed": beyond.values, **{k: R[k].values for k in L.RAIN}}), on="atom")
    d = out / "synthetic"
    d.mkdir(exist_ok=True)
    G.to_file(d / f"{a.name}.gpkg", driver="GPKG")
    note.update(sum_expected_extra_reports=round(float(mu.sum()), 1), share_buildings_beyond_observed=round(float(A.n_bld[beyond.values].sum() / A.n_bld.sum()), 3),
                vorregen_mm={"ante7": round(float(R.ante7_mm.median()), 1), "ante30": round(float(R.ante30_mm.median()), 1)},
                regen_max={k: round(float(R[k].max()), 1) for k in DUR},
                hinweis="Wo beyond_observed wahr ist, liegt der Regen ueber dem groessten Trainingswert: das Modell extrapoliert nicht und antwortet wie beim groessten beobachteten Sturm (08.07.2013)." if beyond.any() else "Regen innerhalb des Trainingsbereichs.")
    json.dump(note, open(d / f"{a.name}.json", "w"), indent=1)
    fig, ax = plt.subplots(1, 2, figsize=(15, 6))
    G.plot(column="pk60_mm", ax=ax[0], cmap="Blues", legend=True, legend_kwds={"shrink": 0.6}, linewidth=0)
    ax[0].set_title("Rain input: peak 60 min (mm)")
    G.plot(column="per_1000_bld", ax=ax[1], cmap="YlOrRd", legend=True, legend_kwds={"shrink": 0.6}, linewidth=0)
    ax[1].set_title("M1: expected extra sewer-backup reports per 1,000 buildings")
    for x in ax:
        x.set_axis_off()
    fig.suptitle(f"M1 synthetic rain '{a.name}': {note['sum_expected_extra_reports']} expected extra reports citywide. " +
                 ("Rain beyond the observed range for %.0f %% of buildings: response capped at the largest observed storm." % (100 * note["share_buildings_beyond_observed"]) if beyond.any() else ""), fontsize=10)
    fig.tight_layout()
    fig.savefig(d / f"{a.name}.png", dpi=120)
    print(json.dumps(note, indent=1))


if __name__ == "__main__":
    main()
