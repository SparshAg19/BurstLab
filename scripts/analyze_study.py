import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from burstlab.stats.study import inference


def analyze(root):
    manifest = json.loads((root/"manifest.json").read_text())
    windows = [w["name"] for w in manifest["windows"] if w["name"].startswith("test")]
    summaries = []
    for f in sorted(root.glob("*/*/metrics.csv")):
        out = f.parent
        data = pd.read_csv(f)
        cfg = json.loads((out/"settings.json").read_text())
        expected = pd.MultiIndex.from_product([windows, cfg["seeds"], cfg["selected"]])
        index = data.set_index(["window","seed","policy"]).index
        if not index.is_unique or len(index.symmetric_difference(expected)):
            raise ValueError(f"Incomplete study in {out}")
        for (window,seed), g in data.groupby(["window","seed"]):
            with np.load(out / f"{window}_{seed}.npz") as r:
                for key in ("adaptive","fixed"):
                    np.testing.assert_allclose(np.percentile(r[key],[95,99]),
                        g.set_index("policy").loc[key,["p95","p99"]].astype(float))
        metrics = data.drop(columns=["seed","candidate","setting"])
        for keys, name in [(["policy","window"],"by_window"),(["policy"],"summary")]:
            table = metrics.groupby(keys)[metrics.select_dtypes("number").columns].agg(["mean","std"])
            table.columns = ["_".join(col) for col in table.columns]
            table.to_csv(out/(name+".csv"))
        means = metrics.groupby("policy").mean(numeric_only=True)
        a,b = means.loc["adaptive"], means.loc["fixed"]
        info = inference(data,cfg["iterations"])
        ranked = means.loc[["adaptive","fixed","cidre","iluvatar","kpa","rate"],"p95"]
        winners = ranked.index[np.isclose(ranked, ranked.min(), rtol=0, atol=1e-12)]
        summaries.append(dict(condition=out.parent.name, timing=out.name,
            adaptive_s=a.p95, fixed_s=b.p95, throughput_delta_pct=100*(a.throughput/b.throughput-1),
            failure_delta_pp=a.failure_pct-b.failure_pct,
            guardrails=bool(a.throughput >= .98*b.throughput and a.failure_pct<=b.failure_pct),
            winner=winners[0] if len(winners)==1 else "tie",
            **info))
    if not summaries:
        raise ValueError("No completed scenarios")
    df = pd.DataFrame(summaries)
    df["winner_changes"] = df.groupby("condition").winner.transform(lambda s: len(set(s)-{"tie"})>1)
    df.to_csv(root/"inference.csv",index=False)
    print(df.iloc[:,:16].to_string(index=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root",type=Path)
    analyze(p.parse_args().root)
