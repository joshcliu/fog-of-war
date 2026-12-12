"""Check sealed forecasts against truncated player inputs and summarize their tactical timing."""
from collections import Counter
import json
from statistics import mean

import numpy as np

from benchmarks.v7_target_structure import king_forecast as k


def review():
    result=json.loads((k.OUT/'result.json').read_bytes())
    table=k.OUT/'transitions.npy'
    assert k.archive.digest(table)==result['table']
    trans=k.matrices(np.load(table))
    for split in ('validation','test'):
        if split not in result:
            assert not (k.OUT/(split+'-sealed.json')).exists()
            continue
        manifest=json.loads((k.OUT/(split+'-sealed.json')).read_bytes())
        strata={}
        verified=0
        counts=Counter()
        for g in manifest:
            spec,frames=k.load_game(g['path'])
            views=[f[g['seat']] for f in frames]
            symbol='k' if g['seat']=='white' else 'K'
            file=k.OUT/g['file']
            assert k.archive.digest(file)==g['hash']
            with np.load(file) as data:
                if not len(data['ply']):continue
                # Replay the first, middle and last forecast with every future
                # frame deleted. The routine has only strings from our seat.
                for index in sorted({0,len(data['ply'])//2,len(data['ply'])-1}):
                    ply=int(data['ply'][index])
                    last=list(k.forecasts(iter(views[:ply+1]),g['seat'],len(spec['opening']),trans))[-1]
                    assert last[0]==ply and np.array_equal(last[1],data['probs'][index])
                    verified+=1
                for ply,pred in zip(data['ply'],data['probs'],strict=True):
                    if ply+2>=len(frames):continue
                    a,b=(f['board'].index(symbol) for f in frames[ply+1:ply+3])
                    counts['replies']+=1
                    if a==b:continue
                    counts['steps']+=1
                    fatal=(ply+2==len(frames)-1 and frames[-1]['board'].count(symbol)==1)
                    if fatal:
                        # Only label an actual king-capturable endpoint.
                        from benchmarks.v7_alias_attack.local_check import referee
                        board=referee.FowBoard()
                        for f in frames[1:]:board.push(board.parse_uci(f['move']))
                        fatal=board.is_attacked_by(board.turn,board.king(not board.turn))
                    phase='beforeOwnTurn17' if ply//2+1<=16 else 'ownTurn17On'
                    for group in ('all',g['seat'],phase,'fatal' if fatal else 'survivedImmediateCapture'):
                        cell=strata.setdefault(group,[[],[]])
                        for arm,v in enumerate(pred):
                            q=(1-k.EPS)*v+k.EPS/65
                            cell[arm].append((int(b in np.argsort(-q[:64],kind='stable')[:4]),
                                              float(q[b]/q[:64].sum())))
        assert counts['steps']==result[split]['kingSteps'] and counts['replies']==result[split]['replies']
        groups={name:dict(steps=len(arms[0]),uniformTop4=sum(a[0] for a in arms[0]),
                          filteredTop4=sum(a[0] for a in arms[1]),
                          meanConditionalMass=[mean(a[1] for a in rows) for rows in arms])
                for name,arms in strata.items()}
        k.archive.write(k.OUT/(split+'-private-review.json'),dict(source=k.archive.digest(k.PLAN),
                        manifest=k.archive.digest(k.OUT/(split+'-sealed.json')),prefixChecks=verified,
                        counts=counts,descriptive=groups))


if __name__=='__main__':
    review()
