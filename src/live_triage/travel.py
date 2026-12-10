"""Travel time in the sewers for the replay: the sewer load per 5-minute step, with the water delayed on its way down.

The contribution tracing (and sewers.load) adds up the runoff of everything upstream of a pipe as if it arrived at once.
Here every pipe gets a travel time, and the runoff of each pipe reaches a pipe further down only after the travel time
between the two. Everything else stays as in sewers.load: the load of a pipe is the mean flow of the last 60 minutes
against its capacity. flood_engine is not touched; this is an option of the replay.

ASSUMPTIONS (all named in docs/live-triage.md):
- velocity of the FULL pipe from Manning's formula (capacity / cross-section; n = 0.013 as in the engine and the
  tracing); a part-full pipe is slower at low and slightly faster at high filling, which is ignored;
- pipes without a usable diameter or slope get the median velocity of all other pipes;
- pure delay: no damping of the wave, no storage in the pipes, no backwater, no surcharge;
- a pipe's own runoff enters at its upper end; delays are rounded to whole 5-minute steps.
"""
from __future__ import annotations

import numpy as np

from contribution_tracing import trace as T

from . import release as REL
from . import replay as RP
from . import sewers as SW


def pipe_travel_s(net: T.Net) -> np.ndarray:
    """Seconds the water needs through each pipe at the velocity of the full pipe."""
    area = np.pi * (net.d_mm / 1000.0) ** 2 / 4.0
    v = np.where(net.cap_ok & (area > 0), net.cap_m3s / np.where(area > 0, area, 1.0), np.nan)
    v = np.where(np.isfinite(v) & (v > 0), v, np.nanmedian(v))
    return np.nan_to_num(net.len_m) / v


def to_outfall_s(net: T.Net) -> np.ndarray:
    """Seconds from the upper end of each pipe to the end of its path through the network."""
    return net.downstream_sum(pipe_travel_s(net))


def series(study, table, window_start, window_end, lagged: bool = True, step_s: float = 300.0) -> dict:
    """The replay without measures, per step: flow of the last 60 minutes at every pipe (m3/s), with or without travel
    time. Returns {"times", "rain", "acc" (steps x pipes), "lag_steps"}."""
    net = study.net
    storm = RP.load_storm(study, table, window_start, window_end)
    cum = RP.pipe_rain(study, table, storm)
    i0, i1 = storm.i0, storm.i1
    n, k_win = i1 - i0, int(SW.WINDOW_MIN * 60.0 / step_s)
    roofs = RP.start_state(study, storm, None, REL.passive_step, "wet")  # scenario "none": existing green roofs only
    rr = RP.run_roofs(roofs, storm, i0, i1, REL.passive_step)
    q = np.zeros((n, net.n))  # each pipe's own runoff, mean of the last 60 minutes
    acc = np.zeros((n, net.n))
    for k in range(n):
        a = max(k + 1 - k_win, 0)
        L = SW.load(net, cum[k + 1], cum[a], RP.roof_window(study, roofs, rr, a, k), study.recv)
        q[k] = sum(L["q"].values())
        acc[k] = L["acc"]
    lag = np.rint(to_outfall_s(net) / step_s).astype(int)  # steps from each pipe to the end of its path
    if lagged:
        acc[:] = 0.0
        idx = np.arange(net.n)
        for b in range(int(lag.min()), int(lag.max()) + n):  # b: the step at which the water would reach the end of the path
            k = b - lag  # ... which is the runoff of step k at each pipe
            ok = (k >= 0) & (k < n)
            if not ok.any():
                continue
            x = np.zeros(net.n)
            x[ok] = q[k[ok], idx[ok]]
            acc[k[ok], idx[ok]] = net.accumulate(x)[ok]  # at pipe j this is the flow at step b - lag[j]
    return {"times": [str(t.astype("datetime64[m]")) for t in storm.times[i0:i1]],
            "rain": [float(x) for x in storm.rain[i0:i1]], "acc": acc, "lag_steps": lag}


def over_capacity(net: T.Net, acc: np.ndarray) -> np.ndarray:
    """steps x pipes: is the pipe over capacity."""
    return net.cap_ok[None, :] & (acc > net.cap_m3s[None, :])


def ratio(net: T.Net, acc: np.ndarray) -> np.ndarray:
    return np.where(net.cap_ok[None, :], acc / np.where(net.cap_ok, net.cap_m3s, 1.0)[None, :], np.nan)
