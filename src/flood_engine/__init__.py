"""Fast cloudburst flood engine for the Toronto sandbox (GRO-2).

A static volume model on the area bundle's 5 m grid: rain minus losses and roof
storage is routed down a priority-flood drainage tree, sewer inlets take water up
to their pipe's capacity, and what is left ponds in depressions or leaves the area.
See docs/flood-engine.md for the method, its sources and its limits.
"""

from .service import Engine, load_engine  # noqa: F401
