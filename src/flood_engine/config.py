"""Engine parameters. Every number carries its source or is marked ASSUMPTION.

The API contract (docs/api-contract.md) asks that retention depths and design storms
carry a cited source. Values the team set itself are marked ASSUMPTION and listed in
docs/flood-engine.md so they can be replaced. "opened" = the source text was read;
"secondary" = read from a transcription, check against the original before relying on it.
"""

# ---------------------------------------------------------------- rain losses: SCS curve number
# USDA-SCS (1986) TR-55 "Urban Hydrology for Small Watersheds", 2nd ed., Table 2-2a, p. 2-5
# (https://ponce.sdsu.edu/tr55.pdf, opened). Runoff Q = (P - 0.2 S)^2 / (P + 0.8 S), S = 25400/CN - 254 (mm).
CN_IMPERVIOUS = 98  # TR-55: paved parking lots, roofs, driveways
CN_ROOF = 98  # TR-55: roofs
CN_PERVIOUS = 74  # TR-55: open space, good condition (>75 % grass), hydrologic soil group C.
# ASSUMPTION: soil group C; the bundle has no soil data.

# ---------------------------------------------------------------- roof measures (storage per event, mm over the roof)
ROOF_MEASURES = {
    "extensive_green_roof": {
        "storage_mm": 20.0,
        "source": "Stovin, Vesuviano & Kasmin (2012), J. Hydrol. 414-415:148-161, doi:10.1016/j.jhydrol.2011.10.022: "
                  "original measurement of about 20 mm in an 80 mm substrate roof (not read); confirmed in Berretta, "
                  "Poe & Stovin (2014), ICUD 2014, https://eprints.whiterose.ac.uk/104493/, pp. 2, 5: about 20 mm "
                  "maximum per event (observed 20.2 and 22.3 mm); checked. Storage empty at the storm start; "
                  "0-20 mm depending on dry days before (docs/roof-storage.md)",
    },
    "blue_roof": {
        "storage_mm": 102.0,
        "source": "Upper bound: the maximum depth at the drain, not a typical storage depth. NYC Stormwater Manual "
                  "(2022) Appendix G, p. 2 (worked examples 51-76 mm) and Philadelphia Water Department SMGM v3.4 "
                  "s. 4.6.3, items 2-3, p. 6 (https://water.phila.gov/pool/files/smgm-4-6-blue-roofs.pdf): maximum "
                  "ponding 4-6 in (102-152 mm); lower bound used. A blue roof is detention, drained within 24-72 h "
                  "through a controlled-flow drain, not retention; the engine counts it as held for the storm. "
                  "No Toronto value found (docs/roof-storage.md)",
    },
    "blue_green_roof": {
        "storage_mm": 83.0,
        "source": "Busker et al. (2022), J. Environ. Manage. 301:113750, doi:10.1016/j.jenvman.2021.113750, p. 4: "
                  "measured crate design in Amsterdam, 12 mm green layer + 71 mm crates = 83 mm. Lower scenario 60 mm "
                  "(Amsterdam grant minimum, RESILIO final report 2022, p. 60); 30 mm where the roof load limits it "
                  "(Cirkel et al. 2018, Water 10:1253). Replaces the earlier unsourced 122 mm (docs/roof-storage.md)",
    },
    "cistern_disconnection": {
        "storage_mm": 5.0,
        "source": "City of Toronto target to retain the first 5 mm of every rainfall on site: Wet Weather Flow "
                  "Management Guidelines (2006) p. 13 and Toronto Green Standard v4 WQ 1.1; opened. Used as the "
                  "storage a cistern or disconnected downspout provides (no cistern sizing source found)",
    },
}
# Eligibility. 3D Massing is LoD1 (flat blocks, no roof shape). ASSUMPTION: a footprint of at least this
# size stands in for a flat roof that can carry storage; smaller buildings get the cistern / disconnection.
# GRO-21: the size rule is off by default (team decision of 10 Dec 2026: all roofs count as retention, an
# upper bound). True brings back the thresholds below.
ROOF_SIZE_RULE = False
MIN_ROOF_AREA_GREEN_M2 = 50.0
MIN_ROOF_AREA_BLUE_M2 = 200.0
DEFAULT_BUILDING_HEIGHT_M = 6.0  # ASSUMPTION: for the few footprints without a roof level

