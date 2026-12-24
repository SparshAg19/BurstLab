from . import SchedulingPolicy


class LaunchRate(SchedulingPolicy):
    """Space admissions by 1/r seconds. Warm execution bypasses this gate."""

    def __init__(self, capacity, rate):
        super().__init__(capacity)
        self.rate = rate
        self.next_at = self.wake = 0

    def take(self, now):
        if now < self.next_at:
            return self.next_at - now
        self.next_at = now + 1 / self.rate
        return 0


class AlwaysRace(SchedulingPolicy):
    def decide(self, image, available, isolated, busy):
        return "both" if available else "new"
