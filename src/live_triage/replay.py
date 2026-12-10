"""Replay of a recorded storm in 5-minute steps for one study area, in four scenarios.

    none      no measures (existing green roofs only)
    passive   roofs with stores, outlets always in the slow-release position (no control)
    smart     the same roofs, valves set by the release model (PLACEHOLDER until GRO-17, live_triage/release.py)
    smart_street  smart roofs plus street measures chosen with the flood engine (live_triage/street.py)

A REPLAY of recorded rain, not live data: Toronto publishes the gauge files monthly and no sewer sensor data are open.
The "forecast" in the replay is the recorded rain of the next hour (a perfect forecast).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from contribution_tracing.trace import scs_runoff_mm
from flood_engine import config as C

from . import rain as RN
from . import release as REL
from . import roofs as RF
from . import surface as S
from .area import StudyArea

SCENARIOS = ("none", "passive", "smart", "smart_street")
FORECAST_MIN = 60.0  # the interface gives the release model the forecast for the next hour (GRO-17 comment, 10 Dec 2026)


@dataclass
class Storm:
    """The recorded rain at the area, cut into the days before (to find how full the roofs are when the storm starts)
    and the storm window (the replay itself)."""
    times: np.ndarray  # all steps, numpy datetime64
    rain: np.ndarray  # mm per step at the area
    i0: int  # first step of the storm window
    i1: int  # one past its last step
    step_min: float = RN.STEP_MIN
    gauges: list = field(default_factory=list)

    @property
    def forecast(self):
        return RN.forecast_next(self.rain, int(FORECAST_MIN / self.step_min))


def load_storm(study: StudyArea, table: RN.RainTable, window_start, window_end) -> Storm:
    """Rain at the area: inverse-distance mean of the six gauges nearest to its centre (the flood engine's rule)."""
    r = table.at_points(np.array([study.centre[0]]), np.array([study.centre[1]]), nearest=RN.IDW_NEAREST)[:, 0]
    t = table.times.to_numpy()
    i0, i1 = int(np.searchsorted(t, np.datetime64(window_start))), int(np.searchsorted(t, np.datetime64(window_end)))
    return Storm(t, r, i0, i1, gauges=table.nearest_gauges(*study.centre, k=RN.IDW_NEAREST))


def make_roofs(study: StudyArea, programme: str | None) -> RF.Roofs:
    """Roofs with a store. programme None = existing green roofs only."""
    b = study.a.buildings
    if programme is None:
        types = {i: "green" for i in np.flatnonzero(b["existing_green_roof"].astype(bool).to_numpy())}
    else:
        types = RF.programme(b, study.eligible, study.inside, programme)
    idx = np.array(sorted(types), dtype=np.int64)
    r = RF.Roofs(study.bldg_id[idx], study.roof_m2[idx], [types[i] for i in idx], b["existing_green_roof"].astype(bool).to_numpy()[idx])
    r.rows = idx  # row of each roof in the bundle's building table
    return r


def run_roofs(roofs: RF.Roofs, storm: Storm, a: int, b: int, release_fn) -> dict:
    """Steps a..b-1: ask the release model for the valves, then do the water balance. Roof inflow is the rain after
    the wetting loss the engine applies to roofs (curve number 98, counted from step a). Returns arrays steps x roofs."""
    fc = storm.forecast
    p = np.concatenate([[0.0], np.cumsum(storm.rain[a:b])])
    q = scs_runoff_mm(p, C.CN_ROOF)
    n = b - a
    m = len(roofs.type)
    to_sewer, stored, valve_open = np.zeros((n, m)), np.zeros((n, m)), np.zeros((n, m), bool)
    over, rel = np.zeros((n, m)), np.zeros((n, m))
    for k in range(n):
        t = storm.times[a + k].astype("datetime64[s]").item()
        roofs.take_valves(release_fn(t, float(storm.rain[a + k]), float(fc[a + k]), roofs.as_dicts()))
        o = roofs.step(float(q[k + 1] - q[k]), storm.step_min)
        to_sewer[k], stored[k], valve_open[k] = o["to_sewer"], roofs.stored, roofs.valve != "closed"
        over[k], rel[k] = o["overflow"] * roofs.to_sewer, o["released"] * roofs.to_sewer
    return {"to_sewer": to_sewer, "stored": stored, "valve_open": valve_open, "inflow": np.diff(q),
            "overflow_sewer": over, "released_sewer": rel}


def roof_window(study: StudyArea, roofs: RF.Roofs, rr: dict, a: int, k: int):
    """What each roof with a store sent to the sewer in steps a..k, for live_triage.sewers.load.
    Returns (overflow share, release mm) per tracing building, NaN for roofs without a store. The overflow is given as
    a share of the roof's inflow in the window, so that a full roof counts exactly like a roof without a store at the
    rain of its own pipe; water let out by a valve is added in mm."""
    n_t = len(study.net.bx)
    share, rel = np.full(n_t, np.nan), np.zeros(n_t)
    tb = study.b_tbldg[roofs.rows]
    ok = tb >= 0
    inflow = float(rr["inflow"][a:k + 1].sum())
    sh = rr["overflow_sewer"][a:k + 1].sum(0) / inflow if inflow > 0 else np.zeros(len(tb))
    share[tb[ok]] = np.clip(sh[ok], 0.0, 1.0)
    rel[tb[ok]] = rr["released_sewer"][a:k + 1].sum(0)[ok]
    return share, rel


def start_state(study: StudyArea, storm: Storm, programme: str | None, release_fn, start: str) -> RF.Roofs:
    """Roofs at the first step of the storm window. start "dry": every store empty. start "wet": the stores as the
    recorded rain of the days before leaves them (all steps of the table before the window, starting empty)."""
    r = make_roofs(study, programme)
    if start == "wet" and storm.i0 > 0:
        run_roofs(r, storm, 0, storm.i0, release_fn)
    elif start not in ("dry", "wet"):
        raise ValueError("start must be 'dry' or 'wet'")
    return r


def held_per_building(study: StudyArea, roofs: RF.Roofs, stored_now: np.ndarray, stored_start: np.ndarray) -> np.ndarray:
    """Water of this storm held on each building's roof (mm), for the flood engine: what the store gained since the
    storm window began."""
    out = np.zeros(study.n_bldg)
    out[roofs.rows] = np.maximum(stored_now - stored_start, 0.0)
    return out
