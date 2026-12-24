"""SI dimensions, x aft of the wing mean quarter chord, z up."""

import json, math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / "configs/aircraft.json").read_text())
BOUNDS = CFG["bounds"]
KEYS = list(BOUNDS)
SPEEDS = CFG["speeds"]
EXAMPLE = CFG["example"]


def validate(d, speed, template):
    if template != CFG["template"] or speed not in SPEEDS:
        raise ValueError("Unsupported template or cruise speed")
    if set(d) != set(BOUNDS):
        raise ValueError("Expected exactly the eleven aft-tail parameters")
    for key, (low, high) in BOUNDS.items():
        if (
            isinstance(d[key], bool)
            or not isinstance(d[key], (float, int))
            or not low <= d[key] <= high
        ):
            raise ValueError(f"{key} must be between {low} and {high}")


def challenge(d):
    return d["ar"] >= 11 and d["arm"] <= 0.78


def surface(area, span, taper, sweep, ac, z, dihedral=0, fin=False):
    half = span if fin else span / 2
    root = 2 * area / span / (1 + taper)
    tip = root * taper
    ymac = half * (1 + 2 * taper) / (3 * (1 + taper))
    mac = 2 * root / 3 * (1 + taper + taper * taper) / (1 + taper)
    dx = math.tan(math.radians(sweep))
    return dict(
        span=span,
        area=area,
        root=root,
        tip=tip,
        mac=mac,
        x_mac=ac - 0.25 * mac,
        x=ac - ymac * dx - 0.25 * root,
        xt=ac + (half - ymac) * dx - 0.25 * tip,
        z=z,
        zt=z + (half if fin else half * math.tan(math.radians(dihedral))),
        sweep=sweep,
        dihedral=dihedral,
    )


def geometry(d):
    s, b, l = d["area"], math.sqrt(d["area"] * d["ar"]), d["arm"]
    w = surface(s, b, d["taper"], d["sweep"], 0, 0, d["dihedral"])
    sh, sv = d["vh"] * s * w["mac"] / l, d["vv"] * s * b / l
    h = surface(sh, math.sqrt(sh * 4), 0.7, 4, l, 0.10)
    f = surface(sv, math.sqrt(sv * 1.6), 0.6, 18, l, 0, fin=True)
    if max(w["x"] + w["root"], w["xt"] + w["tip"]) >= min(h["x"], f["x"]):
        raise ValueError("Wing and tail overlap")
    lo, hi = CFG["rail"]
    if (
        lo - 0.10 < CFG["nose"]
        or hi + 0.10 >= h["x"]
        or not 0 < CFG["elevator_hinge"] < 1
    ):
        raise ValueError("Invalid rail or control geometry")
    return {"wing": w, "tail": h, "fin": f, "length": l + 0.23 - CFG["nose"]}


def balance(d, g, scale=1):
    # Noth all-sample structural estimate, newtons converted to kg
    structure = scale * 5.58 * d["area"] ** 1.59 * d["ar"] ** 0.71 / CFG["g"]
    mac = g["wing"]["mac"]
    lo, hi = CFG["rail"]
    items = dict(
        **CFG["fixed_kg_m"],
        wing=(0.55 * structure, 0.15 * mac),
        tail=(0.11 * structure, d["arm"]),
        body=(0.34 * structure, 0.14),
        battery=(d["battery"], lo + (hi - lo) * d["station"]),
    )
    mass = sum(m for m, x in items.values())
    cg = sum(m * x for m, x in items.values()) / mass
    return dict(
        mass=mass,
        weight=mass * CFG["g"],
        cg=cg,
        cg_mac=0.25 + cg / mac,
        **{k + "_kg": m for k, (m, x) in items.items()},
        **{k + "_m": x for k, (m, x) in items.items()},
    )


def flight(d, g, m, v):
    q = 0.5 * CFG["rho"] * v * v
    return dict(
        speed=v,
        q=q,
        cl=m["weight"] / (q * d["area"]),
        re=CFG["rho"] * v * g["wing"]["mac"] / CFG["mu"],
        mach=v / CFG["sound"],
    )


def energy(d, v, cd, weight, efficiency=CFG["efficiency"], available=1.0):
    drag = 0.5 * CFG["rho"] * v * v * d["area"] * cd
    power = drag * v / efficiency + CFG["aux_w"]
    wh = (
        d["battery"]
        * CFG["wh_kg"]
        * (1 - CFG["reserve"] - CFG["noncruise"])
        * available
    )
    return dict(
        drag=drag,
        ld=weight / drag,
        power=power,
        energy=wh,
        endurance=wh / power,
        range_km=3.6 * v * wh / power,
    )


def margins(r):
    return {
        "span": 3 - r["span"],
        "forward margin": 0.20 - r["sm"],
        "aft margin": r["sm"] - 0.05,
        "directional": r["cn_b"],
        "elevator": 12 - abs(r["elevator"]),
        "power": CFG["limit_w"] - r["power"],
    }


def finish(d, r):
    r.update(energy(d, r["speed"], r["cd"], r["weight"]))
    r.update(
        sm=-r["cm_a"] / r["cl_a"],
        travel=CFG["elevator_deg"] - abs(r["elevator"]),
        underpowered=r["power"] > CFG["limit_w"],
    )
    r["margins"] = margins(r)
    violations = [k for k in ("no_trim", "suspect_flow", "outside") if r.get(k)]
    violations.extend(
        k for k, x in r["margins"].items() if x < 0 or (k == "directional" and x == 0)
    )
    r.update(feasible=not violations, reason=", ".join(violations))
    return r
