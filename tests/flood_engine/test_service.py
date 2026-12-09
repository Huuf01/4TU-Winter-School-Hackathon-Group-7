"""Contract, speed, green roofs, triage and before/after KPIs (GRO-2 AC 2, 4 and 5)."""

import time

import pytest

from flood_engine import config as C
from flood_engine import triage as T
from flood_engine.service import RESPONSE_V

TIERS = ["Low", "Moderate", "High", "Critical"]
STORMS = [
    {"total_mm": 79, "duration_h": 3, "hyetograph": "chicago"},
    {"total_mm": 78, "duration_h": 2, "hyetograph": "uniform", "cell": {"centre_xy": [311700, 4833300], "radius_m": 1500}},
    {"total_mm": 90, "duration_h": 2, "cell": {"centre_xy": [311000, 4833000], "radius_m": 2000,
                                                "track_azimuth_deg": 60, "track_speed_kmh": 20}},
    {"preset_id": "hist-2013-07-08"},
    {"preset_id": "hist-2024-07-16"},
]


def eligible_ids(area, kind, n):
    b = area.buildings
    return [b["bldg_id"].iat[i] for i in range(len(b)) if kind in T.eligible_measures(b.iloc[i])][:n]


@pytest.mark.parametrize("storm", STORMS, ids=["design-79mm-3h", "cell-78mm-2h", "moving-cell", "jul-2013", "jul-2024"])
def test_simulate_returns_contract_response_in_under_2_s(engine, area1, storm):
    measures = [{"bldg_id": i, "type": "blue_roof"} for i in eligible_ids(area1, "blue_roof", 40)]
    req = {"area": "area1", "storm": storm, "measures": measures}
    t0 = time.perf_counter()
    resp = engine.simulate(req)
    elapsed = time.perf_counter() - t0
    RESPONSE_V.validate(resp)
    assert elapsed < 2.0, elapsed
    assert len(resp["buildings"]) == len(area1.buildings)
    b = resp["buildings"][0]
    assert b["triage_tier"] in TIERS and set(b["factors"]) == {"depth", "use", "displacement", "damage"}
    assert "eligible_measures" in b
    assert set(resp["kpis"]["buildings_by_tier"]) == set(TIERS)
    assert resp["kpis"]["delta_vs_baseline"] is not None
    assert (engine.runs_dir / resp["run_id"] / "max_depth.tif").exists()


def test_baseline_only_request_has_no_delta(engine):
    resp = engine.simulate({"area": "area1", "storm": {"total_mm": 50, "duration_h": 1}})
    assert resp["kpis"]["delta_vs_baseline"] is None and resp["grid"]["delta_depth_url"] is None


def test_existing_green_roofs_are_reported_and_not_recommended_again(engine, area1):
    b = area1.buildings
    green = b[b["existing_green_roof"].astype(bool)]
    assert len(green) > 0
    resp = engine.simulate({"area": "area1", "storm": {"total_mm": 60, "duration_h": 2}, "options": {"return_grid": False}})
    by_id = {x["bldg_id"]: x for x in resp["buildings"]}
    for bid in green["bldg_id"]:
        x = by_id[bid]
        assert x["existing_green_roof"] is True
        assert "extensive_green_roof" not in x["eligible_measures"]
        assert "blue_green_roof" not in x["eligible_measures"]
    # and the existing roofs already hold water in the baseline
    assert sum(by_id[bid]["roof_retained_m3"] for bid in green["bldg_id"]) > 0


def row(use, area=400.0, storeys=4.0):
    return {"building_use": use, "footprint_area_m2": area, "storeys_est": storeys}


@pytest.mark.parametrize("use", ["institutional_civic", "residential"])
def test_tier_never_drops_as_water_rises(use):
    tiers = [TIERS.index(T.assess(row(use), d)["triage_tier"]) for d in (0, 0.05, 0.1, 0.2, 0.3, 0.5, 0.8, 1.2, 2.0)]
    assert tiers == sorted(tiers)
    assert tiers[0] == 0  # dry is Low


def test_civic_reaches_critical_and_outranks_commercial_at_the_same_depth():
    deep = 0.6
    civic = T.assess(row("institutional_civic"), deep)
    commercial = T.assess(row("commercial", storeys=1), deep)
    assert civic["triage_tier"] == "Critical"
    assert civic["score"] > commercial["score"]


def test_more_residents_rank_higher_at_the_same_depth():
    d = 0.35
    small = T.assess(row("residential", area=120, storeys=2), d)
    tower = T.assess(row("residential", area=1200, storeys=20), d)
    assert tower["people_displaced_est"] > small["people_displaced_est"] > 0
    assert tower["score"] > small["score"]
    assert TIERS.index(tower["triage_tier"]) >= TIERS.index(small["triage_tier"])


def test_no_one_displaced_below_the_access_threshold():
    assert T.assess(row("residential"), C.ACCESS_LOSS_DEPTH_M - 0.01)["people_displaced_est"] == 0


def test_before_after_kpis_match_the_building_lists(engine, area1):
    storm = {"total_mm": 79, "duration_h": 3}
    ids = eligible_ids(area1, "blue_green_roof", 300)
    base = engine.simulate({"area": "area1", "storm": storm, "options": {"return_grid": False}})
    after = engine.simulate({"area": "area1", "storm": storm, "options": {"return_grid": False},
                             "measures": [{"bldg_id": i, "type": "blue_green_roof"} for i in ids]})
    d = after["kpis"]["delta_vs_baseline"]
    kb, ka = base["kpis"], after["kpis"]
    rank = {t: i for i, t in enumerate(TIERS)}
    down = sum(rank[a["triage_tier"]] < rank[b["triage_tier"]] for a, b in zip(after["buildings"], base["buildings"]))
    assert d["buildings_deescalated"] == down
    assert d["people_displaced_avoided"] == pytest.approx(kb["people_displaced_est"] - ka["people_displaced_est"], abs=0.2)
    assert d["damage_index_reduced_m2"] == pytest.approx(kb["damage_index_m2"] - ka["damage_index_m2"], abs=0.2)
    added = sum(a["roof_retained_m3"] - b["roof_retained_m3"] for a, b in zip(after["buildings"], base["buildings"]))
    assert d["stormwater_retained_added_m3"] == pytest.approx(added, rel=0.01)
    assert d["stormwater_retained_added_m3"] > 0
    assert d["ponded_volume_m3"] <= 0 and d["damage_index_reduced_m2"] >= 0 and d["people_displaced_avoided"] >= 0
    assert d["buildings_escalated"] == 0  # less water can never make a building worse