# ---------------------------------------------------------------- sewers
# City of Toronto, Design Criteria for Sewers and Watermains, 3rd ed. (July 2026), Table 22 p. 104 (storm),
# Table 7 p. 56 (sanitary): n = 0.013 for concrete, PVC and HDPE; opened.
MANNING_N = 0.013
MIN_SLOPE = 0.001  # ASSUMPTION: slopes below 0.1 % (or adverse) are set to 0.1 %
# Pipes that take street runoff. 'SAN' (sanitary) does not; CSO / SCSO are overflow outlets, not street inlets.
SURFACE_RUNOFF_FLOW_TYPES = ("Storm", "Combined")

# ---------------------------------------------------------------- historical storms (rain totals: gauges in storms.json)
HISTORICAL = {
    "hist-2013-07-08": {
        "duration_h": 1.8, "hyetograph": "chicago",
        "duration_source": "Sills et al. (2016), AMS 28th Conf. Severe Local Storms, paper 5B.5A, p. 1: heaviest rain "
                           "2020-2210 UTC (1.8 h); opened",
    },
    "hist-2024-07-16": {
        "duration_h": 3.0, "hyetograph": "chicago",
        "duration_source": "CP24, 16 Jul 2024, quoting D. Phillips (ECCC): 'three thunderstorms in three hours', "
                           "rain from just before 9 a.m. to about 1 p.m.; opened (news source)",
    },
}

# ---------------------------------------------------------------- flood outputs
FLOODED_DEPTH_M = 0.10  # ASSUMPTION: a cell counts as flooded from 10 cm (KPI flooded_area_m2)

# ---------------------------------------------------------------- triage
MIN_TRIAGE_DEPTH_M = 0.05  # ASSUMPTION: below 5 cm around the building it is Low, no damage, nobody displaced
# Depth factor: breakpoints at the depth limits of hazard classes H1 (0.3 m), H2 (0.5 m) and H3 (1.2 m),
# AIDR (2017) Guideline 7-3 Flood Hazard, Table 2 (https://knowledge.aidr.org.au/media/3518/adr-guideline-7-3.pdf, opened).
# The factor values at the breakpoints are an ASSUMPTION.
DEPTH_FACTOR_M = [0.0, 0.05, 0.30, 0.50, 1.20]
DEPTH_FACTOR_F = [0.0, 0.10, 0.50, 0.75, 1.00]
# From this depth the entrance is treated as lost and residents displaced. AIDR H1 (<= 0.3 m) is "generally
# safe for vehicles, people and buildings"; used as a proxy, no loss-of-access threshold source was found.
ACCESS_LOSS_DEPTH_M = 0.30
USE_FACTOR = {  # ASSUMPTION: order from the project brief: civic > residential > commercial/industrial
    "institutional_civic": 1.0,
    "residential": 0.75,
    "mixed_residential_commercial": 0.7,
    "utility_transportation": 0.6,
    "unknown": 0.5,
    "commercial": 0.4,
    "employment_industrial": 0.35,
    "open_space": 0.1,
}
RESIDENTIAL_SHARE_BY_USE = {  # ASSUMPTION: share of floor area that is homes
    "residential": 1.0,
    "mixed_residential_commercial": 0.5,
}
# 61.8 m2 per unit (average Toronto condo unit 2017, 665 sq ft) / 2.0 persons per unit (mid/high-rise households
# fell "below 2 persons" in 2021): City of Toronto, Housing Occupancy Trends 2001-2021; opened. Unit area, not gross.
FLOOR_AREA_PER_PERSON_M2 = 30.9
DISPLACEMENT_REF_PEOPLE = 100.0  # ASSUMPTION: displacement factor reaches 1 at 100 people
W_FLOOR = 0.4  # ASSUMPTION: weight the depth keeps when use, people and damage are all zero
TIER_CUTS = [(0.60, "Critical"), (0.35, "High"), (0.15, "Moderate")]  # ASSUMPTION

