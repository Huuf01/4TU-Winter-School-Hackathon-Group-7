"""Replay of a recorded storm in 5-minute steps for one study area, in five scenarios.

    none            no measures (existing green roofs only)
    passive         roofs with stores, outlets always in the slow-release position (no control)
    passive_street  passive roofs plus street measures chosen with the flood engine (live_triage/street.py);
                    the solution after the budget cuts of 10 Dec 2026 (docs/budget-cuts.md)
    smart           the same roofs, valves set by the release model (PLACEHOLDER until GRO-17, live_triage/release.py);
                    smart valves were cut from the budget, the scenario stays for the comparison "before the cuts"
    smart_street    smart roofs plus the same street measures

A REPLAY of recorded rain, not live data: Toronto publishes the gauge files monthly and no sewer sensor data are open.
The "forecast" in the replay is the recorded rain of the next hour (a perfect forecast).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from contribution_tracing.trace import scs_runoff_mm
from flood_engine import config as C

from . import rain as RN
from . import release as REL
from . import roofs as RF
from . import selection as SEL
from . import sewers as SW
from . import surface as S
from .area import StudyArea

SCENARIOS = ("none", "passive", "passive_street", "smart", "smart_street")
WITH_STREET = ("passive_street", "smart_street")
SMART = ("smart", "smart_street")
PROGRAMME = "all_roofs"  # the team's decision of 10 Dec 2026: every roof of the area, not only those of 200 m2 or more
FORECAST_MIN = 60.0  # the interface gives the release model the forecast for the next hour (GRO-17 comment, 10 Dec 2026)
RISK_TIERS = ("Critical", "High")  # PROPOSAL: tiers of the flood engine that count as "at risk now"
LIST_MAX = 20  # PROPOSAL: length of each action list per step (the full sets are in "ids")
NOTE = ("Replay of recorded rain (City of Toronto rain gauges, 5-minute values), not live data. The forecast is the "
        "recorded rain of the next 60 minutes (a perfect forecast). Model estimates, not observations: static flood "
        "engine (still pictures without travel time) and sewer tracing without hydraulics.")
VALVE_CODE = {"closed": 0, "throttled": 1, "open": 2}


@dataclass
class Storm:
    """The recorded rain at the area, cut into the days before (to find how full the roofs are when the storm starts)
    and the storm window (the replay itself)."""
    times: np.ndarray  # all steps, numpy datetime64
    rain: np.ndarray  # mm per step at the area
    i0: int  # first step of the storm window
    i1: int  # one past its last step
    step_min: float = RN.STEP_MIN
    gauges: list = field(default_factory=list)

    @property
    def forecast(self):
        return RN.forecast_next(self.rain, int(FORECAST_MIN / self.step_min))


def load_storm(study: StudyArea, table: RN.RainTable, window_start, window_end) -> Storm:
    """Rain at the area: inverse-distance mean of the six gauges nearest to its centre (the flood engine's rule)."""
    r = table.at_points(np.array([study.centre[0]]), np.array([study.centre[1]]), nearest=RN.IDW_NEAREST)[:, 0]
    t = table.times.to_numpy()
    i0, i1 = int(np.searchsorted(t, np.datetime64(window_start))), int(np.searchsorted(t, np.datetime64(window_end)))
    return Storm(t, r, i0, i1, gauges=table.nearest_gauges(*study.centre, k=RN.IDW_NEAREST))


def make_roofs(study: StudyArea, programme: str | None, leave_out: str | None = None) -> RF.Roofs:
    """Roofs with a store. programme None = existing green roofs only; "all_roofs", "large_roofs", "all_eligible"
    (live_triage/roofs.py) or "by_contribution:<n>" / "by_contribution:<p>%" (live_triage/selection.py), where
    leave_out is the storm the ranking must not know (the one that is replayed)."""
    b = study.a.buildings
    selection = None
    if programme is None:
        types = {i: "green" for i in np.flatnonzero(b["existing_green_roof"].astype(bool).to_numpy())}
    else:
        kind, _, arg = programme.partition(":")
        select = None
        if kind == SEL.KIND:
            rk = SEL.rank(study, leave_out)
            n_sel = SEL.count(rk, arg)
            select, kind = set(rk["rows"][:n_sel].tolist()), "all_roofs"
            selection = SEL.describe(rk, n_sel, programme)
        elif kind not in ("all_roofs", "large_roofs", "all_eligible") or arg:
            raise ValueError("programme must be all_roofs, large_roofs, all_eligible, by_contribution:<n> or by_contribution:<p>%")
        types = RF.programme(b, study.eligible, study.inside, kind, select)
    idx = np.array(sorted(types), dtype=np.int64)
    r = RF.Roofs(study.bldg_id[idx], study.roof_m2[idx], [types[i] for i in idx], b["existing_green_roof"].astype(bool).to_numpy()[idx])
    r.rows = idx  # row of each roof in the bundle's building table
    r.selection = selection
    return r


def run_roofs(roofs: RF.Roofs, storm: Storm, a: int, b: int, release_fn) -> dict:
    """Steps a..b-1: ask the release model for the valves, then do the water balance. Roof inflow is the rain after
    the wetting loss the engine applies to roofs (curve number 98, counted from step a). Returns arrays steps x roofs."""
    fc = storm.forecast
    p = np.concatenate([[0.0], np.cumsum(storm.rain[a:b])])
    q = scs_runoff_mm(p, C.CN_ROOF)
    n = b - a
    m = len(roofs.type)
    to_sewer, stored, valve_open = np.zeros((n, m)), np.zeros((n, m)), np.zeros((n, m), bool)
    over, rel, valve = np.zeros((n, m)), np.zeros((n, m)), np.zeros((n, m), np.int8)
    for k in range(n):
        if release_fn is REL.passive_step:  # the same result without a dict per roof and step (thousands of roofs)
            roofs.valve[roofs.has_valve] = "throttled"
        else:
            t = storm.times[a + k].astype("datetime64[s]").item()
            roofs.take_valves(release_fn(t, float(storm.rain[a + k]), float(fc[a + k]), roofs.as_dicts()))
        o = roofs.step(float(q[k + 1] - q[k]), storm.step_min)
        to_sewer[k], stored[k], valve_open[k] = o["to_sewer"], roofs.stored, roofs.valve != "closed"
        over[k], rel[k] = o["overflow"] * roofs.to_sewer, o["released"] * roofs.to_sewer
        valve[k] = [VALVE_CODE[v] for v in roofs.valve]
    return {"to_sewer": to_sewer, "stored": stored, "valve_open": valve_open, "inflow": np.diff(q),
            "overflow_sewer": over, "released_sewer": rel, "valve": valve}


def roof_window(study: StudyArea, roofs: RF.Roofs, rr: dict, a: int, k: int):
    """What each roof with a store sent to the sewer in steps a..k, for live_triage.sewers.load.
    Returns (overflow share, release mm) per tracing building, NaN for roofs without a store. The overflow is given as
    a share of the roof's inflow in the window, so that a full roof counts exactly like a roof without a store at the
    rain of its own pipe; water let out by a valve is added in mm."""
    n_t = len(study.net.bx)
    share, rel = np.full(n_t, np.nan), np.zeros(n_t)
    roof_of = np.full(study.n_bldg, -1, dtype=np.int64)  # bundle building -> roof with a store
    roof_of[roofs.rows] = np.arange(len(roofs.rows))
    j = np.flatnonzero(study.t_bldg >= 0)  # every tracing building that stands in a bundle building (a building can have several parts)
    r = roof_of[study.t_bldg[j]]
    j, r = j[r >= 0], r[r >= 0]
    inflow = float(rr["inflow"][a:k + 1].sum())
    sh = rr["overflow_sewer"][a:k + 1].sum(0) / inflow if inflow > 0 else np.zeros(len(roofs.rows))
    share[j] = np.clip(sh[r], 0.0, 1.0)
    rel[j] = rr["released_sewer"][a:k + 1].sum(0)[r]
    return share, rel


def start_state(study: StudyArea, storm: Storm, programme: str | None, release_fn, start: str, leave_out: str | None = None) -> RF.Roofs:
    """Roofs at the first step of the storm window. start "dry": every store empty. start "wet": the stores as the
    recorded rain of the days before leaves them (all steps of the table before the window, starting empty)."""
    r = make_roofs(study, programme, leave_out)
    if start == "wet" and storm.i0 > 0:
        run_roofs(r, storm, 0, storm.i0, release_fn)
    elif start not in ("dry", "wet"):
        raise ValueError("start must be 'dry' or 'wet'")
    return r


def held_per_building(study: StudyArea, roofs: RF.Roofs, stored_now: np.ndarray, stored_start: np.ndarray) -> np.ndarray:
    """Water of this storm held on each building's roof (mm), for the flood engine: what the store gained since the
    storm window began."""
    out = np.zeros(study.n_bldg)
    out[roofs.rows] = np.maximum(stored_now - stored_start, 0.0)
    return out


def pipe_rain(study: StudyArea, table: RN.RainTable, storm: Storm) -> np.ndarray:
    """Rain since the start of the storm window at every pipe of the tracing, (steps + 1) x pipes, mm: each pipe gets
    the inverse-distance mean of all gauges with a record (as the tracing does for historical storms)."""
    sub = RN.RainTable.__new__(RN.RainTable)
    sl = slice(storm.i0, storm.i1)
    sub.times, sub.values, sub.gauges, sub.gx, sub.gy = table.times[sl], table.values[sl], table.gauges, table.gx, table.gy
    pr = sub.at_points(study.net.px, study.net.py)
    return np.concatenate([np.zeros((1, pr.shape[1])), np.cumsum(pr, 0)])


def run(study: StudyArea, table: RN.RainTable, window_start, window_end, scenario: str = "smart", start: str = "wet",
        programme: str = PROGRAMME, release_fn=None, street_items: list | None = None, ids: bool = True,
        storm: Storm | None = None, cum: np.ndarray | None = None) -> dict:
    """The replay of one scenario: one entry per 5-minute step with the rain, the roof stores, the sewer load now
    (tracing, runoff of the last 60 minutes), the surface water so far (flood engine), the buildings at risk now and
    within the hour, and the action list. See docs/live-triage.md for the method and its limits.

    street_items: the street measures of the scenarios with street measures, in the flood engine's request form
    (live_triage.street.choose). ids=False leaves out the id lists per step (smaller result)."""
    if scenario not in SCENARIOS:
        raise ValueError(f"scenario must be one of {SCENARIOS}")
    storm = storm or load_storm(study, table, window_start, window_end)
    if storm.i1 <= storm.i0:
        raise ValueError("the window holds no step of the rain table")
    cum = pipe_rain(study, table, storm) if cum is None else cum
    net, i0, i1 = study.net, storm.i0, storm.i1
    n, k_win = i1 - i0, int(SW.WINDOW_MIN / storm.step_min)
    w, fc = storm.rain[i0:i1], storm.forecast[i0:i1]
    fn = (release_fn or REL.configured()) if scenario in SMART else REL.passive_step
    roofs = start_state(study, storm, None if scenario == "none" else programme, fn, start,
                        leave_out=str(storm.times[i0].astype("datetime64[D]")))
    s0 = roofs.stored.copy()
    rr = run_roofs(roofs, storm, i0, i1, fn)
    items = list(street_items or []) if scenario in WITH_STREET else []
    extra = None
    if items:
        from flood_engine import interventions as I
        extra = SW.relief_capacity(net, I.build(study.a, items, 1.0)[1])
    a_m2, pid = roofs.area_m2, study.a.pipes["pipe_id"].astype(str).to_numpy()
    b_recv = np.zeros(study.n_bldg, bool)  # bundle buildings the tracing counts as receivers
    ok = study.recv & (study.t_bldg >= 0)
    steps, risk, why = [], np.zeros((n, study.n_bldg), bool), np.zeros((n, study.n_bldg), np.int8)
    last_sm = None
    for k in range(n):
        a = max(k + 1 - k_win, 0)
        L = SW.load(net, cum[k + 1], cum[a], roof_window(study, roofs, rr, a, k), study.recv, cap_extra=extra)
        on_pipe = np.zeros(study.n_bldg, bool)
        on_pipe[study.t_bldg[ok & (L["b_sev"] > 0)]] = True
        tot = sum(L["attr"].values())
        sew = {"exposed": round(float(L["exposed"].sum()), 1), "pipes_over_capacity": int((L["exposed"] > 0).sum()),
               "buildings_on_these_pipes": int(on_pipe.sum()),
               "load_shares": {k_: round(v_ / tot, 3) for k_, v_ in L["attr"].items()} if tot > 0 else None}
        req = S.storm_so_far(w[:k + 1], storm.step_min)
        surf_risk = np.zeros(study.n_bldg, bool)
        held = held_per_building(study, roofs, rr["stored"][k], s0)
        surf = {"critical": 0, "high": 0, "moderate": 0, "people_displaced": 0, "ponded_m3": 0, "street_storage_m3": 0, "relief_sewer_m3": 0}
        inlets = []
        if req is not None:
            res, _ = S.run(study, req, held, items)
            sm = last_sm = S.summary(study, res)
            surf_risk = np.isin(sm["tier"], RISK_TIERS) & study.inside
            surf = {"critical": sm["critical"], "high": sm["high"], "moderate": sm["moderate"],
                    "people_displaced": round(sm["people_displaced"]), "ponded_m3": round(sm["ponded_m3"]),
                    "street_storage_m3": round(sm["street_storage_m3"]), "relief_sewer_m3": round(sm["relief_sewer_m3"])}
            pl = sm.get("pipe_load")
            if pl is not None:  # pipes that still have room while their street inlets are full: clear these inlets first
                left = np.where(pl["inlets_full"] & (pl["load_ratio"] < 1.0), pl["own_m3"] * np.maximum(pl["inlet_ratio"] - 1.0, 0.0), 0.0)
                inlets = [{"pipe_id": str(pid[j]), "water_left_on_street_m3": round(float(left[j])), "pipe_load_ratio": round(float(pl["load_ratio"][j]), 2)}
                          for j in np.argsort(-left)[:LIST_MAX] if left[j] > 0]
        risk[k] = on_pipe | surf_risk
        why[k] = on_pipe * 1 + surf_risk * 2  # 1 sewer, 2 surface, 3 both
        stored_m3 = float((rr["stored"][k] * a_m2).sum() / 1000.0)
        vk, vprev = rr["valve"][k], (rr["valve"][k - 1] if k else None)
        ctl = roofs.has_valve
        changed = np.flatnonzero(ctl & (vk != vprev)) if vprev is not None else np.flatnonzero(ctl)
        changed = changed[np.argsort(-a_m2[changed])]
        names = {v_: k_ for k_, v_ in VALVE_CODE.items()}
        roof = {"with_store": len(a_m2), "stored_m3": round(stored_m3), "free_m3": round(float((roofs.capacity * a_m2).sum() / 1000.0 - stored_m3)),
                "held_of_this_storm_m3": round(float((held[roofs.rows] * a_m2).sum() / 1000.0)),
                "to_sewer_m3": round(float((rr["to_sewer"][k] * a_m2).sum() / 1000.0), 1),
                "valves": {nm: int((ctl & (vk == c)).sum()) for nm, c in VALVE_CODE.items()}}
        # roofs without a store that load the overloaded pipes most (the tracing's ranking of contributing roofs)
        top = np.argsort(-L["b_attr"])[:LIST_MAX]
        contrib = [{"bldg_id": study.bldg_id[study.t_bldg[j]] if study.t_bldg[j] >= 0 else None, "x": round(float(net.bx[j])), "y": round(float(net.by[j])),
                    "roof_m2": round(float(net.bfp[j])), "exposed_buildings_caused": round(float(L["b_attr"][j]), 2)} for j in top if L["b_attr"][j] > 0]
        steps.append({"t": str(storm.times[i0 + k].astype("datetime64[m]")), "rain_mm": round(float(w[k]), 2),
                      "rain_so_far_mm": round(float(w[:k + 1].sum()), 1), "forecast_next_hour_mm": round(float(fc[k]), 1),
                      "roofs": roof, "sewers": sew, "surface": surf, "contributing_roofs": contrib,
                      "actions": {"valves": {"hold": roof["valves"]["closed"], "release_slowly": roof["valves"]["throttled"], "empty": roof["valves"]["open"],
                                             "changed_now": [{"bldg_id": roofs.bldg_id[j], "valve": names[int(vk[j])], "stored_mm": round(float(rr["stored"][k][j]), 1)} for j in changed[:LIST_MAX]],
                                             "changed_now_count": int(len(changed))},
                                  "inlets_to_clear_first": inlets},
                      "_over": np.flatnonzero(L["exposed"] > 0)})
    # at risk within the hour: with a perfect forecast this is what the replay itself finds in the next 60 minutes
    ever = np.zeros(study.n_bldg, bool)
    warned = np.zeros(study.n_bldg, bool)
    for k in range(n):
        ahead = risk[k + 1:k + 1 + k_win].any(0) & ~risk[k]
        new_now = risk[k] & ~ever
        new_warn = ahead & ~warned & ~ever
        ever |= risk[k]
        warned |= ahead
        st = steps[k]
        order = np.concatenate([np.flatnonzero(new_now), np.flatnonzero(new_warn)])
        reason = {1: "sewer", 2: "surface", 3: "sewer and surface"}
        future_why = why[k + 1:k + 1 + k_win].max(0) if k + 1 < n else np.zeros(study.n_bldg, np.int8)
        st["at_risk_now"] = int(risk[k].sum())
        st["at_risk_within_hour"] = int(ahead.sum())
        st["actions"]["buildings_to_warn"] = {
            "new_at_risk_now": int(new_now.sum()), "new_within_hour": int(new_warn.sum()),
            "list": [{"bldg_id": study.bldg_id[j], "when": "now" if new_now[j] else "within the hour",
                      "reason": reason[int(why[k][j] if new_now[j] else future_why[j]) or 1]} for j in order[:LIST_MAX]]}
        over = st.pop("_over")
        if ids:
            st["ids"] = {"at_risk_now": study.bldg_id[risk[k]].tolist(), "at_risk_within_hour": study.bldg_id[ahead].tolist(),
                         "pipes_over_capacity": [str(x) for x in net.asset[over]]}
    ch = np.array([s_["surface"]["critical"] + s_["surface"]["high"] for s_ in steps])
    ppl = np.array([s_["surface"]["people_displaced"] for s_ in steps])
    ex = np.array([s_["sewers"]["exposed"] for s_ in steps])
    held_m3 = np.array([s_["roofs"]["held_of_this_storm_m3"] + s_["surface"]["street_storage_m3"] for s_ in steps])
    nrisk = np.array([s_["at_risk_now"] for s_ in steps])
    T_ = [s_["t"] for s_ in steps]
    impact = {"critical_high": int(ch.max()), "critical_high_at": T_[int(ch.argmax())], "critical_high_end": int(ch[-1]),
              "people_displaced": int(ppl.max()), "people_displaced_end": int(ppl[-1]),
              "exposed_peak": float(ex.max()), "exposed_peak_at": T_[int(ex.argmax())],
              "held_m3": int(held_m3.max()), "at_risk_now_peak": int(nrisk.max()), "at_risk_now_peak_at": T_[int(nrisk.argmax())],
              "buildings_at_risk_at_any_step": int(ever.sum())}
    return {"note": NOTE, "area": study.name, "buildings_in_area": int(study.inside.sum()), "scenario": scenario, "start": start,
            "programme": None if scenario == "none" else programme, "roof_selection": roofs.selection,
            "release_model": getattr(fn, "__module__", "?") + ":" + getattr(fn, "__name__", "?"),
            "release_model_is_placeholder": fn is REL.release_step,
            "window": [T_[0], T_[-1]], "step_min": storm.step_min, "rain_total_mm": round(float(w.sum()), 1), "gauges": storm.gauges,
            "street_measures": items, "impact": impact, "steps": steps}


def street_measures(study: StudyArea, table: RN.RainTable, window_start, window_end, programme: str = PROGRAMME,
                    release_fn=None, n: int | None = None, workers: int = 8, log=print) -> dict:
    """The street measures of the scenarios with street measures: chosen once, for the whole storm, on top of the
    smart roofs (wet start), by live_triage.street.choose, and used with passive and with smart roofs alike, so that
    the two differ in the valve only. Returns {"chosen", "trace", "base", "placed"}."""
    from . import street as ST
    storm = load_storm(study, table, window_start, window_end)
    fn = release_fn or REL.configured()
    roofs = start_state(study, storm, programme, fn, "wet")
    s0 = roofs.stored.copy()
    run_roofs(roofs, storm, storm.i0, storm.i1, fn)
    held = held_per_building(study, roofs, roofs.stored, s0)
    req = S.storm_so_far(storm.rain[storm.i0:storm.i1], storm.step_min)
    chosen, trace, base = ST.choose(study, req, held, n=n or ST.N_MEASURES, workers=workers, log=log)
    _, placed = S.run(study, req, held, chosen)
    return {"chosen": chosen, "trace": trace, "base": base, "placed": placed}
