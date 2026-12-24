"""Continue a completed Docker campaign with separate matched trace studies."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd


def main(root, workers):
    profiles = sorted(root.glob("image*/calibration.json"))
    if len(profiles) < 3:
        raise ValueError("Run python -m scripts.docker_study first")
    records = []
    for profile in profiles:
        folder = profile.parent
        host = json.loads((folder/"host.json").read_text())
        errors = pd.read_csv(folder/"mae_mape.csv", index_col=0)
        curve = pd.read_csv(folder/"curve.csv")
        if curve.level.max() < 32 or set(errors.index) != {"batch","startup","p95"}:
            raise ValueError(f"Incomplete calibration in {folder}")
        records.append(dict(image=host["tag"], bytes=host["bytes"], digest=host["digest"],
            slowdown32=curve.fitted.iloc[-1], batch_mape=errors.loc["batch","ape_pct"],
            p95_mae_s=errors.loc["p95","absolute_error_s"],p95_mape=errors.loc["p95","ape_pct"],
            start_mape=errors.loc["startup","ape_pct"]))
    if len({r["bytes"] for r in records}) < 3:
        raise ValueError("Three distinct image sizes required")
    pd.DataFrame(records).to_csv(root/"model_comparison.csv",index=False)
    combined = []
    for model in profiles:
        out = model.parent/"study"
        # Use the second profile for the full factorial under stable host load.
        # The other profiles estimate image sensitivity of the primary contrast.
        primary = model.parent.name == "image1"
        flags = ["--freeze","--ablate"] if primary else ["--conditions","normal","--timings","original"]
        if not out.exists():
            subprocess.run([sys.executable,"-m","scripts.study","--workers",str(workers),
                            "--calibration",str(model),"--out",str(out),*flags],check=True)
        if len(list(out.glob("*/*/metrics.csv"))) != (8 if primary else 1):
            raise ValueError(f"Incomplete study at {out}. Use a fresh output directory to rerun.")
        for tool in ["analyze_study","block_sensitivity"]:
            subprocess.run([sys.executable,"-m","scripts."+tool,str(out)],check=True)
        combined.append(pd.read_csv(out/"inference.csv").assign(profile=model.parent.name))
    pd.concat(combined).to_csv(root/"effects.csv",index=False)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path,default=Path("results/docker_wide"))
    p.add_argument("--workers", type=int,default=6)
    args = p.parse_args()
    main(args.root,args.workers)
