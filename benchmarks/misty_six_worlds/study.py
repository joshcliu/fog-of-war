"""Post-result diagnosis on one complete private support, never a strength test."""
import argparse
import json
import math
import os
from pathlib import Path
import statistics
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path):
    return json.loads(Path(path).read_text())


def setup(plan, arm):
    runtime = read(ROOT/plan['manifest'])
    candidate = read(ROOT/plan['candidateManifest'])
    source = ROOT/plan['source']/'src'
    if arm == 'repair':
        sys.path[:0] = [str(ROOT/plan['build']/'native'), str(ROOT/plan['build']/'source/src')]
    else:
        sys.path.insert(0, str(source))
    import fow_rust.fow_rust as native
    import fow_chess.cfr.gt_cfr as solver
    pins = candidate['hashes'] if arm == 'repair' else runtime['nativeModuleHashes']
    native_path = str(Path(native.__file__).resolve())
    assert pins[native_path] == sha(native_path)
    if arm == 'repair':
        assert candidate['hashes'][str(Path(solver.__file__).resolve())] == sha(solver.__file__)
    else:
        assert Path(solver.__file__).resolve() == source/'fow_chess/cfr/gt_cfr.py'
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(runtime['stockfish'], enabled=True)
    if arm == 'repair':
        os.environ['FOW_EQ_CF_REACH'] = '1'
    else:
        assert 'FOW_EQ_CF_REACH' not in os.environ
    return runtime, dict(nativePath=native_path, nativeSha256=sha(native_path),
                        solverSha256=sha(solver.__file__), arm=arm)


def private_controller(plan, seed):
    import chess
    from referee import FowBoard, fow_moves, observation
    from benchmarks.misty_idle_budget.policy import Controller, IdleBudgetEnumerator
    feature = read(ROOT/plan['feature'])
    assert feature['privateInputsOnly'] and len(feature['roots']) == 6
    c = Controller(False, seed)
    try:
        for ply, text in enumerate(feature['observations']):
            if str(ply-1) in feature['ownMoves']:
                c.own = chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
            c.accept([text])
        assert c.enum.digest == feature['originSnapshot']['digest']
        legal = sorted(m.uci() for m in c.history.legal_moves())
        for fen in feature['roots']:
            b = FowBoard(fen)
            assert b.turn is False and observation(b, False) == c.history.current
            assert sorted(m.uci() for m in fow_moves(b)) == legal
        # This is an explicitly rerooted diagnostic on the recorded complete
        # support, not a re-creation of the original timed search trajectory.
        c.enum = IdleBudgetEnumerator(False, seed, initial_fens=feature['roots'])
        c.strategy._engine.enumerator = c.enum
        c.enum.advance(time.monotonic()+.1)
        assert c.enum.native.finished() and c.enum.size == 6
        return c, feature, legal
    except BaseException:
        c.close()
        raise


def solve(plan, spec, out):
    runtime, identity = setup(plan, spec['arm'])
    import fow_bounded
    from fow_chess.rules import ChessRules
    from benchmarks.misty_hidden_captor.integration import portable_read
    engines = []
    original = fow_bounded.EqProxy

    class Observed(original):
        def __init__(self, engine):
            super().__init__(engine)
            engines.append(engine)

    fow_bounded.EqProxy = Observed
    c, feature, legal = private_controller(plan, spec['seed'])
    try:
        with patch.object(Path, 'read_text', portable_read):
            move, row = c.play([], 180., 2., fixed_iterations=spec['iterations'])
        save(out/'decision.json', row)
        assert row['source'] == 'search' and row['error'] is None
        assert row['iterations'] == spec['iterations'] and not row['searchInterrupted']
        assert row['currentWorlds'] == 6 and set(row['roots']) == set(feature['roots'])
        assert move.uci() in legal and not row['guardIncomplete']
        assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
        assert row['decisionSeconds'] <= row['budgetSeconds']+.1
        solution = c.strategy._engine.last_solution
        assert len(engines) == 1 and len(solution.root_ids) == 6
        # Read the completed tree AFTER the decision. These extra reads never
        # enter move choice, and their cost is reported separately.
        started = time.monotonic()
        raw = engines[0].root_child_values(solution.root_ids, False)
        seconds = time.monotonic()-started
        assert len(raw) == 6 and seconds <= plan['maxReadoutSeconds']
        rules = ChessRules()
        worlds = []
        for fen, pairs in zip(row['roots'], raw):
            values = {rules.decode_action_key(k).uci():v for k,v in pairs}
            assert set(legal) <= set(values) and all(math.isfinite(v) for v in values.values())
            worlds.append(dict(fen=fen, values=values))
        save(out/'tree-readout.json', dict(worlds=worlds, seconds=seconds,
            currentProfileReadOnly=True, recordedDecisionValues=row['kingGuard']['values'],
            currentProfileUniformMeans={a:statistics.mean(w['values'][a] for w in worlds) for a in legal},
            policy={m.uci():v for m,v in solution.strategy_at_root.items()}))
        return dict(passed=True, spec=spec, identity=identity, move=move.uci(),
            iterations=row['iterations'], treeNodes=row['treeNodes'], readoutSeconds=seconds,
            roots=6, relativeEndpointOnly=True, refereeTruthUsed=False,
            originalTimedDecisionReproduced=False, strengthEvidence=False)
    finally:
        c.close()
        fow_bounded.EqProxy = original


