"""Freeze minute-aligned R5 samples before looking at policy results."""
import argparse
import json
from pathlib import Path

import numpy as np

from burstlab.data.loader import load_trace
from burstlab.data.splitter import split


def peaks(data):
    seconds = data.arrival.astype("int64").value_counts()
    return seconds.groupby(seconds.index // 60).max().sort_index()


def prepare(source, out, count):
    data = load_trace(source, source)
    dev, val, test = split(data)
    threshold = float(peaks(dev).quantile(.95, interpolation="higher"))
    manifest = dict(source=str(source), split_sizes=list(map(len, (dev, val, test))),
                    boundaries=[float(d.arrival.min()) for d in (dev, val, test)],
                    functions=int(data.image.nunique()), cold_matches=int(data.observed_cold.count()),
                    development_peak_p95=threshold, windows=[])
    out.mkdir(parents=True, exist_ok=False)
    for label, part, n in [("dev", dev, 3), ("val", val, 2), ("test", test, count)]:
        peak = peaks(part).iloc[1:-1]
        if len(peak) < n:
            raise ValueError("Insufficient interior minutes")
        # Alternate high and ordinary peaks in chronological strata, sample at midpoint.
        for i, group in enumerate(np.array_split(peak.index.to_numpy(), n)):
            options = group[(peak.loc[group].to_numpy() > threshold) == (i % 2 == 0)]
            if not len(options):
                options = group
            minute = int(options[len(options)//2])
            rows = part[(part.arrival >= minute*60) & (part.arrival < minute*60+60)]
            name = f"{label}{i}"
            rows[["arrival","image","runtime"]].to_csv(out / (name+".csv"), index=False)
            manifest["windows"].append(dict(name=name, start=minute*60, requests=len(rows),
                peak=int(peak[minute]), burst=bool(peak[minute] > threshold)))
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=Path("data/raw/R5"))
    parser.add_argument("--out", type=Path, default=Path("data/cache/study"))
    parser.add_argument("--windows", type=int, default=8)
    args = parser.parse_args()
    prepare(args.source, args.out, args.windows)
