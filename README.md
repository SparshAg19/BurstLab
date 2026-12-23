<p align="center">
  <img src="docs/assets/burstlab.svg" width="100%" alt="BurstLab — Adaptive concurrency control for serverless cold starts. The Huawei replay peaks at 242 requests per second.">
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#how-it-works">Controller</a> ·
  <a href="#results">Results</a> ·
  <a href="#huawei-trace">Huawei trace</a> ·
  <a href="#docker-calibration">Docker</a> ·
  <a href="#experiments">Experiments</a> ·
  <a href="#reading-the-reports">Reports</a>
</p>

# BurstLab

**When requests arrive in a burst, should a serverless host start more containers or let the current ones finish first?**

Starting too many containers at once can slow down initialization. Starting too few leaves requests waiting in the queue. BurstLab tests whether **adjusting the number of simultaneous cold starts** can reduce the time experienced by the slowest requests.

Five scheduling policies replay the same workload on a simulated host. The main comparison is the difference in 95th-percentile response time (P95) between an adaptive controller and the best fixed limit found on validation data.

> **Research status** · The simulator, trace loader and Docker probe are working. The Huawei results below cover a short sample. Full-day evaluation is still pending.

## Quick start

You need Git and **Python 3.11+**. The first experiment uses a built-in synthetic workload and runs without Docker or a dataset download.

```sh
git clone https://github.com/SparshAg19/BurstLab.git
cd BurstLab
python -m venv .venv
```

Activate the environment with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` on macOS or Linux. Run the following commands from the repository root.

```sh
python -m pip install -e .
python -m pytest -q
python -m scripts.run_experiment --condition bursty --timing original
```

Open **`results/comparison/bursty/original/`**. Start with `comparison.csv` for the five policies, `ci.csv` for the uncertainty in the main comparison and `controller.png` to see how the limit changed.

<details>
<summary><strong>Windows without activation and offline options</strong></summary>

These PowerShell commands use Python 3.12. Substitute your installed version as needed.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m scripts.run_experiment --condition bursty --timing original
```

If only NumPy and pandas are available, use the standard library test runner and skip plots.

```sh
python -m unittest discover -s tests
python -m scripts.run_experiment --condition all --no-plots
python -m scripts.run_ablation --condition bursty --baselines fixed --no-plots
```

The scheduler prefers SimPy and announces when it uses the offline heap-based event queue. Check `settings.json` for the engine used. The editable install reads [requirements.txt](requirements.txt).

</details>

## How it works

**K is the maximum number of containers that may initialize at once.** A warm container can serve a matching request even when all K startup slots are occupied, provided a CPU core is available.

```mermaid
flowchart TD
    A[Request arrives] --> B{Matching idle container and free CPU?}
    B -->|Yes| C[Execute request]
    B -->|No| D[Queue request]
    D -->|Warm slot becomes available| C
    D -->|Policy admits a start and resources fit| E[Initialize container]
    E --> F[Measure startup duration]
    F --> C
    F --> G[Update adaptive limit K]
    G -. Controls future starts .-> D
    C --> H[Return container to idle pool]
    style G fill:#58e4bd,color:#0b192b,stroke:#188b78
    style D fill:#ffdbad,color:#0b192b,stroke:#bd7632
```

The adaptive controller tracks a separate rolling median for each image. Using the median limits the influence of one unusually slow launch.

$$
S = \frac{\text{median of the last five startup times for this image}}{\text{isolated median startup time for this image}}
$$

| Observation | Next decision |
| --- | --- |
| Two consecutive readings above the upper threshold for one image | Halve K, round down and keep at least one slot |
| Below the lower threshold with requests waiting | Add one slot within CPU and memory limits |
| Otherwise | Keep K unchanged |

For example, if an image normally starts in 400 ms and its recent median is 800 ms, its slowdown is **2×**. With an upper threshold of 1.8, two consecutive readings at that level reduce K from 4 to 2. Starts already in progress finish normally.

### Five policies, one simulator

| Policy | Admission decision |
| --- | --- |
| [Adaptive](burstlab/algorithms/adaptive.py) | Adjust K using measured startup slowdown and queue state. |
| [Fixed limit](burstlab/algorithms/fixed_limit.py) | Keep one validation-selected K throughout the test. |
| [CIDRE](burstlab/algorithms/cidre.py) | Wait for reuse, start a container or race both options. |
| [Ilúvatar](burstlab/algorithms/iluvatar.py) | Increase or reduce concurrency based on smoothed host load. |
| [Knative KPA](burstlab/algorithms/knative_kpa.py) | Estimate demand over stable and panic windows. |

<details>
<summary><strong>Model assumptions and differences from deployed systems</strong></summary>

