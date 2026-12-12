"""Partial-scoring cancellation and real private-wire safety, never strength."""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def partial(plan, mode, seed, stockfish, out):
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(stockfish, enabled=True)
    import chess
    import fow_bounded as runtime
    from benchmarks.misty_balanced_roots.controller import Controller
    from benchmarks.misty_balanced_roots.sampling import SamplingExpired
    import benchmarks.misty_balanced_roots.runtime as module
    from benchmarks.misty_hidden_captor.integration import portable_read
    c = Controller(False, seed, balanced_search_roots=True)
    try:
        fixture = json.loads((ROOT/plan['normalCase']).read_text())
        for event in fixture['events'][:4]:
            if event['kind'] == 'own': c.own = chess.Move.from_uci(event['ownMove'])
            c.accept([event['observation']])
        c.enum.advance(time.monotonic()+3.)
        assert c.enum.native.finished() and c.enum.size == 302
        engine = c.strategy._engine
        original_score, original_sample = module.terminal_score, c.enum.sample_root_fens
        baseline = []
        scored = 0
        misses_before = engine._stockfish.eval_cache_misses
        snapshot = c.enum.snapshot
        def sample(*, n, rng, **kw):
            result = original_sample(n=n, rng=rng, **kw)
            if n == 32 and not baseline: baseline.extend(result)
            return result
        def interrupted(*args):
            nonlocal scored
            result = original_score(*args)
            scored += 1
            if scored == plan['partialScoreCalls']:
                if mode == 'deadline':
                    # The next check sees a normal elapsed proposal deadline,
                    # after real UCI work, not an empty fake scoring operation.
                    time.sleep(.255)
                    args[-1]()
                    raise AssertionError('Proposal deadline not enforced')
                raise SamplingExpired('injected after real partial scoring')
            return result
        with patch.object(module, 'terminal_score', interrupted), patch.object(c.enum, 'sample_root_fens', sample), patch.object(Path, 'read_text', portable_read):
            move, row = c.play([], 180., 2., fixed_iterations=8)
        save(out/'decision.json', row)
        assert scored == plan['partialScoreCalls'] and engine._stockfish.eval_cache_misses > misses_before
        assert c.enum.snapshot == snapshot
        assert row['source'] == 'search' and row['iterations'] == 8
        assert row['roots'] == baseline and len(set(baseline)) == 32
        assert len(row['balancedRoots']) == 1 and not row['balancedRoots'][0]['applied']
        assert row['balancedRoots'][0]['reason'].startswith('proposal deadline')
        assert row['kingGuard']['completed'] and row['kingGuard']['output'] == move.uci()
        assert move in c.history.legal_moves() and c.decision is not None
        assert row['decisionSeconds'] <= row['budgetSeconds']+.1
        assert engine._stockfish.fallback_count == engine._stockfish.restart_count == 0
        assert 'choose_move' not in vars(engine) and 'sample_root_fens' not in vars(c.enum)
        # Warm cache and consumed time are allowed: assert roots/invariants,
        # never claim policy equality after real discarded scoring work.
        return dict(passed=True, mode=mode, injected=True, scoredBeforeInterruption=scored,
            originalUniformRootsRetained=True, privateSnapshotUnchanged=True,
            sampler=row['balancedRoots'][0], decisionSeconds=row['decisionSeconds'],
            budgetSeconds=row['budgetSeconds'], virtualBytes=row['virtualBytes'], strengthEvidence=False)
    finally:
        c.close()


