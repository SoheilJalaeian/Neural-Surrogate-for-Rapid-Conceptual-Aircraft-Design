"""Local, solver-free editing. A separate worker only starts on explicit verification."""

import json, sys, time, hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.geometry import CFG, EXAMPLE, BOUNDS, SPEEDS, geometry
from src.models import Predictor, reference, MODELS
import streamlit as st
import pandas as pd
import plotly.graph_objects as go

st.set_page_config(page_title="Flight Lab · Concept explorer", page_icon="✈", layout="wide")
st.markdown(
    """<style>
.block-container{max-width:1450px;padding-top:2.7rem;padding-bottom:3rem}
[data-testid=stSidebar] .block-container{padding-top:1rem}
[data-testid=stSidebarUserContent]{padding-top:1.5rem}
[data-testid=stHeader]{background:transparent}
[data-testid=stSidebar] [data-testid=stVerticalBlock]{gap:.5rem}
h1,h2,h3{letter-spacing:-.04em}
.overline,.badge,.tag{font:600 11px/1.5 ui-monospace,Consolas,monospace;letter-spacing:.13em;text-transform:uppercase}
.overline{color:#08776c;padding-bottom:.4rem}
.board{background:#142D43;color:#edf4fa;border-radius:16px;overflow:hidden;padding:16px 20px 10px}
.board svg{width:100%;height:auto;display:block}
.board .tag{color:#9cbacc;display:flex;justify-content:space-between}
.badge{display:inline-block;padding:5px 10px;border-radius:6px;margin:0 8px 4px 0}
.good{color:#066358;background:#daf2ed}.warn{color:#893c10;background:#ffe9ce}
.kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin-bottom:6px}
.kpi{padding:16px;background:white;border:1px solid #dde5ec;border-radius:12px}
.value{font-size:clamp(20px,2.1vw,32px);font-weight:650;font-variant-numeric:tabular-nums;letter-spacing:-.04em}
.unit,.sub{color:#576e82;font-size:13px;letter-spacing:0;font-weight:400}
.line{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:.4rem 0;border-bottom:1px solid #dbe3ea;font-size:14px}
.line b{font-variant-numeric:tabular-nums}
@media(max-width:850px){.kpis{grid-template-columns:1fr 1fr}}
</style>""",
    unsafe_allow_html=True,
)


@st.cache_resource
def load():
    return (
        Predictor(),
        json.loads((MODELS / "model.json").read_text()),
        ThreadPoolExecutor(max_workers=1),
    )


def plot_plan(d, r):
    g = geometry(d)
    w, h = g["wing"], g["tail"]
    scale = min(600 / w["span"], 325 / g["length"])

    def xy(y, x):
        return f"{330 + y * scale:.2f},{30 + (x - CFG['nose']) * scale:.2f}"

    def polygon(points, color):
        return (
            '<polygon points="'
            + " ".join(xy(y, x) for y, x in points)
            + f'" fill="{color}" stroke="#e7f6ff" stroke-width="1.3"/>'
        )

    svg = """<svg viewBox="0 0 660 395" role="img" aria-label="Aircraft top view with span, CG and battery">
    <defs><pattern id="grid" width="25" height="25" patternUnits="userSpaceOnUse"><path d="M25 0H0V25" stroke="#93bbd0" stroke-opacity=".14" fill="none"/></pattern></defs>
    <rect width="660" height="395" fill="url(#grid)"/>"""
    for side in [-1, 1]:
        for p in [w, h]:
            y = side * p["span"] / 2
            svg += polygon(
                [(0, p["x"]), (y, p["xt"]), (y, p["xt"] + p["tip"]), (0, p["x"] + p["root"])],
                "#8aaec4",
            )
            if p is h:
                svg += polygon(
                    [
                        (0, p["x"] + 0.7 * p["root"]),
                        (y, p["xt"] + 0.7 * p["tip"]),
                        (y, p["xt"] + p["tip"]),
                        (0, p["x"] + p["root"]),
                    ],
                    "#5ac5b8",
                )
        y = side * w["span"] / 2
        svg += f'<path d="M{xy(y, w["xt"])} V20 H330" stroke="#88adbf" stroke-dasharray="4 4" fill="none"/>'
    length = g["length"] * scale
    radius = 0.08 * scale
    svg += f"""<path d="M330 30 C{330 - radius * 2} 40 {330 - radius * 0.5} {length * 0.76} 330 {30 + length} C{330 + radius * 0.5} {length * 0.76} {330 + radius * 2} 40 330 30" fill="#dcecf6" stroke="white"/>
    <text x="330" y="15" font-size="14" text-anchor="middle" fill="white">{w["span"]:.3f} m</text>"""
    cy = 30 + (r["cg"] - CFG["nose"]) * scale
    by = 30 + (r["battery_m"] - CFG["nose"]) * scale
    svg += f"""<rect x="322" y="{by - 14}" width="16" height="28" rx="3" fill="#00a08a"/>
    <path d="M226 {cy} H434" stroke="#e97733" stroke-width="2" stroke-dasharray="6 4"/>
    <circle cx="330" cy="{cy}" r="6" fill="#ff9955" stroke="#152d45" stroke-width="2"/>
    <text x="20" y="381" fill="#ffb47f" font-size="14">● CG  {r["cg_mac"] * 100:.1f}% MAC</text>
    <text x="640" y="381" fill="#67dfca" text-anchor="end" font-size="14">■ Battery  {d["station"] * 100:.1f}% rail</text></svg>"""
    token = hashlib.sha256(json.dumps([d, r["speed"]], sort_keys=True).encode()).hexdigest()[:16]
    st.markdown(
        f'<div class="board" data-case="{token}"><div class="tag"><span>Planform / top view</span><span>Nose ↑</span></div>'
        + svg
        + "</div>",
        unsafe_allow_html=True,
    )


