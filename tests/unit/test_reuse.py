import json
from pathlib import Path

from burstlab.algorithms.adaptive import Adaptive, BurstLab
from burstlab.simulation.scheduler import simulate
from scripts.study import build


def config():
    return json.loads(Path("configs/default.yaml").read_text())


def test_threshold_counts_per_replica():
    policy = build("reuse", 4, config())
    assert isinstance(policy, BurstLab)
    assert policy.decide_backlog(1, 0) == "new"
    assert policy.decide_backlog(32, 1) == "wait"
    assert policy.decide_backlog(33, 1) == "both"
    assert policy.decide_backlog(64, 2) == "wait"
    assert policy.decide_backlog(65, 2) == "both"


def test_aimd_inherited_and_fixed_ablation():
    assert BurstLab.observe is Adaptive.observe
    adaptive = build("reuse", 8, config())
    fixed = build("reuse_fixed", 8, config())
    for policy in (adaptive, fixed):
        for _ in range(6):
            policy.observe("a", 2, 1, True, .5, 8)
    assert (adaptive.k, fixed.k) == (4, 8)
    for _ in range(5):
        adaptive.observe("b", 1, 1, True, .5, 8)
    assert adaptive.k == 5


def test_short_burst_shares_one_start_and_other_image_can_proceed():
    cfg = config()
    trace = [(0, "a", .01), (0, "a", .01), (0, "b", .01)]
    m, r, _ = simulate(trace, build("reuse", 8, cfg), cfg, 17)
    assert m["cold_count"] == 2 and m["warm_hits"] == 1
    assert r.queue.iloc[2] == 0 and r.warm.iloc[1]
    assert not r.failed.any()
    original, _, _ = simulate(trace, build("adaptive", [1.1,1.4,5], cfg), cfg, 17)
    assert original["cold_count"] == 3


def test_large_burst_opens_extra_replica_within_gate():
    cfg = config()
    trace = [(0, "a", .01)] * 34
    for cap in (1, 2):
        metrics, requests, starts = simulate(trace, build("reuse_fixed", cap, cfg), cfg, 17)
        # K bounds simultaneous starts, not the number launched over the run.
        assert metrics["cold_count"] == 2
        second_begin = starts.time.iloc[1] - starts.duration.iloc[1]
        assert (second_begin < starts.time.iloc[0] - 1e-9) == (cap == 2)
        assert not requests.failed.any()