- The [scheduler](burstlab/simulation/scheduler.py) gives each active container one core and each resident container a fixed memory allocation. It evicts the oldest idle container first under memory pressure. A deadline tie counts as a timeout. Accounting ends at the last response or timeout.
- Startup duration equals the isolated time multiplied by a concurrency factor and median-one lognormal noise. The model interpolates between 1, 2, 4 and 8 simultaneous starts, caps the factor above 8 and holds it fixed for each launch. It cannot capture changing contention mid-start. Seeds and request positions pair the noise across policies.
- [CIDRE](https://ds2-lab.github.io/pdfs/asplos25-cidre.pdf) uses observed idle time and service history to estimate wasted launches. The winner executes once. A losing startup may finish and become reusable. Distributed control and cache policies are omitted.
- [Ilúvatar](https://afuerst.github.io/assets/Il%C3%BAvatar.pdf) uses a smoothed busy-slot fraction in place of system load average. Scheduling events update the limit at least 100 ms apart. The host cannot overcommit.
- [Knative KPA](https://knative.dev/docs/serving/autoscaling/kpa-specific/) uses 60-second stable and 6-second panic windows. Panic begins when rounded short-window demand reaches twice the busy-slot count, with a minimum reference of one. The peak target is held for 60 seconds after the last crossing. One shared pool replaces Kubernetes pod management and per-revision routing.

All policies share resource limits, warm reuse, eviction and timeout rules. These comparisons apply to the simulated policies. Actual platform performance requires separate measurement.

</details>

## Results

### Huawei Region 5 · Day 30

![Mean P95 and failure rate for all five policies. Fixed K at 521 ms and adaptive at 682 ms had the two lowest mean P95 values.](docs/assets/latency.svg)

The pilot used the first 120 seconds of the validation and test partitions, original arrival timing, one workload copy and five paired seeds. The header shows the **9,611 test requests** grouped into one-second intervals. The simulator used a locally measured Docker startup profile.

**Fixed K = 4 had the lowest observed mean P95.** Adaptive was 161 ms slower on average. The paired 95% interval ranged from **104 ms faster to 2,586 ms slower** for adaptive. It includes zero, so this sample cannot establish which policy has lower P95.

### Synthetic reproducibility check

The quick-start workload uses the default startup model. The following reference run used five seeds and the offline event queue.

| Scenario | Adaptive P95 | Fixed P95 | Adaptive − fixed | 95% interval |
| --- | ---: | ---: | ---: | ---: |
| Bursty, original timing | 1.689 s | 1.417 s | +0.271 s | +0.190 to +0.350 s |

Negative differences favor adaptive. Fixed K performed better on this synthetic fixture. Differences are calculated before rounding.

## Huawei trace

1. Run `python -m scripts.download_dataset` to create `data/raw/` and print the download links.
2. Download the **Region 5 requests** and **Region 5 cold starts** archives from the [Huawei Public Cloud Trace 2025 release](https://github.com/sir-lab/data-release/blob/main/README_data_release_2025.md).
3. Extract both archives into `data/raw/R5/`. The loader selects `part-*.csv` for requests and `day_30.csv` for cold starts.

```sh
python -m scripts.run_experiment --requests data/raw/R5 --starts data/raw/R5 --condition normal --timing original --out results/huawei
```

> This command uses the full chronological partitions with the default startup model. The pilot above used short slices and Docker calibration. The loader reads the selected files into memory. Allow additional memory and disk for replay copies, per-request logs and bootstrap sampling.

<details>
<summary><strong>Input schema, cleaning and chronological split</strong></summary>

Separate folders also work with `--requests data/raw/requests --starts data/raw/starts`. You can pass individual CSV or CSV.gz files. Omit `--starts` for request-only replay. Cold-start files should contain a day column or only Day 30 data.

| Source field | Use |
| --- | --- |
| `time_frontend` | Arrival time in seconds |
| `funcName` | Function and image key |
| `runtimeCost` | Execution time in seconds |
| `requestID` | Deduplication and cold-start matching |
| `totalCost_cold_start` | Median observed cold-start cost per matching request |

The [loader](burstlab/data/loader.py) also accepts `arrival,image,runtime` CSVs. It drops invalid timestamps, missing keys and nonpositive runtimes. Stable sorting preserves simultaneous arrivals with distinct IDs. Without IDs, identical triples count as duplicates. Production cold-start observations go to `observed.csv` for descriptive analysis. They do not set the isolated reference.

One local import yielded **3,402,136 cleaned requests** and **24,067 request IDs** matching cold starts.

The [splitter](burstlab/data/splitter.py) reserves roughly 50% for development, 16.67% for validation and 33.33% for testing. It moves boundaries to minute starts to keep each minute together. See `settings.json` for exact counts. Validation selects fixed K and adaptive thresholds independently by minimum mean P95, breaking ties in configuration order.

</details>

## Docker calibration

![Median batch maximum startup time rises from 779 ms for one launch to 1,667 ms for eight simultaneous launches.](docs/assets/docker.svg)

Start Docker with Linux containers enabled. The first command measures your machine. The second uses those measurements in a synthetic comparison.

```sh
python -m scripts.validate_with_docker --repeats 10
python -m scripts.run_experiment --calibration results/docker/calibration.json --condition all --out results/calibrated
```

For calibrated Huawei replay, add `--calibration results/docker/calibration.json` to the Huawei command and choose a fresh output directory.

The [probe](burstlab/docker_validation/cold_start_probe.py) pulls `python:3.12-slim` once, then runs synchronized launches in randomized batch order. Timing includes the Docker CLI, container runtime, Python imports and cleanup. Image download time is excluded.

| Output under `results/docker/` | Contents |
| --- | --- |
| `docker.csv` | Individual launch timings for all 150 launches |
| `calibration.json` | Isolated median and relative batch maxima from even trials |
| `validation.csv` | Measured and simulated maxima from odd trials, with signed percentage error |

On one machine, the mean absolute percentage error was **4.95% across 20 held-out batches**. This measures how closely the model reproduced local batch maxima. It does not measure end-to-end accuracy on Huawei infrastructure. Record the image digest, Docker version and host limits when repeating the experiment.

## Experiments

```sh
# Five policies, three load levels and two timing modes
python -m scripts.run_experiment --condition all --timing both --seeds 5 --baselines all

# Feedback, thresholds, capacity and burst intensity
python -m scripts.run_ablation --condition bursty --baselines fixed

# Rebuild reports from saved runs
python -m scripts.run_experiment --report-only --out results/comparison
```

| Option | Effect |
| --- | --- |
| `--condition normal`, `bursty`, `overloaded` | Replay 1, 2 or 5 simultaneous copies of each request. |
| `--timing original` | Preserve arrival timestamps. Only normal/original leaves the cleaned workload unchanged. |
| `--timing uniform` | Randomize arrivals within each minute while preserving counts and function/runtime pairs. |
| `--baselines fixed` | Compare adaptive with tuned fixed K. Ablation runs add their own variants. |
| `--iterations 100` | Shorten the bootstrap for a smoke test. The default is 10,000. |
| `--out PATH` | Keep different datasets and calibrations in separate directories. |

The [ablation sweep](configs/ablation_configs/sweep.yaml) compares feedback off with the matching initial fixed K, substitutes CPU feedback and varies thresholds, budgets and load. Each condition retunes fixed K and adaptive thresholds. Treat test-set sensitivity findings as exploratory.

Edit [default settings](configs/default.yaml) using JSON syntax. The built-in 12-minute synthetic fixture already contains short bursts.

## Reading the reports

Each run writes to `<output>/<condition>/<timing>/`. Raw datasets and generated reports stay local.

| File | What to look for |
| --- | --- |
| `settings.json`, `validation.csv` | Engine, seeds, inputs, selected settings and tuning scores |
| `<policy>_<seed>.csv`, `starts_<seed>.csv` | Per-request records and adaptive startup history |
| `metrics.csv` | One row per seed and policy |
| `comparison.csv`, `summary.csv` | Mean ± sample standard deviation and numeric columns |
| `ci.csv` | Adaptive minus fixed P95, interval endpoints and whether the interval excludes zero |
| `latency.png` | First-seed cumulative latency distribution |
| `controller.png` | First-seed P95 by arrival second alongside K |
| `tradeoff.png` | Mean successful throughput versus failure rate |

**Timeouts count.** A request that misses the default 3-second deadline contributes a 5-second latency penalty. Successful latency includes queueing, initialization when needed and execution. Read P95 and P99 alongside the failure rate.

<details>
<summary><strong>Metric definitions and paired block bootstrap</strong></summary>

Queue time ends at first admission or timeout. Mean cold duration includes completed speculative starts even if unused. Throughput counts successes per elapsed second. CPU and memory percentages measure time-weighted reserved capacity. Peak memory is reported separately. Sample standard deviation requires at least two seeds.

The [paired bootstrap](burstlab/stats/bootstrap.py) draws occupied 10-second intervals with replacement. Each draw uses matching blocks across policies and seeds, recomputes request-level P95 within each seed and averages the paired differences. The 2.5th and 97.5th percentiles form a two-sided 95% interval.

The interval is conditional on the workload, seeds and block length. Check sensitivity to block length before drawing research conclusions.

</details>

---

[Simulation](burstlab/simulation/) · [Policies](burstlab/algorithms/) · [Metrics](burstlab/metrics/) · [Statistics](burstlab/stats/) · [Tests](tests/) · [Configuration](configs/)
