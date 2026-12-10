# Stage 2 without internet: playbooks and a few sewer sensors

*10 Dec 2026. For the pitch: how the triage during a storm still works when power and internet are down, after the budget cuts ([[budget-cuts|Budget cuts]]). Ideas and arguments, not built features.*

## 1. Triage playbooks, prepared before the storm season

- The contribution tracing and the flood engine are deterministic and fast (tracing about 0.1 s for the whole city, engine under 2 s per area).
- **Before** the season, the team computes for each drainage area and a set of storm types (for example 40, 60, 80, 100 mm in 2 hours; uniform or as a storm cell) the action list of stage 2 ([[live-triage|Live triage]]): **buildings to warn, in order** (Critical before High), and **street inlets to clear first**.
- The lists go out **on paper or USB** to fire stations and work crews.
- **During a blackout** the crew estimates the rain (radio report, eyewitness, a simple rain gauge), picks the matching row and works down the list.
- Costs almost nothing and needs no power, network or software in the field. It replaces the cut blackout mode with something cheaper.

## 2. A few sewer level sensors, placed by triage

Aleksandra's concept ([[Toronto-Cloudburst-Triage-System|Toronto Cloudburst Triage System]], section "Offline release control") already describes battery sewer level sensors in manholes on a **private low-power radio network** (LoRa mesh / LoRaWAN) to neighbourhood gateways and an on-premises control point. The public internet only adds forecasts and remote access.

- **Without internet:** the sensors talk by radio to a gateway in the neighbourhood; the gateway and one laptop decide locally. Battery LoRaWAN level sensors on storm sewers are specified for at least three years without a battery change (source given in the concept, Pepperl+Fuchs).
- **What they add, measured in our model** (storm of 16 July 2024, no measures; travel time in the pipes from Manning at full bore, n = 0.013, pure delay, no backwater; [[live-triage|Live triage]], section "Lead time"): flow speed median 1.75 m/s; water needs 2–14 minutes from a sensor upstream of a bottleneck to the pipe it watches. In the replay this gives **0 to 15 minutes** of warning (median 0). The time is short because the drainage areas are only about 2 km across.
- **Where the time comes from: the rain.** A rain trigger on the roof units (10 mm in 15 minutes over the area; a proposal, no source) fires at 08:25, about **2 hours before half of the peak number of buildings at risk** and 160 minutes before the peak (11:05). It gives no time for the first buildings: the first burst of rain already puts some at risk. The 2 hours describe this storm (three bursts), not a general lead time.
- **So the sensors are not for buying time.** They confirm where the sewer really fills, and they keep reporting without internet. The warning time comes from the rain.
- **What they do not do:** a sewer sensor cannot warn *before the rain starts*. That warning comes from rain gauges and forecasts.
- **Few sensors, chosen by triage:** at the pipes that are most often over capacity in each area, or where street sewers meet the trunk sewer. The tracing knows these pipes.
- **With the playbooks:** a sensor reading above a threshold picks the playbook row automatically and sounds a local alarm.
- **Budget:** a few sensors per area instead of a valve, sensor, battery and radio on every roof (cut).

## 3. Synthetic sensor data (demo only)

- Toronto publishes no open sewer sensor data. **Synthetic** readings now exist for 8 sensor points each in DA036 and Wychwood (level every 5 minutes, noise, lost readings, an internet outage): `data/live_triage/<area>/sensors_2024-07-16.json` and `sensors_lead_2024-07-16.json`, route `GET /replay/sensors` ([[live-triage|Live triage]]).
- Purpose: show the path sensor → triage → action list. **Synthetic data from our own model cannot validate the model**; every chart must say "synthetic".
- **In the viewer:** the sensor points and their readings belong in the viewer, in a lean form to be agreed with Hugo (GRO-19), not as an extra dashboard.
