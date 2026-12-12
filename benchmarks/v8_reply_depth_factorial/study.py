"""Matched branch-selection and depth interventions at a single v7 decision."""
from collections import Counter
from contextlib import ExitStack, closing
import gzip
import json
from pathlib import Path
import random
from statistics import median
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v6_live_forks.controller import copy_worker
from benchmarks.v8_before_commit import study as base
from benchmarks.v8_matched_solver_order.study import read_finished
from benchmarks.v8_wide_deep_forks import lanes
from benchmarks.v8_reply_depth_factorial import build as builder

batch,forks,live,shared=base.batch,base.forks,base.live,base.shared
MODES=('ordinary','guided','deep','both')


def votes(game,seat,seed,repeat=False):
    order=list(MODES)
    random.Random(seed).shuffle(order)
    probes,elapsed,signatures={},{},[]
    for mode in order + (list(MODES) if repeat else []):
        child,receipt=copy_worker(seat.workers[0])
        with closing(child):
            start=time.monotonic()
            row=read_finished(child,f'LABREPLYDEPTH {mode} {seed}')
            seconds=time.monotonic()-start
        signatures.append(receipt['signature'])
        if mode in probes:
            assert probes[mode]==row, ('identical clone mismatch',mode)
        probes[mode]=row
        elapsed[mode]=seconds
        if row['complete']:
            assert row['menus']==128 and row['updates']==64 and row['cfrVisits']>0
            assert row['rootPaths']>0 and row['scoredChildren']>0
            assert row['selected'] in {m.uci() for m in live.referee.fow_moves(game.board)}
            assert row['guided']<=row['replyMenus'] and row['followups']<=row['ourResponseMenus']
        if mode in ('ordinary','guided'):assert row['followups']==0
        if mode in ('ordinary','deep'):assert row['guided']==0
    assert len(set(signatures))==1 and len({r['rootPaths'] for r in probes.values()})==1
    return dict(arms=probes,elapsed=elapsed,sourceSignature=signatures[0],order=order)


def continuations(game,seats,probes,seed,dest,fixed=False):
    moves=sorted({r['selected'] for r in probes.values()})
    random.Random(seed).shuffle(moves)
    clocks=game.clocks.copy()
    clocks[game.seat]+=2.
    tails={move:forks.continuation(game,seats,dict(postDecisionClocks=clocks),move,seed,
                                   dest,'move-'+move,fixed) for move in moves}
    first=tails[moves[0]]
    for t in tails.values():
        assert base.signature(t['snapshot'])==base.signature(first['snapshot'])
        assert t['postDecisionClocks']==first['postDecisionClocks'] and t['probes']==first['probes']
    shared.save(dest/'continuations.json',tails)
    return {mode:tails[r['selected']]['outcome'] for mode,r in probes.items()}


def seats_for(plan,spec,scope,rounds=0):
    from types import SimpleNamespace
    seats=[]
    for side, name in enumerate(('white','black')):
        folder=plan['output'] if side==spec['side'] else plan['baseLaboratory']
        args=SimpleNamespace(brain=str(ROOT/folder/'brain'),engine=str(ROOT/plan['stockfish']),
            seed=spec['seed']+1000000*side,role='candidate',rounds=rounds,laboratory=True,metrics=None)
        seat=live.Seat(live.CONTROL,args,name[0])
        scope.callback(seat.close)
        seats.append(seat)
    return seats


def prefix_move(game,seats,forced=None):
    if forced:assert seats[game.seat].gen.send('prefix '+forced) is None
    row,early=live.decide(game,seats)
    if early:return early
    if forced:assert row['move']==forced
    return live.commit(game,row)


def origin(plan,index,dest):
    spec=plan['origins'][index]
    side=spec['side']
    record=dict(index=index,block=spec['block'],side=side,turn=spec['turn'],enrolled=False)
    game=live.Game()
    with ExitStack() as scope:
        seats=seats_for(plan,spec,scope)
        outcome=None
        for ply in range(2*(spec['turn']-1)+side):
            outcome=live.end(game)
            if outcome:break
            forced=spec['opening'][ply] if ply<len(spec['opening']) else None
            outcome=prefix_move(game,seats,forced)
            if outcome:break
        outcome=outcome or live.end(game)
        live.log_game(dest,'prefix',game,outcome or dict(result='*',reason='common decision'))
        if outcome:return record | dict(reason='prefix ended',outcome=outcome)
        row,outcome=live.decide(game,seats)
        if outcome:return record | dict(reason='common decision forfeit',outcome=outcome)
        shared.save(dest/'decision.json',row)
        if row['decisionSource']!='search' or any(s.context is None for s in seats):
            return record | dict(reason='unavailable private search or snapshot')
        assert row['decision']==spec['turn'] and side==game.seat
        receipt=votes(game,seats[side],spec['seed']+41)
        shared.save(dest/'probes.json',receipt)
        probes=receipt['arms']
        if any(not r['complete'] for r in probes.values()):
            return record | dict(reason='insufficient common work',probes=probes)
        outcomes=continuations(game,seats,probes,spec['seed']+201,dest)
        return record | dict(enrolled=True,native=row['move'],probes=probes,elapsed=receipt['elapsed'],outcomes=outcomes)


