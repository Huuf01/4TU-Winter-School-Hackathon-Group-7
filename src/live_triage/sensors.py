"""SYNTHETIC sewer level sensors: where a few sensors would sit, and readings generated from the team's own model.

Toronto publishes no open sewer sensor data. This module places a few sensors per drainage area with the contribution
tracing and writes, for a replayed storm, what such sensors WOULD read every 5 minutes if the sewers behaved as the
tracing computes them, with noise, lost readings and an internet outage added. It is a demo of the path
sensor -> triage -> action list (docs/stage2-offline.md). Synthetic data from our own model cannot validate the model.

Usage (from src/): python -m live_triage.sensors --area da036 [--storm 2024-07-16]
Writes data/live_triage/<area>/sensors_<storm>.json (served by GET /replay/sensors).
"""
from __future__ import annotations

import argparse
import json

import numpy as np

from contribution_tracing import trace as T

from . import release as REL
from . import replay as RP
from . import selection as SEL
from . import sewers as SW

NOTE = ("SYNTHETIC sensor readings, generated from the team's own model (sewer tracing without hydraulics, replay of "
        "recorded rain). Not measurements. They cannot validate the model.")
# Every figure below is a PROPOSAL without a source, chosen for the demo; none is a measured property of a sensor.
N_SENSORS = 8  # sensors per drainage area
MIN_SPACING_M = 150.0  # two sensors are not placed closer than this (otherwise they sit on one street)
MIN_BUILDINGS = 50  # a sensor must speak for at least this many buildings of the area (on its pipe and downstream)
NOISE_SD = 0.02  # standard deviation of a reading, as a share of the pipe diameter
DROPOUT = 0.03  # share of readings that do not reach the gateway
ALERT_LEVEL = 0.70  # a sensor alerts at this water level, as a share of the pipe diameter
ALERT_READINGS = 2  # ... once this many readings in a row are at or above it
BLACKOUT = ("10:30", "12:00")  # internet outage of the demo (time of day); the radio link to the local gateway goes on
SEED = 20240716  # fixed, so that the file can be reproduced


def _partial_flow():
    """Flow in a part-full circular pipe as a share of the flow of the full pipe, by water level (share of the
    diameter), from Manning's formula with a constant roughness: Q/Qfull = (A/Afull) * (R/Rfull)^(2/3)."""
    y = np.linspace(0.0, 1.0, 2001)
    th = 2.0 * np.arccos(np.clip(1.0 - 2.0 * y, -1.0, 1.0))  # angle of the wetted arc
    area = (th - np.sin(th)) / (2.0 * np.pi)
    rad = np.divide(1.0 - np.sin(th) / np.maximum(th, 1e-12), 1.0, out=np.zeros_like(th), where=th > 0)
    return y, area * rad ** (2.0 / 3.0)


def level_from_load(ratio):
    """Water level (share of the diameter) for a flow given as a share of the pipe's capacity. A flow above the most a
    part-full pipe can carry (about 1.08 times the full-pipe flow) is shown as a full pipe (1.0)."""
    y, q = _partial_flow()
    k = int(np.argmax(q))  # the rising branch
    r = np.asarray(ratio, dtype="float64")
    return np.where(np.isfinite(r), np.where(r >= q[k], 1.0, np.interp(np.nan_to_num(r), q[:k + 1], y[:k + 1])), np.nan)


def _crs(study):
    return json.loads((study.data_dir / study.name / "manifest.json").read_text()).get("crs")


def downstream_path(net: T.Net, pipe: int) -> np.ndarray:
    out = [pipe]
    while net.nxt[out[-1]] >= 0:
        out.append(int(net.nxt[out[-1]]))
    return np.array(out)


