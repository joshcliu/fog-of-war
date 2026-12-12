"""Compare observed defender misses with the uniform component's implied floor."""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import json
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.concealed_threats import played_events
from benchmarks.submission_composition.study import read, save, sha


def historical_game(job):
    base,g=job
    p=base/g['id']/'game'
    assert read(p/'audit.json')['passed'] and read(p/'summary.json')['failure'] is None
    game=read(p/'replay.json')
    return dict(family=str(g['seed']),events=[e for e in played_events(game) if e['defender']!=g['color']],
                op=g['opponent'],game=g['id'])


def stats(games):
    grouped=defaultdict(lambda:defaultdict(lambda:np.zeros(3)))
    for game in games:
        for e in game['events']:
            if not 0<e['losing']<e['options']:
                continue
            row=np.array([1.,float(e['lost']),.125*e['losing']/e['options']])
            for key in ('all', 'same' if e['sameView'] else 'changed'):
                grouped[key][game['family']]+=row
    out={}
    for key,families in grouped.items():
        matrix=np.array(list(families.values()))
        count,loss,floor=matrix.sum(axis=0)
        samples=matrix[np.random.default_rng(115300002).integers(len(matrix),size=(5000,len(matrix)))].sum(axis=1)
        diff=(samples[:,1]-samples[:,2])/samples[:,0]
        out[key]=dict(events=int(count),observedMisses=int(loss),families=len(matrix),
                      observedRate=loss/count,uniformFloor=floor/count,excessInterval=np.quantile(diff,[.025,.975]).tolist())
    return out


def main():
    archived=ROOT/'results/local-concealed-threats-2026-11-14-v1/games.json'
    dataset=read(archived)
    public=[dict(family=g['matchup'],events=g['events']) for g in dataset if g['split']=='held-out']
    if not public:
        raise ValueError('public held-out matchup split unavailable')
    base=ROOT/'results/sketch5-promotion-edge-origins-2026-11-14-rc1'
    with ProcessPoolExecutor(8) as pool:
        results=list(pool.map(historical_game,[(base,g) for g in read(base/'protocol.json')['games'] if g['stage']=='population']))
    rows={'public-held-out':stats(public)}
    for op in sorted({g['op'] for g in results}):
        rows[op]=stats([g for g in results if g['op']==op])
    result=dict(sourceHash=sha(archived),cohortHash=sha(base/'protocol.json'),results=rows,
                caveat='Descriptive diagnostic only. Full legal-menu uniform-floor comparison. The actual tree may omit legal actions. Opponents can make mistakes even in the strategic component. Position difficulty and version are uncontrolled.')
    save(ROOT/'results/opponent-slip-defender-rates-rc1.json',result)
    print(json.dumps(rows,indent=2))


if __name__=='__main__':
    with compute_slot('opponent-slip replay calibration measurements'):
        main()
