"""Budget contracts, fixed-work parity, and private retained-world diagnostics."""
import argparse
from copy import deepcopy
from contextlib import nullcontext
import json
import math
from pathlib import Path
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import save, sha


def contracts(plan):
    from benchmarks.misty_time_allocation.policy import allowance, SCALES, Controller, Parent
    from benchmarks.misty_time_allocation.audit import expected_budget
    from benchmarks.misty_time_allocation import adapter
    checks = 0
    for inc in (0., .1, 1., 2., 5.):
        for profile in SCALES:
            previous = 0.
            for clock in (0., .001, .01, .1, .2, .5, 1., 5., 10., 30., 60., 120., 180., 300.):
                value = allowance(clock, inc, profile)
                assert math.isclose(value, expected_budget(clock, inc, profile), rel_tol=0., abs_tol=1e-12)
                assert previous <= value <= min(5*SCALES[profile], max(0., clock-min(.25, .1*clock)))
                previous = value; checks += 1
    assert [allowance(180., 2., p) for p in SCALES] == [2., 4., 6.]
    for bad in (-1., float('nan'), float('inf')):
        for clock, inc in ((bad, 2.), (180., bad)):
            try: allowance(clock, inc, 'moderate')
            except ValueError: pass
            else: raise AssertionError('Invalid clock accepted')
    c = object.__new__(Controller); c.timing_profile = None
    with patch.object(Parent, 'play', return_value=('same', {})) as method:
        assert c.play([], 180., 2., 8) == ('same', {})
        method.assert_called_once_with([], 180., 2., 8)
    original = lambda c, i: expected_budget(c, i, None)
    fake = SimpleNamespace(budget=original)
    for profile in SCALES:
        c.timing_profile = profile
        def play(_, observations, clock, inc, iterations):
            assert fake.budget(clock, inc) == allowance(clock, inc, profile)
            return 'a', dict(budgetSeconds=fake.budget(clock, inc))
        with patch.dict(sys.modules, {'fow_bounded': fake}), patch.object(Parent, 'play', play):
            _, row = c.play([], 180., 2., 8)
            assert fake.budget is original and row['timingProfile']['name'] == profile
        with patch.dict(sys.modules, {'fow_bounded': fake}), patch.object(Parent, 'play', side_effect=RuntimeError('injected')):
            try: c.play([], 180., 2., 8)
            except RuntimeError: pass
            else: raise AssertionError('Exception swallowed')
            assert fake.budget is original
    class Delegated(Exception): pass
    calls = []
    def execute(path, argv): calls.append((path, argv)); raise Delegated
    flags = ['--idle-belief-budget', '--seed', '2070001']
    with patch.object(sys, 'argv', [adapter.__file__, *flags]), patch.object(adapter.os, 'execv', execute):
        try: adapter.main()
        except Delegated: pass
        else: raise AssertionError('Missing default-off delegation')
    assert calls == [(sys.executable, [sys.executable, str(ROOT/'benchmarks/misty_idle_budget/adapter.py'), *flags])]
    from benchmarks.misty_time_allocation.study import schedule, total
    from benchmarks.misty_time_allocation.audit import audit
    cohort = json.loads((ROOT/plan['studyProtocol']).read_text()) if 'studyProtocol' in plan else plan
    assert [len(schedule(cohort,s)) for s in cohort['stageOrder']] == [12,12,72]
    keys = [(s,*k) for s in cohort['stageOrder'] for k in schedule(cohort,s)]
    assert len(set(keys)) == len(keys) == 96
    assert len({k[2] for k in keys}) == 48
    keys = [k for k in schedule(cohort,'screen') if k[0]=='conservative']
    games = [dict(opponent=n,seed=s,color=c,score=1. if i<15 else 0.,
        result=('1-0' if c=='white' else '0-1') if i<15 else ('0-1' if c=='white' else '1-0'),failure=None)
        for i,(n,s,c) in enumerate(keys)]
    audited = [dict(passed=True) for _ in games]; attempts=[dict(returncode=0) for _ in games]
    assert total(cohort,'screen','conservative',games,audited,attempts)['screenPassed']
    assert not total(cohort,'screen','conservative',games[:-1],audited[:-1],attempts[:-1])['screenPassed']
    for side in ('white','black'):
        bad=deepcopy(games);bad[0]['failure']=side
        assert not total(cohort,'screen','conservative',bad,audited,attempts)['screenPassed']
    folder=ROOT/cohort['auditFixture']; stem=cohort['auditFixtureStem']
    replay=json.loads((folder/(stem+'.json')).read_text())
    rows={side:[json.loads(v) for v in (folder/(stem+suffix)).read_text().splitlines()]
        for side,suffix in [('black','-metrics.jsonl'),('white','-opponent-metrics.jsonl')]}
    profiles=dict(white=None,black=None);spec=dict(base=180,increment=2)
    audit(replay,rows,profiles,spec);rejected=[]
    for field,value in [('budgetSeconds',99),('inputClockSeconds',1),('decisionSeconds',99),
                        ('virtualBytes',7*1024**3),('treeNodes',8193)]:
        bad=deepcopy(rows);bad['black'][0][field]=value
        try:audit(replay,bad,profiles,spec)
        except AssertionError:rejected.append(field)
        else:raise AssertionError('Bad telemetry accepted: '+field)
    try:audit(replay,rows,dict(white=None,black='aggressive'),spec)
    except (AssertionError,KeyError):rejected.append('undeclared profile')
    else:raise AssertionError('Policy mismatch accepted')
    return dict(passed=True, arithmeticCases=checks, restorationOnSuccessAndException=True,
                registeredGames=96,corruptionsRejected=rejected,
                defaultOffDelegation=True, table={str(c):{p:allowance(c, 2., p) for p in SCALES}
                    for c in (180., 120., 60., 30., 10.)}, strengthEvidence=False)


