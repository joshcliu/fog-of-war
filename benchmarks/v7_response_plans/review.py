"""After selection, check the sampled histories against the referee and paired tails."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import statistics
import sys

from benchmarks.greek_gift_model.expert_choice_study import audit_frames
from benchmarks.v7_alias_attack.local_check import ROOT, referee, write
from benchmarks.v7_shadow_reply.forecast import reconstruct, draw
from benchmarks.v7_response_plans.study import history, summarize


def audit(p):
    dest=ROOT/p['output']
    result=json.loads((dest/'result.json').read_bytes())
    assert result['summary']==summarize(result['cases'],p['seed']+17)
    coverage=[]
    for i,row in enumerate(result['cases']):
        with gzip.open(ROOT/row['source'],'rt') as f:
            data=json.load(f)['frames']
        ply=row['ply']
        if len(data)<=ply+1:
            continue
        seat=row['seat']
        rival='white' if seat=='black' else 'black'
        own,_=history(data,seat,ply)
        seed=row['modelSeed']+520000
        paths=reconstruct(seat,own.views,own.actions,p['particles'],seed)
        panel=draw(paths,p['panel'],random.Random(seed+1))
        board=referee.FowBoard()
        for f in data[1:ply+1]:
            board.push(board.parse_uci(f['move']))
        truth=referee.position_key(board)
        views=tuple(f[rival] for f in data[:ply+1])
        actions=tuple(f['move'] if j>0 and (j-1)%2==int(rival=='black') else None
                      for j,f in enumerate(data[:ply+1]))
        def covered(ps):
            same=[q for q in ps if referee.position_key(q.board)==truth]
            return dict(board=bool(same),completeHistory=any(q.views==views and q.own==actions for q in same))
        selection=row['selection']
        folder=dest/str(i)
        assert json.loads((folder/'selection.json').read_bytes())==selection
        scores={}
        for m,r in row['outcomes'].items():
            with gzip.open(folder/(m+'.json.gz'),'rt') as f:
                game=json.load(f)
            assert game['outcome']['result']==r and game['outcome']['failedSide'] is None
            assert game['frames'][:ply+1]==data[:ply+1] and game['frames'][ply+1]['move']==m
            assert game['frames'][ply+1]['clocks']==data[ply+1]['clocks']
            audit_frames(dict(frames=game['frames'],**game['outcome']),800)
            scores[m]=.5 if r=='1/2-1/2' else int((r=='1-0')==(seat=='white'))
        swing=scores[selection['target']]-scores[selection['solver']] if scores else 0.
        coverage.append(dict(origin=i,seat=seat,pool=covered(paths),panel=covered(panel),
                             complete=selection['reason']=='complete',targetMinusSolver=swing))
    usable=[r for r in coverage if r['complete']]
    switches=[r for r in result['cases'] if r['selection']['target']!=r['selection']['solver']]
    def stats(rows):
        return dict(origins=len(rows),poolTruth=sum(r['pool']['board'] for r in rows),
                    panelTruth=sum(r['panel']['board'] for r in rows),
                    panelFullRivalHistory=sum(r['panel']['completeHistory'] for r in rows))
    return dict(verifiedTails=sum(len(r['outcomes']) for r in result['cases']),
                scheduled=stats(coverage),usable=stats(usable),disagreements=len(switches),
                swings=Counter(str(r['targetMinusSolver']) for r in coverage),
                medianSelectionSeconds=statistics.median(r['selection']['seconds'] for r in result['cases']
                                                        if 'seconds' in r['selection']),origins=coverage)


if __name__=='__main__':
    plan=json.loads(Path(sys.argv[1]).read_bytes())
    write(ROOT/plan['output']/'postgame-review.json',audit(plan))
