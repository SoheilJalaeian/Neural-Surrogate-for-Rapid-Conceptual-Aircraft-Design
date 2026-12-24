"""Regenerate the data audit, split coverage, plot and release scorecard from existing outputs."""

import os, json
import numpy as np
import pandas as pd
from .geometry import ROOT, KEYS, CFG, EXAMPLE
from .data import DATA
from .models import Predictor
from .worker import digest
from .optimization import plot


def main():
    reports = ROOT / "reports"
    os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".mpl-cache"))
    plot(pd.read_csv(ROOT / "study/verified.csv"))
    import matplotlib.pyplot as plt

    designs = pd.read_parquet(DATA / "designs.parquet")
    cases = pd.read_parquet(DATA / "cases.parquet")
    designs.groupby("split")[KEYS].agg(["min", "mean", "max", "std"]).to_csv(
        reports / "coverage.csv"
    )
    cases.groupby(["split", "speed"]).agg(
        attempts=("case_id", "size"),
        unstable=("sm", lambda col: (col < 0).sum()),
        feasible=("feasible", "sum"),
        trim_loss=("no_trim", "sum"),
        suspect=("suspect_flow", "sum"),
        static_margin_min=("sm", "min"),
        static_margin_median=("sm", "median"),
        static_margin_max=("sm", "max"),
    ).to_csv(reports / "splits.csv")
    scores = pd.read_csv(reports / "validation.csv")
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.1), layout="constrained")
    for model, label, col in [
        ("linear", "Ridge", "#c45a2d"),
        ("quadratic", "Quadratic", "#137b6d"),
        ("nn19", "Neural network", "#335eb0"),
        ("gp", "Matérn GP", "#7c4297"),
        ("trees19", "Boosted trees", "#5e6f80"),
    ]:
        part = scores[scores.model == model]
        for ax, key in zip(axes, ["range_km_p95", "sm_mae"]):
            ax.plot(part.groups, part[key], color=col, marker="o", label=label)
    for ax, title in zip(axes, ["Range error · p95 (%)", "Static margin · MAE (MAC)"]):
        ax.set(title=title, yscale="log", xlabel="Training geometries available", xscale="log")
        ax.set_xticks([250, 500, 1000, 3500], labels=["250", "500", "1,000", "3,500"])
        ax.xaxis.set_minor_formatter(plt.NullFormatter())
        ax.grid(alpha=0.16)
    axes[0].legend(frameon=False, fontsize=9)
    fig.savefig(reports / "learning.png", dpi=160)
    locked = json.loads((reports / "locked.json").read_text())
    # No positive predictions after challenge refusal. A precision denominator of zero is undefined.
    if locked["challenge"]["all_cases"]["accepted"] == 0:
        locked["challenge"]["all_cases"]["false_feasible"] = None
    (reports / "scorecard.json").write_text(json.dumps(locked, indent=2))
    example = json.loads((reports / "example.json").read_text())
    example.update(
        prediction=Predictor().predict(EXAMPLE, 18),
        model_sha256=digest(ROOT / "models/selected.joblib"),
        seed=CFG["seed"],
    )
    (reports / "export.json").write_text(json.dumps(example, indent=2))
    audit = pd.read_csv(reports / "sections/strip-audit.csv")
    audit["method"] = audit.id.str.replace(r"[0-9]+$", "", regex=True).str.replace("nsga", "nsga2")
    print(audit.groupby(["method", "speed"])[["converged", "reverse_near_te"]].sum())


if __name__ == "__main__":
    main()
