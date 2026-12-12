"""Check only closed game receipts, reconstruct the private menus and group by matched starts."""
from collections import Counter,defaultdict
import gzip
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.paper_clock.study import save,sha
from benchmarks.v5_deadline_reserve.study import read
from benchmarks.v6_opening_plans.policy import PLANS

def run():
    root=ROOT/'results/sketch5-v6-opening-plans-2026-11-19-v1'
    plan=read(root/'protocol.json'); scores={};lane_by_group={}; proofs=[]
    for stage in ('safety','train','holdout'):
        groups=defaultdict(dict)
        totals=defaultdict(Counter)
        for path in sorted((root/stage).glob('*/game.json')):
            game=read(path);d=path.parent;arm=game['arm'];op=game['opponent'];seed=game['seed']
            rec=read(d/'receipt.json')
            assert rec['roles']==[op,arm] and rec['clock']==[180,2]
            lane=read(d/'worker/command.json')['cpuLane'];gkey=(stage,op,seed)
            assert lane_by_group.setdefault(gkey,lane)==lane
            for cmd,expected in zip(rec['commands'],(seed+1000000,seed)):
                assert int(cmd[cmd.index('--seed')+1])==expected
            cmd=rec['commands'][1]
            assert cmd[cmd.index('--brain')+1].endswith('/'+plan['reserveBrain'])
            assert cmd[cmd.index('--engine')+1].endswith('/'+plan['stockfish'])
            with gzip.open(d/'replay.json.gz','rt') as f:replay=json.load(f)
            audit_frames(replay,12 if stage=='safety' else 10000)
            failed=replay.get('failedSide')
            points={'1-0':0,'0-1':1,'1/2-1/2':.5}[replay['result']]
            assert failed==game['failedSide'] and points==game['points']
            frames=replay['frames']
            if arm in PLANS:
                assert 'FOGITOS_OPENING_PLAN='+arm in cmd
                with gzip.open(d/'black.jsonl.gz','rt') as f:trace=list(map(json.loads,f))
                b=referee.FowBoard();previous=None
                for i,frame in enumerate(frames[1:5],1):
                    if i%2==0 and i//2<=len(trace):
                        log=trace[i//2-1];native=b.parse_uci(log['openingNative']);target=PLANS[arm][i//2-1]
                        eligible=(log['decisionSource']=='search' and not b.is_capture(native) and
                                  (previous is None or previous==PLANS[arm][0]) and target in {m.uci() for m in referee.fow_moves(b)})
                        assert bool(log['openingApplied'])==eligible and log['openingTarget']==target
                        assert frame['move']==(target if eligible else native.uci())
                        previous=frame['move']
                    b.push_uci(frame['move'])
                assert not any('openingTarget' in r for r in trace[2:])
            else:
                assert not any('FOGITOS_OPENING_PLAN=' in x for x in cmd)
            assert arm not in groups[(op,seed)]
            groups[(op,seed)][arm]=points
            totals[arm].update(games=1,points=points,ownForfeits=int(failed=='black'),opponentForfeits=int(failed=='white'))
            proofs.append([str(path.relative_to(ROOT)),sha(path),sha(d/'replay.json.gz'),lane])
        expected=3 if stage!='holdout' else 2
        pairs=[g for g in groups.values() if len(g)==expected]
        completed=Counter()
        for g in pairs:completed.update(g)
        scores[stage]=dict(arms=totals,completedMatchedStarts=len(pairs),matchedPoints=completed)
    path=ROOT/'results/local-v6-opening-plans-2026-11-19-v1'/('audit-'+str(len(proofs))+'.json')
    report=dict(stages=scores,closedReplays=len(proofs),games=proofs,protocol=sha(root/'protocol.json'),audit=sha(Path(__file__)))
    if path.exists():assert read(path)==json.loads(json.dumps(report))
    else:save(path,report)
    print(json.dumps(scores))

if __name__=='__main__':
    with compute_slot('Verify submitted v6 opening-plan game receipts'):run()
