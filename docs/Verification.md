# Full-submission verification

The 24 December review asks for implementation changes. There is no proposal resubmission step.

| Review item | Evidence and check |
|---|---|
| Name and distinguish the rule | Sections 2 and 4 of the manuscript identify AIMD, the congestion signal and the scope of the gate. Tests cover the minimum history, hysteresis, capacity, recovery and warm bypass. |
| Expand contention measurements | scripts/docker_study.py records individual CLI timings at 1, 2, 3, 4, 6, 8, 12, 16, 24 and 32 starts. Host metadata and image byte sizes accompany the curves. |
| Validate against Docker | errors.csv separates odd-trial batch medians from development trace checks. mae_mape.csv reports seconds and percentages. The test suite mocks Docker. The live measurements are also archived in docs/evidence/wide. |
| Cover close work | References 3–5 and 10–11 cover five 2025–26 conference papers. Reference 6 documents Knative growth limits. |
| Explain the dataset | Section 3 names the release, licence, provider, rationale, processing and limitations. Use the published release rather than redistributing raw logs. |
| Identify each baseline | Section 5 lists scope and exclusions. The tuned rate control is additional. The published systems were not rerun. |
| Match tuning budgets | For each of six methods, validation.csv should have 5 candidates × 2 minutes × 10 seeds, or 100 scores. The four-core variant has 80 per method. |
| Name the test and effect | Section 6 and inference.csv give Wilcoxon W, exact two-sided p, paired change in seconds and percent, rank-biserial effect and 95% interval. |
| Report SLO and cold count | The one-second SLO includes timeouts. cold_count counts admitted starts even if unused. starts completed and requests served cold are distinct concepts. |
| Correct submission text | Sentence-case title, explicit contention-versus-queueing trade-off, P95 and P99, and Tari spelling. |
| Reproduce the results | See the project README. Validation and test rows have separate files. Never promote a configuration based on test results. |

## Docker progress on Windows

In the project folder, use `py -m scripts.docker_study --status` to see each image's saved launch count. The first run may be silent while downloading images, measuring batches or checking development windows. Leave it open. Running the command again without flags preserves the existing folder.

If the original process has exited early, wait until at least three minutes after the last write and run `py -m scripts.docker_study --resume` from the same machine. Do not resume while another process is active. The runner checks the engine metadata, uses the cached image ID, skips completed batches and repeats incomplete validation. Use a fresh directory for a different host or image set.

## Interpretation limits

The paper comparisons are checks of decision rules and published settings. CIDRE's idle-time threshold is strict, so equality leaves speculation enabled. The Knative adaptation has a six-second panic window from 10% of 60 seconds and a twofold panic trigger. Ilúvatar's AIMD scope includes active work, while the load proxy, event sampling and threshold grid are local choices. No published aggregate speedup transfers directly to a single-host simulator with a different resource budget.

Use the target venues Future Generation Computer Systems and Journal of Network and Computer Applications as candidates. Verify current journal scope, subject-category quartiles and publication terms before selecting one. No ranking or fee is asserted in the manuscript.
