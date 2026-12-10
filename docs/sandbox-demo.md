# Cloudburst Sandbox demo

![[raw/cloudburst-sandbox-demo.webm]]

Screen recording saved unchanged at `docs/raw/cloudburst-sandbox-demo.webm` (1:47, recorded 2026-12-10 on commit `d93f3d6`).

## What the recording shows

- **Study area**: Rockcliffe-Smythe 3 (`Over 100 Reports`), with the Stage 2 `Run Replay` button visible.
- **Storm selection**:
  - **Historical**: `July 2024` (137.7 mm / 3.4 h, Pearson gauge `ID_857`), plus `July 2013` and `Aug 2005`.
  - **Synthetic**: `Rain` and `Duration` sliders with `Chicago peak`, `Even`, and `Flat` hyetograph profiles.
- **Building triage and roof measures**: Inspecting individual buildings (`TO06M2025-278521`, `TO06M2025-275040`, `TO06M2025-276542`, `TO06M2025-279627`, `TO06M2025-278487`) for Floodpower, water depth, building use, people displaced, damage/severity, and roof measures (`Roof Cistern / Downspout Disconnection`, `Blue Roof (Controlled Detention)`, `Extensive Green Roof`, `Blue-Green Roof`). Toggles `Extensive Green Roof` on two buildings ($38k and $80k).
- **Sewer surcharge and grey infrastructure**: Inspecting surcharged pipes (`SL5000-028-0541` at 112%, `SL5000-028-0601` at 126%, `SL5000-028-0721` at 134% load) and toggling `Underground Retention Tank` (300 m³, $750k) and `Sewer Relief Pipe` ($400k), plus the area-wide `Highview Park Basin` (40,000 m³, $8M).
- **Baseline vs. With measures (July 2024 storm)**:
  - Buildings affected: 280 → 277 (-3)
  - Flooded area: 11.2 ha → 11.1 ha (-0.1 ha)
  - Displaced: 1,919 → 1,897 (-22)
  - Retained: 19 m³ → 1,352 m³
  - Surcharged pipes: 89 → 79 (-10); inspected pipe `SL5000-028-0721` drops from 134% to 0% load
  - Estimated cost: $9.15M

## Related pages

- [[project-brief|Project brief]]
- [[api-contract|API contract]]
- [[roof-storage|Roof storage per storm]]
- [[live-triage|Live triage during a storm]]
