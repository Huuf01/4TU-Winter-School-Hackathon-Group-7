"""M1 Schritt 1b: Land Cover 2018 der Stadt als Klassenraster (2 m, EPSG:2952).

Ausgabe: landcover_2m.tif (uint8, 0 = ohne Daten). Aufruf: python landcover.py <raw> <out>
Bezug Kaur 2025: "surface permeability" aus dem Layer der Stadt (S. 7); dieser Layer ist nicht mehr
abrufbar (Rueckmeldung m1-modell), Ersatz Land Cover 2018.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import geopandas as gpd
import rasterio
from rasterio import features
from rasterio.transform import from_origin

RES = 2.0  # m. VORSCHLAG: Flaechenanteile je Einheit auf wenige Promille genau, Raster 23000 x 17440
BOX = (291500.0, 4824620.0, 337500.0, 4859500.0)  # wie terrain.py


def main(raw: Path, out: Path):
    t0 = time.time()
    out.mkdir(parents=True, exist_ok=True)
    lc = gpd.read_file(raw / "forest-and-land-cover/x/LandCover2018.gdb", columns=["gridcode", "Desc", "WardNo", "WardName"])
    print(len(lc), "Polygone", f"{time.time() - t0:.0f} s", flush=True)
    print(lc.groupby(["gridcode", "Desc"]).geometry.apply(lambda g: g.area.sum() / 1e6).round(1).to_string(), flush=True)
    print("Wards im Layer:", lc["WardNo"].nunique(), sorted(lc["WardName"].dropna().unique())[:50], flush=True)
    nx, ny = int((BOX[2] - BOX[0]) / RES), int((BOX[3] - BOX[1]) / RES)
    tr = from_origin(BOX[0], BOX[3], RES, RES)
    arr = features.rasterize(((g, int(c)) for g, c in zip(lc.geometry, lc.gridcode) if g is not None),
                             out_shape=(ny, nx), transform=tr, fill=0, dtype="uint8")
    with rasterio.open(out / "landcover_2m.tif", "w", driver="GTiff", height=ny, width=nx, count=1, dtype="uint8",
                       crs="EPSG:2952", transform=tr, compress="deflate", tiled=True) as dst:
        dst.write(arr, 1)
    print(f"FERTIG landcover {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
