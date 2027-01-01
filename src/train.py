"""Train on train only. Select on validation, then calibrate on separate aircraft."""

import time, json
import numpy as np
import pandas as pd
from .model_io import load_verified, save_trained
from scipy.spatial import cKDTree
from sklearn.linear_model import Ridge, LogisticRegression
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import Matern
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.multioutput import MultiOutputRegressor
from .geometry import ROOT, CFG, KEYS
from .models import MODELS, TARGETS, REPORT, NOISE, inputs, basis, normalized, Predictor
from .data import DATA
from .worker import digest

SEEDS = [19, 29, 41, 53, 67]
REPORTS = ROOT / "reports"


def split(name):
    filt = [("split", "=", name)]
    d = pd.read_parquet(DATA / "designs.parquet", columns=["design_id", *KEYS], filters=filt)
    a = pd.read_parquet(DATA / "cases.parquet", filters=filt).merge(
        d, on="design_id", validate="many_to_one"
    )
    return a[~a.status.isin(["parser_error", "numerical_failure"])].reset_index(drop=True)


def features(df):
    return np.array([inputs(d, v)[0] for d, v in zip(df[KEYS].to_dict("records"), df.speed)])


def trustworthy(df):
    return df.status.isin(["ok", "insufficient_power"]).to_numpy()


def prepare(train):
    clean = trustworthy(train)
    x = features(train)
    y = train.loc[clean, TARGETS].to_numpy()
    y[:, 2] = np.log(y[:, 2])
    bundle = dict(
        config=CFG,
        mean=x[clean].mean(0),
        std=x[clean].std(0),
        ym=y.mean(0),
        ys=y.std(0),
        radii={},
        support=np.unique(normalized(x[clean]), axis=0),
    )
    z = (x - bundle["mean"]) / bundle["std"]
    weights = []
    offsets = []
    for name in ["no_trim", "suspect_flow"]:
        positive = ~train[name].astype(bool)
        if positive.nunique() == 1:
            weights.append(np.zeros(z.shape[1]))
            offsets.append(30.0 if positive.iloc[0] else -30.0)
        else:
            clf = LogisticRegression(alpha=0.2, max_iter=500).fit(z, positive)
            weights.append(clf.coef_[0])
            offsets.append(clf.intercept_[0])
    bundle.update(classifier=np.array(weights).T, intercept=np.array(offsets), cutoff=2.0)
    return bundle, z[clean], (y - bundle["ym"]) / bundle["ys"]


def neural(x, y, vx, vy, seed):
    import torch
    from torch import nn

    torch.manual_seed(seed)
    torch.set_num_threads(1)
    model = nn.Sequential(
        nn.Linear(x.shape[1], 128),
        nn.SiLU(),
        nn.Linear(128, 128),
        nn.SiLU(),
        nn.Linear(128, 128),
        nn.SiLU(),
        nn.Linear(128, y.shape[1]),
    )
    opt = torch.optim.AdamW(model.parameters(), lr=0.003)
    loss = nn.SmoothL1Loss(beta=0.1)
    tensors = [torch.tensor(a, dtype=torch.float32) for a in [x, y, vx, vy]]
    tx, ty, test, target = tensors
    best = float("inf")
    for epoch in range(110):
        if epoch in [45, 75, 95]:
            opt.param_groups[0]["lr"] *= 0.35
        for ids in torch.randperm(len(x)).split(512):
            opt.zero_grad(set_to_none=True)
            loss(model(tx[ids]), ty[ids]).backward()
            opt.step()
        with torch.no_grad():
            value = float(loss(model(test), target))
            if value < best:
                best, at = value, epoch
                params = [
                    (l.weight.numpy().T.copy(), l.bias.numpy().copy())
                    for l in model
                    if isinstance(l, nn.Linear)
                ]
            if epoch - at >= 14:
                break
    return params, at + 1


def comparison(a, rows):
    ok = trustworthy(a)
    p = pd.DataFrame(rows)
    scores = {}
    for k in REPORT:
        delta = (a[k] - p[k]).abs()[ok]
        scores[k + "_mae"] = float(delta.mean())
        if k in ("cd", "ld", "range_km"):
            pct = 100 * delta / a.loc[ok, k]
            scores[k + "_median"] = float(pct.median())
            scores[k + "_p95"] = float(pct.quantile(0.95))
        if k in NOISE:
            mask = ok & (a[k].abs() > NOISE[k])
            scores[k + "_sign"] = float((a.loc[mask, k] * p.loc[mask, k] > 0).mean())
    supported = ~p.outside
    feasible = p.feasible
    scores.update(
        rejection=float(p.outside.mean()),
        false_feasible=float((~a.feasible[feasible]).mean()) if feasible.any() else None,
        recall=float(feasible[a.feasible].mean()),
        n=len(a),
        accepted=int(supported.sum()),
    )
    return scores


def passes(s):
    return (
        all(s[k + "_median"] <= 5 and s[k + "_p95"] <= 12 for k in ("ld", "range_km"))
        and s["sm_mae"] <= 0.02
        and s["cd_median"] <= 5
        and s["alpha_mae"] <= 0.5
        and s["elevator_mae"] <= 1
        and s["false_feasible"] is not None
        and s["false_feasible"] <= 0.05
        and all(s[k + "_sign"] >= 0.95 for k in NOISE)
        and s["p95_ms"] <= 10
    )


