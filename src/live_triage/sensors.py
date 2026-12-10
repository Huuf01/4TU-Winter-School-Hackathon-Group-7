"""SYNTHETIC sewer level sensors: where a few sensors would sit, and readings generated from the team's own model.

Toronto publishes no open sewer sensor data. This module places a few sensors per drainage area with the contribution
tracing and writes, for a replayed storm, what such sensors WOULD read every 5 minutes if the sewers behaved as the
tracing computes them, with noise, lost readings and an internet outage added. It is a demo of the path
sensor -> triage -> action list (docs/stage2-offline.md). Synthetic data from our own model cannot validate the model.

Usage (from src/): python -m live_triage.sensors --area da036 [--storm 2024-07-16] [--siting lead]
Writes data/live_triage/<area>/sensors_<storm>.json (served by GET /replay/sensors); with --siting lead the lead-time
study (sensors upstream of the bottlenecks, travel time in the sewers, rain trigger) to sensors_lead_<storm>.json.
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
MIN_ALERT_LOAD = 0.05  # a sensor placed for lead time must see at least this load (share of its pipe's capacity) at its alert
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


def _overloads(study, leave_out):
    """In how many past storms of the city-wide screen (without the replayed one) each pipe is over capacity."""
    net, screen = study.net, study.data_dir / "citywide"
    names = [s for s in SEL.storms(screen) if s != leave_out]
    over = np.zeros(net.n)
    for s in names:
        p, pk = T.rain_replay(screen, s, net.px, net.py)
        over += T.run(net, p, pk, study.recv)["sev"] > 0
    return over, names


def _inside(study):
    import shapely
    net = study.net
    return shapely.contains_xy(study.outline, net.px, net.py) if study.outline is not None else np.ones(net.n, bool)


def _describe(study, chosen, over, names, zone, extra=None):
    net = study.net
    try:
        from pyproj import Transformer
        lon, lat = Transformer.from_crs(_crs(study), "EPSG:4326", always_xy=True).transform(net.px[chosen], net.py[chosen])
    except Exception:  # no pyproj or no CRS in the manifest: projected coordinates only
        lon = lat = [None] * len(chosen)
    return [{"id": f"S{i + 1}", "pipe_id": str(net.asset[j]), "pipe": j, "x": round(float(net.px[j]), 1), "y": round(float(net.py[j]), 1),
             "lon": None if lon[i] is None else round(float(lon[i]), 6), "lat": None if lat[i] is None else round(float(lat[i]), 6),
             "diameter_mm": None if not np.isfinite(net.d_mm[j]) else round(float(net.d_mm[j])),
             "storms_over_capacity": int(over[j]), "of_storms": len(names), "buildings_downstream": int(zone[j]),
             **({} if extra is None else extra[j])}
            for i, j in enumerate(chosen)]


def _spaced(net, cand, n):
    chosen = []
    for j in cand:
        if all(np.hypot(net.px[j] - net.px[c], net.py[j] - net.py[c]) >= MIN_SPACING_M for c in chosen):
            chosen.append(int(j))
        if len(chosen) == n:
            break
    return chosen


def site(study, leave_out: str | None = None, n: int = N_SENSORS) -> list[dict]:
    """Sensor sites by triage, rule "often": the pipes of the drainage area that are over capacity in the most past
    storms of the city-wide screen (without the replayed storm), ties broken by the number of the area's buildings on
    the pipe and downstream of it; pipes with fewer than MIN_BUILDINGS such buildings and sites closer than
    MIN_SPACING_M to a chosen one are skipped."""
    net = study.net
    over, names = _overloads(study, leave_out)
    nb = np.bincount(net.bpipe[study.recv & net.bhas], minlength=net.n).astype("float64")
    zone = net.downstream_sum(nb)  # the area's buildings on the pipe and downstream of it
    cand = np.flatnonzero(_inside(study) & net.cap_ok & (over > 0) & (zone >= MIN_BUILDINGS))
    cand = cand[np.lexsort((-zone[cand], -over[cand]))]
    return _describe(study, _spaced(net, cand, n), over, names, zone)


def site_lead(study, leave_out: str | None = None, n: int = N_SENSORS) -> list[dict]:
    """Sensor sites for lead time, rule "lead": pipes of the area UPSTREAM of the pipes that are often over capacity.
    A sensor alerts at the level its pipe has when the pipe it guards reaches capacity (its own alert level, from
    the share of the guarded pipe's sealed catchment that passes the sensor), so the alert leads by the travel time.
    Each candidate is scored with the sum, over the often-overloaded pipes downstream of it, of
        travel minutes from the sensor to that pipe  x  buildings of the area on that pipe
        x  share of the past storms in which that pipe is over capacity  x  share of that pipe's sealed catchment that
        passes the sensor
    ("minutes gained x buildings downstream"; the two shares keep sensors off side branches that say little about the
    pipe below). The score formula is a PROPOSAL. Uses no rain of the replayed storm."""
    from . import travel as TV
    net = study.net
    over, names = _overloads(study, leave_out)
    nb = np.bincount(net.bpipe[study.recv & net.bhas], minlength=net.n).astype("float64")
    zone = net.downstream_sum(nb)
    t_out = TV.to_outfall_s(net)
    sealed = net.accumulate(net.a_roof + net.a_road + net.a_paved)  # sealed catchment of each pipe, m2
    inside = _inside(study)
    target = inside & net.cap_ok & (over > 0) & (nb > 0)
    w = nb * over / max(len(names), 1)
    score, best = np.zeros(net.n), {}
    for s_ in np.flatnonzero(inside & net.cap_ok & (sealed > 0)):
        j, top = int(net.nxt[s_]), (0.0, None)
        while j >= 0:
            if target[j]:
                term = (t_out[s_] - t_out[j]) / 60.0 * w[j] * min(1.0, sealed[s_] / sealed[j])
                score[s_] += term
                if term > top[0]:
                    top = (term, j)
            j = int(net.nxt[j])
        if top[1] is not None:
            g = top[1]
            share = min(1.0, sealed[s_] / sealed[g])
            at = share * net.cap_m3s[g] / net.cap_m3s[s_]  # load of the sensor's pipe when the guarded pipe reaches its capacity
            if not (MIN_ALERT_LOAD <= at <= 1.0):  # too little water to see, or the sensor's own pipe would be over capacity first
                score[s_] = 0.0
                continue
            best[int(s_)] = {"score_minutes_x_buildings": round(float(score[s_]), 1),
                             "alert_level": round(float(level_from_load(at)), 3),
                             "guards": {"pipe_id": str(net.asset[g]), "pipe": int(g), "travel_min": round(float((t_out[s_] - t_out[g]) / 60.0), 1),
                                        "buildings_on_it": int(nb[g]), "storms_over_capacity": int(over[g]),
                                        "share_of_its_sealed_catchment_passing_the_sensor": round(float(min(1.0, sealed[s_] / sealed[g])), 2)}}
    cand = np.array(sorted(best, key=lambda j: -score[j]), dtype=int)
    return _describe(study, _spaced(net, cand, n), over, names, zone, best)


def readings(study, table, window_start, window_end, sensors: list[dict], seed: int = SEED, lagged: bool = False) -> dict:
    """The synthetic readings for the replay without measures, and what the model says about the buildings downstream
    of each sensor. lagged: with travel time in the sewers (travel.py). Returns {"steps": [...], "sensors": [...]}."""
    from . import travel as TV
    net = study.net
    ser = TV.series(study, table, window_start, window_end, lagged=lagged)
    times, n = ser["times"], len(ser["times"])
    ov = TV.over_capacity(net, ser["acc"])
    pipes = np.array([s["pipe"] for s in sensors])
    load = TV.ratio(net, ser["acc"])[:, pipes].astype("float64")
    m = study.recv & net.bhas
    on_over = ov[:, net.bpipe[m]].sum(1)
    zones = [np.flatnonzero(m & np.isin(net.bpipe, downstream_path(net, int(p)))) for p in pipes]
    zone_risk = np.stack([ov[:, net.bpipe[z]].sum(1) for z in zones], axis=1)
    level = level_from_load(load)
    rng = np.random.default_rng(seed)
    meas = np.clip(level + rng.normal(0.0, NOISE_SD, level.shape), 0.0, 1.0)
    lost = rng.random(level.shape) < DROPOUT
    net_up = np.array([not (BLACKOUT[0] <= t[11:] < BLACKOUT[1]) for t in times])
    steps = [{"t": times[k], "rain_mm": round(ser["rain"][k], 2), "internet": bool(net_up[k]),
              "readings": {s["id"]: (None if lost[k, i] else round(float(meas[k, i]), 3)) for i, s in enumerate(sensors)},
              "buildings_on_sewers_over_capacity": int(on_over[k])} for k in range(n)]
    out = []
    for i, s in enumerate(sensors):
        thr = s.get("alert_level", ALERT_LEVEL)
        run_, alert, first = 0, None, None
        for k in range(n):  # a lost reading neither counts nor breaks the row
            if lost[k, i]:
                continue
            run_ = run_ + 1 if meas[k, i] >= thr else 0
            if run_ >= 1 and first is None:
                first = k
            if run_ >= ALERT_READINGS:
                alert = k
                break
        full = np.flatnonzero(load[:, i] > 1.0)
        risk = np.flatnonzero(zone_risk[:, i] > 0)
        d = {k_: v for k_, v in s.items() if k_ != "pipe"}
        d.update(alert_level=thr, alert_at=None if alert is None else times[alert],
                 first_reading_at_alert_level_at=None if first is None else times[first], alert_during_internet_outage=None if alert is None else not bool(net_up[alert]),
                 model_pipe_over_capacity_at=times[full[0]] if len(full) else None,
                 model_first_building_downstream_at_risk_at=times[risk[0]] if len(risk) else None,
                 model_buildings_downstream_at_risk_peak=int(zone_risk[:, i].max()),
                 model_buildings_downstream_at_risk_peak_at=times[int(zone_risk[:, i].argmax())] if zone_risk[:, i].max() > 0 else None,
                 model_buildings_downstream_at_risk_at_alert=None if alert is None else int(zone_risk[alert, i]),
                 model_buildings_of_area_at_risk_at_alert=None if alert is None else int(on_over[alert]),
                 model_peak_load_ratio=round(float(np.nanmax(load[:, i])), 2),
                 steps_from_alert_to_first_building_at_risk=None if alert is None or not len(risk) else int(risk[0] - alert),
                 readings_lost=int(lost[:, i].sum()))
        if "guards" in s:  # a sensor placed for lead time: when does the pipe it guards go over capacity
            g = dict(s["guards"])
            go = np.flatnonzero(ov[:, g.pop("pipe")])
            g["model_over_capacity_at"] = times[go[0]] if len(go) else None
            g["lead_min_alert_to_over_capacity"] = None if alert is None or not len(go) else int((go[0] - alert) * 5)
            g["lead_min_first_reading_to_over_capacity"] = None if first is None or not len(go) else int((go[0] - first) * 5)
            d["guards"] = g
        out.append(d)
    return {"steps": steps, "sensors": out}


RAIN_TRIGGER_MM, RAIN_TRIGGER_MIN = 10.0, 15  # rain trigger: this much rain within this many minutes (a PROPOSAL without a source)


def rain_trigger(steps: list[dict], mm: float = RAIN_TRIGGER_MM, minutes: int = RAIN_TRIGGER_MIN, step_min: int = 5) -> dict:
    """Lead time of a rain trigger in a stored replay (scenario "none"): minutes from the step at which the rain of
    the last `minutes` reaches `mm` to the steps at which the first building is at risk, and at which 10 %, 50 % and
    100 % of the peak number of buildings at risk are reached (at_risk_now of POST /replay: surface water and sewers)."""
    w = minutes // step_min
    rain = [x["rain_mm"] for x in steps]
    risk = [x["at_risk_now"] for x in steps]
    trig = next((k for k in range(len(rain)) if sum(rain[max(0, k + 1 - w):k + 1]) >= mm), None)
    if trig is None:
        return {"trigger_at": None}
    peak = max(risk)

    def lead(f):
        k = next((i for i, v in enumerate(risk) if f(v)), None)
        return None if k is None else {"at": steps[k]["t"], "minutes_after_trigger": (k - trig) * step_min}
    return {"rule": f"{mm:g} mm of rain within {minutes} minutes at the area (mean of the gauges the replay uses); a proposal without a source",
            "trigger_at": steps[trig]["t"], "buildings_at_risk_at_trigger": risk[trig], "peak_buildings_at_risk": peak,
            "first_building_at_risk": lead(lambda v: v > 0), "ten_percent_of_peak": lead(lambda v: v >= 0.1 * peak),
            "half_of_peak": lead(lambda v: v >= 0.5 * peak), "peak": lead(lambda v: v >= peak)}


RULES = {"lead": "pipes of the drainage area upstream of the pipes that are often over capacity in the past storms of the city-wide screen "
                 "(without the replayed storm), scored by travel minutes to such a pipe x buildings of the area on it x share of storms in "
                 "which it is over capacity x share of its sealed catchment that passes the sensor",
         "often": "pipes of the drainage area that are over capacity in the most past storms of the city-wide screen (without the replayed "
                  "storm); ties: more buildings of the area on the pipe and downstream"}


def build(replayer, area: str, storm_id: str, siting: str = "often", lagged: bool | None = None) -> dict:
    """siting "often" (the stored default, without travel time, as POST /replay) or "lead" (with travel time)."""
    lagged = (siting == "lead") if lagged is None else lagged
    st = replayer.storm(storm_id)
    study = replayer.study(area)
    sites = (site_lead if siting == "lead" else site)(study, leave_out=storm_id)
    r = readings(study, replayer.table(st["table"]), *st["window"], sites, lagged=lagged)
    def _leads(key):
        v = [s["guards"][key] for s in r["sensors"] if s.get("guards") and s["guards"][key] is not None]
        return None if not v else {"per_sensor": v, "median": float(np.median(v)), "min": min(v), "max": max(v)}
    return {"note": NOTE, "replay_note": RP.NOTE, "area": area, "storm": storm_id, "scenario": "none", "step_min": 5,
            "crs": _crs(study), "siting": siting, "travel_time_in_sewers": lagged,
            "siting_rule": RULES[siting] + f"; at least {MIN_SPACING_M:.0f} m apart" + (f"; at least {MIN_BUILDINGS} buildings of the area on the pipe and downstream" if siting == "often" else ""),
            "lead_min_alert_to_guarded_pipe_over_capacity": _leads("lead_min_alert_to_over_capacity"),
            "lead_min_first_reading_to_guarded_pipe_over_capacity": _leads("lead_min_first_reading_to_over_capacity"),
            "travel_min_sensor_to_guarded_pipe": [s["guards"]["travel_min"] for s in r["sensors"] if s.get("guards")],
            "assumptions": {"all_are_proposals_without_a_source": True, "sensors_per_area": N_SENSORS, "min_spacing_m": MIN_SPACING_M, "min_buildings_downstream": MIN_BUILDINGS,
                            "noise_sd_share_of_diameter": NOISE_SD, "share_of_readings_lost": DROPOUT,
                            "alert_level_share_of_diameter": ALERT_LEVEL, "alert_after_readings_in_a_row": ALERT_READINGS,
                            "internet_outage": list(BLACKOUT), "random_seed": SEED,
                            "level_from_flow": "Manning's formula for a part-full circular pipe, constant roughness",
                            "travel_time": "velocity of the full pipe (Manning, n = 0.013), pure delay in 5-minute steps: no damping, storage, backwater or surcharge" if lagged else None},
            "what_the_model_cannot_say": "The lead time is the travel time of a full pipe plus the margin between the alert level and the capacity. It has no backwater and "
                                         "no surcharge, and it is not checked against any measurement. The POST /replay results are computed without travel time, so the "
                                         "buildings on sewers over capacity differ slightly from this file." if lagged else
                                         "The tracing has no travel time and no backwater: a sensor and the buildings downstream of it are computed from the same hour of rain at the same step.",
            **({} if siting != "lead" else {"rain_trigger": _trigger(replayer, area, storm_id)}),
            **r}


def _trigger(replayer, area, storm_id):
    p = replayer._path(area, storm_id, "replay_none_wet")
    return rain_trigger(json.loads(p.read_text())["steps"]) if p.exists() else None


def main(argv=None):
    from .service import Replayer
    ap = argparse.ArgumentParser()
    ap.add_argument("--area", required=True)
    ap.add_argument("--storm", default="2024-07-16")
    ap.add_argument("--siting", default="often", choices=sorted(RULES), help='"lead": the lead-time study, written to sensors_lead_<storm>.json')
    a = ap.parse_args(argv)
    r = Replayer()
    out = build(r, a.area, a.storm, a.siting)
    r._path(a.area, a.storm, "sensors" if a.siting == "often" else "sensors_lead").write_text(json.dumps(out, indent=1, default=float))
    print("rain trigger:", out.get("rain_trigger"), flush=True)
    print("lead, two readings:", out["lead_min_alert_to_guarded_pipe_over_capacity"], "| first reading:", out["lead_min_first_reading_to_guarded_pipe_over_capacity"],
          "| travel min:", out["travel_min_sensor_to_guarded_pipe"], flush=True)
    for s in out["sensors"]:
        print({k: s.get(k) for k in ("id", "pipe_id", "diameter_mm", "storms_over_capacity", "buildings_downstream", "alert_at", "model_pipe_over_capacity_at",
                                     "alert_level", "first_reading_at_alert_level_at", "model_peak_load_ratio", "guards")}, flush=True)

if __name__ == "__main__":
    main()
