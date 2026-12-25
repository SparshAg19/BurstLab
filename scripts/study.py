"""Balanced validation and paired, non-overlapping Huawei replays."""
import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from burstlab.algorithms.adaptive import Adaptive, BurstLab
from burstlab.algorithms.cidre import CIDRE
from burstlab.algorithms.fixed_limit import FixedLimit
from burstlab.algorithms.iluvatar import Iluvatar
from burstlab.algorithms.knative_kpa import KPA
from burstlab.algorithms.rate import AlwaysRace, LaunchRate
from burstlab.simulation.scheduler import simulate, simpy
from burstlab.simulation.workload import workload


def grid(c):
    capacity = min(c["cores"], c["memory_mb"] // c["container_mb"])
    size = min(5, capacity)
    candidates = dict(fixed=sorted(set([1, capacity] + [2 ** i for i in range(1, 6)
                                                            if 2 ** i < capacity])),
                      adaptive=[[1.1,1.4,3],[1.2,1.8,5],[1.4,2.2,5],[1.1,1.4,5],[1.2,1.8,3]],
                      cidre=[1,.5,2,.25,4], iluvatar=[.85,.7,.95,.6,.8],
                      kpa=[1,.8,.6,.9,.7], rate=[1,2,4,8,16])
    for k in range(capacity-1, 0, -1):
        if len(candidates["fixed"]) >= size:
            break
        if k not in candidates["fixed"]:
            candidates["fixed"].append(k)
    if len(candidates["fixed"]) > size:
        candidates["fixed"] = candidates["fixed"][:size-1] + [capacity]
    return {key: values[:size] for key, values in candidates.items()}


def best_index(scores):
    means = scores.groupby("candidate")[["p95", "failure_pct"]].mean().reset_index()
    return int(means.sort_values(["p95", "failure_pct", "candidate"]).iloc[0].candidate)


def build(name, value, cfg):
    cap = min(cfg["cores"], cfg["memory_mb"] // cfg["container_mb"])
    if name in ("reuse", "reuse_fixed"):
        return BurstLab(dict(cfg, initial_k=value, window=5, min_history=5),
                             1.1, 1.4, "off" if name=="reuse_fixed" else "slowdown")
    if name in ("adaptive", "off", "cpu") or name.startswith("threshold"):
        low, high, width = value
        signal = name if name in ("off","cpu") else "slowdown"
        if signal == "cpu":
            low, high = .55, .85
        return Adaptive(dict(cfg, window=width, min_history=width), low, high, signal)
    if name == "fixed":
        return FixedLimit(value)
    if name == "race":
        return AlwaysRace(cap)
    if name == "kpa":
        return KPA(value)
    return {"cidre": CIDRE, "iluvatar": Iluvatar, "rate": LaunchRate}[name](cap, value)


def replay(job, *, capture_graphs=False):
    folder, window, cfg, seed, policies, out, scenario, uniform = job
    data = pd.read_csv(folder / (window["name"] + ".csv"), dtype={"image":str},
                       float_precision="round_trip")
    start = window["start"]
    if scenario == "sudden":
        # Extra copies only at the midpoint for five seconds.
        data = data.loc[data.index.repeat(1 + 4 * data.arrival.between(
            start+30, start+35, inclusive="left").astype(int))].reset_index(drop=True)
    copies = {"bursty":2,"overloaded":5,"load3":3}.get(scenario, 1)
    trace = workload(data, copies, uniform, seed)
    rows = []
    arrays = {}
    for name, settings in policies.items():
        for j, value in enumerate(settings):
            policy = build(name, value, cfg)
            m, req, starts = simulate(trace, policy, cfg, seed)
            second = req.arrival.astype(int)
            first = req.arrival < start+10
            rows.append(dict(window=window["name"], seed=seed, policy=name, candidate=j,
                             setting=json.dumps(value), n=len(req), peak=second.value_counts().max(),
                             early_p95=req.latency[first].quantile(.95),
                             later_p95=req.latency[~first].quantile(.95), **m))
            if out and (capture_graphs or name in ("adaptive","fixed")):
                if capture_graphs and name in ("adaptive","reuse"):
                    prefix = "reuse_" if name == "reuse" else ""
                    arrays[prefix+"start_time"] = starts.time.to_numpy()
                    arrays[prefix+"start_k"] = starts.k.to_numpy()
                arrays[name] = req.latency.to_numpy()
                arrays["arrival"] = req.arrival.to_numpy()
    if out:
        np.savez_compressed(out / f"{window['name']}_{seed}.npz", **arrays)
    return rows


def evaluate(pool, folder, windows, cfg, policies, out, scenario, uniform):
    jobs = [(folder, w, cfg, s, policies, out, scenario, uniform)
            for w in windows for s in cfg["seeds"]]
    return pd.DataFrame([row for batch in pool.map(replay, jobs) for row in batch])


def run(args):
    if args.freeze and (args.conditions[0],args.timings[0]) != ("normal","original"):
        raise ValueError("Frozen comparisons require normal/original first")
    if simpy is None:
        raise RuntimeError("Install SimPy before running the study")
    cfg = json.loads(Path("configs/default.yaml").read_text())
    cfg.update(json.loads(args.calibration.read_text()))
    if len(set(cfg["seeds"])) < 10 or len(set(cfg["seeds"])) != len(cfg["seeds"]):
        raise ValueError("Use at least ten unique seeds")
    if args.flat:
        cfg["slowdown"] = [1.] * len(cfg["slowdown"])
    if args.cores:
        cfg.update(cores=args.cores, memory_mb=args.cores*256)
    spec = json.loads((args.folder/"manifest.json").read_text())
    val, test = [[w for w in spec["windows"] if w["name"].startswith(prefix)]
                 for prefix in ("val","test")]
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out/"manifest.json").write_text(json.dumps(spec, indent=2))
    with ProcessPoolExecutor(args.workers) as pool:
        for scenario in args.conditions:
            for timing in args.timings:
                out = args.out / scenario / timing
                out.mkdir(parents=True)
                uniform = timing == "uniform"
                choices = grid(cfg)
                if args.freeze and (scenario,timing) != ("normal","original"):
                    tuning = reference.copy()
                    c = dict(cfg, initial_k=initial)
                else:
                    # The validation-selected static limit initializes AIMD.
                    fixed = evaluate(pool, args.folder, val, cfg, {"fixed":choices["fixed"]},
                                     None, scenario, uniform)
                    best = best_index(fixed)
                    c = dict(cfg, initial_k=choices["fixed"][best])
                    others = evaluate(pool, args.folder, val, c,
                        {k:v for k,v in choices.items() if k != "fixed"}, None, scenario, uniform)
                    tuning = pd.concat([fixed,others])
                    reference, initial = tuning, c["initial_k"]
                tuning.to_csv(out/"validation.csv", index=False)
                selected = {k:[choices[k][best_index(g)]]
                            for k,g in tuning.groupby("policy")}
                if args.ablate:
                    selected.update(off=selected["adaptive"], cpu=selected["adaptive"], race=[0])
                    for i, limits in enumerate(c["thresholds"]):
                        selected[f"threshold{i}"] = [[*limits,selected["adaptive"][0][2]]]
                (out/"settings.json").write_text(json.dumps(dict(c, grid=choices,
                    selected=selected, calibration=str(args.calibration), engine="simpy",
                    simpy_version=simpy.__version__, flat=args.flat, frozen=args.freeze), indent=2))
                data = evaluate(pool,args.folder,test,c,selected,out,scenario,uniform)
                data.to_csv(out/"metrics.csv",index=False)
                print(out, data.groupby("policy").p95.mean().to_dict(),flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--folder", type=Path, default=Path("data/cache/study"))
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--calibration", type=Path, required=True)
    p.add_argument("--workers", type=int, default=6)
    p.add_argument("--conditions", nargs="+", choices=["normal","sudden","bursty","overloaded","load3"],
                   default=["normal","sudden","bursty","overloaded"])
    p.add_argument("--timings", nargs="+", choices=["original","uniform"], default=["original","uniform"])
    p.add_argument("--freeze",action="store_true",
                   help="Tune once on normal/original validation, then freeze across conditions")
    p.add_argument("--flat",action="store_true")
    p.add_argument("--cores",type=int)
    p.add_argument("--ablate",action="store_true")
    run(p.parse_args())
