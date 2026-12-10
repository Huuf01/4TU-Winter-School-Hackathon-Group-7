"""Sewer load for a time window, with the tables of the contribution tracing (GRO-9, docs/contribution-tracing.md).

The same arithmetic as contribution_tracing.trace.run, for the runoff of ONE window (the last 60 minutes of a replay
step) and with roof outflow given per building, so that roofs with stores count with what they really let go.
Screening arithmetic without hydraulics: no surcharge, backwater or travel time.
"""
from __future__ import annotations

import numpy as np

from contribution_tracing import trace as T

WINDOW_MIN = T.PEAK_MIN  # 60 minutes: the window the tracing compares pipes with (a PROPOSAL there)
KINDS = ("roof", "road", "paved", "perv")


def window_runoff_mm(p_now, p_before, cn):
    """Runoff generated in the window: curve-number runoff of the rain so far minus that of the rain before the window."""
    return T.scs_runoff_mm(p_now, cn) - T.scs_runoff_mm(p_before, cn)


def load(net: T.Net, p_now, p_before, roof=None, recv=None, window_min: float = WINDOW_MIN, cap_extra=None) -> dict:
    """p_now, p_before: rain since the start of the storm at every pipe, now and one window ago (mm).
    roof: None, or (overflow share, release mm) per tracing building from replay.roof_window: the share of the roof's
    runoff in the window that overflowed (NaN = a roof without a store, all of it runs off, curve number 98 as in the
    tracing) and the water a valve let out (mm over the roof). recv: mask of buildings that count as receivers.
    cap_extra: extra capacity per pipe (m3/s) from relief sewers; the relieved pipe carries more, the flow that
    arrives further downstream is not reduced (a conservative reading of the engine's relief sewer)."""
    qi = window_runoff_mm(p_now, p_before, T.CN_IMPERVIOUS)
    qp = window_runoff_mm(p_now, p_before, T.CN_PERVIOUS)
    b_mm = qi[np.maximum(net.bpipe, 0)]
    if roof is not None:
        share, rel = roof
        b_mm = np.where(np.isfinite(share), b_mm * np.nan_to_num(share) + rel, b_mm)
    b_m3 = b_mm * net.bfp / 1000.0 * net.bhas
    v = {"roof": np.bincount(net.bpipe[net.bhas], weights=b_m3[net.bhas], minlength=net.n),
         "road": qi * net.a_road / 1000.0, "paved": qi * net.a_paved / 1000.0, "perv": qp * net.a_perv / 1000.0}  # m3 in the window
    sec = window_min * 60.0
    q = {k: x / sec for k, x in v.items()}  # m3/s, mean over the window
    acc = net.accumulate(sum(q.values()))
    cap = net.cap_m3s if cap_extra is None else net.cap_m3s + cap_extra
    ratio = np.where(net.cap_ok, acc / np.where(net.cap_ok, cap, 1.0), np.nan)
    sev = np.where(net.cap_ok & (acc > cap), 1.0 - cap / np.maximum(acc, 1e-12), 0.0)
    nb = net.n_bld if recv is None else np.bincount(net.bpipe[recv & net.bhas], minlength=net.n)
    exposed = nb * sev
    w = np.divide(exposed, acc, out=np.zeros(net.n), where=acc > 0)
    d = net.downstream_sum(w)  # exposed buildings per m3/s released at this pipe
    b_sev = sev[np.maximum(net.bpipe, 0)] * net.bhas
    return {"v": v, "q": q, "acc": acc, "ratio": ratio, "sev": sev, "exposed": exposed, "d": d,
            "attr": {k: float((q[k] * d).sum()) for k in KINDS},
            "b_sev": b_sev if recv is None else b_sev * recv,
            "b_attr": b_m3 / sec * d[np.maximum(net.bpipe, 0)] * net.bhas}


def relief_capacity(net: T.Net, placed: list[dict]) -> np.ndarray:
    """Extra capacity per tracing pipe from the engine's placed relief sewers (same Toronto asset id in both tables)."""
    extra = np.zeros(net.n)
    ids = {str(a): i for i, a in enumerate(net.asset)}
    for x in placed or []:
        if x.get("type") == "sewer_relief" and str(x["pipe_id"]) in ids:
            extra[ids[str(x["pipe_id"])]] += float(x["added_capacity_m3s"])
    return extra
