"""Equal-budget mass versus range search and full reference rechecks."""

import time, json
import numpy as np
import pandas as pd
from pymoo.algorithms.moo.nsga2 import NSGA2
from pymoo.core.problem import Problem
from pymoo.optimize import minimize
from pymoo.indicators.hv import HV
from scipy.stats import qmc, spearmanr
from .geometry import KEYS, ROOT, SPEEDS
from .models import Predictor, BOUNDS_ARRAY
from .data import DATA, run, group

OUT = ROOT / "study"
BUDGET = 10000
SEEDS = [11, 23, 37, 47, 59]
REF = np.array([1.0, 1.0])


def frontier(df):
    ordered = df.sort_values(["mass", "range_km"], ascending=[True, False])
    return ordered[ordered.range_km > ordered.range_km.cummax().shift(fill_value=-np.inf)]


def volume(df):
    if df.empty:
        return 0.0
    # Common reference (8 kg, zero km), with 200 km as the range scale.
    return float(HV(ref_point=REF)(np.column_stack([df.mass / 8, 1 - df.range_km / 200])))


class Study(Problem):
    def __init__(self, model):
        super().__init__(
            n_var=len(KEYS), n_obj=2, n_ieq_constr=7, xl=BOUNDS_ARRAY[0], xu=BOUNDS_ARRAY[1]
        )
        self.model = model
        self.history = []

    def _evaluate(self, x, out, *args, **kwargs):
        ds = [dict(zip(KEYS, row.tolist())) for row in x]
        pred = self.model.batch(ds, [18] * len(ds))
        constraints = []
        for d, r in zip(ds, pred):
            # Apply the same uncertainty buffer to both searches.
            q = self.model.b["radii"]
            g = [
                r["span"] - 3,
                0.05 + q["sm"] - r["sm"],
                r["sm"] + q["sm"] - 0.20,
                q["cn_b"] - r["cn_b"],
                abs(r["elevator"]) + q["elevator"] - 12,
                (q["power"] - r["margins"]["power"]) / 100,
                float(r["outside"] or r["suspect_flow"] or r["no_trim"]),
            ]
            constraints.append(g)
            self.history.append(
                dict(
                    **d,
                    **{
                        k: r[k]
                        for k in [
                            "mass",
                            "range_km",
                            "span",
                            "ld",
                            "power",
                            "sm",
                            "cn_b",
                            "elevator",
                            "distance",
                            "outside",
                            "feasible",
                            "reason",
                        ]
                    },
                    supported_feasible=max(g) <= 0,
                    **{"g" + str(i): v for i, v in enumerate(g)},
                )
            )
        out["F"] = np.array([[r["mass"], -r["range_km"]] for r in pred])
        out["G"] = np.array(constraints)


def choose(df, n=20):
    pool = df.copy()
    pool["group"] = [group(d) for d in df[KEYS].to_dict("records")]
    pool = pool.sort_values("range_km", ascending=False).drop_duplicates("group")
    front = frontier(pool)
    coords = pool[["mass", "range_km"]].to_numpy()
    scale = np.maximum(np.ptp(front[["mass", "range_km"]].to_numpy(), axis=0), 1e-8)
    z = (coords - coords.min(0)) / scale
    inds = pool.index.get_indexer(front.index)
    ideal = np.array([z[inds, 0].min(), z[inds, 1].max()])
    knee = inds[np.linalg.norm(z[inds] - ideal, axis=1).argmin()]
    ids = list(dict.fromkeys([inds[0], inds[-1], knee]))
    # In case fewer than 20 points survive, peel additional Pareto layers.
    while len(inds) < n:
        remaining = pool.drop(pool.index[inds])
        if remaining.empty:
            raise ValueError("Fewer than 20 distinct candidates")
        inds = np.r_[inds, pool.index.get_indexer(frontier(remaining).index)]
    while len(ids) < n:
        dist = np.linalg.norm(z[inds, None, :] - z[ids][None, :, :], axis=-1).min(axis=1)
        ids.append(inds[dist.argmax()])
    return pool.iloc[ids].sort_values("mass")


