"""Check the complete campaign on disk without launching new containers."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.docker_study import LEVELS, fit
from scripts.study import best_index


def verify(root):
    total = 0
    images = sorted(p for p in root.glob("image*") if p.is_dir())
    if [p.name for p in images] != ["image0", "image1", "image2"]:
        raise ValueError("Expected three image directories")
    for folder in images:
        raw = pd.read_csv(folder/"launches.csv")
        if len(raw) != 1080 or not np.all(raw.seconds > 0):
            raise ValueError(f"Invalid durations in {folder}")
        sizes = raw.groupby(["trial","level"]).size()
        if any(sizes[t,k]!=k for t in range(10) for k in LEVELS):
            raise ValueError("Invalid batch size")
        stats, model = fit(raw)
        np.testing.assert_allclose(model["slowdown"],
                                   json.loads((folder/"calibration.json").read_text())["slowdown"])
        errors = pd.read_csv(folder/"errors.csv")
        if len(errors) != 62:
            raise ValueError("Expected 50 batch medians and 12 development comparisons")
        np.testing.assert_allclose(errors.ape_pct,100*abs(errors.predicted_s/errors.real_s-1))
        np.testing.assert_allclose(errors.absolute_error_s,abs(errors.predicted_s-errors.real_s))
        for row in errors[errors["sample"].str.startswith("batch")].itertuples():
            trial = int(row.sample[5:])
            np.testing.assert_allclose(row.real_s,
                raw[(raw.trial==trial)&(raw.level==row.level)].seconds.median())
            np.testing.assert_allclose(row.predicted_s,
                stats.loc[row.level,"fitted"]*model["isolated"]["default"])
    for campaign in ["image0/study","image1/study","image2/study","small","flat_cost"]:
        main = root/campaign
        # Compact evidence stores scenarios directly under each image.
        if main.name == "study" and not main.exists():
            main = main.parent
        outputs = list(main.glob("*/*/metrics.csv"))
        if len(outputs) != (8 if campaign=="image1/study" else 1):
            raise ValueError(f"Incomplete scenario grid in {campaign}")
        reference = None
        for path in sorted(outputs):
            folder = path.parent
            cfg = json.loads((folder/"settings.json").read_text())
            tune = pd.read_csv(folder/"validation.csv",float_precision="round_trip")
            if cfg["frozen"]:
                if reference is None:
                    reference = tune
                pd.testing.assert_frame_equal(tune,reference)
            for name, group in tune.groupby("policy"):
                if len(group)!=len(cfg["grid"][name])*20:
                    raise ValueError(f"Unequal validation budget: {folder}")
                if cfg["grid"][name][best_index(group)] != cfg["selected"][name][0]:
                    raise ValueError("Validation mismatch")
            d = pd.read_csv(path)
            if len(d)!=80*len(cfg["selected"]) or d.duplicated(["policy","window","seed"]).any():
                raise ValueError("Missing or duplicate policy test")
            if (d.groupby(["window","seed"]).n.nunique()!=1).any():
                raise ValueError("Unpaired request count")
            if "off" in cfg["selected"]:
                cols = ["p95","p99","throughput","cold_count","failure_pct"]
                np.testing.assert_allclose(d[d.policy=="fixed"][cols],d[d.policy=="off"][cols])
            if not (d.p99>=d.p95).all() or (d.slo_violation_pct<d.failure_pct-1e-9).any():
                raise ValueError("Metric invariant failed")
            total += len(d)
    print(f"Checked 3,240 calibration launches, 18 trace checks and {total:,} policy test rows.")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("root",type=Path)
    verify(p.parse_args().root)
