"""Paired production-budget decisions on explicitly re-rooted private samples.

These samples are not the original full retained belief. The observation prefix
and own actions set strategy history; the independent saved current sample then
replaces the enumerator for this decision only. No future observation or actual
opponent action is loaded by the decision process.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import save, sha


def export(plan, out):
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    base = ROOT/plan['data']
    cases = []
    for ident in plan['streams']:
        stream = json.loads((base/'export'/f'{ident}.json').read_text())
        for query in stream['queries']:
            ply = query['ply']
            wire, own = private_fixture(base/f"game-{ident.split('-')[0]}"/'replay.json', query['color'])
            observations = [wire[i] for i in range(ply+1)]
            assert observations == query['observations'][:ply+1]
            case = dict(id=f'{ident}-{ply:03}', color=query['color'], ply=ply,
                observations=observations, ownMoves={str(i):m for i,m in own.items() if i < ply},
                roots=query['roots'], originSnapshot=query['snapshot'],
                rerootedCurrentSample=True, fullBeliefReconstructed=False)
            assert case['roots'] and len(case['roots']) == len(set(case['roots']))
            save(out/(case['id']+'.json'), case)
            cases.append(dict(id=case['id'], sha256=sha(out/(case['id']+'.json')),
                ply=ply, worlds=len(case['roots']), originalWorlds=query['snapshot']['size']))
    assert len(cases) == 28
    return dict(passed=True, cases=cases, privateInputsOnly=True, strengthEvidence=False)


def decision(plan, feature, arm, seed, fixed, out):
    manifest = json.loads((ROOT/plan['manifest']).read_text())
    if arm == 'parent':
        from benchmarks.misty_resolve_throughout.configuration import configure
        configuration = configure(manifest['stockfish'], enabled=True)
    else:
        from benchmarks.misty_tree_capacity.configuration import configure
        configuration = configure(manifest['stockfish'], ROOT/plan['overlay'],
            deep=arm in ('deep8', 'deep32'), large=arm == 'deep32')
    import chess
    import fow_bounded as runtime
    from referee import FowBoard, fow_moves, observation
    from benchmarks.misty_idle_budget.policy import Controller, IdleBudgetEnumerator
    from benchmarks.misty_hidden_captor.integration import portable_read
    case = json.loads(feature.read_text())
    side = case['color'] == 'white'
    controller = Controller(side, seed)
    engine = controller.strategy._engine
    traces, checkpoints = [], []
    original_proxy, original_checkpoint = runtime.EqProxy, runtime.checkpoint

    class ObservedProxy(original_proxy):
        def __init__(self, native):
            super().__init__(native)
            self.depths = {}
            self.stats = dict(maxExpandedDepth=-1, expansions=0, selectNone=0)
            traces.append(self)

        def __getattr__(self, name):
            method = super().__getattr__(name)
            if name not in ('add_root_from_fen', 'expand_node', 'select_leaf'):
                return method
            def call(*args, **kwargs):
                value = method(*args, **kwargs)
                if name == 'add_root_from_fen':
                    self.depths[value] = 0
                elif name == 'expand_node':
                    depth = self.depths[args[0]]
                    self.stats['maxExpandedDepth'] = max(depth, self.stats['maxExpandedDepth'])
                    self.stats['expansions'] += 1
                    for child in value:
                        self.depths[child[3]] = depth+1
                elif value is None:
                    self.stats['selectNone'] += 1
                return value
            return call

    def checkpoint(solution):
        original_checkpoint(solution)
        frozen = bool(getattr(runtime.CURRENT, 'growth_frozen', False))
        if frozen:
            assert solution.total_tree_nodes == runtime.CURRENT.growth_frozen_nodes
        checkpoints.append(dict(iterations=solution.iterations, nodes=solution.total_tree_nodes, frozen=frozen))

    try:
        assert len(case['observations']) == case['ply']+1
        for ply, text in enumerate(case['observations']):
            if str(ply-1) in case['ownMoves']:
                controller.own = chess.Move.from_uci(case['ownMoves'][str(ply-1)])
            controller.accept([text])
        assert len(controller.enum.events) == case['ply']
        assert controller.enum.digest == case['originSnapshot']['digest']
        legal = sorted(m.uci() for m in controller.history.legal_moves())
        for fen in case['roots']:
            board = FowBoard(fen)
            assert board.turn == side and observation(board, side) == controller.history.current
            assert sorted(m.uci() for m in fow_moves(board)) == legal
        # Diagnostic intervention: all arms start from the SAME saved current
        # world sample. Its endpoint is zero relative to this new ledger. The
        # historical endpoint/digest stay separately labelled in the feature.
        controller.enum = IdleBudgetEnumerator(side, seed, initial_fens=case['roots'])
        engine.enumerator = controller.enum
        controller.enum.advance(time.monotonic()+.1)
        assert controller.enum.native.finished() and controller.enum.size == len(case['roots'])
        before = dict(inputSha256=sha(feature), originSnapshot=case['originSnapshot'],
            relativeSnapshot=controller.enum.snapshot.__dict__, rng=repr(engine.rng.getstate()), legal=legal)
        with patch.object(runtime, 'EqProxy', ObservedProxy), patch.object(runtime, 'checkpoint', checkpoint), patch.object(Path, 'read_text', portable_read):
            move, row = controller.play([], 180., 2., fixed_iterations=fixed)
        save(out/'decision.json', row)
        assert move.uci() in legal and row['source'] in ('book', 'search', 'search_checkpoint')
        assert row['decisionSeconds'] <= row['budgetSeconds']+.1
        assert row['endpoint'] == 0 and row['snapshot'] == before['relativeSnapshot']
        assert row['treeNodes'] <= runtime.MAX_TREE_NODES
        assert all(g['completed'] or g['input'] == g['output'] for g in row['guards'])
        assert engine._stockfish.fallback_count == engine._stockfish.restart_count == 0
        assert row['uci']['pending'] == row['uci']['hardKills'] == 0
        policy = {}
        if row['source'] != 'book':
            assert len(traces) == 1 and controller.decision is not None
            policy = {m.uci():p for m,p in engine.last_solution.strategy_at_root.items()}
            assert policy and all(math.isfinite(p) and p >= 0 for p in policy.values())
            assert abs(sum(policy.values())-1) < 1e-6
            assert row['kingGuard']['completed']
        return dict(passed=True, arm=arm, seed=seed, configuration=configuration, before=before,
            seconds=row['decisionSeconds'], budgetSeconds=row['budgetSeconds'], source=row['source'],
            error=row['error'], guardIncomplete=row['guardIncomplete'],
            fingerprint=dict(move=move.uci(), roots=row['roots'], iterations=row['iterations'],
                treeNodes=row['treeNodes'], policy=policy, rng=repr(engine.rng.getstate()),
                kingGuard={k:v for k,v in row['kingGuard'].items()
                    if k in ('counts', 'values', 'completed')} if row['kingGuard'] else None),
            observed=traces[0].stats if traces else None, checkpoints=checkpoints,
            relativeEndpointOnly=True, strengthEvidence=False)
    finally:
        controller.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--mode', choices=['export', 'decision'], required=True)
    parser.add_argument('--feature', type=Path)
    parser.add_argument('--arm', choices=['parent', 'off', 'deep8', 'deep32'])
    parser.add_argument('--seed', type=int)
    parser.add_argument('--fixed', type=int)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if args.mode == 'export':
        result = export(plan, args.output)
    else:
        result = decision(plan, args.feature, args.arm, args.seed, args.fixed, args.output)
    save(args.output/'result.json', result)


if __name__ == '__main__':
    main()
