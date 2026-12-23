import numpy as np


def paired_ci(pairs, block_seconds=10, iterations=10000, seed=123):
    """Bootstrap the mean paired P95 difference across fixed seed pairs.

    Draw the same occupied time intervals for both policies and every seed.
    Keep each interval intact and recompute percentiles on individual requests.
    """
    if block_seconds <= 0 or iterations < 1 or not pairs:
        raise ValueError("Invalid block size, iteration count or pairs")
    groups = []
    for adaptive, fixed in pairs:
        if not np.array_equal(adaptive.arrival, fixed.arrival):
            raise ValueError("Mismatched arrivals")
        blocks = np.floor(adaptive.arrival.to_numpy() / block_seconds).astype(int)
        groups.append(blocks)
    labels = np.unique(np.concatenate(groups))
    if len(labels) < 2:
        raise ValueError("Need at least two occupied blocks for a confidence interval")
    draws = np.zeros(iterations)
    for (adaptive, fixed), blocks in zip(pairs, groups):
        rng = np.random.default_rng(seed)
        edges = np.searchsorted(blocks, labels)
        chunks = np.split(np.arange(len(blocks)), edges[1:])
        values = np.stack([adaptive.latency, fixed.latency])
        offset = 0
        while offset < iterations:
            size = min(256, iterations - offset, max(1, 500000 // len(blocks)))
            choices = rng.integers(len(labels), size=(size, len(labels)))
            # Group equal-length samples so NumPy can compute many P95s at once.
            batches = {}
            for j, choice in enumerate(choices):
                indices = np.concatenate([chunks[i] for i in choice])
                if not len(indices):
                    raise ValueError("Empty resample. Increase block_seconds.")
                batches.setdefault(len(indices), []).append((offset + j, indices))
            for batch in batches.values():
                positions, indices = zip(*batch)
                a, b = np.percentile(values[:, np.stack(indices)], 95, axis=2)
                draws[list(positions)] += (a - b) / len(pairs)
            offset += size
    return np.percentile(draws, [2.5, 97.5])
