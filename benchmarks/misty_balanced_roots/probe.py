"""Preregistered private-history mechanism and real-controller integration checks."""
import argparse
from contextlib import nullcontext
from dataclasses import replace
import json
from pathlib import Path
import random
import statistics
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_balanced_roots.sampling import pool_size, select, SamplingExpired
from benchmarks.misty_balanced_roots.runtime import balanced_roots, terminal_score


def contracts():
    import chess
    from benchmarks.misty_deadline_contract.adapter import Snapshot
    import benchmarks.misty_balanced_roots.runtime as module
    from referee import FowBoard, fow_moves
    from itertools import product, combinations
    # Exact enumeration on unequal-valued groups: equal sampling fractions give
    # equal marginal inclusion even though joint inclusion is not uniform.
    groups = [[0, 1], [2, 3], [4, 5], [6, 7]]
    samples = list(product(*[list(combinations(g, 1)) for g in groups]))
    assert all(sum(i in sum(draw, ()) for draw in samples)/len(samples) == .5 for i in range(8))
    for size in [1, 31, 32, 33, 63, 64, 95, 255, 256, 4096]:
        m = pool_size(size)
        assert m <= min(size, 256) and m % 32 == 0
        if m >= 64:
            assert abs((m/size)*(8/(m/4))-32/size) < 1e-15
    pool = list(range(128))
    score = lambda a, f: (1 if a == 'a' else -1)*(f/128-.5)
    roots, details = select(pool, ['a', 'b'], score, random.Random(1930001), lambda: None)
    assert len(set(roots)) == 32 and details['stratumSizes'] == [32]*4
    for stop in [1, 4, 16, 40, 128, 256]:
        count = [0]
        def check():
            count[0] += 1
            if count[0] >= stop: raise SamplingExpired()
        try: select(pool, ['a', 'b'], score, random.Random(1930002), check)
        except SamplingExpired: pass
        else: raise AssertionError('Interrupted proposal published')

    board = FowBoard()
    fens = [board.fen().rsplit(' ', 1)[0]+' '+str(i+1) for i in range(64)]
    class Enum:
        size = 64
        snapshot = Snapshot(4, 'private-fixture', 1, 64, 'exact')
        def validate(self, s):
            if s != self.snapshot: raise ValueError('stale snapshot')
        def sample_root_fens(self, *, n, rng): return rng.sample(fens, min(n, self.size))
    enum = Enum()
    turn = SimpleNamespace(enumerator=enum, endpoint=4, digest='private-fixture',
        legal_moves=tuple(fow_moves(board)), search_deadline=time.monotonic()+5.)
    runtime = SimpleNamespace(CURRENT=turn, check=lambda: None)
    class Engine:
        enumerator = enum
        perspective = True
        _stockfish = None
        def __init__(self): self.rng = random.Random(1930003)
        def choose_move(self):
            return (self.enumerator.sample_root_fens(n=32, rng=self.rng),
                    self.enumerator.sample_root_fens(n=1000, rng=self.rng))
    expected_engine = Engine(); expected = expected_engine.choose_move(); state = expected_engine.rng.getstate()
    for mode in ['off', 'on', 'abort', 'reserve', 'stale']:
        engine = Engine(); strategy = SimpleNamespace(_engine=engine); report = []
        turn.search_deadline = time.monotonic()+(1. if mode == 'reserve' else 5.)
        def leaf(*_): return .1
        def expired(*_): raise SamplingExpired()
        def stale(*args, **kw):
            enum.snapshot = replace(enum.snapshot, generation=2)
            return select(*args, **kw)
        override = expired if mode == 'abort' else stale if mode == 'stale' else select
        original_snapshot = enum.snapshot
        try:
            with patch.object(module, 'terminal_score', leaf), patch.object(module, 'select', override):
                with balanced_roots(runtime, strategy, 1930004, enabled=mode != 'off', report=report):
                    result = engine.choose_move()
            assert mode != 'stale'
            assert engine.rng.getstate() == state and result[1] == expected[1]
            if mode in ('off', 'abort', 'reserve'): assert result == expected
            if mode == 'on': assert report[0]['applied'] and len(set(result[0])) == 32
        except ValueError:
            assert mode == 'stale'
        finally: enum.snapshot = original_snapshot
        assert 'choose_move' not in vars(engine) and 'sample_root_fens' not in vars(enum)
    # Absent flag delegates to exactly the frozen parent's entry point.
    from benchmarks.misty_balanced_roots import adapter
    class Delegated(Exception): pass
    calls = []
    def execute(path, argv): calls.append(argv); raise Delegated()
    flags = ['--idle-belief-budget', '--seed', '1930005']
    with patch.object(sys, 'argv', [adapter.__file__, *flags]), patch.object(adapter.os, 'execv', execute):
        try: adapter.main()
        except Delegated: pass
        else: raise AssertionError('Missing direct parent delegation')
    assert calls == [[sys.executable, str(ROOT/'benchmarks/misty_idle_budget/adapter.py'), *flags]]
    return dict(passed=True, uniformMarginalInclusion=True, distinctRoots=True,
        deadlineAtomicity=True, originalRngAndGuardSamplingPreserved=True,
        staleSnapshotRejected=True, defaultOffDelegates=True, strengthEvidence=False)


