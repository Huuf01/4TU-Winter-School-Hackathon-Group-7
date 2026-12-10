"""Roof stores and the valve interface (no data needed)."""
import sys
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from live_triage import release, roofs as R  # noqa: E402
from live_triage.rain import forecast_next, trailing  # noqa: E402


def make(types):
    return R.Roofs([f"b{i}" for i in range(len(types))], [100.0] * len(types), types)


def test_water_balance_closes():
    r = make(["green", "blue_green", "cistern", "blue"])
    r.valve[:] = "closed"
    tot_in = tot_out = 0.0
    for mm in [0, 5, 30, 60, 40, 0, 0]:
        o = r.step(float(mm), 5.0)
        tot_in += mm
        tot_out += o["overflow"] + o["released"]
    drying = 4 * 0  # drying and cistern emptying are small here; check with a bound instead of exactly
    assert np.all(r.stored <= r.capacity + 1e-9)
    assert np.all(tot_out + r.stored <= tot_in + 1e-9 + drying)
    assert np.all(tot_out + r.stored >= tot_in - 0.5)  # at most the little that dried or left the cistern


def test_closed_valve_holds_open_valve_drains_in_24h():
    r = make(["blue_green"])
    r.valve[:] = "closed"
    r.step(83.0, 5.0)
    assert abs(r.crate[0] - 71.0) < 1e-9 and r.step(0.0, 5.0)["released"][0] == 0.0
    r.valve[:] = "open"
    out = sum(r.step(0.0, 5.0)["released"][0] for _ in range(int(R.DRAIN_OPEN_H * 12)))
    assert abs(out - 71.0) < 1e-6 and r.crate[0] < 1e-6


def test_full_roof_overflows():
    r = make(["green"])
    assert r.step(20.0, 5.0)["overflow"][0] == 0.0
    assert abs(r.step(10.0, 5.0)["overflow"][0] - 10.0) < 0.01


def test_placeholder_holds_in_rain_and_releases_after_a_dry_hour():
    r = make(["blue_green", "green"])
    t0 = datetime(2024, 7, 16, 8, 0)
    d = release.release_step(t0, 2.0, 10.0, r.as_dicts())
    assert d[0]["valve"] == "closed"
    r.take_valves(d)
    d = release.release_step(t0 + timedelta(minutes=30), 0.0, 0.0, r.as_dicts())
    assert d[0]["valve"] == "closed"  # dry for 30 minutes only
    r.take_valves(d)
    d = release.release_step(t0 + timedelta(minutes=65), 0.0, 0.0, r.as_dicts())
    assert d[0]["valve"] == "open"
    d = release.release_step(t0 + timedelta(minutes=70), 0.0, 3.0, d)
    assert d[0]["valve"] == "closed"  # rain forecast: hold
    r.take_valves(d)
    assert r.valve[1] == "closed"  # a green roof has no valve


def test_another_model_can_replace_the_placeholder():
    def always_open(t, rain_now_mm, forecast_mm_next_h, roofs):
        for x in roofs:
            x["valve"] = "open"
            x["note"] = "mine"
        return roofs
    r = make(["blue_green"])
    r.take_valves(always_open(None, 0, 0, r.as_dicts()))
    assert r.valve[0] == "open" and r.as_dicts()[0]["note"] == "mine"


def test_forecast_and_trailing_windows():
    x = np.array([0, 1, 2, 3, 0, 0], dtype=float)
    assert forecast_next(x, 2).tolist() == [3, 5, 3, 0, 0, 0]
    assert trailing(x, 2).tolist() == [0, 1, 3, 5, 3, 0]
