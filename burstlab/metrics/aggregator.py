import numpy as np


def aggregate(requests, starts, elapsed, cpu, memory, peak):
    """Use all latency observations, including penalties. Utilization is time-weighted."""
    p95, p99 = np.percentile(requests.latency, [95, 99])
    return {
        "p95": p95,
        "p99": p99,
        "throughput": (~requests.failed).sum() / elapsed,
        "cold_mean": starts.duration.mean() if len(starts) else 0.0,
        "queue_mean": requests.queue.mean(),
        "cpu_pct": 100 * cpu / elapsed,
        "memory_pct": 100 * memory / elapsed,
        "peak_memory_pct": 100 * peak,
        "failure_pct": 100 * requests.failed.mean(),
    }
