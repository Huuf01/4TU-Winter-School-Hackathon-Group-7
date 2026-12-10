"""Compute and store the replays of one study area: the street measures, the four scenarios with a wet and a dry
start, and the before/after table. The API serves these files (live_triage/service.py).

Usage (from src/): python -m live_triage.precompute --area da036 [--storm 2024-07-16] [--workers 8]
"""
from __future__ import annotations

import argparse
import json
from multiprocessing import get_context

from . import replay as RP
from .service import STARTS, Replayer

_R = {}


def _one(job):
    area, storm, scen, start = job
    r = _R["r"].replay({"area": area, "storm": storm, "scenario": scen, "start": start, "recompute": True})
    return scen, start, r["impact"]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--area", required=True)
    ap.add_argument("--storm", default="2024-07-16")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args(argv)
    r = _R["r"] = Replayer()
    study = r.study(a.area)  # loaded before the fork, shared by the workers
    st = r.street(a.area, a.storm, workers=a.workers)
    print(f"street measures: {[x['type'] for x in st['placed']]}")
    jobs = [(a.area, a.storm, s, s0) for s0 in STARTS for s in RP.SCENARIOS]
    with get_context("fork").Pool(min(a.workers, len(jobs))) as pool:
        res = pool.map(_one, jobs, chunksize=1)
    imp = {"note": RP.NOTE, "area": a.area, "storm": a.storm, "buildings_in_area": int(study.inside.sum()),
           "release_model": r._model(), "street_measures": st["placed"],
           "scenarios": {start: {scen: i for scen, s0, i in res if s0 == start} for start in STARTS}}
    r._path(a.area, a.storm, "impact").write_text(json.dumps(imp, indent=1, default=float))
    for scen, start, i in res:
        print(scen, start, i, flush=True)


if __name__ == "__main__":
    main()
