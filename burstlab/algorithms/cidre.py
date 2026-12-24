from collections import defaultdict, deque
from statistics import median

from . import SchedulingPolicy


class CIDRE(SchedulingPolicy):
    """Race a warm slot against provisioning until excess idle time signals waste."""

    def __init__(self, capacity, idle_ratio=1):
        self.idle_ratio = idle_ratio
        super().__init__(capacity)
        self.runtime = defaultdict(lambda: deque(maxlen=100))
        self.starts = defaultdict(lambda: deque(maxlen=100))
        self.disabled = set()
        self.wait = defaultdict(float)

    def observe(self, image, duration, isolated, pending, cpu, capacity):
        self.starts[image].append(duration)

    def served(self, image, runtime, delay, idle):
        self.runtime[image].append(runtime)
        if idle is not None:
            self.wait[image] = delay
            if idle > self.idle_ratio * median(self.runtime[image]):
                self.disabled.add(image)

    def decide(self, image, available, isolated, busy):
        if not available:
            return "new"
        if image in self.disabled:
            expected = median(self.starts[image]) if self.starts[image] else isolated
            if self.wait[image] <= expected:
                return "wait"
            self.disabled.remove(image)
        return "both"
