"""Roofs as stores: capacity per roof type, the roof programme (which roof gets which store), and the water balance
per 5-minute step. The valve position comes from the release model (live_triage/release.py), not from here.

Storage figures: docs/roof-storage.md (the team's recommended figures, with their sources).
"""
from __future__ import annotations

import numpy as np

# ---------------------------------------------------------------- stores per roof type (mm over the roof)
# substrate_mm: held in the planted layer; it only dries by evaporation, a valve cannot empty it.
# crate_mm: free water in the crate layer or tank; a valve can empty it.
ROOF_TYPES = {
    # docs/roof-storage.md: 20 mm for an 80 mm extensive substrate (Berretta, Poe & Stovin 2014, ICUD, pp. 2, 5)
    "green": {"substrate_mm": 20.0, "crate_mm": 0.0, "valve": False, "to_sewer": True},
    # docs/roof-storage.md: 83 mm = 12 mm green layer + 71 mm crates (Busker et al. 2022, p. 4, as read for that page)
    "blue_green": {"substrate_mm": 12.0, "crate_mm": 71.0, "valve": True, "to_sewer": True},
    # docs/roof-storage.md: <= 102 mm at the drain, an upper bound (Philadelphia Water Dept. SMGM v3.4, s. 4.6.3, p. 6)
    "blue": {"substrate_mm": 0.0, "crate_mm": 102.0, "valve": True, "to_sewer": True},
    # docs/roof-storage.md: 5 mm is Toronto's policy target (TGS v4 WQ 1.1; WWFM Guidelines 2006), not a tank size.
    # ASSUMPTION: the water goes to the garden, not to the sewer.
    "cistern": {"substrate_mm": 0.0, "crate_mm": 5.0, "valve": False, "to_sewer": False},
}
ENGINE_MEASURE = {"green": "extensive_green_roof", "blue_green": "blue_green_roof", "blue": "blue_roof", "cistern": "cistern_disconnection"}

# Open valve: a full crate layer drains in about 24 h. Source: docs/roof-storage.md, "What this changes" item 4
# (Busker et al. 2022, s. 2.5; read once for that page, NOT re-checked here: the publisher blocks automated reading).
# ASSUMPTION: constant rate = crate capacity / 24 h.
DRAIN_OPEN_H = 24.0
# Slow-release position (passive outlet): "slow outlet drains over 1 to 2 days", docs/Toronto-Cloudburst-Triage-System.md,
# table of roof options. The slower end (2 days) is used. ASSUMPTION: constant rate.
DRAIN_THROTTLED_H = 48.0
# A cistern is assumed empty again a day after the rain. ASSUMPTION (no source); it only matters for the wet start.
DRAIN_CISTERN_H = 24.0
# Drying of the planted layer: "dry periods of more than a week are needed to recover about half the capacity in
# summer" (docs/roof-storage.md, Stovin et al. 2015, pp. 163, 169, Sheffield). PROPOSAL derived from that sentence:
# half the substrate capacity per 7 days, at a constant rate. A Toronto figure was not found.
SUBSTRATE_DRY_SHARE_PER_DAY = 0.5 / 7.0


def programme(buildings, eligible, inside, kind: str, select=None):
    """Which roof gets which store. Returns {building row index: roof type}.

    buildings: the bundle's building table; eligible: list of the engine's eligible measures per building
    (flood_engine.triage.eligible_measures with size_rule=True: blue-green from 200 m2, green from 50 m2, cistern below 200 m2 -- roof
    size stands in for roof shape, an assumption of the engine); inside: mask of buildings in the drainage area.

    kind:
      "all_roofs"     a blue-green roof on every roof in the drainage area, whatever its size (the team's decision of
                      10 Dec 2026). The engine's size rule is NOT applied: the roof shape is unknown (LoD1 blocks), so
                      this is an upper bound; a pitched roof cannot carry such a store.
      "large_roofs"   a blue-green roof on every roof in the drainage area that the engine's rule allows one on
                      (>= 200 m2). The programme before that decision; kept for comparison.
      "all_eligible"  the engine's rule for every roof: the largest store a roof is eligible for (blue-green from
                      200 m2, green from 50 m2, a cistern below). The cautious reading of "all roofs"; for comparison.
    select (kind "all_roofs" only): None, or the building rows that get the blue-green store (live_triage/selection.py:
    the roofs chosen by their contribution to the overloaded sewers); the other roofs stay as they are.
    Existing green roofs keep their 20 mm in every scenario, as in the flood engine."""
    out = {}
    for i, (el, ins, has) in enumerate(zip(eligible, inside, buildings["existing_green_roof"].astype(bool))):
        if has:
            out[i] = "green"
        if not ins:
            continue
        if kind == "all_roofs":
            if not has and (select is None or i in select):  # an existing green roof stays as it is, as in the engine's rule
                out[i] = "blue_green"
        elif "blue_green_roof" in el:
            out[i] = "blue_green"
        elif kind == "all_eligible" and not has:
            if "extensive_green_roof" in el:
                out[i] = "green"
            elif "cistern_disconnection" in el:
                out[i] = "cistern"
    return out