def search():
    model = Predictor()
    summary = []
    chosen = []
    for algorithm in ("lhs", "nsga2"):
        all_runs = []
        for seed in SEEDS:
            tic = time.perf_counter()
            study = Study(model)
            if algorithm == "lhs":
                x = qmc.scale(
                    qmc.LatinHypercube(len(KEYS), seed=seed).random(BUDGET), *BOUNDS_ARRAY
                )
                for chunk in np.array_split(x, 20):
                    study.evaluate(chunk)
            else:
                minimize(
                    study, NSGA2(pop_size=100), ("n_gen", BUDGET // 100), seed=seed, verbose=False
                )
            elapsed = time.perf_counter() - tic
            assert len(study.history) == BUDGET
            data = pd.DataFrame(study.history).assign(method=algorithm, seed=seed)
            pool = data[data.supported_feasible]
            front = frontier(pool)
            summary.append(
                dict(
                    method=algorithm,
                    seed=seed,
                    seconds=elapsed,
                    hypervolume=volume(front),
                    budget=len(data),
                    outside=int(data.outside.sum()),
                    accepted=len(pool),
                    front=len(front),
                )
            )
            all_runs.append(pool)
            data.to_parquet(OUT / f"{algorithm}-{seed}.parquet", index=False)
            print(summary[-1], flush=True)
        pool = pd.concat(all_runs, ignore_index=True)
        frontier(pool).to_csv(OUT / (algorithm + "-front.csv"), index=False)
        short = choose(pool)
        short["id"] = [algorithm + str(i).zfill(2) for i in range(20)]
        chosen.append(short)
    pd.DataFrame(summary).to_csv(OUT / "search.csv", index=False)
    pd.concat(chosen).to_csv(OUT / "shortlist.csv", index=False)


def verify():
    chosen = pd.read_csv(OUT / "shortlist.csv", float_precision="round_trip")
    tasks = [
        dict(id=row["id"], design={k: row[k] for k in KEYS}, retain=True)
        for row in chosen.to_dict("records")
    ]
    start = time.perf_counter()
    run(tasks, "verification", 4)
    seconds = time.perf_counter() - start
    rows = []
    for task in tasks:
        data = json.loads((DATA / "artifacts" / task["id"] / "result.json").read_text())
        cases = data["cases"] or [
            dict(speed=v, feasible=False, reason=data["attempts"][-1]["status"]) for v in SPEEDS
        ]
        for case in cases:
            rows.append(dict(id=task["id"], **case))
    actual = pd.DataFrame(rows).merge(
        chosen[["id", "method", "range_km", "sm", "ld"]].rename(
            columns={k: "pred_" + k for k in ["range_km", "sm", "ld"]}
        ),
        on="id",
    )
    actual["overprediction"] = actual.pred_range_km - actual.range_km
    actual["rank_shift"] = (
        actual.groupby(["method", "speed"]).range_km.rank()
        - actual.groupby(["method", "speed"]).pred_range_km.rank()
    )
    actual.to_csv(OUT / "verified.csv", index=False)
    actual[~actual.feasible].to_csv(OUT / "rejected.csv", index=False)
    scores = {}
    for name, grouped in actual[actual.speed == 18].groupby("method"):
        ok = grouped[grouped.feasible]
        frontier(ok).to_csv(OUT / (name + "-verified-front.csv"), index=False)
        scores[name] = dict(
            feasible=len(ok),
            gate=len(ok) >= 18,
            hypervolume=volume(ok),
            rank=float(spearmanr(ok.pred_range_km, ok.range_km).statistic),
            worst_over_km=float(grouped.overprediction.max()),
            mean_over_km=float(grouped.overprediction.mean()),
        )
    (OUT / "results.json").write_text(
        json.dumps(dict(scores=scores, seconds=seconds, calls=len(rows)), indent=2)
    )
    print(scores)
    plot(actual)


def plot(actual):
    import os

    os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".mpl-cache"))
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(9, 5.4), layout="constrained")
    for name, col in [("lhs", "#475bb8"), ("nsga2", "#008677")]:
        df = pd.read_csv(OUT / (name + "-front.csv"))
        ax.plot(df.mass, df.range_km, color=col, alpha=0.8, label=name.upper() + " predicted")
        rows = actual[(actual.method == name) & (actual.speed == 18)]
        good = rows[rows.feasible]
        ax.scatter(good.mass, good.range_km, s=25, color=col, label=name.upper() + " checked")
        bad = rows[~rows.feasible]
        if len(bad):
            ax.scatter(
                bad.mass, bad.range_km, marker="x", color="#c34728", label=name + " rejected"
            )
    ax.set(
        xlabel="Takeoff mass (kg)",
        ylabel="Still-air cruise range (km)",
        title="Cruise at 18 m/s with a 1 kg payload",
    )
    ax.grid(alpha=0.16)
    ax.legend(frameon=False)
    fig.savefig(OUT / "frontier.png", dpi=170)


if __name__ == "__main__":
    search()
    verify()
