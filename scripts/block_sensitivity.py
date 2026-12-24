"""Hierarchical bootstrap of minutes and paired sub-blocks for the primary contrast."""
import argparse
import json
from itertools import combinations_with_replacement
from pathlib import Path

import numpy as np
import pandas as pd


def subblocks(root, seconds):
    if seconds not in (15,30,60):
        raise ValueError("Use a supported divisor of one minute")
    out = root/"normal"/"original"
    cfg = json.loads((out/"settings.json").read_text())
    windows = [w for w in json.loads((root/"manifest.json").read_text())["windows"]
               if w["name"].startswith("test")]
    rng = np.random.default_rng(123)
    n = 60//seconds
    chosen = rng.integers(len(windows),size=(cfg["iterations"],len(windows)))
    draws = np.empty(chosen.shape)
    combos = list(combinations_with_replacement(range(n),n))
    for i,w in enumerate(windows):
        effects = []
        for seed in cfg["seeds"]:
            with np.load(out/f"{w['name']}_{seed}.npz") as data:
                blocks = ((data["arrival"]-w["start"])//seconds).astype(int)
                delay = np.stack([data["adaptive"],data["fixed"]])
            chunks = [delay[:,blocks==j] for j in range(n)]
            if any(not c.shape[1] for c in chunks):
                raise ValueError("Empty sub-block. Choose a longer block.")
            values = []
            for indices in combos:
                sample = np.concatenate([chunks[j] for j in indices],axis=1)
                a,b = np.percentile(sample,95,axis=1)
                values.append(a-b)
            effects.append(values)
        lookup = dict(zip(combos,np.mean(effects,axis=0)))
        mask = chosen==i
        labels = np.sort(rng.integers(n,size=(mask.sum(),n)),axis=1)
        draws[mask] = [lookup[tuple(row)] for row in labels]
    low, high = np.percentile(draws.mean(axis=1),[2.5,97.5])
    return dict(block_seconds=seconds, lower95_s=low, upper95_s=high)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root",type=Path)
    root = p.parse_args().root
    table = pd.DataFrame([subblocks(root,s) for s in [15,30,60]])
    table.to_csv(root/"blocks.csv",index=False)
    print(table)
