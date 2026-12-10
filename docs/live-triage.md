# Live triage during a storm (stage 2)

Answers, **step by step during a storm**: which buildings are at risk now, whose water it is, and what to do (roof valves, street inlets, buildings to warn). Stage 1 says where to retrofit before a storm ([[drainage-areas|Drainage areas]]); stage 2 runs a storm through one of these areas. Built in GRO-18. Code: `src/live_triage/`. Stored results: `data/live_triage/<area>/`. Route: `POST /replay` ([[api-contract|API contract]]).

**It is a replay, not live data.** The City publishes the rain-gauge files monthly and no open sewer sensor data exist. The replay feeds recorded rain into the models in 5-minute steps, as a live feed would. The "forecast" is the recorded rain of the next 60 minutes, a perfect forecast; a real forecast is worse. All numbers are model estimates, not observations.

## In short

- **Storm:** 16 July 2024, 08:00 to 13:00, from the City's 5-minute rain gauges (`data/citywide/rain_5min/`). At Briar Hill-Belgravia (DA036) it brought 73.5 mm, 34.3 mm in the wettest 60 minutes (to 11:05). The gauge RG_045 stands 130 m from the centre of the area.
- **Five scenarios:** no measures; passive roofs (stores with an outlet that is always slowly open); passive roofs plus street measures chosen with the flood engine; smart roofs (the same stores, valves set by the release model of GRO-17); smart roofs plus the same street measures.
- **After the budget cuts of 10 Dec 2026 the solution is passive roofs plus street measures** ([[budget-cuts|Budget cuts]]). The two smart scenarios stay as the comparison "before the cuts".
- **Result for DA036 (3,899 buildings), worst step of the replay:**

| Scenario | Buildings Critical + High | People displaced (estimate) | Buildings exposed to sewer backup (weighted) | Buildings at risk now, worst step | Water held back |
|---|---|---|---|---|---|
| No measures | 442 | 4,415 | 266.3 | 1,259 | 4 m³ |
| Passive roofs | 430 | 4,134 | 209.0 | 1,127 | 10,558 m³ |
| **Passive roofs + 10 street measures (after the cuts)** | **383** | **3,845** | **194.8** | **1,066** | **10,617 m³** |
| Smart roofs (placeholder rule; cut) | 425 | 4,134 | 206.3 | 1,123 | 11,494 m³ |
| Smart roofs + 10 street measures (before the cuts) | 378 | 3,845 | 192.1 | 1,062 | 11,553 m³ |

- **Second area, Wychwood (DA272, 3,892 buildings, 77.2 mm):** roofs are the leading source of the sewer load there (39 %, [[drainage-areas|Drainage areas]]); in DA036 they are not (33 %). Same storm, same rules:

| Scenario | Buildings Critical + High | People displaced (estimate) | Buildings exposed to sewer backup (weighted) | Buildings at risk now, worst step | Water held back |
|---|---|---|---|---|---|
| No measures | 363 | 3,525 | 163.5 | 1,007 | 13 m³ |
| Passive roofs | 345 | 3,277 | 114.1 | 776 | 12,217 m³ |
| **Passive roofs + 10 street measures (after the cuts)** | **288** | **2,634** | **112.6** | **724** | **12,217 m³** |
| Smart roofs (placeholder rule; cut) | 343 | 3,198 | 112.3 | 775 | 13,327 m³ |
| Smart roofs + 10 street measures (before the cuts) | 287 | 2,555 | 110.9 | 723 | 13,327 m³ |

- **Roofs help the sewers more than the surface, in both areas.** With passive roofs sewer backup falls by 22 % in DA036 and by 30 % in Wychwood (23 % and 31 % with smart roofs); buildings in tier Critical or High fall by 3 % and 5 % (4 % and 6 %). The street measures add the larger step on the surface (to −13 % and −21 % with passive roofs) and almost nothing against sewer backup in Wychwood.
- **The cut of the smart valves costs little in this storm:** before and after the cuts differ by 5 buildings in tier Critical or High in DA036 (378 against 383) and by 1 in Wychwood (287 against 288), and by about 1 % of the sewer-backup indicator.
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

- **Roof programme (`roofs.programme`, kind `large_roofs`):** a blue-green store on every roof inside the drainage area that the engine's roof rules allow one on (footprint of 200 m² or more, `flood_engine/triage.py`). DA036: 250 roofs, 170,387 m²; Wychwood: 368 roofs. Existing green roofs stay as they are. Kind `all_eligible` adds a green roof or a cistern on every other eligible roof; it is an upper bound and not used in the scenarios.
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
| Roof programme | blue-green on every eligible roof of 200 m² or more (upper bound); or the roofs chosen by contribution: 80 % of the roof contribution, or the top 50 | **Proposals**; the 200 m² limit is the engine's |
| Number of street measures | 10 | **Proposal** |
| Planning costs of street measures | engine values | `flood_engine/config.py` `MEASURE_COSTS`, an assumption there |

