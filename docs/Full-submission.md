# Adaptive limits on concurrent cold starts in bursty serverless workloads

Sparsh Agarwal and Raunak • BACSE204 • Cloud and distributed systems • 24 December 2026

**Research report** • Single-host SimPy replay and local Docker validation

## Abstract

When many serverless functions need new containers together, admitting fewer starts can reduce contention but increase queueing. We study a host-wide additive-increase, multiplicative-decrease (AIMD) controller that adjusts the number of simultaneous initializations using measured startup slowdown. We replayed eight one-minute windows from Region 5, Day 30 of the Huawei Public Cloud Trace 2025 in SimPy. Ten paired seeds per window compared the controller with a tuned fixed cap, three scheduling adaptations and a launch-rate limit. We measured three cached Docker images at ten concurrency levels from one to 32. With the Alpine profile, mean window P95 under recorded arrivals was 2.842 s for AIMD and 2.847 s for fixed K. The paired difference was −5 ms with a 95% block-bootstrap interval from −48 to +32 ms. The exact two-sided window-level Wilcoxon test gave p = 1.00. Throughput fell by 0.05% and failures increased by 0.04 percentage points. The data do not establish a latency benefit. Prediction error varied across images and none of the sampled test minutes exceeded the development burst threshold. These limitations constrain conclusions about production hosts.

**Keywords** • Serverless computing • Cold starts • Admission control • AIMD • Trace replay • Tail latency

## 1. Research question

A request can reuse a suitable idle worker immediately when a core is free. Otherwise, it may wait for an existing worker or for a new container to initialize. Simultaneous starts compete for resources. A strict cap can shorten individual setups while increasing total response time through longer queues.

Does a host-wide limit driven by measured startup slowdown lower end-to-end P95 relative to a validation-tuned fixed limit, while keeping throughput loss within 2% and failure rate no higher? These are study guardrails. The primary comparison uses recorded timing at the original load. Alternate timings, loads and capacities are exploratory.

### Contribution

We isolate the effect of changing the launch cap by sharing the same warm-reuse path, host budget, startup model and deadline with the fixed controller. The study also separates changes in arrival timing from increases in request volume and tests how a flat startup cost affects the comparison.

<!-- page -->

## 2. Related work and research gap

Chiu and Jain [1] analyzed additive increase and multiplicative decrease in congestion control. Ilúvatar [2, §4.1] already applies a TCP-like AIMD regulator to running functions using system load. BurstLab measures completed setup durations and gates only workers still initializing. A ready worker can serve a request while the startup cap is full, subject to physical capacity.

CIDRE [3, §3.2] decides whether to wait for warm reuse or race a new launch. AFaaS [4] identifies contention under concurrent starts and reduces delays inside the platform. A gate can complement such runtime optimizations, although a flatter startup curve may leave little benefit. Joosen et al. [5] characterize production cold starts and provide the workload source. Their data do not establish a counterfactual slowdown curve for multiple starts on the same host.

Knative [6] provides a scale-up factor that constrains replica growth. A fixed launches-per-second rule controls admission frequency. A simultaneous-start cap releases a slot on completion, so the admission rate also depends on setup duration. We test the latter against both a demand-based replica target and an explicitly tuned rate limit.

CASR [7] and LACE [8] study container retention and caching. LACE motivates our within-minute timing sensitivity test. Tari et al. [9] adapt CPU thresholds for autoscaling. Our CPU ablation substitutes the signal only. Barcelona-Pons et al. [10] pack workers for burst-parallel jobs, while Holmes et al. [11] accelerate snapshot restoration. These alternatives change what has to start or the cost of starting it. Our narrower question concerns the cost of deferring a start when the runtime and workload are held fixed. We claim neither novelty for AIMD nor universal superiority over existing systems.

<!-- page -->

## 3. Dataset and workload design

### Source, licence and suitability

The Huawei Public Cloud Trace 2025 [5, 12] is a public production trace released by the SIR lab and Huawei YuanRong under Creative Commons Attribution 4.0 International. We credit those providers and Joosen et al. The study cleans, rekeys, partitions, samples and, in secondary conditions, duplicates or redistributes records. The repository supplies event-level requests for Day 30 and cold events across multiple days. Region 5 supplies both tables and avoids the specific sampling caveats listed for Regions 1 and 3. It supports sub-minute timing comparisons and matching by request ID. A single region-day cannot represent all cloud traffic.

