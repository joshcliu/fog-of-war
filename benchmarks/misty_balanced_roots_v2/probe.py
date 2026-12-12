"""Exact timeout-bias counterexample and same-pool implementation regression."""
import argparse
from collections import Counter
from fractions import Fraction
from itertools import combinations, product
import json
from pathlib import Path
import random
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_balanced_roots_v2.sampling import prepare, draw, SamplingExpired


def exact_bias():
    universe = tuple(range(8)); pools = list(combinations(universe, 4))
    old, corrected = Counter(), Counter()
    accepted = lambda p: 0 in p
    for pool in pools:
        strata_draws = list(product(pool[:2], pool[2:]))
        for target, fallback in [(old, universe), (corrected, pool)]:
            options = strata_draws if accepted(pool) else list(combinations(fallback, 2))
            for roots in options:
                weight = Fraction(1, len(pools)*len(options))
                for root in roots: target[root] += weight
    assert old[0] == Fraction(3, 8) and set(old[i] for i in universe[1:]) == {Fraction(13, 56)}
    assert set(corrected.values()) == {Fraction(1, 4)}
    # Per-pool marginal equality proves the same result for ANY completion
    # rule measurable from the pool/pilot/scoring, before final root randomness.
    for pool in pools:
        a, b = Counter(), Counter()
        for choices, counter in [(list(product(pool[:2], pool[2:])), a), (list(combinations(pool, 2)), b)]:
            for choice in choices:
                for i in choice: counter[i] += Fraction(1, len(choices))
        assert a == b and set(a.values()) == {Fraction(1, 2)}
    return dict(oldInclusion={str(k):str(v) for k,v in sorted(old.items())},
        correctedInclusion={str(k):str(v) for k,v in sorted(corrected.items())},
        oldBiasReproducedExactly=True, conditionalUniformityVerified=True,
        note='Content-dependent completion is a counterexample, not a measured bias magnitude in real games.')


def contracts():
    result = exact_bias()
    pool = list(range(128)); actions = ['a', 'b', 'c']
    score = lambda a, i: (1 if a=='a' else -1 if a=='b' else 0)*(i/128-.5)
    groups, info = prepare(pool, actions, score, random.Random(1960001), lambda: None)
    assert info['stratumSizes'] == [32]*4 and info['stratumSamples'] == [8]*4
    for groups_or_none in [groups, None]:
        roots = draw(pool, groups_or_none, random.Random(1960002))
        assert len(roots) == len(set(roots)) == 32 and set(roots) <= set(pool)
    for stop in [1, 9, 32, 127, 255]:
        n = [0]; root_rng = random.Random(1960003); before = root_rng.getstate()
        def check():
            n[0] += 1
            if n[0] == stop: raise SamplingExpired()
        try: prepare(pool, actions, score, random.Random(1960004), check)
        except SamplingExpired: pass
        else: raise AssertionError('Injected scoring timeout failed')
        assert root_rng.getstate() == before
        roots = draw(pool, None, root_rng)
        assert len(set(roots)) == 32
    from benchmarks.misty_balanced_roots_v2 import adapter
    class Delegated(Exception): pass
    calls = []
    def execute(path, argv): calls.append(argv); raise Delegated()
    flags = ['--idle-belief-budget', '--seed', '1960005']
    with patch.object(sys, 'argv', [adapter.__file__, *flags]), patch.object(adapter.os, 'execv', execute):
        try: adapter.main()
        except Delegated: pass
        else: raise AssertionError('Disabled V2 did not delegate')
    assert calls == [[sys.executable, str(ROOT/'benchmarks/misty_idle_budget/adapter.py'), *flags]]
    return dict(passed=True, exact=result, independentFinalDraw=True,
        defaultOffDelegation=True, strengthEvidence=False)


