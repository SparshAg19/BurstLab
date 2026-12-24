import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from burstlab.algorithms.adaptive import Adaptive
from burstlab.algorithms.fixed_limit import FixedLimit
from burstlab.experiment import compare
from burstlab.reporting.report_generator import report
from burstlab.simulation.scheduler import simulate
from burstlab.simulation.workload import synthetic


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.cfg = json.loads(Path("configs/default.yaml").read_text())

    def test_all_policies(self):
        self.cfg.update(seeds=[1, 2], iterations=100)
        data = synthetic()
        with TemporaryDirectory() as folder:
            out = Path(folder)
            compare(data.iloc[:48], data.iloc[48:144], self.cfg, 1, False, out, "all")
            report(out, no_plots=True)
            summary = pd.read_csv(out / "summary.csv", index_col=0)
            self.assertEqual(summary.shape, (5, 30))
            self.assertTrue(np.isfinite(summary.drop(columns=['warm_p95_mean', 'warm_p95_sd']).values).all())
            self.assertTrue((summary.p99_mean >= summary.p95_mean).all())
            self.assertTrue((summary.peak_memory_pct_mean <= 100).all())

    def test_warm_hit_while_start_slot_occupied(self):
        trace = [(0, "a", 0.01), (0.4, "b", 0.1), (0.41, "a", 0.01)]
        _, rows, _ = simulate(trace, FixedLimit(1), self.cfg, 1)
        self.assertAlmostEqual(rows.latency.iloc[2], 0.01)

    def test_timeout_in_service_and_queue(self):
        self.cfg.update(cores=1, timeout=1, penalty=10)
        metrics, rows, _ = simulate([(0, "a", 5), (0, "b", 1)], FixedLimit(1), self.cfg, 1)
        self.assertEqual(metrics["failure_pct"], 100)
        self.assertEqual(metrics["p95"], 10)
        self.assertEqual(rows.queue.tolist(), [0, 1])

    def test_feedback_off_is_fixed(self):
        trace = [(0, str(i % 3), 0.1) for i in range(40)]
        policy = Adaptive(self.cfg, 1.1, 1.5, "off")
        expected = simulate(trace, FixedLimit(4), self.cfg, 42)
        actual = simulate(trace, policy, self.cfg, 42)
        self.assertEqual(expected[0], actual[0])
        pd.testing.assert_frame_equal(expected[1], actual[1])