We use time_frontend in seconds as an arrival proxy and runtimeCost as service demand. The schema calls the former a frontend timestamp and does not establish exact ingress semantics. Using total frontend cost as execution would risk counting delays twice. A worker key combines cluster, user, function and the pool prefix of podID. We remove incomplete, nonfinite, negative-time and nonpositive-runtime observations, sort stably and retain the earliest valid record per request ID. Multiple positive cold costs per ID are summarized by their median for reference only.

| Trace audit | Count |
|---|---:|
| Raw request records | 3,406,915 |
| Retained requests | 3,361,269 |
| Distinct worker keys | 504 |
| Requests matched to cold measurements | 23,322 |
| Development / validation / test | 1,678,509 / 538,329 / 1,144,431 |

### Sampling and timing

Boundaries target 50%, 16% and 34% of chronological request counts and move to minute starts. We exclude boundary minutes and divide each partition's occupied interior minutes into ordered strata. We alternate preference for high and ordinary minutes and choose the middle eligible minute, falling back to the stratum midpoint. High means a one-second peak strictly above the development 95th percentile of minute peaks, 320 requests/s. We retain three development minutes for Docker, two for tuning and eight for testing. The eight test minutes contain 8,233 requests and peak at 8–134 requests/s. None qualifies as high under this definition. The study therefore cannot establish a benefit for naturally extreme bursts.

Each minute starts empty. Normal retains the trace. Sudden multiplies requests during seconds 30–35 by five, excluding second 35. Bursty doubles all arrivals at their original timestamps, and overload multiplies them by five. These are controlled stress scenarios. Uniform timing independently relocates the same function and runtime records inside their original minute. It preserves counts but can spread a synthetic spike across that minute. Test windows are disjoint and temporally separated. Independence within a single day remains an assumption.

<!-- page -->

## 4. Controller and contention model

SimPy schedules arrivals, expiration, setup completion, service completion and timeout events. Each starting or running worker reserves one of eight cores. Each resident worker uses 128 MiB of a 2,048 MiB budget. An idle worker expires after two seconds or can be evicted under memory pressure. Eligible waiting requests are served oldest first, with matching warm workers considered before fresh starts. One worker executes one request at a time.

### The AIMD rule

Start with the fixed K selected on validation. For each worker key, collect completed setup durations excluding queue time. After a full window of three or five observations, divide its median by the isolated reference for the modeled image. Two successive readings above the upper threshold halve K, rounding down with a floor of one. A reading below the lower threshold with a backlog adds one slot up to physical capacity. Otherwise K holds. A decrease never cancels a launch already in progress. Slow feedback may miss the first wave of a burst.

### Startup duration at admission

The initial cached Python 3.12 slim probe times Docker CLI launch, interpreter imports and container exit. Ten trials at each level yielded 150 individual timings. Even trials fit the median of batch maxima divided by the isolated median of 0.779 s. Odd trials provide 20 held-out maxima. Both models assign each start a cost equal to the isolated median times a linearly interpolated slowdown at its admission rank, times lognormal noise with log mean zero and log SD 0.06. This noise scale is assumed. Later arrivals do not retroactively change an admitted job's duration.

| Concurrent starts | Fitted multiplier | Held-out maximum MAPE |
|---|---:|---:|
| 1 | 1.000 | 5.40% |
| 2 | 1.165 | 4.60% |
| 4 | 1.429 | 5.17% |
| 8 | 2.139 | 4.64% |

Across held-out batches, mean absolute error was 54.7 ms and mean absolute percentage error was 4.95%. Each error compares the predicted maximum with the measured maximum. This check cannot establish per-request accuracy or the validity of a Huawei host model. Every function used the same pilot reference because image identity was unavailable.

### Wider validation protocol

The extended probe randomized ten concurrency levels from 1 to 32 over ten trials for each of three cached Python images. It recorded sizes, image IDs and Docker engine resources. The new model fits the running maximum of per-level median startup ratios using even trials and linearly interpolates between knots. This estimates typical individual cost, distinct from the pilot maximum. Odd trials check batch medians. A separate cold-path check replays up to 32 arrivals from around the peak of each development minute at capacities four and eight. It keeps relative timestamps and service demands, forces distinct workers and measures queue plus launch plus emulated service. It compares measured mean startup and P95 with ten-seed simulator means using MAE and MAPE. This check excludes warm caching and full application execution. The Docker validation uses an extended deadline to avoid censoring slow completions. It measures CLI wall time and emulates service by sleeping on a host thread. Image variants differ in their operating-system layers, so size alone cannot explain any difference.

