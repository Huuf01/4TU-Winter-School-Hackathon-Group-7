# Budget cuts: three features removed, and why

*10 Dec 2026. The organisers' curveball: budget cuts, three features of the solution must go. We cut where our own results show the smallest gain. Numbers are model estimates; sources are the team's files named below.*

## Before and after

| Part | Before the cuts | After the cuts |
|---|---|---|
| Stage 1: which areas first | Trained flood-susceptibility model (Kaur 2025 rerun, GRO-7) **and** contribution tracing through the sewer network (GRO-9) → drainage areas (GRO-12) | **Contribution tracing only** → drainage areas |
| Stage 2: during the storm | Roof storage with **smart valves** (empty before a forecast storm, hold, release; GRO-17), plus street measures | **Passive roof storage** (green and blue-green roofs, cisterns), plus street measures |
| Running in a blackout | **Blackout mode** (GRO-8): offline map, "flood power" from roof downpipe turbines for an off-grid hub | **Nothing to keep running in the field:** passive measures need no power, network or control |

The triage itself does not change: city → drainage areas by risk → source profile → measures, and the replay during a storm.

## 1. Trained model (GRO-7): the newer data makes it obsolete

The untrained contribution tracing uses Toronto's real sewer network (166,558 pipes, open data) instead of a trained model. It separates storm-hit from not-hit areas at least as well:

| Check against 311 sewer-backup reports, all 14 storms (trained model: each storm held out once) | AUC |
|---|---|
| Contribution tracing (no training) | **0.874** |
| Trained model (Kaur 2025 rerun) | 0.865 |
| Rain only | 0.852 |

- About 82 % of the trained model's gain comes from its rain features: it mostly says *where it rains hard* ([[citywide-screen|City-wide screen]]).
- The tracing needs no training data, runs in about 0.1 s for the whole city and explains *why* an area floods (whose water loads which pipe) ([[contribution-tracing|Contribution tracing]], value after the network correction of GRO-12).
- Limit, said openly: per building, with size taken out, the tracing is no better than rain alone (rank correlation 0.27 against 0.30); it is a plausible, untrained stand-in, not a proven model ([[contribution-tracing|Contribution tracing]]).
- Lost: the screen's per-storm map of expected reports. The tracing gives exposed buildings per storm instead.

## 2. Smart valves (GRO-17): they add little on top of passive roofs

Stage 2 replay of the storm of 16 July 2024, wet start, worst 5-minute step ([[live-triage|Live triage]], GRO-18; `data/live_triage/<area>/impact_2024-07-16.json`). Since the team decision of 10 Dec, **every roof** of the area gets an 83 mm blue-green store. This is an **upper bound**: 3D Massing has no roof shape and no load data, and small, often pitched house roofs may not carry 83 mm. The lower line is the engine's rule (blue-green only on roofs of 200 m² or more).

| Area | Measure | Buildings Critical + High | People displaced (estimate) | Buildings exposed to sewer backup (weighted) | Water held on roofs |
|---|---|---|---|---|---|
| Briar Hill-Belgravia (DA036, paved ground leads) | none | 442 | 4,415 | 266.3 | 4 m³ |
| | passive roofs, all roofs (upper bound) | 392 | 3,972 | 88.5 | 33,348 m³ |
| | passive roofs, roofs ≥ 200 m² only (lower line) | 430 | 4,134 | 209.0 | 10,558 m³ |
| | smart valves, all roofs | 387 | 3,963 | 82.9 | 36,305 m³ |
| Wychwood (DA272, roofs lead) | none | 363 | 3,525 | 163.5 | 13 m³ |
| | passive roofs, all roofs (upper bound) | 302 | 3,012 | 32.2 | 38,608 m³ |
| | passive roofs, roofs ≥ 200 m² only (lower line) | 345 | 3,277 | 114.1 | 12,217 m³ |
| | smart valves, all roofs | 300 | 2,856 | 28.6 | 42,117 m³ |

- Passive roofs do the main work. Sewer-backup exposure falls by **21.5–66.8 %** in DA036 and **30.2–80.3 %** in Wychwood (lower line – upper bound); buildings Critical + High by 2.7–11.3 % and 5.0–16.8 %.
- Smart valves add 5 (DA036) and 2 (Wychwood) fewer Critical + High buildings on top of passive roofs (all roofs), for a sensor, valve, battery and radio link on every roof.
- Roof triage: 80 % of the roof contribution to the overloaded sewers comes from 785 of 3,894 roofs (DA036) and 1,092 of 3,887 roofs (Wychwood); these alone give 87 % and 85 % of the effect of all roofs ([[live-triage|Live triage]]).
- **Limits, said openly:** one storm; the valve rule is a placeholder until GRO-17's release model; valves pay off mainly with back-to-back storms and good forecasts, which this replay does not test; "all roofs at 83 mm" is an upper bound.

## 3. Blackout mode (GRO-8): everything in the field now runs passively

- With the smart valves gone, no measure in the field needs power, a network or a controller during the storm. Green and blue-green roofs and cisterns hold water by design.
- The off-grid "flood power" hub from roof downpipe turbines is therefore not needed. Its yield is also small: 1 m³ falling 10 m gives about 0.016 kWh at 60 % efficiency.
- The triage tool itself still runs on one laptop without cloud services; that is a property of the engine and viewer, not a separate feature.

## What stays

Contribution tracing, 282 drainage areas with source profiles, the area packages and 3D viewer, the flood engine with roof and street measures, the stage 2 replay with passive roofs, and the roof storage figures ([[roof-storage|Roof storage per storm]]).
