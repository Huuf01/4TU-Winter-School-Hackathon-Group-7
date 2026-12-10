"""The impact figure: the scenarios, four measures of impact, one small panel each (each measure has its own unit,
so each gets its own axis). Needs matplotlib only."""
from __future__ import annotations

import json
import sys

PANELS = (("critical_high", "Buildings in tier\nCritical or High", "flood engine, worst step"),
          ("people_displaced", "People displaced\n(estimate)", "flood engine, 0.3 m or more at the building"),
          ("exposed_peak", "Buildings exposed\nto sewer backup", "sewer tracing, worst hour, weighted"),
          ("held_m3", "Water held back\n(m³)", "roofs and street storage, most at one step"))
LINES = ("#8c8c8c", "#9ec5f4", "#257de0", "#0b3a75")  # reference grey, then one hue light to dark: steps of one programme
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
        bars = ax.bar(range(len(sc)), v, width=0.55, color=_colors(sc), zorder=3)
        top = max(v) if max(v) > 0 else 1.0
        for i, (b, x) in enumerate(zip(bars, v)):
            txt = f"{x:,.0f}"
            if i > 0 and key != "held_m3" and v[0] > 0:
                txt += f"\n{(x - v[0]) / v[0] * 100:+.0f} %"
            ax.text(b.get_x() + b.get_width() / 2, x + top * 0.015, txt, ha="center", va="bottom", fontsize=9 if len(sc) > 4 else 10, color=INK, linespacing=1.15)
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
    """The same scenarios for several study areas, one row per area, so that the mix of measures can be compared.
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
            bars = ax.bar(range(len(sc)), v, width=0.55, color=_colors(sc), zorder=3)
            top = max(v) if max(v) > 0 else 1.0
            for i, (b, x) in enumerate(zip(bars, v)):
                txt = f"{x:,.0f}"
                if i > 0 and key != "held_m3" and v[0] > 0:
                    txt += f"\n{(x - v[0]) / v[0] * 100:+.0f} %"
                ax.text(b.get_x() + b.get_width() / 2, x + top * 0.02, txt, ha="center", va="bottom", fontsize=8.5 if len(sc) > 4 else 9.5, color=INK, linespacing=1.1)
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


def draw_timeline(data: dict, out: str, dpi: int = 200):
    """The replay over time: rain per step on top, buildings at risk now per scenario below.
    data: {"title", "caveat", "t": [iso...], "rain_mm": [...], "series": [{"label", "at_risk_now": [...]}, ...]}."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    import numpy as np
    t = np.array(data["t"], dtype="datetime64[m]").astype("O")
    fig, (a0, a1) = plt.subplots(2, 1, figsize=(13.3, 6.6), sharex=True, gridspec_kw={"height_ratios": [1, 2.6]})
    a0.bar(t, data["rain_mm"], width=4.2 / (24 * 60), color=BASE, align="edge", zorder=3)
    a0.set_title("Rain at the area (mm per 5 minutes)", fontsize=11, color=INK, loc="left", fontweight="bold")
    ser = data["series"]
    ends = []
    for s_, c in zip(ser, LINES):
        c, ls = s_.get("color", c), s_.get("linestyle", "-")
        a1.plot(t, s_["at_risk_now"], color=c, linewidth=2.2, linestyle=ls, zorder=3)
        k = int(np.argmax(s_["at_risk_now"]))
        ends.append((s_["at_risk_now"][k], s_["label"], c, ls))
    a1.set_title("Buildings at risk now (on a sewer over capacity, or surface tier Critical or High)", fontsize=11, color=INK, loc="left", fontweight="bold")
    top = max(e[0] for e in ends)
    for i, (v, lab, c, ls) in enumerate(ends):  # legend as a list beside the lines
        y = top * (0.97 - 0.085 * i)
        a1.plot([0.012, 0.035], [y / (top * 1.08)] * 2, color=c, linewidth=2.2, linestyle=ls, transform=a1.transAxes, zorder=4)
        a1.text(0.042, y / (top * 1.08), f"{lab}: {v:,.0f} at the worst step", transform=a1.transAxes, fontsize=10, color=INK, va="center")
    a1.set_ylim(0, top * 1.08)
    for ax in (a0, a1):
        ax.yaxis.grid(True, color=GRID, linewidth=0.8, zorder=0)
        ax.tick_params(axis="y", labelsize=9, colors=INK2, length=0)
        ax.tick_params(axis="x", labelsize=9.5, colors=INK, length=0)
        for s_ in ("top", "right", "left"):
            ax.spines[s_].set_visible(False)
        ax.spines["bottom"].set_color(INK2)
    a1.xaxis.set_major_locator(mdates.MinuteLocator(byminute=(0, 30)))
    a1.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    fig.suptitle(data["title"], fontsize=14, color=INK, x=0.012, ha="left", fontweight="bold", y=0.985)
    fig.text(0.012, 0.012, data["caveat"], fontsize=8.5, color=INK2, ha="left", va="bottom", linespacing=1.3)
    fig.subplots_adjust(left=0.05, right=0.985, top=0.885, bottom=0.17, hspace=0.28)
    fig.savefig(out, dpi=dpi, facecolor="white")
    plt.close(fig)


