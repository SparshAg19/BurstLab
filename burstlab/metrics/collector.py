import numpy as np
import pandas as pd

from .aggregator import aggregate


class Collector:
    def __init__(self, trace, cfg):
        self.cfg = cfg
        self.arrival = np.array([row[0] for row in trace], dtype=float)
        self.relative = self.arrival - self.arrival[0]
        self.done = np.zeros(len(trace), dtype=bool)
        self.failed = self.done.copy()
        self.latency = np.zeros(len(trace))
        self.cold = np.zeros(len(trace))
        self.queue = np.full(len(trace), np.nan)
        self.completed = 0
        self.starts = []
        self.launched = self.lost_races = self.fallback = 0
        self.warm = self.done.copy()
        self.cpu = self.memory = self.peak = 0

    def admit(self, i, now):
        if np.isnan(self.queue[i]):
            self.queue[i] = max(0, now - self.relative[i])

    def startup(self, now, duration, k):
        self.starts.append((now, duration, k))

    def account(self, dt, active, resident):
        self.cpu += dt * active / self.cfg["cores"]
        fraction = resident * self.cfg["container_mb"] / self.cfg["memory_mb"]
        self.memory += dt * fraction
        self.peak = max(self.peak, fraction)

    def finish(self, i, now, failed):
        self.admit(i, now)
        self.done[i] = True
        self.completed += 1
        self.failed[i] = failed
        self.latency[i] = self.cfg["penalty"] if failed else now - self.relative[i]

    def results(self, elapsed, origin):
        requests = pd.DataFrame(dict(arrival=self.arrival, latency=self.latency,
                                     queue=self.queue, cold=self.cold, failed=self.failed, warm=self.warm))
        starts = pd.DataFrame(self.starts, columns=["time", "duration", "k"])
        starts["time"] += origin
        metrics = aggregate(requests, starts, elapsed, self.cpu, self.memory, self.peak)
        violations = requests.failed | (requests.latency > self.cfg.get("slo", 1.0))
        warm = requests.loc[requests.warm & ~requests.failed, "latency"]
        metrics.update(cold_count=self.launched, speculative_losses=self.lost_races,
                       default_starts=self.fallback, warm_hits=int(self.warm.sum()),
                       warm_p95=float(warm.quantile(.95)) if len(warm) else np.nan,
                       slo_violation_pct=100 * violations.mean())
        return metrics, requests, starts
