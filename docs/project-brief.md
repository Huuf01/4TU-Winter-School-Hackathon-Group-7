# Toronto Cloudburst Resilience Sandbox — Project Brief

## Overview & Target User

An interactive **3D web GIS cloudburst flood simulation and building triage sandbox** built for **City of Toronto urban and stormwater planners**.

- **Hazard focus:** Intense, localized **rainwater from cloudbursts** (pluvial flash flooding). Because cloudburst storm tracks, intensities, and durations are inconsistent across events—a key limitation highlighted by Kaur et al. (2025) for Toronto's 2005 and 2013 storms—the tool focuses on **synthetic storm scenarios** (configurable rainfall total/intensity, duration, and storm-cell hotspot/track) anchored to Toronto's open elevation, building, and drainage data rather than relying solely on historical storm footprints.
- **Core planning loop:** Open the 3D city view, run a synthetic cloudburst simulation, inspect building-level flood triage, toggle physical flood-reduction measures on eligible buildings (and later streets/open spaces), re-run the simulation in seconds, and compare **Before / After / Δ Depth** and triage shifts across the urban space.
- **No budget optimization constraints:** The tool recommends physically feasible measures per asset and quantifies hydrological and triage impact without imposing municipal budget caps.

## Pilot Area (Area 1 — Downtown West)

- **Area:** **Liberty Village / King West / Fort York** (~2 km², roughly `43.633°N–43.646°N`, `79.428°W–79.400°W`, bounded approximately by Dufferin St, Bathurst St, Queen St W, and Lake Shore Blvd W).
- **Why this area:**
  - Falls inside the High / Very High flood susceptibility zone in Kaur et al. (2025) and Toronto's combined-sewer service area.
  - Dense concentration of newer mid-rise and high-rise flat-roof buildings well suited to roof-scale retention (Milestone 1), alongside older residential/commercial blocks and adjacent parks/open spaces (Garrison Common / Fort York) for Milestone 3.
  - Home to Toronto's tech/startup hub, fitting the Milestone 2 ICT/AI data-center Easter egg.

## Building Triage Criteria

Every building in the pilot area receives a transparent **Triage Tier** (*Critical / High / Moderate / Low*) computed from four factors (extensible in later iterations):

1. **Simulated water depth ($d$):** Maximum/mean ponding depth (m) around the building perimeter from the Python cloudburst model.
2. **Building use:** Derived from Toronto zoning/land-use/civic data (*Critical/Civic* e.g. schools, clinics, transit > *Residential* > *Commercial/Industrial*).
3. **Potential people displacement:** Estimated from `3d-massing` footprint area × estimated storeys (gross floor area proxy) combined with residential use density, triggered when perimeter flood depth exceeds habitability or ground-floor access thresholds.
4. **Estimated building damage:** Relative damage score/band computed from a depth–damage curve applied to ground-floor footprint area and building use.

## Milestones

### Milestone 0 — City-wide Flood Susceptibility Screen (Kaur 2025 rerun)
- **Goal:** Rerun the flood-susceptibility approach of Kaur et al. (2025) on the whole City of Toronto with our open data, to see where cloudburst flooding repeats and to choose the study area.
- **Learning data:** 14 summer storms 2010–2026, identified from spikes in 311 sewer-backup reports; each report carries a postal area (3 characters) and a ward, so the model learns on postal area × ward units. Rain per storm from the City's rain gauges.
- **Improvements over Kaur et al. (2025):** many storms instead of one (2013), and the real `sewer-gravity-mains` network instead of distance to roads as a proxy for sewers. Weakness: coarser locations than Kaur's point data, which is not open.
- **Input → output:** a rain field (past or synthetic storm) → expected extra basement-flooding reports and hit probability per area (GeoPackage + map).
- **Checks:** compared with two simple baselines ("past hits only", "rain only"); test design chosen by Philipp.
- **Result for the team:** a ranked list of candidate study areas (~2 km²), with Area 1 (Downtown West) placed in it.
- **Owner:** Philipp (simulation PC). Linear ticket in team GRO.

