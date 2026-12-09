"""M1 Schritt 1: stadtweite Gelaenderaster aus dem TIN der Stadt (LiDAR 2023, CGVD2013).

Ausgabe (GeoTIFF, EPSG:2952, 10 m): dem, slope_deg, curv, fill_depth, twi, spi_log.
Aufruf: python terrain.py <raw> <out>

Bezug Kaur 2025: Hoehe, Neigung, Kruemmung, TWI (Gl. 1, S. 5), SPI (Gl. 2, S. 6)
aus einem 30-m-DEM (S. 5); die Aufloesung nennen sie als erste Einschraenkung (S. 17).
"""
from __future__ import annotations

import heapq
import sys
import time
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from toronto_data import layers  # Team-Repo, Paket GRO-1 (nur importiert)

CELL = 10.0  # m. VORSCHLAG: feiner als Kaurs 30 m (S. 5, S. 17), stadtweit 16 Mio. Zellen; TIN aus LiDAR 2,5 m (CKAN-Beschreibung)
BOX = (291500.0, 4824620.0, 337500.0, 4859500.0)  # Ausdehnung des TIN (pyogrio total_bounds, 09.12.2026), auf 10 m gerundet
TAN_FLOOR = 0.001  # numerische Untergrenze fuer tan(beta) in TWI, damit ebene Zellen nicht durch 0 teilen. VORSCHLAG, keine Quelle


def priority_flood(dem: np.ndarray):
    """Senken fuellen (Priority-Flood, Barnes et al. 2014) und je Zelle die Zelle merken, ueber die sie entwaessert.

    Rueckgabe: gefuelltes DEM, Einzugsflaeche in Zellen (D8 zur zuerst erreichten = tiefsten Nachbarzelle).
    """
    ny, nx = dem.shape
    w = nx + 2
    z = np.full((ny + 2, w), np.inf, dtype="float64")
    z[1:-1, 1:-1] = dem
    zl = z.ravel().tolist()
    closed = bytearray(b"\x01") * ((ny + 2) * w)  # Rand bleibt geschlossen
    inner = np.zeros((ny + 2, w), dtype=bool)
    inner[1:-1, 1:-1] = True
    for i in np.flatnonzero(inner.ravel()).tolist():
        closed[i] = 0
    edge = np.zeros((ny + 2, w), dtype=bool)
    edge[1, 1:-1] = edge[-2, 1:-1] = edge[1:-1, 1] = edge[1:-1, -2] = True
    heap = [(zl[i], i) for i in np.flatnonzero(edge.ravel()).tolist()]
    for _, i in heap:
        closed[i] = 1
    heapq.heapify(heap)
    parent = [-1] * len(zl)
    order = []
    offs = (-w - 1, -w, -w + 1, -1, 1, w - 1, w, w + 1)
    pop, push = heapq.heappop, heapq.heappush
    while heap:
        e, c = pop(heap)
        order.append(c)
        for o in offs:
            nb = c + o
            if closed[nb]:
                continue
            closed[nb] = 1
            parent[nb] = c
            zn = zl[nb]
            if zn < e:
                zn = e
                zl[nb] = e
            push(heap, (zn, nb))
    acc = [1.0] * len(zl)
    for c in reversed(order):
        p = parent[c]
        if p >= 0:
            acc[p] += acc[c]
    filled = np.array(zl).reshape(ny + 2, w)[1:-1, 1:-1]
    accum = np.array(acc).reshape(ny + 2, w)[1:-1, 1:-1]
    return filled.astype("float32"), accum.astype("float32")


def main(raw: Path, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    tri = layers.tin_triangles(raw, BOX, buffer=0.0)
    print(f"TIN: {len(tri)} Dreiecke, {time.time() - t0:.0f} s", flush=True)
    layers.CELL = CELL  # dem_5m liest die Zellgroesse aus dem Modul; hier 10 m statt 5 m
    dem, gaps = layers.dem_5m(tri, BOX)
    del tri
    print(f"DEM {dem.shape}, Luecken {gaps}, {np.nanmin(dem):.1f}-{np.nanmax(dem):.1f} m, {time.time() - t0:.0f} s", flush=True)

    gy, gx = np.gradient(dem.astype("float64"), CELL)
    tanb = np.hypot(gx, gy)
    slope = np.degrees(np.arctan(tanb)).astype("float32")
    gyy = np.gradient(gy, CELL, axis=0)
    gxx = np.gradient(gx, CELL, axis=1)
    curv = (-(gxx + gyy) * 100).astype("float32")  # negativ = konkav (Mulde), wie bei Kaur S. 7; Faktor 100 wie ArcGIS-Kruemmung (1/100 m)

    filled, acc = priority_flood(dem)
    print(f"Priority-Flood fertig, {time.time() - t0:.0f} s", flush=True)
    fill_depth = (filled - dem).astype("float32")
    a_s = acc * CELL  # spezifische Einzugsflaeche = Flaeche / Zellbreite
    twi = np.log(a_s / np.maximum(tanb, TAN_FLOOR)).astype("float32")  # Kaur Gl. 1
    spi_log = np.log1p(a_s * tanb).astype("float32")  # Kaur Gl. 2, logarithmiert

    prof = dict(driver="GTiff", height=dem.shape[0], width=dem.shape[1], count=1, dtype="float32", crs="EPSG:2952",
                transform=from_origin(BOX[0], BOX[3], CELL, CELL), compress="deflate", tiled=True)
    for name, arr in [("dem", dem), ("slope_deg", slope), ("curv", curv), ("fill_depth", fill_depth), ("twi", twi), ("spi_log", spi_log)]:
        with rasterio.open(out / f"{name}.tif", "w", **prof) as dst:
            dst.write(arr, 1)
        print(name, float(np.nanmin(arr)), float(np.nanmean(arr)), float(np.nanmax(arr)), flush=True)
    print(f"FERTIG terrain {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
