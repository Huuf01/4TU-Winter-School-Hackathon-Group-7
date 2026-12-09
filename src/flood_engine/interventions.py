"""Street and open-space interventions (GRO-5): request -> per-cell sinks for the solver.

Types (request `interventions[]`, see docs/api-contract.md):

- wadi            on a street (`street_id`): a bioswale along the street's cells in the area.
                  Storage = length x width x ponding depth, plus infiltration over the storm.
- retention_pond  on a park (`park_id`): a sunken park / retention pond over a share of the park.
                  Storage = area x share x depth.
- underground_tank under a street (`street_id`) or at a point (`xy`): storage `volume_m3`,
                  filled through the inlets of the cells it sits under.
- sewer_relief    on a pipe (`pipe_id`): a relief sewer next to the pipe that takes what its inlets
                  cannot, discharging to the trunk/outfall. Extra capacity from `diameter_mm` (Manning,
                  the pipe's slope) or `added_capacity_m3s`.

Storage only catches water that passes through its cells on the drainage tree; it does not change
the terrain, so a sunken park does not draw in water from streets that did not drain through it.
"""

from __future__ import annotations

import numpy as np
from rasterio import features
from rasterio.transform import rowcol

import geopandas as gpd

from . import config as C
from .engine import Area, Sinks, manning_full_m3s

TYPES = ("wadi", "retention_pond", "underground_tank", "sewer_relief")


def _layer(area: Area, name: str) -> gpd.GeoDataFrame:
    key = f"layer:{name}"
    if key not in area.cache:
        area.cache[key] = gpd.read_file(area.bundle / f"{name}.gpkg").reset_index(drop=True)
    return area.cache[key]


def _line_cells(area: Area, geom) -> np.ndarray:
    ground = (area.bldg_index < 0)
    cells = set()
    for part in getattr(geom, "geoms", [geom]):
        L = part.length
        for d in np.linspace(0, L, max(2, int(L / 2.5) + 1)):
            p = part.interpolate(d)
            r, c = rowcol(area.transform, p.x, p.y)
            if 0 <= r < area.shape[0] and 0 <= c < area.shape[1] and ground[r, c]:
                cells.add(r * area.shape[1] + c)
    return np.array(sorted(cells), dtype=np.int64)


def street_cells(area: Area, street_id) -> tuple[np.ndarray, float]:
    """Ground cells under a street centreline, and the street's length inside the area (m)."""
    key = f"street:{street_id}"
    if key not in area.cache:
        s = _layer(area, "streets")
        hit = s[s["street_id"].astype(str) == str(street_id)]
        if hit.empty:
            raise ValueError(f"unknown street_id {street_id}")
        g = hit.geometry.union_all()
        area.cache[key] = (_line_cells(area, g), float(g.length))
    return area.cache[key]


def park_cells(area: Area, park_id) -> tuple[np.ndarray, float]:
    """Ground cells inside a park, and the park's area inside the area (m2)."""
    key = f"park:{park_id}"
    if key not in area.cache:
        p = _layer(area, "parks")
        hit = p[p["park_id"].astype(str) == str(park_id)]
        if hit.empty:
            raise ValueError(f"unknown park_id {park_id}")
        g = hit.geometry.union_all()
        m = features.rasterize([(g, 1)], out_shape=area.shape, transform=area.transform, fill=0, dtype="uint8")
        cells = np.flatnonzero((m.ravel() == 1) & (area.bldg_index.ravel() < 0))
        area.cache[key] = (cells, float(g.area))
    return area.cache[key]


def point_cells(area: Area, xy) -> np.ndarray:
    r, c = rowcol(area.transform, float(xy[0]), float(xy[1]))
    if not (0 <= r < area.shape[0] and 0 <= c < area.shape[1]):
        raise ValueError(f"xy {xy} is outside the area")
    return np.array([r * area.shape[1] + c], dtype=np.int64)


def pipe_row(area: Area, pipe_id) -> int:
    hit = np.flatnonzero(area.pipes["pipe_id"].astype(str).to_numpy() == str(pipe_id))
    if len(hit) == 0:
        raise ValueError(f"unknown pipe_id {pipe_id}")
    return int(hit[0])


def build(area: Area, items: list[dict], duration_h: float) -> tuple[Sinks, list[dict]]:
    """Per-cell sinks for a list of interventions, and a summary of each (for the response)."""
    n = area.shape[0] * area.shape[1]
    storage = np.zeros(n)
    relief = np.zeros(n)
    kind = np.full(n, -1, dtype=np.int64)
    summary = []
    for it in items or []:
        t = it["type"]
        d = C.INTERVENTIONS.get(t, {})
        if t == "wadi":
            cells, length = street_cells(area, it["street_id"])
            width = float(it.get("width_m") or d["width_m"])
            depth = float(it.get("depth_m") or d["depth_m"])
            infil = d["infiltration_mm_h"] / 1000.0 * width * length * duration_h
            vol = length * width * depth + infil
        elif t == "retention_pond":
            cells, a = park_cells(area, it["park_id"])
            share = float(it.get("area_share") or d["area_share"])
            depth = float(it.get("depth_m") or d["depth_m"])
            vol = a * share * depth
        elif t == "underground_tank":
            cells = street_cells(area, it["street_id"])[0] if it.get("street_id") is not None else point_cells(area, it["xy"])
            vol = float(it.get("volume_m3") or d["volume_m3"])
        elif t == "sewer_relief":
            k = pipe_row(area, it["pipe_id"])
            cells = area.pipe_cells[k]
            if it.get("added_capacity_m3s") is not None:
                dq = float(it["added_capacity_m3s"])
            else:
                dia = float(it.get("diameter_mm") or d["diameter_mm"]) / 1000.0
                dq = float(manning_full_m3s(np.array([dia]), np.array([area.pipes["slope_used"].iat[k]]), C.MANNING_N)[0])
            if len(cells):
                relief[cells] += dq / len(cells)
            summary.append({"type": t, "pipe_id": str(it["pipe_id"]), "added_capacity_m3s": round(dq, 4), "cells": int(len(cells))})
            continue
        else:
            raise ValueError(f"unknown intervention type {t!r}; known: {TYPES}")
        if len(cells) == 0:
            raise ValueError(f"{t} at {it} covers no ground cell in the area")
        storage[cells] += vol / len(cells)
        kind[cells] = Sinks.KINDS.index(t)
        summary.append({"type": t, **{k: it[k] for k in ("street_id", "park_id", "xy") if k in it},
                        "storage_m3": round(vol, 1), "cells": int(len(cells))})
    return Sinks(storage_m3=storage, relief_m3s=relief, storage_kind=kind), summary
