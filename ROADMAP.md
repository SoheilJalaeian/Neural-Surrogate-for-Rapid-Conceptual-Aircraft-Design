# Flight Lab roadmap

**23 December 2026 · Screening release 1 is complete. Physical validation remains open.**

The *Neural Surrogate for Rapid Conceptual Aircraft Design* project compared neural networks with simpler models for one electric aircraft family. Flight Lab deploys the linear ridge model selected in that comparison. The [frozen v1 release](reports/RELEASE.md) supports comparisons against the AVL and OpenVSP reference model. A [separate wing-drag experiment](experiments/viscous/README.md) tests a missing drag term on the original shortlist. It has no effect on deployed predictions.

[Run Flight Lab](README.md) · [Next work](#next-work) · [Measured results](#1-what-success-looks-like) · [Milestones](#2-delivery-plan) · [Design space](#3-freeze-a-tractable-design-problem) · [Physics](#4-build-the-reference-analysis) · [Data](#5-generate-a-reproducible-dataset) · [Models](#6-train-and-select-the-surrogate) · [Validation](#7-validate-in-three-layers) · [MDO](#8-demonstrate-interactive-mdo) · [Handoff](#9-implementation-and-handoff)

## Next work

These proposed priorities address gaps in the release evidence. Keep the v1 model, labels, calibration, locked scores and archive available as a baseline.

### 1. Resolve the wing-flow uncertainty

The original [peak-strip audit](reports/sections/strip-audit.csv) flagged 39 finalists at 18 m/s. The remaining case, `lhs13`, did not converge. The follow-up paired XFOIL solves at local and zero lift on each of 18 strips per semispan. The [baseline](experiments/viscous/results/baseline/summary.json) completed 139 of 156 cases. [Refinement](experiments/viscous/results/refined/summary.json) recovered 19 missing pairs, completing 2,808 pairs across 12 pilots and 40 finalists at three speeds.

All 40 finalists showed at least one trailing-edge flag at each speed. At 18 m/s the mean modeled range change was +3.73 km. Within the Latin hypercube shortlist, `lhs16` and `lhs17` exchanged ranks and `lhs17` joined the frontier. NSGA-II ranks and frontier membership held steady. No provisional screen decision changed. These are fixed-trim comparisons on the original aircraft.

- [ ] **Check numerical sensitivity.** Of 80 finer peak-strip checks at 18 m/s, 71 converged and reproduced the flag. Investigate the [nine failures](experiments/viscous/results/refined/panels.csv), including both resolutions for `nsga203`. Report changes in drag as well as flag agreement on a common set of cases. Mixed panel counts leave mesh independence unresolved.
- [ ] **Check the drag assumptions.** Compare the free-transition XFOIL increments against matched NACA 2412 measurements and a transition treatment consistent with the fully turbulent OpenVSP buildup. Document Reynolds number, lift, surface condition, uncertainty and missing coverage.
- [ ] **Decide whether to revise the reference model.** Define acceptance criteria before comparing results. Separate local skin-friction reversal from evidence of whole-wing separation. Keep the correction experimental until the evidence supports a specific range of conditions. If adopted, version the physics and regenerate affected labels.

### 2. Quantify body, mass and propulsion effects

- [ ] **Body modeling.** The [independent trim check](reports/DATA.md#independent-cross-check) gave static margins of 0.1495 MAC in AVL, 0.1355 in thin VSPAERO and 0.0989 with the thick body. The 0.0366 MAC change between the two VSPAERO runs exceeds the v1 surrogate half-width of 0.0151 MAC. Repeat matched trims across meshes, wake settings and geometries near the margin limits. Record derivative signs and changes in feasibility.
- [ ] **Mass and propulsion.** The [combined sensitivity case](reports/sensitivity.csv) cut example range from 114.72 to 80.17 km and moved margin below 0.05 MAC. Seek independent mass breakdowns, pack discharge data and motor–propeller efficiency maps. Document the continuous rating and test near it. All v1 cases drew less than 191 W against an assumed 300 W limit.
- [ ] **Recheck decisions.** With revised assumptions, compare the same 40 designs at all three speeds before repeating the searches. Publish rank changes, invalid cases and reasons alongside the new fronts.

### 3. Improve the explorer and release process

- [ ] **Measure slider response.** Profile Streamlit reruns and browser rendering separately. Repeat a scripted sequence of edits in both interfaces on named hardware. Report the latency distribution against the 100 ms target. The four manual edits per interface are a smoke test.
- [ ] **Clarify off-design comparisons.** [Verification](src/optimization.py) currently joins one 18 m/s prediction to all three reference speeds. For a future study, label the design-speed fields explicitly or compute matched predictions by speed. Test that each reported error compares like conditions.
- [x] **Package the follow-up separately.** The [packager](src/package.py) writes the v1.1.0 bundle and its own manifest under `release/v1.1.0/`. The bundle includes the wing-drag viewer, results, tests and frozen inputs.

### Conditions for a new model release

Use new geometry groups for any final evaluation informed by the published test results. Freeze solver settings, feature transforms, support rules and selection criteria before calibration. Then repeat the accuracy, coverage, latency and shortlist checks below. Keep the excluded region closed until a separate benchmark justifies expanding it.

Continuous speed, variable payload, climb and loiter, additional aircraft families and geometry encoders remain optional. Each needs its own data and evaluation plan.

## 1. What success looks like

| Measure | v1 target | Recorded outcome |
|---|---|---|
| Complete CPU prediction | p95 ≤ 10 ms | **Met.** [0.0874 ms](reports/timing.json) over 10,000 requests after 100 warmups. |
| Slider to updated planform | ≤ 100 ms | **Mixed.** [Offline 28.1–29.4 ms, Streamlit 138–156 ms](reports/ui-timing.json). |
| Cruise L/D and range | Median relative error ≤ 5%, p95 ≤ 12% each | **Met.** L/D 0.394% median and 1.509% p95. Range 0.346% median and 1.273% p95. |
| Stability | Margin MAE ≤ 0.02 MAC and moment sign agreement ≥ 95% outside noise bands | **Met against AVL.** 0.00606 MAC. Pitch 99.73%, roll and yaw 100%. Lateral sign reversals were poorly represented. |
| Feasibility and ranking | False feasible ≤ 5%, same-speed Spearman correlation ≥ 0.95 | **Met.** 11 of 422 predicted passes failed. Correlations ranged from 0.9994 to 0.9998. |
| Nominal 90% intervals | 85–95% geometry coverage per target | **Met in domain.** 86.8–91.4% across 11 outputs. All 600 challenge requests were refused. |
| Shortlist | At least 18 of 20 per method pass at 18 m/s | **Met under v1 assumptions.** [20 of 20 per method](study/results.json). Local flow remains unresolved. |
| Weight and balance | Component breakdown, center of gravity and independent comparisons | **Partial.** [Arithmetic and balance tests](tests/test_aircraft.py) cover the estimates. Matched independent weights are missing. |

The [scorecard](reports/scorecard.json) reports regression errors on 1,498 valid labels from 1,500 locked test requests. It also reports the 1,489 valid labels left after nine refusals. All requests count toward the feasibility audit. Intervals describe surrogate error against the simulator for one target across sampled speeds. They exclude uncertainty in the physics and hardware.

## 2. Delivery plan

The original plan budgeted 16 weeks. These milestones summarize what the screening release delivered.

| Milestone | Result | Evidence |
|---|---|---|
| Reference and pilot | 100 distinct pilots, 300 operating points, 94 passes. A revised AVL core setting reduced the worst medium-to-fine margin change from 0.02731 to 0.00071 MAC. | [Pilot checks](reports/reference.json) · [Replay fixture](reports/export.json) |
| Production data | The first 1,000 designs came from the training split. Production reached 5,000 in-domain and 200 challenge aircraft, with 15,600 attempted cases and no unresolved solver failures. | [First thousand](reports/first-thousand.json) · [Data card](reports/DATA.md) |
| Model selection | Compared linear and quadratic ridge, boosted trees, a Matérn GP, five neural networks and their ensemble. Selected linear ridge and calibrated it on 498 supported aircraft. | [Validation](reports/validation.csv) · [Model metadata](models/model.json) |
| Interactive comparison | Both interfaces export predictions and refuse extrapolation. Streamlit adds pinning and live checks. | [Usage and replay](README.md#try-a-design-change) |
| Optimization | Five seeds per method, 100,000 total evaluations and 120 reference checks on 40 finalists. | [Search runs](study/search.csv) · [Verification](study/verified.csv) |
| Release and follow-up | Locked evaluation and v1 archive completed. The later wing-drag experiment has separate code, results, viewer and tests. | [Release report](reports/RELEASE.md) · [Experiment](experiments/viscous/README.md) |

Sections 3–8 retain the design and evaluation protocol for future runs. The [configuration](configs/aircraft.json), [data card](reports/DATA.md) and [model card](reports/MODEL.md) document the exact v1 choices.

## 3. Freeze a tractable design problem

Start with a symmetric, rigid, single-main-wing aircraft with a conventional aft tail, fixed airfoils, one fuselage template, a fixed electric propulsion package and a movable battery. Assume still air, steady level cruise, zero sideslip at trim and a thrust line through the CG. Omit propwash and power-on pitching moments. Record these assumptions with every dataset version.

The design loop couples four quantities. A longer wing can reduce induced drag while adding structural mass. The extra mass raises required lift. Moving the battery changes trim and the stability margin. The resulting drag determines how far the available battery energy can take the aircraft.

### Frozen v1 sampling bounds

| Design variable | v1 range | Implementation |
|---|---:|---|
| Wing reference area, S | 0.40–0.90 m² | Projected full wing area |
| Aspect ratio, AR | 6–12 | Derive span as `sqrt(AR × S)` |
| Taper ratio | 0.45–1.00 | Tip chord divided by root chord |
| Quarter-chord sweep | 0–12° | Positive aft |
| Tip twist | −4–0° | Relative to root, negative for washout |
| Dihedral | 0–7° | Positive tips up |
| Horizontal tail volume, Vh | 0.35–0.75 | Derive area from `Vh × S × MAC / lh` |
| Vertical tail volume, Vv | 0.025–0.060 | Derive area from `Vv × S × span / lv` |
| Tail arm | 0.70–1.10 m | Set tail station, compute actual quarter-chord arms lh and lv |
| Battery mass | 0.8–1.8 kg | One pack technology, energy proportional to installed mass |
| Battery station | 0–100% of usable rail | Convert to a physical location and compute CG from mass moments |

Fix the airfoils, incidences, tail planform ratios, elevator geometry, rail endpoints, fuselage scaling rule and component stations in a versioned template. Derive the mean aerodynamic chord (MAC) and its leading-edge station from the wing geometry. Reject nonpositive chords, unintended intersections, impossible battery packaging and invalid control geometry before simulation.

**Mission v1.** Use a 1 kg payload, air density 1.225 kg/m³ and cruise speeds of 15, 18 and 21 m/s. Record viscosity, speed of sound, Reynolds number and Mach number. Initially expose those three speeds in the interface. Unlock continuous speed only after checking intermediate speeds on separate geometries. Keep the atmosphere and payload fixed until new simulations cover their variation.

**Pilot decision.** Review representative geometries, Reynolds numbers, trim angles, CG distribution and the fraction that can sustain cruise. Adjust bounds using the pilot only. Archive the original settings and document each change. Exclude the pilot from the production benchmark.

## 4. Build the reference analysis

### Geometry and aerodynamics

Use the [OpenVSP Python API](https://openvsp.org/api_docs/latest/) to generate geometry, run analyses and extract named results. Pin a working OpenVSP distribution, bundled VSPAERO executable and compatible Python environment. Log the available analysis inputs and result fields in the smoke test. [OpenVSP 3.45 changed VSPAERO's surface modeling and mesh workflow](https://openvsp.org/blogs/announcements/2025/07/19/openvsp-3-45-0-released). Record thin/thick choices explicitly and repeat validation after solver upgrades.

1. **Generate.** Build the wing, tail, elevator and fuselage. Compare analytic span, area, MAC and reference point with exported geometry. Save a parameter record and a rebuildable geometry file.
2. **Discretize.** Start with thin lifting surfaces. Test the effect of including a thick fuselage on lift, moments and directional stability. Select one treatment for the dataset. If body effects cannot be supported, flag affected derivatives as exploratory.
3. **Trim.** At each speed compute `q = 0.5 × rho × V²` and `CL_required = W / (q × S)`. Solve jointly for angle of attack and elevator deflection such that lift equals weight and pitching moment about CG is zero. Start with bounds of −4° to +8° and ±15° respectively. Require relative lift residual ≤ 0.5% and absolute pitching moment coefficient ≤ 0.001. Save both residuals and iteration counts.
4. **Account for drag.** Extract the verified induced drag term. Add a documented parasite drag buildup using the [OpenVSP Parasite Drag tool](https://www.nasa.gov/reference/openvsp-parasite-drag-tool/). Use the same area and flow conditions. Reconcile skin friction, form factors, control deflection and miscellaneous terms individually. Never add a second profile estimate to an already inclusive total. Document omitted lift-dependent viscous drag and its likely impact.
5. **Differentiate.** At trim, keep controls fixed and perturb angle of attack and sideslip separately by ±0.5°. Compute central differences per radian. Repeat with half and double steps on pilot cases and compare with native stability results where available. Re-trimming during a perturbation would obscure the restoring moment.
6. **Qualify.** Record mesh statistics, convergence, finite outputs, drag positivity, control limits and local section loading. Screen for attached flow using section evidence at matched Reynolds numbers. An angle bound alone cannot establish this.

Use wind-axis lift and drag, body axes forward/right/down for moments, positive nose-up pitch, right-wing-down roll and nose-right yaw. Specify positive sideslip as positive body lateral velocity. Normalize roll and yaw moments by `q × S × span` and pitch by `q × S × MAC`. Verify the solver-to-project sign and unit conversions on a known case. Store the raw convention too.

| Quantity | How to produce it | What the user sees |
|---|---|---|
| Trimmed performance | `CD = CD_induced + CD_parasite + CD_extra`, with non-overlapping components, then `L/D = CL_required / CD` | Cruise L/D at the selected speed, distinct from maximum L/D |
| Longitudinal stability | Lift slope `CL_alpha` and pitching moment slope `Cm_alpha` at fixed elevator | Slopes per radian and local static margin `−Cm_alpha / CL_alpha` in MAC fractions, assuming positive lift slope |
| Lateral and directional response | Rolling moment slope `Cl_beta` and yawing moment slope `Cn_beta` | Signed derivatives per radian, with inconclusive signs flagged near zero |
| Trim authority | Converged angle of attack and elevator deflection | Remaining control travel and a warning near limits |

Review the [MIT aircraft stability notes](https://ocw.mit.edu/courses/16-333-aircraft-stability-and-control-fall-2004/99dac83da0ad7eb8906ebac40e9e6ae1_lecture_2.pdf) for moment references and static stability conventions. Treat rate derivatives such as `Cm_q`, `Cl_p` and `Cn_r` as a later study with their own nondimensional rate conventions and validation.

**Production solver.** v1 uses the planned [AVL](https://web.mit.edu/drela/Public/web/avl/AVL_User_Primer.pdf) fallback, identified as `AVL-3.52-thin-v1`. OpenVSP supplies geometry and parasite drag. VSPAERO provides an independent diagnostic on one reference aircraft. The first equal-gain elevator probe introduced roll. Use the [re-trimmed comparisons](reports/DATA.md#independent-cross-check) with symmetric elevator motion. Repeat the reference checks and assign a new identifier when changing the solver or body treatment.

### Weight, balance and range

Compute these inexpensive quantities directly during both simulation and inference. This makes changes in mass, drag, efficiency and usable energy traceable.

- **Mass.** Start with a documented structural mass correlation such as the [Noth correlation described by SUAVE](https://suave.stanford.edu/doxygen/group__Methods-Weights-Correlations-UAV.html). Check its domain and units. Allocate structural mass across wing, tail and fuselage with documented fractions for balance. Add propulsion, avionics, battery, payload and any equipment outside the correlation exactly once. Compare with at least three documented, similarly sized aircraft if available. Without independent weights, label results as estimates and report sensitivity to structural mass assumptions.
- **Balance.** Compute the longitudinal CG from component stations in one common datum. Derive CG as a MAC fraction. Move the battery only within its usable rail. Changing battery mass alters energy, gross weight, required lift and trim.
- **Energy.** Start with illustrative pack-level energy of 200 Wh/kg, 20% reserve, 10% of nominal energy allocated to non-cruise phases, 70% battery-output-to-thrust-power efficiency and 12 W auxiliary load. Replace these assumptions with pack and propulsion data when available. Check continuous electrical power against a documented package limit.

```text
m_total_kg   = sum(component_masses_kg)
W_N          = m_total_kg × 9.80665
x_cg_m       = sum(m_i_kg × x_i_m) / m_total_kg
E_cruise_Wh  = m_battery_kg × specific_energy_Wh_per_kg × (1 − reserve − noncruise)
D_N          = q_Pa × S_m2 × CD
P_elec_W     = D_N × V_mps / efficiency + P_aux_W
endurance_h  = E_cruise_Wh / P_elec_W
range_km     = 3.6 × V_mps × endurance_h
```

**[Arithmetic test fixture](tests/test_aircraft.py).** For a hypothetical 6 kg aircraft with S = 0.60 m², a 1.2 kg battery, V = 18 m/s and CD = 0.045, the assumptions above give W = 58.84 N, required CL = 0.4942, L/D = 10.98, usable cruise energy = 168 Wh, electrical power = 149.78 W and still-air cruise range = 72.68 km. Use this fixture to catch unit errors. It is an illustrative calculation with an assumed drag coefficient.

For a mission study, vary mass, drag, propulsion efficiency and available energy independently, then together. Show how the design ranking changes. [NASA's battery performance study](https://ntrs.nasa.gov/api/citations/20205004497/downloads/Battery_Evaluation_EATS_07_15_20.pdf) explains the limitations of constant efficiency during discharge.

## 5. Generate a reproducible dataset

### Sampling and splits

1. Use a seeded Latin hypercube over the independent variables. Generate extra candidates to replace geometry rejections. Deduplicate using normalized physical parameters and a geometry fingerprint. Measure the distribution after rejection and replenish sparse regions.
2. Freeze **5,000 unique geometry groups** before examining their performance. Keep all speeds, load variants, near-duplicates, solver reruns, meshes and renderings of a geometry in one split. Group by geometry before adding battery variations.
3. Schedule three cruise cases per design for **15,000 attempted operating points**. Count every trim iteration and stability perturbation in the compute budget. Failed trims will reduce the regression sample count.
4. Separately reserve 200 challenge designs for uncommon combinations such as high aspect ratio with short tail arms. Define these regions before sampling and exclude them from the 5,000 in-domain designs. Test unsupported inputs such as a different tail topology with explicit rejection tests.

| Partition | Geometry groups | Purpose |
|---|---:|---|
| Training | 3,500 | Fit transforms, baselines and candidate models |
| Validation | 500 | Tune features, architectures, decision thresholds and acquisition strategy |
| Calibration | 500 | Set interval widths after model selection |
| Locked test | 500 | Estimate final in-domain performance once |
| **Total** | **5,000** | Pilot, challenge, active learning and optimizer verification are separate |

For each split report geometry counts, attempted and successful cases, rejection reasons, stability distribution and feature coverage. If a failure cluster removes most examples in a region, restrict the published domain or generate corrective training data. Never silently filter the test set to easy cases.

**Counting failures.** The [data card](reports/DATA.md#cohort) groups cases by primary status. The [split table](reports/splits.csv) counts independent flags. Nine training cases have `suspect_flow=True`, including six that also failed bounded trim. Only three have `status="suspect_flow"`. Use the flags for classifier counts and the primary status for regression eligibility.

### Storage and execution

| Artifact | Required fields or contents |
|---|---|
| `designs.parquet` | Design ID, geometry group, split, independent parameters, derived dimensions, mass breakdown, CG, template and geometry paths |
| `cases.parquet` | Case ID, design ID, atmospheric state, speed, trim, drag components, slopes, power, range, feasibility flags, status and units schema version |
| `runs.jsonl` | Attempt ID, input hash, solver build, mesh, settings, seed, timestamps, runtime, residuals, retry history and log paths |
| `artifacts/<design_id>/` | Rebuild inputs, native geometry, optional renders, mesh diagnostics and selected raw solver outputs |
| `manifest.json` | Physics revision, configuration, data checksums, sources and grouping rules. Keep the environment lock and release manifest separately. |

Use isolated worker processes and per-case working directories. Cap solver threads to prevent oversubscription. Write results atomically and resume by checking input hashes and completion status. Retry transient failures once. Preserve both attempts and quarantine persistent failures. Force a new cache key for any physics, geometry, mesh or solver change.

Keep separate flags for invalid geometry, no trim within bounds, insufficient power, suspect flow, numerical failure and parser error. Train performance regressors only on trustworthy labels. Retain physically unfavorable but numerically valid cases, including unstable cases, to learn the boundary. Exclude unresolved numerical failures from physical feasibility labels.

### Compute budget

The [pilot](reports/reference.json) averaged 0.869 s per three-speed design. At eight workers and 75% utilization, 5,000 designs would take about 12 minutes before consolidation. Production averaged 0.909 s per completed job, with 46,822 trim iterations and 62,400 fixed-control perturbations across the 5,200 designs. One native worker restarted. The [production log](reports/production.log) records the interruption.

For a changed solver or mesh, repeat the pilot and estimate wall time as `designs × mean seconds per design / (concurrent workers × utilization)`. Budget separately for convergence checks, optimizer verification, viscous studies and storage. Distinguish fresh solves from cache hits.

### Optional AircraftVerse track

v1 uses locally generated tabular data only. The [AircraftVerse paper](https://arxiv.org/abs/2306.05562) describes 27,714 aerial vehicle designs with symbolic descriptions, CAD, point clouds and simulation results. Use its organization as inspiration for linking representations by design ID. The core dataset can be generated independently.

- **First experiment.** Export three consistent orthographic views or a sampled point cloud for a subset of the generated designs. Compare tabular features alone with geometry embeddings plus the same mission inputs, using identical splits.
- **External data audit.** Check the [dataset record](https://doi.org/10.5281/zenodo.6525446) and [authors' repository](https://github.com/SRI-CSL/AircraftVerse) for access, licensing, attribution, topology, units and mission definitions. Track data and code licenses separately. The paper identifies the data license as CC BY-SA.
- **Transfer decision.** Use compatible geometry for pretraining or re-simulate a matched subset under the project protocol. Keep hover metrics and differently defined maximum-distance labels separate from trimmed cruise targets. Advance only if the experiment improves held-out accuracy or sample efficiency enough to justify preprocessing and inference costs.

## 6. Train and select the surrogate

**Prediction contract.** Accept the design vector, template version and speed. Compute dimensions, mass, CG, required CL and Reynolds number locally. Predict trim feasibility, angle of attack, elevator deflection, drag and four static slopes. Reconstruct L/D, static margin, electrical power and range using Section 4. The synchronous path must run without OpenVSP, meshing or a solver subprocess.

| Candidate | Model comparison | Decision it supports |
|---|---|---|
| Linear and quadratic | Fit ridge models on standardized physics features, with and without pairwise products and squares | Quantify how much accuracy the learned nonlinear models add |
| Gradient-boosted trees | Fit one histogram gradient-boosting regressor per output | Establish a strong tabular comparison |
| Gaussian process | Matérn 5/2 kernel with fixed length scales, shared covariance and up to 1,500 standardized training cases | Assess small-data accuracy and uncertainty. Try [sparse GP regression](https://docs.gpytorch.ai/en/stable/examples/02_Scalable_Exact_GPs/SGPR_Regression_CUDA.html) if scaling is limiting. |
| Neural network | Three hidden layers of 128 units, SiLU activations, standardized targets, robust regression loss, AdamW and early stopping | Test multi-output accuracy, smoothness and CPU latency. Compare one network with a five-seed ensemble. |

Predict log total CD for positivity. Compare against separate drag components only when each label is reliable. Fit scalers exclusively on training data. Exclude solver-derived features unavailable during live use, including converged trim angles and wetted areas obtained only by running OpenVSP. Use the same two logistic classifiers for bounded trim and flow screening across all model families. Enforce geometric and power constraints explicitly.

Train learning curves with 250, 500, 1,000 and 3,500 training geometries where computationally practical. Compare models on a common subset as well as at their practical maximum sizes. Use validation scores from at least three seeds for stochastic models. For v1, [training](src/train.py) selected the lowest measured p95 latency among qualifying full-budget representatives. The rule used seed 19 for single stochastic models. Linear ridge won at 0.120 ms, while the five-network ensemble had the lowest validation range p95 error at 0.101%. These selection timings differ from the longer [locked benchmark](reports/timing.json).

**Uncertainty and applicability.** Combine hard bounds, topology checks and a distance-to-training-data score. Set cutoffs on validation data. Calibrate nominal 90% intervals on the calibration split using held-out absolute residuals, optionally scaled by ensemble spread or GP standard deviation. Calibrate derived outputs such as range directly. Use one maximum residual per geometry across speeds when claiming simultaneous coverage across those speeds. Report input rejection rate alongside accuracy.

**Optional active learning.** If validation errors cluster, spend up to two rounds of 250 new training designs each. Split each batch between uncertain or constraint-adjacent candidates and space-filling exploration. Deduplicate against all held-out geometry groups. Compare with equal-budget random enrichment. Stop when the extra data no longer improves the validation score materially.

## 7. Validate in three layers

### A. Reference pipeline checks

- Select at least 12 pilot geometries spanning typical and extreme shapes. Run coarse, medium and fine meshes. Aim for medium-to-fine changes below 2% in L/D and 0.01 MAC in static margin. Investigate derivative sign changes and near-zero slopes using absolute differences.
- Compare a clean wing with finite-wing lift-slope and induced-drag trends. Check near-zero side force, roll and yaw at zero sideslip on a symmetric model. Move the CG aft and check the expected reduction in static margin.
- Cross-check selected cases with an independent lifting-surface solver using matched references and drag assumptions. Use [UIUC low-speed airfoil data](https://m-selig.web.engr.illinois.edu/pd.html) where airfoil and Reynolds number match. Section data supports section checks only. Record missing full-aircraft evidence as a limitation.
- Perturb mass, CG, parasite drag and efficiency separately. Publish the resulting range and feasibility sensitivity alongside statistical prediction intervals. A narrow surrogate interval does not capture systematic physics errors.

### B. Held-out predictions

| Measure | Gate and reporting rule |
|---|---|
| L/D and range | Each meets Section 1 thresholds on valid, positive reference values. Report all supported cases and the accepted subset separately. |
| Drag and trim | Median CD error ≤ 5% relative, angle-of-attack MAE ≤ 0.5° and elevator MAE ≤ 1°. Inspect residuals across speed and wing loading. |
| Stability | Static margin MAE ≤ 0.02 MAC. For each of Cm_alpha, Cl_beta and Cn_beta require ≥ 95% sign accuracy outside a predeclared numerical noise band. Report MAE per radian for all four slopes and the fraction within the band. |
| Feasibility | ≤ 5% of predicted feasible cases violate a reference constraint. Report recall, confusion matrix and abstentions to expose overly conservative models. |
| Uncertainty | Aim for 85–95% observed coverage of nominal 90% intervals per target on the locked in-domain set. Report median width, subgroup coverage and challenge results separately. |
| Ranking | Aim for Spearman rank correlation ≥ 0.95 for feasible designs at the same speed. Check top-ranked errors separately. |

Compute confidence intervals by resampling geometry groups. Publish sample counts and worst cases. If testing prompts model changes, retain the original report and reserve a fresh final test set for the next version.

### C. Runtime and design decisions

Benchmark 100 warm-up calls followed by 10,000 single-design requests sampled across the supported domain. Report p50, p95, p99, cold start, memory, hardware, thread count, runtime version and batch throughput. Include preprocessing, model evaluation, uncertainty, constraints and all derived metrics. Time visualization and reference solves separately. Calculate speedup using the same design, speed and requested outputs.

## 8. Demonstrate interactive MDO

**Design question.** For a 1 kg payload at 18 m/s, which designs offer the most cruise range for a given takeoff mass while preserving trim and static stability?

1. **Set objectives.** Maximize still-air cruise range and minimize takeoff mass. Fix payload, technology assumptions and atmosphere. Show L/D as a diagnostic so that gains from a larger battery are visible.
2. **Enforce constraints.** Start with span ≤ 3 m, static margin between 0.05 and 0.20 MAC, positive directional stability slope, elevator magnitude ≤ 12°, valid geometry, acceptable flow and sufficient continuous power. Treat these as study choices. Freeze limits and the propulsion rating before comparing algorithms.
3. **Search.** Compare [NSGA-II](https://pymoo.org/algorithms/moo/nsga2.html) with Latin hypercube sampling using 10,000 candidate evaluations per method **per seed** and five seeds. Exclude unsupported candidates. Route uncertain near-boundary winners to the reference pipeline. Use a common normalization and reference point for Pareto hypervolume.
4. **Verify.** Choose 20 distinct candidates per method across the trade-off curve, including extremes and the knee. Rebuild and re-solve them at 18 m/s. Check 15 and 21 m/s separately for off-design behavior. Preserve failed candidates in the report. Apply the 18-of-20 release gate separately to each shortlist at design speed.
5. **Report.** Overlay predicted and recomputed fronts. Compare verified feasible yield, hypervolume, changes in rank, range overprediction, reference calls and wall time. Separate interactive prediction latency from optimization and verification time. Claim a search advantage only if the verified results support it.

**v1 interpretation.** Both methods used calibrated buffers on static margin, yaw slope, elevator and power. Rechecked shortlist hypervolume was 0.6375 for NSGA-II and 0.6060 for Latin hypercube sampling with the same normalization. The [study](reports/RELEASE.md) supports a comparison within the simulation. The later wing-drag scenario reuses the shortlist without repeating the search.

**Explorer demo.** Start with a reference aircraft, increase aspect ratio, then move the battery aft. Update the planform, mass breakdown, CG, L/D, power, range, stability derivatives and uncertainty bands. Highlight the first violated constraint. Let the designer pin two concepts, inspect the Pareto frontier and export a versioned design record. Show distinct states for predicted, reference-checked, infeasible and outside the supported domain. Run verification asynchronously.

## 9. Implementation and handoff

| Area | Entry points | Outputs |
|---|---|---|
| Aircraft and mission | [Configuration](configs/aircraft.json), [geometry and balance](src/geometry.py) | Dimensions, component moments, flight conditions, energy and constraints |
| Reference analysis | [AVL](src/analysis.py), [OpenVSP](src/openvsp.py), [single case](src/case.py), [batch worker](src/worker.py) | Trim, drag, derivatives and retained files in `data/artifacts/` |
| Data and checks | [Sampling](src/data.py), [pilot checks](src/checks.py), [independent trim](src/vsp_test.py) | [Dataset manifest](data/manifest.json), Parquet tables and reference reports |
| Surrogate | [Training](src/train.py), [inference](src/models.py), [evaluation](src/evaluate.py) | [Selected weights](models/selected.joblib), calibration, [locked report](reports/locked.json) and timings |
| User interfaces | [Streamlit](app/explorer.py), [portable exporter](src/portable.py), [replay](src/replay.py) | Local explorer, standalone HTML and design JSON |
| Design study | [Search and verification](src/optimization.py), [peak-strip audit](src/sections.py) | [Shortlist](study/shortlist.csv), fronts, reference checks and section flags |
| Follow-up | [Wing-drag workflow](experiments/viscous/README.md), [companion viewer](experiments/viscous/explorer.py) | Baseline and refined comparisons under `experiments/viscous/results/` |

### Release checklist

- [x] Pin the solver setup and Python environments. Provide [commands](README.md#run-on-windows) to run a single case and a batch.
- [x] Record split IDs, checksums, failure statistics, data definitions and [distribution terms](reports/DATA.md#distribution).
- [x] Save candidate weights, selected transforms, calibration parameters and support rules.
- [x] Publish reference checks, locked scores, runtime measurements and discrepancies.
- [x] Provide an explorer, replayable example and solver-checked mass–range comparison.
- [x] Document the limits of surrogate uncertainty and the evidence missing for physical validation.

The [original manifest](release/manifest.json) describes the original v1 screening archive, including the original planning document. Keep it intact because the [wing-drag benchmark](experiments/viscous/benchmark.py) checks its inputs against it. The [v1.1.0 release](https://github.com/SoheilJalaeian/Neural-Surrogate-for-Rapid-Conceptual-Aircraft-Design/releases/tag/v1.1.0) includes the updated documentation and the later experiment.
