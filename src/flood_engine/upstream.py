"""Inflow from upstream of the area box (GRO-11), from the city-wide contribution tracing (GRO-9).

The tracing network (`data/citywide/tracing/network.npz`) holds every storm and combined pipe of Toronto with the
same asset ids as the area bundle. For a storm, this module puts the engine's own rain field (same gauges or
synthetic cell, evaluated at every city pipe) through `contribution_tracing.trace.boundary_inflows`, which returns
what flows into the box per receiving area pipe. `engine.simulate(..., boundary_inflows=...)` then routes it.
"""
from __future__ import annotations

import importlib.util
import math
from pathlib import Path

import numpy as np

from . import rain as R
from .engine import REPO, Area

NET_DIR = REPO / "data" / "citywide" / "tracing"
_TRACE = None
_NET = {}


def _trace():
    """contribution_tracing/trace.py, loaded by path (its name clashes with the standard library's `trace`)."""
    global _TRACE
    if _TRACE is None:
        spec = importlib.util.spec_from_file_location("contribution_tracing_trace", REPO / "src" / "contribution_tracing" / "trace.py")
        _TRACE = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_TRACE)
    return _TRACE


def available(net_dir: Path = NET_DIR) -> bool:
    return (net_dir / "network.npz").exists()


def net(net_dir: Path = NET_DIR):
    if net_dir not in _NET:
        _NET[net_dir] = _trace().Net(net_dir)
    return _NET[net_dir]


def peak_hour_share(kind: str, duration_h: float) -> float:
    """Share of the event rain that falls in the wettest 60 minutes, from the engine's hyetograph shape."""
    if duration_h <= 1.0:
        return 1.0
    p = R.hyetograph_profile(kind, 240)
    w = max(1, int(round(240 / duration_h)))
    return float(np.convolve(p, np.ones(w), "valid").max())


def rain_at(storm: dict, presets: dict, x, y):
    """Event total (mm), duration (h) and hyetograph at points x, y, by the engine's own rain rules (rain.resolve)."""
    st = R.resolve(storm, presets, np.asarray(x)[None, :], np.asarray(y)[None, :])
    return st.rain_mm[0], st.duration_h, st.hyetograph


def inflows(area: Area, storm: dict, net_dir: Path = NET_DIR) -> list[dict]:
    """Boundary inflows for this area and storm: [{"pipe_id", "peak_m3s", "volume_m3", ...}]."""
    n = net(net_dir)
    key = ("upstream_cols", net_dir)
    if key not in area.cache:  # only pipes upstream of the box carry water into it: evaluate the rain there only
        T = _trace()
        out, _ = T.entry_links(n, area.pipes["pipe_id"].astype(str))
        mark = np.zeros(n.n)
        mark[out] = 1.0
        area.cache[key] = n.downstream_sum(mark) > 0
    up = area.cache[key]
    p = np.zeros(n.n)
    total, dur, kind = rain_at(storm, area.presets, n.px[up], n.py[up])
    p[up] = total
    pk = p * peak_hour_share(kind, dur)
    return _trace().boundary_inflows(n, p, pk, area.pipes["pipe_id"].astype(str), storm_s=dur * 3600.0,
                                     time_factor=R.sewer_time_factor(kind))