def prediction(model, frame):
    return model.batch(frame[KEYS].to_dict("records"), frame.speed.tolist())


def calibrate(model, frame):
    pred = pd.DataFrame(prediction(model, frame))
    keep = trustworthy(frame) & ~pred.outside
    radii = {}
    for k in REPORT:
        err = (pred[k] - frame[k]).abs()[keep].groupby(frame.design_id).max()
        rank = min(len(err), int(np.ceil(0.90 * (len(err) + 1))))
        radii[k] = float(np.sort(err)[rank - 1])
    return radii, int(frame[keep].design_id.nunique())


def candidates(train, val, small=False):
    bundle, x, y = prepare(train)
    vx = (features(val) - bundle["mean"]) / bundle["std"]
    bundle["cutoff"] = float(
        np.quantile(cKDTree(bundle["support"]).query(normalized(features(val)))[0], 0.99)
    )
    vy = val[TARGETS].to_numpy()
    vy[:, 2] = np.log(vy[:, 2])
    vy = (vy - bundle["ym"]) / bundle["ys"]
    valid = trustworthy(val)
    for kind in ("linear", "quadratic"):
        fit = Ridge(alpha=0.1).fit(basis(x, kind), y)
        yield dict(bundle, model=dict(kind=kind, coef=fit.coef_.T, bias=fit.intercept_))
    # Fixed anisotropic length scales. Shared covariance, separate coefficients per target.
    idx = np.random.default_rng(19).choice(len(x), min(1500, len(x)), replace=False)
    lengths = np.linspace(10.0, 14.0, x.shape[1])
    gp = GaussianProcessRegressor(
        kernel=Matern(length_scale=lengths, nu=2.5), alpha=1e-5, optimizer=None
    ).fit(x[idx], y[idx])
    yield dict(bundle, model=dict(kind="gp", estimator=gp, n=len(idx)))
    for seed in SEEDS[: 1 if small else 3]:
        tree = MultiOutputRegressor(
            HistGradientBoostingRegressor(
                max_iter=110,
                learning_rate=0.12,
                early_stopping=True,
                max_features=0.9,
                random_state=seed,
            )
        ).fit(x, y)
        yield dict(bundle, model=dict(kind="trees" + str(seed), estimator=tree))
    nets = []
    for seed in SEEDS[: 1 if small else 5]:
        params, epochs = neural(x, y, vx[valid], vy[valid], seed)
        nets.append(params)
        yield dict(bundle, model=dict(kind="nn" + str(seed), nets=[params], epochs=epochs))
    if not small:
        yield dict(bundle, model=dict(kind="nn_ensemble", nets=nets))


def main():
    train, val = split("train"), split("validation")
    scores = []
    candidate_hashes = {}
    examples = val[KEYS].to_dict("records")
    for n in [250, 500, 1000, 3500]:
        subset = train[train.design_id.isin(train.design_id.unique()[:n])]
        for bundle in candidates(subset, val, n < 3500):
            model = Predictor(bundle)
            kind = bundle["model"]["kind"]
            rows = prediction(model, val)
            scoreset = comparison(val, rows)
            durations = []
            for i in range(130):
                start = time.perf_counter_ns()
                model.batch([examples[i]], [int(val.speed.iloc[i])])
                durations.append((time.perf_counter_ns() - start) / 1e6)
            scoreset.update(
                model=kind,
                groups=n,
                p95_ms=float(np.percentile(durations[10:], 95)),
                epochs=bundle["model"].get("epochs"),
            )
            scoreset["passes"] = passes(scoreset)
            print(
                n,
                kind,
                {
                    k: round(scoreset[k], 5) if scoreset[k] is not None else None
                    for k in ["ld_p95", "sm_mae", "false_feasible", "p95_ms", "passes"]
                },
                flush=True,
            )
            scores.append(scoreset)
            pd.DataFrame(scores).to_csv(REPORTS / "validation.csv", index=False)
            if n == 3500:
                candidate_hashes[kind] = save_trained(bundle, MODELS / (kind + ".joblib"))
    full = [s for s in scores if s["groups"] == 3500]
    # Select the fastest qualifying family, use first predeclared seed.
    choices = [
        s
        for s in full
        if s["passes"]
        and s["model"] in ["linear", "quadratic", "gp", "trees19", "nn19", "nn_ensemble"]
    ]
    if not choices:
        raise RuntimeError("No qualifying candidate. Review validation errors.")
    selected = min(choices, key=lambda s: s["p95_ms"])["model"]
    bundle, _ = load_verified(MODELS / (selected + ".joblib"), candidate_hashes[selected])
    radii, n = calibrate(Predictor(bundle), split("calibration"))
    bundle["radii"] = radii
    sha = save_trained(bundle, MODELS / "selected.joblib")
    metadata = dict(
        selected=selected,
        calibration_groups=n,
        radii=radii,
        distance_cutoff=bundle["cutoff"],
        config=CFG,
        sha256=sha,
        dataset=digest(DATA / "manifest.json"),
    )
    (MODELS / "model.json").write_text(json.dumps(metadata, indent=2))
    print("Selected", selected, "SHA-256:", sha)


if __name__ == "__main__":
    main()
