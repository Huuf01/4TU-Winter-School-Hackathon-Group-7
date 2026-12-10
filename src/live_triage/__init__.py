"""Stage 2 of the triage: live triage while a storm unfolds (replay of a recorded storm in 5-minute steps).

Stage 1 (before the storm) ranks the drainage areas for retrofitting (docs/drainage-areas.md). Stage 2 replays a
recorded storm and reports, per step, which buildings are at risk, whose water it is, and what to do.
It is a REPLAY of recorded rain, not live data. Method and limits: docs/live-triage.md.
"""
