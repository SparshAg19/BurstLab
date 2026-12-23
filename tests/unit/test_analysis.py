import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from burstlab.data.loader import load_trace
from burstlab.data.splitter import split
from burstlab.metrics.aggregator import aggregate
from burstlab.simulation.workload import synthetic, workload
from burstlab.stats.bootstrap import paired_ci


class AnalysisTests(unittest.TestCase):
    def test_known_percentiles(self):
        rows = pd.DataFrame(dict(latency=range(101), failed=[False] * 100 + [True],
                                 queue=0))
        metrics = aggregate(rows, pd.DataFrame(), 10, 5, 2, 0.75)
        self.assertEqual(metrics["p95"], 95)
        self.assertEqual(metrics["p99"], 99)
        self.assertEqual(metrics["throughput"], 10)
        self.assertEqual(metrics["cpu_pct"], 50)
        self.assertEqual(metrics["peak_memory_pct"], 75)

    def test_paired_constant_shift(self):
        a = pd.DataFrame(dict(arrival=[0, 1, 2, 10, 20], latency=[1, 2, 9, 5, 6]))
        b = a.assign(latency=a.latency + 2)
        np.testing.assert_allclose(paired_ci([(a, b)], iterations=500), [-2, -2])
        with self.assertRaises(ValueError):
            paired_ci([(a, b.iloc[::-1])])

    def test_blocks_stay_intact(self):
        a = pd.DataFrame(dict(arrival=[0, 1, 10, 11], latency=[1, 9, 1, 9]))
        b = a.assign(latency=0)
        np.testing.assert_allclose(paired_ci([(a, b)], iterations=500), [9, 9])

    def test_huawei_cleaning(self):
        with TemporaryDirectory() as folder:
            requests = Path(folder) / "requests.csv"
            starts = Path(folder) / "starts.csv"
            requests.write_text("time_frontend,funcName,runtimeCost,requestID\n"
                                "1,a,0.1,x\n1,a,0.1,y\n1,a,0.1,x\n"
                                "-1,b,1,z\n2,b,,w\n0,b,2,v\n")
            starts.write_text("day,requestID,totalCost_cold_start\n30,x,2\n30,x,4\n29,x,9")
            data = load_trace(requests, starts)
            self.assertEqual(data.requestID.tolist(), ["v", "x", "y"])
            self.assertEqual(data.observed_cold.dropna().tolist(), [3])
            requests.rename(Path(folder) / "part-00000.csv")
            starts.rename(Path(folder) / "day_30.csv")
            pd.testing.assert_frame_equal(load_trace(folder, folder), data)

    def test_minute_counts_and_split(self):
        parts = split(synthetic())
        self.assertEqual([len(part) for part in parts], [288, 96, 192])
        test = parts[-1]
        left = workload(test, 1, False, 1)
        right = workload(test, 1, True, 1)
        self.assertNotEqual(left, right)
        self.assertEqual([r[0] // 60 for r in left], [r[0] // 60 for r in right])
