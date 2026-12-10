# Live triage during a storm (stage 2)

Answers, **step by step during a storm**: which buildings are at risk now, whose water it is, and what to do (roof valves, street inlets, buildings to warn). Stage 1 says where to retrofit before a storm ([[drainage-areas|Drainage areas]]); stage 2 runs a storm through one of these areas. Built in GRO-18. Code: `src/live_triage/`. Stored results: `data/live_triage/<area>/`. Route: `POST /replay` ([[api-contract|API contract]]).

**It is a replay, not live data.** The City publishes the rain-gauge files monthly and no open sewer sensor data exist. The replay feeds recorded rain into the models in 5-minute steps, as a live feed would. The "forecast" is the recorded rain of the next 60 minutes, a perfect forecast; a real forecast is worse. All numbers are model estimates, not observations.

## In short

- **Storm:** 16 July 2024, 08:00 to 13:00, from the City's 5-minute rain gauges (`data/citywide/rain_5min/`). At Briar Hill-Belgravia (DA036) it brought 73.5 mm, 34.3 mm in the wettest 60 minutes (to 11:05). The gauge RG_045 stands 130 m from the centre of the area.
- **Five scenarios:** no measures; passive roofs (stores with an outlet that is always slowly open); passive roofs plus street measures chosen with the flood engine; smart roofs (the same stores, valves set by the release model of GRO-17); smart roofs plus the same street measures.
- **After the budget cuts of 10 Dec 2026 the solution is passive roofs plus street measures** ([[budget-cuts|Budget cuts]]). The two smart scenarios stay as the comparison "before the cuts".
- **Roofs (team decision of 10 Dec 2026): every roof of the area gets a blue-green store of 83 mm, whatever its size.** This is an **upper bound**: the city model has no roof shapes, and the flood engine's optional size rule (`ROOF_SIZE_RULE`, off by default since GRO-21) allows such a store only on roofs of 200 m² or more (its stand-in for a flat roof that can carry storage). With the size rule the roofs do far less; see "How many roofs" below.
- **Result for DA036 (3,899 buildings, 3,894 roofs with a new store), worst step of the replay:**

| Scenario | Buildings Critical + High | People displaced (estimate) | Buildings exposed to sewer backup (weighted) | Buildings at risk now, worst step | Water held back |
|---|---|---|---|---|---|
| No measures | 442 | 4,415 | 266.3 | 1,259 | 4 m³ |
| Passive roofs | 392 | 3,972 | 88.5 | 725 | 33,348 m³ |
| **Passive roofs + 10 street measures (after the cuts)** | **344** | **3,689** | **83.8** | **658** | **33,401 m³** |
| Smart roofs (placeholder rule; cut) | 387 | 3,963 | 82.9 | 704 | 36,305 m³ |
| Smart roofs + 10 street measures (before the cuts) | 337 | 3,605 | 78.7 | 636 | 36,358 m³ |

- **Second area, Wychwood (DA272, 3,892 buildings, 3,887 roofs with a new store, 77.2 mm):** roofs are the leading source of the sewer load there (39 %, [[drainage-areas|Drainage areas]]); in DA036 they are not (33 %). Same storm, same rules:

| Scenario | Buildings Critical + High | People displaced (estimate) | Buildings exposed to sewer backup (weighted) | Buildings at risk now, worst step | Water held back |
|---|---|---|---|---|---|
| No measures | 363 | 3,525 | 163.5 | 1,007 | 13 m³ |
| Passive roofs | 302 | 3,012 | 32.2 | 480 | 38,608 m³ |
| **Passive roofs + 10 street measures (after the cuts)** | **252** | **2,423** | **32.2** | **428** | **38,608 m³** |
| Smart roofs (placeholder rule; cut) | 300 | 2,856 | 28.6 | 465 | 42,117 m³ |
| Smart roofs + 10 street measures (before the cuts) | 247 | 2,267 | 28.6 | 413 | 42,117 m³ |

