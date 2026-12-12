"""Fixed-work, observation-only expansion trace. No policy or scope changes."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_tree_refinement.configuration import configure
from benchmarks.misty_tree_refinement.trace import policy_record


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--manifest', type=Path, required=True)
    p.add_argument('--case', type=Path, required=True)
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--iterations', type=int, required=True)
    p.add_argument('--trace', action='store_true')
    p.add_argument('--soft-kluss', action='store_true')
    args = p.parse_args()
    manifest = json.loads(args.manifest.read_text())
    configure(manifest['stockfish'], manifest['source'], enabled=True,
              resolve_throughout=True)
    import chess
    import fow_bounded as runtime
    from benchmarks.misty_deadline_contract.adapter import Controller
    from benchmarks.misty_bridge.adapter import decode
    case = json.loads(args.case.read_text())
    assert set(case) == {'side', 'endpoint', 'events'}
    assert case['side'] == 'white' and len(case['events']) == case['endpoint'] + 1
    controller = Controller(True, args.seed)
    original = runtime.EqProxy.__getattr__
    counts = dict(calls=0, none=0, selected=0, longestNoneStreak=0,
                  noneBelowCapacity=0, expansions=0, scopeUpdates=0, relaxedAttempts=0, relaxedSelected=0)
    relaxed = False
    streak = 0
    first_none = None
    last_none = None

    def getattr_traced(proxy, name):
        target = original(proxy, name)
        if name not in ('select_leaf', 'expand_node', 'set_kluss_keep_from', 'clear_kluss_keep') or not callable(target):
            return target

        def invoke(*a, **kw):
            nonlocal streak, first_none, last_none, relaxed
            result = target(*a, **kw)
            if name == 'select_leaf':
                counts['calls'] += 1
                if relaxed:
                    counts['relaxedAttempts'] += 1
                    counts['relaxedSelected'] += result is not None
                    relaxed = False
                if result is None:
                    counts['none'] += 1
                    streak += 1
                    counts['longestNoneStreak'] = max(streak, counts['longestNoneStreak'])
                    nodes = int(proxy.engine.tree_kluss_sizes()[0])
                    counts['noneBelowCapacity'] += nodes + 256 <= runtime.MAX_TREE_NODES
                    row = dict(call=counts['calls'], treeNodes=nodes)
                    if first_none is None:
                        first_none = row
                    last_none = row
                else:
                    counts['selected'] += 1
                    streak = 0
            elif name == 'expand_node':
                counts['expansions'] += 1
            elif name == 'clear_kluss_keep':
                relaxed = True
            else:
                counts['scopeUpdates'] += 1
                relaxed = False
            return result
        return invoke

    try:
        for i, event in enumerate(case['events']):
            assert set(event) <= {'kind', 'observation', 'ownMove'}
            assert len(event['observation']) == 64
            assert not set(event['observation']) - set('?-PNBRQKpnbrqk')
            assert event['kind'] == ('initial' if i == 0 else 'own' if i % 2 else 'opponent')
            if event['kind'] == 'own':
                controller.own = chess.Move.from_uci(event['ownMove'])
            controller.accept([event['observation']])
        controller.enum.advance(time.monotonic() + 20.)
        assert controller.enum.native.finished(), 'Incomplete private belief: stop, no approximation'
        assert 0 < controller.enum.size <= 32
        assert controller.enum.snapshot.coverage == 'exact'
        legal = controller.history.legal_moves()
        _, pieces = decode(controller.history.current)
        engine = controller.strategy._engine
        assert not engine.carryover_subtree and not engine.carryover_infosets
        assert engine._kluss_soft is None, 'Unexpected parent scope override'
        if args.soft_kluss:
            engine._kluss_soft = True
        if args.trace:
            runtime.EqProxy.__getattr__ = getattr_traced
        started = time.monotonic()
        with runtime.Turn(started + 60., started + 50., len(controller.enum.events),
                          controller.enum.digest) as turn:
            turn.legal_moves = tuple(legal)
            turn.enumerator = controller.enum
            turn.perspective = controller.side
            turn.private_king = next(s for s, piece in pieces.items()
                                    if piece == chess.Piece(chess.KING, controller.side))
            strategy = controller.strategy
            parameters = dict(iterations=args.iterations, time_budget_seconds=None,
                i_sample_size=strategy._i_sample_size, max_actions=strategy._max_actions,
                kluss_k=strategy._kluss_k, use_rust_eq=strategy._use_rust_eq,
                use_rust_tree=strategy._use_rust_tree)
            assert parameters['kluss_k'] == 2 and parameters['i_sample_size'] == 32
            move = engine.choose_move(**parameters)
            move = runtime.finish_king_guard(move)
            sol = engine.last_solution
            assert sol.iterations == args.iterations and not turn.interrupted
            assert move in legal and turn.king_guard['completed']
            assert all(g['completed'] for g in turn.guards)
            assert sol.total_tree_nodes <= runtime.MAX_TREE_NODES
            vm = next(line for line in Path('/proc/self/status').read_text().splitlines()
                      if line.startswith('VmSize:'))
            virtual_bytes = int(vm.split()[1]) * 1024
            assert virtual_bytes < 6 * 1024**3
            result = dict(move=move.uci(), solution=policy_record(sol),
                rng=repr(engine.rng.getstate()), roots=engine.last_root_fens,
                riskCounts=turn.king_guard['counts'], riskValues=turn.king_guard['values'])
            print(json.dumps(dict(result=result, trace=counts if args.trace else None,
                firstNone=first_none, lastNone=last_none, frozen=bool(getattr(turn, 'growth_frozen', False)),
                beliefWorlds=controller.enum.size, beliefDigest=controller.enum.digest,
                virtualBytes=virtual_bytes, elapsedSeconds=time.monotonic()-started,
                strengthEvidence=False, parameters=parameters, softKluss=args.soft_kluss), sort_keys=True), flush=True)
    finally:
        runtime.EqProxy.__getattr__ = original
        controller.close()


if __name__ == '__main__':
    main()
