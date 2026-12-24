"""Streamlit companion to the frozen v1 explorer. Only reads completed runs."""

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="Flight Lab · Wing drag", layout="wide")
st.caption("FLIGHT LAB   /   VISCOUS STUDY   /   WING-DELTA-1")
st.title("How much does wing profile drag change range?")
st.write("The scenario adds the change from zero lift to local lift at each strip’s Reynolds "
         "number. It keeps v1 trim, mass and propulsion fixed. All results are exploratory.")

root = Path(__file__).resolve().parent / "results"
runs = sorted(p.parent.name for p in root.glob("*/summary.json"))
if not runs:
    st.info("Run the benchmark and comparison first.")
    st.stop()
settings = st.columns(3)
out = root / settings[0].selectbox("Experiment", runs, index=runs.index("refined") if "refined" in runs else 0)
speed = settings[1].selectbox("Cruise speed (m/s)", [15, 18, 21], index=1)
method = settings[2].selectbox("Cohort", ["nsga2", "lhs", "pilot"],
                               format_func={"nsga2":"NSGA-II","lhs":"Latin hypercube",
                                            "pilot":"Retained pilots"}.get)
cases = pd.read_csv(out / "cases.csv")
data = cases[(cases.method == method) & (cases.speed == speed)].sort_values("mass")
valid = data[data.complete]
metrics = st.columns(4)
metrics[0].metric("Complete comparisons", f"{len(valid)} / {len(data)}")
metrics[1].metric("Trailing-edge flags", int(data.flow_review.eq("flag").sum()))
metrics[2].metric("Inconclusive", len(data)-len(valid))
metrics[3].metric("Mean range change", f"{valid.delta_km.mean():+.2f} km" if len(valid) else "—")
st.caption("A flag means negative skin friction past 95% chord on at least one strip. "
           "Incomplete pairs take precedence. Neither outcome establishes full-wing stall or flight suitability.")

plot = go.Figure()
for prefix, label, color in [("v1_", "Original", "#40598c"), ("", "Wing scenario", "#008477")]:
    y = prefix + "range_km"
    plot.add_scatter(x=valid.mass, y=valid[y], mode="markers", name=label, text=valid.id,
                     marker=dict(color=color, size=9),
                     hovertemplate="%{text} · %{x:.3f} kg · %{y:.2f} km<extra></extra>")
    if method != "pilot":
        front = valid[valid[prefix + "front"].eq(True)]
        plot.add_scatter(x=front.mass, y=front[y], mode="lines", line_color=color,
                         showlegend=False, hoverinfo="skip")
plot.update_layout(xaxis_title="Takeoff mass (kg)", yaxis_title="Still-air range (km)",
                   height=340, margin=dict(t=10, b=15), legend_orientation="h")
st.plotly_chart(plot, width="stretch")
st.caption("Only complete pairs appear above. Lines show the shortlist frontiers under the "
           "original constraints with power recomputed. Flow flags remain separate. "
           "A negative drag change can occur when the loaded section has less drag than at zero lift.")

st.subheader("Inspect a wing")
name = st.selectbox("Aircraft", data.id, format_func=lambda i: f"{i} · "
                    + data.loc[data.id.eq(i), "flow_review"].iloc[0])
row = data[data.id == name].iloc[0]
strips = pd.read_csv(out / "strips.csv")
wing = strips[(strips.id == name) & (strips.speed == speed)]
st.write(f"Original peak-strip audit · {row.v1_peak}　 /　 Multi-strip review · {row.flow_review}　 /　 "
         f"Upper flags · {row.upper_te_count}　 /　 Lower flags · {row.lower_te_count}")
if row.complete:
    st.write(f"Range {row.v1_range_km:.2f} → {row.range_km:.2f} km　 /　 "
             f"Power {row.v1_power:.2f} → {row.power:.2f} W　 /　 ΔCD {row.delta_cd:+.6f}")
else:
    st.warning(f"{row.failed_pairs} incomplete strip pairs. The adjusted result is withheld.")
if (out / "panels.csv").is_file():
    panel_data = pd.read_csv(out / "panels.csv")
    checks = panel_data[(panel_data.id == name) & (panel_data.speed == speed)]
    if not checks.empty:
        with st.expander("Panel sensitivity and retries"):
            st.caption("An empty original panel count denotes an unresolved baseline pair. "
                       "Successful original pairs are retained even if finer checks disagree or fail.")
            st.dataframe(checks, hide_index=True, width="stretch")
st.dataframe(wing.drop(columns=["id", "speed"]), hide_index=True, width="stretch")
with st.expander("All aircraft in this cohort"):
    st.dataframe(data, hide_index=True, width="stretch")
st.download_button("Download all case comparisons", (out / "cases.csv").read_bytes(),
                   "wing-comparisons.csv", "text/csv")
