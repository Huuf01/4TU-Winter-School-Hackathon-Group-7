"""M1 Schritt 4: Modell trainieren, pruefen (Philipp 09.12.2026: alle drei Pruefungen), mit Basislinien vergleichen.

Pruefungen: a) je ein Sturm ausgelassen (14x), b) Rueckrechnung 2024 (ohne beide 2024-Stuerme trainiert),
c) je ein Ward (25er-System) ausgelassen. Basislinien: "nur fruehere Treffer", "nur Regen", dazu "nur Groesse".
Endmodell: alle 14 Stuerme. Aufruf: python model.py <raw> <out>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import roc_auc_score

sys.path.insert(0, str(Path(__file__).parent))
import m1lib as L

HIT_SENS = (2.0, 3.0, 5.0)  # 3 = Philipps Schwelle; 2 und 5 nur als Empfindlichkeit (im ersten Bericht an Philipp angekuendigt)


def auc(y, s):
    y = np.asarray(y)
    return float(roc_auc_score(y, s)) if 0 < y.sum() < len(y) else np.nan


def past_tables(S: pd.DataFrame, atoms: pd.DataFrame):
    """Mehrmeldungen je Teilflaeche und Sturm: Rate der Einheit x Gebaeude der Teilflaeche (gleichmaessig je Gebaeude verteilt)."""
    E = pd.DataFrame(0.0, index=atoms.atom, columns=sorted(S.storm.unique()))
    for st, g in S.groupby("storm"):
        col = "w44" if g.per.iloc[0] == "A" else "w25"
        r = atoms[["atom", "fsa", col, "n_bld"]].merge(g[["fsa", "ward", "y", "n_bld"]], left_on=["fsa", col], right_on=["fsa", "ward"], how="left", suffixes=("", "_u"))
        E[st] = (r.y / r.n_bld_u * r.n_bld).fillna(0).values
    return E


def past_scores(S, atoms, E, exclude):
    """Basislinie 'nur fruehere Treffer' fuer jede Zeile von S, ohne die Stuerme in exclude(storm)."""
    fsa_hit = S.groupby(["storm", "fsa"]).excess.sum().unstack("storm").fillna(0) >= L.HIT  # Wiederholungskarte auf FSA-Ebene (wie fsa_repeat_hits.csv)
    a_unit = {"A": atoms.fsa + "_A" + atoms.w44, "B": atoms.fsa + "_B" + atoms.w25}
    p_fsa, p_unit = np.zeros(len(S)), np.zeros(len(S))
    for st, idx in S.groupby("storm").groups.items():
        others = [c for c in E.columns if c not in exclude(st)]
        g = S.loc[idx]
        p_fsa[S.index.get_indexer(idx)] = fsa_hit[others].sum(axis=1).reindex(g.fsa).values
        e = pd.Series(E[others].sum(axis=1).values, index=a_unit[g.per.iloc[0]].values).groupby(level=0).sum()
        p_unit[S.index.get_indexer(idx)] = e.reindex(g.unit).fillna(0).values / max(len(others), 1)
    return p_fsa, p_unit


def hist_rate(S, atoms, E, exclude):
    """Merkmal 'Vorgeschichte': mittlere Mehrmeldungen je Gebaeude und Sturm in den uebrigen Stuermen (ohne exclude(storm))."""
    a_unit = {"A": atoms.fsa + "_A" + atoms.w44, "B": atoms.fsa + "_B" + atoms.w25}
    out = np.zeros(len(S))
    for st, idx in S.groupby("storm").groups.items():
        others = [c for c in E.columns if c not in exclude(st)]
        g = S.loc[idx]
        e = pd.Series(E[others].sum(axis=1).values, index=a_unit[g.per.iloc[0]].values).groupby(level=0).sum()
        out[S.index.get_indexer(idx)] = e.reindex(g.unit).fillna(0).values / g.n_bld.values / max(len(others), 1)
    return out


def report(S, cols, title):
    rows = []
    for c in cols:
        r = {"score": c}
        for h in HIT_SENS:
            r[f"AUC_gesamt_h{h:g}"] = auc(S.excess >= h, S[c])
        per = S.groupby("storm").apply(lambda g: pd.Series({"auc": auc(g.hit, g[c]), "rho": spearmanr(g.excess, g[c]).statistic}), include_groups=False)
        r["AUC_je_Sturm_Mittel"] = per.auc.mean()
        r["AUC_je_Sturm_min"] = per.auc.min()
        r["Spearman_je_Sturm_Mittel"] = per.rho.mean()
        top = S.groupby("storm").apply(lambda g: g.sort_values(c, ascending=False).head(max(1, len(g) // 10)).y.sum() / max(g.y.sum(), 1e-9), include_groups=False)
        r["Anteil_Mehrmeldungen_in_Top10pct"] = top.mean()
        rows.append(r)
    t = pd.DataFrame(rows).set_index("score").round(3)
    print(f"\n=== {title} (n = {len(S)}, Treffer = {int(S.hit.sum())}) ===\n{t.to_string()}", flush=True)
    return t


def main(raw: Path, out: Path):
    atoms, storms, gf, d, ev = L.load(out, raw)
    S = L.build_samples(atoms, storms, gf, d, ev)
    S.to_csv(out / "samples.csv", index=False)
    ALL, RAIN = L.RAIN + L.STATIC, L.RAIN
    print(S.groupby("storm").agg(per=("per", "first"), einheiten=("unit", "size"), meldungen=("n", "sum"), erwartet=("expected", "sum"),
                                 mehr=("y", "sum"), treffer=("hit", "sum"), pk60_med=("pk60_mm", "median"), pk60_max=("pk60_mm", "max"),
                                 sum24_med=("pk24h_mm", "median"), ante30=("ante30_mm", "median")).round(1).to_string(), flush=True)
    E = past_tables(S, atoms)
    res = {}

    # a) je ein Sturm ausgelassen
    S["m1"], S["rain_only"], S["m1_hist"] = np.nan, np.nan, np.nan
    HALL = ALL + ["hist_rate"]  # Variante: M1 plus Vorgeschichte der Einheit (nie mit dem eigenen und nie mit dem ausgelassenen Sturm)
    for st in S.storm.unique():
        tr, te = S[S.storm != st].copy(), S[S.storm == st].copy()
        S.loc[te.index, "m1"] = L.predict(L.fit(tr, ALL), te, ALL, te.n_bld)
        S.loc[te.index, "rain_only"] = L.predict(L.fit(tr, RAIN), te, RAIN, te.n_bld)
        tr["hist_rate"] = hist_rate(tr, atoms, E, lambda s_: [s_, st])
        te["hist_rate"] = hist_rate(te, atoms, E, lambda s_: [st])
        S.loc[te.index, "m1_hist"] = L.predict(L.fit(tr, HALL), te, HALL, te.n_bld)
    S["past_fsa"], S["past_unit"] = past_scores(S, atoms, E, lambda st: [st])
    S["size_only"] = S.n_bld
    res["a_sturm_ausgelassen"] = report(S, ["m1", "m1_hist", "past_unit", "past_fsa", "rain_only", "size_only"], "a) je ein Sturm ausgelassen")
    per = S.groupby("storm").apply(lambda g: pd.Series({
        "treffer": g.hit.sum(), "AUC_m1": auc(g.hit, g.m1), "AUC_m1_hist": auc(g.hit, g.m1_hist), "mehr_m1_hist": g.m1_hist.sum(), "AUC_past_unit": auc(g.hit, g.past_unit), "AUC_past_fsa": auc(g.hit, g.past_fsa),
        "AUC_rain": auc(g.hit, g.rain_only), "AUC_size": auc(g.hit, g.size_only), "mehr_beob": g.y.sum(), "mehr_m1": g.m1.sum(), "mehr_rain": g.rain_only.sum()}),
        include_groups=False).round(2)
    print(per.to_string(), flush=True)
    per.to_csv(out / "test_a_je_sturm.csv")
    oof = S[["storm", "unit", "fsa", "ward", "per", "n_bld", "n", "expected", "excess", "y", "hit", "m1", "m1_hist", "rain_only", "past_unit", "past_fsa"]].copy()

    # b) Rueckrechnung 2024
    is24 = S.storm.str.startswith("2024")
    Sb = S[is24].copy()
    Sb["m1"] = L.predict(L.fit(S[~is24], ALL), Sb, ALL, Sb.n_bld)
    Sb["rain_only"] = L.predict(L.fit(S[~is24], RAIN), Sb, RAIN, Sb.n_bld)
    x24 = [c for c in E.columns if c.startswith("2024")]
    trb = S[~is24].copy()
    trb["hist_rate"] = hist_rate(trb, atoms, E, lambda s_: [s_] + x24)
    Sb["hist_rate"] = hist_rate(Sb, atoms, E, lambda s_: x24)
    Sb["m1_hist"] = L.predict(L.fit(trb, HALL), Sb, HALL, Sb.n_bld)
    pf, pu = past_scores(S, atoms, E, lambda st: [c for c in E.columns if c.startswith("2024")])
    Sb["past_fsa"], Sb["past_unit"] = pf[is24.values], pu[is24.values]
    res["b_rueckrechnung_2024"] = report(Sb, ["m1", "m1_hist", "past_unit", "past_fsa", "rain_only", "size_only"], "b) Rueckrechnung 2024")
    print(Sb.groupby("storm").apply(lambda g: pd.Series({"treffer": g.hit.sum(), "AUC_m1": auc(g.hit, g.m1), "AUC_m1_hist": auc(g.hit, g.m1_hist), "AUC_past_unit": auc(g.hit, g.past_unit),
          "AUC_rain": auc(g.hit, g.rain_only), "mehr_beob": g.y.sum(), "mehr_m1": g.m1.sum()}), include_groups=False).round(2).to_string(), flush=True)
    Sb[["storm", "unit", "n_bld", "excess", "y", "hit", "m1", "m1_hist", "rain_only", "past_unit", "past_fsa"]].to_csv(out / "test_b_2024.csv", index=False)

    # c) je ein Ward (25er) ausgelassen: Einheit gehoert zum Ward mit den meisten ihrer Gebaeude
    grp = {}
    for per_, col in (("A", "w44"), ("B", "w25")):
        g = atoms.assign(g25=atoms.w25).groupby(["fsa", col, "g25"]).n_bld.sum().reset_index().sort_values("n_bld").drop_duplicates(["fsa", col], keep="last")
        grp.update(dict(zip(g.fsa + "_" + per_ + g[col], g.g25)))
    S["grp"] = S.unit.map(grp)
    Sc = S.copy()
    Sc["m1"], Sc["rain_only"] = np.nan, np.nan
    for w in sorted(S.grp.unique()):
        tr, te = S[S.grp != w], S[S.grp == w]
        Sc.loc[te.index, "m1"] = L.predict(L.fit(tr, ALL), te, ALL, te.n_bld)
        Sc.loc[te.index, "rain_only"] = L.predict(L.fit(tr, RAIN), te, RAIN, te.n_bld)
    res["c_ward_ausgelassen"] = report(Sc, ["m1", "rain_only", "size_only"], "c) je ein Ward ausgelassen (fruehere Treffer hier nicht definiert)")
    Sc[["storm", "unit", "grp", "n_bld", "excess", "hit", "m1", "rain_only"]].to_csv(out / "test_c_ward.csv", index=False)

    # Endmodell: alle 14 Stuerme
    m = L.fit(S, ALL)
    m.save_model(out / "m1_model.json")
    open(out / "m1_model_log_rate.txt", "w").write(m.attr("log_rate"))
    Sh = S.copy()
    Sh["hist_rate"] = hist_rate(Sh, atoms, E, lambda s_: [s_])
    mh = L.fit(Sh, HALL)
    mh.save_model(out / "m1_hist_model.json")
    open(out / "m1_hist_model_log_rate.txt", "w").write(mh.attr("log_rate"))
    E.to_csv(out / "atoms_observed_excess.csv")
    gh = pd.Series(mh.get_score(importance_type="total_gain")).sort_values(ascending=False)
    print("\nVariante mit Vorgeschichte, Merkmalsgewicht (Top 8):\n" + (gh / gh.sum()).round(4).head(8).to_string(), flush=True)
    gain = pd.Series(m.get_score(importance_type="total_gain")).sort_values(ascending=False)
    gain = (gain / gain.sum()).round(4)
    print("\nMerkmalsgewicht (Anteil am Gesamtgewinn):\n" + gain.to_string(), flush=True)
    gain.to_csv(out / "importance.csv", header=["share_total_gain"])
    # Trefferwahrscheinlichkeit: monotone Kalibrierung der erwarteten Mehrmeldungen an den Vorhersagen aus Pruefung a)
    iso = IsotonicRegression(y_min=0, y_max=1, out_of_bounds="clip").fit(oof.m1, oof.hit)
    isoh = IsotonicRegression(y_min=0, y_max=1, out_of_bounds="clip").fit(oof.m1_hist, oof.hit)
    grid = np.r_[0, np.geomspace(0.01, max(oof.m1.max(), 100), 200)]
    pd.DataFrame({"expected_extra": grid, "p_hit": iso.predict(grid), "p_hit_hist": isoh.predict(grid)}).to_csv(out / "hit_calibration.csv", index=False)
    oof["p_hit"] = iso.predict(oof.m1)
    oof.to_csv(out / "test_a_oof.csv", index=False)
    cal = oof.groupby(pd.cut(oof.p_hit, [0, .05, .1, .2, .4, .6, .8, 1.0], include_lowest=True), observed=True).agg(n=("hit", "size"), p_mittel=("p_hit", "mean"), beobachtet=("hit", "mean")).round(3)
    print("\nKalibrierung (an denselben Daten angepasst, nur Plausibilitaet):\n" + cal.to_string(), flush=True)
    rng = S[L.RAIN].agg(["min", "max"]).round(2)
    rng.to_csv(out / "rain_training_range.csv")
    print("\nRegenbereich im Training:\n" + rng.to_string(), flush=True)
    json.dump({k: v.reset_index().to_dict(orient="records") for k, v in res.items()}, open(out / "metrics.json", "w"), indent=1)
    print("FERTIG model", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
