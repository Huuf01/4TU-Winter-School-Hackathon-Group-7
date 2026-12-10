"""Replays for the API: finds the storm and the study area, serves a stored replay or computes one.

Stored results live in data/live_triage/<area>/ (written by `python -m live_triage.precompute`), because one replay
takes about half a minute to a few minutes and the choice of street measures takes minutes. A stored replay is used
only if it was made with the release model that is configured now (live_triage.release.configured), so a new release
model replaces the stored results on the next call.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import rain as RN
from . import release as REL
from . import replay as RP
from .area import REPO, StudyArea

STARTS = ("wet", "dry")


class Replayer:
    def __init__(self, data_dir: Path | None = None):
        self.data = Path(data_dir or REPO / "data")
        self.rain_dir = self.data / "citywide" / "rain_5min"
        self.store = self.data / "live_triage"
        self._areas, self._tables, self._net = {}, {}, None

    # ---------------------------------------------------------------- inputs
    def storms(self) -> dict:
        return json.loads((self.rain_dir / "storms.json").read_text())["storms"]

    def storm(self, storm_id: str) -> dict:
        s = self.storms()
        if storm_id not in s:
            raise ValueError(f"storm must be one of {sorted(s)}")
        return s[storm_id]

    def table(self, name: str) -> RN.RainTable:
        if name not in self._tables:
            self._tables[name] = RN.RainTable(self.rain_dir, name)
        return self._tables[name]

    def study(self, area: str) -> StudyArea:
        if area not in self._areas:
            if not (self.data / area / "manifest.json").exists():
                raise ValueError(f"no area bundle data/{area}")
            self._areas[area] = StudyArea(area, self.data, net=self._net)
            self._net = self._areas[area].net
        return self._areas[area]

    @staticmethod
    def _model() -> str:
        fn = REL.configured()
        return fn.__module__ + ":" + fn.__name__

    def _path(self, area, storm_id, what) -> Path:
        return self.store / area / f"{what}_{storm_id}.json"

    # ---------------------------------------------------------------- street measures
    def street(self, area: str, storm_id: str, workers: int | None = None, log=print) -> dict:
        p = self._path(area, storm_id, "street")
        if p.exists():
            return json.loads(p.read_text())
        st = self.storm(storm_id)
        r = RP.street_measures(self.study(area), self.table(st["table"]), *st["window"], workers=workers or os.cpu_count() or 4, log=log)
        r["release_model"] = self._model()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(r, default=str))
        return r

    def sensors(self, area: str, storm_id: str) -> dict | None:
        """The stored SYNTHETIC sensor sites and readings (live_triage.sensors), or None."""
        p = self._path(area, storm_id, "sensors")
        return json.loads(p.read_text()) if p.exists() else None

    # ---------------------------------------------------------------- replay
    def replay(self, req: dict, save: bool = True) -> dict:
        """req: {"area", "storm", "scenario", "start", "programme", "window", "ids", "recompute"} (docs/api-contract.md, POST /replay).
        A request with its own `window` is computed and not stored."""
        area, storm_id = str(req.get("area", "")), str(req.get("storm", "2024-07-16"))
        scen, start = req.get("scenario", "smart"), req.get("start", "wet")
        prog = str(req.get("programme") or RP.PROGRAMME)  # another roof programme is computed and not stored
        if scen not in RP.SCENARIOS:
            raise ValueError(f"scenario must be one of {list(RP.SCENARIOS)}")
        if start not in STARTS:
            raise ValueError(f"start must be one of {list(STARTS)}")
        st = self.storm(storm_id)
        window = req.get("window") or st["window"]
        if len(window) != 2 or not str(window[0]) < str(window[1]):
            raise ValueError("window must be [start, end] as ISO times, start before end")
        own_window = list(window) != list(st["window"]) or prog != RP.PROGRAMME
        p = self._path(area, storm_id, f"replay_{scen}_{start}")
        out = None
        if p.exists() and not req.get("recompute") and not own_window:
            out = json.loads(p.read_text())
            if scen in RP.SMART and out.get("release_model") != self._model():
                out = None  # made with another release model
        if out is None:
            study = self.study(area)
            items = self.street(area, storm_id)["chosen"] if scen in RP.WITH_STREET else None
            out = RP.run(study, self.table(st["table"]), *window, scenario=scen, start=start, street_items=items, programme=prog)
            out["storm"] = storm_id
            if save and not own_window:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(json.dumps(out, default=float))
            out = json.loads(json.dumps(out, default=float))
        if not req.get("ids", True):
            for s in out["steps"]:
                s.pop("ids", None)
        return out

    def impact(self, area: str, storm_id: str) -> dict | None:
        p = self._path(area, storm_id, "impact")
        return json.loads(p.read_text()) if p.exists() else None

    def options(self) -> dict:
        areas = sorted(d.name for d in self.store.iterdir() if d.is_dir()) if self.store.exists() else []
        return {"note": RP.NOTE, "storms": self.storms(), "scenarios": list(RP.SCENARIOS), "starts": list(STARTS),
                "areas_with_stored_replays": areas, "release_model": self._model(),
                "release_model_is_placeholder": REL.configured() is REL.release_step}
