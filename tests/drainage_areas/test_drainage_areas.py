"""Drainage areas and the /trace endpoint. The tracing tests run on the shipped tables in data/citywide/."""
import sys
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from drainage_areas import core as C  # noqa: E402
from drainage_areas.service import Tracer  # noqa: E402


@pytest.fixture(scope="module")
def tracer():
    return Tracer().load()


def test_partition_cuts_where_the_drained_ground_reaches_the_target():
    build = pytest.importorskip("drainage_areas.build")
    # two branches of two pipes each join pipe 4, which flows on through pipes 5 and 6; every pipe drains 1 unit
    nxt = np.array([1, 4, 3, 4, 5, 6, -1])
    level = np.array([0, 1, 0, 1, 2, 3, 4])
    outlet, root, cut = build.partition(nxt, level, np.ones(7), target_m2=3.0)
    assert cut.tolist() == [False, False, False, False, True, False, False]  # 2 + 2 + 1 = 5 >= 3 at pipe 4
    assert outlet.tolist() == [4, 4, 4, 4, 4, 6, 6]  # the leftover below the cut is its own block
    assert (root == 6).all()


def test_small_blocks_join_the_same_tree_first_then_the_longest_border():
    build = pytest.importorskip("drainage_areas.build")
    area = {0: 0.2, 1: 5.0, 2: 5.0, 3: 0.3}
    nb = {0: {1: 100.0, 2: 10.0}, 1: {0: 100.0}, 2: {0: 10.0, 3: 50.0}, 3: {2: 50.0}}
    tree = {0: 7, 1: 8, 2: 7, 3: 9}
    final, stats = build.merge_small(area, nb, tree, {b: None for b in area}, min_m2=1.0, max_m2=10.0)
    assert final[0] == 2  # same sewer tree wins over the longer border with block 1
    assert final[3] == 2  # only neighbour
    assert stats["same_tree"] == 1 and stats["border_only"] == 1


def test_a_join_may_not_exceed_the_largest_size():
    build = pytest.importorskip("drainage_areas.build")
    final, stats = build.merge_small({0: 0.5, 1: 3.8}, {0: {1: 10.0}, 1: {0: 10.0}}, {0: 1, 1: 1}, {0: None, 1: None}, min_m2=1.0, max_m2=4.0)
    assert final[0] == 0 and stats["neighbours_too_large"] == 1


def test_type_is_the_largest_source():
    assert C.type_of(0.40, 0.10, 0.30, 0.20)[:2] == ("roofs", "roof-dominated")
    assert C.type_of(0.30, 0.10, 0.35, 0.25)[:2] == ("other paved", "street/ground-dominated")
    assert C.type_of(np.nan, np.nan, np.nan, np.nan)[1] == "no overload"


def test_every_pipe_and_building_area_is_known(tracer):
    assert len(tracer.pipe_area) == tracer.net.n
    assert tracer.pipe_area.min() == 0 and tracer.pipe_area.max() == len(tracer.area_ids) - 1
    assert len(tracer.profiles["areas"]) == len(tracer.area_ids)


def test_contributions_add_up_to_the_exposed_buildings(tracer):
    a = tracer.profiles["areas"]
    busy = max(a, key=lambda r: r["exposed_design"])["area_id"]
    out = tracer.trace({"storm": {"total_mm": 80, "duration_h": 2}, "receivers": {"area_id": busy}})
    k = out["kpis"]
    assert k["exposed_buildings"] > 0
    assert sum(k["contribution_exposed_buildings"].values()) == pytest.approx(k["exposed_buildings"], rel=1e-3)
    assert sum(k["contribution_share"].values()) == pytest.approx(1.0, abs=0.002)
    assert sum(c["attributed_exposed_buildings"] for c in out["contributing_areas"]) == pytest.approx(k["exposed_buildings"], rel=0.02)
    assert out["top_roofs"][0]["rank"] == 1 and out["top_roofs"][0]["attributed_exposed_buildings"] >= out["top_roofs"][-1]["attributed_exposed_buildings"]
    assert all(-80 < p["line_lonlat"][0][0] < -79 and 43 < p["line_lonlat"][0][1] < 44 for p in out["overloaded_pipes"])


def test_trace_matches_the_stored_profile(tracer):
    a = next(r for r in tracer.profiles["areas"] if r["exposed_design"] > 50)
    out = tracer.trace({"storm": {"total_mm": 80, "duration_h": 2}, "receivers": {"area_id": a["area_id"]}, "top_roofs": 0, "max_items": 0})
    assert out["kpis"]["exposed_buildings"] == pytest.approx(a["exposed_design"], abs=0.2)
    assert out["kpis"]["contribution_share"]["roofs"] == pytest.approx(a["load_share_roofs_design"], abs=0.002)
    assert out["kpis"]["leading_source"] == a["leading_source_design"]


def test_more_rain_exposes_more_buildings(tracer):
    f = lambda mm: tracer.trace({"storm": {"total_mm": mm, "duration_h": 2}, "top_roofs": 0, "max_items": 0})["kpis"]["exposed_buildings"]
    assert f(40) < f(80) < f(120)


def test_historic_storm_and_bundle_receivers(tracer):
    out = tracer.trace({"storm": {"historic": "2024-07-16"}, "receivers": {"bundle": "area1"}, "top_roofs": 5})
    assert out["receivers"]["buildings"] == 2106
    assert out["kpis"]["exposed_buildings"] > 0 and len(out["top_roofs"]) == 5


def test_bad_requests_are_refused(tracer):
    for req in ({"storm": {}}, {"storm": {"historic": "1999-01-01"}}, {"storm": {"total_mm": 80}, "receivers": {"area_id": "nope"}}):
        with pytest.raises(ValueError):
            tracer.trace(req)


def test_routes_are_served():
    fastapi = pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from drainage_areas.api import router
    app = fastapi.FastAPI()
    app.include_router(router)
    c = TestClient(app)
    assert c.get("/drainage-areas").json()["count"] > 100
    assert len(c.get("/drainage-areas/profiles").json()["areas"]) > 100
    assert c.get("/drainage-areas/profiles", params={"area_id": "nope"}).status_code == 404
    r = c.post("/trace", json={"storm": {"total_mm": 80, "duration_h": 2}, "receivers": {"bundle": "area1"}, "top_roofs": 3})
    assert r.status_code == 200 and len(r.json()["top_roofs"]) == 3
    assert c.post("/trace", json={"storm": {}}).status_code == 400
