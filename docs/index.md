# Index

## Mission or project

Build an interactive 3D web GIS cloudburst flood simulation and building triage sandbox for City of Toronto urban planners, using Toronto open geospatial data (including `sewer-gravity-mains` capacity) and a fast Python overland-flow model in Downtown West (Liberty Village / King West / Fort York). Done means planners can run synthetic or historical cloudburst scenarios, inspect building triage (water depth, building use, potential people displacement, and estimated building damage), toggle roof-level measures (M1), activate a toggleable superheated GPU Data Center steam Easter egg (M2), and extend to surface/subsurface street and park retention with sewer surcharge overlays (M3) to compare before-and-after urban flood impacts live. A city-wide flood-susceptibility screen (Milestone 0: a rerun of Kaur et al. 2025 on 14 storms of 311 sewer-backup reports and Toronto open data) shows where cloudburst flooding repeats and confirms or replaces the pilot area.

## Pages

<!-- One line per page, added by promote: [[Page name]]: what it holds. -->

[[toronto-datasets|Toronto datasets]]: open Toronto data for rain, flood events, sewers, terrain and measures; what we checked; prior work using it.
[[project-brief|Project brief]]: refined concept, pilot area (Area 1), 4-factor triage criteria, 3-milestone roadmap, and key decisions.
[[data-layer|Data layer]]: start here for the Toronto data: area bundles under data/, the CityGML (CityJSON) city model, known limits, how to rebuild.
[[api-contract|API contract]]: request/response between flood engine and web viewer (storm, measures, depth, 4-factor triage, KPIs).
[[citywide-screen|City-wide screen]]: Milestone 0 result: rerun of Kaur 2025 on 14 storms, tests against baselines, candidate study areas, where Area 1 stands, limits.
[[contribution-tracing|Contribution tracing]]: city-wide, per rain: which roofs, roads and paved areas load the overloaded sewers; tables, run times, check against 311, limits.
[[drainage-areas|Drainage areas]]: 282 fixed sewer-catchment areas with a source profile each (roofs / roads / other paved / unpaved, density, risk), area types, shortlist of study areas, `POST /trace`.
[[roof-storage|Roof storage per storm]]: recommended storage per roof type (green, blue, blue-green, cistern) with sources; storm start state; what changes in the engine and the roof triage.
[[budget-cuts|Budget cuts]]: the three features removed for the budget curveball (trained model, smart valves, blackout mode), before/after and the numbers behind each cut.
[[live-triage|Live triage during a storm]]: stage 2: replay of a recorded storm in 5-minute steps for a study area; at risk now, action list, five scenarios (passive roofs and street measures; smart valves as the comparison before the budget cuts), impact figure, `POST /replay`, interface to the release model, limits.
[[stage2-offline|Stage 2 without internet]]: triage playbooks prepared before the season, a few sewer level sensors on a private radio network, synthetic sensor data as a demo only.
[[pitch-graphics|Pitch graphics]]: three animations for the pitch (our data layer by layer; trained model vs. sewer model, "first cut"; how the risk areas form), what every line and colour means, files in `docs/pitch-graphics/`.
[[sandbox-demo|Cloudburst Sandbox demo]]: 1:47 screen recording of the 3D web viewer on Rockcliffe-Smythe 3 (July 2024 storm, building/pipe inspection, roof and grey infrastructure measures, Highview Park basin, baseline vs. with-measures comparison).
