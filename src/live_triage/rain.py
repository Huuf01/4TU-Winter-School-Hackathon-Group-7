"""Recorded 5-minute rain for the replay.

Input: one wide table per storm, built from Open Data Toronto "rain-gauge-locations-and-precipitation"
(precipitation-data-<year>.csv, one value per gauge and 5-minute interval, mm). Time stamps are kept as in the gauge
file; its readme does not state the time zone.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

STEP_MIN = 5.0  # the gauge interval (readme of the dataset: "five (5) minute increments")
IDW_POWER = 2.0  # as flood_engine/rain.py idw_field and contribution_tracing/trace.py (a PROPOSAL there)
IDW_NEAREST = 6  # as flood_engine/rain.py idw_field (k=6)


class RainTable:
    """5-minute rain per gauge (mm per step) and the gauge positions (EPSG:2952)."""

    def __init__(self, folder: Path, name: str):
        w = pd.read_csv(Path(folder) / f"{name}.csv", index_col=0, parse_dates=True)
        g = pd.read_csv(Path(folder) / "gauges.csv", index_col=0).loc[w.columns]
        self.times = w.index
        self.values = w.to_numpy(dtype="float64")  # steps x gauges, NaN = no record
        self.gauges = list(w.columns)
        self.gx, self.gy = g.x.to_numpy(), g.y.to_numpy()

    def at_points(self, px, py, nearest: int | None = None) -> np.ndarray:
        """Rain per step at points: inverse-distance mean of the gauges that have a record in that step.
        nearest: use only the k gauges nearest to the centre of the points (the flood engine's rule for an area box).
        Returns steps x points, mm per step."""
        px, py = np.atleast_1d(px).astype("float64"), np.atleast_1d(py).astype("float64")
        cols = np.arange(len(self.gauges))
        if nearest:
            cols = np.argsort((self.gx - px.mean()) ** 2 + (self.gy - py.mean()) ** 2)[:nearest]
        d = np.hypot(px[:, None] - self.gx[cols][None, :], py[:, None] - self.gy[cols][None, :])
        w = 1.0 / np.maximum(d, 1.0) ** IDW_POWER  # points x gauges
        v = self.values[:, cols]
        ok = np.isfinite(v)
        num = np.where(ok, v, 0.0) @ w.T  # steps x points
        den = ok.astype("float64") @ w.T
        return np.divide(num, den, out=np.zeros_like(num), where=den > 0)

    def nearest_gauges(self, x: float, y: float, k: int = 3) -> list[dict]:
        d = np.hypot(self.gx - x, self.gy - y)
        return [{"gauge": self.gauges[i], "distance_m": round(float(d[i]))} for i in np.argsort(d)[:k]]


def forecast_next(rain: np.ndarray, steps: int) -> np.ndarray:
    """Rain of the following `steps` steps, per step. In a replay the 'forecast' is the recorded rain that follows:
    a PERFECT forecast. Real forecasts are worse; every output of the replay says so."""
    c = np.concatenate([np.zeros((1,) + rain.shape[1:]), np.cumsum(rain, axis=0)])
    n = len(rain)
    i = np.arange(n)
    return c[np.minimum(i + 1 + steps, n)] - c[i + 1]


def trailing(rain: np.ndarray, steps: int) -> np.ndarray:
    """Rain of the last `steps` steps including the current one, per step."""
    c = np.concatenate([np.zeros((1,) + rain.shape[1:]), np.cumsum(rain, axis=0)])
    i = np.arange(len(rain))
    return c[i + 1] - c[np.maximum(i + 1 - steps, 0)]
