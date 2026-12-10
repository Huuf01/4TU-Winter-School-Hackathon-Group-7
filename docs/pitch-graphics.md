# Pitch graphics: three animations

*10 Dec 2026. Three animations for the pitch, graphics only, no text in the picture; the speaker talks over them. All three share one look (dark ground, sewer network in cyan, orange only for flooding and risk) and one map frame (whole city, north up, scale bar bottom left = 10 km with a tick at 5 km). MP4, H.264, 1920 × 1080, 30 fps, no sound. They hold their last picture and restart without a fade, so they can run in a loop. Files: `docs/pitch-graphics/`.*

| File | Length | In one line |
|---|---|---|
| `seq1_data.mp4` | 17 s | Our data, layer by layer |
| `seq2_first_cut.mp4` | 14 s | Trained model next to our sewer model, 14 storms; the trained model is cut |
| `seq3_risk_areas.mp4` | 17 s | From one storm to the 282 drainage areas, their risk rank and one study area |

Each has a still of its last picture (`*_final.png`) for slides that cannot play video.

## 1. Our data (`seq1_data.mp4`)

In order of appearance:

| What you see | What it is | Source |
|---|---|---|
| Dark relief rising from the lake shore | Terrain, 10 m grid; low ground appears first | City of Toronto TIN |
| Thick white lines | Trunk sewers (3,211) | Open data, trunk sewer file |
| Cyan lines growing | All 166,558 sewer pipes, growing upstream from their downstream ends; brighter and thicker = larger diameter; the faint moving light runs downstream | Open data, `sewer-gravity-mains` |
| Pale grey speckle spreading from downtown | Buildings (roof area) | Land Cover 2018 |
| Dark green and grey-blue tint | Land cover: green = unpaved, grey-blue = roads and other paved ground | Land Cover 2018 |
| Small white dots | The 50 rain gauges | Open data, rain gauges |
| White circles pulsing on the dots | Rain of the storm of 16 July 2024, 08:00–13:00, in 5-minute steps; larger = more rain | same |
| Orange circles growing | 311 sewer-backup reports per postal area, added storm by storm over the 14 storms since 2010; larger = more extra reports, denser = hit in more storms | 311 service requests, `data/citywide/test_a_oof.csv` |
| Orange ticks bottom right | Time line 2010–2026, one tick per storm | `data/citywide/storms.csv` |
| Broken white rings, two shrinking circles | The 16 synthetic sewer sensors in Briar Hill-Belgravia (DA036) and Wychwood (DA272) | `data/live_triage/<area>/sensors_2024-07-16.json` |

To say out loud, because the picture cannot: the 311 reports exist per postal area, not per address (one circle per postal area). The sensors are synthetic, generated from our model; they are not measurements.

## 2. First cut (`seq2_first_cut.mp4`)

- **Left:** the trained model (rerun of Kaur 2025). Each block is a postal-area piece; orange = high probability of a hit in that storm (`data/citywide/m1_atoms.gpkg`).
- **Right:** our sewer model (contribution tracing, no training). Orange lines = pipes over capacity in that storm; orange haze = buildings on those pipes; thin cyan = the rest of the storm and combined sewer network (107,399 pipes).
- **White rings on both:** what was observed, the extra 311 sewer-backup reports of that storm per postal area (ring only where there were at least 3; larger = more).
- **Time line at the bottom:** the 14 storms, the current one in orange. The maps step through all 14.
- **The cut:** the trained model fades, our model takes the full frame and stops on the storm of 16 July 2024 (15,423 pipes over capacity, 68,473 buildings on them).

Numbers for the speaker ([[budget-cuts|Budget cuts]]): how well each separates hit from not-hit postal areas over all 14 storms (AUC): sewer model 0.874, trained model 0.865, rain alone 0.852. The picture shows the other difference: blocks of a few km² on the left, single pipes on the right.

## 3. How the risk areas form (`seq3_risk_areas.mp4`)

1. **Storm of 16 July 2024:** white circles on the rain gauges, as in animation 1.
2. **Overloaded pipes light up** in orange, the most overloaded first.
3. **Their catchments:** the ground that sends water to those pipes fills in orange, spreading outward from the pipes; stronger orange = more of the affected buildings are traced back to that ground.
4. **Merging:** the small pipe catchments join into the sewer trees (2,797, thin pale lines for a moment) and then into the **282 fixed drainage areas** (dark borders).
5. **Risk rank:** the areas change colour to their risk rank over all storms (277 ranked; scale bottom right, dark = low, orange = high).
6. **Study area:** everything dims except Briar Hill-Belgravia (DA036, risk rank 3), outlined in white.
7. **Source profile:** the ring around it shows whose water loads its overloaded pipes, clockwise from the top: roofs 34 % (white), roads 15 % (grey), other paved ground 40 % (grey-blue), unpaved ground 12 % (green). Mean over the 14 storms, `data/citywide/areas/profiles.csv`.

Read the orange in steps 3 to 5 as an order (more or less), not as amounts: the colour scale is stretched so that differences stay visible.

**Overlay for the slide:** `docs/pitch-graphics/risk_ranking.txt` holds the risk ranking as text (top 10 ready to paste, then all 277), with DA036 Briar Hill-Belgravia marked `>>`. Show it next to the map from about 10 s, when the areas take their risk colour, and highlight the DA036 line from about 12 s, when the map dims everything else.

## How they were made

Layers rasterised from the raw open data and the team's result files, the tracing run with `src/contribution_tracing/trace.py` unchanged for the 14 storms (it reproduces `data/citywide/tracing/runs/storm_2024-07-16/summary.json`), frames composed in Python, encoded with ffmpeg. Another study area or more than one at the end of animation 3 is a one-minute re-render.
