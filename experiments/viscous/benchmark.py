"""Recheck the retained pilot and finalist strips without writing into release v1."""

import argparse
import csv
import hashlib
import json
import math
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from src.geometry import CFG, ROOT, SPEEDS
from . import xfoil

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
MANIFEST = ROOT / "release/manifest.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows):
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("x", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def wing_strips(text, speed, area):
    """Parse surface 1 only. The reflected wing has identical loading at trim."""
    wing = text.split("Surface # 2")[0]
    if not re.search(r"Surface # 1\s+wing\s", wing):
        raise ValueError("Expected AVL wing first")
    if not re.search(r"j\s+Xle\s+Yle\s+Zle\s+Chord\s+Area\s+c_cl\s+ai\s+cl_norm\s+cl\s", wing):
        raise ValueError("Unexpected AVL columns")
    strips = []
    for line in wing.splitlines():
        t = line.split()
        if not t or not t[0].isdigit():
            continue
        number = int(t[0])
        y, chord, da, cl = map(float, (t[2], t[4], t[5], t[9]))
        if (number != len(strips) + 1 or not all(map(math.isfinite, (y, chord, da, cl)))
                or min(y, chord, da) <= 0):
            raise ValueError("Invalid AVL strip")
        strips.append(dict(strip=number, y_m=y, chord_m=chord, area_m2=da, cl=cl,
                           re=round(CFG["rho"] * speed * chord / CFG["mu"])))
    total = sum(s["area_m2"] for s in strips)
    if len(strips) != CFG["meshes"]["medium"][1] or not math.isclose(2*total, area, rel_tol=0.015):
        raise ValueError("Incomplete semispan or inconsistent wing area")
    for s in strips:
        s["weight"] = s["area_m2"] / total
    return strips


def inputs():
    hashes = json.loads(MANIFEST.read_text())["files"]

    def checked(path):
        if sha(path) != hashes[path.relative_to(ROOT).as_posix()]:
            raise ValueError(f"Frozen input mismatch: {path}")
        return path

    checked(ROOT / "configs/aircraft.json")
    checked(ROOT / "src/geometry.py")
    audit = read_csv(checked(ROOT / "reports/sections/strip-audit.csv"))
    verified = read_csv(checked(ROOT / "study/verified.csv"))
    by_case = {(r["id"], int(r["speed"])): r for r in verified}
    seen = set()
    for old in audit:
        name, speed = old["id"], int(old["speed"])
        key = name, speed
        if key in seen or speed not in SPEEDS:
            raise ValueError(f"Duplicate or unexpected audit case {key}")
        seen.add(key)
        job = json.loads(checked(ROOT / "data/artifacts" / name / "result.json").read_text())
        design = job["task"]["design"]
        case = next(r for r in job["cases"] if r["speed"] == speed)
        path = ROOT / job["attempts"][-1]["logs"] / f"strip{speed}"
        strips = wing_strips(checked(path).read_text(), speed, design["area"])
        peak = max(strips, key=lambda s: abs(s["cl"]))
        if peak["re"] != int(old["re"]) or peak["cl"] != float(old["cl"]):
            raise ValueError(f"Peak strip differs from v1 at {key}")
        method = "pilot" if name.startswith("pilot") else by_case[key]["method"]
        if method != "pilot" and case["range_km"] != float(by_case[key]["range_km"]):
            raise ValueError(f"Verification mismatch at {key}")
        yield dict(id=name, speed=speed, method=method, design=design, case=case,
                   peak=peak["strip"], audit=old, strips=strips)
    if len(seen) != 156 or not set(by_case) <= seen:
        raise ValueError("Incomplete audit cohort")


def run(out, workers):
    jobs = list(inputs())
    strips = [dict(id=j["id"], speed=j["speed"], **s) for j in jobs for s in j["strips"]]
    out.mkdir(parents=True, exist_ok=False)
    scratch = out / "work"
    scratch.mkdir()
    keys = list(dict.fromkeys((s["re"], s["cl"]) for s in strips))
    points = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for i, result in enumerate(pool.map(lambda k: xfoil.pair(scratch, *k), keys), 1):
            points[keys[i-1]] = result
            if i % 250 == 0:
                print(f"{i}/{len(keys)} pairs", flush=True)
    scratch.rmdir()
    for s in strips:
        s.update(points[s["re"], s["cl"]])
    write_csv(out / "strips.csv", strips)
    meta = dict(protocol="wing-delta-1", airfoil="NACA 2412", panels=xfoil.PANELS,
                pairs=len(keys), cases=len(jobs), source_manifest=sha(MANIFEST),
                xfoil_sha256=sha(xfoil.EXE), strips_sha256=sha(out / "strips.csv"),
                code={p.name: sha(p) for p in (HERE / "benchmark.py", HERE / "xfoil.py")})
    (out / "run.json").write_text(json.dumps(meta, indent=2))
    print(f"{sum(s['converged'] for s in strips)}/{len(strips)} usable strips in {out}")


def run_path(name):
    if not re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_-]{0,48}", name):
        raise ValueError("Use a simple run name")
    return RESULTS / name


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", help="New directory under experiments/viscous/results")
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 9))
    args = parser.parse_args()
    run(run_path(args.name), args.workers)