def site(study, leave_out: str | None = None, n: int = N_SENSORS) -> list[dict]:
    """Sensor sites by triage: the pipes of the drainage area that are over capacity in the most past storms of the
    city-wide screen (without the replayed storm), ties broken by the number of the area's buildings on the pipe and
    downstream of it; pipes with fewer than MIN_BUILDINGS such buildings and sites closer than MIN_SPACING_M to a
    chosen one are skipped."""
    import shapely
    net, screen = study.net, study.data_dir / "citywide"
    names = [s for s in SEL.storms(screen) if s != leave_out]
    over = np.zeros(net.n)
    for s in names:
        p, pk = T.rain_replay(screen, s, net.px, net.py)
        over += T.run(net, p, pk, study.recv)["sev"] > 0
    nb = np.bincount(net.bpipe[study.recv & net.bhas], minlength=net.n).astype("float64")
    zone = net.downstream_sum(nb)  # the area's buildings on the pipe and downstream of it
    inside = shapely.contains_xy(study.outline, net.px, net.py) if study.outline is not None else np.ones(net.n, bool)
    cand = np.flatnonzero(inside & net.cap_ok & (over > 0) & (zone >= MIN_BUILDINGS))
    cand = cand[np.lexsort((-zone[cand], -over[cand]))]
    chosen = []
    for j in cand:
        if all(np.hypot(net.px[j] - net.px[c], net.py[j] - net.py[c]) >= MIN_SPACING_M for c in chosen):
            chosen.append(int(j))
        if len(chosen) == n:
            break
    try:
        from pyproj import Transformer
        lon, lat = Transformer.from_crs(_crs(study), "EPSG:4326", always_xy=True).transform(net.px[chosen], net.py[chosen])
    except Exception:  # no pyproj or no CRS in the manifest: projected coordinates only
        lon = lat = [None] * len(chosen)
    return [{"id": f"S{i + 1}", "pipe_id": str(net.asset[j]), "pipe": j, "x": round(float(net.px[j]), 1), "y": round(float(net.py[j]), 1),
             "lon": None if lon[i] is None else round(float(lon[i]), 6), "lat": None if lat[i] is None else round(float(lat[i]), 6),
             "diameter_mm": None if not np.isfinite(net.d_mm[j]) else round(float(net.d_mm[j])),
             "storms_over_capacity": int(over[j]), "of_storms": len(names), "buildings_downstream": int(zone[j])}
            for i, j in enumerate(chosen)]


def readings(study, table, window_start, window_end, sensors: list[dict], seed: int = SEED) -> dict:
    """The synthetic readings for the replay without measures, and what the model says about the buildings downstream
    of each sensor. Returns {"steps": [...], "sensors": [... with alert times ...]}."""
    net = study.net
    storm = RP.load_storm(study, table, window_start, window_end)
    cum = RP.pipe_rain(study, table, storm)
    i0, i1 = storm.i0, storm.i1
    n, k_win = i1 - i0, int(SW.WINDOW_MIN / storm.step_min)
    roofs = RP.start_state(study, storm, None, REL.passive_step, "wet")  # scenario "none": existing green roofs only
    rr = RP.run_roofs(roofs, storm, i0, i1, REL.passive_step)
    pipes = np.array([s["pipe"] for s in sensors])
    zones = [np.flatnonzero(study.recv & net.bhas & np.isin(net.bpipe, downstream_path(net, int(p)))) for p in pipes]
    load, zone_risk, on_over = np.zeros((n, len(pipes))), np.zeros((n, len(pipes)), dtype=int), np.zeros(n, dtype=int)
    for k in range(n):
        a = max(k + 1 - k_win, 0)
        L = SW.load(net, cum[k + 1], cum[a], RP.roof_window(study, roofs, rr, a, k), study.recv)
        load[k] = L["ratio"][pipes]
        zone_risk[k] = [int((L["b_sev"][z] > 0).sum()) for z in zones]
        on_over[k] = int((L["b_sev"] > 0).sum())
    level = level_from_load(load)
    rng = np.random.default_rng(seed)
    meas = np.clip(level + rng.normal(0.0, NOISE_SD, level.shape), 0.0, 1.0)
    lost = rng.random(level.shape) < DROPOUT
    times = [str(t.astype("datetime64[m]")) for t in storm.times[i0:i1]]
    net_up = np.array([not (BLACKOUT[0] <= t[11:] < BLACKOUT[1]) for t in times])
    steps = [{"t": times[k], "rain_mm": round(float(storm.rain[i0 + k]), 2), "internet": bool(net_up[k]),
              "readings": {s["id"]: (None if lost[k, i] else round(float(meas[k, i]), 3)) for i, s in enumerate(sensors)},
              "buildings_on_sewers_over_capacity": int(on_over[k])} for k in range(n)]
    out = []
    for i, s in enumerate(sensors):
        run_, alert = 0, None
        for k in range(n):  # a lost reading neither counts nor breaks the row
            if lost[k, i]:
                continue
            run_ = run_ + 1 if meas[k, i] >= ALERT_LEVEL else 0
            if run_ >= ALERT_READINGS:
                alert = k
                break
        full = np.flatnonzero(load[:, i] > 1.0)
        risk = np.flatnonzero(zone_risk[:, i] > 0)
        d = {k_: v for k_, v in s.items() if k_ != "pipe"}
        d.update(alert_at=None if alert is None else times[alert], alert_during_internet_outage=None if alert is None else not bool(net_up[alert]),
                 model_pipe_over_capacity_at=times[full[0]] if len(full) else None,
                 model_first_building_downstream_at_risk_at=times[risk[0]] if len(risk) else None,
                 model_buildings_downstream_at_risk_peak=int(zone_risk[:, i].max()),
                 model_buildings_downstream_at_risk_peak_at=times[int(zone_risk[:, i].argmax())] if zone_risk[:, i].max() > 0 else None,
                 model_buildings_downstream_at_risk_at_alert=None if alert is None else int(zone_risk[alert, i]),
                 model_buildings_of_area_at_risk_at_alert=None if alert is None else int(on_over[alert]),
                 model_peak_load_ratio=round(float(np.nanmax(load[:, i])), 2),
                 steps_from_alert_to_first_building_at_risk=None if alert is None or not len(risk) else int(risk[0] - alert),
                 readings_lost=int(lost[:, i].sum()))
        out.append(d)
    return {"steps": steps, "sensors": out}


