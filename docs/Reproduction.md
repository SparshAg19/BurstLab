# Reproducing BurstLab

[Back to the README](../README.md) · [Report](Full-submission.md) · [Archived evidence](evidence/wide)

Complete the [quick start](../README.md#quick-start) first. Run all commands from the repository root. The archived checks need neither Docker nor the raw dataset.

## Prepare the trace

Download both Region 5 request and cold-start archives from the [official release](https://github.com/sir-lab/data-release/blob/main/README_data_release_2025.md). Keep part-*.csv and day_30.csv under data/raw/R5. The local release is already present on the development machine. The data are [CC BY 4.0](https://github.com/sir-lab/data-release). Credit Joosen et al., EuroSys 2025, and the SIR lab / Huawei YuanRong collaboration. See the manuscript for transformations.

```powershell
python -m scripts.prepare_study
```

Skip preparation if data/cache/study/manifest.json already exists and matches docs/evidence/manifest.json. Use a fresh output folder for each run. The preparer and runner refuse to overwrite a prior campaign. A different preparation folder can be supplied with --out and then --folder. Lower --workers on smaller machines. Preparation reads the full release into memory.## Replay the main study with the archived curves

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

## Measure new Docker curves


Use a local Linux-container engine with room for 32 concurrent starts and the three Python images. Stop competing workloads. The campaign pulls the images and runs thousands of short-lived containers with networking disabled. It does not change Docker settings. Run from a terminal with Docker access.

```powershell
python -m scripts.docker_study
python -m scripts.finish_validation
```

The first command uses the frozen development samples and saves per-image model fits, held-out errors and cold-path checks. The second runs all eight conditions for Alpine, plus recorded normal traffic for the two other images. It produces results/docker_wide/model_comparison.csv and effects.csv. A second launch shows status. Use --status to check progress, or --resume only after the initial process has exited and three minutes have passed without writes. For a rerun pass a fresh --out to docker_study and the same --root to finish_validation. Do not substitute mocked test output for observations.

For the complete verification grid, also run the two Alpine sensitivity checks below with the new calibration. Use the same root throughout.

```powershell
python -m scripts.study --calibration results/docker_wide/image1/calibration.json --out results/docker_wide/small --conditions normal --timings original --cores 4
python -m scripts.study --calibration results/docker_wide/image1/calibration.json --out results/docker_wide/flat_cost --conditions normal --timings original --flat
python -m scripts.analyze_study results/docker_wide/small
python -m scripts.analyze_study results/docker_wide/flat_cost
python -m scripts.verify_campaign results/docker_wide
```

## Read the outputs

- manifest.json contains split sizes, window selection, timestamps and load labels.
- settings.json records the engine, seeds, calibration, tuning grid and selected settings. validation.csv contains every validation score.
- metrics.csv has one row per policy, seed and minute. Paired NPZ files hold arrival timestamps and adaptive/fixed latencies in seconds.
- by_window.csv and summary.csv contain means and sample standard deviations. Empty warm percentiles indicate no successful warm request.
- inference.csv contains paired effects, intervals, exact Wilcoxon results and guardrails. blocks.csv tests alternate block lengths.
- The current analysis is in results/final/image1/study. The initial results/docker_wide measurements were copied into results/final for the rerun with the validation tie correction. Ignore incomplete study subfolders under results/docker_wide. The earlier results/study* and results/revised* folders are development outputs, including interrupted runs. results/huawei_calibrated_120s, huawei_check, comparison, demo, ablation and the legacy bundle predate the revision. Their inputs and methods differ. Do not pool these results.

## Historical four-level pilot

Keep these estimates separate from the three-image study. Use the same prepared trace windows.

```powershell
python -m scripts.study --calibration docs/evidence/pilot.json --out results/reproduction --ablate
python -m scripts.analyze_study results/reproduction
python -m scripts.block_sensitivity results/reproduction
python -m scripts.study --calibration docs/evidence/pilot.json --out results/flat_check --conditions normal --timings original --flat
python -m scripts.study --calibration docs/evidence/pilot.json --out results/small_check --conditions normal --timings original --cores 4
python -m scripts.analyze_study results/flat_check
python -m scripts.analyze_study results/small_check
```
