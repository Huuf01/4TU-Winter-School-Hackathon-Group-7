"""Inflow from upstream of the area box (GRO-11, check 2)."""

import time

import numpy as np
import pytest
from conftest import write_bundle
from test_physics import UNIFORM, balance_closes, bowl

from flood_engine import upstream as U
from flood_engine.engine import load_area, simulate

STORM = UNIFORM(200)  # heavy, 2 h uniform: every inlet runs full;: time factor 1, so capacity volume = capacity_m3s x 7200 s
SEC = 2 * 3600.0

# three storm pipes in a chain P0 -> P1 -> P2 (manholes MA -> MB -> MC -> MD) near the bowl bottom, on separate cells
CHAIN = [
    {"d_mm": 150, "slope": 0.005, "line": [(36, 36), (39, 39)], "us": "MA", "ds": "MB"},
    {"d_mm": 225, "slope": 0.005, "line": [(51, 51), (54, 54)], "us": "MB", "ds": "MC"},
    {"d_mm": 300, "slope": 0.005, "line": [(66, 66), (69, 69)], "us": "MC", "ds": "MD"},
]


@pytest.fixture
def toy(tmp_path):
    return load_area("toy", write_bundle(tmp_path, bowl(), buildings=[{"box": (0, 0, 5, 5), "roof": 20.0}], pipes=CHAIN))


def cap_vol(a, pid):
    return float(a.pipes.set_index("pipe_id").loc[pid, "capacity_m3s"]) * SEC


def intake_vol(a, pid):
    return float(a.pipes.set_index("pipe_id").loc[pid, "intake_m3s"]) * SEC


def test_no_inflow_gives_exactly_the_old_result(toy):
    none = np.zeros(1)
    old = simulate(toy, STORM, none)
    for empty in (None, []):
        new = simulate(toy, STORM, none, boundary_inflows=empty)
        assert np.array_equal(new.depth, old.depth)
        assert new.balance["sewer_m3"] == old.balance["sewer_m3"]


def test_inflow_takes_room_from_the_street_inlets_of_the_receiving_pipe(toy):
    none = np.zeros(1)
    dry = simulate(toy, STORM, none)
    assert dry.pipe_overloaded.all()  # all inlets full without inflow: any lost room shows 1:1
    v = 0.5 * cap_vol(toy, "P0")
    wet = simulate(toy, STORM, none, boundary_inflows=[{"pipe_id": "P0", "volume_m3": v}])
    assert dry.balance["sewer_m3"] - wet.balance["sewer_m3"] == pytest.approx(v, rel=1e-6)
    assert wet.balance["stored_m3"] > dry.balance["stored_m3"]
    assert wet.balance["boundary_inflow_m3"] == pytest.approx(v)
    assert wet.balance["boundary_surcharge_m3"] == 0
    # the inflow is carried on: it adds to what every pipe downstream conveys
    assert (dry.pipe_load["own_m3"] - wet.pipe_load["own_m3"])[0] == pytest.approx(v, rel=1e-6)
    assert wet.pipe_load["conveyed_m3"] == pytest.approx(dry.pipe_load["conveyed_m3"], rel=1e-6)  # own -v, inflow +v
    assert balance_closes(wet)


def test_inflow_beyond_the_receiving_pipes_inlet_room_takes_room_downstream(toy):
    none = np.zeros(1)
    dry = simulate(toy, STORM, none)
    room1 = intake_vol(toy, "P1")
    v = room1 + 0.5 * cap_vol(toy, "P0")  # fits in P1 (capacity) but exceeds its own inlet room
    assert 0.5 * cap_vol(toy, "P0") < intake_vol(toy, "P2")
    assert v < cap_vol(toy, "P1")
    wet = simulate(toy, STORM, none, boundary_inflows=[{"pipe_id": "P1", "peak_m3s": v / SEC}])
    assert dry.balance["sewer_m3"] - wet.balance["sewer_m3"] == pytest.approx(v, rel=1e-6)
    own_drop = dry.pipe_load["own_m3"] - wet.pipe_load["own_m3"]
    assert own_drop[0] == pytest.approx(0, abs=1e-6)  # upstream pipe untouched
    assert own_drop[1] == pytest.approx(room1, rel=1e-6)
    assert own_drop[2] == pytest.approx(v - room1, rel=1e-6)
    assert balance_closes(wet)


