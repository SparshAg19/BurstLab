from collections import deque
from math import ceil

from . import SchedulingPolicy


class KPA(SchedulingPolicy):
    """Estimate desired replicas from stable and panic windows for one shared pool."""

    def __init__(self, target=1):
        self.target = target
        self.active_limit = True
        super().__init__(1)
        self.windows = {60: deque(), 6: deque()}
        self.panic_until = -1

    def average(self, now, window, demand):
        # Store the cumulative area under the demand curve at each change.
        # Subtracting the area at the left edge avoids rescanning every event.
        samples = self.windows[window]
        area = 0
        if samples:
            time, previous, area = samples[-1]
            area += (now - time) * previous
            if time == now:
                samples.pop()
        samples.append((now, demand, area))
        edge = now - window
        while len(samples) > 1 and samples[1][0] <= edge:
            samples.popleft()
        time, first, before = samples[0]
        before += max(0, edge - time) * first
        return (area - before) / window

    def update(self, now, demand, busy, capacity):
        demand /= self.target
        stable = ceil(self.average(now, 60, demand))
        panic = ceil(self.average(now, 6, demand))
        if panic >= 2 * max(1, busy):
            self.panic_until = now + 60
        target = max(self.k, stable, panic) if now < self.panic_until else stable
        self.k = min(capacity, max(1, target))

    def decide(self, image, available, isolated, busy):
        return "new" if busy < self.k else "wait"
