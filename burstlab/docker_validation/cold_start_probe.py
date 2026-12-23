import json
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import numpy as np
import pandas as pd

from burstlab.algorithms.fixed_limit import FixedLimit
from burstlab.simulation.scheduler import simulate


def probe(image, level):
    barrier = Barrier(level)

    def launch(index):
        barrier.wait(timeout=30)
        start = time.perf_counter()
        subprocess.run(
            ["docker", "run", "--rm", "--network=none", image,
             "python", "-c", "import asyncio, json, sqlite3"],
            check=True, timeout=120, capture_output=True,
        )
        return time.perf_counter() - start

    with ThreadPoolExecutor(level) as pool:
        return list(pool.map(launch, range(level)))


def validate(cfg, image, repeats, out):
    if repeats < 2:
        raise ValueError("Need separate calibration and validation trials")
    subprocess.run(["docker", "pull", image], check=True)
    out.mkdir(exist_ok=True, parents=True)
    rows = []
    levels = [1, 2, 4, 8]
    for trial in range(repeats):
        for level in np.random.default_rng(trial).permutation(levels):
            for duration in probe(image, int(level)):
                rows.append((trial, level, duration))
    raw = pd.DataFrame(rows, columns=["trial", "level", "seconds"])
    raw.to_csv(out / "docker.csv", index=False)
    train = raw[raw.trial % 2 == 0]
    test = raw[raw.trial % 2 == 1]
    isolated = float(train[train.level == 1].seconds.median())
    # The simulator charges contention by admission rank, so fit each batch's
    # slowest completion to the last admission at that concurrency.
    maxima = train.groupby(["level", "trial"]).seconds.max()
    curve = maxima.groupby(level=0).median() / isolated
    calibration = {"isolated": {"default": isolated}, "slowdown": curve.tolist()}
    (out / "calibration.json").write_text(json.dumps(calibration, indent=2))
    settings = dict(cfg, **calibration, cores=8, memory_mb=8 * cfg["container_mb"],
                    timeout=120, penalty=120)
    checks = []
    for (level, trial), batch in test.groupby(["level", "trial"]):
        trace = [(0, "probe", 0.001)] * level
        _, _, starts = simulate(trace, FixedLimit(level), settings, int(trial))
        real = batch.seconds.max()
        predicted = starts.duration.max()
        checks.append((level, trial, real, predicted, 100 * (predicted / real - 1)))
    pd.DataFrame(checks, columns=["level", "trial", "real_s", "sim_s", "error_pct"]).to_csv(
        out / "validation.csv", index=False
    )
