from collections import defaultdict, deque
from statistics import median

from . import SchedulingPolicy


def compute_slowdown_ratio(samples, isolated):
    if isolated <= 0:
        raise ValueError("Isolated startup time must be positive")
    # A single unusually slow image pull should not dominate the window.
    return median(samples) / isolated


class Adaptive(SchedulingPolicy):
    """AIMD: halve on consecutive high readings for one image. Recover one slot at a time."""

    def __init__(self, cfg, low, high, signal="slowdown"):
        super().__init__(cfg["initial_k"])
        if not 0 < low < high or cfg["sustain"] < 1 or cfg["window"] < 1:
            raise ValueError("Invalid thresholds or feedback window")
        self.low = low
        self.high = high
        self.signal = signal
        self.min_history = cfg.get('min_history', 1)
        self.sustain = cfg["sustain"]
        self.history = defaultdict(lambda: deque(maxlen=cfg["window"]))
        self.streak = defaultdict(int)

    def observe(self, image, duration, isolated, pending, cpu, capacity):
        if self.signal == "off":
            return
        if self.signal == "cpu":
            image = "host"
            self.history[image].append(cpu)
            value = median(self.history[image])
        else:
            self.history[image].append(duration)
            value = compute_slowdown_ratio(self.history[image], isolated)

        if len(self.history[image]) < self.min_history:
            return
        self.streak[image] = self.streak[image] + 1 if value > self.high else 0
        if self.streak[image] >= self.sustain:
            self.k = max(1, self.k // 2)
            self.streak[image] = 0
        elif value < self.low and pending:
            self.k = min(capacity, self.k + 1)


class BurstLab(Adaptive):
    def decide_backlog(self, matching, replicas):
        if not replicas:
            return "new"
        return "both" if matching > 32 * replicas else "wait"
