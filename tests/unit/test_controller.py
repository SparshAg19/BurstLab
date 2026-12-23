import unittest

from burstlab.algorithms.adaptive import Adaptive, compute_slowdown_ratio
from burstlab.algorithms.cidre import CIDRE
from burstlab.algorithms.knative_kpa import KPA
from burstlab.simulation.container import Container


class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.policy = Adaptive(dict(initial_k=4, sustain=2, window=3), 1.2, 1.8)

    def test_median_resists_outlier(self):
        self.assertEqual(compute_slowdown_ratio([2, 3, 200], 2), 1.5)
        with self.assertRaises(ValueError):
            compute_slowdown_ratio([1], 0)

    def test_high_readings_are_per_image(self):
        for image in ("a", "b"):
            self.policy.observe(image, 2, 1, True, 1, 8)
        self.assertEqual(self.policy.k, 4)
        self.policy.observe("a", 2, 1, True, 1, 8)
        self.assertEqual(self.policy.k, 2)
        for _ in range(8):
            self.policy.observe("a", 2, 1, True, 1, 8)
        self.assertEqual(self.policy.k, 1)

    def test_recovery_requires_backlog_and_capacity(self):
        for pending, expected in [(False, 4), (True, 5), (True, 5)]:
            self.policy.observe("a", 1, 1, pending, 0.1, 5)
            self.assertEqual(self.policy.k, expected)

    def test_cpu_replaces_slowdown(self):
        self.policy.signal = "cpu"
        for image in ("a", "b"):
            self.policy.observe(image, 9, 1, True, 0.3, 8)
        self.assertEqual(self.policy.k, 6)

    def test_lifecycle(self):
        c = Container("x")
        with self.assertRaises(ValueError):
            c.move("running")
        for state in ("starting", "idle", "running", "idle", "terminated"):
            c.move(state)
        with self.assertRaises(ValueError):
            c.move("idle")

    def test_conditional_speculation(self):
        policy = CIDRE(4)
        self.assertEqual(policy.decide("a", False, 1, 0), "new")
        self.assertEqual(policy.decide("a", True, 1, 1), "both")
        policy.served("a", 0.2, 0, 2)
        self.assertEqual(policy.decide("a", True, 1, 1), "wait")
        policy.served("a", 0.2, 2, 0)
        self.assertEqual(policy.decide("a", True, 1, 1), "both")

    def test_window_partially_expires_first_interval(self):
        policy = KPA()
        policy.average(0, 6, 3)
        policy.average(4, 6, 6)
        # At t=8 the window contains two seconds at 3 and four at 6.
        self.assertEqual(policy.average(8, 6, 0), 5)
        self.assertEqual(policy.average(15, 6, 1), 0)

    def test_panic_holds_high_water_mark(self):
        policy = KPA()
        policy.update(0, 8, 1, 8)
        policy.update(6, 0, 1, 8)
        self.assertEqual(policy.k, 8)
        policy.update(15, 0, 1, 8)
        self.assertEqual(policy.k, 8)
        policy.update(67, 0, 0, 8)
        self.assertEqual(policy.k, 1)
