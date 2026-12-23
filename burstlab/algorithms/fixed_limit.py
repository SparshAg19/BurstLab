from . import SchedulingPolicy


class FixedLimit(SchedulingPolicy):
    """Admit up to K initializations without changing K during replay."""
