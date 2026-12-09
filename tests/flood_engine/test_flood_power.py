"""'Don't waste a good flood!' roof downspout micro-hydro (GRO-8)."""

import numpy as np
import pytest
from conftest import write_bundle

from flood_engine import config as C
from flood_engine import flood_power as FP
from flood_engine.engine import load_area, scs_runoff_mm, simulate


def test_one_building_matches_hand_calculation(tmp_path):
    z = np.full((20, 20), 10.0)
    root = write_bundle(tmp_path, z, buildings=[{"box": (20, 20, 60, 60), "roof": 30.0}], pipes=[])
    a = load_area("toy", root)
    run = simulate(a, {"total_mm": 50, "duration_h": 1}, np.zeros(1))
    kwh, hours = FP.per_building(a, run)
    roof_cells = int((a.bldg_index >= 0).sum())
    v = float(scs_runoff_mm(np.array(50.0), C.CN_ROOF)) / 1000 * roof_cells * a.cell_area
    h = 30.0  # roof at 30 m, ground at 0 m
    hand = 0.6 * 1000 * 9.81 * v * h / 3.6e6
    assert kwh[0] == pytest.approx(hand, rel=1e-9)
    assert hours[0] == pytest.approx(kwh[0] / 0.150)


def test_area1_total_for_july_2024_is_in_the_expected_range(engine):
    resp = engine.simulate({"area": "area1", "storm": {"preset_id": "hist-2024-07-16"}, "options": {"return_grid": False}})
    total = sum(b["flood_power_kwh"] for b in resp["buildings"])
    # rough hand estimate 3,900 kWh (122.5 mm on every footprint). The engine is lower for known reasons:
    # gauge field averages 113 mm over the roofs, roof wetting losses (CN 98) take ~5 %, and the 5 m grid
    # covers ~11 % less roof than the footprints. Expected ~2,900 kWh.
    assert 2500 <= total <= 4500
    tall = max(resp["buildings"], key=lambda b: b["flood_power_kwh"])
    assert tall["hub_hours"] == pytest.approx(tall["flood_power_kwh"] / 0.150, rel=1e-2)
