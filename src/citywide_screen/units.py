"""M1 Schritt 2: Raumeinheiten und ihre statischen Summen.

Kleinste gemeinsame Einheit ("Teilflaeche"): Postleitbereich (FSA, Statistics Canada 2021) x Ward 2010 (44) x Ward 2018 (25).
Jede 311-Meldung traegt FSA und Ward; 2010-2017 im 44er-, ab 2018 im 25er-System (Rueckmeldung m1-modell).
Alle Groessen werden je Teilflaeche als SUMMEN abgelegt, damit sich jede groebere Einheit (FSA x Ward44, FSA x Ward25)
durch Aufsummieren ergibt; Anteile und Mittel bildet erst model.py.

Aufruf: python units.py <raw> <out>   (out enthaelt dem.tif usw. aus terrain.py, landcover_2m.tif aus landcover.py)
Ausgabe: atoms.gpkg, atoms_stats.csv, buildings.pkl (Punkt je Gebaeude mit Teilflaeche)
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import shapely
from rasterio import features

CRS = "EPSG:2952"
TERRAIN = ["dem", "slope_deg", "curv", "fill_depth", "twi", "spi_log"]
IMPERVIOUS = (5, 6, 7)  # building, road, other. ANNAHME aus dem Paket GRO-1 (layers.IMPERVIOUS_CLASSES): "other" = sonstige befestigte Flaeche, nicht an den Metadaten geprueft


def atoms(raw: Path) -> gpd.GeoDataFrame:
    fsa = gpd.read_file(raw / "fsa-statcan-2021/fsa_toronto_2021.geojson").to_crs(CRS)
    fsa = fsa[fsa.CFSAUID.str.startswith("M")].rename(columns={"CFSAUID": "fsa"})[["fsa", "geometry"]]
    w44 = gpd.read_file(next((raw / "city-wards").rglob("icitw_wgs84.shp"))).to_crs(CRS)
    w44["w44"] = w44.SCODE_NAME.astype(str).str.zfill(2)
    w25 = gpd.read_file(next((raw / "city-wards").rglob("WARD_WGS84.shp"))).to_crs(CRS)
    w25["w25"] = w25.AREA_S_CD.astype(str).str.zfill(2)
    for g in (fsa, w44, w25):
        g["geometry"] = shapely.make_valid(g.geometry.values)
    a = gpd.overlay(fsa, w44[["w44", "geometry"]], how="intersection", keep_geom_type=True)
    a = gpd.overlay(a, w25[["w25", "geometry"]], how="intersection", keep_geom_type=True)
    a = a.dissolve(by=["fsa", "w44", "w25"]).reset_index()
    a["area_m2"] = a.area
    a["atom"] = np.arange(len(a))
    print("FSA", len(fsa), "Teilflaechen", len(a), "Flaeche km2", round(a.area_m2.sum() / 1e6, 1),
          "Stadt (25 Wards) km2", round(w25.area.sum() / 1e6, 1), flush=True)
    return a


def zonal(a: gpd.GeoDataFrame, out: Path, st: pd.DataFrame):
    n = len(a)
    with rasterio.open(out / "dem.tif") as src:
        tr, shape = src.transform, src.shape
    ids = features.rasterize(((g, i + 1) for g, i in zip(a.geometry, a.atom)), out_shape=shape, transform=tr, fill=0, dtype="int32")
    m = ids > 0
    idx = ids[m] - 1
    st["cells10"] = np.bincount(idx, minlength=n)
    for name in TERRAIN:
        with rasterio.open(out / f"{name}.tif") as src:
            v = src.read(1)[m].astype("float64")
        st[f"sum_{name}"] = np.bincount(idx, weights=v, minlength=n)
        if name == "curv":
            st["cells_concave"] = np.bincount(idx, weights=(v < 0), minlength=n)  # konkav = negative Kruemmung (Kaur S. 7)
        if name == "fill_depth":
            st["cells_sink"] = np.bincount(idx, weights=(v > 0), minlength=n)  # Zelle liegt in einer Senke (Fuelltiefe > 0)
    with rasterio.open(out / "landcover_2m.tif") as src:
        lc = src.read(1)
        tr2, shape2 = src.transform, src.shape
    ids2 = features.rasterize(((g, i + 1) for g, i in zip(a.geometry, a.atom)), out_shape=shape2, transform=tr2, fill=0, dtype="int32")
    m2 = ids2 > 0
    h = np.bincount((ids2[m2] - 1).astype("int64") * 9 + lc[m2], minlength=n * 9).reshape(n, 9)
    for c, nm in enumerate(["nodata", "tree", "grass", "bare", "water", "building", "road", "other", "shrub"]):
        st[f"lc_{nm}"] = h[:, c]
    return tr, shape


def main(raw: Path, out: Path):
    t0 = time.time()
    a = atoms(raw)
    st = a[["atom", "fsa", "w44", "w25", "area_m2"]].copy()
    tr, shape = zonal(a, out, st)
    print("Raster-Summen", f"{time.time() - t0:.0f} s", flush=True)

    # Gebaeude (3D Massing 2025; .prj = EPSG:3857, Rueckmeldung m1-modell)
    b = gpd.read_file(raw / "3d-massing/x/3DMassingShapefile_2025_WGS84.shp", columns=["AVG_HEIGHT", "MAX_HEIGHT"])
    b = b.set_crs("EPSG:3857", allow_override=True).to_crs(CRS)
    b["geometry"] = shapely.force_2d(b.geometry.values)
    b["fp"] = b.area
    pts = gpd.GeoDataFrame(b[["AVG_HEIGHT", "fp"]], geometry=b.geometry.representative_point(), crs=CRS)
    pts = gpd.sjoin(pts, a[["atom", "geometry"]], how="inner", predicate="within").drop(columns="index_right")
    pts = pts[~pts.index.duplicated()]
    print("Gebaeude", len(b), "in Teilflaechen", len(pts), f"{time.time() - t0:.0f} s", flush=True)
    col = ((pts.geometry.x.values - tr.c) / tr.a).astype(int).clip(0, shape[1] - 1)
    row = ((tr.f - pts.geometry.y.values) / -tr.e).astype(int).clip(0, shape[0] - 1)
    for name in ["dem", "slope_deg", "fill_depth", "twi"]:
        with rasterio.open(out / f"{name}.tif") as src:
            pts[f"b_{name}"] = src.read(1)[row, col]
    pts["b_sink"] = (pts.b_fill_depth > 0).astype(float)

    # Kanalnetz
    s = gpd.read_file(raw / "sewer-gravity-mains/sewer-gravity-main-2952.gpkg")
    s = s.rename(columns={"Sewer Gravity Flow Type": "ft", "Sewer Gravity Diameter": "diam", "Sewer Gravity Install Date": "inst",
                          "Sewer Gravity Trunk Sewer": "trunk"})[["ft", "diam", "inst", "trunk", "geometry"]]
    print(s.ft.value_counts(dropna=False).to_string(), flush=True)
    print(s.trunk.value_counts(dropna=False).to_string(), flush=True)
    s["diam"] = pd.to_numeric(s.diam.replace("None", np.nan), errors="coerce")
    s["year"] = pd.to_datetime(s.inst.replace("None", np.nan), errors="coerce").dt.year
    # Befund 09.12.2026: Spalte "Trunk Sewer" ist in dieser Datei ueberall "No" (Hauptsammler liegen in einem eigenen Datensatz,
    # nicht geladen) -> Abstand zum Hauptsammler entfaellt als Merkmal.
    is_trunk = s.trunk.astype(str).str.upper().isin(["Y", "YES", "TRUE", "1"])
    print("Hauptsammler-Abschnitte", int(is_trunk.sum()), flush=True)
    if is_trunk.sum() > 0:
        d = gpd.sjoin_nearest(pts[["geometry"]], s.loc[is_trunk, ["geometry"]], how="left", distance_col="b_dist_trunk")
        pts["b_dist_trunk"] = d[~d.index.duplicated()]["b_dist_trunk"]
    sp = gpd.overlay(s.assign(trunk=is_trunk), a[["atom", "geometry"]], how="intersection", keep_geom_type=True)
    sp["len"] = sp.length
    ft = sp.ft.astype(str).str.upper()
    sp["len_comb"] = sp.len * ft.str.contains("COMB|CSO")  # Mischsystem: Combined, CSO, SCSO (Ueberlaeufe des Mischsystems)
    sp["len_storm"] = sp.len * ft.str.startswith("STORM")
    sp["len_san"] = sp.len * ft.str.startswith("SAN")
    sp["len_trunk"] = sp.len * sp.trunk
    sp["len_d"] = sp.len * sp.diam.notna()
    sp["lend"] = sp.len * sp.diam.fillna(0)
    sp["len_y"] = sp.len * sp.year.notna()
    sp["leny"] = sp.len * sp.year.fillna(0)
    sp["len_pre1950"] = sp.len * (sp.year < 1950)  # nur zur Beschreibung, kein Modellmerkmal
    g = sp.groupby("atom")[["len", "len_comb", "len_storm", "len_san", "len_trunk", "len_d", "lend", "len_y", "leny", "len_pre1950"]].sum()
    st = st.merge(g.add_prefix("sew_"), left_on="atom", right_index=True, how="left")
    print("Kanal", f"{time.time() - t0:.0f} s", flush=True)

    agg = {"fp": "sum", "AVG_HEIGHT": "sum", "b_dem": "sum", "b_slope_deg": "sum", "b_fill_depth": "sum", "b_twi": "sum", "b_sink": "sum"}
    if "b_dist_trunk" in pts:
        agg["b_dist_trunk"] = "sum"
    gb = pts.groupby("atom").agg(agg)
    gb["n_bld"] = pts.groupby("atom").size()
    gb["bx"] = pts.geometry.x.groupby(pts.atom).mean()
    gb["by"] = pts.geometry.y.groupby(pts.atom).mean()
    st = st.merge(gb.rename(columns={"fp": "bld_fp", "AVG_HEIGHT": "bld_h"}), left_on="atom", right_index=True, how="left")
    st = st.fillna({c: 0 for c in st.columns if c not in ("bx", "by")})
    c = a.geometry.representative_point()
    cx = pd.Series(c.x.values, index=a.atom.values).reindex(st.atom).values
    cy = pd.Series(c.y.values, index=a.atom.values).reindex(st.atom).values
    st["bx"] = np.where(st.bx.isna(), cx, st.bx)  # Teilflaeche ohne Gebaeude: Punkt in der Flaeche
    st["by"] = np.where(st.by.isna(), cy, st.by)

    a.to_file(out / "atoms.gpkg", driver="GPKG")
    st.to_csv(out / "atoms_stats.csv", index=False)
    pd.DataFrame({"x": pts.geometry.x.values, "y": pts.geometry.y.values, "atom": pts.atom.values, "fp": pts.fp.values,
                  "h": pts.AVG_HEIGHT.values}).to_pickle(out / "buildings.pkl")
    print(st.describe().T.to_string(), flush=True)
    print(f"FERTIG units {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
