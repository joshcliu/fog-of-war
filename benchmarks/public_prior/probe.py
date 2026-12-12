"""Fresh private-prefix single-decision probes; no truth enters the actor."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x') as f:json.dump(value,f,indent=2,allow_nan=False);f.write('\n')


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True)
    ap.add_argument('--stage',choices=['fingerprint','contracts','private'],required=True)
    ap.add_argument('--arm',choices=['frozen','parent','candidate'],default='candidate')
    ap.add_argument('--mode',choices=['off','uniform','learned'],default='off')
    ap.add_argument('--index',type=int);ap.add_argument('--output',type=Path,required=True)
    a=ap.parse_args();plan=json.loads(a.plan.read_text());payload=ROOT/plan['payload']
    source=(payload/'correctness' if a.arm=='frozen' else ROOT/plan['build']/a.arm)
    sys.path[:0]=[str(source/'native'),str(source/'source/src'),str(payload),
                 str(payload/'runtime/site-packages'),str(ROOT)]
    import fow_rust.fow_rust as native
    save(a.output/'identity.json',dict(native=str(Path(native.__file__).resolve()),
        sha256=hashlib.sha256(Path(native.__file__).read_bytes()).hexdigest(),python=sys.version))
    from benchmarks.public_prior.contracts import fingerprint,run
    if a.stage!='private':
        result=fingerprint(plan['contractSeed']) if a.stage=='fingerprint' else run(plan['contractSeed'])
        save(a.output/'result.json',result);return
    from benchmarks.public_prior.inference import Prior,Exploration
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_catastrophe_shortcircuit.policy import Controller
    from benchmarks.continual_search.startup_admission import startup_slot
    import chess
    configure(payload/'runtime/stockfish',enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1',FOW_EQ_CF_REACH='1')
    import fow_bounded as bounded
    case=plan['cases'][a.index]
    private=json.loads((ROOT/plan['output']/(case['id']+'-private.json')).read_text())
    feature=private['features'];side=case['side']=='white';trace=[];wraps=[]
    prior=Prior(ROOT/plan['output']/f"current-{plan['models'][0]['seed']}.json")
    begin=time.perf_counter();probabilities=prior(feature);inference=time.perf_counter()-begin
    if a.mode=='uniform':probabilities={m:1/len(probabilities) for m in probabilities}
    c=None
    try:
        with startup_slot(ROOT/plan['output']/'startup-slots',2,a.output/'startup.jsonl',a.mode,300):
            c=Controller(side,case['seed'],catastrophe_shortcircuit=True)
        deadline=time.monotonic()+120;updates=[]
        for ply,view in enumerate(private['observations']):
            if str(ply-1) in private['ownMoves']:c.own=chess.Move.from_uci(private['ownMoves'][str(ply-1)])
            c.accept([view]);c.enum.advance(deadline)
            updates.append(dict(ply=ply,worlds=c.enum.size,finished=c.enum.native.finished()))
            if not c.enum.native.finished():
                save(a.output/'result.json',dict(available=False,reason='restore-deadline',updates=updates));return
        assert c.history.current==feature['view'] and c.own is None
        assert sorted(m.uci() for m in c.history.legal_moves())==feature['legal']
        if not c.enum.size:
            save(a.output/'result.json',dict(available=False,reason='empty-belief',updates=updates));return
        original=bounded.wrap_eq
        def wrapped(engine):
            result=original(engine)
            if a.mode!='off':
                result=Exploration(result,probabilities,side,plan['mixture'],trace)
            wraps.append(result);return result
        begin=time.monotonic()
        with patch.object(bounded,'wrap_eq',wrapped):
            move,row=c.play([],180.,2.,fixed_iterations=plan['iterations'])
        elapsed=time.monotonic()-begin
        assert move in c.history.legal_moves() and row['source']=='search'
        assert row['iterations']==plan['iterations'] and not row['searchInterrupted']
        assert not row['error'] and row['uci']['hardKills']==row['uci']['restarts']==0
        assert elapsed<=row['budgetSeconds']+.3
        sol=c.strategy._engine.last_solution
        fixed=dict(move=move.uci(),roots=row['roots'],policy={m.uci():p for m,p in sol.strategy_at_root.items()},
            value=sol.value_at_root,iterations=sol.iterations,treeNodes=row['treeNodes'],
            digest=row['digest'],rng=repr(c.strategy._engine.rng.getstate()))
        save(a.output/'result.json',dict(available=True,passed=True,mode=a.mode,fixed=fixed,row=row,
            inferenceSeconds=inference,decisionSeconds=elapsed,prior=probabilities,trace=trace,
            proposalCalls=sum(r['proposed'] for r in trace),updates=updates,
            diagnosticSearchClock=180.,privateRecordedClock=feature['clock'],
            rawSearchChangedOnlyByExploration=True,strengthEvidence=False))
    finally:
        if c is not None:c.close()


if __name__=='__main__':main()
