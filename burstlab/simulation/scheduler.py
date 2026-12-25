import heapq
from collections import OrderedDict, defaultdict
from itertools import count, islice

import numpy as np

from burstlab.metrics.collector import Collector

from .container import Container

try:
    import simpy
except ModuleNotFoundError as error:
    if error.name != "simpy":
        raise
    simpy = None


def event_queue():
    # Offline runs use the same FIFO tie break as SimPy timeouts.
    if simpy:
        env = simpy.Environment()

        def schedule(delay, action, *args):
            event = env.timeout(delay)
            event.callbacks.append(lambda event: action(*args))

        return schedule, env.step, lambda: env.now

    events = []
    serial = count()
    now = 0

    def schedule(delay, action, *args):
        heapq.heappush(events, (now + delay, next(serial), action, args))

    def step():
        nonlocal now
        now, _, action, args = heapq.heappop(events)
        action(*args)

    return schedule, step, lambda: now


def simulate(trace, policy, cfg, seed):
    """Replay ordered (arrival, image, runtime) rows in seconds.

    Each active container occupies one core. Idle containers retain memory.
    All policies share timeouts, eviction, warm matching and startup costs.
    """
    cores = cfg["cores"]
    slots = cfg["memory_mb"] // cfg["container_mb"]
    capacity = min(cores, slots)
    if capacity < 1 or not len(trace) or not 0 < cfg["timeout"] <= cfg["penalty"]:
        raise ValueError("Check trace, resource capacity and timeout penalty")
    if any(t <= 0 for t in cfg["isolated"].values()) or min(cfg["slowdown"]) <= 0:
        raise ValueError("Startup times and slowdown factors must be positive")
    levels = cfg.get("levels", [1, 2, 4, 8])
    if (len(levels) != len(cfg["slowdown"]) or not len(levels) or levels[0] != 1
            or not np.all(np.diff(levels) > 0) or not np.isfinite(cfg["slowdown"]).all()):
        raise ValueError("Supply one finite slowdown per increasing concurrency level from 1")
    policy.k = min(policy.k, capacity)
    schedule, step, clock = event_queue()
    log = Collector(trace, cfg)
    noise = np.random.default_rng(seed).lognormal(0, 0.06, len(trace))
    pool = []
    waiting = OrderedDict()
    matches = defaultdict(OrderedDict)
    owners = {}
    reuse = {}
    racing = {}
    origin = trace[0][0]

    def active():
        return sum(c.state != "idle" for c in pool)

    def terminate(c):
        c.move("terminated")
        pool.remove(c)

    def expire(c, deadline):
        if c.state == "idle" and c.until == deadline:
            terminate(c)

    def release(c):
        c.move("idle", clock() + cfg["idle"])
        schedule(cfg["idle"], expire, c, c.until)

    def finish(i, c):
        if owners.get(i) is c:
            del owners[i]
            delay, idle = reuse.pop(i)
            policy.served(c.image, trace[i][2], delay, idle)
            log.finish(i, clock(), False)
            release(c)

    def execute(i, c):
        waiting.pop(i, None)
        racing.pop(i, None)
        matches[trace[i][1]].pop(i, None)
        if not log.cold[i]:
            log.warm[i] = True
            if i in owners:
                log.lost_races += 1
        owners[i] = c
        delay = clock() - log.relative[i]
        idle = max(0, clock() + cfg["idle"] - c.until) if not log.cold[i] else None
        reuse[i] = delay, idle
        duration = trace[i][2]
        c.move("running", clock() + duration)
        schedule(duration, finish, i, c)

    def ready(i, c, duration, isolated):
        if c.state != "starting":
            return
        policy.observe(c.image, duration, isolated, bool(waiting),
                       active() / cores, capacity)
        log.startup(clock(), duration, policy.k)
        release(c)
        if owners.get(i) is c:
            log.cold[i] = duration
            execute(i, c)

    def timeout(i):
        if log.done[i]:
            return
        waiting.pop(i, None)
        racing.pop(i, None)
        matches[trace[i][1]].pop(i, None)
        reuse.pop(i, None)
        if i in owners:
            terminate(owners.pop(i))
        log.finish(i, clock(), True)

    def arrive(i):
        waiting[i] = trace[i][1]
        matches[trace[i][1]][i] = None
        # A completion at the deadline loses the tie to the timeout.
        schedule(cfg["timeout"], timeout, i)
        if i + 1 < len(trace):
            schedule(trace[i + 1][0] - trace[i][0], arrive, i + 1)

    def dispatch():
        busy = active()
        policy.update(clock(), busy + len(waiting), busy, capacity)
        if hasattr(policy, "limit_warm"):
            cores_limit = min(cores, policy.k)
        else:
            cores_limit = cores
        if busy >= cores_limit or not (waiting or racing):
            return
        idle = [c for c in pool if c.state == "idle"]
        # A speculative start keeps consuming resources if a warm slot wins.
        # Index warm candidates by function. Only the oldest eligible requests
        # for each idle image can win a slot during this dispatch.
        candidates = sorted((i, image) for image in {c.image for c in idle}
                            for i in islice(matches[image], len(idle)))
        for i, image in candidates:
            if not idle or busy >= cores_limit:
                break
            warm = next((c for c in idle if c.image == image), None)
            if warm:
                idle.remove(warm)
                log.admit(i, clock())
                execute(i, warm)
                busy += 1

        starting = sum(c.state == "starting" for c in pool)
        if busy >= cores or starting >= policy.k:
            return
        # Decide once per waiting image until an admission changes pool state.
        skipped = set()
        while waiting:
            if not skipped:
                i = next(iter(waiting))
            else:
                i = next((j for j,key in waiting.items() if key not in skipped), None)
                if i is None:
                    break
            image = waiting[i]
            if getattr(policy, "active_limit", False) and busy >= policy.k:
                break
            if busy >= cores or starting >= policy.k:
                break
            isolated = cfg["isolated"].get(image, cfg["isolated"]["default"])
            available = any(c.image == image for c in pool)
            choice = (policy.decide_backlog(len(matches[image]), sum(c.image == image for c in pool))
                      if hasattr(policy, "decide_backlog")
                      else policy.decide(image, available, isolated, busy))
            if choice == "wait":
                skipped.add(image)
                continue
            if len(pool) >= slots and not idle:
                break
            if hasattr(policy, "take"):
                delay = policy.take(clock())
                if delay > 0:
                    if policy.wake <= clock():
                        policy.wake = clock() + delay
                        schedule(delay, lambda: None)
                    break
            if len(pool) >= slots:
                victim = min(idle, key=lambda c: c.until)
                idle.remove(victim)
                terminate(victim)
            del waiting[i]
            if choice != "both":
                del matches[image][i]
            if choice == "both":
                racing[i] = image
            busy += 1
            starting += 1
            log.launched += 1
            log.fallback += int(image not in cfg["isolated"])
            factor = np.interp(starting, levels, cfg["slowdown"])
            duration = isolated * factor * noise[i]
            c = Container(image)
            pool.append(c)
            owners[i] = c
            log.admit(i, clock())
            c.move("starting", clock() + duration)
            schedule(duration, ready, i, c, duration, isolated)

    schedule(0, arrive, 0)
    while log.completed < len(trace):
        busy, resident = active(), len(pool)
        before = clock()
        step()
        log.account(clock() - before, busy, resident)
        dispatch()
    return log.results(clock(), origin)
