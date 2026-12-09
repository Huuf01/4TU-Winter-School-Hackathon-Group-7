"""Rain fields: storm request -> total rain (mm) per 5 m cell, duration, hyetograph."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from . import config as C


@dataclass
class Storm:
    rain_mm: np.ndarray  # total rain per cell over the event, mm
    duration_h: float
    hyetograph: str
    label: str
    source: str


def hyetograph_profile(kind: str, steps: int = 24) -> np.ndarray:
    """Share of the event rain in each of `steps` equal time steps (sums to 1).

    ASSUMPTION: 'chicago', 'front' and 'back' are approximated by a triangle with its
    peak at 40 %, 10 % and 90 % of the duration. Good enough for the one place the
    shape matters here: how much a pipe can take while the peak exceeds its capacity.
    """
    if kind in (None, "uniform"):
        return np.full(steps, 1.0 / steps)
    peak = {"chicago": 0.4, "front": 0.1, "back": 0.9}[kind]
    t = (np.arange(steps) + 0.5) / steps
    w = np.where(t <= peak, t / peak, (1 - t) / (1 - peak))
    return w / w.sum()


def sewer_time_factor(kind: str) -> float:
    """Share of the event runoff a pipe sized to the *mean* inflow can take.

    With uniform rain a pipe whose capacity equals the mean inflow takes everything (1.0);
    with a peaked storm it takes less, because during the peak the inflow exceeds what it
    can carry. Used to scale capacity x duration into a storm-dependent intake volume.
    """
    p = hyetograph_profile(kind)
    mean = 1.0 / len(p)
    return float(np.minimum(p, mean).sum())


def _gaussian(xx, yy, cx, cy, radius_m):
    # radius_m is read as 2 sigma: at the radius the rain is e^-2 = 13.5 % of the centre
    s = radius_m / 2.0
    return np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * s * s))


def cell_centres(transform, shape):
    nr, nc = shape
    xs = transform.c + (np.arange(nc) + 0.5) * transform.a
    ys = transform.f + (np.arange(nr) + 0.5) * transform.e
    return np.meshgrid(xs, ys)


def synthetic_field(xx, yy, total_mm, duration_h, cell=None) -> np.ndarray:
    if not cell:
        return np.full(xx.shape, float(total_mm))
    cx, cy = cell["centre_xy"]
    r = float(cell["radius_m"])
    speed = float(cell.get("track_speed_kmh") or 0.0)
    if speed <= 0:
        return total_mm * _gaussian(xx, yy, cx, cy, r)
    # moving cell: average of the footprint along the track, centred on centre_xy at mid-event
    az = math.radians(float(cell.get("track_azimuth_deg") or 0.0))
    dist = speed * 1000.0 * duration_h  # m travelled
    acc = np.zeros(xx.shape)
    n = 24
    for k in range(n):
        f = (k + 0.5) / n - 0.5
        acc += _gaussian(xx, yy, cx + f * dist * math.sin(az), cy + f * dist * math.cos(az), r)
    return total_mm * acc / n


def idw_field(xx, yy, gauges, power=2.0, k=6) -> np.ndarray:
    gx = np.array([g["x"] for g in gauges])
    gy = np.array([g["y"] for g in gauges])
    gv = np.array([g["total_mm"] for g in gauges], dtype=float)
    ok = np.isfinite(gv)
    gx, gy, gv = gx[ok], gy[ok], gv[ok]
    # the area is small next to the gauge spacing: use the k nearest gauges to the area centre
    cx, cy = xx.mean(), yy.mean()
    near = np.argsort((gx - cx) ** 2 + (gy - cy) ** 2)[:k]
    gx, gy, gv = gx[near], gy[near], gv[near]
    d2 = (xx[..., None] - gx) ** 2 + (yy[..., None] - gy) ** 2
    w = 1.0 / np.maximum(d2, 1.0) ** (power / 2)
    return (w * gv).sum(-1) / w.sum(-1)


def resolve(storm: dict, presets: dict, xx, yy) -> Storm:
    """Turn the contract's `storm` object into a rain field."""
    pid = storm.get("preset_id")
    hyeto = storm.get("hyetograph")
    if pid and pid != "synthetic":
        p = presets.get(pid)
        if p is None:
            raise ValueError(f"unknown preset_id {pid!r}; known: {sorted(presets)}")
        meta = C.HISTORICAL[pid]
        dur = float(storm.get("duration_h") or meta["duration_h"])
        field = idw_field(xx, yy, p["gauges"])
        if storm.get("total_mm") is not None:  # override: rescale so the area mean equals total_mm
            field = field * float(storm["total_mm"]) / field.mean()
        return Storm(field, dur, hyeto or meta["hyetograph"], p["name"],
                     f"{p['source']}; duration: {meta['duration_source']}")
    if storm.get("total_mm") is None or not storm.get("duration_h"):
        raise ValueError("a synthetic storm needs total_mm and duration_h")
    dur = float(storm["duration_h"])
    field = synthetic_field(xx, yy, float(storm["total_mm"]), dur, storm.get("cell"))
    return Storm(field, dur, hyeto or "uniform", "synthetic", "request parameters")
