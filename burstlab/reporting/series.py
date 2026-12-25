"""Reconstruct graph series from saved measurements, independently of image exports."""
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

NAMES = dict(adaptive="Original AIMD", fixed="Fixed K", cidre="CIDRE",
             iluvatar="Ilúvatar", kpa="Knative", rate="Launch rate", reuse="BurstLab", reuse_fixed="Reuse fixed")
TITLES = dict(controller="Adaptive controller", latency="Latency distribution",
              tradeoff="Throughput and failures", curve="Startup slowdown")


@dataclass
class Series:
    name: str
    x: np.ndarray
    y: np.ndarray
    style: str
    color: str
    right: bool = False


COLORS = ["#86deca", "#b9acfc", "#80bef4", "#ffbd84", "#ed94ae", "#f0d782", "#c2dc79", "#aaaec9"]


def local_files(folder):
    return sorted(folder.glob("test*_*.npz"))


def options(path):
    """Keys are user-visible run labels. Values are seed numbers or replay paths."""
    if path.name == "run.json":
        return {p.stem.replace("_", " · seed "): p for p in local_files(path.parent)}
    return {f"Seed {s}": s for s in sorted(
        int(p.stem.split("_")[-1]) for p in path.parent.glob("adaptive_*.csv")
        if p.stem.split("_")[-1].isdigit())}


def controller(arrival, latency, start, k):
    origin = arrival.min()
    bins = (arrival - origin) // 1
    p95 = pd.Series(latency).groupby(bins).quantile(.95)
    return [Series("P95 latency", p95.index.to_numpy(), p95.to_numpy(), "dots", COLORS[0]),
            Series("K after startup", start-origin, k, "step", COLORS[3], True)]


def ecdf(values):
    ordered = np.sort(values)
    return np.r_[ordered[0],ordered], np.arange(len(values)+1)/len(values)


def load_series(path, kind, choice):
    folder = path.parent
    if kind == "curve":
        df = pd.read_csv(folder/"curve.csv")
        return [Series(name, df.level.to_numpy(), df[key].to_numpy(), style, color)
                for name,key,style,color in (
                    ("Measured median","ratio","dots",COLORS[0]),
                    ("Fitted slowdown","fitted","line",COLORS[1]))]
    if kind == "tradeoff":
        df = pd.read_csv(folder/"metrics.csv")
        means = df.groupby("policy")[["throughput","failure_pct"]].mean()
        return [Series(NAMES[p], np.array([means.loc[p,"throughput"]]),
                       np.array([means.loc[p,"failure_pct"]]), "dots", COLORS[i])
                for i,p in enumerate(NAMES) if p in means.index]
    values = {}
    if isinstance(choice, Path):
        with np.load(choice, allow_pickle=False) as raw:
            if kind == "controller":
                if "reuse_start_k" in raw:
                    return controller(raw["arrival"],raw["reuse"],raw["reuse_start_time"],raw["reuse_start_k"])
                if "start_k" not in raw:
                    raise ValueError("This older run has no K history. Choose Latency or start a new replay.")
                return controller(raw["arrival"],raw["adaptive"],raw["start_time"],raw["start_k"])
            values = {p:raw[p] for p in NAMES if p in raw}
    elif kind == "controller":
        df = pd.read_csv(folder/f"adaptive_{choice}.csv")
        starts = pd.read_csv(folder/f"starts_{choice}.csv")
        return controller(df.arrival.to_numpy(), df.latency.to_numpy(),
                          starts.time.to_numpy(), starts.k.to_numpy())
    else:
        for p in NAMES:
            src = folder/f"{p}_{choice}.csv"
            if src.exists():
                values[p] = pd.read_csv(src,usecols=["latency"]).latency.to_numpy()
    if not values:
        raise ValueError("Request latencies are missing.")
    return [Series(NAMES[p], *ecdf(a), "step", COLORS[i])
            for i,(p,a) in enumerate(values.items())]

