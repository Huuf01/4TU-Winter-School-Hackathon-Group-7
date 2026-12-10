"""GPU data centre Easter egg (GRO-4): 'involuntary liquid cooling'.

Off unless the request sets `options.gpu_datacenter`. One Liberty Village building plays a local AI / GPU
data centre (Critical Compute). Floodwater around it meets hot equipment: a small local vaporization
sink, bounded by the heat the halls give off over the storm (IT load / latent heat of water), and a
steam intensity for the viewer's plume, scaled by the depth at the building.

The sink is reported, not routed: it is small next to the ponding (tens of m3 against thousands), so the
flood depth and triage are left as the solver gives them.
"""

from __future__ import annotations

import math

import numpy as np

from . import config as C
from .engine import Area, RunResult
from .triage import eligible_measures


def upstream_cells(area: Area, cells: np.ndarray) -> np.ndarray:
    """Mask of the cells whose water drains into `cells` (themselves included), on the drainage tree."""
    m = np.zeros(area.shape[0] * area.shape[1], bool)
    m[np.asarray(cells, dtype=np.int64)] = True
    recv = area.recv
    for i in area.order_rev[::-1]:  # downstream first, so a cell's receiver is decided before the cell
        j = recv[i]
        if j >= 0 and m[j]:
            m[i] = True
    return m


def bldg_id_for_area(area_name: str) -> str:
    """Return the designated GPU data centre building id for `area_name`."""
    return C.GPU_DC.get("bldg_id_by_area", {}).get(area_name, C.GPU_DC["bldg_id"])


def site(area: Area) -> dict:
    """The data centre's row, its ring cells, and the roofs that drain to its flooded surroundings
    (cached on the area: the drainage tree does not change between runs)."""
    if "gpu_site" not in area.notes:
        bldg_id = bldg_id_for_area(area.name)
        ids = area.buildings["bldg_id"].astype(str).to_numpy()
        hit = np.flatnonzero(ids == bldg_id)
        if len(hit) == 0:
            raise ValueError(f"GPU data centre {bldg_id} is not in area {area.name}")
        k = int(hit[0])
        ring = area.ring_index[k]
        # the depressions the ring touches, and everything upstream of them
        comps = np.unique(np.asarray(area.comp_of)[ring])
        cells = np.concatenate([ring] + [area.comp_cells[c] for c in comps if c >= 0])
        up = upstream_cells(area, cells)
        b = area.bldg_index.ravel()
        roofs = np.unique(b[up & (b >= 0)])
        measures = []
        for r in roofs:  # blue roof where the roof can take one, else the best roof measure it can take
            el = eligible_measures(area.buildings.iloc[r])
            t = next((m for m in ("blue_roof", "blue_green_roof", "extensive_green_roof", "cistern_disconnection")
                      if m in el), None)
            if t:
                measures.append({"bldg_id": str(ids[r]), "type": t})
        area.notes["gpu_site"] = {"row": k, "ring": ring, "measures": measures}
    return area.notes["gpu_site"]


def assess(area: Area, run: RunResult) -> dict:
    """The `gpu_datacenter` block of the response for one run."""
    g = C.GPU_DC
    bldg_id = bldg_id_for_area(area.name)
    s = site(area)
    d = run.depth.ravel()[s["ring"]]
    depth = float(d.max()) if len(d) else 0.0
    wet = d > 0
    water_m3 = float(d.sum() * area.cell_area)
    heat_limit_m3 = g["it_load_w"] * run.storm.duration_h * 3600.0 / g["latent_heat_j_kg"] / 1000.0
    flooded = depth >= g["min_depth_m"]
    vapor = min(water_m3, heat_limit_m3) if flooded else 0.0
    intensity = 0.0
    if flooded:
        intensity = min(1.0, (depth - g["min_depth_m"]) / (g["full_plume_depth_m"] - g["min_depth_m"]))
    out = {
        "bldg_id": bldg_id,
        "label": g["label"],
        "depth_max_m": round(depth, 3),
        "wet_perimeter_m2": round(float(wet.sum() * area.cell_area), 1),
        "steam_intensity": round(intensity, 3),
        "vaporized_m3": round(vapor, 1),
        "vaporization_limit_m3": round(heat_limit_m3, 1),
        "alert": None,
        "recommendation": None,
    }
    if flooded:
        out["alert"] = g["alert"]
        out["recommendation"] = {
            "title": "Blue Roof + Rack Elevation",
            "measures": s["measures"],
            "rack_elevation_m": math.ceil((depth + g["rack_freeboard_m"]) * 10) / 10,
            "text": (f"Fit a blue roof on the data centre and roof storage (blue roof where the roof allows, else "
                     f"green roof or cistern) on the {len(s['measures']) - 1} roofs that drain to it, "
                     f"and raise the racks at least {math.ceil((depth + g['rack_freeboard_m']) * 10) / 10:.1f} m "
                     f"above the ground floor ({g['rack_freeboard_m']:.1f} m freeboard over the flood depth)."),
        }
    return out
