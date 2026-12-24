"""Compare a recorded section run with v1 on a common set of aircraft."""

import argparse
import json
import math
from pathlib import Path

import pandas as pd

from src.geometry import CFG, energy
from .benchmark import MANIFEST, inputs, run_path, sha


def scenario(job, strips):
    case, design = job["case"], job["design"]
    if len(strips) != len(job["strips"]):
        raise ValueError("Missing or extra strip")
    for row, expected in zip(strips, job["strips"], strict=True):
        if any(not math.isclose(row[k], v, abs_tol=1e-12) for k, v in expected.items()):
            raise ValueError("Strip inputs do not match v1")
    successful = [s for s in strips if s["converged"] is True]
    peak = strips[job["peak"] - 1]
    complete = len(successful) == len(strips)
    flagged = [s for s in successful if s["upper_te"] or s["lower_te"]]
    audit = job["audit"]
    result = dict(
        id=job["id"], speed=job["speed"], method=job["method"], mass=case["mass"],
        v1_cd=case["cd"], v1_ld=case["ld"], v1_range_km=case["range_km"],
        v1_power=case["power"], v1_feasible=case["feasible"],
        v1_peak="inconclusive" if audit["converged"] != "True" else
                "flag" if audit["reverse_near_te"] == "True" else "no flag",
        peak_strip=job["peak"],
        peak_te=bool(peak["lower_te"] or peak["upper_te"]) if peak["converged"] else None,
        complete=complete, failed_pairs=len(strips)-len(successful),
        retries=sum(s["panels"] != 160 for s in strips),
        upper_te_count=sum(s["upper_te"] for s in successful),
        lower_te_count=sum(s["lower_te"] for s in successful),
        observed_te_area=sum(s["weight"] for s in flagged),
        flow_review="inconclusive" if not complete else "flag" if flagged else "no flag",
    )
    if not complete:
        return result
    # The v1 OpenVSP wing drag stays in place. Only the signed change in
    # section drag relative to zero lift at the same Re is added.
    delta = math.fsum(s["weight"] * (s["cd"] - s["cd_zero"]) for s in strips)
    cd = case["cd"] + delta
    if not math.isfinite(cd) or cd <= 0:
        raise ValueError("Invalid scenario drag")
    perf = energy(design, job["speed"], cd, case["weight"])
    other_limits = all(k == "power" or val >= 0 for k, val in case["margins"].items())
    passed = (other_limits and case["cn_b"] > 0 and not case["no_trim"]
              and not case["suspect_flow"] and perf["power"] <= CFG["limit_w"])
    result.update(delta_cd=delta, cd=cd, ld=perf["ld"], power=perf["power"],
                  range_km=perf["range_km"], delta_km=perf["range_km"]-case["range_km"],
                  screen_with_new_power=passed)
    return result


def frontier(group, column):
    ordered = group.sort_values(["mass", column], ascending=[True, False])
    return ordered[column] > ordered[column].cummax().shift(fill_value=-math.inf)


def compare(cases):
    """Ranks and fronts are conditional on complete pairs in both scenarios."""
    groups = []
    for (method, speed), group in cases.groupby(["method", "speed"]):
        valid = group[group.complete]
        report = dict(method=method, speed=int(speed), cases=len(group), complete=len(valid),
                      flags=int(group.flow_review.eq("flag").sum()),
                      inconclusive=int((~group.complete).sum()),
                      failed_pairs=int(group.failed_pairs.sum()), retries=int(group.retries.sum()))
        if not valid.empty:
            delta = valid.delta_km
            report.update(mean_delta_km=float(delta.mean()), min_delta_km=float(delta.min()),
                          max_delta_km=float(delta.max()),
                          changed_screen=int(valid.v1_feasible.ne(valid.screen_with_new_power).sum()))
        if method != "pilot" and not valid.empty:
            for prefix in ("v1_", ""):
                column = prefix + "range_km"
                cases.loc[valid.index, prefix+"rank"] = valid[column].rank(ascending=False)
                eligible = valid[valid["v1_feasible" if prefix else "screen_with_new_power"].eq(True)]
                cases.loc[valid.index, prefix+"front"] = False
                cases.loc[eligible.index, prefix+"front"] = frontier(eligible, column)
            subset = cases.loc[valid.index]
            report.update(rank_changes=int(subset.v1_rank.ne(subset["rank"]).sum()),
                          v1_front=int(subset.v1_front.sum()), front=int(subset.front.sum()),
                          changed_front=int(subset.v1_front.ne(subset.front).sum()))
        groups.append(report)
    return groups


def summarize(out):
    meta = json.loads((out / "run.json").read_text())
    if (meta["protocol"] != "wing-delta-1" or meta["source_manifest"] != sha(MANIFEST)
            or meta["strips_sha256"] != sha(out / "strips.csv")):
        raise ValueError("Mismatched run or source")
    strips = pd.read_csv(out / "strips.csv", float_precision="round_trip")
    grouped = {key: g.to_dict("records") for key, g in strips.groupby(["id", "speed"])}
    rows = [scenario(j, grouped.pop((j["id"], j["speed"]))) for j in inputs()]
    if grouped or len(rows) != meta["cases"]:
        raise ValueError("Unexpected cohort")
    cases = pd.DataFrame(rows)
    groups = compare(cases)
    summary = dict(protocol=meta["protocol"], run_sha256=sha(out / "run.json"),
                   analysis_sha256=sha(Path(__file__)), groups=groups)
    cases.to_csv(out / "cases.csv", index=False, mode="x")
    with (out / "summary.json").open("x") as f:
        json.dump(summary, f, indent=2, allow_nan=False)
    print(pd.DataFrame(groups).round(3).to_string(index=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    summarize(run_path(parser.parse_args().name))
