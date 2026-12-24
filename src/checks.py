"""Reconcile the pilots, an isolated clean wing, and perturbed mission assumptions."""

import json, math
import pandas as pd
import numpy as np
from .analysis import execute, SLOPES
from .models import reference
from .geometry import ROOT, CFG, EXAMPLE, energy, finish
from .data import DATA, run

OUT = ROOT / "reports"


def clean_wing():
    folder = OUT / "clean-wing"
    folder.mkdir(exist_ok=True)
    result = []
    for ar in [6, 9, 12]:
        span = math.sqrt(0.6 * ar)
        chord = 0.6 / span
        (folder / "aircraft.avl").write_text(f"""Rectangular
0
0 0 0
.6 {chord} {span}
0 0 0
SURFACE
Main
6 1 24 1
YDUPLICATE
0
SECTION
0 0 0 {chord} 0
CONTROL
elevator 1 0.7 0 0 0 1
SECTION
0 {span / 2} 0 {chord} 0
CONTROL
elevator 1 0.7 0 0 0 1
""")
        a, b, c = execute("a a 2\nx\na a 4\nx\na c 0.4\nx\n", folder, f"ar{ar}")
        result.append(
            dict(
                ar=ar,
                slope=(b["CLtot"] - a["CLtot"]) / math.radians(2),
                estimate=2 * math.pi * ar / (ar + 2),
                induced=c["CDff"],
                ideal=0.4**2 / (math.pi * ar),
            )
        )
    return result


def pilot(folder):
    data = pd.read_parquet(folder / "cases.parquet")
    runs = pd.read_json(folder / "runs.jsonl", lines=True)
    p = data[data.split == "pilot"].set_index("case_id")
    checks = {}
    for tag in ("coarse", "fine", "half", "double"):
        c = data[data.split == tag]
        ref = p.loc[c.case_id.str.replace(tag, "pilot")].reset_index()
        checks[tag] = dict(
            n=len(c),
            max_ld_fraction=float(abs(c.ld.to_numpy() / ref.ld - 1).max()),
            max_sm=float(abs(c.sm.to_numpy() - ref.sm).max()),
            sign_changes={k: int((ref[k] * c[k].to_numpy() < 0).sum()) for k in SLOPES},
        )
    checks["native_max_error"] = dict(
        zip(SLOPES, np.max(abs(np.stack(p.native) - p[SLOPES].to_numpy()), axis=0).tolist())
    )
    checks.update(
        count=len(p),
        max_lift_res=float(p.lift_res.abs().max()),
        max_pitch_res=float(p.cm_res.abs().max()),
        symmetry=float(p.symmetry.max()),
        mean_seconds=float(runs[runs.design_id.str.startswith("pilot")].seconds.mean()),
        max_temp_bytes=int(runs.bytes.max()),
        feasible=int(p.feasible.sum()),
        envelope=p[["cg_mac", "re", "alpha", "elevator", "sm", "cl", "peak_section_cl"]]
        .agg(["min", "max", "median"])
        .to_dict(),
    )
    return checks


def sensitivity():
    designs = [
        EXAMPLE,
        dict(EXAMPLE, ar=11.0, station=0.26),
        dict(EXAMPLE, area=0.5, battery=1.55, station=0.22),
        dict(EXAMPLE, ar=7.0, station=0.34),
    ]
    tasks = []
    for i, d in enumerate(designs):
        for tag, options in [
            ("base", {}),
            ("mass", {"scale": 1.2}),
            ("cg", {"cg_shift": 0.02}),
            ("joint", {"scale": 1.2, "cg_shift": 0.02}),
        ]:
            tasks.append(
                dict(id=f"scenario{i}{tag}", design=d, options=dict(speeds=[18], **options))
            )
    run(tasks, "sensitivity", 4)
    rows = []
    for i, d in enumerate(designs):
        for tag in ("base", "mass", "cg", "drag", "efficiency", "energy", "joint"):
            source = tag if tag in ("mass", "cg", "joint") else "base"
            r = json.loads((DATA / f"artifacts/scenario{i}{source}/result.json").read_text())[
                "cases"
            ][0]
            if tag in ("drag", "joint"):
                r["cd"] += 0.15 * r["cd0"]
            finish(d, r)
            r.update(
                energy(
                    d,
                    18,
                    r["cd"],
                    r["weight"],
                    0.60 if tag in ("efficiency", "joint") else 0.70,
                    0.90 if tag in ("energy", "joint") else 1,
                )
            )
            r["feasible"] = r["feasible"] and r["power"] <= CFG["limit_w"]
            rows.append(
                dict(
                    case=i,
                    scenario=tag,
                    **d,
                    **{
                        k: r[k] for k in ("mass", "sm", "cg", "power", "ld", "range_km", "feasible")
                    },
                )
            )
    table = pd.DataFrame(rows)
    table["rank"] = table.groupby("scenario").range_km.rank(ascending=False)
    table.to_csv(OUT / "sensitivity.csv", index=False)


if __name__ == "__main__":
    results = dict(
        original=pilot(OUT / "original-pilot"), final=pilot(DATA / "pilot"), wing=clean_wing()
    )
    (OUT / "reference.json").write_text(json.dumps(results, indent=2))
    example = reference(EXAMPLE, 18)
    rejected = json.loads((DATA / "artifacts/d00172/result.json").read_text())["task"]["design"]
    (OUT / "rejected-example.json").write_text(
        json.dumps(dict(design=rejected, speed=15, reference=reference(rejected, 15)), indent=2)
    )
    (OUT / "example.json").write_text(
        json.dumps(
            dict(template=CFG["template"], design=EXAMPLE, speed=18, reference=example), indent=2
        )
    )
    sensitivity()