def normal(plan, arm, stockfish, out):
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(stockfish, enabled=True)
    import chess
    from benchmarks.misty_idle_budget.policy import Controller as Parent
    from benchmarks.misty_balanced_roots.controller import Controller
    from benchmarks.misty_hidden_captor.integration import portable_read
    import benchmarks.misty_balanced_roots.runtime as module
    c = Parent(False, plan['integrationSeed']) if arm == 'parent' else Controller(
        False, plan['integrationSeed'], balanced_search_roots=arm in ('on', 'abort'))
    try:
        fixture = json.loads((ROOT/plan['normalCase']).read_text())
        for event in fixture['events'][:4]:
            if event['kind'] == 'own': c.own = chess.Move.from_uci(event['ownMove'])
            c.accept([event['observation']])
        c.enum.advance(time.monotonic()+3.)
        assert c.enum.native.finished() and c.enum.size == 302
        ctx = patch.object(module, 'select', side_effect=SamplingExpired('injected')) if arm == 'abort' else nullcontext()
        with ctx, patch.object(Path, 'read_text', portable_read):
            move, row = c.play([], 180., 2., fixed_iterations=8)
        save(out/'decision.json', row)
        assert move in c.history.legal_moves() and c.decision is not None
        assert row['source'] == 'search' and row['decisionSeconds'] <= row['budgetSeconds']+.1
        assert row['kingGuard']['completed']
        if arm in ('on', 'abort'):
            assert len(row['balancedRoots']) == 1
            if arm == 'abort': assert not row['balancedRoots'][0]['applied']
        sol = c.strategy._engine.last_solution
        return dict(passed=True, arm=arm, fingerprint=dict(move=move.uci(), roots=row['roots'],
            iterations=row['iterations'], treeNodes=row['treeNodes'],
            policy={m.uci(): v for m, v in sol.strategy_at_root.items()},
            rng=repr(c.strategy._engine.rng.getstate()), risk=row['kingGuard']['counts'],
            values=row['kingGuard']['values']), sampling=row.get('balancedRoots'), strengthEvidence=False)
    finally: c.close()


