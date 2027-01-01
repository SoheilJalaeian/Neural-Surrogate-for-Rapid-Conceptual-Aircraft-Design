import json
from .models import MODELS, NOISE
from .geometry import ROOT
from .model_io import load_selected


def build():
    bundle, sha = load_selected(MODELS)
    model = bundle.pop("model")
    if model["kind"] != "linear":
        raise ValueError("The portable preview supports the v1 ridge release.")
    bundle.update(model, noise=NOISE, sha256=sha)
    template = (ROOT / "app/quick.html").read_text(encoding="utf-8")
    js = (ROOT / "app/quick.js").read_text(encoding="utf-8")
    serialized = json.dumps(bundle, default=lambda x: x.tolist(), separators=(",", ":"))
    (ROOT / "Instant preview.html").write_text(
        template.replace("__MODEL__", serialized).replace("__MATH__", js), encoding="utf-8"
    )
    return serialized


if __name__ == "__main__":
    build()
