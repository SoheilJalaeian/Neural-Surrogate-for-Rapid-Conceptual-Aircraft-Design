"""AVL operating points with OpenVSP component drag, in an isolated working directory."""

import math, re, subprocess
from pathlib import Path
from .geometry import CFG, ROOT, SPEEDS, geometry, balance, flight, finish, validate

AVL = ROOT / "tools/avl352.exe"
SLOPES = ["cl_a", "cm_a", "roll_b", "cn_b"]


def deck(d, g, m, mesh):
    chord, wing, tail = CFG["meshes"][mesh]
    w = g["wing"]
    lines = [
        "Aft tail",
        "0",
        "0 0 0",
        f"{d['area']} {w['mac']} {w['span']}",
        f"{m['cg']} 0 0",
    ]
    for key in ("wing", "tail", "fin"):
        p = g[key]
        main = key == "wing"
        n = wing if main else tail
        lines += ["SURFACE", key, f"{chord} 1 {n} 1"]
        if key != "fin":
            lines += ["YDUPLICATE", "0"]
        for tip in (False, True):
            x, z, c = (
                (p["xt"], p["zt"], p["tip"]) if tip else (p["x"], p["z"], p["root"])
            )
            y = p["span"] / 2 if tip and key != "fin" else 0
            angle = (2 + tip * d["twist"]) if main else 0
            lines += [
                "SECTION",
                f"{x} {y} {z} {c} {angle}",
                "NACA",
                "2412" if main else "0012",
            ]
            if key == "tail":
                lines += ["CONTROL", f"elevator 1 {CFG['elevator_hinge']} 0 0 0 1"]
    return "\n".join(lines) + "\n"