def lines(fields):
    st.markdown(
        "".join(f'<div class="line"><span>{a}</span><b>{b}</b></div>' for a, b in fields),
        unsafe_allow_html=True,
    )


def set_design(d, speed):
    for k, v in d.items():
        st.session_state["input_" + k] = float(v)
    st.session_state.speed = speed


def reset():
    set_design(EXAMPLE, 18)


def view(r):
    return {
        "Speed (m/s)": r["speed"],
        "Mass (kg)": round(r["mass"], 3),
        "Range (km)": round(r["range_km"], 2),
        "L/D": round(r["ld"], 2),
        "Power (W)": round(r["power"], 1),
        "CG (% MAC)": round(100 * r["cg_mac"], 2),
        "Margin (MAC)": round(r["sm"], 4),
        "Screen": r["reason"] or "Pass",
    }


labels = {
    "area": "Wing area (m²)",
    "ar": "Aspect ratio",
    "taper": "Taper ratio",
    "sweep": "Quarter-chord sweep (°)",
    "twist": "Tip twist (°)",
    "dihedral": "Dihedral (°)",
    "vh": "Horizontal volume",
    "vv": "Vertical volume",
    "arm": "Tail arm (m)",
    "battery": "Pack mass (kg)",
    "station": "Rail position · 0 forward, 1 aft",
}
model, meta, pool = load()
state = st.session_state
if "speed" not in state:
    reset()
with st.sidebar:
    st.markdown('<div class="overline">Flight lab &nbsp; / &nbsp; 01</div>', unsafe_allow_html=True)
    st.subheader("Aircraft inputs")
    speed = st.radio("Cruise speed (m/s)", SPEEDS, key="speed", horizontal=True)
    d = {}
    for k, (lo, hi) in BOUNDS.items():
        if k in ("area", "vh", "battery"):
            st.markdown(
                "**" + {"area": "Main wing", "vh": "Empennage", "battery": "Battery"}[k] + "**"
            )
        step = 0.001 if k == "vv" else 0.1 if k in ("ar", "twist", "sweep", "dihedral") else 0.01
        d[k] = st.slider(
            labels[k],
            float(lo),
            float(hi),
            key="input_" + k,
            step=step,
            format="%.3f" if k == "vv" else "%.2f",
        )
    st.button("Reset aircraft", on_click=reset, width="stretch")
    st.caption("Fixed payload 1 kg · Density 1.225 kg/m³ · Still air")

tic = time.perf_counter()
st.markdown(
    '<div class="overline">Concept design &nbsp; / &nbsp; electric fixed wing</div>',
    unsafe_allow_html=True,
)
st.title("Cruise explorer")
try:
    r = model.predict(d, speed)
except ValueError as e:
    st.warning(str(e))
    st.caption(
        "Predictions withheld. The combination of aspect ratio ≥ 11 and tail arm ≤ 0.78 m is reserved for challenges."
    )
    st.button("Load reference aircraft", on_click=reset)
    if st.button("Check unsupported geometry in the reference solver"):
        with st.spinner("Solving reference case…"):
            try:
                st.json(reference(d, speed))
            except RuntimeError as exc:
                st.error(str(exc))
    st.stop()
