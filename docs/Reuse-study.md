# BurstLab follow-up · Reuse before speculative startup

25 December 2026 · Single-host SimPy experiment · Huawei Region 5, Day 30

**Mean window P95 fell from 2.553 s for the CIDRE adaptation to 1.414 s for BurstLab.** The change was −44.63% on 24 previously unused test minutes. Replacing AIMD with a fixed limit under the same reuse rule gave 1.413 s. These results support the admission rule. They leave the incremental value of AIMD unresolved.

This is a separate experiment from the [original eight-window report](Full-submission.md). In the original comparison, AIMD alone did not establish a benefit over tuned fixed K. All numbers below use the new windows.

## What changed

**BurstLab** is the reuse-aware AIMD algorithm. The saved data uses `reuse` for BurstLab, `adaptive` for Original AIMD and `reuse_fixed` for the fixed-limit ablation.

The original controller decides **how many** startups may be in progress. The extension also asks **whether another startup for the same function is warranted**. The scheduler already checks warm hits first.

1. When the host has no matching worker, admit the first start within the existing global limit.
2. Count matching outstanding requests, including requests still eligible for warm reuse during a speculative launch. Count resident matching workers, including those starting or running.
3. If the request count is at most 32 times the worker count, wait for reuse. Other functions can still proceed.
4. Above that threshold, race a warm match against a new startup. A losing startup continues consuming resources. All admissions still respect K, CPU and memory.

The original per-image history, two-reading backoff, halving, additive recovery, warm dispatch and timeouts are unchanged. BurstLab inherits the existing controller. We have not tested the threshold on another trace day or platform. A count threshold ignores differences in service time and can delay scale-out for slow functions.

The change budget uses source lines relative to the original 47-line adaptive module at commit 340767f. Seven added lines in [adaptive.py](../burstlab/algorithms/adaptive.py) plus three additions and one deletion in the [scheduler](../burstlab/simulation/scheduler.py) give 11 / 47 = 23.4%. This counts controller and dispatch logic including whitespace. Configuration wiring, experiments, tests and UI changes are outside that measure. The percentage describes source edits only.

## Evaluation boundary

We explored unconditional waiting, speculative starts and several backlog thresholds using development, validation and already-examined test minutes. Unconditional waiting caused many timeouts at high demand. We chose the threshold of 32 heuristically before running the follow-up. This prior exploration gave the new design extra development effort. The follow-up does not establish that 32 is optimal.

The frozen evaluation uses the original composite function identities, chronological split, cached Alpine measurements, eight CPU cores, 2,048 MB of RAM, three-second timeout and five-second failure penalty. Each method had five final candidates on the same two validation minutes and ten seeds. BurstLab keeps the previously selected slowdown thresholds 1.1 and 1.4 and history length five. Its five candidates varied initial K. The static ablation varied fixed K over the same grid of 1, 2, 4, 6 and 8. Both selected 8. All six reference configurations reproduced their original validation choices, including CIDRE's idle multiplier of 4.

The follow-up takes the middle eligible observed minute in each of 24 chronological strata of the test partition, excluding the boundary minutes and all minutes within two minutes of any original window. No test outcome determines inclusion. These 28,156 requests are from the same trace day. The maximum recorded peak was 160 requests/s, below the development burst threshold of 320. Same-day windows can remain correlated. Test seeds are paired across methods. The primary estimate is the equally weighted average of window-by-seed P95s. It is distinct from a pooled request percentile.

## Recorded arrivals

| Method | Mean P95 ± SD (s) | P99 (s) | Success/s | Failure | Starts/min |
|---|---:|---:|---:|---:|---:|
| Reuse fixed K = 8 | 1.4131 ± 0.1163 | 2.145 | 19.260 | 0.542% | 75.14 |
| BurstLab | 1.4137 ± 0.1176 | 2.147 | 19.254 | 0.543% | 75.16 |
| CIDRE adaptation | 2.5533 ± 1.4702 | 3.586 | 16.089 | 7.610% | 278.16 |
| Original fixed K = 4 | 3.1875 ± 1.3660 | 4.396 | 16.111 | 9.193% | 275.48 |
| Launch rate | 3.1971 ± 1.5067 | 4.199 | 15.311 | 10.256% | 245.22 |
| Original AIMD | 3.2336 ± 1.3957 | 4.414 | 16.044 | 9.411% | 277.26 |
| Ilúvatar adaptation | 3.3094 ± 1.5461 | 4.221 | 14.457 | 13.538% | 363.19 |
| KPA adaptation | 3.4637 ± 1.4220 | 4.918 | 14.676 | 13.033% | 367.73 |

The primary follow-up contrast is BurstLab minus CIDRE. It favored reuse in all 24 window means. The difference was −1.140 s, with a 95% paired block-bootstrap interval of [−1.745, −0.609] s. Each of 10,000 draws resampled whole minute blocks with all ten seeds kept together. The exact two-sided Wilcoxon signed-rank test over window means gave W = 0, p = 1.19 × 10⁻⁷ and rank-biserial effect −1. The SD in the table describes the 240 run percentiles per method. Only the 24 window means enter the test.

Against fixed K with the same reuse rule, BurstLab tied in 23 window means and lost in one. Its P95 was 0.553 ms higher (p = 1.00). The near tie should not be presented as proof of equivalence. Both approaches issued substantially fewer starts than CIDRE. Mean queue time was 164 ms for BurstLab and 315 ms for CIDRE. The one-second SLO violation rate fell from 26.97% to 20.48%.

## Exploratory checks

| Scenario | CIDRE P95 | BurstLab P95 | Reuse fixed P95 | BurstLab change vs CIDRE |
|---|---:|---:|---:|---:|
| Uniform within each minute | 1.810 s | 1.325 s | 1.324 s | −26.80% |
| Sudden, fivefold for five seconds | 3.146 s | 1.640 s | 1.640 s | −47.88% |
| Bursty, doubled arrivals | 4.363 s | 1.683 s | 1.673 s | −61.43% |
| Overloaded, fivefold arrivals | 5.000 s | 2.576 s | 2.639 s | −48.47% |

These are transformations of the same windows, with no retuning. Under overload, BurstLab had the lowest mean P95, but its failure rate was still 12.41% and the difference from reuse fixed was inconclusive (p = 0.125). CIDRE hit the five-second penalty ceiling in several contrasts. A penalized P95 can move sharply when failures cross 5%. The figures compare simulator adaptations on a locally calibrated host. No production deployment or full CIDRE replication was performed. The Docker cold-path validation in the original paper does not independently validate this new reuse rule.

## Reproduction

Run from the project root after installing dependencies. The following check needs only the saved evidence.

```powershell
py -m scripts.verify_reuse
```

For a fresh reproduction, use the [original preparation instructions](Reproduction.md#prepare-the-trace). Run the reservation command once if data/cache/reuse_v1 is absent. Use a new destination for each campaign.

```powershell
py -m scripts.reserve_reuse
py -m scripts.reuse_study --out results/reuse_repeat
py -m scripts.reuse_stress --root results/reuse_repeat
py -m scripts.verify_reuse --root results/reuse_repeat
```

[Settings and windows](evidence/reuse_v1/settings.json) · [Validation](evidence/reuse_v1/validation.csv) · [Run records](evidence/reuse_v1/metrics.csv) · [Summary](evidence/reuse_v1/summary.csv) · [Window means](evidence/reuse_v1/windows.csv) · [Inference](evidence/reuse_v1/inference.csv) · [Stress checks](evidence/reuse_v1/stress/summary.csv)