- **Roofs help the sewers more than the surface, in both areas.** With passive roofs on every roof, sewer backup falls by 67 % in DA036 and by 80 % in Wychwood; buildings in tier Critical or High fall by 11 % and 17 %. The street measures add about as much again on the surface (to −22 % and −31 %) and little against sewer backup.
- **The cut of the smart valves costs little in this storm:** before and after the cuts differ by 7 buildings in tier Critical or High in DA036 (337 against 344) and by 5 in Wychwood (247 against 252).
- **Passive and smart roofs are almost equal in this storm.** A blue-green store (83 mm) that is empty at the start can hold nearly the whole storm, and the stores were empty in both cases: the 19.5 mm of the afternoon before had drained by the morning. A dry start gives the same numbers. The smart valve matters when storms follow each other within the drain time; this storm does not test that.
- **The smart-valve rule is a placeholder** until GRO-17 delivers the release model (`src/live_triage/release.py`).
- Figures: `data/live_triage/impact_2024-07-16_da036_da272.png` (both areas), `data/live_triage/<area>/impact_2024-07-16.png` (DA036), `timeline_2024-07-16.png` (each area).

## Method per 5-minute step (`replay.py`)

1. **Rain.** Rain at the area = inverse-distance mean of the six gauges nearest to its centre (the flood engine's rule). Rain at each sewer pipe = inverse-distance mean of all gauges with a record in that step (as the tracing does for historical storms).
2. **Roofs as stores (`roofs.py`).** Each roof with a store takes the rain (after the wetting loss the engine applies to roofs, curve number 98), fills its planted layer, then its crate layer, and overflows when full. The valve position sets how fast the crate layer drains. The release model is asked once per step.
3. **Sewers now (`sewers.py`).** The arithmetic of the [[contribution-tracing|Contribution tracing]] for the runoff of the last 60 minutes. Roofs with stores count with what they really let go (overflow and valve release). Result: pipes over capacity now, the buildings on them, the weighted indicator "exposed buildings", the load shares by surface kind, and the roofs that load these pipes most.
4. **Surface so far (`surface.py`).** The [[flood-engine|Flood engine]] with the rain that has fallen so far. The engine is static, so this is a series of still pictures without travel time. The time the sewers had to take the water is the time since the first rain, times the share a pipe sized to the mean inflow can take from the recorded 5-minute steps (the engine's `sewer_time_factor`, computed from the record instead of an assumed triangle).
5. **At risk now** = a building on a pipe that is over capacity now, or in tier Critical or High of the surface picture. **At risk within the hour** = a building that is not at risk now and that the replay finds at risk in one of the next 12 steps (this is what a perfect forecast gives).
6. **Action list:** valves (how many hold, release slowly, empty; the roofs whose valve changed now); street inlets to clear first (pipes that still have room while their street inlets are full, with the water left on the street: the engine's `inlets_full`); buildings to warn (new ones first, with the reason: sewer, surface or both).

The engine and the tracing are imported and not changed. `flood_engine/api.py` includes the router (two lines).

## Roofs and street measures in the scenarios

- **Roof programme (`roofs.programme`, kind `all_roofs`, the default since the team's decision of 10 Dec 2026):** a blue-green store of 83 mm on every roof inside the drainage area, whatever its size; a roof that already has a green roof keeps it. DA036: 3,894 roofs; Wychwood: 3,887 roofs. The engine's optional size rule (`config.ROOF_SIZE_RULE`, off by default since GRO-21; `flood_engine/triage.py`: blue-green from 200 m², green from 50 m², a cistern below; roof size stands in for the unknown roof shape) is **not** applied, so this is an upper bound. For comparison: kind `large_roofs` applies the rule for the blue-green store (DA036: 250 roofs, 170,387 m²; Wychwood: 368 roofs; the programme before the decision), kind `all_eligible` gives every roof the largest store the rule allows it.
- **Start state.** Wet start (default): the stores as the recorded rain of 8 to 15 July leaves them. Dry start: all stores empty.
- **Street measures (`street.py`):** ten measures, added one at a time: the candidate that lowers the flood depth at the buildings of the area most per dollar of its planning cost. Candidates: every street as a green infiltration corridor, every storm or combined pipe as an underground tank and as a relief sewer (engine defaults and costs, [[flood-engine|Flood engine]]). DA036: 9 relief sewers and 1 corridor, 3.1 million CAD by the engine's planning costs; Wychwood: 10 relief sewers, 2.3 million CAD. The choice is made once for the whole storm, on top of the smart roofs, and the same measures are used with passive roofs, so that the two street scenarios differ in the valve only.

## The interface to the release model (GRO-17)

```python
release_step(t, rain_now_mm, forecast_mm_next_h, roofs) -> roofs
```

`roofs` is a list of dicts: `bldg_id`, `roof_type` (`green` | `blue` | `blue_green` | `cistern`), `capacity_mm`, `stored_mm`, `valve` (`open` | `closed` | `throttled`), `controllable`. The function sets `valve` only; the replay does the water balance. Extra keys in a roof dict are kept from step to step. To use a model, set `LIVE_TRIAGE_RELEASE="package.module:function"` or pass `release_fn` to `replay.run`; stored replays made with another model are computed again on the next call.

Placeholder rule: valve closed while it rains or rain is forecast for the next hour; open after 60 dry minutes; closed in between. No staggering between roofs, no sewer levels, no operating modes.

## Parameters and their sources

| Parameter | Value | Source |
|---|---|---|
| Store of a green roof | 20 mm, in the planted layer | [[roof-storage|Roof storage]] (Berretta, Poë & Stovin 2014, pp. 2, 5) |
| Store of a blue-green roof | 12 mm planted layer + 71 mm crates | [[roof-storage|Roof storage]] (Busker et al. 2022, p. 4) |
| Store of a cistern | 5 mm, not to the sewer | [[roof-storage|Roof storage]] (Toronto policy target); "not to the sewer" is an assumption |
| Open valve empties a full crate layer in | 24 h | [[roof-storage|Roof storage]], item 4 (Busker et al. 2022, s. 2.5); **not checked a second time**: the publisher blocks automated reading |
| Slow-release outlet empties it in | 48 h | [[Toronto-Cloudburst-Triage-System|Triage system]], roof options ("1 to 2 days"); the slower end, at a constant rate (assumption) |
| Planted layer dries | half its capacity in 7 days | **Proposal**, derived from one sentence in [[roof-storage|Roof storage]] (Stovin et al. 2015, pp. 163, 169, Sheffield); no Toronto figure found |
| Cistern empties in | 24 h | Assumption without a source; it only matters for the wet start |
| Window for the sewer load | 60 minutes | `contribution_tracing/trace.py` `PEAK_MIN` (a proposal there) |
| Forecast horizon | 60 minutes | Interface agreed for GRO-17 |
| Placeholder: valve opens after | 60 dry minutes | **Proposal**, tied to the 60-minute window |
| Tiers that count as "at risk now" | Critical, High | **Proposal** |
| Roof programme | blue-green (83 mm) on every roof of the area, whatever its size (upper bound) | **Team decision of 10 Dec 2026**; the engine's optional 200 m² rule is not applied (off by default in the engine too since GRO-21) |
| Roof lists by contribution | 80 % of the roof contribution, or the top 50 | **Proposals** |
| Number of street measures | 10 | **Proposal** |
| Planning costs of street measures | engine values | `flood_engine/config.py` `MEASURE_COSTS`, an assumption there |

## How many roofs: choosing by contribution (`selection.py`, `roof_study.py`)

A store on every roof is the upper bound. The question is whether a part of the roofs brings most of the effect, and what the engine's size rule would leave of it.

- **Ranking.** All roofs inside the drainage area (without those that already have a green roof) are ranked by their contribution to the overloaded sewers: the exposed buildings of the area that the tracing attributes to the roof's peak-hour runoff (`trace.run`, `b_attr`, [[contribution-tracing|Contribution tracing]]).
- **Which storms.** The mean of the 13 other past storms of the city-wide screen, **without** the replayed storm of 16 July 2024. Reason: roofs are built before the storm, so the ranking must not know it; ranking on the replayed storm would flatter the result. For comparison only: of the top 50 roofs, 46 (DA036) and 47 (Wychwood) are also in the top 50 of a ranking on the replayed storm.
- **Upstream roofs outside the area.** The tracing follows every roof's runoff down the pipes and credits it with the overloaded pipes downstream of it, so roofs anywhere in the city can count. For these two areas they hardly do: 99.9 % (DA036) and 99.6 % (Wychwood) of the roof contribution to the area's exposed buildings comes from roofs inside the area, because the drainage areas are sewer catchments. The candidates are therefore the roofs inside the area.
- **Why all roofs.** Roofs of 200 m² or more carry only about 35 % of the roof contribution; the rest comes from smaller roofs. This was the reason for the team's decision to include every roof.
- **Limits of the list (both proposals):** as many roofs as carry 80 % of the contribution of all roofs, and the top 50.
- **Programme strings:** `by_contribution:50`, `by_contribution:80%` (in `replay.run` and as `programme` in `POST /replay`).

Passive roofs with an 83 mm store, wet start, worst step of the replay (`data/live_triage/<area>/roof_selection_2024-07-16.json`; figure `data/live_triage/roofs_2024-07-16_da036_da272.png`):

| Area | Roofs with a new store | Share of the roof contribution | Exposed to sewer backup | Critical + High | With the 10 street measures: sewer backup / Critical + High | Held on roofs |
|---|---|---|---|---|---|---|
| DA036 | none | 0 % | 266.3 | 442 | 250.7 / 394 | 4 m³ |
| | top 50 | 33 % | 216.3 | 441 | 201.8 / 393 | 3,710 m³ |
| | top 785 (80 % rule) | 80 % | 112.5 | 431 | 106.4 / 383 | 10,667 m³ |
| | **all 3,894 (team decision, upper bound)** | 100 % | **88.5** | **392** | **83.8 / 344** | 33,348 m³ |
| | *comparison: the 250 roofs of 200 m² or more (engine's rule)* | | 209.0 | 430 | 194.8 / 383 | 10,558 m³ |
| | *comparison: every roof with the store the engine's rule allows it* | | 206.5 | 430 | 192.4 / 383 | 10,891 m³ |
| Wychwood | none | 0 % | 163.5 | 363 | 161.8 / 303 | 13 m³ |
| | top 50 | 26 % | 131.8 | 359 | 130.3 / 302 | 2,711 m³ |
| | top 1,092 (80 % rule) | 80 % | 52.5 | 333 | 51.9 / 279 | 16,382 m³ |
| | **all 3,887 (team decision, upper bound)** | 100 % | **32.2** | **302** | **32.2 / 252** | 38,608 m³ |
| | *comparison: the 368 roofs of 200 m² or more (engine's rule)* | | 114.1 | 345 | 112.6 / 288 | 12,217 m³ |
| | *comparison: every roof with the store the engine's rule allows it* | | 113.6 | 345 | 112.1 / 288 | 12,575 m³ |

- **A fifth to a quarter of the roofs bring most of the effect on the sewers.** DA036: 785 of 3,894 roofs (20 % of the roofs, 32 % of the roof area) give 87 % of the reduction that all roofs give. Wychwood: 1,092 of 3,887 roofs (28 %, 42 % of the roof area) give 85 %. A short list of 50 roofs gives 28 % and 24 %.
- **The surface tiers need nearly all roofs.** With the 80 % lists, buildings in tier Critical or High fall by 11 (DA036) and 30 (Wychwood), against 50 and 61 with all roofs. The ranking looks at the sewers, not at ponding on the surface.
- **The result rests on the small roofs carrying 83 mm.** With the engine's size rule, the sewer indicator falls to 209 (DA036) and 114 (Wychwood) instead of 88 and 32, and giving the small roofs the stores the rule allows them (a 20 mm green roof from 50 m², a 5 mm cistern below) changes this by 1 % or less in this storm. The truth lies between the two; where, depends on how many small roofs are flat and strong enough, which the data do not say.
- **Limits.** The city model has no roof shapes (LoD1 blocks), so it is not known which of the small roofs are flat; a pitched roof cannot hold a crate layer. The load reserve of the roofs is not known either; where it limits the store, the store is smaller (30 mm in Cirkel et al. 2018, [[roof-storage|Roof storage per storm]]). The ranking favours large roofs (runoff grows with roof area). One storm (7 Aug 2018) accounts for about half of the area's exposed buildings summed over the 13 storms, in both areas, so it weighs most in the ranking. The ten street measures are the ones chosen before the decision (on top of the roofs of 200 m² or more); they were not chosen again.
- `python -m live_triage.roof_study --area da036` (from `src/`) writes the file; `python src/live_triage/figure.py --roofs data/live_triage 2024-07-16 da036=… da272=…` draws the figure. About 3 minutes per area with 22 processes.

## Synthetic sewer sensors (`sensors.py`)

**Synthetic, generated from the team's own model. Not measurements; they cannot validate the model.** Toronto publishes no open sewer sensor data. For the idea in [[stage2-offline|Stage 2 without internet]] (a few battery level sensors on a private radio network), this module shows the path sensor → triage → action list with made-up readings.

- **Sites, by triage** (`sensors.site`): the pipes inside the drainage area that are over capacity in the most of the 13 other past storms of the city-wide screen (the replayed storm is left out); ties go to the pipe with more of the area's buildings on it and downstream of it. A site needs at least 50 such buildings and 150 m distance to the sites already chosen. Eight sensors per area. *The numbers 8, 50 and 150 m are proposals.*
- **Readings** (`sensors.readings`): at every 5-minute step of the replay without measures, the flow of the last 60 minutes at the sensor's pipe, as a share of the pipe's capacity (the same load the replay uses), is turned into a water level with Manning's formula for a part-full circular pipe; above capacity the pipe is shown as full. Then noise is added (standard deviation 2 % of the diameter) and 3 % of the readings are dropped. An internet outage from 10:30 to 12:00 is marked per step (`internet: false`); readings continue through it, because the sensors talk to a local gateway by radio. *Noise, share of lost readings and the outage are proposals without a source.* The random seed is fixed, so the file can be reproduced.
- **Alert:** a sensor alerts when two readings in a row are at 0.7 of the diameter or more (*proposal*).
- Run: `python -m live_triage.sensors --area da036` (rule "often", without travel time, as `POST /replay`); the lead-time study below uses `--siting lead`. File: `data/live_triage/<area>/sensors_<storm>.json`, served by `GET /replay/sensors` ([[api-contract|API contract]]). Figure: `python src/live_triage/figure.py --sensors data/live_triage 2024-07-16 da036 da272` → `data/live_triage/<area>/sensors_<storm>.png`.

Storm of 16 July 2024, no measures in place ("buildings downstream" = buildings of the area on the sensor's pipe and on the pipes downstream of it; "at risk" = on a sewer over capacity in the model):

| Sensor | Pipe | Diameter (mm) | Over capacity in past storms | Buildings downstream | Sensor alert | Model: pipe over capacity | Buildings downstream at risk at the alert | … at their peak |
|---|---|---|---|---|---|---|---|---|
| DA036 S1 | SL5745 | 300 | 11 of 13 | 287 | 08:30 | 08:25 | 9 | 132 at 11:05 |
| DA036 S2 | SL51484 | 300 | 10 of 13 | 97 | 08:35 | 08:30 | 6 | 24 at 10:40 |
| DA036 S3 | SL31561 | 300 | 8 of 13 | 304 | 08:40 | 09:10 | 4 | 144 at 11:05 |
| DA036 S4 | SL5394 | 375 | 8 of 13 | 245 | 08:35 | 09:15 | 4 | 157 at 11:05 |
| DA036 S5 | SL5436 | 450 | 8 of 13 | 209 | 09:20 | 09:15 | 4 | 121 at 11:05 |
| DA036 S6 | SL5665 | 375 | 7 of 13 | 227 | 10:15 | 10:15 | 32 | 189 at 11:05 |
| DA036 S7 | SL5695 | 525 | 7 of 13 | 199 | 10:15 | 10:25 | 4 | 161 at 11:05 |
| DA036 S8 | SL31926 | 300 | 7 of 13 | 189 | 10:15 | 10:30 | 4 | 122 at 11:05 |
| DA272 S1 | SL1467548 | 450 | 12 of 13 | 131 | 08:30 | 08:30 | 0 | 106 at 11:00 |
| DA272 S2 | SL1440984 | 300 | 10 of 13 | 112 | 08:35 | 08:30 | 4 | 108 at 10:55 |
| DA272 S3 | SL1442144 | 375 | 10 of 13 | 106 | 08:45 | 09:05 | 0 | 105 at 10:55 |
| DA272 S4 | SL1467807 | 600 | 9 of 13 | 131 | 08:40 | 09:10 | 0 | 106 at 11:00 |
| DA272 S5 | SL50782 | 450 | 8 of 13 | 229 | 09:10 | 09:15 | 0 | 106 at 10:55 |
| DA272 S6 | SL53071 | 300 | 8 of 13 | 193 | 10:15 | 10:15 | 61 | 115 at 10:55 |
| DA272 S7 | SL50697 | 600 | 8 of 13 | 173 | 10:15 | 10:15 | 34 | 89 at 10:55 |
| DA272 S8 | SL50872 | 375 | 7 of 13 | 265 | 10:15 | 10:15 | 59 | 142 at 10:55 |

What this shows, and what it does not:

- The first sensors alert at 08:30, in the first burst of rain; the model then has 10 (DA036) and 4 (DA272) buildings of the area on a sewer over capacity. The peak is at 11:05 with 992 and 735. All eight sensors of both areas have alerted by 10:15, before the demo's internet outage starts.
- **This is not a warning time.** The tracing has no travel time and no backwater: the level at a sensor and the state of the buildings downstream are computed from the same hour of rain at the same step. That the alerts come early has two causes, both built into the set-up: the sensors sit on the pipes that overload most easily, and the alert level (0.7 of the diameter) lies below the pipe's capacity. In the model a rain gauge carries the same information.
- What a real sensor would add is exactly what the model lacks: the measured state of the pipe, including travel time, blockages and backwater. How many minutes that gives needs a hydraulic model or measured levels.
- No comparison with the 311 reports: their timestamps say when a report was filed, not when the flooding began.

## Lead time: rain trigger, travel time in the sewers, sensors upstream (`travel.py`, `sensors.py --siting lead`)

Question: how many minutes of warning does our model give? Three checks, storm of 16 July 2024, no measures in place. Figure: `data/live_triage/lead_2024-07-16_da036_da272.png` (`figure.py --lead`). Files: `data/live_triage/<area>/sensors_lead_2024-07-16.json`.

**1. Rain trigger** (`sensors.rain_trigger`): the trigger fires when 10 mm of rain have fallen within 15 minutes at the area (*a proposal without a source*; thresholds of 5 to 15 mm fire within the same 10 minutes). Counted against `at_risk_now` of the stored replay:

| Area | Trigger | First building at risk | 10 % of the peak | Half of the peak | Peak |
|---|---|---|---|---|---|
| DA036 | 08:25 | -5 min | +0 min | +120 min | +160 min (1,259 buildings) |
| DA272 | 08:25 | -5 min | +5 min | +125 min | +160 min (1,007 buildings) |

The first buildings are at risk in the same 5 minutes as the trigger: the surface model has no flow time, water stands where it falls at once. The two hours to half of the peak are the shape of this storm (three bursts; the first fires the trigger, the third brings the peak), not a general warning time. Other storms were not checked: only this one has a 5-minute rain table.

**2. Travel time in the sewers** (`travel.series`, an option of the replay; `flood_engine` and `POST /replay` are unchanged): every pipe gets the travel time of the full pipe (Manning, n = 0.013: capacity / cross-section; median velocity 1.75 m/s over the city's pipes), and the runoff of a pipe reaches a pipe further down only after the travel time between them, in 5-minute steps. The load stays the mean flow of the last 60 minutes against capacity. *Assumptions:* full-pipe velocity at any filling; pipes without a usable diameter or slope get the median velocity; pure delay without damping, storage, backwater or surcharge. Effect: the first overload of a pipe in the area moves by 3 (DA036) and 4 (DA272) minutes on average, at most by 50 and 60 minutes; the peak number of buildings on sewers over capacity falls from 992 to 956 and from 735 to 729. From the upper end of a pipe in the area to the end of its path the water needs 0 to 28 minutes (median 6, DA036). Minutes, not hours: the areas are about 2 km across.

**3. Sensors placed for lead time** (`sensors.site_lead`): pipes of the area upstream of the pipes that are often over capacity in the 13 other past storms. Score = travel minutes to such a pipe × buildings of the area on it × share of the storms in which it is over capacity × share of its sealed catchment that passes the sensor (*a proposal*). Each sensor alerts at the level its own pipe has when the pipe it guards reaches capacity. Synthetic readings as above, with travel time.

| Sensor | Diameter (mm) | Travel time to the guarded pipe (min) | Share of its catchment passing the sensor | Buildings on the guarded pipe | Alert level | First reading at the alert level | Guarded pipe over capacity | Lead, first reading (min) | Lead, two readings in a row (min) |
|---|---|---|---|---|---|---|---|---|---|
| DA036 S1 | 1050 | 14.3 | 0.27 | 19 | 0.7 | 10:45 | 10:50 | 5 | 0 |
| DA036 S2 | 1350 | 11.4 | 0.31 | 19 | 0.531 | 10:35 | 10:50 | 15 | -5 |
| DA036 S3 | 1350 | 5.2 | 0.59 | 19 | 0.599 | 10:50 | 10:50 | 0 | -5 |
| DA036 S4 | 375 | 3.5 | 0.55 | 18 | 0.602 | 09:15 | 09:15 | 0 | -55 |
| DA036 S5 | 1350 | 3.9 | 0.71 | 19 | 0.625 | 10:50 | 10:50 | 0 | -5 |
| DA036 S6 | 1350 | 2.6 | 0.73 | 19 | 0.623 | 10:50 | 10:50 | 0 | -5 |
| DA036 S7 | 1200 | 7.6 | 0.35 | 27 | 0.682 | 10:55 | 10:50 | -5 | -10 |
| DA036 S8 | 1200 | 7.1 | 0.39 | 4 | 0.163 | 08:30 | 08:30 | 0 | -5 |
| DA272 S1 | 1500 | 11.3 | 0.22 | 7 | 0.465 | 10:25 | 10:25 | 0 | -5 |
| DA272 S2 | 1500 | 9.9 | 0.23 | 7 | 0.472 | 10:20 | 10:25 | 5 | 0 |
| DA272 S3 | 1950 | 7.9 | 0.30 | 7 | 0.352 | 10:25 | 10:25 | 0 | -5 |
| DA272 S4 | 1050 | 5.8 | 0.40 | 7 | 0.47 | 10:25 | 10:25 | 0 | -15 |
| DA272 S5 | 900 | 2.1 | 0.73 | 21 | 0.496 | 10:55 | 10:50 | -5 | -10 |
| DA272 S6 | 1350 | 5.0 | 0.40 | 7 | 0.483 | 10:25 | 10:25 | 0 | -5 |
| DA272 S7 | 1950 | 4.0 | 0.45 | 7 | 0.642 | 10:25 | 10:25 | 0 | -5 |
| DA272 S8 | 1350 | 12.9 | 0.07 | 7 | 0.283 | 10:20 | 10:25 | 5 | -20 |

- Lead from the first reading at the alert level: -5 to 15 minutes (median 0) in DA036 and -5 to 5 (median 0) in DA272. With the rule "two readings in a row" the alert comes after the overload for most sensors (median -5 minutes in both areas), because one 5-minute reading is as long as the travel time.
- **So sewer sensors buy almost no time in areas of this size.** The lead cannot be longer than the travel time (2 to 14 minutes), the 60-minute mean smooths the delay away, and a sensor sees only part (7 to 73 %) of the water of the pipe it guards. The trunk sewers chosen by the score guard pipes with few buildings (4 to 27).
- What sensors do give, without a number from this model: a measured state of the pipe (blockage, backwater) and reports that do not depend on the internet. The earlier signal is the rain.
- Not checked against any measurement; a hydraulic model would be needed to trust single minutes.

## Run times and files

- One scenario of the 5-hour storm (60 steps): 21 to 30 s per area on a 24-core Linux machine, most of it 60 engine runs. The choice of street measures: 83 s (DA036) and about 3 minutes (Wychwood) with 16 processes. This is why the API serves stored replays.
- `python -m live_triage.precompute --area da036` (from `src/`) writes to `data/live_triage/da036/`: `street_<storm>.json`, `replay_<scenario>_<start>_<storm>.json`, `impact_<storm>.json`. The repository holds the wet-start replays; a dry-start request is computed on the first call.
- `python src/live_triage/figure.py --store data/live_triage 2024-07-16 "da036=Briar Hill-Belgravia, DA036|note for the row" "da272=Wychwood, DA272|note"` draws the figures from these files (needs matplotlib only): one timeline per area and the impact figure (one row per area).
- The area bundle `data/da272/` was built with `python -m drainage_areas.package --area-id DA272` ([[drainage-areas|Drainage areas]]), as the bundles of GRO-14.
- Tests: `pytest tests/live_triage` (16 tests, about 20 s; they use the DA036 bundle).

## Limits

- A replay of recorded rain with a perfect one-hour forecast. Nothing here was tested against a real forecast or real-time data.
- Model estimates only. The surface pictures are static: no travel time, so real water arrives later than shown. The sewer load has no hydraulics: no surcharge, backwater or travel time. The two models are not coupled: water that a pipe cannot take in the tracing is not put on the surface of the engine.
- The engine's own preset `hist-2024-07-16` uses about 90 mm at DA036, because its window runs from 15 July 12:00 to 17 July 12:00 and includes the rain of the afternoon before. The replay uses the 73.5 mm recorded on 16 July from 08:00 to 13:00. The two are not comparable.
- The time zone of the gauge time stamps is not stated by the City.
- The sewer indicator differs from `trace.run` for the same hour (266 against 179 exposed buildings in DA036 without measures): the replay counts the runoff generated in the last 60 minutes on wet ground, `trace.run` scales the storm's runoff by the share of rain in the wettest hour.
- A relief sewer raises the capacity of the relieved pipe in the sewer load; the flow further downstream is not reduced.
- One storm, two areas. The storm does not test the smart valve (see above).
- Wychwood: the nearest rain gauge is 2.1 km from the centre of the bundle box.
- The roof programme, the number of street measures and the drying rate are proposals (table above).
