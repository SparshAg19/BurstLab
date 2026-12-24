import argparse
import json
from pathlib import Path

import pandas as pd

from burstlab.algorithms.adaptive import Adaptive
from burstlab.algorithms.cidre import CIDRE
from burstlab.algorithms.fixed_limit import FixedLimit
from burstlab.algorithms.iluvatar import Iluvatar
from burstlab.algorithms.knative_kpa import KPA
from burstlab.data.loader import load_trace
from burstlab.data.splitter import split
from burstlab.reporting.report_generator import report
from burstlab.simulation.scheduler import simulate, simpy
from burstlab.simulation.workload import synthetic, workload

LOADS = {"normal": 1, "bursty": 2, "overloaded": 5}


def tune(validation, cfg, copies, uniform, out):
    scores = []
    for seed in cfg["seeds"]:
        trace = workload(validation, copies, uniform, seed)
        for k in cfg["fixed"]:
            metrics, _, _ = simulate(trace, FixedLimit(k), cfg, seed)
            scores.append(("fixed", str(k), seed, metrics["p95"]))
        for limits in cfg["thresholds"]:
            metrics, _, _ = simulate(trace, Adaptive(cfg, *limits), cfg, seed)
            scores.append(("adaptive", json.dumps(limits), seed, metrics["p95"]))
    table = pd.DataFrame(scores, columns=["policy", "setting", "seed", "p95"])
    table.to_csv(out / "validation.csv", index=False)
    best = {}
    for name, group in table.groupby("policy"):
        means = group.groupby("setting", sort=False).p95.mean()
        best[name] = json.loads(means.idxmin())
    return best


def compare(validation, test, cfg, copies, uniform, out, baselines, sweep=None):
    out.mkdir(exist_ok=True, parents=True)
    best = tune(validation, cfg, copies, uniform, out)
    capacity = min(cfg["cores"], cfg["memory_mb"] // cfg["container_mb"])
    info = dict(cfg, selected=best, copies=copies, uniform=uniform,
                engine="simpy" if simpy else "heapq")
    (out / "settings.json").write_text(json.dumps(info, indent=2))
    rows = []
    for seed in cfg["seeds"]:
        trace = workload(test, copies, uniform, seed)
        policies = {"adaptive": Adaptive(cfg, *best["adaptive"]),
                    "fixed": FixedLimit(best["fixed"])}
        if baselines == "all":
            policies.update(cidre=CIDRE(capacity), iluvatar=Iluvatar(capacity), kpa=KPA())
        if sweep:
            policies["off"] = Adaptive(cfg, *best["adaptive"], signal="off")
            policies["initial"] = FixedLimit(cfg["initial_k"])
            policies["cpu"] = Adaptive(cfg, *sweep["cpu_thresholds"], signal="cpu")
            for low, high in cfg["thresholds"]:
                policies[f"limits_{low}_{high}"] = Adaptive(cfg, low, high)

        for name, policy in policies.items():
            metrics, requests, starts = simulate(trace, policy, cfg, seed)
            rows.append(dict(policy=name, seed=seed, **metrics))
            requests.to_csv(out / f"{name}_{seed}.csv", index=False)
            if name == "adaptive":
                starts.to_csv(out / f"starts_{seed}.csv", index=False)
    pd.DataFrame(rows).to_csv(out / "metrics.csv", index=False)
    print(out, best, flush=True)


def main(ablation=False):
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=Path("configs/default.yaml"))
    parser.add_argument("--requests", type=Path)
    parser.add_argument("--starts", type=Path)
    parser.add_argument("--calibration", type=Path)
    parser.add_argument("--seeds", type=int)
    parser.add_argument("--iterations", type=int)
    parser.add_argument("--condition", choices=[*LOADS, "all"], default="bursty")
    parser.add_argument("--timing", choices=["original", "uniform", "both"], default="both")
    parser.add_argument("--baselines", choices=["all", "fixed"], default="all")
    parser.add_argument("--out", type=Path, default=Path("results/demo_ablation_v2" if ablation
                                                       else "results/demo_v2"))
    parser.add_argument("--no-plots", action="store_true")
    parser.add_argument("--report-only", action="store_true")
    args = parser.parse_args()

    if not args.no_plots:
        from importlib.util import find_spec

        if find_spec("matplotlib") is None:
            parser.error("Install matplotlib or pass --no-plots for CSV reports")
    if args.report_only:
        runs = list(args.out.rglob("metrics.csv"))
        if not runs:
            parser.error("No completed runs under --out")
        for run in runs:
            report(run.parent, args.no_plots)
        return

    if simpy is None:
        print("SimPy unavailable. Using the offline heapq event queue.")
    cfg = json.loads(args.config.read_text())
    if len(set(cfg["seeds"])) != len(cfg["seeds"]):
        parser.error("Each seed must be unique")
    if args.calibration:
        cfg.update(json.loads(args.calibration.read_text()))
    if args.seeds is not None:
        if not 1 <= args.seeds <= len(cfg["seeds"]):
            parser.error("Choose a positive seed count within the configured list")
        cfg["seeds"] = cfg["seeds"][:args.seeds]
    if args.iterations is not None:
        cfg["iterations"] = args.iterations
    if args.starts and not args.requests:
        parser.error("--starts requires --requests")
    data = load_trace(args.requests, args.starts) if args.requests else synthetic()
    dev, validation, test = split(data)
    cfg["source"] = str(args.requests or "synthetic")
    cfg["split_sizes"] = [len(dev), len(validation), len(test)]
    args.out.mkdir(parents=True, exist_ok=True)
    if args.starts:
        data[["requestID", "observed_cold"]].dropna().to_csv(
            args.out / "observed.csv", index=False
        )
    sweep = None
    if ablation:
        sweep = json.loads(Path("configs/ablation_configs/sweep.yaml").read_text())
    loads = LOADS if args.condition == "all" else {args.condition: LOADS[args.condition]}
    timings = ["original", "uniform"] if args.timing == "both" else [args.timing]
    for name, copies in loads.items():
        variants = [(name, cfg, copies)]
        if sweep:
            for cores, mb in sweep["budgets"]:
                variants.append((f"{name}_{cores}cpu_{mb}mb",
                                 dict(cfg, cores=cores, memory_mb=mb), copies))
            for n in sweep["copies"]:
                variants.append((f"{name}_load{n}", cfg, n))
        for label, settings, n in variants:
            for timing in timings:
                out = args.out / label / timing
                compare(validation, test, settings, n, timing == "uniform", out,
                        args.baselines, sweep)
                report(out, args.no_plots)