def normal(plan, mode, stockfish, out):
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(stockfish, enabled=True)
    import chess
    from benchmarks.misty_idle_budget.policy import Controller as Parent
    from benchmarks.misty_balanced_roots_v2.controller import Controller
    import benchmarks.misty_balanced_roots_v2.runtime as module
    from benchmarks.misty_hidden_captor.integration import portable_read
    seed = plan['seeds'][mode]
    c = Parent(False, seed) if mode == 'parent' else Controller(False, seed, balanced_search_roots=mode!='off')
    try:
        fixture = json.loads((ROOT/plan['normalCase']).read_text())
        for event in fixture['events'][:4]:
            if event['kind'] == 'own': c.own = chess.Move.from_uci(event['ownMove'])
            c.accept([event['observation']])
        c.enum.advance(time.monotonic()+3.)
        assert c.enum.size == 302 and c.enum.native.finished()
        snapshot = c.enum.snapshot; engine = c.strategy._engine
        score, prep, sample = module.terminal_score, module.prepare, c.enum.sample_root_fens
        pool, original = [], []
        calls = 0; preparations = 0; misses = engine._stockfish.eval_cache_misses
        def observed_sample(*, n, rng, **kw):
            fens = sample(n=n, rng=rng, **kw)
            if n == 32 and not original: original.extend(fens)
            elif n == 256 and not pool: pool.extend(fens)
            return fens
        def interrupted(*args):
            nonlocal calls
            result = score(*args); calls += 1
            if calls == 4 and mode in ('partial', 'deadline'):
                if mode == 'deadline':
                    time.sleep(.255); args[-1]()
                    raise AssertionError('Expired scoring accepted')
                raise SamplingExpired('after real scored calls')
            return result
        def interrupted_prepare(*args):
            nonlocal preparations
            result = prep(*args)
            preparations += 1
            if mode == 'late': raise SamplingExpired('completed scoring, before root draw')
            return result
        with patch.object(c.enum, 'sample_root_fens', observed_sample), patch.object(module, 'terminal_score', interrupted), patch.object(module, 'prepare', interrupted_prepare), patch.object(Path, 'read_text', portable_read):
            move, row = c.play([], 180., 2., fixed_iterations=8)
        save(out/'decision.json', row)
        assert row['source'] == 'search' and row['iterations'] == 8
        assert c.enum.snapshot == snapshot and c.decision is not None
        assert move in c.history.legal_moves() and row['kingGuard']['completed']
        assert row['decisionSeconds'] <= row['budgetSeconds']+.1
        assert engine._stockfish.fallback_count == engine._stockfish.restart_count == 0
        if mode not in ('parent', 'off'):
            assert len(pool) == 256 and len(row['balancedRoots']) == 1
            event = row['balancedRoots'][0]
            assert event['version'] == 2 and event['branchChosenBeforeRootDraw']
            assert event['fallbackSource'] == 'same proposal pool'
            assert set(row['roots']) <= set(pool) and len(set(row['roots'])) == 32
            if mode in ('partial', 'deadline', 'late'):
                assert not event['applied']
                assert row['roots'] == draw(pool, None, module.stream(seed, snapshot, 'roots'))
                assert row['roots'] != original  # Deliberately new fallback contract.
                assert calls >= 4 and engine._stockfish.eval_cache_misses > misses
                if mode == 'late': assert preparations == 1
        else:
            assert 'balancedRoots' not in row
        assert 'choose_move' not in vars(engine) and 'sample_root_fens' not in vars(c.enum)
        sol = engine.last_solution
        return dict(passed=True, mode=mode, scoredCalls=calls, completedPreparations=preparations, sampling=row.get('balancedRoots'),
            fingerprint=dict(move=move.uci(), roots=row['roots'], iterations=row['iterations'],
                treeNodes=row['treeNodes'], policy={m.uci():v for m,v in sol.strategy_at_root.items()},
                rng=repr(engine.rng.getstate()), risk=row['kingGuard']['counts'], values=row['kingGuard']['values']),
            strengthEvidence=False)
    finally: c.close()


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--contracts', action='store_true'); p.add_argument('--normal')
    p.add_argument('--output', type=Path); p.add_argument('--stockfish'); a = p.parse_args()
    plan = json.loads(a.plan.read_text())
    if a.contracts: save(a.output/'result.json', contracts()); return
    if a.normal: save(a.output/'result.json', normal(plan, a.normal, a.stockfish, a.output)); return
    with locked_job(a.plan) as job:
        assert sha(job.runtime['stockfish']) == job.runtime['stockfishSha256']
        base = [job.runtime['pythonPath'], __file__, '--plan', a.plan.resolve()]
        job.run('contracts', [*base, '--contracts', '--output', job.out/'contracts'], 30)
        results = {}
        for mode in ['parent', 'off', 'on', 'partial', 'deadline', 'late']:
            folder = job.run(mode, [*base, '--normal', mode, '--stockfish', job.runtime['stockfish'], '--output', job.out/mode], 45)
            results[mode] = json.loads((folder/'result.json').read_text())
        assert results['parent']['fingerprint'] == results['off']['fingerprint']
        save(job.out/'gate.json', dict(passed=True, processes=7, correctionValidated=True,
            samePoolAbortValidated=True, defaultOffParity=True,
            strengthEvidence=False, utilityGatePassed=False, linuxPreflightPassed=False,
            next='Fresh private-history cost/utility gate and wire tests required before a new Linux protocol; V1 preflight withdrawn.'))


if __name__ == '__main__': main()