# (scenario, bar label, line label, cut): cut = needs the smart valves that were cut from the budget (docs/budget-cuts.md)
LABELS = (("none", "None", "No measures", False), ("passive", "Passive\nroofs", "Passive roofs", False),
          ("passive_street", "Passive\n+ street", "Passive roofs + {n} street measures (after the cuts)", False),
          ("smart", "Smart\nroofs", "Smart roofs", True),
          ("smart_street", "Smart\n+ street", "Smart roofs + {n} street measures (before the cuts)", True))
CUT = "#9ec5f4"  # lighter step of the same hue: scenarios that need the cut smart valves
CUT_NOTE = ("\"+ street\" = plus the street measures. Dark blue: the solution after the budget cuts (passive roofs, street measures). "
            "Light blue: with smart valves, cut from the budget.")


def _colors(sc):
    return [BASE] + [CUT if s_.get("cut") else HUE for s_ in sc[1:]]


def from_store(store: str, areas: list[str], storm: str, names: dict | None = None, start: str = "wet") -> list[str]:
    """Draw the figures from the files of `python -m live_triage.precompute`: the impact figure (one row per area)
    and one timeline per area. Returns the paths written (next to the stored replays of the first area)."""
    from pathlib import Path
    store, names, rows, out = Path(store), names or {}, [], []
    for a in areas:
        imp = json.load(open(store / a / f"impact_{storm}.json"))
        rep = {k: json.load(open(store / a / f"replay_{k}_{start}_{storm}.json")) for k, _, _, _ in LABELS}
        n_st = len(imp["street_measures"])
        kinds = {}
        for x in imp["street_measures"]:
            kinds[x["type"].replace("_", " ")] = kinds.get(x["type"].replace("_", " "), 0) + 1
        n_roofs = sum(rep["smart"]["steps"][0]["roofs"]["valves"].values())
        placeholder = " The smart-valve rule is a placeholder." if rep["smart"].get("release_model_is_placeholder") else ""
        short, _, extra = names.get(a, a).partition("|")  # "Name|extra note for the row"
        name = f"{short} ({imp['buildings_in_area']:,} buildings)"
        caveat = (f"Replay of recorded rain in 5-minute steps (City of Toronto rain gauges, {rep['none']['rain_total_mm']:.1f} mm at the area), not live data. "
                  "Forecast = recorded rain of the next hour (a perfect forecast).\n"
                  "Model estimates, not observations: static flood engine and sewer tracing without hydraulics.{pct}\n"
                  f"Roofs: blue-green stores (83 mm) on all {n_roofs:,} roofs of the area, whatever their size (an upper bound: the roof shape is not known); start state from the recorded rain of the days before.{placeholder} " + "{cutnote}\n"
                  f"Street measures: {', '.join(f'{v} x {k}' for k, v in kinds.items())}, chosen by the engine; the water relief sewers carry away is not counted as held back.")
        sc = [{"label": lab.format(n=n_st), "cut": cut, **{k: imp["scenarios"][start][key][k] for k in ("critical_high", "people_displaced", "exposed_peak", "held_m3")}} for key, lab, _, cut in LABELS]
        rows.append({"name": short, "note": " · ".join(x for x in (extra, f"{imp['buildings_in_area']:,} buildings", f"{rep['none']['rain_total_mm']:.1f} mm of rain", f"{n_roofs:,} roofs with a store") if x),
                     "full": name, "placeholder": placeholder, "scenarios": sc, "caveat": caveat})
        tl = {"title": f"{storm}: storm replayed in 5-minute steps for {name}", "caveat": caveat.format(pct="", cutnote="Smart valves were cut from the budget."),
              "t": [x["t"] for x in rep["none"]["steps"]], "rain_mm": [x["rain_mm"] for x in rep["none"]["steps"]],
              "series": [{"label": lab.format(n=n_st), "at_risk_now": [x["at_risk_now"] for x in rep[key]["steps"]], "color": col, "linestyle": ls}
                         for (key, _, lab, _), (col, ls) in zip([LABELS[i] for i in (0, 1, 2, 4)], ((BASE, "-"), (CUT, "-"), (HUE, "-"), ("#0b3a75", (0, (4, 2)))))]}
        out.append(str(store / a / f"timeline_{storm}.png"))
        draw_timeline(tl, out[-1])
    pct = " Percentages: change against no measures."
    if len(rows) == 1:
        d = {"title": f"{storm}: storm replayed for {rows[0]['full']}", "caveat": rows[0]["caveat"].format(pct=pct, cutnote="") + "\n" + CUT_NOTE, "scenarios": rows[0]["scenarios"]}
        out.append(str(store / areas[0] / f"impact_{storm}.png"))
        draw(d, out[-1])
    else:
        d = {"title": f"{storm}: storm replayed for {len(rows)} drainage areas, five scenarios of measures",
             "caveat": ("Replay of recorded rain in 5-minute steps (City of Toronto rain gauges), not live data. Forecast = recorded rain of the next hour (a perfect forecast).\n"
                        "Model estimates, not observations: static flood engine and sewer tracing without hydraulics." + pct + "\n"
                        "Roofs: blue-green stores (83 mm) on every roof of the area, whatever its size (an upper bound: the roof shape is not known); start state from the recorded rain of the days before." + rows[0]["placeholder"] + "\n"
                        "Street measures: 10 per area, chosen by the engine (mostly relief sewers); the water relief sewers carry away is not counted as held back.\n" + CUT_NOTE),
             "areas": rows}
        out.append(str(store / f"impact_{storm}_{'_'.join(areas)}.png"))
        draw_areas(d, out[-1])
    return out