def build(replayer, area: str, storm_id: str) -> dict:
    st = replayer.storm(storm_id)
    study = replayer.study(area)
    sites = site(study, leave_out=storm_id)
    r = readings(study, replayer.table(st["table"]), *st["window"], sites)
    return {"note": NOTE, "replay_note": RP.NOTE, "area": area, "storm": storm_id, "scenario": "none", "step_min": 5,
            "crs": _crs(study),
            "siting_rule": "pipes of the drainage area that are over capacity in the most past storms of the city-wide screen "
                           "(without the replayed storm); ties: more buildings of the area on the pipe and downstream; "
                           f"at least {MIN_BUILDINGS} such buildings; at least {MIN_SPACING_M:.0f} m apart",
            "assumptions": {"all_are_proposals_without_a_source": True, "sensors_per_area": N_SENSORS, "min_spacing_m": MIN_SPACING_M, "min_buildings_downstream": MIN_BUILDINGS,
                            "noise_sd_share_of_diameter": NOISE_SD, "share_of_readings_lost": DROPOUT,
                            "alert_level_share_of_diameter": ALERT_LEVEL, "alert_after_readings_in_a_row": ALERT_READINGS,
                            "internet_outage": list(BLACKOUT), "random_seed": SEED,
                            "level_from_flow": "Manning's formula for a part-full circular pipe, constant roughness"},
            "what_the_model_cannot_say": "The tracing has no travel time and no backwater: a sensor and the buildings downstream of it are "
                                         "computed from the same hour of rain at the same step. The steps between an alert and the first "
                                         "building at risk come from the alert level lying below the pipe's capacity and from the rain "
                                         "still rising; they are not a measured or modelled warning time.",
            **r}


def main(argv=None):
    from .service import Replayer
    ap = argparse.ArgumentParser()
    ap.add_argument("--area", required=True)
    ap.add_argument("--storm", default="2024-07-16")
    a = ap.parse_args(argv)
    r = Replayer()
    out = build(r, a.area, a.storm)
    r._path(a.area, a.storm, "sensors").write_text(json.dumps(out, indent=1, default=float))
    for s in out["sensors"]:
        print({k: s[k] for k in ("id", "pipe_id", "diameter_mm", "storms_over_capacity", "buildings_downstream", "alert_at", "model_pipe_over_capacity_at",
                                 "model_first_building_downstream_at_risk_at", "model_buildings_downstream_at_risk_peak", "model_peak_load_ratio",
                                 "steps_from_alert_to_first_building_at_risk")}, flush=True)


if __name__ == "__main__":
    main()
