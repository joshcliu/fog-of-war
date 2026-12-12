"""Same-input native factorial and real-controller deadline diagnostics."""
import argparse
import ast
import json
import math
from pathlib import Path
import shutil
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import save,sha


def build(plan,out):
    from benchmarks.misty_tree_refinement.patch import patch as refine
    source=ROOT/plan['parentSource'];target=out/'source'
    shutil.copytree(source/'src',target/'src',ignore=shutil.ignore_patterns('__pycache__','*.pyc','*.egg-info'))
    original={str(p.relative_to(target)):sha(p) for p in target.rglob('*') if p.is_file()}
    refine(target)
    changed=[p for p,h in original.items() if sha(target/p)!=h]
    assert set(changed)=={'src/fow_bounded.py','src/fow_chess/cfr/gt_cfr.py'}
    for name in changed:ast.parse((target/name).read_text())
    return dict(passed=True,source=str(target.resolve()),changedFiles=changed,nativeRebuilt=False,
                hashes={str(p.resolve()):sha(p) for p in target.rglob('*') if p.is_file()},strengthEvidence=False)


def structural():
    from benchmarks.misty_deep_refinement import adapter
    class Delegated(Exception):pass
    calls=[]
    def execute(path,argv):calls.append((path,argv));raise Delegated
    flags=[*adapter.REQUIRED,'--seed','2010001']
    with patch.object(sys,'argv',[adapter.__file__,*flags]),patch.object(adapter.os,'execv',execute):
        try:adapter.main()
        except Delegated:pass
        else:raise AssertionError('Default off did not delegate')
    assert calls==[(sys.executable,[sys.executable,str(ROOT/'benchmarks/misty_idle_budget/adapter.py'),*flags])]
    with patch.object(sys,'argv',[adapter.__file__,'--deep-refinement',*flags]):
        try:adapter.main()
        except ValueError as e:assert str(e)=='Missing isolated source overlay'
        else:raise AssertionError('Missing source accepted')
    return dict(passed=True,defaultOffDelegation=True,requiresOverlay=True,strengthEvidence=False)


def decision(plan,arm,mode,seed,stockfish,source,out):
    if arm=='parent':
        from benchmarks.misty_resolve_throughout.configuration import configure
        configure(stockfish,enabled=True)
    else:
        from benchmarks.misty_deep_refinement.configuration import configure
        configure(stockfish,source,descendants=arm in ('descendant','both'),refinement=arm in ('refinement','both'))
    import chess
    import fow_bounded as runtime
    from benchmarks.misty_idle_budget.policy import Controller
    from benchmarks.misty_hidden_captor.integration import portable_read
    c=Controller(False,seed);engine=c.strategy._engine
    traces=[];checkpoints=[];original_proxy=runtime.EqProxy;original_checkpoint=runtime.checkpoint
    class ObservedProxy(original_proxy):
        def __init__(self,native):
            super().__init__(native);self.depths={};self.stats=dict(maxExpandedDepth=-1,maxSelectedDepth=-1,selectNone=0,expansions=0,maskCalls=0);traces.append(self)
        def __getattr__(self,name):
            attr=super().__getattr__(name)
            if name not in ('add_root_from_fen','expand_node','select_leaf','set_kluss_keep_from'):return attr
            def call(*args,**kwargs):
                value=attr(*args,**kwargs)
                if name=='add_root_from_fen':self.depths[value]=0
                elif name=='expand_node':
                    depth=self.depths[args[0]];self.stats['expansions']+=1
                    self.stats['maxExpandedDepth']=max(depth,self.stats['maxExpandedDepth'])
                    for child in value:self.depths[child[3]]=depth+1
                elif name=='select_leaf':
                    if value is None:self.stats['selectNone']+=1
                    else:self.stats['maxSelectedDepth']=max(self.stats['maxSelectedDepth'],self.depths[value])
                else:self.stats['maskCalls']+=1
                return value
            return call
    def checkpoint(sol):
        original_checkpoint(sol);turn=runtime.CURRENT
        frozen=bool(getattr(turn,'growth_frozen',False))
        checkpoints.append(dict(iterations=sol.iterations,nodes=sol.total_tree_nodes,frozen=frozen))
        if frozen:assert sol.total_tree_nodes==turn.growth_frozen_nodes
        if mode=='deadline' and sol.iterations==64:turn.search_deadline=time.monotonic()-1e-6
    try:
        fixture=json.loads((ROOT/plan['case']).read_text())
        for e in fixture['events'][:4]:
            if e['kind']=='own':c.own=chess.Move.from_uci(e['ownMove'])
            c.accept([e['observation']])
        c.enum.advance(time.monotonic()+3.)
        assert c.enum.size==302 and c.enum.native.finished() and not c.enum.native.stats()[4]
        before=dict(endpoint=len(c.enum.events),digest=c.enum.digest,rng=repr(engine.rng.getstate()),privateObservation=c.history.current)
        assert c.strategy._kluss_k==(None if arm in ('descendant','both') else 2)
        iterations=8 if mode=='parity' else 4096 if mode=='deadline' else 1024
        with patch.object(runtime,'EqProxy',ObservedProxy),patch.object(runtime,'checkpoint',checkpoint),patch.object(Path,'read_text',portable_read):
            move,row=c.play([],180.,2.,fixed_iterations=iterations)
        save(out/'decision.json',row)
        assert row['source'] in ('search','search_checkpoint') and c.decision is not None
        assert move in c.history.legal_moves() and row['decisionSeconds']<=row['budgetSeconds']+.1
        assert row['treeNodes']<=8192 and c.enum.snapshot.digest==before['digest']
        sol=engine.last_solution;policy={m.uci():p for m,p in sol.strategy_at_root.items()}
        assert policy and all(math.isfinite(p) and p>=0 for p in policy.values()) and abs(sum(policy.values())-1)<1e-6
        assert all(g['completed'] or g['input']==g['output'] for g in row['guards'])
        assert engine._stockfish.fallback_count==engine._stockfish.restart_count==0
        assert len(traces)==1
        if mode=='parity':assert row['iterations']==8 and row['kingGuard']['completed']
        if mode=='deadline':assert row['iterations']==64 and row['searchInterrupted'] and row['completedPolicyRetained']
        return dict(passed=True,arm=arm,mode=mode,before=before,seconds=row['decisionSeconds'],
            fingerprint=dict(move=move.uci(),roots=row['roots'],iterations=row['iterations'],treeNodes=row['treeNodes'],
                policy=policy,rng=repr(engine.rng.getstate()),risk=row['kingGuard']['counts'],values=row['kingGuard']['values']),
            observed=traces[0].stats,checkpoints=checkpoints,source=row['source'],error=row['error'],
            strengthEvidence=False,linuxValidated=False)
    finally:c.close()


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--mode',required=True)
    p.add_argument('--arm');p.add_argument('--seed',type=int);p.add_argument('--stockfish');p.add_argument('--source');p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();plan=json.loads(a.plan.read_text())
    if a.mode=='build':result=build(plan,a.output)
    elif a.mode=='structural':result=structural()
    else:result=decision(plan,a.arm,a.mode,a.seed,a.stockfish,a.source,a.output)
    save(a.output/'result.json',result)


if __name__=='__main__':main()