# Depth-damage, fraction of building value: Huizinga, de Moel & Szewczyk (2017), Global flood depth-damage
# functions, JRC, EUR 28552 EN, doi:10.2760/16510, North America. Secondary: read from the os-climate/physrisk
# CSV transcription (https://raw.githubusercontent.com/os-climate/physrisk/main/docs/user_guide/vulnerability/
# vulnerability_functions/inundation_jrc/raw.csv); check against the JRC report. Non-zero at 0 m = basements (HAZUS).
DAMAGE_DEPTH_M = [0.0, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0, 6.0]
DAMAGE_CURVES = {
    "residential": [0.202, 0.443, 0.583, 0.683, 0.784, 0.854, 0.924, 0.959, 1.0],
    "commercial": [0.018, 0.239, 0.374, 0.466, 0.552, 0.687, 0.822, 0.908, 1.0],
    "industrial": [0.026, 0.323, 0.511, 0.637, 0.740, 0.860, 0.937, 0.980, 1.0],
}
DAMAGE_CLASS_BY_USE = {  # ASSUMPTION
    "residential": "residential",
    "mixed_residential_commercial": "residential",
    "unknown": "residential",
    "institutional_civic": "commercial",
    "commercial": "commercial",
    "utility_transportation": "industrial",
    "employment_industrial": "industrial",
    "open_space": "commercial",
}
DAMAGE_BANDS = [(0.01, "none"), (0.25, "low"), (0.45, "moderate"), (0.65, "high")]  # ASSUMPTION

# ---------------------------------------------------------------- street and sewer interventions (GRO-5 / GRO-6)
# Defaults used when the request does not give a size.
# GI2021 = City of Toronto, Design Criteria for Green Infrastructure in the Right-of-Way (Sep 2021),
# https://www.toronto.ca/wp-content/uploads/2021/09/965f-ecs-specs-gi-design-criteria-manual-Sep2021.pdf (opened).
INTERVENTIONS = {
    "green_infiltration_corridor": {
        "width_m": 2.0, "depth_m": 0.3, "infiltration_mm_h": 15.0,
        "source": "GI2021 ch. 6 Bioswales: bottom width 0.75-3.0 m, total width >= 2 m (p. 65); maximum ponding "
                  "< 300 mm (p. 67, upper bound used); native soil must infiltrate > 15 mm/h without an "
                  "underdrain (ch. 5 p. 37, the minimum used)",
    },
    "underground_tank": {
        "volume_m3": 2000.0,
        "source": "Enghaveparken's underground basin, 2,000 m3 (Klimatilpasning.dk, opened). No Toronto tank "
                  "volume found; Toronto BFPP tanks are off-line and pumped (City of Toronto 2026, Attachment 2)",
    },
    "sewer_relief": {
        "diameter_mm": 900.0,
        "source": "ASSUMPTION: 900 mm relief pipe at the existing pipe's slope. Toronto BFPP builds 'a secondary "
                  "relief sewer where a sewer does currently exist' (City of Toronto 2026, Attachment 2, p. 1); no "
                  "typical diameter found",
    },
    "underground_basin": {
        "volume_m3": 40000.0,
        "collector_buffer_m": 50.0,
        "sewer_radius_m": 250.0,
        "relief_per_pipe_m3s": 0.5,
        "source": "ASSUMPTION: 40,000 m3 underground concrete stormwater cavern under Highview Park (5.12 ha) "
                  "connected to storm/combined sewers within 250 m",
    },
}
# Pipe status thresholds (load = conveyed volume / full-bore capacity over the storm). ASSUMPTION
PIPE_HIGH_LOAD = 0.8

