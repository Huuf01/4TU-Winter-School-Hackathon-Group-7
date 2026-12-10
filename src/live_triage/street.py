"""Street measures for a study area, chosen automatically with the flood engine (GRO-5 interventions).

One rule: add, one at a time, the measure that lowers the flood depth at the buildings of the drainage area most per
dollar of its planning cost, until N measures are placed. "Flood depth at the buildings" is the sum of the engine's
depth factor (0-1 per building, flood_engine/config.py DEPTH_FACTOR_*); costs are the engine's planning estimates
(flood_engine/config.py MEASURE_COSTS, an ASSUMPTION there). Sizes are the engine's defaults.
"""
from __future__ import annotations

import heapq
from multiprocessing import get_context

import numpy as np

from flood_engine import config as C

from . import surface as S
from .area import StudyArea

N_MEASURES = 10  # PROPOSAL: number of street measures in the scenario; the benefit after each one is reported
_G = {}


def candidates(study: StudyArea) -> list[dict]:
    """Every street of the box as a green infiltration corridor; every storm or combined pipe as an underground tank
    and as a relief sewer."""
    import geopandas as gpd
    st = gpd.read_file(study.a.bundle / "streets.gpkg")
    out = [{"type": "green_infiltration_corridor", "street_id": s} for s in st["street_id"].drop_duplicates().tolist()]
    p = study.a.pipes
    for pid in p.loc[p["flow_type"].isin(C.SURFACE_RUNOFF_FLOW_TYPES), "pipe_id"].astype(str):
        out.append({"type": "underground_tank", "pipe_id": pid})
        out.append({"type": "sewer_relief", "pipe_id": pid})
    return out


def _score(items):
    study, storm, roof = _G["study"], _G["storm"], _G["roof"]
    try:
        r, placed = S.run(study, storm, roof, items)
    except ValueError:
        return None
    s = S.summary(study, r, detail=False)
    return s["depth_factor_sum"], s["buildings_access_lost"], sum(x["estimated_cost_cad"] for x in placed)


def choose(study: StudyArea, storm: dict, roof_held_mm: np.ndarray, n: int = N_MEASURES, workers: int = 8, log=print):
    """Lazy greedy choice. Returns the chosen items and the trace [{step, item, cost_cad, depth_factor_sum, buildings_access_lost}]."""
    _G.update(study=study, storm=storm, roof=roof_held_mm)
    base = _score([])
    cand = candidates(study)
    with get_context("fork").Pool(workers) as pool:
        first = pool.map(_score, [[c] for c in cand], chunksize=16)
        heap = []
        for k, (c, sc) in enumerate(zip(cand, first)):
            if sc is None or sc[2] <= 0:
                continue
            gain = (base[0] - sc[0]) / sc[2]
            if gain > 0:
                heapq.heappush(heap, (-gain, k, 0))
        log(f"street measures: {len(cand)} candidates, {len(heap)} lower the flood depth at the buildings")
        chosen, trace, cur, cost = [], [], base, 0.0
        while heap and len(chosen) < n:
            neg, k, at = heapq.heappop(heap)
            if at != len(chosen):  # benefit was computed before the last choice: compute it again, then compare
                batch = [(neg, k)] + [(x[0], x[1]) for x in heapq.nsmallest(workers - 1, heap) if x[2] != len(chosen)]
                res = pool.map(_score, [chosen + [cand[j]] for _, j in batch])
                redo = {j for _, j in batch}
                heap = [x for x in heap if x[1] not in redo]
                heapq.heapify(heap)
                for (_, j), sc in zip(batch, res):
                    gain = (cur[0] - sc[0]) / max(sc[2] - cost, 1.0)
                    if gain > 0:
                        heapq.heappush(heap, (-gain, j, len(chosen)))
                continue
            chosen.append(cand[k])
            sc = _score(chosen)
            trace.append({"step": len(chosen), "item": cand[k], "cost_cad": sc[2] - cost, "depth_factor_sum": sc[0], "buildings_access_lost": sc[1]})
            cur, cost = sc, sc[2]
            log(f"  {len(chosen)}: {cand[k]} cost {trace[-1]['cost_cad']:.0f} CAD -> buildings at >= 0.3 m: {sc[1]} (from {base[1]})")
    return chosen, trace, {"depth_factor_sum": base[0], "buildings_access_lost": base[1]}
