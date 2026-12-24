"""Independent panel sensitivity check and recovery of incomplete baseline pairs."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import xfoil
from .benchmark import MANIFEST, inputs, read_csv, run_path, sha, write_csv
from .compare import summarize

FINE = (240, 280)


def check(row, scratch):
    re, cl = int(row["re"]), float(row["cl"])
    log = {k: row[k] for k in ("id", "speed", "strip", "re", "cl", "panels", "delta_cd")}
    original = row["converged"] == "True"
    log["original_te"] = ("True" in (row["upper_te"], row["lower_te"])) if original else None
    # Evaluate both resolutions even if the first succeeds. Only fill missing
    # pairs, taking the first complete pair in the predeclared order.
    recovered = None
    failures = [row["failures"]]
    for n in FINE:
        try:
            point = xfoil.solve(scratch, re, cl, n)
            zero = xfoil.solve(scratch, re, 0.0, n)
        except ValueError as exc:
            log[f"status_{n}"] = str(exc)
            failures.append(f"{n}: {exc}")
            continue
        delta = point["cd"] - zero["cd"]
        log[f"status_{n}"] = "ok"
        log[f"delta_cd_{n}"] = delta
        log[f"te_{n}"] = point["lower_te"] or point["upper_te"]
        if not original and recovered is None:
            recovered = dict(**point, converged=True, panels=n, cd_zero=zero["cd"],
                             zero_rms=zero["rms"], delta_cd=delta, failures=" | ".join(failures))
    if not original:
        row.update(recovered or {"failures": " | ".join(failures)})
    return log


def refine(source, out):
    meta = json.loads((source / "run.json").read_text())
    if (meta["panels"] != list(xfoil.PANELS) or meta["source_manifest"] != sha(MANIFEST)
            or meta["strips_sha256"] != sha(source / "strips.csv")
            or meta["xfoil_sha256"] != sha(xfoil.EXE)
            or meta["code"]["xfoil.py"] != sha(Path(xfoil.__file__))):
        raise ValueError("Incompatible baseline")
    peaks = {(j["id"], j["speed"], j["peak"]) for j in inputs()
             if j["method"] != "pilot" and j["speed"] == 18}
    rows = read_csv(source / "strips.csv")
    todo = [r for r in rows if r["converged"] != "True"
            or (r["id"], int(r["speed"]), int(r["strip"])) in peaks]
    out.mkdir(parents=True, exist_ok=False)
    scratch = out / "work"
    scratch.mkdir()
    with ThreadPoolExecutor(max_workers=4) as pool:
        checks = list(pool.map(lambda r: check(r, scratch), todo))
    scratch.rmdir()
    write_csv(out / "panels.csv", checks)
    write_csv(out / "strips.csv", rows)
    meta["code"]["refine.py"] = sha(Path(__file__))
    meta.update(panels=[*xfoil.PANELS, *FINE], parent_sha256=sha(source / "run.json"),
                panels_sha256=sha(out / "panels.csv"), strips_sha256=sha(out / "strips.csv"))
    (out / "run.json").write_text(json.dumps(meta, indent=2))
    summarize(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("name")
    args = parser.parse_args()
    refine(run_path(args.source), run_path(args.name))