def diagnostic(plan, mode, arm, seed, index, out):
    manifest = json.loads((ROOT/plan['manifest']).read_text())
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(manifest['stockfish'], enabled=True)
    import chess
    import fow_bounded as runtime
    from benchmarks.misty_idle_budget.policy import Controller as Parent, IdleBudgetEnumerator
    from benchmarks.misty_time_allocation.policy import Controller, allowance
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision
    from benchmarks.misty_idle_budget.match import audit_idle
    from benchmarks.misty_hidden_captor.integration import portable_read
    from referee import FowBoard, fow_moves, observation
    c = Parent(False, seed) if arm == 'parent' and mode == 'parity' else None
    case = None if mode == 'parity' else plan['cases'][index]
    if mode == 'parity':
        assert arm in ('parent', 'off')
        if c is None: c = Controller(False, seed)
        feature = json.loads((ROOT/plan['parityCase']).read_text())
        for event in feature['events'][:4]:
            if event['kind'] == 'own': c.own = chess.Move.from_uci(event['ownMove'])
            c.accept([event['observation']])
        c.enum.advance(time.monotonic()+10.)
        assert c.enum.native.finished() and c.enum.size > 32
        clock, inc, iterations = 180., 2., 8
    else:
        feature = json.loads((ROOT/case['feature']).read_text()); side = feature['color'] == 'white'
        c = Parent(side, seed) if arm == 'parent' else Controller(side, seed, timing_profile=arm)
        for ply, text in enumerate(feature['observations']):
            if str(ply-1) in feature['ownMoves']: c.own = chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
            c.accept([text])
        assert c.enum.digest == feature['originSnapshot']['digest']
        legal = sorted(m.uci() for m in c.history.legal_moves())
        for fen in feature['roots']:
            b = FowBoard(fen)
            assert b.turn == side and observation(b, side) == c.history.current
            assert sorted(m.uci() for m in fow_moves(b)) == legal
        c.enum = IdleBudgetEnumerator(side, seed, initial_fens=feature['roots'])
        c.strategy._engine.enumerator = c.enum
        c.enum.advance(time.monotonic()+.1)
        assert c.enum.native.finished() and c.enum.size == len(feature['roots'])
        clock, inc, iterations = case['clock'], 2., None
    old = runtime.budget
    before = dict(snapshot=c.enum.snapshot.__dict__, rng=repr(c.strategy._engine.rng.getstate()),
                  observation=c.history.current)
    try:
        with (patch.object(Path, 'read_text', portable_read) if sys.platform == 'darwin' else nullcontext()):
            move, row = c.play([], clock, inc, iterations)
        save(out/'decision.json', row)
        assert runtime.budget is old and c.enum.rescue_end is None
        assert move in c.history.legal_moves() and row['source'] in ('search', 'search_checkpoint')
        assert row['snapshot'] == before['snapshot']
        assert 0 <= row['decisionSeconds'] <= row['budgetSeconds']+.1
        assert row['treeNodes'] <= 8192 and len(row['roots']) <= 32
        assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
        audit_decision(row, c.history.current, 'white' if c.side else 'black'); audit_idle(row)
        if sys.platform == 'linux': assert 0 < row['virtualBytes'] < 6*1024**3
        expected = old(clock, inc) if arm in ('parent', 'off') else allowance(clock, inc, arm)
        assert row['budgetSeconds'] == expected
        if mode == 'parity': assert row['iterations'] == 8 and not row['searchInterrupted']
        engine = c.strategy._engine; sol = engine.last_solution
        fingerprint = dict(move=row['move'], roots=row['roots'], iterations=row['iterations'],
            policy={m.uci():p for m,p in sol.strategy_at_root.items()}, treeNodes=row['treeNodes'],
            rng=repr(engine.rng.getstate()), riskCounts=row['kingGuard']['counts'],
            riskValues=row['kingGuard']['values'], endpoint=row['endpoint'], digest=row['digest'])
        return dict(passed=True, arm=arm, before=before, fingerprint=fingerprint,
                    seconds=row['decisionSeconds'], budgetSeconds=row['budgetSeconds'],
                    beliefSeconds=row['beliefSeconds'], relativeEndpointOnly=mode!='parity', strengthEvidence=False)
    finally: c.close()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--mode', choices=('contracts', 'parity', 'decision'), required=True)
    p.add_argument('--arm'); p.add_argument('--seed', type=int); p.add_argument('--index', type=int)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args(); plan = json.loads(a.plan.read_text())
    result = contracts(plan) if a.mode == 'contracts' else diagnostic(plan, a.mode, a.arm, a.seed, a.index, a.output)
    save(a.output/'result.json', result)
    print(json.dumps(dict(passed=True, mode=a.mode, arm=a.arm)), flush=True)


if __name__ == '__main__': main()
