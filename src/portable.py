import json, joblib
from .models import MODELS, NOISE
from .geometry import ROOT
from .worker import digest


def build():
    bundle = joblib.load(MODELS / "selected.joblib")
    model = bundle.pop("model")
    if model["kind"] != "linear":
        raise ValueError("The portable preview supports the v1 ridge release.")
    bundle.update(model, noise=NOISE, sha256=digest(MODELS / "selected.joblib"))
    template = (ROOT / "app/quick.html").read_text(encoding="utf-8")
    js = (ROOT / "app/quick.js").read_text(encoding="utf-8")
    serialized = json.dumps(bundle, default=lambda x: x.tolist(), separators=(",", ":"))
    (ROOT / "Instant preview.html").write_text(
        template.replace("__MODEL__", serialized).replace("__MATH__", js), encoding="utf-8"
    )
    return serialized


if __name__ == "__main__":
    build()
