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


def _day(iso: str) -> str:
    import datetime
    d = datetime.date.fromisoformat(iso)
    return f"{d.day} {d:%B %Y}"


RAMP = ("#eef5fe", "#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e")  # one hue, light to dark: water level


def draw_sensors(d: dict, out: str, name: str | None = None, dpi: int = 200):
    """The synthetic sensor readings of one area (the file of live_triage.sensors): rain, one row per sensor coloured
    by water level, and the buildings on sewers over capacity in the model."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib.colors import LinearSegmentedColormap
    steps, sens = d["steps"], d["sensors"]
    t = [x["t"][11:] for x in steps]
    idx = {v: i for i, v in enumerate(x["t"] for x in steps)}
    order = sorted(range(len(sens)), key=lambda i: (sens[i]["alert_at"] or "9", sens[i]["id"]))
    z = np.array([[np.nan if x["readings"][sens[i]["id"]] is None else x["readings"][sens[i]["id"]] for x in steps] for i in order])
    off = [i for i, x in enumerate(steps) if not x["internet"]]
    fig, (a0, a1, a2) = plt.subplots(3, 1, figsize=(13.3, 8.2), sharex=True, gridspec_kw={"height_ratios": [1.0, 3.2, 1.5]})
    a0.bar(range(len(t)), [x["rain_mm"] for x in steps], width=0.85, color=BASE, zorder=3)
    a0.set_title("Rain at the area (mm per 5 minutes), recorded", fontsize=10.5, color=INK, loc="left", fontweight="bold")
    cmap = LinearSegmentedColormap.from_list("level", RAMP)
    cmap.set_bad("#ffffff")
    im = a1.imshow(np.ma.masked_invalid(z), aspect="auto", cmap=cmap, vmin=0.0, vmax=1.0, interpolation="nearest", zorder=2)
    for r in range(1, len(order)):  # a gap between the rows
        a1.axhline(r - 0.5, color="white", linewidth=2.0, zorder=3)
    for r, i in enumerate(order):
        s_ = sens[i]
        if s_["alert_at"]:
            a1.scatter(idx[s_["alert_at"]], r, marker="D", s=46, color=INK, edgecolor="white", linewidth=1.0, zorder=5)
    a1.set_yticks(range(len(order)))
    a1.set_yticklabels([f"{sens[i]['id']} · {sens[i]['diameter_mm']} mm pipe · {sens[i]['buildings_downstream']} buildings" for i in order], fontsize=8.5, color=INK)
    a1.set_title(f"Synthetic water level at {len(sens)} sensors (share of the pipe diameter), one row per sensor", fontsize=10.5, color=INK, loc="left", fontweight="bold")
    from matplotlib.patches import Patch
    h = [a1.scatter([], [], marker="D", s=46, color=INK, edgecolor="white"), Patch(facecolor="white", edgecolor=INK2, linewidth=0.8)]
    a1.legend(h, ["sensor alert (level 0.7 of the diameter or more, twice in a row)", "reading lost"], loc="lower left", bbox_to_anchor=(0.0, -0.165),
              ncol=2, frameon=False, fontsize=9, labelcolor=INK, handletextpad=0.5, columnspacing=2.0)
    cax = a1.inset_axes([0.845, 1.025, 0.15, 0.035])
    cb = fig.colorbar(im, cax=cax, orientation="horizontal", ticks=[0, 0.5, 1.0])
    cb.ax.xaxis.set_ticks_position("top")
    cb.ax.set_xticklabels(["empty", "half", "full"], fontsize=8.5, color=INK2)
    cb.outline.set_visible(False)
    cb.ax.tick_params(length=0, pad=1)
    a2.plot(range(len(t)), [x["buildings_on_sewers_over_capacity"] for x in steps], color=INK, linewidth=2.0, zorder=3)
    a2.set_title("Model: buildings of the area on a sewer over capacity", fontsize=10.5, color=INK, loc="left", fontweight="bold")
    y = [x["buildings_on_sewers_over_capacity"] for x in steps]
    al = sorted({idx[s_["alert_at"]] for s_ in sens if s_["alert_at"]})
    a2.scatter(al, [y[k] for k in al], marker="D", s=46, color=INK, edgecolor="white", linewidth=1.0, zorder=5)
    pk = int(np.argmax(y))
    a2.set_ylim(0, max(y) * 1.22)
    if al:
        a2.annotate(f"first sensor alert {t[al[0]]}: {y[al[0]]:,} buildings", (al[0], y[al[0]]), xytext=(0, 14), textcoords="offset points",
                    fontsize=9, color=INK, ha="left", va="bottom", arrowprops={"arrowstyle": "-", "color": INK2, "linewidth": 0.8})
        a2.annotate(f"last sensor alert {t[al[-1]]}: {y[al[-1]]:,}", (al[-1], y[al[-1]]), xytext=(-8, 16), textcoords="offset points",
                    fontsize=9, color=INK, ha="right", va="bottom", arrowprops={"arrowstyle": "-", "color": INK2, "linewidth": 0.8})
    a2.annotate(f"peak {t[pk]}: {y[pk]:,}", (pk, y[pk]), xytext=(8, 2), textcoords="offset points", fontsize=9, color=INK, ha="left", va="bottom")
    if off:
        for ax in (a0, a2):
            ax.axvspan(off[0] - 0.5, off[-1] + 0.5, color="#efefef", zorder=1, linewidth=0)
        for x in (off[0] - 0.5, off[-1] + 0.5):
            a1.axvline(x, color=INK, linewidth=1.2, linestyle=(0, (3, 2)), zorder=6)
        a0.text((off[0] + off[-1]) / 2, a0.get_ylim()[1] * 0.97, "internet down (demo):\nreadings still reach the local gateway by radio",
                fontsize=8.5, color=INK, ha="center", va="top", linespacing=1.2)
    for ax in (a0, a2):
        ax.yaxis.grid(True, color=GRID, linewidth=0.8, zorder=0)
        ax.tick_params(axis="y", labelsize=8.5, colors=INK2, length=0)
    for ax in (a0, a1, a2):
        ax.tick_params(axis="x", labelsize=9.5, colors=INK, length=0)
        for s_ in ("top", "right", "left"):
            ax.spines[s_].set_visible(False)
        ax.spines["bottom"].set_color(INK2)
    a1.tick_params(axis="y", length=0)
    a1.spines["bottom"].set_visible(False)
    ticks = [i for i, v in enumerate(t) if v[3:] in ("00", "30")]
    a2.set_xticks(ticks)
    a2.set_xticklabels([t[i] for i in ticks])
    a2.set_xlim(-0.6, len(t) - 0.4)
    fig.suptitle(f"SYNTHETIC sewer sensor readings for {name or d['area']}, storm of {_day(d['storm'])} replayed",
                 fontsize=14, color=INK, x=0.012, ha="left", fontweight="bold", y=0.985)
    fig.text(0.012, 0.935, "Synthetic, generated from the team's own model. Not measurements.", fontsize=10.5, color=INK2, ha="left", va="bottom")
    fig.text(0.012, 0.012, "Synthetic, generated from the team's own model: not measurements, and they cannot validate the model. Replay of recorded rain, not live data.\n"
             "Sensor sites: the pipes of the area most often over capacity in 13 past storms (sewer tracing), each with 50 or more buildings of the area on it and downstream (row label). No measures in place.\n"
             "Noise (2 % of the diameter), lost readings (3 %), alert rule and the internet outage are proposals for the demo, without a source.\n"
             "The tracing has no travel time, and levels and buildings come from the same rain: this is not a measured or modelled warning time. Rows ordered by alert time.",
             fontsize=8.5, color=INK2, ha="left", va="bottom", linespacing=1.3)
    fig.subplots_adjust(left=0.175, right=0.985, top=0.875, bottom=0.145, hspace=0.5)
    fig.savefig(out, dpi=dpi, facecolor="white")
    plt.close(fig)


def draw_lead(files: dict, out: str, dpi: int = 200):
    """Minutes of warning in the lead-time study (sensors_lead_<storm>.json of live_triage.sensors), one panel per
    area: the rain trigger against the buildings at risk, and the sewer sensors against the pipes they guard."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, len(files), figsize=(13.3, 5.6), sharex=True)
    for ax, (name, d) in zip(axes, files.items()):
        rt, sens = d["rain_trigger"], [s for s in d["sensors"] if s.get("guards")]
        rows = [("Rain trigger → first building at risk", [rt["first_building_at_risk"]["minutes_after_trigger"]], HUE),
                ("Rain trigger → 10 % of the peak", [rt["ten_percent_of_peak"]["minutes_after_trigger"]], HUE),
                ("Rain trigger → half of the peak", [rt["half_of_peak"]["minutes_after_trigger"]], HUE),
                ("Rain trigger → peak", [rt["peak"]["minutes_after_trigger"]], HUE),
                ("Sewer sensor → guarded pipe over capacity\n(8 synthetic sensors, alert at the first reading)",
                 [s["guards"]["lead_min_first_reading_to_over_capacity"] for s in sens if s["guards"]["lead_min_first_reading_to_over_capacity"] is not None], INK),
                ("Travel time sensor → guarded pipe\n(full-pipe velocity)", [s["guards"]["travel_min"] for s in sens], BASE)]
        for r, (label, vals, col) in enumerate(rows):
            y = len(rows) - 1 - r
            if len(vals) == 1:
                ax.barh(y, vals[0], height=0.5, color=col, zorder=3)
                ax.text(max(vals[0], 0) + 3, y, f"{vals[0]:+d} min" if vals[0] else "0 min", fontsize=10, color=INK, va="center", ha="left")
            else:
                ax.scatter(vals, [y] * len(vals), s=70, color=col, alpha=0.55, edgecolor="white", linewidth=0.8, zorder=3)
                ax.text(max(vals) + 5, y, f"{min(vals):g} to {max(vals):g} min", fontsize=10, color=INK, va="center", ha="left")
        ax.set_yticks(range(len(rows)))
        ax.set_yticklabels([r_[0] for r_ in reversed(rows)], fontsize=9.5, color=INK)
        ax.axvline(0, color=INK2, linewidth=0.9, zorder=2)
        ax.set_xlim(-12, 195)
        ax.set_title(f"{name}\n", fontsize=11.5, color=INK, loc="left", fontweight="bold")
        ax.text(0.0, 1.02, f"rain trigger at {rt['trigger_at'][11:]} · peak at {rt['peak']['at'][11:]} with {rt['peak_buildings_at_risk']:,} buildings at risk",
                transform=ax.transAxes, fontsize=9.5, color=INK2, ha="left", va="bottom")
        ax.set_xlabel("minutes after the trigger or alert", fontsize=9.5, color=INK2)
        ax.xaxis.grid(True, color=GRID, linewidth=0.8, zorder=0)
        ax.tick_params(axis="both", length=0, labelsize=9.5, colors=INK)
        for s_ in ("top", "right", "left"):
            ax.spines[s_].set_visible(False)
        ax.spines["bottom"].set_color(INK2)
    for ax in axes[1:]:
        ax.tick_params(axis="y", labelleft=False)
    d0 = next(iter(files.values()))
    fig.suptitle(f"Minutes of warning in the replay of the storm of {_day(d0['storm'])}: a rain trigger and synthetic sewer sensors",
                 fontsize=14, color=INK, x=0.012, ha="left", fontweight="bold", y=0.985)
    fig.text(0.012, 0.012, "Model estimates from a replay of recorded rain, not live data. Sensor readings are SYNTHETIC, generated from the team's own model; not measurements.\n"
             "Rain trigger: 10 mm within 15 minutes at the area (a proposal). The storm came in three bursts: the first fires the trigger, the third brings the peak.\n"
             "The surface model has no flow time: water stands where it falls at once, so the first buildings are at risk as the trigger fires.\n"
             "Sewer travel time: velocity of the full pipe (Manning), pure delay, no backwater. Sensors sit upstream of pipes that were often over capacity in 13 past storms.",
             fontsize=8.5, color=INK2, ha="left", va="bottom", linespacing=1.3)
    fig.subplots_adjust(left=0.265, right=0.985, top=0.84, bottom=0.27, wspace=0.06)
    fig.savefig(out, dpi=dpi, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    if sys.argv[1] == "--lead":  # python figure.py --lead data/live_triage 2024-07-16 da036[=Name] da272[=Name]
        pairs = [x.partition("=") for x in sys.argv[4:]]
        o = f"{sys.argv[2]}/lead_{sys.argv[3]}_{'_'.join(p[0] for p in pairs)}.png"
        draw_lead({p[2] or p[0]: json.load(open(f"{sys.argv[2]}/{p[0]}/sensors_lead_{sys.argv[3]}.json")) for p in pairs}, o)
        print(o)
    elif sys.argv[1] == "--sensors":  # python figure.py --sensors data/live_triage 2024-07-16 da036[=Name] ...
        for x in sys.argv[4:]:
            a_, _, nm = x.partition("=")
            draw_sensors(json.load(open(f"{sys.argv[2]}/{a_}/sensors_{sys.argv[3]}.json")), f"{sys.argv[2]}/{a_}/sensors_{sys.argv[3]}.png", nm or None)
            print(f"{sys.argv[2]}/{a_}/sensors_{sys.argv[3]}.png")
    elif sys.argv[1] == "--roofs":  # python figure.py --roofs data/live_triage 2024-07-16 da036[=Name] [da272[=Name] ...]
        pairs = [x.split("=", 1) + [x] for x in sys.argv[4:]]
        print(roofs_from_store(sys.argv[2], [p[0] for p in pairs], sys.argv[3], {p[0]: p[1] for p in pairs if "=" in p[2]}))
    elif sys.argv[1] == "--store":  # python figure.py --store data/live_triage 2024-07-16 da036[=Name] [da272[=Name] ...]
        pairs = [x.split("=", 1) + [x] for x in sys.argv[4:]]
        print("\n".join(from_store(sys.argv[2], [p[0] for p in pairs], sys.argv[3], {p[0]: p[1] for p in pairs if "=" in p[2]})))
    else:
        d = json.load(open(sys.argv[1]))
        (draw_areas if "areas" in d else draw_timeline if "series" in d else draw)(d, sys.argv[2])
