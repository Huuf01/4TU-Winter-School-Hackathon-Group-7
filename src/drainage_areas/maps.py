"""Drainage areas: overview map. Usage: python maps.py <areas_out> [<study_areas.gpkg>]"""
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import Patch, Rectangle

sys.path.insert(0, str(Path(__file__).resolve().parent))
from profiles import AREA1_BOX  # noqa: E402

COL = {"roofs": "#c0392b", "other paved": "#7f8c8d", "roads": "#2c3e50", "unpaved": "#27ae60", "none": "#ecf0f1"}


def main(out: Path, study: Path | None):
    G = gpd.read_file(out / "areas.gpkg", engine="pyogrio")[["area_id", "geometry"]].merge(pd.read_csv(out / "profiles.csv"), on="area_id")
    sl = pd.read_csv(out / "shortlist.csv").area_id.tolist()
    fig, ax = plt.subplots(1, 3, figsize=(27, 8.5))
    G.plot(ax=ax[0], color=G.leading_source_design.map(COL), edgecolor="white", linewidth=0.15)
    ax[0].legend(handles=[Patch(color=c, label=k) for k, c in COL.items()], loc="lower right", title="largest source of the load", fontsize=9)
    ax[0].set_title(f"{len(G)} drainage areas: surface kind that loads the overloaded sewers most\n(design storm 80 mm in 2 h)")
    G.plot(ax=ax[1], column="load_share_roofs_design", cmap="OrRd", vmin=0, vmax=0.6, edgecolor="white", linewidth=0.15, legend=True, legend_kwds={"shrink": 0.6}, missing_kwds={"color": "#ecf0f1"})
    ax[1].set_title("Share of roofs in the load on the area's overloaded sewers\n(design storm 80 mm in 2 h)")
    G.plot(ax=ax[2], column="risk_score", cmap="viridis_r", edgecolor="white", linewidth=0.15, legend=True, legend_kwds={"shrink": 0.6}, missing_kwds={"color": "#ecf0f1"})
    ax[2].set_title("Risk score (mean percentile of observed reports, screen and tracing, per km²)\noutlined, with risk rank: shortlist; black box: Area 1")
    S = G[G.area_id.isin(sl)].sort_values("risk_rank")
    S.boundary.plot(ax=ax[2], color="black", linewidth=1.4)
    for _, r in S.iterrows():
        p = r.geometry.representative_point()
        ax[2].annotate(f"{int(r.risk_rank)}", (p.x, p.y), fontsize=8, ha="center", va="center", color="black", bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.8))
    if study and study.exists():
        gpd.read_file(study, engine="pyogrio").boundary.plot(ax=ax[0], color="black", linewidth=0.5, alpha=0.6)
        ax[0].set_xlabel("black lines: the City's 67 basement-flooding study areas")
    for x in ax:
        x.add_patch(Rectangle((AREA1_BOX[0], AREA1_BOX[1]), AREA1_BOX[2] - AREA1_BOX[0], AREA1_BOX[3] - AREA1_BOX[1], fill=False, ec="black", lw=1.5))
        x.set_aspect("equal")
        x.set_xticks([]); x.set_yticks([])
        for s in x.spines.values():
            s.set_visible(False)
    fig.tight_layout()
    fig.savefig(out / "areas_map.png", dpi=110)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None)