def qualify(plan,dest):
    case=base.parent.example(plan)
    def replay(folder):
        with ExitStack() as scope:
            return forks.replay_private_prefix(plan,case,ROOT/folder/'brain',4,scope)[2]
    expected=replay(plan['frozenExperiment'])
    assert expected==replay(plan['baseLaboratory'])==replay(plan['output'])
    receipts={}
    for side,name in enumerate(('white','black')):
        with gzip.open(ROOT/plan['privateFixtures'][name],'rt') as f:frames=json.load(f)['frames']
        game=live.Game()
        folder=dest/name
        folder.mkdir()
        with ExitStack() as scope:
            seats=seats_for(plan,dict(side=side,seed=plan['qualificationSeed']),scope,rounds=4)
            for frame in frames[1:]:
                assert not prefix_move(game,seats,frame['move'])
            assert game.seat==side and not live.end(game)
            row,early=live.decide(game,seats)
            assert not early and row['decisionSource']=='search'
            r=votes(game,seats[side],plan['qualificationSeed']+side,repeat=True)
            assert all(v['complete'] and abs(sum(v['rootPolicy'])-1)<.001 for v in r['arms'].values())
            continuations(game,seats,r['arms'],plan['qualificationSeed']+42,folder,True)
            receipts[name]=r
    for mode,field in [('guided','guided'),('deep','followups'),('both','guided'),('both','followups')]:
        assert any(r['arms'][mode][field] for r in receipts.values()),(mode,field)
    return dict(privateParity=True,repeatable=True,receipts=receipts)


def summarize(rows,plan):
    assert len(rows)==len(plan['origins']) and {r['index'] for r in rows}==set(range(len(rows)))
    rows=sorted(rows,key=lambda r:r['index'])
    enrolled=[r for r in rows if r['enrolled']]
    total=len(rows)
    pts={r['index']:{m:base.points(r['outcomes'][m],r['side']) for m in MODES} for r in enrolled}
    out=ROOT/plan['output']
    manifest=json.loads((out/'build.json').read_bytes())
    if any(shared.sha(out/name)!=digest for name,digest in manifest.items()):
        raise RuntimeError('Study executable or sources changed after build')
    scores={}
    for mode in MODES:
        scores[mode]=dict(points=sum(p[mode] for p in pts.values()),games=len(enrolled),
            colors={name:sum(pts[r['index']][mode] for r in enrolled if r['side']==c) for c,name in enumerate(('white','black'))},
            medianWork={k:median(r['probes'][mode][k] for r in enrolled) if enrolled else None for k in
                ('menus','updates','replyMenus','ourResponseMenus','beyondResponse','maxDepth','rescues','scoredChildren','engineCalls','cfrVisits','valueVisits','guided','followups')},
            medianSeconds=median(r['elapsed'][mode] for r in enrolled) if enrolled else None)
    contrasts={}
    weights=dict(priority=[-.5,.5,-.5,.5],depth=[-.5,-.5,.5,.5],interaction=[1,-1,-1,1],
                 bothVsOrdinary=[-1,0,0,1])
    for key,ws in weights.items():
        block={}
        for r in rows:
            delta=sum(w*pts[r['index']][m] for w,m in zip(ws,MODES)) if r['enrolled'] else 0.
            b=block.setdefault(r['block'],{});assert r['side'] not in b;b[r['side']]=delta
        assert all(set(v)=={0,1} for v in block.values())
        strata=[[sum(v.values())/2 for i,v in block.items() if i%2==j] for j in (0,1)]
        rng=random.Random(plan['bootstrapSeed'])
        boot=sorted(sum(sum(rng.choices(s,k=len(s))) for s in strata)/len(block) for _ in range(20000))
        contrasts[key]=dict(gain=sum(sum(v.values()) for v in block.values())/total,
                            paired95=[boot[499],boot[19499]],paired97_5=[boot[249],boot[19749]])
    transitions={}
    for m in MODES[1:]:
        diffs=[pts[r['index']][m]-pts[r['index']]['ordinary'] for r in enrolled]
        transitions[m]=dict(moveChanges=sum(r['probes'][m]['selected']!=r['probes']['ordinary']['selected'] for r in enrolled),
                            improved=sum(d>0 for d in diffs),worsened=sum(d<0 for d in diffs),
                            savedLossToWin=sum(p[m]==1 and p['ordinary']==0 for p in pts.values()),
                            costWinToLoss=sum(p[m]==0 and p['ordinary']==1 for p in pts.values()))
    failures=[(r['index'],a,o['failedSide']) for r in rows for a,o in r.get('outcomes',{'prefix':r.get('outcome',{})}).items() if o.get('failedSide')]
    nominees=[]
    for effect,mode,metric in [('priority','guided','guided'),('depth','deep','followups')]:
        active=sum(r['probes'][mode][metric]>0 for r in enrolled)
        if (len(enrolled)>=72 and active>=.75*len(enrolled) and not failures
            and scores['ordinary']['medianWork']['rescues']<=12
            and contrasts[effect]['paired97_5'][0]>0):
            nominees.append(effect)
    return dict(scheduled=total,enrolled=len(enrolled),scores=scores,contrasts=contrasts,transitions=transitions,
        uniqueTerminalContinuations=sum(len({r['probes'][m]['selected'] for m in MODES}) for r in enrolled),
        exclusions=dict(Counter(r['reason'] for r in rows if not r['enrolled'])),forfeits=failures,
        eligibleForFreshReplication=nominees)


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    plan=forks.read(path)
    out=ROOT/plan['output']
    if len(sys.argv)==2:
        with (forks.compute_slot(plan['id']),patch.object(batch,'__file__',__file__),
              patch.object(batch.method,'build',builder.build),patch.object(batch,'summarize',summarize),
              patch.object(shared.bounded,'run_logged',lanes.run_logged)):
            batch.run(plan,path,out)
    else:
        base.parent.configure(plan)
        stage,index=sys.argv[2],int(sys.argv[3])
        dest=out/stage/str(index)
        shared.save(dest/'receipt.json',qualify(plan,dest) if stage=='qualification' else origin(plan,index,dest))
