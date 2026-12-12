"""Verify matched Black starts and locate the first different on-board move."""
import gzip
import json
from collections import Counter
from pathlib import Path
from statistics import median

ROOT=Path(__file__).resolve().parents[2]
PANELS=('sketch5-v8-white-sighting-rc2-2026-11-24-v1','sketch5-v8-sighting-refinement-rc3-2026-11-25-v1')

def audit(study):
    folder=ROOT/'results'/study
    cells={}
    for line in (folder/'direct-closed.jsonl').read_bytes().splitlines():
        row=json.loads(line)
        assert row['ok']
        game=row['row']
        if game['color']=='black' and game['arm'] in ('candidate','v7'):
            cells.setdefault(game['seed'],{})[game['arm']]=game
    assert len(cells)==100
    first=Counter(); ends=Counter(); plies=[]; different=Counter()
    example=None
    for seed,seats in sorted(cells.items()):
        a,b=seats['candidate'],seats['v7']
        for k in ('seed','whiteSeed','blackSeed','opening','color','opponent'):assert a[k]==b[k]
        assert not a['forfeit'] and not b['forfeit']
        replays=[]
        for row in (a,b):
            with gzip.open(folder/'direct'/row['id']/'replay.json.gz') as f:replays.append(json.load(f))
        af,bf=(r['frames'] for r in replays)
        for frame,other in zip(af,bf):
            ply=frame['ply'];assert ply==other['ply']
            if frame['move']==other['move']:
                assert all(frame[k]==other[k] for k in ('white','black','board'))
                continue
            assert ply>len(a['opening'])
            side='White opponent' if ply%2 else 'Black focal'
            first[side]+=1;plies.append(ply)
            if a['points']!=b['points']:different[side]+=1
            if example is None and a['points']<b['points']:
                example=dict(seed=seed,firstDifferentPly=ply,firstActor=side,moves=[frame['move'],other['move']],points=[a['points'],b['points']])
            break
        else:first['no different recorded move']+=1
        ends[f"{a['points']:g} vs {b['points']:g}"]+=1
    return dict(firstDifferentActor=first,medianFirstDifferentPly=median(plies),differentOutcomesByFirstActor=different,
                transitions=ends,example=example)

if __name__=='__main__':
    print(json.dumps({k:audit(k) for k in PANELS},indent=2))
