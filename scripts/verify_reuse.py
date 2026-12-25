"""Audit the follow-up against archived validation scores and recompute paired estimates."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.reuse_study import MAIN, POLICIES, best_index, compare, read


def verify(root):
    cfg = read(root/"settings.json")
    assert cfg["reuse_threshold"]==32 and cfg["reuse_aimd"]==[1.1,1.4,5]
    assert len(set(cfg["seeds"]))==10
    val = pd.read_csv(root/"validation.csv",float_precision="round_trip")
    old = pd.read_csv(MAIN/"validation.csv",float_precision="round_trip")
    indices = ["window","seed","policy","candidate"]
    assert not val.duplicated(indices).any()
    assert set(val.policy)==set(POLICIES)
    for name,part in val.groupby("policy"):
        assert len(part)==100
        assert cfg["selected"][name]==[cfg["grid"][name][best_index(part)]]
    # The old six-policy validation scores must be unchanged.
    subset=val[val.policy.isin(old.policy.unique())]
    pd.testing.assert_frame_equal(old.set_index(indices).sort_index(),
                                  subset.set_index(indices).sort_index(),check_exact=False)
    original = read(MAIN.parents[2]/"manifest.json")["windows"]
    minutes = cfg["test_windows"]
    assert len(set(w["start"] for w in minutes))==24
    assert all(abs(w["start"]-v["start"])>120 for w in minutes for v in original)
    sensitivity = pd.read_csv(root/"stress/summary.csv")
    total=0
    for load,timing in [("normal","original"),("normal","uniform"),("sudden","original"),
                        ("bursty","original"),("overloaded","original")]:
        main=(load,timing)==("normal","original")
        policies=POLICIES if main else ["cidre","reuse","reuse_fixed"]
        df=pd.read_csv(root/"metrics.csv" if main else root/f"stress/{load}_{timing}.csv")
        expected=pd.MultiIndex.from_product([[w["name"] for w in minutes],cfg["seeds"],policies])
        actual=df.set_index(["window","seed","policy"]).index
        assert actual.is_unique and set(actual)==set(expected)
        assert df.groupby(["window","seed"]).n.nunique().max()==1
        assert (df.p95<=df.p99).all()
        assert (df.failure_pct<=df.slo_violation_pct+1e-9).all()
        if main:
            table=pd.read_csv(root/"summary.csv",index_col=0)
            for metric in ["p95","p99","failure_pct","throughput","cold_count"]:
                np.testing.assert_allclose(table[metric+"_mean"],df.groupby("policy")[metric].mean().loc[table.index])
            results=pd.read_csv(root/"inference.csv")
        else:
            results=sensitivity[(sensitivity.load==load)&(sensitivity.timing==timing)]
        assert set(results.reference)==set(policies)-{"reuse"}
        for _,row in results.iterrows():
            for k,x in compare(df,row.reference).items():
                if k!="reference":
                    np.testing.assert_allclose(row[k],x,atol=1e-12)
        total+=len(df)
    print(f"Verified {len(val)} validation rows, {len(old)} unchanged reference rows and {total} test rows.")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--root",type=Path,default=Path("docs/evidence/reuse_v1"))
    verify(parser.parse_args().root)
