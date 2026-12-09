# Toronto datasets

Open data we found for the Toronto flood triage. For each dataset: what it holds, what we checked, and the caveats we know of. Checked 9 Dec 2026. Unless noted, the source is Open Data Toronto, licensed under the Open Government Licence – Toronto, at `https://open.toronto.ca/dataset/<name>/`.

How sure we are:
- **opened**: we downloaded and read the file.
- **catalogue**: we read only the catalogue entry or its headers.

## Rain

| Dataset (`<name>`) | What is in it | Checked |
|---|---|---|
| `rain-gauge-locations-and-precipitation` | City rain gauge network. **5-minute** values from June 2015. Most gauges run April–October; 5 run year-round. One CSV per year, about 160–325 MB each. | readme opened; sizes from the catalogue. **The 2022 file is only 0.3 MB, likely a gap.** |
| `historic-rain-gauge-locations-and-precipitation` | Older network, 1982–2014, April–October. Tipping buckets; early years record events only. No longer maintained. ZIP, 404 MB. | opened (readme) |
| `rain-gauge-locations-and-water-collected` | Gauges and storm totals for the **8 July 2013** storm. SHP, < 0.1 MB. | catalogue |
| Environment and Climate Change Canada, daily data ([climate.weather.gc.ca](https://climate.weather.gc.ca)) | Daily values for station IDs 5051 and 31688 (downtown Toronto). May–October complete 1960–2026. The two stations correlate at 0.78 on daily values where they overlap. | opened |

## Flood events

| Dataset | What is in it | Checked |
|---|---|---|
| `311-service-requests-customer-initiated` | 311 requests, one ZIP per year 2010–2026 (1–7 MB each). **There is no "basement flooding" type.** Flood-related types include "Sewer Service Line-Blocked", "Sewer main-Backup" and "Catch Basin – Blocked / Flooding". Location is only a **3-character postal area** (83 % of requests) or an intersection. Each request also carries the **ward**: 44 wards in 2010–2017, 25 wards from 2018 (City ward reform). Splitting postal areas by ward gives finer units. In winter, catch-basin requests peak with snow and ice, not rain. | opened. A search hit (unverified) says the open file holds only part of all 311 requests. |
| `basement-flooding-by-ward` | Basement flooding reports per ward per year, 2005–2023 (status 30 Jun 2023). A second sheet lists approved basement flooding protection subsidies per ward, 2013–2023. XLSX, < 0.1 MB. | opened |
| `flood-reporting-noted-by-toronto-water-districts` | Flood reports by Toronto Water district. SHP, 0.3 MB. No longer maintained. | catalogue (time span not checked) |
| `basement-flooding-study-areas` | The City's **67 basement flooding study areas**. Attributes are only an ID (BFA…). GPKG, 0.7 MB. | opened |

## Where the water comes from

| Dataset | What is in it | Checked |
|---|---|---|
| `sewer-gravity-mains` | **166,558 sewer pipe segments**: flow type (e.g. sanitary), diameter, material, shape, install date, upstream and downstream invert, upstream and downstream manhole. Trunk sewers are a separate file (1.4 MB). GPKG, 59 MB. | one row read via the API |
| `sewer-inlets`, `sewer-manholes`, `sewer-junctions`, `sewer-outfalls`, `sewer-pressurized-mains` | Inlets, manholes, junctions, outfalls, pressure mains | catalogue |
| `triangular-irregular-network-tin` | Terrain model (TIN). SHP, 188 MB. | catalogue (resolution not checked) |
| `topographic-mapping-waterbodies-and-rivers`, `…-water-line` | Water bodies and rivers | catalogue |

## Buildings, surfaces, streets (measures)

| Dataset | What is in it | Checked |
|---|---|---|
| `3d-massing` | Building volumes. SHP, 81 MB (2025 edition). **Not CityGML** (LoD1, per [awesome-citygml](https://github.com/OloOcki/awesome-citygml)): Shapefile and Esri Multipatch in WGS84, one release per year 2016–2025; AutoCAD/SketchUp tiles via the City's tile locator. | catalogue |
| `building-permits-green-roofs` | Building permits that include a green roof. CSV, 0.4 MB. | catalogue |
| `topographic-mapping-impermeable-surface`, `forest-and-land-cover` | Sealed surfaces and land cover (2019/2022) | catalogue |
| `property-boundaries` | Parcels | catalogue |
| `green-streets` | Streets with existing green stormwater infrastructure. 0.1 MB. | catalogue |
| `toronto-centreline-tcl`, `topographic-mapping-physical-area-of-sidewalks`, `sidewalk-inventory` | Street centrelines, sidewalk areas | catalogue |
| `street-tree-data` | Street trees | catalogue |
| `watermains`, `water-valves`, `water-hydrants` | Water mains with function, diameter and material; valves; hydrants. Mains: GPKG, 17 MB. | catalogue |
| `utility-cut-permits` | Excavation permits from other utilities; location only approximate | catalogue |

**Not found:** gas, electricity and telecom networks (private operators).

## Caveats

- **311 counts depend on who calls.** The City treats 311 reports as an indication, not proof (City of Toronto, basement flooding page). Agonafir et al. (2022) found that NYC 311 counts also reflect who reports (from the abstract; full text not read; [doi:10.1016/j.compenvurbsys.2022.101854](https://doi.org/10.1016/j.compenvurbsys.2022.101854)).
- **Postal areas are coarse.** The 67 study areas are the City's own unit.
- **Local storms:** some 311 peaks fall on days with little rain at the downtown station, so the 5-minute gauge network matters.

## Prior work using these data

- **Kaur et al. 2025**, *Urban Flood Susceptibility Mapping for Toronto, Canada, Using Supervised Regression and Machine Learning Models*. Journal of Flood Risk Management 18(2): e70051, [doi:10.1111/jfr3.70051](https://doi.org/10.1111/jfr3.70051), CC BY 4.0. Full text: [raw/Kaur-2025-Urban-Flood-Susceptibility-Mapping-Toronto.pdf](raw/Kaur-2025-Urban-Flood-Susceptibility-Mapping-Toronto.pdf). It is the only peer-reviewed Toronto study we found that uses reported flood locations.
  - **Training data:** trained on the 8 July 2013 storm, validated on the 2005 storm (p. 3).
  - **Flood locations:** 1,535, taken from the City's 2013 storm report (p. 3).
  - **Rain:** 34 rain gauges, from the same report (p. 7).
  - **Sewers:** "distance from roads taken as a proxy for the distance from sewers", because "Only limited data on the City's sewer network were available" (p. 8).
  - **Result:** "precipitation was the most critical variable, followed by groundwater level and distance from sewers" (abstract).
- **City of Toronto, *Impact of July 8, 2013 storm on the City's Sewer and Stormwater Systems*** (staff report, 6 Sep 2013), [PDF](https://www.toronto.ca/legdocs/mmis/2013/pw/bgrd/backgroundfile-61363.pdf).
  - It maps the density of basement flooding complaints against rain intensity.
  - It records that "the majority of complaints occurred outside of the BFPP existing 34 priority study areas".
  - It calls for a move away from a "storm chasing" program.
- **City of Toronto, *Basement Flooding Protection Program Status Update*** (26 Mar 2025), [PDF](https://www.toronto.ca/legdocs/mmis/2025/ie/bgrd/backgroundfile-254067.pdf).
  - The 67 study areas grew out of 31 areas of "chronic basement flooding" after the 2005 storm, and were expanded city-wide after the 2013 storm.
  - Projects are ranked by cost per benefitting property, then by hazard, exposure, vulnerability and cost.
  - Green infrastructure appears only "opportunistically … to improve water quality".
- **City of Toronto, *Flood Resilient Toronto*** (2019), [PDF](https://www.toronto.ca/wp-content/uploads/2019/05/8e9a-2019-04-25_Flood-Resilient-Report.pdf).
  - It proposes a "City-Wide Flooding Planning and Prioritization Tool", with development targeted for early 2020.
  - We found no evidence that it was built.
- **Kaykhosravi et al. 2019**, *The Low-Impact Development Demand Index*. Water 11(11): 2341, [doi:10.3390/w11112341](https://doi.org/10.3390/w11112341). A GIS index for where to place green infrastructure in Toronto. It is compared with historically flood-prone areas, not with reports.
- **Hoover et al. 2021**, *Environmental justice implications of siting criteria in urban green infrastructure planning*. Journal of Environmental Policy & Planning 23(5): 665–682, [doi:10.1080/1523908X.2021.1945916](https://doi.org/10.1080/1523908X.2021.1945916). It quotes a Detroit plan that ranks green infrastructure projects partly by "reports of street flooding, basement backup claims data". Link only; not openly licensed.

**Gap, as far as we searched (web search only):** few studies site retention by how much it relieves downstream flooding, and fewer still take the targets from observed, repeated flood reports. We found no tool that re-ranks retention sites automatically as new events come in.