def probe(plan, case, stockfish, out):
    from benchmarks.misty_deadline_contract.adapter import configure, LedgerEnumerator
    configure(stockfish)
    import chess
    import fow_bounded as runtime
    from referee import observation, fow_moves
    from fow_chess.cfr.leaf_eval_stockfish import StockfishLeafEval
    from fow_chess.cfr.leaf_eval import set_king_aware_leaf
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    from benchmarks.misty_fallback_knowledge.support_audit import reconstruct, risk
    from benchmarks.misty_danger_sampling.action_disagreement import pair_variance, estimate
    set_king_aware_leaf(False)
    start = time.monotonic(); end = start+plan['caseSeconds']
    wire, own = private_fixture(ROOT/case['replay'], case['color'])
    rows = {r['ply']: r for r in map(json.loads, (ROOT/case['metrics']).read_text().splitlines())}
    first, last = case['plies']; old, new = rows[first], rows[last]; side = case['color'] == 'white'
    assert old['enumerationComplete'] and new['enumerationComplete'] and last == first+2
    assert len(set(old['roots'])) == len(old['roots']) == old['currentWorlds'] > 0
    assert own[first] == old['move'] and own[last] == new['move']
    worlds, _ = reconstruct(old['roots'], own[first], [wire[p] for p in range(first, last+1)], side, end)
    fens = sorted(worlds); n = len(fens); actions = sorted(new['kingGuard']['counts'])
    assert n == case['endpointWorlds'] == new['currentWorlds']
    assert all(observation(b, side) == wire[last] for b in worlds.values())
    assert all(sorted(m.uci() for m in fow_moves(b)) == actions for b in worlds.values())
    assert {a: [n, sum(risk(b, a, side) for b in worlds.values())] for a in actions} == new['kingGuard']['counts']
    # Actual native sampler with real bounded UCI calls precedes oracle scoring.
    # Each repetition starts a fresh evaluator; startup is outside sampler timing.
    timing = []
    for rep in range(plan['timingReplicates']):
        enum = LedgerEnumerator(side, case['seed']+rep, initial_fens=fens)
        enum.advance(time.monotonic()+1.)
        assert enum.size == n
        with StockfishLeafEval(path=stockfish, use_lean=True, cache_size=4096) as evaluator:
            class Engine:
                enumerator = enum
                perspective = side
                _stockfish = evaluator
                rng = random.Random(case['seed']+rep)
                def choose_move(self): return self.enumerator.sample_root_fens(n=32, rng=self.rng)
            engine = Engine(); strategy = SimpleNamespace(_engine=engine); report = []
            original = random.Random(case['seed']+rep); baseline = enum.sample_root_fens(n=32, rng=original)
            with runtime.Turn(time.monotonic()+5., time.monotonic()+4., 0, enum.digest) as turn:
                turn.enumerator, turn.legal_moves = enum, tuple(chess.Move.from_uci(a) for a in actions)
                with balanced_roots(runtime, strategy, case['seed']+rep, enabled=True, report=report):
                    selected = engine.choose_move()
            assert len(set(selected)) == 32 and set(selected) <= set(fens)
            assert engine.rng.getstate() == original.getstate()
            assert len(report) == 1 and report[0]['seconds'] <= .30
            if not report[0]['applied']: assert selected == baseline
            assert evaluator.fallback_count == evaluator.restart_count == 0
            timing.extend(report)
    def check(reserve=0.):
        assert time.monotonic() < end, 'Registered case deadline'
    table = []
    with StockfishLeafEval(path=stockfish, use_lean=True, cache_size=4096) as evaluator:
        for action in actions:
            table.append([terminal_score(worlds[f], action, side, evaluator, check) for f in fens])
        assert evaluator.fallback_count == evaluator.restart_count == 0
    save(out/'action-table.json', dict(worldFens=fens, actions=actions, values=table,
        refereeTruthUsed=False, source='private retained support; depth1/terminal scalar surrogate'))
    exact = [statistics.mean(v) for v in table]; optimum = max(exact)
    means = {a: [] for a in ('uniform', 'balanced')}; conditional = []
    rng = random.Random(case['seed']); m = pool_size(n)
    between = pair_variance(table, draws=m); baseline_var = pair_variance(table, draws=32)
    from benchmarks.misty_danger_sampling.stratified import partition
    for _ in range(plan['poolReplicates']):
        indexes = rng.sample(range(n), m)
        local = [[row[i] for i in indexes] for row in table]
        # Pilot fixed within this proposal pool; draws randomize within strata.
        pilot = rng.sample(range(m), 8)
        best = sorted(range(len(actions)), key=lambda a: (-statistics.mean(local[a][i] for i in pilot), actions[a]))[:2]
        gaps = [local[best[0]][i]-local[best[1]][i] for i in range(m)]
        order = sorted(range(m), key=lambda i: (gaps[i], fens[indexes[i]]))
        groups = [order[j:j+m//4] for j in range(0, m, m//4)]
        conditional.append(pair_variance(local, groups, [8]*4))
        for _ in range(plan['samplesPerPool']):
            uniform = [(i, 1/32) for i in rng.sample(range(n), 32)]
            draw = [(i, 1/32) for g in groups for i in rng.sample(g, 8)]
            means['uniform'].append(optimum-exact[estimate(table, uniform)])
            means['balanced'].append(optimum-exact[estimate(local, draw)])
        check()
    result = dict(passed=True, case=case, privateWorlds=n, actions=len(actions),
        meanDecisionRegret={a: statistics.mean(v) for a, v in means.items()},
        gapVarianceRatio=(between+statistics.mean(conditional))/baseline_var if baseline_var else None,
        timing=timing, applied=sum(r['applied'] for r in timing),
        seconds=time.monotonic()-start, actionTableSha256=sha(out/'action-table.json'),
        strengthEvidence=False, refereeTruthUsed=False,
        limitations='Finite retained support only; scalar surrogate is not CFR. Mac cost is not Linux cost. '
        'Equal marginal inclusion does not prove unbiased equilibrium strategy or equal compute cost.')
    save(out/'result.json', result)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--contracts', action='store_true'); p.add_argument('--case', type=int)
    p.add_argument('--normal', choices=['parent', 'off', 'on', 'abort'])
    p.add_argument('--stockfish'); p.add_argument('--output', type=Path)
    a = p.parse_args(); plan = json.loads(a.plan.read_text())
    if a.contracts: save(a.output/'contracts.json', contracts()); return
    if a.normal: save(a.output/'result.json', normal(plan, a.normal, a.stockfish, a.output)); return
    if a.case is not None: probe(plan, plan['cases'][a.case], a.stockfish, a.output); return
    with locked_job(a.plan) as job:
        assert sha(job.runtime['stockfish']) == job.runtime['stockfishSha256']
        base = [job.runtime['pythonPath'], __file__, '--plan', a.plan.resolve()]
        job.run('contracts', [*base, '--contracts', '--output', job.out/'contracts'], 30)
        normal_results = {}
        for arm in ['parent', 'off', 'on', 'abort']:
            folder = job.run('integration-'+arm, [*base, '--normal', arm, '--stockfish', job.runtime['stockfish'],
                '--output', job.out/('integration-'+arm)], 45)
            normal_results[arm] = json.loads((folder/'result.json').read_text())
        for arm in ['off', 'abort']:
            assert normal_results[arm]['fingerprint'] == normal_results['parent']['fingerprint'], arm+' parity'
        results = []
        for i, case in enumerate(plan['cases']):
            folder = job.run(case['id'], [*base, '--case', i, '--stockfish', job.runtime['stockfish'],
                '--output', job.out/case['id']], plan['caseSeconds']+10)
            results.append(json.loads((folder/'result.json').read_text()))
        means = {a: statistics.mean(r['meanDecisionRegret'][a] for r in results) for a in ['uniform', 'balanced']}
        improved = sum(r['meanDecisionRegret']['balanced'] < r['meanDecisionRegret']['uniform'] for r in results)
        worst = max(r['meanDecisionRegret']['balanced']-r['meanDecisionRegret']['uniform'] for r in results)
        applied = sum(r['applied'] for r in results)
        times = [t['seconds'] for r in results for t in r['timing']]
        ratio = statistics.mean(r['gapVarianceRatio'] for r in results if r['gapVarianceRatio'] is not None)
        passed = means['uniform'] > 0 and means['balanced'] <= .9*means['uniform'] and improved >= 5 and worst <= .02 and applied >= 24 and statistics.median(times) <= .25 and ratio <= 1.
        save(job.out/'gate.json', dict(passed=True, mechanismPassed=passed, meanDecisionRegret=means,
            improvedCases=improved, worstRegretIncrease=worst, applied=applied, attempts=len(times),
            medianSamplerSeconds=statistics.median(times), meanGapVarianceRatio=ratio,
            strengthEvidence=False, defaultChange=False, next='Separate Linux preflight and safety required; no game dispatch from this diagnostic.' if passed else 'Preserve failed gate; no games, trace rerolls or tuning.'))


if __name__ == '__main__': main()
