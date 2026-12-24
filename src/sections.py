"""Audit most heavily loaded retained pilot wing strips at matched section Re and cl."""

import csv, json, re, subprocess
from .geometry import CFG, ROOT, SPEEDS
from .data import DATA


def main():
    out = ROOT / "reports/sections"
    out.mkdir(exist_ok=True)
    results = []
    pilots = [f"pilot{i:03}" for i in range(12)]
    winners = (
        [t["id"] for t in json.loads((DATA / "verification.json").read_text())]
        if (DATA / "verification.json").exists()
        else []
    )
    for name in pilots + winners:
        job = json.loads((DATA / "artifacts" / name / "result.json").read_text())
        for v in SPEEDS:
            lines = (
                (ROOT / job["attempts"][-1]["logs"] / f"strip{v}")
                .read_text()
                .split("Surface # 2")[0]
            )
            rows = [r.split() for r in lines.splitlines() if re.match(r"^\s*\d+\s+[-0-9.]", r)]
            peak = max(rows, key=lambda r: abs(float(r[9])))
            cl = float(peak[9])
            reynolds = round(CFG["rho"] * v * float(peak[4]) / CFG["mu"])
            file = out / f"{name}-{v}.dat"
            # XFOIL prompts for overwrite, so direct each run to a new temporary name.
            tmp = out / (file.stem + "-new.dat")
            cmd = f"plop\ng\n\nnaca 2412\noper\nvisc {reynolds}\niter 120\ncl {cl}\ndump {tmp.name}\n\nquit\n"
            p = subprocess.run(
                [str(ROOT / "tools/xfoil.exe")],
                input=cmd,
                cwd=out,
                capture_output=True,
                timeout=20,
                text=True,
                errors="replace",
            )
            residuals = re.findall(r"rms:\s+([0-9.E+-]+)", p.stdout)
            converged = (
                p.returncode == 0
                and bool(residuals)
                and float(residuals[-1]) < 1e-4
                and "VISCAL:  Convergence failed" not in p.stdout
                and tmp.exists()
            )
            result = dict(
                id=name,
                speed=v,
                cl=cl,
                re=reynolds,
                converged=converged,
                negative_cf_fraction=None,
                reverse_near_te=None,
            )
            if tmp.exists():
                tmp.replace(file)
            if converged:
                vals = [l.split() for l in file.read_text().splitlines()[1:] if len(l.split()) >= 8]
                cf = [(float(t[1]), float(t[6])) for t in vals if 0 <= float(t[1]) <= 1]
                result.update(
                    negative_cf_fraction=sum(c < 0 for x, c in cf) / len(cf),
                    reverse_near_te=any(x > 0.95 and c < 0 for x, c in cf),
                )
            results.append(result)
    with (out / "strip-audit.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0]))
        w.writeheader()
        w.writerows(results)


if __name__ == "__main__":
    main()
