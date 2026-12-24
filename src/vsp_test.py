"""Independent VSPAERO trim probe using exported OpenVSP meshes."""

import json, re, subprocess, time, math, shutil
import numpy as np
from .geometry import ROOT
from .openvsp import VSP


def probe(folder):
    src = ROOT / "reports" / folder
    out = src / "independent"
    out.mkdir(exist_ok=True)
    for p in src.glob("concept.*"):
        if p.suffix in [".vspgeom", ".vkey", ".tag", ".taglist", ".csf", ".cuts"]:
            shutil.copyfile(p, out / p.name)
    deck = (src / "concept.vspaero").read_text()
    r = json.loads((src / "smoke.json").read_text())["avl"]
    start = time.perf_counter()
    records = []

    def evaluate(a, d, b=0, gain=-1):
        data = re.sub(r"(?m)^AoA = .*", f"AoA = {a}", deck)
        data = re.sub(r"(?m)^Beta = .*", f"Beta = {b}", data)
        data = re.sub(r"(?m)^1, 1\s*\n[^\n]+", f"1, {gain}\n{d}", data)
        (out / "concept.vspaero").write_text(data)
        with (out / "vsp.log").open("w") as f:
            subprocess.run(
                [str(VSP / "vspaero.exe"), "-omp", "2", "concept"],
                cwd=out,
                stdout=f,
                stderr=f,
                timeout=90,
                check=True,
            )
        lines = (out / "concept.polar").read_text().strip().splitlines()
        o = dict(zip(lines[-2].split(), map(float, lines[-1].split())))
        records.append(dict(a=float(a), d=float(d), b=b, gain=gain, **o))
        (out / "points.json").write_text(json.dumps(records, indent=2))
        print(folder, a, d, b, gain, o["CLi"], o["CMiy"], o["CMix"], flush=True)
        return np.array([o["CLi"] - r["cl"], o["CMiy"]])

    x = np.array([r["alpha"], r["elevator"]])
    neutral = evaluate(x[0], 0)
    alternatives = [(gain, evaluate(*x, gain=gain)) for gain in (1, -1)]
    gain, base = max(alternatives, key=lambda t: abs(t[1][1] - neutral[1]))
    direction = 1 if base[1] < neutral[1] else -1

    def point(x, beta=0):
        return evaluate(x[0], direction * x[1], beta, gain)

    initial = point(x)
    grad = np.column_stack([point(x + s) - initial for s in np.eye(2)])
    res = initial
    for _ in range(5):
        x -= np.linalg.solve(grad, res)
        res = point(x)
        if abs(res[0]) < 0.005 * r["cl"] and abs(res[1]) < 0.001:
            break
    trimmed = records[-1]
    for beta in [-0.5, 0.5]:
        point(x, beta)
    minus, plus = records[-2:]
    slopes = (point(x + [0.5, 0]) - point(x - [0.5, 0])) / math.radians(1)
    summary = dict(
        seconds=time.perf_counter() - start,
        gain=gain,
        direction=direction,
        trim=trimmed,
        residual=res.tolist(),
        sm=-slopes[1] / slopes[0],
        cl_a=slopes[0],
        cm_a=slopes[1],
        roll_b=-(plus["CMix"] - minus["CMix"]) / math.radians(1),
        cn_b=-(plus["CMiz"] - minus["CMiz"]) / math.radians(1),
    )
    (out / "summary.json").write_text(json.dumps(summary, indent=2))


if __name__ == "__main__":
    for folder in ("wing-check", "body-check"):
        probe(folder)
