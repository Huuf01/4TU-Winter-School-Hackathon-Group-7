"""The impact figure: four scenarios, four measures of impact, one small panel each (each measure has its own unit,
so each gets its own axis). Needs matplotlib only."""
from __future__ import annotations

import json
import sys

PANELS = (("critical_high", "Buildings in tier\nCritical or High", "flood engine, end of storm"),
          ("people_displaced", "People displaced\n(estimate)", "flood engine, 0.3 m or more at the building"),
          ("exposed_peak", "Buildings exposed\nto sewer backup", "sewer tracing, worst hour, weighted"),
          ("held_m3", "Water held back\n(m³)", "roofs and street storage, end of storm"))
BASE, HUE, INK, INK2, GRID = "#8c8c8c", "#257de0", "#191919", "#666666", "#e6e6e6"


def draw(data: dict, out: str, dpi: int = 200):
    """data: {"title", "caveat", "scenarios": [{"label", "critical_high", "people_displaced", "exposed_peak", "held_m3"}, ...]}.
    The first scenario is the reference (grey); the others share one colour because they are steps of one programme."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    sc = data["scenarios"]
    fig, axes = plt.subplots(1, len(PANELS), figsize=(13.3, 6.0))
    for ax, (key, title, sub) in zip(axes, PANELS):
        v = [float(s[key]) for s in sc]
        bars = ax.bar(range(len(sc)), v, width=0.55, color=[BASE] + [HUE] * (len(sc) - 1), zorder=3)
        top = max(v) if max(v) > 0 else 1.0
        for i, (b, x) in enumerate(zip(bars, v)):
            txt = f"{x:,.0f}"
            if i > 0 and key != "held_m3" and v[0] > 0:
                txt += f"\n{(x - v[0]) / v[0] * 100:+.0f} %"
            ax.text(b.get_x() + b.get_width() / 2, x + top * 0.015, txt, ha="center", va="bottom", fontsize=10, color=INK, linespacing=1.15)
        ax.set_ylim(0, top * 1.22)
        ax.set_xticks(range(len(sc)))
        ax.set_xticklabels([s["label"] for s in sc], fontsize=8.5, color=INK, linespacing=1.1)
        ax.set_title(title, fontsize=12, color=INK, loc="left", pad=20, fontweight="bold", linespacing=1.1)
        ax.text(0, 1.015, sub, transform=ax.transAxes, fontsize=8, color=INK2, va="bottom")
        ax.yaxis.grid(True, color=GRID, linewidth=0.8, zorder=0)
        ax.tick_params(axis="y", labelsize=8.5, colors=INK2, length=0)
        ax.tick_params(axis="x", length=0)
        for s_ in ("top", "right", "left"):
            ax.spines[s_].set_visible(False)
        ax.spines["bottom"].set_color(INK2)
    fig.suptitle(data["title"], fontsize=14, color=INK, x=0.012, ha="left", fontweight="bold", y=0.985)
    fig.text(0.012, 0.015, data["caveat"], fontsize=8.5, color=INK2, ha="left", va="bottom", linespacing=1.3)
    fig.subplots_adjust(left=0.045, right=0.99, top=0.76, bottom=0.25, wspace=0.30)
    fig.savefig(out, dpi=dpi, facecolor="white")
    plt.close(fig)


def draw_areas(data: dict, out: str, dpi: int = 200):
    """The same four scenarios for several study areas, one row per area, so that the mix of measures can be compared.
    data: {"title", "caveat", "areas": [{"name", "note", "scenarios": [...as in draw...]}, ...]}."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    areas = data["areas"]
    fig, grid = plt.subplots(len(areas), len(PANELS), figsize=(13.3, 3.05 * len(areas) + 1.9), squeeze=False)
    for r, (area, axes) in enumerate(zip(areas, grid)):
        sc = area["scenarios"]
        for ax, (key, title, sub) in zip(axes, PANELS):
            v = [float(s[key]) for s in sc]
            bars = ax.bar(range(len(sc)), v, width=0.55, color=[BASE] + [HUE] * (len(sc) - 1), zorder=3)
            top = max(v) if max(v) > 0 else 1.0
            for i, (b, x) in enumerate(zip(bars, v)):
                txt = f"{x:,.0f}"
                if i > 0 and key != "held_m3" and v[0] > 0:
                    txt += f"\n{(x - v[0]) / v[0] * 100:+.0f} %"
                ax.text(b.get_x() + b.get_width() / 2, x + top * 0.02, txt, ha="center", va="bottom", fontsize=9.5, color=INK, linespacing=1.1)
            ax.set_ylim(0, top * 1.32)
            ax.set_xticks(range(len(sc)))
            ax.set_xticklabels([s["label"] for s in sc] if r == len(areas) - 1 else [""] * len(sc), fontsize=8.5, color=INK, linespacing=1.1)
            if r == 0:
                ax.set_title(title, fontsize=12, color=INK, loc="left", pad=48, fontweight="bold", linespacing=1.1)
                ax.text(0, 1.2, sub, transform=ax.transAxes, fontsize=8, color=INK2, va="bottom")
            ax.yaxis.grid(True, color=GRID, linewidth=0.8, zorder=0)
            ax.tick_params(axis="y", labelsize=8.5, colors=INK2, length=0)
            ax.tick_params(axis="x", length=0)
            for s_ in ("top", "right", "left"):
                ax.spines[s_].set_visible(False)
            ax.spines["bottom"].set_color(INK2)
        axes[0].text(0, 1.04, area["name"], transform=axes[0].transAxes, fontsize=11, color=INK, fontweight="bold", va="bottom")
        axes[1].text(0, 1.04, area["note"], transform=axes[1].transAxes, fontsize=9, color=INK2, va="bottom")
    n = len(areas)
    fig.suptitle(data["title"], fontsize=14, color=INK, x=0.012, ha="left", fontweight="bold", y=0.988)
    fig.text(0.012, 0.012, data["caveat"], fontsize=8.5, color=INK2, ha="left", va="bottom", linespacing=1.3)
    fig.subplots_adjust(left=0.045, right=0.99, top=1 - 1.55 / (3.05 * n + 1.9), bottom=1.55 / (3.05 * n + 1.9), wspace=0.30, hspace=0.42)
    fig.savefig(out, dpi=dpi, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    d = json.load(open(sys.argv[1]))
    (draw_areas if "areas" in d else draw)(d, sys.argv[2])