<!-- page -->

## 5. Baselines and fairness

Each main policy gets five candidate settings evaluated on both validation minutes and ten identical seeds. The lowest mean P95 wins, with ties resolved by lower validation failure rate and then grid order. We added this tie rule after observing that several validation grids saturated at the timeout penalty. We reran all comparisons with it. Settings for the wider study are frozen across all eight test minutes, four load conditions and both timing modes after tuning on normal, original arrivals. Image and capacity sensitivity runs retune on the same validation minutes for their respective model. Fixed K is selected first and supplies AIMD's starting point. No extra search over initialization is performed. Four-core comparisons use four candidates per policy because only four fixed caps are feasible.

| Policy | Mechanism and tuning |
|---|---|
| Fixed | Same setup gate with constant K. Candidate caps on eight cores are 1, 2, 4, 8 and 7. |
| Adaptive | Low/high/window triples of 1.1/1.4/3, 1.2/1.8/5, 1.4/2.2/5, 1.1/1.4/5 and 1.2/1.8/3. |
| CIDRE adaptation | Race a warm wait with provisioning. Disable speculation when observed idle time exceeds a multiple of median service, then restore it when warm delay exceeds median startup. Multipliers are 1, 0.5, 2, 0.25 and 4. |
| Ilúvatar adaptation | Regulate all active work using a smoothed busy fraction sampled at scheduling events at least 100 ms apart. Thresholds are 0.85, 0.70, 0.95, 0.60 and 0.80. |
| KPA adaptation | Convert observed shared demand to target replicas with 60 s stable and 6 s panic averages. Per-worker targets are 1, 0.8, 0.6, 0.9 and 0.7. |
| Launch rate | Space new starts at least 1/r seconds apart for r of 1, 2, 4, 8 or 16 starts/s. This is a separate control, not Knative's scale-up factor. |

CIDRE uses the last 100 service and setup observations and warm reuse idle time as a proxy for the last created container's idleness. A losing speculative launch continues to consume resources. We omit CIDRE's full cache replacement, Ilúvatar's heterogeneous queues and overcommit, and Knative's distributed routing, reconciliation and scale-to-zero machinery. KPA uses a shared pool and holds its peak target for 60 seconds after a panic crossing. Tests check CIDRE Algorithm 1's strict comparisons at a multiplier of one, Ilúvatar-style backoff and Knative's 60-second, 10% and twice-demand settings. Published speedups are not directly comparable on this different trace and host.

<!-- page -->

## 6. Metrics and statistical plan

Latency runs from arrival to completion. A timeout at three seconds receives a common five-second penalty in P95 and P99. A one-second research SLO is violated by a failure or latency above one second. It is a study choice, not a Huawei guarantee. Queue delay ends at first admission or timeout. Cold count includes all launches, even losers and timeouts. Startup means cover completed initializations. Warm-hit P95 covers successful warm service. We also count speculative losses and fallback references. Successful throughput uses elapsed simulation time from first arrival to final outcome. CPU and mean memory are time-weighted reserved fractions. Peak memory is the maximum resident fraction. These are modeled reservations.

For each window and seed, subtract fixed P95 from adaptive P95 using linearly interpolated sample percentiles. Report equal-weight means and sample SD across the 80 runs per policy. For the primary 95% percentile interval, resample eight whole minute blocks with replacement 10,000 times, keeping policies and seeds paired. A sensitivity check also resamples 15- or 30-second sub-blocks inside sampled minutes and recomputes P95.

We use an exact two-sided Wilcoxon signed-rank test at α = 0.05 on the eight window-mean paired differences. Zero differences are omitted and absolute ties get average ranks. The signed rank-biserial effect is positive when adaptive is slower. We also report the pooled window-by-seed test as exploratory because seeds on one trace share arrivals. The primary test assumes approximately symmetric, independent window differences. Eight windows offer limited power. Other conditions are descriptive and cannot support multiple confirmatory claims.

### Validation decisions and checks

