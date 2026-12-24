from . import SchedulingPolicy


class Iluvatar(SchedulingPolicy):
    def __init__(self, capacity, threshold=0.85):
        self.limit_warm = True
        self.threshold = threshold
        self.active_limit = True
        super().__init__(max(1, capacity // 2))
        self.load = 0
        self.next_sample = 0

    def update(self, now, demand, busy, capacity):
        if now < self.next_sample:
            return
        self.next_sample = now + 0.1
        self.load = 0.5 * self.load + 0.5 * busy / capacity
        if self.load > self.threshold:
            self.k = max(1, self.k // 2)
        elif demand > busy:
            self.k = min(capacity, self.k + 1)

    def decide(self, image, available, isolated, busy):
        return "new" if busy < self.k else "wait"
