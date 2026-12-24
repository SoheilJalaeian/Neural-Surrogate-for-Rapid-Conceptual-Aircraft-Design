# Model card · aft-tail-1

**Primary model** · Ridge regression on 25 standardized inputs, with logistic classifiers for bounded trim and the provisional flow label. The release includes quadratic ridge, boosted trees, a Gaussian process, five neural networks and a five-seed ensemble. The production artifact is [selected.joblib](../models/selected.joblib). [Model metadata](../models/model.json) records the dataset checksum, input constraints, calibration and support cutoff.

### Intended use

Explore relative changes in steady, still-air cruise on the single conventional electric aircraft template at 15, 18 or 21 m/s. The input must contain exactly the eleven bounded numeric parameters in [aircraft.json](../configs/aircraft.json). The payload, atmospheric properties and technology package are fixed. A different topology, intermediate speed, out-of-bounds value, excluded challenge combination or excessive nearest-neighbor distance causes refusal. In particular AR ≥11 combined with arm ≤0.78 m is withheld.

Predict angle of attack and elevator in degrees, log total CD, and four slopes per radian. Geometry, CG, structural mass, required lift, Reynolds number and physics features are computed directly. Features include required CL²/(π AR), CG moment terms, inverse aspect ratio, area and tail ratios. No solver output is an input. Exponentiation keeps drag positive. The synchronous path derives L/D, power, range, margin and constraint slack from the predictions. Body-induced forces are excluded. See the [physics limits](DATA.md) before interpreting any output.

### Selection and training

All transforms use training cases only. The regression sample includes unstable aircraft and excludes unbounded trims and suspect flow. Logistic models use physical labels from the full training split with a 0.5 cutoff. Only nine training examples failed trim and three triggered the heuristic flow flag. The classifier cannot reliably establish validity in rare or separated-flow regimes. Explicit elevator, alpha and power limits are also enforced.

All model families use the same principal features. Ridge uses penalty 0.1. Quadratic regression adds all pairwise products and squares. Gradient boosting fits a separate histogram model per target. The GP uses a Matérn 5/2 kernel with fixed anisotropic length scales, a shared covariance and up to 1,500 standardized randomly selected training cases. No sparse GP is required. Each PyTorch network uses three 128-unit SiLU layers, Smooth L1 loss, AdamW, batch size 512, up to 110 epochs, scheduled learning rate and 14-epoch early stopping. The training script exports dense weights for NumPy CPU evaluation. See [the training implementation](../src/train.py) and [all validation scores](validation.csv).

![Validation learning curves](learning.png)

| Family at full budget | L/D p95 error | Range p95 error | Margin MAE | Selection p95 |
|---|---:|---:|---:|---:|
| Linear ridge | 1.415% | 1.197% | 0.00601 | 0.120 ms |
| Quadratic ridge | 0.169% | 0.145% | 0.00041 | 0.151 ms |
| Matérn GP | 0.185% | 0.159% | 0.00070 | 0.277 ms |
| Trees, seed 19 | 1.229% | 1.055% | 0.00565 | 4.731 ms |
| Neural network, seed 19 | 0.171% | 0.149% | 0.00068 | 0.169 ms |
| Five-network ensemble | 0.117% | 0.101% | 0.00053 | 0.208 ms |

The selection rule used the lowest measured p95 among qualifying family representatives, using predeclared seed 19 for stochastic single models. Two other neural seeds timed within a few microseconds of ridge. Timing differences this small are machine-dependent. The linear model passed the validation thresholds, was fastest under the representative rule and runs directly in the offline HTML. The ensemble gave the lowest validation range error. No selection changes followed locked testing.

Distance is Euclidean in the eleven unit-range inputs, with speeds grouped and the excluded region separately enforced. A validation 99th-percentile cutoff of 0.670001 was fixed before calibration. For each target independently take the maximum absolute residual over valid speeds per accepted calibration aircraft, then the finite sample order statistic at ceil(0.9 × (n+1)). There were 498 accepted groups. Half widths include 1.941 km range, 0.2268 L/D and 0.01513 MAC. This covers the three sampled speeds together for an individual target. It does not give joint coverage of every output, physics uncertainty or protection against optimizer selection.

### Locked performance

The [scorecard](scorecard.json) includes fractions within the numerical noise bands, coverage by speed, widths, confusion counts, rankings and group bootstrap intervals. The [original locked file](locked.json) is preserved. Its challenge false-feasible value used a conservative training sentinel of 1 for zero positive predictions. The scorecard marks that undefined fraction null. This reporting correction changed no predictions or thresholds.

| Quantity | All valid labels | Accepted valid labels |
|---|---:|---:|
| Number | 1,498 | 1,489 |
| L/D median / p95 relative error | 0.394 / 1.509% | 0.392 / 1.509% |
| Range median / p95 relative error | 0.346 / 1.273% | 0.342 / 1.276% |
| CD median relative error | 0.395% | 0.393% |
| Alpha / elevator MAE | 0.053 / 0.116° | 0.053 / 0.116° |
| Static margin MAE | 0.00606 MAC | 0.00606 MAC |

The 95% intervals from 500 geometry bootstrap draws were 1.353–1.794% for L/D p95, 1.171–1.511% for range p95 and 0.00560–0.00653 MAC for margin MAE. At 15, 18 and 21 m/s, mean absolute range errors among the predicted top ten supported reference-feasible cases were 1.33, 0.87 and 0.66 km.

| Slope | MAE per radian | Noise band | In band | Sign agreement outside | Simultaneous coverage |
|---|---:|---:|---:|---:|---:|
| Lift / α | 0.00883 | — | — | — | 89.2% |
| Pitch / α | 0.03123 | ±0.03 | 2.34% | 99.73% | 90.4% |
| Roll / β | 0.00271 | ±0.005 | 0% | 100% | 90.4% |
| Yaw / β | 0.00183 | ±0.005 | 0% | 100% | 88.8% |

The explorer marks signs inconclusive when an interval overlaps its noise band. Uniform lateral signs limit evidence about reversals. Geometry-level coverage was 88.4% for L/D, 88.6% for range and 91.4% for margin. All 1,500 attempted cases entered the feasibility audit, including two out-of-bounds trims. Nine requests abstained. Among accepted inputs, true positives, false positives, false negatives and true negatives numbered 411, 11, 11 and 1,058. Recall counting abstentions as missed positives was 96.71%.

All 600 challenge requests were refused. Diagnostic predictions on 598 valid labels gave p95 errors 1.83% L/D and 1.54% range, but coverage fell to 74% on margin and 69% on pitch slope. Keep the excluded region closed. Inspect [worst cases](test-worst.csv), [speed and loading groups](test-subgroups.csv) and [challenge diagnostics](challenge-predictions.csv) separately.

The [runtime and research findings](RELEASE.md) include interface latency, independent solver discrepancies and limits of the original acceptance screen.