The primary profile is Python 3.12 Alpine. We chose the second image before its curve and test results were available because the first five Slim trials overlapped or may have overlapped an earlier simulation. We paused those simulations and ran the final study after all Docker trials finished. Other activity on the laptop was not controlled. The initial 4.95% error applies only to the earlier four-level pilot.

On Alpine, validation selected fixed K = 4, adaptive thresholds 1.1 and 1.4 with a five-start window, CIDRE idle multiplier 4, load threshold 0.85, KPA target 0.6 and 16 starts/s. Every validation setting for the rate control reached the five-second P95 ceiling. The failure-rate tie rule distinguished the 16/s setting (9.67% failures) from 1/s (97.39%). This censoring limits the resolution of the P95 comparison.

### Replication unit

There are 80 paired window-by-seed observations in each condition, but only eight distinct test minutes. We preserve that grouping in the primary inference. The same random seed controls the per-request startup noise across policies. A controller may start a different subset of requests, so the realized set of startup observations can differ.

<!-- page -->

## 7. Docker measurements and prediction error

The local Linux Docker engine reported version 29.10.2, 20 CPUs and 8.17 GB of memory. The three cached images produced 3,240 calibration launches in 300 batches. Six additional development checks per image covered three windows and two caps, with 32 launches each. The three images have different base layers. Their order was fixed, so changes in host load or thermal state can also affect comparisons.

| Image | MB | 32-way | Batch MAPE | Setup MAPE | P95 MAE | P95 MAPE |
| --- | --- | --- | --- | --- | --- | --- |
| Slim | 177.5 | 4.63× | 15.9% | 19.3% | 1.04 s | 19.9% |
| Alpine | 74.2 | 4.47× | 17.8% | 11.1% | 0.48 s | 5.8% |
| Standard | 1604.2 | 4.30× | 18.9% | 13.2% | 0.87 s | 10.9% |

The batch column compares held-out batch medians with the fitted values. The setup and P95 columns summarize the six development checks per image. MAE averages absolute errors in seconds. MAPE averages the absolute error divided by the measured value, expressed as a percentage.

![Median startup slowdown at each tested level](evidence/wide/curves.png)

Points show measured training medians relative to isolation. Lines connect the monotone fitted ratios. Isolated medians were 0.859 s for Slim, 1.105 s for Alpine and 0.914 s for standard Python. At eight starts the fitted factors were 1.88, 1.65 and 1.72 respectively. Levels above eight characterize the local curve but do not affect an eight-core simulation with one core per active worker.

### Error analysis

Alpine P95 error ranged from 2.29% to 9.15% across the six checks. Its worst setup error reached 30.15%, even though the same window's P95 error was 2.98%. A good aggregate latency prediction can therefore conceal errors in individual stages. Slim P95 error reached 51.08% in the final eight-worker check. Excluding the first five potentially overlapping Slim trials changes its fitted 32-way factor from 4.63 to 4.13, based on only two remaining even trials. Treat the Slim profile as a sensitivity check.

<!-- page -->

## 8. Results under recorded arrivals

Each row summarizes eight one-minute test windows with ten paired seeds per window under the Alpine startup profile. P95 and P99 are in seconds. SD is the sample standard deviation across the 80 window-seed observations. Starts are mean counts per run. SLO percentages include failed requests.

| Method | P95 ± SD | P99 | Success/s | Starts | Failure % | SLO % |
| --- | --- | --- | --- | --- | --- | --- |
| AIMD | 2.842 ± 1.207 | 4.78 | 15.59 | 174.32 | 3.48 | 26.80 |
| Fixed | 2.847 ± 1.194 | 4.79 | 15.60 | 172.80 | 3.44 | 26.65 |
| CIDRE | 2.170 ± 1.269 | 3.81 | 16.06 | 146.65 | 2.54 | 23.57 |
| Ilúvatar | 2.778 ± 1.191 | 4.49 | 14.52 | 235.93 | 5.77 | 34.61 |
| KPA | 2.978 ± 1.192 | 5.00 | 14.38 | 252.86 | 6.39 | 31.86 |
| Rate | 2.633 ± 1.202 | 4.61 | 15.27 | 178.45 | 3.86 | 28.02 |

