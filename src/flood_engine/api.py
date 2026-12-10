"""FastAPI service for the viewer (GRO-3). Run from the repo root:

    uvicorn --app-dir src flood_engine.api:app --port 8000
"""

from __future__ import annotations

import json

import jsonschema
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .engine import REPO
from .service import RUNS_DIR, Engine

app = FastAPI(title="Toronto cloudburst flood engine (GRO-2)")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
engine = Engine()
RUNS_DIR.mkdir(exist_ok=True)
app.mount("/runs", StaticFiles(directory=RUNS_DIR), name="runs")
app.mount("/data", StaticFiles(directory=REPO / "data"), name="data")
from drainage_areas.api import router as drainage_router  # noqa: E402  /trace and /drainage-areas live in src/drainage_areas/
app.include_router(drainage_router)
from live_triage.api import router as replay_router  # noqa: E402  /replay lives in src/live_triage/ (GRO-18)
app.include_router(replay_router)


@app.on_event("startup")
def _warm():
    engine.area("area1")  # the drainage structure takes a few seconds to build; do it once


@app.get("/")
def root():
    return {
        "status": "ok",
        "service": "Toronto Cloudburst Flood Engine",
        "docs": "/docs",
        "area1": "/areas/area1",
    }


@app.post("/simulate")
def simulate(req: dict):
    try:
        return engine.simulate(req)
    except jsonschema.ValidationError as e:
        raise HTTPException(422, f"request does not match the contract: {e.message}")
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(400, str(e))


@app.get("/areas/{area}")
def area(area: str):
    path = REPO / "data" / area / "manifest.json"
    if not path.exists():
        raise HTTPException(404, f"no bundle for {area}")
    return {"manifest": json.loads(path.read_text()),
            "buildings_url": f"data/{area}/web/buildings_4326.geojson",
            "dem_url": f"data/{area}/dem_5m.tif",
            "storm_presets": [p["id"] for p in json.loads((REPO / "data" / area / "storms.json").read_text())["presets"]]}


LAYERS = {"streets": ["street_id", "name", "road_class"],
          "sewers": ["pipe_id", "flow_type", "diameter_mm", "us_manhole", "ds_manhole"]}


@app.get("/areas/{area}/layers/{name}")
def layer(area: str, name: str):
    """Streets or sewer pipes of the bundle in EPSG:4326, with the ids that `interventions` and the
    response's `pipes` use, for picking sites and drawing the sewer overlay (GRO-6)."""
    if name not in LAYERS:
        raise HTTPException(404, f"layer must be one of {sorted(LAYERS)}")
    a = engine.area(area)
    key = f"geojson:{name}"
    if key not in a.cache:
        import geopandas as gpd
        g = gpd.read_file(a.bundle / f"{name}.gpkg")
        cols = [c for c in LAYERS[name] if c in g.columns]
        g = g[cols + (["length_m"] if "length_m" in g.columns else []) + ["geometry"]].copy()
        if "length_m" not in g.columns:
            g["length_m"] = g.geometry.length.round(1)
        else:
            g["length_m"] = g["length_m"].fillna(g.geometry.length).round(1)
        g = g.to_crs("EPSG:4326")
        a.cache[key] = json.loads(g.to_json(drop_id=True))
    return a.cache[key]
