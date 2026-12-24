import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import pandas as pd

from burstlab.algorithms.fixed_limit import FixedLimit
from burstlab.algorithms.rate import LaunchRate
from burstlab.data.loader import load_trace
from burstlab.simulation.scheduler import simulate
from burstlab.stats.study import inference, signed_rank
from scripts.docker_study import fit, validate
from scripts.study import best_index, build, grid


class StudyTests(unittest.TestCase):
    def setUp(self):
        self.cfg = json.loads(Path("configs/default.yaml").read_text())

    def test_composite_identity(self):
        with TemporaryDirectory() as d:
            path = Path(d)/"trace.csv"
            path.write_text("userID,clusterName,funcName,podID,time_frontend,runtimeCost\n"
                            "1,2,3,pool1-100-128-a,1,0.2\n1,2,3,pool1-100-128-b,2,0.2\n"
                            "2,2,3,pool1-100-128-a,3,0.2\n1,3,3,pool1-100-128-a,4,0.2\n"
                            "1,2,3,pool1-200-128-a,5,0.2\n")
            data = load_trace(path)
            self.assertEqual(data.image.nunique(),4)
            self.assertEqual(data.image.iloc[0],data.image.iloc[1])

    def test_slo_and_cold_count(self):
        m,rows,_ = simulate([(0,"a",.01),(.5,"a",.01),(1,"b",4)],
                            FixedLimit(1),self.cfg,17)
        self.assertEqual(m["cold_count"],2)
        self.assertEqual(m["warm_hits"],1)
        self.assertAlmostEqual(m["slo_violation_pct"],100/3)
        self.assertAlmostEqual(m["warm_p95"],.01)

    def test_spaced_admission_has_timer(self):
        _,r,_ = simulate([(0,"a",.1),(0,"b",.1)],LaunchRate(8,2),self.cfg,17)
        self.assertAlmostEqual(r.queue.iloc[1],.5)

    def test_signed_rank_known_exact_probabilities(self):
        self.assertEqual(signed_rank([0,0])["p"],1)
        self.assertEqual(signed_rank([-1,1])["p"],1)
        self.assertEqual(signed_rank([-1,-1,-2,-3,-5,-6])["p"],2/64)
        self.assertEqual(signed_rank([0,-2,-2])["rank_biserial"],-1)
        self.assertEqual(signed_rank([1,2,-3])["p"],1)

    def test_window_blocks_preserve_paired_shift(self):
        data = pd.DataFrame([(w,s,k,1+s+w+(k=="adaptive")) for w in range(3)
            for s in range(10) for k in ("adaptive","fixed")],
            columns=["window","seed","policy","p95"])
        r = inference(data)
        self.assertEqual((r["lower95_s"],r["upper95_s"],r["p"]),(1,1,.25))
        with self.assertRaises(ValueError):
            inference(data.iloc[1:])

    def test_timeout_tie_uses_validation_failures(self):
        scores = pd.DataFrame(dict(candidate=[0,1,2],p95=[5.,5.,5.],failure_pct=[97.,10.,10.]))
        self.assertEqual(best_index(scores),1)
        scores.loc[0,"p95"]=4.9
        self.assertEqual(best_index(scores),0)

    def test_balanced_grids(self):
        self.assertGreaterEqual(len(set(self.cfg["seeds"])),10)
        for cap in [4,8,12,32]:
            g = grid(dict(self.cfg,cores=cap,memory_mb=128*cap))
            self.assertEqual({len(v) for v in g.values()},{min(5,cap)})
            self.assertIn(cap,g["fixed"])

    def test_aimd_waits_for_history(self):
        a = build("adaptive",[1.1,1.4,3],self.cfg)
        for _ in range(3):
            a.observe("a",2,1,True,.5,8)
            self.assertEqual(a.k,4)
        a.observe("a",2,1,True,.5,8)
        self.assertEqual(a.k,2)

    def test_cidre_strict_boundary(self):
        p = build("cidre",1,self.cfg)
        p.served("a",1,.1,1)
        self.assertEqual(p.decide("a",True,.5,1),"both")
        p.served("a",1,.5,1.1)
        self.assertEqual(p.decide("a",True,.5,1),"wait")

    def test_load_regulator(self):
        p = build("iluvatar",.85,self.cfg)
        for i in range(3):
            p.update(i,8,8,8)
        self.assertEqual(p.k,2)

    def test_docker_holdout(self):
        data = pd.DataFrame([(t,l,l if t%2==0 else 999) for t in range(4)
                             for l in [1,2,4,8,16,32]],columns=["trial","level","seconds"])
        _,model = fit(data)
        self.assertEqual(model["levels"],model["slowdown"])
        _,_,starts = simulate([(0,str(i),.01) for i in range(8)],FixedLimit(8),
                              dict(self.cfg,**model,timeout=60,penalty=60),17)
        self.assertEqual(len(starts),8)
        self.assertGreater(starts.duration.iloc[-1],6)

    def test_simpy_and_fallback(self):
        trace = [(i*.01,str(i%4),.02) for i in range(50)]
        _,a,_ = simulate(trace,FixedLimit(2),self.cfg,17)
        with patch("burstlab.simulation.scheduler.simpy",None):
            _,b,_ = simulate(trace,FixedLimit(2),self.cfg,17)
        pd.testing.assert_frame_equal(a,b)


    def test_existing_docker_folder_is_read_only(self):
        from argparse import Namespace
        from contextlib import redirect_stdout
        from io import StringIO
        with TemporaryDirectory() as tmp, patch("scripts.docker_study.docker") as command:
            out = Path(tmp)
            (out/"image0").mkdir()
            path = out/"image0"/"launches.csv"
            path.write_text("trial,level,seconds\n0,1,.1\n")
            with redirect_stdout(StringIO()) as log:
                validate(Namespace(out=out,repeats=10))
            self.assertIn("1/1080",log.getvalue())
            with self.assertRaisesRegex(ValueError,"Recent activity"), redirect_stdout(StringIO()):
                validate(Namespace(out=out,repeats=10,resume=True))
            command.assert_not_called()
            self.assertEqual(len(path.read_text().splitlines()),2)

    def test_wide_campaign_with_mocked_docker(self):
        from argparse import Namespace
        def command(*args):
            if args[0]=="info":
                return json.dumps(dict(ServerVersion="test",NCPU=8,MemTotal=1024,
                                       Architecture="x86",OSType="linux"))
            if args[0]=="image":
                return json.dumps([dict(Id=args[-1],Size=int(args[-1]))])
            return ""
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder/"manifest.json").write_text(json.dumps(dict(windows=[dict(name="dev0")])))
            pd.DataFrame(dict(arrival=[0.,0.],runtime=[.001,.001])).to_csv(folder/"dev0.csv",index=False)
            with patch("scripts.docker_study.docker",side_effect=command), patch(
                "scripts.docker_study.launch",return_value=.01):
                validate(Namespace(folder=folder,out=folder/"campaign",repeats=4,images=["1","2","3"]))
            for i in range(3):
                out=folder/"campaign"/f"image{i}"
                self.assertEqual(len(pd.read_csv(out/"curve.csv")),10)
                self.assertEqual(len(pd.read_csv(out/"errors.csv")),24)

    def test_rate_delay_does_not_evict_warm_worker(self):
        cfg=dict(self.cfg,memory_mb=128)
        _,r,_=simulate([(0,"a",.01),(.3,"b",.1),(.4,"a",.02)],LaunchRate(1,1),cfg,17)
        self.assertTrue(r.warm.iloc[2])
        self.assertAlmostEqual(r.latency.iloc[2],.02)

    def test_knative_reference_defaults(self):
        p=build("kpa",1,self.cfg)
        self.assertEqual(set(p.windows),{6,60})
        p.update(0,4,2,8)
        p.update(6,4,2,8)
        self.assertEqual(p.panic_until,66)
