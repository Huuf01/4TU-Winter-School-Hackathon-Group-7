"""Roof eligibility: all roofs by default, the 200 m2 size rule as an option (GRO-21)."""

from flood_engine import config as C
from flood_engine import triage as T

ALL = {"extensive_green_roof", "blue_roof", "blue_green_roof", "cistern_disconnection"}


def roof(area_m2, green=False):
    return {"footprint_area_m2": area_m2, "existing_green_roof": green}


def test_size_rule_is_off_by_default():
    assert C.ROOF_SIZE_RULE is False


def test_every_roof_without_a_green_roof_gets_blue_green_by_default(area1):
    b = area1.buildings
    for r in b.to_dict("records"):
        el = set(T.eligible_measures(r))
        if r["existing_green_roof"]:
            assert el == {"blue_roof", "cistern_disconnection"}
        else:
            assert el == ALL
    assert (b["footprint_area_m2"] < C.MIN_ROOF_AREA_GREEN_M2).any()  # small roofs are in the test


def test_small_roof_gets_every_measure_by_default():
    assert set(T.eligible_measures(roof(30))) == ALL


def test_size_rule_on_restores_the_old_lists():
    assert T.eligible_measures(roof(30), size_rule=True) == ["cistern_disconnection"]
    assert T.eligible_measures(roof(120), size_rule=True) == ["extensive_green_roof", "cistern_disconnection"]
    assert T.eligible_measures(roof(250), size_rule=True) == ["extensive_green_roof", "blue_roof", "blue_green_roof"]
    assert T.eligible_measures(roof(250, green=True), size_rule=True) == ["blue_roof"]


def test_simulate_response_offers_blue_green_on_every_roof_without_green(engine, area1):
    resp = engine.simulate({"area": "area1", "storm": {"preset_id": "hist-2024-07-16"}})
    green = dict(zip(area1.buildings["bldg_id"], area1.buildings["existing_green_roof"].astype(bool)))
    for b in resp["buildings"]:
        assert ("blue_green_roof" in b["eligible_measures"]) == (not green[b["bldg_id"]])


def test_small_roof_measure_gives_no_eligibility_warning(engine, area1):
    b = area1.buildings
    small = b.loc[(b["footprint_area_m2"] < 50) & ~b["existing_green_roof"].astype(bool), "bldg_id"].iloc[0]
    resp = engine.simulate({"area": "area1", "storm": {"preset_id": "hist-2024-07-16"},
                            "measures": [{"bldg_id": small, "type": "blue_green_roof"}]})
    assert not [w for w in resp["warnings"] if "not eligible" in w]