def scalar_table(plan, out):
    runtime, identity = setup(plan, 'parent')
    import chess
    from referee import FowBoard, fow_moves, observation
    from fow_chess.cfr.leaf_eval_stockfish import StockfishLeafEval
    feature = read(ROOT/plan['feature'])
    boards = [FowBoard(f) for f in feature['roots']]
    actions = sorted(m.uci() for m in fow_moves(boards[0]))
    assert all(observation(b, False) == feature['observations'][-1] for b in boards)
    assert all(sorted(m.uci() for m in fow_moves(b)) == actions for b in boards)
    values, fallback = [], []
    started = time.monotonic()
    with StockfishLeafEval(path=runtime['stockfish'], use_lean=True, cache_size=4096) as evaluator:
        for fen, b in zip(feature['roots'], boards):
            scores = {}
            for action in actions:
                assert time.monotonic()-started < plan['scalarSeconds']
                after = b.copy(stack=False)
                after.push(chess.Move.from_uci(action))
                orthodox = chess.Board(after.fen(en_passant='fen'))
                before = evaluator.fallback_count
                value = evaluator.evaluate(orthodox, False)
                assert math.isfinite(value) and -1 <= value <= 1
                scores[action] = value
                if evaluator.fallback_count != before:
                    fallback.append(dict(fen=fen, action=action, valid=orthodox.is_valid()))
            values.append(dict(fen=fen, whiteKing=chess.square_name(b.king(True)), values=scores))
        assert evaluator.restart_count == 0
    save(out/'scalar-table.json', dict(worlds=values, actions=actions,
        uniformMeans={a:statistics.mean(w['values'][a] for w in values) for a in actions},
        evaluatorFallbacks=fallback, identity=identity, refereeTruthUsed=False,
        seconds=time.monotonic()-started, strengthEvidence=False,
        limitation='Frozen depth-one evaluator on post-action positions; not CFR values, calibrated beliefs, or real-game outcomes.'))
    return dict(passed=True, worlds=6, actions=len(actions), evaluatorFallbacks=len(fallback),
                strengthEvidence=False, refereeTruthUsed=False)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--probe', type=int)
    p.add_argument('--scalar', action='store_true')
    p.add_argument('--output', type=Path)
    a = p.parse_args()
    plan = read(a.plan)
    if a.probe is not None or a.scalar:
        result = scalar_table(plan, a.output) if a.scalar else solve(plan, plan['probes'][a.probe], a.output)
        save(a.output/'result.json', result)
        return
    # Do not even create an output/queued run while the live screen owns compute.
    assert read(ROOT/plan['afterProgress'])['status'] == 'completed'
    assert read(ROOT/plan['terminalAudit'])['passed']
    with locked_job(a.plan) as job:
        for path, digest in read(ROOT/plan['candidateManifest'])['hashes'].items():
            assert sha(path) == digest, path
        results = []
        for i, spec in enumerate(plan['probes']):
            label = f"{spec['arm']}-{spec['iterations']}"
            folder = job.run(label, [job.runtime['pythonPath'], __file__, '--plan', a.plan.resolve(),
                '--probe', i, '--output', job.out/label], 60)
            results.append(read(folder/'result.json'))
        folder = job.run('scalar', [job.runtime['pythonPath'], __file__, '--plan', a.plan.resolve(),
            '--scalar', '--output', job.out/'scalar'], plan['scalarSeconds']+30)
        results.append(read(folder/'result.json'))
        save(job.out/'gate.json', dict(passed=all(r['passed'] for r in results), processes=results,
            strengthEvidence=False, candidateSelected=False, defaultChanged=False,
            next='Compare current-profile values, historical search averages and direct evaluator values by private world; no strength advancement from this diagnostic.'))


if __name__ == '__main__':
    main()
