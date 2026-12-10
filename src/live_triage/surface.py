"""Surface water with the flood engine, for the rain that has fallen so far.

The flood engine is a static volume model (docs/flood-engine.md): it answers "where does this rain end up". The replay
calls it once per step with the rain recorded up to that step. The result is a still picture without travel time.
Nothing in the engine is changed: the calls below use flood_engine.engine.simulate and the helpers of
flood_engine.service as they are.
"""
from __future__ import annotations

import numpy as np

from flood_engine import config as C
from flood_engine import interventions as I
from flood_engine.engine import simulate

from .area import StudyArea


def time_factor(rain_steps: np.ndarray) -> float:
    """Share of the rain a pipe sized to the mean inflow can take: sum(min(p, mean)) / sum(p). The same definition as
    flood_engine.rain.sewer_time_factor, applied to the recorded 5-minute steps instead of an assumed triangle."""
    p = np.asarray(rain_steps, dtype="float64")
    if p.sum() <= 0:
        return 1.0
    return float(np.minimum(p, p.mean()).sum() / p.sum())


def storm_so_far(rain_steps: np.ndarray, step_min: float) -> dict | None:
    """The engine's storm request for the rain recorded so far: total, and the time the sewers had to take it.
    The engine counts pipe intake as capacity x duration x time factor; with `uniform` its own factor is 1, so the
    recorded factor is put into the duration."""
    p = np.asarray(rain_steps, dtype="float64")
    wet = np.flatnonzero(p > 0)
    if len(wet) == 0:
        return None
    seg = p[wet[0]:]  # from the first rain to now
    hours = len(seg) * step_min / 60.0
    return {"total_mm": float(p.sum()), "duration_h": max(hours * time_factor(seg), step_min / 60.0), "hyetograph": "uniform"}


def run(study: StudyArea, storm: dict, roof_held_mm: np.ndarray, items: list | None = None):
    """One engine run. roof_held_mm: water held on each building's roof (mm over the roof), from the roof stores.
    items: street and sewer interventions in the engine's request form. Returns (RunResult, placed)."""
    sinks, placed = (None, [])
    if items:
        sinks, placed = I.build(study.a, items, storm["duration_h"])
    return simulate(study.a, storm, roof_held_mm, True, sinks), placed


def summary(study: StudyArea, run_result, detail: bool = True) -> dict:
    """Numbers for the buildings inside the drainage area. detail=False skips the engine's per-building triage
    (slower) and gives the depth-based numbers only."""
    d = study.depth_at_buildings(run_result.depth)
    ins = study.inside
    out = {"depth_m": d,
           "buildings_access_lost": int(((d >= C.ACCESS_LOSS_DEPTH_M) & ins).sum()),  # engine: residents displaced from 0.3 m
           "depth_factor_sum": float(np.interp(d[ins], C.DEPTH_FACTOR_M, C.DEPTH_FACTOR_F).sum()),
           "ponded_m3": float(run_result.balance["stored_m3"]),
           "roof_held_m3": float(run_result.balance["roof_retained_m3"]),
           "street_storage_m3": float(run_result.balance["intervention_storage_m3"]),
           "relief_sewer_m3": float(run_result.balance["relief_sewer_m3"])}
    if detail:
        bl = study.engine.per_building(study.a, run_result)
        tier = np.array([x["triage_tier"] for x in bl])
        people = np.array([x["people_displaced_est"] for x in bl])
        out.update(tier=tier, people=people,
                   critical=int(((tier == "Critical") & ins).sum()), high=int(((tier == "High") & ins).sum()),
                   moderate=int(((tier == "Moderate") & ins).sum()),
                   people_displaced=float(people[ins].sum()))
        if run_result.pipe_load is not None:
            out["pipe_load"] = run_result.pipe_load
    return out
