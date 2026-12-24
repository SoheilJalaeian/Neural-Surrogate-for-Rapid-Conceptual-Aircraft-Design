# Wing profile drag at low Reynolds numbers

**wing-delta-1** estimates how lift-dependent wing drag changes v1 cruise performance.
At 18 m/s the refined scenario increased modeled range by **3.73 km on average**.
All 40 finalists showed local flow concerns. **Section flags cannot validate full-wing
flow, predict stall or establish real-aircraft range.**

## Inspect saved results

From the project root in Windows PowerShell, use the configured Python 3.14
environment in `.clean` with pandas, Plotly, Streamlit and pytest from
[requirements.lock](../../requirements.lock). These commands read saved data
or use synthetic fixtures. None starts XFOIL.

```powershell
$py = ".\.clean\Scripts\python.exe"
Get-Content -Raw experiments\viscous\results\refined\summary.json
& $py -B -m pytest -q tests\test_viscous_synthetic.py tests\test_viscous.py
& $py -B -m streamlit run experiments\viscous\explorer.py
```

Choose a run, speed and cohort in the explorer to compare frontiers, inspect
strips or export cases. Stop the local server with Ctrl+C.

## Reproduce with XFOIL

The expensive steps below require local XFOIL 6.99 at `tools/xfoil.exe`, the
[v1 manifest](../../release/manifest.json), retained AVL strips and case records
in `data/artifacts`, the [peak-strip audit](../../reports/sections/strip-audit.csv)
and [verified shortlist](../../study/verified.csv). Use fresh run names.
The experiment checks frozen inputs and writes under `experiments/viscous/results/`.
It leaves the model, locked evaluation and v1 study unchanged.

```powershell
$py = ".\.clean\Scripts\python.exe"
& $py -B -m experiments.viscous.benchmark repeat --workers 6
& $py -B -m experiments.viscous.compare repeat
& $py -B -m experiments.viscous.refine repeat repeat_fine
```

| Step | Output and lineage |
|---|---|
| Benchmark | [strips.csv](results/baseline/strips.csv) records paired solves, transition, skin friction, residuals and retries. [run.json](results/baseline/run.json) hashes the v1 manifest, solver, code and strip table. |
| Compare | [cases.csv](results/baseline/cases.csv) joins strips to v1 aircraft by ID and speed. [summary.json](results/baseline/summary.json) groups results by method and speed and hashes the run record and comparison code. |
| Refine | A new directory retains successful pairs, fills gaps and repeats the comparison. Its [run.json](results/refined/run.json) links to the parent run by SHA-256 and hashes [panels.csv](results/refined/panels.csv) and the [updated strips](results/refined/strips.csv). |

## Scope and results

The 12 retained pilots and 40 finalists each have three speeds and 18 strips
on one symmetric semispan, giving 156 aircraft-speed cases and 2,808 strip pairs.

- **Baseline** used 160 panels with a 200-panel retry. It completed 2,789 pairs
  and 139 cases. Incomplete cases retain observed flags and v1 values. Adjusted
  performance is withheld. Both rankings and frontiers use the same complete
  cases within each method and speed. Pilots are unranked.
- **Refined** recovered 14 pairs at 240 panels and five at 280, completing all
  156 cases with mixed resolutions. Both resolutions also checked all 40 peak
  strips at 18 m/s. All 71 converged checks out of 80 reproduced the flag.
  Both finer checks failed for nsga203, so mesh independence remains unresolved.

| Refined finalists | Mean range change | Min to max | Flagged |
|---|---:|---:|---:|
| 15 m/s | −0.34 km | −3.98 to +1.49 km | 40/40 |
| 18 m/s | +3.73 km | +2.98 to +4.67 km | 40/40 |
| 21 m/s | +5.45 km | +3.72 to +7.18 km | 40/40 |

At 18 m/s, lhs16 and lhs17 swapped third and fourth place and lhs17 joined the
Latin hypercube frontier. NSGA-II rankings and frontier membership held steady.
All finalists retained their provisional screen results. These [case comparisons](results/refined/cases.csv)
and [group statistics](results/refined/summary.json) cover the original shortlist only.

## Method and limits

For NACA 2412, solve at local lift and zero lift with matched Reynolds number
and panel count. Add `Σ(strip area fraction × (cd_loaded − cd_zero))` to v1 CD.
This signed difference can be negative. It preserves the OpenVSP parasite buildup
and AVL induced drag. Recompute L/D, power and range with trim, mass, stability
and propulsion fixed. The free-transition XFOIL difference uses a fully turbulent
OpenVSP baseline. Matched measurements are still needed. V1 prediction intervals
do not cover this scenario.

`flow_review` flags negative skin friction beyond 95% chord. Incomplete pairs
make the review inconclusive. `observed_te_area` sums flagged strip weights
and cannot measure separated wing area. `screen_with_new_power` applies the
original constraints with recomputed power, independently of the flow review.
