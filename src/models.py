"""Solver-free batch and scalar predictions with the same decision rules."""

import json, math, subprocess
import numpy as np
from scipy.spatial import cKDTree
from scipy.special import expit
from .geometry import (
    CFG,
    ROOT,
    KEYS,
    BOUNDS,
    geometry,
    balance,
    flight,
    finish,
    validate,
    challenge,
)
from .analysis import SLOPES

TARGETS = ["alpha", "elevator", "cd", *SLOPES]
REPORT = TARGETS + ["ld", "power", "range_km", "sm"]
NOISE = {"cm_a": 0.03, "roll_b": 0.005, "cn_b": 0.005}
BOUNDS_ARRAY = np.array(list(BOUNDS.values())).T
MODELS = ROOT / "models"


def inputs(d, v):
    g = geometry(d)
    m = balance(d, g)
    f = flight(d, g, m, v)
    w = g["wing"]
    r = dict(**m, **f, span=w["span"])
    cl = f["cl"]
    area = d["area"]
    # Cheap finite-wing and moment features. No solver outputs.
    arm = d["arm"]
    cg = m["cg_mac"] - 0.25
    x = [d[k] for k in KEYS] + [
        v,
        cg,
        cl,
        cl**2 / (math.pi * d["ar"]),
        math.log(f["re"]),
        w["mac"] / arm,
        g["tail"]["area"] / area,
        g["fin"]["area"] / area,
        cl * cg / d["vh"],
        1 / d["vh"],
        1 / area,
        1 / d["ar"],
        cl * cg,
        cl / d["ar"],
    ]
    return x, r


def normalized(x):
    lo, hi = BOUNDS_ARRAY
    return (x[:, : len(KEYS)] - lo) / (hi - lo)


def basis(x, kind):
    if kind == "quadratic":
        a, b = np.triu_indices(x.shape[1])
        return np.column_stack([x, x[:, a] * x[:, b]])
    return x


def net(x, weights):
    for i, (w, b) in enumerate(weights):
        x = x @ w + b
        if i < len(weights) - 1:
            x *= expit(x)
    return x


def regress(z, model):
    kind = model["kind"]
    if kind in ("linear", "quadratic"):
        return basis(z, kind) @ model["coef"] + model["bias"]
    if kind.startswith("nn"):
        return np.mean([net(z.astype(np.float32), w) for w in model["nets"]], axis=0)
    return model["estimator"].predict(z)


def convert(d, r, y, accepted, probs, radii):
    alpha, elevator, cd, *slopes = y.tolist()
    lo, hi = CFG["alpha_deg"]
    no_trim = probs[0] < 0.5 or not lo <= alpha <= hi or abs(elevator) > CFG["elevator_deg"]
    r.update(
        alpha=alpha,
        elevator=elevator,
        cd=math.exp(cd),
        **dict(zip(SLOPES, slopes)),
        outside=not accepted,
        trim_probability=float(probs[0]),
        flow_probability=float(probs[1]),
        no_trim=bool(no_trim),
        suspect_flow=bool(probs[1] < 0.5),
    )
    if r["cl_a"] <= 0:
        raise ValueError("Nonpositive predicted lift slope")
    finish(d, r)
    r["intervals"] = {k: [r[k] - q, r[k] + q] for k, q in radii.items()}
    r["inconclusive"] = [k for k, b in NOISE.items() if abs(r[k]) <= b + radii.get(k, 0)]
    r["status"] = "outside" if r["outside"] else "predicted" if r["feasible"] else "infeasible"
    return r


class Predictor:
    def __init__(self, bundle=None):
        if bundle is None:
            import joblib

            bundle = joblib.load(MODELS / "selected.joblib")
        self.b = bundle
        if bundle["config"] != CFG:
            raise ValueError("Model/template mismatch. Retrain for changed inputs.")
        self.tree = cKDTree(bundle["support"])

    def batch(self, designs, speeds):
        if not designs or len(designs) != len(speeds):
            raise ValueError("One speed per aircraft required")
        for d, v in zip(designs, speeds):
            validate(d, v, CFG["template"])
        pairs = [inputs(d, v) for d, v in zip(designs, speeds)]
        x = np.array([p[0] for p in pairs])
        b = self.b
        z = (x - b["mean"]) / b["std"]
        distances = self.tree.query(normalized(x))[0]
        y = regress(z, b["model"]) * b["ys"] + b["ym"]
        probs = expit(z @ b["classifier"] + b["intercept"])
        rows = []
        for d, (_, r), values, dist, pr in zip(designs, pairs, y, distances, probs):
            r["distance"] = float(dist)
            rows.append(
                convert(d, r, values, not challenge(d) and dist <= b["cutoff"], pr, b["radii"])
            )
        return rows

    def predict(self, d, speed, template=CFG["template"]):
        validate(d, speed, template)
        r = self.batch([d], [speed])[0]
        if r["outside"]:
            raise ValueError(
                "Outside training support. Change the design or run a reference check."
            )
        return r


def reference(d, speed, **options):
    validate(d, speed, CFG["template"])
    payload = json.dumps(dict(design=d, options=dict(speeds=[speed], **options)))
    proc = subprocess.run(
        [str(ROOT / ".vspenv/Scripts/python.exe"), "-m", "src.case"],
        cwd=ROOT,
        input=payload,
        text=True,
        capture_output=True,
        timeout=120,
    )
    if proc.returncode:
        raise RuntimeError(proc.stderr[-600:])
    return json.loads(proc.stdout.strip().splitlines()[-1])[0]
