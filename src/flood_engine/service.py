"""Contract-level simulation: request dict -> response dict (docs/api-contract.md)."""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import jsonschema
import numpy as np
import rasterio

from . import config as C
from . import triage as T
from . import interventions as I
from . import upstream as U
from . import rain as R
from . import flood_power as FP
from . import gpu_datacenter as GPU
from .engine import REPO, Area, RunResult, load_area, simulate

SCHEMA = json.loads((REPO / "src" / "toronto_data" / "contract.schema.json").read_text())
RUNS_DIR = REPO / "runs"


def _validator(name):
    return jsonschema.Draft202012Validator({"$ref": f"#/$defs/{name}", "$defs": SCHEMA["$defs"]})


REQUEST_V = _validator("request")
RESPONSE_V = _validator("response")


class Engine:
    """Holds loaded areas and answers /simulate requests."""

    def __init__(self, data_dir: Path | None = None, runs_dir: Path | None = None):
        self.data_dir = data_dir
        self.runs_dir = runs_dir or RUNS_DIR
        self.areas: dict[str, Area] = {}

    def area(self, name: str) -> Area:
        if name not in self.areas:
            self.areas[name] = load_area(name, self.data_dir)
        return self.areas[name]

    # -------------------------------------------------------------- helpers
    def roof_storage(self, a: Area, measures: list[dict], available: float = 1.0) -> tuple[np.ndarray, list[str]]:
        """Storage depth (mm) per building: existing green roofs plus the requested measures, times the share
        that is empty when the storm starts (GRO-16: 1 = dry start, full storage; less = wet start)."""
        b = a.buildings
        mm = np.where(b["existing_green_roof"].astype(bool), C.ROOF_MEASURES["extensive_green_roof"]["storage_mm"], 0.0)
        ids = {v: i for i, v in enumerate(b["bldg_id"])}
        warnings = []
        for m in measures:
            i = ids.get(m["bldg_id"])
            if i is None:
                warnings.append(f"unknown bldg_id {m['bldg_id']}")
                continue
            if m["type"] not in T.eligible_measures(b.iloc[i]):
                warnings.append(f"{m['type']} is not eligible on {m['bldg_id']}; applied anyway")
            mm[i] = max(mm[i], 0.0) + C.ROOF_MEASURES[m["type"]]["storage_mm"]
        return mm * available, warnings

    def per_building(self, a: Area, run: RunResult) -> list[dict]:
        d = run.depth.ravel()
        kwh, hub_h = FP.per_building(a, run)
        out = []
        for i, row in enumerate(a.buildings.itertuples(index=False)):
            r = row._asdict()
            ring = a.ring_index[i]
            dmax = float(d[ring].max()) if len(ring) else 0.0
            dmean = float(d[ring].mean()) if len(ring) else 0.0
            t = T.assess(r, dmax)
            out.append({"bldg_id": r["bldg_id"], "depth_max_m": round(dmax, 3), "depth_mean_m": round(dmean, 3),
                        "building_use": r["building_use"], "existing_green_roof": bool(r["existing_green_roof"]),
                        "eligible_measures": T.eligible_measures(r), "roof_retained_m3": round(float(run.roof_retained_bldg[i]), 2),
                        "flood_power_kwh": round(float(kwh[i]), 2), "hub_hours": round(float(hub_h[i]), 1),
                        **t})
        return out

    @staticmethod
    def kpis(a: Area, run: RunResult, bl: list[dict]) -> dict:
        tiers = {k: 0 for k in ("Critical", "High", "Moderate", "Low")}
        for x in bl:
            tiers[x["triage_tier"]] += 1
        return {
            "flooded_area_m2": float((run.depth >= C.FLOODED_DEPTH_M).sum() * a.cell_area),
            "ponded_volume_m3": round(run.balance["stored_m3"], 1),
            "buildings_by_tier": tiers,
            "people_displaced_est": round(sum(x["people_displaced_est"] for x in bl), 1),
            "damage_index_m2": round(sum(x["damage_index_m2"] for x in bl), 1),
            "runoff_retained_m3": round(run.balance["roof_retained_m3"], 1),
            "sewer_drained_m3": round(run.balance["sewer_m3"], 1),
            "sewer_overloaded_pipes": int(run.pipe_overloaded.sum()),
            "sewer_surcharged_pipes": int((run.pipe_load["load_ratio"] > 1.0).sum()) if run.pipe_load else 0,
            "intervention_storage_m3": round(run.balance["intervention_storage_m3"], 1),
            "relief_sewer_m3": round(run.balance["relief_sewer_m3"], 1),
            "intervention_storage_by_type_m3": {kk: round(v, 1) for kk, v in run.held_by_kind.items()},
            "outflow_m3": round(run.balance["outflow_m3"], 1),
            "rain_m3": round(run.balance["rain_m3"], 1),
        }

    @staticmethod
    def delta(after: dict, before: dict, bl_after: list[dict], bl_before: list[dict]) -> dict:
        rank = {"Low": 0, "Moderate": 1, "High": 2, "Critical": 3}
        hc = lambda k: k["buildings_by_tier"]["High"] + k["buildings_by_tier"]["Critical"]
        down = sum(rank[x["triage_tier"]] < rank[y["triage_tier"]] for x, y in zip(bl_after, bl_before))
        up = sum(rank[x["triage_tier"]] > rank[y["triage_tier"]] for x, y in zip(bl_after, bl_before))
        return {
            "flooded_area_m2": after["flooded_area_m2"] - before["flooded_area_m2"],
            "ponded_volume_m3": round(after["ponded_volume_m3"] - before["ponded_volume_m3"], 1),
            "buildings_high_or_critical": hc(after) - hc(before),
            "buildings_deescalated": down,
            "buildings_escalated": up,
            "people_displaced_avoided": round(before["people_displaced_est"] - after["people_displaced_est"], 1),
            "damage_index_reduced_m2": round(before["damage_index_m2"] - after["damage_index_m2"], 1),
            "stormwater_retained_added_m3": round(after["runoff_retained_m3"] - before["runoff_retained_m3"], 1),
            "sewer_overloaded_pipes": after["sewer_overloaded_pipes"] - before["sewer_overloaded_pipes"],
            "sewer_surcharged_pipes": after["sewer_surcharged_pipes"] - before["sewer_surcharged_pipes"],
            "intervention_storage_added_m3": round(after["intervention_storage_m3"] - before["intervention_storage_m3"], 1),
            "relief_sewer_added_m3": round(after["relief_sewer_m3"] - before["relief_sewer_m3"], 1),
        }

    @staticmethod
    def cost_summary(a: Area, measures: list[dict], placed: list[dict], k_after: dict, delta: dict | None) -> dict:
        """Compute planning-level CAD costs grouped by tier ($ low, $$ medium, $$$ high)."""
        b_area = {str(bid): float(area) for bid, area in zip(a.buildings["bldg_id"], a.buildings["footprint_area_m2"])}
        cost_by_tier = {"low": 0.0, "medium": 0.0, "high": 0.0}
        count_by_tier = {"low": 0, "medium": 0, "high": 0}
        for m in measures or []:
            meta = C.MEASURE_COSTS.get(m["type"])
            if not meta:
                continue
            tier = meta["tier"]
            if "flat_cad" in meta:
                c = float(meta["flat_cad"])
            else:
                c = float(meta.get("per_m2_cad", 0.0)) * b_area.get(str(m["bldg_id"]), 0.0)
            cost_by_tier[tier] += c
            count_by_tier[tier] += 1
        for p in placed or []:
            tier = p.get("cost_tier") or C.MEASURE_COSTS.get(p["type"], {}).get("tier", "medium")
            c = float(p.get("estimated_cost_cad", 0.0))
            cost_by_tier[tier] = cost_by_tier.get(tier, 0.0) + c
            count_by_tier[tier] = count_by_tier.get(tier, 0) + 1
        total = round(sum(cost_by_tier.values()), 0)
        added_vol = 0.0
        if delta:
            added_vol = (
                max(0.0, float(delta.get("stormwater_retained_added_m3", 0.0)))
                + max(0.0, float(delta.get("intervention_storage_added_m3", 0.0)))
                + max(0.0, float(delta.get("relief_sewer_added_m3", 0.0)))
            )
        else:
            added_vol = float(k_after.get("intervention_storage_m3", 0.0)) + float(k_after.get("relief_sewer_m3", 0.0))
        cost_per_m3 = round(total / added_vol, 1) if (total > 0 and added_vol > 0.1) else None
        return {
            "total_cost_cad": total,
            "cost_by_tier": {k: round(v, 0) for k, v in cost_by_tier.items()},
            "count_by_tier": count_by_tier,
            "cost_per_m3_retained_cad": cost_per_m3,
        }

    @staticmethod
    def pipes(a: Area, run: RunResult) -> list[dict]:
        """Per-pipe load for the viewer's sewer overlay (GRO-6). Status, worst first:
        surcharged (carries more than full-bore capacity), inlets_full (street inlets ran full, water left on
        the street), high (>= PIPE_HIGH_LOAD of capacity), ok; not_modelled for pipes that take no street water."""
        p = a.pipes
        L = run.pipe_load
        out = []
        for k in range(len(p)):
            acc = bool(p["accepts_surface_runoff"].iat[k])
            rec = {"pipe_id": str(p["pipe_id"].iat[k]), "flow_type": p["flow_type"].iat[k],
                   "combined_sewer": bool(p["combined_sewer"].iat[k]),
                   "capacity_m3s": round(float(p["capacity_m3s"].iat[k]), 4)}
            if not acc or L is None:
                rec.update(status="not_modelled", load_ratio=None, inlet_ratio=None)
            else:
                lr, ir = float(L["load_ratio"][k]), float(L["inlet_ratio"][k])
                status = "surcharged" if lr > 1.0 else "inlets_full" if bool(L["inlets_full"][k]) else "high" if lr >= C.PIPE_HIGH_LOAD else "ok"
                rec.update(status=status, load_ratio=round(lr, 3), inlet_ratio=round(ir, 3),
                           conveyed_m3=round(float(L["conveyed_m3"][k]), 1))
            out.append(rec)
        return out

    def _write_tif(self, a: Area, arr: np.ndarray, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        with rasterio.open(path, "w", driver="GTiff", height=arr.shape[0], width=arr.shape[1], count=1,
                           dtype="float32", crs=a.crs, transform=a.transform, compress="deflate") as dst:
            dst.write(arr.astype("float32"), 1)

    def _write_bin(self, arr: np.ndarray, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        arr.astype("<f4").tofile(path)

    # -------------------------------------------------------------- entry point
    def simulate(self, req: dict) -> dict:
        t0 = time.perf_counter()
        REQUEST_V.validate(req)
        a = self.area(req["area"])
        opts = req.get("options") or {}
        sewer = opts.get("sewer_capacity", True)
        measures = req.get("measures") or []
        items = req.get("interventions") or []
        avail = float(opts.get("roof_storage_available", 1.0))
        base_mm, _ = self.roof_storage(a, [], avail)
        warnings = []
        bnd = req.get("boundary_inflows")  # GRO-11: explicit list, or computed from the storm by the tracing
        if bnd is None and opts.get("upstream_inflow", False):
            if U.available():
                bnd = U.inflows(a, req["storm"])
            else:
                warnings.append("upstream_inflow: data/citywide/tracing/network.npz not found; run without inflow")
        if bnd and not sewer:
            warnings.append("boundary inflows need sewer_capacity; ignored")
            bnd = []
        if bnd:
            known = set(a.pipes["pipe_id"].astype(str))
            miss = [str(x["pipe_id"]) for x in bnd if str(x["pipe_id"]) not in known]
            if miss:
                warnings.append(f"boundary inflows at unknown pipes ignored: {', '.join(miss[:5])}")
        run = simulate(a, req["storm"], base_mm, sewer, boundary_inflows=bnd)
        bl = self.per_building(a, run)
        k = self.kpis(a, run, bl)
        k["delta_vs_baseline"] = None
        delta_grid = None
        placed = []
        if measures or items:
            mm, w2 = self.roof_storage(a, measures, avail)
            warnings += w2
            sinks = None
            if items:
                dur = R.resolve(req["storm"], a.presets, a.xx[:1, :1], a.yy[:1, :1]).duration_h
                sinks, placed = I.build(a, items, dur)
            after = simulate(a, req["storm"], mm, sewer, sinks, boundary_inflows=bnd)
            bl_after = self.per_building(a, after)
            k_after = self.kpis(a, after, bl_after)
            k_after["delta_vs_baseline"] = self.delta(k_after, k, bl_after, bl)
            delta_grid = after.depth - run.depth
            run, bl, k = after, bl_after, k_after
        csum = self.cost_summary(a, measures, placed, k, k["delta_vs_baseline"])
        k["total_cost_cad"] = csum["total_cost_cad"]
        k["cost_summary"] = csum
        run_id = f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:6]}"
        grid = {"crs": "EPSG:2952", "cell_size_m": abs(a.transform.a), "bbox": a.bbox,
                "shape": [int(a.shape[0]), int(a.shape[1])],
                "max_depth_url": f"runs/{run_id}/max_depth.tif",
                "delta_depth_url": f"runs/{run_id}/delta_depth.tif" if delta_grid is not None else None,
                "max_depth_bin_url": f"runs/{run_id}/max_depth.bin",
                "delta_depth_bin_url": f"runs/{run_id}/delta_depth.bin" if delta_grid is not None else None}
        if opts.get("return_grid", True):
            self._write_tif(a, run.depth, self.runs_dir / run_id / "max_depth.tif")
            self._write_bin(run.depth, self.runs_dir / run_id / "max_depth.bin")
            if delta_grid is not None:
                self._write_tif(a, delta_grid, self.runs_dir / run_id / "delta_depth.tif")
                self._write_bin(delta_grid, self.runs_dir / run_id / "delta_depth.bin")
        for x in bl:  # internal fields not in the contract
            x.pop("score", None)
        resp = {"run_id": run_id, "area": a.name, "grid": grid, "buildings": bl, "kpis": k,
                "pipes": self.pipes(a, run), "interventions": placed,
                "storm": {"label": run.storm.label, "duration_h": run.storm.duration_h, "hyetograph": run.storm.hyetograph,
                          "rain_mm_min": round(float(run.storm.rain_mm.min()), 1), "rain_mm_max": round(float(run.storm.rain_mm.max()), 1),
                          "source": run.storm.source},
                "water_balance_m3": {kk: round(v, 1) for kk, v in run.balance.items()},
                "boundary_inflows": [{kk: (round(v, 3) if isinstance(v, float) else v) for kk, v in x.items()}
                                     for x in (bnd or [])],
                "warnings": warnings, "elapsed_s": round(time.perf_counter() - t0, 3)}
        if opts.get("gpu_datacenter", False):  # GRO-4 Easter egg, off by default
            resp["gpu_datacenter"] = GPU.assess(a, run)
            resp["elapsed_s"] = round(time.perf_counter() - t0, 3)
        return resp


def load_engine(data_dir: Path | None = None) -> Engine:
    return Engine(data_dir)
