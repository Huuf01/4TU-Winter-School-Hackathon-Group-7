"""The step-by-step replay on the real bundle of DA036 (short window, so the test stays fast)."""
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from flood_engine.service import Engine  # noqa: E402,F401  (first: it clears a foreign PROJ_LIB before rasterio loads)

from live_triage import replay as RP  # noqa: E402
from live_triage.service import Replayer  # noqa: E402

AREA = "da036"
WINDOW = ["2024-07-16T08:15", "2024-07-16T08:45"]


def _n_roofs(replayer) -> int:
    """Every roof inside the drainage area without an existing green roof gets a store (programme "all_roofs")."""
    study = replayer.study(AREA)
    return int((study.inside & ~study.a.buildings["existing_green_roof"].astype(bool).to_numpy()).sum())
pytestmark = pytest.mark.skipif(not (REPO / "data" / AREA / "manifest.json").exists()
                                or not (REPO / "data" / "citywide" / "rain_5min" / "storms.json").exists(), reason="area bundle or rain table missing")


@pytest.fixture(scope="module")
def replayer():
    return Replayer()


@pytest.fixture(scope="module")
def smart(replayer):
    return replayer.replay({"area": AREA, "scenario": "smart", "window": WINDOW}, save=False)


def test_one_entry_per_step_and_it_says_replay(smart):
    assert len(smart["steps"]) == 6
    assert "not live data" in smart["note"]
    assert smart["release_model_is_placeholder"] is True
    assert [s["t"][11:] for s in smart["steps"]][:2] == ["08:15", "08:20"]


def test_rain_adds_up_and_roofs_fill(smart, replayer):
    st = smart["steps"]
    assert st[-1]["rain_so_far_mm"] == pytest.approx(sum(s["rain_mm"] for s in st), abs=0.1)
    assert st[-1]["roofs"]["stored_m3"] > st[0]["roofs"]["stored_m3"]
    n = _n_roofs(replayer)  # every roof of the area without an existing green roof gets a blue-green store
    assert sum(st[0]["roofs"]["valves"].values()) == n
    assert st[-1]["roofs"]["valves"]["closed"] == n  # it rains: the placeholder holds


def test_at_risk_sets_match_their_counts(smart):
    for s in smart["steps"]:
        assert len(s["ids"]["at_risk_now"]) == s["at_risk_now"]
        assert len(s["ids"]["at_risk_within_hour"]) == s["at_risk_within_hour"]
        assert s["at_risk_now"] >= s["surface"]["critical"] + s["surface"]["high"]
        assert len(s["actions"]["buildings_to_warn"]["list"]) <= RP.LIST_MAX


def test_roofs_lower_the_load(replayer, smart):
    none = replayer.replay({"area": AREA, "scenario": "none", "window": WINDOW, "ids": False}, save=False)
    assert "ids" not in none["steps"][0]
    assert none["impact"]["exposed_peak"] >= smart["impact"]["exposed_peak"]
    assert none["impact"]["held_m3"] < smart["impact"]["held_m3"]


def test_another_release_model_is_used(replayer, monkeypatch):
    monkeypatch.setenv("LIVE_TRIAGE_RELEASE", "live_triage.release:passive_step")
    out = replayer.replay({"area": AREA, "scenario": "smart", "window": WINDOW, "ids": False}, save=False)
    assert out["release_model"] == "live_triage.release:passive_step"
    assert out["release_model_is_placeholder"] is False
    assert out["steps"][-1]["roofs"]["valves"]["throttled"] == _n_roofs(replayer)


def test_passive_roofs_with_street_measures(replayer):
    if not (REPO / "data" / "live_triage" / AREA / "street_2024-07-16.json").exists():
        pytest.skip("street measures not stored (python -m live_triage.precompute)")
    out = replayer.replay({"area": AREA, "scenario": "passive_street", "window": WINDOW, "ids": False}, save=False)
    assert len(out["street_measures"]) == 10
    assert out["steps"][-1]["roofs"]["valves"]["throttled"] == _n_roofs(replayer)
    assert out["release_model"] == "live_triage.release:passive_step"


def test_roofs_chosen_by_contribution(replayer):
    from live_triage import replay as RP
    from live_triage import selection as SEL
    study = replayer.study(AREA)
    rk = SEL.rank(study, "2024-07-16")
    assert "2024-07-16" not in rk["storms"] and len(rk["storms"]) == 13
    assert (rk["value"][:-1] >= rk["value"][1:]).all()  # largest contribution first
    n80 = SEL.count(rk, "80%")
    assert rk["cum_share"][n80 - 1] >= 0.8 and (n80 == 1 or rk["cum_share"][n80 - 2] < 0.8)
    existing = len(RP.make_roofs(study, None).rows)
    assert len(RP.make_roofs(study, "by_contribution:0", "2024-07-16").rows) == existing
    r50 = RP.make_roofs(study, "by_contribution:50", "2024-07-16")
    assert r50.selection["roofs_with_new_store"] == 50 and r50.type.count("blue_green") == 50
    every = RP.make_roofs(study, "all_roofs")
    assert every.type.count("blue_green") == _n_roofs(replayer)
    assert sorted(RP.make_roofs(study, "by_contribution:100%", "2024-07-16").rows) == sorted(every.rows)
    assert RP.make_roofs(study, "large_roofs").type.count("blue_green") == 250  # the engine's rule: 200 m2 or more
    with pytest.raises(ValueError):
        RP.make_roofs(study, "biggest_first")