def execute(commands, folder, log):
    inputs = (
        "plop\ng\n\nload aircraft.avl\noper\no\ncc 0.10\ncw 0.35\n\n"
        + commands
        + "\nquit\n"
    )
    res = subprocess.run(
        [str(AVL)],
        input=inputs,
        text=True,
        encoding="ascii",
        errors="replace",
        capture_output=True,
        cwd=folder,
        timeout=30,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    (folder / (log + ".log")).write_text(inputs + res.stdout + res.stderr)
    res.check_returncode()
    cases = []
    for part in res.stdout.split("iter d(alpha)")[1:]:
        block = part.split("Operation of run case")[0]
        if "Standard axis orientation,  X fwd, Z down" not in block:
            raise ValueError("AVL axis or convergence error")
        values = dict(re.findall(r"\b(\w+)\s*=\s*([-+0-9.E]+)", block))
        r = {
            k: float(values[k])
            for k in (
                "Alpha",
                "Beta",
                "elevator",
                "CLtot",
                "CDff",
                "CDind",
                "Cmtot",
                "Cltot",
                "Cntot",
                "CYtot",
                "Vortices",
            )
        }
        r["iterations"] = len(re.findall(r"(?m)^\s*\d+ +[-+.\d]+E", block))
        if not all(map(math.isfinite, r.values())):
            raise ArithmeticError("Nonfinite forces")
        cases.append(r)
    if len(cases) != commands.count("\nx\n"):
        raise ArithmeticError("Missing AVL cases")
    return cases


def loading(path, v):
    rows = [
        line.split()
        for line in path.read_text().splitlines()
        if re.match(r"^\s*\d+\s+[-0-9.]", line)
    ]
    if not rows:
        raise ValueError("Missing strip loading")
    # Conservative screening proxy. Not an experimentally measured stall polar.
    sections = [
        (float(row[4]) * CFG["rho"] * v / CFG["mu"], abs(float(row[9]))) for row in rows
    ]
    return dict(
        min_re=min(x for x, y in sections),
        peak_section_cl=max(y for x, y in sections),
        suspect_flow=any(
            x < 50000 or y > min(1.0, 0.65 + 0.35 * (x - 50000) / 200000)
            for x, y in sections
        ),
    )


def solve(
    d,
    folder,
    mesh="medium",
    speeds=SPEEDS,
    step=CFG["step_deg"],
    scale=1.0,
    cg_shift=0.0,
    native=False,
):
    from .openvsp import build, parasite

    validate(d, speeds[0], CFG["template"])
    g = geometry(d)
    m = balance(d, g, scale)
    m["cg"] += cg_shift
    m["cg_mac"] += cg_shift / g["wing"]["mac"]
    dims = build(d)
    for k, p in dims.items():
        if (
            abs(p["TotalProjectedSpan"] - g[k]["span"]) > 1e-5
            or abs(p["MAC"] - g[k]["mac"]) > 0.002
        ):
            raise ArithmeticError("OpenVSP dimension mismatch")
    (folder / "aircraft.avl").write_text(deck(d, g, m, mesh))
    states = [flight(d, g, m, v) for v in speeds]

    def mach(f):
        return f"m\nmn {f['mach']}\n\n"

    commands = ""
    for f in states:
        commands += mach(f) + f"a c {f['cl']}\nd1 pm 0\nx\nfs strip{f['speed']}\n"
        if native:
            commands += f"st native{f['speed']}\n"
    trims = execute(commands, folder, "trim")
    commands = ""
    for f, t in zip(states, trims):
        commands += mach(f)
        for da, db in [(step, 0), (-step, 0), (0, step), (0, -step)]:
            commands += f"a a {t['Alpha'] + da}\nb b {db}\nd1 d1 {t['elevator']}\nx\n"
    forces = execute(commands, folder, "slopes")
    results = []
    for j, (f, t) in enumerate(zip(states, trims)):
        v = f["speed"]
        a, b, c, e = forces[4 * j : 4 * j + 4]
        slopes = [
            (p[k] - q[k]) / (2 * math.radians(step))
            for p, q, k in [
                (a, b, "CLtot"),
                (a, b, "Cmtot"),
                (c, e, "Cltot"),
                (c, e, "Cntot"),
            ]
        ]
        if slopes[0] <= 0 or t["CDff"] <= 0:
            raise ArithmeticError("Nonphysical slope or drag")
        if any(abs(x["elevator"] - t["elevator"]) > 0.0001 for x in (a, b, c, e)):
            raise ValueError("Control drift")
        if abs(t["CLtot"] / f["cl"] - 1) > 0.005 or abs(t["Cmtot"]) > 0.001:
            raise ArithmeticError("Unconverged trim")
        pd = parasite(d, v, j == 0)
        cd0 = pd["Total_CD_Total"][0]
        if not (
            0 < cd0 < 0.2
            and len(pd["Comp_CD"]) == 4
            and abs(sum(pd["Comp_CD"]) - cd0) < 1e-7
            and abs(pd["Re_L"][0] - v * CFG["rho"] / CFG["mu"]) < 1
        ):
            raise ArithmeticError("Invalid parasite drag")
        alpha, delta = t["Alpha"], t["elevator"]
        extra = 0.0015 + 0.01 * math.radians(delta) ** 2
        low, high = CFG["alpha_deg"]
        invalid = not low <= alpha <= high or abs(delta) > CFG["elevator_deg"]
        r = dict(
            **m,
            **f,
            **loading(folder / f"strip{v}", v),
            **dict(zip(SLOPES, slopes)),
            span=g["wing"]["span"],
            alpha=alpha,
            elevator=delta,
            cd_i=t["CDff"],
            cd_near=t["CDind"],
            cd0=cd0,
            cd_extra=extra,
            cd=t["CDff"] + cd0 + extra,
            lift_res=t["CLtot"] / f["cl"] - 1,
            cm_res=t["Cmtot"],
            symmetry=max(abs(t[k]) for k in ("CYtot", "Cltot", "Cntot")),
            iterations=t["iterations"],
            panels=int(t["Vortices"]),
            no_trim=invalid,
            **{
                k: pd[k]
                for k in ("Comp_CD", "Comp_Cf", "Comp_FFOut", "Comp_Swet", "Comp_Re")
            },
        )
        if native:
            vals = dict(
                re.findall(
                    r"\b(CLa|Cma|Clb|Cnb)\s*=\s*([-+0-9.E]+)",
                    (folder / f"native{v}").read_text().split("Clb Cnr")[0],
                )
            )
            angle = math.radians(alpha)
            # Rotate stability-axis roll and yaw into body axes.
            x, y = float(vals["Clb"]), float(vals["Cnb"])
            r["native"] = [
                float(vals["CLa"]),
                float(vals["Cma"]),
                x * math.cos(angle) - y * math.sin(angle),
                y * math.cos(angle) + x * math.sin(angle),
            ]
        finish(d, r)
        r["status"] = (
            "no_trim"
            if invalid
            else "suspect_flow"
            if r["suspect_flow"]
            else "insufficient_power"
            if r["underpowered"]
            else "ok"
        )
        results.append(r)
    return results
