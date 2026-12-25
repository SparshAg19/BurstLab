"""Frozen follow-up. Tune only on existing validation minutes, then evaluate all policies."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

import pandas as pd

from burstlab.stats.study import inference
from scripts.reserve_reuse import CACHE, SOURCE
from scripts.study import best_index, evaluate, grid

MAIN = Path("docs/evidence/wide/image1/normal/original")
POLICIES = ["adaptive", "cidre", "fixed", "rate", "kpa", "iluvatar", "reuse", "reuse_fixed"]


def read(file):
    return json.loads(file.read_text())


def compare(df, ref):
    pair = df[df.policy.isin(["reuse",ref])].copy()
    pair["policy"] = pair.policy.map({"reuse":"adaptive", ref:"fixed"})
    return dict(reference=ref,**inference(pair))


def run(out,workers):
    out.mkdir(parents=True,exist_ok=False)
    cfg = read(MAIN/"settings.json")
    val = [w for w in read(SOURCE/"manifest.json")["windows"] if w["name"].startswith("val")]
    test = read(CACHE/"manifest.json")
    assert len({w["start"] for w in test}) == len(test) == 24
    for w in test:
        assert all(abs(w["start"]-p["start"])>120 for p in read(SOURCE/"manifest.json")["windows"])
    choices = grid(cfg)
    choices.update(reuse=choices["fixed"], reuse_fixed=choices["fixed"])
    with ProcessPoolExecutor(workers) as pool:
        # Recompute baseline validation to verify nothing has changed.
        runs = evaluate(pool,SOURCE,val,cfg,choices,None,"normal",False)
        runs.to_csv(out/"validation.csv",index=False)
        selected = {k:[choices[k][best_index(part)]] for k,part in runs.groupby("policy")}
        for k in POLICIES[:-2]:
            if selected[k] != cfg["selected"][k]:
                raise ValueError(f"Baseline changed: {k}")
        print("Validation complete",selected, flush=True)
        (out/"settings.json").write_text(json.dumps(dict(cfg,grid=choices,selected=selected,
            reuse_threshold=32,reuse_aimd=[1.1,1.4,5],primary="reuse vs cidre",
            test_windows=test),indent=2))
        segments=[]
        for i in range(0,len(test),4):
            block=evaluate(pool,CACHE,test[i:i+4],cfg,selected,None,"normal",False)
            segments.append(block)
            print("Completed",i+4,"minutes",flush=True)
    df=pd.concat(segments,ignore_index=True)
    assert len(df)==24*10*len(POLICIES)
    assert not df.duplicated(["window","seed","policy"]).any()
    assert (df.groupby(["window","seed"]).n.nunique()==1).all()
    df.to_csv(out/"metrics.csv",index=False)
    metrics=["p95","p99","failure_pct","throughput","cold_count","slo_violation_pct",
             "cpu_pct","memory_pct","peak_memory_pct","queue_mean","cold_mean"]
    summary=df.groupby("policy")[metrics].agg(["mean","std"])
    summary.columns=["_".join(c) for c in summary.columns]
    summary.sort_values("p95_mean").to_csv(out/"summary.csv")
    df.groupby(["window","policy"])[metrics].mean().to_csv(out/"windows.csv")
    stats=pd.DataFrame([compare(df,p) for p in POLICIES if p!="reuse"])
    stats.to_csv(out/"inference.csv",index=False)
    print(summary.iloc[:,:8].round(4).to_string())
    print(stats.iloc[:,:10].to_string())


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,default=Path("results/reuse_v1"))
    parser.add_argument("--workers",type=int,default=5)
    args=parser.parse_args()
    run(args.out,args.workers)