### Milestone 1 — Cloudburst Roof-Measure Prototype (with Sewer Capacity)
- **Fast Python simulation:** 5 m × 5 m gridded overland-flow and depression ponding model built from Toronto TIN/DEM (`triangular-irregular-network-tin`), building footprints (`3d-massing`), and spatially varying pipe conveyance capacity derived from `sewer-gravity-mains` (Manning's equation using pipe diameter, invert slope, and combined vs. separate sewer flags; excess runoff beyond pipe capacity remains on the surface as overland flooding), with a pluggable sink array ready for Milestone 3.
- **Synthetic & historical storm controls:** Adjustable rainfall total (mm), duration (h), and optional spatial storm-cell centre/track (with presets anchored to Toronto's 100-year 3h = 79 mm design storm, Kaur et al.'s >78 mm / 2h high-risk threshold, and historical events such as July 2013, Aug 2005, and July 2024).
- **Roof-only measures (per eligible building):**
  - *Extensive Green Roof* (~25 mm retention)
  - *Blue Roof (Controlled Detention)* (~60 mm storage on flat roofs)
  - *Blue-Green Roof* (~80 mm combined storage)
  - *Roof-Connected Cistern / Downspout Disconnection* (for smaller or pitched roofs)
  - *Existing Green Roofs* flagged automatically from `building-permits-green-roofs` so they are not double-recommended.
- **4-factor building triage:** Depth, building use, potential people displacement, and estimated building damage.
- **3D GIS web viewer (MapLibre GL JS):** Clickable 3D buildings coloured by triage tier, flood depth layer, building triage & eligible roof-measure panel, multi-select interventions, live **Re-run Simulation**, and **Before / After / Δ Depth** comparison with portfolio KPIs.

### Milestone 2 — Toggleable ICT/AI Jury Easter Egg ("Involuntary Liquid Cooling")
- **Opt-in UI toggle:** A dedicated button/toggle—**off by default** so the serious urban-planning workflow runs cleanly first—that activates a superheated **"Local AI / GPU Data Center"** building in Liberty Village (building use: *Critical Compute*).
- **Steam simulation:** When floodwater reaches the data center's perimeter, the simulation models water-to-steam vaporization:
  - Visualizes animated rising 3D steam plumes over the building in the GIS viewer, scaled by local floodwater depth.
  - Optionally models a small local evaporation sink in the Python water balance when active.
  - Flags the building triage card with *"GPU Cluster at risk — involuntary liquid cooling detected"* and recommends a **Blue Roof + Rack Elevation**.

### Milestone 3 — Surface & Subsurface Retention + Sewer Relief & Overlay
- **New intervention types (building on Milestone 1's sewer capacity layer):**
  - **Surface retention:** *Wadis / bioswales* along street corridors (`toronto-centreline-tcl`, `green-streets`) and *retention ponds / sunken parks* on parks or large open parcels (`forest-and-land-cover`, `property-boundaries`).
  - **Subsurface retention:** *Underground street retention tanks* and *sewer capacity relief* adding local storage volume ($\text{m}^3$) or pipe conveyance in the drainage layer.
- **Sewer surcharge overlay & UI controls:** Toggleable 3D sewer network / surcharge overlay showing combined vs. separate pipes and overloaded segments alongside street/park intervention controls.

## Decisions

- **Synthetic cloudburst storms over historic-only replays:** Cloudbursts are spatially and temporally inconsistent; Kaur et al. (2025) demonstrated that single-storm maps are storm-track dependent. Synthetic storm controls let planners stress-test arbitrary tracks, intensities, and durations. *Ruled out:* hardcoding only the 2005/2013/2024 historical footprints.
- **Urban planner audience without budget optimization:** Prioritizes physical measure suitability, triage clarity, and hydrological before/after feedback over financial optimization. *Ruled out:* cost-constrained knapsack/budget allocation in the core loop.
- **Pilot Area 1 (Liberty Village / King West / Fort York):** *Provisional until the city-wide screen (Milestone 0) — this contradicts the earlier choice below, because the team agreed on 9 Dec 2026 that the city-wide result picks the study area and Area 1 is a candidate.* Selected over Humber Bay Shores and North York Centre because it combines high 2013 flood susceptibility (Kaur et al. 2025), combined-sewer coverage, dense newer flat-roof buildings for Milestone 1, adjacent open spaces for Milestone 3, and a tech-hub context for Milestone 2.
- **3-milestone sequence (Roofs + Sewers → Easter Egg → Surface/Subsurface Retention & Sewer Overlay):** Includes real `sewer-gravity-mains` pipe conveyance capacity directly in Milestone 1 alongside roof-scale measures for a physically grounded baseline, isolates the Milestone 2 jury Easter egg behind an opt-in button so the baseline demo stays serious, and puts street/park retention measures (wadis, retention ponds, underground tanks, sewer relief) and the sewer surcharge overlay into Milestone 3.
- **Four-factor triage (water depth, building use, people displacement, building damage):** Provides immediate planner-relevant prioritization from open data while leaving room for additional criteria later.
