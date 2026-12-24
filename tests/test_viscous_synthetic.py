"""Small in-memory regression cases. No saved aircraft or solver processes."""

import pandas as pd
import pytest

from experiments.viscous import benchmark, compare, xfoil
from src.geometry import energy


@pytest.fixture
def wing(monkeypatch):
    # One quarter of the semispan area on the first strip, three quarters on the second.
    monkeypatch.setattr(benchmark, "CFG", {**benchmark.CFG, "meshes": {"medium": [5, 2, 1]}})
    text = """Surface # 1 wing
    j Xle Yle Zle Chord Area c_cl ai cl_norm cl cd
    1 0 0.12 0 0.30 0.075 0 0 0 0.6 0
    2 0 0.70 0 0.25 0.225 0 0 0 0.3 0
    Surface # 2 wing (YDUP)
    3 0 -0.12 0 0.30 0.075 0 0 0 0.6 0
    """
    design = dict(area=0.6, battery=1.2)
    inputs = benchmark.wing_strips(text, 18, design["area"])
    case = dict(mass=4, weight=39.2266, cd=0.03, feasible=True, cn_b=0.05,
                no_trim=False, suspect_flow=False, margins={"span": 0.2, "power": 186},
                **energy(design, 18, 0.03, 39.2266))
    job = dict(id="fixture", speed=18, method="lhs", design=design, case=case,
               peak=1, strips=inputs, audit={"converged": "True", "reverse_near_te": "False"})
    rows = [dict(**s, panels=160, converged=True, upper_te=False, lower_te=False,
                 cd_zero=0.012, cd=0.012) for s in inputs]
    return job, rows


@pytest.mark.parametrize("inner, outer, expected", [
    (0.018, 0.008, -0.0015),  # An unweighted mean would give the opposite sign.
    (0.006, 0.016, 0.0015),
    (0.018, 0.010, 0.0),
])
def test_signed_area_weighted_drag(wing, inner, outer, expected):
    job, rows = wing
    assert [s["weight"] for s in rows] == pytest.approx([0.25, 0.75])
    rows[0]["cd"], rows[1]["cd"] = inner, outer
    result = compare.scenario(job, rows)
    assert result["delta_cd"] == pytest.approx(expected)
    assert result["cd"] == pytest.approx(0.03 + expected)
    # Independent arithmetic with the fixed mission assumptions.
    drag = 0.5 * 1.225 * 18**2 * 0.6 * (0.03 + expected)
    power = drag * 18 / 0.70 + 12
    assert result["power"] == pytest.approx(power)
    assert result["range_km"] == pytest.approx(3.6 * 18 * 168 / power)


@pytest.mark.parametrize("failed_cl", [0.6, 0.0], ids=["loaded", "zero-lift"])
def test_exhausted_pair_withholds_aircraft_result(wing, monkeypatch, failed_cl):
    job, rows = wing
    calls = []

    def solve(folder, reynolds, cl, panels):
        calls.append((panels, cl))
        if cl == failed_cl:
            raise ValueError("nonconvergence")
        return dict(cd=0.009, rms=1e-6)

    monkeypatch.setattr(xfoil, "solve", solve)
    peak, other = job["strips"][0], rows[1]
    pair = xfoil.pair(None, peak["re"], peak["cl"])
    targets = [0.6] if failed_cl else [0.6, 0.0]
    assert calls == [(n, cl) for n in (160, 200) for cl in targets]
    assert pair["converged"] is False and pair["panels"] is None
    assert pair["failures"].count("nonconvergence") == 2
    assert {"cd", "cd_zero", "delta_cd"}.isdisjoint(pair)

    other.update(lower_te=True, upper_te=True, cd=0.018)
    result = compare.scenario(job, [{**peak, **pair}, other])
    assert result["complete"] is False and result["failed_pairs"] == 1
    assert result["peak_te"] is None and result["flow_review"] == "inconclusive"
    assert result["observed_te_area"] == pytest.approx(0.75)
    assert result["v1_range_km"] == job["case"]["range_km"]
    assert {"cd", "delta_cd", "ld", "range_km", "delta_km", "power",
            "screen_with_new_power"}.isdisjoint(result)


def test_missing_or_reordered_strip_is_rejected(wing):
    job, rows = wing
    with pytest.raises(ValueError, match="Missing or extra strip"):
        compare.scenario(job, rows[:1])
    with pytest.raises(ValueError, match="Strip inputs"):
        compare.scenario(job, rows[::-1])


def candidate(name, mass, original, adjusted, *, method="lhs", speed=18, passes=True):
    complete = adjusted is not None
    return dict(id=name, method=method, speed=speed, mass=mass, complete=complete,
                v1_range_km=original, range_km=adjusted, v1_feasible=True,
                screen_with_new_power=passes if complete else None,
                delta_km=adjusted-original if complete else None,
                flow_review="no flag" if complete else "inconclusive",
                failed_pairs=int(not complete), retries=int(not complete))


def test_common_subset_ranks_and_frontiers():
    # The incomplete aircraft would win both original objectives if it leaked in.
    cases = pd.DataFrame([
        candidate("heavy", 5, 120, 105),
        candidate("missing", 2, 200, None),
        candidate("light", 3, 100, 110),
        candidate("middle", 4, 115, 115, passes=False),
        candidate("other speed", 3, 250, 250, speed=15),
        candidate("other method", 3, 240, 240, method="nsga2"),
        candidate("pilot", 3, 230, 230, method="pilot"),
    ]).set_index("id")
    reports = {(g["method"], g["speed"]): g for g in compare.compare(cases)}
    subset = cases.loc[["light", "middle", "heavy"]]
    assert subset.v1_rank.tolist() == [3, 2, 1]
    assert subset["rank"].tolist() == [2, 1, 3]
    assert subset.v1_front.tolist() == [True, True, True]
    assert subset.front.tolist() == [True, False, False]
    columns = ["v1_rank", "rank", "v1_front", "front"]
    assert cases.loc[["missing", "pilot"], columns].isna().all().all()
    assert cases.loc[["other speed", "other method"], columns[:2]].eq(1).all().all()
    report = reports["lhs", 18]
    assert report["cases"] == 4 and report["complete"] == 3
    assert report["inconclusive"] == 1 and report["changed_screen"] == 1
    assert report["rank_changes"] == 3 and report["changed_front"] == 2
    assert report["mean_delta_km"] == pytest.approx(-5 / 3)


def test_entirely_incomplete_group_has_no_performance_statistics():
    cases = pd.DataFrame([candidate("missing", 3, 150, None)])
    report, = compare.compare(cases)
    assert report["complete"] == 0 and report["inconclusive"] == 1
    assert {"mean_delta_km", "rank_changes", "v1_front", "front"}.isdisjoint(report)
