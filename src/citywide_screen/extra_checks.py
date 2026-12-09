"""M1 Zusatzpruefungen (Philipp 09.12.2026: offene Fragen selbst entscheiden).

1) Strenge Rueckrechnung 2024: Training nur mit Stuermen vor 2024 (ohne 02.09.2026).
2) Abstimmung ueber Kaurs Einstellungen hinaus: mehr Baeume / andere Lernrate, je ein Sturm ausgelassen.
Aufruf: python extra_checks.py <out>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

sys.path.insert(0, str(Path(__file__).parent))
import m1lib as L


def auc(y, s):
    y = np.asarray(y)
    return float(roc_auc_score(y, s)) if 0 < y.sum() < len(y) else np.nan


def main(out: Path):
    S = pd.read_csv(out / "samples.csv")
    ALL, RAIN = L.RAIN + L.STATIC, L.RAIN
    res = {}
    # 1) strenge Rueckrechnung
    tr, te = S[S.storm < "2024"], S[S.storm.str.startswith("2024")].copy()
    te["m1"] = L.predict(L.fit(tr, ALL), te, ALL, te.n_bld)
    te["rain_only"] = L.predict(L.fit(tr, RAIN), te, RAIN, te.n_bld)
    past = tr.groupby(["per", "unit"]).y.mean()
    te["past_unit_B"] = te.unit.map(tr[tr.per == "B"].groupby("unit").y.mean()).fillna(0)  # nur Stuerme 2018/2019 im selben Ward-System
    r = {"n_train_storms": int(tr.storm.nunique()), "n": len(te), "hits": int(te.hit.sum())}
    for c in ("m1", "rain_only", "past_unit_B"):
        r[f"AUC_gesamt_{c}"] = round(auc(te.hit, te[c]), 3)
        r[f"AUC_je_Sturm_{c}"] = {st: round(auc(g.hit, g[c]), 3) for st, g in te.groupby("storm")}
    r["mehr_beob"] = te.groupby("storm").y.sum().round(0).to_dict()
    r["mehr_m1"] = te.groupby("storm").m1.sum().round(0).to_dict()
    res["strenge_rueckrechnung_2024"] = r
    print(json.dumps(r, indent=1), flush=True)
    # 2) Abstimmung
    rows = []
    for rounds, eta, mds in [(100, 0.05, None), (300, 0.05, None), (600, 0.05, None), (300, 0.1, None), (100, 0.3, None), (100, 0.05, 2.0), (300, 0.05, 2.0)]:
        p = dict(L.PARAMS, eta=eta)
        if mds:
            p["max_delta_step"] = mds
        pred = pd.Series(np.nan, index=S.index)
        for st in S.storm.unique():
            m = L.fit(S[S.storm != st], ALL, rounds=rounds, params=p)
            pred[S.storm == st] = L.predict(m, S[S.storm == st], ALL, S[S.storm == st].n_bld)
        per = S.assign(p=pred).groupby("storm").apply(lambda g: pd.Series({"auc": auc(g.hit, g.p), "obs": g.y.sum(), "pred": g.p.sum()}), include_groups=False)
        ins = L.predict(L.fit(S, ALL, rounds=rounds, params=p), S, ALL, S.n_bld)
        rows.append({"rounds": rounds, "eta": eta, "max_delta_step": mds or 0.7, "AUC_gesamt": round(auc(S.hit, pred), 3), "AUC_je_Sturm": round(per.auc.mean(), 3),
                     "AUC_min": round(per.auc.min(), 3), "log_fehler_summe": round(float(np.abs(np.log(per.pred / per.obs)).mean()), 3),
                     "pred_2013_ausgelassen": round(float(per.pred["2013-07-07"]), 0), "pred_2013_im_training": round(float(ins[S.storm == "2013-07-07"].sum()), 0)})
        print(rows[-1], flush=True)
    res["abstimmung"] = rows
    json.dump(res, open(out / "extra_checks.json", "w"), indent=1)
    print("FERTIG extra_checks", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