def test_replay_with_roof_programme(replayer):
    out = replayer.replay({"area": AREA, "scenario": "passive", "programme": "by_contribution:50", "window": WINDOW, "ids": False}, save=False)
    assert out["programme"] == "by_contribution:50" and out["roof_selection"]["storm_left_out"] == "2024-07-16"
    assert out["steps"][-1]["roofs"]["valves"]["throttled"] == 50


def test_bad_requests(replayer):
    with pytest.raises(ValueError):
        replayer.replay({"area": AREA, "scenario": "magic"})
    with pytest.raises(ValueError):
        replayer.replay({"area": "nowhere", "scenario": "none", "window": WINDOW})
    with pytest.raises(ValueError):
        replayer.replay({"area": AREA, "storm": "1900-01-01"})


def test_routes(replayer):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from live_triage import api
    api.replayer = replayer
    app = FastAPI()
    app.include_router(api.router)
    c = TestClient(app)
    o = c.get("/replay/options").json()
    assert "2024-07-16" in o["storms"] and o["scenarios"] == list(RP.SCENARIOS)
    r = c.post("/replay", json={"area": AREA, "scenario": "passive", "window": WINDOW, "ids": False})
    assert r.status_code == 200 and len(r.json()["steps"]) == 6
    assert c.post("/replay", json={"area": AREA, "scenario": "magic"}).status_code == 400


def test_level_from_load():
    import numpy as np

    from live_triage import sensors as SN
    lv = SN.level_from_load([0.0, 0.5, 1.0, 3.0, np.nan])
    assert lv[0] == 0.0 and abs(lv[1] - 0.5) < 0.005  # half the full-pipe flow runs at half the diameter (Manning, circular pipe)
    assert 0.8 < lv[2] < 0.84 and lv[3] == 1.0 and np.isnan(lv[4])
    assert (np.diff(SN.level_from_load(np.linspace(0, 1.2, 50))) >= 0).all()


def test_synthetic_sensors(replayer):
    from live_triage import sensors as SN
    study, st = replayer.study(AREA), replayer.storm("2024-07-16")
    sites = SN.site(study, leave_out="2024-07-16", n=3)
    assert len(sites) == 3 and all(s["buildings_downstream"] >= SN.MIN_BUILDINGS and s["of_storms"] == 13 for s in sites)
    assert sites[0]["storms_over_capacity"] >= sites[-1]["storms_over_capacity"]
    r = SN.readings(study, replayer.table(st["table"]), *WINDOW, sites)
    assert len(r["steps"]) == 6 and set(r["steps"][0]["readings"]) == {"S1", "S2", "S3"}
    vals = [v for x in r["steps"] for v in x["readings"].values() if v is not None]
    assert vals and all(0.0 <= v <= 1.0 for v in vals)
    assert r == SN.readings(study, replayer.table(st["table"]), *WINDOW, sites)  # fixed seed: the same file every time


def test_stored_sensor_file_says_synthetic(replayer):
    d = replayer.sensors(AREA, "2024-07-16")
    if d is None:
        pytest.skip("no stored sensor file")
    assert d["note"].startswith("SYNTHETIC") and d["assumptions"]["all_are_proposals_without_a_source"] is True
    assert len(d["steps"]) == 60 and len(d["sensors"]) == 8


def test_travel_time_delays_the_water(replayer):
    import numpy as np

    from live_triage import travel as TV
    study, st = replayer.study(AREA), replayer.storm("2024-07-16")
    net = study.net
    tt = TV.pipe_travel_s(net)
    assert np.isfinite(tt).all() and (tt >= 0).all() and 20 < np.median(tt) < 60  # a pipe of 60 m at about 1.75 m/s
    assert (TV.to_outfall_s(net) >= tt - 1e-9).all()
    a0 = TV.series(study, replayer.table(st["table"]), *WINDOW, lagged=False)["acc"]
    s1 = TV.series(study, replayer.table(st["table"]), *WINDOW, lagged=True)
    head = np.flatnonzero(net.accumulate(np.ones(net.n)) == 1)  # pipes with nothing upstream: no delay, the same flow
    assert np.allclose(s1["acc"][:, head], a0[:, head])
    assert s1["acc"][0].sum() <= a0[0].sum() + 1e-9  # at the first step, water from upstream has not arrived yet
    assert not np.allclose(s1["acc"], a0)


def test_rain_trigger():
    from live_triage import sensors as SN
    steps = [{"t": f"T{k}", "rain_mm": r, "at_risk_now": n} for k, (r, n) in enumerate([(0, 0), (4, 0), (4, 0), (4, 2), (0, 10), (0, 20), (0, 20)])]
    r = SN.rain_trigger(steps, mm=10, minutes=15)
    assert r["trigger_at"] == "T3" and r["first_building_at_risk"]["minutes_after_trigger"] == 0
    assert r["half_of_peak"]["minutes_after_trigger"] == 5 and r["peak"]["minutes_after_trigger"] == 10
    assert SN.rain_trigger(steps, mm=99)["trigger_at"] is None


def test_sensors_for_lead_time(replayer):
    from live_triage import sensors as SN
    sites = SN.site_lead(replayer.study(AREA), leave_out="2024-07-16", n=3)
    assert len(sites) == 3
    for s in sites:
        assert s["guards"]["travel_min"] > 0 and 0 < s["alert_level"] <= 1 and 0 < s["guards"]["share_of_its_sealed_catchment_passing_the_sensor"] <= 1
