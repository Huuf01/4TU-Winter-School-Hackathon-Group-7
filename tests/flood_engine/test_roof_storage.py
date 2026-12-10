"""Roof storage figures and the storm start state (GRO-16, docs/roof-storage.md)."""

import pytest

from flood_engine import config as C
from flood_engine import triage as T

RM = C.ROOF_MEASURES
STORM = {"preset_id": "hist-2024-07-16"}


def test_blue_green_roof_is_83_mm_from_busker_2022_with_60_mm_lower_scenario():
    m = RM["blue_green_roof"]
    assert m["storage_mm"] == 83.0
    assert "Busker" in m["source"] and "2022" in m["source"]
    assert "12 mm" in m["source"] and "71 mm" in m["source"]
    assert "60 mm" in m["source"]
    assert "ASSUMPTION" not in m["source"]


def test_green_roof_stays_20_mm_and_cites_stovin_2012_and_berretta_2014():
    m = RM["extensive_green_roof"]
    assert m["storage_mm"] == 20.0
    assert "Stovin, Vesuviano & Kasmin (2012)" in m["source"]
    assert "Berretta, Poe & Stovin (2014)" in m["source"]


def test_blue_roof_stays_102_mm_as_maximum_at_the_drain_and_detention():
    m = RM["blue_roof"]
    assert m["storage_mm"] == 102.0
    s = m["source"]
    assert "maximum depth at the drain" in s
    assert "NYC" in s and "Appendix G" in s and "4.6.3" in s
    assert "detention" in s and "24-72 h" in s and "not retention" in s


def _roof_retained(engine, area1, avail):
    b = area1.buildings
    ids = [b["bldg_id"].iat[i] for i in range(len(b)) if "blue_green_roof" in T.eligible_measures(b.iloc[i])][:25]
    req = {"area": "area1", "storm": STORM, "measures": [{"bldg_id": i, "type": "blue_green_roof"} for i in ids]}
    if avail is not None:
        req["options"] = {"roof_storage_available": avail}
    k = engine.simulate(req)["kpis"]
    return k["runoff_retained_m3"], k["delta_vs_baseline"]


def test_default_start_is_dry_full_storage(engine, area1):
    assert _roof_retained(engine, area1, None)[0] == _roof_retained(engine, area1, 1.0)[0]


def test_wet_start_holds_less_but_at_least_its_share(engine, area1):
    dry, _ = _roof_retained(engine, area1, 1.0)
    wet, _ = _roof_retained(engine, area1, 0.5)
    assert 0.5 * dry - 0.5 <= wet < dry


def test_full_roofs_hold_nothing(engine, area1):
    assert _roof_retained(engine, area1, 0.0)[0] == 0.0


@pytest.mark.parametrize("bad", [-0.1, 1.5])
def test_start_state_outside_0_1_is_rejected(engine, area1, bad):
    with pytest.raises(Exception):
        engine.simulate({"area": "area1", "storm": STORM, "options": {"roof_storage_available": bad}})
