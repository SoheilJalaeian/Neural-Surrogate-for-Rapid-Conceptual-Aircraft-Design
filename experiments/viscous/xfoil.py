"""Isolated NACA 2412 section solves for the low-Reynolds-number experiment."""

import math
import re
import shutil
import subprocess
from pathlib import Path
from uuid import uuid4

from src.geometry import ROOT

EXE = ROOT / "tools/xfoil.exe"
PANELS = (160, 200)


def surface_metrics(dump: str, panels: int):
    """Separate upper and lower surfaces at the nose and discard wake rows."""
    lines = dump.splitlines()
    if not lines or lines[0].split()[1:8] != ["s", "x", "y", "Ue/Vinf", "Dstar", "Theta", "Cf"]:
        raise ValueError("Unexpected dump header")
    points = []
    for line in lines[1 : panels + 1]:
        fields = line.split()
        if len(fields) < 8:
            raise ValueError("Malformed boundary layer")
        x, cf = float(fields[1]), float(fields[6])
        if not (-0.01 <= x <= 1.001 and math.isfinite(cf)):
            raise ValueError("Invalid surface data")
        points.append((x, cf))
    if len(points) != panels or min(points[0][0], points[-1][0]) < 0.999:
        raise ValueError("Incomplete surface")
    nose = min(range(panels), key=lambda i: points[i][0])
    if points[nose][0] > 0.01:
        raise ValueError("Missing leading edge")
    result = {}
    for side, pts in (("upper", points[: nose + 1]), ("lower", points[nose:])):
        # Integrate the chordwise extent with negative Cf, linearly locating
        # zero crossings. Count disconnected regions without bridging gaps.
        extent = 0.0
        for (x, a), (y, b) in zip(pts, pts[1:]):
            dx = abs(y - x)
            if a < 0 and b < 0:
                extent += dx
            elif min(a, b) < 0:
                extent += dx * (-min(a, b)) / abs(a - b)
        result[side + "_negative_chord"] = extent
        result[side + "_te"] = any(x > 0.95 and cf < 0 for x, cf in pts)
    return result


def parse(stdout: str, polar: str, dump: str, target: float, panels: int):
    residuals = re.findall(r"rms:\s+([0-9.E+-]+)", stdout)
    if (not residuals or re.search(r"VISCAL:\s+Convergence failed", stdout)
            or not 0 <= float(residuals[-1]) < 1e-4):
        raise ValueError("nonconvergence")
    rows = [s.split() for s in polar.splitlines() if re.match(r"^\s*[-+]?\d+\.\d+\s", s)]
    if len(rows) != 1 or len(rows[0]) != 7 or "NACA 2412" not in polar:
        raise ValueError("Missing or ambiguous polar")
    values = list(map(float, rows[0]))
    alpha, cl, cd, _, _, top, bottom = values
    if not (all(map(math.isfinite, values)) and abs(cl - target) <= 0.0001
            and cd > 0 and 0 <= top <= 1 and 0 <= bottom <= 1):
        raise ValueError("Invalid polar values")
    return dict(alpha=alpha, cd=cd, top_xtr=top, bottom_xtr=bottom,
                rms=float(residuals[-1]), **surface_metrics(dump, panels))


def solve(folder: Path, reynolds: int, cl: float, panels: int):
    # A fresh process and directory for each point prevent stale polars and
    # XFOIL boundary-layer history from coupling the two sides of a pair.
    path = folder / uuid4().hex
    path.mkdir()
    repanel = "" if panels == 160 else f"ppar\nn {panels}\n\n\n"
    command = (f"plop\ng\n\nnaca 2412\n{repanel}oper\nvisc {reynolds}\niter 120\n"
               f"pacc\npolar\n\ncl {cl:.4f}\ndump bl\npacc\n\nquit\n")
    try:
        try:
            proc = subprocess.run(
                [str(EXE)], input=command, text=True, capture_output=True, errors="replace",
                cwd=path, timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired as exc:
            raise ValueError("timeout") from exc
        if proc.returncode:
            raise ValueError(f"exit {proc.returncode}")
        if not (path / "polar").exists() or not (path / "bl").exists():
            raise ValueError("missing output")
        return parse(proc.stdout, (path / "polar").read_text(), (path / "bl").read_text(), cl, panels)
    finally:
        shutil.rmtree(path)


def pair(folder, reynolds, cl):
    failures = []
    for panels in PANELS:
        try:
            point = solve(folder, reynolds, cl, panels)
            zero = solve(folder, reynolds, 0.0, panels)
        except ValueError as exc:
            failures.append(f"{panels}: {exc}")
            continue
        return dict(converged=True, panels=panels, failures=" | ".join(failures),
                    **point, cd_zero=zero["cd"], zero_rms=zero["rms"],
                    delta_cd=point["cd"] - zero["cd"])
    return dict(converged=False, panels=None, failures=" | ".join(failures))
