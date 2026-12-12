"""Read-only expansion tracing on sealed private supports, with parity controls."""
import argparse
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save
from benchmarks.misty_six_worlds.study import setup


def read(path):
    return json.loads(Path(path).read_text())


def state(native, info, keys):
    return dict(policy=native.current_strategy(info, keys), stats=[[
        native.regret_get(info, k), native.last_regret_get(info, k),
        native.last_strategy_get(info, k), native.visit_count_get(info, k),
        native.value_sum_get(info, k), native.value_sq_sum_get(info, k)]
        for k in keys])


def run(plan, case, traced, out):
    _, identity = setup(plan, 'parent')
    import chess
    import fow_bounded
    from referee import FowBoard, fow_moves, observation
    from benchmarks.misty_idle_budget.policy import Controller, IdleBudgetEnumerator
    from benchmarks.misty_hidden_captor.integration import portable_read
    feature = read(ROOT / case['feature'])
    assert feature['privateInputsOnly'] and feature['color'] == 'black'
    original = fow_bounded.EqProxy
    events, seen = [], {}

    class Observed(original):
        def __getattr__(self, name):
            call = super().__getattr__(name)
            if name != 'seed_expansion':
                return call
            def seed(*args, **kwargs):
                t0 = time.monotonic()
                node = args[0]
                info = self.engine.node_infoset(node)
                keys, _ = self.engine.node_children(node)
                before = state(self.engine, info, keys)
                t1 = time.monotonic()
                result = call(*args, **kwargs)
                t2 = time.monotonic()
                after = state(self.engine, info, keys)
                # Pure getters and leaf seeding must not alter any of these.
                assert all(a[1:] == b[1:] for a, b in zip(before['stats'], after['stats']))
                visited = any(a[3] > 0 for a in before['stats'])
                change = sum(abs(a[0]-b[0]) for a, b in zip(before['stats'], after['stats']))
                events.append(dict(node=node, info=info, keys=keys,
                    priorSeedCalls=seen.get(info, 0), previouslyVisited=visited,
                    regretL1Change=change, policyChanged=before['policy'] != after['policy'],
                    before=before, after=after,
                    additionalReadSeconds=t1-t0+time.monotonic()-t2))
                seen[info] = seen.get(info, 0)+1
                return result
            return seed

    if traced:
        fow_bounded.EqProxy = Observed
    controller = Controller(False, case['seed'])
    try:
        for ply, text in enumerate(feature['observations']):
            if str(ply-1) in feature['ownMoves']:
                controller.own = chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
            controller.accept([text])
        assert controller.enum.digest == feature['originSnapshot']['digest']
        legal = sorted(m.uci() for m in controller.history.legal_moves())
        for fen in feature['roots']:
            board = FowBoard(fen)
            assert observation(board, False) == controller.history.current
            assert sorted(m.uci() for m in fow_moves(board)) == legal
        controller.enum = IdleBudgetEnumerator(False, case['seed'], initial_fens=feature['roots'])
        controller.strategy._engine.enumerator = controller.enum
        controller.enum.advance(time.monotonic()+.1)
        assert controller.enum.native.finished() and controller.enum.size == len(feature['roots'])
        with patch.object(Path, 'read_text', portable_read):
            move, row = controller.play([], 180., 2., fixed_iterations=plan['iterations'])
        save(out / 'decision.json', row)
        save(out / 'seed-events.json', events)
        assert row['source'] == 'search' and row['error'] is None and not row['searchInterrupted']
        assert row['iterations'] == plan['iterations'] and not row['guardIncomplete']
        assert row['currentWorlds'] == len(feature['roots']) and set(row['roots']) == set(feature['roots'])
        assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
        assert row['decisionSeconds'] <= row['budgetSeconds']+.1 and move.uci() in legal
        solution = controller.strategy._engine.last_solution
        fingerprint = {k: row[k] for k in ('move', 'roots', 'iterations', 'treeNodes',
                                          'endpoint', 'digest', 'snapshot', 'commits')}
        fingerprint.update(riskCounts=row['kingGuard']['counts'], values=row['kingGuard']['values'],
            guards=[{k:g[k] for k in ('name', 'completed', 'input', 'output')} for g in row['guards']],
            policy={m.uci():p for m,p in solution.strategy_at_root.items()},
            rng=controller.strategy._engine.rng.getstate())
        result = dict(passed=True, identity=identity, case=case['id'], traced=traced,
            fingerprint=fingerprint, seedCalls=len(events),
            visitedReseeds=sum(e['previouslyVisited'] for e in events),
            visitedRegretResets=sum(e['previouslyVisited'] and e['regretL1Change'] > 0 for e in events),
            visitedPolicyChanges=sum(e['previouslyVisited'] and e['policyChanged'] for e in events),
            additionalReadSeconds=sum(e['additionalReadSeconds'] for e in events),
            originalTimedSearchReproduced=False, relativeEndpoint=True,
            strengthEvidence=False, refereeTruthUsed=False)
        save(out / 'result.json', result)
    finally:
        controller.close()
        fow_bounded.EqProxy = original


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--case', type=int)
    p.add_argument('--traced', action='store_true')
    p.add_argument('--output', type=Path)
    args = p.parse_args()
    plan = read(args.plan)
    if args.case is not None:
        run(plan, plan['cases'][args.case], args.traced, args.output)
        return
    assert read(ROOT / plan['afterProgress'])['status'] == 'completed'
    assert read(ROOT / plan['terminalAudit'])['passed']
    assert read(ROOT / plan['seedStateGate'])['passed']
    with locked_job(args.plan) as job:
        comparisons = []
        for index, case in enumerate(plan['cases']):
            arms = []
            for traced in (False, True):
                label = case['id'] + ('-trace' if traced else '-control')
                command = [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
                           '--case', index, '--output', job.out / label]
                if traced:
                    command.append('--traced')
                folder = job.run(label, command, 60)
                arms.append(read(folder / 'result.json'))
            assert arms[0]['fingerprint'] == arms[1]['fingerprint'], 'Read-only trace changed decision'
            comparisons.append(arms[1])
        reproduced = sum(c['visitedRegretResets'] for c in comparisons) > 0
        save(job.out / 'gate.json', dict(passed=reproduced, comparisons=comparisons,
            mechanismReproduced=reproduced, strengthEvidence=False, newCandidate=False,
            defaultChanged=False, newGames=0,
            limitations='Selected development positions, fresh paired seeds, rerooted private supports. '
                        'Parity establishes read-only instrumentation at fixed work, not a reproduction '
                        'of the original timed games or strength improvement.'))


if __name__ == '__main__':
    main()
