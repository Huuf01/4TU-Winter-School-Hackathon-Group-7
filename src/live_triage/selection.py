"""Which roofs get a store: the roofs of the area ranked by what they contribute to the overloaded sewers.

The contribution of a roof is the tracing's attribution (contribution_tracing.trace.run, `b_attr`): the exposed
buildings inside the drainage area that the roof's peak-hour runoff accounts for, on the pipes downstream of it.
It is averaged over the past storms of the city-wide screen (data/citywide/rain_gauge_features.csv), WITHOUT the storm
that is replayed: roofs are built before the storm, so the ranking must not know it. Screening arithmetic without
hydraulics, as the tracing itself (docs/contribution-tracing.md).

Programme strings (PROPOSALS, like the other roof programmes):
    "by_contribution:50"    the 50 roofs with the largest contribution
    "by_contribution:80%"   as many roofs, from the top, as carry 80 % of the contribution of all roofs of the area
Candidates: every roof inside the drainage area without an existing green roof, whatever its size (the team's decision
of 10 Dec 2026; see roofs.programme, kind "all_roofs").
"""
from __future__ import annotations

import numpy as np

from contribution_tracing import trace as T

KIND = "by_contribution"


def storms(screen) -> list[str]:
    import pandas as pd
    return sorted(pd.read_csv(screen / "rain_gauge_features.csv", usecols=["storm"]).storm.unique())


def contribution(study, names: list[str]) -> tuple[np.ndarray, dict]:
    """Mean contribution per bundle building over the named storms, and per storm the exposed buildings in the area."""
    net, screen = study.net, study.data_dir / "citywide"
    tot, per = np.zeros(len(net.bx)), {}
    for s in names:
        p, pk = T.rain_replay(screen, s, net.px, net.py)
        r = T.run(net, p, pk, study.recv)
        tot += r["b_attr"]
        per[s] = round(float(r["exposed"].sum()), 1)
    j = np.flatnonzero(study.t_bldg >= 0)  # a bundle building can have several roof parts in the tracing
    return np.bincount(study.t_bldg[j], weights=tot[j] / max(len(names), 1), minlength=study.n_bldg), per


def rank(study, leave_out: str | None = None) -> dict:
    """The roofs inside the drainage area, largest contribution first. Cached on the study area."""
    cache = study.__dict__.setdefault("_roof_rank", {})
    if leave_out not in cache:
        names = [s for s in storms(study.data_dir / "citywide") if s != leave_out]
        c, per = contribution(study, names)
        cand = np.flatnonzero(study.inside & ~study.a.buildings["existing_green_roof"].astype(bool).to_numpy())
        order = cand[np.argsort(-c[cand], kind="stable")]
        v = c[order]
        cache[leave_out] = {"rows": order, "value": v, "cum_share": np.cumsum(v) / v.sum() if v.sum() > 0 else np.zeros(len(v)),
                            "storms": per, "left_out": leave_out}
    return cache[leave_out]


def count(rk: dict, arg: str) -> int:
    """"50" -> 50 roofs; "80%" -> the smallest number of roofs that carries 80 % of the contribution."""
    arg = str(arg).strip()
    if arg.endswith("%"):
        share = float(arg[:-1]) / 100.0
        if not 0.0 <= share <= 1.0:
            raise ValueError("share must be between 0% and 100%")
        return len(rk["rows"]) if share >= 1.0 else int(np.searchsorted(rk["cum_share"], share - 1e-12) + 1) if share > 0 else 0
    n = int(arg)
    if n < 0:
        raise ValueError("number of roofs must not be negative")
    return min(n, len(rk["rows"]))


def describe(rk: dict, n: int, programme: str) -> dict:
    return {"rule": programme, "roofs_with_new_store": n, "roofs_in_area": int(len(rk["rows"])),
            "share_of_roof_contribution": round(float(rk["cum_share"][n - 1]), 3) if n > 0 else 0.0,
            "ranked_on_storms": list(rk["storms"]), "storm_left_out": rk["left_out"]}