| Method | Setup (ms) | Wait (ms) | CPU % | RAM % | Peak RAM % |
| --- | --- | --- | --- | --- | --- |
| AIMD | 1315.5 | 184.6 | 39.4 | 64.6 | 95.6 |
| Fixed | 1293.1 | 190.0 | 38.6 | 64.3 | 94.5 |
| CIDRE | 1408.5 | 158.0 | 39.5 | 58.3 | 96.6 |
| Ilúvatar | 1424.9 | 333.8 | 48.2 | 66.1 | 96.8 |
| KPA | 1484.9 | 297.7 | 54.2 | 67.5 | 96.9 |
| Rate | 1455.2 | 192.3 | 48.8 | 66.8 | 96.9 |

### Primary comparison

AIMD minus fixed was −5.12 ms (−0.18%). The 95% whole-minute bootstrap interval was −47.52 to +32.14 ms. Two of the eight window differences were zero. The exact Wilcoxon test gave W = 10, p = 1.000 and signed rank-biserial correlation −0.048. The pooled exploratory test gave W = 319, p = 0.152 and rank-biserial correlation −0.259. Neither comparison establishes a benefit.

Throughput fell 0.053%, within the 2% allowance. Failures rose from 3.441% to 3.482%, so the no-increase guardrail failed. Mean queue delay was 5.4 ms shorter but completed setups took 22.4 ms longer on average. These component means do not sum to the change in P95. CIDRE's adaptation had the lowest observed mean P95 under these conditions. Its results cannot be transferred directly to the full published system.

### Block-length sensitivity

The 15-second sub-block interval was −60 to +83 ms. At 30 seconds it was −41 to +62 ms. Both span zero, as does the whole-minute interval. These comparisons measure sensitivity to resampling granularity within the eight selected minutes.

<!-- page -->

## 9. Timing and stress conditions

The settings selected on normal recorded validation traffic remain fixed. A negative difference favours AIMD. Intervals are paired 95% bootstrap intervals. The p-values are two-sided, window-level Wilcoxon results. Only normal recorded timing is the primary contrast.

| Load | Timing | AIMD (s) | Fixed (s) | Δ ms | 95% CI (ms) | p |
| --- | --- | --- | --- | --- | --- | --- |
| bursty | original | 4.804 | 4.987 | -184 | [-551, 0] | 1.0000 |
| bursty | uniform | 2.956 | 2.921 | +35 | [-5, 105] | 0.4375 |
| normal | original | 2.842 | 2.847 | -5 | [-48, 32] | 1.0000 |
| normal | uniform | 2.304 | 2.232 | +72 | [-13, 185] | 0.6875 |
| overloaded | original | 5.000 | 5.000 | +0 | [0, 0] | 1.0000 |
| overloaded | uniform | 4.697 | 4.698 | -1 | [-4, 0] | 1.0000 |
| sudden | original | 3.096 | 2.914 | +181 | [0, 438] | 0.1562 |
| sudden | uniform | 2.216 | 2.166 | +50 | [1, 126] | 0.1094 |

![P95 change and paired intervals by workload and timing](evidence/wide/effects.png)

The doubled workload moved from a 184 ms average advantage under recorded timing to a 35 ms disadvantage under uniform timing. Only one recorded window had a nonzero difference. Its failure rate comparison, averaged over all runs, was 0.383 percentage points worse for AIMD. The apparent reversal is exploratory. For the sudden spike, the lowest observed P95 shifted from the rate limiter to the CIDRE adaptation after redistribution.

With five simultaneous copies and recorded timing, all six main methods reached the five-second timeout penalty at P95. A zero-width interval here reflects saturation of the metric. It does not establish equivalent service quality. AIMD had 0.267 percentage points more failures than fixed in this case.

<!-- page -->

## 10. Sensitivity, limitations and conclusion

### What changed when feedback changed?

On normal recorded traffic, turning feedback off reproduced fixed K exactly. Replacing slowdown with a rolling median of busy-core fraction at startup completions, with thresholds 0.55 and 0.85, gave P95 of 2.935 s. The always-speculate control gave 2.589 s. Holding the history at five samples and changing the low/high pair from 1.1/1.4 to 1.2/1.8 and 1.4/2.2 gave 2.842, 2.868 and 2.899 s respectively. We retained the validation-selected setting.

Under a flat startup cost both methods reached 1.477 s. Reducing the budget to four cores and 1,024 MiB gave 3.574 s for AIMD and 3.569 s for fixed, a +4 ms difference with just one nonzero window.

