# Roof storage per storm

*9 Dec 2026. Recommended storage figures per roof type for the flood engine (GRO-2) and the roof triage concept (GRO-10). Read levels: **FT** = full text read; **FT-tool** = full text read through a fetch tool, quotes extracted; **abstract** = abstract or snippet only; **checked** = checked a second time against the source text.*

## In short

- What counts in a cloudburst is the **storage that is empty when the storm starts**, not annual retention percentages.
- None of the sources found gives a storage depth measured in Toronto. The figures below come from Sheffield, New York City, Philadelphia and Amsterdam.
- **Green roof 20 mm** (engine) and **25 mm** (Aleksandra) are both right, for different substrate depths: 80 mm and about 100 mm.
- **Blue roof 102 mm** is a regulatory maximum at the drain, not a typical storage depth. A blue roof also **detains**: it releases water during and after the storm.
- **Blue-green roof 122 mm** (engine) has no source. Aleksandra's **75–125 mm** is supported only at its lower end. The one measured crate design holds **83 mm**.
- **5 mm** for cisterns and downspout disconnection is a Toronto policy target, not a physical storage figure.

## Recommended figures

| Roof type | Recommended default | Range for scenarios | Sources |
|---|---|---|---|
| Extensive green roof, 80 mm substrate | **20 mm** | 0–20 mm, depending on dry days before the storm | Berretta, Poë & Stovin 2014 (ICUD), pp. 2, 5 (**checked**); Stovin, Poë & Berretta 2013, §2.1 (FT); original value Stovin, Vesuviano & Kasmin 2012 (not read) |
| Extensive green roof, about 100 mm substrate | **25 mm** | 23–26 mm | Carson et al. 2013, §4.4 (FT-tool; model parameter, NYC) |
| Blue roof (controlled-flow drain) | **≤ 102 mm at the drain** as the upper bound; treat as detention, drained within 24–72 h | 51–76 mm (2–3 in) in NYC worked examples; 102–152 mm maximum in Philadelphia | NYC Stormwater Manual App. G, p. 2 (FT); PWD SMGM v3.4 §4.6.3, p. 6 (FT) |
| Blue-green roof with crates | **83 mm** (12 mm green layer + 71 mm crates) | 60 mm (Amsterdam grant minimum) to 83 mm; **30 mm where the roof load limits it** | Busker et al. 2022, p. 4 (FT); RESILIO final report 2022, p. 60 (grey, FT); Cirkel et al. 2018 (FT-tool, **checked**) |
| Cistern / downspout disconnection | **5 mm** (policy target) | tank size decides; no typical size found | TGS v4 WQ 1.1 (FT-tool); WWFM Guidelines 2006 §2.2.1.1(d), p. 7 (FT) |

## What this changes

1. **Engine (`config.py`, Georgios):**
   - Blue-green roof 122 mm → **83 mm** (Busker 2022), with 60 mm as a lower scenario.
   - Green roof 20 mm stays.
   - The citation "Berretta, Poë & Stovin 2014, ICUD" is valid (White Rose eprint 104493, checked: p. 2 "20 mm as observed by Stovin et al. (2012) in an 80 mm substrate roof"; p. 5 "a maximum retention of circa 20 mm"). Add Stovin et al. 2012 as the original measurement.
   - Blue roof 102 mm stays as an upper bound. The docs should say it is a maximum depth at the drain and that the roof detains rather than retains.
2. **Aleksandra's concept (GRO-10):**
   - Keep green 25 mm for about 100 mm substrate.
   - Cap the crate layer at the measured 71 mm rather than "up to 100 mm". Her load-based cap matches Cirkel 2018, where a 90 kg/m² load limit allowed only 30 mm.
   - Her roof steps ("Stage 1–3") are to be renamed, so they are not confused with the two triage stages.
3. **Storm start state:** run two scenarios, a "dry start" with full storage and a "wet start" with partial storage. Reasons:
   - On a green roof, the depth retained before runoff "ranges here from 0 to 20 mm". Dry periods of more than a week are needed to recover about half the capacity in summer (Stovin et al. 2015, pp. 163, 169; Sheffield).
   - Blue and blue-green roofs have full storage only if 24–72 h have passed since the last rain, or if a valve emptied them.
