"""GPU data centre Easter egg (GRO-4)."""

import json

import pytest

from flood_engine import config as C
from flood_engine.service import RESPONSE_V

DC = C.GPU_DC["bldg_id"]
OPTS = {"gpu_datacenter": True, "return_grid": False}


def run(engine, storm, measures=None, gpu=True):
    req = {"area": "area1", "storm": storm, "options": OPTS if gpu else {"return_grid": False}}
    if measures:
        req["measures"] = measures
    resp = engine.simulate(req)
    RESPONSE_V.validate(resp)
    return resp


def test_off_by_default_leaves_no_trace(engine):
    resp = run(engine, {"preset_id": "hist-2024-07-16"}, gpu=False)
    assert "gpu_datacenter" not in resp
    text = json.dumps(resp).lower()
    for word in ("gpu", "data center", "steam", "liquid cooling"):
        assert word not in text


@pytest.mark.parametrize("preset", ["hist-2024-07-16", "hist-2013-07-08"])
def test_on_and_flooded_gives_steam_alert_and_recommendation(engine, preset):
    g = run(engine, {"preset_id": preset})["gpu_datacenter"]
    assert g["bldg_id"] == DC
    assert g["depth_max_m"] >= 0.05
    assert 0 < g["steam_intensity"] <= 1
    assert 0 < g["vaporized_m3"] <= g["vaporization_limit_m3"]
    assert g["alert"] == "GPU Cluster at risk — involuntary liquid cooling detected"
    rec = g["recommendation"]
    assert rec["title"] == "Blue Roof + Rack Elevation"
    assert {"bldg_id": DC, "type": "blue_roof"} in rec["measures"]
    assert rec["rack_elevation_m"] >= g["depth_max_m"] + C.GPU_DC["rack_freeboard_m"]


def test_steam_scales_with_depth(engine):
    light = run(engine, {"total_mm": 40, "duration_h": 1, "hyetograph": "chicago"})["gpu_datacenter"]
    heavy = run(engine, {"preset_id": "hist-2024-07-16"})["gpu_datacenter"]
    assert heavy["depth_max_m"] > light["depth_max_m"]
    assert heavy["steam_intensity"] > light["steam_intensity"]


def test_recommended_roofs_clear_the_water_and_the_alert(engine):
    storm = {"preset_id": "hist-2024-07-16"}
    rec = run(engine, storm)["gpu_datacenter"]["recommendation"]
    resp = run(engine, storm, measures=rec["measures"])
    g = resp["gpu_datacenter"]
    assert g["depth_max_m"] < 0.05
    assert g["steam_intensity"] == 0 and g["vaporized_m3"] == 0
    assert g["alert"] is None and g["recommendation"] is None
    assert not resp["warnings"]  # every recommended measure is eligible on its roof
    assert resp["elapsed_s"] < 3.0
