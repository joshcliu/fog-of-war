"""Atomicity regressions and matched full-decision checks for commit cancellation."""
import json,random,subprocess,sys,time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]


def run(plan,out,manifest):
    import chess,fow_bounded as runtime
    move=chess.Move.from_uci('e2e4');replacement=chess.Move.from_uci('d2d4')
    engine=SimpleNamespace(rng=random.Random(plan['diagnosticSeed']))
    @runtime.bounded_guard
    def unfinished(engine,move):
        engine.rng.random()
        # A staged new move and random draw must not escape cancellation.
        move=replacement
        runtime.guard_check()
        return move
    state=engine.rng.getstate()
    with runtime.Turn(10,9,3,'guard-test') as turn:
        turn.phase='commit'
        with patch.object(runtime.time,'monotonic',side_effect=[0.,0.,10.,10.]):
            assert unfinished(engine,move)==move
        assert engine.rng.getstate()==state
        assert len(turn.guards)==1 and not turn.guards[0]['completed']
    # A check after return rejects a late result too; already-completed guards
    # remain committed while the next guard rolls back only its own RNG state.
    @runtime.bounded_guard
    def complete(engine,move):engine.rng.random();return replacement
    with runtime.Turn(10,9,3,'guard-test') as turn:
        turn.phase='commit'
        with patch.object(runtime.time,'monotonic',side_effect=[0.,0.,0.,0.]):
            assert complete(engine,move)==replacement
        prior=engine.rng.getstate()
        with patch.object(runtime.time,'monotonic',side_effect=[0.,0.,10.,10.]):
            assert complete(engine,replacement)==replacement
        assert engine.rng.getstate()==prior and [g['completed'] for g in turn.guards]==[True,False]
    # Inactive wrappers retain original results/RNG; unrelated errors propagate.
    assert unfinished(engine,move)==replacement
    @runtime.bounded_guard
    def broken(engine,move):raise ValueError('unrelated bug')
    with runtime.Turn(time.monotonic()+1,time.monotonic()+.9,3,'error-test') as turn:
        try:broken(engine,move)
        except ValueError:pass
        else:raise AssertionError('unrelated error swallowed')
        assert not turn.guard_active

    # Exactly the same complete support and RNG, with meaningful multi-root work.
    old=json.loads((ROOT/plan['upstreamManifest']).read_text());outputs=[]
    for label,python,extra in [('upstream',old['python'],[]),('patched-off',sys.executable,[]),('bounded',sys.executable,['--bounded'])]:
        cmd=[python,str(ROOT/'benchmarks/misty_guarded/multiroot_probe.py'),
            '--stockfish',manifest['stockfish'],'--case',str(ROOT/plan['guardCases'][0]['path']),
            '--seed',str(plan['diagnosticSeed']),*extra]
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=120)
        (out/(label+'-multiroot.stdout')).write_text(r.stdout)
        (out/(label+'-multiroot.stderr')).write_text(r.stderr)
        assert r.returncode==0,(label,r.stderr[-1500:])
        outputs.append(json.loads(r.stdout.strip().splitlines()[-1]))
    assert outputs[0]==outputs[1]==outputs[2]
    assert outputs[0]['roots']==32 and outputs[0]['iterations']==8

    from benchmarks.misty_guarded.decision_probe import run as decisions
    rows=decisions(plan,'benchmarks.misty_guarded',manifest['stockfish'],out/'guard-decisions.json')
    baseline=json.loads((out.parent/'baseline-decisions.json').read_text())
    def key(r):return r['id'],r['ply'],r.get('inputClockSeconds')
    assert list(map(key,rows))==list(map(key,baseline))
    played=[r for r in rows if 'skipped' not in r]
    bplayed=[r for r in baseline if 'skipped' not in r]
    overshoots=[max(0.,r['decisionSeconds']-r['budgetSeconds']) for r in played]
    assert all(r['virtualBytes']<6*1024**3 for r in played)
    def emergencies(rs,group):return sum(r['source']=='emergency' for r in rs if r['group']==group)
    development_reduction=emergencies(bplayed,'development')-emergencies(played,'development')
    validation_no_regression=emergencies(played,'validation')<=emergencies(bplayed,'validation')
    retained=sum(r['source']=='search' and r['guardIncomplete'] for r in played)
    multiple=sum(r['currentWorlds']>1 for r in played if r['group']=='validation')
    gate=dict(passed=development_reduction>=1 and validation_no_regression and retained>=1 and multiple>=4,
        developmentEmergencyReduction=development_reduction,validationNoEmergencyRegression=validation_no_regression,
        searchedDecisionsWithIncompleteGuard=retained,multiworldValidationDecisions=multiple,
        candidateEmergency=sum(r['source']=='emergency' for r in played),
        baselineEmergency=sum(r['source']=='emergency' for r in bplayed),
        fixedWorkRoots=outputs[0]['roots'],fixedWorkIterations=outputs[0]['iterations'],
        strengthEvidence=False)
    (out/'guard-comparison.json').write_text(json.dumps(gate,indent=2)+'\n')
    return gate,overshoots