The Slim profile yielded an adaptive-minus-fixed difference of +43 ms (95% interval −50 to +145 ms). Standard Python yielded +0.31 ms (−29 to +26 ms). None of the three image profiles established a directional advantage.

### Limits of the evidence

The test minutes form a small, deliberately spaced sample of one day. A whole region's traffic was projected onto a single modeled host. Actual placement, cache contents, image assignment and startup overlap are unknown. Each profile supplies one reference to all functions. The calibrated curve applies a fixed cost at admission and does not update ongoing work when other containers start or finish. A different runtime, multi-tenant pressure, storage path or CPU quota could change both slowdown and policy ranking.

CLI execution includes process creation and teardown. The Docker check forces cold starts and emulates service, so it cannot validate production warm reuse, controller behavior or failure rates. The full baseline systems were not deployed. All eight minutes begin empty and the first ten seconds are recorded separately as an early-period proxy. Actual burst onset can occur later.

### Conclusion and next experiment

The measured evidence does not support replacing the tuned fixed cap with this AIMD rule. A follow-up should sample additional region-days with verified natural bursts, preserve warm state through a pre-roll, collect per-image startup traces on a controlled cloud host and run a live mixed warm/cold controller comparison. A larger independent sample would help distinguish small latency differences from normal variation.

### Team responsibilities

Sparsh Agarwal leads controller design, simulation architecture, Docker validation and sensitivity analysis. Raunak leads trace processing, baseline implementation, replay, metrics and statistical evaluation. Both share literature review, verification and writing.

<!-- page -->

## References

[1] Chiu, D.-M., and Jain, R. (1989). [Analysis of the increase and decrease algorithms for congestion avoidance in computer networks](https://doi.org/10.1016/0169-7552%2889%2990019-6). Computer Networks and ISDN Systems, 17(1), 1–14.

[2] Fuerst, A., et al. (2023). [Ilúvatar: A fast control plane for serverless computing](https://doi.org/10.1145/3588195.3592995). HPDC. See §4.1 on concurrency regulation.

[3] Liu, Q., et al. (2025). [Concurrency-informed orchestration for serverless functions](https://doi.org/10.1145/3676641.3716253). ASPLOS. See §3.2, Algorithm 1.

[4] Chai, X., et al. (2025). [Fork in the road: Reflections and optimizations for cold start latency in production serverless systems](https://www.usenix.org/conference/osdi25/presentation/chai-xiaohu). USENIX OSDI.

[5] Joosen, A., et al. (2025). [Serverless cold starts and where to find them](https://doi.org/10.1145/3689031.3696073). EuroSys. [Open manuscript](https://arxiv.org/abs/2410.06145).

[6] Knative Serving. [KPA-specific autoscaling settings](https://knative.dev/docs/serving/autoscaling/kpa-specific/). Stable and panic windows, panic threshold and maximum scale-up rate. Accessed 24 December 2026.

[7] Chen, Y., et al. (2025). [CASR: Optimizing cold start and resources utilization in serverless computing](https://doi.org/10.1016/j.future.2025.107851). Future Generation Computer Systems, 170, 107851.

[8] Huang, C., et al. (2026). [LACE: Mitigating cold-starts in serverless with a multi-task mixture-of-experts caching](https://doi.org/10.1007/s44443-026-00473-4). Journal of King Saud University Computer and Information Sciences, 38, 93.

[9] Tari, M., Ghobaei-Arani, M., and Pouramini, J. (2026). [Dynamic CPU threshold adaptation for Knative serverless auto-scaling: A workload-aware approach](https://doi.org/10.1016/j.comnet.2026.112665). Computer Networks, 288, 112665.

[10] Barcelona-Pons, D., et al. (2025). [Burst computing: Quick, sudden, massively parallel processing on serverless resources](https://www.usenix.org/conference/atc25/presentation/barcelona-pons). USENIX ATC.

[11] Holmes, B., et al. (2026). [Rethinking process snapshots for near-warm serverless cold starts](https://www.usenix.org/conference/osdi26/presentation/holmes). USENIX OSDI.

[12] Systems Infrastructure Research lab and Huawei YuanRong. [Huawei Public Cloud Trace 2025 release and schema](https://github.com/sir-lab/data-release/blob/main/README_data_release_2025.md). [Repository attribution](https://github.com/sir-lab/data-release) and [CC BY 4.0 licence](https://creativecommons.org/licenses/by/4.0/).
