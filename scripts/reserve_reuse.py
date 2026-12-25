"""Reserve 24 non-overlapping Region 5 minutes without inspecting policy outcomes."""
import json
from pathlib import Path

import numpy as np

from burstlab.data.loader import load_trace
from burstlab.data.splitter import split

CACHE = Path('data/cache/reuse_v1')
SOURCE = Path('data/cache/study')


def reserve():
    old = json.loads((SOURCE/'manifest.json').read_text())
    data = load_trace(Path('data/raw/R5'))
    parts = split(data)
    if list(map(len,parts)) != old['split_sizes']:
        raise ValueError('Trace differs from the original study')
    test = parts[-1]
    times = (test.arrival // 60).astype(int)
    prior = [int(w['start']//60) for w in old['windows']]
    windows = []
    # Midpoint of each stratum of observed minutes. Leave two minutes around prior windows.
    for i, group in enumerate(np.array_split(times.unique()[1:-1],24)):
        candidates = [m for m in group if all(abs(m-n)>2 for n in prior)]
        minute = int(candidates[len(candidates)//2])
        rows = test.loc[times==minute,['arrival','image','runtime']]
        if rows.empty:
            raise ValueError('Empty reserved minute')
        windows.append((dict(name=f'test{i:02}',start=minute*60,requests=len(rows),
                             peak=int(rows.arrival.astype(int).value_counts().max())),rows))
    CACHE.mkdir(parents=True,exist_ok=False)
    for win,rows in windows:
        rows.to_csv(CACHE/(win['name']+'.csv'),index=False)
    (CACHE/'manifest.json').write_text(json.dumps([w for w,_ in windows],indent=2))
    print('Reserved 24 minutes',flush=True)


if __name__=='__main__':
    reserve()