key = json.dumps([d, speed], sort_keys=True)
record = dict(
    schema="design-1",
    solver=CFG["solver"],
    seed=CFG["seed"],
    template=CFG["template"],
    model_sha256=meta["sha256"],
    dataset=meta["dataset"],
    design=d,
    speed=speed,
    prediction=r,
)
status = "Predicted" if r["feasible"] else "Infeasible"
reason = (
    "Passes the preliminary screen"
    if r["feasible"]
    else "First violation · " + r["reason"].split(",")[0].replace("_", " ")
)
st.markdown(
    f'<span class="badge {"good" if r["feasible"] else "warn"}">{status}</span> {reason} &nbsp; · &nbsp; {speed} m/s &nbsp; · &nbsp; {meta["selected"]} model',
    unsafe_allow_html=True,
)
items = []
for k, name, unit, nd in [
    ("range_km", "Cruise range", "km", 1),
    ("ld", "Trimmed L/D", "", 2),
    ("mass", "Takeoff mass", "kg", 2),
    ("sm", "Static margin", "MAC", 3),
]:
    sub = (
        f"± {meta['radii'][k]:.{nd + 1}f} model error"
        if k != "mass"
        else f"{r['weight']:.2f} N · estimate"
    )
    items.append(
        f'<div class="kpi"><div class="sub">{name}</div><div class="value">{r[k]:.{nd}f} <span class="unit">{unit}</span></div><div class="sub">{sub}</div></div>'
    )
st.markdown('<div class="kpis">' + "".join(items) + "</div>", unsafe_allow_html=True)
left, right = st.columns([1.52, 1])
with left:
    plot_plan(d, r)
with right:
    st.subheader("Trim & energy")
    lines(
        [
            ("Angle of attack", f"{r['alpha']:+.2f}°"),
            ("Elevator", f"{r['elevator']:+.2f}°"),
            ("Control travel left", f"{r['travel']:.1f}°"),
            ("Lift / drag coefficients", f"{r['cl']:.3f} / {r['cd']:.4f}"),
            ("Electrical power", f"{r['power']:.1f} / 300 W"),
            ("Cruise energy", f"{r['energy']:.0f} Wh"),
            ("Endurance", f"{r['endurance']:.2f} h"),
        ]
    )
    if r["travel"] < 3:
        st.warning("Within 3° of the elevator stop.")
    if r["inconclusive"]:
        st.warning("Inconclusive sign · " + ", ".join(r["inconclusive"]))
    if not r["feasible"]:
        st.caption("Violations · " + r["reason"])
st.caption(
    "90% bands cover surrogate error against AVL across the three speeds. Flow screening is provisional. In a separate VSPAERO check, adding the body shifted static margin by 0.037 MAC. Mass, propulsion and flow errors can exceed the bands."
)
a, b, c, e = st.columns(4)
if a.button("Check reference", type="primary", width="stretch", disabled="pending" in state):
    state.pending = (key, pool.submit(reference, d, speed))
for column, slot in [(b, "A"), (c, "B")]:
    if column.button("Pin " + slot, width="stretch"):
        state["pin" + slot] = record


@st.fragment(run_every=0.5 if "pending" in state else None)
def verify():
    if "pending" in state:
        input_key, future = state.pending
        if not future.done():
            st.info("Running AVL and OpenVSP in a separate process…")
            return
        del state.pending
        try:
            state.checked = (input_key, future.result())
        except Exception as exc:
            state.checked = (input_key, {"error": str(exc)})
        st.rerun()
    if "checked" in state and state.checked[0] == key:
        result = state.checked[1]
        if "error" in result:
            st.error(result["error"])
        else:
            record["reference"] = result
            st.markdown("**Reference checked** · AVL 3.52 and OpenVSP parasite drag")
            st.table(pd.DataFrame([view(r), view(result)], index=["Model", "Reference"]))


verify()
e.download_button(
    "Export JSON",
    json.dumps(record, indent=2),
    "aircraft.json",
    "application/json",
    width="stretch",
)

