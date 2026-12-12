"""Replay authentic private transcripts and fork a changed focal move from a common snapshot."""
from contextlib import ExitStack, closing
from collections import Counter
import gzip
import json
import os
from pathlib import Path
import random
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_reply_depth_factorial import study as field
from benchmarks.v8_archived_reply_forks import build as builder

batch, forks, live, shared = field.batch, field.forks, field.live, field.shared
COLORS = ('white','black')


def replay(p, origin, folder, turn, scope, fixed=False, released=False):
    # Archive supplies only own observations/moves to each worker. Referee separately
    # replays the public game to validate the wire inputs, legal actions and clocks.
    with gzip.open(folder/'replay.json.gz','rt') as f:
        frames=json.load(f)['frames']
    spec=forks.read(folder/'spec.json')
    focal=origin['side']
    assert spec['arm']=='candidate' and spec['color']==COLORS[focal]
    g=live.Game()
    actors=[]
    args=[]
    prev=['-','-']
    seq=[0,0]
    for side,color in enumerate(COLORS):
        rc2=(side==0 and focal==0)
        base=p['rc2'] if rc2 else p['frozenExperiment']
        binary=ROOT/base/'brain' if released else ROOT/p['output']/('rc2' if rc2 else 'v7')/'brain'
        cfg=SimpleNamespace(brain=str(binary),engine=str(ROOT/p['stockfish']),seed=spec[color+'Seed'],
                            rounds=4 if fixed else 0,role='candidate',laboratory=True)
        flags={'FOGITOS_EXACT_BELIEF':'1','FOGITOS_PRICE_SIGHTING':'1'} if rc2 else {}
        assert not any(k in os.environ for k in ('FOGITOS_EXACT_BELIEF','FOGITOS_PRICE_SIGHTING'))
        workers=[]
        with patch.dict(os.environ,flags):
            for role in ('candidate','standby'):
                worker=forks.Worker(cfg,role,'wb'[side])
                scope.callback(worker.close)
                workers.append(worker)
        actors.append(workers)
        args.append(cfg)
    endpoint=2*(turn-1)+focal
    parity=[]
    for ply in range(endpoint+1):
        side=g.seat
        frame=frames[ply]
        for k in ('move','board','ply','white','black','clocks'):
            assert frame[k]==g.frames[-1][k],(ply,k)
        assert live.end(g) is None
        for i,color in enumerate(COLORS):g.pending[i].append(frame[color])
        views=g.pending[side]
        g.pending[side]=[]
        g.wire_input[side].extend([*views,str(g.clocks[side])])
        bank=g.clocks[side]
        seq[side]+=1
        forced=spec['opening'][ply] if ply<len(spec['opening']) else '-'
        deadline=time.monotonic()+(1800 if forced!='-' else bank-min(2.,bank*.25))
        wire=forks.wire(seq[side],prev[side],forced,bank,deadline,views)
        for worker in actors[side]:worker.send(wire)
        primary,standby=[worker.read(deadline+15) for worker in actors[side]]
        assert primary and standby and primary['seq']==standby['seq']==seq[side]
        legal={m.uci() for m in live.referee.fow_moves(g.board)}
        archived=frames[ply+1]['move']
        assert archived in legal and standby['choice'] in legal
        assert primary['choice']=='-' or primary['choice'] in legal
        parity.append([primary.get(k) for k in ('choice','positions','rootWorlds','iterations','strategy')])
        if forced!='-':assert archived==forced==primary['choice']
        after=frames[ply+1]['clocks']
        assert abs(after[1-side]-g.clocks[1-side])<.00001 and 0<=after[side]-2<=bank+.00001
        g.clocks[side]=after[side]-2
        prev[side]=archived if forced=='-' else '-'
        if ply<endpoint:assert live.commit(g,{'move':archived}) is None
    seats=[live.Seat(live.CONTROL,args[i],'wb'[i],actors[i],(seq[i],prev[i])) for i in range(2)]
    for seat in seats:scope.callback(seat.close)
    return g,seats,archived,primary,after,parity


def probe(seat,move,seed):
    child,src=field.copy_worker(seat.workers[0])
    with closing(child):
        receipt=field.read_finished(child,f'LABARCHIVE {move} {seed}')
    return receipt,src['signature']


def tails(g,seats,clocks,moves,seed,dest,fixed):
    order=list(moves.items())
    random.Random(seed).shuffle(order)
    paths={}
    for label,move in order:
        paths[label]=forks.continuation(g,seats,{'postDecisionClocks':clocks},move,seed,dest,label,fixed)
    a,b=paths.values()
    assert field.base.signature(a['snapshot'])==field.base.signature(b['snapshot'])
    assert a['probes']==b['probes'] and a['postDecisionClocks']==b['postDecisionClocks']==clocks
    if fixed:
        assert a['moves']==b['moves'] and a['outcome']==b['outcome'] and not a['outcome'].get('failedSide')
    shared.save(dest/'continuations.json',paths)
    return {k:v['outcome'] for k,v in paths.items()}


