"""Private-history streaming qualification, with charged checkpoint/replay work.

Actors receive observations, their own moves, and recorded clocks only. The
full control-set membership query and trajectory validation happen afterward.
No search policy or match strength is measured by this diagnostic.
"""
import argparse
import json
from pathlib import Path
import random
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.suffix_witness.probe_v3 import event,canon,audit_witness,save


def allowance(clock,increment):
    available=max(0.,clock-min(.25,.10*clock))
    return min(available,min(5.,.8*increment+max(0.,clock-10.)/50.))


def advance_until(engine,deadline,limit=None):
    work=0
    while time.monotonic()<deadline and not engine.finished() and (limit is None or engine.size()<limit):
        seconds=max(0.,min(.005,deadline-time.monotonic()))
        work+=engine.advance(seconds,4096)
    return work


def contracts(seed):
    import chess
    import fow_rust as native
    from referee import FowBoard,fow_moves,observation
    rng=random.Random(seed);cases=[];audited=0
    starts=[chess.STARTING_FEN,'r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1',
        '4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1',
        '4k3/P7/8/8/8/8/7p/4K3 w - - 0 1']
    for i in range(16):
        white=bool(i%2);board=FowBoard(starts[i//4]);initial=board.fen(en_passant='fen')
        observations=[observation(board,white)];events=[];expected={canon(initial)}
        streams=[native.StreamingWitness([initial],white,seed+i,4,4096) for _ in range(2)]
        queue=native.BoundedBelief([initial],white,262144,seed+i)
        fork=queue.fork_exact_witness(seed+i);before=queue.stats()
        assert queue.stats()==before and fork.stats()[3]==1
        for turn in range(4):
            moves=[m for m in fow_moves(board) if m.to_square!=board.king(not board.turn)]
            move=rng.choice(moves);own=board.turn==white;board.push(move)
            obs=observation(board,white)
            ev=event(observations[-1],obs,white,own,move.uci() if own else None)
            events.append(ev);observations.append(obs)
            following=set()
            for fen in expected:
                b=FowBoard(fen)
                for m in fow_moves(b):
                    if own and (m.from_square,m.to_square,m.promotion or 0)!=ev[1]:continue
                    nxt=b.copy();nxt.push(m)
                    if observation(nxt,white)==obs:following.add(canon(nxt.fen(en_passant='fen')))
            expected=following;assert len(expected)<4096
            for s in streams:
                s.append(*ev);assert s.size()==0 and s.endpoint()==turn+1
                state=s.stats();assert s.advance(0,4096)==0 and s.stats()==state
            queue.append(*ev)
            try:queue.fork_exact_witness(seed)
            except ValueError:pass
            else:raise AssertionError('incomplete checkpoint admitted')
            # The first stream finishes each event; the second appends while
            # one-step replay is still pending, then catches up at the end.
            advance_until(streams[0],time.monotonic()+10)
            assert streams[0].finished()
            streams[1].advance(1,1)
            advance_until(queue,time.monotonic()+10);assert queue.finished()
            got={w[0] for w in streams[0].witnesses()}
            assert got==expected==set(queue.get_by_index(list(range(queue.size()))))
            assert queue.audit_contains_placements(list(got)[:64])==[True]*min(64,len(got))
            for w in streams[0].witnesses():audit_witness(w,observations,events,white);audited+=1
        advance_until(streams[1],time.monotonic()+10);assert streams[1].finished()
        assert {w[0] for w in streams[1].witnesses()}==expected
        for w in streams[1].witnesses():audit_witness(w,observations,events,white);audited+=1
        stats=queue.stats();fork=queue.fork_exact_witness(seed+i)
        assert stats==queue.stats() and fork.stats()[3]==queue.size()
        cases.append(dict(case=i,worlds=len(expected),endpoint=4))
    empty=native.BoundedBelief([],True,262144,seed)
    try:empty.fork_exact_witness(seed)
    except ValueError:pass
    else:raise AssertionError('empty checkpoint admitted')
    q=native.BoundedBelief(starts[:2],True,1,seed)
    assert q.stats()[4]
    try:q.fork_exact_witness(seed)
    except ValueError:pass
    else:raise AssertionError('truncated checkpoint admitted')
    # Read-only membership queries distinguish placement, not EP/move counters.
    q=native.BoundedBelief([starts[0]],True,262144,seed)
    alt=starts[0].replace('0 1','7 9')
    assert q.audit_contains_placements([alt,starts[1]])==[True,False]
    # Invalid ledger extension must not mutate existing cursors or outputs.
    s=streams[0];state=(s.stats(),s.endpoint(),s.witnesses())
    bad=list(events[-1]);bad[3]=[]
    try:s.append(*bad)
    except ValueError:pass
    else:raise AssertionError('invalid masks admitted')
    assert (s.stats(),s.endpoint(),s.witnesses())==state
    return dict(passed=True,cases=cases,independentWitnessReplays=audited,
        appendDuringReplay=True,completedContinuation=True,checkpointQualification=True,
        defaultBoundedParity=True,atomicInvalidAppend=True)


class Arm:
    def __init__(self,feature,seed,candidate):
        import chess
        import fow_rust as native
        start=time.monotonic()
        self.white=feature['side']=='white';self.seed=seed;self.candidate=candidate
        self.queue=native.BoundedBelief([chess.STARTING_FEN],self.white,262144,seed)
        self.witness=None;self.checkpoint=None;self.ply=0;self.calls=0
        self.initialSeconds=time.monotonic()-start;self.decisions=0

    def decide(self,feature,ply):
        start=time.monotonic();initial=self.initialSeconds if self.decisions==0 else 0
        self.decisions+=1
        total=allowance(feature['clocks'][ply],feature['increment'])
        # Both arms reserve the same second for search and 150ms for output.
        budget=min(1.75,max(0.,total-1.-.15))
        deadline=start+max(0.,budget-initial)
        base_deadline=min(deadline,start+max(0.,min(1.,.30*total)-initial))
        append_started=time.monotonic()
        for p in range(self.ply+1,ply+1):
            ev=event(feature['observations'][p-1],feature['observations'][p],self.white,
                (p%2==1)==self.white,feature['ownMoves'].get(str(p)))
            self.queue.append(*ev)
            if self.witness is not None:self.witness.append(*ev)
        append_seconds=time.monotonic()-append_started;self.ply=ply
        base_work=advance_until(self.queue,base_deadline)
        checkpoint_seconds=0.;recovery_seconds=0.;extra_work=0;called=False
        if self.candidate:
            stats=self.queue.stats()
            if stats[3] and not stats[4] and self.queue.size()>0 and deadline-time.monotonic()>=.50:
                t=time.monotonic();self.witness=self.queue.fork_exact_witness(self.seed+100000)
                self.checkpoint=ply;checkpoint_seconds=time.monotonic()-t
            elif stats[4] and self.witness is not None and self.calls<8 and time.monotonic()<deadline:
                t=time.monotonic();extra_work=advance_until(self.witness,deadline,32)
                recovery_seconds=time.monotonic()-t;self.calls+=1;called=True
        else:extra_work=advance_until(self.queue,deadline)
        # Export used witnesses is decision work; independent replay/membership
        # audits below are explicitly outside this timer and cannot affect it.
        witnesses=self.witness.witnesses() if self.witness is not None and self.calls else []
        elapsed=time.monotonic()-start+initial
        assert elapsed<=budget+.05,(ply,elapsed,budget)
        assert self.queue.endpoint()==ply
        if self.witness is not None:assert self.witness.endpoint()==ply-self.checkpoint
        return dict(ply=ply,seconds=elapsed,updateBudget=budget,totalTurnAllowance=total,
            initializationSeconds=initial,appendSeconds=append_seconds,
            checkpointSeconds=checkpoint_seconds,checkpointPly=self.checkpoint,
            recoverySeconds=recovery_seconds,recoveryCall=called,recoveryCalls=self.calls,
            baseWork=base_work,extraWork=extra_work,currentWorlds=self.queue.size(),
            stats=self.queue.stats(),scheduler=self.queue.scheduling_stats(),
            witnessStats=self.witness.stats() if self.witness else None,witnesses=witnesses)


def run(plan,index,out):
    from referee import FowBoard,observation
    feature=json.loads((ROOT/plan['cases'][index]['private']).read_text());seed=plan['seeds'][index]
    actors={name:Arm(feature,seed,name=='candidate') for name in ('control','candidate')}
    rows=[];audited=0
    for ply in range(len(feature['observations'])):
        if (ply%2==0)!=(feature['side']=='white'):continue
        results={}
        for name in (('control','candidate') if (index+ply//2)%2==0 else ('candidate','control')):
            results[name]=actors[name].decide(feature,ply)
        c=results['candidate'];q=results['control'];witnesses=c['witnesses']
        observations=feature['observations'][c['checkpointPly']:ply+1] if witnesses else []
        events=[event(feature['observations'][p-1],feature['observations'][p],feature['side']=='white',
            (p%2==1)==(feature['side']=='white'),feature['ownMoves'].get(str(p)))
            for p in range((c['checkpointPly'] or 0)+1,ply+1)] if witnesses else []
        for w in witnesses:
            audit_witness(w,observations,events,feature['side']=='white');audited+=1
        fens=[w[0] for w in witnesses]
        present=actors['control'].queue.audit_contains_placements(fens)
        placements={FowBoard(f).board_fen() for f in fens}
        extra={FowBoard(f).board_fen() for f,found in zip(fens,present) if not found}
        assert all(observation(FowBoard(f),feature['side']=='white')==feature['observations'][ply] for f in fens)
        rows.append(dict(ply=ply,control=q,candidate=c,witnessPlacements=len(placements),
            extraPlacements=len(extra),candidateEmpty=c['currentWorlds']==0 and not witnesses,
            controlEmpty=q['currentWorlds']==0))
        save(out/f'ply-{ply:03d}.json',rows[-1])
    qualifying=[]
    for a,b in zip(rows,rows[1:]):
        if all(r['candidate']['recoveryCall'] and r['witnessPlacements']>=16 and r['extraPlacements']>=4 for r in (a,b)):
            qualifying.append([a['ply'],b['ply']])
    result=dict(passed=True,case=feature['id'],decisions=len(rows),privateOnly=True,
        recoveryCalls=actors['candidate'].calls,independentWitnessReplays=audited,
        consecutiveUsefulPairs=qualifying,
        newEmptyDecisions=[r['ply'] for r in rows if r['candidateEmpty'] and not r['controlEmpty']],
        controlEmpty=sum(r['controlEmpty'] for r in rows),candidateEmpty=sum(r['candidateEmpty'] for r in rows),
        maximumUpdateSeconds=max(r[arm]['seconds'] for r in rows for arm in ('control','candidate')),
        diagnosticOnly=True,strengthEvidence=False)
    save(out/'result.json',result)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--index',type=int);p.add_argument('--contracts',action='store_true');p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();plan=json.loads(a.plan.read_text())
    import fow_rust
    assert Path(fow_rust.__file__).resolve().is_relative_to(ROOT/plan['build']/'native')
    if a.contracts:
        from benchmarks.suffix_witness.probe_v3 import contracts as old_contracts
        regression=old_contracts(plan['contractSeed'])
        result=contracts(plan['contractSeed']);result['oldAPIRegression']=regression
        save(a.output/'result.json',result)
    else:run(plan,a.index,a.output)
