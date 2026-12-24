"""First thousand production groups, strictly within training."""

import json
import pandas as pd
import numpy as np
from sklearn.linear_model import Ridge
from .data import DATA
from .geometry import ROOT, KEYS
from .train import comparison, prepare, prediction, trustworthy
from .models import Predictor


def main():
    tasks = json.loads((DATA / "production.json").read_text())[:1000]
    records = []
    times = []
    for t in tasks:
        assert t["split"] == "train"
        obj = json.loads((DATA / "artifacts" / t["id"] / "result.json").read_text())
        times.append(obj["attempts"][-1]["seconds"])
        records.extend(dict(**t["design"], **case, design_id=t["id"]) for case in obj["cases"])
    rows = pd.DataFrame(records)
    a = rows[rows.design_id < "d00800"]
    v = rows[rows.design_id >= "d00800"].reset_index(drop=True)
    bundle, x, y = prepare(a)
    fit = Ridge(alpha=0.1).fit(x, y)
    bundle.update(model=dict(kind="linear", coef=fit.coef_.T, bias=fit.intercept_))
    result = dict(
        cases=len(records),
        valid=int(trustworthy(rows).sum()),
        seconds=float(np.mean(times)),
        projection_hours=np.mean(times) * 5000 / (8 * 0.75 * 3600),
        coverage=rows[KEYS].agg(["min", "max"]).to_dict(),
        audit=rows.status.value_counts().to_dict(),
        baseline=comparison(v, prediction(Predictor(bundle), v)),
    )
    (ROOT / "reports/first-thousand.json").write_text(json.dumps(result, indent=2))
    print(result["audit"], result["baseline"])


if __name__ == "__main__":
    main()
