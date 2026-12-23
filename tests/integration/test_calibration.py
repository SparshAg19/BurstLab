import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pandas as pd

from burstlab.docker_validation.cold_start_probe import validate


class CalibrationTests(unittest.TestCase):
    @patch("burstlab.docker_validation.cold_start_probe.subprocess.run")
    @patch("burstlab.docker_validation.cold_start_probe.probe")
    def test_held_out_trials_do_not_affect_calibration(self, probe, run):
        def timings(image, level):
            scale = 1 if probe.call_count <= 4 else 2
            return [scale * level / 10] * level

        probe.side_effect = timings
        cfg = json.loads(Path("configs/default.yaml").read_text())
        with TemporaryDirectory() as folder:
            out = Path(folder)
            validate(cfg, "example", 2, out)
            run.assert_called_once_with(["docker", "pull", "example"], check=True)
            calibration = json.loads((out / "calibration.json").read_text())
            self.assertEqual(calibration["isolated"]["default"], 0.1)
            self.assertEqual(calibration["slowdown"], [1, 2, 4, 8])
            checks = pd.read_csv(out / "validation.csv")
            self.assertEqual(checks.real_s.tolist(), [0.2, 0.4, 0.8, 1.6])
