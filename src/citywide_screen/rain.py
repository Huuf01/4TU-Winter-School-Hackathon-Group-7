"""M1 Schritt 3: Regenmerkmale je Sturm und Regenmesser (Messernetz der Stadt Toronto).

Quellen: historic-rain-gauge-locations-and-precipitation (XLSX 2010-2014), rain-gauge-locations-and-precipitation
(CSV 2017, 2018, 2019, 2024, 2026, 5-Minuten-Werte in mm laut Readme), Messersummen 08.07.2013 (Kontrolle).
Kaur 2025: Niederschlag als Messersumme, IDW-interpoliert (S. 7). Hier zusaetzlich Spitzenintensitaeten und Vorregen,
damit ein synthetischer Regen (Intensitaet, Dauer, Summe) das Modell treiben kann.

Aufruf: python rain.py <raw> <out>   Ausgabe: storms.csv, rain_gauge_features.csv
"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import xlsx_min as X

CRS = "EPSG:2952"
SUMMER = (5, 10)  # Mai-Oktober: Regel der Ereignisliste (DATEN.md §8 "Sommer", season_may_oct.csv); Philipp 09.12.2026: Schwellen bleiben ("ok")
MIN_REPORTS = 120  # Meldungen im Ereignis, Regel der Ereignisliste (DATEN.md §8), von Philipp bestaetigt
PAD_H = 12  # Stunden vor und nach dem Sturmtag. VORSCHLAG: Zeitzone der Zeitstempel ist im Readme nicht angegeben (max. 5 h Versatz), Gewitter um Mitternacht
ANTE_DAYS = (7, 30)  # Vorregen. 30 Tage: wie die Trocken-Nass-Probe der Hauptsession (DATEN.md §8). 7 Tage: VORSCHLAG, keine Quelle
MAX_PK5 = 30.0  # mm in 5 min. VORSCHLAG: das Doppelte des hoechsten 5-Minuten-Werts der uebrigen Stuerme (18,4 mm, 02.09.2026, eigene Auswertung); Anlass: 299 mm in 5 min an einem Messer am 27.06.2010. Messer mit hoeherem Wert gilt fuer den Sturm nicht
TIP_MM = 0.20  # mm je Kippung, aus dem Spaltenkopf "Count (0.20mm)" der Blaetter ohne mm-Spalte (RAINDATA 2010.xlsx)
DEAD_RATIO, DEAD_K, DEAD_MIN_MM = 0.2, 5, 10.0  # "toter Messer": 24-h-Summe unter 20 % des Medians der 5 naechsten gueltigen Messer, wenn dieser Median ueber 10 mm liegt. VORSCHLAG, keine Quelle; Anlass: Brown 27.06.2010 mit 1,5 mm bei 48-68 mm ringsum
MAX_NAN_SHARE = 0.10  # Messer gilt, wenn hoechstens 10 % der 5-Minuten-Werte im Fenster fehlen. VORSCHLAG, keine Quelle


def storms(raw: Path) -> pd.DataFrame:
    e = pd.read_csv(raw / "mac/events_sewerbackup.csv", parse_dates=["min", "max"])
    e = e[e["min"].dt.month.between(*SUMMER) & (e.n >= MIN_REPORTS)].sort_values("min").reset_index(drop=True)
    e["storm"] = e["min"].dt.strftime("%Y-%m-%d")
    return e[["storm", "min", "max", "count", "n"]]


def historic(raw: Path, year: int) -> pd.DataFrame:
    p = raw / f"historic-rain-gauge-locations-and-precipitation/x/RAINDATA/RAINDATA {year}.xlsx"
    sh = X.sheets(p)
    meta = list(X.rows(p, sh["ALL RAIN"]))
    hdr = meta[0]
    ix = {h: i for i, h in enumerate(hdr)}
    by_name = {}
    for r in meta[1:]:
        r = r + [None] * (len(hdr) - len(r))
        rid = str(r[ix["Rain ID_Cole Eng."]]).strip().replace("-", "_")
        for k in ("Station Name_Cole Eng.", "Station Name_City"):
            if r[ix[k]]:
                by_name[re.sub(r"[^a-z0-9]", "", str(r[ix[k]]).lower())] = rid
    out = []
    fmt = {}
    for pos, (name, sp) in enumerate(sh.items()):
        if name == "ALL RAIN":
            continue
        rows = list(X.rows(p, sp))
        head = " ".join(str(c) for c in rows[0] if c)
        m = re.search(r"RG-\d+", head)
        rid = m.group().replace("-", "_") if m else by_name.get(re.sub(r"[^a-z0-9]", "", name.lower()))
        if rid is None and pos - 1 < len(meta) - 1:  # Blattreihenfolge = Reihenfolge in ALL RAIN
            rid = str(meta[pos][ix["Rain ID_Cole Eng."]]).strip().replace("-", "_")
        # Blattformate (Befund 09.12.2026, v. a. 2010): "Date/Time | Count | mm", "Date | Time | Accumulative Count | mm",
        # "Date | Time | Count (0.20mm)" (nur Kippzahl, 0,20 mm je Kippung laut Spaltenkopf), ab 2011 "Date / Time | Rain Depth (mm)".
        h = [str(c).strip().lower() if c is not None else "" for c in rows[1]]
        c_time = next((i for i, c in enumerate(h) if c.startswith("time")), None)
        c_mm = next((i for i, c in enumerate(h) if c in ("mm", "rain depth (mm)")), None)
        first = 2 if c_time is not None else 1
        factor = 1.0
        if c_mm is None:
            c_mm = first
            factor = TIP_MM if "0.2" in " ".join(h) else np.nan
        fmt[(c_time is not None, "mm" if factor == 1.0 else "tips")] = fmt.get((c_time is not None, "mm" if factor == 1.0 else "tips"), 0) + 1
        d = []
        for r in rows[2:]:
            if not r or not isinstance(r[0], float) or len(r) <= c_mm or not isinstance(r[c_mm], float):
                continue
            tt = r[0] + (r[c_time] if c_time is not None and len(r) > c_time and isinstance(r[c_time], float) else 0.0)
            d.append((tt, r[c_mm] * factor))
        if not d or np.isnan(factor):
            print("   Blatt ohne lesbare Werte:", year, name, rows[1], flush=True)
            continue
        a = np.array(d)
        t = pd.Timestamp("1899-12-30") + pd.to_timedelta(np.round(a[:, 0] * 86400), unit="s")
        out.append(pd.DataFrame({"gauge": rid, "t": t, "mm": a[:, 1], "sheet": name}))
    print("   Blattformate (Zeit getrennt, Einheit):", fmt, flush=True)
    return pd.concat(out, ignore_index=True)


def modern(raw: Path, year: int):
    d = pd.read_csv(raw / f"rain-gauge-locations-and-precipitation/precipitation-data-{year}.csv",
                    usecols=["name", "date", "rainfall", "longitude", "latitude"])
    d["t"] = pd.to_datetime(d["date"])
    loc = d.groupby("name")[["longitude", "latitude"]].first()
    return d.rename(columns={"name": "gauge", "rainfall": "mm"})[["gauge", "t", "mm"]], loc


def features(d: pd.DataFrame, s, regular: bool) -> tuple[pd.DataFrame, pd.Timestamp]:
    lo, hi = s["min"] - pd.Timedelta(days=1), s["max"] + pd.Timedelta(days=1)
    w = d[(d.t >= lo) & (d.t < hi)]
    daily = w.groupby([w.t.dt.floor("D"), "gauge"]).mm.sum().groupby(level=0).mean()
    day = daily.idxmax()  # Sturmtag: Tag mit der hoechsten mittleren Messersumme zwischen Vortag der ersten und letztem Meldetag
    a, b = day - pd.Timedelta(hours=PAD_H), day + pd.Timedelta(hours=24 + PAD_H)
    rows = []
    for g, x in d.groupby("gauge"):
        first, last = x.t.min(), x.t.max()
        c = x[(x.t >= a) & (x.t < b)]
        ok = bool(first <= a and last >= b)
        if regular:
            n_exp = (b - a) / pd.Timedelta(minutes=5)
            ok = ok and (c.mm.notna().sum() >= (1 - MAX_NAN_SHARE) * n_exp)
        r5 = c.set_index("t").mm.fillna(0).resample("5min").sum()
        r5 = r5.reindex(pd.date_range(a, b, freq="5min", inclusive="left"), fill_value=0)
        row = {"gauge": g, "valid": ok, "total_mm": r5.sum(), "pk5_mm": r5.max(), "pk15_mm": r5.rolling(3).sum().max(),
               "pk60_mm": r5.rolling(12).sum().max(), "pk120_mm": r5.rolling(24).sum().max(),
               "pk24h_mm": r5.rolling(288).sum().max(), "n_records": len(c)}
        row["valid"] = bool(row["valid"] and row["pk5_mm"] <= MAX_PK5)
        for k in ANTE_DAYS:
            a0 = a - pd.Timedelta(days=k)
            row[f"ante{k}_mm"] = x[(x.t >= a0) & (x.t < a)].mm.sum() if first <= a0 else np.nan
        rows.append(row)
    return pd.DataFrame(rows), day


def main(raw: Path, out: Path):
    t0 = time.time()
    st = storms(raw)
    print(st.to_string(), flush=True)
    loc = {}
    for y in (2026, 2024, 2019, 2018, 2017):
        pass
    res, days = [], {}
    cache = {}
    for y in sorted(st["min"].dt.year.unique()):
        if y <= 2014:
            d = historic(raw, y)
            regular = False
        else:
            d, l = modern(raw, y)
            for g, r in l.iterrows():
                loc.setdefault(g, (r.longitude, r.latitude))
            regular = True
        print(y, len(d), "Zeilen", d.gauge.nunique(), "Messer", f"{time.time() - t0:.0f} s", flush=True)
        for _, s in st[st["min"].dt.year == y].iterrows():
            f, day = features(d, s, regular)
            f.insert(0, "storm", s.storm)
            days[s.storm] = day
            res.append(f)
            v = f[f.valid]
            print(f"  {s.storm}: Sturmtag {day.date()}, Messer gueltig {len(v)}/{len(f)}, Summe Median {v.total_mm.median():.1f} max {v.total_mm.max():.1f}, "
                  f"5 min max {v.pk5_mm.max():.1f}, 60 min max {v.pk60_mm.max():.1f}, Vorregen30 gueltig {v.ante30_mm.notna().sum()}", flush=True)
    f = pd.concat(res, ignore_index=True)
    # Koordinaten: neue Dateien (ab 2017), sonst Messersummen-Datei 08.07.2013 (COLE_ID)
    g13 = gpd.read_file(raw / "rain-gauge-locations-and-water-collected/x/July8,2013_RainData_wgs84.shp").to_crs("EPSG:4326")
    g13["gauge"] = g13.COLE_ID.str.replace("-", "_")
    chk = []
    for _, r in g13.iterrows():
        if r.gauge in loc:
            chk.append(gpd.GeoSeries.from_xy([loc[r.gauge][0], r.geometry.x], [loc[r.gauge][1], r.geometry.y], crs="EPSG:4326").to_crs(CRS))
        loc.setdefault(r.gauge, (r.geometry.x, r.geometry.y))
    dist = np.array([c.iloc[0].distance(c.iloc[1]) for c in chk])
    print("Lagevergleich 2013-Datei gegen neue Dateien: n", len(dist), "Median m", np.median(dist).round(0), "max m", dist.max().round(0),
          "ueber 500 m:", int((dist > 500).sum()), flush=True)
    # 8 Messer liegen in der 2013-Datei mehr als 500 m anders als in den Dateien ab 2017 (versetzt oder Nummer neu vergeben):
    # Stuerme bis 2014 nehmen die Lage aus der 2013-Datei, spaetere die aus den neuen Dateien.
    loc13 = {r.gauge: (r.geometry.x, r.geometry.y) for _, r in g13.iterrows()}
    parts = []
    for old, pref in ((True, {**loc, **loc13}), (False, loc)):
        xy = gpd.GeoSeries.from_xy([v[0] for v in pref.values()], [v[1] for v in pref.values()], crs="EPSG:4326").to_crs(CRS)
        L = pd.DataFrame({"gauge": list(pref), "x": xy.x.values, "y": xy.y.values})
        parts.append(f[(f.storm.str[:4].astype(int) <= 2014) == old].merge(L, on="gauge", how="left"))
    f = pd.concat(parts, ignore_index=True)
    for stn, g in f[f.valid & f.x.notna()].groupby("storm"):
        xy_ = g[["x", "y"]].values
        dd = np.hypot(xy_[:, None, 0] - xy_[None, :, 0], xy_[:, None, 1] - xy_[None, :, 1])
        np.fill_diagonal(dd, np.inf)
        nb = np.argsort(dd, axis=1)[:, :DEAD_K]
        med = np.median(g.pk24h_mm.values[nb], axis=1)
        dead = (med > DEAD_MIN_MM) & (g.pk24h_mm.values < DEAD_RATIO * med)
        if dead.any():
            print(f"  tote Messer {stn}:", [(a_, round(b_, 1), round(c_, 1)) for a_, b_, c_ in zip(g.gauge[dead], g.pk24h_mm[dead], med[dead])], flush=True)
            f.loc[g.index[dead], "valid"] = False
    miss = f[f.x.isna()].groupby("storm").gauge.apply(list)
    print("Messer ohne Koordinaten (entfallen):", miss.to_dict(), flush=True)
    # Kontrolle 08.07.2013 gegen die Messersummen der Stadt
    c = f[f.storm == "2013-07-07"].merge(g13[["gauge", "Volume"]], on="gauge")
    c["Volume"] = pd.to_numeric(c.Volume, errors="coerce")
    print("Kontrolle 2013: n", len(c), "Korrelation Summe/Stadt", c[["total_mm", "Volume"]].corr().iloc[0, 1].round(3),
          "mittlere Abweichung mm", (c.total_mm - c.Volume).mean().round(1), flush=True)
    print(c[["gauge", "valid", "total_mm", "pk120_mm", "Volume"]].round(1).to_string(), flush=True)
    st["storm_day"] = st.storm.map(days)
    st.to_csv(out / "storms.csv", index=False)
    f.to_csv(out / "rain_gauge_features.csv", index=False)
    print(f.groupby("storm").agg(messer=("gauge", "size"), gueltig_mit_ort=("valid", lambda s: int((s & f.loc[s.index, "x"].notna()).sum()))).to_string())
    print(f"FERTIG rain {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
