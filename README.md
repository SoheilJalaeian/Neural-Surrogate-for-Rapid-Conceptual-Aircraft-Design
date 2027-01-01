# Flight Lab · Neural Surrogate for Rapid Conceptual Aircraft Design

Explore how wing geometry, battery placement and cruise speed affect the mass, trim, stability and still-air range of a conventional electric monoplane. Flight Lab models a **1 kg payload** at **15, 18 or 21 m/s**.

**[Download the offline preview](https://github.com/SoheilJalaeian/Neural-Surrogate-for-Rapid-Conceptual-Aircraft-Design/releases/download/v1.1.0/Instant-preview.html)** and open it locally in a browser. The same file is included as [Instant preview.html](Instant%20preview.html) in a checkout. It includes the frozen model, sliders, planform, error bands and JSON export. No installation is required.

Flight Lab compares neural networks with simpler surrogates. The five-network ensemble achieved the lowest validation range error. The interactive tools use ridge regression because it met the accuracy targets and responded fastest.

**Use for conceptual comparisons only.** A pass means the design meets the study constraints. Every shortlisted aircraft showed a local flow concern in the follow-up study. The project has no flight validation or verified propulsion rating.

[Release findings](reports/RELEASE.md) · [Data and physics](reports/DATA.md) · [Model card](reports/MODEL.md) · [Wing-drag experiment](experiments/viscous/README.md) · [Roadmap](ROADMAP.md)

## Try a design change

Start with the default aircraft at 18 m/s. The preview rounds the prediction for display. **Check reference** in the [Streamlit explorer](app/explorer.py) runs AVL and OpenVSP in a separate process. The [saved example](reports/export.json) contains both results.

| Default aircraft | Mass | Lift-to-drag ratio | Range | Static margin |
|---|---:|---:|---:|---:|
| Prediction | 4.166 kg | 12.63 | 114.41 km | 0.1503 MAC |
| Reference | 4.166 kg | 12.67 | 114.72 km | 0.1495 MAC |

1. Set **Aspect ratio** to **10.1** and **Rail position** to **0.50**. The predicted static margin is 0.0517 mean aerodynamic chords (MAC), just above the study minimum of 0.05. The error band crosses the limit.
2. Move the battery aft to **0.51**. The predicted margin falls to 0.0475 MAC and the design fails the screen. In Streamlit, use **Pin A** and **Pin B** to compare the two designs.
3. Set **Aspect ratio** to **11.5** and **Tail arm** to **0.73 m**. The explorer withholds the prediction because this combination belongs to the reserved challenge region.

## What v1 predicts

The [aircraft configuration](configs/aircraft.json) defines 11 inputs, their bounds and the fixed mission. The reference pipeline uses AVL 3.52 for thin-surface trim, induced drag and stability derivatives, plus OpenVSP 3.57.1 for geometry and parasite drag. VSPAERO provides an independent check. The production force model omits fuselage forces.

The deployed surrogate is **linear ridge regression** on 25 features. The five-network ensemble had the lowest validation range error. Ridge met the accuracy thresholds and had the lowest measured p95 latency among the [preselected family representatives](reports/validation.csv). Separate logistic classifiers screen for bounded trim and suspect flow. Both paths compute mass, center of gravity, required lift and energy use directly.

- **Held-out accuracy.** The [locked test](reports/scorecard.json) covered 500 aircraft at three speeds. Of 1,500 requests, nine were refused. On 1,489 supported, valid cases, the 95th-percentile relative errors were 1.51% for L/D and 1.28% for range. Static margin mean absolute error was 0.00606 MAC. Of 422 predicted passes, 11 failed the reference screen.
- **Uncertainty.** The model targets 90% coverage for each output separately across the three speeds. They describe error against the reference calculation. Body effects, mass assumptions, propulsion and viscous drag can shift results beyond those bands.
- **Speed.** [CPU prediction](reports/timing.json) took 0.0874 ms at p95 over 10,000 warm requests. In [four browser edits per interface](reports/ui-timing.json), the offline preview updated in 28–29 ms and Streamlit in 138–156 ms. Streamlit missed the 100 ms goal.

## Mass–range study and wing drag

At 18 m/s, Latin hypercube sampling and NSGA-II each evaluated 10,000 candidates per seed over five seeds. Both methods retained **20 of 20** shortlisted designs under the original reference screen at all three speeds. The Streamlit **Frontier** panel displays the 18 m/s comparison and exports full-precision inputs.

![Predicted mass–range fronts and reference checks at 18 m/s](study/frontier.png)

The [search results](study/results.json) summarize the design-speed comparison. In [verified.csv](study/verified.csv), the `pred_*` columns repeat the **18 m/s** prediction for each design. Use the 18 m/s rows for matched prediction errors. The other rows contain off-design reference checks.

At 18 m/s, the [original XFOIL audit](reports/sections/strip-audit.csv) flagged the peak wing strip on 39 finalists. The remaining solve did not converge. The later **wing-delta-1** experiment examined 18 strips per semispan on 12 retained pilots and 40 finalists. It adds the area-weighted difference between loaded and zero-lift section drag while holding trim, mass, stability and propulsion fixed. This difference can be negative.

Across the 40 finalists, [refined modeled range](experiments/viscous/results/refined/cases.csv) changed by **−0.34 km at 15 m/s, +3.73 km at 18 m/s and +5.45 km at 21 m/s** on average. Every finalist showed negative skin friction past 95% chord on at least one strip at each speed. This local flag cannot establish full-wing stall. The experiment leaves the v1 model, intervals and shortlist unchanged.

## Run on Windows

Run PowerShell commands from the project root. On a configured machine, launch **[Explore.cmd](Explore.cmd)** for the full explorer. To inspect saved wing-drag runs, launch the separate viewer below. Stop either local server with Ctrl+C.

```powershell
$py = ".\.clean\Scripts\python.exe"
& $py -m streamlit run experiments\viscous\explorer.py --server.headless=false
```

### First-time setup

Use a short extraction path. For the full installation, the Windows Python launcher (`py`) needs 64-bit Python 3.14 with pip and Python 3.13. [setup.ps1](setup.ps1) creates `.clean` for the [locked dependencies](requirements.lock) and `.vspenv` for OpenVSP with NumPy 2.4.6. It downloads and checks the SHA-256 hashes of AVL, OpenVSP and XFOIL 6.99.

```powershell
.\setup.ps1
.\Explore.cmd
```

If the pinned OpenVSP download has moved, place the matching 3.57.1 win64 Python 3.13 ZIP from the [version archive](https://openvsp.org/download_old.php) at `tools\vsp.zip` and rerun setup. If local scripts are disabled, run the setup commands interactively from the project root and skip the `Set-Location` line.

For **predictions and saved results only**, Python 3.14 with pip is sufficient. These steps mirror the application portion of setup and skip the native solvers.

```powershell
py -3.14 -m venv --without-pip .clean
$py = ".\.clean\Scripts\python.exe"
py -3.14 -m pip --python $py install -r requirements.lock
& $py -m src.replay reports\export.json
.\Explore.cmd
```

### Replay and test

```powershell
$py = ".\.clean\Scripts\python.exe"

# Saved data and synthetic fixtures, without solver processes
& $py -m pytest -q tests\test_app.py tests\test_surrogate.py tests\test_viscous.py tests\test_viscous_synthetic.py

# Full setup required
& $py -m src.replay reports\export.json --solve
'{}' | .\.vspenv\Scripts\python.exe -m src.case
& $py -m pytest -q
```

`src.replay` also accepts design JSON from the preview or full explorer. Omit `--solve` to run only the predictor. When saved values are present, replay checks absolute differences of at most 0.01 km in range, 0.0003 MAC in static margin and 0.00001 in drag coefficient. `src.case` runs the default aircraft at all three speeds. The full test suite includes live reference checks. With Node.js installed, the JavaScript parity test also rebuilds `Instant preview.html`.

### Python API

Run with `.clean` from the project root. Load only trusted joblib files. Prediction and preview generation verify the exact
bytes against the v1.1.0 model digest before loading. After retraining, use the
digest printed by your trusted training process in the same shell as shown below.
Never use a digest supplied alongside an untrusted model. Clear the override with
`Remove-Item Env:FLIGHT_LAB_MODEL_SHA256` when returning to the released model.

```python
from src.geometry import EXAMPLE
from src.models import Predictor, reference

aircraft = dict(EXAMPLE, ar=10.1)
prediction = Predictor().predict(aircraft, 18, "aft-tail-1")
print(prediction["range_km"], prediction["intervals"]["range_km"])

# Optional live check with the full solver installation
checked = reference(aircraft, 18)
print(checked["sm"], checked["feasible"], checked["reason"])
```

`predict` raises `ValueError` for invalid inputs, unsupported speeds or templates, excessive distance from training data, or the reserved combination `ar >= 11 and arm <= 0.78`. A supported design can still return `feasible=False`. For otherwise valid inputs, `batch(designs, speeds)` retains unsupported rows for diagnostics. Exclude rows with `outside=True` from design comparisons.

## Rebuild experiments in a separate copy

**Preserve the frozen release.** The following commands write data, reports, weights and study outputs. They are unnecessary for using the explorers or replaying a design. Keep the archived `reports/original-pilot/` for `src.checks`.

```powershell
$py = ".\.clean\Scripts\python.exe"
& $py -m src.data pilot
& $py -m src.data production
& $py -m src.milestone
& $py -m src.checks
.\.vspenv\Scripts\python.exe -m src.crosscheck
.\.vspenv\Scripts\python.exe -m src.vsp_test
& $py -m src.train
# For your own trusted build, copy the digest printed by this training process.
$env:FLIGHT_LAB_MODEL_SHA256 = Read-Host "Trusted training SHA-256"
& $py -m src.optimization
& $py -m src.sections
```

- Generation uses eight workers by default and reuses matching results in `data/artifacts/`. It consolidates 5,000 in-domain and 200 challenge designs into 15,600 cases. The 100 pilot designs are separate.
- `src.crosscheck` exports VSPAERO meshes and probes elevator orientation. `src.vsp_test` selects symmetric control gains and re-trims. Use the [independent summaries](reports/DATA.md#independent-cross-check) for comparisons.
- Training selects by measured latency, so another run can choose another model. `src.portable` requires linear ridge. `src.evaluate` refuses to overwrite [locked.json](reports/locked.json). Reserve fresh test groups for changes informed by v1 results. Use `src.inventory` only with matching saved outputs to rebuild tables, plots, the scorecard and example export without rescoring.
- For new XFOIL runs, follow the [experiment instructions](experiments/viscous/README.md#reproduce-with-xfoil) with the original v1 inputs and fresh run names.

## Releases

[v1.1.0](https://github.com/SoheilJalaeian/Neural-Surrogate-for-Rapid-Conceptual-Aircraft-Design/releases/tag/v1.1.0) packages the frozen screening model with the wing-drag experiment, both viewers, saved results and tests. Download `Flight-Lab-v1.1.0.zip` for the full project and compare its SHA-256 hash with `SHA256.txt` before extracting. On Windows, run `Get-FileHash .\Flight-Lab-v1.1.0.zip` in the download folder.

The [original v1 manifest](release/manifest.json) verifies the inputs used by the wing-drag study. Keep it unchanged. Run `python -m src.package` from a clean checkout to build the current bundle and a separate file manifest under `release/v1.1.0/`.

## License

The [MIT License](LICENSE) covers the original code, documentation, trained weights and generated data. Third-party tools retain their own licenses. See the [distribution notes](reports/DATA.md#distribution).
