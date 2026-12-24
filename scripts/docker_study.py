"""Cold-path calibration and held-out validation on a local Linux Docker engine."""
import argparse
import json
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import numpy as np
import pandas as pd

from burstlab.algorithms.fixed_limit import FixedLimit
from burstlab.simulation.scheduler import simulate, simpy


def docker(*args):
    return subprocess.run(["docker", *args], capture_output=True, text=True,
                          check=True, timeout=600).stdout.strip()


def launch(image, barrier=None):
    if barrier is not None:
        barrier.wait(timeout=60)
    start = time.perf_counter()
    # Match the legacy probe. Service time is applied separately on the host.
    docker("run", "--rm", "--network=none", image, "python", "-c",
           "import asyncio, json, sqlite3")
    return time.perf_counter()-start


def fit(raw):
    train = raw[raw.trial % 2 == 0]
    stats = train.groupby("level").seconds.agg(["median","mean","std","count"])
    isolated = float(stats.loc[1,"median"])
    stats["ratio"] = stats["median"]/isolated
    # A monotone upper envelope avoids a falling cost at an unmeasured level.
    stats["fitted"] = stats.ratio.cummax()
    return stats, dict(levels=stats.index.tolist(), slowdown=stats.fitted.tolist(),
                       isolated={"default": isolated})


def check(trace, image, cfg, cap):
    # Every sampled request needs a distinct container. Pool threads are the
    # physical core budget and startup cap, including the emulated service.
    def request(at, key, runtime):
        elapsed = launch(image)
        time.sleep(runtime)
        return elapsed, time.perf_counter()-origin-at

    with ThreadPoolExecutor(cap) as pool:
        origin = time.perf_counter()
        futures = []
        for row in trace:
            time.sleep(max(0, origin+row[0]-time.perf_counter()))
            futures.append(pool.submit(request, *row))
        measured = np.array([f.result() for f in futures])
    if measured[:,1].max() >= cfg["timeout"]:
        raise RuntimeError("Increase the paired validation deadline")
    predicted = []
    for seed in cfg["seeds"]:
        metrics, _, starts = simulate(trace, FixedLimit(cap), cfg, seed)
        if metrics["failure_pct"]:
            raise RuntimeError("Unexpected timeout during calibration")
        predicted.append([starts.duration.mean(), metrics["p95"]])
    return np.array([measured[:,0].mean(), np.percentile(measured[:,1],95)]), np.mean(predicted, axis=0)


LEVELS = [1,2,3,4,6,8,12,16,24,32]


def status(root, repeats=10):
    print(f"Campaign folder: {root.resolve()}")
    for out in sorted(root.glob("image*")):
        csv = out/"launches.csv"
        if (out/"mae_mape.csv").exists():
            print(out.name, "complete, including held-out checks")
        elif csv.exists():
            print(out.name, f"{max(0,len(csv.read_text().splitlines())-1)}/{sum(LEVELS)*repeats} launches recorded",
                  "last saved",time.ctime(csv.stat().st_mtime))
        else:
            print(out.name, "preparing image or first batch")


