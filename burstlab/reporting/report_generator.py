import json

import pandas as pd

from burstlab.stats.bootstrap import paired_ci


def report(out, no_plots=False):
    cfg = json.loads((out / "settings.json").read_text())
    metrics = pd.read_csv(out / "metrics.csv")
    groups = metrics.drop(columns="seed").groupby("policy")
    means, std = groups.mean(), groups.std()
    means.add_suffix("_mean").join(std.add_suffix("_sd")).to_csv(out / "summary.csv")
    table = means.round(5).astype(str) + " ± " + std.round(5).astype(str)
    table.to_csv(out / "comparison.csv", encoding="utf-8-sig")
    pairs = []
    for seed in cfg["seeds"]:
        pairs.append([pd.read_csv(out / f"{name}_{seed}.csv")
                      for name in ("adaptive", "fixed")])
    low, high = paired_ci(pairs, cfg["block_seconds"], cfg["iterations"])
    difference = means.loc["adaptive", "p95"] - means.loc["fixed", "p95"]
    pd.DataFrame([dict(adaptive_minus_fixed=difference, lower95=low, upper95=high,
                       excludes_zero=low > 0 or high < 0)]).to_csv(out / "ci.csv", index=False)
    if not no_plots:
        plots(out, means, cfg["seeds"][0], pairs[0][0])


def plots(out, means, seed, adaptive):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(9, 5), layout="constrained")
    for name in means.index:
        requests = pd.read_csv(out / f"{name}_{seed}.csv")
        ax.ecdf(requests.latency, label=name)
    ax.set(xlabel="Response time (s)", ylabel="Cumulative fraction",
           title=f"Latency including failures · seed {seed}")
    ax.legend()
    fig.savefig(out / "latency.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 4), layout="constrained")
    starts = pd.read_csv(out / f"starts_{seed}.csv")
    origin = adaptive.arrival.min()
    p95 = adaptive.groupby((adaptive.arrival - origin) // 1).latency.quantile(0.95)
    ax.scatter(p95.index, p95, color="teal")
    ax.set(xlabel="Seconds since first request", ylabel="P95 by arrival second (s)",
           title=f"Adaptive controller · seed {seed}")
    right = ax.twinx()
    right.step(starts.time - origin, starts.k, where="post", color="darkorange")
    right.set_ylabel("K after startup", color="darkorange")
    fig.savefig(out / "controller.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 5), layout="constrained")
    for name, row in means.iterrows():
        ax.scatter(row.throughput, row.failure_pct, label=name, s=60, alpha=0.75)
    ax.set(xlabel="Successful requests/s", ylabel="Failures (%)", title="Seed averages")
    ax.legend(loc="center left", bbox_to_anchor=(1, 0.5))
    fig.savefig(out / "tradeoff.png", dpi=150)
    plt.close(fig)
