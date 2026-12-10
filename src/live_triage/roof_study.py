"""How many roofs are needed: the replay with passive roofs for a growing number of roofs, chosen by their
contribution to the overloaded sewers (live_triage/selection.py), with and without the stored street measures.

Usage (from src/): python -m live_triage.roof_study --area da036 [--storm 2024-07-16] [--workers 16]
Writes data/live_triage/<area>/roof_selection_<storm>.json.
"""
from __future__ import annotations

import argparse
import json
from multiprocessing import get_context

import numpy as np

from . import replay as RP
from . import selection as SEL
from .service import Replayer

COUNTS = (0, 10, 25, 50, 100, 200, 400, 800, 1200, 1600, 2400, 3200)  # points of the curve; the 80 % point and all roofs are added
VARIANTS = ("large_roofs", "all_eligible")  # for comparison: the engine's size rule (see roofs.programme)
SHARE = "80%"  # PROPOSAL: as many roofs as carry 80 % of the contribution of all roofs of the area
TOP = 50  # PROPOSAL: a short list for comparison
_R = {}


def _one(job):
    area, storm_id, scen, n = job
    r, st = _R["r"], _R["r"].storm(storm_id)
    prog = n if isinstance(n, str) else f"{SEL.KIND}:{n}"
    out = RP.run(r.study(area), r.table(st["table"]), *st["window"], scenario=scen, start="wet",
                 programme=prog, street_items=_R["items"] if scen in RP.WITH_STREET else None, ids=False)
    i = out["impact"]
    return {"roofs": n, "scenario": scen, "roofs_with_store": out["steps"][-1]["roofs"]["with_store"],
            **{k: i[k] for k in ("critical_high", "people_displaced", "exposed_peak", "held_m3", "at_risk_now_peak")}}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--area", required=True)
    ap.add_argument("--storm", default="2024-07-16")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args(argv)
    r = _R["r"] = Replayer()
    study = r.study(a.area)
    _R["items"] = r.street(a.area, a.storm)["chosen"]
    rk = SEL.rank(study, a.storm)  # before the fork: shared by the workers
    n_all, n_share = len(rk["rows"]), SEL.count(rk, SHARE)
    same = SEL.contribution(study, [a.storm])[0]  # for comparison only: the ranking the replayed storm itself would give
    cand = rk["rows"]
    top_same = set(cand[np.argsort(-same[cand], kind="stable")][:TOP].tolist())
    counts = sorted({n for n in COUNTS if n < n_all} | {n_share, min(TOP, n_all), n_all})
    jobs = [(a.area, a.storm, s, n) for n in counts + list(VARIANTS) for s in ("passive", "passive_street")]
    with get_context("fork").Pool(min(a.workers, len(jobs))) as pool:
        res = pool.map(_one, jobs, chunksize=1)
    out = {"note": RP.NOTE, "area": a.area, "storm": a.storm, "start": "wet",
           "rule": "all roofs of the area (whatever their size) ranked by their mean contribution to the exposed buildings of the area in "
                   "the past storms of the city-wide screen, without the replayed storm; each chosen roof gets an 83 mm blue-green store",
           "ranked_on_storms": rk["storms"], "storm_left_out": a.storm, "roofs_in_area": n_all,
           "roofs_for_80_percent": n_share, "top": min(TOP, n_all),
           "cum_share_of_roof_contribution": [round(float(x), 4) for x in rk["cum_share"]],
           "top_overlap_with_ranking_on_replayed_storm": len(top_same & set(cand[:TOP].tolist())),
           "roof_m2": [round(float(x)) for x in study.roof_m2[cand]],
           "points": [x for x in res if not isinstance(x["roofs"], str)],
           "variants": [x for x in res if isinstance(x["roofs"], str)]}
    r._path(a.area, a.storm, "roof_selection").write_text(json.dumps(out, indent=1, default=float))
    print(f"{a.area}: {n_all} roofs, {n_share} carry 80 %, top {TOP} carry {rk['cum_share'][min(TOP, n_all) - 1]:.0%}; "
          f"overlap of the top {TOP} with the ranking on the replayed storm: {out['top_overlap_with_ranking_on_replayed_storm']}")
    for x in res:
        print(x, flush=True)


if __name__ == "__main__":
    main()
