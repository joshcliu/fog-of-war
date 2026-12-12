"""Isolated fixed-work probes on private history; no match outcomes or truth."""
import argparse
import json
import math
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=('controller','solver'), required=True)
    parser.add_argument('--arm', choices=('parent','off','on'), required=True)
    parser.add_argument('--case', type=Path, required=True)
    parser.add_argument('--seed', type=int, required=True)
    parser.add_argument('--stockfish', required=True)
    args = parser.parse_args()
    if args.arm == 'parent':
        from benchmarks.misty_resolve_throughout.configuration import configure
        configure(args.stockfish, enabled=True)
    else:
        from benchmarks.misty_descendant_search.configuration import configure
        configure(args.stockfish, enabled=args.arm == 'on')
    import chess
    import fow_bounded as runtime
    from benchmarks.misty_idle_budget.policy import Controller
    from benchmarks.misty_bridge.adapter import decode
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision

    case = json.loads(args.case.read_text())
    start = time.monotonic()
    controller = Controller(case['side'] == 'white', args.seed)
    assert time.monotonic()-start < 13.
    try:
        for event in case['events'][:4]:
            if event['kind'] == 'own':
                controller.own = chess.Move.from_uci(event['ownMove'])
            controller.accept([event['observation']])
        controller.enum.advance(time.monotonic()+10.)
        assert controller.enum.native.finished() and controller.enum.size > 32
        assert not controller.enum.native.stats()[4], 'Input belief must be complete and untruncated'
        engine = controller.strategy._engine
        expected_k = None if args.arm == 'on' else 2
        assert controller.strategy._kluss_k == expected_k
        assert not engine.structural_carry and not engine.carryover_subtree
        before = dict(rng=repr(engine.rng.getstate()), endpoint=len(controller.enum.events),
                      digest=controller.enum.digest, currentWorlds=controller.enum.size,
                      privateObservation=controller.history.current)
        legal = controller.history.legal_moves()
        if args.mode == 'controller':
            assert args.arm != 'on'
            move, row = controller.play([],180.,2.,fixed_iterations=8)
            assert row['source'] == 'search' and row['iterations'] == 8
            assert not row['searchInterrupted'] and not row['error'] and not row['guardIncomplete']
            assert row['decisionSeconds'] <= row['budgetSeconds']+.1
            assert row['virtualBytes'] < 6*1024**3
            assert row['idleBeliefBudget']['extraSlices'] == 0
            audit_decision(row,controller.history.current,case['side'])
            solution = engine.last_solution
            fingerprint = dict(move=move.uci(),roots=row['roots'],iterations=row['iterations'],
                policy={m.uci():p for m,p in solution.strategy_at_root.items()},
                treeNodes=row['treeNodes'],rng=repr(engine.rng.getstate()),
                riskCounts=row['kingGuard']['counts'],riskValues=row['kingGuard']['values'],
                retainedStage=row['retainedCommitStage'],policyAction=row['policyAction'])
            print(json.dumps(dict(passed=True,mode=args.mode,arm=args.arm,before=before,
                                  fingerprint=fingerprint,decision=row)),flush=True)
            return

        # Identical instrumentation for every arm, around the actual frozen
        # native proxy. It observes only IDs, FENs and returned expansion edges.
        proxies = []
        OriginalProxy = runtime.EqProxy

        class ObservedProxy(OriginalProxy):
            def __init__(self, native):
                super().__init__(native)
                self.depths = {}
                self.root_ids = []
                self.observed = dict(maskCalls=0,selectCalls=0,selectNone=0,
                                     maxSelectedDepth=-1,maxExpandedDepth=-1,expansions=0)
                proxies.append(self)

            def __getattr__(self, name):
                attr = super().__getattr__(name)
                if name not in ('add_root_from_fen','expand_node','select_leaf','set_kluss_keep_from'):
                    return attr

                def call(*a, **kw):
                    result = attr(*a, **kw)
                    if name == 'add_root_from_fen':
                        self.depths[result] = 0
                        self.root_ids.append(result)
                    elif name == 'expand_node':
                        depth = self.depths[a[0]]
                        self.observed['expansions'] += 1
                        self.observed['maxExpandedDepth'] = max(self.observed['maxExpandedDepth'],depth)
                        for child in result:
                            cid = child[3]
                            assert cid not in self.depths or self.depths[cid] == depth+1
                            self.depths[cid] = depth+1
                    elif name == 'set_kluss_keep_from':
                        self.observed['maskCalls'] += 1
                    elif name == 'select_leaf':
                        self.observed['selectCalls'] += 1
                        if result is None:
                            self.observed['selectNone'] += 1
                        else:
                            self.observed['maxSelectedDepth'] = max(self.observed['maxSelectedDepth'],self.depths[result])
                    return result
                return call

        runtime.EqProxy = ObservedProxy
        _, pieces = decode(controller.history.current)
        start = time.monotonic()
        with runtime.Turn(start+60.,start+59.,len(controller.enum.events),controller.enum.digest) as turn:
            turn.legal_moves = tuple(legal)
            turn.enumerator = controller.enum
            turn.perspective = controller.side
            turn.private_king = next(s for s,p in pieces.items() if p == chess.Piece(chess.KING,controller.side))
            move = engine.choose_move(iterations=128,time_budget_seconds=None,
                i_sample_size=32,max_actions=controller.strategy._max_actions,
                kluss_k=controller.strategy._kluss_k,use_rust_tree=True,legal_moves=legal)
            turn.phase = 'commit'
            move = runtime.finish_king_guard(move)
            assert move in legal and not turn.interrupted
            assert all(g['completed'] for g in turn.guards) and turn.king_guard['completed']
            solution = engine.last_solution
            assert solution.iterations == 128 and solution.total_tree_nodes <= 8192
            policy = {m.uci():p for m,p in solution.strategy_at_root.items()}
            assert policy and all(math.isfinite(p) and p >= 0 for p in policy.values())
            assert abs(sum(policy.values())-1.) < 1e-6
            assert len(proxies) == 1
            proxy = proxies[0]
            assert len(proxy.root_ids) == 32
            assert len({proxy.engine.node_infoset(i) for i in proxy.root_ids}) == 1
            if args.arm == 'on':
                assert proxy.observed['maskCalls'] == 0
            else:
                assert proxy.observed['maskCalls'] > 0
                assert proxy.observed['maxSelectedDepth'] <= 3
            fingerprint = dict(move=move.uci(),roots=engine.last_root_fens,iterations=solution.iterations,
                policy=policy,treeNodes=solution.total_tree_nodes,rng=repr(engine.rng.getstate()),
                riskCounts=turn.king_guard['counts'],riskValues=turn.king_guard['values'],
                retainedStage=turn.completed_move.stage,observed=proxy.observed)
            print(json.dumps(dict(passed=True,mode=args.mode,arm=args.arm,before=before,
                fingerprint=fingerprint,seconds=time.monotonic()-start,klussK=expected_k,
                strengthEvidence=False)),flush=True)
    finally:
        controller.close()


if __name__ == '__main__':
    main()
