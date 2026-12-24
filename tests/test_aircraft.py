import json
import math
import pytest
from src.geometry import (
    CFG,
    ROOT,
    EXAMPLE,
    SPEEDS,
    geometry,
    balance,
    flight,
    energy,
    validate,
    challenge,
)
from src.data import group, plan
from src.models import reference


def test_arithmetic():
    d = {"area": 0.6, "battery": 1.2}
    w = 6 * CFG["g"]
    r = energy(d, 18, 0.045, w)
    for x, y in [
        (w, 58.84),
        (r["ld"], 10.98),
        (r["energy"], 168),
        (r["power"], 149.78),
        (r["range_km"], 72.68),
    ]:
        assert x == pytest.approx(y, abs=0.005)
    assert w / (0.5 * 1.225 * 18**2 * 0.6) == pytest.approx(0.4942, abs=0.00005)


@pytest.mark.parametrize("speed", SPEEDS)
def test_geometry(speed):
    d = EXAMPLE
    g = geometry(d)
    w = g["wing"]
    assert w["span"] ** 2 == pytest.approx(d["ar"] * d["area"])
    assert 0.5 * (w["root"] + w["tip"]) * w["span"] == pytest.approx(d["area"])
    assert g["tail"]["area"] * d["arm"] / (w["mac"] * d["area"]) == pytest.approx(d["vh"])
    assert g["fin"]["area"] * d["arm"] / (w["span"] * d["area"]) == pytest.approx(d["vv"])
    m = balance(d, g)
    assert m["mass"] == pytest.approx(sum(v for k, v in m.items() if k.endswith("_kg")))
    assert m["cg"] == pytest.approx(
        sum(v * m[k[:-3] + "_m"] for k, v in m.items() if k.endswith("_kg")) / m["mass"]
    )
    f = flight(d, g, m, speed)
    assert f["cl"] * f["q"] * d["area"] == pytest.approx(m["weight"])


@pytest.mark.parametrize(
    "change",
    [{"station": -1}, {"arm": math.nan}, {"area": 0.39}, {"topology": "canard"}, {"ar": True}],
)
def test_reject(change):
    with pytest.raises(ValueError):
        validate(dict(EXAMPLE, **change), 18, CFG["template"])


def test_groups():
    assert group(EXAMPLE) == group(dict(EXAMPLE, battery=1.4, station=0.9))
    rows = plan(False)
    assert len(rows) == len(set(group(t["design"]) for t in rows)) == 5200
    assert all(challenge(t["design"]) == (t["split"] == "challenge") for t in rows)
    assert set(group(t["design"]) for t in rows).isdisjoint(group(t["design"]) for t in plan(True))


def test_replay_and_balance():
    stored = json.loads((ROOT / "reports/example.json").read_text())
    r = reference(stored["design"], stored["speed"])
    assert r["feasible"] and abs(r["lift_res"]) < 0.005 and abs(r["cm_res"]) < 0.001
    assert r["cd"] == pytest.approx(sum(r["Comp_CD"]) + r["cd_i"] + r["cd_extra"])
    assert r["cm_a"] < 0 and r["cl_a"] > 0 and r["cn_b"] > 0 and r["roll_b"] < 0
    assert r["symmetry"] < 1e-4
    assert r["range_km"] == pytest.approx(stored["reference"]["range_km"], abs=0.01)
    assert r["sm"] == pytest.approx(stored["reference"]["sm"], abs=0.0003)
    moved = reference(dict(EXAMPLE, station=0.85), 18)
    assert moved["sm"] < r["sm"] and moved["cg"] > r["cg"] and not moved["feasible"]


def test_no_trim():
    stored = json.loads((ROOT / "reports/rejected-example.json").read_text())
    r = reference(stored["design"], 15)
    assert r["no_trim"] and not r["feasible"]


def test_convergence():
    checks = json.loads((ROOT / "reports/reference.json").read_text())["final"]
    assert checks["fine"]["max_ld_fraction"] < 0.02
    assert checks["fine"]["max_sm"] < 0.01
    assert max(checks["native_max_error"].values()) < 0.002
