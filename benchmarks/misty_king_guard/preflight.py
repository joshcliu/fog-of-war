"""Candidate integration checks. Private fixtures are not strength outcomes."""
import argparse
import json
from pathlib import Path
import random
import runpy
import sys
import time
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path);p.add_argument('--manifest',type=Path);p.add_argument('--output',type=Path)
    a=p.parse_args();plan=json.loads(a.plan.read_text());manifest=json.loads(a.manifest.read_text())
    a.output.mkdir(parents=True,exist_ok=False)
    from benchmarks.misty_king_guard.adapter import configure
    configure(manifest['stockfish'])
    import chess,fow_bounded as runtime
    from types import SimpleNamespace
    checks=[];tables=[]
    def save(name,data):(a.output/name).write_text(json.dumps(data,indent=2)+'\n')
    class Delegated(Exception):pass
    argv=['adapter.py','--bounded','--seed','1230101','--stockfish',manifest['stockfish'],'--metrics','unused']
    with patch.object(sys,'argv',argv),patch('os.execv',side_effect=Delegated) as delegated:
        try:runpy.run_path(str(ROOT/'benchmarks/misty_king_guard/adapter.py'),run_name='__main__')
        except Delegated:pass
        else:raise AssertionError('default enabled king guard')
        assert delegated.call_args.args[1]==[sys.executable,str(ROOT/'benchmarks/misty_uci/adapter.py'),*argv[1:]]
    checks.append('default-off delegation to frozen V5 adapter')
    runtime.ENABLE_KING_GUARD=True
    class Support:
        def __init__(self,fens):self.fens=fens;self.size=len(fens);self.snapshot=object()
        def validate(self,snapshot):assert snapshot is self.snapshot
        def sample_root_fens(self,*,n,rng):return rng.sample(self.fens,min(n,self.size))
    for file in plan['privateCases']:
        d=json.loads((ROOT/file).read_text());moves=tuple(chess.Move.from_uci(x) for x in d['legalMoves'])
        engine=SimpleNamespace(enumerator=Support(d['selectedFens']),perspective=d['side'],rng=random.Random(1230101))
        rng_before=engine.rng.getstate();values={move:0. for move in moves};chosen=chess.Move.from_uci(d['chosen'])
        with runtime.Turn(time.monotonic()+1,time.monotonic()+.9,d['ply'],file,phase='commit') as turn:
            turn.legal_moves=moves;runtime.prepare_king_guard(engine,values);assert turn.king_guard['completed']
            actual=runtime.finish_king_guard(chosen);guard=turn.king_guard
            expected={key:[r['used'],r['dangerous']] for key,r in d['risk'].items()}
            assert guard['counts']==expected and engine.rng.getstate()==rng_before
            n=len(d['selectedFens']);zero=sorted(key for key,value in expected.items() if value==[n,0])
            should_change=expected[chosen.uci()][0]==n and expected[chosen.uci()][1]>0 and bool(zero)
            assert guard['changed']==should_change
            assert actual.uci()==(zero[0] if should_change else chosen.uci())
            if should_change:
                # Outside the existing value band, the original move is retained.
                guard['values']={key:(-.201 if key in zero else 0.) for key in guard['values']}
                guard['changed']=False
                assert runtime.finish_king_guard(chosen)==chosen
                guard['values']={key:0. for key in guard['values']}
            guard['digest']='corrupted'
            try:runtime.finish_king_guard(chosen)
            except ValueError:pass
            else:raise AssertionError('stale table accepted')
        tables.append(dict(case=file,changedWithEqualValues=should_change,output=actual.uci(),worlds=n))
        with runtime.Turn(time.monotonic()+1,time.monotonic()+.9,d['ply'],file,phase='commit') as turn:
            turn.legal_moves=moves
            with patch('fow_rust.king_risk_counts',return_value=None):runtime.prepare_king_guard(engine,values)
            assert not turn.king_guard['completed'] and runtime.finish_king_guard(chosen)==chosen
        with runtime.Turn(time.monotonic()+.001,time.monotonic(),d['ply'],file,phase='commit') as turn:
            turn.legal_moves=moves
            with patch('fow_rust.king_risk_counts',side_effect=AssertionError('called without reserve')):
                runtime.prepare_king_guard(engine,values)
            assert runtime.finish_king_guard(chosen)==chosen
    assert sum(row['changedWithEqualValues'] for row in tables)>=2
    checks.extend(['all private counts match oracle; independent RNG','zero-risk and value-band rule',
        'stale digest rejected','incomplete scan and insufficient reserve retain input move'])
    save('policy-fixtures.json',tables);save('checks.json',checks)
    from benchmarks.misty_uci.decision_probe import run
    rows=run(plan,'benchmarks.misty_king_guard',manifest['stockfish'],a.output/'private-decisions.json')
    baseline=json.loads((ROOT/plan['baselineDecisions']).read_text())
    assert len(rows)==len(baseline)==len(plan['guardCases'])*len(plan['guardClocks'])
    overs=[row['ply'] for row in rows if row['decisionSeconds']>row['budgetSeconds']+.1]
    emergencies=sum(row['source']=='emergency' for row in rows)
    before=sum(row['source']=='emergency' for row in baseline)
    completed=sum(bool(row.get('kingGuard')) and row['kingGuard']['completed'] for row in rows)
    # Every applied override must be fully supported, zero-risk and value-comparable.
    for row in rows:
        guard=row.get('kingGuard') or {}
        if guard.get('changed'):
            assert guard['completed'] and guard['counts'][guard['output']]==[guard['worlds'],0]
            assert max(guard['values'].values())-guard['values'][guard['output']]<=.2
        assert row['virtualBytes']<6*1024**3
    passed=not overs and emergencies<=before and completed>=plan['minimumCompletedGuardDecisions']
    save('gate.json',dict(passed=passed,completedGuards=completed,decisions=len(rows),emergencies=emergencies,
        baselineEmergencies=before,overruns=overs,fixtureChanges=sum(row['changedWithEqualValues'] for row in tables),
        strengthEvidence=False))


if __name__=='__main__':main()