ROOF_PANELS = (("exposed_peak", "Buildings exposed to sewer backup", "sewer tracing, worst hour, weighted"),
               ("critical_high", "Buildings in tier Critical or High", "flood engine, worst step"))
DARK = "#0b3a75"


def draw_roofs(data: dict, out: str, dpi: int = 200):
    """Effect against the number of roofs with a new store, roofs chosen by their contribution to the overloaded
    sewers. One column per area, one row per measure. data: {"title", "caveat", "areas": [{"name", "note",
    "eligible", "n_share", "top", "points": [{"roofs", "scenario", ...}]}]} (the file of live_triage.roof_study)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    areas = data["areas"]
    fig, axes = plt.subplots(len(ROOF_PANELS), len(areas), figsize=(13.3, 8.4), squeeze=False)
    fig.subplots_adjust(left=0.045, right=0.985, top=0.775, bottom=0.185, wspace=0.14, hspace=0.44)
    for c, ar in enumerate(areas):
        for r, (key, title, sub) in enumerate(ROOF_PANELS):
            ax = axes[r][c]
            top = max(float(x[key]) for x in ar["points"])
            for scen, col, lab in (("passive", HUE, "Passive roofs"), ("passive_street", DARK, "Passive roofs + 10 street measures")):
                pts = sorted((x["roofs"], float(x[key])) for x in ar["points"] if x["scenario"] == scen)
                xs, ys = [a for a, _ in pts], [b for _, b in pts]
                ax.plot(xs, ys, color=col, linewidth=2.2, marker="o", markersize=4.5, zorder=3, label=lab)
                if scen == "passive":
                    for n, name in ((ar["top"], f"top {ar['top']}"), (ar["n_share"], "80 % of the roof contribution")):
                        y = dict(pts)[n]
                        ax.plot([n, n], [0, y], color=INK2, linewidth=0.9, linestyle=(0, (2, 2)), zorder=2)
                        full = ys[0] - ys[-1]
                        part = f"{(ys[0] - y) / full * 100:.0f} % of the effect of all roofs" if full > 0 else ""
                        if r == 0:  # the curve falls steeply at the left: the two notes go to the free upper right
                            ax.text(0.99, 0.90 if name.startswith("top") else 0.72,
                                    f"{name}, {n:,} roofs:\n{y:,.0f} ({part})", transform=ax.transAxes, fontsize=8.5, color=INK, ha="right", va="center", linespacing=1.15)
                            ax.text(n + ar["eligible"] * 0.008, top * 0.035, f"{n:,}", fontsize=8, color=INK2, va="bottom")
                        else:
                            ax.text(n + ar["eligible"] * 0.012, top * 0.48 if name.startswith("top") else top * 0.18,
                                    f"{n:,} roofs: {y:,.0f}", fontsize=8.5, color=INK, va="center")
                    ax.text(xs[0], ys[0] + top * 0.03, f"{ys[0]:,.0f}", fontsize=9, color=INK, ha="left", va="bottom")
                    ax.text(xs[-1], ys[-1] + top * 0.03, f"{ys[-1]:,.0f}", fontsize=9, color=INK, ha="right", va="bottom")
            ax.set_ylim(0, top * 1.15)
            ax.set_xlim(-ar["eligible"] * 0.02, ar["eligible"] * 1.03)
            ax.set_title(title, fontsize=11, color=INK, loc="left", pad=16, fontweight="bold")
            ax.text(0, 1.015, sub, transform=ax.transAxes, fontsize=8, color=INK2, va="bottom")
            ax.set_xlabel(f"roofs with a new 83 mm store, chosen by contribution (of {ar['eligible']:,} roofs in the area)" if r == len(ROOF_PANELS) - 1 else "", fontsize=9, color=INK2)
            ax.yaxis.grid(True, color=GRID, linewidth=0.8, zorder=0)
            ax.tick_params(axis="y", labelsize=8.5, colors=INK2, length=0)
            ax.tick_params(axis="x", labelsize=9, colors=INK, length=0)
            for s_ in ("top", "right", "left"):
                ax.spines[s_].set_visible(False)
            ax.spines["bottom"].set_color(INK2)
        x0 = axes[0][c].get_position().x0
        fig.text(x0, 0.875, ar["name"], fontsize=12.5, color=INK, ha="left", va="bottom", fontweight="bold")
        fig.text(x0, 0.855, ar["note"], fontsize=9, color=INK2, ha="left", va="bottom")
    h, l = axes[0][0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper left", bbox_to_anchor=(0.035, 0.955), ncol=2, frameon=False, fontsize=10, labelcolor=INK, handlelength=2.2)
    fig.suptitle(data["title"], fontsize=14, color=INK, x=0.012, ha="left", fontweight="bold", y=0.985)
    fig.text(0.012, 0.012, data["caveat"], fontsize=8.5, color=INK2, ha="left", va="bottom", linespacing=1.3)
    fig.savefig(out, dpi=dpi, facecolor="white")
    plt.close(fig)


def roofs_from_store(store: str, areas: list[str], storm: str, names: dict | None = None) -> str:
    """Draw the roof-count figure from the files of `python -m live_triage.roof_study`."""
    from pathlib import Path
    store, names, rows = Path(store), names or {}, []
    for a in areas:
        d = json.load(open(store / a / f"roof_selection_{storm}.json"))
        cs = d["cum_share_of_roof_contribution"]
        short, _, extra = names.get(a, a).partition("|")
        rows.append({"name": short, "eligible": d["roofs_in_area"], "n_share": d["roofs_for_80_percent"], "top": d["top"], "points": d["points"],
                     "note": " · ".join(x for x in (extra, f"top {d['top']} roofs carry {cs[d['top'] - 1] * 100:.0f} %, "
                                                                 f"{d['roofs_for_80_percent']:,} roofs carry 80 % of the roof contribution") if x)})
    n_st = len(json.load(open(store / areas[0] / f"roof_selection_{storm}.json"))["ranked_on_storms"])
    out = str(store / f"roofs_{storm}_{'_'.join(areas)}.png")
    draw_roofs({"title": f"{storm}: effect of passive roofs against the number of roofs, roofs chosen by contribution", "areas": rows,
                "caveat": ("Replay of recorded rain in 5-minute steps (City of Toronto rain gauges), not live data. Model estimates, not observations: static flood engine and sewer tracing without hydraulics.\n"
                           f"Roofs ranked by their contribution to the exposed buildings of the area (sewer tracing), mean of {n_st} past storms without the replayed one. The limits \"top 50\" and \"80 %\" are proposals.\n"
                           "Each chosen roof gets a passive blue-green store of 83 mm, whatever its size; whether a roof can carry it is not known (roof shape and load reserve). Start state from the recorded rain of the days before.\n"
                           "Street measures: the same 10 per area in every point (mostly relief sewers), chosen by the engine.")}, out)
    return out


if __name__ == "__main__":
    if sys.argv[1] == "--roofs":  # python figure.py --roofs data/live_triage 2024-07-16 da036[=Name] [da272[=Name] ...]
        pairs = [x.split("=", 1) + [x] for x in sys.argv[4:]]
        print(roofs_from_store(sys.argv[2], [p[0] for p in pairs], sys.argv[3], {p[0]: p[1] for p in pairs if "=" in p[2]}))
    elif sys.argv[1] == "--store":  # python figure.py --store data/live_triage 2024-07-16 da036[=Name] [da272[=Name] ...]
        pairs = [x.split("=", 1) + [x] for x in sys.argv[4:]]
        print("\n".join(from_store(sys.argv[2], [p[0] for p in pairs], sys.argv[3], {p[0]: p[1] for p in pairs if "=" in p[2]})))
    else:
        d = json.load(open(sys.argv[1]))
        (draw_areas if "areas" in d else draw_timeline if "series" in d else draw)(d, sys.argv[2])
