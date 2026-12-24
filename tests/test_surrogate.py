import json
import pytest
import pandas as pd
from src.geometry import EXAMPLE, ROOT
from src.models import Predictor, REPORT, MODELS
from src.worker import digest
from src.optimization import frontier, volume
from src.data import DATA


@pytest.fixture(scope="module")
def model():
    return Predictor()


@pytest.mark.parametrize(
    "d,v,template",
    [
        (dict(EXAMPLE, area=0.3), 18, "aft-tail-1"),
        (EXAMPLE, 16, "aft-tail-1"),
        (EXAMPLE, 18, "canard"),
        (dict(EXAMPLE, arm=0.7, ar=12), 18, "aft-tail-1"),
    ],
)
def test_refusal(model, d, v, template):
    with pytest.raises(ValueError):
        model.predict(d, v, template)


def test_prediction(model):
    row = model.predict(EXAMPLE, 18)
    assert row["feasible"] and row["status"] == "predicted"
    assert model.predict(dict(EXAMPLE, station=0.9), 18)["sm"] < row["sm"]
    assert row["range_km"] == pytest.approx(114.72, rel=0.05)
    for k in REPORT:
        assert row["intervals"][k][0] <= row[k] <= row["intervals"][k][1]
    json.dumps(row, allow_nan=False)
    assert model.batch([EXAMPLE, EXAMPLE], [18, 15])[0]["range_km"] == pytest.approx(
        row["range_km"], rel=1e-5
    )


def test_data():
    a = pd.read_parquet(DATA / "cases.parquet")
    g = pd.read_parquet(DATA / "designs.parquet")
    assert len(a) == 15600 and a.case_id.is_unique and g.group.is_unique
    assert a.groupby("design_id").speed.nunique().eq(3).all()
    assert a.groupby("design_id").split.nunique().eq(1).all()
    assert g.split.value_counts().to_dict() == {
        "train": 3500,
        "test": 500,
        "calibration": 500,
        "validation": 500,
        "challenge": 200,
    }
    assert all(
        digest(DATA / k) == v
        for k, v in json.loads((DATA / "manifest.json").read_text())["files"].items()
    )
    assert json.loads((MODELS / "model.json").read_text())["sha256"] == digest(
        MODELS / "selected.joblib"
    )


def test_independent_audit():
    audit = pd.read_csv(ROOT / "reports/sections/strip-audit.csv")
    assert len(audit) == 156 and not audit.duplicated(["id", "speed"]).any()
    verified = pd.read_csv(ROOT / "study/verified.csv")
    assert len(verified.merge(audit, on=["id", "speed"], validate="one_to_one")) == 120
    scores = json.loads((ROOT / "reports/scorecard.json").read_text())
    assert scores["challenge"]["all_cases"]["false_feasible"] is None
    assert scores["sha256"] == digest(MODELS / "selected.joblib")


def test_frontier():
    df = pd.DataFrame(dict(mass=[2, 3, 3, 4, 5], range_km=[100, 98, 111, 111, 125]))
    f = frontier(df)
    assert f.index.tolist() == [0, 2, 4]
    assert volume(f) == pytest.approx(volume(df))


def test_study():
    verified = pd.read_csv(ROOT / "study/verified.csv")
    assert len(verified) == 120 and verified.groupby(["method", "speed"]).size().eq(20).all()
    assert verified.groupby("id").speed.nunique().eq(3).all()
    assert pd.read_csv(ROOT / "study/search.csv").budget.sum() == 100000
