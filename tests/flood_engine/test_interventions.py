"""Street and sewer interventions, sewer linkage, cost tiers, and per-pipe load (GRO-5 / GRO-6)."""

import time

import numpy as np
import pytest
from scipy import ndimage
from conftest import write_bundle

from flood_engine import interventions as I
from flood_engine.engine import load_area, simulate, upstream_mask
from flood_engine.service import RESPONSE_V

STORM = {"preset_id": "hist-2013-07-08"}  # Milestone 1 sewer baseline storm


@pytest.fixture(scope="module")
def corridor(engine, area1):
    """Flooded corridors of the M1 baseline: depressions holding water but not overflowing (so less inflow shows
    as less depth), with buildings around them, largest first. `near` = the corridor and the cells within 10 m
    of it that drain into it: where an intervention 'along' the corridor goes."""
    none, _ = engine.roof_storage(area1, [])
    base = simulate(area1, STORM, none)
    d = base.depth.ravel()
    A = area1.cell_area
    vols = np.array([d[c].sum() * A for c in area1.comp_cells])
    partial = np.flatnonzero((vols > 100) & (vols < area1.comp_cap_m3 - 1))
    rings = [set(r.tolist()) for r in area1.ring_index]
    out = []
    for k in partial[np.argsort(vols[partial])[::-1]][:25]:
        cells = area1.comp_cells[k]
        cs = set(cells.tolist())
        near_b = [i for i, r in enumerate(rings) if r & cs and 0.05 <= d[list(r)].max() < 1.15]
        if not near_b:
            continue
        m = np.zeros(area1.shape, bool)
        m.flat[cells] = True
        m = ndimage.binary_dilation(m, iterations=2) & upstream_mask(area1, cells)
        out.append({"k": int(k), "cells": cells, "up": m.ravel(), "buildings": near_b})
    assert out, "the baseline storm should flood at least one corridor with buildings next to it"
    return base, none, out


def severity(engine, area, run, bldgs):
    bl = engine.per_building(area, run)
    return sum(bl[i]["score"] for i in bldgs)


def place(area, corr, kind):
    """First corridor and site upstream of it where this intervention type can go."""
    for c in corr:
        up = c["up"]
        if kind == "green_infiltration_corridor":
            s = I._layer(area, "streets")
            best = max(((len(np.intersect1d(I.street_cells(area, sid)[0], np.flatnonzero(up))), sid) for sid in s["street_id"]),
                       default=(0, None))
            if best[0] >= 3:
                return c, {"type": kind, "street_id": int(best[1])}
        elif kind in ("underground_tank", "sewer_relief"):
            rows = [k for k, cells in enumerate(area.pipe_cells) if len(cells) and up[cells].any()
                    and area.pipes["accepts_surface_runoff"].iat[k]]
            if rows:
                k = max(rows, key=lambda r: up[area.pipe_cells[r]].sum())
                pid = str(area.pipes["pipe_id"].iat[k])
                if kind == "underground_tank":
                    return c, {"type": kind, "pipe_id": pid, "volume_m3": 3000}
                return c, {"type": kind, "pipe_id": pid, "added_capacity_m3s": 2.0}
    pytest.skip(f"no site upstream of a flooded corridor for {kind}")


@pytest.mark.parametrize("kind", ["green_infiltration_corridor", "underground_tank", "sewer_relief"])
def test_intervention_upstream_reduces_corridor_depth_and_triage(engine, area1, corridor, kind):
    base, none, corr = corridor
    c, item = place(area1, corr, kind)
    sinks, placed = I.build(area1, [item], base.storm.duration_h)
    after = simulate(area1, STORM, none, sinks=sinks)
    cells = c["cells"]
    d0, d1 = base.depth.ravel()[cells], after.depth.ravel()[cells]
    assert d1.sum() < d0.sum(), (kind, item)  # less water in the corridor
    assert d1.max() <= d0.max() and (d1.max() < d0.max() or d1.mean() < d0.mean())
    assert (after.depth <= base.depth + 1e-9).all()  # nowhere deeper
    assert severity(engine, area1, after, c["buildings"]) < severity(engine, area1, base, c["buildings"])
    held = after.balance["intervention_storage_m3"] + after.balance["relief_sewer_m3"]
    assert held > 0
    if kind != "sewer_relief":
        assert after.balance["intervention_storage_m3"] <= sinks.storage_m3.sum() + 1e-6


