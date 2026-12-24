# Data card and reference checks

## Cohort

Seed 47219 controls a Latin hypercube over eleven independent variables. Each candidate has exactly three speeds. A geometry fingerprint rounds the first nine normalized coordinates to 0.001 before grouping. Battery mass and rail position stay out of the fingerprint. The generator verifies uniqueness across production, pilot and challenge. Each split occupies a fixed contiguous block of randomized rows. The [pre-solve plan](../data/production.json) fixes all 5,200 designs. AR ≥11 combined with arm ≤0.78 m is reserved for the challenge set.

| Split | Aircraft | Attempts | Usable regression labels | No bounded trim | Suspect flow | Negative static margin | Pass study constraints |
|---|---:|---:|---:|---:|---:|---:|---:|
| Train | 3,500 | 10,500 | 10,488 | 9 | 3 | 3,693 | 3,517 |
| Validation | 500 | 1,500 | 1,499 | 1 | 0 | 503 | 499 |
| Calibration | 500 | 1,500 | 1,500 | 0 | 0 | 554 | 480 |
| Test | 500 | 1,500 | 1,498 | 2 | 0 | 559 | 425 |
| Challenge | 200 | 600 | 598 | 2 | 0 | 257 | 121 |

All designs are synthetic. No AircraftVerse data or external flight labels are included. One native worker exited during production and restarted. The final records contain 5,200 completed jobs, no unresolved numerical/parser failures, 46,822 trim iterations and 62,400 fixed-control perturbations. The [production console log](production.log) records the process interruption. It occurred outside the per-case exception handler, so no detailed numerical log exists for that aborted process. Mean completed job time was 0.909 s. The [first 1,000](first-thousand.json) used an internal 800/200 training split. See [parameter coverage](coverage.csv) and [results by speed](splits.csv).

## Data dictionary

- [designs.parquet](../data/designs.parquet) contains design_id, split, group, template, geometry path and the eleven inputs. Area is projected m². AR, taper and tail volume coefficients are ratios. Sweep, twist and dihedral are degrees. Arm is m, battery is kg, station is a fraction of usable travel. Prefixes wing, tail and fin identify dimensions. Lengths are m, areas m². Component suffixes _kg and _m give component mass and aft-positive station. Total mass is kg, weight N, cg m, cg_mac a fraction from the MAC leading edge.
- [cases.parquet](../data/cases.parquet) joins by design_id. Case identifiers append speed in m/s. SI-1 uses rho in kg/m³, mu in Pa·s, q in Pa, re and mach dimensionless. Positive incidence and trailing-edge-down elevator are degrees. Travel is remaining degrees to the ±15° stop. The coefficients cl and cd denote required lift and total drag. The cd_i, cd_near, cd0 and cd_extra fields distinguish Trefftz induced, near-field diagnostic, parasite and extra drag. Comp arrays are wing, horizontal tail, fin and body in that order. Cf and FFOut denote skin friction and form factor, Swet is m², Re is component Reynolds number. Slopes cl_a, cm_a, roll_b and cn_b are per radian. sm is a MAC fraction. Drag is N, ld a ratio, power W, energy Wh, endurance hours and range_km km.
- A status of ok describes trim and the provisional flow screen. Study feasibility also checks span, static margin, yaw, elevator and power. The reason field lists violations and margins are signed, with positive values inside limits. Unstable solutions remain in the regression sample. Bounds failures retain the algebraic trim solution for diagnosis. Avoid using their performance as a physical prediction. Separate flags include no_trim, suspect_flow and underpowered. Invalid geometry is rejected before scheduling. Unresolved worker failures are excluded from classifiers and regressors.
- [runs.jsonl](../data/runs.jsonl) records per-design attempts spanning the three speeds, hashes, worker settings, retry index, UTC start, elapsed seconds and residuals. The [manifest](../data/manifest.json) binds the solver and physics revision, conventions, settings and data hashes. Each artifact includes a result with rebuild inputs and a native AVL deck. Selected jobs preserve raw trim, perturbation and strip files. The worker writes case results atomically, with one retry and retained error folders on failure. Recreate missing artifact folders with the batch command.

