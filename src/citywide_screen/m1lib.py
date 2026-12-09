"""M1 Bibliothek: Tabellen bauen, Merkmale, Modell. Von model.py, synthetic.py und areas.py benutzt.

Lerneinheit: Postleitbereich (FSA) x Ward. 311-Meldungen 2010-2017 tragen 44er-Wards, ab 2018 25er-Wards
(Rueckmeldung m1-modell) -> Periode A = FSA x w44, Periode B = FSA x w25. Alles aus Summen der Teilflaechen (units.py).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb

TYPES = ["Sewer Service Line-Blocked", "Sewer main-Backup"]  # Kellerrueckstau in 311 (DATEN.md §8)
HIT = 3.0  # "getroffen" = mind. 3 Meldungen ueber Normalrate. Philipp 09.12.2026: "ok" (Schwelle bleibt)
MIN_BLD = 200  # Einheit zaehlt ab 200 Gebaeuden. VORSCHLAG: darunter liegen Splitterflaechen aus nicht deckungsgleichen Grenzen (FSA StatCan 2021 gegen Wards); Verlust 0,8 % der Meldungen (eigene Zaehlung 09.12.2026)
IDW_POWER = 2.0  # Kaur 2025 nennt IDW ohne Exponent (S. 7); 2 = Voreinstellung von ArcGIS IDW. VORSCHLAG
SUMMER = (5, 10)  # Normalrate aus Mai-Oktober (wie die Ereignisliste, DATEN.md §8)
RAIN = ["pk5_mm", "pk15_mm", "pk60_mm", "pk120_mm", "pk24h_mm", "ante7_mm", "ante30_mm"]
STATIC = ["elev_m", "slope_deg", "curv", "concave_share", "twi", "spi_log", "sink_share", "fill_depth_m",
          "b_elev_m", "b_twi", "b_sink_share", "b_fill_depth_m",
          "imperv_share", "tree_share", "grass_share", "bld_cover", "bld_per_ha", "bld_height_m", "bld_fp_m2",
          "sewer_m_per_ha", "comb_share", "storm_share", "san_share", "sewer_diam_mm", "sewer_year", "sewer_m_per_bld"]
# XGBoost-Einstellungen aus Kaur 2025, Tabelle 4 (S. 12): 100 Baeume, Tiefe 6, Lernrate 0,05, gamma 0,
# colsample_bytree 0,75, subsample 0,5. Abweichung: Zielfunktion Poisson (Zaehlwert je Einheit) statt Klassifikation.
PARAMS = dict(objective="count:poisson", max_depth=6, eta=0.05, gamma=0, colsample_bytree=0.75, subsample=0.5,
              tree_method="hist", seed=1, nthread=8)
ROUNDS = 100


def intensive(s: pd.DataFrame) -> pd.DataFrame:
    """Anteile und Mittel aus den Summen einer Einheit (Zeile = Einheit oder Teilflaeche)."""
    f = pd.DataFrame(index=s.index)
    c = s.cells10.replace(0, np.nan)
    f["elev_m"] = s.sum_dem / c
    f["slope_deg"] = s.sum_slope_deg / c
    f["curv"] = s.sum_curv / c
    f["concave_share"] = s.cells_concave / c
    f["twi"] = s.sum_twi / c
    f["spi_log"] = s.sum_spi_log / c
    f["sink_share"] = s.cells_sink / c
    f["fill_depth_m"] = s.sum_fill_depth / c
    nb = s.n_bld.replace(0, np.nan)
    f["b_elev_m"] = s.b_dem / nb
    f["b_twi"] = s.b_twi / nb
    f["b_sink_share"] = s.b_sink / nb
    f["b_fill_depth_m"] = s.b_fill_depth / nb
    lc = (s.lc_tree + s.lc_grass + s.lc_bare + s.lc_water + s.lc_building + s.lc_road + s.lc_other + s.lc_shrub).replace(0, np.nan)
    f["imperv_share"] = (s.lc_building + s.lc_road + s.lc_other) / lc
    f["tree_share"] = s.lc_tree / lc
    f["grass_share"] = (s.lc_grass + s.lc_shrub) / lc
    ha = (s.area_m2 / 1e4).replace(0, np.nan)
    f["bld_cover"] = s.bld_fp / s.area_m2.replace(0, np.nan)
    f["bld_per_ha"] = s.n_bld / ha
    f["bld_height_m"] = s.bld_h / nb
    f["bld_fp_m2"] = s.bld_fp / nb
    L = s.sew_len.replace(0, np.nan)
    f["sewer_m_per_ha"] = s.sew_len / ha
    f["comb_share"] = s.sew_len_comb / L
    f["storm_share"] = s.sew_len_storm / L
    f["san_share"] = s.sew_len_san / L
    f["sewer_diam_mm"] = s.sew_lend / s.sew_len_d.replace(0, np.nan)
    f["sewer_year"] = s.sew_leny / s.sew_len_y.replace(0, np.nan)
    f["sewer_m_per_bld"] = s.sew_len / nb
    return f


def idw(gx, gy, gv, px, py, power=IDW_POWER):
    d = np.hypot(px[:, None] - gx[None, :], py[:, None] - gy[None, :])
    w = 1.0 / np.maximum(d, 1.0) ** power
    return (w * gv[None, :]).sum(1) / w.sum(1)


def rain_at(gf: pd.DataFrame, storm: str, px, py) -> pd.DataFrame:
    """IDW der Messermerkmale eines Sturms auf Punkte (Kaur S. 7: IDW)."""
    g = gf[(gf.storm == storm) & gf.valid & gf.x.notna()]
    out = {}
    for k in RAIN:
        v = g[g[k].notna()]
        out[k] = idw(v.x.values, v.y.values, v[k].values, px, py) if len(v) >= 3 else np.full(len(px), np.nan)
    return pd.DataFrame(out)


def load(out: Path, raw: Path):
    atoms = pd.read_csv(out / "atoms_stats.csv", dtype={"w44": str, "w25": str})
    storms = pd.read_csv(out / "storms.csv", parse_dates=["min", "max", "storm_day"])
    gf = pd.read_csv(out / "rain_gauge_features.csv")
    d = pd.read_csv(raw / "mac/water311.csv", parse_dates=["t"])
    d = d[d.type.isin(TYPES) & (d.fsa != "Intersection")].copy()
    d["wn"] = d.ward.str.extract(r"\((\d+)\)")[0]
    d["day"] = d.t.dt.floor("D")
    ev = pd.read_csv(raw / "mac/events_sewerbackup.csv", parse_dates=["min", "max"])
    return atoms, storms, gf, d, ev


def unit_table(atoms: pd.DataFrame, col: str) -> pd.DataFrame:
    """Einheiten einer Periode (col = w44 oder w25) als Summen der Teilflaechen."""
    num = [c for c in atoms.columns if c not in ("atom", "fsa", "w44", "w25", "bx", "by")]
    u = atoms.groupby(["fsa", col])[num].sum().reset_index().rename(columns={col: "ward"})
    u["unit"] = u.fsa + "_" + ("A" if col == "w44" else "B") + u.ward
    return u[u.n_bld >= MIN_BLD].reset_index(drop=True)


def baseline_rates(d: pd.DataFrame, ev: pd.DataFrame) -> pd.DataFrame:
    """Normale Tagesrate je (Periode, FSA, Ward): Mai-Oktober, ohne die Tage aller 40 Ereignisse der Ereignisliste."""
    evdays = set()
    for _, e in ev.iterrows():
        evdays.update(pd.date_range(e["min"], e["max"], freq="D"))
    out = []
    for per, lo, hi in (("A", "2010-01-01", "2017-12-31"), ("B", "2018-01-01", d.day.max().strftime("%Y-%m-%d"))):
        days = pd.date_range(lo, hi, freq="D")
        days = days[days.month.isin(range(SUMMER[0], SUMMER[1] + 1)) & ~days.isin(list(evdays))]
        x = d[d.day.isin(days)]
        r = (x.groupby(["fsa", "wn"]).size() / len(days)).rename("rate_day").reset_index()
        r["per"] = per
        out.append(r)
    return pd.concat(out, ignore_index=True)


def build_samples(atoms, storms, gf, d, ev) -> pd.DataFrame:
    """Eine Zeile je Einheit und Sturm: Ziel (Mehrmeldungen), Regen, statische Merkmale."""
    base = baseline_rates(d, ev)
    rows = []
    for _, s in storms.iterrows():
        per, col = ("A", "w44") if s["min"].year <= 2017 else ("B", "w25")
        u = unit_table(atoms, col)
        f = intensive(u)
        days = int(s["count"])
        x = d[(d.day >= s["min"]) & (d.day <= s["max"])]
        n = x.groupby(["fsa", "wn"]).size().rename("n").reset_index()
        t = u[["unit", "fsa", "ward", "n_bld", "area_m2"]].merge(n, left_on=["fsa", "ward"], right_on=["fsa", "wn"], how="left")
        t = t.merge(base[base.per == per], left_on=["fsa", "ward"], right_on=["fsa", "wn"], how="left")
        t["n"] = t.n.fillna(0)
        t["expected"] = t.rate_day.fillna(0) * days
        t["excess"] = t.n - t.expected
        # Regen: IDW je Teilflaeche (Gebaeudeschwerpunkt), Einheit = gebaeudegewichtetes Mittel
        a = atoms[atoms.n_bld > 0]
        r = rain_at(gf, s.storm, a.bx.values, a.by.values)
        r["fsa"], r["ward"], r["w"] = a.fsa.values, a[col].values, a.n_bld.values
        ru = r.groupby(["fsa", "ward"]).apply(lambda g: pd.Series({k: np.average(g[k], weights=g.w) for k in RAIN}), include_groups=False).reset_index()
        t = t.merge(ru, on=["fsa", "ward"], how="left")
        t = pd.concat([t[["unit", "fsa", "ward", "n_bld", "area_m2", "n", "expected", "excess", "rate_day"] + RAIN], f.reset_index(drop=True)], axis=1)
        t.insert(0, "storm", s.storm)
        t.insert(1, "per", per)
        rows.append(t)
    S = pd.concat(rows, ignore_index=True)
    S["y"] = S.excess.clip(lower=0)  # Poisson braucht >= 0; negative Abweichung von der Normalrate = 0 Mehrmeldungen
    S["hit"] = (S.excess >= HIT).astype(int)
    return S


def fit(S: pd.DataFrame, feats: list, rounds: int = ROUNDS, params: dict | None = None):
    # Achsenabschnitt = mittlere Rate der Trainingsdaten (Mehrmeldungen je Gebaeude). Ohne ihn erreicht XGBoost-Poisson die
    # Groessenordnung nicht (Schrittbegrenzung max_delta_step 0,7 je Baum, erster Lauf 09.12.2026: 36.000 statt 300 Meldungen).
    c = float(np.log(S.y.sum() / S.n_bld.sum()))
    dm = xgb.DMatrix(S[feats], label=S.y, base_margin=np.log(S.n_bld) + c)
    m = xgb.train(params or PARAMS, dm, rounds)
    m.set_attr(log_rate=repr(c))
    return m


def predict(m, X: pd.DataFrame, feats: list, n_bld) -> np.ndarray:
    """Erwartete Mehrmeldungen = Gebaeude x exp(Modell)."""
    return m.predict(xgb.DMatrix(X[feats], base_margin=np.log(np.asarray(n_bld, dtype=float)) + float(m.attr("log_rate"))))


def load_model(path: Path):
    m = xgb.Booster()
    m.load_model(path)
    if m.attr("log_rate") is None:
        m.set_attr(log_rate=open(str(path).replace(".json", "_log_rate.txt")).read())
    return m


def atom_frame(atoms: pd.DataFrame):
    """Teilflaechen mit Gebaeuden und ihre statischen Merkmale (feinste gemeinsame Einheit fuer die Vorhersage)."""
    A = atoms[atoms.n_bld > 0].reset_index(drop=True)
    return A, intensive(A).reset_index(drop=True)


def p_hit(out: Path, mu):
    """Trefferwahrscheinlichkeit (mind. HIT Mehrmeldungen) aus den erwarteten Mehrmeldungen, kalibriert an Pruefung a)."""
    c = pd.read_csv(out / "hit_calibration.csv")
    return np.interp(mu, c.expected_extra, c.p_hit)


def beyond_range(out: Path, R: pd.DataFrame) -> pd.Series:
    """True, wo ein Regenmerkmal ueber dem groessten Wert im Training liegt (Baummodelle extrapolieren nicht)."""
    rng = pd.read_csv(out / "rain_training_range.csv", index_col=0)
    return (R[RAIN] > rng.loc["max", RAIN] * 1.0001).any(axis=1)
