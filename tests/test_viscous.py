"""Regression tests for the separate wing-delta experiment."""

import json

import pandas as pd
import pytest

from experiments.viscous import benchmark, compare, xfoil
from src.geometry import ROOT


def test_strip_selection_and_validation():
    job = next(benchmark.inputs())
    strips = job["strips"]
    assert len(strips) == 18
    assert sum(s["weight"] for s in strips) == pytest.approx(1)
    assert max(strips, key=lambda s: abs(s["cl"]))["re"] == int(job["audit"]["re"])
    with pytest.raises(ValueError):
        benchmark.wing_strips("Surface # 1  tail", 18, 0.6)
    with pytest.raises(ValueError):
        benchmark.run_path("../../release")


def test_surfaces_and_wake():
    dump = (ROOT / "reports/sections/nsga219-18.dat").read_text()
    result = xfoil.surface_metrics(dump, 160)
    assert not result["upper_te"] and result["lower_te"]
    assert result["lower_negative_chord"] == pytest.approx(0.06164, abs=1e-5)
    assert xfoil.surface_metrics("\n".join(dump.splitlines()[:161]), 160) == result
    with pytest.raises(ValueError):
        xfoil.surface_metrics(dump, 200)


def test_polar_rejects_bad_data():
    dump = (ROOT / "reports/sections/nsga219-18.dat").read_text()
    polar = "NACA 2412\n 2.602 0.5726 0.00977 0.00376 -0.0598 0.6336 1.0000"
    good = "MRCHDU: Convergence failed at 62\n rms: 0.8847E-04"
    assert xfoil.parse(good, polar, dump, 0.5726, 160)["cd"] == 0.00977
    for stdout, target in [(good, 0.2), (good+"\nVISCAL:  Convergence failed", 0.5726),
                           ("rms: 0.0002", 0.5726), ("", 0.5726)]:
        with pytest.raises(ValueError):
            xfoil.parse(stdout, polar, dump, target, 160)


def test_retry_recomputes_both_points(monkeypatch):
    calls = []

    def fake(folder, re, cl, panels):
        calls.append((cl, panels))
        if panels == 160 and cl == 0:
            raise ValueError("nonconvergence")
        return {"cd": 0.01 - 0.001 * cl, "rms": 1e-6}

    monkeypatch.setattr(xfoil, "solve", fake)
    point = xfoil.pair(None, 200000, 0.5)
    assert calls == [(0.5, 160), (0, 160), (0.5, 200), (0, 200)]
    assert point["delta_cd"] == pytest.approx(-0.0005)
    assert "nonconvergence" in point["failures"]


def test_signed_weighting_and_incomplete_pair():
    job = next(benchmark.inputs())
    strips = [dict(**s, panels=160, converged=True, cd=0.012, cd_zero=0.012,
                   upper_te=False, lower_te=False) for s in job["strips"]]
    base = compare.scenario(job, strips)
    assert base["range_km"] == pytest.approx(base["v1_range_km"])
    strips[5].update(cd=0.016, lower_te=True)
    row = compare.scenario(job, strips)
    assert row["delta_cd"] == pytest.approx(0.004 * strips[5]["weight"])
    assert row["flow_review"] == "flag" and row["range_km"] < row["v1_range_km"]
    strips[0].update(converged=False, panels=None)
    row = compare.scenario(job, strips)
    assert row["flow_review"] == "inconclusive" and "range_km" not in row


def test_saved_comparison():
    out = benchmark.run_path("baseline")
    meta = json.loads((out / "run.json").read_text())
    assert benchmark.sha(out / "strips.csv") == meta["strips_sha256"]
    df = pd.read_csv(out / "cases.csv")
    assert len(df) == 156 and not df.duplicated(["id", "speed"]).any()
    assert df.range_km.notna().equals(df.complete)
    assert df.loc[~df.complete, "rank"].isna().all()
    finalists = df[(df.speed == 18) & (df.method != "pilot")]
    assert finalists.v1_peak.value_counts().to_dict() == {"flag": 39, "inconclusive": 1}
    assert finalists.v1_feasible.all()


def test_refinement_only_fills_gaps():
    base = benchmark.run_path("baseline")
    out = benchmark.run_path("refined")
    meta = json.loads((out / "run.json").read_text())
    assert meta["parent_sha256"] == benchmark.sha(base / "run.json")
    assert meta["panels_sha256"] == benchmark.sha(out / "panels.csv")
    before = benchmark.read_csv(base / "strips.csv")
    after = benchmark.read_csv(out / "strips.csv")
    assert len(after) == 2808
    for a, b in zip(before, after, strict=True):
        if a["converged"] == "True":
            assert a == b
        else:
            assert b["panels"] in ("240", "280") and b["converged"] == "True"
    cases = pd.read_csv(out / "cases.csv")
    design_speed = cases[(cases.method != "pilot") & (cases.speed == 18)]
    assert len(design_speed) == 40 and design_speed.peak_te.all()
    assert design_speed.delta_km.mean() == pytest.approx(3.72856, abs=1e-5)
    assert set(design_speed.loc[design_speed.v1_rank != design_speed["rank"], "id"]) == {
        "lhs16", "lhs17",
    }


def test_summary_replay():
    out = benchmark.run_path("refined")
    strips = pd.read_csv(out / "strips.csv", float_precision="round_trip")
    by_case = {k: g.to_dict("records") for k, g in strips.groupby(["id", "speed"])}
    cases = pd.DataFrame([compare.scenario(j, by_case[(j["id"], j["speed"])])
                          for j in benchmark.inputs()])
    assert compare.compare(cases) == json.loads((out / "summary.json").read_text())["groups"]


def test_companion_app():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(benchmark.HERE / "explorer.py"), default_timeout=40).run()
    assert not app.exception and app.metric[0].value == "20 / 20"
    app.selectbox[0].select("baseline").run()
    app.selectbox[3].select("nsga203").run()
    assert not app.exception and app.warning and app.metric[0].value == "16 / 20"
    app.selectbox[1].select(15).run()
    app.selectbox[2].select("pilot").run()
    assert not app.exception and app.metric[0].value.endswith("/ 12")