4. **Stage 2, smart valves:** forecast-based emptying is supported by measurement. For extreme rain (> 20 mm/h), capture was 70–97 % with forecast operation, against 59 % with the valve always closed and 12 % for a conventional green roof (Busker et al. 2022, abstract; Amsterdam).

## Sources

*Titles are given only where the research agent or the main session read them; otherwise authors, year, journal, volume, pages and DOI as found.*

- Berretta, C., Poë, S., Stovin, V. (2014). ICUD 2014 proceedings paper, accepted version: https://eprints.whiterose.ac.uk/104493/ (checked, pp. 2 and 5)
- Stovin, V., Poë, S., Berretta, C. (2013). A modelling study of long term green roof retention performance. *Journal of Environmental Management* 131, 206–215. doi:10.1016/j.jenvman.2013.09.026
- Stovin, Vesuviano & Kasmin (2012). *Journal of Hydrology* 414–415, 148–161. doi:10.1016/j.jhydrol.2011.10.022 (not read)
- Stovin et al. (2015). *Ecological Engineering* 85, 159–172. doi:10.1016/j.ecoleng.2015.09.076
- Berretta et al. (2014). *Journal of Hydrology* 511, 374–386. doi:10.1016/j.jhydrol.2014.01.036
- Carson, Marasco, Culligan & McGillis (2013). *Environmental Research Letters* 8(2), 024036. doi:10.1088/1748-9326/8/2/024036
- Busker et al. (2022). Blue-green roofs with forecast-based operation … *Journal of Environmental Management* 301, 113750. doi:10.1016/j.jenvman.2021.113750 (title shortened as found)
- Cirkel, D. G., Voortman, B. R., Van Veen, T., Bartholomeus, R. P. (2018). Evaporation from (Blue-)Green Roofs: Assessing the Benefits of a Storage and Capillary Irrigation System Based on Measurements and Modeling. *Water* 10(9), 1253. doi:10.3390/w10091253 (title and authors from the journal page, checked)
- Van Seters, Rocha, Smith & MacMillan (2009). *Water Quality Research Journal of Canada* 44(1), 33–47. doi:10.2166/wqrj.2009.005 (Toronto, York University; no mm storage figure)
- Philadelphia Water Department, Stormwater Management Guidance Manual v3.4, §4.6.3 Blue roofs; §4.14.3 Blue-green roofs (grey).
- NYC DEP, NYC Stormwater Manual (Unified Stormwater Rule 2022), Appendix G (grey).
- RESILIO (2022). "A roof journey", final report (grey).
- City of Toronto: Toronto Green Standard v4, WQ 1.1; Wet Weather Flow Management Guidelines (2006); Municipal Code Chapter 492 Green Roofs (no mm retention requirement, §492-9 J) (grey).

## Full texts not read

| Source | Link | Free |
|---|---|---|
| Stovin, Vesuviano & Kasmin 2012 (origin of 20 mm) | https://doi.org/10.1016/j.jhydrol.2011.10.022 | no |
| Fassman-Beck et al. 2013 (substrate depth, 50–150 mm) | https://doi.org/10.1016/j.jhydrol.2013.03.004 | no |
| Fassman-Beck et al. 2016 (curve numbers) | https://doi.org/10.1061/(ASCE)HE.1943-5584.0001318 | no |
| Hill, Drake, Sleep & Margolis 2017 (Toronto, 10 vs 15 cm) | https://doi.org/10.1061/(ASCE)HE.1943-5584.0001534 | no |
| VanWoert et al. 2005 | https://doi.org/10.2134/jeq2004.0364 | unknown |
| NYC Stormwater Manual, main body | https://www.nyc.gov/assets/dep/downloads/pdf/water/stormwater/unified-stormwater-rule/uswr_nyc_stormwater_manual.pdf | yes |
| Toronto Green Roof Construction Standard, Supplementary Guidelines | https://www.toronto.ca/wp-content/uploads/2017/08/7eb7-Toronto-Green-Roof-Construction-Standard-Supplementary-Guidelines.pdf | yes |
