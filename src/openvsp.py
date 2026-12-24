"""Run with the isolated OpenVSP 3.57.1 Python 3.13 interpreter."""

import os, sys, time, json, math
from .geometry import CFG, EXAMPLE, ROOT, geometry, balance, flight

VSP = ROOT / "tools/OpenVSP-3.57.1-win64"
sys.path.insert(0, str(VSP / "python/openvsp/openvsp"))
import vsp as v

v.SetVSPAEROPath(str(VSP))


def build(d):
    v.VSPRenew()
    g = geometry(d)
    wings = {}
    for name in ("wing", "tail", "fin"):
        p = g[name]
        w = wings[name] = v.AddGeom("WING")
        v.SetGeomName(w, name)
        v.SetSetFlag(w, 3, True)
        v.SetDriverGroup(
            w, 1, v.SPAN_WSECT_DRIVER, v.ROOTC_WSECT_DRIVER, v.TIPC_WSECT_DRIVER
        )
        fin = name == "fin"
        if fin:
            v.SetParmVal(w, "Sym_Planar_Flag", "Sym", 0)
            v.SetParmVal(w, "X_Rel_Rotation", "XForm", 90)
        for k, x in dict(
            Span=p["span"] / (1 if fin else 2) / math.cos(math.radians(p["dihedral"])),
            Root_Chord=p["root"],
            Tip_Chord=p["tip"],
            Sweep=p["sweep"],
            Sweep_Location=0.25,
            Dihedral=p["dihedral"],
            Twist=d["twist"] if name == "wing" else 0,
        ).items():
            v.SetParmVal(w, k, "XSec_1", x)
        v.SetParmVal(w, "X_Rel_Location", "XForm", p["x"])
        v.SetParmVal(w, "Z_Rel_Location", "XForm", p["z"])
        v.SetParmVal(w, "Y_Rel_Rotation", "XForm", 2 if name == "wing" else 0)
        for i in range(2):
            v.SetParmVal(w, "Camber", f"XSecCurve_{i}", 0.02 if name == "wing" else 0)
            v.SetParmVal(w, "ThickChord", f"XSecCurve_{i}", 0.12)
        v.Update()
        if name == "tail":
            sub = v.AddSubSurf(w, v.SS_CONTROL)
            v.SetSubSurfName(sub, "Elevator")
            for i in v.GetSubSurfParmIDs(sub):
                value = {
                    "EtaFlag": 1,
                    "EtaStart": 0,
                    "EtaEnd": 1,
                    "Length_C_Start": 1 - CFG["elevator_hinge"],
                }.get(v.GetParmName(i))
                if value is not None:
                    v.SetParmVal(i, value)
            v.Update()
    body = v.AddGeom("POD")
    v.SetGeomName(body, "body")
    v.SetParmVal(body, "Length", "Design", g["length"])
    v.SetParmVal(body, "FineRatio", "Design", 2 * g["length"] / CFG["diameter"])
    v.SetParmVal(body, "X_Rel_Location", "XForm", CFG["nose"])
    v.SetSetFlag(body, 4, True)
    v.Update()
    v.AutoGroupVSPAEROControlSurfaces()
    v.Update()
    return {
        k: {
            n: v.GetParmVal(w, n, "WingGeom")
            for n in ("TotalSpan", "TotalArea", "TotalProjectedSpan", "MAC")
        }
        for k, w in wings.items()
    }


def run(name, **params):
    v.SetAnalysisInputDefaults(name)
    for key, x in params.items():
        if v.GetAnalysisInputType(name, key) == v.INT_DATA:
            v.SetIntAnalysisInput(name, key, [int(x)])
        else:
            v.SetDoubleAnalysisInput(name, key, [float(x)])
    return v.ExecAnalysis(name)


def parasite(d, speed, rebuild=True):
    r = run(
        "ParasiteDrag",
        GeomSet=v.SET_ALL,
        LengthUnit=v.LEN_M,
        VelocityUnit=v.V_UNIT_M_S,
        FreestreamPropChoice=v.ATMOS_TYPE_MANUAL_RE_L,
        Re_L=speed * CFG["rho"] / CFG["mu"],
        Altitude=0,
        Vinf=speed,
        Mach=speed / CFG["sound"],
        Sref=d["area"],
        RefFlag=v.MANUAL_REF,
        RecomputeGeom=int(rebuild),
    )
    return {
        k: list(v.GetDoubleResults(r, k))
        for k in v.GetAllDataNames(r)
        if v.GetResultsType(r, k) == v.DOUBLE_DATA
    }


def inspect(d, thick=False, alpha=2.0, delta=0.0):
    g = geometry(d)
    m = balance(d, g)
    f = flight(d, g, m, 18)
    out = {"version": v.GetVSPVersion(), "dimensions": build(d)}
    names = ("ParasiteDrag", "VSPAEROComputeGeometry", "VSPAEROSweep")
    out["inputs"] = {k: list(v.GetAnalysisInputNames(k)) for k in names}
    out["parasite"] = parasite(d, 18)
    print(out["dimensions"], out["parasite"], flush=True)
    controls = v.GetControlSurfaceGroupIDVec()
    print("control groups", controls, flush=True)
    for group in controls:
        for x in v.FindContainerParmIDs(group):
            if v.GetParmName(x) == "DeflectionAngle":
                v.SetParmVal(x, delta)
    v.WriteVSPFile("concept.vsp3", v.SET_ALL)
    sets = dict(GeomSet=4 if thick else v.SET_NONE, ThinGeomSet=3)
    run("VSPAEROComputeGeometry", **sets)
    run(
        "VSPAEROSweep",
        **sets,
        RefFlag=v.MANUAL_REF,
        Sref=d["area"],
        bref=g["wing"]["span"],
        cref=g["wing"]["mac"],
        Xcg=m["cg"],
        Vinf=18,
        Rho=CFG["rho"],
        MachStart=f["mach"],
        MachNpts=1,
        ReCref=f["re"],
        AlphaStart=alpha,
        AlphaNpts=1,
        BetaNpts=1,
        NCPU=2,
        WakeNumIter=5,
    )
    for key in ["VSPAERO_History", "VSPAERO_Polar"]:
        r = v.FindLatestResultsID(key)
        if r:
            out[key] = {
                k: list(v.GetDoubleResults(r, k))
                for k in v.GetAllDataNames(r)
                if v.GetResultsType(r, k) == v.DOUBLE_DATA
            }
    return out


if __name__ == "__main__":
    folder = ROOT / "reports" / ("thick" if "--body" in sys.argv else "thin")
    folder.mkdir(exist_ok=True)
    os.chdir(folder)
    start = time.perf_counter()
    out = inspect(EXAMPLE, "--body" in sys.argv)
    out["seconds"] = time.perf_counter() - start
    open("smoke.json", "w").write(json.dumps(out, indent=2))
