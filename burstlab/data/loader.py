from pathlib import Path

import numpy as np
import pandas as pd


def read_table(path, *, cold=False):
    path = Path(path)
    files = sorted(path.rglob("*.csv*")) if path.is_dir() else [path]
    # Both Huawei archives extract into R5 with different file prefixes.
    if path.is_dir() and any(f.name.startswith("part-") for f in files):
        prefix = "day_30." if cold else "part-"
        files = [f for f in files if f.name.startswith(prefix)]
    if not files:
        raise ValueError(f"No CSV files under {path}")
    columns = {"requestID", "day", "totalCost_cold_start"} if cold else {
        "requestID", "day", "time_frontend", "funcName", "runtimeCost",
        "arrival", "image", "runtime",
    }
    return pd.concat(
        [pd.read_csv(f, dtype={"requestID": str}, usecols=columns.__contains__)
         for f in files], ignore_index=True
    )


def load_trace(requests, starts=None):
    data = read_table(requests).rename(
        columns={"time_frontend": "arrival", "funcName": "image", "runtimeCost": "runtime"}
    )
    if "day" in data:
        data = data[data.day == 30].copy()
    for name in ("arrival", "runtime"):
        data[name] = pd.to_numeric(data[name], errors="coerce")
    data = data.replace([np.inf, -np.inf], np.nan)
    required = ["arrival", "image", "runtime"]
    if "requestID" in data:
        required.append("requestID")
    data = data.dropna(subset=required)
    data = data[(data.arrival >= 0) & (data.runtime > 0)].copy()
    data["image"] = data.image.astype(str)
    data = data.sort_values("arrival", kind="stable")
    data = data.drop_duplicates("requestID" if "requestID" in data else required)
    if starts:
        cold = read_table(starts, cold=True)
        if "day" in cold:
            cold = cold[cold.day == 30]
        durations = pd.to_numeric(cold.totalCost_cold_start, errors="coerce")
        valid = durations.where((durations > 0) & np.isfinite(durations))
        data["observed_cold"] = data.requestID.map(valid.groupby(cold.requestID).median())
    if data.empty:
        raise ValueError("No valid requests")
    return data.reset_index(drop=True)
