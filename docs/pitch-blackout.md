# Pitch: when the Internet goes down

The organizers' twist: no Internet, no cloud, no APIs, no streaming data. These are the talking points for the four questions. Feature details are in [[flood-engine|Flood engine]] and [[api-contract|API contract]].

**Slogan: "Don't waste a good flood!"** The storm that cuts the grid also brings the power to keep triage running.

## 1. What runs locally?

- **Everything.** The flood engine is a Python service on one laptop (`localhost:8000`). A run takes under 1 s and needs no GPU and no cloud.
- **The 3D viewer** is a static web app served from the same laptop (`localhost:5173`, or a USB stick). It can be shown on any screen on the local network.
- **Fallback:** if the engine laptop is down, the viewer switches to its built-in in-browser engine (`localSurrogateEngine`). It gives coarser numbers, but triage still works.
- **Blackout mode** (the **Offline** toggle in the top bar) draws the map from our own street, park and sewer layers, not OpenStreetMap. Measured with Blackout mode on: **0 requests leave the laptop**, against 163 OpenStreetMap tile requests without it.

## 2. What data is stored?

- **The Area 1 bundle** (about 12 MB):
  - 2,169 buildings with height, use and green-roof status;
  - the 5 m terrain;
  - paved surfaces;
  - 1,391 sewer pipes;
  - streets and parks;
  - the gauge records of the 2013 and 2024 storms.
- It all comes from Toronto Open Data and was downloaded once before the event. Nothing is fetched at run time.
- **No personal data.** People counts are estimates from floor area. Run results are written as GeoTIFFs on the laptop (`runs/`).

## 3. What happens when sensors and services go silent?

- **Rain gauges or weather APIs down:** type in the rain from a radio, phone or eyewitness report ("about 90 mm in 2 hours") under Synthetic Storm. The Blackout indicator says this on screen.
- **Historical storms stay available** as calibrated presets: July 2013 and July 2024.
- **The engine needs no live data.** It only needs rain depth and duration.
- **Grid power down:** micro-hydro turbines in roof downspouts turn the storm itself into electricity.
  - In the July 2024 storm, Area 1's roofs give about **2,900 kWh** in total (E = η·ρ·g·V·H, η = 0.6).
  - One 106 m tower gives about 58 kWh in the July 2013 storm. That runs a 150 W triage hub (laptop, mesh radio, router, light) for about 16 days.
  - Sewer-outfall turbines are a further option, but the drop at an outfall is small, so we didn't model them.

## 4. What is client-side, and who still gets helped?

- **In the browser:** the map, the triage colours, the building cards, the before/after comparison, roof measures and the in-browser fallback engine. One laptop and a screen in a field command post is enough.
- **Who it helps:**
  - **City and emergency planners:** they see which buildings are Critical (deep water, many residents, high damage) and send crews there first.
  - **Residents in Critical buildings:** they get a warning and an evacuation priority.
  - **Critical facilities:** the GPU data centre mode shows how a facility at risk is flagged and protected (blue roofs and raised racks).
- The flood-power figure on each building card shows which buildings could host an off-grid local hub.