def validate(args):
    resume = getattr(args,"resume",False)
    if args.out.exists():
        status(args.out,args.repeats)
        if not resume:
            print("Existing results preserved. Leave an active run open. If it stopped, use --resume after 3 idle minutes.")
            return
        newest = max([args.out.stat().st_mtime]+[p.stat().st_mtime for p in args.out.rglob("*")])
        if time.time()-newest < 180:
            raise ValueError("Recent activity detected. Leave the first terminal running.")


    if not simpy or args.repeats < 4 or len(set(args.images)) < 3:
        raise ValueError("Need SimPy, three distinct images and at least four trials")
    engine = json.loads(docker("info","--format","{{json .}}"))
    host = {k:engine[k] for k in ("ServerVersion","NCPU","MemTotal","Architecture","OSType")}
    if host["OSType"] != "linux":
        raise ValueError("Switch Docker Desktop to Linux containers")
    args.out.mkdir(parents=True,exist_ok=resume)
    manifest = json.loads((args.folder/"manifest.json").read_text())
    cfg = json.loads(Path("configs/default.yaml").read_text())
    records = []
    for pos, tag in enumerate(args.images):
        out = args.out / f"image{pos}"
        out.mkdir(exist_ok=resume)
        prior = out/"host.json"
        if prior.exists():
            previous = json.loads(prior.read_text())
            if previous["tag"] != tag or any(previous[k] != v for k,v in host.items()):
                raise ValueError("Host or image changed. Use a new --out directory.")
            if (out/"mae_mape.csv").exists():
                records.append(previous)
                continue
            meta = json.loads(docker("image","inspect",previous["digest"]))[0]
        else:
            print(f"Preparing {tag}",flush=True)
            docker("pull",tag)
            meta = json.loads(docker("image","inspect",tag))[0]
        image = meta["Id"]
        records.append(dict(tag=tag, digest=image, bytes=meta["Size"]))
        (out/"host.json").write_text(json.dumps(dict(host,**records[-1]),indent=2))
        launch(image)
        levels = LEVELS
        completed = set()
        path = out/"launches.csv"
        raw = pd.DataFrame(columns=["trial","level","seconds"])
        if path.exists():
            raw = pd.read_csv(path)
            for (trial,level),batch in raw.groupby(["trial","level"]):
                if len(batch) != level or level not in levels or trial >= args.repeats:
                    raise ValueError("Invalid saved batch. Use a new --out directory.")
                completed.add((trial,level))
        rows = list(raw.itertuples(index=False,name=None))
        for trial in range(args.repeats):
            for level in map(int,np.random.default_rng(trial).permutation(levels)):
                if (trial,level) in completed:
                    continue
                print(f"{tag} trial {trial+1}/{args.repeats}, concurrency {level}",flush=True)
                barrier = Barrier(level)
                with ThreadPoolExecutor(level) as pool:
                    times = list(pool.map(launch,[image]*level,[barrier]*level))
                rows.extend((trial,level,t) for t in times)
                raw = pd.DataFrame(rows,columns=["trial","level","seconds"])
                raw.to_csv(out/"launches.tmp",index=False)
                (out/"launches.tmp").replace(path)
        curve, model = fit(raw)
        curve.to_csv(out/"curve.csv")
        (out/"calibration.json").write_text(json.dumps(model,indent=2))
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots()
        ax.plot(curve.index,curve.ratio,"o",label="Measured median / isolated")
        ax.plot(curve.index,curve.fitted,label="Piecewise linear fit")
        ax.set(xlabel="Concurrent launches",ylabel="Slowdown",title=tag)
        ax.legend()
        fig.savefig(out/"curve.png",dpi=160)
        plt.close(fig)
        checks = []
        def record(name, level, real, pred):
            checks.append(dict(sample=name,level=level,real_s=real,predicted_s=pred,
                               absolute_error_s=abs(real-pred),ape_pct=100*abs(pred-real)/real))
        for (trial,level), batch in raw[raw.trial%2==1].groupby(["trial","level"]):
            record(f"batch{trial}",level,batch.seconds.median(),
                   model["isolated"]["default"]*curve.loc[level,"fitted"])
        for w in manifest["windows"]:
            if not w["name"].startswith("dev"):
                continue
            data = pd.read_csv(args.folder/(w["name"]+".csv"))
            peak = data.arrival.astype(int).value_counts().idxmax()
            offset = max(0,min(len(data)-32,int(data.arrival.searchsorted(peak))))
            rows = data.iloc[offset:offset+32]
            trace = [(t-rows.arrival.iloc[0],str(i),r) for i,(t,r) in
                     enumerate(zip(rows.arrival,rows.runtime))]
            for cap in (4,8):
                settings = dict(cfg,**model,cores=cap,memory_mb=128*cap,timeout=3600,penalty=3600)
                actual, pred = check(trace,image,settings,cap)
                for i, metric in enumerate(["startup","p95"]):
                    record(w["name"]+"_"+metric,cap,actual[i],pred[i])
        errors = pd.DataFrame(checks)
        errors.to_csv(out/"errors.csv",index=False)
        errors["metric"] = errors["sample"].str.extract("_(.*)")[0].fillna("batch")
        errors.groupby("metric")[["absolute_error_s","ape_pct"]].mean().to_csv(out/"mae_mape.csv")
    if len({r["bytes"] for r in records}) < 3:
        raise ValueError("Image sizes did not differ. Choose distinct images.")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--images",nargs="+",default=["python:3.12-slim","python:3.12-alpine","python:3.12"])
    p.add_argument("--repeats",type=int,default=10)
    p.add_argument("--folder",type=Path,default=Path("data/cache/study"))
    p.add_argument("--out",type=Path,default=Path("results/docker_wide"))
    p.add_argument("--resume", action="store_true", help="Continue a stopped campaign on the same host")
    p.add_argument("--status", action="store_true", help="Read progress without accessing Docker")
    args = p.parse_args()
    try:
        if args.status:
            status(args.out,args.repeats)
        else:
            validate(args)
    except ValueError as exc:
        p.exit(1, f"{exc}\n")
    except subprocess.CalledProcessError as exc:
        p.exit(1, f"Docker failed: {exc.stderr}\n")
