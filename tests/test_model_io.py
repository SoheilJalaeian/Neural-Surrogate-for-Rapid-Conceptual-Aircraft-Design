import hashlib
import json
from unittest.mock import Mock

import pytest
from src import model_io, models, portable


def test_pillow_pin_is_visible_to_dependency_scanning():
    pins = []
    for name in ("requirements.txt", "requirements.lock"):
        lines = (models.ROOT / name).read_text().splitlines()
        pins.append([line.lower() for line in lines if line.lower().startswith("pillow==")])
    assert len(pins[0]) == 1 and pins[0] == pins[1]


def test_release_pin(monkeypatch):
    monkeypatch.delenv("FLIGHT_LAB_MODEL_SHA256", raising=False)
    manifest = json.loads((models.ROOT / "release/manifest.json").read_text())
    assert manifest["files"]["models/selected.joblib"] == model_io.RELEASE_SHA256
    assert models.Predictor().b["config"] == models.CFG


@pytest.mark.parametrize("consumer", [models.Predictor, portable.build])
def test_substitution_rejected_before_load(tmp_path, monkeypatch, consumer):
    monkeypatch.delenv("FLIGHT_LAB_MODEL_SHA256", raising=False)
    monkeypatch.setattr(models, "MODELS", tmp_path)
    monkeypatch.setattr(portable, "MODELS", tmp_path)
    (tmp_path / "selected.joblib").write_bytes(b"changed")
    (tmp_path / "model.json").write_text(json.dumps({"sha256": hashlib.sha256(b"changed").hexdigest()}))
    loader = Mock()
    monkeypatch.setattr(model_io.joblib, "load", loader)
    with pytest.raises(ValueError, match="Untrusted model digest"):
        consumer()
    loader.assert_not_called()


def test_local_training_pin(tmp_path, monkeypatch):
    path = tmp_path / "selected.joblib"
    sha = model_io.save_trained({"test": True}, path)
    monkeypatch.setenv("FLIGHT_LAB_MODEL_SHA256", sha)
    assert model_io.load_selected(tmp_path) == ({"test": True}, sha)
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Untrusted model digest"):
        model_io.load_selected(tmp_path)
