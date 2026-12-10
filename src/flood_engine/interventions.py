"""Street and sewer interventions (GRO-5 / GRO-6): request -> per-cell & per-pipe sinks for the solver.

Types (request `interventions[]`, see docs/api-contract.md):

- green_infiltration_corridor on a street (`street_id`): a bioswale corridor along the street's cells.
                              Storage = length x width x ponding depth, plus infiltration over the storm.
- underground_tank            linked to a sewer pipe (`pipe_id`, or fallback `street_id`/`xy`): storage
                              `volume_m3` capturing runoff along the pipe's cells and shaving conveyed load
                              downstream.
- sewer_relief                on a pipe (`pipe_id`): a parallel relief sewer next to the pipe that takes
                              what its inlets cannot and adds conveyance capacity to that pipe segment.
"""

from __future__ import annotations

import numpy as np
from rasterio import features
from rasterio.transform import rowcol

import geopandas as gpd

from . import config as C
from .engine import Area, Sinks, manning_full_m3s

TYPES = ("green_infiltration_corridor", "underground_tank", "sewer_relief", "underground_basin")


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


def park_basin_footprint(
    area: Area, park_id, buffer_m: float, sewer_radius_m: float
) -> tuple[np.ndarray, np.ndarray]:
    """Ground cells under a park (+ collector buffer) and nearby storm/combined pipe indices."""
    key = f"park_basin:{park_id}:{buffer_m}:{sewer_radius_m}"
    if key not in area.cache:
        parks = _layer(area, "parks")
        hit = parks[parks["park_id"].astype(str) == str(park_id)]
        if hit.empty:
            raise ValueError(f"unknown park_id {park_id} in area {area.name}")
        geom = hit.geometry.union_all()
        ground = (area.bldg_index < 0)
        mask = (
            features.rasterize(
                [(geom.buffer(buffer_m), 1)],
                out_shape=area.shape,
                transform=area.transform,
                fill=0,
                dtype="uint8",
            ).astype(bool)
            & ground
        )
        all_cells = set(np.flatnonzero(mask.ravel()).tolist())
        acc = area.pipes["accepts_surface_runoff"].to_numpy()
        dists = area.pipes.geometry.distance(geom).to_numpy()
        conn_pipes = np.flatnonzero(acc & (dists <= sewer_radius_m))
        for k in conn_pipes:
            all_cells.update(area.pipe_cells[k].tolist())
        area.cache[key] = (np.array(sorted(all_cells), dtype=np.int64), conn_pipes)
    return area.cache[key]


def _pipe_length_m(area: Area, k: int) -> float:
    if "length_m" in area.pipes.columns:
        val = area.pipes["length_m"].iat[k]
        if val is not None and np.isfinite(val) and float(val) > 0:
            return float(val)
    geom = area.pipes.geometry.iat[k]
    return float(geom.length) if geom is not None else 0.0


def build(area: Area, items: list[dict], duration_h: float) -> tuple[Sinks, list[dict]]:
    """Per-cell and per-pipe sinks for a list of interventions, and a summary of each (for the response)."""
    n = area.shape[0] * area.shape[1]
    npipe = len(area.pipes)
    storage = np.zeros(n)
    relief = np.zeros(n)
    kind = np.full(n, -1, dtype=np.int64)
    pipe_tank = np.zeros(npipe)
    pipe_relief = np.zeros(npipe)
    summary = []
    for it in items or []:
        t = it["type"]
        d = C.INTERVENTIONS.get(t, {})
        cost_meta = C.MEASURE_COSTS.get(t, {})
        if t == "green_infiltration_corridor":
            cells, length = street_cells(area, it["street_id"])
            width = float(it.get("width_m") or d["width_m"])
            depth = float(it.get("depth_m") or d["depth_m"])
            infil = d["infiltration_mm_h"] / 1000.0 * width * length * duration_h
            vol = length * width * depth + infil
            if len(cells) == 0:
                raise ValueError(f"{t} at {it} covers no ground cell in the area")
            storage[cells] += vol / len(cells)
            kind[cells] = Sinks.KINDS.index(t)
            est_cost = round(length * cost_meta.get("per_m_cad", 0.0), 0)
            summary.append({
                "type": t,
                "street_id": it["street_id"],
                "length_m": round(length, 1),
                "storage_m3": round(vol, 1),
                "cells": int(len(cells)),
                "cost_tier": cost_meta.get("tier", "medium"),
                "estimated_cost_cad": est_cost,
            })
        elif t == "underground_tank":
            vol = float(it.get("volume_m3") or d["volume_m3"])
            if it.get("pipe_id") is not None:
                k = pipe_row(area, it["pipe_id"])
                cells = area.pipe_cells[k]
                pipe_tank[k] += vol
            elif it.get("street_id") is not None:
                cells = street_cells(area, it["street_id"])[0]
            else:
                cells = point_cells(area, it["xy"])
            if len(cells):
                storage[cells] += vol / len(cells)
                kind[cells] = Sinks.KINDS.index(t)
            elif it.get("pipe_id") is None:
                raise ValueError(f"{t} at {it} covers no ground cell in the area")
            est_cost = round(vol * cost_meta.get("per_m3_cad", 0.0), 0)
            summary.append({
                "type": t,
                **{key: it[key] for key in ("pipe_id", "street_id", "xy") if key in it},
                "storage_m3": round(vol, 1),
                "cells": int(len(cells)),
                "cost_tier": cost_meta.get("tier", "high"),
                "estimated_cost_cad": est_cost,
            })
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
            pipe_relief[k] += dq
            length = _pipe_length_m(area, k)
            est_cost = round(length * cost_meta.get("per_m_cad", 0.0), 0)
            summary.append({
                "type": t,
                "pipe_id": str(it["pipe_id"]),
                "added_capacity_m3s": round(dq, 4),
                "length_m": round(length, 1),
                "cells": int(len(cells)),
                "cost_tier": cost_meta.get("tier", "high"),
                "estimated_cost_cad": est_cost,
            })
        elif t == "underground_basin":
            vol = float(it.get("volume_m3") or d["volume_m3"])
            all_cells, conn_pipes = park_basin_footprint(
                area,
                it["park_id"],
                float(d["collector_buffer_m"]),
                float(d["sewer_radius_m"]),
            )
            if len(all_cells) == 0:
                raise ValueError(f"{t} at park {it['park_id']} covers no ground cell in the area")
            storage[all_cells] += vol / len(all_cells)
            kind[all_cells] = Sinks.KINDS.index(t)
            dq = float(d["relief_per_pipe_m3s"])
            if len(conn_pipes):
                pipe_tank[conn_pipes] += vol / len(conn_pipes)
                pipe_relief[conn_pipes] += dq
                for k in conn_pipes:
                    pcells = area.pipe_cells[k]
                    if len(pcells):
                        relief[pcells] += dq / len(pcells)
            est_cost = round(vol * cost_meta.get("per_m3_cad", 0.0), 0)
            summary.append({
                "type": t,
                "park_id": it["park_id"],
                "storage_m3": round(vol, 1),
                "connected_pipes": int(len(conn_pipes)),
                "cells": int(len(all_cells)),
                "cost_tier": cost_meta.get("tier", "high"),
                "estimated_cost_cad": est_cost,
            })
        else:
            raise ValueError(f"unknown intervention type {t!r}; known: {TYPES}")
    return Sinks(
        storage_m3=storage,
        relief_m3s=relief,
        storage_kind=kind,
        pipe_tank_m3=pipe_tank,
        pipe_relief_m3s=pipe_relief,
    ), summary
