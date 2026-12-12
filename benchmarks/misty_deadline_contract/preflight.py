"""Snapshot publication, stale/illegal rejection, startup budget and real prefixes."""
import argparse
import json
from pathlib import Path
import random
import runpy
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--manifest',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    plan=json.loads(args.plan.read_text());manifest=json.loads(args.manifest.read_text())
    out=args.output;out.mkdir(parents=True,exist_ok=False)
    from benchmarks.misty_deadline_contract.adapter import configure, Snapshot
    configure(manifest['stockfish'])
    import chess,fow_bounded as runtime
    from referee import Bot, INITIALIZATION_SECONDS
    checks=[]
    class Delegated(Exception):pass
    argv=['adapter.py','--bounded','--king-guard','--seed',str(plan['diagnosticSeed']),
          '--stockfish',manifest['stockfish'],'--metrics','unused']
    with patch.object(sys,'argv',argv),patch('os.execv',side_effect=Delegated) as delegated:
        try:runpy.run_path(str(ROOT/'benchmarks/misty_deadline_contract/adapter.py'),run_name='__main__')
        except Delegated:pass
        else:raise AssertionError('default-off did not delegate')
        assert delegated.call_args.args[1]==[sys.executable,str(ROOT/'benchmarks/misty_king_guard/adapter.py'),*argv[1:]]
    checks.append('default-off delegates exactly to frozen V6')
    runtime.ENABLE_DEADLINE_CONTRACT=True
    runtime.ENABLE_KING_GUARD=True
    first=chess.Move.from_uci('e2e4');second=chess.Move.from_uci('d2d4')
    class Enum:
        def __init__(self):self.snapshot=Snapshot(4,'private',7,2,'exact')
        def validate(self,snapshot):
            if snapshot!=self.snapshot:raise ValueError('stale snapshot')
    enum=Enum();engine=SimpleNamespace(rng=random.Random(plan['diagnosticSeed']))
    def context():
        turn=runtime.Turn(time.monotonic()+1,time.monotonic()+.9,4,'private',phase='commit')
        turn.enumerator=enum;turn.legal_moves=(first,second);turn.perspective=True;turn.private_king=chess.E1
        return turn
    @runtime.bounded_guard
    def complete(engine,move):engine.rng.random();return second
    @runtime.bounded_guard
    def late(engine,move):
        engine.rng.random()
        runtime.CURRENT.deadline=time.monotonic()-.001
        return first
    with context() as turn:
        assert runtime.retained_move() is None
        runtime.remember_move(first,'extracted')
        assert complete(engine,first)==second
        rng=engine.rng.getstate()
        assert late(engine,second)==second
        assert engine.rng.getstate()==rng
        assert runtime.retained_move()==second
        assert [g['completed'] for g in turn.guards]==[True,False]
        runtime.remember_move(chess.Move.from_uci('b1b3'),'illegal')
        assert runtime.retained_move()==second
        enum.snapshot=Snapshot(4,'different-history',8,2,'exact')
        try:runtime.retained_move()
        except ValueError:pass
        else:raise AssertionError('stale completed move accepted')
    enum=Enum()
    with context() as turn:
        turn.legal_moves=(chess.Move.from_uci('e1g1'),)
        runtime.remember_move(chess.Move.from_uci('e1h1'),'castle')
        assert runtime.retained_move()==chess.Move.from_uci('e1g1')
    with context() as turn:
        runtime.ENABLE_DEADLINE_CONTRACT=False
        runtime.remember_move(first,'disabled')
        assert runtime.retained_move() is None
        runtime.ENABLE_DEADLINE_CONTRACT=True
    checks.extend(['late partial guard rolls back result and RNG; completed legal action survives',
                   'illegal/stale action rejected; castling normalized; no action fabricated; disabled path inert'])
    # A delayed but valid UCI startup should use initialization time, not game time.
    from fow_chess.cfr.leaf_eval_stockfish import _FaithfulUCIClient
    fake=out/'delayed-uci'
    fake.write_text('#!'+sys.executable+'\n'+'''import sys,time
for line in sys.stdin:
 c=line.strip()
 if c=='uci':time.sleep(4.2);print('uciok',flush=True)
 elif c=='isready':print('readyok',flush=True)
 elif c=='quit':break
''');fake.chmod(0o700)
    runtime.ENABLE_DEADLINE_CONTRACT=False
    try:_FaithfulUCIClient(str(fake),1,1)
    except runtime.BudgetExpired:pass
    else:raise AssertionError('old4s startup unexpectedly passed delayed fixture')
    runtime.ENABLE_DEADLINE_CONTRACT=True
    runtime.INITIALIZATION_END=time.monotonic()+13.
    start=time.monotonic();client=_FaithfulUCIClient(str(fake),1,1)
    try:assert time.monotonic()-start<14.
    finally:client.close();runtime.INITIALIZATION_END=None
    # In-game deadlines take precedence, even if an initialization ceiling exists.
    runtime.INITIALIZATION_END=time.monotonic()+13.
    with runtime.Turn(time.monotonic()+.15,time.monotonic()+.1,0,'in-game'):
        start=time.monotonic()
        try:_FaithfulUCIClient(str(fake),1,1)
        except runtime.BudgetExpired:pass
        else:raise AssertionError('in-game restart ignored active turn deadline')
        assert time.monotonic()-start<.3
    runtime.INITIALIZATION_END=None
    checks.append('delayed valid startup fits official initialization; in-game deadlines unchanged')
    (out/'checks.json').write_text(json.dumps(checks,indent=2)+'\n')
    startups=[]
    for i in range(plan['startupTrials']):
        command=[manifest['python'],str(ROOT/'benchmarks/misty_deadline_contract/adapter.py'),
            '--bounded','--king-guard','--deadline-contract','--seed',str(plan['diagnosticSeed']+100+i),
            '--stockfish',manifest['stockfish'],'--metrics',str(out/f'startup-{i}.jsonl')]
        start=time.monotonic();bot=Bot(command,i%2==0,180,2)
        try:startups.append(time.monotonic()-start)
        finally:bot.close()
        (out/'startup-times.json').write_text(json.dumps(startups)+'\n')
    assert len(startups)==32 and max(startups)<INITIALIZATION_SECONDS
    checks.append('32 real protocol startups under unchanged15s initialization gate')
    cmd=[manifest['python'],str(ROOT/'benchmarks/misty_deadline_contract/fault_probe.py'),
         '--plan',str(args.plan),'--package','benchmarks.misty_deadline_contract',
         '--stockfish',manifest['stockfish'],'--output',str(out/'fault-decisions.json')]
    result=subprocess.run(cmd,capture_output=True,text=True,timeout=120)
    (out/'fault.stderr').write_text(result.stderr)
    assert result.returncode==0,result.stderr[-2000:]
    rows=json.loads((out/'fault-decisions.json').read_text())
    baseline=json.loads((ROOT/plan['baselineFaults']).read_text())
    assert len(rows)==len(baseline)==4
    assert all(r['source']=='emergency' for r in baseline)
    assert all(r['source']=='search_checkpoint' and r['retainedCommitUsed'] for r in rows)
    assert all(r['move']==r['injectedFault']['move'] for r in rows)
    assert [(r['case'],r['injectedFault']['stage']) for r in rows]==[(r['case'],r['injectedFault']['stage']) for r in baseline]
    checks.append('four full private decisions retain completed action under controlled late commit')
    from benchmarks.misty_uci.decision_probe import run
    ordinary=run(plan,'benchmarks.misty_deadline_contract',manifest['stockfish'],out/'ordinary-decisions.json')
    baseline_ordinary=json.loads((ROOT/plan['baselineDecisions']).read_text())
    assert len(ordinary)==len(baseline_ordinary)==8
    overs=[r['ply'] for r in ordinary if r['decisionSeconds']>r['budgetSeconds']+.1]
    emergencies=sum(r['source']=='emergency' for r in ordinary)
    before=sum(r['source']=='emergency' for r in baseline_ordinary)
    assert all(r['virtualBytes']<6*1024**3 for r in rows+ordinary)
    gate=dict(passed=not overs and emergencies<=before,checks=checks,startups=len(startups),
              forcedRetained=4,baselineForcedEmergencies=4,ordinaryDecisions=8,
              ordinaryEmergencies=emergencies,baselineOrdinaryEmergencies=before,overshoots=overs,strengthEvidence=False)
    (out/'gate.json').write_text(json.dumps(gate,indent=2)+'\n')


if __name__=='__main__':main()
