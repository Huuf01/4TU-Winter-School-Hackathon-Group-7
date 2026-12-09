"""Drainage areas: the arithmetic shared by the profiles and the /trace endpoint. Needs numpy and pandas only.

Everything here works on the tables of contribution_tracing (network.npz) and on areas.npz (the area of every pipe).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from contribution_tracing import trace as T  # noqa: E402

KINDS = ("roof", "road", "paved", "perv")  # roofs, roads, other paved ground, unpaved ground
LABEL = {"roof": "roofs", "road": "roads", "paved": "other_paved", "perv": "unpaved"}
DESIGN_STORM = (80.0, 120.0)  # mm, min. DECISION Philipp 9 Dec 2026 (W-E14); inside the range the screen was trained on (data/citywide/synthetic/block80_120min.json)
COMBINED_FROM = 0.5  # PROPOSAL: an area counts as "combined" when at least half of its street-water sewer length is combined sewer


def attribute(net: T.Net, r: dict, nb_pipe: np.ndarray):
    """Share the exposed buildings of a set of receivers out among everything upstream.

    nb_pipe: receiver buildings per pipe. Returns the exposed buildings per pipe, the contribution of every pipe's
    subcatchment by surface kind, and d (exposed buildings per m3/s of peak flow released at a pipe)."""
    exposed = nb_pipe * r["sev"]
    w = np.divide(exposed, r["acc"], out=np.zeros(net.n), where=r["acc"] > 0)
    d = net.downstream_sum(w)
    return exposed, {k: r["q"][k] * d for k in KINDS}, d


def shares(v: dict) -> dict:
    tot = sum(float(v[k]) for k in KINDS)
    return {LABEL[k]: (round(float(v[k]) / tot, 3) if tot > 0 else None) for k in KINDS}


def type_of(roof, road, paved, perv):
    """Type of an area: the surface kind that contributes most to the load on its overloaded pipes (PROPOSAL, no
    source; one rule without a threshold). Returns the leading kind, the two-way reading (roof-dominated or
    street/ground-dominated) and the lead over the second kind in percentage points."""
    v = {"roofs": roof, "roads": road, "other paved": paved, "unpaved": perv}
    if roof is None or any(x is None or np.isnan(x) for x in v.values()):
        return "none", "no overload", np.nan
    o = sorted(v, key=v.get, reverse=True)
    return o[0], ("roof-dominated" if o[0] == "roofs" else "street/ground-dominated"), round(100 * (v[o[0]] - v[o[1]]), 1)