# ---------------------------------------------------------------- planning-level CAD cost tiers (GRO-6)
# Planning-level order-of-magnitude CAD estimates so urban planners can weigh low-cost roof measures
# against medium-cost green corridors and high-cost grey sewer infrastructure. ASSUMPTION.
COST_TIERS = {
    "low": {"symbol": "$", "label": "Low Cost"},
    "medium": {"symbol": "$$", "label": "Medium Cost"},
    "high": {"symbol": "$$$", "label": "High Infrastructure"},
}
MEASURE_COSTS = {
    "cistern_disconnection": {"tier": "low", "symbol": "$", "flat_cad": 3500.0},
    "blue_roof": {"tier": "low", "symbol": "$", "per_m2_cad": 60.0},
    "extensive_green_roof": {"tier": "medium", "symbol": "$$", "per_m2_cad": 220.0},
    "blue_green_roof": {"tier": "medium", "symbol": "$$", "per_m2_cad": 280.0},
    "green_infiltration_corridor": {"tier": "medium", "symbol": "$$", "per_m_cad": 1200.0},
    "underground_tank": {"tier": "high", "symbol": "$$$", "per_m3_cad": 1500.0},
    "sewer_relief": {"tier": "high", "symbol": "$$$", "per_m_cad": 4500.0},
    "underground_basin": {"tier": "high", "symbol": "$$$", "per_m3_cad": 1500.0},
}

# ---------------------------------------------------------------- GPU data centre Easter egg (GRO-4)
# Off by default (request options.gpu_datacenter). The building is a large flat-roofed Liberty Village
# block that floods in both historical presets and that blue roofs upstream can clear.
GPU_DC = {
    "bldg_id": "TO3DM2025-101157",
    "bldg_id_by_area": {
        "area1": "TO3DM2025-101157",
        "da034": "TO3DM2025-370848",  # Area 1 (Birchcliffe-Cliffside 2), 12,261 m2 industrial flat roof
        "da208": "TO3DM2025-75947",   # Area 2 (Rockcliffe-Smythe 2), 10,367 m2 flat-roofed hall
        "da036": "TO3DM2025-116908",  # Area 3 (Briar Hill-Belgravia), 1,215 m2 flat-roofed building
        "da272": "TO3DM2025-109055",  # Wychwood, 3,750 m2 employment/industrial building (roof shape not in the data)
    },
    "label": "Local AI / GPU Data Center (Critical Compute)",
    "alert": "GPU Cluster at risk — involuntary liquid cooling detected",
    "it_load_w": 20e6,  # ASSUMPTION: a 20 MW AI hall
    "latent_heat_j_kg": 2.257e6,  # latent heat of vaporization of water at 100 °C
    "min_depth_m": MIN_TRIAGE_DEPTH_M,  # same 5 cm floor as triage: below it the building counts as dry
    "full_plume_depth_m": 0.5,  # ASSUMPTION: plume at full strength from 0.5 m
    "rack_freeboard_m": 0.3,  # FEMA freeboard of 1 ft (0.3 m) above the flood level
}

# ---------------------------------------------------------------- "Don't waste a good flood!" (GRO-8)
# Micro-hydro turbines in the roof downspouts: E = eta * rho * g * V * H, with V the roof runoff over the
# storm and H the building height. Sewer-outfall turbines are mentioned in the pitch, not computed.
FLOOD_POWER = {
    "turbine_efficiency": 0.6,  # ASSUMPTION: small/pico hydro turbines run at roughly 50-70 %
    "rho_kg_m3": 1000.0,  # density of water
    "g_m_s2": 9.81,
    "hub_power_w": 150.0,  # ASSUMPTION: local edge triage hub = laptop running the engine + mesh radio + router + light
}
