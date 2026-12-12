"""Registered server-only regressions and private-history mechanism diagnostic."""
import argparse
import copy
import json
import os
from pathlib import Path
import runpy
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_variants.recovery import ProcessWorker, WorkerTimeout, RecoveryController, turn_allowance
from benchmarks.misty_variants.recovery_worker import configure, Worker


def save(path, data):
    path.write_text(json.dumps(data, indent=2)+'\n')


def chunks(events, side):
    pending=[]
    for ply, event in enumerate(events):
        pending.append(event)
        if (ply % 2 == 0) == side:
            yield pending
            pending=[]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--stockfish',required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args(); plan=json.loads(a.plan.read_text()); out=a.output
    out.mkdir(parents=True,exist_ok=False)
    configure(a.stockfish)
    checks=[]
    def record(name, **details):
        checks.append(dict(name=name,passed=True,**details));save(out/'checks.json',checks)
    # The disabled executable must delegate to the exact original adapter/argv.
    class Delegated(Exception): pass
    argv=['recovery.py','--seed','1011101','--stockfish',a.stockfish,'--metrics','unused.jsonl']
    with patch.object(sys,'argv',argv), patch('os.execv',side_effect=Delegated) as call:
        try: runpy.run_path(str(ROOT/'benchmarks/misty_variants/recovery.py'),run_name='__main__')
        except Delegated: pass
        else: raise AssertionError('Default path did not delegate')
        assert call.call_args.args[1] == [sys.executable,str(ROOT/'benchmarks/misty_bridge/adapter.py'),*argv[1:]]
    record('default-off exact adapter delegation')
    assert turn_allowance(180,2)==5 and turn_allowance(.1,2)==0
    assert 0<=turn_allowance(.5,2)<=.35
    record('low-clock allowance and five-second cap')
    # Cancellation must retain a completed progress message and reap the worker.
    fake = ('import json,sys,time,subprocess; print(json.dumps({"ready":True}),flush=True); '
            'sys.stdin.readline(); c=subprocess.Popen([sys.executable,"-c","import time;time.sleep(10)"]); '
            'print(json.dumps({"progress":True,"provisionalMove":"e2e4","childPid":c.pid}),flush=True); time.sleep(10)')
    with (out/'worker-regression.log').open('x') as log:
        w=ProcessWorker([sys.executable,'-c',fake],log,time.monotonic()+5)
        progress=[];t=time.monotonic()
        try:w.rpc(dict(op='hang'),t+.15,progress.append)
        except WorkerTimeout:pass
        else:raise AssertionError('Unbounded worker was not stopped')
        assert time.monotonic()-t<.5 and w.closed and w.process.poll() is not None
        assert progress[0]['provisionalMove']=='e2e4'
        child=Path('/proc')/str(progress[0]['childPid'])/'stat'
        if child.exists():
            assert child.read_text().split(') ',1)[1].split()[0]=='Z', 'Child still executing'
    record('process cancellation and completed-policy retention')
    # Fixed-work parity, exact endpoint restoration and stale/tampered rejection.
    case=json.loads((ROOT/plan['regressionCase']).read_text()); events=case['events']
    side=case['perspective']=='white'
    direct=Worker('main',side,1011101); restored=Worker('main',side,1011101)
    try:
        direct.advance(events); snap=direct.snapshot()
        before=restored.state()
        bad=copy.deepcopy(snap);bad['endpoint']-=1
        try:restored.replace(bad,events)
        except ValueError:pass
        else:raise AssertionError('Stale endpoint accepted')
        assert restored.state()==before
        bad=copy.deepcopy(snap);bad['fens']=[bad['fens'][0].replace(' w ',' b ') if side else bad['fens'][0].replace(' b ',' w ')]
        try:restored.replace(bad,events)
        except ValueError:pass
        else:raise AssertionError('Wrong turn accepted')
        assert restored.state()==before
        record('stale/wrong-turn snapshot rejection before commit')
        restored.replace(snap,events)
        assert restored.state()['historyKey']==direct.state()['historyKey']
        assert restored.enum.positions==direct.enum.positions
        x=direct.search(None,128);y=restored.search(None,128)
        for key in ('move','roots','iterations','policy','treeNodes'):
            assert x[key]==y[key],(key,x[key],y[key])
        record('restored current belief and fixed-work policy parity',roots=x['roots'])
    finally:
        direct.strategy.close();restored.strategy.close()
    # An explicit forced refusal is a synthetic correctness check, not evidence
    # that historical large-pool failures are naturally rescued.
    with (out/'forced-recovery.log').open('x') as logs:
        c=RecoveryController(side,1011102,a.stockfish,logs)
        try:
            rows=[]
            for i,batch in enumerate(chunks(events,side)):
                rows.append(c.advance(batch,time.monotonic(),5.,force_refusal=(i==2)))
            assert any(r['recoveryCommitted'] for r in rows)
            assert rows[-1]['mainCurrent']
            record('forced refusal and subsequent history continuation',recoveries=c.recoveries)
        finally:c.close()
    # All preregistered historical streams, without chosen opponent moves/FENs.
    results=[]
    for index, spec in enumerate(plan['privateCases']):
        case=json.loads((ROOT/spec).read_text());side=case['perspective']=='white'
        with (out/(case['id']+'.log')).open('x') as logs:
            c=RecoveryController(side,1011110+index,a.stockfish,logs)
            try:
                rows=[]
                for batch in chunks(case['events'],side):
                    t=time.monotonic();row=c.advance(batch,t,5.)
                    row['elapsedSeconds']=time.monotonic()-t
                    assert row['elapsedSeconds'] <= 5.10, row
                    rows.append(row)
                    save(out/(case['id']+'.json'),rows)
                results.append(dict(case=case['id'],turns=len(rows),
                    recoveries=sum(r['recoveryCommitted'] for r in rows),
                    interruptions=sum(r['mainUpdateInterrupted'] for r in rows),
                    refusals=sum(r['mainRefused'] for r in rows),
                    unavailable=sum(not r['mainCurrent'] for r in rows),
                    backupUnavailable=sum(not r['backupValid'] for r in rows)))
                save(out/'historical-summary.json',results)
            finally:c.close()
    recovered=sum(r['recoveries'] for r in results)
    turns=sum(r['turns'] for r in results)
    unavailable=sum(r['unavailable'] for r in results)
    gate=dict(regressionsPassed=True,historicalStreams=len(results),
              naturalRecoveries=recovered,currentEndpointRate=1-unavailable/turns,
              passed=recovered>=1 and unavailable/turns<=.05,
              strengthEvidence=False,privateInputsOnly=True)
    save(out/'gate.json',gate)
    if not gate['passed']:raise RuntimeError('No natural historical rescue; no safety/strength games')
    print(json.dumps(gate),flush=True)


if __name__=='__main__':main()