def test_inflow_above_pipe_capacity_comes_up_at_the_inlets(toy):
    none = np.zeros(1)
    c0 = cap_vol(toy, "P0")
    wet = simulate(toy, STORM, none, boundary_inflows=[{"pipe_id": "P0", "volume_m3": 3 * c0}])
    assert wet.balance["boundary_surcharge_m3"] == pytest.approx(2 * c0, rel=1e-6)
    assert wet.pipe_load["conveyed_m3"][0] == pytest.approx(c0, rel=1e-6)  # the pipe carries no more than full bore
    assert balance_closes(wet)


def test_unknown_pipe_is_ignored(toy):
    none = np.zeros(1)
    dry = simulate(toy, STORM, none)
    wet = simulate(toy, STORM, none, boundary_inflows=[{"pipe_id": "NOPE", "volume_m3": 1e6}])
    assert np.array_equal(wet.depth, dry.depth)


@pytest.mark.skipif(not U.available(), reason="data/citywide/tracing/network.npz not present")
@pytest.mark.parametrize("preset", ["hist-2013-07-08", "hist-2024-07-16"])
def test_area1_with_tracing_inflow_is_fast_never_drier_and_balanced(area1, preset):
    storm = {"preset_id": preset}
    none = np.zeros(len(area1.buildings))
    U.inflows(area1, storm)  # warm the one-off load of the city network
    t = time.perf_counter()
    items = U.inflows(area1, storm)
    wet = simulate(area1, storm, none, boundary_inflows=items)
    elapsed = time.perf_counter() - t
    dry = simulate(area1, storm, none)
    assert elapsed < 2.0, elapsed
    assert 30 <= len(items) <= 60  # 46 receiving pipes in the July 2013 check (44 before the junction fix, GRO-12)
    assert all(x["peak_m3s"] <= x["uncapped_peak_m3s"] + 1e-9 for x in items)
    assert (wet.depth >= dry.depth - 1e-9).all()
    assert wet.balance["stored_m3"] > dry.balance["stored_m3"]
    assert balance_closes(wet)


@pytest.mark.skipif(not U.available(), reason="data/citywide/tracing/network.npz not present")
def test_api_option_and_explicit_list_follow_the_contract(engine):
    from flood_engine.service import RESPONSE_V

    base = {"area": "area1", "storm": {"preset_id": "hist-2013-07-08"}}
    off = engine.simulate({**base, "options": {"return_grid": False}})
    on = engine.simulate({**base, "options": {"return_grid": False, "upstream_inflow": True}})
    RESPONSE_V.validate(on)
    assert off["boundary_inflows"] == [] and len(on["boundary_inflows"]) > 0
    assert on["water_balance_m3"]["boundary_inflow_m3"] > 0
    assert on["kpis"]["flooded_area_m2"] >= off["kpis"]["flooded_area_m2"]
    assert on["elapsed_s"] < 2.0
    # the same list sent explicitly gives the same result
    again = engine.simulate({**base, "options": {"return_grid": False}, "boundary_inflows": on["boundary_inflows"]})
    assert again["kpis"]["flooded_area_m2"] == pytest.approx(on["kpis"]["flooded_area_m2"], rel=1e-3)
    bad = engine.simulate({**base, "options": {"return_grid": False}, "boundary_inflows": [{"pipe_id": "NOPE", "peak_m3s": 1}]})
    assert any("NOPE" in w for w in bad["warnings"])
