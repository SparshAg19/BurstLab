class SchedulingPolicy:
    """The scheduler handles warm hits and enforces physical limits before admission."""

    def __init__(self, k):
        if k < 1:
            raise ValueError("K must be positive")
        self.k = k

    def update(self, now, demand, busy, capacity):
        """Load-based policies update their target at scheduling events."""

    def served(self, image, runtime, delay, idle):
        """Track observed service and warm reuse history when needed."""

    def decide(self, image, available, isolated, busy):
        return "new"

    def observe(self, image, duration, isolated, pending, cpu, capacity):
        """Feedback policies consume each completed startup once."""