def qualify(p,dest):
    rows=[]
    for side in (0,1):
        o=next(o for o in p['origins'] if o['side']==side and o['prescribed'] and o['turn'])
        folder=ROOT/o['folder']
        with ExitStack() as scope:
            expected=replay(p,o,folder,4,scope,fixed=True,released=True)[-1]
        with ExitStack() as scope:
            g,seats,move,answer,clocks,parity=replay(p,o,folder,4,scope,fixed=True)
            assert expected==parity and answer['rootWorlds']>0
            a=probe(seats[side],move,p['qualificationSeed']+side)
            assert a==probe(seats[side],move,p['qualificationSeed']+side)
            case_dir=dest/COLORS[side]
            case_dir.mkdir()
            tails(g,seats,clocks,{'original':move,'repeat':move},p['qualificationSeed']+16,case_dir,True)
            rows.append(dict(color=COLORS[side],probe=a[0],matched=True))
    return {'fixedWorkParity':rows}


def origin(p,index,dest):
    o=p['origins'][index]
    record=dict(index=index,**o)
    if not o['turn']:return record | dict(reason='no eligible archived turn')
    with ExitStack() as scope:
        g,seats,move,answer,clocks,_=replay(p,o,ROOT/o['folder'],o['turn'],scope)
        assert move==o['move']
        record.update(replayed=answer['choice'],clocks=clocks)
        if answer['choice']!=move or not answer.get('rootWorlds'):
            return record | dict(reason='ordinary reconstruction disagreed or unavailable')
        receipt,signature=probe(seats[o['side']],move,o['futureSeed']+80)
        record.update(probe=receipt,signature=signature)
        if receipt['selected']==move:return record | dict(reason='no qualifying switch')
        assert receipt['disagreement'] and receipt['selected']==receipt['alternative']
        outcomes=tails(g,seats,clocks,dict(original=move,alternative=receipt['selected']),o['futureSeed'],dest,False)
        return record | dict(reason='forked',outcomes=outcomes)


def summarize(rows,p):
    assert sorted(r['index'] for r in rows)==list(range(len(p['origins'])))
    for filename,digest in forks.read(ROOT/p['output']/'build.json').items():
        assert shared.sha(ROOT/p['output']/filename)==digest
    result={}
    for side,color in enumerate(COLORS):
        data=[r for r in rows if r['side']==side]
        count=Counter(); transitions=Counter(); errors=[]; totals=Counter()
        strata=[[],[]]
        for r in data:
            count[r['reason']]+=1
            diff=0.
            if 'outcomes' in r:
                pts={}
                for arm,o in r['outcomes'].items():
                    if o.get('failedSide'):errors.append([r['index'],arm,o])
                    pts[arm]=field.base.points(o,side)
                    totals[arm]+=pts[arm]
                diff=pts['alternative']-pts['original']
                transitions[f"{pts['original']:g} to {pts['alternative']:g}"]+=1
            strata[int(r['prescribed'])].append(diff)
        rng=random.Random(p['bootstrapSeed']+side)
        boot=sorted(sum(sum(rng.choices(s,k=len(s))) for s in strata)/len(data) for _ in range(20000))
        result[color]=dict(scheduled=len(data),reasons=count,changedPoints=totals,transitions=transitions,
                           disputed=sum(r.get('probe',{}).get('disagreement',False) for r in data),
                           gainPerScheduledGame=sum(map(sum,strata))/len(data),paired95=[boot[499],boot[19499]],
                           forfeits=errors)
    result['qualifiesForBlackReplication']=(result['black']['reasons'].get('forked',0)>=24 and
        result['black']['paired95'][0]>0 and not any(result[c]['forfeits'] for c in COLORS))
    return result


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    p=forks.read(path)
    out=ROOT/p['output']
    if len(sys.argv)==2:
        with (forks.compute_slot(p['id']),patch.object(batch,'__file__',__file__),
              patch.object(batch.method,'build',builder.build),patch.object(batch,'summarize',summarize),
              patch.object(shared.bounded,'run_logged',field.lanes.run_logged)):
            batch.run(p,path,out)
    else:
        field.base.parent.configure(p)
        stage,index=sys.argv[2],int(sys.argv[3])
        dest=out/stage/str(index)
        row=qualify(p,dest) if stage=='qualification' else origin(p,index,dest)
        shared.save(dest/'receipt.json',row)