panel = st.segmented_control(
    "Details",
    ["Stability", "Mass & CG", "Pinned aircraft", "Frontier"],
    default="Stability",
    label_visibility="collapsed",
    selection_mode="single",
    required=True,
)
if panel == "Stability":
    names = {"cl_a": "Lift / α", "cm_a": "Pitch / α", "roll_b": "Roll / β", "cn_b": "Yaw / β"}

    def signed(x):
        return f"{x:+.4f}".replace("-", "−")

    st.table(
        pd.DataFrame(
            [
                dict(
                    Response=n,
                    Estimate=signed(r[k]),
                    Interval=" to ".join(map(signed, r["intervals"][k])),
                    Sign="Inconclusive"
                    if k in r["inconclusive"]
                    else ("Positive" if r[k] > 0 else "Negative"),
                )
                for k, n in names.items()
            ]
        ).set_index("Response")
    )
    st.caption(
        "Fixed-control derivatives per radian. Directional and lateral estimates exclude fuselage forces. Study limits use 0.05–0.20 MAC, positive yaw slope, span ≤ 3 m and elevator within ±12°."
    )
elif panel == "Mass & CG":
    lines(
        [
            (k[:-3].title(), f"{x:.3f} kg  ·  {r[k[:-3] + '_m']:+.3f} m")
            for k, x in r.items()
            if k.endswith("_kg")
        ]
    )
    st.caption(
        f"CG at {r['cg']:+.4f} m relative to the wing mean quarter chord. Stations increase aft."
    )
elif panel == "Pinned aircraft":
    table = {"Current": view(r)}
    for slot in ("A", "B"):
        if "pin" + slot in state:
            pin = state["pin" + slot]
            table[slot] = view(pin["prediction"])
            st.button("Restore " + slot, on_click=set_design, args=(pin["design"], pin["speed"]))
    if len(table) == 1:
        st.info("Pin a design to A or B, then edit the aircraft to compare.")
    else:
        st.table(pd.DataFrame(table))
else:
    if (ROOT / "study/verified.csv").exists():
        checked = pd.read_csv(ROOT / "study/verified.csv")
        fig = go.Figure()
        for method, title, col in [
            ("nsga2", "NSGA-II", "#08776c"),
            ("lhs", "Latin hypercube", "#5166b5"),
        ]:
            front = pd.read_csv(ROOT / f"study/{method}-front.csv")
            front = front.iloc[:: max(1, len(front) // 400)]
            ok = checked[(checked.method == method) & (checked.speed == 18) & checked.feasible]
            fig.add_scatter(
                x=front.mass, y=front.range_km, name=title, mode="lines", line_color=col
            )
            fig.add_scatter(
                x=ok.mass, y=ok.range_km, name=title + " checked", mode="markers", marker_color=col
            )
        if speed == 18:
            fig.add_scatter(
                x=[r["mass"]],
                y=[r["range_km"]],
                name="Current",
                mode="markers",
                marker=dict(color="#e57736", size=11, symbol="diamond"),
            )
        fig.update_layout(
            title="Mass–range frontier at 18 m/s",
            xaxis_title="Takeoff mass (kg)",
            yaxis_title="Cruise range (km)",
            height=420,
            margin=dict(t=50, l=10, r=5, b=10),
            legend_orientation="h",
        )
        st.plotly_chart(fig, width="stretch")
        st.caption(
            "The dots represent the 40 shortlisted designs. For a precise replay use the downloaded JSON, which retains the optimizer's full precision."
        )
        short = pd.read_csv(ROOT / "study/shortlist.csv", float_precision="round_trip").set_index(
            "id"
        )
        options = checked[checked.speed == 18].set_index("id")
        option = st.selectbox(
            "Inspect a checked concept",
            options.index,
            format_func=lambda i: (
                f"{i}   ·   {options.loc[i, 'mass']:.3f} kg   ·   {options.loc[i, 'range_km']:.1f} km"
            ),
        )
        selected = {k: float(short.loc[option, k]) for k in BOUNDS}
        st.download_button(
            "Export selected concept",
            json.dumps(
                dict(
                    template=CFG["template"],
                    design=selected,
                    speed=18,
                    solver=CFG["solver"],
                    model_sha256=meta["sha256"],
                ),
                indent=2,
            ),
            option + ".json",
        )
        st.download_button(
            "Download all reference checks",
            (ROOT / "study/verified.csv").read_bytes(),
            "checks.csv",
        )
    else:
        st.info("Run the design study to populate this view.")
st.caption(
    f"Model {meta['sha256'][:10]} · Support distance {r['distance']:.3f} / {meta['distance_cutoff']:.3f} · Python view generation {(time.perf_counter() - tic) * 1000:.1f} ms"
)
if st.query_params.get("timing") == "1":
    st.html((ROOT / "app/timing.html").read_text(), unsafe_allow_javascript=True)
