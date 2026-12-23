from dataclasses import dataclass


@dataclass(eq=False)
class Container:
    image: str
    state: str = "created"
    until: float = 0

    def move(self, state, until=0):
        allowed = {
            "created": ("starting",),
            "starting": ("idle", "terminated"),
            "idle": ("running", "terminated"),
            "running": ("idle", "terminated"),
        }
        if state not in allowed.get(self.state, ()):
            raise ValueError(f"Invalid transition {self.state} -> {state}")
        self.state = state
        self.until = until
