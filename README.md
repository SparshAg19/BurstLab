<p align="center">
  <a href="docs/evidence/wide/image1/curve.csv"><img src="docs/assets/study-banner.svg" width="100%" alt="BurstLab — Adaptive limits on concurrent cold starts. Fitted startup slowdown reaches 4.47× at 32 simultaneous starts on Python 3.12 Alpine."></a>
</p>

<p align="center">
  <a href="docs/Full-submission.md"><strong>Read the paper</strong></a> &nbsp; · &nbsp;
  <a href="docs/Full-submission.pdf">PDF</a> &nbsp; · &nbsp;
  <a href="#quick-start">Quick start</a> &nbsp; · &nbsp;
  <a href="docs/evidence/wide/Tables.md">Results</a> &nbsp; · &nbsp;
  <a href="docs/Reproduction.md">Reproduce the study</a>
</p>

## Follow-up study

[BurstLab](docs/Reuse-study.md) adds one admission decision to the original AIMD controller. Across 24 new minutes with ten paired seeds each, mean P95 was **1.414 s for BurstLab** and **2.553 s for the CIDRE adaptation**. Fixed K with the same reuse rule achieved 1.413 s. The difference between the two reuse variants was inconclusive.

## Native desktop app

After the [quick start](#quick-start), double-click `Start-BurstLab.cmd` on Windows or run `python desktop.py` using Python with Tk support. Results opens on **BurstLab study**. Choose **Archive** for the original eight-window comparison. Select a bar to inspect paired differences. Use SVG and PNG to save plots.

**Graphs** rebuilds controller histories, latency distributions, trade-offs and Docker curves from saved measurements. SVG and PNG filter the original result folders. Local lists desktop replays. Choose a seed and use the replay slider to inspect the run. Hover for values, click to pin, drag across an interval to zoom, and double-click to reset. Click series names to toggle visibility. SVG and PNG buttons export the current chart with the visible series and zoom.

The five-seed synthetic comparisons and Huawei pilot folders are separate from the final study. Older desktop replays saved only AIMD and fixed latencies. Run them again to capture controller history. New desktop runs save K after startup and the latency of each policy in the per-window NPZ files.

**Run replay** uses frozen validation settings. The follow-up runs eight policies on any of the 24 new minutes. The original archive runs six policies on the earlier eight minutes. Both support individual or all ten seeds. See the [trace preparation instructions](docs/Reproduction.md#prepare-the-trace) and [follow-up reservation step](docs/Reuse-study.md#reproduction). Local outputs go to `results/desktop`. Statistics shows the corresponding study's primary comparison. The walkthrough uses scripted examples.

## How many containers should start at once?

When traffic spikes, starting more containers can clear the queue faster. But each startup competes for the same CPU and memory. On our Docker host, starting 32 Alpine containers together took **4.47× as long per container** as starting one in isolation, according to the fitted curve.

**BurstLab** uses SimPy to replay serverless requests on a single host. It tests whether adjusting the startup limit as contention changes can reduce the latency experienced by the slowest requests.

| Workload | Docker calibration | Test design | Comparison |
| :--- | :--- | :--- | :--- |
| Huawei 2025 · Region 5 · Day 30 | 3 images · 3,240 launches | 8 one-minute windows · 10 paired seeds | 6 policies · 4 load profiles · 2 arrival patterns |

## Original eight-window results

> **The adaptive limit and the tuned fixed limit had nearly identical P95 latency.**
> With recorded arrivals, the adaptive policy reduced mean window P95 by 5.12 ms. The 95% paired block-bootstrap interval ranged from −47.52 to +32.14 ms, so the experiment did not establish a latency improvement.

The table shows the original workload with the Alpine calibration. Each policy received the same tuning budget on the validation split. The named systems are single-host adaptations of selected scheduling rules.

| Policy | P95 ↓ | P99 ↓ | Successes/s ↑ | Failure rate ↓ |
| :--- | ---: | ---: | ---: | ---: |
| **Original AIMD** | **2.842 s** | **4.78 s** | **15.59** | **3.48%** |
| Tuned fixed limit · K = 4 | 2.847 s | 4.79 s | 15.60 | 3.44% |
| CIDRE | 2.170 s | 3.81 s | 16.06 | 2.54% |
| Ilúvatar | 2.778 s | 4.49 s | 14.52 | 5.77% |
| Knative Pod Autoscaler | 2.978 s | 5.00 s | 14.38 | 6.39% |
| Tuned launch rate | 2.633 s | 4.61 s | 15.27 | 3.86% |

The CIDRE adaptation had the lowest mean P95 in this comparison. None of the eight test minutes crossed the burst threshold set on the development split, so the study also examines amplified bursts separately.

<details>
<summary><strong>Explore the timing and load experiments</strong></summary>

![Paired P95 differences for adaptive versus fixed limits across four load profiles with recorded and uniformly spaced arrivals](docs/evidence/wide/effects.png)

Negative differences favor AIMD. The primary comparison uses the original request timestamps and normal load. The other seven scenarios are exploratory.

The primary two-sided Wilcoxon signed-rank test uses one paired mean difference per window and gives **p = 1.00**. The study uses 10,000 paired bootstrap draws and checks sensitivity to shorter time blocks.

[Paired effects](docs/evidence/wide/inference.csv) · [Block lengths](docs/evidence/wide/blocks.csv) · [Individual runs](docs/evidence/wide/image1/normal/original/metrics.csv)

</details>

## Quick start

You can **verify the archived experiment without Docker or the raw Huawei trace**. Use Python 3.11 or newer and Git.

```bash
git clone https://github.com/SparshAg19/BurstLab.git
cd BurstLab
python -m venv .venv
```

Activate the environment with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` on macOS and Linux. On Windows, use `py` in place of `python` before activation if needed.

```bash
python -m pip install -e .
python -m pytest -q
python -m scripts.verify_campaign docs/evidence/wide
```

A successful archive check prints the following line.

```text
Checked 3,240 calibration launches, 18 trace checks and 9,600 policy test rows.
```

Want to run the simulator? Try a small synthetic workload first. This demo tunes only the adaptive and fixed limits.

```bash
python -m scripts.run_experiment --condition normal --timing original --no-plots --iterations 100
```

## How the controller works

The host shares one limit **K** across functions. It counts containers still starting up. Warm requests bypass this limit, and lowering it leaves starts already in progress alone.

After each startup, the controller divides the median recent startup time for that image by its median isolated startup time. It applies **additive increase, multiplicative decrease (AIMD)** once it has enough observations.

| Signal | Decision |
| :--- | :--- |
| Slowdown stays above the upper threshold | Halve K, rounding down to a minimum of 1. |
| Slowdown falls below the lower threshold and requests are waiting | Add one slot, up to host capacity. |
| Otherwise | Keep the current limit. |

[Controller](burstlab/algorithms/adaptive.py) · [Scheduler](burstlab/simulation/scheduler.py) · [Baseline policies](burstlab/algorithms) · [Statistical analysis](burstlab/stats/study.py)

## Reproduce the study

| Goal | Start here |
| :--- | :--- |
| Replay real arrivals using the saved curves | [Prepare the trace and run SimPy](docs/Reproduction.md#prepare-the-trace) |
| Measure startup contention on your own machine | [Run the Docker experiment](docs/Reproduction.md#measure-new-docker-curves) |
| Inspect how closely the simulator matched Docker | [Prediction errors by image](docs/evidence/wide/model_comparison.csv) |
| Check the chronological split and sampled minutes | [Window manifest](docs/evidence/wide/manifest.json) |
| Inspect tuning choices and ablations | [Validation scores](docs/evidence/wide/image1/normal/original/validation.csv) · [Selected settings](docs/evidence/wide/image1/normal/original/settings.json) |

<details>
<summary><strong>Docker already running? Check progress or recover an interrupted run</strong></summary>

```bash
python -m scripts.docker_study --status
```

A second launch preserves the existing folder. If the original process has exited early and the last write was at least three minutes ago, use `python -m scripts.docker_study --resume` on the same machine. Use a fresh output directory for a new campaign.

</details>

## Data and attribution

The [Huawei Public Cloud Trace 2025](https://github.com/sir-lab/data-release/blob/main/README_data_release_2025.md) comes from the SIR Lab and Huawei YuanRong collaboration. The [dataset licence](https://github.com/sir-lab/data-release) is CC BY 4.0. BurstLab preserves recorded timestamps for the primary comparison and uses a chronological 50% development, 16% validation and 34% test split. The repository includes compact results and fitted curves. Download the raw traces separately for replay.

**Dataset paper** · Joosen et al., [*Serverless Cold Starts and Where to Find Them*](https://doi.org/10.48550/arXiv.2410.06145), EuroSys 2025.

---

<p align="center"><strong>BurstLab</strong> &nbsp; · &nbsp; Sparsh Agarwal &amp; Raunak &nbsp; · &nbsp; Cloud and distributed systems</p>
