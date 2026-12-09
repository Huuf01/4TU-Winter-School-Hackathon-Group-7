"""Physics checks: water balance, ponding, sewer capacity, monotonicity, roof measures (GRO-2 AC 1 and 3)."""

import math

import numpy as np
import pytest
from conftest import write_bundle

from flood_engine import config as C
from flood_engine.engine import load_area, manning_full_m3s, simulate

UNIFORM = lambda mm, h=2.0: {"total_mm": mm, "duration_h": h, "hyetograph": "uniform"}


def bowl(n=21, depth=1.0):
    r = np.hypot(*np.meshgrid(np.arange(n) - n // 2, np.arange(n) - n // 2))
    z = 10.0 + depth * (r / r.max())
    z[0, :] = z[-1, :] = z[:, 0] = z[:, -1] = 12.0  # rim higher than the inside: a closed bowl
    return z


def balance_closes(run, tol=1e-6):
    """Rain splits into losses, roof storage and runoff; runoff is routed into sewers, ponds or out of the area.
    The routing part is the real check: it is summed from the solver's own outputs (stored = ponded depths)."""
    b = run.balance
    split = b["losses_m3"] + b["roof_retained_m3"] + b["runoff_m3"]
    routed = b["sewer_m3"] + b["stored_m3"] + b["outflow_m3"] + b["intervention_storage_m3"] + b["relief_sewer_m3"]
    scale = max(b["rain_m3"], 1.0)
    street = b["runoff_m3"] + b.get("boundary_surcharge_m3", 0.0)  # GRO-11: inflow that comes up at the inlets
    return abs(split - b["rain_m3"]) <= tol * scale and abs(routed - street) <= tol * scale


def test_bowl_ponds_at_the_lowest_point_and_balance_closes(tmp_path):
    root = write_bundle(tmp_path, bowl(), buildings=[{"box": (0, 0, 5, 5), "roof": 20.0}])
    a = load_area("toy", root)
    run = simulate(a, UNIFORM(50), np.zeros(1), sewer_capacity=True)
    d = run.depth
    centre = np.unravel_index(np.argmax(d), d.shape)
    assert centre == (10, 10)
    assert d[10, 10] > d[10, 15] >= 0
    assert balance_closes(run)
    assert run.balance["stored_m3"] > 0
    # 21 x 21 cells x 25 m2 x 50 mm, all paved: about 551 m3 of rain
    assert run.balance["rain_m3"] == pytest.approx(21 * 21 * 25 * 0.05, rel=1e-6)


def test_manning_full_pipe_matches_hand_calculation():
    # 600 mm concrete pipe at 0.5 %: A = 0.2827 m2, R = 0.15 m, Q = A R^(2/3) S^(1/2) / n
    hand = 0.28274 * 0.15 ** (2 / 3) * math.sqrt(0.005) / 0.013
    assert manning_full_m3s(np.array([0.6]), np.array([0.005]), 0.013)[0] == pytest.approx(hand, rel=1e-3)


def test_runoff_above_pipe_capacity_stays_on_the_surface(tmp_path):
    z = bowl()
    pipe = {"d_mm": 150, "slope": 0.005, "line": [(50, 50), (55, 55)], "flow_type": "Storm"}  # inlet at the bowl bottom
    root = write_bundle(tmp_path, z, buildings=[{"box": (0, 0, 5, 5), "roof": 20.0}], pipes=[pipe])
    a = load_area("toy", root)
    dry = simulate(a, UNIFORM(50), np.zeros(1), sewer_capacity=True)
    q = manning_full_m3s(np.array([0.15]), np.array([0.005]), C.MANNING_N)[0]
    assert dry.balance["sewer_m3"] == pytest.approx(q * 2 * 3600, rel=1e-6)  # pipe ran full the whole storm
    assert dry.pipe_overloaded.all()
    assert dry.balance["stored_m3"] > 0  # the rest stays on the street
    assert balance_closes(dry)


def test_combined_and_separate_sewers_are_flagged_and_only_surface_pipes_take_runoff(area1):
    p = area1.pipes
    assert p["combined_sewer"].sum() == (p["flow_type"] == "Combined").sum() > 0
    assert (p.loc[~p["accepts_surface_runoff"], "intake_m3s"] == 0).all()
    assert (p.loc[p["flow_type"] == "SAN", "accepts_surface_runoff"] == False).all()  # noqa: E712
    assert area1.cell_intake_m3s.sum() > 0


def test_area1_water_balance_closes(area1):
    run = simulate(area1, UNIFORM(80), np.zeros(len(area1.buildings)))
    assert balance_closes(run)


@pytest.mark.parametrize("sewer", [True, False])
def test_more_rain_never_less_flooding(area1, sewer):
    none = np.zeros(len(area1.buildings))
    vols, areas = [], []
    for mm in (20, 40, 60, 80, 100, 140):
        run = simulate(area1, UNIFORM(mm), none, sewer_capacity=sewer)
        vols.append(run.balance["stored_m3"])
        areas.append(int((run.depth >= C.FLOODED_DEPTH_M).sum()))
    assert all(b >= a - 1e-6 for a, b in zip(vols, vols[1:])), vols
    assert all(b >= a for a, b in zip(areas, areas[1:])), areas
    assert vols[-1] > vols[0]


def test_roof_measures_reduce_runoff_and_ponding(area1):
    none = np.zeros(len(area1.buildings))
    blue = np.full(len(area1.buildings), C.ROOF_MEASURES["blue_roof"]["storage_mm"])
    storm = UNIFORM(79, 3)
    before = simulate(area1, storm, none)
    after = simulate(area1, storm, blue)
    leaving = lambda r: r.balance["stored_m3"] + r.balance["outflow_m3"] + r.balance["sewer_m3"]
    assert after.balance["roof_retained_m3"] > 0
    assert leaving(after) < leaving(before)  # less water runs off the roofs
    assert after.balance["stored_m3"] < before.balance["stored_m3"]  # less ponding
    assert (after.depth <= before.depth + 1e-9).all()  # nowhere deeper
    assert after.depth.max() < before.depth.max() or after.depth.sum() < before.depth.sum()
