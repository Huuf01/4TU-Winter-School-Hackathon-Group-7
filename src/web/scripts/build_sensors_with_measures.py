"""Viewer copy: synthetic sewer sensor readings for a replay scenario WITH measures.

The stored file data/live_triage/<area>/sensors_<storm>.json (live_triage.sensors) holds the readings of the replay
without measures only. This script repeats the same steps for another scenario, with the package's own functions and
without changing the package or its data:
  - the same sensor sites (pipes) as the stored file,
  - pipe load per 5-minute step as in live_triage.replay.run (roofs of the scenario, relief sewers of the street measures),
  - level from load, noise, lost readings, internet outage and alert rule as in live_triage.sensors.readings (same seed).
With --scenario none it must reproduce the stored readings; the script prints how many differ.

    PYTHONPATH=src python src/web/scripts/build_sensors_with_measures.py --area da272 --scenario passive_street --out x.json
"""
import argparse
import json

import numpy as np

from live_triage import release as REL
from live_triage import replay as RP
from live_triage import sensors as SN
from live_triage import sewers as SW
from live_triage.service import Replayer

ap = argparse.ArgumentParser()
ap.add_argument("--area", required=True)
ap.add_argument("--storm", default="2024-07-16")
ap.add_argument("--scenario", default="passive_street", choices=["none", "passive", "passive_street"])
ap.add_argument("--out")
a = ap.parse_args()

rp = Replayer()
st = rp.storm(a.storm)
study = rp.study(a.area)
table = rp.table(st["table"])
stored = rp.sensors(a.area, a.storm)
net = study.net
idx = {str(x): i for i, x in enumerate(net.asset)}
pipes = np.array([idx[str(s["pipe_id"])] for s in stored["sensors"]])

storm = RP.load_storm(study, table, *st["window"])
cum = RP.pipe_rain(study, table, storm)
i0, i1 = storm.i0, storm.i1
n, k_win = i1 - i0, int(SW.WINDOW_MIN / storm.step_min)
roofs = RP.start_state(study, storm, None if a.scenario == "none" else RP.PROGRAMME, REL.passive_step, "wet",
                       leave_out=str(storm.times[i0].astype("datetime64[D]")))
rr = RP.run_roofs(roofs, storm, i0, i1, REL.passive_step)
extra = None
if a.scenario in RP.WITH_STREET:
    from flood_engine import interventions as I
    items = rp.street(a.area, a.storm)["chosen"]
    extra = SW.relief_capacity(net, I.build(study.a, items, 1.0)[1])
load = np.zeros((n, len(pipes)))
for k in range(n):
    lo = max(k + 1 - k_win, 0)
    L = SW.load(net, cum[k + 1], cum[lo], RP.roof_window(study, roofs, rr, lo, k), study.recv, cap_extra=extra)
    load[k] = L["ratio"][pipes]

level = SN.level_from_load(load)
rng = np.random.default_rng(SN.SEED)
meas = np.clip(level + rng.normal(0.0, SN.NOISE_SD, level.shape), 0.0, 1.0)
lost = rng.random(level.shape) < SN.DROPOUT
times = [s["t"] for s in stored["steps"]]
assert len(times) == n, (len(times), n)

sensors = []
for i, s in enumerate(stored["sensors"]):
    thr = s.get("alert_level", SN.ALERT_LEVEL)
    run_, alert = 0, None
    for k in range(n):
        if lost[k, i]:
            continue
        run_ = run_ + 1 if meas[k, i] >= thr else 0
        if run_ >= SN.ALERT_READINGS:
            alert = k
            break
    keep = ("id", "pipe_id", "x", "y", "lon", "lat", "diameter_mm", "storms_over_capacity", "of_storms", "buildings_downstream")
    d = {k_: s[k_] for k_ in keep if k_ in s}
    d.update(alert_level=thr, alert_at=None if alert is None else times[alert],
             model_peak_load_ratio=round(float(np.nanmax(load[:, i])), 2), readings_lost=int(lost[:, i].sum()))
    sensors.append(d)
steps = [{"t": times[k], "rain_mm": stored["steps"][k]["rain_mm"], "internet": stored["steps"][k]["internet"],
          "readings": {s["id"]: (None if lost[k, i] else round(float(meas[k, i]), 3)) for i, s in enumerate(sensors)}} for k in range(n)]

diff = sum(1 for k in range(n) for s in sensors if steps[k]["readings"][s["id"]] != stored["steps"][k]["readings"][s["id"]])
print(a.area, a.scenario, "readings that differ from the stored no-measures file:", diff, "of", n * len(sensors))
for s, o in zip(sensors, stored["sensors"]):
    print(s["id"], "alert without measures", (o.get("alert_at") or "-")[11:], "| this scenario", (s["alert_at"] or "-")[11:],
          "| peak load", o.get("model_peak_load_ratio"), "->", s["model_peak_load_ratio"])
if a.out:
    out = {"note": stored["note"], "area": a.area, "storm": a.storm, "scenario": a.scenario, "step_min": 5,
           "made_by": "src/web/scripts/build_sensors_with_measures.py (viewer copy), with the functions of live_triage",
           "sensors": sensors, "steps": steps}
    json.dump(out, open(a.out, "w"), default=float)
