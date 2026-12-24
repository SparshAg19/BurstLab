# BurstLab

**Adaptive limits on concurrent cold starts in bursty serverless workloads**

BurstLab tests whether a shared limit on containers in setup reduces end-to-end P95 versus a validation-tuned fixed cap. It uses SimPy and Region 5, Day 30 of the Huawei Public Cloud Trace 2025.

[Full submission](docs/Full-submission.md) · [Reproduction and feedback checklist](docs/Verification.md)

**Status, 24 December 2026.** The pilot and wider measurements are separate. Use the wide campaign evidence for the revised comparison. All policies are research adaptations. No public cloud deployment is involved.

## Setup

From the repository root in PowerShell or a terminal, use Python 3.11+ with a compatible wheel set. The tested Windows installation used Python 3.14. In PowerShell, substitute `py` for `python` when needed.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
python -m pytest -q
```

For a small synthetic smoke test only, run `python -m scripts.run_experiment --condition normal --timing original --no-plots --iterations 100`. This older CLI tunes fixed and adaptive only. It permits an offline heap queue. Use the study runner below for the balanced experiment. The plotting and synthetic ablation helpers remain available in scripts.

## Reproduce the four-level pilot sensitivity checks

Download both Region 5 request and cold-start archives from the [official release](https://github.com/sir-lab/data-release/blob/main/README_data_release_2025.md). Keep part-*.csv and day_30.csv under data/raw/R5. The local release is already present on the development machine. The data are [CC BY 4.0](https://github.com/sir-lab/data-release). Credit Joosen et al., EuroSys 2025, and the SIR lab / Huawei YuanRong collaboration. See the manuscript for transformations.

```powershell
python -m scripts.prepare_study
python -m scripts.study --calibration docs/evidence/pilot.json --out results/reproduction --ablate
python -m scripts.analyze_study results/reproduction
python -m scripts.block_sensitivity results/reproduction
python -m scripts.study --calibration docs/evidence/pilot.json --out results/flat_check --conditions normal --timings original --flat
python -m scripts.study --calibration docs/evidence/pilot.json --out results/small_check --conditions normal --timings original --cores 4
python -m scripts.analyze_study results/flat_check
python -m scripts.analyze_study results/small_check
```

Skip preparation if data/cache/study/manifest.json already exists and matches docs/evidence/manifest.json. Use a fresh output folder for each run. The preparer and runner refuse to overwrite a prior campaign. A different preparation folder can be supplied with --out and then --folder. Lower --workers on smaller machines. Preparation reads the full release into memory.

## Wider Docker experiment

Use a local Linux-container engine with room for 32 concurrent starts and the three Python images. Stop competing workloads. The campaign pulls the images and runs thousands of short-lived containers with networking disabled. It does not change Docker settings. Run from a terminal with Docker access.

```powershell
python -m scripts.docker_study
python -m scripts.finish_validation
```

The first command uses the frozen development samples and saves per-image model fits, held-out errors and cold-path checks. The second runs all eight conditions for Alpine, plus recorded normal traffic for the two other images. It produces results/docker_wide/model_comparison.csv and effects.csv. A second launch shows status. Use --status to check progress, or --resume only after the initial process has exited and three minutes have passed without writes. For a rerun pass a fresh --out to docker_study and the same --root to finish_validation. Do not substitute mocked test output for observations.

## Verify the archived study

Run `py -m scripts.verify_campaign docs/evidence/wide` from the extracted project root after installing the dependencies. This checks calibration, validation scores, paired runs and metric consistency without Docker or the raw traces. On the original machine use `py -m scripts.verify_campaign results/final` to check the local campaign as well.

## Read the outputs

- manifest.json contains split sizes, window selection, timestamps and load labels.
- settings.json records the engine, seeds, calibration, tuning grid and selected settings. validation.csv contains every validation score.
- metrics.csv has one row per policy, seed and minute. Paired NPZ files hold arrival timestamps and adaptive/fixed latencies in seconds.
- by_window.csv and summary.csv contain means and sample standard deviations. Empty warm percentiles indicate no successful warm request.
- inference.csv contains paired effects, intervals, exact Wilcoxon results and guardrails. blocks.csv tests alternate block lengths.
- The current analysis is in results/final/image1/study. The initial results/docker_wide measurements were copied into results/final for the rerun with the validation tie correction. Ignore incomplete study subfolders under results/docker_wide. The earlier results/study* and results/revised* folders are development outputs, including interrupted runs. results/huawei_calibrated_120s, huawei_check, comparison, demo, ablation and the legacy bundle predate the revision. Their inputs and methods differ. Do not pool these results.

## Source map

The study entry point is scripts/study.py. Admission and warm reuse are in burstlab/simulation/scheduler.py. Policies live under burstlab/algorithms. The trace identity and split are under burstlab/data. Metrics are under burstlab/metrics, with paired inference in burstlab/stats/study.py. The older paired_ci helper remains for the synthetic demonstration.

The repository excludes raw traces, caches and large outputs. The compact evidence folder accompanies the manuscript. Use the full trace release to reproduce the analysis.

## Rebuild the main comparison without a new Docker measurement

From the project root, first prepare the windows as described above. The compact evidence includes fitted curves, so this step needs no Docker engine. Each output directory must be new.

```powershell
python -m scripts.study --calibration docs/evidence/wide/image1/calibration.json --out results/alpine_replay --freeze --ablate
python -m scripts.analyze_study results/alpine_replay
python -m scripts.block_sensitivity results/alpine_replay
python -m scripts.study --calibration docs/evidence/wide/image0/calibration.json --out results/slim_replay --conditions normal --timings original
python -m scripts.study --calibration docs/evidence/wide/image2/calibration.json --out results/standard_replay --conditions normal --timings original
python -m scripts.analyze_study results/slim_replay
python -m scripts.analyze_study results/standard_replay
```

For the resource and flat-cost sensitivity checks, use the Alpine calibration with --conditions normal --timings original and either --cores 4 or --flat. Run scripts.analyze_study for each output. The --freeze option carries the settings selected on normal/original validation through the other scenarios. Their validation.csv files are copies of that search.

To export a fresh campaign after finish_validation, use scripts.evidence with --destination pointing to a new evidence directory. The bundled scripts.figures and scripts.render_report target the report paths directly. The report is authored in Markdown. The renderer requires ReportLab and the Windows Calibri fonts. Audit any updated figures and text together before release.
