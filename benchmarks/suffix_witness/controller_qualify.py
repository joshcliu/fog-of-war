"""Explicit injection contracts plus complete private search turns.

Forced-empty cases exercise recovery mechanics, never count as strength or
natural recovery frequency. Ordinary on-policy matches start from scratch.
"""
import argparse
import json
import os
from pathlib import Path
import random
import sys
import time
from types import MethodType

ROOT=Path(__file__).resolve().parents[2]

def save(p,value):
    with Path(p).open('x') as f:json.dump(value,f,indent=2);f.write('\n')

def setup(plan,arm):
    payload=ROOT/plan['opponent']['root']
    native=payload/'correctness/native' if arm=='parent' else ROOT/plan['nativeBuild']/'native'
    sys.path[:0]=[str(native),str(payload/'correctness/source/src'),str(payload),
        str(payload/'runtime/site-packages'),str(ROOT),str(ROOT/'vendor/mit-starter')]
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(payload/'runtime/stockfish',enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1',FOW_EQ_CF_REACH='1')
    import fow_rust.fow_rust as loaded
    assert Path(loaded.__file__).resolve().is_relative_to(native.resolve())


def contracts(seed):
    import chess,fow_rust
    from referee import FowBoard,observation
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.suffix_witness.controller import RecoveryEnumerator
    enum=RecoveryEnumerator(True,seed);enum.rescue_end=time.monotonic()+5
    enum.advance(time.monotonic()+.1);assert enum.witness is not None
    initial=enum.snapshot;history=PrivateHistory(True);board=FowBoard();history.accept(observation(board,True))
    for uci in ('e2e4','a7a6'):
        move=chess.Move.from_uci(uci);own=board.turn;board.push(move)
        obs=history.accept(observation(board,True));enum.append(move if own else None,obs)
    try:enum.validate(initial)
    except ValueError:pass
    else:raise AssertionError('old snapshot survived observation')
    original=enum.native;empty=fow_rust.BoundedBelief([],True,262144,seed)
    for ev in enum.events:empty.append(*ev)
    enum.native=empty;enum.rescue_end=time.monotonic()+2;enum.advance(time.monotonic()+.1)
    assert enum.recovery_report['usingWitnesses'] and enum.size>0 and enum.native.size()==0
    snapshot=enum.snapshot;enum.validate(snapshot)
    roots=enum.sample_root_fens(n=32,rng=random.Random(seed));assert roots
    assert all(observation(FowBoard(fen),True)==history.current for fen in roots)
    # Restoring a nonempty ordinary queue must make the witness snapshot stale.
    enum.native=original;enum.advance(time.monotonic()+1)
    assert enum.native.size()>0 and not enum.recovery_report['usingWitnesses']
    try:enum.validate(snapshot)
    except ValueError:pass
    else:raise AssertionError('witness snapshot survived main-source switch')
    n=0
    for kind in ('history','calls','capacity'):
        e=RecoveryEnumerator(True,seed+n);n+=1
        e.rescue_end=time.monotonic()+2;e.advance(time.monotonic()+.1)
        class Bound:
            def endpoint(self):return 128 if kind=='history' else 0
            def append(self,*args):raise ValueError('witness continuation capacity')
        e.witness=Bound()
        if kind=='calls':e.calls=8
        h=PrivateHistory(True);b=FowBoard();h.accept(observation(b,True));m=chess.Move.from_uci('e2e4');b.push(m)
        e.append(m,h.accept(observation(b,True)))
        assert e.witness is None and e.native.endpoint()==1 and e.expired
    return dict(passed=True,forcedEmptyRecovery=True,staleSnapshotRejections=2,
        explicitResourceExpiryCases=3,mainSourcePriority=True,syntheticOnly=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--index',type=int)
    p.add_argument('--arm',choices=['parent','off','on-main','on-empty'],default='on-main')
    a=p.parse_args();plan=json.loads(a.plan.read_text());setup(plan,a.arm)
    if a.index is None:save(a.output/'result.json',contracts(plan['qualificationSeed']));return
    import chess,fow_rust
    from benchmarks.misty_catastrophe_shortcircuit.policy import Controller as Parent
    from benchmarks.suffix_witness.controller import Controller
    from benchmarks.continual_search.startup_admission import startup_slot
    from benchmarks.suffix_witness.probe_v3 import audit_witness,event
    case=plan['cases'][a.index];feature=json.loads((ROOT/case['private']).read_text())
    side=feature['side']=='white';target=8 if side else 9;checkpoint=target-2
    c=None
    try:
        with startup_slot(ROOT/plan['output']/'startup-slots',2,a.output/'startup.jsonl',a.arm,300):
            c=Parent(side,case['seed'],catastrophe_shortcircuit=True) if a.arm=='parent' else Controller(side,case['seed'],enabled=a.arm.startswith('on'))
        # Reconstruct a small complete private checkpoint off-clock solely for
        # this mechanical injection test; never use referee truth or sampled roots.
        for ply,text in enumerate(feature['observations'][:checkpoint+1]):
            if str(ply) in feature['ownMoves']:c.own=chess.Move.from_uci(feature['ownMoves'][str(ply)])
            c.accept([text]);c.enum.advance(time.monotonic()+10)
            assert c.enum.native.finished() and not c.enum.native.stats()[4]
        if a.arm.startswith('on'):
            c.enum.rescue_end=time.monotonic()+2;c.enum.advance(time.monotonic()+.1);c.enum.rescue_end=None
            assert c.enum.checkpoint_ply==checkpoint
        for ply in range(checkpoint+1,target+1):
            if str(ply) in feature['ownMoves']:c.own=chess.Move.from_uci(feature['ownMoves'][str(ply)])
            c.accept([feature['observations'][ply]])
        if a.arm=='on-empty':
            empty=fow_rust.BoundedBelief([],side,262144,case['seed'])
            for ev in c.enum.events:empty.append(*ev)
            c.enum.native=empty
        else:
            c.enum.advance(time.monotonic()+10);assert c.enum.native.finished()
        if a.arm!='on-empty':
            # Fixed-work parity isolates the controller change from optional
            # deadline-sensitive material guards. Safety games use real guards.
            def retain(engine,move,*args,**kwargs):return move
            c.strategy._engine._commit_material_check=MethodType(retain,c.strategy._engine)
            c.strategy._engine._catastrophe_prune=MethodType(retain,c.strategy._engine)
        move,row=c.play([],180.,2.,fixed_iterations=plan['qualificationIterations'])
        save(a.output/'turn.json',row)
        assert move in c.history.legal_moves() and row['decisionSeconds']<=row['budgetSeconds']+.15
        assert not row['error'] and row['uci']['hardKills']==row['uci']['restarts']==0
        assert row['source'] in ('search','book','search_checkpoint')
        assert all(g['completed'] or g['input']==g['output'] for g in row['guards'])
        if a.arm=='on-empty':
            info=row['streamingRecovery'];assert info['usingWitnesses'] and row['mainCurrentWorlds']==0 and row['currentWorlds']>0
            obs=feature['observations'][checkpoint:target+1]
            evs=[event(feature['observations'][ply-1],feature['observations'][ply],side,
                (ply%2==1)==side,feature['ownMoves'].get(str(ply))) for ply in range(checkpoint+1,target+1)]
            for w in info['witnesses']:audit_witness(w,obs,evs,side)
            assert set(row['roots'])<={w[0] for w in info['witnesses']}
        else:assert not row['guards']
        sol=c.strategy._engine.last_solution
        fixed=dict(move=move.uci(),roots=row['roots'],digest=row['digest'],iterations=row['iterations'],
            treeNodes=row['treeNodes'],policy={m.uci():p for m,p in sol.strategy_at_root.items()} if sol else None,
            rng=repr(c.strategy._engine.rng.getstate()))
        save(a.output/'result.json',dict(passed=True,arm=a.arm,fixed=fixed,row=row,
            forcedEmpty=a.arm=='on-empty',checkpointRestorationOffClock=True,
            diagnosticMaterialGuardsBypassed=a.arm!='on-empty',strengthEvidence=False))
    finally:
        if c is not None:c.close()

if __name__=='__main__':main()
