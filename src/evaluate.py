"""Frozen-model evaluation. No fitting or threshold selection in this module."""

import json, time, platform, sys, subprocess, os
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from .train import REPORTS, split, prediction, trustworthy, comparison
from .models import REPORT, NOISE, MODELS, Predictor, reference
from .geometry import ROOT, KEYS, EXAMPLE, CFG, SPEEDS
from .worker import digest


def confidence(truth, p, mask):
    # Resample complete aircraft, retaining their available speeds.
    ids = truth.design_id.unique()
    rng = np.random.default_rng(47219)
    stats = []
    index = pd.Series(np.arange(len(truth))).groupby(truth.design_id).apply(np.array)
    errors = (p[REPORT] - truth[REPORT]).abs()
    ld = 100 * errors.ld / truth.ld
    km = 100 * errors.range_km / truth.range_km
    metrics = [ld.to_numpy(), km.to_numpy(), errors.sm.to_numpy()]
    for _ in range(500):
        draw = np.concatenate(index.loc[rng.choice(ids, len(ids))].values)
        draw = draw[mask[draw]]
        stats.append(
            [
                *np.percentile(metrics[0][draw], [50, 95]),
                *np.percentile(metrics[1][draw], [50, 95]),
                float(metrics[2][draw].mean()),
            ]
        )
    return dict(
        zip(
            ["ld_median", "ld_p95", "range_median", "range_p95", "sm_mae"],
            np.percentile(stats, [2.5, 97.5], axis=0).T.tolist(),
        )
    )


def evaluate(model, name):
    truth = split(name)
    raw = prediction(model, truth)
    p = pd.DataFrame(raw)
    valid = trustworthy(truth)
    supported = ~p.outside
    accepted = supported & valid
    ok = accepted.to_numpy()
    scores = dict(
        all_cases=comparison(truth, raw),
        regression_labels=int(valid.sum()),
        accepted_labels=int(accepted.sum()),
        abstentions=int(p.outside.sum()),
        confidence95=confidence(truth, p, valid),
    )
    if supported.any():
        scores["accepted"] = comparison(
            truth[supported].reset_index(drop=True), p[supported].to_dict("records")
        )
    scores["sign_band_fraction"] = {
        k: float((truth.loc[valid, k].abs() <= v).mean()) for k, v in NOISE.items()
    }
    scores["confusion"] = {
        f"truth_{a}_pred_{b}": int(((truth.feasible == a) & (p.feasible == b) & supported).sum())
        for a in (True, False)
        for b in (True, False)
    }
    scores["ranking"] = {}
    for v in SPEEDS:
        use = truth.feasible & supported & (truth.speed == v)
        if use.sum() < 2:
            continue
        t = truth.loc[use, "range_km"]
        s = p.loc[use, "range_km"]
        top = s.nlargest(10).index
        scores["ranking"][v] = dict(
            n=int(use.sum()),
            spearman=float(spearmanr(t, s).statistic),
            top10_mae_km=float((t.loc[top] - s.loc[top]).abs().mean()),
        )
    coverage = {}
    for k, q in model.b["radii"].items():
        delta = (p[k] - truth[k]).abs()

        def grouped(mask):
            return float((delta[mask].groupby(truth.design_id).max() <= q).mean())

        coverage[k] = dict(
            width=2 * q,
            all_geometry=grouped(valid),
            accepted_geometry=grouped(ok) if ok.any() else None,
            by_speed={str(v): grouped(valid & (truth.speed == v)) for v in SPEEDS},
        )
    scores["coverage"] = coverage
    detail = truth[
        ["case_id", "design_id", "speed", "mass", "area", "feasible", "status", *REPORT]
    ].copy()
    for k in REPORT:
        detail["pred_" + k] = p[k]
    detail["supported"] = supported
    detail["pred_feasible"] = p.feasible
    detail["distance"] = p.distance
    detail["wing_loading"] = truth.weight / truth.area
    detail["range_ape"] = 100 * (p.range_km - truth.range_km).abs() / truth.range_km
    detail["sm_abs"] = (p.sm - truth.sm).abs()
    detail["cd_ape"] = 100 * (p.cd - truth.cd).abs() / truth.cd
    detail.to_csv(REPORTS / (name + "-predictions.csv"), index=False)
    detail[valid].nlargest(20, "range_ape").to_csv(REPORTS / (name + "-worst.csv"), index=False)
    by = detail[valid].copy()
    by["loading_bin"] = pd.qcut(by.wing_loading, 4)
    by.groupby(["speed", "loading_bin"], observed=True).agg(
        n=("speed", "size"),
        range_median=("range_ape", "median"),
        sm_mae=("sm_abs", "mean"),
        cd_median=("cd_ape", "median"),
    ).to_csv(REPORTS / (name + "-subgroups.csv"))
    return scores


def benchmark():
    import psutil

    proc = psutil.Process()
    start = time.perf_counter()
    model = Predictor()
    model.predict(EXAMPLE, 18)
    load_ms = 1000 * (time.perf_counter() - start)
    cold = subprocess.check_output(
        [
            sys.executable,
            "-c",
            "import time;t=time.perf_counter();from src.models import Predictor;from src.geometry import EXAMPLE;Predictor().predict(EXAMPLE,18);print(time.perf_counter()-t)",
        ],
        text=True,
        cwd=ROOT,
    )
    val = split("validation")
    requests = [
        (d, int(v))
        for d, v, r in zip(val[KEYS].to_dict("records"), val.speed, prediction(model, val))
        if not r["outside"]
    ]
    indices = np.random.default_rng(543).integers(len(requests), size=10100)
    elapsed = []
    for i in indices:
        d, v = requests[i]
        t = time.perf_counter_ns()
        model.predict(d, v)
        elapsed.append((time.perf_counter_ns() - t) / 1e6)
    p50, p95, p99 = np.percentile(elapsed[100:], [50, 95, 99])
    ds, vs = map(list, zip(*requests))
    start = time.perf_counter()
    model.batch(ds, vs)
    rate = len(ds) / (time.perf_counter() - start)
    refs = []
    same = []
    for _ in range(5):
        t = time.perf_counter()
        reference(EXAMPLE, 18)
        refs.append(1000 * (time.perf_counter() - t))
        t = time.perf_counter()
        model.predict(EXAMPLE, 18)
        same.append(1000 * (time.perf_counter() - t))
    cpu = platform.processor()
    if os.name == "nt":
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
        ) as key:
            cpu = winreg.QueryValueEx(key, "ProcessorNameString")[0]
    return dict(
        p50_ms=p50,
        p95_ms=p95,
        p99_ms=p99,
        load_ms=load_ms,
        cold_import_ms=1000 * float(cold),
        process_mib=proc.memory_info().rss / 2**20,
        cpu=cpu,
        threads=1,
        os=platform.platform(),
        python=sys.version,
        batch_per_second=rate,
        requests=10000,
        warmup=100,
        reference_ms=refs,
        matched_ms=same,
        speedup=np.median(refs) / np.median(same),
    )


if __name__ == "__main__":
    path = REPORTS / "locked.json"
    sha = digest(MODELS / "selected.joblib")
    if path.exists():
        raise RuntimeError(
            "Locked results already exist. Preserve this evaluation and reserve new groups for a changed model."
        )
    model = Predictor()
    data = dict(sha256=sha, test=evaluate(model, "test"), challenge=evaluate(model, "challenge"))
    path.write_text(json.dumps(data, indent=2, allow_nan=False))
    (REPORTS / "timing.json").write_text(json.dumps(benchmark(), indent=2))
