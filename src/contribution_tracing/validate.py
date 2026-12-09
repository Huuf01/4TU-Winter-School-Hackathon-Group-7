"""Contribution tracing, check against 311: do the units with many buildings on overloaded pipes report more sewer backups?

No training: the pipe model is run for each of the 14 storms of the city-wide screen and compared, per unit (FSA x ward),
with "hit" (at least 3 extra reports). Baselines: rain only (trained, storm held out, from the screen), buildings only,
and wettest 60 min x buildings (no training). Usage: python validate.py <net_out> <screen_out>
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics import roc_auc_score

sys.path.insert(0, str(Path(__file__).parent))
import trace as T


def auc(y, s):
    y = np.asarray(y)
    return float(roc_auc_score(y, s)) if 0 < y.sum() < len(y) else np.nan


def main(net_out: Path, screen: Path):
    net = T.Net(net_out)
    surf = T.Surf(net_out) if (net_out / "surface.npz").exists() else None
    S = pd.read_csv(screen / "samples.csv")
    oof = pd.read_csv(screen / "test_a_oof.csv")[["storm", "unit", "m1", "rain_only"]]
    S = S.merge(oof, on=["storm", "unit"], how="left")
    atoms = pd.read_csv(screen / "atoms_stats.csv", dtype={"w44": str, "w25": str}).set_index("atom")
    unit = {"A": (atoms.fsa + "_A" + atoms.w44).reindex(net.batom).to_numpy(), "B": (atoms.fsa + "_B" + atoms.w25).reindex(net.batom).to_numpy()}
    rows = []
    for st, g in S.groupby("storm"):
        p, pk = T.rain_replay(screen, st, net.px, net.py)
        r = T.run(net, p, pk)
        u = unit[g.per.iloc[0]]
        bsf = T.run_surface(net, surf, p, T.rain_replay(screen, st, surf.dep_x, surf.dep_y)[0], r["sev"])["b_fill"] if surf is not None else np.zeros(len(u))
        t = pd.DataFrame({"unit": u, "surface_exposed": bsf, "exposed": r["b_sev"], "on_overloaded": (r["b_sev"] > 0).astype(float), "ratio": np.nan_to_num(r["ratio"][net.bpipe]) * net.bhas}).groupby("unit").agg(
            surface_exposed=("surface_exposed", "sum"), exposed=("exposed", "sum"), on_overloaded=("on_overloaded", "sum"), exposed_share=("exposed", "mean"), ratio_mean=("ratio", "mean"))
        rows.append(g.merge(t, left_on="unit", right_index=True, how="left").fillna({"surface_exposed": 0, "exposed": 0, "on_overloaded": 0, "exposed_share": 0, "ratio_mean": 0}))
    S = pd.concat(rows, ignore_index=True)
    S["size_only"] = S.n_bld
    S["rain_x_size"] = S.pk60_mm * S.n_bld
    S["pk60"] = S.pk60_mm
    S["pipes_plus_surface"] = S.exposed + S.surface_exposed
    cols = ["exposed", "surface_exposed", "pipes_plus_surface", "on_overloaded", "exposed_share", "ratio_mean", "m1", "rain_only", "rain_x_size", "pk60", "size_only"]
    res = []
    for c in cols:
        per = S.groupby("storm").apply(lambda g: pd.Series({"auc": auc(g.hit, g[c]), "rho": spearmanr(g.excess, g[c]).statistic}), include_groups=False)
        res.append({"score": c, "AUC_all_pairs": round(auc(S.hit, S[c]), 3), "AUC_mean_per_storm": round(per.auc.mean(), 3), "AUC_min_per_storm": round(per.auc.min(), 3),
                    "Spearman_mean_per_storm": round(per.rho.mean(), 3)})
    R = pd.DataFrame(res).set_index("score")
    print(f"n = {len(S)}, hits = {int(S.hit.sum())}\n{R.to_string()}", flush=True)
    per = S.groupby("storm").apply(lambda g: pd.Series({"hits": g.hit.sum(), "AUC_exposed": auc(g.hit, g.exposed), "AUC_rain_only": auc(g.hit, g.rain_only), "AUC_rain_x_size": auc(g.hit, g.rain_x_size),
                                                        "AUC_size": auc(g.hit, g.size_only), "exposed_sum": g.exposed.sum(), "extra_reports": g.y.sum()}), include_groups=False).round(2)
    print(per.to_string(), flush=True)
    print("storm totals: Spearman exposed_sum vs extra_reports", round(float(spearmanr(per.exposed_sum, per.extra_reports).statistic), 2), flush=True)
    # within-storm, size taken out: exposed share vs extra reports per building
    S["rate"] = S.excess / S.n_bld
    rho = S.groupby("storm").apply(lambda g: spearmanr(g.rate, g.exposed_share).statistic, include_groups=False)
    rho_r = S.groupby("storm").apply(lambda g: spearmanr(g.rate, g.pk60).statistic, include_groups=False)
    print("per building (size taken out), mean Spearman per storm: exposed share", round(float(rho.mean()), 3), "| wettest 60 min", round(float(rho_r.mean()), 3), flush=True)
    json.dump({"n": len(S), "hits": int(S.hit.sum()), "scores": R.reset_index().to_dict(orient="records"), "per_storm": per.reset_index().to_dict(orient="records"),
               "spearman_storm_totals": float(spearmanr(per.exposed_sum, per.extra_reports).statistic),
               "per_building_spearman": {"exposed_share": float(rho.mean()), "pk60": float(rho_r.mean())}}, open(net_out / "validation_311.json", "w"), indent=1)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
