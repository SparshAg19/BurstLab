"""Exploratory replay with frozen settings. Keep demand generation identical across policies."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import argparse

import pandas as pd

from scripts.reuse_study import CACHE, compare, evaluate, read


def stress(root,workers):
    cfg=read(root/'settings.json')
    selected={k:cfg['selected'][k] for k in ['cidre','reuse','reuse_fixed']}
    out=root/'stress'
    out.mkdir(exist_ok=False)
    summary=[]
    with ProcessPoolExecutor(workers) as pool:
        for load,timing in [('normal','uniform'),('sudden','original'),
                            ('bursty','original'),('overloaded','original')]:
            data=evaluate(pool,CACHE,cfg['test_windows'],cfg,selected,None,load,timing=='uniform')
            data.to_csv(out/f'{load}_{timing}.csv',index=False)
            means=data.groupby('policy')[['p95','failure_pct','throughput']].mean()
            for k in ['cidre','reuse_fixed']:
                summary.append(dict(load=load,timing=timing,**compare(data,k),
                                **{f'{name}_{m}':means.loc[name,m]
                                   for name in ['reuse',k] for m in means.columns}))
            print(load,timing,means.to_string(),flush=True)
            pd.DataFrame(summary).to_csv(out/'summary.csv',index=False)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=Path("results/reuse_v1"))
    p.add_argument('--workers',type=int,default=6)
    args=p.parse_args()
    stress(args.root,args.workers)
