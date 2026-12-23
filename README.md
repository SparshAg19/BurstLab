# BurstLab

Does a host finish bursty requests faster if it slows down new container launches when startup times rise? BurstLab compares five policies in a shared discrete-event simulation. The primary measurement is **adaptive P95 minus validation-tuned fixed P95**, in seconds. Negative values favor adaptive.

## Quick start

The default synthetic experiment works without a Huawei download or Docker. From a terminal with Python 3.11 or newer and Git installed, run

~~~sh
git clone https://github.com/SparshAg19/BurstLab.git
cd BurstLab
python -m venv .venv
~~~

Activate the environment with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` on Linux or macOS. Then run

~~~sh
python -m pip install -e .
python -m pytest -q
python -m scripts.run_experiment --condition bursty --timing original
~~~

Open `results/comparison/bursty/original/` for the CSV tables and three PNG plots. This directory is generated locally.

## Windows without environment activation

Run PowerShell from this folder with Python 3.11 or newer. The commands below use Python 3.12. The editable install reads the same pinned dependencies as requirements.txt. Keep this folder as the working directory for the config paths.

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/run_experiment.py --condition bursty --seeds 5 --baselines all
~~~

With NumPy and pandas alone, the following commands work offline. Replace python with the path to your interpreter if needed. The scheduler uses SimPy when installed and otherwise announces its heap-based fallback. Each run records the engine in settings.json.

~~~powershell
python -m unittest discover -s tests
python -m scripts.run_experiment --condition all --no-plots
python -m scripts.run_ablation --condition bursty --baselines fixed --no-plots
~~~

## Huawei Region 5, Day 30

1. Run `python scripts/download_dataset.py` to display the official Google Drive links and create data/raw. Download the Region 5 request and cold-start archives from the [Huawei 2025 release](https://github.com/sir-lab/data-release/blob/main/README_data_release_2025.md).
2. Extract the Day 30 request CSV into data/raw/requests and the cold-start CSV into data/raw/starts. If both archives already share data/raw/R5, pass --requests data/raw/R5 --starts data/raw/R5. The loader selects part-*.csv for requests and day_30.csv for starts. Pass individual CSV or CSV.gz paths instead if preferred. The request release covers Day 30. For cold starts include the day column or select only Day 30 files.
3. Run the command below after installation. Omit --starts if only requests are available. Use a separate output path for each dataset or calibration to prevent overwriting previous runs.

~~~powershell
python -m scripts.run_experiment --requests data/raw/requests --starts data/raw/starts --condition all --timing both --out results/huawei
~~~

The loader reads time_frontend and runtimeCost in seconds, funcName as the image key and requestID for deduplication. It also accepts arrival,image,runtime CSVs. Invalid times, missing keys and nonpositive runtimes are excluded. Stable sorting keeps simultaneous requests with different IDs. Without IDs, identical triples are treated as duplicates. Multiple totalCost_cold_start values for one request are summarized by their median in observed.csv. These production measurements include contention, so they are descriptive only. No test observations set the isolated reference.

**Timing and load** — The first half of ordered requests is reserved for development, the next sixth for tuning and the last third for testing. Boundaries move to minute starts to avoid leakage. Actual counts appear in settings.json. The development partition is reserved for exploration. Only validation P95 selects settings. Original timing keeps all interarrival gaps. Uniform timing draws new timestamps within each original minute, preserving counts and function/runtime pairs. Normal uses one copy, bursty two and overloaded five simultaneous copies. These labels indicate offered load. Only normal/original is an unmodified replay. The built-in 12-minute fixture already contains short bursts. Large traces, copies, logs and bootstrap resampling can require substantial memory and disk. The loader reads all selected files into memory.

## Design decisions

- **Simulation** — simulation/scheduler.py schedules arrivals, startup completions, execution completions, timeouts and idle eviction. Each active container reserves one core. Each resident holds a fixed memory allocation. An idle container can immediately serve the same function without consuming K. Under memory pressure the oldest idle slot is reclaimed first. A deadline tie counts as a timeout. Work and utilization stop at the last response or timeout.
- **Startup model** — The isolated reference comes from the per-image map in configs/default.yaml with a shared default. YAML files use JSON syntax so the standard library can read them. A new launch uses its admission rank among current starts. Its duration is isolated time times an interpolated slowdown at ranks 1, 2, 4 and 8 times median-one lognormal noise. The factor is held constant after admission and capped at the last measured rank. This approximation does not model interference changes mid-start. Noise is paired by request position and seed.
- **Adaptive** — Each image keeps five completed durations by default. Divide the rolling median by that image's isolated median. Two consecutive readings strictly above the high threshold halve K, rounded down with a floor of one. A reading strictly below the low threshold adds one slot if a queue exists, up to the smaller CPU or memory limit. Lowering K lets active starts finish. Validation chooses the threshold pair and fixed K independently by minimum mean P95, breaking ties in config order.
- **[CIDRE](https://ds2-lab.github.io/pdfs/asplos25-cidre.pdf)** — A request can wait for a busy instance, launch a container or race both. The winner executes once. A losing startup continues and can be reused. We approximate speculative waste using idle time on warm reuse and rolling service history. A long delayed warm wait re-enables speculation. The full distributed controller and cache policies are outside this model.
- **[Ilúvatar](https://afuerst.github.io/assets/Il%C3%BAvatar.pdf)** — A smoothed active-slot fraction drives additive increase and multiplicative decrease at scheduling events at least 100 ms apart. It substitutes for host load average. Physical capacity prevents overcommit.
- **[Knative KPA](https://knative.dev/docs/serving/autoscaling/kpa-specific/)** — Time-weighted demand over 60 s and 6 s approximates stable and panic scaling, with target one request per slot. At twice the active capacity in use, panic holds the peak target for 60 s after the last crossing. This is one pool with a one-slot minimum and event-driven updates. Kubernetes pod management and per-revision routing are omitted.
- **Fairness** — The same warm-first scheduler, resource ceilings, eviction and timeout behavior apply to every policy. Ilúvatar and KPA also restrict new launches by total busy slots. These are policy adaptations and cannot establish performance rankings for deployed platforms.

## Docker calibration and validation

Start Docker Desktop in Linux container mode. Run the following from the installed environment.

~~~powershell
python -m scripts.validate_with_docker --repeats 10
python -m scripts.run_experiment --calibration results/docker/calibration.json --condition all --out results/calibrated
~~~

The probe pulls python:3.12-slim once, then launches synchronized batches of 1, 2, 4 and 8 containers in randomized level order. Each runs a short Python import workload. The wall clock includes CLI, runtime, imports and cleanup, excluding image pull. This measures a local startup proxy. Record the image digest, Docker version and host limits for publication.

Even-numbered trials starting at zero fit the isolated median and median batch maxima relative to isolation. Odd trials compare real batch maxima with simulated simultaneous starts. Inspect docker.csv, calibration.json and validation.csv under results/docker. Signed error is 100 × (simulated / real − 1). Calibration applies one image profile to all functions unless you supply additional isolated entries. The Docker test uses mocked timings to check separation of trials.

## Experiments and reports

~~~powershell
python -m scripts.run_experiment --condition all --timing both --seeds 5 --baselines all
python -m scripts.run_ablation --condition bursty --baselines fixed
python -m scripts.run_experiment --report-only --out results/comparison
~~~

Use --baselines fixed for the primary pair only, --timing original or uniform for one timing mode, and --iterations 100 for a smoke check. The default is 10,000. The ablation script compares feedback off against fixed at the same initial K, replaces slowdown with CPU feedback, and evaluates each threshold pair. The sweep file adds separate budget and load changes. Fixed K and adaptive thresholds are retuned per condition. Test-set sensitivity results are exploratory.

Each condition/timing folder contains the following files.

| File | Meaning |
| --- | --- |
| settings.json, validation.csv | Inputs, seeds, selected parameters and all tuning scores |
| policy_seed.csv, starts_seed.csv | Request records per policy and adaptive startup history |
| metrics.csv | One row per policy and seed |
| comparison.csv, summary.csv | Mean ± sample SD and separate numeric columns |
| ci.csv | Adaptive minus fixed P95, two-sided 95% interval and zero exclusion |
| latency.png, controller.png, tradeoff.png | First-seed empirical CDF, per-second P95 with K, and seed-average throughput against failure rate |

Latency includes queue, cold start and execution. Every failure receives the configured penalty (5 s for a 3 s timeout). Queue time ends at first admission or timeout. Cold duration averages completed initializations, including unused speculative starts. Throughput counts successes per elapsed second. CPU and memory percentages are time-weighted reserved capacity, with peak memory reported separately. A one-seed smoke run has no sample SD.

The paired bootstrap draws occupied 10-second time blocks with replacement, sharing draws across policies and seeds. Each draw recomputes request-level P95 in each seed, then averages paired differences. The percentile interval uses the 2.5th and 97.5th percentiles. Excluding zero corresponds to a two-sided 0.05 comparison. Inference is conditional on the chosen seeds, block length and workload. Check other block lengths before making research claims.

## Local reproducibility check

On the uncalibrated synthetic bursty/original fixture, five seeds gave adaptive P95 **1.689 s** versus **1.417 s** for fixed K = 4. The difference was **+0.271 s**, with a 95% interval of **+0.190 to +0.350 s**. Fixed performed better in this scenario. Do not present this as Huawei or Docker evidence.

The original synthetic run used Python 3.12 and the offline event queue. A Windows run using Python 3.14 and SimPy passed 18 tests and generated the three PNG plots. The mixed R5 directory yielded 3,402,136 cleaned requests including 24,067 matching cold-start request IDs. One local Docker run measured 150 launches across 40 batches. The mean absolute percentage error for the maximum launch time per batch was 4.95% over 20 held-out batches. These numbers describe one machine. Run the probe locally to produce your own calibration.
