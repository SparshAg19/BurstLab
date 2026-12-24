"""Paired inference with the trace window as the replication unit."""
import numpy as np
import pandas as pd


def signed_rank(deltas):
    """Exact two-sided Wilcoxon, discarding zeros and averaging tied ranks.

    Double the ranks for integer subset sums. Count sign assignments with
    Python integers, so ties and large assignment counts do not overflow.
    """
    x = np.round(np.asarray(deltas, dtype=float), 12)
    if not len(x) or not np.isfinite(x).all():
        raise ValueError("Missing pair")
    x = x[x != 0]
    ranks = (2 * pd.Series(abs(x)).rank()).astype(int).tolist()
    total = sum(ranks)
    positive = sum(r for r,d in zip(ranks,x) if d > 0)
    w = min(positive, total-positive)
    ways = [1] + [0]*w
    for r in ranks:
        for j in range(w, r-1, -1):
            ways[j] += ways[j-r]
    return dict(nonzero=len(x), W=w/2, p=min(1., 2*sum(ways)/2**len(x)),
                rank_biserial=(2*positive-total)/total if total else 0.)


def inference(data, iterations=10000, seed=123):
    pairs = data[data.policy.isin(["adaptive","fixed"])].pivot(
        index="window", columns=["policy","seed"], values="p95")
    diffs = pairs.adaptive - pairs.fixed
    if diffs.isna().any().any() or len(diffs)<2:
        raise ValueError("Incomplete pairs or too few windows")
    windows = diffs.mean(axis=1).to_numpy()
    rng = np.random.default_rng(seed)
    # Whole minutes are the paired time blocks. All seeds stay together.
    draws = rng.choice(windows, (iterations,len(windows))).mean(axis=1)
    low, high = np.percentile(draws,[2.5,97.5])
    mean = float(windows.mean())
    result = dict(windows=len(windows), seeds=diffs.shape[1], difference_s=mean,
                  lower95_s=low, upper95_s=high, relative_pct=100*mean/pairs.fixed.values.mean(),
                  **signed_rank(windows))
    for k,v in signed_rank(diffs.values.flatten()).items():
        result["exploratory_pooled_"+k] = v
    return result