def test_api_takes_all_interventions_with_roofs_in_under_3_s(engine, area1, corridor):
    _, _, corr = corridor
    items = [place(area1, corr, k)[1] for k in ("green_infiltration_corridor", "underground_tank", "sewer_relief")]
    roof = next(b for b in area1.buildings["bldg_id"])
    req = {"area": "area1", "storm": STORM, "measures": [{"bldg_id": roof, "type": "cistern_disconnection"}],
           "interventions": items}
    t0 = time.perf_counter()
    resp = engine.simulate(req)
    assert time.perf_counter() - t0 < 3.0
    RESPONSE_V.validate(resp)
    assert {x["type"] for x in resp["interventions"]} == {"green_infiltration_corridor", "underground_tank", "sewer_relief"}
    assert resp["grid"]["max_depth_bin_url"].endswith("max_depth.bin")
    assert resp["grid"]["delta_depth_bin_url"].endswith("delta_depth.bin")
    assert (engine.runs_dir / resp["run_id"] / "max_depth.bin").exists()
    assert (engine.runs_dir / resp["run_id"] / "delta_depth.bin").exists()
    cs = resp["kpis"]["cost_summary"]
    assert cs["total_cost_cad"] > 0
    assert cs["cost_by_tier"]["low"] > 0
    assert cs["cost_by_tier"]["medium"] > 0
    assert cs["cost_by_tier"]["high"] > 0
    assert cs["cost_per_m3_retained_cad"] > 0
    d = resp["kpis"]["delta_vs_baseline"]
    assert d["intervention_storage_added_m3"] > 0 and d["ponded_volume_m3"] < 0


def test_unknown_site_is_a_clear_error(engine):
    with pytest.raises(ValueError, match="unknown street_id"):
        engine.simulate({"area": "area1", "storm": STORM,
                         "interventions": [{"type": "green_infiltration_corridor", "street_id": -1}]})


def test_response_has_a_load_status_per_pipe(engine, area1):
    resp = engine.simulate({"area": "area1", "storm": STORM, "options": {"return_grid": False}})
    pipes = resp["pipes"]
    assert len(pipes) == len(area1.pipes)
    status = {p["status"] for p in pipes}
    assert status <= {"surcharged", "inlets_full", "high", "ok", "not_modelled"}
    assert status & {"surcharged", "inlets_full"}, "the 2013 storm should overload some pipes"
    san = [p for p in pipes if p["flow_type"] == "SAN"]
    assert san and all(p["status"] == "not_modelled" for p in san)
    assert resp["kpis"]["sewer_surcharged_pipes"] == sum(p["status"] == "surcharged" for p in pipes)


def test_downstream_pipe_carries_what_upstream_pipes_bring_and_interventions_relieve(tmp_path):
    # a straight slope with two pipes in series: the downstream one conveys the upstream one's water too
    z = np.tile(np.linspace(20, 10, 30), (12, 1))
    z[0, :] = z[-1, :] = 30.0
    pipes = [{"d_mm": 300, "slope": 0.01, "line": [(12, 30), (70, 30)]},
             {"d_mm": 600, "slope": 0.01, "line": [(77, 30), (140, 30)]}]
    root = write_bundle(tmp_path, z, buildings=[{"box": (0, 0, 5, 5), "roof": 40.0}], pipes=pipes)
    import geopandas as gpd
    f = root / "toy" / "sewers.gpkg"
    g = gpd.read_file(f)
    g.loc[0, "ds_manhole"] = "J"
    g.loc[1, "us_manhole"] = "J"
    g.to_file(f)
    a = load_area("toy", root)
    storm = {"total_mm": 60, "duration_h": 1}
    base = simulate(a, storm, np.zeros(1))
    L = base.pipe_load
    assert L["conveyed_m3"][1] == pytest.approx(L["own_m3"][1] + L["conveyed_m3"][0])
    assert L["conveyed_m3"][0] > 0

    # Linking an underground tank to P0 shaves conveyed volume on P0 and downstream P1
    p0_id = str(a.pipes["pipe_id"].iat[0])
    tank_sinks, _ = I.build(a, [{"type": "underground_tank", "pipe_id": p0_id, "volume_m3": 200.0}], 1.0)
    with_tank = simulate(a, storm, np.zeros(1), sinks=tank_sinks)
    assert with_tank.pipe_load["conveyed_m3"][0] < L["conveyed_m3"][0]
    assert with_tank.pipe_load["conveyed_m3"][1] < L["conveyed_m3"][1]

    # Adding sewer relief to P0 lowers P0's load_ratio
    relief_sinks, _ = I.build(a, [{"type": "sewer_relief", "pipe_id": p0_id, "diameter_mm": 600}], 1.0)
    with_relief = simulate(a, storm, np.zeros(1), sinks=relief_sinks)
    assert with_relief.pipe_load["load_ratio"][0] < L["load_ratio"][0]