## Physical assumptions

The [template](../configs/aircraft.json) freezes air density 1.225 kg/m³, dynamic viscosity 1.7894 × 10⁻⁵ Pa·s, sound speed 340.3 m/s, payload 1 kg and speeds 15, 18 and 21 m/s. The NACA 2412 wing has 2° root incidence. The NACA 0012 tailplanes use fixed taper, aspect ratio and quarter-chord sweep. Horizontal tail height is 0.10 m, elevator hinge 70% chord. The fuselage is a pod of diameter 0.16 m and length arm + 0.65 m. The pack center moves from −0.11 to +0.27 m. Packaging checks enforce longitudinal clearance for a nominal 0.20 m pack. There is no 3D internal hardware fit or structural sizing evaluation.

X stations increase aft from the wing mean quarter chord. Geometry z is up. AVL standard body moments are positive right-wing-down, nose-up and nose-right. Positive sideslip means positive lateral velocity. Lift and drag are in wind axes. Moment coefficients use qS times MAC in pitch or span in roll and yaw. The thrust line passes through CG. Propwash, power-on pitch, dynamic derivatives, transonic flow and structural deformation are excluded.

The [Noth correlation in SUAVE](https://raw.githubusercontent.com/suavecode/SUAVE/develop/trunk/SUAVE/Methods/Weights/Correlations/UAV/empty.py) gives structure in kg as 5.58 S^1.59 AR^0.71 divided by 9.80665. Its [documentation](https://suave.stanford.edu/doxygen/group__Methods-Weights-Correlations-UAV.html) describes a mixed UAV and sailplane sample and potential optimism. Assumed allocations are 55% wing at 0.15 MAC aft of datum, 11% tail at the arm and 34% body at 0.14 m. Payload, motor, avionics and battery are separate. Component moments give CG. No matched independent mass breakdowns or propulsion maps were validated. The 300 W continuous limit is a study assumption. All cases were below 191 W, so there is no empirical power-boundary evaluation.

At each speed AVL solves required lift and zero CG pitching moment together, then the worker checks −4° to 8° alpha and ±15° elevator, relative lift error ≤0.005 and absolute Cm ≤0.001. The local derivatives use ±0.5° at fixed control. Positive lift slope is mandatory. Static margin is −Cmα / CLα. The production model excludes body forces and uses 315 thin vortices. The [AVL primer](https://web.mit.edu/drela/Public/web/avl/avl_doc.txt) describes wake spacing and finite cores.

Total CD adds AVL far-field CDff, the [OpenVSP Parasite Drag](https://www.nasa.gov/reference/openvsp-parasite-drag-tool/) result and an assumed 0.0015 miscellaneous increment plus 0.01 times elevator radians squared. The buildup uses fully turbulent compressible Schlichting, Hoerner factors and unit interference. OpenVSP runs with manual Reynolds number per meter, Mach and speed. Its automatic pressure, temperature and density display fields in this mode are unused. The solver checks the specified Re per length and component sum. No VSPAERO total or second profile polar enters this sum. Lift-dependent viscous drag is omitted and may bias range high, especially at high lift. Range uses constant 70% efficiency, 12 W auxiliary load and 200 Wh/kg with 20% reserve and 10% non-cruise allocation.

The provisional flow screen flags strip Re below 50,000 or absolute local cl above min(1, 0.65 + 0.35 × (Re − 50,000) / 200,000). This is a heuristic. See the separate [section audit](sections/strip-audit.csv) and [qualification limits](RELEASE.md). The XFOIL 6.99 audit records the fraction of sampled surface points with negative skin friction, without arc-length weighting. It examines only the peak wing strip. Neither this simulation nor the screen replaces wind-tunnel evidence.

## Reference evidence

The 100 pilot geometries were excluded from production. All 300 points produced physical results. Only 94 met every study limit. Pilot MAC Reynolds numbers spanned 199,414–519,874 and alpha spanned −1.49° to 5.04°. Mean pilot runtime was 0.869 s per design. At eight workers and 75% utilization the projected 5,000-design solve budget was about 12 minutes. The largest measured pilot job produced about 225 kB of temporary files.

Across 12 extreme pilot geometries and three speeds, default AVL core settings gave a maximum medium-to-fine static margin shift of 0.02731 MAC and one pitch-slope sign reversal. [Original results](original-pilot/manifest.json) are archived. Changing the vortex core from 0 chord and 2 strip widths to 0.10 chord and 0.35 strip widths reduced the worst shift to 0.00071 MAC, with maximum relative L/D shift 0.067% and no sign changes. No sampling bounds changed. Half and double derivative steps shifted margin by at most 0.00026 MAC. Native AVL slopes, rotated to body axes, agreed within 0.00066/rad. Zero-sideslip side force, roll and yaw were zero at printed precision. The clean rectangular wing's lift slope rose from 4.20 to 5.01/rad and induced CD fell from 0.00866 to 0.00449 as AR rose from 6 to 12. See [full pilot checks](reference.json).

At 18 m/s the [reference aircraft](example.json) trims at alpha 0.62856° and elevator 1.07035°, with required CL 0.332067. CD is 0.0039133 induced + 0.0207835 parasite + 0.0015035 extra. Multiplying by qS gives 3.224 N and 94.89 W electrical input. With 168 Wh cruise energy the range is 114.72 km. The [rejection fixture](rejected-example.json) requires 18.35° of elevator at 15 m/s.

### Independent cross-check

The OpenVSP Python worker exports native geometry and runs VSPAERO with common CG, area, span, MAC and flow conditions. The initial equal-gain [probe](wing-check/smoke.json) includes the input/result inventory. It produced roll from a nominal elevator input. The follow-up script checks both mirrored gain conventions and selects the one producing the larger pitching response. Opposite gains (+1, −1) restored symmetry. Each independently trimmed case uses inviscid CLi and CMiy with a finite-difference Jacobian and fixed-control slope checks. VSPAERO x and z moments are sign-reversed for the project axes. Five wake iterations and a single mesh per body treatment make this a diagnostic, with no independent VSPAERO convergence study. Production therefore uses the separately identified AVL fallback for forces and moments with OpenVSP for geometry and parasite drag.

| Treatment | Alpha | Elevator | Wake CDi | Margin | Clβ | Cnβ |
|---|---:|---:|---:|---:|---:|---:|
| AVL | 0.629° | 1.070° | 0.00391 | 0.1495 | −0.0814 | 0.0768 |
| [Thin VSPAERO](wing-check/independent/summary.json) | 0.812° | 1.613° | 0.00336 | 0.1355 | −0.1039 | 0.0824 |
| [With thick body](body-check/independent/summary.json) | 1.135° | 2.696° | 0.00359 | 0.0989 | −0.1347 | 0.0880 |

The [mission scenarios](sensitivity.csv) use +20% structural mass, an aft CG shift of 0.02 m, +15% parasite drag, efficiency 0.60 and −10% available energy, individually and together. Structure and CG changes rerun trim. The four-aircraft range order was unchanged. The reference case lost feasibility under combined perturbations.

## Distribution

The [MIT License](../LICENSE) covers the original Flight Lab code, documentation, trained weights and generated data. All tabular labels were generated locally. No third-party aircraft dataset is bundled.

[AVL](https://web.mit.edu/drela/Public/web/avl/) and [XFOIL](https://web.mit.edu/drela/Public/web/xfoil/) are separately obtained GPL tools. [OpenVSP](https://openvsp.org/download.php) and other third-party dependencies retain their own licenses. The release excludes solver binaries and Python environments.