class Roofs:
    """State of all roofs with a store. Arrays per roof; `as_dicts` / `take_valves` talk to the release model."""

    def __init__(self, bldg_ids, area_m2, types, existing=None):
        self.bldg_id = list(bldg_ids)
        self.area_m2 = np.asarray(area_m2, dtype="float64")
        self.type = list(types)
        n = len(self.type)
        t = [ROOF_TYPES[k] for k in self.type]
        self.sub_cap = np.array([x["substrate_mm"] for x in t])
        self.crate_cap = np.array([x["crate_mm"] for x in t])
        self.has_valve = np.array([x["valve"] for x in t], dtype=bool)
        self.to_sewer = np.array([x["to_sewer"] for x in t], dtype=bool)
        self.is_cistern = np.array([k == "cistern" for k in self.type], dtype=bool)
        self.existing = np.zeros(n, bool) if existing is None else np.asarray(existing, dtype=bool)
        self.sub = np.zeros(n)
        self.crate = np.zeros(n)
        self.valve = np.array(["closed"] * n, dtype=object)
        self.extra = [dict() for _ in range(n)]  # whatever the release model stores per roof

    def copy(self):
        r = Roofs(self.bldg_id, self.area_m2, self.type, self.existing)
        r.sub, r.crate, r.valve = self.sub.copy(), self.crate.copy(), self.valve.copy()
        r.extra = [dict(e) for e in self.extra]
        return r

    @property
    def capacity(self):
        return self.sub_cap + self.crate_cap

    @property
    def stored(self):
        return self.sub + self.crate

    def as_dicts(self) -> list[dict]:
        return [{"bldg_id": b, "roof_type": k, "capacity_mm": float(c), "stored_mm": float(s), "valve": str(v),
                 "controllable": bool(h), **e}
                for b, k, c, s, v, h, e in zip(self.bldg_id, self.type, self.capacity, self.stored, self.valve, self.has_valve, self.extra)]

    def take_valves(self, dicts: list[dict]):
        keep = ("bldg_id", "roof_type", "capacity_mm", "stored_mm", "valve", "controllable")
        for i, d in enumerate(dicts):
            if self.has_valve[i]:
                if d["valve"] not in ("open", "closed", "throttled"):
                    raise ValueError(f"valve must be open, closed or throttled, got {d['valve']!r}")
                self.valve[i] = d["valve"]
            self.extra[i] = {k: v for k, v in d.items() if k not in keep}

    def step(self, inflow_mm: float, step_min: float) -> dict:
        """Water balance of one step. inflow_mm: water arriving on the roof surface in this step (rain after the
        wetting loss the engine also applies to roofs). Returns mm per roof: `to_sewer` (overflow plus valve release
        that reaches the sewer), `overflow`, `released`."""
        h = step_min / 60.0
        # 1. drying of the planted layer and emptying of cisterns (not into the sewer)
        self.sub = np.maximum(self.sub - self.sub_cap * SUBSTRATE_DRY_SHARE_PER_DAY * h / 24.0, 0.0)
        cis = np.minimum(self.crate, self.crate_cap * h / DRAIN_CISTERN_H) * self.is_cistern
        self.crate -= cis
        # 2. valve release from the crate layer
        rate = np.where(self.valve == "open", self.crate_cap / DRAIN_OPEN_H,
                        np.where(self.valve == "throttled", self.crate_cap / DRAIN_THROTTLED_H, 0.0)) * self.has_valve
        rel = np.minimum(self.crate, rate * h)
        self.crate -= rel
        # 3. rain fills the planted layer, then the crates; the rest overflows
        to_sub = np.minimum(inflow_mm, self.sub_cap - self.sub)
        self.sub += to_sub
        to_crate = np.minimum(inflow_mm - to_sub, self.crate_cap - self.crate)
        self.crate += to_crate
        over = inflow_mm - to_sub - to_crate
        return {"to_sewer": (over + rel) * self.to_sewer, "overflow": over, "released": rel}
