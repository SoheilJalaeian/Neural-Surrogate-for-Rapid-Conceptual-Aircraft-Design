# Screening release 1 · 21 December 2026

**Decision** · Release the surrogate for classroom and conceptual design comparisons within the frozen domain. Withhold a physical-aircraft recommendation. The original screen passed all 40 finalists, but a follow-up section audit found a flow concern or inconclusive evidence for every finalist at 18 m/s.

## Measured gates

| Gate | Observed | Result |
|---|---|---|
| Complete CPU prediction within 10 ms p95 | 0.0874 ms over 10,000 requests | Pass |
| Slider to updated planform within 100 ms | Offline 28.1–29.4 ms, Streamlit 138.0–156.0 ms | Offline sample passed, full explorer missed |
| L/D median ≤5%, p95 ≤12% | 0.394%, 1.509% | Pass |
| Range median ≤5%, p95 ≤12% | 0.346%, 1.273% | Pass |
| Static margin MAE ≤0.02 MAC | 0.00606 MAC | Pass against AVL |
| Pitch, roll and yaw sign ≥95% outside noise bands | 99.73%, 100%, 100% | Pass on represented signs |
| False feasible ≤5% | 11 of 422, or 2.61% | Pass |
| Geometry-level 90% intervals cover 85–95% | 86.8–91.4% across 11 outputs | Pass in domain |
| Same-speed rank correlation ≥0.95 | 0.9994–0.9998 | Pass |
| At least 18/20 survive original reference screen | 20/20 per method | Pass under original model only |
| Attached flow, hardware rating and independent weights | Unresolved | Restrict use |

The offline and full-interface [visual timing measurements](ui-timing.json) are four edits each in Brave. They are small smoke samples. They use two animation frames after an input event offline, or after a planform mutation following slider release online. Open the full app with `?timing=1` for its local diagnostic. A Python view-generation measurement excludes browser work.

The [runtime report](timing.json) uses a Windows 11 i7-13700H with numerical libraries limited to one thread, Python 3.14.0 and 100 warmups. CPU p50/p95/p99 were 0.0704/0.0874/0.1554 ms. A fresh interpreter took 623 ms to import and predict, excluding process launch. The benchmark process used about 216 MiB RSS including analysis dependencies. Batch throughput was 22,793 cases/s. Five matched calls at 18 m/s had median reference latency 573 ms versus 0.321 ms after the reference call, roughly 1,787× including solver startup. Timings vary with machine load.

## Mass–range study

![Reference-checked mass–range study](../study/frontier.png)

Both searches used five seeds and 10,000 evaluations per seed, a 1 kg payload and 18 m/s level cruise. The study limits were 3 m span, 0.05–0.20 MAC margin, positive yaw slope, ±12° elevator, satisfactory provisional flow and trim, and 300 W electrical power. Each search also buffered predicted margin, yaw slope, elevator and power by the calibrated error radius. Unsupported inputs were excluded. The archive includes [per-run statistics](../study/search.csv), all candidate evaluations, full fronts, [selected inputs](../study/shortlist.csv), [120 checks](../study/verified.csv) and the [rejection table](../study/rejected.csv).

Within each method the pooled front supplied 20 different geometry fingerprints, including extremes and the point nearest the normalized ideal. Subsequent points maximized distance from those already chosen. The hypervolume objectives were mass / 8 and 1 − range / 200, with reference point (1,1).

| Method | Mean time per seed | Mean predicted hypervolume | Rechecked shortlist hypervolume | Rank correlation | Mean / worst overprediction |
|---|---:|---:|---:|---:|---:|
| Latin hypercube | 0.42 s | 0.5909 | 0.6060 | 0.9985 | −0.74 / 0.38 km |
| NSGA-II | 0.91 s | 0.6421 | 0.6375 | 1.0000 | 1.63 / 2.88 km |

The hypervolume comparison of rechecked points favors NSGA-II in this simulation. Pooled shortlist and single-seed hypervolumes use different sets of designs. Verification took 7.91 s for 40 three-speed reference jobs. Both methods retained 20/20 at 15, 18 and 21 m/s under the original screen. The rejection CSV consequently has headers only.

| NSGA-II case | Takeoff mass | Checked range at 18 m/s | L/D | Margin |
|---|---:|---:|---:|---:|
| nsga200 | 2.973 kg | 100.70 km | 12.48 | 0.175 MAC |
| nsga210 | 3.509 kg | 155.55 km | 13.44 | 0.180 MAC |
| nsga219 | 4.272 kg | 217.52 km | 17.08 | 0.187 MAC |

The high-range result sits close to the minimum wing area and maximum pack mass. Range depends strongly on battery and drag assumptions. Treat the apparent optimum as a candidate for additional analysis only.

## Why qualification stops here

The separate [XFOIL section audit](sections/strip-audit.csv) used the highest absolute local wing lift coefficient on one semispan at each speed, with the matching strip Reynolds number. In the 12 retained pilots, 26 of 36 runs showed negative skin friction somewhere past 95% chord. Among the 40 finalists at 18 m/s, 39 showed that flag and lhs13 did not converge. Across all finalist speeds 117 of 120 solves converged. A local reversal can be a small separation bubble. It does not establish full-wing stall. These findings prevent certifying attached flow from the original section-loading proxy. No test labels were revised after seeing this audit.

The reference trim also moved from 0.150 MAC in AVL to 0.135 MAC in thin VSPAERO and 0.099 MAC with the body included. That change exceeds the calibrated surrogate margin radius. The [sensitivity study](sensitivity.csv) lowered the example range from 114.72 to 80.17 km under combined adverse assumptions and took the margin below 0.05 MAC. Obtain matched low-speed section measurements and validate the body treatment, pack, motor and structure before using absolute performance.

[Dataset and reference analysis](DATA.md) · [Model card](MODEL.md) · [Complete scorecard](scorecard.json)
