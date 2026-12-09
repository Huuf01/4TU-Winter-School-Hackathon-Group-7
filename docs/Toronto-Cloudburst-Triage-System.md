# Toronto Cloudburst Triage System: Concept

_Last updated: 2026-12-09_

## Contents

- [Purpose and scope](#purpose-and-scope)
- [How it works](#how-it-works)
- [Data inputs](#data-inputs)
- [Stage 1: technical eligibility](#stage-1-technical-eligibility)
- [Stage 2: storage capacity per roof](#stage-2-storage-capacity-per-roof)
- [Stage 3: priority score](#stage-3-priority-score)
- [Recommendation logic](#recommendation-logic)
- [System architecture](#system-architecture)
- [Roof selection criteria](#roof-selection-criteria)
- [GIS suitability model](#gis-suitability-model)
- [Offline release control](#offline-release-control)
- [Outputs and users](#outputs-and-users)
- [Limitations and open questions](#limitations-and-open-questions)
- [Next steps](#next-steps)

## Purpose and scope

The triage system picks the Toronto roofs where green or blue-green roofs do the most good against cloudbursts, sizes the water each roof can hold, and then tests the chosen set against simulated storms. It answers three questions in order: which roofs, which roof type and storage depth, and whether the network holds enough water for a design storm.

- **Hazard:** short, intense summer cloudbursts that overload sewers and flood basements. The reference event is July 16, 2024, when nearly 100 mm fell in about 3 hours and 311 logged more than 700 basement-flooding calls that day.
- **Decision supported:** where to invest roof subsidies or retrofits, and how much storage to require, alongside the city's [Basement Flooding Protection Program](https://www.toronto.ca/services-payments/water-environment/managing-rain-melted-snow/basement-flooding/basement-flooding-protection-program/).
- **Users:** Toronto Water, City Planning, TRCA, and large owners such as Toronto Community Housing and the school boards.
- **Out of scope:** Lake Ontario high water and riverine floodplain works such as the Port Lands project.

## How it works

The system screens every roof in three stages, recommends a roof type, then tests the whole set against design storms before anything is built.

```mermaid
flowchart LR
    A["Data inputs<br/>Buildings, LiDAR,<br/>311 calls, sewers"] --> B["1 · Eligibility<br/>Slope, area, load,<br/>roof life, conflicts"]
    B --> C["2 · Storage<br/>Depth in mm from<br/>spare load, then m³"]
    C --> D["3 · Priority score<br/>Need, impact,<br/>feasibility, equity"]
    D --> E["Recommendation<br/>Smart or passive<br/>blue-green, or green"]
    E --> F["Simulation test<br/>Design storms,<br/>dry and wet start"]
    F --> G{"Holds the<br/>design storm?"}
    G -- yes --> H["Outputs<br/>Map, scorecard,<br/>shortlist, sheets"]
    G -- "no: add roofs, deepen storage,<br/>or add street-level storage" --> E
```

If the chosen roofs do not hold enough water for a sewershed, the loop goes back: more roofs, deeper storage, or a handover of the remaining volume to street-level and sewer measures.

## Data inputs

Eleven datasets feed the system. Most are open city or provincial data. Sewer capacity and structural data need Toronto Water and owner input. Dataset names below are the expected sources, still to be confirmed with each data owner.

| Data | Likely source | Used for | Access |
| --- | --- | --- | --- |
| Building footprints and 3D massing | City of Toronto Open Data | Roof area, height, roof form | Open |
| LiDAR point cloud and orthophotos | Ontario GeoHub, City of Toronto | Roof slope, flat-roof detection, existing solar, HVAC and green roofs | Open |
| Property and assessment records | MPAC, City property data | Construction year, building type, ownership | Licensed |
| Building permits | City of Toronto Open Data | Recent roof renewals, structural work, Green Roof Bylaw installs | Open |
| Structural capacity | Owner drawings, engineer surveys | Spare load capacity in kg/m² | Per building |
| Basement Flooding Protection Program study areas | Toronto Water | Priority areas and planned sewer works | Open |
| 311 basement flooding and catch basin requests | City of Toronto Open Data | Observed flood hotspots | Open |
| Sewer network and sewersheds | Toronto Water | Combined vs separated sewers, capacity shortfall per sewershed | Internal |
| Overland flow and ponding models | Toronto Water, TRCA | Surface flooding depth and flow paths | Internal |
| Heat vulnerability and equity layers | Toronto Public Health, Social Development | Co-benefit scoring | Open |
| Rainfall IDF curves and radar | Environment and Climate Change Canada | Design storms for the simulation | Open |

## Stage 1: technical eligibility

Stage 1 removes roofs that cannot take any vegetated system, so only feasible roofs are scored. Thresholds are starting values for calibration with Toronto roofers and structural engineers.

| Filter | Pass for green roof | Pass for blue-green roof | Data |
| --- | --- | --- | --- |
| Roof slope | 0 to 15° (up to 30° with anti-slip) | 0 to 2% | LiDAR |
| Usable roof area | 20 m² or more | 200 m² or more | Footprints, orthophotos |
| Spare structural capacity | 60 kg/m² or more | 150 kg/m² or more | Engineer survey, or a class estimate from age and type |
| Roof covering life left | 15 years or more, or due for renewal | Same | Permits, owner records |
| Conflicting uses | Free area after solar, HVAC, access routes | Same | Orthophotos |
| Existing green roof | None | None, or one that can be upgraded | Bylaw permits, imagery |

Where no engineer survey exists, spare capacity is estimated from construction era and structure type and flagged as **unverified**. Unverified roofs can be ranked, but never recommended for construction until a survey confirms them.

## Stage 2: storage capacity per roof

Each eligible roof gets a storage depth in millimetres, limited mainly by its spare structural capacity: 1 mm of stored water weighs 1 kg/m². Depth times roof area gives the volume the roof can hold.

```math
D_{bg} = 25 + \min\left(100,\ \max\left(0,\ C_{spare} - 100\right)\right)
```

```math
V = A \times (D - F_0) / 1000
```

- `D` is total storage depth in mm: 25 mm in the green layer, plus a blue crate layer capped at 100 mm.
- `C_spare` is spare load capacity in kg/m² after code snow and rain-on-snow loads. 100 kg/m² is reserved for the saturated green layer and crates.
- `A` is usable roof area in m². `V` is the volume available in m³.
- `F_0` is the water already in the roof when the storm starts, from rain in the previous days.

| Roof class | Spare capacity | Storage depth D | Empty at storm start? |
| --- | --- | --- | --- |
| Not suitable | under 60 kg/m² | 0 mm | – |
| Extensive green roof | 60 to 149 kg/m² | 25 mm | Only after 2 to 3 dry days |
| Blue-green, passive outlet | 150 kg/m² or more | 75 to 125 mm | Partly: slow outlet drains over 1 to 2 days |
| Blue-green, smart valve | 150 kg/m² or more | 75 to 125 mm | Yes: valve empties the crates before a forecast storm |

**Winter design.** Smart valves switch to winter mode from first frost to spring and keep the crate layer empty. Stored water and peak snow load then never coincide, and outlets and overflows must be heated or protected from ice.

## Stage 3: priority score

Eligible roofs are ranked by a 0–100 score that weights flood need and hydraulic impact highest, because the goal is fewer flooded basements, not more green roofs. Each criterion is normalised to 0–1 across the city before weighting.

```math
S = 100 \times \left(0.35\,N + 0.30\,H + 0.25\,F + 0.10\,B\right)
```

| Component | Weight | Criteria | Data |
| --- | --- | --- | --- |
| N: flood need | 35% | 311 basement-flooding calls per km² around the building, sewershed capacity shortfall, modelled ponding depth, location in a priority study area | 311 requests, Toronto Water models |
| H: hydraulic impact | 30% | Storage volume V in m³, roof drains to a combined or overloaded sewer, upstream position in the sewershed | Stage 2, sewer network |
| F: feasibility | 25% | Verified structure, roof renewal due within 5 years, single owner or public owner, no conflict with solar | Permits, ownership |
| B: co-benefits | 10% | Heat vulnerability, low tree canopy, equity-priority neighbourhood | Public Health, Social Development |

Weights are a starting proposal for workshops with Toronto Water and Planning. The simulation engine is the tool for testing whether a different weighting removes more water from the sewers.

## Recommendation logic

Each roof gets one of four recommendations, chosen by its storage class and its rank:

1. **Blue-green roof with smart valve:** passes the blue-green filters, verified structure, and is in the top tier of scores or in a sewershed with a capacity shortfall.
2. **Blue-green roof with passive outlet:** passes the blue-green filters, but the owner cannot run a connected valve, or the score is below the top tier.
3. **Extensive green roof:** passes only the green-roof filters.
4. **Not suitable / survey first:** fails Stage 1, or the structure is unverified.

Roofs are then added in score order, sewershed by sewershed, until the roofs' combined storage meets that sewershed's target volume for the design storm. That target is the volume the sewers cannot carry, taken from Toronto Water's models.

## System architecture

The system has five layers. Data flows down from sources to applications, and the simulation engine sends any storage gap back to the triage engine until each sewershed's target is met.

```mermaid
flowchart TB
    subgraph L1["1 · Data sources"]
        direction LR
        S1["City open data<br/>Footprints, LiDAR,<br/>permits, 311 calls"]
        S2["Toronto Water<br/>Sewers, sewersheds,<br/>hydraulic models"]
        S3["Owner surveys<br/>Structural capacity,<br/>roof condition"]
        S4["Weather data<br/>ECCC IDF curves,<br/>radar, forecasts"]
    end
    subgraph L2["2 · Data platform"]
        direction LR
        P1["Ingestion pipelines<br/>Scheduled loads, cleaning,<br/>quality flags per field"]
        P2["Roof register<br/>One record per building,<br/>spatial database, versioned"]
        P3["Synthetic data<br/>Simulated buildings and<br/>storms for testing"]
    end
    subgraph L3["3 · Triage engine"]
        direction LR
        T1["Eligibility<br/>Slope, area, load,<br/>roof life, conflicts"]
        T2["Storage sizing<br/>Depth in mm and<br/>volume in m³"]
        T3["Scoring model<br/>0–100 score, with<br/>weights set by staff"]
        T4["Allocation<br/>Adds roofs until a<br/>sewershed target"]
    end
    subgraph L4["4 · Simulation engine"]
        direction LR
        M1["Scenario builder<br/>Roof set, storm,<br/>start state"]
        M2["Storm generator<br/>Design, historic,<br/>synthetic storms"]
        M3["Roof model<br/>5-minute water<br/>balance per roof"]
        M4["Sewer model<br/>Reservoir screen or<br/>SWMM-type link"]
    end
    subgraph L5["5 · Applications"]
        direction LR
        U1["Web map<br/>Roofs by type,<br/>score and volume"]
        U2["Scorecard<br/>Storage vs gap<br/>per sewershed"]
        U3["Shortlist<br/>Survey list and<br/>owner fact sheets"]
        U4["API and exports<br/>Feeds other city<br/>systems, CSV, GIS"]
    end
    L1 --> L2 --> L3 --> L4 --> L5
    L4 -. "gap: re-allocate" .-> L3
```

The synthetic data generator lets the whole pipeline be built and tested before real structural and sewer data arrive. Later, sensors on smart-valve roofs and 311 calls after real storms feed back into the data platform to calibrate the models.

### Core data objects

| Object | Key fields | Created by | Used by |
| --- | --- | --- | --- |
| Roof record | Building ID, roof geometry, area, slope, spare capacity, verified flag, sewershed, recommendation, depth, volume, score | Data platform, triage engine | All layers |
| Sewershed | ID, sewer type, capacity, storage target in m³ | Toronto Water feed | Allocation, scorecard |
| Storm | Type (design, historic or synthetic), rain per 5 minutes, rain in the days before | Storm generator | Simulation |
| Scenario | Roof set, storm, start state, parameter version | Scenario builder | Simulation, scorecard |
| Result | Water stored and overflowing per roof, flood volume and peak flow per sewershed | Simulation engine | Applications, allocation |

### Technology options

- **Database:** a spatial database such as PostGIS for the roof register, versioned so every scenario can be rerun.
- **Engines:** Python with GeoPandas for triage rules and the roof model; EPA SWMM for detailed sewer tests.
- **Applications:** a web map on the city's GIS platform, with CSV and GIS exports for other teams.

## Roof selection criteria

Sixteen criteria decide whether a Toronto roof suits a green or blue-green retrofit. Nine are technical pass/fail tests; seven set priority among the roofs that pass. Structural capacity decides most cases, and in Toronto it must be confirmed by a structural engineer licensed in Ontario before a green roof goes on an existing building ([City of Toronto](https://www.toronto.ca/services-payments/water-environment/environmental-grants-incentives/green-your-roof/)).

### Technical suitability (pass/fail)

| Criterion | Green roof retrofit | Blue / blue-green retrofit | GIS layer or source |
| --- | --- | --- | --- |
| Roof slope | Flat to about 15°; up to 30° with anti-slip measures | Under 2% for controlled-flow drains ([Philadelphia Water](https://water.phila.gov/development/?p=5390)) | LiDAR digital surface model |
| Usable area | 20 m² or more after obstructions | 200 m² or more | Footprints minus obstructions |
| Spare structural capacity | More than 60 kg/m² for extensive systems ([Applied Sciences, 2025](https://www.mdpi.com/2076-3417/15/19/10786/xml)) | Saturated green layer plus stored water; Philadelphia caps ponding at 4–6 inches ([Philadelphia Water](https://water.phila.gov/pool/files/smgm-f-12-blue-roofs.pdf)) | Engineer assessment; era and structure type as first estimate |
| Waterproofing and roof age | Root-resistant membrane, enough life left | Membrane that accepts long-term ponding ([Building Enclosure](https://buildingenclosureonline.com/articles/86698-design-considerations-for-blue-roofs)) | Permits, owner records |
| Rooftop obstructions and utilities | Clear area around HVAC, hatches, skylights | Utilities protected from ponded water ([Philadelphia Water](https://water.phila.gov/development/?p=877)) | Orthophotos, LiDAR |
| Drains | Working drains and overflows | Restrictors sized to release rate and ponding depth; empties within 72 hours ([Philadelphia Water](https://water.phila.gov/development/?p=283)) | Roof plans, site survey |
| Tree overhang | Acceptable | Avoid: leaves clog the controlled drains ([NY Engineers](https://www.ny-engineers.com/mep-design/plumbing-design-services/blue-roof-design)) | Tree canopy layer, buffer around roof |
| Maintenance access | Safe, permanent access | Permanent access for inspection ([Philadelphia Water](https://water.phila.gov/development/stormwater-plan-review/manual/appendices/f-design-guidance-checklists/f-20-blue-green-roofs/)) | Site survey |
| Permits and standards | Toronto Green Roof Construction Standard and a building permit ([Eco-Roof terms](https://www.toronto.ca/wp-content/uploads/2022/07/8f40-Eco-Roof-Incentive-Program-Terms-and-Conditions-2022.pdf)) | Same, plus heritage review where relevant | Heritage register, permits |

### Priority (scored)

| Criterion | What it measures | GIS layer or source |
| --- | --- | --- |
| Flood need | 311 basement-flooding calls nearby, priority study areas, modelled ponding | 311 open data, Basement Flooding Protection Program areas, Toronto Water models |
| Sewer connection | Roof drains to a combined or overloaded sewer | Sewer network, sewersheds |
| Storage contribution | Volume the roof can hold, in m³ | Stage 2 output |
| Ownership and use | Single, public or institutional owner; larger roofs tend to belong to companies ([ISPRS, 2020](https://isprs-annals.copernicus.org/articles/VI-4-W2-2020/87/2020/)) | Assessment and property data |
| Competition with solar | Roof already suited to or used for PV ([Urban Forestry & Urban Greening, 2023](https://scholarlypublications.universiteitleiden.nl/access/item%3A3566557/download)) | Solar potential, orthophotos |
| Sun, shade and height | Plant survival; very tall roofs score lower for habitat | Solar radiation from LiDAR, 3D massing |
| Co-benefits | Heat, air quality, habitat, equity | Land cover, green spaces, heat vulnerability, highway and industrial layers |

A 2025 study of Toronto green roof placement found residents weight air quality highest (0.35) and flood regulation lowest (0.18) ([Jung et al., 2025](https://scholarlypublications.universiteitleiden.nl/access/item%3A4256202/view)). For a cloudburst program, flood need should still lead the score, with co-benefits as a tie-breaker.

## GIS suitability model

The model is a six-step GIS pipeline with one record per building: it extracts each roof from LiDAR, applies the pass/fail tests, sizes storage, and ranks roofs with a weighted overlay. Most methods in the literature combine LiDAR-derived slope, area, orientation and load-bearing with a multi-criteria analysis ([ISPRS, 2020](https://isprs-annals.copernicus.org/articles/VI-4-W2-2020/87/2020/); [Padua study](https://thesis.unipd.it/handle/20.500.12608/82498)).

```mermaid
flowchart LR
    G1["1 · Ingest layers<br/>LiDAR, orthophotos, 3D massing,<br/>sewers, 311 calls, tree canopy,<br/>joined by building ID"] --> G2["2 · Roof extraction<br/>Clip LiDAR to each footprint,<br/>slope, aspect, roof planes,<br/>detect obstructions"]
    G2 --> G3["3 · Suitability filters<br/>Pass/fail per roof type:<br/>slope, area, load, canopy,<br/>drains, access, permits"]
    G3 --> G4["4 · Storage capacity<br/>Depth from spare load,<br/>volume = usable area × depth,<br/>unverified structure flagged"]
    G4 --> G5["5 · Priority overlay<br/>Layers normalised to 0–1,<br/>weighted sum set by staff,<br/>flood need weighted highest"]
    G5 --> G6["6 · Aggregate and publish<br/>Totals per sewershed and<br/>100 m grid; roof register,<br/>web map and shortlist"]
```

Structural survey results flow back into step 4, so a roof's status moves from estimated to verified without rerunning the whole model.

| Step | Main GIS operations | Tools |
| --- | --- | --- |
| 1 · Ingest layers | Load all layers in one projected coordinate system; join everything to the building ID | PostGIS, GDAL |
| 2 · Roof extraction | Normalised surface model (DSM minus DTM) clipped to footprints; slope and aspect rasters; zonal statistics per roof; roof-plane segmentation | PDAL, WhiteboxTools or ArcGIS Pro |
| 2 · Obstructions | Detect HVAC, solar and skylights from the city's very-high-resolution imagery, about 7 cm per pixel ([U of T](https://www.artsci.utoronto.ca/node/7505)) | Image classification |
| 3 · Filters | SQL rules per roof type; tree canopy buffer for blue roofs | PostGIS |
| 4 · Capacity | Depth and volume formulas from Stage 2 | Python, GeoPandas |
| 5 · Priority | Kernel density of 311 flood calls; overlay with study areas, sewersheds and co-benefit layers; normalise and weight | QGIS or ArcGIS, GeoPandas |
| 6 · Aggregate | Sums per sewershed and 100 m grid cell; publish layers and the roof register | PostGIS, city GIS platform |

## Offline release control

The release system runs on a city-owned private network: sewer sensors and roof units talk over low-power radio to neighbourhood gateways, and the gateways link to an on-premises control centre over private fibre or LTE. The public internet only adds weather forecasts and remote access. Every roof carries a battery and its own stored rules, so it keeps working if the network or the grid fails.

```mermaid
flowchart TB
    NET["Internet (optional)<br/>Weather forecasts,<br/>remote access"]
    CC["City control centre<br/>On-premises server, release<br/>optimiser, operator dashboard"]
    GW["Neighbourhood gateway<br/>Edge controller keeps running<br/>the release plan if cut off"]
    SW["Sewer level sensors<br/>In manholes, battery-powered,<br/>GPS-synchronised clocks"]
    RF["Roof units<br/>Valve, level sensor, rain gauge,<br/>battery, solar, stored rules"]
    NET -. extras .- CC
    CC <-->|"private fibre or LTE"| GW
    SW -->|"LoRa mesh,<br/>multi-hop from manholes"| GW
    GW <-->|"LoRaWAN: levels up,<br/>commands down"| RF
```

### Power on each roof

A battery on every roof is the right design: cloudbursts often knock out grid power just when the valves must act. The valve itself uses little energy, so a small pack covers weeks.

- **Valve actuator:** a 12 or 24 V motorised valve draws roughly 10–20 W for well under a minute per move, under 0.5 Wh each time.
- **Controller and radio:** mostly asleep; on the order of 1–10 Wh per day.
- **Pack:** a 12 V, 20 Ah lithium iron phosphate battery (about 250 Wh) with a 20–50 W solar panel covers a week or more without sun.
- **Fail-safe actuator:** a spring or supercapacitor return drives the valve to its slow-release position if the battery dies.
- **Winter:** heated drains need mains power. In winter mode the crates stay empty, so the valve battery is not the limit.

These are order-of-magnitude figures for sizing, to confirm with the valve supplier.

### Sewer sensors talking to roofs

Sewer level sensors and roof units can share one private radio network, and the gateway's edge controller turns sewer levels into release commands. Battery LoRaWAN level sensors are already used on storm sewers, and are specified to run at least three years without a battery change ([Pepperl+Fuchs](https://www.pepperl-fuchs.com/nl-be/ga3197)). Signals from inside manholes are weak, so the sewer side needs a mesh: Eawag built a LoRa mesh with multi-hop routing and GPS time sync for exactly this ([Eawag](https://www.eawag.ch/en/department/sww/projects/in-sewer-lpwan)).

### Mesh or LoRaWAN

A separate private network makes sense, but not a pure mesh for everything.

| Option | Strength | Weakness | Use for |
| --- | --- | --- | --- |
| Private LoRaWAN, network server on city servers | Proven, one gateway covers thousands of devices, years of battery life ([Semtech](https://blog.semtech.com/lora-and-lorawan-for-industrial-sensors-enabling-smart-connected-operations)) | Star layout: each gateway needs a private backhaul link | Roof units, street-level sensors |
| LoRa mesh with multi-hop routing | Reaches manholes and dead spots without extra gateways | Slower, more complex to manage | Sewer sensors below ground |
| Private fibre or LTE backhaul | High capacity, no public internet | Cost of city-owned links | Gateways to the control centre |

### Operating modes

| Mode | When | What controls the valves |
| --- | --- | --- |
| 1 · Central | All links up | Control centre plans staggered releases from sewer levels, roof levels and rain gauges |
| 2 · Neighbourhood | Backhaul to the centre lost | Gateway edge controller runs the last plan, using local sewer sensors |
| 3 · Island | Radio lost | Each roof follows stored rules: close on heavy local rain, hold, then release in its pre-assigned time slot |
| 4 · Passive | No power, or controller failed | Valve returns to its slow-release position; emergency overflow takes the rest |

Island mode can stay close to central control. In a 2025 study, controllers that each held an approximate model of the whole drainage system kept near-centralized control while reporting to the server only about once every 7 days ([Dantzer and Kerkez, 2025](https://doaj.org/article/c0724050c7b3400a94b9bd0713e873a9)). Coordinated, staggered releases from networked stormwater basins have already been shown in the field ([Mullapudi et al., 2018](https://www.mdpi.com/1424-8220/18/7/2259)).

## Outputs and users

The system produces four outputs, each tied to a decision someone already makes:

| Output | Content | Used by | Decision |
| --- | --- | --- | --- |
| City map of roofs | Every building coloured by recommendation, with its score and storage volume | Toronto Water, Planning | Where to target subsidies and outreach |
| Sewershed scorecard | Storage target, storage planned, flood volume per design storm, gap left for street-level measures | Toronto Water | Whether roofs, streets or sewers close each gap |
| Ranked shortlist | Top roofs per sewershed, flagged for structural survey or ready to build | Program staff, large owners | Which owners to approach first |
| Building fact sheet | Roof type, storage depth, volume, cost estimate, subsidy, winter operation | Owners, condo corporation boards | Whether to proceed |

## Limitations and open questions

The main risks sit in the input data and the models, not in the scoring logic.

- **Synthetic inputs.** Simulated buildings and storms are good for testing the pipeline, but real results depend on Toronto's actual roof stock, which may have fewer strong flat roofs in the worst-flooding areas.
- **Simple sewer model.** A simple reservoir model per sewershed is enough for screening. A final test needs Toronto Water's hydraulic models, with pipe-by-pipe surcharge and overland flow.
- **Idealised storms.** Design storms assume uniform rain over the sewershed. Real cloudbursts are patchy: in July 2024 some areas got over 100 mm and others much less.
- **Structural estimates.** Spare capacity is the deciding input and the least known. Unverified roofs must stay out of build recommendations.
- **Smart valve value untested.** Their gain over passive outlets depends on back-to-back storms and forecast quality, which the simulation must test.
- **Uptake.** The plan assumes owners agree. The barriers seen in Amsterdam (cost, split benefits, condo decision-making) apply in Toronto too.

Open questions:

- [ ] Which sewershed to use for the first real-data pilot?
- [ ] Can Toronto Water share sewershed capacity shortfalls and model outputs?
- [ ] Who funds structural surveys for the shortlisted roofs?

## Next steps

The first build is a prototype for one real Toronto sewershed, tested with simulated storms and then checked against a past storm.

1. **Pick a pilot sewershed.** Choose one with high 311 flood calls, combined sewers and many large flat roofs. York South–Weston and parts of Etobicoke are candidates from the Basement Flooding Protection Program study areas.
2. **Load real data.** Building footprints, LiDAR roof slopes, permits and 311 requests for that area. Estimate spare capacity by building era and type, and flag every estimate as unverified.
3. **Run the triage and simulation.** Use Environment and Climate Change Canada IDF curves and the July 2024 radar rainfall for the area instead of idealised storms.
4. **Check against reality.** Compare simulated flood volumes with the July 2024 311 calls in the pilot area, then calibrate.
5. **Add tests.** Back-to-back storms, forecast errors for smart valves, and a winter-mode and spring-melt scenario.
6. **Survey the top roofs.** Commission structural surveys for the top 20 shortlisted roofs, and turn the verified ones into building fact sheets for owners.
