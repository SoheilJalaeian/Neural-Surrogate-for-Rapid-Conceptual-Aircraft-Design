"""Replay an export from either explorer or a saved reference fixture."""

import argparse, json
from pathlib import Path
from .geometry import CFG, ROOT, validate
from .models import Predictor, reference
from .worker import digest


def replay(path, solve=False):
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    d, v = doc["design"], doc["speed"]
    validate(d, v, doc["template"])
    if doc.get("model_sha256", digest(ROOT / "models/selected.joblib")) != digest(
        ROOT / "models/selected.joblib"
    ):
        raise ValueError("Model revision differs from this release")
    out = {"prediction": Predictor().predict(d, v, doc["template"])}
    if solve:
        out["reference"] = reference(d, v)
    for k in ("prediction", "reference"):
        if k not in doc or k not in out:
            continue
        for field, tolerance in [("range_km", 0.01), ("sm", 0.0003), ("cd", 0.00001)]:
            if abs(out[k][field] - doc[k][field]) > tolerance:
                raise ValueError(f"{k} mismatch for {field}")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--solve", action="store_true")
    args = parser.parse_args()
    print(json.dumps(replay(args.path, args.solve), indent=2))
