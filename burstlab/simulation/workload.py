import numpy as np
import pandas as pd


def synthetic(seed=123):
    rng = np.random.default_rng(seed)
    rows = []
    for minute in range(12):
        for second in (3, 19, 41, 52):
            for _ in range(12):
                arrival = minute * 60 + second + rng.uniform(0, 0.12)
                rows.append((arrival, str(rng.integers(6)), rng.uniform(0.04, 0.24)))
    return pd.DataFrame(rows, columns=["arrival", "image", "runtime"]).sort_values("arrival")


def workload(data, copies, redistribute, seed):
    # Replay independent copies at the same timestamps to raise offered load.
    rows = data.loc[data.index.repeat(copies), ["arrival", "image", "runtime"]].copy()
    if redistribute:
        minute = rows.arrival // 60
        rows["arrival"] = minute * 60 + np.random.default_rng(seed).uniform(0, 60, len(rows))
        rows = rows.sort_values("arrival", kind="stable")
    return list(rows.itertuples(index=False, name=None))