## How many roofs: choosing by contribution (`selection.py`, `roof_study.py`)

A store on every roof of 200 m² or more is the upper bound. The question is whether a few roofs bring most of the effect.

- **Ranking.** The eligible roofs (the engine's rule stays the filter: 200 m² or more, inside the drainage area) are ranked by their contribution to the overloaded sewers: the exposed buildings of the area that the tracing attributes to the roof's peak-hour runoff (`trace.run`, `b_attr`, [[contribution-tracing|Contribution tracing]]).
- **Which storms.** The mean of the 13 other past storms of the city-wide screen, **without** the replayed storm of 16 July 2024. Reason: roofs are built before the storm, so the ranking must not know it; ranking on the replayed storm would flatter the result. For comparison only: of the top 50 roofs, 49 (DA036) and 44 (Wychwood) are also in the top 50 of a ranking on the replayed storm.
- **Upstream roofs outside the area.** The tracing follows every roof's runoff down the pipes and credits it with the overloaded pipes downstream of it, so roofs anywhere in the city can count. For these two areas they hardly do: 99.9 % (DA036) and 99.6 % (Wychwood) of the roof contribution to the area's exposed buildings comes from roofs inside the area, because the drainage areas are sewer catchments. The candidates are therefore the roofs inside the area. Roofs of 200 m² or more carry about 35 % of the roof contribution; the rest comes from smaller roofs, which the engine's rule excludes from a blue-green store.
- **Limits of the list (both proposals):** as many roofs as carry 80 % of the contribution of all eligible roofs, and the top 50.
- **Programme strings:** `by_contribution:50`, `by_contribution:80%` (in `replay.run` and as `programme` in `POST /replay`).

Passive roofs with an 83 mm store, wet start, worst step of the replay (`data/live_triage/<area>/roof_selection_2024-07-16.json`; figure `data/live_triage/roofs_2024-07-16_da036_da272.png`):

| Area | Roofs with a new store | Share of the roof contribution | Exposed to sewer backup | Critical + High | With the 10 street measures: sewer backup / Critical + High | Held on roofs |
|---|---|---|---|---|---|---|
| DA036 | none | 0 % | 266.3 | 442 | 250.7 / 394 | 4 m³ |
| | top 31 (80 % rule) | 80 % | 223.6 | 441 | 209.0 / 393 | 3,367 m³ |
| | top 50 | 89 % | 217.5 | 441 | 203.2 / 393 | 4,134 m³ |
| | all 250 (upper bound) | 100 % | 209.0 | 430 | 194.8 / 383 | 10,558 m³ |
| Wychwood | none | 0 % | 163.5 | 363 | 161.8 / 303 | 13 m³ |
| | top 50 | 71 % | 131.1 | 359 | 129.6 / 301 | 3,941 m³ |
| | top 77 (80 % rule) | 80 % | 125.1 | 358 | 123.6 / 300 | 5,039 m³ |
| | all 368 (upper bound) | 100 % | 114.1 | 345 | 112.6 / 288 | 12,217 m³ |

- **A few roofs bring most of the effect on the sewers.** DA036: 31 of 250 roofs (12 % of the roofs, 32 % of their area) give 75 % of the reduction that all roofs give; 50 roofs give 85 %. Wychwood: 77 of 368 roofs (21 % of the roofs, 41 % of their area) give 78 %; 50 roofs give 66 %.
- **The surface tiers need many roofs.** With the short lists, buildings in tier Critical or High fall by 1 (DA036) and 4 to 5 (Wychwood); the reduction with all roofs (12 and 18 buildings) comes mostly from the roofs lower in the ranking. The ranking looks at the sewers, not at ponding on the surface.
- **Limits.** The ranking favours large roofs (runoff grows with roof area). One storm (7 Aug 2018) accounts for about half of the area's exposed buildings summed over the 13 storms, in both areas, so it weighs most in the ranking. Whether a roof can carry 83 mm of water is not known; where the roof load limits it, the store is smaller (30 mm in Cirkel et al. 2018, [[roof-storage|Roof storage per storm]]) and the effect with it.
- `python -m live_triage.roof_study --area da036` (from `src/`) writes the file; `python src/live_triage/figure.py --roofs data/live_triage 2024-07-16 da036=… da272=…` draws the figure. About 1.5 minutes per area with 20 processes.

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
