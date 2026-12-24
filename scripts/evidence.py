"""Collect compact evidence and generate numeric manuscript tables."""
import argparse
import json
import shutil
from pathlib import Path

import pandas as pd


def table(columns, rows):
    def line(items):
        return "| " + " | ".join(str(s) for s in items) + " |"
    return "\n".join([line(columns),line(["---"]*len(columns)),*[line(r) for r in rows]])


def collect(root, destination):
    destination.mkdir(parents=True, exist_ok=True)
    models = pd.read_csv(root/"model_comparison.csv")
    effects = pd.read_csv(root/"effects.csv")
    primary = root/"image1"/"study"
    main = primary/"normal"/"original"
    raw = pd.read_csv(main/"metrics.csv")
    means = raw.groupby("policy").mean(numeric_only=True)
    sd = raw.groupby("policy").p95.std()
    for name in ["model_comparison.csv","effects.csv"]:
        shutil.copy2(root/name,destination/name)
    for name in ["manifest.json","blocks.csv","inference.csv"]:
        shutil.copy2(primary/name,destination/name)
    curves = {}
    for image in sorted(root.glob("image*")):
        folder = destination/image.name
        folder.mkdir(exist_ok=True)
        for f in image.iterdir():
            if f.is_file() and f.suffix in [".json",".csv",".png"]:
                shutil.copy2(f,folder/f.name)
        curves[image.name] = pd.read_csv(image/"curve.csv").set_index("level").fitted
        study = image/"study"
        for f in study.glob("*/*/*"):
            if f.suffix not in (".csv",".json"):
                continue
            dest = folder/f.relative_to(study)
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(f,dest)
    lines = []
    lines.append(table(["Image","MB","32-way","Batch MAPE","Setup MAPE","P95 MAE","P95 MAPE"],
        [[r.image,round(r.bytes/1e6,1),f"{r.slowdown32:.2f}×",f"{r.batch_mape:.1f}%",
          f"{r.start_mape:.1f}%",f"{r.p95_mae_s:.2f} s",f"{r.p95_mape:.1f}%"] for r in models.itertuples()]))
    lines.append(table(["Launches","Slim","Alpine","Standard"],
        [[n,*[f"{v:.3f}" for v in row]] for n,row in pd.DataFrame(curves).iterrows()]))
    names = ["adaptive","fixed","cidre","iluvatar","kpa","rate"]
    lines.append(table(["Method","P95 ± SD","P99","Success/s","Starts","Failure %","SLO %"],
        [[k,f"{means.loc[k,'p95']:.3f} ± {sd[k]:.3f}",
          *[f"{means.loc[k,col]:.2f}" for col in ["p99","throughput","cold_count","failure_pct","slo_violation_pct"]]]
         for k in names]))
    lines.append(table(["Method","Setup (ms)","Wait (ms)","CPU %","RAM %","Peak RAM %"],
        [[k,*[f"{means.loc[k,col]*scale:.1f}" for col,scale in
         zip(["cold_mean","queue_mean","cpu_pct","memory_pct","peak_memory_pct"],[1000,1000,1,1,1])]]
         for k in names]))
    contrast = effects[effects.profile=="image1"]
    lines.append(table(["Load","Timing","AIMD (s)","Fixed (s)","Δ ms","95% CI (ms)","p"],
        [[r.condition,r.timing,f"{r.adaptive_s:.3f}",f"{r.fixed_s:.3f}",f"{r.difference_s*1000:+.0f}",
          f"[{1000*r.lower95_s:.0f}, {1000*r.upper95_s:.0f}]",f"{r.p:.4f}"] for r in contrast.itertuples()]))
    (destination/"Tables.md").write_text("\n\n".join(lines)+"\n",encoding="utf8")
    print(contrast.to_string(index=False))
    print(means[["p95","failure_pct","cold_mean","queue_mean"]].round(4).to_string())
    print(json.loads((main/"settings.json").read_text())["selected"])


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path("results/docker_wide"))
    p.add_argument("--destination",type=Path,default=Path("docs/evidence/wide"))
    args=p.parse_args()
    collect(args.root,args.destination)