def audit_sampling(row, history, side):
    from referee import FowBoard, fow_moves, observation
    events = row['balancedRoots']
    assert isinstance(events, list) and len(events) <= 1
    if row['source'].startswith('search'):
        assert len(events) == 1
    for event in events:
        assert event['enabled'] and isinstance(event['applied'], bool)
        if 'seconds' in event:
            assert 0 <= event['seconds'] <= .30
            assert event['endpoint'] == row['endpoint'] and event['digest'] == row['digest']
            assert event['generation'] == row['snapshot']['generation']
        if event['applied']:
            assert event['equalRootWeights'] and event['stratumSamples'] == [8]*4
            assert event['stratumSizes'] == [event['poolWorlds']//4]*4
            assert 64 <= event['poolWorlds'] <= 256 and event['poolWorlds'] % 32 == 0
            assert event['poolWorlds'] <= row['currentWorlds'] == event['retainedWorlds']
            assert len(set(row['roots'])) == len(row['roots']) == 32
            assert event['reason'] == 'complete equal-size strata'
        else:
            assert event['reason'] in ('small or nonstandard sample', 'search reserve',
                'single legal action', 'proposal deadline; original uniform roots retained')
    legal = {m.uci() for m in history.legal_moves()}
    for fen in row['roots']:
        board = FowBoard(fen)
        assert board.turn == side and observation(board, side) == history.current
        assert {m.uci() for m in fow_moves(board)} == legal
    return sum(e['applied'] for e in events)


def wire(plan, spec, stockfish, out):
    from referee import run_match
    from benchmarks.misty_v1_opponents.match import audit_protocol
    from benchmarks.misty_idle_budget.match import audit_idle
    from benchmarks.misty_soft_selection.guard_contract import audit_row
    from benchmarks.misty_bridge.adapter import PrivateHistory
    color, seed = spec['color'], spec['seed']
    paths = [out/'candidate.jsonl', out/'parent.jsonl']
    commands = []
    for i, kind in enumerate(['candidate', 'parent']):
        if sys.platform == 'darwin':
            entry = [str(ROOT/'benchmarks/misty_balanced_roots/wire_adapter.py'), '--entrypoint', kind]
        else:
            entry = [str(ROOT/('benchmarks/misty_balanced_roots/adapter.py' if i == 0 else 'benchmarks/misty_idle_budget/adapter.py'))]
        commands.append([sys.executable, *entry, *plan['flags'], *(['--balanced-search-roots'] if i == 0 else []),
            '--seed', str(seed+i*1000000), '--stockfish', stockfish, '--metrics', str(paths[i])])
    ordered = commands if color == 'white' else commands[::-1]
    save(out/'commands.json', ordered)
    replay = run_match(*ordered, base=spec['base'], increment=spec['increment'], max_plies=spec['maxPlies'])
    save(out/'replay.json', replay)
    audit = dict(passed=False, strengthEvidence=False, seed=seed, color=color)
    try:
        assert replay['result'] != '*' and not replay.get('failedSide'), replay['reason']
        rows = [[json.loads(line) for line in p.read_text().splitlines()] for p in paths]
        sides = [color, 'black' if color == 'white' else 'white']
        audit['protocol'] = audit_protocol(replay, dict(zip(sides, rows)), {s:'bounded-misty' for s in sides}, spec)
        applied, events = 0, 0
        for index, group in enumerate(rows):
            history = PrivateHistory(sides[index] == 'white'); seen = -1
            for row in group:
                while seen < row['ply']:
                    seen += 1
                    history.accept(replay['frames'][seen][sides[index]])
                audit_idle(row)
                if row['source'] != 'book': audit_row(row)
                if index == 0:
                    applied += audit_sampling(row, history, sides[index] == 'white')
                    events += len(row['balancedRoots'])
                else:
                    assert 'balancedRoots' not in row
        audit.update(passed=True, plies=len(replay['frames'])-1, result=replay['result'], reason=replay['reason'],
            candidateDecisions=len(rows[0]), samplerCalls=events, applied=applied,
            candidateEmergencyDecisions=sum(r['source']=='emergency' for r in rows[0]),
            parentEmergencyDecisions=sum(r['source']=='emergency' for r in rows[1]))
    except BaseException as error:
        audit['error'] = repr(error)
        raise
    finally:
        save(out/'audit.json', audit)
    return audit


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--partial', choices=['abort', 'deadline']); p.add_argument('--wire', type=int)
    p.add_argument('--output', type=Path); p.add_argument('--stockfish')
    a = p.parse_args(); plan = json.loads(a.plan.read_text())
    if a.partial:
        result = partial(plan, a.partial, plan['partialSeeds'][a.partial], a.stockfish, a.output)
        save(a.output/'result.json', result); print(json.dumps(result)); return
    if a.wire is not None:
        result = wire(plan, plan['wireCases'][a.wire], a.stockfish, a.output)
        save(a.output/'result.json', result); print(json.dumps(result)); return
    with locked_job(a.plan) as job:
        assert sha(job.runtime['stockfish']) == job.runtime['stockfishSha256']
        base = [job.runtime['pythonPath'], __file__, '--plan', a.plan.resolve()]
        results = []
        for mode in ['abort', 'deadline']:
            folder = job.run('partial-'+mode, [*base, '--partial', mode, '--stockfish', job.runtime['stockfish'],
                '--output', job.out/('partial-'+mode)], 45)
            results.append(json.loads((folder/'result.json').read_text()))
        games = []
        for i, spec in enumerate(plan['wireCases']):
            folder = job.run(spec['id'], [*base, '--wire', i, '--stockfish', job.runtime['stockfish'],
                '--output', job.out/spec['id']], spec['timeoutSeconds'])
            games.append(json.loads((folder/'result.json').read_text()))
        assert all(g['passed'] for g in games) and sum(g['applied'] for g in games) >= 2
        save(job.out/'gate.json', dict(passed=True, processes=len(results)+len(games),
            wireGames=len(games), plies=sum(g['plies'] for g in games),
            samplerCalls=sum(g['samplerCalls'] for g in games), applied=sum(g['applied'] for g in games),
            strengthEvidence=False, linuxPreflightPassed=False, defaultChanged=False))


if __name__ == '__main__':
    main()
